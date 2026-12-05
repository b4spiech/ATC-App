"""End-of-lesson grade and debrief.

The GRADE is computed by the server from the level's rubric, so it's consistent and can't
be talked up. The AI only writes the friendly debrief around those numbers.
"""
import json
import logging
import time

from pydantic import BaseModel, ConfigDict

from app.config import get_settings
from app.levels import CHECKLIST_LABELS, LEVELS, Level
from app.state import SessionState

log = logging.getLogger("atc.grading")


def compute_grade(state: SessionState, level: Level) -> dict:
    items = []
    for r in level.rubric:
        note, missing, errors = "", [], []
        if r.kind == "atis":
            earned = r.points if state.atis_listened else 0
            note = "Listened before the first call" if earned else "Never listened to the ATIS"
        elif r.kind == "checklist":
            ok = r.id not in state.checklist_misses
            earned = r.points if ok else 0
            note = "Done before NEXT" if ok else f"Not done when needed: {CHECKLIST_LABELS[r.id]}"
        else:  # a radio call, scored on the first try
            cs = state.call_scores.get(r.id)
            if cs is None:
                earned, note = 0, "This call was never made"
            else:
                n = max(1, len(cs.expected))
                present = n - min(n, len(cs.missing))
                earned = r.points * present / n
                earned -= r.points * 0.25 * len(cs.errors)
                earned = max(0.0, earned)
                missing, errors = cs.missing, cs.errors
                note = f'First try: "{cs.pilot_text}"'
        items.append({"id": r.id, "label": r.label, "points": r.points,
                      "earned": round(earned, 1), "note": note,
                      "missing": missing, "errors": errors})

    possible = sum(r.points for r in level.rubric)
    deduct = sum(d.points for d in state.deductions)
    total = max(0.0, sum(i["earned"] for i in items) + deduct)
    percent = round(100 * total / possible)
    next_level = next((lv.id for lv in LEVELS.values() if lv.requires == level.id), None)
    return {
        "percent": percent,
        "passed": percent >= level.pass_percent,
        "pass_percent": level.pass_percent,
        "items": items,
        "deductions": [d.model_dump() for d in state.deductions],
        "next_level_id": next_level,
    }


# ---------- AI-written debrief ----------

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Mistake(Strict):
    what: str
    why_it_matters: str
    how_to_fix: str
    say_instead: str


class Debrief(Strict):
    headline: str
    did_well: list[str]
    mistakes: list[Mistake]
    practice_tip: str


DEBRIEF_RULES = """\
You are a friendly, encouraging flight instructor debriefing a teenage student pilot after a
simulated radio lesson at Bad Brad Municipal Airport (FAA phraseology). You get the grade
(already computed; never change or argue with it), the rubric results, and the whole radio
transcript.

Write:
- headline: one sentence with the overall result (mention the percent and pass/fail).
- did_well: 2–5 specific things they did right, quoting their words when useful.
- mistakes: every point they lost, most important first. For each: what happened (quote
  them), why it matters in the real world (one sentence), how to fix it, and say_instead =
  the exact correct radio call written with digits (e.g. "Runway 27, taxi via Alpha,
  Cessna 12345"). Empty list if they lost no points.
- practice_tip: one concrete thing to practice next time.
Plain language, short sentences, no lectures. Talk to the student as "you".
"""


def write_debrief(state: SessionState, level: Level, grade: dict) -> dict:
    from app.controller.engine import client
    s = get_settings()
    transcript = [
        f"[{t.who}{'/' + t.facility if t.facility else ''}{' ' + t.freq if t.freq else ''}] {t.text}"
        for t in state.transcript
    ]
    payload = {"level": f"Level {level.number}: {level.title}", "grade": grade,
               "callsign": state.callsign_full, "transcript": transcript}
    t0 = time.perf_counter()
    try:
        response = client().messages.parse(
            model=s.anthropic_model,
            max_tokens=6000,
            system=DEBRIEF_RULES,
            messages=[{"role": "user", "content": json.dumps(payload, indent=1)}],
            output_config={"effort": s.anthropic_effort},
            output_format=Debrief,
            thinking={"type": s.anthropic_thinking},
        )
        log.info("debrief %d ms", (time.perf_counter() - t0) * 1000)
        if response.parsed_output:
            return response.parsed_output.model_dump()
    except Exception as e:  # noqa: BLE001 — the grade still shows without the write-up
        log.error("debrief failed: %s", e)
    return {"headline": f"You scored {grade['percent']}%.", "did_well": [], "mistakes": [],
            "practice_tip": "The detailed write-up isn't available right now."}
