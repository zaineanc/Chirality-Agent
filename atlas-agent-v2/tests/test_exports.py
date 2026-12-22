"""The Exports page: files built ready to download at the end of an update (backend/pipeline/step6_exports/exports.py), their
index (rows, size, columns with what each holds) and the endpoints that list and stream them."""
from helpers import put_rows
import gzip
import io
import os
import pandas as pd
import pytest
from sqlalchemy import insert


def _data(engine):
    from backend import db
    with engine.begin() as conn:
        conn.execute(insert(db.volumes), [
            {"production_month": "2026-07", "operator_ba_id": "T001", "operator_name": "NORTHWIND RESOURCES LTD.",
             "activity_id": "PROD", "product_id": "GAS", "volume": 3100.0, "province": "AB"}])
        put_rows(conn, db.facility_volumes, [
            {"production_month": "2026-08", "facility_id": "ABBT0000001", "operator_ba_id": "T001", "activity_id": "PROD",
             "product_id": "GAS", "volume": 4000.0, "province": "AB"},
            {"production_month": "2026-08", "facility_id": "ABBT0000001", "operator_ba_id": "T001", "activity_id": "FLARE",
             "product_id": "GAS", "volume": 12.5, "province": "AB"}])
        conn.execute(insert(db.facility_transfers), [
            {"month": "2026-08", "from_ba": "T006", "to_ba": "T001", "facilities": 12, "kind": "merger"}])
        conn.execute(insert(db.ghgrp_emissions), [
            {"ghgrp_id": "G1", "year": 2026, "province": "AB", "company_legal_name": "Northwind Resources Ltd.",
             "total_co2e_t": 50000.0, "ch4_co2e_t": 2000.0}])
        conn.execute(insert(db.company_links), [
            {"source": "ghgrp", "published_name": "Northwind Resources Ltd.", "ba_code": "T001", "method": "name"}])


def test_exports_built_listed_and_streamed(temp_companies, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.step3_conformed import conformed
    from backend.pipeline.step6_exports import exports as X
    from backend.pipeline.step4_summaries import operator_summary as S
    from backend.app import server
    _data(company_ids.get_engine())
    company_ids.build_companies(str(tmp_path / "no_review.csv"))
    conformed.build_conformed()
    S.build_operator_summary()
    folder = str(tmp_path / "latest")
    keys = ["operators_monthly", "operators_yearly", "facilities_monthly", "deals", "operator_summary"]
    index = X.build_exports(folder, keys=keys)

    built = index["exports"]
    assert set(built) == set(keys)
    assert index["data_through"] == "2026-08" and index["built_at"]
    monthly = built["operators_monthly"]
    assert monthly["grain"] == "Operator code × month" and monthly["rows"] > 0 and monthly["bytes"] > 0
    with gzip.open(os.path.join(folder, "operators_monthly.csv.gz"), "rb") as fh:
        assert monthly["csv_bytes"] == len(fh.read()), "the size the CSV is once saved"
    about = {c["name"]: c["about"] for c in monthly["columns"]}
    assert about["ba_code"].startswith("Operator code") and about["gas_e3m3"] == "Gas 10³m³", "the data dictionary"

    def read(key):
        with gzip.open(os.path.join(folder, f"{key}.csv.gz"), "rt", encoding="utf-8") as fh:
            return pd.read_csv(fh, dtype={"ba_code": str, "month": str})

    yearly = read("operators_yearly").set_index(["ba_code", "year"])
    t1 = yearly.loc[("T001", 2026)]
    assert t1.gas_e3m3 == 8100.0 and t1.months_reported == 2, "Jul 3,100 + Aug 5,000"
    assert (t1.ghgrp_facilities, t1.ghgrp_co2e_t, t1.facilities_acquired) == (1, 50000.0, 12)
    facility = read("facilities_monthly").iloc[0]
    assert (facility.facility_id, facility.month, facility.gas_e3m3, facility.flared_e3m3) == ("ABBT0000001", "2026-08", 4000.0, 12.5)
    assert read("deals").iloc[0].deal == 1

    monkeypatch.setattr(X, "LATEST_DIR", folder)
    client = TestClient(server.app)
    listed = client.get("/exports").json()
    assert list(listed["exports"])[:2] == ["operators_monthly", "facilities_monthly"], "the page's order"
    res = client.get("/exports/operators_yearly")
    assert res.status_code == 200 and res.headers["content-encoding"] == "gzip"
    assert 'filename="operators_yearly_' in res.headers["content-disposition"] and '.csv"' in res.headers["content-disposition"]
    assert pd.read_csv(io.StringIO(res.text)).shape[0] == built["operators_yearly"]["rows"], "the stored file, unpacked"
    assert client.get("/exports/nope").status_code == 404
    monkeypatch.setattr(X, "LATEST_DIR", str(tmp_path / "empty"))
    assert client.get("/exports").status_code == 404, "before the first build"


def _completion_data(engine):
    """Made-up frac jobs (one AB, one BC) with their chemicals, a BC well's drilling metrics, stages and casing, and a
    land sale; the AB well licensed to T001."""
    from backend import db
    with engine.begin() as conn:
        conn.execute(insert(db.well_infrastructure), [
            {"well_id": "ABWI100010106001W500", "province": "AB", "licence_number": "0000123", "licensee_ba": "T001"}])
        conn.execute(insert(db.aer_frac_disclosures), [
            {"licence_number": "0000123", "uwi": "00/01-01-060-01W5/0", "start_date": "2025-03-01",
             "end_date": "2025-03-04", "licensee": "Northwind AB", "stages": 40, "water_m3": 20000.0, "proppant_t": 4000.0}])
        conn.execute(insert(db.bcer_frac_disclosures), [
            {"wa_num": "01234", "frac_date": "2026-10-18", "operator": "NORTHWIND", "water_m3": 10000.0,
             "proppant_pct": 20.0, "total_pct": 100.0, "proppant_t": 2500.0}])
        chem = dict(purpose_filed=None, supplier="Trican", pct_additive=None, cas=None)
        conn.execute(insert(db.frac_chemicals), [
            {**chem, "province": "AB", "licence": "0000123", "job_date": "2025-03-01", "seq": 1, "purpose": "Carrier",
             "trade_name": "Water", "ingredient": "water", "pct_fluid": 80.0, "mass_kg": 20_000_000.0},
            {**chem, "province": "AB", "licence": "0000123", "job_date": "2025-03-01", "seq": 2, "purpose": "Biocide",
             "trade_name": "BIO-1", "ingredient": "glutaraldehyde", "pct_fluid": 0.01, "mass_kg": 2500.0},
            {**chem, "province": "AB", "licence": "0000123", "job_date": "2025-03-01", "seq": 3,
             "purpose": "Friction reducer", "trade_name": "FR-1", "ingredient": "polymer", "cas": "Trade secret",
             "pct_fluid": 0.05, "mass_kg": 12500.0},
            {**chem, "province": "BC", "licence": "01234", "job_date": "2026-10-18", "seq": 1, "purpose": "Biocide",
             "trade_name": "BIO-1", "ingredient": "glutaraldehyde", "pct_fluid": 0.02, "mass_kg": 2000.0}])
        conn.execute(insert(db.bc_well_metrics), [
            {"wa_num": "01234", "operator_ba": "BC00001", "field_name": "NIG CREEK", "horizontal": 1,
             "spud_date": "2026-06-01", "rig_release_date": "2026-06-21", "drill_days": 20, "td_m": 5000.0,
             "campaign_days_per_well": 10.0, "frac_stages": 50, "treated_m": 2500.0, "frac_first": "2026-10-10",
             "frac_last": "2026-10-19"}])
        conn.execute(insert(db.bc_frac_stages), [
            {"work_key": "W1", "wa_num": "01234", "event": "00", "date": "2026-10-10", "formation_code": "MONTNEY",
             "top_m": 4000.0, "base_m": 4050.0}])
        conn.execute(insert(db.bc_casings), [
            {"wa_num": "01234", "event": "00", "seq": 1, "casing_type": "PROD", "size_mm": 139.7, "shoe_md": 5000.0}])
        conn.execute(insert(db.land_sale_parcels), [
            {"province": "AB", "parcel_id": "2026-11-18 A0065", "sale_date": "2026-11-18", "status": "Sold",
             "hectares": 256.0, "bonus": 512000.0, "per_ha": 2000.0, "buyer": "Northwind AB",
             "geometry": '{"type":"Polygon","coordinates":[]}', "lat": 54.0, "lon": -116.0}])


def test_completion_and_land_exports(temp_companies, tmp_path):
    """The frac, BC drilling and land exports: a row per frac job with its additives and biocide, every chemical, the
    products each operator used per year, BC's per-well metrics (derived ones too), stages, casings and land sales
    (without the outline)."""
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.step3_conformed import conformed
    from backend.pipeline.step4_summaries import operator_summary as S
    from backend.pipeline.step6_exports import exports as X
    _data(company_ids.get_engine())
    _completion_data(company_ids.get_engine())
    company_ids.build_companies(str(tmp_path / "no_review.csv"))
    conformed.build_conformed()
    S.build_operator_summary()
    folder = str(tmp_path / "latest")
    keys = ["frac_jobs", "frac_chemicals", "frac_products", "bc_well_metrics", "bc_frac_stages", "bc_casings",
            "land_sales"]
    index = X.build_exports(folder, keys=keys)
    assert set(index["exports"]) == set(keys)
    assert all(index["exports"][k]["group"] in ("Completions", "Land") for k in keys)

    def read(key):
        with gzip.open(os.path.join(folder, f"{key}.csv.gz"), "rt", encoding="utf-8") as fh:
            return pd.read_csv(fh, dtype=str)

    jobs = read("frac_jobs").set_index("province")
    ab = jobs.loc["AB"]
    assert (ab.licence, ab.ba_code, ab.stages, ab.water_m3, ab.proppant_t) == ("0000123", "T001", "40", "20000.0", "4000.0")
    assert float(ab.additive_pct) == pytest.approx(0.06) and float(ab.additive_kg) == 15000.0
    assert (float(ab.biocide_kg), ab.biocide_products, ab.trade_secret_ingredients) == (2500.0, "BIO-1", "1")
    assert jobs.loc["BC", "proppant_estimated"] == "1" and ab.proppant_estimated == "0"
    assert len(read("frac_chemicals")) == 4
    products = read("frac_products")
    bio = products[(products.purpose == "Biocide") & (products.province == "AB")].iloc[0]
    assert (bio.year, bio.trade_name, bio.supplier, bio.jobs, float(bio.est_kg)) == ("2025", "BIO-1", "Trican", "1", 2500.0)
    assert "Carrier" not in set(products.purpose), "the base fluid isn't a product choice"
    well = read("bc_well_metrics").iloc[0]
    assert (well.wa_num, float(well.metres_per_day), float(well.stage_spacing)) == ("01234", 500.0, 50.0)
    assert len(read("bc_frac_stages")) == 1 and read("bc_casings").iloc[0].casing_type == "PROD"
    land = read("land_sales")
    assert "geometry" not in land and land.iloc[0].buyer == "Northwind AB"


def test_linked_exports_join_on_province_and_licence(temp_companies, tmp_path):
    """The Linked group: every well with a completion record (an AB disclosure; a BC workover since 2000) in
    linked_wells with how many rows each linked file holds for it; its incidents by well licence (leading zeros or not),
    its production months, its inactive / dormant rows; every file carries province + licence."""
    from backend import db
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.step3_conformed import conformed
    from backend.pipeline.step4_summaries import operator_summary as S
    from backend.pipeline.step6_exports import exports as X
    engine = company_ids.get_engine()
    _data(engine)
    _completion_data(engine)
    with engine.begin() as conn:
        conn.execute(insert(db.incidents), [
            {"incident_number": "20251234", "incident_date": "2025-06-01", "ba_code": "T001", "licence_number": "123",
             "licence_type": "Well Licence", "failure_type": "Equipment Failure"},
            {"incident_number": "20259999", "incident_date": "2025-06-01", "ba_code": "T001", "licence_number": "123",
             "licence_type": "Pipeline Licence", "failure_type": None}])
        conn.execute(insert(db.inactive_wells), [
            {"licence_number": "0000123", "ba_code": "T001", "inactive_date": "2026-01-01"}])
        conn.execute(insert(db.bc_completion_events), [
            {"wa_num": "05555", "seq": 1, "compltn_date": "2019-03-01", "compltn_sub_act": "CSQ"},
            {"wa_num": "07777", "seq": 1, "compltn_date": "1978-12-09", "compltn_sub_act": "ACID"}])
        put_rows(conn, db.well_production, [
            {"well_id": "ABWI100010106001W500", "month": "2025-05", "province": "AB", "gas_e3m3": 900.0},
            {"well_id": "ABWI100010106001W500", "month": "2025-06", "province": "AB", "gas_e3m3": 850.0}])
    company_ids.build_companies(str(tmp_path / "no_review.csv"))
    conformed.build_conformed()
    with engine.begin() as conn:  # BC's rows are copied in by the conformed step: added after it
        put_rows(conn, db.well_production, [
            {"well_id": "05555-00", "month": "2025-06", "province": "BC", "oil_m3": 12.0}])
    S.build_operator_summary()
    folder = str(tmp_path / "latest")
    keys = ["linked_wells", "linked_well_production", "linked_incidents", "linked_inactive", "bc_completion_events"]
    index = X.build_exports(folder, keys=keys)
    assert {index["exports"][k]["group"] for k in keys[:4]} == {"Linked"}

    def read(key):
        return pd.read_csv(os.path.join(folder, f"{key}.csv.gz"), dtype={"licence": str})
    wells = read("linked_wells").set_index(["province", "licence"])
    assert ("AB", "0000123") in wells.index and ("BC", "01234") in wells.index and ("BC", "05555") in wells.index
    assert ("BC", "07777") not in wells.index, "a workover before 2000 alone doesn't make a well part of the set"
    ab = wells.loc[("AB", "0000123")]
    assert (ab.rows_incidents, ab.rows_frac_chemicals, ab.rows_production_months, ab.frac_jobs) == (1, 3, 2, 1)
    assert wells.loc[("BC", "05555")].rows_bc_completion_events == 1
    incidents = read("linked_incidents")
    assert list(incidents.incident_number.astype(str)) == ["20251234"], "well licences only"
    assert incidents.licence.iloc[0] == "0000123"
    production = read("linked_well_production")
    assert set(zip(production.province, production.licence)) == {("AB", "0000123"), ("BC", "05555")}
    assert read("linked_inactive").licence.tolist() == ["0000123"]
    events = read("bc_completion_events")
    assert list(events.columns[:3]) == ["province", "licence", "wa_num"]


def test_large_exports_are_also_parquet(temp_companies, tmp_path, monkeypatch):
    """The large exports (X.PARQUET) are written as Parquet too, same rows; the index gives its size and the endpoint
    streams it; when the Parquet write fails after a new CSV, the old Parquet is removed (never stale beside it)."""
    from fastapi.testclient import TestClient
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.step3_conformed import conformed
    from backend.pipeline.step4_summaries import operator_summary as S
    from backend.pipeline.step6_exports import exports as X
    from backend.app import server
    _data(company_ids.get_engine())
    _completion_data(company_ids.get_engine())
    company_ids.build_companies(str(tmp_path / "no_review.csv"))
    conformed.build_conformed()
    S.build_operator_summary()
    assert "frac_chemicals" in X.PARQUET and "linked_well_production" in X.PARQUET
    folder = str(tmp_path / "latest")
    index = X.build_exports(folder, keys=["frac_chemicals", "frac_jobs"])
    entry = index["exports"]["frac_chemicals"]
    parquet = os.path.join(folder, "frac_chemicals.parquet")
    assert entry["parquet_bytes"] == os.path.getsize(parquet)
    assert len(pd.read_parquet(parquet)) == entry["rows"] == 4
    assert "parquet_bytes" not in index["exports"]["frac_jobs"], "small exports: CSV only"
    monkeypatch.setattr(X, "LATEST_DIR", folder)
    client = TestClient(server.app)
    res = client.get("/exports/frac_chemicals.parquet")
    assert res.status_code == 200 and res.headers["content-type"] == "application/vnd.apache.parquet"
    assert 'filename="frac_chemicals_' in res.headers["content-disposition"] and '.parquet"' in res.headers["content-disposition"]
    assert client.get("/exports/frac_jobs.parquet").status_code == 404

    def broken(df, path):
        raise OSError("disk full")
    monkeypatch.setattr(X, "_write_parquet", broken)
    index = X.build_exports(folder, keys=["frac_chemicals"])
    assert not os.path.exists(parquet), "a CSV newer than its Parquet: the Parquet goes, never served stale"
    assert "parquet_bytes" not in index["exports"]["frac_chemicals"] and index["exports"]["frac_chemicals"]["rows"] == 4


def test_an_export_that_comes_back_empty_is_no_longer_served(tmp_path, monkeypatch):
    """An export with no rows leaves the index and its old files go, so a direct link can't fetch stale data; a file
    not in the index (left by an older build) is never served."""
    from backend.pipeline.step6_exports import exports as X
    folder = str(tmp_path / "latest")
    big = X.Export("frac_chemicals", "T", "Completions", "row", "d", lambda: pd.DataFrame({"a": [1, 2]}))
    monkeypatch.setattr(X, "EXPORTS", [big])
    monkeypatch.setattr(X, "EXPORTS_BY_KEY", {"frac_chemicals": big})
    X.build_exports(folder)
    assert X.export_file("frac_chemicals", folder) and X.export_file("frac_chemicals", folder, "parquet")
    big.build = lambda: pd.DataFrame()
    X.build_exports(folder)
    assert X.export_file("frac_chemicals", folder) is None
    assert X.export_file("frac_chemicals", folder, "parquet") is None
    assert not any(f.startswith("frac_chemicals") for f in os.listdir(folder))
    open(os.path.join(folder, "frac_chemicals.csv.gz"), "wb").write(b"old")
    assert X.export_file("frac_chemicals", folder) is None, "a file the index doesn't list is not served"


def test_parquet_takes_columns_of_mixed_text_and_numbers(tmp_path):
    """A filed column that holds numbers and text (BC stage labels: 1, 2, "1INJ") is written as text, as the CSV has it."""
    import pandas as pd
    from backend.pipeline.step6_exports import exports as X
    path = str(tmp_path / "x.parquet")
    X._write_parquet(pd.DataFrame({"stage": [1, 2, "1INJ", None], "volume": [1.0, 2.0, 3.0, 4.0]}), path)
    back = pd.read_parquet(path)
    assert back.stage.tolist()[:3] == ["1", "2", "1INJ"] and pd.isna(back.stage[3]), "a blank stays blank"
    assert back.volume.tolist() == [1.0, 2.0, 3.0, 4.0]
