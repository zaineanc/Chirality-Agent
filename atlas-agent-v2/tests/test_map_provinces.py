"""The map's Alberta and Saskatchewan data: the shapefile reader, per-well volumes from Petrinex's monthly files, the AER
and Saskatchewan sources' tables turned into the map's conformed tables, and the map over them (views, details,
selections), the same way as BC (test_map.py)."""
from helpers import put_rows
import io
import struct
import zipfile
import pandas as pd
import pytest
from backend.app.pages import map_details, map_pipelines, map_selection

GAS_BOE = 35.3147 / 6
OIL_BOE = 6.2898


def _shapefile(kind, shapes, fields, records):
    """A tiny shapefile (.shp, .dbf) as {name: bytes}: kind 1 = points [(x, y)], 3 = lines [[[(x, y), ...]]]."""
    bodies = []
    for shape in shapes:
        if kind == 1:
            bodies.append(struct.pack("<i2d", 1, *shape))
        else:
            points = [p for part in shape for p in part]
            starts, at = [], 0
            for part in shape:
                starts.append(at)
                at += len(part)
            body = struct.pack("<i4d2i", 3, 0, 0, 0, 0, len(shape), len(points)) + struct.pack(f"<{len(shape)}i", *starts)
            bodies.append(body + b"".join(struct.pack("<2d", *p) for p in points))
    records_bytes = b"".join(struct.pack(">2i", n + 1, len(b) // 2) + b for n, b in enumerate(bodies))
    shp = struct.pack(">i5ii", 9994, 0, 0, 0, 0, 0, (100 + len(records_bytes)) // 2) + struct.pack("<2i8d", 1000, kind, *[0] * 8)
    widths = [w for _, w in fields]
    header = struct.pack("<B3BIHH20x", 3, 26, 10, 26, len(records), 32 + 32 * len(fields) + 1, 1 + sum(widths))
    descriptors = b"".join(name.encode().ljust(11, b"\x00") + b"C" + b"\x00" * 4 + bytes([w, 0]) + b"\x00" * 14
                           for name, w in fields)
    rows = b"".join(b" " + b"".join(str(v).encode().ljust(w)[:w] for v, w in zip(r, widths)) for r in records)
    return {"shp": shp + records_bytes, "dbf": header + descriptors + b"\x0d" + rows + b"\x1a"}


def _zip(stem, files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for ext, data in files.items():
            z.writestr(f"{stem}.{ext}", data)
    return zipfile.ZipFile(io.BytesIO(out.getvalue()))


def test_shapefile_reader_points_and_lines():
    from backend.pipeline.common import shapefile
    points = _shapefile(1, [(-113.5, 53.4), (-110.0, 49.0)], [("FAC_ID", 11), ("STATUS", 8)],
                        [("ABBT0000001", "Active"), ("ABBT0000002", "")])
    a, g = shapefile.read(_zip("ST102_Facility_GCS_NAD83", points), "ST102_Facility_GCS_NAD83")
    assert list(a.FAC_ID) == ["ABBT0000001", "ABBT0000002"] and pd.isna(a.STATUS.tolist()[1])
    assert g == [(-113.5, 53.4), (-110.0, 49.0)]
    lines = _shapefile(3, [[[(-114.0, 51.0), (-114.1, 51.1)], [(-114.2, 51.2), (-114.3, 51.3), (-114.4, 51.4)]]],
                       [("ID", 4)], [("7",)])
    _, g = shapefile.read(_zip("Pipelines_GCS_NAD83", lines), "Pipelines_GCS_NAD83")
    assert [part.tolist() for part in g[0]] == [[[-114.0, 51.0], [-114.1, 51.1]], [[-114.2, 51.2], [-114.3, 51.3], [-114.4, 51.4]]]
    from backend.pipeline.step1_sources.aer_spatial import route
    assert route(g[0]) == "[[[-114.0,51.0],[-114.1,51.1]],[[-114.2,51.2],[-114.3,51.3],[-114.4,51.4]]]"


def test_per_well_volumes_from_a_monthly_file():
    """Each well event's volumes (rows whose From/To is a well), products as columns, zeros blank; a well's oil adds up
    to the file's production oil."""
    from backend.pipeline.step1_sources.petrinex_volumes import _well_totals
    row = lambda well, activity, product, volume: {"FromToID": well, "FromToIDType": "WI", "ActivityID": activity,
                                                   "ProductID": product, "Volume": volume}
    df = pd.DataFrame([row("ABWI1", "PROD", "OIL", 10.0), row("ABWI1", "PROD", "GAS", 2.0), row("ABWI1", "PROD", "OIL", 5.0),
                       row("ABWI2", "PROD", "WATER", 0.0), row("ABWI3", "INJ", "STEAM", 900.0),
                       row("ABWI4", "FUEL", "GAS", 1.0),
                       {"FromToID": "ABBT1", "FromToIDType": "BT", "ActivityID": "PROD", "ProductID": "OIL", "Volume": 99.0}])
    wells = _well_totals(df).set_index("well_id")
    assert sorted(wells.index) == ["ABWI1", "ABWI3"], "only wells, only the products the map uses, zero-only wells dropped"
    assert (wells.oil_m3["ABWI1"], wells.gas_e3m3["ABWI1"], wells.steam_inj_m3["ABWI3"]) == (15.0, 2.0, 900.0)
    assert pd.isna(wells.water_m3["ABWI1"])


def test_place_facilities_at_their_wells():
    from backend.pipeline.step3_conformed.conformed_map import place, dls_keys
    assert dls_keys("00/07-21-057-21W4/0") == (7, 21, 57, 21, 4) and dls_keys("16-006-19W2") == (None, 16, 6, 19, 2)
    wells = pd.DataFrame({"surface_location": ["07-21-057-21W4", "08-21-057-21W4", "01-01-001-01W4"],
                          "latitude": [53.0, 53.2, 49.0], "longitude": [-113.0, -113.2, -110.0]})
    placed = place(["07-21-057-21W4", "16-21-057-21W4", "05-30-057-21W4", "01-01-099-01W4"], wells)
    assert placed.location_precision.tolist()[:3] == ["well site", "section", "township"] and pd.isna(placed.location_precision[3])
    assert placed.latitude.tolist()[:2] == [53.0, 53.1]


@pytest.fixture
def province_map(temp_pipeline, monkeypatch):
    """Made-up Alberta and Saskatchewan data in the sources' own tables, then the conformed step. Alberta: licence
    0000001 (A001) with two events, one producing (PUMP), one abandoned zone: producing; oil 31 m³ in 2026-08 on its
    PUMP event; licence 0000002 (A001) abandoned, inactive. Facility ABBT0000001 (ST102 point). Release 20250001 (A001)
    at a point. Pipeline 51822 (A001). Saskatchewan: licence 87514 (00181) ACTIVE PROD, gas 300 in 2026-08, its
    completion at 06-01-050-05W2; facility SKBT0000001 in section 01-050-05W2 (no point: placed at its wells);
    incident 51832 (00181); flowline SK PS 1 (00181)."""
    from sqlalchemy import insert
    from backend import db
    from backend.app.pages import map_data
    from backend.pipeline.step3_conformed import conformed
    monkeypatch.setattr(map_data, "get_engine", lambda: temp_pipeline)
    map_data._cache.clear()
    event = lambda well_id, province, licence, ba, mode, kind=None, facility=None, pool=None: dict(
        well_id=well_id, province=province, licence_number=licence, licensee_ba=ba, status_mode=mode, status_type=kind,
        linked_facility_id=facility, pool_name=pool)
    with temp_pipeline.begin() as conn:
        conn.execute(insert(db.well_infrastructure), [
            event("ABWI100070102101W400", "AB", "0000001", "A001", "PUMP", facility="ABBT0000001", pool="CARDIUM A"),
            event("ABWI100070102101W402", "AB", "0000001", "A001", "ABZONE"),
            event("ABWI100010102101W400", "AB", "0000002", "A001", "ABAN"),
            event("SKWI106010105005W200", "SK", "87514", "00181", "ACTIVE", "PROD", facility="SKBT0000001")])
        conn.execute(insert(db.ab_well_locations), [
            dict(licence_number="0000001", surface_location="07-01-021-01W4", latitude=50.75, longitude=-110.0),
            dict(licence_number="0000002", surface_location="01-01-021-01W4", latitude=50.74, longitude=-110.0)])
        conn.execute(insert(db.sk_well_locations), [
            dict(well_id="SKWI106010105005W200", sk_licence="01Z001", well_name="SK ONE", surface_location="06-01-050-05W2",
                 latitude=53.28, longitude=-102.6, formation="Bakken, Torquay")])
        put_rows(conn, db.well_production, [
            dict(well_id="ABWI100070102101W400", month="2026-08", province="AB", oil_m3=31.0, gas_e3m3=None),
            dict(well_id="SKWI106010105005W200", month="2026-08", province="SK", oil_m3=None, gas_e3m3=300.0)])
        conn.execute(insert(db.ab_facility_locations), [
            dict(facility_id="ABBT0000001", facility_name="AB BATTERY", operator_ba="A001", subtype="Crude Oil Battery",
                 status="Operating", latitude=50.75, longitude=-110.01)])
        conn.execute(insert(db.volume_facilities), [
            dict(facility_id="SKBT0000001", province="SK", subtype_desc="CRUDE OIL SINGLE-WELL BATTERY", facility_name="SK BTY",
                 location="01-050-05W2", last_month="2026-08")])
        conn.execute(insert(db.facility_operator_history), [
            dict(facility_id="SKBT0000001", province="SK", operator_ba="00181", start_month="2020-01", end_month=None)])
        conn.execute(insert(db.incidents), [dict(incident_number="20250001", incident_date="2025-03-01", ba_code="A001",
                                                 licensee_name="Alberta One", source="Pipeline", substance="Crude Oil",
                                                 volume_released=2.0, volume_unit="m3", location="07-01-021-01W4")])
        conn.execute(insert(db.ab_release_locations), [dict(incident_number="20250001", location="07-01-021-01W4",
                                                            latitude=50.751, longitude=-110.0)])
        conn.execute(insert(db.sk_incidents), [dict(incident_id="51832", date="2026-10-22", site_type="Licenced Flowline",
                                                    operator_ba="00181", operator_name="SK ONE CO", substance="Gas",
                                                    volume_released=1000.0, latitude=53.281, longitude=-102.6)])
        conn.execute(insert(db.inactive_wells), [dict(licence_number="0000002", ba_code="A001", inactive_date="2020-05-31",
                                                      compliance_status="Compliant")])
        conn.execute(insert(db.ab_pipelines), [dict(segment_id="51822", status="Operating", substance="Natural Gas",
                                                    length_m=1200.0, operator_ba="A001", operator_name="Alberta One",
                                                    licence_line="11130-1", paths="[[[-110.0,50.75],[-110.01,50.76]]]")])
        conn.execute(insert(db.sk_pipelines), [dict(segment_id="SK PS 1", line_type="Flowline", status="Operating",
                                                    length_m=300.0, operator_ba="00181", operator_name="SK ONE CO",
                                                    paths="[[[-102.6,53.28],[-102.61,53.29]]]")])
        conn.execute(insert(db.business_associates), [dict(ba_code="A001", province="AB", legal_name="Alberta One"),
                                                      dict(ba_code="00181", province="SK", legal_name="SK One Co")])
    conformed.build_conformed(temp_pipeline)
    return map_data


def _rows(table):
    return [dict(zip(table["fields"], row)) for row in table["rows"]]


ALBERTA = [(-110.1, 50.7), (-109.9, 50.7), (-109.9, 50.8), (-110.1, 50.8)]


def test_alberta_and_saskatchewan_wells_on_the_map(province_map):
    view = province_map.view([-180, -90, 180, 90])
    wells = {r["id"]: r for r in _rows(view["wells"])}
    assert set(wells) == {"AB-0000001", "AB-0000002", "SK-87514"}
    assert (wells["AB-0000001"]["status"], wells["AB-0000002"]["status"]) == ("producing", "abandoned"), \
        "a licence takes the most active of its events"
    assert wells["AB-0000002"]["dormant"] == 1 and wells["AB-0000001"]["label"] == "Licence 0000001"
    assert wells["SK-87514"]["boe_day"] == round(300 * GAS_BOE / 365, 1)
    assert {r["id"] for r in _rows(view["facilities"])} == {"ABBT0000001", "SKBT0000001"}
    sk_fac = next(r for r in _rows(view["facilities"]) if r["id"] == "SKBT0000001")
    assert (sk_fac["lat"], sk_fac["precision"], sk_fac["operator"]) == (53.28, "section", "00181")
    assert {r["id"] for r in _rows(view["incidents"])} == {"aer:20250001", "sk:51832"}
    assert [r["id"] for r in _rows(view["dormant"])] == ["AB-0000002"]
    summary = province_map.layers()
    assert summary["provinces"]["AB"]["wells"] == 2 and summary["provinces"]["SK"]["wells"] == 1


def test_one_province_at_a_time(province_map):
    """The province filter: every layer, the summary (its extent too), search and selections keep that province's
    points only; the per-province counts stay whole, so the page knows which provinces an operator is in."""
    every = [-180, -90, 180, 90]
    sk = province_map.view(every, province="SK")
    assert [r["id"] for r in _rows(sk["wells"])] == ["SK-87514"] and [r["id"] for r in _rows(sk["incidents"])] == ["sk:51832"]
    assert {r["id"] for r in _rows(sk["facilities"])} == {"SKBT0000001"} and not sk["dormant"]["rows"]
    summary = province_map.layers(province="AB")
    assert summary["counts"]["wells"] == 2 and summary["counts"]["pipelines"] == 1
    assert summary["extent"][1] > 50 and summary["extent"][3] < 51, "Alberta's wells only"
    assert set(summary["provinces"]) == {"AB", "SK"}
    assert province_map.search("sk one", province="AB") == []
    s = map_selection.selection([], [], [[(-180, -90), (180, -90), (180, 90), (-180, 90)]], province="SK")
    assert s["totals"]["wells"] == 1 and s["totals"]["incidents_5y"] == 1
    assert [f["properties"]["id"] for f in map_pipelines.pipelines(province="AB")["features"]] == ["51822"]


def test_alberta_well_detail_and_selection(province_map):
    d = map_details.detail("well", "AB-0000001")
    assert (d["province"], d["licence"], d["operator_name"], d["formations"]) == ("AB", "0000001", "Alberta One", ["Cardium"])
    assert d["production"]["oil_m3"] == [31.0] and [f["id"] for f in d["facilities"]] == ["ABBT0000001"]
    assert [i["id"] for i in d["incidents_nearby"]] == ["aer:20250001"]
    f = map_details.detail("facility", "ABBT0000001")
    assert [w["id"] for w in f["wells"]] == ["AB-0000001"], "the wells linked to it in Petrinex"
    s = map_selection.selection(wells=[], facilities=[], shapes=[ALBERTA])
    assert s["totals"]["wells"] == 2 and s["totals"]["boe_day_latest"] == round(31 * OIL_BOE / 31, 1)
    assert s["pipelines"] == [["Natural Gas", 1.2]], "Alberta gives no line type: its substance instead"
    assert s["totals"]["incidents_5y"] == 1
    details = map_selection.selection_details(wells=[], facilities=[], shapes=[ALBERTA])
    assert details["formations"] == [["Cardium", 1.0]]
    assert map_details.detail("pipeline", "51822")["licence"] == "11130-1"
    assert map_details.detail("incident", "sk:51832")["holder"] == "SK ONE CO"


def test_saskatchewan_detail_search_and_pipelines(province_map):
    d = map_details.detail("well", "SK-87514")
    assert (d["name"], d["formations"], d["status"]) == ("SK ONE", ["Bakken"], "producing")
    assert [f["kind"] + ":" + f["id"] for f in province_map.search("sk one")] == ["well:SK-87514"]
    assert [f["label"] for f in province_map.search("0000002")] == ["Licence 0000002"], "an unnamed well by its licence"
    lines = map_pipelines.pipelines(bbox=[-103, 53, -102, 54])
    assert [f["properties"]["id"] for f in lines["features"]] == ["SK PS 1"] and lines["partial"] is False
    assert lines["features"][0]["geometry"]["coordinates"] == [[[-102.6, 53.28], [-102.61, 53.29]]]
    assert [f["properties"]["id"] for f in map_pipelines.pipelines({"A001"})["features"]] == ["51822"]


def test_formation_names():
    """Alberta pool names that name no formation are left out; Saskatchewan's completion lists are cleaned to names."""
    from backend.app.pages.map_data import _formation_label, sk_formation_names
    assert _formation_label("CARDIUM A") == "Cardium" and _formation_label("COMMINGLED POOL 001") is None
    assert [_formation_label(p) for p in ("A CARDIUM A", "CLEARWATER C2C", "MFP8528 BLUESKY", "BASAL BELLY RIVER BBB",
                                          "D-3 A", "UPPER MANNVILLE")] == [
        "Cardium", "Clearwater", "Bluesky", "Basal Belly River", "D-3", "Upper Mannville"]
    assert _formation_label("TEMP COMMINGLED CODE") is None and _formation_label("*** CONFIDENTIAL") is None
    assert sk_formation_names("SPARKY MEMBER [6000] - 50.00%, GENERAL PETROLEUM MEMBER [6200] - 50.00%") == [
        "Sparky Member", "General Petroleum Member"]
    assert sk_formation_names("Viking Formation [4500]") == ["Viking Formation"] and sk_formation_names(None) == []


def test_formation_filter(province_map):
    """The formations of the province (and operators) shown, A–Z with their wells; picking one keeps its wells only, in
    the view, the counts, the extent (the map frames them) and selections."""
    sk = province_map.layers(province="SK")
    assert sk["formations"] == [["Bakken", 1], ["Torquay", 1]], "every formation a completion lists"
    assert province_map.layers(province="AB")["formations"] == [["Cardium", 1]]
    assert [r["id"] for r in _rows(province_map.view([-180, -90, 180, 90], formation="Torquay")["wells"])] == ["SK-87514"]
    cardium = province_map.layers(formation="Cardium")
    assert cardium["counts"]["wells"] == 1 and cardium["counts"]["statuses"] == {"producing": 1}
    w, s, e, n = cardium["extent"]
    assert abs(s - 50.75) < 0.01 and abs(n - 50.75) < 0.01, "framed on that formation's wells"
    s = map_selection.selection([], [], [ALBERTA], formation="Cardium")
    assert s["totals"]["wells"] == 1, "licence 0000002 has no formation"
    assert province_map.layers(province="AB", formation="Bakken")["counts"]["wells"] == 0
