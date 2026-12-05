import pytest

from app.config import get_settings


@pytest.fixture(autouse=True)
def no_password_gate(monkeypatch):
    """Most tests skip the password gate; test_auth.py turns it back on."""
    s = get_settings()
    monkeypatch.setattr(s, "app_passcode", "")
    monkeypatch.setattr(s, "railway_environment", "")
