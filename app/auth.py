"""Simple password gate (APP_PASSCODE) so strangers can't spend the API credits.

After the right password, the browser gets a signed cookie that lasts 30 days.
"""
import hashlib
import hmac
import time
from collections import deque

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from itsdangerous import BadSignature, URLSafeTimedSerializer

from app.config import get_settings

COOKIE = "bbt_auth"
MAX_AGE = 30 * 24 * 3600
OPEN_PATHS = {"/healthz", "/login"}
LOGIN_ATTEMPTS: dict[str, deque] = {}


def _serializer() -> URLSafeTimedSerializer:
    s = get_settings()
    secret = s.session_secret or hashlib.sha256(
        f"bbt|{s.app_passcode}|{s.anthropic_api_key}".encode()).hexdigest()
    return URLSafeTimedSerializer(secret, salt="bbt-login")


def is_logged_in(request: Request) -> bool:
    token = request.cookies.get(COOKIE)
    if not token:
        return False
    try:
        _serializer().loads(token, max_age=MAX_AGE)
        return True
    except BadSignature:
        return False


async def gate(request: Request, call_next):
    s = get_settings()
    path = request.url.path
    if path in OPEN_PATHS:
        return await call_next(request)
    if not s.app_passcode:
        if s.railway_environment:
            # Deployed with no password: refuse rather than be open to the internet.
            return JSONResponse({"detail": "APP_PASSCODE is not set on the server."}, 503)
        return await call_next(request)
    if is_logged_in(request):
        return await call_next(request)
    if path.startswith("/api/"):
        return JSONResponse({"detail": "Please log in."}, 401)
    return RedirectResponse("/login", 303)


LOGIN_HTML = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Bad Brad Tower</title>
<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0e1215;
color:#dfe6ea;font:16px system-ui,sans-serif}form{background:#171d22;border:1px solid #2a333b;
border-radius:10px;padding:28px;width:300px}h1{margin:0 0 4px;font-size:22px}h1 span{color:#ffb547}
p{color:#8a979f;margin:0 0 18px;font-size:14px}input,button{width:100%;box-sizing:border-box;font:inherit;
padding:10px;border-radius:6px;border:1px solid #2a333b;background:#0b0f12;color:#dfe6ea;margin-top:8px}
button{background:#1c4a33;border-color:#2a7a52;cursor:pointer}.err{color:#ff5c5c;font-size:14px}</style>
</head><body><form method="post" action="/login"><h1>BAD BRAD <span>TOWER</span></h1>
<p>ATC radio trainer</p>__ERR__<input type="password" name="password" placeholder="Password"
autofocus autocomplete="current-password"><button>Enter</button></form></body></html>"""


def login_page(error: str = "") -> HTMLResponse:
    err = f'<div class="err">{error}</div>' if error else ""
    return HTMLResponse(LOGIN_HTML.replace("__ERR__", err), status_code=401 if error else 200)


def check_login(request: Request, password: str):
    ip = request.client.host if request.client else "?"
    q = LOGIN_ATTEMPTS.setdefault(ip, deque())
    now = time.time()
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= 10:
        return login_page("Too many tries. Wait a minute.")
    q.append(now)
    expected = get_settings().app_passcode
    if not expected or not hmac.compare_digest(password.encode(), expected.encode()):
        return login_page("Wrong password.")
    resp = RedirectResponse("/", 303)
    https = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    resp.set_cookie(COOKIE, _serializer().dumps("ok"), max_age=MAX_AGE, httponly=True,
                    secure=https, samesite="lax")
    return resp
