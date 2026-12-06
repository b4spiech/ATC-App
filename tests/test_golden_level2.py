"""Golden tests for Level 2 (real API calls): hold short, runway crossing, ATIS change.

Run with:  pytest -m golden -s tests/test_golden_level2.py
"""
import pytest

from app.atis import generate_atis, updated_atis
from app.config import get_settings
from app.controller.engine import handle_transmission
from app.levels import LEVEL_2
from app.state import Phase, Radio, SessionState

pytestmark = [
    pytest.mark.golden,
    pytest.mark.skipif(not get_settings().anthropic_api_key, reason="no ANTHROPIC_API_KEY"),
]

GND, TWR = "121.9", "118.7"
INITIAL = ("Bad Brad Ground, Cessna One Two Three Four Five, at Bad Brad Aviation, "
           "VFR departure to the west, with information Alpha")


def new_state(phase=Phase.PARKED) -> SessionState:
    atis = generate_atis(LEVEL_2.airport, letter_index=0, seed=11, wind_dirs=[260])
    atis.wind_kt, atis.gust_kt, atis.altimeter = 8, None, 29.92
    return SessionState(level_id=LEVEL_2.id, radio=Radio(active_freq=GND, standby_freq=TWR),
                        atis=atis, phase=phase, position_text=LEVEL_2.start_position)


def tx(state, freq, text):
    r = handle_transmission(state, LEVEL_2, freq, text)
    print(f"\nPILOT [{freq}]: {text}\n"
          f"{(r['facility'] or '-').upper()}: {r['display_text'] or '(no reply)'}"
          f"\n  phase: {state.phase.value}  pending_readback: {bool(state.pending_readback)}")
    return r


def taxi_cleared(s):
    r = tx(s, GND, INITIAL)
    spoken = r["spoken_text"].lower()
    assert "runway two seven" in spoken and "alpha" in spoken
    assert "hold short of runway one eight" in spoken or "hold short runway one eight" in spoken
    assert s.phase == Phase.TAXI_REQUESTED and s.pending_readback
    return r


def test_taxi_clearance_includes_hold_short_and_readback_is_enforced():
    s = new_state()
    taxi_cleared(s)
    r = tx(s, GND, "Runway two seven, taxi via Alpha, Cessna One Two Three Four Five")
    assert r["respond"] and "hold short" in r["spoken_text"].lower()
    assert s.phase == Phase.TAXI_REQUESTED and s.pending_readback      # not moving yet

    r = tx(s, GND, "Runway two seven, taxi via Alpha, hold short of runway one eight, "
                   "Cessna One Two Three Four Five")
    assert s.phase == Phase.TAXIING and s.pending_readback is None
    assert s.call_scores["taxi_readback"].missing == ["hold short instruction"]   # first try


def test_crossing_clearance_and_readback():
    s = new_state()
    taxi_cleared(s)
    tx(s, GND, "Runway two seven, taxi via Alpha, hold short of runway one eight, "
               "Cessna One Two Three Four Five")
    s.phase, s.crossing_runway = Phase.HOLDING_SHORT_CROSSING, "18/36"
    s.position_text = "Holding short Runway 18 on Alpha"

    r = tx(s, GND, "Bad Brad Ground, Cessna Three Four Five, holding short runway one eight "
                   "on Alpha, request to cross")
    spoken = r["spoken_text"].lower()
    assert "cross runway one eight" in spoken
    assert s.phase == Phase.HOLDING_SHORT_CROSSING and s.pending_readback

    r = tx(s, GND, "Cross runway one eight, Cessna Three Four Five")
    assert s.phase == Phase.TAXIING and s.crossings_done == ["18/36"]
    assert s.call_scores["crossing_request"].missing == []
    assert s.call_scores["crossing_readback"].missing == []


def test_tower_corrects_old_atis_letter():
    s = new_state(Phase.HOLDING_SHORT)
    s.contacted = ["ground"]
    s.old_atis_letters.append(s.atis.letter)
    s.atis = updated_atis(LEVEL_2.airport, s.atis, seed=3)          # now information Bravo
    s.position_text = "Holding short Runway 27 at Alpha"
    r = tx(s, TWR, "Bad Brad Tower, Cessna One Two Three Four Five, holding short runway two "
                   "seven, ready for departure, departing to the west, with information Alpha")
    spoken = r["spoken_text"].lower()
    assert "information bravo" in spoken and "current" in spoken
    missing = s.call_scores["tower_departure_request"].missing
    assert {"current ATIS letter", "ATIS letter"} & set(missing)   # both check the CURRENT letter


def test_spoken_holds_short_readback_is_accepted():
    s = new_state()
    taxi_cleared(s)
    heard = "runway two seven taxi via alpha holds short of runway one eight cessna one two three four five"
    r = handle_transmission(s, LEVEL_2, GND, heard, spoken=True)
    print("\nUNDERSTOOD:", r["pilot_transcript"], "| reply:", r["display_text"] or "(none)")
    assert r["respond"] is False
    assert s.phase == Phase.TAXIING and s.pending_readback is None
    assert "hold short instruction" not in s.call_scores["taxi_readback"].missing
