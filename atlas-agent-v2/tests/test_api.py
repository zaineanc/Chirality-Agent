"""Atlas's API (backend/app/routes/api.py): keys with end dates (backend/app/api_keys.py), the exports with their
credit (backend/core/credits.py), and the target-list exports never served. Keys and exports live in tmp_path."""
import gzip
import io
import json
import os

import pandas as pd
import pytest


@pytest.fixture
def keys(tmp_path, monkeypatch):
    from backend.app import api_keys
    monkeypatch.setattr(api_keys, "KEYS_FILE", str(tmp_path / "api_keys.json"))
    monkeypatch.setattr(api_keys, "USAGE_FILE", str(tmp_path / "api_usage.jsonl"))
    return api_keys


@pytest.fixture
def client(keys, tmp_path, monkeypatch):
    """The app over a built-exports folder holding wells, incidents and the target list's companies."""
    from fastapi.testclient import TestClient
    from backend.app import server
    from backend.pipeline.step6_exports import exports as X
    folder = tmp_path / "latest"
    folder.mkdir()
    built = {}
    for key, frame in (("wells", pd.DataFrame({"province": ["AB", "BC"], "licence_number": ["0000001", "00002"]})),
                       ("incidents", pd.DataFrame({"source": ["aer"], "incident_id": ["51832"]})),
                       ("target_companies", pd.DataFrame({"group_name": ["NORTHWIND"]}))):
        with gzip.open(folder / f"{key}.csv.gz", "wt", encoding="utf-8") as fh:
            frame.to_csv(fh, index=False)
        built[key] = {"title": key, "rows": len(frame), "built_at": "2026-12-31T08:00:00"}
    (folder / X.MANIFEST).write_text(json.dumps({"built_at": "2026-12-31T08:00:00", "data_through": "2026-11",
                                                 "exports": built}), encoding="utf-8")
    monkeypatch.setattr(X, "LATEST_DIR", str(folder))
    return TestClient(server.app)


def _auth(key):
    return {"Authorization": f"Bearer {key}"}


def test_keys_are_hashed_dated_and_revoked(keys):
    key = keys.add("Jane Doe", until="2027-06-30")
    assert key.startswith("atl_") and len(key) > 40
    stored = open(keys.KEYS_FILE, encoding="utf-8").read()
    assert key not in stored, "only the key's hash is kept"
    entry, problem = keys.check(key, today="2027-06-30")
    assert problem is None and entry["name"] == "Jane Doe" and entry["tier"] == "internal"
    assert keys.check(key, today="2027-07-01")[1] == "expired", "works through its end date, not after"
    assert keys.check("atl_wrong")[1] == "unknown" and keys.check("")[1] == "unknown"
    with pytest.raises(ValueError):
        keys.add("Jane Doe")
    with pytest.raises(ValueError):
        keys.add("Someone", until="30/06/2027")
    assert keys.listing() == [{"name": "Jane Doe", "hint": key[:8], "tier": "internal", "until": "2027-06-30",
                               "created": keys.listing()[0]["created"], "daily": 1}]
    with pytest.raises(ValueError):
        keys.add("Zero", daily=0)
    assert keys.revoke("Jane Doe") and not keys.revoke("Jane Doe")
    assert keys.check(key)[1] == "unknown"


def test_api_needs_a_key_in_force(client, keys):
    assert client.get("/api/v1/exports").status_code == 401
    assert client.get("/api/v1/exports", headers=_auth("atl_wrong")).status_code == 401
    old = keys.add("Old", until="2020-01-01")
    assert client.get("/api/v1/exports", headers=_auth(old)).status_code == 403
    assert client.get("/exports/wells").status_code == 200, "the app's own Exports page is unchanged"


def test_api_lists_and_streams_exports_with_their_credit(client, keys):
    key = keys.add("Script")
    listed = client.get("/api/v1/exports", headers=_auth(key)).json()
    assert list(listed["exports"]) == ["wells", "incidents"], "the target list is never served"
    assert listed["data_through"] == "2026-11"
    wells = listed["exports"]["wells"]
    assert [s["key"] for s in wells["sources"]] == ["petrinex", "bcer"]
    assert "Petrinex" in wells["credit"] and "BC Energy Regulator" in wells["credit"]

    res = client.get("/api/v1/exports/wells", headers=_auth(key))
    assert res.status_code == 200 and res.headers["content-encoding"] == "gzip"
    assert res.headers["x-atlas-credit"] == wells["credit"]
    assert 'filename="wells_20261231.csv"' in res.headers["content-disposition"]
    assert pd.read_csv(io.StringIO(res.text), dtype=str).licence_number.tolist() == ["0000001", "00002"]
    assert client.get("/api/v1/exports/target_companies", headers=_auth(key)).status_code == 404
    assert client.get("/api/v1/exports/nope", headers=_auth(key)).status_code == 404
    assert client.get("/api/v1/exports/wells?format=xlsx", headers=_auth(key)).status_code == 400
    assert client.get("/api/v1/exports/wells?format=parquet", headers=_auth(key)).status_code == 404, \
        "Parquet only for the large exports"
    licences = client.get("/api/v1/licences", headers=_auth(key)).json()
    by_key = {s["key"]: s for s in licences}
    assert by_key["ogl_canada"]["outside"] and not by_key["aer"]["outside"] and not by_key["bcer"]["outside"]


def test_every_export_the_api_serves_is_credited():
    from backend.core import credits
    from backend.pipeline.step6_exports.exports import EXPORTS
    for export in EXPORTS:
        if export.key in credits.NOT_SERVED:
            continue
        assert credits.sources_of(export.key), f"{export.key} has no sources in core/credits.EXPORT_SOURCES"
        credits.credit_line(export.key).encode("latin-1")  # an HTTP header carries Latin-1 only
    assert set(credits.EXPORT_SOURCES) <= {e.key for e in EXPORTS}, "no credits for exports that no longer exist"
    assert not all(s["outside"] for s in credits.sources_of("wells")), "AER / BCER data stays internal"
    assert not all(s["outside"] for s in credits.sources_of("operator_summary"))


def test_one_download_of_each_export_a_day(client, keys):
    import datetime
    key = keys.add("Script")
    assert client.get("/api/v1/exports/wells", headers=_auth(key)).status_code == 200
    again = client.get("/api/v1/exports/wells", headers=_auth(key))
    assert again.status_code == 429 and 0 < int(again.headers["retry-after"]) <= 86400
    assert client.get("/api/v1/exports/incidents", headers=_auth(key)).status_code == 200, "each export has its own"
    assert client.get("/api/v1/exports", headers=_auth(key)).status_code == 200, "listing doesn't count"
    other = keys.add("Someone else")
    assert client.get("/api/v1/exports/wells", headers=_auth(other)).status_code == 200, "each key has its own"
    log = keys.usage()
    assert [(u["name"], u["export"], u["ok"]) for u in log] == [
        ("Script", "wells", True), ("Script", "wells", False), ("Script", "incidents", True),
        ("Someone else", "wells", True)], "every download logged, refusals too"
    entry = keys.check(key)[0]
    tomorrow = datetime.datetime.now() + datetime.timedelta(days=1)
    assert keys.take_download(entry, "wells", "csv", now=tomorrow), "the allowance starts again the next day"


def test_a_key_can_have_a_larger_daily_allowance(client, keys):
    key = keys.add("Pipeline", daily=2)
    codes = [client.get("/api/v1/exports/wells", headers=_auth(key)).status_code for _ in range(3)]
    assert codes == [200, 200, 429]

def test_target_list_never_served_even_if_credited(client, keys, monkeypatch):
    """The target list is kept out by NOT_SERVED itself, not only by having no credits."""
    from backend.core import credits
    assert credits.NOT_SERVED <= {"targets_monthly", "target_operators", "target_companies"}
    monkeypatch.setitem(credits.EXPORT_SOURCES, "target_companies", ["petrinex"])
    key = keys.add("Script")
    assert "target_companies" not in client.get("/api/v1/exports", headers=_auth(key)).json()["exports"]
    assert client.get("/api/v1/exports/target_companies", headers=_auth(key)).status_code == 404


def test_refused_tries_dont_use_up_the_allowance(keys):
    """Only downloads that went through count: a key given a larger allowance later the same day can still use it."""
    entry = {"name": "Script", "daily": 1}
    assert keys.take_download(entry, "wells", "csv")
    assert not keys.take_download(entry, "wells", "csv") and not keys.take_download(entry, "wells", "csv")
    assert keys.take_download({**entry, "daily": 2}, "wells", "csv"), "1 download so far, 2 allowed"
