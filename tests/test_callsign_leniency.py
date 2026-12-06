"""Only the first call of the flight needs the full call sign; after that any recognizable
form counts, and call-sign style is never an error."""
import pytest
from fastapi.testclient import TestClient

from app.call_checks import fix_grading
from app.levels import LEVEL_1
from app.main import SESSIONS, app

client = TestClient(app)


def session(tail="N12345", actype="Cessna"):
    r = client.post("/api/session", json={"level_id": "level-1", "seed": 1, "tail_number": tail,
                                          "aircraft_type": actype}).json()
    return SESSIONS[r["state"]["session_id"]]


@pytest.mark.parametrize("text", [
    "Runway 27, taxi via Alpha, 345", "Runway 27, taxi via Alpha, 12345",
    "Runway 27, taxi via Alpha, November 12345", "Runway two seven taxi via alpha three four five",
    "Runway 27, taxi via Alpha, Cessna 345",
])
def test_any_call_sign_counts_after_the_first_call(text):
    s = session()
    missing, _ = fix_grading(["runway", "call sign"], ["call sign"], [], text, "taxi_readback",
                             s, LEVEL_1, initial=False)
    assert missing == []


def test_full_call_sign_needed_only_on_the_first_call():
    s = session()
    text = "Bad Brad Tower, 345, holding short runway 27, ready for departure"
    first, _ = fix_grading(["full call sign"], [], [], text, "tower_departure_request", s, LEVEL_1, initial=True)
    later, _ = fix_grading(["full call sign"], [], [], text, "tower_departure_request", s, LEVEL_1, initial=False)
    assert first == ["full call sign"] and later == []


def test_call_sign_style_is_not_an_error_after_the_first_call():
    s = session()
    errors = ["Abbreviated the call sign before the controller did",
              "Left out 'Cessna' from the call sign", "Said November instead of the aircraft type",
              "Read back runway 9 instead of runway 27"]
    _, first = fix_grading([], [], errors, "x", "taxi_readback", s, LEVEL_1, initial=True)
    _, later = fix_grading([], [], errors, "x", "taxi_readback", s, LEVEL_1, initial=False)
    assert len(first) == 3       # ("left out ..." is an omission: scored as missing, not an error)
    assert later == ["Read back runway 9 instead of runway 27"]     # real mistakes still count


def test_letters_in_tail_number():
    s = session("N734BK", "Piper")
    for text in ["Four Bravo Kilo", "Seven Three Four Bravo Kilo", "Piper Four Bravo Kilo"]:
        missing, _ = fix_grading(["call sign"], [], [], f"Cleared to land, {text}", "landing_readback",
                                 s, LEVEL_1, initial=False)
        assert missing == [], text
    missing, _ = fix_grading(["call sign"], [], [], "Cleared to land", "landing_readback",
                             s, LEVEL_1, initial=False)
    assert missing == ["call sign"]                                    # saying none still counts
