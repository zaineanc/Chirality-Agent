"""Gold tables and exports: the operator and company summaries, target-list exports, each target's
monthly series and the export database."""
from helpers import put_rows
import os
import pytest
from helpers import pd_isna, _review


# ---------- operator summary (one row per operator) ----------

def test_operator_summary_totals_each_table_per_operator(temp_summary):
    import pandas as pd
    from datetime import date
    S, _ = temp_summary
    df = S.compute_summary(date(2026, 9, 29)).set_index("ba_code")
    assert list(df.index) == ["T001", "T002"], "one row per volumetric operator; T999 has no volumes"
    a, b = df.loc["T001"], df.loc["T002"]

    assert (a.operator_name, a.ba_status, a.ba_status_date) == ("T001 ENERGY", "ACTIVE", "2020-01-01")
    assert (a.period_start, a.period_end, a.first_month, a.last_month) == ("2026-08", "2026-08", "2026-07", "2026-08")
    assert (a.oil_m3, a.gas_e3m3, a.water_produced_m3, a.oil_change) == (30_000, 12_000, 60_000, 0.5)
    assert a.boe_per_day == round((30_000 * 6.2898 + 12_000 * 35.3147 / 6) / 31, 1)
    assert a.water_oil_ratio == 2.0 and a.flared_vented_share == 0.075  # (600 + 300) / 12,000
    assert (a.facilities, a.facilities_active, a.active_batteries, a.active_injection_disposal, a.water_facilities) \
        == (3, 2, 1, 1, 1)
    assert (a.well_licences, a.licences_issued, a.licences_re_entered, a.new_licences_12m) == (3, 1, 1, 1)
    assert a.inactive_wells == 0, "dataset loaded, no rows for the operator: zero"
    assert pd.isna(a.incidents) and pd.isna(a.top_failure_type_5y), "dataset not loaded: blank, not zero"

    assert b.ba_status == "CONTINUED OUT/AMALGAMATED" and b.last_production_month == "2026-07"
    assert b.oil_m3 == 0 and b.boe_per_day == 0 and pd.isna(b.liquids_share)
    assert pd.isna(b.gas_change), "500 10³m³ before is under the change threshold"
    assert b.facilities == 0 and b.well_licences == 0


def test_operator_summary_build_replaces_and_exports(temp_summary, tmp_path):
    import pandas as pd
    from sqlalchemy import select, func
    from backend.db import operator_summary, loads
    S, engine = temp_summary
    assert S.build_operator_summary() == 2
    assert S.build_operator_summary() == 2  # a rebuild replaces the rows instead of adding to them
    with engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(operator_summary)).scalar() == 2
        assert conn.execute(select(loads.c.rows).where(loads.c.source == "operator_summary")).scalar() == 2

    path = S.export_csv(str(tmp_path / "out.csv"), str(tmp_path / "out_companies.csv"))
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    assert list(df.columns[:5]) == ["operator_id", "ba_code", "operator_name", "province", "ba_status"]
    assert list(df.ba_code) == ["T001", "T002"], "largest producer first"
    assert df.facilities.tolist() == ["3", "0"] and df.incidents.tolist() == ["", ""], "whole numbers; blanks stay blank"


def test_operator_summary_export_builds_it_when_missing(temp_summary, tmp_path):
    S, _ = temp_summary
    path = S.export_csv(str(tmp_path / "first.csv"), str(tmp_path / "first_companies.csv"))
    assert open(path, encoding="utf-8-sig").read().count("\n") == 3  # header + 2 operators


def test_operator_summary_uses_the_metric_definitions():
    """The summary reads backend/core/metrics.py: the same activities and products, named by summary column."""
    from backend.core import metrics
    from backend.pipeline.step4_summaries import operator_summary as S
    for defined, summary in ((metrics.VOLUMES, S.VOLUME_METRICS), (metrics.EMISSIONS, S.EMISSION_METRICS)):
        assert summary == [(c, a, p) for c, _, a, p in defined]
    for name in ("MIN_VOLUME_FOR_CHANGE", "BBL_PER_M3", "BOE_PER_10E3M3_GAS", "WATER_TYPES"):
        assert getattr(S, name) == getattr(metrics, name)
    assert metrics.BOE_PER_10E3M3_GAS == metrics.MCF_PER_10E3M3 / 6, "6 Mcf of gas = 1 boe"


def test_api_exports_the_stored_summary(temp_summary):
    from fastapi.testclient import TestClient
    from backend.app import server
    S, _ = temp_summary
    client = TestClient(server.app)
    missing = client.get("/export/operator_summary")
    assert missing.status_code == 404 and "Update data" in missing.json()["detail"], "never built: nothing to export"
    assert client.get("/status").json()["summary"] is None

    S.build_operator_summary()
    built_at = S.summary_record()["built_at"]
    res = client.get("/export/operator_summary")
    assert res.status_code == 200 and res.headers["content-type"].startswith("text/csv")
    assert f'filename="operator_summary_{built_at[:10].replace("-", "")}.csv"' in res.headers["content-disposition"]
    lines = res.content.decode("utf-8-sig").splitlines()
    assert lines[0].startswith("operator_id,ba_code,operator_name") and [l.split(",")[1] for l in lines[1:]] == ["T001", "T002"]
    assert client.get("/status").json()["summary"] == {"built_at": built_at, "rows": 2}
    assert client.get("/status").json()["company_summary"] == {"built_at": built_at, "rows": 2}, "no links: 2 groups"
    res = client.get("/export/company_summary")
    assert res.status_code == 200 and "company_summary_" in res.headers["content-disposition"]
    assert res.content.decode("utf-8-sig").splitlines()[0].startswith("group_id,group_name,main_ba_code")


def test_api_export_does_not_rebuild(temp_summary, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.app import server
    S, _ = temp_summary
    S.build_operator_summary()
    monkeypatch.setattr(S, "build_operator_summary", lambda *a: pytest.fail("the export must not rebuild the table"))
    monkeypatch.setattr(S, "compute_summary", lambda *a: pytest.fail("the export must not recompute the table"))
    assert TestClient(server.app).get("/export/operator_summary").status_code == 200


# ---------- company IDs and the review file (temp database, made-up companies) ----------

TARGETS = [
    {"name": "Northwind Resources Ltd.", "ba_code": ""},  # name search: T001 only
    {"name": "Northwind", "ba_code": ""},                 # name search: T001 and T004
    {"name": "Bluefield", "ba_code": "t002"},             # the list's code, any case
    {"name": "Nobody Energy Inc.", "ba_code": ""},        # no match: kept, blank
]


# ---------- target-list exports ----------

def test_target_summaries_cut_both_tables_to_the_list(temp_companies, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.core import targets
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.step4_summaries import operator_summary as S
    from backend.app import server
    company_ids.build_companies(_review(temp_companies / "targets.csv", [
        {"kind": "subsidiary", "child_ba_code": "T004", "parent_ba_code": "T001", "status": "confirmed"}]))
    S.build_operator_summary()
    ops, groups = S.target_summaries(TARGETS)
    assert list(ops.columns[:3]) == ["target_name", "ba_code", "operator_id"]
    assert [(r.target_name, r.ba_code) for r in ops.iloc[:-1].itertuples()] == [
        ("Northwind Resources Ltd.", "T001"), ("Northwind", "T001"), ("Northwind", "T004"), ("Bluefield", "T002")], \
        "the list's order; the same codes the report would search"
    last = ops.iloc[-1]
    assert last.target_name == "Nobody Energy Inc." and pd_isna(last.ba_code) and pd_isna(last.operator_id), \
        "a target with no match keeps its row, blank"
    t001_group = int(ops.iloc[0].group_id)
    assert list(groups.group_id) == [t001_group, int(ops.iloc[3].group_id)], "groups in the list's order, no repeats"
    assert groups.iloc[0].target_names == "Northwind Resources Ltd.; Northwind" and groups.iloc[0].members == 2
    assert groups.columns[0] == "target_names"

    paths = S.export_target_csv(TARGETS, str(temp_companies / "exports"))
    assert [os.path.basename(p)[:15] for p in paths] == ["target_operator", "target_companie"]
    assert S.export_target_csv([]) is None, "no target list: nothing written"

    client = TestClient(server.app)
    monkeypatch.setattr(targets, "load_target_operators", lambda: TARGETS)
    res = client.get("/export/target_operator_summary")
    assert res.status_code == 200 and "target_operator_summary_" in res.headers["content-disposition"]
    assert len(res.content.decode("utf-8-sig").splitlines()) == 1 + len(ops)
    res = client.get("/export/target_company_summary")
    assert res.status_code == 200 and res.content.decode("utf-8-sig").startswith("target_names,group_id")
    monkeypatch.setattr(targets, "load_target_operators", lambda: [])
    assert client.get("/export/target_operator_summary").status_code == 404


# ---------- Saskatchewan in the company summary ----------

def test_company_summary_splits_production_by_province(temp_companies):
    from datetime import date
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.step4_summaries import operator_summary as S
    with company_ids.get_engine().begin() as conn:
        conn.execute(insert(db.volumes), [
            {"production_month": "2026-08", "operator_ba_id": "10001", "operator_name": "Northwind Resources Ltd",
             "activity_id": "PROD", "product_id": "OIL", "volume": 300.0, "province": "SK"},
            {"production_month": "2026-08", "operator_ba_id": "10009", "operator_name": "WATER ONLY CORP.",
             "activity_id": "DISP", "product_id": "WATER", "volume": 50.0, "province": "SK"}])
    company_ids.build_companies(_review(temp_companies / "sk.csv", []))
    S.build_operator_summary()
    rows = S.compute_summary(date(2026, 9, 30)).set_index("ba_code")
    assert (rows.loc["10001", "province"], rows.loc["10001", "relation"]) == ("SK", "same company")
    groups = S.compute_company_summary(rows.reset_index(), date(2026, 9, 30)).set_index("main_ba_code")
    t001 = groups.loc["T001"]
    assert t001.provinces == "AB; SK" and t001.boe_per_day_sk > 0 and t001.boe_per_day_ab > 0
    assert abs(t001.boe_per_day - t001.boe_per_day_ab - t001.boe_per_day_sk) < 0.2, "the split adds up"
    assert groups.loc["10009", "provinces"] == "", "water handling isn't production"


# ---------- Monthly series per target (temp DB, made-up companies) ----------

def test_monthly_series_per_target(temp_companies, monkeypatch):
    import zipfile
    from sqlalchemy import insert
    from fastapi.testclient import TestClient
    from backend import db
    from backend.core import targets
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.step3_conformed import conformed
    from backend.pipeline.step5_monthly import monthly as M
    from backend.pipeline.step4_summaries import operator_summary as S
    from backend.app import server
    with company_ids.get_engine().begin() as conn:
        conn.execute(insert(db.volumes), [
            {"production_month": "2026-07", "operator_ba_id": "T001", "operator_name": "NORTHWIND RESOURCES LTD.",
             "activity_id": "PROD", "product_id": "GAS", "volume": 3100.0, "province": "AB"},
            {"production_month": "2026-08", "operator_ba_id": "10001", "operator_name": "Northwind Resources Ltd",
             "activity_id": "PROD", "product_id": "OIL", "volume": 300.0, "province": "SK"}])
        conn.execute(insert(db.well_infrastructure), [
            {"well_id": "ABWI100010106603W400", "province": "AB", "licensee_ba": "T001", "spud_date": "2026-07-15"},
            {"well_id": "ABWI100010106603W402", "province": "AB", "licensee_ba": "T001", "spud_date": "2026-07-15"},  # same bore
            {"well_id": "ABWI100020106603W400", "province": "AB", "licensee_ba": "T004", "spud_date": "2026-08-01"},
            {"well_id": "ABWI100030106603W400", "province": "AB", "licensee_ba": "T001", "spud_date": "2021-05-01"},  # too early
            {"well_id": "SKWI101010100112W200", "province": "SK", "licensee_ba": "10001", "spud_date": "2026-08-10"}])
        conn.execute(insert(db.facility_transfers), [
            {"month": "2026-08", "from_ba": "T006", "to_ba": "T001", "facilities": 12, "kind": "merger"},
            {"month": "2026-07", "from_ba": "T001", "to_ba": "T003", "facilities": 4, "kind": "asset transfer"},
            {"month": "2026-08", "from_ba": "T001", "to_ba": "T004", "facilities": 2, "kind": "asset transfer"},
            {"month": "2026-08", "from_ba": "10009", "to_ba": "10001", "facilities": 3, "kind": "asset transfer"}])  # SK
        conn.execute(insert(db.incidents), [
            {"incident_number": "X1", "incident_date": "2026-08-05", "ba_code": "T004"},
            {"incident_number": "X2", "incident_date": "2026-08-20", "ba_code": "T002"}])
    company_ids.build_companies(_review(temp_companies / "monthly.csv", [
        {"kind": "subsidiary", "child_ba_code": "T004", "parent_ba_code": "T001", "status": "confirmed"}]))
    conformed.build_conformed()  # as the update does: the readers use the conformed tables
    S.build_operator_summary()

    df = M.compute_monthly(TARGETS)
    assert list(df.columns) == M.COLUMNS
    assert list(dict.fromkeys(df.target_name)) == ["Northwind Resources Ltd.", "Northwind", "Bluefield"], \
        "the list's order; a target matching no code has no rows"
    north = df[df.target_name == "Northwind"].set_index(["province", "month"])
    assert north.iloc[0].ba_codes == "10001; T001; T004", "the whole group, with its Saskatchewan code"
    assert set(north.index) == {(p, m) for p in ("All", "AB", "SK") for m in ("2026-07", "2026-08")}
    aug = north.loc[("All", "2026-08")]
    assert (aug.gas_e3m3, aug.oil_m3, aug.days) == (5010.0, 300.0, 31)
    assert abs(aug.boe_per_day - (300 * S.BBL_PER_M3 + 5010 * S.BOE_PER_10E3M3_GAS) / 31) < 0.1
    assert north.loc[("AB", "2026-08")].oil_m3 == 0 and north.loc[("SK", "2026-08")].oil_m3 == 300
    jul_ab = north.loc[("AB", "2026-07")]
    assert jul_ab.gas_e3m3 == 3100 and jul_ab.liquids_share == 0 and pd_isna(jul_ab.water_oil_ratio), "no oil: no ratio"
    jul = north.loc[("All", "2026-07")]
    assert (jul.wells_spudded, jul.facilities_divested, jul.facilities_acquired) == (1, 4, 0), \
        "one wellbore (two events); the sale to an outside code"
    assert (aug.wells_spudded, aug.facilities_acquired, aug.facilities_divested, aug.releases) == (2, 15, 0, 1), \
        "the merger counts as acquired; a move between the group's own codes doesn't count; SK counts too"
    ab_aug, sk_aug = north.loc[("AB", "2026-08")], north.loc[("SK", "2026-08")]
    assert (ab_aug.wells_spudded, ab_aug.facilities_acquired, sk_aug.wells_spudded, sk_aug.facilities_acquired) == (1, 12, 1, 3), \
        "each province's row has its own wells and facility moves"
    assert pd_isna(sk_aug.releases), "AER releases are Alberta's: blank on Saskatchewan rows"
    assert set(df[df.target_name == "Bluefield"].province) == {"All", "AB"}

    folder = M.export_monthly(TARGETS, str(temp_companies / "monthly"))
    assert sorted(os.listdir(folder)) == ["all_targets_by_area.csv", "all_targets_by_facility_type.csv",
                                          "all_targets_monthly.csv", "bluefield", "northwind", "northwind_resources_ltd"]
    assert sorted(os.listdir(os.path.join(folder, "northwind"))) == ["by_area.csv", "by_facility_type.csv", "monthly.csv"]
    assert M.export_monthly([]) is None

    client = TestClient(server.app)
    monkeypatch.setattr(targets, "load_target_operators", lambda: TARGETS)
    res = client.get("/export/target_monthly", params={"target": "Northwind"})
    assert res.status_code == 200 and 'filename="monthly_northwind_' in res.headers["content-disposition"]
    one = zipfile.ZipFile(__import__("io").BytesIO(res.content))
    assert len(one.read("monthly.csv").decode("utf-8-sig").splitlines()) == 1 + len(north)
    res = client.get("/export/target_monthly")
    assert res.headers["content-type"] == "application/zip"
    assert "northwind/monthly.csv" in zipfile.ZipFile(__import__("io").BytesIO(res.content)).namelist()
    assert client.get("/export/target_monthly", params={"target": "Someone Else"}).status_code == 404
    assert list(df.year.unique()) == [2026] and df.columns[4] == "year"


def test_monthly_series_for_every_operator(temp_companies, monkeypatch):
    from sqlalchemy import insert
    from fastapi.testclient import TestClient
    from backend import db
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.step3_conformed import conformed
    from backend.pipeline.step5_monthly import monthly as M
    from backend.pipeline.step4_summaries import operator_summary as S
    from backend.app import server
    with company_ids.get_engine().begin() as conn:
        conn.execute(insert(db.volumes), [
            {"production_month": "2026-07", "operator_ba_id": "T001", "operator_name": "NORTHWIND RESOURCES LTD.",
             "activity_id": "PROD", "product_id": "GAS", "volume": 3100.0, "province": "AB"},
            {"production_month": "2026-08", "operator_ba_id": "10001", "operator_name": "Northwind Resources Ltd",
             "activity_id": "PROD", "product_id": "OIL", "volume": 300.0, "province": "SK"},
            {"production_month": "2026-08", "operator_ba_id": "BC00001", "operator_name": "WESTRIDGE GAS LTD.",
             "activity_id": "PROD", "product_id": "GAS", "volume": 50.0, "province": "BC"}])
        conn.execute(insert(db.well_infrastructure), [
            {"well_id": "ABWI100010106603W400", "province": "AB", "licensee_ba": "T001", "spud_date": "2026-07-15"},
            {"well_id": "ABWI100010106603W402", "province": "AB", "licensee_ba": "T001", "spud_date": "2026-07-15"},  # same bore
            {"well_id": "ABWI100020106603W400", "province": "AB", "licensee_ba": "T004", "spud_date": "2026-08-01"},
            {"well_id": "SKWI101010100112W200", "province": "SK", "licensee_ba": "10001", "spud_date": "2026-08-10"}])
        conn.execute(insert(db.facility_transfers), [
            {"month": "2026-08", "from_ba": "T006", "to_ba": "T001", "facilities": 12, "kind": "merger"},
            {"month": "2026-07", "from_ba": "T001", "to_ba": "T003", "facilities": 4, "kind": "asset transfer"},
            {"month": "2026-08", "from_ba": "T001", "to_ba": "T004", "facilities": 2, "kind": "internal"},
            {"month": "2026-08", "from_ba": "10009", "to_ba": "10001", "facilities": 3, "kind": "asset transfer"}])
        put_rows(conn, db.facility_volumes, [
            {"production_month": "2026-08", "facility_id": "ABBT0000001", "operator_ba_id": "T001", "activity_id": "PROD",
             "product_id": "GAS", "volume": 4000.0, "province": "AB"},
            {"production_month": "2026-08", "facility_id": "ABBT0000002", "operator_ba_id": "T001", "activity_id": "PROD",
             "product_id": "GAS", "volume": 1000.0, "province": "AB"}])
        conn.execute(insert(db.incidents), [
            {"incident_number": "X1", "incident_date": "2026-08-05", "ba_code": "T004"},
            {"incident_number": "X2", "incident_date": "2026-08-20", "ba_code": "T002"}])
    company_ids.build_companies(_review(temp_companies / "all_monthly.csv", [
        {"kind": "subsidiary", "child_ba_code": "T004", "parent_ba_code": "T001", "status": "confirmed"}]))
    conformed.build_conformed()
    with company_ids.get_engine().begin() as conn:  # a BC pipeline incident, as the conformed table holds them
        conn.execute(insert(db.incident_events), [{"source": "bcer", "incident_id": "BC-1", "date": "2026-08-03",
                                                   "operator_ba": "BC00001", "province": "BC"}])
    S.build_operator_summary()

    df = M.compute_operator_monthly()
    assert list(df.columns) == M.OPERATOR_MONTHLY_COLUMNS
    assert list(df.columns[:9]) == ["month", "year", "province", "ba_code", "operator_name", "operator_id", "group_id",
                                    "group_name", "group_ba_code"], "the join keys first"
    assert "T003" not in set(df.ba_code), "codes with no volumes (no operator summary row) are left out"
    row = df.set_index(["ba_code", "month"])
    t1, t4 = row.loc[("T001", "2026-08")], row.loc[("T004", "2026-08")]
    assert (t1.province, t1.gas_e3m3, t1.facilities_reporting, t1.facilities_acquired, t1.facilities_divested) == \
        ("AB", 5000.0, 2, 12, 0), "a merger is acquired; an internal move is neither"
    assert (row.loc[("T001", "2026-07")].gas_e3m3, row.loc[("T001", "2026-07")].wells_spudded,
            row.loc[("T001", "2026-07")].facilities_divested) == (3100.0, 1, 4), "one wellbore from two events"
    assert t4.group_id == t1.group_id and t4.group_ba_code == "T001" and t1.group_ba_code == "T001", \
        "a subsidiary carries its group's ID and main code"
    assert (t4.wells_spudded, t4.releases, row.loc[("T002", "2026-08")].releases) == (1, 1, 1)
    sk, bc = row.loc[("10001", "2026-08")], row.loc[("BC00001", "2026-08")]
    assert (sk.province, sk.oil_m3, sk.wells_spudded, sk.facilities_acquired) == ("SK", 300.0, 1, 3)
    assert pd_isna(sk.releases) and pd_isna(bc.releases), "AER releases are Alberta's: blank elsewhere"
    assert (bc.province, bc.bc_pipeline_incidents) == ("BC", 1) and pd_isna(t1.bc_pipeline_incidents)
    assert abs(t1.boe_per_day - 5000 * S.BOE_PER_10E3M3_GAS / 31) < 0.1 and t1.year == 2026
    assert t1.operator_name == "NORTHWIND RESOURCES LTD." and int(t1.operator_id) > 0

    path = M.export_operator_monthly(str(temp_companies / "exports"))
    assert os.path.basename(path).startswith("operators_monthly_") and path.endswith(".csv")
    res = TestClient(server.app).get("/export/operator_monthly")
    assert res.status_code == 200 and res.headers["content-type"].startswith("text/csv")
    assert 'filename="operators_monthly_' in res.headers["content-disposition"]
    lines = res.content.decode("utf-8-sig").splitlines()
    assert lines[0].startswith("month,year,province,ba_code") and len(lines) == 1 + len(df)


def test_monthly_series_stored_and_copied_to_an_export_database(temp_companies, tmp_path, monkeypatch):
    import sqlite3
    import pytest as _pytest
    from backend import db
    from backend.core.alerts import AtlasError
    from backend.db.connection import DatabaseSettings, make_engine
    from backend.pipeline.step5_monthly import monthly as M
    assert M.build_target_monthly(TARGETS) == len(M.compute_monthly(TARGETS))
    stored = M.stored_monthly()
    assert set(stored.target_name) == {"Northwind Resources Ltd.", "Northwind", "Bluefield"}
    assert stored.built_at.nunique() == 1 and stored.year.dtype.kind == "i"

    path = tmp_path / "company.db"
    con = sqlite3.connect(path)
    con.execute("create table target_monthly (target_name varchar(200), month varchar(7))")  # an older layout
    con.execute("create table their_own_table (x integer)")
    con.execute("insert into their_own_table values (7)")
    con.commit()
    con.close()
    settings = DatabaseSettings(url=f"sqlite:///{path.as_posix()}")
    monkeypatch.setattr(M, "build_target_monthly", lambda: None)  # export what's stored
    assert M.export_monthly_to_db(settings) == len(stored)
    assert M.export_monthly_to_db(settings) == len(stored), "replaced, never appended"
    con = sqlite3.connect(path)
    assert con.execute("select count(*) from target_monthly").fetchone()[0] == len(stored)
    columns = [r[1] for r in con.execute("pragma table_info(target_monthly)")]
    assert columns == [c.name for c in db.target_monthly.c], "an older layout is recreated"
    assert con.execute("select x from their_own_table").fetchall() == [(7,)], "nothing else in their database changes"
    assert con.execute("select count(*) from sqlite_master where type='table'").fetchone()[0] == 2
    con.close()

    assert M.export_settings({"EXPORT_DB_TYPE": "azure_sql", "EXPORT_DB_SERVER": "s.database.windows.net",
                              "EXPORT_DB_NAME": "atlas", "EXPORT_DB_AUTH": "entra_mfa", "EXPORT_DB_USER": "a@b.com",
                              "DB_TYPE": "sqlserver"}).type == "azure_sql", "EXPORT_ names only"
    assert M.export_settings({"DB_TYPE": "sqlserver"}) is None
    for bad, message in ((None, "No export database"), (DatabaseSettings(type="sqlite"), "Atlas's own"),
                         (DatabaseSettings(type="sqlserver"), "DB_SERVER"), (DatabaseSettings(url=str(make_engine().url)), "own database")):  # Atlas's database, wherever it is
        monkeypatch.setattr(M, "export_settings", lambda: None)
        with _pytest.raises(AtlasError) as e:
            M.check_export_settings(bad)
        assert e.value.code == "E401" and message in str(e.value)


# ---------- monthly breakdowns by facility type and area ----------

def test_monthly_breakdowns_by_facility_type_and_area(temp_companies, monkeypatch):
    import io
    import zipfile
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.step5_monthly import monthly as M
    with company_ids.get_engine().begin() as conn:
        put_rows(conn, db.facility_volumes, [
            {"production_month": "2026-08", "facility_id": fac, "operator_ba_id": op, "activity_id": act,
             "product_id": prod, "province": prov, "volume": vol}
            for fac, op, act, prod, prov, vol in (
                ("ABBT0000001", "T001", "PROD", "OIL", "AB", 310.0), ("ABBT0000001", "T001", "PROD", "WATER", "AB", 90.0),
                ("ABBT0000002", "T001", "PROD", "OIL", "AB", 31.0), ("ABGP0000003", "T004", "PROD", "GAS", "AB", 600.0),
                ("ABGP0000003", "T004", "FLARE", "GAS", "AB", 6.0), ("ABBT0000009", "T002", "PROD", "OIL", "AB", 99.0))])
        conn.execute(insert(db.volume_facilities), [
            {"facility_id": fac, "province": "AB", "subtype_desc": sub, "township": "50", "range_number": "1",
             "meridian": "5", "last_month": "2026-08"}
            for fac, sub in (("ABBT0000001", "CRUDE OIL MULTIWELL PRORATION BATTERY"),
                             ("ABBT0000002", "CRUDE OIL MULTIWELL PRORATION BATTERY"),
                             ("ABGP0000003", "GAS PLANT SWEET"), ("ABBT0000009", "CRUDE OIL SINGLE-WELL BATTERY"))])
        conn.execute(insert(db.well_infrastructure), [
            {"well_id": f"ABWI10001010010{n}W500", "province": "AB", "licensee_ba": "T001", "linked_facility_id": fac,
             "field_name": field}
            for n, (fac, field) in enumerate((("ABBT0000001", "PEMBINA"), ("ABBT0000001", "PEMBINA"),
                                              ("ABBT0000001", "WILLESDEN GREEN"), ("ABGP0000003", "KAYBOB SOUTH")))])
    company_ids.build_companies(_review(temp_companies / "breakdowns.csv", [
        {"kind": "subsidiary", "child_ba_code": "T004", "parent_ba_code": "T001", "status": "confirmed"}]))
    by_type, by_area = M.compute_breakdowns(TARGETS)
    north = by_type[by_type.target_name == "Northwind"].set_index("facility_type")
    assert north.loc["Crude oil multiwell proration battery", "oil_m3"] == 341.0 and north.loc["Crude oil multiwell proration battery", "facilities"] == 2
    assert north.loc["Gas plant sweet", "gas_e3m3"] == 600.0 and north.loc["Gas plant sweet", "flared_e3m3"] == 6.0
    assert abs(north.loc["Gas plant sweet", "boe_per_day"] - 600 * M.BOE_PER_10E3M3_GAS / 31) < 0.1
    areas = by_area[by_area.target_name == "Northwind"].set_index("area")
    assert areas.loc["Pembina", "oil_m3"] == 310.0, "the field most of the facility's wells are in"
    assert areas.loc["Kaybob South", "gas_e3m3"] == 600.0
    assert areas.loc["Twp 50 Rge 1 W5", "oil_m3"] == 31.0, "no linked well: the township and range"
    assert set(by_type[by_type.target_name == "Bluefield"].facility_type) == {"Crude oil single-well battery"}
    # one facility at a time (the Operators page's Top assets): named by its facility name, else its ID
    (by_facility,) = M.compute_breakdowns(TARGETS, kinds=("facility",))
    mine = by_facility[by_facility.target_name == "Northwind"].set_index("facility")
    assert mine.loc["ABBT0000001", "oil_m3"] == 310.0 and mine.loc["ABBT0000002", "oil_m3"] == 31.0
    assert mine.loc["ABGP0000003", "gas_e3m3"] == 600.0 and (mine.facilities == 1).all()
    # the Operators page's Summary: every split in one read, each facility with its asset type and linked wells
    from backend.app.pages.operator_breakdowns import breakdowns, asset_class
    assert asset_class("CRUDE OIL MULTIWELL PRORATION BATTERY") == "Crude"
    assert asset_class("IN-SITU OIL SANDS") == "Thermal" and asset_class("GAS PLANT SWEET") == "Gas"
    assert asset_class("SULPHUR REPORTING AT OIL SANDS") == "Thermal", "not Crude: an oil sands facility"
    assert asset_class("HEAVY CRUDE OIL SINGLE-WELL BATTERY") == "Heavy" and asset_class("DISPOSAL") == "Other"
    out = breakdowns([t for t in TARGETS if t["name"] == "Northwind"])
    assert set(out) == {"area", "facility", "asset_type", "location"}
    fac = out["facility"]
    names = fac["areas"]
    assert fac["types"][names.index("ABBT0000001")] == "Crude" and fac["types"][names.index("ABGP0000003")] == "Gas"
    assert fac["wells"][names.index("ABBT0000001")] == 3 and fac["wells"][names.index("ABBT0000002")] is None
    by_class = {out["asset_type"]["areas"][r[2]]: r[3] for r in out["asset_type"]["rows"]}
    assert abs(by_class["Crude"] - 341.0 * M.BBL_PER_M3) < 2 and set(by_class) == {"Crude", "Gas"}  # boe/d rounded
    assert out["location"]["areas"] == ["Twp 50 Rge 1 W5"], "every facility's township and range"

    files = M.monthly_files(TARGETS)
    assert {"all_targets_monthly.csv", "all_targets_by_facility_type.csv", "all_targets_by_area.csv",
            "northwind/monthly.csv", "northwind/by_facility_type.csv", "northwind/by_area.csv"} <= set(files)
    single = zipfile.ZipFile(io.BytesIO(M.monthly_zip([t for t in TARGETS if t["name"] == "Northwind"], single=True)))
    assert sorted(single.namelist()) == ["by_area.csv", "by_facility_type.csv", "monthly.csv"]


# ---------- Data page: one target's monthly production ----------

def test_data_page_production_series(temp_companies, monkeypatch):
    from sqlalchemy import insert
    from fastapi.testclient import TestClient
    from backend import db
    from backend.core import targets
    from backend.pipeline.step2_companies import company_ids
    from backend.app import server
    with company_ids.get_engine().begin() as conn:
        conn.execute(insert(db.volumes), [
            {"production_month": "2026-08", "operator_ba_id": "10001", "operator_name": "Northwind Resources Ltd",
             "activity_id": "PROD", "product_id": "OIL", "volume": 310.0, "province": "SK"}])
    company_ids.build_companies(_review(temp_companies / "data_page.csv", []))
    from backend.pipeline.step4_summaries import operator_summary as S
    S.build_operator_summary()  # target groups come from the summaries
    monkeypatch.setattr(targets, "load_target_operators", lambda: TARGETS)
    client = TestClient(server.app)
    data = client.get("/data/production", params={"target": "Northwind Resources Ltd."}).json()
    assert data["provinces"] == ["AB", "SK"] and "10001" in data["ba_codes"], "the group, with its Saskatchewan code"
    rows = {(r["month"], r["province"]): r for r in data["rows"]}
    assert rows[("2026-08", "SK")]["oil_m3"] == 310.0 and rows[("2026-08", "All")]["gas_e3m3"] == 5000.0
    assert rows[("2026-08", "All")]["days"] == 31 and rows[("2026-08", "All")]["boe_per_day"] > 0
    assert client.get("/data/production", params={"target": "Someone Else"}).status_code == 404
    # The Data overview's panels: water, flaring and the monthly event counts come with each row
    assert {"water_injected_m3", "steam_injected_m3", "flared_e3m3", "vented_e3m3", "fuel_e3m3", "wells_spudded",
            "facilities_acquired", "facilities_divested", "releases"} <= set(rows[("2026-08", "All")])
    splits = client.get("/data/breakdowns", params={"target": "Northwind Resources Ltd."})
    assert splits.status_code == 200 and {"target", "area", "facility", "asset_type", "location"} <= set(splits.json())
    areas = splits.json()["area"]
    assert {"areas", "rows"} <= set(areas)
    assert all(0 <= r[2] < len(areas["areas"]) for r in areas["rows"]), "rows point at an area name"
    assert {"areas", "rows", "types", "wells"} <= set(splits.json()["facility"]), "facilities add types and wells"
    assert client.get("/data/breakdowns", params={"target": "Someone Else"}).status_code == 404


# ---------- Incidents page: the AER release log ----------

def test_incident_log_for_all_operators_and_one_target(temp_companies, monkeypatch):
    from sqlalchemy import insert
    from fastapi.testclient import TestClient
    from backend import db
    from backend.app.pages import incident_log
    from backend.core import targets
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.step3_conformed import conformed
    from backend.pipeline.step4_summaries import operator_summary as S
    from backend.app import server
    with company_ids.get_engine().begin() as conn:
        conn.execute(insert(db.incidents).values(
            incident_number="X2", incident_date="2026-08-20", ba_code="T001", licensee_name="Northwind",
            substance="Crude Oil", volume_released=2.5, volume_unit="m3", location="06-28-001-06W4", injuries=1))
        conn.execute(insert(db.incidents), [
            {"incident_number": "X1", "incident_date": "2019-03-05", "ba_code": "T002", "licensee_name": "Bluefield"},
            {"incident_number": "X3", "incident_date": "2024-01-01", "ba_code": "Z999", "licensee_name": "Nobody Ltd."}])
        conn.execute(insert(db.loads).values(source="aer_incidents", unit="snapshot", rows=3,
                                             loaded_at="2026-10-19T13:00:00"))
    company_ids.build_companies(_review(temp_companies / "incidents.csv", []))
    conformed.build_conformed()  # as the update does: the readers use the conformed tables
    S.build_operator_summary()  # target groups come from the summaries
    monkeypatch.setattr(incident_log, "get_engine", company_ids.get_engine)
    monkeypatch.setattr(targets, "load_target_operators", lambda: TARGETS)
    client = TestClient(server.app)

    incident_log._cache.clear()  # another test's log
    every = client.get("/data/incidents").json()  # the summary: no rows
    assert every["retrieved_at"] == "2026-10-19" and every["detailed"] and every["target"] is None
    assert "rows" not in every and every["figures"]["releases"] == 3 and every["figures"]["latest"] == "2026-08-20"
    assert every["kinds"]["released_m3"]["kind"] == "number" and every["kinds"]["incident_date"]["kind"] == "date"
    assert {"value": "Crude Oil", "label": "Crude Oil", "count": 1} in every["kinds"]["substance"]["options"]

    def page(**query):
        answer = client.post("/data/incidents/rows", json=query).json()
        return answer, [dict(zip(answer["fields"], r)) for r in answer["rows"]]
    answer, rows = page()
    assert [r["incident_number"] for r in rows] == ["X2", "X3", "X1"], "newest first"
    assert (answer["matched"], answer["total"]) == (3, 3)
    x2 = rows[0]
    assert (x2["location"], x2["injuries"], x2["released_m3"], x2["released_e3m3"]) == ("06-28-001-06W4", 1, 2.5, None)
    assert x2["group_name"] and rows[1]["group_name"] is None, "a code outside our company links has no group"
    _, rows = page(sort={"key": "released_m3", "dir": "asc"})
    assert [r["incident_number"] for r in rows] == ["X2", "X1", "X3"], "blanks last, in the log's order (oldest first)"
    _, rows = page(sort={"key": "licensee_name", "dir": "desc"})
    assert [r["licensee_name"] for r in rows] == ["Northwind", "Nobody Ltd.", "Bluefield"], "Z–A, case ignored"
    answer, rows = page(search="NORTH", filters=[{"key": "incident_date", "op": "dates", "a": "2020-01-01", "b": ""}])
    assert [r["incident_number"] for r in rows] == ["X2"] and (answer["matched"], answer["total"]) == (1, 3)
    _, rows = page(filters=[{"key": "released_m3", "op": "gte", "a": 3}])
    assert rows == [], "at least 3 m³: none"
    _, rows = page(filters=[{"key": "licensee_name", "op": "in", "values": ["Bluefield", "Nobody Ltd."]}])
    assert [r["incident_number"] for r in rows] == ["X3", "X1"]
    csv = client.post("/data/incidents/csv", json={"export": [
        {"key": "incident_number", "label": "Incident"}, {"key": "released_m3", "label": "Released (m³)", "digits": 2}]})
    assert csv.text.splitlines() == ["Incident,Released (m³)", "X2,2.5", "X3,", "X1,"], "every match, all pages"

    one = client.get("/data/incidents", params={"target": "Northwind Resources Ltd."}).json()
    assert one["figures"]["releases"] == 1 and "T001" in one["ba_codes"]
    _, rows = page(target="Northwind Resources Ltd.")
    assert [r["incident_number"] for r in rows] == ["X2"]
    assert client.get("/data/incidents", params={"target": "Someone Else"}).status_code == 404
    assert client.post("/data/incidents/rows", json={"target": "Someone Else"}).status_code == 404


# ---------- Acquisitions page: moves and production before / after ----------

def test_acquisitions_compare_moved_facilities_with_typical(tmp_path, monkeypatch):
    """One facility moves T001 -> T002 in 2022-08; three of the same kind stay put. The mover's 6 months after are 20%
    above its 6 months before; the others fall 10%: typical -10%, vs typical = 1.2 / 0.9 - 1 = +33.3%."""
    from sqlalchemy import insert
    from fastapi.testclient import TestClient
    from backend import db
    from backend.app.pages import acquisitions as A
    from backend.core import targets
    from backend.app import server
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'acq.db').as_posix()}")
    monkeypatch.setattr(A, "get_engine", lambda: engine)
    A._cache.clear()
    months = [f"2022-{m:02d}" for m in range(1, 13)] + [f"2023-{m:02d}" for m in range(1, 7)]
    ids = ["ABBT0000001", "ABBT0000002", "ABBT0000003", "ABBT0000004"]
    history, volumes, details = [], [], []
    for f in ids:
        end_month = None
        if f == ids[0]:
            end_month = "2022-07"
        details.append({"facility_id": f, "province": "AB", "subtype_desc": "CRUDE OIL MULTIWELL PRORATION BATTERY",
                        "last_month": "2023-06"})
        history.append({"facility_id": f, "province": "AB", "facility_subtype_desc": "CRUDE OIL MULTIWELL PRORATION BATTERY",
                        "facility_name": f"Battery {f[-1]}", "operator_ba": "T001", "operator_name": "SELLER LTD.",
                        "start_month": "2010-01", "end_month": end_month})
        for m in months:
            later = m > "2022-08"
            # every battery makes 100 until 2022-08; then the first (now T002's) makes 120, the others 90
            volume, operator = 100.0, "T001"
            if later and f == ids[0]:
                volume, operator = 120.0, "T002"
            elif later:
                volume = 90.0
            volumes.append({"production_month": m, "facility_id": f, "operator_ba_id": operator,
                            "activity_id": "PROD", "product_id": "OIL", "province": "AB", "volume": volume})
    history.append({"facility_id": ids[0], "province": "AB", "facility_subtype_desc": "CRUDE OIL MULTIWELL PRORATION BATTERY",
                    "facility_name": "Battery 1", "operator_ba": "T002", "operator_name": "BUYER LTD.",
                    "start_month": "2022-08", "end_month": None})
    with engine.begin() as conn:
        conn.execute(insert(db.facility_operator_history), history)
        put_rows(conn, db.facility_volumes, volumes)
        conn.execute(insert(db.volume_facilities), details)
        conn.execute(insert(db.facility_transfers).values(month="2022-08", from_ba="T001", from_name="SELLER LTD.",
                                                          to_ba="T002", to_name="BUYER LTD.", facilities=1,
                                                          facility_types="BT 1", kind="asset transfer"))

    d = A.acquisitions()
    assert d["range"] == {"first": "2022-01", "last": "2023-06", "window": 6, "compared_from": "2022-07",
                          "compared_to": "2022-12"}
    move = dict(zip(d["moves"]["fields"], d["moves"]["rows"][0]))
    assert (move["producing"], move["change"], move["typical_change"], move["vs_typical"]) == (1, 20.0, -10.0, 33.33)
    assert move["boe_d_before"] == round(600 * 6.2898 / 181, 2), "Feb–Jul 2022: 181 days"
    buyer = dict(zip(d["buyers"]["fields"], d["buyers"]["rows"][0]))
    assert (buyer["buyer"], buyer["moves"], buyer["vs_typical"]) == ("BUYER LTD.", 1, 33.33), "no company links: its name"
    assert d["summary"]["deals"] == 0 and d["summary"]["moves"] == 1 and d["summary"]["vs_typical"] == 33.33

    sold = A.acquisitions({"T001"})
    assert sold["moves"]["rows"][0][sold["moves"]["fields"].index("side")] == "Sold" and not sold["buyers"]["rows"]

    monkeypatch.setattr(targets, "load_target_operators", lambda: [])
    client = TestClient(server.app)
    page = client.get("/data/acquisitions").json()
    assert page["summary"]["moves"] == 1 and page["target"] is None
    assert client.get("/data/acquisitions", params={"target": "Someone Else"}).status_code == 404
    A._cache.clear()


def test_readers_use_conformed_incidents(temp_companies, monkeypatch):
    """A release only in incident_events (not in AER's own table) reaches the summary and the Incidents page's log:
    both read the conformed table."""
    from datetime import date
    from sqlalchemy import insert
    from backend import db
    from backend.app.pages import incident_log
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.step4_summaries import operator_summary as S
    with company_ids.get_engine().begin() as conn:
        conn.execute(insert(db.incident_events), [{
            "source": "aer", "incident_id": "Z1", "province": "AB", "date": "2026-08-01", "operator_ba": "T001",
            "operator_name": "Northwind", "site_type": "Oil Well", "cause": "Corrosion", "failure_type": "Corrosion Internal",
            "substance": "Crude Oil", "volume_released": 4.0, "volume_unit": "m3"}])
        conn.execute(insert(db.loads).values(source="aer_incidents", unit="snapshot", rows=1, loaded_at="2026-10-19T13:00:00"))
    company_ids.build_companies(_review(temp_companies / "conformed.csv", []))
    S.build_operator_summary(today=date(2026, 10, 19))
    row = S.stored_summary("operator").set_index("ba_code").loc["T001"]
    assert (row.incidents, row.incidents_5y, row.top_failure_type_5y) == (1, 1, "Corrosion Internal")
    monkeypatch.setattr(incident_log, "get_engine", company_ids.get_engine)
    incident_log._cache.clear()
    log = incident_log.incident_log()
    assert [r[log["fields"].index("incident_number")] for r in log["rows"]] == ["Z1"]


def test_bc_facilities_in_summary(temp_companies):
    """A BC code's facilities (BCER list, cancelled permits left out) fill the summary's facility counts."""
    from datetime import date
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.step4_summaries import operator_summary as S
    fac = lambda code, kind, status: dict(facility_id=code, facility_type=kind, status=status, operator_ba="BC00010")
    with company_ids.get_engine().begin() as conn:
        conn.execute(insert(db.volumes), [{"production_month": "2026-08", "operator_ba_id": "BC00010", "operator_name": "NORTHWIND",
                                           "activity_id": "PROD", "product_id": "GAS", "volume": 1.0, "province": "BC"}])
        conn.execute(insert(db.bc_facilities), [fac("BC00000001", "Battery Site", "Active"),
                                                fac("BC00000002", "Water Hub", "Suspended"),
                                                fac("BC00000003", "Test Facility", "Cancelled")])
    row = S.compute_summary(date(2026, 9, 30)).set_index("ba_code").loc["BC00010"]
    assert (row.facilities, row.facilities_active, row.water_facilities) == (2, 1, 1)


def test_a_moves_assets_corroborate_it_from_the_licences(tmp_path, monkeypatch):
    """A move's Assets: the wells reporting to its facility (licence, surface location, today's licensee: the buyer's,
    the seller's or another's) and the Alberta pipelines from or to those wells' locations."""
    from sqlalchemy import insert
    from backend import db
    from backend.app.pages import acquisitions as A
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'assets.db').as_posix()}")
    monkeypatch.setattr(A, "get_engine", lambda: engine)
    monkeypatch.setattr(A, "_cache", {})
    history = lambda ba, start, end: {"facility_id": "ABBT0000001", "province": "AB", "facility_subtype_desc": "BATTERY",
                                      "facility_name": "Battery 1", "operator_ba": ba, "start_month": start, "end_month": end}
    well = lambda licence, ba: {"well_id": f"ABWI{licence}", "province": "AB", "licence_number": licence,
                                "licensee_ba": ba, "linked_facility_id": "ABBT0000001", "status_mode": "PUMP"}
    with engine.begin() as conn:
        conn.execute(insert(db.facility_operator_history), [history("T001", "2010-01", "2024-04"),
                                                            history("T002", "2024-05", None)])
        conn.execute(insert(db.well_infrastructure), [well("0000001", "T002"), well("0000002", "T001")])
        conn.execute(insert(db.well_locations), [
            {"province": "AB", "licence_number": "0000001", "surface_location": "01-01-001-01W4"},
            {"province": "AB", "licence_number": "0000002", "surface_location": "02-02-002-02W4"}])
        conn.execute(insert(db.ab_pipelines), [
            {"segment_id": "1", "licence_line": "100-1", "from_location": "09-09-009-09W4", "to_location": "01-01-001-01W4",
             "status": "Operating", "operator_ba": "T002"},
            {"segment_id": "2", "licence_line": "200-1", "from_location": "05-05-005-05W4", "to_location": "06-06-006-06W4",
             "status": "Operating", "operator_ba": "T002"}])
        conn.execute(insert(db.business_associates), [{"ba_code": "T002", "province": "AB", "legal_name": "BUYER LTD."}])
    a = A.move_assets("2024-05", "T001", "T002")
    assert a["counts"]["facilities"] == 1
    assert a["counts"]["wells"] == {"total": 2, "Buyer": 1, "Seller": 1, "Other": 0}
    wells = {r[0]: r for r in a["wells"]["rows"]}
    f = a["wells"]["fields"]
    assert wells["0000001"][f.index("surface_location")] == "01-01-001-01W4" and wells["0000001"][f.index("side")] == "Buyer"
    assert wells["0000001"][f.index("licensee")] == "BUYER LTD." and wells["0000002"][f.index("side")] == "Seller"
    p = a["pipelines"]
    assert [r[p["fields"].index("licence_line")] for r in p["rows"]] == ["100-1"], "only lines from / to a well's site"
    assert A.move_assets("2024-05", "T001", "T999") is None
    import io as _io, zipfile
    with zipfile.ZipFile(_io.BytesIO(A.move_assets_zip("2024-05", "T001", "T002"))) as z:
        assert sorted(z.namelist()) == ["facilities.csv", "pipelines.csv", "wells.csv"]
        wells_csv = z.read("wells.csv").decode()
        assert wells_csv.startswith("Licence,UWI,Province,Surface location,Bottom-hole location (UWI)")
        assert "01-01-001-01W4" in wells_csv
        assert "100-1,09-09-009-09W4,01-01-001-01W4" in z.read("pipelines.csv").decode()
    # the page's Wells tab: every move's wells with surface location and how many pipelines are at it (one value per
    # cell, 1NF: the pipelines themselves are the Pipelines tab's rows, joined by site), and per-move counts
    monkeypatch.setattr(A, "_cache", {})
    v = A.well_transfers()
    counts = dict(zip(v["counts"]["fields"], v["counts"]["rows"][0]))
    assert (counts["month"], counts["wells"], counts["pipelines"]) == ("2024-05", 2, 1)
    f = v["wells"]["fields"]
    rows = {r[f.index("licence_number")]: r for r in v["wells"]["rows"]}
    first = rows["0000001"]
    assert first[f.index("surface_location")] == "01-01-001-01W4"
    assert not {"pipe_from", "pipe_to", "pipe_lines"} & set(f), "no list columns"
    assert first[f.index("pipe_count")] == 1
    assert rows["0000002"][f.index("pipe_count")] == 0 and v["total"] == 2 and not v["truncated"]
    assert A.well_transfers(["T999"])["total"] == 0, "a target with no moves gets none"
    csv = A.well_transfers_csv(["T002"])
    header = csv.splitlines()[0].split(",")
    assert {"UWI", "Surface location", "Pipelines at the site"} <= set(header) and "Pipeline from" not in header


def test_uwis_are_written_and_located_from_their_16_characters():
    from backend.app.pages import acquisitions as A
    assert A.format_uwi("100010100115W400") == "100/01-01-001-15W4/00"
    assert A.uwi_location("100140504304W500") == "14-05-043-04W5"
    assert A.format_uwi("200C079J094A1100") == "200/C-079-J/094-A-11/00", "BC's NTS form"
    assert A.uwi_location("200C079J094A1100") == "C-079-J/094-A-11"
    assert A.format_uwi("") is None and A.format_uwi("12345") is None
    assert A._raw_uwi("ABWI100010100115W400") == "100010100115W400" and A._raw_uwi("SKWI101010100112W200")[0] == "1"


def test_production_windows_around_a_move(tmp_path, monkeypatch):
    """12 months before / after the move month (the move month in neither), avg boe/d over calendar days; months a well
    didn't report count as zero; too few months inside the data give no figure; a well never in the data gets none."""
    import calendar
    import pandas as pd
    from backend import db
    from backend.app.pages import acquisitions as A
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'prod.db').as_posix()}")
    months = [f"{y}-{m:02d}" for y in (2024, 2025) for m in range(1, 13)]
    rows = [{"well_id": "ABWI1", "month": m, "province": "AB", "oil_m3": 10.0} for m in months]
    rows = [r for r in rows if r["month"] != "2024-06"]  # a month off (another well reports it): counts as zero
    rows.append({"well_id": "ABWI2", "month": "2024-06", "province": "AB", "oil_m3": 1.0})
    put_rows(engine, db.well_production, rows)
    keys = pd.DataFrame({"prod_id": ["ABWI1", "ABWI1", "ABWI9"], "month": ["2025-01", "2024-02", "2025-01"]})
    with engine.connect() as conn:
        w = A.production_windows(conn, keys)
    days = lambda ms: sum(calendar.monthrange(int(m[:4]), int(m[5:]))[1] for m in ms)
    before = [m for m in months if "2024-01" <= m <= "2024-12"]
    after = [m for m in months if "2025-02" <= m <= "2025-12"]
    boe = 10 * 6.2898
    assert w.boe_d_before[0] == round(boe * (len(before) - 1) / days(before), 1)
    assert w.boe_d_after[0] == round(boe * len(after) / days(after), 1)
    assert w.boe_d_latest[0] == round(boe / 31, 1)
    assert pd.isna(w.boe_d_before[1]), "one month inside the data before Feb 2024: too few"
    assert w.boe_d_before[2] != w.boe_d_before[2] and pd.isna(w.boe_d_latest[2]), "a well never in the data"


def test_transfers_by_asset_type_tables(tmp_path, monkeypatch):
    """The Facilities and Pipelines tabs: every move's facilities (name, wells linked, today's operator and side) and
    the Alberta pipelines at its wells' sites (from, to, site matched, licensee), with CSVs of every row."""
    from sqlalchemy import insert
    from backend import db
    from backend.app.pages import acquisitions as A
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'tabs.db').as_posix()}")
    monkeypatch.setattr(A, "get_engine", lambda: engine)
    monkeypatch.setattr(A, "_cache", {})
    history = lambda ba, start, end: {"facility_id": "ABBT0000001", "province": "AB", "facility_subtype_desc": "BATTERY",
                                      "facility_name": "Battery 1", "operator_ba": ba, "start_month": start, "end_month": end}
    with engine.begin() as conn:
        conn.execute(insert(db.facility_operator_history), [history("T001", "2010-01", "2024-04"),
                                                            history("T002", "2024-05", None)])
        # two moved wells, one at each end of the same pipeline
        conn.execute(insert(db.well_infrastructure), [
            {"well_id": "ABWI100010100101W400", "province": "AB", "licence_number": "0000001", "licensee_ba": "T002",
             "linked_facility_id": "ABBT0000001"},
            {"well_id": "ABWI100090900909W400", "province": "AB", "licence_number": "0000009", "licensee_ba": "T002",
             "linked_facility_id": "ABBT0000001"}])
        conn.execute(insert(db.well_locations), [
            {"province": "AB", "licence_number": "0000001", "surface_location": "01-01-001-01W4"},
            {"province": "AB", "licence_number": "0000009", "surface_location": "09-09-009-09W4"}])
        conn.execute(insert(db.ab_pipelines), [
            {"segment_id": "1", "licence_line": "100-1", "from_location": "09-09-009-09W4", "to_location": "01-01-001-01W4",
             "status": "Operating", "operator_ba": "T002"}])
        conn.execute(insert(db.business_associates), [{"ba_code": "T002", "province": "AB", "legal_name": "BUYER LTD."}])
    fac = A.asset_transfers("facilities")
    row = dict(zip(fac["rows"]["fields"], fac["rows"]["rows"][0]))
    assert (row["facility_id"], row["wells"], row["operator_now"], row["side"]) == ("ABBT0000001", 2, "BUYER LTD.", "Buyer")
    pipes = A.asset_transfers("pipelines", ["T002"])
    lines = [dict(zip(pipes["rows"]["fields"], r)) for r in pipes["rows"]["rows"]]
    # one row per move, well site and line (1NF): the line touches both moved wells' sites, so each well joins to it
    assert sorted(x["site"] for x in lines) == ["01-01-001-01W4", "09-09-009-09W4"]
    assert {(x["licence_line"], x["from_location"], x["side"]) for x in lines} == {("100-1", "09-09-009-09W4", "Buyer")}
    assert A.asset_transfers("pipelines", ["T999"])["total"] == 0
    assert A.asset_transfers_csv("facilities").startswith("Month,Seller BA,Seller,Buyer BA,Buyer,Province,Facility")
    assert "Pipeline from,Pipeline to,Well site matched" in A.asset_transfers_csv("pipelines")


def test_the_update_stores_transfer_wells_and_pipelines(tmp_path, monkeypatch):
    """Step 4 stores the Transfers page's wells and pipelines as tables (well_transfers, transfer_pipelines); the app
    then reads them instead of working them out, with the same rows and counts; an export holds the pipelines."""
    from sqlalchemy import insert, select, func
    from backend import db
    from backend.app.pages import acquisitions as A
    from backend.pipeline.step4_summaries import transfer_assets
    from backend.pipeline.step6_exports import completions as C
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'stored.db').as_posix()}")
    monkeypatch.setattr(A, "get_engine", lambda: engine)
    monkeypatch.setattr(transfer_assets, "get_engine", lambda: engine)
    monkeypatch.setattr(A, "_cache", {})
    history = lambda ba, start, end: {"facility_id": "ABBT0000001", "province": "AB", "facility_subtype_desc": "BATTERY",
                                      "facility_name": "Battery 1", "operator_ba": ba, "start_month": start, "end_month": end}
    with engine.begin() as conn:
        conn.execute(insert(db.facility_operator_history), [history("T001", "2010-01", "2024-04"),
                                                            history("T002", "2024-05", None)])
        conn.execute(insert(db.well_infrastructure), [
            {"well_id": "ABWI100010100101W400", "province": "AB", "licence_number": "0000001", "licensee_ba": "T002",
             "linked_facility_id": "ABBT0000001"},
            {"well_id": "ABWI100090900909W400", "province": "AB", "licence_number": "0000009", "licensee_ba": "T002",
             "linked_facility_id": "ABBT0000001"}])
        conn.execute(insert(db.well_locations), [
            {"province": "AB", "licence_number": "0000001", "surface_location": "01-01-001-01W4"},
            {"province": "AB", "licence_number": "0000009", "surface_location": "09-09-009-09W4"}])
        conn.execute(insert(db.ab_pipelines), [
            {"segment_id": "1", "licence_line": "100-1", "from_location": "09-09-009-09W4", "to_location": "01-01-001-01W4",
             "status": "Operating", "operator_ba": "T002"}])
        conn.execute(insert(db.business_associates), [{"ba_code": "T002", "province": "AB", "legal_name": "BUYER LTD."}])
        conn.execute(insert(db.loads).values(source="facility_transfers", unit="table", rows=1,
                                             loaded_at="2026-12-01T10:00:00"))
    computed = A.well_transfers()
    computed_pipes = A.asset_transfers("pipelines")

    assert transfer_assets.build_transfer_assets() == (2, 2)
    with engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(db.well_transfers)).scalar() == 2
        assert conn.execute(select(func.count()).select_from(db.transfer_pipelines)).scalar() == 2

    # from now on the app reads the stored tables: working them out again would fail
    def no_compute(*args):
        raise AssertionError("worked out again instead of read")
    monkeypatch.setattr(A, "_compute_well_transfers", no_compute)
    monkeypatch.setattr(A, "_compute_transfer_pipelines", no_compute)
    A._cache.clear()
    stored = A.well_transfers()
    assert stored["wells"] == computed["wells"] and stored["counts"] == computed["counts"]
    assert A.asset_transfers("pipelines") == computed_pipes
    assert A.asset_transfers("facilities")["total"] == 1

    # a newer facility_transfers build than the stored tables: they're stale, so the app works the rows out again
    with engine.begin() as conn:
        conn.execute(db.loads.update().where(db.loads.c.source == "facility_transfers")
                     .values(loaded_at="2099-01-01T00:00:00"))
    A._cache.clear()
    try:
        A.well_transfers()
        raise RuntimeError("expected the stale tables to be ignored")
    except AssertionError:
        pass

    monkeypatch.setattr(C.S, "get_engine", lambda: engine)
    pipes = C.transfer_pipelines()
    assert list(pipes.columns) == A.PIPE_TRANSFER_FIELDS and len(pipes) == 2
    wells = C.well_transfers()
    assert list(wells.columns) == A.WELL_TRANSFER_FIELDS and len(wells) == 2
