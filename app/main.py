"""FastAPI app: routes and static files."""
import base64
import logging
import random
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import auth
from app import phraseology as say
from app.atis import generate_atis, updated_atis
from app.config import get_settings
from app.controller.engine import handle_transmission
from app.grading import compute_grade, write_debrief
from app.levels import CHECKLIST_LABELS, LEVELS
from app.state import Clearance, Instruments, Phase, Radio, SessionState
from app.stt.openai_stt import get_stt
from app.stt.fixups import fix_transcript
from app.stt.vocab import stt_prompt
from app.tts.piper_tts import get_tts, start_tts

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
STATIC = Path(__file__).resolve().parent.parent / "static"

@asynccontextmanager
async def lifespan(_app):
    start_tts()   # loads (and if needed downloads) the Piper voices in the background
    yield


app = FastAPI(title="Bad Brad Tower", lifespan=lifespan)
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
             "goals": lv.goals, "requires": lv.requires, "pass_percent": lv.pass_percent,
             "rubric": [r.model_dump() for r in lv.rubric]} for lv in LEVELS.values()]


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
    atis = generate_atis(level.airport, seed=body.seed, wind_dirs=level.atis_wind_dirs)
    # The airplane's instruments are wherever the last pilot left them, so the student has
    # to set them: altimeter a bit off from the ATIS, transponder on some old code, STANDBY.
    rng = random.Random(body.seed)
    off = rng.choice([-1, 1]) * rng.randint(6, 30) / 100
    old_code = "".join(rng.choice("01234567") for _ in range(4))
    if old_code == "1200":
        old_code = "4521"
    state = SessionState(
        level_id=level.id,
        instruments=Instruments(altimeter=round(atis.altimeter + off, 2), xpdr_code=old_code,
                                xpdr_mode="STBY"),
        mode="checkride" if body.mode == "checkride" else "student",
        aircraft_type=body.aircraft_type.strip().title() or "Cessna",
        tail_number=tail,
        radio=Radio(active_freq=level.start_active_freq, standby_freq=level.start_standby_freq),
        atis=atis,
        phase=level.start_phase,
        position_text=level.start_position,
    )
    SESSIONS[state.session_id] = state
    LOCKS[state.session_id] = threading.Lock()
    # Make the ATIS audio now, so "Listen" plays right away.
    threading.Thread(target=_prepare_atis_audio, args=(state.session_id, 1.1), daemon=True).start()
    return {"state": state.public(), "level": list_levels_by_id(level.id),
            "frequencies": level.airport.frequencies.model_dump(),
            "diagram": level.airport.diagram}


def list_levels_by_id(level_id: str) -> dict:
    return next(lv for lv in list_levels() if lv["id"] == level_id)


@app.get("/api/session/{session_id}")
def read_session(session_id: str):
    return {"state": get_session(session_id).public()}


@app.post("/api/transmit")
def transmit(session_id: str = Form(...), active_freq: str = Form(...), text: str = Form(""),
             speech_rate: float = Form(1.1), want_audio: bool = Form(True),
             source: str = Form("typed"), audio: UploadFile | None = File(None)):
    """A radio call: typed `text`, or recorded `audio` (push-to-talk) turned into text."""
    state = get_session(session_id)
    rate_limit(session_id)
    settings = get_settings()
    level = LEVELS[state.level_id]
    stt_ms = None
    if audio is not None:
        stt = get_stt()
        if stt is None:
            raise HTTPException(400, "Server speech-to-text isn't set up (no OPENAI_API_KEY).")
        data = audio.file.read(settings.max_audio_bytes + 1)   # kept in memory only, never saved
        if len(data) > settings.max_audio_bytes:
            raise HTTPException(400, "Recording too long (30 seconds max).")
        prompt, keywords = stt_prompt(state, level)
        t0 = time.perf_counter()
        try:
            text = stt.transcribe(data, audio.filename or "ptt.webm",
                                  audio.content_type or "audio/webm", prompt, keywords)
        except Exception as e:  # noqa: BLE001
            logging.getLogger("atc.stt").error("transcription failed: %s", e)
            raise HTTPException(502, "Couldn't turn your speech into text. Try again or type it.")
        stt_ms = round((time.perf_counter() - t0) * 1000)
        del data
    if audio is not None or source == "speech":
        # Speech-to-text often mangles "Cessna" and "Bad Brad"; typed text is left alone.
        text = fix_transcript(text, state.aircraft_type, level.airport.ground_name.rsplit(" ", 1)[0])
    if len(text) > settings.max_text_chars:
        raise HTTPException(400, f"Transmission too long (max {settings.max_text_chars} characters).")
    with LOCKS[session_id]:
        state.radio.active_freq = active_freq
        result = handle_transmission(state, level, active_freq, text,
                                     spoken=audio is not None or source == "speech")
    result["audio_b64"] = None
    if stt_ms is not None:
        result["latency_ms"]["stt"] = stt_ms
    tts = get_tts()
    if want_audio and tts and result.get("respond") and result.get("spoken_text"):
        t0 = time.perf_counter()
        wav = tts.synthesize(result["spoken_text"], result["facility"], speech_rate)
        if wav:
            result["audio_b64"] = base64.b64encode(wav).decode()
            result["latency_ms"]["tts"] = round((time.perf_counter() - t0) * 1000)
    return result


@app.get("/api/stt_status")
def stt_status():
    return {"server": get_stt() is not None, "model": get_settings().stt_model}


class InstrumentsBody(BaseModel):
    session_id: str
    altimeter: float
    xpdr_code: str
    xpdr_mode: str


@app.post("/api/instruments")
def set_instruments(body: InstrumentsBody):
    state = get_session(body.session_id)
    code = body.xpdr_code.strip()
    if len(code) != 4 or any(c not in "01234567" for c in code):
        raise HTTPException(400, "Transponder codes are 4 digits, each 0–7.")
    if body.xpdr_mode not in ("STBY", "ON", "ALT"):
        raise HTTPException(400, "Mode must be STBY, ON or ALT.")
    if not 28.0 <= body.altimeter <= 31.0:
        raise HTTPException(400, "Altimeter must be between 28.00 and 31.00.")
    state.instruments = Instruments(altimeter=round(body.altimeter, 2), xpdr_code=code,
                                    xpdr_mode=body.xpdr_mode)
    return {"state": state.public()}


class SessionBody(BaseModel):
    session_id: str


@app.post("/api/atis_listened")
def atis_listened(body: SessionBody):
    """Counts for the grade only if it happens before the first call to a controller."""
    state = get_session(body.session_id)
    if not state.contacted:
        state.atis_listened = True
    return {"state": state.public()}


@app.post("/api/debrief")
def debrief(body: SessionBody):
    """Grade + written report. Only once the level is complete."""
    state = get_session(body.session_id)
    if not state.complete:
        raise HTTPException(400, "Finish the lesson first.")
    level = LEVELS[state.level_id]
    with LOCKS[body.session_id]:
        if state.grade is None:
            state.grade = compute_grade(state, level)
        if state.debrief is None:
            state.debrief = write_debrief(state, level, state.grade)
    return {"grade": state.grade, "debrief": state.debrief}


@app.get("/api/tts_status")
def tts_status():
    tts = get_tts()
    return {"provider": tts.name if tts else "browser", "ready": bool(tts and tts.ready()),
            "error": tts.error if tts else None}


ATIS_AUDIO: dict[str, bytes] = {}


def _prepare_atis_audio(session_id: str, speech_rate: float) -> bytes | None:
    state, tts = SESSIONS.get(session_id), get_tts()
    if not state or not tts or not tts.ready():
        return None
    key = f"{session_id}:{state.atis.letter}:{speech_rate:.2f}"
    if key not in ATIS_AUDIO:
        ATIS_AUDIO[key] = tts.synthesize(state.atis.spoken, "atis", speech_rate)
    return ATIS_AUDIO[key]


@app.get("/api/atis_audio")
def atis_audio(session_id: str, speech_rate: float = 1.0):
    """The ATIS broadcast as WAV (404 if server voices aren't ready — the browser speaks it)."""
    get_session(session_id)
    tts = get_tts()
    if not tts or not tts.ready():
        raise HTTPException(404, "Server voice not ready.")
    return Response(_prepare_atis_audio(session_id, speech_rate), media_type="audio/wav")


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
    speech_rate: float = 1.1
    want_audio: bool = True


@app.post("/api/next")
def next_step(body: NextBody):
    """The NEXT button: the world moves the airplane. It never talks on the radio."""
    state = get_session(body.session_id)
    level = LEVELS[state.level_id]
    rwy = state.atis.active_runway
    with LOCKS[body.session_id]:
        crossing = next((r for r in level.route_crossings.get(rwy, [])
                         if r not in state.crossings_done), None)
        if state.phase == Phase.TAXIING and crossing:
            # The route crosses another runway: stop at its hold-short line first.
            name = crossing.split("/")[0]
            state.phase = Phase.HOLDING_SHORT_CROSSING
            state.crossing_runway = crossing
            state.position_text = f"Holding short Runway {name} on Alpha"
            message = (f"You taxi along Alpha and stop at the hold-short line for Runway {name}. "
                       "Two solid yellow lines on your side: you may NOT cross without a "
                       "clearance.")
            if state.mode == "student":
                message += " Tell Ground where you are and that you'd like to cross."
            state.log("system", message)
            return {"moved": True, "message": message, "state": state.public()}
        if state.phase == Phase.FINAL and not state.cleared_to_land:
            msg = ("You're on final with NO landing clearance. Never land without one: call "
                   "Tower now. (In real life, no clearance by the runway means you go around.)")
            return {"moved": False, "message": msg, "state": state.public()}
        step = level.next_steps.get(state.phase)
        if step is None:
            msg = level.blocked_next.get(state.phase, "Nothing happens yet — use the radio.")
            if state.pending_readback:
                msg = "You have a clearance waiting to be read back."
            return {"moved": False, "message": msg, "state": state.public()}
        failed = [item for item in level.checklists.get(state.phase, [])
                  if not checklist_ok(state, item)]
        if failed:
            for item in failed:
                if item not in state.checklist_misses:
                    state.checklist_misses.append(item)
            if state.mode == "student":
                msg = "Checklist first: " + "; ".join(checklist_hint(state, i) for i in failed)
            else:
                msg = "Checklist not complete: " + ", ".join(CHECKLIST_LABELS[i] for i in failed)
            return {"moved": False, "message": msg, "state": state.public()}
        state.phase = step.to
        state.position_text = step.position.format(rwy=rwy)
        if step.completes_level:
            state.complete = True
            state.grade = compute_grade(state, level)
        message = step.message.format(rwy=rwy)
        state.log("system", message)
        broadcast = None
        if step.to == Phase.LANDED_ROLLOUT and rwy in level.after_landing:
            broadcast = _exit_instruction(state, level, body.speech_rate, body.want_audio)
        if level.atis_update_on == step.to and not state.atis_updated:
            broadcast = _new_atis(state, level, body.speech_rate, body.want_audio)
            if state.mode == "student":
                message += (" Heads up: a new ATIS just came out. Check the letter and "
                            "the altimeter.")
        return {"moved": True, "message": message, "state": state.public(),
                "broadcast": broadcast}


def _controller_says(state: SessionState, level, facility: str, spoken: str, display: str,
                     speech_rate: float, want_audio: bool) -> dict | None:
    """A controller transmission the pilot didn't ask for. Heard only if the pilot's radio is
    on that controller's frequency."""
    freq = getattr(level.airport.frequencies, facility)
    if level.airport.facility_for(state.radio.active_freq) != facility:
        state.log("system", f"({facility.title()} called you on {freq}, but your radio was on "
                            f"{state.radio.active_freq}, so you missed it.)")
        return None
    state.log("controller", display, facility=facility, freq=freq)
    audio_b64 = None
    tts = get_tts()
    if want_audio and tts and tts.ready():
        wav = tts.synthesize(spoken, facility, speech_rate)
        if wav:
            audio_b64 = base64.b64encode(wav).decode()
    return {"facility": facility, "spoken_text": spoken, "display_text": display,
            "audio_b64": audio_b64}


def _exit_instruction(state: SessionState, level, speech_rate: float, want_audio: bool):
    """After touchdown, Tower tells the pilot where to exit and who to call next."""
    spoken_part, display_part = level.after_landing[state.atis.active_runway]
    cs = state.callsign_abbrev if state.callsign_abbreviated else state.callsign_full
    cs_display = say.callsign_display(state.aircraft_type, state.tail_number,
                                      state.callsign_abbreviated)
    display = f"{cs_display}, {display_part}."
    state.clearances.append(Clearance(type="frequency_change", text=display, issued_by="tower"))
    return _controller_says(state, level, "tower", f"{cs}, {spoken_part}.", display,
                            speech_rate, want_audio)


def _new_atis(state: SessionState, level, speech_rate: float, want_audio: bool) -> dict | None:
    """Publish the next ATIS. The controller on the pilot's frequency announces it (JO 7110.65
    2-9-2); a pilot tuned somewhere else misses the announcement, as in real life."""
    state.old_atis_letters.append(state.atis.letter)
    state.atis = updated_atis(level.airport, state.atis)
    state.atis_updated = True
    threading.Thread(target=_prepare_atis_audio, args=(state.session_id, speech_rate),
                     daemon=True).start()
    facility = level.airport.facility_for(state.radio.active_freq)
    if facility not in ("ground", "tower"):
        state.log("system", f"(ATIS information {state.atis.letter} is now current. You were "
                            "not on a controller frequency, so you didn't hear the announcement.)")
        return None
    a = state.atis
    spoken = (f"Attention all aircraft, information {a.letter} now current. "
              f"Altimeter {say.altimeter(a.altimeter)}.")
    display = f"Attention all aircraft, information {a.letter} now current. Altimeter {a.altimeter:.2f}."
    state.log("controller", display, facility=facility, freq=state.radio.active_freq)
    audio_b64 = None
    tts = get_tts()
    if want_audio and tts and tts.ready():
        wav = tts.synthesize(spoken, facility, speech_rate)
        if wav:
            audio_b64 = base64.b64encode(wav).decode()
    return {"facility": facility, "spoken_text": spoken, "display_text": display,
            "audio_b64": audio_b64}


def checklist_ok(state: SessionState, item: str) -> bool:
    i = state.instruments
    if item == "altimeter":
        return abs(i.altimeter - state.atis.altimeter) < 0.005
    if item == "transponder":
        return i.xpdr_code == "1200" and i.xpdr_mode == "ALT"
    return True


def checklist_hint(state: SessionState, item: str) -> str:
    i = state.instruments
    if item == "altimeter":
        return (f"your altimeter says {i.altimeter:.2f} — set it to the ATIS altimeter "
                f"(information {state.atis.letter})")
    if item == "transponder":
        return (f"your transponder is {i.xpdr_code} {i.xpdr_mode} — VFR flights squawk 1200, "
                "and use ALT before takeoff")
    return CHECKLIST_LABELS.get(item, item)
