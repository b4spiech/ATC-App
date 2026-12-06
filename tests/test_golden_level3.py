"""Golden tests for Level 3 (real API): closed traffic, position reports, landing.

Run with:  pytest -m golden -s tests/test_golden_level3.py
"""
import pytest

from app.atis import generate_atis
from app.config import get_settings
from app.controller.engine import handle_transmission
from app.levels import LEVEL_3
from app.state import Phase, Radio, SessionState

pytestmark = [
    pytest.mark.golden,
    pytest.mark.skipif(not get_settings().anthropic_api_key, reason="no ANTHROPIC_API_KEY"),
]

TWR = "118.7"


def new_state(phase=Phase.HOLDING_SHORT) -> SessionState:
    atis = generate_atis(LEVEL_3.airport, letter_index=0, seed=11, wind_dirs=[260])
    atis.wind_kt, atis.gust_kt, atis.altimeter = 8, None, 29.92
    return SessionState(level_id=LEVEL_3.id, radio=Radio(active_freq=TWR, standby_freq="121.9"),
                        atis=atis, phase=phase, position_text=LEVEL_3.start_position)


def tx(state, text):
    r = handle_transmission(state, LEVEL_3, TWR, text)
    print(f"\nPILOT: {text}\nTOWER: {r['display_text'] or '(no reply)'}"
          f"\n  phase: {state.phase.value}  cleared_to_land: {state.cleared_to_land}")
    return r


def test_closed_traffic_lap():
    s = new_state()
    r = tx(s, "Bad Brad Tower, Cessna One Two Three Four Five, holding short runway two seven, "
              "ready for departure, request closed traffic, with information Alpha")
    spoken = r["spoken_text"].lower()
    assert "runway two seven" in spoken and "cleared for takeoff" in spoken
    assert "closed traffic" in spoken
    assert s.phase == Phase.CLEARED_FOR_TAKEOFF

    tx(s, "Runway two seven, cleared for takeoff, left closed traffic, Cessna Three Four Five")

    s.phase = Phase.DOWNWIND                     # (NEXT x3)
    r = tx(s, "Cessna Three Four Five, midfield left downwind, full stop")
    spoken = r["spoken_text"].lower()
    assert "base" in spoken and "cleared to land" not in spoken
    assert not s.cleared_to_land and s.phase == Phase.DOWNWIND

    s.phase = Phase.BASE                         # (NEXT)
    r = tx(s, "Cessna Three Four Five, left base")
    spoken = r["spoken_text"].lower()
    assert "runway two seven" in spoken and "cleared to land" in spoken
    assert s.cleared_to_land and s.phase == Phase.BASE

    r = tx(s, "Cleared to land runway two seven, Cessna Three Four Five")
    assert r["respond"] is False
    for t in ("downwind_report", "base_report", "landing_readback"):
        assert s.call_scores[t].missing == [], (t, s.call_scores[t])


def test_final_without_clearance_gets_cleared():
    s = new_state(Phase.FINAL)
    s.contacted = ["tower"]
    r = tx(s, "Bad Brad Tower, Cessna Three Four Five, final runway two seven, full stop")
    assert "cleared to land" in r["spoken_text"].lower() and s.cleared_to_land


def test_exit_instruction_readback_is_silent():
    from app.state import Clearance
    s = new_state(Phase.LANDED_ROLLOUT)
    s.contacted, s.callsign_abbreviated = ["tower"], True
    text = "Cessna 345, turn right at the end, contact Ground 121.9."
    s.clearances.append(Clearance(type="frequency_change", text=text, issued_by="tower"))
    s.log("controller", text, facility="tower", freq=TWR)
    r = tx(s, "Right at the end, ground point niner, Cessna Three Four Five")
    assert r["respond"] is False
    assert s.call_scores["exit_readback"].missing == []
