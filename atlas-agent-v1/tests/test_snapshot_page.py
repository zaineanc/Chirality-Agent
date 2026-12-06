"""The Snapshot page (backend/app/pages/snapshot_page.py, GET /industry/snapshot): the whole industry at a glance, from
every operator's production by facility (pages/industry.py)."""
import calendar

import pandas as pd
import pytest

from test_industry import industry_data  # noqa: F401  (the fixture)


def _days(month):
    return calendar.monthrange(int(month[:4]), int(month[5:7]))[1]


@pytest.fixture
def client(industry_data, monkeypatch):  # noqa: F811
    """The route on the seeded facilities, with no transfers (the Transfers data reads its own database)."""
    from fastapi.testclient import TestClient
    from backend.app import server
    from backend.app.pages import snapshot_page
    from backend.core import targets
    monkeypatch.setattr(targets, "load_target_operators", lambda: [{"name": "Northwind", "ba_code": ""}])
    monkeypatch.setattr(snapshot_page, "_transfer_moves", lambda: pd.DataFrame())
    snapshot_page._cache.clear()
    yield TestClient(server.app)
    snapshot_page._cache.clear()


def test_snapshot_figures_and_top_operators(client, industry_data):  # noqa: F811
    prod = industry_data.production()
    aug = prod[prod.month == "2026-08"]
    data = client.get("/industry/snapshot", params={"rate": "month"}).json()
    assert data["provinces"] == ["AB"] and data["unit"] == "boe/mo"
    figures = {f["province"]: f for f in data["figures"]}
    assert set(figures) == {"All", "AB"}
    assert figures["AB"]["month"] == "2026-08" and abs(figures["AB"]["value"] - aug.boe.sum()) < 1
    assert abs(figures["AB"]["mom"] - 100.0) < 0.01, "every facility doubled"
    assert figures["AB"]["yoy"] is None, "no month a year earlier in the data"
    assert figures["AB"]["operators"] == 2, "T001 and its subsidiary T004 are one group"
    assert data["months"] == ["2026-07", "2026-08"]
    assert [s["province"] for s in data["series"]] == ["AB"]

    top = data["top"]
    assert len(top) == 2 and abs(sum(t["share"] for t in top) - 100.0) < 0.01
    group = aug[aug.operator_ba == "T001"].operator.iloc[0]
    assert top[0]["operator"] == group and top[0]["target"] == "Northwind", "a target links to the Operators page"
    assert top[1]["target"] is None, "not on the target list: plain text"
    assert len(top[0]["values"]) == 2 and top[0]["values"][1] == pytest.approx(2 * top[0]["values"][0], rel=1e-3)
    assert data["gains"] == [] and data["declines"] == [], "no year-ago month: no movers"
    assert data["transfers"] == [] and data["land_sales"] == []


def test_snapshot_daily_rate_and_unknown_province(client, industry_data):  # noqa: F811
    prod = industry_data.production()
    total = prod[prod.month == "2026-08"].boe.sum()
    data = client.get("/industry/snapshot").json()
    assert data["rate"] == "day" and data["unit"] == "avg boe/d", "daily is the default"
    ab = {f["province"]: f for f in data["figures"]}["AB"]
    assert abs(ab["value"] - total / 31) < 0.1
    assert client.get("/industry/snapshot", params={"province": "SK"}).status_code == 404, "no data, no option"
    assert client.get("/industry/snapshot", params={"rate": "week"}).status_code == 400


def test_snapshot_land_sales_are_the_next_offered(client, industry_data):  # noqa: F811
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.step5_monthly import monthly as M
    with M.get_engine().begin() as conn:
        conn.execute(insert(db.land_sale_parcels), [
            {"province": "AB", "parcel_id": "a", "sale_date": "2099-01-14", "status": "Offered", "hectares": 256.0},
            {"province": "AB", "parcel_id": "b", "sale_date": "2099-01-14", "status": "Offered", "hectares": 64.0},
            {"province": "AB", "parcel_id": "c", "sale_date": "2099-02-11", "status": "Offered", "hectares": 16.0},
            {"province": "AB", "parcel_id": "d", "sale_date": "2001-01-10", "status": "Offered", "hectares": 16.0},
            {"province": "AB", "parcel_id": "e", "sale_date": "2099-01-14", "status": "Sold", "hectares": 16.0}])
    sales = client.get("/industry/snapshot").json()["land_sales"]
    assert sales == [{"province": "AB", "date": "2099-01-14", "parcels": 2, "hectares": 320.0},
                     {"province": "AB", "date": "2099-02-11", "parcels": 1, "hectares": 16.0}]


def _frame(rows):
    """Production rows (province, month, operator, operator_ba, boe) in industry.production()'s shape."""
    out = pd.DataFrame(rows, columns=["province", "month", "operator", "operator_ba", "boe"])
    out["facility_id"] = out.province + out.operator_ba
    return out


@pytest.fixture
def synthetic(monkeypatch):
    """Two provinces with different latest months and 13+ months of data, three operators, and a few transfers."""
    from backend.app.pages import industry, snapshot_page
    rows = []
    months = [f"2025-{m:02d}" for m in range(1, 13)] + ["2026-01", "2026-02"]
    for month in months:
        rows.append(("AB", month, "GROWER", "G1", 1000.0 + (month >= "2026-01") * 500))
        rows.append(("AB", month, "SHRINKER", "S1", 800.0 - (month >= "2026-01") * 300))
        if month <= "2026-01":
            rows.append(("BC", month, "GROWER", "BC00001", 100.0))
    rows.append(("AB", "2026-02", "NEWCO", "N1", 50.0))
    monkeypatch.setattr(industry, "production", lambda: _frame(rows))
    monkeypatch.setattr(industry, "targets_by_code", lambda: {"BC00001": "Grower Target"})
    moves = pd.DataFrame([
        # month, province, kind, from_ba, from_name, from_group, to_ba, to_name, to_group, facilities
        ("2026-02", "AB", "asset transfer", "S1", "SHRINKER LTD", "SHRINKER", "G1", "GROWER LTD", "GROWER", 2),
        ("2026-01", "AB", "asset transfer", "S1", "SHRINKER LTD", "SHRINKER", "N1", "NEWCO LTD", None, 40),
        ("2026-02", "AB", "internal", "G1", "GROWER LTD", "GROWER", "G1", "GROWER LTD", "GROWER", 90),
        ("2026-02", "BC", "asset transfer", "X1", None, None, "BC00001", "Grower BC", "GROWER", 1)],
        columns=["month", "province", "kind", "from_ba", "from_name", "from_group", "to_ba", "to_name", "to_group",
                 "facilities"])
    monkeypatch.setattr(snapshot_page, "_transfer_moves", lambda: moves)
    monkeypatch.setattr(snapshot_page, "_land_sales", lambda: [])
    snapshot_page._cache.clear()
    yield snapshot_page
    snapshot_page._cache.clear()


def test_each_province_uses_its_own_latest_month(synthetic):
    data = synthetic.snapshot("All", "month")
    figures = {f["province"]: f for f in data["figures"]}
    assert figures["AB"]["month"] == "2026-02" and figures["BC"]["month"] == "2026-01"
    assert figures["All"]["value"] == pytest.approx(1500 + 500 + 50 + 100), "each province at its own latest month"
    assert figures["AB"]["yoy"] == pytest.approx((2050 / 1800 - 1) * 100, abs=0.01)
    assert data["months"][-1] == "2026-02" and len(data["months"]) == 14
    bc = next(s for s in data["series"] if s["province"] == "BC")
    assert bc["values"][-1] is None, "after BC's latest month: nothing, not zero"
    daily = synthetic.snapshot("All", "day")
    all_daily = {f["province"]: f for f in daily["figures"]}["All"]
    assert all_daily["value"] == pytest.approx(2050 / _days("2026-02") + 100 / _days("2026-01"), abs=0.1)


def test_movers_and_targets(synthetic):
    data = synthetic.snapshot("All", "month")
    grower = data["top"][0]
    assert grower["operator"] == "GROWER" and grower["target"] == "Grower Target", "any code of the group on the list"
    assert grower["latest"] == pytest.approx(1600)
    assert [g["operator"] for g in data["gains"]] == ["GROWER", "NEWCO"]
    assert data["gains"][0]["delta"] == pytest.approx(500) and data["gains"][1]["yoy"] is None, "new: none a year ago"
    assert [d["operator"] for d in data["declines"]] == ["SHRINKER"]
    assert data["declines"][0]["delta"] == pytest.approx(-300)
    bc = synthetic.snapshot("BC", "month")
    assert [f["province"] for f in bc["figures"]] == ["BC"] and [t["operator"] for t in bc["top"]] == ["GROWER"]


def test_latest_transfers_deals_first(synthetic):
    data = synthetic.snapshot("All", "month")
    moves = data["transfers"]
    assert [m["facilities"] for m in moves] == [40, 2, 1], "the deal first, then the newest; internal moves left out"
    assert moves[0]["deal"] and not moves[1]["deal"]
    assert moves[0]["buyer"] == "NEWCO LTD" and moves[0]["seller"] == "SHRINKER", "the group, else the name"
    assert moves[2]["seller"] == "X1", "else the code"
    assert moves[2]["buyer_target"] == "Grower Target" and moves[0]["buyer_target"] is None
    assert [m["province"] for m in synthetic.snapshot("BC", "month")["transfers"]] == ["BC"]
