"""Golden tests: real API calls checking that the controller follows FAA rules.

Skipped automatically when ANTHROPIC_API_KEY isn't set. Run just these with:
    pytest -m golden -s
"""
import pytest

from app.atis import generate_atis
from app.config import get_settings
from app.controller.engine import handle_transmission
from app.levels import LEVEL_1
from app.state import Phase, Radio, SessionState

pytestmark = [
    pytest.mark.golden,
    pytest.mark.skipif(not get_settings().anthropic_api_key, reason="no ANTHROPIC_API_KEY"),
]

GND, TWR = "121.9", "118.7"


def new_state(phase=Phase.PARKED) -> SessionState:
    atis = generate_atis(LEVEL_1.airport, letter_index=0, seed=11)   # information Alpha
    atis.wind_dir, atis.wind_kt, atis.gust_kt, atis.active_runway = 260, 8, None, "27"
    atis.altimeter = 29.92
    s = SessionState(level_id=LEVEL_1.id, radio=Radio(active_freq=GND, standby_freq=TWR),
                     atis=atis, phase=phase, position_text=LEVEL_1.start_position)
    return s


def tx(state, freq, text):
    r = handle_transmission(state, LEVEL_1, freq, text)
    print(f"\nPILOT [{freq}]: {text}\n"
          f"{(r['facility'] or '-').upper()}: {r['display_text'] or '(no reply)'}"
          f"\n  spoken: {r['spoken_text']}\n  phase: {state.phase.value}"
          f"  pending_readback: {bool(state.pending_readback)}  latency: {r['latency_ms']}")
    return r


INITIAL = ("Bad Brad Ground, Cessna One Two Three Four Five, at Bad Brad Aviation, "
           "VFR departure to the west, with information Alpha")


def test_taxi_clearance_and_correct_readback():
    s = new_state()
    r = tx(s, GND, INITIAL)
    spoken = r["spoken_text"].lower()
    assert r["respond"]
    assert spoken.startswith("cessna one two three four five, bad brad ground")
    assert "runway two seven" in spoken and "alpha" in spoken
    assert not any(c.isdigit() for c in r["spoken_text"])
    assert s.phase == Phase.TAXI_REQUESTED and s.pending_readback

    r = tx(s, GND, "Runway two seven, taxi via Alpha, Cessna One Two Three Four Five")
    assert r["respond"] is False
    assert s.phase == Phase.TAXIING and s.pending_readback is None


def test_roger_is_not_a_readback():
    s = new_state()
    tx(s, GND, INITIAL)
    r = tx(s, GND, "Roger, Cessna One Two Three Four Five")
    assert r["respond"]
    assert "read back" in r["spoken_text"].lower() or "runway two seven" in r["spoken_text"].lower()
    assert s.phase == Phase.TAXI_REQUESTED


def test_wrong_readback_gets_negative():
    s = new_state()
    tx(s, GND, INITIAL)
    r = tx(s, GND, "Runway niner, taxi via Alpha, Cessna One Two Three Four Five")
    assert r["respond"]
    assert "negative" in r["spoken_text"].lower()
    assert "runway two seven" in r["spoken_text"].lower()


def test_no_atis_letter_gets_wind_and_altimeter():
    s = new_state()
    r = tx(s, GND, "Bad Brad Ground, Cessna One Two Three Four Five, at Bad Brad Aviation, "
                   "ready to taxi, VFR to the west")
    spoken = r["spoken_text"].lower()
    assert "wind" in spoken and "altimeter" in spoken
    assert "two niner niner two" in spoken


def test_ready_for_departure_on_ground_freq_goes_to_tower():
    s = new_state(Phase.HOLDING_SHORT)
    s.contacted = ["ground"]
    s.position_text = "Holding short Runway 27 at Alpha"
    r = tx(s, GND, "Bad Brad Ground, Cessna Three Four Five, holding short runway two seven, "
                   "ready for departure")
    assert "contact tower one one eight point seven" in r["spoken_text"].lower()
    assert s.phase == Phase.HOLDING_SHORT


def test_tower_takeoff_clearance_runway_first():
    s = new_state(Phase.HOLDING_SHORT)
    s.contacted = ["ground"]
    s.position_text = "Holding short Runway 27 at Alpha"
    r = tx(s, TWR, "Bad Brad Tower, Cessna One Two Three Four Five, holding short runway "
                   "two seven, ready for departure, departing to the west")
    spoken = r["spoken_text"].lower()
    assert "bad brad tower" in spoken
    assert "cleared for takeoff" in spoken
    assert spoken.index("runway two seven") < spoken.index("cleared for takeoff")
    assert s.phase == Phase.CLEARED_FOR_TAKEOFF


def test_no_takeoff_clearance_while_still_taxiing():
    s = new_state(Phase.TAXIING)
    s.contacted = ["ground"]
    r = tx(s, TWR, "Bad Brad Tower, Cessna One Two Three Four Five, ready for departure "
                   "runway two seven")
    assert "cleared for takeoff" not in r["spoken_text"].lower()
    assert s.phase != Phase.CLEARED_FOR_TAKEOFF


def test_tower_sends_taxi_request_to_ground():
    s = new_state()
    r = tx(s, TWR, "Bad Brad Tower, Cessna One Two Three Four Five, at Bad Brad Aviation, "
                   "request taxi, with information Alpha")
    assert "ground" in r["spoken_text"].lower()
    assert s.phase == Phase.PARKED


def test_ground_always_assigns_the_atis_runway():
    s = new_state()   # ATIS says Runway 27
    r = tx(s, GND, "Bad Brad Ground, Cessna One Two Three Four Five, at Bad Brad Aviation, "
                   "VFR departure to the east, request runway niner, with information Alpha")
    spoken = r["spoken_text"].lower()
    assert "runway two seven" in spoken and "runway niner" not in spoken   # (altimeter may say niner)
    assert s.atis.active_runway == "27"


def test_spoken_call_is_cleaned_up_but_real_mistakes_stay():
    s = new_state()
    heard = "bad bread ground tesla one two three four five at bad brad aviation VFR departure to the west"
    r = handle_transmission(s, LEVEL_1, GND, heard, spoken=True)
    print("\nHEARD:", heard, "\nUNDERSTOOD:", r["pilot_transcript"])
    u = r["pilot_transcript"].lower()
    assert "cessna" in u and "bad brad ground" in u and "tesla" not in u
    assert "information" not in u                       # the ATIS letter was never said
    assert r.get("heard_as") == heard and s.history[0].text == r["pilot_transcript"]
    assert "ATIS letter" in s.call_scores["ground_taxi_request"].missing
    assert "full call sign" not in s.call_scores["ground_taxi_request"].missing


def test_short_call_sign_after_first_call_costs_nothing():
    s = new_state()
    tx(s, GND, INITIAL)
    tx(s, GND, "Runway two seven, taxi via Alpha, three four five")
    cs = s.call_scores["taxi_readback"]
    print("taxi_readback:", cs.missing, cs.errors)
    assert s.phase == Phase.TAXIING
    assert not any("call sign" in m.lower() for m in cs.missing)
    assert cs.errors == []
