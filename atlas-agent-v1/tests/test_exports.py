"""The Exports page: files built ready to download at the end of an update (backend/pipeline/step6_exports/exports.py), their
index (rows, size, columns with what each holds) and the endpoints that list and stream them."""
from helpers import put_rows
import gzip
import io
import os
import pandas as pd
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
    keys = ["operators_monthly", "operators_yearly", "facilities_monthly", "deals", "operator_summary", "bc_land_holdings"]
    index = X.build_exports(folder, keys=keys)

    built = index["exports"]
    assert set(built) == set(keys) - {"bc_land_holdings"}, "an export with no rows (no BC titles here) isn't listed"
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
