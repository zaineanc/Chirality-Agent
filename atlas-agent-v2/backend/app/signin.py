"""The real sign-in's session and gate (ATLAS_SIGN_IN=passwords; the people: backend/app/users.py).

After a right password the browser keeps a signed cookie (HttpOnly, SameSite=Lax, Secure over HTTPS) holding the
email, the person's `session` count and when it runs out (SESSION_DAYS). The signature is an HMAC with the server's
secret: ATLAS_SECRET when set, else a random one made once in data/session_secret. Nothing else is stored server-side.

The gate (Gate, added in server.py) stands in front of every request: the built app's own files (the front page, its
scripts, images) and /auth/session, /auth/login, /auth/logout are open; everything else needs a valid cookie for a
person still on the list and in date (else 401, or 403 with the "access expired" line). It puts the account on the
request (request.state.account), the only place routes/auth.py reads it from: the X-Atlas-Account header the demo
sign-in uses is ignored, so nobody can name another account.

Wrong passwords: after MAX_TRIES for one email within LOCK_SECONDS, sign-in is refused (429) for
LOCK_SECONDS, even with the right password.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time

from ..core.config import DATA_DIR

COOKIE = "atlas_session"
SESSION_DAYS = 7
SECRET_FILE = os.path.join(DATA_DIR, "session_secret")
MAX_TRIES = 5
LOCK_SECONDS = 15 * 60
CONTACT = os.getenv("ATLAS_CONTACT_EMAIL", "marty@chiralityresearch.com")
EXPIRED = f"Your access has expired. Please contact {CONTACT}"
OPEN_ROUTES = {"/auth/session", "/auth/login", "/auth/logout", "/auth/accounts"}

_secret_lock = threading.Lock()
_tries_lock = threading.Lock()
_tries = {}   # "email:<x>" / "ip:<x>" -> [monotonic times of recent wrong tries]


def enabled():
    """True when the real sign-in is on (ATLAS_SIGN_IN=passwords); read each time, so a test can switch it."""
    return os.getenv("ATLAS_SIGN_IN", "").strip().lower() == "passwords"


def _secret():
    configured = os.getenv("ATLAS_SECRET", "").strip()
    if configured:
        return configured.encode("utf-8")
    with _secret_lock:
        if not os.path.isfile(SECRET_FILE):
            os.makedirs(os.path.dirname(SECRET_FILE), exist_ok=True)
            with open(SECRET_FILE, "w", encoding="utf-8") as fh:
                fh.write(secrets.token_hex(32))
            try:
                os.chmod(SECRET_FILE, 0o600)
            except OSError:   # Windows: the folder's permissions apply
                pass
        with open(SECRET_FILE, encoding="utf-8") as fh:
            return fh.read().strip().encode("utf-8")


def _sign(body):
    return hmac.new(_secret(), body.encode("ascii"), hashlib.sha256).hexdigest()


def make_token(entry, now=None):
    """The cookie's value for this person: base64(JSON) + "." + its signature."""
    now = now or time.time()
    payload = {"e": entry["email"], "s": entry.get("session", 1), "x": int(now + SESSION_DAYS * 86400)}
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")
    return f"{body}.{_sign(body)}"


def read_token(token, now=None):
    """The payload of a cookie whose signature is right and that hasn't run out, else None."""
    if not token or "." not in token:
        return None
    body, signature = token.rsplit(".", 1)
    if not hmac.compare_digest(_sign(body), signature):
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(body.encode("ascii")))
    except ValueError:
        return None
    if payload.get("x", 0) < (now or time.time()):
        return None
    return payload


def person_for(token, today=None):
    """(entry, None) for a cookie of someone still on the list, with the same session count and in date;
    (None, "signed out") or (entry, "expired") otherwise."""
    from . import users
    payload = read_token(token)
    if payload is None:
        return None, "signed out"
    entry = users.find(payload.get("e"))
    if entry is None or entry.get("session", 1) != payload.get("s"):
        return None, "signed out"
    if users.expired(entry, today):
        return entry, "expired"
    return entry, None


def _recent(key, now):
    kept = [t for t in _tries.get(key, []) if now - t < LOCK_SECONDS]
    _tries[key] = kept
    return kept


def locked(email):
    """True while this email has MAX_TRIES wrong tries within LOCK_SECONDS. Kept per email, not per address: behind
    Caddy or tailscale serve every request comes from the same address, so one person's typos would lock out all."""
    now = time.monotonic()
    with _tries_lock:
        return len(_recent(f"email:{email}", now)) >= MAX_TRIES


def wrong_try(email):
    now = time.monotonic()
    with _tries_lock:
        _recent(f"email:{email}", now).append(now)


def clear_tries(email):
    with _tries_lock:
        _tries.pop(f"email:{email}", None)


def secure_request(request):
    """True over HTTPS, directly or behind Caddy / tailscale serve (they set X-Forwarded-Proto)."""
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "") == "https"


def _cookie_of(scope):
    """The session cookie, read by Starlette's own parser (as request.cookies does: a value with '=' in it arrives
    quoted and is unquoted here)."""
    from starlette.requests import cookie_parser
    for name, value in scope.get("headers", []):
        if name == b"cookie":
            found = cookie_parser(value.decode("latin-1")).get(COOKIE)
            if found:
                return found
    return None


class Gate:
    """The ASGI gate in front of the app (see the module docstring). Off (passes everything) unless enabled()."""

    def __init__(self, app, build_dir):
        self.app = app
        self.build_dir = os.path.realpath(build_dir)

    def _built_file(self, path):
        """True for "/" and any file of the built frontend (the front page, scripts, styles, images)."""
        if path in ("/", "/index.html"):
            return True
        full = os.path.realpath(os.path.join(self.build_dir, path.lstrip("/")))
        return full.startswith(self.build_dir + os.sep) and os.path.isfile(full)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not enabled():
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        if path in OPEN_ROUTES or scope.get("method") == "OPTIONS" or self._built_file(path):
            return await self.app(scope, receive, send)
        from fastapi.responses import JSONResponse
        from . import users
        entry, problem = person_for(_cookie_of(scope))
        if problem == "expired":
            return await JSONResponse({"detail": EXPIRED}, status_code=403)(scope, receive, send)
        if entry is None:
            return await JSONResponse({"detail": "Sign in first"}, status_code=401)(scope, receive, send)
        scope.setdefault("state", {})["account"] = users.account_of(entry)
        return await self.app(scope, receive, send)
