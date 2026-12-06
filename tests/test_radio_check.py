"""Radio checks work on any controller frequency, any level, any time, and aren't graded."""
import random

import pytest
from fastapi.testclient import TestClient

from app.controller import radio_check
from app.controller.engine import handle_transmission
from app.levels import LEVELS
from app.main import SESSIONS, app
from app.state import Phase

client = TestClient(app)


def session(level_id):
    r = client.post("/api/session", json={"level_id": level_id, "seed": 1}).json()
    return SESSIONS[r["state"]["session_id"]]


@pytest.mark.parametrize("text", [
    "Bad Brad Ground, Cessna 12345, radio check",
    "bad brad tower cessna one two three four five radio check how do you hear me",
    "Ground, Cessna 345, radio chuck", "Cessna 12345 mic check", "How do you read me, Cessna 12345",
])
def test_detects_radio_checks(text):
    assert radio_check.is_radio_check(text)


@pytest.mark.parametrize("text", ["Runway 27, taxi via Alpha, Cessna 12345",
                                  "ready for departure", "check altimeter"])
def test_not_a_radio_check(text):
    assert not radio_check.is_radio_check(text)


@pytest.mark.parametrize("level_id", list(LEVELS))
@pytest.mark.parametrize("freq, facility", [("121.9", "ground"), ("118.7", "tower")])
def test_answered_on_any_level_without_the_ai(monkeypatch, level_id, freq, facility):
    import app.controller.engine as engine
    monkeypatch.setattr(engine, "_run_model", lambda *a, **k: pytest.fail("AI must not be called"))
    s = session(level_id)
    phase_before, contacted_before = s.phase, list(s.contacted)
    r = handle_transmission(s, LEVELS[level_id], freq, "Bad Brad Ground, Cessna 12345, radio check")
    assert r["respond"] and r["facility"] == facility
    assert r["spoken_text"].startswith("Cessna One Two Three Four Five")
    assert "loud and clear" in r["spoken_text"] or "read you five" in r["spoken_text"]
    assert not any(ch.isdigit() for ch in r["spoken_text"])
    assert s.phase == phase_before and s.contacted == contacted_before    # nothing else changes
    assert s.call_scores == {} and s.deductions == []                     # not graded
    assert s.transcript[-1].who == "controller"


def test_replies_vary_and_use_short_call_sign_once_atc_does():
    s = session("level-1")
    seen = {radio_check.answer(s, LEVELS["level-1"], "ground", "Cessna 12345 radio check",
                               random.Random(i))["display_text"] for i in range(40)}
    assert len(seen) >= 4
    s.callsign_abbreviated = True
    r = radio_check.answer(s, LEVELS["level-1"], "tower", "Cessna 345 radio check", random.Random(0))
    assert r["display_text"].startswith("Cessna 345")


def test_no_call_sign_gets_asked_for_it():
    s = session("level-2")
    r = radio_check.answer(s, LEVELS["level-2"], "ground", "Bad Brad Ground radio check")
    assert r["spoken_text"].startswith("Station calling Bad Brad Ground") and "call sign" in r["spoken_text"]


def test_radio_check_on_atis_gets_silence_but_no_penalty():
    s = session("level-1")
    r = handle_transmission(s, LEVELS["level-1"], "127.65", "Cessna 12345 radio check")
    assert r["respond"] is False and s.deductions == []


def test_radio_check_mid_flight_keeps_pending_readback():
    s = session("level-2")
    s.phase = Phase.HOLDING_SHORT_CROSSING
    handle_transmission(s, LEVELS["level-2"], "121.9", "Cessna 12345 radio check")
    assert s.phase == Phase.HOLDING_SHORT_CROSSING
