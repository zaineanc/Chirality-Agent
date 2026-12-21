"""The Compare page (backend/app/pages/compare.py, GET /compare): 2-4 company groups side by side on public data, from
the gold company_summary, every operator's monthly production (pages/industry.py) and the mineral rights held."""
from pathlib import Path

import pytest
from sqlalchemy import insert, update

from test_industry import industry_data  # noqa: F401  (the fixture)


@pytest.fixture
def client(industry_data, monkeypatch):  # noqa: F811
    """The routes on the seeded facilities (two groups: T001 + its subsidiary T004, and T002), the company summary
    rebuilt on them, and two Alberta rights: one held by T001 alone, one split with T002."""
    from fastapi.testclient import TestClient
    from backend import db
    from backend.app import server
    from backend.app.pages import compare, map_data
    from backend.pipeline.step4_summaries import operator_summary as S
    S.build_operator_summary()
    engine = S.get_engine()
    monkeypatch.setattr(map_data, "get_engine", lambda: engine)
    with engine.begin() as conn:
        conn.execute(insert(db.mineral_rights), [
            {"province": "AB", "right_id": "PNG-1-1", "holder": "NORTHWIND RESOURCES LTD.", "hectares": 256.0,
             "expiry": "2099-01-01"},
            {"province": "AB", "right_id": "PNG-2-1", "holder": "NORTHWIND RESOURCES LTD. (50%); BLUEFIELD ENERGY INC. (50%)",
             "hectares": 64.0, "expiry": "2000-01-01"}])
        conn.execute(insert(db.company_links), [
            {"source": "ab_rights", "published_name": "NORTHWIND RESOURCES LTD.", "ba_code": "T001", "method": "name"},
            {"source": "ab_rights", "published_name": "BLUEFIELD ENERGY INC.", "ba_code": "T002", "method": "name"}])
    compare._cache.clear()
    yield TestClient(server.app)
    compare._cache.clear()


def _names(industry):
    prod = industry.production()
    north = prod[prod.operator_ba == "T001"].operator.iloc[0]
    blue = prod[prod.operator_ba == "T002"].operator.iloc[0]
    return north, blue


def _set(column, values):
    """Sets a company_summary column per group's own BA code ({code: value})."""
    from backend import db
    from backend.pipeline.step4_summaries import operator_summary as S
    with S.get_engine().begin() as conn:
        for code, value in values.items():
            conn.execute(update(db.company_summary).where(db.company_summary.c.main_ba_code == code)
                         .values({column: value}))


def _ops(*names):
    return [("op", n) for n in names]


def test_compare_two_groups_side_by_side(client, industry_data):  # noqa: F811
    north, blue = _names(industry_data)
    _set("incidents_5y", {"T001": 3, "T002": 1})
    _set("ghgrp_ch4_co2e_t", {"T001": 900.0, "T002": 400.0})
    d = client.get("/compare", params=_ops(north, blue)).json()
    assert [o["name"] for o in d["operators"]] == [north, blue]

    prod = industry_data.production()
    aug = prod[prod.month == "2026-08"]
    north_boe_d = aug[aug.operator == north].boe.sum() / 31
    assert d["figures"][0]["boe_d"] == pytest.approx(north_boe_d, abs=0.1), "latest month's boe / its days"
    assert d["production"]["months"] == ["2026-07", "2026-08"]
    assert d["production"]["series"][0]["values"][1] == pytest.approx(north_boe_d, abs=0.1)
    assert abs(sum(d["mix"][0]["shares"].values()) - 100) < 0.01
    assert d["mix"][1]["shares"] == {"oil": 100.0, "condensate": 0.0, "gas": 0.0}, "Bluefield's seeded facility is oil only"

    incidents = next(r for r in d["table"] if r["key"] == "incidents_5y")
    assert incidents["values"] == [3, 1] and incidents["best"] == 1, "fewer incidents is better"
    assert next(r for r in d["table"] if r["key"] == "last_deal_month")["best"] is None, "no better or worse"
    methane = next(r for r in d["table"] if r["key"] == "ghgrp_ch4_co2e_t")
    assert methane["values"] == [900.0, 400.0] and methane["best"] == 1, "the emissions breakdown, lower is better"

    rights = {r["name"]: r for r in d["rights"]}
    assert rights[north]["tracts"] == 2 and rights[north]["hectares"] == 320.0 and rights[north]["expiring"] == 0
    assert rights[blue]["tracts"] == 1, "a split tract counts for each linked holder"


def test_compare_needs_two_to_four(client, industry_data):  # noqa: F811
    north, blue = _names(industry_data)
    assert client.get("/compare", params=_ops(north)).status_code == 400
    assert client.get("/compare", params=_ops(north, blue, north + "x", blue + "x", "E")).status_code == 400


def test_compare_unknown_name_is_404(client, industry_data):  # noqa: F811
    north, _ = _names(industry_data)
    r = client.get("/compare", params=_ops(north, "NOPE ENERGY"))
    assert r.status_code == 404 and "NOPE ENERGY" in r.json()["detail"]


def test_compare_operator_missing_from_one_source(client, industry_data):  # noqa: F811
    """A name with any characters round-trips; a group with a summary but no production (and one with production but
    no summary row) still compares, its missing parts empty."""
    from backend import db
    from backend.pipeline.step4_summaries import operator_summary as S
    north, blue = _names(industry_data)
    odd = "A & B | C? #1 Énergie"
    with S.get_engine().begin() as conn:
        conn.execute(insert(db.company_summary).values(group_id=999, group_name=odd, main_ba_code="Z999",
                                                         incidents_5y=7, built_at="2026-09-30T00:00:00"))
        conn.execute(db.company_summary.delete().where(db.company_summary.c.main_ba_code == "T002"))
    d = client.get("/compare", params=_ops(odd, blue)).json()
    assert [o["name"] for o in d["operators"]] == [odd, blue]
    assert d["figures"][0]["boe_d"] is None and d["production"]["series"][0]["values"] == [None, None]
    assert next(r for r in d["table"] if r["key"] == "incidents_5y")["values"] == [7, None]


def test_starters(client, industry_data):  # noqa: F811
    from backend.app.pages import compare
    north, blue = _names(industry_data)
    _set("deals_bought_36m", {"T001": 4, "T002": 0})
    _set("deals_sold_36m", {"T001": 0, "T002": 2})
    starters = {s["key"]: s for s in compare.starters()}
    assert starters["top"]["ops"] == [north, blue] and starters["top"]["label"] == "Top 2"
    assert starters["buyer"]["ops"] == [north, blue]
    assert "riser" not in starters, "no month a year earlier: no YoY pair (no data, no option)"
    assert "you" not in starters
    you = {s["key"]: s for s in compare.starters(own_group=blue)}["you"]
    assert you["ops"] == [blue, north] and you["label"] == "You vs peer"


def test_compare_page_has_no_target_imports():
    src = (Path(__file__).parent.parent / "backend" / "app" / "pages" / "compare.py").read_text(encoding="utf-8")
    assert "targets" not in src and "business_context" not in src
