"""The Well Rankings page (backend/app/pages/well_rankings.py, routes/well_rankings.py) on a made-up map cache."""
import numpy as np
import pandas as pd


def _cache(monkeypatch):
    from backend.app.pages import map_data, industry
    wells = pd.DataFrame({
        "id": ["AB-1", "AB-2", "BC-3", "AB-4", "AB-5"],
        "label": ["Licence 1", "Licence 2", "WA 3", "Licence 4", "Licence 5"],
        "well_name": [None, "BIG WELL", None, None, None],
        "licence_number": ["1", "2", "3", "4", "5"],
        "operator": ["A1", "B2", "BC00001", "A1", "A1"],
        "province": pd.Categorical(["AB", "AB", "BC", "AB", "AB"]),
        "formation": ["Cardium", None, None, None, None],
        "field": pd.Categorical(["PEMBINA", "PEMBINA", "HERITAGE", "PEMBINA", "STORAGE"]),
        "status": pd.Categorical(["producing", "producing", "producing", "producing", "injection"]),
        "boe_day": [10.0, 50.0, 30.0, 0.0, 999.0],
        "boe_12m": [3650.0, 18250.0, 10950.0, 0.0, 364635.0],
        "prow": [0, 1, 2, -1, 3],
        "latitude": [53.0, 53.1, 56.0, 53.2, 52.0], "longitude": [-115.0, -115.1, -121.0, -115.2, -114.0]})
    months = ["2026-08", "2026-09"]
    matrix = np.array([[300.0, 310.0], [1500.0, 1550.0], [900.0, 0.0], [30000.0, 31000.0]])
    oil = np.array([[40.0, 40.0], [0.0, 0.0], [0.0, 0.0], [0.0, 0.0]])
    zeros = np.zeros_like(matrix)
    gas = np.array([[10.0, 10.0], [250.0, 260.0], [150.0, 0.0], [5000.0, 5000.0]])
    d = {"wells": wells, "matrix": matrix, "months": months, "days": np.array([31.0, 30.0]), "window": [0, 1],
         "latest": "2026-09", "products": {"oil_m3": oil, "cond_m3": zeros, "gas_e3m3": gas, "water_m3": zeros},
         "well_formations": pd.DataFrame({"row": [0], "formation": ["Cardium"]}),
         "operators": {"A1": ["ALPHA OIL LTD.", None], "B2": ["BETA ENERGY INC.", None], "BC00001": ["GAMMA CORP.", None]}}
    monkeypatch.setattr(map_data, "_data", lambda report=None: d)
    monkeypatch.setattr(industry, "targets_by_code", lambda: {"B2": "Beta Energy"})
    from backend.app.pages import groups  # company groups by BA code (never the real database's)
    monkeypatch.setattr(groups, "by_code", lambda engine=None: {"A1": "ALPHA GROUP", "B2": "BETA GROUP",
                                                                 "BC00001": "ALPHA GROUP"})


def test_wells_ranked_by_12_month_rate_without_storage_or_idle_wells(monkeypatch):
    from backend.app.pages.well_rankings import rankings
    _cache(monkeypatch)
    data = rankings()
    assert [r["id"] for r in data["rows"]] == ["AB-2", "BC-3", "AB-1"], "injection (storage) and idle wells left out"
    assert data["figures"] == {"wells": 3, "total": 90.0, "median": 30.0, "top10_share": 100.0}
    top = data["rows"][0]
    assert (top["operator"], top["target"], top["latest"], top["latest_month"]) == ("BETA ENERGY INC.", "Beta Energy",
                                                                                      round(1550 / 30, 1), "2026-09")
    assert data["rows"][1]["latest_month"] == "2026-08", "each province's own last reported month"
    assert data["provinces"] == [["AB", "AB", 2], ["BC", "BC", 1]]


def test_filters_cascade_and_search_keeps_the_rank(monkeypatch):
    from backend.app.pages.well_rankings import rankings
    _cache(monkeypatch)
    ab = rankings("AB")
    assert ab["formations"] == [["Cardium", "Cardium", 1]] and ab["fields"] == [["PEMBINA", "PEMBINA", 2]]
    cardium = rankings("AB", "Cardium")
    assert [r["id"] for r in cardium["rows"]] == ["AB-1"]
    assert cardium["rows"][0]["liquids"] == round(80 * 6.2898 / (80 * 6.2898 + 20 * 35.3147 / 6) * 100, 1)
    found = rankings(q="alpha oil")
    assert [(r["id"], r["rank"]) for r in found["rows"]] == [("AB-1", 3)]


def test_well_rankings_route(monkeypatch):
    from fastapi.testclient import TestClient
    from backend.app import server
    _cache(monkeypatch)
    client = TestClient(server.app)
    data = client.get("/industry/well-rankings", params={"province": "BC"}).json()
    assert [r["id"] for r in data["rows"]] == ["BC-3"]


def test_the_sites_operator_narrows_the_ranking_and_lists_the_groups(monkeypatch):
    from fastapi.testclient import TestClient
    from backend.app import server
    from backend.app.pages.well_rankings import rankings
    _cache(monkeypatch)
    assert rankings()["names"] == ["ALPHA GROUP", "BETA GROUP"], "the groups with producing wells, A-Z"
    assert rankings("BC")["names"] == ["ALPHA GROUP"], "the province's only"
    alpha = rankings(operator="ALPHA GROUP")
    assert [(r["id"], r["rank"]) for r in alpha["rows"]] == [("BC-3", 1), ("AB-1", 2)], "both provinces, ranked among its own"
    assert alpha["figures"]["wells"] == 2 and alpha["names"] == ["ALPHA GROUP", "BETA GROUP"], "names before narrowing"
    assert alpha["fields"] == [["HERITAGE", "HERITAGE", 1], ["PEMBINA", "PEMBINA", 1]], "the next filters follow it"
    assert rankings(operator="NO SUCH GROUP")["rows"] == []
    client = TestClient(server.app)
    data = client.get("/industry/well-rankings", params={"operator": "BETA GROUP"}).json()
    assert [r["id"] for r in data["rows"]] == ["AB-2"]

