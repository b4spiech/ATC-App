from fastapi.testclient import TestClient

from app.controller.engine import PatchRejected, validate
from app.controller.schema import (ControllerResponse, Grading, Instructor, ReadbackEval,
                                   ScoreDelta, StatePatch)
from app.main import app
from app.state import Phase, can_transition

client = TestClient(app)


def test_transitions():
    assert can_transition(Phase.PARKED, Phase.TAXI_REQUESTED)
    assert can_transition(Phase.PARKED, Phase.PARKED)
    assert not can_transition(Phase.PARKED, Phase.CLEARED_TO_LAND)
    assert not can_transition(Phase.TAXIING, Phase.CLEARED_FOR_TAKEOFF)
    assert can_transition(Phase.HOLDING_SHORT, Phase.CLEARED_FOR_TAKEOFF)


def _resp(phase=None, respond=True, spoken="Cessna One Two Three Four Five, say again.",
          rb_required=False, rb_correct=True):
    return ControllerResponse(
        pilot_understood="", respond=respond, facility="ground", spoken_text=spoken, display_text=spoken,
        state_patch=StatePatch(phase=phase, position_text=None, controlling_facility=None,
                               new_clearance=None, callsign_abbreviated=None),
        readback_eval=ReadbackEval(required=rb_required, items_expected=[], items_heard=[],
                                   items_missing=[], correct=rb_correct),
        grading=Grading(call_type="other", elements_expected=[], elements_missing=[], errors=[]),
        instructor=Instructor(summary="", went_well=[], fix=[], example_call="", next_hint="",
                              score_delta=ScoreDelta(phraseology=0, readback=0, situational=0)),
    )


def _session():
    return client.post("/api/session", json={"level_id": "level-1", "seed": 3}).json()["state"]


def test_validate_rejects_illegal_jump():
    from app.main import SESSIONS
    state = SESSIONS[_session()["session_id"]]
    try:
        validate(_resp(phase="CLEARED_TO_LAND"), state, "ground")
        assert False, "should reject"
    except PatchRejected:
        pass
    try:
        validate(_resp(respond=False, spoken="", rb_required=True, rb_correct=False), state, "ground")
        assert False, "missing readback must be answered"
    except PatchRejected:
        pass
    validate(_resp(phase="TAXI_REQUESTED"), state, "ground")


def test_session_and_next_button():
    s = _session()
    assert s["phase"] == "PARKED"
    assert s["callsign_full"] == "Cessna One Two Three Four Five"
    r = client.post("/api/next", json={"session_id": s["session_id"]}).json()
    assert r["moved"] is False                      # can't taxi without a clearance


def test_bad_tail_number():
    r = client.post("/api/session", json={"tail_number": "N12I45"})
    assert r.status_code == 400


def test_atis_and_unused_frequency_get_no_reply():
    s = _session()
    for freq in ["127.65", "122.8"]:
        r = client.post("/api/transmit", data={"session_id": s["session_id"], "active_freq": freq,
                                               "text": "Bad Brad Ground, Cessna 12345, ready to taxi"})
        body = r.json()
        assert body["respond"] is False
        assert body["instructor"]["summary"]


def test_controller_cannot_move_airplane_into_the_air():
    from app.controller.engine import apply
    from app.levels import LEVEL_1
    from app.main import SESSIONS
    state = SESSIONS[_session()["session_id"]]
    state.phase = Phase.CLEARED_FOR_TAKEOFF
    apply(_resp(phase="DEPARTING", respond=False, spoken=""), state, "tower", LEVEL_1)
    assert state.phase == Phase.CLEARED_FOR_TAKEOFF
