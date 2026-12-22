"""The Benchmarks dashboard store (backend/app/pages/dashboards.py, /data/bench-dashboard): each account keeps its own
tiles; nothing saved = null (the frontend shows the built-in default); at most 6 tiles of known charts and metrics;
DELETE goes back to the default; no account = 401. The store goes to a temporary folder."""
import json
import pytest

ACCOUNTS = [
    {"id": "admin", "name": "Admin", "role": "admin", "organization": "Chirality Research"},
    {"id": "a", "name": "A User", "role": "member", "organization": "Alpha Energy Ltd.", "operator": "Alpha Energy Ltd."},
    {"id": "b", "name": "B User", "role": "member", "organization": "Alpha Energy Ltd.", "operator": "Alpha Energy Ltd."}]
TILES = [{"metric": "days_per_well", "chart": "box"}, {"metric": "boe_12", "chart": "cross", "x": "treated_m"},
         {"chart": "league"}]


@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.core import config
    from backend.app import server
    from backend.app.pages import dashboards
    monkeypatch.setattr(config, "BUSINESS_CONTEXT_DIR", str(tmp_path))
    (tmp_path / "demo_accounts.json").write_text(json.dumps(ACCOUNTS))
    monkeypatch.setattr(dashboards, "store_path", lambda: str(tmp_path / "dashboards.json"))
    return TestClient(server.app)


def _as(account):
    return {"X-Atlas-Account": account}


def test_nothing_saved_reads_null(client):
    r = client.get("/data/bench-dashboard", headers=_as("a"))
    assert r.status_code == 200
    assert r.json() == {"tiles": None}


def test_each_account_keeps_its_own(client):
    assert client.put("/data/bench-dashboard", headers=_as("a"), json={"tiles": TILES}).status_code == 200
    assert client.get("/data/bench-dashboard", headers=_as("a")).json() == {"tiles": TILES}
    assert client.get("/data/bench-dashboard", headers=_as("b")).json() == {"tiles": None}


def test_an_empty_dashboard_is_kept_empty(client):
    client.put("/data/bench-dashboard", headers=_as("a"), json={"tiles": []})
    assert client.get("/data/bench-dashboard", headers=_as("a")).json() == {"tiles": []}


def test_delete_goes_back_to_the_default(client):
    client.put("/data/bench-dashboard", headers=_as("a"), json={"tiles": TILES})
    assert client.delete("/data/bench-dashboard", headers=_as("a")).status_code == 200
    assert client.get("/data/bench-dashboard", headers=_as("a")).json() == {"tiles": None}


@pytest.mark.parametrize("tiles", [
    [{"metric": "days_per_well", "chart": "box"}] * 7,          # more than 6
    [{"metric": "days_per_well", "chart": "pie"}],              # unknown chart
    [{"metric": "nonsense", "chart": "box"}],                   # unknown metric
    [{"chart": "box"}],                                         # a chart needs a metric
    [{"metric": "boe_12", "chart": "cross", "x": "nonsense"}],  # unknown X metric
])
def test_bad_tiles_are_refused(client, tiles):
    assert client.put("/data/bench-dashboard", headers=_as("a"), json={"tiles": tiles}).status_code == 422
    assert client.get("/data/bench-dashboard", headers=_as("a")).json() == {"tiles": None}


def test_needs_an_account(client):
    assert client.get("/data/bench-dashboard").status_code == 401
    assert client.put("/data/bench-dashboard", json={"tiles": []}).status_code == 401
