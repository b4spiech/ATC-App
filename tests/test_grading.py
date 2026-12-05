from fastapi.testclient import TestClient

from app.grading import compute_grade
from app.levels import LEVEL_1
from app.main import SESSIONS, app
from app.state import CallScore, Deduction, Phase

client = TestClient(app)


def new_session(seed=5):
    r = client.post("/api/session", json={"level_id": "level-1", "seed": seed}).json()
    return SESSIONS[r["state"]["session_id"]]


def perfect(state):
    state.atis_listened = True
    for item in LEVEL_1.rubric:
        if item.kind == "call":
            state.call_scores[item.id] = CallScore(call_type=item.id, expected=["a", "b"])


def test_perfect_flight_passes():
    s = new_session()
    perfect(s)
    g = compute_grade(s, LEVEL_1)
    assert g["percent"] == 100 and g["passed"]


def test_one_missing_item_fails_95_bar():
    s = new_session()
    perfect(s)
    s.call_scores["ground_taxi_request"] = CallScore(
        call_type="ground_taxi_request", expected=["facility name", "full call sign", "location",
                                                   "request or intentions", "ATIS letter"],
        missing=["ATIS letter"])
    g = compute_grade(s, LEVEL_1)
    assert g["percent"] == 95 and g["passed"]          # exactly 95% still passes
    s.deductions.append(Deduction(reason="wrong frequency", points=-3))
    assert not compute_grade(s, LEVEL_1)["passed"]


def test_missed_call_and_checklist():
    s = new_session()
    perfect(s)
    del s.call_scores["takeoff_readback"]
    s.checklist_misses.append("transponder")
    g = compute_grade(s, LEVEL_1)
    assert g["percent"] == 80 and not g["passed"]


def test_atis_letter_is_random():
    letters = {client.post("/api/session", json={"seed": i}).json()["state"]["atis"]["letter"]
               for i in range(12)}
    assert len(letters) > 3


def test_instruments_and_checklist_block_next():
    s = new_session(seed=8)
    sid = s.session_id
    assert s.instruments.xpdr_mode == "STBY"
    assert abs(s.instruments.altimeter - s.atis.altimeter) > 0.04   # starts wrong
    s.phase = Phase.RUNUP
    r = client.post("/api/next", json={"session_id": sid}).json()
    assert r["moved"] is False and "altimeter" in r["message"]
    assert "altimeter" in s.checklist_misses
    bad = client.post("/api/instruments", json={"session_id": sid, "altimeter": 29.9,
                                                "xpdr_code": "1290", "xpdr_mode": "ALT"})
    assert bad.status_code == 400                                     # 9 isn't a squawk digit
    client.post("/api/instruments", json={"session_id": sid, "altimeter": s.atis.altimeter,
                                          "xpdr_code": "1200", "xpdr_mode": "ALT"})
    assert client.post("/api/next", json={"session_id": sid}).json()["moved"] is True


def test_takeoff_completes_level_with_grade():
    s = new_session(seed=9)
    perfect(s)
    s.instruments.altimeter, s.instruments.xpdr_code = s.atis.altimeter, "1200"
    s.instruments.xpdr_mode = "ALT"
    s.phase = Phase.CLEARED_FOR_TAKEOFF
    r = client.post("/api/next", json={"session_id": s.session_id}).json()
    assert r["state"]["complete"] and r["state"]["grade"]["percent"] == 100


def test_atis_listen_only_counts_before_first_call():
    s = new_session()
    s.contacted = ["ground"]
    client.post("/api/atis_listened", json={"session_id": s.session_id})
    assert s.atis_listened is False
    s2 = new_session()
    client.post("/api/atis_listened", json={"session_id": s2.session_id})
    assert s2.atis_listened is True


def test_audio_upload_uses_stt(monkeypatch):
    import app.main as main

    class FakeSTT:
        def transcribe(self, audio, filename, mime, prompt, keywords):
            assert audio == b"fake-audio" and "Bad Brad Ground" in keywords
            return ""   # silence -> controller "say again" without calling the AI

    monkeypatch.setattr(main, "get_stt", lambda: FakeSTT())
    s = new_session()
    r = client.post("/api/transmit", data={"session_id": s.session_id, "active_freq": "121.9"},
                    files={"audio": ("ptt.webm", b"fake-audio", "audio/webm")}).json()
    assert r["respond"] and "say again" in r["spoken_text"]
    assert "stt" in r["latency_ms"]


def test_audio_without_stt_is_rejected(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "get_stt", lambda: None)
    s = new_session()
    r = client.post("/api/transmit", data={"session_id": s.session_id, "active_freq": "121.9"},
                    files={"audio": ("ptt.webm", b"x", "audio/webm")})
    assert r.status_code == 400


def test_exact_checks_override_ai_mistakes():
    from app.call_checks import fix_grading
    s = new_session()
    s.atis.letter, s.atis.active_runway = "Sierra", "27"
    text = ("Bad Brad Tower, Cessna One Two Three Four Five, holding short runway two seven, "
            "ready for departure, departing to the west")
    missing, errors = fix_grading(
        ["facility name", "full call sign", "position (holding short runway X)",
         "ready for departure", "intentions (direction or closed traffic)"],
        ["facility name"], ["Did not say the facility name"], text,
        "tower_departure_request", s, LEVEL_1)
    assert missing == [] and errors == []
    # digits from speech-to-text count too, and a wrong letter is caught
    missing, _ = fix_grading(["facility name", "full call sign", "ATIS letter"], [], [],
                             "Bad Brad Ground, Cessna 12345, at the FBO, information Romeo",
                             "ground_taxi_request", s, LEVEL_1)
    assert missing == ["ATIS letter"]
