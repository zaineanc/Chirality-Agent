"""Run from atlas-agent-v1/:  python -m pytest tests  (one file: python -m pytest tests/test_report.py)

Non-destructive tests: no email is sent, no OpenRouter request is made, and nothing under data/ or
business_context/ is written (conftest.py fingerprints both).

Shared fixtures: every test gets the autouse ones (nothing written, no network, LLM or email,
the run lock in a temp folder); the temp databases with made-up companies are used by name."""
import os
import sys
import pytest

# Make `import backend` (and `import helpers`) work however pytest is started
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import PROJECT, _tree_fingerprint  # noqa: E402 (needs the path above)



@pytest.fixture(scope="session", autouse=True)
def nothing_written():
    folders = [os.path.join(PROJECT, "data"), os.path.join(PROJECT, "business_context")]
    before = _tree_fingerprint(*folders)
    yield
    assert _tree_fingerprint(*folders) == before, "a test modified data/ or business_context/"


@pytest.fixture(autouse=True)
def run_lock_in_tmp(monkeypatch, tmp_path):
    """The shared run lock lives in a temp folder, so tests never create data/atlas.lock."""
    from backend.core import run_lock
    monkeypatch.setattr(run_lock, "LOCK_PATH", str(tmp_path / "atlas.lock"))


@pytest.fixture(autouse=True)
def exports_in_tmp(monkeypatch, tmp_path):
    """The Exports page's files and the saved map cache go to a temp folder, so no test writes data/."""
    from backend.pipeline.step6_exports import exports
    monkeypatch.setattr(exports, "LATEST_DIR", str(tmp_path / "exports_latest"))
    from backend.app.pages import map_data
    monkeypatch.setattr(map_data, "CACHE_FILE", str(tmp_path / "map_cache.pkl"))  # never data/cache in tests
    from backend.app.pages import survey_grid
    monkeypatch.setattr(survey_grid, "GRID_FILE", str(tmp_path / "survey_grid.json.gz"))


@pytest.fixture(autouse=True)
def no_network_llm_or_email(monkeypatch):
    """Any real OpenRouter call or SMTP connection fails the test."""
    import smtplib
    from langchain_openai import ChatOpenAI
    monkeypatch.setattr(smtplib, "SMTP", lambda *a, **k: pytest.fail("tried to send email"))
    monkeypatch.setattr(ChatOpenAI, "_generate", lambda *a, **k: pytest.fail("tried to call OpenRouter"))


@pytest.fixture
def temp_volumetric(tmp_path, monkeypatch):
    """The volumetric module pointed at an empty throwaway SQLite database."""
    from backend import db
    from backend.pipeline.step1_sources import petrinex_volumes as V
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    monkeypatch.setattr(V, "get_engine", lambda: engine)
    return V, engine


@pytest.fixture
def temp_aer(tmp_path, monkeypatch):
    from backend import db
    from backend.pipeline.step1_sources import aer
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'aer.db').as_posix()}")
    monkeypatch.setattr(aer, "get_engine", lambda: engine)
    from backend.pipeline.step3_conformed import conformed
    monkeypatch.setattr(conformed, "get_engine", lambda: engine)  # the report reads AER rows from the conformed tables
    return aer


@pytest.fixture
def temp_summary(tmp_path, monkeypatch):
    """A temp database with two volumetric operators (T001, T002) and one code with no volumes (T999)."""
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.step4_summaries import operator_summary as S
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'summary.db').as_posix()}")
    monkeypatch.setattr(S, "get_engine", lambda: engine)
    monkeypatch.setattr(S, "PERIOD_MONTHS", 1)  # period = 2026-08, compared with 2026-07

    def vol(month, ba, activity, product, volume):
        return {"production_month": month, "operator_ba_id": ba, "operator_name": f"{ba} ENERGY",
                "activity_id": activity, "product_id": product, "volume": volume}

    def facility(n, code, ftype, status):
        return {"position": n, "facility_code": f"AB{ftype}000000{n}", "facility_type": ftype, "status": status,
                "operator_ba": code, "row_text": "x", "page": 1}

    def licence(number, code, status, when):
        return {"licence_number": number, "ba_code": code, "licence_status": status, "licence_status_date": when}

    with engine.begin() as conn:
        conn.execute(insert(db.volumes), [
            vol("2026-07", "T001", "PROD", "OIL", 20_000), vol("2026-08", "T001", "PROD", "OIL", 30_000),
            vol("2026-08", "T001", "PROD", "GAS", 12_000), vol("2026-08", "T001", "PROD", "WATER", 60_000),
            vol("2026-08", "T001", "FLARE", "GAS", 600), vol("2026-08", "T001", "VENT", "GAS", 300),
            vol("2026-08", "T001", "DISP", "WATER", 999_999),  # not a summarized activity
            vol("2026-07", "T002", "PROD", "GAS", 500)])      # stopped producing before the period
        conn.execute(insert(db.petrinex_ba), [
            {"position": 0, "ba_code": "T001", "row_text": "T001 TEST ENERGY LTD. ACTIVE 2020-01-01 (403) 555-0000"},
            {"position": 1, "ba_code": "T002",
             "row_text": "T002 OLD CORP. CONTINUED OUT/AMALGAMATED 2026-01-01 (403) 555-0001"},
            {"position": 2, "ba_code": "T999", "row_text": "T999 NO VOLUMES INC. ACTIVE 2020-01-01"}])
        conn.execute(insert(db.petrinex_facilities), [
            facility(1, "T001", "IF", "ACTIVE"), facility(2, "T001", "BT", "ACTIVE"),
            facility(3, "T001", "BT", "SUSPENDED"), facility(4, "T999", "BT", "ACTIVE")])
        conn.execute(insert(db.well_licences), [
            licence("1", "T001", "Issued", "2026-09-01"), licence("2", "T001", "Abandoned", "2015-01-30"),
            licence("3", "T001", "Re-entered", "2020-01-01"), licence("4", "T999", "Issued", "2026-09-01")])
        # Incidents are never loaded here; inactive wells are loaded but have no rows for these operators
        conn.execute(insert(db.loads), [{"source": s, "unit": "snapshot", "loaded_at": "2026-09-28T00:00:00", "rows": 1}
                                        for s in ("petrinex_reference", "aer_well_licences", "aer_inactive_wells")])
    return S, engine


@pytest.fixture
def temp_pipeline(tmp_path, monkeypatch):
    """A temp database and bronze folder, with two made-up Petrinex operators: T001 (NORTHWIND RESOURCES LTD.)
    and T002 (BLUEFIELD ENERGY INC.)."""
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.step4_summaries import operator_summary
    from backend.report import evidence
    from backend.report.sections import common as ev_common, petrinex as ev_petrinex, aer as ev_aer, federal as ev_federal
    from backend.report.sections import bcer as ev_bcer
    from backend.pipeline.common import bronze, silver, quality, companies
    from backend.pipeline.step2_companies import company_ids, company_candidates
    from backend.pipeline.step3_conformed import conformed
    from backend.pipeline.step4_summaries import transfers
    from backend.pipeline.step5_monthly import monthly
    from backend.pipeline.step1_sources import grants
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'pipeline.db').as_posix()}")
    for module in (bronze, silver, quality, companies, company_ids, company_candidates, conformed, grants, evidence, ev_common, ev_petrinex,
                   ev_aer, ev_federal, ev_bcer, operator_summary, transfers, monthly):
        monkeypatch.setattr(module, "get_engine", lambda: engine)
    monkeypatch.setattr(bronze, "BRONZE_DIR", str(tmp_path / "bronze"))
    with engine.begin() as conn:
        conn.execute(insert(db.volumes), [
            {"production_month": "2026-08", "operator_ba_id": "T001", "operator_name": "NORTHWIND RESOURCES LTD.",
             "activity_id": "PROD", "product_id": "GAS", "volume": 5000.0},
            {"production_month": "2026-08", "operator_ba_id": "T002", "operator_name": "BLUEFIELD ENERGY INC.",
             "activity_id": "PROD", "product_id": "OIL", "volume": 900.0}])
        conn.execute(insert(db.petrinex_ba), [
            {"position": 0, "ba_code": "T001", "row_text": "T001 NORTHWIND RESOURCES LTD. ACTIVE 2000-01-01"},
            {"position": 1, "ba_code": "T002", "row_text": "T002 BLUEFIELD ENERGY INC. ACTIVE 2000-01-01"},
            {"position": 2, "ba_code": "T003", "row_text": "T003 GREYSTONE MIDSTREAM LTD. ACTIVE 2000-01-01"}])
    return engine


@pytest.fixture
def temp_companies(temp_pipeline, tmp_path):
    """temp_pipeline plus: T004 NORTHWIND MIDSTREAM LTD. (a NORTHWIND family member sharing T001's Business Number)
    and T006 SUEDECO ENERGY LTD. (AMALGAMATED; its facilities now run by T002), and an operator summary."""
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.step4_summaries import operator_summary as S
    with temp_pipeline.begin() as conn:
        conn.execute(insert(db.volumes), [
            {"production_month": "2026-08", "operator_ba_id": "T004", "operator_name": "NORTHWIND MIDSTREAM LTD.",
             "activity_id": "PROD", "product_id": "GAS", "volume": 10.0},
            {"production_month": "2026-08", "operator_ba_id": "T006", "operator_name": "SUEDECO ENERGY LTD.",
             "activity_id": "PROD", "product_id": "OIL", "volume": 5.0}])
        conn.execute(insert(db.petrinex_ba), [
            {"position": 3, "ba_code": "T004", "row_text": "T004 NORTHWIND MIDSTREAM LTD. ACTIVE 2010-01-01"},
            {"position": 4, "ba_code": "T006", "row_text": "T006 SUEDECO ENERGY LTD. AMALGAMATED 2026-02-01"}])
        conn.execute(insert(db.petrinex_facilities), [
            {"position": n, "facility_code": f"ABBT000010{n}", "facility_type": "BT", "status": "ACTIVE",
             "operator_ba": "T002", "row_text": f"ABBT000010{n} SUEDECO BATTERY {n} 00-01-0{n}-050-01W4 ACTIVE 2026-03-01 T002",
             "page": 1} for n in range(6)])
        conn.execute(insert(db.company_links), [
            {"source": "ghgrp", "published_name": "Northwind Resources Incorporated", "business_number": "555666777",
             "ba_code": "T001", "method": "name"},
            {"source": "ghgrp", "published_name": "Northwind Midstream Ltd.", "business_number": "555666777",
             "ba_code": "T004", "method": "name"}])
        conn.execute(insert(db.loads), [{"source": "petrinex_reference", "unit": "snapshot", "rows": 5,
                                         "loaded_at": "2026-09-30T00:00:00"}])
    S.build_operator_summary()
    return tmp_path
