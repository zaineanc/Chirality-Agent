"""The map: layers, views, point details, selections and their export (backend/app/pages/map_data.py), and the map's API.
BC here; Alberta and Saskatchewan in test_map_provinces.py."""
from helpers import put_rows
import numpy as np
import pytest
from backend.app.pages import map_compare, map_details, map_pipelines, map_selection, map_table

DAYS_AUG = 31
GAS_BOE = 35.3147 / 6     # boe per 10³m³ of gas
OIL_BOE = 6.2898          # boe per m³ of oil


@pytest.fixture
def map_db(temp_pipeline, monkeypatch):
    """Made-up BC data. Wells (WA): 00001 producing (BC00010, gas 300 in 2026-07 and 2026-08), 00002 suspended and
    dormant (BC00010, oil 31 in 2026-08), 00003 producing (BC00011, gas 600 in 2026-08), 00004 abandoned with no
    coordinates. Facilities: BC00000001 at well 00001's site (BC00010 since 2024-05, BC00011 before; gas 1000 in 2026-08),
    BC00000002 cancelled, BC00000003 active but unplaced. Incidents: one 0.45 km north of well 00001 (2025), one 3.3 km
    north (2019)."""
    from sqlalchemy import insert
    from backend import db
    from backend.app.pages import map_data
    monkeypatch.setattr(map_data, "get_engine", lambda: temp_pipeline)
    map_data._cache.clear()
    well = lambda wa, mode, kind, ba: dict(well_id=f"BCWI{wa}000", province="BC", licence_number=wa, licensee_ba=ba,
                                           field_name="ADSETT", status_mode=mode, status_type=kind)
    prod = lambda wa, month, gas, oil, ba: dict(wa_num=wa, event="00", month=month, gas_e3m3=gas, oil_m3=oil, cond_m3=0.0,
                                                water_m3=0.0, days=30, operator_ba=ba)
    with temp_pipeline.begin() as conn:
        conn.execute(insert(db.bc_well_locations), [
            dict(wa_num="00001", well_name="WELL ONE", surface_location="A-001-A/094-A-01", latitude=56.0, longitude=-121.0),
            dict(wa_num="00002", well_name="WELL TWO", surface_location="B-001-A/094-A-01", latitude=56.0, longitude=-121.1),
            dict(wa_num="00003", well_name="WELL THREE", surface_location="C-001-A/094-A-01", latitude=57.0, longitude=-122.0),
            dict(wa_num="00004", well_name="WELL FOUR", surface_location=None, latitude=None, longitude=None)])
        conn.execute(insert(db.well_infrastructure), [well("00001", "ACT", "PROD", "BC00010"), well("00002", "SUSP", "PROD", "BC00010"),
                                                      well("00003", "ACT", "PROD", "BC00011"), well("00004", "ABAN", "UND", "BC00010")])
        conn.execute(insert(db.bc_well_production), [prod("00001", "2026-07", 300.0, 0.0, "BC00010"),
                                                     prod("00001", "2026-08", 300.0, 0.0, "BC00010"),
                                                     prod("00002", "2026-08", 0.0, 31.0, "BC00010"),
                                                     prod("00003", "2026-08", 600.0, 0.0, "BC00011")])
        conn.execute(insert(db.bc_completions), [dict(work_key="1", wa_num="00001", event="00", date="2025-03-01",
                                                      activity="FRAC", formation_code="5000", operator_ba="BC00010")])
        conn.execute(insert(db.bc_facilities), [
            dict(facility_id="BC00000001", facility_name="NW BATTERY", facility_type="Battery Site", operator_ba="BC00010",
                 status="Active", location="A-001-A/094-A-01", latitude=56.0, longitude=-121.0, location_precision="well site"),
            dict(facility_id="BC00000002", facility_name="NW TEST", facility_type="Test Facility", operator_ba="BC00010",
                 status="Cancelled", location=None, latitude=56.0, longitude=-121.0, location_precision="well site"),
            dict(facility_id="BC00000003", facility_name="NW HUB", facility_type="Water Hub", operator_ba="BC00010",
                 status="Active", location=None, latitude=None, longitude=None, location_precision=None)])
        put_rows(conn, db.facility_volumes, [dict(production_month="2026-08", facility_id="BC00000001",
                                                        operator_ba_id="BC00010", activity_id="PROD", product_id="GAS",
                                                        province="BC", volume=1000.0)])
        conn.execute(insert(db.facility_operator_history), [
            dict(facility_id="BC00000001", province="BC", operator_ba="BC00011", start_month="2020-01", end_month="2024-05"),
            dict(facility_id="BC00000001", province="BC", operator_ba="BC00010", start_month="2024-05", end_month=None)])
        conn.execute(insert(db.bc_incidents), [
            dict(incident_id="I1", date="2025-01-01", site_type="Pipeline", permit_holder="Northwind BC",
                 product="Natural Gas", volume_m3=2.0, latitude=56.004, longitude=-121.0),
            dict(incident_id="I2", date="2019-01-01", site_type="Pipeline", permit_holder="Northwind BC",
                 product="Natural Gas", volume_m3=None, latitude=56.03, longitude=-121.0)])
        conn.execute(insert(db.bc_dormant_wells), [dict(wa_num="00002", operator_name="Northwind BC", dormancy_status="Dormant",
                                                        dormancy_date="2023-12-31")])
        conn.execute(insert(db.business_associates), [dict(ba_code="BC00010", province="BC", legal_name="Northwind BC"),
                                                      dict(ba_code="BC00011", province="BC", legal_name="Prairie BC")])
        conn.execute(insert(db.bc_pipelines), [
            dict(segment_id="000000027-1", line_type="Gathering", status="Active", length_m=900.0, operator_name="Northwind BC",
                 approval_date="2007-09-13", paths="[[[-121.0, 56.0], [-121.05, 56.02]]]"),
            dict(segment_id="000000028-1", line_type="Transmission", status="Active", length_m=5000.0,
                 operator_name="Some Utility Inc.", approval_date="1990-01-01", paths="[[[-122.0, 57.0], [-122.1, 57.1]]]")])
        conn.execute(insert(db.company_links), [dict(source="bcer_registers", published_name="Northwind BC", ba_code="BC00010",
                                                     method="name")])
        conn.execute(insert(db.loads), [dict(source="bcer", unit="silver", rows=1, loaded_at="2026-10-20T00:00:00")])
    from backend.pipeline.step3_conformed import conformed
    conformed.build_conformed(temp_pipeline)  # the map reads the conformed tables, as after an update
    return map_data


def _rows(table):
    return [dict(zip(table["fields"], row)) for row in table["rows"]]


WORLD = [-180, -90, 180, 90]
SQUARE = [(-121.2, 55.9), (-120.9, 55.9), (-120.9, 56.1), (-121.2, 56.1)]     # wells 00001 and 00002
SMALL = [(-121.05, 55.95), (-120.95, 55.95), (-120.95, 56.05), (-121.05, 56.05)]  # well 00001 only


def test_map_view_compact_and_filtered(map_db):
    view = map_db.view(WORLD)
    wells = {r["id"]: r for r in _rows(view["wells"])}
    assert view["wells"]["fields"][:4] == ["id", "lat", "lon", "province"]
    assert set(wells) == {"00001", "00002", "00003"}
    assert wells["00001"]["location"] == "A-001-A/094-A-01" and wells["00001"]["label"] == "WA 00001"
    assert _rows(view["facilities"])[0]["location"] == "A-001-A/094-A-01"
    assert (wells["00001"]["status"], wells["00002"]["status"], wells["00002"]["dormant"]) == ("producing", "suspended", 1)
    assert wells["00001"]["boe_day"] == round(2 * 300 * GAS_BOE / 365, 1), "last 12 months to the latest month"
    assert [r["id"] for r in _rows(view["facilities"])] == ["BC00000001"], "cancelled left out, unplaced not drawn"
    assert [r["to"] for r in _rows(view["moves"])] == ["BC00010"]
    assert {r["id"] for r in _rows(view["incidents"])} == {"bcer:I1", "bcer:I2"}
    only = map_db.view(WORLD, {"BC00011"})
    assert [r["id"] for r in _rows(only["wells"])] == ["00003"] and not only["incidents"]["rows"]
    north = map_db.view([-123, 56.5, -121.5, 57.5])
    assert [r["id"] for r in _rows(north["wells"])] == ["00003"], "only the points in the view"
    assert [r["id"] for r in _rows(map_db.view(WORLD, statuses=["suspended"])["wells"])] == ["00002"]
    assert not map_db.view(WORLD, layers=["wells"])["facilities"]["rows"], "layers switched off send nothing"


def test_map_view_sends_a_grid_when_too_many(map_db, monkeypatch):
    monkeypatch.setitem(map_db.VIEW_LIMITS, "wells", 2)
    view = map_db.view(WORLD)
    assert not view["wells"]["rows"] and view["totals"]["wells"] == 3
    assert sum(r[2] for r in view["grids"]["wells"]["rows"]) == 3, "every well counted in a cell"


def test_map_summary(map_db):
    layers = map_db.layers()
    assert layers["latest_month"] == "2026-08" and layers["operators"]["BC00010"][0] == "Northwind BC"
    assert layers["counts"]["wells"] == 3 and layers["counts"]["statuses"] == {"producing": 2, "suspended": 1}
    w, s, e, n = layers["extent"]
    assert layers["provinces"]["BC"]["wells"] == 3 and -122 <= w < -121.9 and 56 <= s < 56.1 and -121.1 < e <= -121 and 56.9 < n <= 57


def test_unplaced_points_counted_not_drawn(map_db):
    layers = map_db.layers()
    assert layers["unplaced"] == {"wells": 1, "facilities": 1}
    assert map_details.detail("well", "00004")["lat"] is None, "a detail still answers for an unplaced well"


def test_selection_counts_each_well_once(map_db):
    s = map_selection.selection(wells=["00001"], facilities=[], shapes=[SQUARE, SMALL])
    assert s["totals"]["wells"] == 2 and s["totals"]["by_status"] == {"producing": 1, "suspended": 1}
    assert [r["wells"] for r in s["shapes"]] == [2, 1]
    assert s["totals"]["facilities"] == 1 and s["totals"]["moves_since_2022"] == 1
    assert s["totals"]["incidents_5y"] == 1, "the 2019 incident is older than 5 years"
    assert s["operators"] == [["BC00010", "Northwind BC", 1.0]]


def test_selection_production_is_wells_only(map_db):
    s = map_selection.selection(wells=[], facilities=[], shapes=[SQUARE])
    expected = (300 * GAS_BOE + 31 * OIL_BOE) / DAYS_AUG
    assert s["totals"]["boe_day_latest"] == round(expected, 1), "facility BC00000001's 1000 gas isn't added"
    assert s["monthly"]["months"][-1] == "2026-08" and s["monthly"]["boe_day"][-1] == round(expected, 1)


def test_inside_polygon():
    import numpy as np
    from backend.app.pages.map_data import inside
    lon, lat = np.array([0.5, 1.5, 0.5, 1.5, 5.0]), np.array([0.5, 0.5, 1.5, 1.5, 5.0])
    assert inside(lon, lat, [(0, 0), (2, 0), (2, 2), (0, 2)]).tolist() == [True, True, True, True, False]
    ell = [(0, 0), (2, 0), (2, 1), (1, 1), (1, 2), (0, 2)]  # the notch is the top-right square
    assert inside(lon, lat, ell).tolist() == [True, True, True, False, False]


def test_well_detail_history_and_nearby_incident(map_db):
    d = map_details.detail("well", "00001")
    assert (d["name"], d["operator"], d["status"], d["field"]) == ("WELL ONE", "BC00010", "producing", "ADSETT")
    assert d["production"]["months"] == ["2026-07", "2026-08"] and d["production"]["gas_e3m3"] == [300.0, 300.0]
    assert d["fracs"] == 1 and [f["id"] for f in d["facilities"]] == ["BC00000001"]
    assert [i["id"] for i in d["incidents_nearby"]] == ["bcer:I1"], "0.45 km away, not the one 3.3 km away"
    f = map_details.detail("facility", "BC00000001")
    assert [p["operator"] for p in f["operators"]] == ["BC00011", "BC00010"] and f["precision"] == "well site"
    assert f["production"] == {"months": ["2026-08"], "prod_gas": [1000.0]}
    assert map_details.detail("incident", "bcer:I1")["product"] == "Natural Gas"
    assert map_details.detail("well", "99999") is None


def test_export_zip_files(map_db):
    import io
    import zipfile
    data = map_selection.export_zip(wells=[], facilities=[], shapes=[SQUARE])
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert sorted(z.namelist()) == ["monthly_totals.csv", "selected_wells.csv"]
        wells = z.read("selected_wells.csv").decode()
    assert "00001" in wells and "00002" in wells and "00003" not in wells and "map_id,province,licence" in wells


def test_status_categories():
    """Well statuses as the map colours them, every province; storage, source and disposal count as injection, as in
    Alberta's counts; Alberta's active thermal wells (a type, no mode) as producing."""
    from backend.app.pages.map_data import _status
    assert [_status(m, k) for m, k in (("ACT", "PROD"), ("ACT", "INJ"), ("ACT", "DISP"), ("ACT", "SRC"), ("ACT", "STOR"),
                                       ("ACT", "OBS"), ("SUSP", "PROD"), ("ABAN", "UND"), ("ABNZ", "PROD"), ("CANC", "UND"),
                                       (None, None))] == [
        "producing", "injection", "injection", "injection", "injection", "other", "suspended", "abandoned", "abandoned",
        "other", "other"]
    assert [_status(m, k) for m, k in (("FLOW", None), ("PUMP", None), ("GASLFT", None), (None, "SAGD"), (None, "INJ"),
                                       ("ABZONE", None), ("ACTIVE", "PROD"), ("ACTIVE", "INJ"), ("SUSP", None))] == [
        "producing", "producing", "producing", "producing", "injection", "abandoned", "producing", "injection", "suspended"]


# ---------- the API ----------

@pytest.fixture
def map_client(map_db, monkeypatch):
    """The web app over map_db; target "BC Target" = BC00010's group, "AB Only" = an Alberta-only group."""
    from fastapi import HTTPException
    from fastapi.testclient import TestClient
    from backend.app import server
    from backend.app.routes import map as map_routes

    def codes(target):
        groups = {"BC Target": ("Northwind", ["BC00010"]), "AB Only": ("Alberta Co", ["T001"])}
        if target not in groups:
            raise HTTPException(status_code=404, detail="not on the list")
        return groups[target]
    monkeypatch.setattr(map_routes, "_target_codes", codes)
    map_routes._pipelines_answers.clear()
    return TestClient(server.app)


def test_map_search_for_one_company_group(map_client, monkeypatch):
    """operator = a company group's name (the Snapshot page's picker): only that group's wells and facilities."""
    from backend.app.pages import incident_log
    monkeypatch.setattr(incident_log, "_group_names", lambda conn: {"BC00010": "NORTHWIND", "T001": "ALBERTA CO"})
    every = map_client.get("/map/search", params={"q": "well"}).json()
    mine = map_client.get("/map/search", params={"q": "well", "operator": "NORTHWIND"}).json()
    assert {f["id"] for f in mine} == {"00001", "00002"} and len(every) > len(mine)
    assert map_client.get("/map/search", params={"q": "well", "operator": "NOBODY"}).json() == []


def test_map_endpoints(map_client):
    layers = map_client.get("/map/layers", headers={"Accept-Encoding": "gzip"})
    assert layers.status_code == 200 and layers.headers.get("content-encoding") == "gzip"
    assert {"counts", "extent", "operators", "latest_month", "unplaced"} <= set(layers.json())
    mine = map_client.get("/map/layers", params={"target": "BC Target"}).json()
    assert mine["target"] == ["BC Target"] and mine["counts"]["wells"] == 2
    assert mine["targets"] == [{"name": "BC Target", "codes": ["BC00010"]}], "each operator's codes, for its colour"
    both = map_client.get("/map/layers", params={"target": ["BC Target", "AB Only"]}).json()
    assert both["target"] == ["BC Target", "AB Only"] and both["counts"]["wells"] == 2
    three = map_client.get("/map/layers", params={"target": ["BC Target", "AB Only", "BC Target"]})
    assert three.status_code == 400, "at most 2 operators"
    assert map_client.get("/map/layers", params={"target": "Nobody"}).status_code == 404
    view = map_client.get("/map/view", params={"bbox": "-180,-90,180,90", "target": "BC Target"}).json()
    assert {r[0] for r in view["wells"]["rows"]} == {"00001", "00002"}
    assert map_client.get("/map/view", params={"bbox": "1,2,3"}).status_code == 400
    found = map_client.get("/map/search", params={"q": "well one"}).json()
    assert [(f["kind"], f["id"]) for f in found] == [("well", "00001")]
    assert map_client.get("/map/detail", params={"kind": "well", "id": "00001"}).json()["name"] == "WELL ONE"
    assert map_client.get("/map/detail", params={"kind": "well", "id": "99999"}).status_code == 404
    assert len(map_client.get("/map/pipelines", params={"target": "BC Target"}).json()["features"]) == 1
    body = {"wells": [], "facilities": [], "shapes": [[[-121.2, 55.9], [-120.9, 55.9], [-120.9, 56.1], [-121.2, 56.1]]]}
    assert map_client.post("/map/selection", json=body).json()["totals"]["wells"] == 2
    export = map_client.post("/map/export", json=body)
    assert export.status_code == 200 and export.headers["content-type"] == "application/zip"
    assert "map_selection_" in export.headers["content-disposition"]


def test_map_layers_for_a_target_without_bc(map_client):
    layers = map_client.get("/map/layers", params={"target": "AB Only"}).json()
    assert all(layers["counts"][k] == 0 for k in ("wells", "facilities", "incidents", "dormant", "moves"))


def test_map_selection_rejects_bad_shapes(map_client):
    two_points = {"shapes": [[[-121.2, 55.9], [-120.9, 55.9]]]}
    off_globe = {"shapes": [[[-121.2, 95.0], [-120.9, 55.9], [-120.9, 56.1]]]}
    assert map_client.post("/map/selection", json=two_points).status_code == 400
    assert map_client.post("/map/selection", json=off_globe).status_code == 400
    assert map_client.post("/map/export", json=two_points).status_code == 400


def test_details_are_valid_json(map_db):
    """Details of points with missing values (no operator name in a history period, no location, no field) still encode
    as JSON: missing is null, never NaN."""
    import json
    for kind, item in (("well", "00001"), ("well", "00004"), ("facility", "BC00000001"), ("facility", "BC00000003"),
                       ("incident", "bcer:I1"), ("incident", "bcer:I2")):
        json.dumps(map_details.detail(kind, item), allow_nan=False)
    json.dumps(map_db.layers(), allow_nan=False)
    json.dumps(map_db.view(WORLD), allow_nan=False)
    json.dumps(map_selection.selection([], [], [[(-121.2, 55.9), (-120.9, 55.9), (-120.9, 56.1)]]), allow_nan=False)


def test_selection_follows_shown_statuses_and_layers(map_db):
    """Totals count only what the map shows: wells of the shown statuses, and only the shown layers."""
    s = map_selection.selection(wells=[], facilities=[], shapes=[SQUARE], statuses=["producing"], layers=["wells"])
    assert s["totals"]["wells"] == 1 and s["totals"]["by_status"] == {"producing": 1}
    assert s["totals"]["boe_day_latest"] == round(300 * GAS_BOE / DAYS_AUG, 1)
    assert s["totals"]["facilities"] == 0 and s["totals"]["incidents_5y"] == 0 and s["totals"]["moves_since_2022"] == 0
    every = map_selection.selection(wells=[], facilities=[], shapes=[SQUARE])
    assert every["totals"]["wells"] == 2 and every["totals"]["facilities"] == 1, "no filters = everything"


def test_bc_well_events_found_by_key_not_by_scanning(map_db):
    """A BC well's completion events come from well_production by a range on its key (a LIKE scanned all ~11.5M rows:
    1.25 s of a 1.55 s click): exactly that licence's events, not a longer licence starting with the same digits."""
    from sqlalchemy import text
    from backend import db
    from backend.db import volume_store as VS
    with map_db.get_engine().begin() as conn:
        put_rows(conn, db.well_production, [{"well_id": w, "month": "2026-08", "province": "BC", "gas_e3m3": 1.0}
                                            for w in ("7-00", "7-02", "70-00", "7000-00")])
        assert map_details._bc_events(conn, "7") == ["00", "02"]
    # in a database, the same range searches the table's key (checked on SQLite with the table made for the check)
    from sqlalchemy import create_engine
    check = create_engine("sqlite://")
    db.well_production.create(check)
    q = VS.query(db.well_production, ["well_id"], {"well_id": VS.Range("7-", "7."), "province": "BC"}, distinct=True)
    with check.connect() as conn:
        sql = str(q.compile(conn.engine, compile_kwargs={"literal_binds": True}))
        plan = " ".join(str(r[-1]) for r in conn.execute(text("EXPLAIN QUERY PLAN " + sql)))
    assert "SEARCH" in plan and "SCAN well_production" not in plan, plan


def test_well_detail_names_its_formations(map_db):
    from sqlalchemy import insert, update
    from backend import db
    with map_db.get_engine().begin() as conn:
        conn.execute(update(db.bc_well_production).where(db.bc_well_production.c.wa_num == "00001").values(formation_code="5000"))
        conn.execute(insert(db.bc_codes), [dict(table_id="FORT", code="5000", description="MONTNEY")])
    from backend.pipeline.step3_conformed import conformed
    conformed.build_conformed(map_db.get_engine())  # BC's production is copied into well_production by this step
    map_db._cache.clear()
    assert map_details.detail("well", "00001")["formations"] == ["Montney"]
    assert map_db.layers()["formations"] == [["Montney", 1]], "a BC well's formations come from its production"
    assert [r["id"] for r in _rows(map_db.view(WORLD, formation="Montney")["wells"])] == ["00001"]
    assert map_details.detail("well", "00003")["formations"] == []



def test_map_pipelines_layer(map_db):
    """Pipelines as GeoJSON lines (sent only when the layer is switched on), each with its operator's code when its name
    links to one; an operator filter keeps its own."""
    lines = map_pipelines.pipelines()
    assert lines["type"] == "FeatureCollection" and len(lines["features"]) == 2
    one = next(f for f in lines["features"] if f["properties"]["id"] == "000000027-1")
    assert one["geometry"] == {"type": "MultiLineString", "coordinates": [[[-121.0, 56.0], [-121.05, 56.02]]]}
    assert (one["properties"]["operator"], one["properties"]["type"], one["properties"]["status"]) == ("BC00010", "Gathering", "Active")
    assert [f["properties"]["id"] for f in map_pipelines.pipelines({"BC00010"})["features"]] == ["000000027-1"]
    d = map_details.detail("pipeline", "000000027-1")
    assert (d["operator_name"], d["length_m"], d["approval_date"]) == ("Northwind BC", 900.0, "2007-09-13")


def test_selection_counts_pipeline_length(map_db):
    """A drawn area counts the pipelines with a route point inside it (their whole length), by type; only when the
    pipeline layer is shown."""
    s = map_selection.selection(wells=[], facilities=[], shapes=[SQUARE])
    assert s["totals"]["pipeline_km"] == 0.9 and s["pipelines"] == [["Gathering", 0.9]]
    hidden = map_selection.selection(wells=[], facilities=[], shapes=[SQUARE], layers=["wells"])
    assert hidden["totals"]["pipeline_km"] == 0 and hidden["pipelines"] == []


def test_selection_details_by_product_with_lists(map_db):
    d = map_selection.selection_details(wells=[], facilities=[], shapes=[SQUARE])
    m = d["monthly"]
    assert m["months"] == ["2026-07", "2026-08"] and m["wells_reporting"] == [1, 2]
    assert m["gas_e3m3_day"][-1] == round(300 / DAYS_AUG, 2) and m["oil_bbl_day"][-1] == round(31 * OIL_BOE / DAYS_AUG, 1)
    assert m["water_m3_day"] == [0.0, 0.0] and m["boe_day"][-1] == round((300 * GAS_BOE + 31 * OIL_BOE) / DAYS_AUG, 1)
    assert [o["operator"] for o in d["operators_monthly"]] == ["BC00010"]
    assert [w[0] for w in d["top_wells"]] == ["00001", "00002"], "largest 12-month boe first"
    assert d["facilities_by_type"] == [["Battery Site", 1]]
    assert [i["id"] for i in d["incidents"]] == ["bcer:I1"], "5 years only"
    assert d["moves"] == [{"month": "2024-05", "from": "BC00011", "from_name": "Prairie BC", "to": "BC00010",
                           "to_name": "Northwind BC", "facilities": 1}]


def test_selection_details_endpoint(map_client):
    body = {"wells": ["00003"], "facilities": [], "shapes": []}
    d = map_client.post("/map/selection/details", json=body).json()
    assert d["top_wells"][0][0] == "00003" and d["monthly"]["gas_e3m3_day"][-1] == round(600 / DAYS_AUG, 2)
    assert map_client.post("/map/selection/details", json={"shapes": [[[0, 0], [1, 1]]]}).status_code == 400


ORIGIN = {"Origin": "http://localhost:3000", "Accept-Encoding": "gzip"}


def test_server_errors_reach_the_page_as_json(map_client, monkeypatch):
    """An error inside a request comes back as JSON with the CORS header, so the page can show it (without the header
    the browser only says "Failed to fetch")."""
    from backend.app.pages import map_pipelines

    def broken(*a, **k):
        raise RuntimeError("database is locked")
    monkeypatch.setattr(map_pipelines, "pipelines", broken)
    res = map_client.get("/map/pipelines", params={"bbox": "-180,-90,180,90"}, headers=ORIGIN)
    assert res.status_code == 500 and res.json() == {"detail": "RuntimeError: database is locked"}
    assert res.headers.get_list("access-control-allow-origin") == ["http://localhost:3000"]


def test_pipeline_answers_kept_and_sent_with_one_cors_header(map_client, map_db, monkeypatch):
    """The same view asked twice is answered from the kept bytes (no new build), each answer with the CORS header
    once."""
    calls = []
    real = map_pipelines.pipelines
    monkeypatch.setattr(map_pipelines, "pipelines", lambda *a, **k: calls.append(1) or real(*a, **k))
    params = {"bbox": "-123,55,-120,58", "zoom": 8}
    first = map_client.get("/map/pipelines", params=params, headers=ORIGIN)
    second = map_client.get("/map/pipelines", params=params, headers=ORIGIN)
    assert first.status_code == second.status_code == 200 and first.content == second.content and len(calls) == 1
    assert second.headers.get_list("access-control-allow-origin") == ["http://localhost:3000"]
    assert {f["properties"]["id"] for f in second.json()["features"]} == {"000000027-1", "000000028-1"}


def test_pipelines_thinned_by_zoom(map_db):
    """Zoomed out, points closer than a pixel are dropped; each route keeps its first and last point."""
    from sqlalchemy import update
    from backend import db
    from backend.pipeline.step3_conformed import conformed
    path = "[[" + ",".join(f"[{-121 - i * 0.0001:.4f},56.0]" for i in range(50)) + ",[-121.05,56.02]]]"
    with map_db.get_engine().begin() as conn:
        conn.execute(update(db.bc_pipelines).where(db.bc_pipelines.c.segment_id == "000000027-1").values(paths=path))
    conformed.build_conformed(map_db.get_engine())
    map_db._cache.clear()
    full = next(f for f in map_pipelines.pipelines()["features"] if f["properties"]["id"] == "000000027-1")
    thin = next(f for f in map_pipelines.pipelines(zoom=6)["features"] if f["properties"]["id"] == "000000027-1")
    full_line, thin_line = full["geometry"]["coordinates"][0], thin["geometry"]["coordinates"][0]
    assert len(full_line) == 51 and len(thin_line) < 6
    assert thin_line[0] == [-121.0, 56.0] and thin_line[-1] == [-121.05, 56.02]


def test_pipelines_for_an_operator_in_a_view(map_db):
    """An operator filter with a view and a province, as the map asks (pandas gives the operator mask read-only:
    narrowing it in place failed with "output array is read-only")."""
    lines = map_pipelines.pipelines({"BC00010"}, bbox=[-123, 55, -120, 58], province="BC", zoom=8)
    assert [f["properties"]["id"] for f in lines["features"]] == ["000000027-1"]


# ---------- the township grid ----------

def test_township_grid_alberta_first_kept_and_served(map_client, tmp_path, monkeypatch):
    """Townships from Alberta's grid and Canada's; a township both have comes from Alberta's; each gets an outline and a
    label point; the grid is fetched once and kept; /map/grid sends it gzipped."""
    import gzip
    import json
    from backend.app.pages import survey_grid
    box = lambda x, y: [[[x, y], [x + 0.1, y], [x + 0.1, y + 0.1], [x, y + 0.1], [x, y]]]
    alberta = [{"attributes": {"TWP": 24, "RGE": 1, "M": 5}, "geometry": {"rings": box(-114.1, 51.0)}}]
    canada = [{"attributes": {"TWP": 24, "RGE": 1, "MERIDIAN": "W5"}, "geometry": {"rings": box(-114.2, 50.9)}},
              {"attributes": {"TWP": 1, "RGE": 1, "MERIDIAN": "W2 "}, "geometry": {"rings": box(-102.1, 49.0)}}]
    calls = []

    def layer(url, fields):
        calls.append(url)
        if url == survey_grid.ALBERTA:
            return alberta
        return canada
    monkeypatch.setattr(survey_grid, "_layer", layer)
    monkeypatch.setattr(survey_grid, "GRID_FILE", str(tmp_path / "grid.json.gz"))

    grid = json.loads(gzip.decompress(survey_grid.grid_gzip()))
    outlines = {f["properties"]["label"]: f for f in grid["features"] if f["properties"].get("line")}
    labels = {f["properties"]["label"]: f for f in grid["features"] if not f["properties"].get("line")}
    assert sorted(outlines) == sorted(labels) == ["T1 R1 W2", "T24 R1 W5"]
    assert outlines["T24 R1 W5"]["properties"]["source"] == "ab"
    assert outlines["T24 R1 W5"]["geometry"]["coordinates"] == box(-114.1, 51.0)
    assert outlines["T1 R1 W2"]["properties"]["source"] == "canada"
    assert labels["T24 R1 W5"]["geometry"]["coordinates"] == [-114.05, 51.05]

    survey_grid.grid_gzip()
    assert len(calls) == 2  # kept: the second call reads the file
    answer = map_client.get("/map/grid", headers={"Accept-Encoding": "gzip"})
    assert answer.status_code == 200 and len(answer.json()["features"]) == 4
    assert len(calls) == 2


# ---------- stepping through what the filters keep ----------

def test_step_through_filtered_wells_and_facilities(map_client, map_db):
    """The wells the filters keep (placed ones only), best producers first, then the facilities; the index wraps both
    ways; statuses, operators, province and the layers shown narrow it; no index = the counts only."""
    everything = map_table.step(None)
    assert (everything["wells"], everything["facilities"], everything["total"]) == (3, 1, 4)
    assert everything["item"] is None
    items = [map_table.step(i)["item"] for i in range(4)]
    wells = [i for i in items if i["kind"] == "well"]
    assert [i["kind"] for i in items] == ["well", "well", "well", "facility"]
    assert sorted(w["id"] for w in wells) == ["00001", "00002", "00003"]
    assert [w["boe_day"] or 0 for w in wells] == sorted([w["boe_day"] or 0 for w in wells], reverse=True)
    assert items[3]["id"] == "BC00000001" and items[3]["lat"] is not None
    assert map_table.step(4)["item"] == items[0] and map_table.step(-1)["item"] == items[3]   # wraps
    producing = map_table.step(0, statuses=["producing"])
    assert producing["wells"] == 2 and producing["item"]["status"] == "producing"
    assert map_table.step(0, codes={"BC00011"})["wells"] == 1
    assert map_table.step(0, codes={"BC00011"})["item"]["id"] == "00003"
    only_facilities = map_table.step(0, layers=["facilities"])
    assert (only_facilities["wells"], only_facilities["total"]) == (0, 1)
    assert map_table.step(0, province="AB")["total"] == 0 and map_table.step(0, province="AB")["item"] is None
    answer = map_client.get("/map/step", params={"index": 1, "statuses": "producing", "layers": "wells,facilities"})
    assert answer.status_code == 200 and answer.json()["total"] == 3 and answer.json()["index"] == 1


def test_field_filter_with_formation_and_stepping(map_client, map_db):
    """A field keeps its wells only (counts, the stepper, the view, a selection); the field list narrows to the
    operators and province shown; /map/layers takes `field` and lists `fields`."""
    from sqlalchemy import update
    from backend import db
    with map_db.get_engine().begin() as conn:
        conn.execute(update(db.well_infrastructure).where(db.well_infrastructure.c.licence_number == "00003")
                     .values(field_name="BUICK CREEK"))
    map_db._cache.clear()
    summary = map_db.layers()
    assert summary["fields"] == [["ADSETT", 2], ["BUICK CREEK", 1]]
    assert map_db.layers(codes={"BC00011"})["fields"] == [["BUICK CREEK", 1]]
    buick = map_db.layers(field="BUICK CREEK")
    assert buick["counts"]["wells"] == 1 and buick["field"] == "BUICK CREEK"
    assert map_table.step(0, field="BUICK CREEK", layers=["wells"])["item"]["id"] == "00003"
    assert map_table.step(None, field="ADSETT", layers=["wells"])["total"] == 2
    shown = map_db.view([-123, 55, -120, 58], field="ADSETT")
    assert sorted(r[0] for r in shown["wells"]["rows"]) == ["00001", "00002"]
    chosen = map_selection.selection(["00001", "00003"], [], [], field="ADSETT")
    assert chosen["totals"]["wells"] == 1
    answer = map_client.get("/map/layers", params={"field": "BUICK CREEK"})
    assert answer.status_code == 200 and answer.json()["counts"]["wells"] == 1


# ---------- the map's table ----------

def test_map_table_pages_sorts_and_exports_what_the_filters_keep(map_client, map_db):
    """The table lists the points the filters keep (the stepper's order: best producers first), 100 a page; sorts by a
    column; can keep only the view; its CSV holds every filtered row; facilities have their own columns."""
    import csv
    import io
    everything = map_table.table("wells")
    assert (everything["total"], everything["page"], everything["pages"]) == (3, 0, 1)
    ids = [r[everything["fields"].index("id")] for r in everything["rows"]]
    stepped = [map_table.step(i, layers=["wells"])["item"]["id"] for i in range(3)]
    assert ids == stepped, "the same order as the stepper"
    assert {"label", "name", "operator", "operator_name", "status", "field", "formation", "boe_day", "lat", "lon"} <= \
        set(everything["fields"])
    producing = map_table.table("wells", statuses=["producing"])
    assert producing["total"] == 2
    by_id = map_table.table("wells", sort="id", desc=True)
    assert [r[0] for r in by_id["rows"]] == ["00003", "00002", "00001"]
    assert map_table.table("wells", size=2, page=1)["rows"][0][0] == ids[2], "the second page of 2"
    from sqlalchemy import update
    from backend import db
    with map_db.get_engine().begin() as conn:   # an empty name sorts as a blank: last
        conn.execute(update(db.well_locations).where(db.well_locations.c.licence_number == "00001").values(well_name=""))
    import os
    map_db._cache.clear()
    if os.path.exists(map_db.CACHE_FILE):   # the saved copy too (same loads times, so it would be read back)
        os.remove(map_db.CACHE_FILE)
    names = [r[everything["fields"].index("name")] for r in map_table.table("wells", sort="name")["rows"]]
    assert names == ["WELL THREE", "WELL TWO", ""]
    assert map_table.table("wells", bbox=[-121.5, 55.5, -120.5, 56.5])["total"] == 2, "only the view"
    facilities = map_table.table("facilities")
    assert facilities["total"] == 1 and facilities["rows"][0][facilities["fields"].index("id")] == "BC00000001"
    assert "type" in facilities["fields"]
    with pytest.raises(ValueError):
        map_table.table("wells", sort="nope")

    answer = map_client.get("/map/table", params={"kind": "wells", "statuses": "producing", "page": 0})
    assert answer.status_code == 200 and answer.json()["total"] == 2
    assert map_client.get("/map/table", params={"kind": "pipes"}).status_code == 400
    exported = map_client.get("/map/table.csv", params={"kind": "wells", "statuses": "producing"})
    assert exported.status_code == 200 and "attachment" in exported.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(exported.text)))
    assert len(rows) == 2 and {"Well", "Operator", "Status"} <= set(rows[0])


def test_map_table_lists_a_selection(map_client, map_db):
    """The table can keep only a selection (points picked + points inside drawn areas, with the map's filters), and
    its CSV the same; the web endpoints take it as a POST body."""
    import csv
    import io
    area = [[-121.2, 55.9], [-120.8, 55.9], [-120.8, 56.1], [-121.2, 56.1]]   # around wells 00001 and 00002
    picked = map_table.table("wells", selection={"wells": [], "facilities": [], "shapes": [area]})
    assert sorted(r[0] for r in picked["rows"]) == ["00001", "00002"] and picked["total"] == 2
    one = map_table.table("wells", selection={"wells": ["00003"], "facilities": [], "shapes": []})
    assert [r[0] for r in one["rows"]] == ["00003"]
    assert map_table.table("wells", statuses=["producing"],
                        selection={"wells": [], "facilities": [], "shapes": [area]})["total"] == 1, "filters still apply"
    facilities = map_table.table("facilities", selection={"wells": [], "facilities": [], "shapes": [area]})
    assert [r[0] for r in facilities["rows"]] == ["BC00000001"]

    body = {"kind": "wells", "page": 0, "shapes": [area]}
    answer = map_client.post("/map/table", json=body)
    assert answer.status_code == 200 and answer.json()["total"] == 2
    exported = map_client.post("/map/table.csv", json=body)
    assert exported.status_code == 200 and len(list(csv.DictReader(io.StringIO(exported.text)))) == 2
    assert map_client.post("/map/table", json={**body, "shapes": [[[0, 0], [1, 1]]]}).status_code == 400


def test_map_cache_prepared_once_then_ready(map_db, tmp_path, monkeypatch):
    """An update's last step builds the map's cache and saves it; asked again with no new data it is ready at once,
    and a fresh process (the web app after a terminal update) loads the saved one instead of building it."""
    import os
    monkeypatch.setattr(map_db, "CACHE_FILE", str(tmp_path / "map.pkl"))
    built, seconds = map_db.prepare()
    assert built is True and seconds >= 0 and os.path.exists(map_db.CACHE_FILE)
    assert map_db.prepare()[0] is False, "nothing changed: ready"
    map_db._cache.clear()   # another process
    builds = []
    real = map_db._build
    monkeypatch.setattr(map_db, "_build", lambda conn: builds.append(1) or real(conn))
    assert map_db.prepare()[0] is False and builds == [], "loaded from the saved file, not built"


def test_map_cache_kept_beside_its_database(tmp_path):
    """Atlas's own database keeps its map cache in data/cache; another SQLite file (DATABASE_URL, e.g. a copy used for
    checks) keeps one beside itself, so a second backend on a copy never replaces the real database's saved cache."""
    import os
    from backend.app.pages import map_data
    from backend.core.config import DATA_DIR
    copy = tmp_path / "copy" / "atlas.db"
    assert map_data._cache_file({}) == os.path.join(DATA_DIR, "cache", "map.pkl")
    assert map_data._cache_file({"DATABASE_URL": f"sqlite:///{copy.as_posix()}"}) \
        == os.path.join(str(copy.parent), "cache", "map.pkl")


def test_formation_and_field_filters_keep_only_those_inactive_wells(map_db):
    """The inactive / dormant wells layer follows the formation and field filters like the wells do (counts and the
    view), so picking a field never leaves other fields' dormant wells on the map."""
    import os
    from sqlalchemy import update
    from backend import db
    with map_db.get_engine().begin() as conn:   # the dormant well 00002 in its own field
        conn.execute(update(db.well_infrastructure).where(db.well_infrastructure.c.licence_number == "00002")
                     .values(field_name="KOBES"))
    map_db._cache.clear()
    if os.path.exists(map_db.CACHE_FILE):
        os.remove(map_db.CACHE_FILE)
    assert map_db.layers()["counts"]["dormant"] == 1
    assert map_db.layers(field="ADSETT")["counts"]["dormant"] == 0, "another field: its dormant well left out"
    assert map_db.layers(field="KOBES")["counts"]["dormant"] == 1
    box = [-123, 55, -120, 58]
    assert map_db.view(box, field="ADSETT")["dormant"]["rows"] == []
    assert [r[0] for r in map_db.view(box, field="KOBES")["dormant"]["rows"]] == ["00002"]


# ── The cache's memory layout (2026-11-05) ──────────────────────────────────────────────────────────────────────

def test_cache_memory_layout(map_db):
    """Repeated text as categories, the route points' segment numbers as int32, no id -> row dictionary, and the
    production matrices memory-mapped from their files once saved and loaded again."""
    import numpy as np
    d = map_db._data()
    assert str(d["wells"].status.dtype) == "category" and str(d["facilities"].status.dtype) == "category"
    assert d["pipe_points"]["seg"].dtype == np.int32
    assert "by_id" not in d and map_db.row_of(d, "00001") == int(np.flatnonzero(d["wells"].id.astype(str) == "00001")[0])
    assert map_db.row_of(d, "nope") is None
    map_db._cache.clear()
    d = map_db._data()                                            # from the saved copy
    assert isinstance(d["matrix"], np.memmap) and all(isinstance(m, np.memmap) for m in d["products"].values())


def test_old_or_incomplete_saved_cache_is_rebuilt(map_db, monkeypatch):
    import glob
    import os
    map_db._data()
    map_db._cache.clear()
    built = []
    map_db._data(built)
    assert built == [], "the saved copy is read back"
    map_db._cache.clear()                                         # closed, as at a new start
    import gc
    gc.collect()
    for path in glob.glob(os.path.join(os.path.dirname(map_db.CACHE_FILE), "*.npy"))[:1]:
        os.remove(path)                                           # one matrix file lost
    map_db._data(built)
    assert built == [True], "rebuilt, not a crash"
    monkeypatch.setattr(map_db, "CACHE_VERSION", map_db.CACHE_VERSION + 1)   # a cache saved by an older layout
    map_db._cache.clear()
    map_db._data(built)
    assert built == [True, True]


def test_filters_with_values_not_on_the_map(map_db):
    empty = map_db.layers(codes=["ZZZZ"])
    assert empty["counts"]["wells"] == 0
    assert map_db.layers(formation="No Such Formation")["counts"]["wells"] == 0
    assert map_db.view(WORLD, formation="No Such Formation")["wells"]["rows"] == []


# ── Facility and pipeline status filters (2026-11-05) ───────────────────────────────────────────────────────────

def test_facility_status_groups_cover_every_value(map_db):
    groups = map_db.facility_status_group
    assert [groups(v) for v in ("Active", "New", "Construction Completed")] == ["active"] * 3
    assert [groups(v) for v in ("Permit Approved", "Under Construction")] == ["planned"] * 2
    assert [groups(v) for v in ("Suspended", "Inactive", "Nonreporting")] == ["suspended"] * 3
    assert [groups(v) for v in ("Abandoned", "Removed", "Retired", "Reccertified", "Recexempt", "Cancelled")] == ["closed"] * 6
    assert [groups(v) for v in (None, "COR", "Something new")] == ["unknown"] * 3


def test_pipeline_status_groups_cover_every_value(map_db):
    groups = map_db.pipeline_status_group
    assert [groups(v) for v in ("Operating", "Active", "New")] == ["in_service"] * 3
    assert [groups(v) for v in ("Permitted", "Under Construction - New", "Under Construction - Amendment",
                                "To Be Constructed")] == ["planned"] * 4
    assert [groups(v) for v in ("Discontinued", "Deactivated")] == ["discontinued"] * 2
    assert [groups(v) for v in ("Abandoned", "Removed")] == ["abandoned"] * 2
    assert [groups(v) for v in ("Out of Jurisdiction", None, "Odd")] == ["other"] * 3


def test_facility_and_pipeline_status_filters_apply_everywhere(map_db):
    """Two more facilities (suspended, closed) and an abandoned pipeline beside the fixture's; each filter keeps only
    the groups asked for, in the view, the counts, the stepper, the table, a selection and the pipelines."""
    from sqlalchemy import insert
    from backend import db
    with map_db.get_engine().begin() as conn:
        conn.execute(insert(db.facility_locations), [
            dict(facility_id="BC00000004", province="BC", facility_name="SUSP PLANT", facility_type="Gas Plant",
                 operator_ba="BC00010", status="Suspended", latitude=56.001, longitude=-121.001),
            dict(facility_id="BC00000005", province="BC", facility_name="OLD SITE", facility_type="Battery Site",
                 operator_ba="BC00010", status="Removed", latitude=56.002, longitude=-121.002)])
        conn.execute(insert(db.pipeline_segments), [
            dict(province="BC", segment_id="000000029-1", line_type="Gathering", status="Abandoned", length_m=300.0,
                 operator_ba="BC00010", operator_name="Northwind BC", paths="[[[-121.0, 56.0], [-121.01, 56.01]]]")])
    map_db._cache.clear()
    summary = map_db.layers()
    assert summary["counts"]["facility_statuses"] == {"active": 1, "planned": 0, "suspended": 1, "closed": 1, "unknown": 0}
    assert summary["counts"]["pipeline_statuses"] == {"in_service": 2, "planned": 0, "discontinued": 0, "abandoned": 1,
                                                      "other": 0}
    ids = lambda table: sorted(r[table["fields"].index("id")] for r in table["rows"])
    view = map_db.view(WORLD, facility_statuses=["active", "suspended"])
    assert ids(view["facilities"]) == ["BC00000001", "BC00000004"]
    assert map_db.view(WORLD, facility_statuses=[])["facilities"]["rows"] == []           # every group off
    step = map_table.step(layers=["facilities"], facility_statuses=["closed"])
    assert step["facilities"] == 1
    table = map_table.table("facilities", facility_statuses=["closed"])
    assert table["total"] == 1 and table["rows"][0][0] == "BC00000005"
    box = [[-121.1, 55.9], [-120.9, 55.9], [-120.9, 56.1], [-121.1, 56.1]]
    picked = map_selection.selection([], [], [box], facility_statuses=["active"], pipeline_statuses=["in_service"])
    assert picked["totals"]["facilities"] == 1
    lines = lambda kw: sorted(f["properties"]["id"] for f in map_pipelines.pipelines(**kw)["features"])
    assert lines({}) == ["000000027-1", "000000028-1", "000000029-1"]
    assert lines({"pipeline_statuses": ["abandoned"]}) == ["000000029-1"]
    assert lines({"pipeline_statuses": []}) == []


def test_well_id_index_ready_with_the_cache(map_db):
    """The well id index is made with the cache (built, or loaded from the saved copy), never lazily by a request, so a
    request can't store an index of the old wells into a cache rebuilt meanwhile."""
    d = map_db._data()
    assert "_id_index" in d and len(d["_id_index"]) == len(d["wells"])
    map_db._cache.clear()
    d = map_db._data()                                            # from the saved copy
    assert "_id_index" in d and map_db.row_of(d, "00001") is not None


def test_compare_follows_the_map_filters(map_db):
    """Compare: each operator's wells as the map shows them, summed per month (wells' production, never facilities')."""
    c = map_selection.compare([["BC00010"], ["BC00011"]])
    assert c["months"][-1] == "2026-08" and [g["wells"] for g in c["groups"]] == [3, 1]
    northwind, prairie = (g["monthly"] for g in c["groups"])
    assert northwind["boe_day"][-1] == round((300 * GAS_BOE + 31 * OIL_BOE) / DAYS_AUG, 1), "facility gas isn't added"
    assert northwind["oil_bbl_day"][-1] == round(31 * OIL_BOE / DAYS_AUG, 1) and prairie["gas_e3m3_day"][-1] == round(600 / DAYS_AUG, 2)
    shown = map_selection.compare([["BC00010"]], statuses=["producing"])["groups"][0]
    assert shown["wells"] == 1 and shown["monthly"]["boe_day"][-1] == round(300 * GAS_BOE / DAYS_AUG, 1), "the status ticks"
    assert map_selection.compare([["BC00010"]], province="AB")["groups"][0]["wells"] == 0
    assert map_selection.compare([["BC00010"]], layers=["facilities"])["groups"][0]["wells"] == 0, "wells layer off"
    assert map_selection.compare([["BC00010"]], field="NOWHERE")["groups"][0]["wells"] == 0


def test_compare_details_per_operator(map_db):
    """Compare's More details: each operator's wells by status, formations and largest wells, under the same filters."""
    c = map_selection.compare([["BC00010"], ["BC00011"]], details=True)
    northwind, prairie = c["groups"]
    assert sum(northwind["by_status"].values()) == 3 and northwind["by_status"]["producing"] == 1
    assert [w[0] for w in northwind["top_wells"]][0] == "00001", "largest first"
    assert prairie["by_status"] == {"producing": 1} and [w[0] for w in prairie["top_wells"]] == ["00003"]
    assert "formations" in northwind
    shown = map_selection.compare([["BC00010"]], statuses=["producing"], details=True)["groups"][0]
    assert shown["by_status"] == {"producing": 1}
    assert "by_status" not in map_selection.compare([["BC00010"]])["groups"][0], "only when asked"


def test_rate_filter_keeps_wells_in_the_range(map_db):
    """The Rate filter ("lo-hi" avg boe/d, the 12-month average): at least the low end, below the high end; either end
    may be open; it narrows the map's counts, the selection and Compare like the formation and field filters."""
    d = map_db._data()
    rate = dict(zip(d["wells"].id, d["wells"].boe_day))
    gas = rate["00003"]                                          # 600 gas (10³m³) in the year, as 00001
    assert rate["00001"] == gas > rate["00002"] > 0 and rate["00004"] == 0
    assert map_db.rate_range("500-1000") == (500.0, 1000.0) and map_db.rate_range("-100") == (None, 100.0)
    assert map_db.rate_range("") is None and map_db.rate_range("abc") is None and map_db.rate_range("-") is None
    kept = lambda r: set(d["wells"].id.values[map_db._rate_mask(d, r)])
    assert kept(f"{gas}-") == {"00001", "00003"}, "the low end is kept"
    assert kept(f"-{gas}") == {"00002", "00004"}, "the high end isn't"
    assert map_db.layers(rate=f"{gas}-")["counts"]["wells"] < map_db.layers()["counts"]["wells"]
    assert [g["wells"] for g in map_selection.compare([["BC00010"], ["BC00011"]], rate=f"{gas}-")["groups"]] == [1, 1]
    box = [[-123.0, 55.0], [-120.0, 55.0], [-120.0, 58.0], [-123.0, 58.0], [-123.0, 55.0]]
    assert map_selection.selection([], [], [box], rate=f"-{gas}")["totals"]["wells"] == 1, "00002 (00004 has no place)"


def test_top_filter_keeps_the_best_wells_of_what_the_other_filters_keep(map_db):
    """Top N: the N wells with the highest 12-month rate among the operator's (and province's) wells kept by the other
    well filters; wells that didn't produce never count; the same wells in the counts, the stepper and the selection."""
    d = map_db._data()
    ids = lambda mask: set(d["wells"].id.values[mask])
    assert map_db._top_count("25") == 25 and map_db._top_count("0") is None and map_db._top_count("x") is None
    assert map_db._top_count(10 ** 6) == map_db.TOP_MAX
    assert ids(map_db.wells_mask(d, top=1, codes=["BC00010"])) == {"00001"}, "Northwind's best"
    assert ids(map_db.wells_mask(d, top=10, codes=["BC00010"])) == {"00001", "00002"}, "00004 never produced"
    assert ids(map_db.wells_mask(d, top=1, codes=["BC00011"])) == {"00003"}
    assert map_db.layers(["BC00010"], top=1)["counts"]["wells"] == 1
    box = [[-123.0, 55.0], [-120.0, 55.0], [-120.0, 58.0], [-123.0, 58.0], [-123.0, 55.0]]
    assert map_selection.selection([], [], [box], ["BC00010"], top=1)["totals"]["wells"] == 1


def test_data_filter_keeps_wells_with_every_kind_asked(map_db):
    """The Data filter (Home's Filters): wells that have every kind of data ticked; drilling and casing are BC's, frac =
    a disclosure or BC frac stages, files = the wells the routes found shared files on; it narrows counts and selections."""
    d = map_db._data()
    d["_bc_facts"] = {"00001": {"drill_days": 12, "frac_stages": None}, "00002": {"drill_days": 9, "frac_stages": 30},
                      "00003": {"drill_days": None, "frac_stages": None}}
    d["_bc_casings"] = {"00001": [{"type": "PROD"}]}
    d["_frac_fluids"] = {("BC", "00003"): {"water_m3": 900.0}}
    d.pop("has_masks", None)
    ids = lambda has: set(d["wells"].id.values[map_db._has_mask(d, has)])
    assert map_db.has_filter("") is None and map_db.has_filter("nonsense") is None
    assert map_db.has_filter("casing,drilling").kinds == ("drilling", "casing"), "in HAS_KINDS order"
    assert ids(map_db.has_filter("drilling")) == {"00001", "00002"}
    assert ids(map_db.has_filter("frac")) == {"00002", "00003"}, "BC stages or a disclosure"
    assert ids(map_db.has_filter("drilling,casing")) == {"00001"}, "every kind asked"
    assert ids(map_db.has_filter(["files"], ["00003"])) == {"00003"}
    assert ids(map_db.has_filter("files")) == set(), "no file found"
    assert map_db.layers(has=map_db.has_filter("frac"))["counts"]["wells"] < map_db.layers()["counts"]["wells"]
    box = [[-123.0, 55.0], [-120.0, 55.0], [-120.0, 58.0], [-123.0, 58.0], [-123.0, 55.0]]
    assert map_selection.selection([], [], [box], has=map_db.has_filter("casing"))["totals"]["wells"] == 1


def test_compare_by_producing_month(map_db):
    """Compare lines wells up by producing month: a well producing in the data's first month (00001) may have started
    earlier, so it's left out of the aligned curves; 00002 and 00003 start in 2026-08 (month 1)."""
    c = map_selection.compare([["BC00010"], ["BC00011"]])
    northwind, prairie = c["groups"]
    assert northwind["scope"] == "all" and northwind["aligned_wells"] == 1 and northwind["older"] == 1
    assert northwind["aligned"]["count"] == [1] and northwind["aligned"]["boe"]["p50"] == [round(31 * OIL_BOE / DAYS_AUG, 1)]
    assert [line["id"] for line in northwind["aligned"]["lines"]] == ["00002"], "under 3 wells: each well's own line"
    assert prairie["aligned"]["gas"]["p50"] == [round(600 / DAYS_AUG, 2)]
    assert prairie["figures"]["latest"] == pytest.approx(600 * GAS_BOE / DAYS_AUG) and prairie["figures"]["ip3"] is None
    assert [row[0] for row in northwind["list"]] == ["00001", "00002", "00004"]
    assert c["place"] is None, "no side has 3 wells to place a single well among"


def test_compare_picked_wells_ignore_the_filters(map_db):
    """A side switched to Picked takes only its operator's picked wells, whatever the status ticks; the other side keeps
    the map's wells."""
    c = map_selection.compare([["BC00010"], ["BC00011"]], statuses=["producing"], picks=["00002", "00003"],
                       scopes=["picked", "all"])
    northwind, prairie = c["groups"]
    assert northwind["scope"] == "picked" and northwind["wells"] == 1, "00002 is suspended but picked"
    assert northwind["monthly"]["oil_bbl_day"][-1] == round(31 * OIL_BOE / DAYS_AUG, 1)
    assert prairie["scope"] == "all" and prairie["wells"] == 1
    auto = map_selection.compare([["BC00010"], ["BC00011"]], picks=["00002"], scopes=["auto", "auto"])["groups"]
    assert [g["scope"] for g in auto] == ["picked", "all"], "auto: Picked once a side has a pick"
    assert auto[0]["picks"] == [["00002", "WELL TWO"]] and auto[1]["picks"] == []


def test_compare_places_a_single_well_among_the_other_side():
    """One well against a side of 3+: its percentile by 12-month cumulative, ties counted half."""
    one = {"_ip3": np.array([5.0]), "_cum12": np.array([20.0])}
    many = {"_ip3": np.array([1.0, 2.0, 3.0, 4.0]), "_cum12": np.array([10.0, 20.0, 30.0, np.nan])}
    place = map_compare._single_place([one, many], [np.array([True]), np.array([True] * 4)])
    assert place == {"side": 0, "metric": "cum12", "pctl": 50, "of": 3}
    few = {"_ip3": np.array([1.0, 9.0, 3.0]), "_cum12": np.array([10.0, np.nan, np.nan])}
    assert map_compare._single_place([one, few], [np.array([True]), np.array([True] * 3)])["metric"] == "ip3"


def test_compare_aligned_curves_and_figures():
    """By producing month: P50 across wells, 3-month rate = the first 3 months' volume over their days, 12-month
    cumulative only for wells with 12 months."""
    days = np.full(14, 30.0)
    volumes = np.array([[0, 300, 300, 300] + [300] * 10, [0, 0, 600, 600] + [0] * 10], dtype=float)
    cols = map_compare._producing_columns(volumes, np.array([1, 2]))
    assert list(cols[1, :3]) == [2, 3, -1], "a well's producing months only: it stopped after two"
    rate, vol, dd = map_compare._aligned(volumes, days, cols)
    assert rate[0, 0] == 10.0 and rate[1, 0] == 20.0 and np.isnan(rate[1, 2])
    assert np.nansum(vol[0, :12]) == 3600
    gap = np.array([[0, 300, 0, 0, 600] + [0] * 9], dtype=float)
    assert list(map_compare._producing_columns(gap, np.array([1]))[0, :3]) == [1, 4, -1], "downtime isn't a month"


def test_bc_well_facts_in_details_and_the_table(map_db):
    """A BC well's drilling and completion facts (bc_well_metrics, worked out as Benchmarks does) come with its Details
    and as the table's BC columns; a reach longer than the hole is a bad coordinate and is dropped; other wells have
    none."""
    from sqlalchemy import insert
    from backend import db
    with map_db.get_engine().begin() as conn:
        conn.execute(insert(db.bc_well_metrics), [
            dict(wa_num="00001", spud_date="2021-01-01", rig_release_date="2021-01-21", drill_days=20, td_m=5000,
                 reach_m=2500, rig="PRECISION 546", target_formation="5000", target_top_md=2100, frac_stages=40,
                 treated_m=2400, frac_first="2021-03-01", frac_last="2021-03-10", campaign_days_per_well=20, horizontal=1)])
        conn.execute(insert(db.bc_well_metrics), [dict(wa_num="00003", td_m=1000, reach_m=4000, horizontal=0)])
        conn.execute(insert(db.bc_codes), [dict(table_id="FORT", code="5000", description="MONTNEY")])
    map_db._cache.clear()
    facts = map_details.detail("well", "00001")["drilling"]
    assert (facts["td_m"], facts["reach_m"], facts["frac_stages"], facts["rig"]) == (5000, 2500, 40, "PRECISION 546")
    assert facts["metres_per_day"] == 250 and facts["stage_spacing"] == 60 and facts["frac_days"] == 10
    assert facts["target_formation"] and facts["target_formation"].lower() == "montney"
    assert map_details.detail("well", "00003")["drilling"]["reach_m"] is None, "a reach past the hole's length"
    assert map_details.detail("well", "00002")["drilling"] is None
    t = map_table.table("wells", sort="md", desc=True)
    f = t["fields"]
    assert {"md", "reach", "drill_days", "drill_rate", "stages", "treated"} <= set(f)
    assert [r[f.index("md")] for r in t["rows"]][:2] == [5000, 1000], "deepest first"


def test_frac_water_and_proppant_per_well(map_db):
    """A well's frac disclosures, added up: water and proppant in its Details (BC's proppant marked an estimate) and the
    table's columns; a well without any has none."""
    from sqlalchemy import insert
    from backend import db
    with map_db.get_engine().begin() as conn:
        conn.execute(insert(db.bcer_frac_disclosures), [
            dict(wa_num="00001", frac_date="2025-03-01", water_m3=10000.0, proppant_pct=20.0, total_pct=100.0, proppant_t=2500.0),
            dict(wa_num="00001", frac_date="2025-09-01", water_m3=5000.0, proppant_pct=0.0, total_pct=100.0, proppant_t=None)])
    map_db._cache.clear()
    ff = map_details.detail("well", "00001")["frac_fluids"]
    assert (ff["water_m3"], ff["proppant_t"], ff["estimated"], ff["disclosures"]) == (15000.0, 2500.0, True, 2)
    assert (ff["first"], ff["last"]) == ("2025-03-01", "2025-09-01")
    assert map_details.detail("well", "00003")["frac_fluids"] is None
    jobs = map_details.detail("well", "00001")["frac_jobs"]
    assert [(j["date"], j["end"], j["days"], j["water_m3"]) for j in jobs] == [
        ("2025-09-01", "2025-09-01", 1, 5000.0), ("2025-03-01", "2025-03-01", 1, 10000.0)], "newest first; BC: one date"
    assert jobs[1]["estimated"] == 1 and jobs[1]["proppant_t"] == 2500.0
    assert map_details.detail("well", "00003")["frac_jobs"] is None
    t = map_table.table("wells", sort="frac_water", desc=True)
    f = t["fields"]
    first = t["rows"][0]
    assert (first[f.index("id")], first[f.index("frac_water")], first[f.index("proppant")]) == ("00001", 15000.0, 2500.0)


def test_well_detail_lists_its_frac_chemicals(map_db):
    """A well's Details carry every ingredient its frac disclosures list, newest job first and in disclosure order
    within a job; a well without any has none (no Chemicals page)."""
    from sqlalchemy import insert
    from backend import db
    row = dict(province="BC", licence="00001", purpose_filed=None, supplier="Trican", pct_additive=None)
    with map_db.get_engine().begin() as conn:
        conn.execute(insert(db.frac_chemicals), [
            {**row, "job_date": "2025-03-01", "seq": 1, "purpose": "Carrier", "trade_name": "Water",
             "ingredient": "water", "cas": "7732-18-5", "pct_fluid": 85.0, "mass_kg": 8_500_000.0},
            {**row, "job_date": "2025-03-01", "seq": 2, "purpose": "Biocide", "trade_name": "BIO-1",
             "ingredient": "glutaraldehyde", "cas": "111-30-8", "pct_fluid": 0.01, "mass_kg": 1000.0},
            {**row, "job_date": "2025-09-01", "seq": 1, "purpose": "Friction reducer", "trade_name": "FR-1",
             "ingredient": "secret polymer", "cas": "Trade secret", "pct_fluid": 0.05, "mass_kg": None}])
    map_db._cache.clear()
    chem = map_details.detail("well", "00001")["chemicals"]
    assert [(c["date"], c["ingredient"]) for c in chem] == [
        ("2025-09-01", "secret polymer"), ("2025-03-01", "water"), ("2025-03-01", "glutaraldehyde")]
    bio = chem[2]
    assert (bio["purpose"], bio["trade"], bio["supplier"], bio["cas"], bio["pct"], bio["kg"]) == (
        "Biocide", "BIO-1", "Trican", "111-30-8", 0.01, 1000.0)
    assert chem[0]["kg"] is None
    assert map_details.detail("well", "00003")["chemicals"] is None


def test_operator_drilling_is_its_wells_spudded_since_2022(map_db):
    """The Operators page's Activity, Spuds: the wells the operator holds spudded since 2022, with BC's rig release, drill
    days and depth; older spuds, wells with no spud and another operator's wells aren't in it."""
    from backend.app.pages.operator_drilling import operator_drilling
    d = map_db._data()
    d["_well_extra"] = {("BC", "00001"): ("2024-05-02", "Horizontal"), ("BC", "00002"): ("2019-01-10", None),
                        ("BC", "00003"): ("2025-01-01", None)}
    d["_bc_facts"] = {"00001": {"rig_release_date": "2024-05-20", "drill_days": 18, "td_m": 5200.0}}
    out = operator_drilling(["BC00010"])["wells"]
    rows = [dict(zip(out["fields"], r)) for r in out["rows"]]
    assert [r["licence"] for r in rows] == ["00001"], "00002 spudded before 2022, 00004 has none, 00003 isn't theirs"
    one = rows[0]
    assert one["id"] == "00001" and one["name"] == "WELL ONE" and one["month"] == "2024-05"
    assert (one["spud"], one["rig_release"], one["drill_days"], one["td_m"]) == ("2024-05-02", "2024-05-20", 18, 5200.0)


def test_operator_fracs_are_its_wells_jobs(map_db):
    """The Operators page's Fracs: the frac jobs on the wells the operator holds (the map's licensee), each with its map
    well id and name, water, proppant, additives and biocides; and the products pumped per month (base fluid left out).
    Another operator's well's job isn't in it."""
    from sqlalchemy import insert
    from backend import db
    from backend.app.pages.operator_fracs import operator_fracs
    with map_db.get_engine().begin() as conn:
        conn.execute(insert(db.bcer_frac_disclosures), [
            dict(wa_num="00001", frac_date="2025-03-01", operator="NW", water_m3=10000.0, proppant_pct=20.0,
                 total_pct=100.0, proppant_t=2500.0),
            dict(wa_num="00003", frac_date="2025-04-01", operator="OTHER", water_m3=5000.0, proppant_pct=20.0,
                 total_pct=100.0, proppant_t=1250.0)])
        row = dict(province="BC", purpose_filed=None, supplier="Trican", pct_additive=None, cas=None)
        conn.execute(insert(db.frac_chemicals), [
            {**row, "licence": "00001", "job_date": "2025-03-01", "seq": 1, "purpose": "Carrier", "trade_name": "Water",
             "ingredient": "water", "pct_fluid": 80.0, "mass_kg": 10_000_000.0},
            {**row, "licence": "00001", "job_date": "2025-03-01", "seq": 2, "purpose": "Biocide", "trade_name": "BIO-1",
             "ingredient": "glutaraldehyde", "pct_fluid": 0.01, "mass_kg": 1250.0},
            {**row, "licence": "00001", "job_date": "2025-03-01", "seq": 3, "purpose": "Biocide", "trade_name": "BIO-1",
             "ingredient": "methanol", "pct_fluid": 0.002, "mass_kg": 250.0},
            # a BC system listing: its water and sand aren't chemicals
            {**row, "licence": "00001", "job_date": "2025-03-01", "seq": 4, "purpose": "Multiple",
             "trade_name": "Slickwater", "ingredient": "Fresh Water", "pct_fluid": 70.0, "mass_kg": 8_750_000.0},
            {**row, "licence": "00001", "job_date": "2025-03-01", "seq": 5, "purpose": "Multiple",
             "trade_name": "Slickwater", "ingredient": "Crystalline silica", "cas": "14808-60-7", "pct_fluid": 9.0,
             "mass_kg": 1_125_000.0},
            {**row, "licence": "00003", "job_date": "2025-04-01", "seq": 1, "purpose": "Biocide", "trade_name": "BIO-2",
             "ingredient": "x", "pct_fluid": 0.01, "mass_kg": 600.0}])
    map_db._cache.clear()
    out = operator_fracs(["BC00010"])
    jobs = [dict(zip(out["jobs"]["fields"], r)) for r in out["jobs"]["rows"]]
    assert len(jobs) == 1
    job = jobs[0]
    assert (job["id"], job["name"], job["province"], job["month"], job["water_m3"], job["proppant_t"]) == (
        "00001", "WELL ONE", "BC", "2025-03", 10000.0, 2500.0)
    assert (job["date"], job["end"], job["days"]) == ("2025-03-01", "2025-03-01", 1), "BC: one frac date"
    assert job["estimated"] == 1 and job["biocide_kg"] == 1500.0 and job["biocides"] == "BIO-1"
    assert job["additive_pct"] == pytest.approx(0.012)
    products = [dict(zip(out["products"]["fields"], r)) for r in out["products"]["rows"]]
    assert products == [{"month": "2025-03", "province": "BC", "purpose": "Biocide", "trade": "BIO-1",
                         "supplier": "Trican", "jobs": 1, "kg": 1500.0}], "one product, its ingredients summed"
    assert operator_fracs(["NOBODY"])["jobs"]["rows"] == []


def test_a_frac_job_before_the_well_changed_hands_names_who_held_it(map_db):
    """A job on a well that moved to its current holder after the job's month was done by the seller (or earlier):
    the job carries the seller's name (the first move after the job). A job after the last move carries none."""
    from sqlalchemy import insert
    from backend import db
    from backend.app.pages.operator_fracs import operator_fracs
    with map_db.get_engine().begin() as conn:
        conn.execute(insert(db.bcer_frac_disclosures), [
            dict(wa_num="00001", frac_date=d, operator="NW", water_m3=1.0, proppant_pct=None, total_pct=None,
                 proppant_t=None) for d in ("2023-06-01", "2025-03-01")])
        move = dict(from_ba="BC00011", to_ba="BC00010", province="BC", licence_number="00001")
        conn.execute(insert(db.well_transfers), [
            {**move, "month": "2024-05", "from_name": "SELLER CO"},
            {**move, "month": "2022-01", "from_ba": "BC00099", "from_name": "FIRST CO", "to_ba": "BC00011"},
            # a move between the holder's own codes after the second job: not another operator
            {**move, "month": "2025-06", "from_ba": "BC00012", "from_name": "OWN CODE", "to_ba": "BC00010"}])
    map_db._cache.clear()
    out = operator_fracs(["BC00010", "BC00012"])
    jobs = {r[out["jobs"]["fields"].index("date")]: dict(zip(out["jobs"]["fields"], r)) for r in out["jobs"]["rows"]}
    assert jobs["2023-06-01"]["held_by"] == "SELLER CO"
    assert jobs["2025-03-01"]["held_by"] is None


def test_selection_lists_its_inactive_and_dormant_wells(map_db):
    """A selection's More details carries its liability: the inactive / dormant wells inside it, how long they have
    been, and who holds them (the dormant well 00002 here)."""
    box = [[-121.5, 55.5], [-120.5, 55.5], [-120.5, 56.5], [-121.5, 56.5], [-121.5, 55.5]]
    li = map_selection.selection_details([], [], [box])["liability"]
    assert (li["wells"], li["bc_dormant"], li["ab_inactive"]) == (1, 1, 0)
    assert li["oldest"][0][0] == "00002" and li["oldest"][0][3] == "2023-12-31" and li["by_operator"][0][1] == 1
    assert li["median_years"] is not None and li["median_years"] > 2


def test_map_table_has_licence_fluid_spud_direction_and_12_month_boe(map_db):
    """The wells table also carries licence, fluid, pool, 12-month boe, inactive, spud date and direction: spud and direction
    from the well records (any horizontal event makes the well horizontal), BC's well metrics where those are blank;
    sortable like any column (blanks last)."""
    from sqlalchemy import insert, update
    from backend import db
    with map_db.get_engine().begin() as conn:
        conn.execute(update(db.well_infrastructure).where(db.well_infrastructure.c.licence_number == "00001")
                     .values(spud_date="2021-05-01", drill_direction="HORIZONTAL"))
        conn.execute(insert(db.bc_well_metrics), [dict(wa_num="00002", spud_date="2019-02-03", horizontal=1)])
    map_db._cache.clear()
    t = map_table.table("wells", sort="spud", desc=True)
    f = t["fields"]
    assert {"licence", "fluid", "pool", "boe_12m", "inactive", "spud", "direction"} <= set(f)
    rows = {r[f.index("id")]: r for r in t["rows"]}
    assert (rows["00001"][f.index("spud")], rows["00001"][f.index("direction")]) == ("2021-05-01", "Horizontal")
    assert (rows["00002"][f.index("spud")], rows["00002"][f.index("direction")]) == ("2019-02-03", "Horizontal")
    assert rows["00003"][f.index("spud")] is None
    assert [r[f.index("id")] for r in t["rows"]] == ["00001", "00002", "00003"], "latest spud first, blank last"


def test_more_details_mix_breakdowns():
    """Selection More details' Mix charts: counts largest first with the rest as "Other", fluid codes named (an unknown
    code as filed), pipeline km grouped."""
    import pandas as pd
    values = pd.Series(["a"] * 5 + ["b"] * 3 + ["c", "d", None, " "])
    assert map_selection._counted(values, top=2) == [["a", 5], ["b", 3], ["Other", 2]]
    assert (map_selection._fluid_name("CR-OIL"), map_selection._fluid_name("GAS"), map_selection._fluid_name("UND"), map_selection._fluid_name(None)) == ("Oil", "Gas", "UND", None)
    pipes = pd.DataFrame({"length_m": [1500.0, 500.0, 2000.0], "status_group": ["in_service", "in_service", "abandoned"]})
    assert map_selection._km_by(pipes, pipes.status_group) == [["abandoned", 2.0], ["in_service", 2.0]] or \
        map_selection._km_by(pipes, pipes.status_group) == [["in_service", 2.0], ["abandoned", 2.0]]


def test_water_filter_keeps_wells_whose_frac_water_is_in_the_range(map_db):
    """The water range rides in the Data filter ("water:lo-hi", m³ of frac water as disclosed, the details window's
    figure): at least lo and below hi; wells without disclosed water never kept; it combines with the data kinds."""
    d = map_db._data()
    d["_bc_facts"] = {"00002": {"frac_stages": 30}}
    d["_frac_fluids"] = {("BC", "00001"): {"water_m3": 4000.0}, ("BC", "00002"): {"water_m3": 25000.0},
                         ("BC", "00003"): {"water_m3": None}}
    d.pop("has_masks", None)
    ids = lambda has: set(d["wells"].id.values[map_db._has_mask(d, has)])
    assert map_db.has_filter("water:-5000").water == (None, 5000.0)
    assert map_db.has_filter("water:nonsense") is None, "an unreadable range is no filter"
    assert ids(map_db.has_filter("water:-5000")) == {"00001"}
    assert ids(map_db.has_filter("water:20000-")) == {"00002"}
    assert ids(map_db.has_filter("water:0-")) == {"00001", "00002"}, "no water disclosed: not kept"
    assert ids(map_db.has_filter(["frac", "water:-5000"])) == {"00001"}, "every part asked"
    assert ids(map_db.has_filter(["drilling", "water:-5000"])) == set()
    assert map_db.layers(has=map_db.has_filter("water:20000-"))["counts"]["wells"] == 1


def test_satellite_imagery_is_maptilers_with_a_key_else_the_default(monkeypatch):
    """GET /map/satellite: None without ATLAS_MAPTILER_KEY (the maps keep EOX's imagery), MapTiler's tiles with it."""
    from fastapi.testclient import TestClient
    from backend.app import server
    client = TestClient(server.app)
    monkeypatch.delenv("ATLAS_MAPTILER_KEY", raising=False)
    assert client.get("/map/satellite").json() is None
    monkeypatch.setenv("ATLAS_MAPTILER_KEY", "test-key")
    got = client.get("/map/satellite").json()
    assert got["tiles"] == ["https://api.maptiler.com/tiles/satellite-v2/{z}/{x}/{y}?key=test-key"]
    assert got["tileSize"] == 512 and got["maxzoom"] == 22 and "MapTiler" in got["attribution"]
