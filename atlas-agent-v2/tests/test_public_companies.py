"""Public or private (backend/core/public_companies.py): a company is public when it is itself listed on an exchange,
read from the reviewed reference/public_companies.csv (confirmed rows only); the seed suggests rows from TMX's list."""
import pandas as pd

from backend.core import public_companies

HEADER = "ba_code,group_name,ticker,exchange,listed_name,status,note\n"


def _csv(tmp_path, rows):
    f = tmp_path / "public_companies.csv"
    f.write_text(HEADER + rows, encoding="utf-8")
    return f


def test_only_confirmed_rows_count(tmp_path):
    f = _csv(tmp_path, "A1,ALPHA ENERGY,ALP,TSX,Alpha Energy Inc.,confirmed,\n"
                       "B2,BETA OIL,BET,TSXV,Beta Oil Ltd.,suggested,\n")
    assert public_companies.load(f) == {"A1": {"ticker": "ALP", "exchange": "TSX", "listed_name": "Alpha Energy Inc."}}
    assert public_companies.kind_of("A1", path=f) == "public"
    assert public_companies.kind_of("B2", path=f) == "private", "a suggestion isn't true until the user confirms it"
    assert public_companies.kind_of("ZZ", path=f) == "private"


def test_seed_suggests_exact_name_matches_only():
    from backend.pipeline.common.silver import match_key
    from backend.pipeline.step2_companies.public_companies_seed import suggest
    issuers = pd.DataFrame({"name": ["Alpha Energy Inc.", "Gamma Resources Corp."], "ticker": ["ALP", "GAM"],
                            "exchange": ["TSX", "TSXV"]})
    index = {match_key("ALPHA ENERGY INC."): "A9"}
    groups = pd.DataFrame({"main_ba_code": ["A1"], "group_name": ["ALPHA ENERGY"], "member_ba_codes": ["A1; A9"]})
    rows = suggest(issuers, index, groups)
    assert rows[["ba_code", "group_name", "ticker", "status"]].values.tolist() == [["A1", "ALPHA ENERGY", "ALP", "suggested"]], \
        "the listed company's code belongs to the group: the group's own code is the key; Gamma has no exact match"


def test_public_route_names_confirmed_groups(temp_companies, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from sqlalchemy import select
    from backend import db
    from backend.app import server
    from backend.app.pages import map_data
    from backend.pipeline.step4_summaries import operator_summary as S
    engine = S.get_engine()
    monkeypatch.setattr(map_data, "get_engine", lambda: engine)
    with engine.connect() as conn:
        groups = dict(conn.execute(select(db.company_summary.c.main_ba_code, db.company_summary.c.group_name)).all())
    f = _csv(tmp_path, f"T001,x,NWR,TSX,Northwind Resources Ltd.,confirmed,\nT002,x,BLU,TSXV,Bluefield,rejected,\n")
    monkeypatch.setattr(public_companies, "FILE", f)
    got = TestClient(server.app).get("/companies/public").json()
    assert got == {groups["T001"]: {"ticker": "NWR", "exchange": "TSX", "listed_name": "Northwind Resources Ltd."}}

    # pages that show the company's own filed name (Well Rankings, the map card) find it too
    with engine.begin() as conn:
        conn.execute(db.business_associates.delete().where(db.business_associates.c.ba_code == "T001"))
        conn.execute(db.business_associates.insert(), [{"ba_code": "T001", "province": "AB",
                                                        "legal_name": "NORTHWIND HOLDINGS CORP."}])
    got = TestClient(server.app).get("/companies/public").json()
    assert got["NORTHWIND HOLDINGS CORP."] == got[groups["T001"]]
    assert len(got) == 2
