"""The controller may only name the runway in use; speech-to-text call sign repair."""
import pytest
from fastapi.testclient import TestClient

from app.controller.engine import PatchRejected, runways_named, validate
from app.controller.schema import NewClearance
from app.levels import LEVEL_1, LEVEL_2
from app.main import SESSIONS, app
from app.stt.fixups import fix_transcript
from tests.test_state import _resp

client = TestClient(app)


def session(level_id="level-1", runway="27"):
    r = client.post("/api/session", json={"level_id": level_id, "seed": 2}).json()
    s = SESSIONS[r["state"]["session_id"]]
    s.atis.active_runway = runway
    return s


def test_runways_named():
    assert runways_named("Cessna 345, Runway 27, taxi via Alpha.") == {"27"}
    assert runways_named("cessna three four five, runway niner, taxi via alpha") == {"9"}
    assert runways_named("runway two seven, hold short of runway one eight") == {"27", "18"}
    assert runways_named("fly runway heading, runway two seven cleared for takeoff") == {"27"}
    assert runways_named("Runway 09") == {"9"}


def test_controller_cannot_assign_a_runway_that_is_not_in_use():
    s = session(runway="27")
    bad = _resp(phase="TAXI_REQUESTED", spoken="Cessna One Two Three Four Five, runway niner, "
                                                "taxi via Alpha.")
    with pytest.raises(PatchRejected, match="active runway is 27"):
        validate(bad, s, "ground", LEVEL_1)
    # The clearance field alone also counts.
    hidden = _resp(phase="TAXI_REQUESTED", spoken="Cessna One Two Three Four Five, taxi via Alpha.")
    hidden.state_patch.new_clearance = NewClearance(type="taxi", runway="9", route=["Alpha"],
                                                    hold_short=[], requires_readback=True, text="")
    with pytest.raises(PatchRejected):
        validate(hidden, s, "ground", LEVEL_1)
    ok = _resp(phase="TAXI_REQUESTED", spoken="Cessna One Two Three Four Five, runway two seven, "
                                               "taxi via Alpha.")
    validate(ok, s, "ground", LEVEL_1)


def test_runway_9_day_allows_9_only():
    s = session(runway="9")
    validate(_resp(spoken="Cessna One Two Three Four Five, runway niner, taxi via Alpha."),
             s, "ground", LEVEL_1)
    with pytest.raises(PatchRejected):
        validate(_resp(spoken="Cessna One Two Three Four Five, runway two seven, taxi via Alpha."),
                 s, "ground", LEVEL_1)


def test_crossing_runway_may_be_named_in_level_2():
    s = session("level-2", runway="27")
    validate(_resp(spoken="Cessna One Two Three Four Five, runway two seven, taxi via Alpha, "
                          "hold short of runway one eight."), s, "ground", LEVEL_2)
    with pytest.raises(PatchRejected):
        validate(_resp(spoken="Cessna One Two Three Four Five, runway niner, taxi via Alpha."),
                 s, "ground", LEVEL_2)


@pytest.mark.parametrize("heard, fixed", [
    ("Bad Brad Ground, Tesla 12345 at Bad Brad Aviation", "Bad Brad Ground, Cessna 12345 at Bad Brad Aviation"),
    ("bad bread ground sesna one two three four five", "Bad Brad ground Cessna one two three four five"),
    ("Siena 345 cross runway 18", "Cessna 345 cross runway 18"),
    ("Jessner one two three four five", "Cessna one two three four five"),
    ("says na 12345", "Cessna 12345"),
    ("Sienna November 12345", "Cessna November 12345"),
    ("Sessna345 ready", "Cessna 345 ready"),
])
def test_cessna_is_repaired(heard, fixed):
    assert fix_transcript(heard, "Cessna") == fixed


@pytest.mark.parametrize("text", [
    "Runway 27, taxi via Alpha, Cessna 12345",
    "with information Alpha", "squawk 1200", "altimeter 2992", "contact tower 118.7",
    "ready for departure 345", "hold short of runway one eight",
])
def test_good_text_is_left_alone(text):
    assert fix_transcript(text, "Cessna") == text


def test_spoken_calls_are_fixed_typed_calls_are_not(monkeypatch):
    import app.main as main
    seen = []
    monkeypatch.setattr(main, "handle_transmission",
                        lambda state, level, freq, text, spoken=False: seen.append(text) or {"latency_ms": {}})
    s = session()
    base = {"session_id": s.session_id, "active_freq": "121.9", "want_audio": "false",
            "text": "Bad Brad Ground, Tesla 12345, request taxi"}
    client.post("/api/transmit", data={**base, "source": "speech"})
    client.post("/api/transmit", data=base)
    assert seen == ["Bad Brad Ground, Cessna 12345, request taxi",
                    "Bad Brad Ground, Tesla 12345, request taxi"]


def test_understood_text_guard():
    from app.controller.engine import _understood
    assert _understood("bad bread ground tesla 12345 taxi via alfa",
                       "Bad Brad Ground, Cessna 12345, taxi via Alpha") == \
        "Bad Brad Ground, Cessna 12345, taxi via Alpha"
    # Never let it change the runway the pilot said, or pad the call.
    assert _understood("runway 9 taxi via alpha", "Runway 27, taxi via Alpha") == "runway 9 taxi via alpha"
    assert _understood("cessna 345", "Cessna 345 " + "with information Alpha " * 5) == "cessna 345"
    assert _understood("cessna 345", "") == "cessna 345"


@pytest.mark.parametrize("heard, fixed", [
    ("Runway 27, taxi via Alpha, holds short of runway 18, Cessna 12345",
     "Runway 27, taxi via Alpha, hold short of runway 18, Cessna 12345"),
    ("hold shirt runway one eight", "hold short runway one eight"),
    ("Whole short of runway 18", "hold short of runway 18"),
    ("runway 18 Cessna 12345", "runway 18 Cessna 12345"),           # numbers are never eaten
    ("holding short runway 18", "holding short runway 18"),         # a position report: kept
])
def test_hold_short_mishearings(heard, fixed):
    assert fix_transcript(heard, "Cessna") == fixed


def test_holds_short_counts_for_the_grade():
    from app.call_checks import fix_grading
    from app.levels import LEVEL_2
    s = session("level-2")
    missing, _ = fix_grading(["runway", "hold short instruction", "call sign"], ["hold short instruction"], [],
                             "Runway 27, taxi via Alpha, holds short of runway 18, Cessna 12345",
                             "taxi_readback", s, LEVEL_2)
    assert missing == []


@pytest.mark.parametrize("heard, fixed", [
    ("runway 27 taxi via Alpha hold short runway 18 Cessna 12345",
     "runway 27 taxi via Alpha hold short runway 18 Cessna 12345"),
    ("hold short runway 18 Tesla 12345", "hold short runway 18 Cessna 12345"),
    ("hold short runway eighteen Cessna 345", "hold short runway 18 Cessna 345"),
    ("runway twenty seven taxi via Alpha", "runway 27 taxi via Alpha"),
    ("hold short runway 1 8 Cessna 345", "hold short runway 1 8 Cessna 345"),
])
def test_runway_numbers_are_never_lost(heard, fixed):
    assert fix_transcript(heard, "Cessna") == fixed


def test_a_repair_that_would_drop_a_number_is_refused(monkeypatch):
    import app.stt.fixups as fx
    # Pretend a bad rule eats numbers: the original text must come back untouched.
    monkeypatch.setattr(fx, "HOLD_SHORT_HEARD", __import__("re").compile(r"runway \d+"))
    assert fx.fix_transcript("hold short runway 18 Cessna 345", "Cessna") == \
        "hold short runway 18 Cessna 345"


def test_eighteen_counts_as_one_eight_for_the_grade():
    from app.call_checks import fix_grading
    from app.levels import LEVEL_2
    s = session("level-2")
    missing, _ = fix_grading(["hold short instruction"], [], [],
                             "taxi via Alpha, hold short runway eighteen, Cessna 345",
                             "taxi_readback", s, LEVEL_2)
    assert missing == []


def test_cleaned_up_call_may_not_drop_numbers():
    from app.controller.engine import _understood
    heard = "hold short one eight Cessna one two three four five"
    assert _understood(heard, "Hold short, Cessna 12345") == heard
    assert _understood(heard, "Hold short 18, Cessna 12345") == "Hold short 18, Cessna 12345"
