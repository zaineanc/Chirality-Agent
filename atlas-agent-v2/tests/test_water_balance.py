"""The Water page's Balance tab (backend/app/pages/water_balance.py, the Montney playbook's use case 2): demand,
produced, disposal and injected water by area and month; remainder, reuse potential and the assumed savings range."""
import numpy as np
import pandas as pd
import pytest


def test_areas_are_the_field_or_the_saskatchewan_pool():
    from backend.app.pages import water_balance as B
    names = B.area_names(["AB", "SK", "BC", "AB"], ["KAYBOB SOUTH", "ignored", None, "UNDEFINED"],
                         [None, "VIEWFIELD BAKKEN", None, None])
    assert list(names) == ["Kaybob South", "Viewfield Bakken", B.NO_AREA, B.NO_AREA]


def test_demand_counts_every_filed_m3_and_the_reused_kinds_again_as_reused():
    from backend.app.pages import water_balance as B
    fw = pd.DataFrame({"province": ["AB", "AB", "AB"], "licence": ["0000001", "0000001", "0000009"],
                       "date": ["2025-03-02", "2025-03-20", "2025-04-01"], "water_m3": [1000.0, 300.0, 50.0],
                       "kind": ["fresh_surface", "reused", "fresh_ground"]})
    out = B.demand(fw, {("AB", "0000001"): "Kaybob"}).set_index(["area", "month", "part"]).m3
    assert out[("Kaybob", "2025-03", "demand")] == 1300.0 and out[("Kaybob", "2025-03", "reused")] == 300.0
    assert out[(B.NO_AREA, "2025-04", "demand")] == 50.0, "a well without an area is kept, not dropped"


def test_produced_water_sums_the_map_cache_rows_by_area():
    from backend.app.pages import water_balance as B
    water = np.array([[10.0, 20.0], [5.0, 0.0]], dtype=np.float32)
    out = B.produced(["AB", "AB", "AB"], ["Kaybob", "Kaybob", "Elmworth"], np.array([0, 1, -1]), water,
                     ["2025-01", "2025-02"])
    got = out.set_index(["area", "month"]).m3
    assert (got[("Kaybob", "2025-01")], got[("Kaybob", "2025-02")]) == (15.0, 20.0)
    assert "Elmworth" not in set(out.area), "a well with no production adds nothing"


def test_injection_facilities_split_into_disposal_and_enhanced_recovery():
    from backend.app.pages import water_balance as B
    volumes = pd.DataFrame({"province": ["AB"] * 3, "facility_id": ["ABIF1", "ABIF2", "ABBT3"],
                            "production_month": ["2025-01"] * 3, "volume": [700.0, 200.0, 99.0]})
    subtypes = {"ABIF1": ("IF", "DISPOSAL"), "ABIF2": ("IF", "WATERFLOOD"), "ABBT3": ("BT", "CRUDE OIL SINGLE-WELL")}
    out = B.facility_sinks(volumes, subtypes, {"ABIF1": "Kaybob"}).set_index(["area", "part"]).m3
    assert out[("Kaybob", "disposal")] == 700.0 and out[(B.NO_AREA, "injected")] == 200.0
    assert len(out) == 2, "only injection facilities count"


B_NO_AREA = "No area"


def _frame():
    rows = []
    for month in pd.period_range("2024-01", "2025-12", freq="M").strftime("%Y-%m"):
        rows += [("AB", "Kaybob", month, "produced", 1000.0), ("AB", "Kaybob", month, "disposal", 600.0),
                 ("AB", "Kaybob", month, "injected", 100.0), ("AB", "Elmworth", month, "produced", 50.0)]
    rows += [("AB", "Kaybob", "2025-06", "demand", 4000.0), ("AB", "Kaybob", "2025-06", "reused", 1000.0),
             ("AB", "Elmworth", "2025-07", "demand", 9000.0), ("AB", "Kaybob", "2023-01", "demand", 99999.0),
             ("BC", "Heritage", "2025-07", "demand", 5.0), ("BC", "Heritage", "2025-07", "produced", 9.0),
             ("AB", B_NO_AREA, "2025-07", "demand", 800.0), ("AB", B_NO_AREA, "2025-07", "produced", 900.0)]
    return pd.DataFrame(rows, columns=["province", "area", "month", "part", "m3"])


def test_balance_by_area_over_the_window_with_the_assumed_savings_range():
    from backend.app.pages import water_balance as B
    out = B.summary(_frame(), province="AB", years=1)
    assert (out["start"], out["end"], out["months"]) == ("2025-01", "2025-12", 12)
    areas = {a["area"]: a for a in out["areas"]}
    kaybob = areas["Kaybob"]
    assert (kaybob["produced"], kaybob["disposal"], kaybob["injected"]) == (12000, 7200, 1200)
    assert kaybob["remainder"] == 3600, "produced - disposal - injected"
    assert (kaybob["potential"], kaybob["extra"]) == (4000, 3000), "the smaller of demand and produced, less reused"
    assert areas["Elmworth"]["potential"] == 600 and areas["Elmworth"]["surplus"] == -8400
    assert [a["area"] for a in out["areas"]][:2] == ["Kaybob", "Elmworth"], "most extra reuse first"
    assert areas[B.NO_AREA]["potential"] == 0, "wells without an area are no one place to reuse water in"
    assert out["totals"]["extra"] == 3600
    assert (out["totals"]["savings_low"], out["totals"]["savings_high"]) == (3600 * 5, 3600 * 20)
    assert out["prices"]["net_low"] == 5 and out["prices"]["net_high"] == 20
    assert len(out["monthly"]) == 12 and out["monthly"][5]["demand"] == 4000


def test_balance_per_year_over_a_longer_window_and_none_without_data():
    from backend.app.pages import water_balance as B
    out = B.summary(_frame(), province="AB", years=3)
    assert (out["start"], out["months"]) == ("2023-01", 36), "the window starts no earlier than the data"
    assert out["areas"][0]["produced"] == pytest.approx(1000 * 24 / 3)
    assert B.summary(_frame(), province="SK") is None
    bc = B.summary(_frame(), province="BC", years=1)
    assert bc["areas"][0]["reused"] is None and bc["totals"]["reused"] is None and bc["reused_unknown"] == ["BC"]
    assert bc["areas"][0]["extra"] == 5 * 12, "nothing filed as reused: all of the potential counts (a year of one month)"
    assert B.summary(_frame(), years=1)["reused_unknown"] == ["BC"]
