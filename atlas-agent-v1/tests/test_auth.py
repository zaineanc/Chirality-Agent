"""The mock sign-in (backend/app/routes/auth.py): test accounts from business_context (the example file when the real one is
missing) and what each may see on the benchmark: an organization's member only its own operator, peers always anonymous;
the admin everything."""
import json
import pytest


@pytest.fixture
def accounts_dir(tmp_path, monkeypatch):
    from backend.core import config
    monkeypatch.setattr(config, "BUSINESS_CONTEXT_DIR", str(tmp_path))
    (tmp_path / "_example_demo_accounts.json").write_text(json.dumps([
        {"id": "example-admin", "name": "Admin", "role": "admin", "organization": "Example Admin Org"}]))
    return tmp_path


def _write_real(dir_):
    (dir_ / "demo_accounts.json").write_text(json.dumps([
        {"id": "admin", "name": "Admin", "role": "admin", "organization": "Chirality Research"},
        {"id": "member", "name": "Member", "role": "member", "organization": "Example Energy Ltd.", "operator": "Example Energy Ltd.",
         "demo": True}]))


def test_accounts_from_business_context_else_the_example(accounts_dir):
    from fastapi.testclient import TestClient
    from backend.app import server
    client = TestClient(server.app)
    assert [a["id"] for a in client.get("/auth/accounts").json()] == ["example-admin"]
    _write_real(accounts_dir)
    got = client.get("/auth/accounts").json()
    assert [a["id"] for a in got] == ["admin", "member"] and got[1]["operator"] == "Example Energy Ltd."
    # the guided demo runs as the account marked demo
    assert [a["id"] for a in got if a.get("demo")] == ["member"]


def test_benchmark_needs_an_account_and_keeps_members_to_their_own_operator_anonymously(accounts_dir, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.app import server
    from backend.app.pages import bc_benchmark
    from backend.app.routes import data_pages
    _write_real(accounts_dir)
    calls = []
    monkeypatch.setattr(data_pages, "_target_codes", lambda target: (target, {"BC00001"}))
    monkeypatch.setattr(bc_benchmark, "benchmark", lambda *a, **k: calls.append(a) or {"ok": True})
    client = TestClient(server.app)
    url = "/data/bc-benchmark?target=Example%20Energy%20Ltd.&names=true"
    assert client.get(url).status_code == 401, "no account: refused"
    assert client.get(url, headers={"X-Atlas-Account": "nobody"}).status_code == 401
    other = client.get("/data/bc-benchmark?target=Another%20Co", headers={"X-Atlas-Account": "member"})
    assert other.status_code == 403, "a member sees only its own operator"
    assert client.get(url, headers={"X-Atlas-Account": "member"}).status_code == 200
    assert calls[-1][6] is False, "a member's peers stay anonymous even when Named is asked for"
    assert client.get(url, headers={"X-Atlas-Account": "admin"}).status_code == 200
    assert calls[-1][6] is True, "the admin may name them"


def test_members_cannot_update_the_database(accounts_dir, monkeypatch):
    """Updates (update, update + report) are the admin's: a member's start is refused before any job runs."""
    from fastapi.testclient import TestClient
    from backend.app import server, jobs
    _write_real(accounts_dir)
    started = []
    monkeypatch.setattr(jobs, "start", lambda kind, fn: started.append(kind) or {"kind": kind, "status": "running"})
    client = TestClient(server.app)
    for kind in ("update", "update_report"):
        r = client.post("/jobs", json={"kind": kind, "email": False}, headers={"X-Atlas-Account": "member"})
        assert r.status_code == 403, kind
    assert client.post("/jobs", json={"kind": "update", "email": False}).status_code == 401, "no account"
    assert started == []
    assert client.post("/jobs", json={"kind": "update", "email": False}, headers={"X-Atlas-Account": "admin"}).status_code == 202
    assert started == ["update"]
