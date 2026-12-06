"""Level 3: closed traffic, position reports, landing clearance, exit instruction."""
from fastapi.testclient import TestClient

from app.controller.engine import PatchRejected, apply, validate
from app.grading import compute_grade
from app.levels import LEVEL_3, LEVELS
from app.main import SESSIONS, app
from app.state import CallScore, Phase
from tests.test_state import _resp

client = TestClient(app)


def new_session(seed=6):
    r = client.post("/api/session", json={"level_id": "level-3", "seed": seed}).json()
    return SESSIONS[r["state"]["session_id"]]


def next_(s):
    return client.post("/api/next", json={"session_id": s.session_id, "want_audio": False}).json()


def test_level_3_setup():
    s = new_session()
    assert LEVELS["level-3"].requires == "level-2"
    assert sum(r.points for r in LEVEL_3.rubric) == 100
    assert s.phase == Phase.HOLDING_SHORT and s.radio.active_freq == "127.65"
    assert all(new_session(i).atis.active_runway == "27" for i in range(20))
    assert not next_(s)["moved"]                          # needs a takeoff clearance


def test_fly_the_pattern_and_land():
    s = new_session()
    client.post("/api/instruments", json={"session_id": s.session_id, "altimeter": s.atis.altimeter,
                                          "xpdr_code": "1200", "xpdr_mode": "ALT"})
    s.radio.active_freq = "118.7"
    s.phase = Phase.CLEARED_FOR_TAKEOFF
    for want in (Phase.DEPARTING, Phase.CLOSED_TRAFFIC, Phase.DOWNWIND, Phase.BASE, Phase.FINAL):
        assert next_(s)["moved"] and s.phase == want
    r = next_(s)                                          # no landing clearance: can't land
    assert not r["moved"] and "landing clearance" in r["message"].lower()

    s.cleared_to_land = True
    r = next_(s)
    assert r["moved"] and s.phase == Phase.LANDED_ROLLOUT
    b = r["broadcast"]                                    # Tower's exit instruction
    assert b["facility"] == "tower" and "turn right at the end" in b["spoken_text"]
    assert "ground point niner" in b["spoken_text"] and not any(c.isdigit() for c in b["spoken_text"])
    assert s.clearances[-1].type == "frequency_change"

    r = next_(s)
    assert r["moved"] and s.phase == Phase.EXITED_RUNWAY and s.complete and s.grade


def test_exit_instruction_missed_on_wrong_frequency():
    s = new_session()
    s.phase, s.cleared_to_land, s.radio.active_freq = Phase.FINAL, True, "121.9"
    r = next_(s)
    assert r["moved"] and r["broadcast"] is None and "missed it" in s.transcript[-1].text


def test_landing_clearance_is_a_flag_not_a_move():
    s = new_session()
    s.phase = Phase.DOWNWIND
    apply(_resp(phase="CLEARED_TO_LAND"), s, "tower", LEVEL_3)
    assert s.phase == Phase.DOWNWIND and s.cleared_to_land
    # The controller can't fly the airplane around the pattern.
    s2 = new_session()
    s2.phase = Phase.DOWNWIND
    apply(_resp(phase="BASE"), s2, "tower", LEVEL_3)
    assert s2.phase == Phase.DOWNWIND and not s2.cleared_to_land


def test_only_tower_clears_to_land_and_only_in_the_pattern():
    s = new_session()
    s.phase = Phase.DOWNWIND
    try:
        validate(_resp(phase="CLEARED_TO_LAND"), s, "ground", LEVEL_3)
        assert False
    except PatchRejected:
        pass
    s.phase = Phase.DEPARTING
    try:
        validate(_resp(phase="CLEARED_TO_LAND"), s, "tower", LEVEL_3)
        assert False
    except PatchRejected:
        pass


def test_level_3_grade():
    s = new_session()
    s.atis_listened = True
    for item in LEVEL_3.rubric:
        if item.kind == "call":
            s.call_scores[item.id] = CallScore(call_type=item.id, expected=["a"])
    g = compute_grade(s, LEVEL_3)
    assert g["percent"] == 100 and g["passed"] and g["next_level_id"] is None
    del s.call_scores["base_report"]
    assert compute_grade(s, LEVEL_3)["percent"] == 90


def test_position_checks():
    from app.call_checks import fix_grading
    s = new_session()
    exp = ["call sign", "position (midfield left downwind)", "intentions (full stop or touch-and-go)"]
    missing, _ = fix_grading(exp, ["intentions (full stop or touch-and-go)"], [],
                             "Cessna 345, midfield left downwind", "downwind_report", s, LEVEL_3)
    assert missing == ["intentions (full stop or touch-and-go)"]
    missing, _ = fix_grading(["call sign", "position (left base)"], [], [],
                             "Cessna 345 turning final", "base_report", s, LEVEL_3)
    assert missing == ["position (left base)"]


def test_server_notices_controller_abbreviated_call_sign():
    s = new_session()
    s.phase = Phase.DOWNWIND
    r = _resp(spoken="Cessna Three Four Five, report base.")
    r.display_text = "Cessna 345, report base."
    apply(r, s, "tower", LEVEL_3)
    assert s.callsign_abbreviated
    s2 = new_session()
    r2 = _resp(spoken="Cessna One Two Three Four Five, report base.")
    r2.display_text = "Cessna 12345, report base."
    apply(r2, s2, "tower", LEVEL_3)
    assert not s2.callsign_abbreviated
