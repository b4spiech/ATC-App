import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


@pytest.fixture
def settings(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "app_passcode", "badbrad1")
    monkeypatch.setattr(s, "railway_environment", "")
    return s


def test_requires_password(settings):
    c = TestClient(app)
    assert c.get("/healthz").status_code == 200
    r = c.get("/dev", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"
    assert c.get("/api/levels").status_code == 401


def test_wrong_then_right_password(settings):
    c = TestClient(app)
    assert c.post("/login", data={"password": "nope"}).status_code == 401
    r = c.post("/login", data={"password": "badbrad1"}, follow_redirects=False)
    assert r.status_code == 303
    assert c.get("/api/levels").status_code == 200


def test_railway_without_passcode_is_closed(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "app_passcode", "")
    monkeypatch.setattr(s, "railway_environment", "production")
    assert TestClient(app).get("/api/levels").status_code == 503
