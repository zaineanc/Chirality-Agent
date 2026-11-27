"""The Shared page's Assets view (backend/app/pages/sharing_assets.py, GET /sharing/assets): an operator's wells,
facilities and pipelines from the map cache (faked here), filtered, searched by licence, paged, with how many files each
has. Nothing reads the real database."""
import json
import numpy as np
import pandas as pd
import pytest
from fastapi import HTTPException

from tests.test_sharing import ACCOUNTS


def _cache():
    wells = pd.DataFrame({
        "id": ["AB-0523679", "AB-0000002", "AB-0000003", "BC-100"],
        "label": ["Licence 0523679", "Licence 0000002", "Licence 0000003", "100"],
        "well_name": ["ALPHA HZ 1", "ALPHA 2", "BETA 3", "ALPHA BC"],
        "licence_number": ["0523679", "0000002", "0000003", "100"],
        "province": ["AB", "AB", "AB", "BC"],
        "surface_location": ["01-01-001-01W5", "02-02-002-02W5", "03-03-003-03W5", "A-001-B/094-A-01"],
        "field": ["LELAND", "SMOKY", "LELAND", "BLUEBERRY"],
        "formation": ["Falher", "Montney", "Falher", "Montney"],
        "status": ["producing", "suspended", "producing", "producing"],
        "boe_day": [42.0, 0.0, 300.0, 900.0],
        "operator": ["A001", "A001", "B002", "BC00001"],
        "latitude": [52.0, 52.1, 52.2, 56.0], "longitude": [-115.0, -115.1, -115.2, -121.0]})
    facilities = pd.DataFrame({
        "facility_id": ["ABBT001", "ABGP002"], "facility_name": ["ALPHA BATTERY", "BETA PLANT"],
        "facility_type": ["Battery", "Gas Plant"], "province": ["AB", "AB"], "location": ["01-01-001-01W5", "x"],
        "status": ["Active", "Active"], "status_group": ["active", "active"], "operator_ba": ["A001", "B002"],
        "latitude": [52.0, np.nan], "longitude": [-115.0, np.nan]})
    pipelines = pd.DataFrame({
        "segment_id": ["1", "2", "000000027-1"], "province": ["AB", "AB", "BC"],
        "line_type": [None, None, "Gathering"], "status": ["Operating", "Abandoned", "Active"],
        "status_group": ["in_service", "abandoned", "in_service"], "substance": ["Natural Gas", "Oil", None],
        "length_m": [1200.0, 50.0, 10.0], "operator": ["A001", "A001", None], "operator_name": ["ALPHA", "ALPHA", "X"],
        "first": [0, 2, 4], "last": [2, 4, 6]})
    points = {"lon": np.array([-115.0, -115.01, -115.1, -115.11, -121.0, -121.01]),
              "lat": np.array([52.0, 52.01, 52.1, 52.11, 56.0, 56.01])}
    return {"wells": wells, "facilities": facilities, "pipelines": pipelines, "pipe_points": points,
            "asset_licences": {"1": "12345-1", "2": "999-2", "000000027-1": "000000027-1"},
            "asset_uwis": {"AB-0523679": ["100010100115W400", "100010100115W402"], "BC-100": ["200A001B094A0100"]},
            "operators": {"A001": ("Alpha Energy Ltd.",), "B002": ("Beta Oil Corp.",)}}


@pytest.fixture
def cache(monkeypatch):
    from backend.app.pages import map_data
    d = _cache()
    monkeypatch.setattr(map_data, "_data", lambda *a, **k: d)
    return d


def _ids(result):
    return [r["id"] for r in result["rows"]]


def test_only_the_groups_assets_are_listed(cache):
    from backend.app.pages.sharing_assets import assets
    result = assets({"A001"}, "wells")
    assert sorted(_ids(result)) == ["AB-0000002", "AB-0523679"]
    assert result["counts"] == {"wells": 2, "facilities": 1, "pipelines": 2}
    assert _ids(assets({"A001"}, "facilities")) == ["ABBT001"]


def test_licence_search_ignores_leading_zeros(cache):
    from backend.app.pages.sharing_assets import assets
    assert _ids(assets({"A001"}, "wells", q="523679")) == ["AB-0523679"]
    assert _ids(assets({"A001"}, "pipelines", q="12345")) == ["1"]


def test_search_by_location_or_uwi_in_any_spelling(cache):
    from backend.app.pages.sharing_assets import assets
    for text in ("02-02-002-02W5", "020200202w5"):
        assert _ids(assets(None, "wells", q=text)) == ["AB-0000002"]
    for text in ("100/01-01-001-15W4/02", "100010100115W402", "01-01-001-15W4"):
        assert _ids(assets(None, "wells", q=text)) == ["AB-0523679"]
    assert assets(None, "wells", q="100010100115W402")["rows"][0]["uwi"] == "100/01-01-001-15W4/02"
    row = assets(None, "wells", q="200A001B094A0100")["rows"][0]
    assert row["id"] == "BC-100" and row["uwi"] == "200/A-001-B/094-A-01/00"
    assert assets(None, "wells", q="0523679")["rows"][0]["uwis"] == ["100/01-01-001-15W4/00", "100/01-01-001-15W4/02"]
    assert _ids(assets(None, "facilities", q="01-01-001-01W5")) == ["ABBT001"]


def test_filters_cascade_and_apply_to_their_kind(cache):
    from backend.app.pages.sharing_assets import assets
    every = assets(None, "wells")
    assert every["options"]["province"] == ["AB", "BC"]
    assert _ids(assets(None, "wells", province="AB", field="LELAND")) == ["AB-0000003", "AB-0523679"]
    assert assets(None, "wells", province="BC")["options"]["field"] == ["BLUEBERRY"]
    assert _ids(assets(None, "wells", formation="Montney", rate="100-")) == ["BC-100"]
    facility_options = assets(None, "facilities")["options"]
    assert "formation" not in facility_options and "field" not in facility_options
    assert facility_options["type"] == ["Battery", "Gas Plant"]
    assert _ids(assets(None, "pipelines", status="abandoned")) == ["2"]


def test_files_with_and_without(cache):
    from backend.app.pages.sharing_assets import assets
    counts = {("well", "AB-0523679"): 2}
    with_files = assets({"A001"}, "wells", files="with", file_counts=counts)
    assert _ids(with_files) == ["AB-0523679"] and with_files["rows"][0]["files"] == 2
    assert _ids(assets({"A001"}, "wells", files="without", file_counts=counts)) == ["AB-0000002"]


def test_paging_and_sort(cache):
    from backend.app.pages.sharing_assets import assets
    first = assets(None, "wells", size=2)
    assert first["pages"] == 2 and first["total"] == 4
    assert _ids(first) == ["BC-100", "AB-0000003"]  # wells: best producers first
    assert _ids(assets(None, "wells", sort="licence", size=10))[0] == "AB-0000002"


def test_pipelines_without_an_operator_are_nobodys(cache):
    from backend.app.pages.sharing_assets import assets
    assert "000000027-1" not in _ids(assets({"A001", "B002"}, "pipelines"))
    pipe = assets({"A001"}, "pipelines", q="12345")["rows"][0]
    assert pipe["licence"] == "12345-1" and pipe["lat"] == 52.0 and pipe["group"] == "in_service"


def test_a_facility_without_coordinates_has_none(cache):
    from backend.app.pages.sharing_assets import assets
    row = assets({"B002"}, "facilities")["rows"][0]
    assert row["lat"] is None and row["lon"] is None


def test_unknown_kind_is_refused(cache):
    from backend.app.pages.sharing_assets import assets
    with pytest.raises(ValueError):
        assets(None, "incidents")


@pytest.fixture
def client(tmp_path, monkeypatch, cache):
    from fastapi.testclient import TestClient
    from backend.core import config
    from backend.app import server
    from backend.app.pages import sharing
    from backend.app.routes import sharing as sharing_routes
    monkeypatch.setattr(config, "BUSINESS_CONTEXT_DIR", str(tmp_path))
    (tmp_path / "demo_accounts.json").write_text(json.dumps(ACCOUNTS))
    monkeypatch.setattr(sharing, "folder", lambda: str(tmp_path / "shared"))
    monkeypatch.setattr(sharing, "SEEDS", {v: (lambda: []) for v in range(1, sharing.SEED_VERSION + 1)})
    groups = {"Alpha Energy Ltd.": {"A001"}, "Beta Oil Corp.": {"B002"}}

    def codes_of(name):
        if name not in groups:
            raise HTTPException(status_code=404, detail="not on the list")
        return name, groups[name]
    monkeypatch.setattr(sharing_routes, "_target_codes", codes_of)
    return TestClient(server.app)


def test_member_sees_only_its_own_operator(client):
    mine = client.get("/sharing/assets?kind=wells", headers={"X-Atlas-Account": "verm"})
    assert mine.status_code == 200 and sorted(_ids(mine.json())) == ["AB-0000002", "AB-0523679"]
    other = client.get("/sharing/assets?kind=wells&operator=Beta%20Oil%20Corp.", headers={"X-Atlas-Account": "verm"})
    assert other.status_code == 403
    assert client.get("/sharing/assets?kind=wells").status_code == 401
    admin = client.get("/sharing/assets?kind=wells&operator=Beta%20Oil%20Corp.", headers={"X-Atlas-Account": "admin"})
    assert _ids(admin.json()) == ["AB-0000003"]


def test_an_operator_not_on_the_list_gets_an_empty_view(client, monkeypatch):
    from backend.app.routes import sharing as sharing_routes

    def missing(name):
        raise HTTPException(status_code=404, detail="not on the list")
    monkeypatch.setattr(sharing_routes, "_target_codes", missing)
    result = client.get("/sharing/assets?kind=wells", headers={"X-Atlas-Account": "verm"}).json()
    assert result["rows"] == [] and result["counts"] == {"wells": 0, "facilities": 0, "pipelines": 0}
