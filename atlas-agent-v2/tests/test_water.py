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

    def fake(province=None):
        seen.append(province)
        return {"provinces": ["AB"], "province": province, "mix": [], "figures": None}
    monkeypatch.setattr(water, "water", fake)
    data = TestClient(server.app).get("/industry/water?province=AB").json()
    assert data["province"] == "AB" and seen == ["AB"]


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
    out = _parts(fw, jobs, {"BC1": "Group"})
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
