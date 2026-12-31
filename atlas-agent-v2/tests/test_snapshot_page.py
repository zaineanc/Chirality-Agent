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
    # new wells, drilling, incidents and rights read the map cache and other tables: tested on their own below
    monkeypatch.setattr(snapshot_page, "_extras", lambda scope, window, end: {"new_wells": [], "drilling": [], "incidents": [], "rights": []})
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
    assert data["rising"] == [] and data["declining"] == [], "no year-ago months: no movers"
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
    monkeypatch.setattr(industry, "flaring_only", lambda: pd.DataFrame())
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
    monkeypatch.setattr(snapshot_page, "_extras", lambda scope, window, end: {"new_wells": [], "drilling": [], "incidents": [], "rights": []})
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
    assert data["rising"] == [] and data["declining"] == [], "14 months: no full window a year earlier"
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


# ---- activity (pages/snapshot_activity.py): the chosen window against the same months a year earlier, and the lists
# the filters narrow ----

def _months(first, last):
    from backend.app.pages.snapshot_page import shift
    out, m = [], first
    while m <= last:
        out.append(m)
        m = shift(m, 1)
    return out


@pytest.fixture
def long_run(monkeypatch):
    """26 Alberta months (2024-01 to 2026-02): GROWER steps up and SHRINKER down from 2026-01, NEWCO starts in 2026-02,
    OLDCO stops after 2025-11, LATECO after 2026-01."""
    from backend.app.pages import industry, snapshot_page
    rows = []
    for month in _months("2024-01", "2026-02"):
        rows.append(("AB", month, "GROWER", "G1", 1000.0 + (month >= "2026-01") * 500))
        rows.append(("AB", month, "SHRINKER", "S1", 800.0 - (month >= "2026-01") * 300))
        if month <= "2025-11":
            rows.append(("AB", month, "OLDCO", "O1", 70.0))
        if month <= "2026-01":
            rows.append(("AB", month, "LATECO", "L1", 60.0))
    rows.append(("AB", "2026-02", "NEWCO", "N1", 50.0))
    monkeypatch.setattr(industry, "production", lambda: _frame(rows))
    monkeypatch.setattr(industry, "flaring_only", lambda: pd.DataFrame())
    monkeypatch.setattr(industry, "targets_by_code", lambda: {})
    monkeypatch.setattr(snapshot_page, "_transfer_moves", lambda: pd.DataFrame())
    monkeypatch.setattr(snapshot_page, "_land_sales", lambda: [])
    monkeypatch.setattr(snapshot_page, "_extras", lambda scope, window, end: {"new_wells": [], "drilling": [], "incidents": [], "rights": []})
    snapshot_page._cache.clear()
    yield snapshot_page
    snapshot_page._cache.clear()


def test_movers_window_against_the_same_months_a_year_earlier(long_run):
    data = long_run.snapshot("All", "month", window=3)
    rising = {r["operator"]: r for r in data["rising"]}
    assert list(rising) == ["GROWER", "NEWCO"]
    assert rising["GROWER"]["delta"] == pytest.approx((1000 + 1500 + 1500) / 3 - 1000, abs=0.1)
    assert rising["NEWCO"]["change"] is None, "nothing a year earlier"
    assert [d["operator"] for d in data["declining"]][0] == "SHRINKER"
    assert data["declining"][0]["delta"] == pytest.approx((800 + 500 + 500) / 3 - 800, abs=0.1)
    year = long_run.snapshot("All", "month", window=12)
    assert year["rising"][0]["operator"] == "GROWER", "a 12-month window has its year-earlier months in 26 months"


def test_activity_window_longer_than_data(synthetic):
    data = synthetic.snapshot("All", "month", window=12)
    assert data["rising"] == [] and data["declining"] == [] and data["flaring"] == []


def test_entrants_and_exits(long_run):
    data = long_run.snapshot("All", "month", window=3)
    assert [e["operator"] for e in data["entrants"]] == ["NEWCO"]
    assert [e["operator"] for e in data["exits"]] == ["OLDCO"], "quiet 3 months, last report in the window before"
    assert data["exits"][0]["month"] == "2025-11"


def test_buyers_and_sellers_in_the_window(synthetic):
    data = synthetic.snapshot("All", "month", window=3)
    assert [(b["operator"], b["facilities"]) for b in data["buyers"]][:2] == [("NEWCO LTD", 40), ("GROWER", 3)], \
        "internal moves left out; the group, else the name; both of GROWER's purchases"
    assert data["sellers"][0] == {**data["sellers"][0], "operator": "SHRINKER", "facilities": 42}


def test_filters_narrow_lists_not_totals(synthetic, monkeypatch):
    from backend.app.pages import snapshot_page
    whole = synthetic.snapshot("All", "month")
    grown = synthetic.snapshot("All", "month", operator="GROWER")
    assert [t["operator"] for t in grown["top"]] == ["GROWER"]
    assert "GROWER" in whole["names"] and whole["names"] == sorted(whole["names"]), "the picker's names, A-Z"
    assert grown["names"] == whole["names"], "picking one keeps every name to pick from"
    assert synthetic.snapshot("All", "month", operator="GROW")["top"] == [], "the exact name, not a part"
    assert grown["figures"] == whole["figures"] and grown["series"] == whole["series"], "totals stay industry-wide"
    assert [b["operator"] for b in grown["buyers"]] == ["GROWER"]
    large = synthetic.snapshot("All", "month", size="large")
    assert large["top"] == [] and large["names"] == [], "every seeded operator is small: none to pick either"
    assert len(synthetic.snapshot("All", "month", size="small")["top"]) == len(whole["top"])
    monkeypatch.setattr(snapshot_page, "_public_names", lambda: {"SHRINKER"})
    assert [t["operator"] for t in synthetic.snapshot("All", "month", kind="public")["top"]] == ["SHRINKER"]
    assert "SHRINKER" not in [t["operator"] for t in synthetic.snapshot("All", "month", kind="private")["top"]]


def test_filter_values_are_checked(client):
    for params in ({"window": 5}, {"size": "huge"}, {"kind": "listed"}):
        assert client.get("/industry/snapshot", params=params).status_code == 400, params


def test_new_wells_first_producing_in_the_window():
    """From the map cache's shape: wells with a first producing month inside the window and 3+ producing months, by
    avg boe/d over their producing months; older wells and too-new ones left out."""
    import numpy as np
    from backend.app.pages import snapshot_activity as A
    months = _months("2025-01", "2025-12")
    matrix = np.zeros((4, 12))
    matrix[0, 9:] = [3100.0, 2800.0, 3100.0]          # starts Oct: in a 3-month window, 3 months
    matrix[1, 0:] = 500.0                              # producing all year: not new
    matrix[2, 11] = 9000.0                             # starts Dec: only 1 month
    matrix[3, 9:] = [310.0, 280.0, 310.0]              # new but smaller
    wells = pd.DataFrame({"province": ["AB", "AB", "AB", "SK"], "prow": [0, 1, 2, 3], "operator": ["G1", "G1", "S1", "X9"],
                          "id": ["AB-1", "AB-2", "AB-3", "SK-4"], "label": ["W1", "W2", "W3", "W4"]})
    d = {"wells": wells, "months": months, "days": [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31], "latest": "2025-12",
         "matrix": matrix}
    rows = A.new_wells(d, ["AB", "SK"], 3, {"G1": "GROWER"}, {"X9": "X NINE LTD"})
    assert [r["id"] for r in rows] == ["AB-1", "SK-4"]
    assert rows[0]["operator"] == "GROWER" and rows[1]["operator"] == "X NINE LTD", "the group, else the map's name"
    assert rows[0]["boe_d"] == pytest.approx(9000 / 92, abs=0.1) and rows[0]["first"] == "2025-10"
    assert A.new_wells(d, ["AB"], 3, {}, {})[0]["id"] == "AB-1"


def test_transfers_narrowed_before_the_cut(synthetic, monkeypatch):
    from backend.app.pages import snapshot_page
    monkeypatch.setattr(snapshot_page, "TRANSFERS_SHOWN", 1)
    assert [m["facilities"] for m in synthetic.snapshot("All", "month")["transfers"]] == [40]
    found = synthetic.snapshot("All", "month", operator="X1")["transfers"]
    assert [m["seller"] for m in found] == ["X1"], "an operator finds an older move, not only those in the first cut"


def test_drilling_counts_wells_not_events_in_the_window():
    from sqlalchemy import create_engine, insert
    from backend import db
    from backend.app.pages import snapshot_activity as A
    engine = create_engine("sqlite://")
    db.well_infrastructure.create(engine)

    def well(well_id, spud, code="A1"):
        return {"well_id": well_id, "province": "AB", "licensee_ba": code, "spud_date": spud}
    with engine.begin() as conn:
        conn.execute(insert(db.well_infrastructure), [
            well("ABWI100010100101W400", "2026-05-03"), well("ABWI100010100101W402", "2026-05-03"),  # one bore, 2 events
            well("ABWI100020100101W400", "2026-06-10"),
            well("ABWI100030100101W400", "2026-09-02"),   # after the window's last month
            well("ABWI100040100101W400", "2026-02-27")])  # before its first
        got = A.drilling(conn, ["AB"], "2026-04", "2026-08", {"A1": "ALPHA"})
    assert got == [{"operator": "ALPHA", "wells": 2}]


def test_flaring_counts_sites_that_produce_nothing(long_run, monkeypatch):
    from backend.app.pages import industry
    rows = [{"month": m, "province": "AB", "facility_id": "ABGS1", "operator_ba": "S1", "operator": "SHRINKER",
             "flared_e3m3": 10.0 + (m >= "2026-01") * 30, "vented_e3m3": 0.0} for m in _months("2024-01", "2026-02")]
    monkeypatch.setattr(industry, "flaring_only", lambda: pd.DataFrame(rows))
    long_run._cache.clear()
    flaring = long_run.snapshot("All", "month", window=3)["flaring"]
    assert [f["operator"] for f in flaring] == ["SHRINKER"] and flaring[0]["delta"] > 0


def test_rights_expiring_counts_a_tract_without_hectares_as_none(tmp_path):
    """A tract filed without hectares (blank = NaN once read) adds no hectares, never NaN (JSON can't carry it)."""
    import datetime
    import json
    from sqlalchemy import insert
    from backend import db
    from backend.app.pages.snapshot_activity import rights_expiring
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'rights.db').as_posix()}")
    soon = (datetime.date.today() + datetime.timedelta(days=30)).isoformat()
    with engine.begin() as conn:
        conn.execute(insert(db.company_links), [{"source": "ab_rights", "published_name": "A LTD.", "ba_code": "A1"}])
        conn.execute(insert(db.mineral_rights), [
            {"province": "AB", "right_id": "1", "holder": "A LTD.", "expiry": soon, "hectares": None},
            {"province": "AB", "right_id": "2", "holder": "A LTD.", "expiry": soon, "hectares": 64.0}])
        rows = rights_expiring(conn, {"AB"}, {})
    json.dumps(rows, allow_nan=False)
    assert rows == [{"operator": "A1", "tracts": 2, "hectares": 64.0}]


def test_compare_rights_count_a_tract_without_hectares_as_none(tmp_path):
    """Compare's Rights panel: a tract filed without hectares adds none, never NaN."""
    import json
    from sqlalchemy import insert
    from backend import db
    from backend.app.pages.compare import _rights_by_group
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'rights.db').as_posix()}")
    with engine.begin() as conn:
        conn.execute(insert(db.company_links), [{"source": "ab_rights", "published_name": "A LTD.", "ba_code": "A1"}])
        conn.execute(insert(db.mineral_rights), [
            {"province": "AB", "right_id": "1", "holder": "A LTD.", "expiry": "2099-01-01", "hectares": None},
            {"province": "AB", "right_id": "2", "holder": "A LTD.", "expiry": "2099-01-01", "hectares": 64.0}])
        out = _rights_by_group(conn, {"A1": "Group A"})
    json.dumps(out, allow_nan=False)
    assert out == {"Group A": {"tracts": 2, "hectares": 64.0, "expiring": 0}}
