"""Level 2: runway crossing (hold short, cross clearance) and the ATIS update before takeoff."""
from fastapi.testclient import TestClient

from app.atis import choose_runway, generate_atis, updated_atis
from app.call_checks import fix_grading
from app.controller.engine import apply
from app.controller.schema import NewClearance
from app.grading import compute_grade
from app.levels import LEVEL_1, LEVEL_2, LEVELS
from app.main import SESSIONS, app
from app.state import Clearance, Phase
from tests.test_state import _resp

client = TestClient(app)
A2 = LEVEL_2.airport


def new_session(seed=4):
    r = client.post("/api/session", json={"level_id": "level-2", "seed": seed}).json()
    return SESSIONS[r["state"]["session_id"]]


def set_instruments(s, altimeter):
    client.post("/api/instruments", json={"session_id": s.session_id, "altimeter": altimeter,
                                          "xpdr_code": "1200", "xpdr_mode": "ALT"})


def next_(s):
    return client.post("/api/next", json={"session_id": s.session_id, "want_audio": False}).json()


def test_level_2_is_registered_and_needs_level_1():
    assert LEVELS["level-2"].requires == "level-1"
    assert sum(r.points for r in LEVEL_2.rubric) == 100
    assert sum(r.points for r in LEVEL_1.rubric) == 100
    assert A2.runway_ends() == ["9", "27", "18", "36"]
    lv = {x["id"]: x for x in client.get("/api/levels").json()}
    assert lv["level-2"]["requires"] == "level-1"


def test_level_2_wind_always_makes_runway_27_active():
    for seed in range(30):
        assert new_session(seed).atis.active_runway == "27"


def test_crosswind_rule_picks_runway_18_36_only_when_needed():
    assert choose_runway(A2, 260, 10) == "27"
    assert choose_runway(A2, 0, 2) == "27"           # calm
    assert choose_runway(A2, 320, 15) == "27"        # 50° off: 11.5 kt crosswind, OK
    assert choose_runway(A2, 330, 15) == "36"        # 60° off: 13 kt crosswind -> runway 36
    assert choose_runway(A2, 190, 20) == "18"
    assert choose_runway(LEVEL_1.airport, 190, 20) == "27"   # Level 1 only has one runway


def test_next_stops_at_crossing_runway_until_cleared():
    s = new_session()
    s.phase = Phase.TAXIING
    r = next_(s)
    assert r["moved"] and s.phase == Phase.HOLDING_SHORT_CROSSING
    assert s.crossing_runway == "18/36" and "Runway 18" in r["message"]
    r = next_(s)                                     # can't press on without a clearance
    assert not r["moved"] and "Runway 18" in r["message"]


def test_controller_cannot_move_plane_across_without_readback():
    s = new_session()
    s.phase, s.crossing_runway = Phase.HOLDING_SHORT_CROSSING, "18/36"
    # The AI tries to set TAXIING while issuing the crossing clearance: ignored.
    resp = _resp(phase="TAXIING")
    resp.state_patch.new_clearance = NewClearance(
        type="crossing", runway="18", route=["Alpha"], hold_short=[], requires_readback=False,
        text="Cross Runway 18, continue taxi via Alpha.")
    apply(resp, s, "ground", LEVEL_2)
    assert s.phase == Phase.HOLDING_SHORT_CROSSING
    assert s.pending_readback and s.pending_readback.requires_readback   # forced on

    # Correct readback -> the server lets the airplane cross.
    apply(_resp(respond=False, spoken="", rb_required=True, rb_correct=True), s, "ground", LEVEL_2)
    assert s.phase == Phase.TAXIING and s.crossings_done == ["18/36"]
    assert s.crossing_runway is None and "Crossed Runway 18" in s.position_text
    assert next_(s)["moved"] and s.phase == Phase.RUNUP


def test_taxi_readback_does_not_count_as_crossing():
    s = new_session()
    s.phase = Phase.TAXI_REQUESTED
    s.pending_readback = Clearance(type="taxi", runway="27", route=["Alpha"], hold_short=["18"],
                                   text="Runway 27, taxi via Alpha, hold short of Runway 18.",
                                   requires_readback=True)
    apply(_resp(phase="TAXIING", respond=False, spoken="", rb_required=True), s, "ground", LEVEL_2)
    assert s.phase == Phase.TAXIING and s.crossings_done == []


def test_atis_changes_at_runup_and_altimeter_must_be_reset():
    s = new_session(seed=12)
    old = s.atis.model_copy()
    set_instruments(s, old.altimeter)                # set for the OLD ATIS
    s.phase, s.crossings_done = Phase.TAXIING, ["18/36"]
    s.radio.active_freq = "121.9"
    r = next_(s)
    assert r["moved"] and s.phase == Phase.RUNUP
    assert s.atis.letter != old.letter and s.old_atis_letters == [old.letter]
    assert 0.03 - 1e-9 <= abs(s.atis.altimeter - old.altimeter) <= 0.08 + 1e-9
    assert s.atis.active_runway == old.active_runway
    b = r["broadcast"]
    assert b["facility"] == "ground" and f"information {s.atis.letter} now current" in b["spoken_text"]
    assert not any(ch.isdigit() for ch in b["spoken_text"])
    assert "now current" in s.transcript[-1].text

    r = next_(s)                                     # old altimeter -> blocked
    assert not r["moved"] and "altimeter" in r["message"]
    assert "altimeter" in s.checklist_misses
    set_instruments(s, s.atis.altimeter)
    assert next_(s)["moved"] and s.phase == Phase.HOLDING_SHORT
    assert len(s.old_atis_letters) == 1              # only one update per lesson


def test_atis_update_missed_when_not_on_a_controller_frequency():
    s = new_session(seed=13)
    s.phase, s.crossings_done = Phase.TAXIING, ["18/36"]
    s.radio.active_freq = "127.65"
    r = next_(s)
    assert r["broadcast"] is None and s.atis_updated


def test_updated_atis_next_letter_and_wraps():
    a = generate_atis(A2, letter_index=25, seed=1, wind_dirs=[270])
    b = updated_atis(A2, a, seed=2)
    assert (a.letter, b.letter) == ("Zulu", "Alpha")
    assert f"information {b.letter}" in b.spoken and b.altimeter != a.altimeter


def test_exact_checks_for_hold_short_and_crossing():
    s = new_session()
    exp = ["runway", "taxi route", "hold short instruction", "call sign"]
    missing, _ = fix_grading(exp, [], [], "Runway 27, taxi via Alpha, Cessna 12345",
                             "taxi_readback", s, LEVEL_2)
    assert missing == ["hold short instruction"]
    missing, _ = fix_grading(exp, ["hold short instruction"], [],
                             "Runway two seven, taxi via Alpha, hold short of runway one eight, "
                             "Cessna One Two Three Four Five", "taxi_readback", s, LEVEL_2)
    assert missing == []
    exp = ["cross runway X", "call sign"]
    missing, _ = fix_grading(exp, [], [], "Continue via Alpha, Cessna 345",
                             "crossing_readback", s, LEVEL_2)
    assert missing == ["cross runway X"]
    missing, _ = fix_grading(exp, [], [], "Cross runway 18, Cessna 345",
                             "crossing_readback", s, LEVEL_2)
    assert missing == []


def test_level_2_grade_and_passing_unlocks_level_3():
    s = new_session()
    s.atis_listened = True
    from app.state import CallScore
    for item in LEVEL_2.rubric:
        if item.kind == "call":
            s.call_scores[item.id] = CallScore(call_type=item.id, expected=["a"])
    g = compute_grade(s, LEVEL_2)
    assert g["percent"] == 100 and g["next_level_id"] == "level-3"
    assert compute_grade(s, LEVEL_1)["next_level_id"] == "level-2"
