"""Water: the conformed frac_water table (step3_conformed/conformed_water.py), every province's frac water by source
in one vocabulary, with the straight-line haul from Alberta's filed source points."""
import pandas as pd
import pytest
from sqlalchemy import insert


def put(conn, table, rows):
    """Rows with different columns, one insert each."""
    for row in rows:
        conn.execute(insert(table), [row])


def test_source_kinds_in_one_vocabulary():
    from backend.pipeline.step3_conformed.conformed_water import kind_of
    assert kind_of("Surface Water - River") == "fresh_surface"
    assert kind_of("Surface Water - Runoff - High quality nonsaline") == "fresh_surface"
    assert kind_of("Groundwater - Non-saline less than or equal to 150m deep") == "fresh_ground"
    assert kind_of("Groundwater - Saline") == "saline"
    assert kind_of("Recycled Fracturing Water (treated at well site)") == "reused"
    assert kind_of("Oilfield Produced Water") == "reused"
    assert kind_of("Waste Water - Oilfield") == "reused"
    assert kind_of("Waste Water - Municipal") == "wastewater"
    assert kind_of("Municipal Water") == "municipal"
    assert kind_of("Central Water Distribution Facility - High quality nonsaline") == "central"
    assert kind_of("SALINE WATER") == "saline" and kind_of("Fresh water") == "fresh"
    assert kind_of("PROPANE") is None and kind_of(None) is None


def test_haul_km_is_the_straight_line_and_a_far_point_is_left_blank():
    from backend.pipeline.step3_conformed.conformed_water import haul_km
    km = haul_km(pd.Series([55.0, 55.0, None]), pd.Series([-118.0, -118.0, -118.0]),
                 pd.Series([55.1, 45.0, 55.0]), pd.Series([-118.0, -118.0, -118.0]))
    assert km[0] == pytest.approx(11.1, abs=0.1)
    assert pd.isna(km[1]) and pd.isna(km[2]), "over 300 km is a misplaced point; no point, no distance"


def test_conformed_frac_water_from_both_provinces(temp_pipeline):
    from backend import db
    from backend.pipeline.step3_conformed import conformed
    with temp_pipeline.begin() as conn:
        conn.execute(insert(db.ab_well_locations), [{"licence_number": "0437957", "latitude": 55.1, "longitude": -118.0}])
        conn.execute(insert(db.bc_well_locations), [{"wa_num": "12345", "latitude": 56.0, "longitude": -121.0}])
        put(conn, db.aer_frac_water_sources, [
            {"uwi": "00/04-12-062-07W6/0", "seq": 1, "licence": "0437957", "submitter_licencee_ba_id": "T001",
             "submission_date_time": "2025-02-27", "water_source_type": "Surface Water - River",
             "water_source_latitude": 55.0, "water_source_longitude": -118.0, "water_source_supplier": "AQUA LTD.",
             "water_diversion_authorization_id": "00322390-00-00",
             "water_diversion_authorization_type": "WATDL - Water Act Temporary Diversion Licence",
             "total_water_volume": 4518.0},
            {"uwi": "00/04-12-062-07W6/0", "seq": 2, "licence": "0437957", "submitter_licencee_ba_id": "T001",
             "submission_date_time": "2025-02-27", "water_source_type": "Recycled Fracturing Water (treated at well site)",
             "total_water_volume": 500.0}])
        conn.execute(insert(db.bc_well_metrics), [{"wa_num": "12345", "operator_ba": "BC00001"}])
        put(conn, db.bc_frac_treatments, [
            # 2024+: the saline / non-saline split filed
            {"wa_num": "12345", "seq": 1, "compltn_date": "2025-03-01", "base_fluid": "SALINE WATER",
             "saline_fluid_pumped_m3": 300.0, "nonsaline_fluid_pumped_m3": 100.0, "total_fluid_pumped_m3": 400.0},
            # before: the stage's base fluid says which; a stage of propane isn't water
            {"wa_num": "12345", "seq": 2, "compltn_date": "2025-03-01", "base_fluid": "Fresh Water",
             "total_fluid_pumped_m3": 250.0},
            {"wa_num": "12345", "seq": 3, "compltn_date": "2025-03-01", "base_fluid": "PROPANE",
             "total_fluid_pumped_m3": 90.0}])
    conformed.build_conformed(temp_pipeline)
    w = pd.read_sql(db.frac_water.select(), temp_pipeline)
    ab = w[w.province == "AB"].set_index("kind")
    river = ab.loc["fresh_surface"]
    assert (river.licence, river.uwi, river.date, river.operator_ba, river.water_m3, river.supplier, river.permit_id) == (
        "0437957", "00/04-12-062-07W6/0", "2025-02-27", "T001", 4518.0, "AQUA LTD.", "00322390-00-00")
    assert river.source_type == "Surface Water - River" and river.haul_km == pytest.approx(11.1, abs=0.1)
    assert ab.loc["reused"].water_m3 == 500.0 and pd.isna(ab.loc["reused"].haul_km), "no source point, no distance"
    bc = w[w.province == "BC"].set_index("kind")
    assert set(bc.index) == {"saline", "fresh"}
    assert (bc.loc["saline"].water_m3, bc.loc["fresh"].water_m3) == (300.0, 350.0)
    assert (bc.loc["saline"].licence, bc.loc["saline"].date, bc.loc["saline"].operator_ba) == ("12345", "2025-03-01", "BC00001")


# ── the Water page (backend/app/pages/water.py) ─────────────────────────────────────────────────────────────────

def _job(province, operator, date, lat, lon, water=1000.0):
    return {"province": province, "licence": operator + date, "operator": operator, "date": pd.Timestamp(date),
            "water_m3": water, "latitude": lat, "longitude": lon}


def test_bc_stages_within_a_month_are_one_job():
    from backend.app.pages.water import _bc_jobs
    stages = pd.DataFrame({"licence": ["00001", "00001", "00001", "00002"],
                           "date": ["2025-01-01", "2025-01-10", "2025-06-01", "2025-01-05"],
                           "water_m3": [100.0, 200.0, 50.0, 70.0], "operator_ba": ["BC1", "BC1", "BC1", "BC2"]})
    jobs = _bc_jobs(stages).sort_values(["licence", "date"])
    assert jobs.water_m3.tolist() == [300.0, 50.0, 70.0], "a well refracced months later is a second job"


def test_sharing_pairs_only_different_operators_close_in_place_and_time():
    from backend.app.pages.water import _sharing
    jobs = pd.DataFrame([_job("AB", "A", "2025-03-01", 55.0, -118.0),
                         _job("AB", "B", "2025-03-20", 55.02, -118.0),    # 2 km, 19 days: a pair
                         _job("AB", "A", "2025-03-05", 55.01, -118.0),    # same operator: never a pair with A
                         _job("AB", "C", "2025-03-02", 56.0, -118.0),     # 111 km away
                         _job("AB", "D", "2025-08-01", 55.0, -118.0)])    # months later
    out = _sharing(jobs)
    assert out["paired"] == 3, "both A jobs sit within reach of B's"
    assert out["pairs"] == 1, "one row per pair of operators, however many of their jobs meet"
    row = out["rows"][0]
    assert {row["a"], row["b"]} == {"A", "B"} and row["jobs"] == 3 and row["water_m3"] == 3000
    assert row["km"] == pytest.approx(1.1, abs=0.1), "the closest two of their jobs"


def test_suppliers_listed_only_when_they_serve_two_company_groups():
    from backend.app.pages.water import _suppliers
    fw = pd.DataFrame({"date": ["2025-01-01"] * 4, "supplier": ["Town of X", "TOWN OF X ", "Ranch", "Ranch"],
                       "operator_ba": ["A1", "B1", "A1", "A2"], "water_m3": [10.0, 20.0, 5.0, 5.0],
                       "haul_km": [3.0, 4.0, 1.0, 1.0]})
    out = _suppliers(fw, {"A1": "Group A", "A2": "Group A", "B1": "Group B"}, "2024-01-01")
    assert [r["name"] for r in out] == ["TOWN OF X"] and out[0]["operators"] == 2 and out[0]["water_m3"] == 30


def test_movements_count_each_delivery_once_and_name_cross_company_flows():
    from backend.app.pages.water import _movements
    rows = pd.DataFrame([
        # A's battery delivers 100 to B's disposal facility; B files the same move as a receipt
        {"production_month": "2025-09", "facility_id": "ABBT1", "operator_ba_id": "A1", "activity_id": "DISP",
         "product_id": "WATER", "from_to_id": "ABIF2", "from_to_type": "IF", "province": "AB", "volume": 100.0},
        {"production_month": "2025-09", "facility_id": "ABIF2", "operator_ba_id": "B1", "activity_id": "REC",
         "product_id": "WATER", "from_to_id": "ABBT1", "from_to_type": "BT", "province": "AB", "volume": 100.0},
        # A moves 50 inside its own company; a water source delivers 30 to A
        {"production_month": "2025-09", "facility_id": "ABBT1", "operator_ba_id": "A1", "activity_id": "DISP",
         "product_id": "WATER", "from_to_id": "ABIF3", "from_to_type": "IF", "province": "AB", "volume": 50.0},
        {"production_month": "2025-09", "facility_id": "ABIF3", "operator_ba_id": "A2", "activity_id": "REC",
         "product_id": "WATER", "from_to_id": "ABWS9", "from_to_type": "WS", "province": "AB", "volume": 30.0}])
    out = _movements(rows, {"A1": "Group A", "A2": "Group A", "B1": "Group B"})
    assert out["delivered_m3"] == 150 and out["cross_m3"] == 100 and out["cross_pct"] == pytest.approx(66.7)
    assert out["flows"] == [{"from": "Group A", "to": "Group B", "m3": 100, "facilities": 1, "type": "IF"}]
    assert out["sources"] == [{"name": "Group A", "m3": 30}]
    assert out["by_type"] == [{"type": "IF", "m3": 150, "share": 1.0}]
    assert _movements(pd.DataFrame(), {}) is None


def test_water_route_serves_the_page(monkeypatch):
    from fastapi.testclient import TestClient
    from backend.app import server
    from backend.app.pages import water
    seen = []

    def fake(province=None, operator=None, years=3, formation=None, source=None, kind=None):
        seen.append((province, operator, years, source))
        return {"provinces": ["AB"], "province": province, "mix": [], "figures": None}
    monkeypatch.setattr(water, "water", fake)
    data = TestClient(server.app).get("/industry/water?province=AB&operator=Acme&years=5&source=saline").json()
    assert data["province"] == "AB" and seen == [("AB", "Acme", 5, "saline")]


def test_years_and_source_shares_are_computed_for_the_page():
    from backend.app.pages.water import _by_year, _sources
    fw = pd.DataFrame({"date": ["2015-05-01", "2015-06-01", "2025-01-01", "2025-02-01"],
                       "kind": ["reused", "fresh_surface", "saline", "fresh_surface"],
                       "water_m3": [10.0, 90.0, 25.0, 75.0], "haul_km": [None, 5.0, 2.0, 8.0]})
    years = _by_year(fw)
    assert [y["year"] for y in years] == ["2015", "2025"]
    assert years[0]["reused_pct"] == 10.0 and years[1]["saline_pct"] == 25.0 and years[1]["haul_km"] == 8.0
    shares = _sources(fw, "2025-01-01")
    assert shares == [{"kind": "fresh_surface", "water_m3": 75, "share": 0.75},
                      {"kind": "saline", "water_m3": 25, "share": 0.25}]


def test_a_province_without_reused_water_has_no_reused_share():
    from backend.app.pages.water import _parts
    fw = pd.DataFrame({"province": "BC", "date": ["2025-01-01", "2025-02-01"], "kind": ["saline", "fresh"],
                       "water_m3": [10.0, 30.0], "haul_km": [None, None], "operator_ba": ["BC1", "BC1"],
                       "supplier": [None, None]})
    jobs = pd.DataFrame({"date": pd.to_datetime(["2025-01-01"])})
    out = _parts(fw, jobs, {"BC1": "Group"}, "2023-01-01")
    assert out["figures"]["reused_pct"] is None and out["figures"]["saline_pct"] == 25.0
    assert out["by_year"][0]["reused_pct"] is None and out["operators"][0]["reused_pct"] is None


# ── new water sources (pipeline/step1_sources/water_sources.py) ────────────────────────────────────────────────

def _disposal_xlsx():
    """The AER Active Disposal Well List's layout: a title, a date line, then the headers."""
    import io
    rows = [[None, None, "Active Disposal Well List"] + [None] * 7,
            [None, "Date: 2026-12-14"] + [None] * 8,
            ["Approval No.", "Approval \nHolder Name", "Scheme Status", "Scheme Type", "Scheme Sub Type",
             "Area or Field Name ", "Pretty Prod String UWI", "Pretty Well UWI", "Well Status Date",
             "Approval Effective Date"],
            ["9996C", " Shot Point  Resources Ltd.", "Active", "Disposal & Storage", "II", "TABER NORTH ",
             "00/03-34-010-15W4/0", "00/03-34-010-15W4/0", pd.Timestamp("2020-01-01"), pd.Timestamp("2021-06-23")],
            ["10013C", "SanLing Energy Ltd.", "Active", "Disposal & Storage", "Ib, II", "ATLEE-BUFFALO",
             "03/06-35-021-07W4/0", "03/06-35-021-07W4/0", None, pd.Timestamp("2016-08-15")],
            [None, None, None, None, None, None, None, None, None, None]]
    out = io.BytesIO()
    pd.DataFrame(rows).to_excel(out, header=False, index=False)
    return out.getvalue()


def test_aer_disposal_wells_read_as_filed():
    from backend.pipeline.step1_sources.water_sources import disposal_wells
    df = disposal_wells(_disposal_xlsx())
    assert len(df) == 2, "the blank line at the foot is not a well"
    first = df.iloc[0]
    assert first.approval_no == "9996C" and first.holder == "Shot Point Resources Ltd." and first.field == "TABER NORTH"
    assert first.uwi == "00/03-34-010-15W4/0" and first.well_status_date == "2020-01-01"
    assert first.approval_date == "2021-06-23" and first.list_date == "2026-12-14"
    assert df.sub_type[1] == "Ib, II" and pd.isna(df.well_status_date[1])


def test_bc_water_permits_read_from_the_map_service():
    import json
    from backend.pipeline.step1_sources.water_sources import water_permits
    feature = {"attributes": {"OG_WATER_SOURCE_PERMIT_ID": 11, "SHORT_TERM_WATER_USE_NUM": "0005002",
                              "POD_NUMBER": "PW1", "WATER_SOURCE_TYPE": "SW", "WATER_SOURCE_TYPE_DESC": "Surface Water",
                              "WATER_SOURCE_NAME": "Kiskatinaw River", "PURPOSE": "OG", "PURPOSE_DESC": "Oil and Gas",
                              "APPROVED_VOLUME_PER_DAY": 2500.0, "APPROVED_TOTAL_VOLUME": 300000,
                              "APPROVED_START_DATE": 1704067200000, "APPROVED_END_DATE": 1735603200000,
                              "STATUS": "Approved", "ACTIVITY_APPROVAL_DATE": 1703980800000, "ACTIVITY_CANCEL_DATE": None,
                              "PROPONENT": "Tourmaline Oil Corp.", "AUTHORITY_TYPE": "STWU", "LAND_TYPE": "Crown",
                              "OBJECTID": 1},
               "geometry": {"x": -120.4, "y": 55.6}}
    blank = {"attributes": {**feature["attributes"], "OG_WATER_SOURCE_PERMIT_ID": None, "OBJECTID": 2}, "geometry": None}
    df = water_permits(json.dumps({"features": [feature, blank]}).encode())
    assert len(df) == 1
    row = df.iloc[0]
    assert row.permit_id == 11 and row.permit_number == "0005002" and row.source_type == "Surface Water"
    assert row.total_m3 == 300000 and row.per_day_m3 == 2500.0 and row.start_date == "2024-01-01"
    assert row.proponent == "Tourmaline Oil Corp." and row.latitude == 55.6 and row.longitude == -120.4


def test_a_uwi_becomes_its_petrinex_well_id():
    from backend.app.pages.water import well_id_of
    assert well_id_of("00/05-02-022-07W4/0") == "ABWI100050202207W400"
    assert well_id_of("1F/11-32-084-06W5/2") == "ABWI11F113208406W502"
    assert well_id_of("not a uwi") is None and well_id_of(None) is None


def test_permits_in_force_against_water_used_by_company_group():
    from backend.app.pages.water import _permits
    permits = pd.DataFrame({"proponent": ["Tourmaline Oil Corp.", "TOURMALINE OIL CORP", "Other Co", "Old Co"],
                            "start_date": ["2025-06-01", "2026-01-01", "2025-09-01", "2019-01-01"],
                            "end_date": ["2026-06-01", "2026-12-31", "2026-03-01", "2019-12-31"],
                            "total_m3": [100_000.0, 50_000.0, 20_000.0, 999.0],
                            "source_type": ["Stream/River", "Water Source Dugout", "Lake/Pond", "Lake/Pond"]})
    by_name = {"TOURMALINEOILCORP": "Tourmaline"}
    used = {"Tourmaline": 60_000.0}
    out = _permits(permits, by_name, used, "2025-11-16", "2026-11-16")
    assert [r["name"] for r in out["rows"]] == ["Tourmaline", "Other Co"], "a permit that ended in 2019 is not in force"
    top = out["rows"][0]
    assert top["permits"] == 2 and top["approved_m3"] == 150_000 and top["used_m3"] == 60_000 and top["used_pct"] == 40.0
    assert out["rows"][1]["used_m3"] is None
    assert out["permits"] == 3 and out["approved_m3"] == 170_000


def test_disposal_wells_by_holder_and_the_nearest_to_each_job():
    from backend.app.pages.water import _disposal
    wells = pd.DataFrame({"holder": ["Secure Energy", "Secure Energy", "CNRL Ltd"], "sub_type": ["II", "Ib, II", "II"],
                          "latitude": [55.0, 56.0, None], "longitude": [-118.0, -118.0, None]})
    jobs = pd.DataFrame({"province": ["AB", "AB", "BC"], "latitude": [55.1, 55.9, 56.0],
                         "longitude": [-118.0, -118.0, -121.0], "date": pd.to_datetime(["2026-01-01"] * 3)})
    out = _disposal(wells, {}, jobs)
    assert [(r["name"], r["wells"]) for r in out["rows"]] == [("Secure Energy", 2), ("CNRL Ltd", 1)]
    assert out["rows"][0]["class_ii"] == 2 and out["rows"][0]["class_i"] == 1
    assert out["nearest_km"] == pytest.approx(11.1, abs=0.2), "both AB jobs sit ~11 km from one; BC jobs aren't counted"
    assert out["placed"] == 2


# ── roads, water bodies and routes (step1_sources/roads_and_water.py, step4_summaries/water_routes.py) ─────────

def _square_roads():
    """Four nodes on a ~11 km square (0.1° of latitude a side, longitude scaled): 0-1-2-3 and back to 0, no diagonal."""
    from backend.pipeline.step4_summaries.water_routes import Roads
    nodes = pd.DataFrame({"node": [0, 1, 2, 3], "lat": [55.0, 55.1, 55.1, 55.0], "lon": [-118.0, -118.0, -117.83, -117.83]})
    edges = pd.DataFrame({"a": [0, 1, 2], "b": [1, 2, 3], "km": [11.0, 11.0, 11.0]})
    return Roads(nodes, edges)


def test_road_distance_follows_the_roads_and_adds_the_walk_to_them():
    from backend.pipeline.step4_summaries.water_routes import pair_km
    roads = _square_roads()
    km = pair_km(roads, [55.0], [-118.0], [55.0], [-117.83])
    assert km[0] == pytest.approx(33.0, abs=0.01), "0 → 3 has no direct road: round the three sides"
    near = pair_km(roads, [55.0], [-118.01], [55.1], [-118.0])
    assert near[0] == pytest.approx(11.0 + 0.64, abs=0.05), "a well 640 m off the road walks to it"


def test_nearest_source_by_road_and_its_route():
    from backend.pipeline.step4_summaries.water_routes import nearest_by_road, route
    roads = _square_roads()
    km, which = nearest_by_road(roads, [55.1, 55.0], [-117.83, -117.83], [55.0, 55.1], [-118.0, -118.0])
    assert list(which) == [0, 0] and km[1] == pytest.approx(11.0, abs=0.01), "node 2 is one road away from node 1"
    assert km[0] == pytest.approx(22.0, abs=0.01)
    line = route(roads, 55.0, -118.0, 55.1, -117.83)
    assert [p[1] for p in line[1:-1]] == [55.0, 55.1, 55.1], "the nodes passed, in order"


def test_places_far_from_any_road_are_left_out():
    import numpy as np
    from backend.pipeline.step4_summaries.water_routes import nearest_by_road, pair_km
    roads = _square_roads()
    far = pair_km(roads, [55.0], [-118.0], [55.0], [-124.3])
    assert np.isnan(far[0]), "a source filed ~400 km outside the road network has no road distance"
    km, which = nearest_by_road(roads, [55.0, 55.1], [-124.3, -117.83], [55.0, 58.0], [-118.0, -118.0])
    assert list(which) == [1, -1], "the far source is never the nearest; a well far from the roads gets none"
    assert km[0] == pytest.approx(22.0, abs=0.01) and np.isnan(km[1])


def _shapefile(parts_list):
    """A polyline shapefile's bytes (type 3) with the given records, each a list of parts [[x, y], ...]."""
    import struct
    records = b""
    for n, parts in enumerate(parts_list, 1):
        points = [p for part in parts for p in part]
        starts, at = [], 0
        for part in parts:
            starts.append(at)
            at += len(part)
        body = struct.pack("<i4d2i", 3, 0, 0, 0, 0, len(parts), len(points))
        body += struct.pack(f"<{len(starts)}i", *starts) + b"".join(struct.pack("<2d", *p) for p in points)
        records += struct.pack(">2i", n, len(body) // 2) + body
    return b"\0" * 100 + records


def _dbf(fields, rows):
    """A dBASE table's bytes with text fields {name: width}."""
    import struct
    size = 1 + sum(fields.values())
    head = struct.pack("<4xIHH20x", len(rows), 32 + 32 * len(fields) + 1, size)
    for name, width in fields.items():
        head += name.encode().ljust(11, b"\0") + b"C" + b"\0" * 4 + bytes([width]) + b"\0" * 15
    head += b"\r"
    body = b"".join(b" " + b"".join(str(r[f]).encode().ljust(w) for f, w in fields.items()) for r in rows)
    return head + body


def test_shapefile_and_dbf_readers():
    from backend.pipeline.step1_sources.roads_and_water import read_dbf, read_shapes
    shapes = read_shapes(_shapefile([[[(0, 0), (1, 1)]], [[(2, 2), (3, 3)], [(4, 4), (5, 5), (6, 6)]]]))
    assert len(shapes) == 2 and len(shapes[1]) == 2 and shapes[1][1].tolist() == [[4, 4], [5, 5], [6, 6]]
    table = read_dbf(_dbf({"feature_id": 6, "perm_en": 10}, [{"feature_id": "a1", "perm_en": "Permanent"},
                                                              {"feature_id": "b2", "perm_en": "Intermitt"}]), ["perm_en"])
    assert table == {"perm_en": ["Permanent", "Intermitt"]}


def test_permanent_rivers_kept_with_their_length():
    import io
    import zipfile
    from backend.pipeline.step1_sources.roads_and_water import water_layers
    fields = {"feature_id": 6, "perm_en": 12, "name_en": 8, "namelk1en": 4, "namerv1en": 4, "name_1_en": 4}
    blank = {"name_en": "", "namelk1en": "", "namerv1en": "", "name_1_en": ""}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("h/waterbody_2.shp", _shapefile([]))
        z.writestr("h/waterbody_2.dbf", _dbf(fields, []))
        z.writestr("h/watercourse_1.shp", _shapefile([[[(-118.0, 55.0), (-118.0, 55.1)]], [[(-118.0, 55.0), (-118.0, 55.2)]]]))
        z.writestr("h/watercourse_1.dbf", _dbf(fields, [{**blank, "feature_id": "r1", "perm_en": "Permanent", "name_en": "Smoky"},
                                                        {**blank, "feature_id": "r2", "perm_en": "Intermittent"}]))
    rows = water_layers(out.getvalue(), "AB")
    assert rows.feature_id.tolist() == ["r1"], "an intermittent creek is no source"
    assert rows.name[0] == "Smoky" and rows["size"][0] == pytest.approx(11.12, abs=0.05) and rows.kind[0] == "river"


def test_road_graph_from_a_geopackage():
    import io
    import sqlite3
    import struct
    import zipfile
    import shapely
    from backend.pipeline.step1_sources.roads_and_water import road_graph
    lines = [shapely.LineString([(-118.0, 55.0), (-118.0, 55.05), (-118.0, 55.1)]),
             shapely.LineString([(-118.0, 55.1), (-117.9, 55.1)]),
             shapely.LineString([(-117.9, 55.1), (-117.8, 55.1)])]
    classes = ["Local / Street", "Resource / Recreation", "Rapid Transit"]

    def blob(line):  # GeoPackage header without an envelope (flags: little-endian, no envelope), then WKB
        return b"GP\x00\x01" + struct.pack("<i", 4617) + shapely.to_wkb(line)
    path = io.BytesIO()
    import tempfile, os
    handle, name = tempfile.mkstemp(suffix=".gpkg")
    os.close(handle)
    conn = sqlite3.connect(name)
    conn.execute("CREATE TABLE gpkg_contents (table_name TEXT)")
    conn.execute("INSERT INTO gpkg_contents VALUES ('NRN_AB_17_0_ROADSEG')")
    conn.execute('CREATE TABLE "NRN_AB_17_0_ROADSEG" (geom BLOB, ROADCLASS TEXT, PAVSTATUS TEXT)')
    conn.executemany('INSERT INTO "NRN_AB_17_0_ROADSEG" VALUES (?, ?, ?)',
                     [(blob(l), c, "Paved") for l, c in zip(lines, classes)])
    conn.commit()
    conn.close()
    with zipfile.ZipFile(path, "w") as z:
        z.write(name, "NRN/NRN_AB_17_0_GPKG_en.gpkg")
    os.remove(name)
    nodes, edges = road_graph(path.getvalue(), "AB")
    assert len(edges) == 2, "rapid transit is no truck road"
    assert len(nodes) == 3, "the shared end (55.1, -118.0) is one node"
    assert edges.km.tolist()[0] == pytest.approx(11.12, abs=0.05) and edges.paved.tolist() == ["Y", "Y"]


# ── water routes (step4_summaries/water_routes.py) and the rankings (app/pages/water_wells.py) ──────────────────

def test_water_routes_built_from_roads_sources_and_water_bodies(temp_pipeline):
    import json
    from backend import db
    from backend.pipeline.step4_summaries.water_routes import build_water_routes
    with temp_pipeline.begin() as conn:
        conn.execute(insert(db.road_nodes), [{"province": "AB", "node": n, "lat": la, "lon": lo} for n, la, lo in
                                             [(0, 55.0, -118.0), (1, 55.1, -118.0), (2, 55.1, -117.83)]])
        conn.execute(insert(db.road_edges), [{"province": "AB", "edge": 0, "a": 0, "b": 1, "km": 11.0, "paved": "N"},
                                             {"province": "AB", "edge": 1, "a": 1, "b": 2, "km": 11.0, "paved": "N"}])
        conn.execute(insert(db.water_bodies), [{"province": "AB", "feature_id": "l1", "kind": "lake", "size": 2.5,
                                                "lat": 55.0, "lon": -117.9,
                                                "geometry": json.dumps([[[-117.9, 55.0], [-117.9, 55.01]]])}])
        conn.execute(insert(db.well_locations), [{"province": "AB", "licence_number": "0000001", "latitude": 55.0,
                                                  "longitude": -118.0}])
        put(conn, db.frac_water, [
            {"province": "AB", "source_id": "a|1", "licence": "0000001", "date": "2025-01-10", "operator_ba": "T001",
             "kind": "fresh_surface", "water_m3": 3000.0, "latitude": 55.1, "longitude": -117.83, "haul_km": 14.5},
            {"province": "AB", "source_id": "a|2", "licence": "0000001", "date": "2025-01-12", "operator_ba": "T001",
             "kind": "reused", "water_m3": 1000.0}])
    assert build_water_routes(temp_pipeline) == 1
    r = pd.read_sql(db.water_routes.select(), temp_pipeline).iloc[0]
    assert (r.licence, r.operator_ba, r.jobs, r.water_m3) == ("0000001", "T001", 1, 4000.0), "two filings, one job"
    assert r.road_km == pytest.approx(22.0, abs=0.01) and r.routed_m3 == 3000.0, "only the placed source is routed"
    assert r.best_kind == "source" and r.best_road_km == pytest.approx(22.0, abs=0.01), "its own source is the nearest"
    assert r.lake_km == pytest.approx(6.4, abs=0.1) and r.lake_km2 == 2.5 and pd.isna(r.river_km)


def _wells_frame():
    """Recent wells of three groups: A uses little water for its boe, C much; B has too few wells to rank."""
    rows = []
    for i in range(6):
        rows.append({"operator": "A", "water_m3": 10000.0 + i, "boe_12": 50000.0, "road_km": 5.0, "excess_km": 0.0})
        rows.append({"operator": "C", "water_m3": 40000.0 + i, "boe_12": 40000.0, "road_km": 30.0, "excess_km": 20.0})
    rows += [{"operator": "B", "water_m3": 20000.0, "boe_12": 1000.0, "road_km": 10.0, "excess_km": 1.0}] * 2
    w = pd.DataFrame(rows).assign(province="AB", year="2025", last_date="2025-05-01", best_road_km=3.0, lake_km=2.0,
                                  jobs=1, straight_km=4.0, lake_km2=1.0, river_km=1.0, formation=None,
                                  m3_per_stage=None, best_label="x", pctl_water=50.0, pctl_boe=50.0, pctl_haul=50.0,
                                  lat=55.1234567, lon=-118.7654321)
    w["routed_m3"] = w.water_m3
    w["boe_per_m3"] = w.boe_12 / w.water_m3
    w["licence"] = [f"{i:07d}" for i in range(len(w))]
    w["id"] = "AB-" + w.licence
    return w


def test_operators_ranked_with_percentiles_among_groups_of_five_or_more_wells():
    from backend.app.pages.water_wells import operators
    ranked = {r["name"]: r for r in operators(_wells_frame())}
    assert set(ranked) == {"A", "C"}, "B's two wells are too few to rank"
    assert list(ranked) == ["C", "A"], "most water first"
    a, c = ranked["A"], ranked["C"]
    assert a["wells"] == 6 and a["m3_per_well"] == 10002.0 and a["boe_per_m3"] == 5.0
    assert (a["pctl_m3_per_well"], c["pctl_m3_per_well"]) == (50.0, 100.0)
    assert (a["pctl_boe_per_m3"], c["pctl_boe_per_m3"]) == (100.0, 50.0)
    assert c["m3_km"] == pytest.approx(sum(30.0 * (40000 + i) for i in range(6)))


def test_one_group_against_its_peers_and_its_wells_only():
    from backend.app.pages.water_wells import operator, operators, wells
    w = _wells_frame()
    view = operator(w, "A", operators(w))
    assert view["figures"]["name"] == "A" and view["by_year"][0]["peer_m3_per_well"] == pytest.approx(40002.0), "the others' median"
    assert {p["group"] for p in view["scatter"]} == {"own", "peer"}
    assert sum(p["group"] == "own" for p in view["scatter"]) == 6
    rows = wells(w, "A")
    assert len(rows) == 6 and {r["operator"] for r in rows} == {"A"}
    c = wells(w, "C")
    assert [r["excess_km"] for r in c] == sorted([r["excess_km"] for r in c], reverse=True), "longest excess haul first"
    assert wells(w)[0]["water_m3"] == 40005.0, "every operator: most water first"
    assert (wells(w)[0]["lat"], wells(w)[0]["lon"]) == (55.12346, -118.76543), "the well's place, to ~1 m (Show on map)"
    assert operator(w, "Nobody", []) is None


def test_first_twelve_producing_months_from_the_map_cache(monkeypatch):
    import numpy as np
    from backend.app.pages import map_data, water_wells
    months = [f"2024-{m:02d}" for m in range(1, 13)] + [f"2025-{m:02d}" for m in range(1, 13)]
    matrix = np.zeros((3, 24), dtype=np.float32)
    matrix[0, 2:] = 10.0        # first production in March 2024: 12 months by Feb 2025
    matrix[1, 20:] = 10.0       # first in September 2025: too new
    matrix[2, 0:14] = 1.0
    wells = pd.DataFrame({"province": ["AB", "AB", "BC"], "licence_number": ["1", "2", "100"], "prow": [0, 1, 2]})
    monkeypatch.setattr(map_data, "_data", lambda report=None: {"wells": wells, "matrix": matrix, "months": months})
    out = water_wells._first_months({"AB|0000001", "AB|0000002", "BC|00100"}).set_index("licence")
    assert list(out.index) == ["0000001", "00100"], "a well with fewer than 12 months since its first is left out"
    assert out.loc["0000001", "boe_12"] == 120.0 and out.loc["0000001", "first_month"] == "2024-03"
    assert out.loc["00100", "boe_12"] == 12.0


def test_first_months_count_only_for_a_new_well_fracked_once():
    from backend.app.pages.water_wells import new_well_boe
    w = pd.DataFrame({"last_date": ["2025-06-01", "2025-06-01", "2025-06-01"], "jobs": [1, 1, 2],
                      "first_month": ["2025-03", "2010-01", "2025-03"], "boe_12": [100.0, 100.0, 100.0]})
    assert new_well_boe(w).tolist()[0] == 100.0
    assert pd.isna(new_well_boe(w)[1]), "producing for years before the frac: a refrac, not its first months"
    assert pd.isna(new_well_boe(w)[2]), "two jobs: the water isn't all for the first months"


def test_recycled_water_at_another_well_is_no_source_for_others():
    from backend.pipeline.step4_summaries.water_routes import _ab_candidates
    fw = pd.DataFrame({"province": "AB", "date": ["2025-01-01", "2025-02-01"], "kind": ["reused", "fresh_surface"],
                       "latitude": [55.0, 55.5], "longitude": [-118.0, -118.5], "water_m3": [900.0, 100.0],
                       "supplier": [None, "AQUA"], "source_type": ["Recycled Fracturing Water", "Surface Water - River"]})
    assert _ab_candidates(fw).label.tolist() == ["AQUA"]


def test_filters_narrow_the_water_jobs_and_wells_by_formation_source_and_kind():
    from backend.app.pages.water import _narrow, _options
    fw = pd.DataFrame({"province": "AB", "licence": ["1", "1", "2", "3"], "operator_ba": ["A1", "A1", "B1", "C1"],
                       "kind": ["fresh_surface", "saline", "fresh_ground", "reused"], "water_m3": [1.0, 2.0, 3.0, 4.0]})
    jobs = pd.DataFrame({"province": "AB", "licence": ["1", "2", "3"], "operator": ["Acme", "Bee", "Cee"]})
    wells = pd.DataFrame({"province": "AB", "licence": ["1", "2", "3"], "operator": ["Acme", "Bee", "Cee"],
                          "formation": ["Montney", "Duvernay", "Montney"]})
    built = {"public": {"Acme"}, "names": {"A1": "Acme", "B1": "Bee", "C1": "Cee"}}
    f, j, w = _narrow(built, fw, jobs, wells, "Montney", None, None)
    assert set(f.licence) == {"1", "3"} and list(j.licence) == ["1", "3"] and list(w.licence) == ["1", "3"]
    f, j, w = _narrow(built, fw, jobs, wells, None, "saline", None)
    assert f.water_m3.tolist() == [2.0] and list(w.licence) == ["1"], "only the saline water; wells that drew it"
    f, j, w = _narrow(built, fw, jobs, wells, None, None, "private")
    assert set(f.licence) == {"2", "3"} and list(w.operator) == ["Bee", "Cee"]
    options = _options(fw, wells, {"Acme"})
    assert options["sources"] == ["fresh", "ground", "saline", "reused"] and options["formations"] == []
    assert options["listed"] and options["years"] == [1, 3, 5]


def test_a_drawn_path_is_measured_along_its_points():
    from backend.app.pages.water_wells import _line_km
    assert _line_km(None) is None
    assert _line_km([[-118.0, 55.0], [-118.0, 55.1], [-118.0, 55.2]]) == pytest.approx(22.2, abs=0.1)


def test_a_wells_disclosure_lists_its_frac_jobs_and_every_water_source_as_disclosed(temp_pipeline, monkeypatch):
    from backend import db
    from backend.app.pages import map_data
    from backend.app.pages.water_wells import disclosure
    monkeypatch.setattr(map_data, "get_engine", lambda: temp_pipeline)
    with temp_pipeline.begin() as conn:
        put(conn, db.aer_frac_disclosures, [
            {"licence_number": "0000001", "uwi": "u1", "start_date": "2025-01-08", "end_date": "2025-01-10", "stages": 30,
             "water_m3": 4000.0, "proppant_t": 900.0},
            {"licence_number": "0000002", "uwi": "u2", "start_date": "2025-02-01", "water_m3": 10.0}])
        put(conn, db.frac_water, [
            {"province": "AB", "source_id": "a|1", "licence": "0000001", "date": "2025-01-10", "kind": "fresh_surface",
             "source_type": "Surface Water - Runoff", "water_m3": 3000.0, "haul_km": 14.5, "supplier": "Water Co",
             "permit_id": "00123456", "permit_type": "Temporary Diversion Licence"},
            {"province": "AB", "source_id": "a|2", "licence": "0000001", "date": "2025-01-12", "kind": "reused",
             "source_type": "Recycled", "water_m3": 1000.0}])
    out = disclosure("AB", "0000001")
    assert out["jobs"] == [{"start": "2025-01-08", "end": "2025-01-10", "stages": 30, "water_m3": 4000.0,
                            "proppant_t": 900.0}]
    assert [s["source_type"] for s in out["sources"]] == ["Surface Water - Runoff", "Recycled"], "oldest first"
    first = out["sources"][0]
    assert (first["supplier"], first["permit_id"], first["permit_type"], first["haul_km"]) == (
        "Water Co", "00123456", "Temporary Diversion Licence", 14.5)
    assert disclosure("AB", "9999999") == {"jobs": [], "sources": []}


def test_the_haul_map_draws_water_and_known_sources_across_the_whole_haul_not_only_near_the_well(temp_pipeline,
                                                                                                 monkeypatch):
    import json
    from backend import db
    from backend.app.pages import map_data
    from backend.app.pages.water_wells import route
    monkeypatch.setattr(map_data, "get_engine", lambda: temp_pipeline)
    ring = [[[-117.505, 55.295], [-117.495, 55.295], [-117.495, 55.305], [-117.505, 55.305], [-117.505, 55.295]]]
    with temp_pipeline.begin() as conn:
        put(conn, db.water_routes, [{"province": "AB", "licence": "0000001", "lat": 55.0, "lon": -118.0}])
        conn.execute(insert(db.water_bodies), [
            {"province": "AB", "feature_id": "far-source", "kind": "lake", "size": 0.5, "lat": 55.3, "lon": -117.5,
             "geometry": json.dumps(ring)},
            {"province": "AB", "feature_id": "big", "kind": "lake", "size": 9.0, "lat": 55.1, "lon": -117.8,
             "geometry": json.dumps([[[-117.8, 55.1], [-117.79, 55.1], [-117.79, 55.11], [-117.8, 55.1]]])},
            {"province": "AB", "feature_id": "creek", "kind": "river", "size": 3.0, "lat": 55.2, "lon": -117.6,
             "geometry": json.dumps([[[-117.6, 55.2], [-117.59, 55.21]]])},
            {"province": "AB", "feature_id": "elsewhere", "kind": "lake", "size": 50.0, "lat": 57.0, "lon": -112.0,
             "geometry": json.dumps([[[-112.0, 57.0], [-111.99, 57.0], [-111.99, 57.01], [-112.0, 57.0]]])}])
        put(conn, db.frac_water, [
            {"province": "AB", "source_id": "a|1", "licence": "0000001", "date": "2025-01-10", "kind": "fresh_surface",
             "source_type": "Surface Water - Lake", "supplier": "Water Co", "water_m3": 3000.0, "latitude": 55.3,
             "longitude": -117.5, "haul_km": 41.0},
            {"province": "AB", "source_id": "b|1", "licence": "0000002", "date": "2024-06-01", "kind": "fresh_ground",
             "source_type": "Groundwater", "water_m3": 500.0, "latitude": 55.15, "longitude": -117.7},
            {"province": "AB", "source_id": "c|1", "licence": "0000003", "date": "2024-06-01", "kind": "reused",
             "source_type": "Recycled", "water_m3": 500.0, "latitude": 55.16, "longitude": -117.71},
            {"province": "AB", "source_id": "d|1", "licence": "0000004", "date": "2024-06-01", "kind": "fresh_surface",
             "source_type": "Surface Water - Lake", "water_m3": 500.0, "latitude": 57.0, "longitude": -112.0}])
    out = route("AB", "0000001")
    tags = {w["tag"]: (w["kind"], w["size"]) for w in out["water"]}
    assert tags == {"L1": ("lake", 9.0), "L2": ("lake", 0.5), "R1": ("river", 3.0)}, "lakes, then rivers, largest first"
    assert all("lat" in w and "lon" in w for w in out["water"]), "a point to write the identifier on"
    assert out["sources"][0]["water"] == "L2", "the disclosed source sits on the lake by it"
    assert [(k["label"], k["lat"], k["lon"]) for k in out["known"]] == [("Groundwater", 55.15, -117.7)], \
        "other wells' sources in the haul's area, reused water and far points left out, the well's own left out"
