"""The Areas page (backend/app/pages/areas_page.py, routes/areas.py): every operator's production by area, ranked,
and one area's operators and facilities. Built on the industry fixture (tests/test_industry.py)."""
import pytest

from test_industry import industry_data  # noqa: F401  (the fixture)

TOWNSHIP = "Twp 50 Rge 1 W5"


@pytest.fixture
def areas(industry_data, monkeypatch):  # noqa: F811
    from backend.app.pages import areas_page
    from backend.core import targets
    areas_page._cache.clear()
    areas_page._linked.clear()
    monkeypatch.setattr(targets, "load_target_operators", lambda: [{"name": "Northwind", "ba_code": ""}])
    yield areas_page
    areas_page._cache.clear()
    areas_page._linked.clear()


def _boe(oil=0.0, gas=0.0):
    from backend.pipeline.step5_monthly import monthly as M
    return oil * M.BBL_PER_M3 + gas * M.BOE_PER_10E3M3_GAS


def _names(industry):
    prod = industry.production().drop_duplicates("operator_ba").set_index("operator_ba")
    return prod.operator.to_dict()


def _rows(data):
    return {(r[data["fields"].index("name")], r[data["fields"].index("province")]): dict(zip(data["fields"], r))
            for r in data["rows"]}


def test_every_area_ranked_by_its_provinces_latest_month(areas, industry_data):  # noqa: F811
    data = areas.area_list()
    assert data["provinces"]["AB"]["latest"] == "2026-08"
    months = data["provinces"]["AB"]["months"]
    assert len(months) == areas.SPARK_MONTHS and months[-1] == "2026-08" and months[-2] == "2026-07"
    rows = _rows(data)
    assert set(rows) == {("Pembina", "AB"), ("Kaybob South", "AB"), (TOWNSHIP, "AB")}
    pembina = rows[("Pembina", "AB")]
    assert abs(pembina["values"][-1] - _boe(oil=200)) <= 1 and abs(pembina["values"][-2] - _boe(oil=100)) <= 1
    assert pembina["values"][0] == 0, "months before the data: none"
    assert pembina["facilities"] == 1
    township = rows[(TOWNSHIP, "AB")]
    assert township["facilities"] == 2 and len(township["operators"]) == 2
    names = _names(industry_data)
    top = data["operators"][township["operators"][0]]
    assert top == names["T002"], "the largest operator first (80 m3 of oil against 20)"
    assert abs(township["operator_boe"][0] - _boe(oil=80)) <= 1 and abs(township["operator_boe"][1] - _boe(oil=20)) <= 1
    kaybob = rows[("Kaybob South", "AB")]
    assert data["operators"][kaybob["operators"][0]] == names["T001"], "T004's volumes under its company group"


def test_the_list_route_names_targets_and_filters_provinces(areas, industry_data):  # noqa: F811
    from fastapi.testclient import TestClient
    from backend.app import server
    client = TestClient(server.app)
    data = client.get("/industry/areas").json()
    names = _names(industry_data)
    targets = dict(zip(data["operators"], data["targets"]))
    assert targets[names["T001"]] == "Northwind" and targets[names["T002"]] is None, "only target-list operators link"
    assert len(data["rows"]) == 3
    assert client.get("/industry/areas", params={"province": "SK"}).json()["rows"] == []
    assert len(client.get("/industry/areas", params={"province": "AB"}).json()["rows"]) == 3


def test_one_areas_operators_and_facilities(areas, industry_data):  # noqa: F811
    from fastapi.testclient import TestClient
    from backend.app import server
    client = TestClient(server.app)
    names = _names(industry_data)
    data = client.get("/industry/area", params={"name": TOWNSHIP, "province": "AB"}).json()
    assert data["name"] == TOWNSHIP and data["latest"] == "2026-08" and data["months"][-2:] == ["2026-07", "2026-08"]
    assert data["map"] is False, "a township isn't a field the map can pick"
    ops = data["operators"]
    assert [o["name"] for o in ops] == [names["T002"], names["T001"]] and ops[1]["target"] == "Northwind"
    assert abs(ops[0]["values"][-1] - _boe(oil=80)) <= 1 and ops[0]["facilities"] == 1
    facs = data["facilities"]
    assert [f["id"] for f in facs] == ["ABBT0000009", "ABBT0000002"], "largest first"
    assert facs[0]["operator"] == names["T002"] and abs(facs[0]["latest"] - _boe(oil=80)) <= 1
    assert abs(facs[0]["prev"] - _boe(oil=40)) <= 1 and facs[0]["year"] is None
    pembina = client.get("/industry/area", params={"name": "pembina", "province": "AB"}).json()
    assert pembina["name"] == "Pembina" and pembina["map"] is True, "any case; a field opens on the map"
    assert pembina["facilities"][0]["wells"] == 2
    assert client.get("/industry/area", params={"name": "Nowhere", "province": "AB"}).status_code == 404


def test_each_operator_name_carries_its_company_groups(areas, industry_data):  # noqa: F811
    data = areas.area_list()
    names = _names(industry_data)
    groups = dict(zip(data["operators"], data["groups"]))
    assert groups[names["T001"]] == ["NORTHWIND RESOURCES LTD."] and groups[names["T002"]] == ["BLUEFIELD ENERGY INC."]
    assert len(data["groups"]) == len(data["operators"]), "one entry per operator name, in the same order"

