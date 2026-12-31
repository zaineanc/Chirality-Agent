"""The Facilities page (backend/app/pages/facilities_page.py, routes/facilities.py): every producing facility ranked
by its latest month, and one facility's production by product. Built on the industry fixture (test_industry.py): four
AB facilities in 2026-07 and 2026-08, August twice July."""
import pytest

from test_industry import industry_data, seed_facilities  # noqa: F401 (the fixture, used by name)

BBL, GAS_BOE = 6.2898, 35.3147 / 6


@pytest.fixture
def client(industry_data, monkeypatch):  # noqa: F811 (the fixture imported above)
    from fastapi.testclient import TestClient
    from backend.core import targets
    from backend.app import server
    from backend.app.pages import facilities_page
    monkeypatch.setattr(targets, "load_target_operators", lambda: [{"name": "Northwind", "ba_code": ""}])
    monkeypatch.setattr(facilities_page, "_place", lambda facility_id: (53.5, -114.9))  # the map cache isn't built here
    facilities_page._cache.clear()
    facilities_page._links_cache.clear()
    yield TestClient(server.app)
    facilities_page._cache.clear()
    facilities_page._links_cache.clear()


def test_facilities_ranked_by_their_latest_month(client):
    data = client.get("/industry/facilities", params={"rate": "month"}).json()
    ids = [r["id"] for r in data["rows"]]
    assert ids == ["ABGP0000003", "ABBT0000001", "ABBT0000009", "ABBT0000002"], "largest latest month first"
    assert data["matched"] == 4 and data["latest"] == {"AB": "2026-08"} and data["provinces"] == ["AB"]
    assert data["types"] == ["Crude", "Gas"], "only the types present, in the page's order"
    top = {r["id"]: r for r in data["rows"]}
    gas = top["ABGP0000003"]
    assert abs(gas["latest"] - 600 * GAS_BOE) < 0.2 and abs(gas["mom"] - 100.0) < 0.01 and gas["yoy"] is None
    assert gas["label"] == "Kaybob Plant" and gas["type"] == "Gas" and gas["wells"] == 1
    assert len(gas["trend"]) == 24 and abs(gas["trend"][-2] - 300 * GAS_BOE) < 0.2 and gas["trend"][0] is None
    battery = top["ABBT0000001"]
    assert battery["area"] == "Pembina" and battery["province"] == "AB" and battery["wells"] == 2
    assert battery["operator"] == gas["operator"] and battery["target"] == "Northwind", "one group, on the target list"
    assert top["ABBT0000009"]["target"] is None, "not on the target list: plain text"
    total = sum(r["latest"] for r in data["rows"])
    assert abs(sum(r["share"] for r in data["rows"]) - 100) < 0.01 and abs(gas["share"] - gas["latest"] / total * 100) < 0.01
    figures = data["figures"]
    assert figures["producing"] == 4 and figures["top"]["id"] == "ABGP0000003" and abs(figures["top10_share"] - 100) < 0.01
    assert abs(figures["total"] - total) < 0.5


def test_daily_rate_is_the_months_boe_over_its_days(client):
    monthly = client.get("/industry/facilities", params={"rate": "month"}).json()["rows"]
    daily = client.get("/industry/facilities", params={"rate": "day"}).json()["rows"]
    assert abs(daily[1]["latest"] - monthly[1]["latest"] / 31) < 0.06, "August: 31 days"
    assert abs(daily[1]["trend"][-2] - monthly[1]["trend"][-2] / 31) < 0.06, "July: 31 days"


def test_filters_search_and_limit(client):
    get = lambda **p: client.get("/industry/facilities", params=p).json()  # noqa: E731
    assert [r["id"] for r in get(type="Gas")["rows"]] == ["ABGP0000003"]
    assert [r["id"] for r in get(q="kaybob")["rows"]] == ["ABGP0000003"], "by name"
    assert [r["id"] for r in get(q="abbt0000009")["rows"]] == ["ABBT0000009"], "by facility ID"
    assert {r["id"] for r in get(q="pembina")["rows"]} == {"ABBT0000001"}, "by area"
    by_operator = get(q=get()["rows"][0]["operator"][:6])
    assert {r["id"] for r in by_operator["rows"]} >= {"ABGP0000003", "ABBT0000001"}, "by operator"
    limited = get(limit=2)
    assert len(limited["rows"]) == 2 and limited["matched"] == 4
    searched = get(q="kaybob")
    assert searched["figures"]["producing"] == 4, "the figures follow province and type, not the search"
    empty = get(province="SK")
    assert empty["rows"] == [] and empty["matched"] == 0


def test_one_facility(client):
    data = client.get("/industry/facility", params={"id": "ABBT0000001", "rate": "day"}).json()
    fac = data["facility"]
    assert fac["label"] == "Pembina Battery 1" and fac["area"] == "Pembina" and fac["wells"] == 2
    assert fac["subtype"] == "Crude oil multiwell proration battery" and fac["target"] == "Northwind"
    assert (fac["lat"], fac["lon"]) == (53.5, -114.9)
    assert data["months"] == ["2026-07", "2026-08"]
    series = {s["key"]: s["values"] for s in data["series"]}
    assert set(series) == {"oil"}, "only the products it produced"
    assert abs(series["oil"][-1] - 200 * BBL / 31) < 0.06
    figures = data["figures"]
    assert abs(figures["latest"] - 200 * BBL / 31) < 0.06 and abs(figures["mom"] - 100.0) < 0.01
    assert figures["rank"] == 2 and figures["of"] == 4, "its place in its province"
    assert abs(figures["water"] - 100 / 31) < 0.06, "produced water in m3/d"
    assert client.get("/industry/facility", params={"id": "NOPE"}).status_code == 404


def test_the_sites_operator_narrows_the_list_by_company_group(client):
    get = lambda **p: client.get("/industry/facilities", params=p).json()  # noqa: E731
    every = get(rate="month")
    assert every["names"] == ["BLUEFIELD ENERGY INC.", "NORTHWIND RESOURCES LTD."], "the operating groups, A-Z"
    north = get(rate="month", operator="NORTHWIND RESOURCES LTD.")
    assert [r["id"] for r in north["rows"]] == ["ABGP0000003", "ABBT0000001", "ABBT0000002"], "T001 and T004: one group"
    assert north["names"] == every["names"] and north["matched"] == 3
    shares = {r["id"]: r["share"] for r in every["rows"]}
    assert all(r["share"] == shares[r["id"]] for r in north["rows"]), "shares stay of the whole province"
    assert north["figures"]["producing"] == 3
    assert [r["id"] for r in get(operator="BLUEFIELD ENERGY INC.")["rows"]] == ["ABBT0000009"]
    assert get(operator="NO SUCH GROUP")["rows"] == []


def test_each_target_carries_its_company_group(client):
    targets = client.get("/status").json()["target_operators"]
    assert targets == [{"name": "Northwind", "provinces": ["AB"], "group": "NORTHWIND RESOURCES LTD."}]

