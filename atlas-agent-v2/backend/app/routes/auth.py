# Who is signed in. Two ways, chosen by ATLAS_SIGN_IN:
# - passwords: the real sign-in (backend/app/users.py, backend/app/signin.py; user, 2026-12-31). A person signs in with an
#   email and password (POST /auth/login) and gets a signed cookie; signin.Gate checks it on every request and puts the
#   account on the request. The X-Atlas-Account header is ignored.
# - anything else (the default, for development and tests): the MOCK demo sign-in, no passwords, the account named in
#   the X-Atlas-Account header. The test accounts live in business_context/demo_accounts.json (confidential: it names a
#   target operator; git-ignored), else the committed business_context/_example_demo_accounts.json.
# An account: { id, name, email, role: "admin" | "intermediary" | "reviewer" | "member", organization, operator (a
# member's own target operator), demo (true: the account the guided demo runs as) }. A member benchmarks only its own
# operator (peers named: the benchmarks are public data); the admin any. Who reviews which shared files and dead
# letters: backend/sharing/roles.py (intermediary = every submission; reviewer = other operators' public ones; outside
# Shared both act as members).
import json
import os
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel
from ...core import config
from .. import signin, users

router = APIRouter()
HEADER = "X-Atlas-Account"


def accounts():
    for name in ("demo_accounts.json", "_example_demo_accounts.json"):
        path = os.path.join(config.BUSINESS_CONTEXT_DIR, name)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                return json.load(f)
    return []


def current_account(request: Request):
    """The signed-in account, else None: the one the gate put on the request (real sign-in), or the demo account
    HEADER names."""
    if signin.enabled():
        return getattr(request.state, "account", None)
    wanted = request.headers.get(HEADER)
    if not wanted:
        return None
    return next((a for a in accounts() if a.get("id") == wanted), None)


def require_account(request: Request):
    """The signed-in account, or 401."""
    account = current_account(request)
    if account is None:
        raise HTTPException(status_code=401, detail="Sign in first")
    return account


def member_limits(account, target):
    """A member benchmarks its own operator only (403 otherwise); the admin any. Peers may be named by everyone: the
    benchmarks use public regulator data only (user, 2026-12-22); private uploads, once they feed in, stay anonymous."""
    if account.get("role") == "admin":
        return
    if target != account.get("operator"):
        raise HTTPException(status_code=403, detail="Not your organization's data")


@router.get("/auth/accounts")
def list_accounts():
    """The test accounts to sign in with (the developer picks one); none with the real sign-in."""
    if signin.enabled():
        return []
    keys = ("id", "name", "email", "role", "organization", "operator", "demo")
    return [{k: a.get(k) for k in keys} for a in accounts()]


@router.get("/auth/session")
def session(request: Request):
    """{mode: "passwords" | "demo", account}: who this browser is signed in as (account None when nobody, or always in
    the demo, whose account lives in the page)."""
    if not signin.enabled():
        return {"mode": "demo", "account": None}
    entry, problem = signin.person_for(request.cookies.get(signin.COOKIE))
    account = None
    if entry is not None and problem is None:
        account = users.account_of(entry)
    return {"mode": "passwords", "account": account}


class Login(BaseModel):
    email: str
    password: str


@router.post("/auth/login")
def login(body: Login, request: Request, response: Response):
    """Sign in with an email and password: the account, with the session cookie set. 401 for a wrong email or
    password (the same answer for both), 403 past the person's end date, 429 after too many wrong tries."""
    if not signin.enabled():
        raise HTTPException(status_code=404, detail="Password sign-in is off")
    email = body.email.strip().lower()
    if signin.locked(email):
        raise HTTPException(status_code=429, detail="Too many tries. Wait 15 minutes and try again.")
    entry, problem = users.check(email, body.password)
    if problem == "wrong":
        signin.wrong_try(email)
        raise HTTPException(status_code=401, detail="Wrong email or password.")
    if problem == "expired":
        raise HTTPException(status_code=403, detail=signin.EXPIRED)
    signin.clear_tries(email)
    response.set_cookie(signin.COOKIE, signin.make_token(entry), max_age=signin.SESSION_DAYS * 86400, httponly=True,
                        samesite="lax", secure=signin.secure_request(request), path="/")
    return users.account_of(entry)


@router.post("/auth/logout")
def logout(response: Response):
    """Sign out: the session cookie removed."""
    response.delete_cookie(signin.COOKIE, path="/")
    return {"signed_out": True}
