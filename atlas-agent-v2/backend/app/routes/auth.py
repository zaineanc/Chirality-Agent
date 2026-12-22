# MOCK sign-in for the demo (not real authentication: no passwords, the account travels in a request header). The test
# accounts live in business_context/demo_accounts.json (confidential: it names a target operator; git-ignored), else the
# committed business_context/_example_demo_accounts.json. An account: { id, name, email, role: "admin" | "intermediary" |
# "reviewer" | "member", organization, operator (a member's own target operator), demo (true: the account the guided demo
# runs as) }. A member benchmarks only its own operator (peers named: the benchmarks are public data); the admin any. Who reviews which shared
# files and dead letters: backend/sharing/roles.py (intermediary = every submission; reviewer = other operators' public
# ones; outside Shared both act as members). Real sign-in (OIDC, organizations, row-level security) replaces this.
import json
import os
from fastapi import APIRouter, HTTPException, Request
from ...core import config

router = APIRouter()
HEADER = "X-Atlas-Account"


def accounts():
    for name in ("demo_accounts.json", "_example_demo_accounts.json"):
        path = os.path.join(config.BUSINESS_CONTEXT_DIR, name)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                return json.load(f)
    return []


def require_account(request: Request):
    """The signed-in account (from HEADER), or 401."""
    wanted = request.headers.get(HEADER)
    account = None
    if wanted:
        account = next((a for a in accounts() if a.get("id") == wanted), None)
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
    """The test accounts to sign in with (the developer picks one)."""
    keys = ("id", "name", "email", "role", "organization", "operator", "demo")
    return [{k: a.get(k) for k in keys} for a in accounts()]
