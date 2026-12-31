"""The real sign-in (ATLAS_SIGN_IN=passwords; backend/app/signin.py, backend/app/users.py, routes/auth.py): a password
and an end date per person, a signed session cookie, and a gate in front of everything but the front page. People and
the session secret live in tmp_path; the demo's mock sign-in is checked to stay as it was when the setting is off."""
import json

import pytest

PASSWORD = "correct horse battery"


@pytest.fixture
def people(tmp_path, monkeypatch):
    from backend.app import signin, users
    monkeypatch.setattr(users, "USERS_FILE", str(tmp_path / "users.json"))
    monkeypatch.setattr(signin, "SECRET_FILE", str(tmp_path / "session_secret"))
    monkeypatch.delenv("ATLAS_SECRET", raising=False)
    monkeypatch.setenv("ATLAS_SIGN_IN", "passwords")
    signin._tries.clear()
    users.add("admin@example.com", "Ada Admin", PASSWORD, role="admin", organization="Chirality Research")
    users.add("member@example.com", "Mo Member", PASSWORD, role="member", organization="Example Energy Ltd.",
              operator="Example Energy Ltd.")
    yield users
    signin._tries.clear()


@pytest.fixture
def client(people, monkeypatch):
    """The app with job starts recorded instead of run (POST /jobs is a gated route that needs no database)."""
    from fastapi.testclient import TestClient
    from backend.app import server, jobs
    started = []
    monkeypatch.setattr(jobs, "start", lambda kind, fn: started.append(kind) or {"kind": kind, "status": "running"})
    c = TestClient(server.app)
    c.started = started
    return c


def _login(client, email, password=PASSWORD):
    return client.post("/auth/login", json={"email": email, "password": password})


def test_passwords_are_stored_only_as_salted_hashes(people, tmp_path):
    stored = json.loads((tmp_path / "users.json").read_text())
    text = json.dumps(stored)
    assert PASSWORD not in text
    first, second = (e["hash"] for e in stored)
    assert first != second, "each password gets its own salt"
    assert people.password_matches(PASSWORD, first)
    assert not people.password_matches(PASSWORD + "x", first)
    with pytest.raises(ValueError):
        people.add("short@example.com", "Short", "too short")


def test_nothing_but_the_front_page_without_signing_in(client):
    assert client.get("/status").status_code == 401
    assert client.post("/jobs", json={"kind": "update"}).status_code == 401
    assert client.get("/auth/session").json() == {"mode": "passwords", "account": None}
    assert client.get("/auth/accounts").json() == [], "no test accounts to pick with the real sign-in"
    assert client.started == []


def test_signing_in_sets_a_cookie_that_carries_the_account(client):
    r = _login(client, "Admin@Example.com ")
    assert r.status_code == 200 and r.json()["role"] == "admin"
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert client.get("/auth/session").json()["account"]["email"] == "admin@example.com"
    assert client.post("/jobs", json={"kind": "update"}).status_code == 202
    assert client.started == ["update"]
    client.post("/auth/logout")
    assert client.post("/jobs", json={"kind": "update"}).status_code == 401


def test_the_mock_account_header_is_ignored(client, monkeypatch, tmp_path):
    """A member can't claim the admin's account with the demo's header."""
    from backend.core import config
    monkeypatch.setattr(config, "BUSINESS_CONTEXT_DIR", str(tmp_path))
    (tmp_path / "demo_accounts.json").write_text(json.dumps([{"id": "admin", "name": "A", "role": "admin"}]))
    assert client.post("/jobs", json={"kind": "update"}, headers={"X-Atlas-Account": "admin"}).status_code == 401
    _login(client, "member@example.com")
    r = client.post("/jobs", json={"kind": "update"}, headers={"X-Atlas-Account": "admin"})
    assert r.status_code == 403
    assert client.started == []


def test_a_wrong_password_and_an_unknown_email_get_the_same_answer(client):
    wrong = _login(client, "admin@example.com", "not the password")
    unknown = _login(client, "nobody@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert "set-cookie" not in wrong.headers


def test_past_the_end_date_the_person_is_told_whom_to_contact(client, people):
    from backend.app import signin
    _login(client, "member@example.com")
    assert client.post("/jobs", json={"kind": "update"}).status_code == 403  # a member, in date
    people.extend("member@example.com", "2020-01-31")
    r = client.get("/status")
    assert r.status_code == 403 and r.json()["detail"] == signin.EXPIRED
    assert "contact" in signin.EXPIRED.lower()
    fresh = _login(client, "member@example.com")
    assert fresh.status_code == 403 and "set-cookie" not in fresh.headers
    people.extend("member@example.com", None)
    assert client.get("/auth/session").json()["account"]["email"] == "member@example.com"


def test_a_password_change_or_revoke_signs_out_open_browsers(client, people):
    _login(client, "admin@example.com")
    assert client.post("/jobs", json={"kind": "update"}).status_code == 202
    people.set_password("admin@example.com", PASSWORD + " new")
    assert client.post("/jobs", json={"kind": "update"}).status_code == 401
    assert _login(client, "admin@example.com").status_code == 401, "the old password no longer works"
    assert _login(client, "admin@example.com", PASSWORD + " new").status_code == 200
    people.revoke("admin@example.com")
    assert client.post("/jobs", json={"kind": "update"}).status_code == 401
    assert client.started == ["update"]


def test_a_tampered_or_foreign_cookie_is_refused(client, people, monkeypatch):
    from backend.app import signin
    r = _login(client, "member@example.com")
    token = r.cookies.get(signin.COOKIE)
    body, _, mac = token.partition(".")
    client.cookies.clear()
    # the member's cookie with its signature swapped, or one signed with another secret
    client.cookies.set(signin.COOKIE, body + "." + ("0" * len(mac)))
    assert client.get("/status").status_code == 401
    monkeypatch.setenv("ATLAS_SECRET", "another server's secret")
    client.cookies.set(signin.COOKIE, token)
    assert client.get("/status").status_code == 401


def test_sessions_end_after_their_days(people):
    from backend.app import signin
    entry = people.find("admin@example.com")
    token = signin.make_token(entry, now=1_000_000)
    assert signin.read_token(token, now=1_000_000 + 3600) is not None
    assert signin.read_token(token, now=1_000_000 + signin.SESSION_DAYS * 86400 + 1) is None


def test_five_wrong_tries_lock_the_email_even_for_the_right_password(client):
    for _ in range(5):
        assert _login(client, "admin@example.com", "guess").status_code == 401
    locked = _login(client, "admin@example.com")
    assert locked.status_code == 429
    assert "set-cookie" not in locked.headers
    assert _login(client, "member@example.com").status_code == 200, "other people are not locked out"


def test_the_front_page_files_stay_open(client, tmp_path, monkeypatch):
    from backend.app import signin
    gate = signin.Gate(app=None, build_dir=str(tmp_path))
    (tmp_path / "static").mkdir()
    (tmp_path / "static" / "main.js").write_text("x")
    assert gate._built_file("/") and gate._built_file("/static/main.js")
    assert not gate._built_file("/static/missing.js")
    assert not gate._built_file("/../users.json"), "nothing outside the build folder"


def test_the_demo_sign_in_is_unchanged_when_the_setting_is_off(client, monkeypatch, tmp_path):
    from backend.core import config
    monkeypatch.delenv("ATLAS_SIGN_IN")
    monkeypatch.setattr(config, "BUSINESS_CONTEXT_DIR", str(tmp_path))
    (tmp_path / "demo_accounts.json").write_text(json.dumps([{"id": "admin", "name": "A", "role": "admin"}]))
    assert client.get("/auth/session").json() == {"mode": "demo", "account": None}
    assert [a["id"] for a in client.get("/auth/accounts").json()] == ["admin"]
    assert client.post("/jobs", json={"kind": "update"}, headers={"X-Atlas-Account": "admin"}).status_code == 202
    assert _login(client, "admin@example.com").status_code == 404
