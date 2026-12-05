"""FastAPI app: routes and static files."""
import logging
import threading
import time
from collections import deque
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import auth
from app import phraseology as say
from app.atis import generate_atis
from app.config import get_settings
from app.controller.engine import handle_transmission
from app.levels import LEVELS
from app.state import Radio, SessionState

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
STATIC = Path(__file__).resolve().parent.parent / "static"

app = FastAPI(title="Bad Brad Tower")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
app.middleware("http")(auth.gate)

# In-memory sessions (Postgres comes in Phase 4).
SESSIONS: dict[str, SessionState] = {}
LOCKS: dict[str, threading.Lock] = {}
RECENT: dict[str, deque] = {}
MAX_PER_MINUTE = 20


def get_session(session_id: str) -> SessionState:
    state = SESSIONS.get(session_id)
    if state is None:
        raise HTTPException(404, "Session not found — start a new one.")
    return state


def rate_limit(session_id: str) -> None:
    q = RECENT.setdefault(session_id, deque())
    now = time.time()
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= MAX_PER_MINUTE:
        raise HTTPException(429, "Too many transmissions — slow down a little.")
    q.append(now)


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/login")
def login_form():
    return auth.login_page()


@app.post("/login")
def login(request: Request, password: str = Form("")):
    return auth.check_login(request, password)


@app.get("/")
def index():
    # The full radio UI arrives in Phase 2. Until then the text trainer lives at /dev.
    return RedirectResponse("/dev")


@app.get("/dev")
def dev_page():
    if not get_settings().debug:
        raise HTTPException(404)
    return FileResponse(STATIC / "dev.html")


@app.get("/api/levels")
def list_levels():
    return [{"id": lv.id, "number": lv.number, "title": lv.title, "summary": lv.summary,
             "goals": lv.goals} for lv in LEVELS.values()]


class NewSession(BaseModel):
    level_id: str = "level-1"
    aircraft_type: str = "Cessna"
    tail_number: str = "N12345"
    mode: str = "student"
    seed: int | None = None


@app.post("/api/session")
def new_session(body: NewSession):
    level = LEVELS.get(body.level_id)
    if level is None:
        raise HTTPException(400, "Unknown level.")
    tail = body.tail_number.strip().upper()
    if not tail.startswith("N"):
        tail = "N" + tail
    if not say.valid_n_number(tail):
        raise HTTPException(400, "Tail number must look like N12345 (N + up to 5 characters, "
                                 "no letters I or O, at most 2 letters at the end).")
    state = SessionState(
        level_id=level.id,
        mode="checkride" if body.mode == "checkride" else "student",
        aircraft_type=body.aircraft_type.strip().title() or "Cessna",
        tail_number=tail,
        radio=Radio(active_freq=level.start_active_freq, standby_freq=level.start_standby_freq),
        atis=generate_atis(level.airport, seed=body.seed),
        phase=level.start_phase,
        position_text=level.start_position,
    )
    SESSIONS[state.session_id] = state
    LOCKS[state.session_id] = threading.Lock()
    return {"state": state.public(), "level": list_levels_by_id(level.id),
            "frequencies": level.airport.frequencies.model_dump()}


def list_levels_by_id(level_id: str) -> dict:
    return next(lv for lv in list_levels() if lv["id"] == level_id)


@app.get("/api/session/{session_id}")
def read_session(session_id: str):
    return {"state": get_session(session_id).public()}


@app.post("/api/transmit")
def transmit(session_id: str = Form(...), active_freq: str = Form(...), text: str = Form("")):
    # Phase 2 adds an `audio` upload here; Phase 1 is text only.
    state = get_session(session_id)
    rate_limit(session_id)
    limit = get_settings().max_text_chars
    if len(text) > limit:
        raise HTTPException(400, f"Transmission too long (max {limit} characters).")
    level = LEVELS[state.level_id]
    with LOCKS[session_id]:
        state.radio.active_freq = active_freq
        return handle_transmission(state, level, active_freq, text)


class RadioUpdate(BaseModel):
    session_id: str
    active_freq: str
    standby_freq: str


@app.post("/api/radio")
def set_radio(body: RadioUpdate):
    state = get_session(body.session_id)
    state.radio = Radio(active_freq=body.active_freq, standby_freq=body.standby_freq)
    return {"state": state.public()}


class NextBody(BaseModel):
    session_id: str


@app.post("/api/next")
def next_step(body: NextBody):
    """The NEXT button: the world moves the airplane. It never talks on the radio."""
    state = get_session(body.session_id)
    level = LEVELS[state.level_id]
    rwy = state.atis.active_runway
    with LOCKS[body.session_id]:
        step = level.next_steps.get(state.phase)
        if step is None:
            msg = level.blocked_next.get(state.phase, "Nothing happens yet — use the radio.")
            if state.pending_readback:
                msg = "You have a clearance waiting to be read back."
            return {"moved": False, "message": msg, "state": state.public()}
        state.phase = step.to
        state.position_text = step.position.format(rwy=rwy)
        if step.completes_level:
            state.complete = True
        message = step.message.format(rwy=rwy)
        state.log("system", message)
        return {"moved": True, "message": message, "state": state.public()}
