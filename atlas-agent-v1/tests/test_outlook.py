"""The Operators page's Outlook: per-well exponential declines fitted in Python, summed for the wells an operator holds
today, with a P90 / P10 range (backend/app/pages/operator_outlook.py). Made-up map caches, no database."""
import numpy as np
import pandas as pd
import pytest

from backend.app.pages import operator_outlook as O


def _months(first_year, count):
    out = []
    year, month = first_year, 1
    for _ in range(count):
        out.append(f"{year:04d}-{month:02d}")
        month += 1
        if month > 12:
            month, year = 1, year + 1
    return out


def _cache(monkeypatch, wells, matrix, months):
    days = np.array([O._days_in(m) for m in months], dtype=np.float64)
    d = {"wells": pd.DataFrame(wells), "matrix": np.asarray(matrix, dtype=np.float32), "days": days,
         "months": months}
    monkeypatch.setattr(O.map_data, "_data", lambda report=None: d)
    return d


def test_a_clean_exponential_decline_is_recovered():
    t = np.arange(12)
    rates = 100 * np.exp(-0.04 * t)
    start, decline, se, n = O.fit_declines(rates[None, :])
    assert n[0] == 12
    assert decline[0] == pytest.approx(0.04, abs=1e-6)
    assert start[0] == pytest.approx(rates[-1], rel=1e-6)
    assert se[0] == pytest.approx(0, abs=1e-6)


def test_months_with_no_production_are_left_out_of_the_fit():
    t = np.arange(12)
    rates = 100 * np.exp(-0.03 * t)
    rates[[2, 5, 6]] = 0  # downtime
    _, decline, _, n = O.fit_declines(rates[None, :])
    assert n[0] == 9
    assert decline[0] == pytest.approx(0.03, abs=1e-6)


def test_the_outlook_sums_the_operators_wells_and_brackets_p50(monkeypatch):
    months = _months(2024, 24)
    days = np.array([O._days_in(m) for m in months])
    t = np.arange(24)
    noisy = 50 * np.exp(-0.02 * t) * (1 + 0.05 * np.sin(t * 1.7))
    clean = 80 * np.exp(-0.05 * t)
    other = 500 * np.exp(-0.01 * t)
    matrix = np.vstack([noisy * days, clean * days, other * days])
    _cache(monkeypatch, {"operator": ["A1", "A1", "ZZ"], "province": ["AB", "AB", "AB"], "prow": [0, 1, 2]},
           matrix, months)
    out = O.operator_outlook(["A1"])
    assert out["months"][23] == "2025-12" and len(out["months"]) == 24 + O.HORIZON
    scope = out["scopes"]["AB"]
    assert out["scopes"]["All"] is scope, "one province: All is that province"
    assert scope["last"] == "2025-12"
    # history = the operator's wells only (not ZZ's)
    assert scope["actual"][0] == pytest.approx(float((noisy[0] + clean[0]) * days[0]), rel=1e-3)
    assert scope["actual"][24] is None and scope["p50"][23] == scope["actual"][23]
    # the clean well declines at 5 %/month: its share of next month's P50 is exact
    next_clean = 80 * np.exp(-0.05 * 24) * O._days_in("2026-01")
    assert scope["p50"][24] > next_clean
    for k in range(24, len(out["months"])):
        assert scope["p90"][k] <= scope["p50"][k] <= scope["p10"][k]
    assert scope["p50"][-1] < scope["p50"][24], "it declines"
    figures = scope["figures"]
    assert figures["wells"] == 2 and figures["fitted"] == 2 and figures["typical"] == 0
    assert 0.2 < figures["decline"] < 0.5
    assert figures["next_12_p50"] < figures["last_12"]


def test_shut_in_wells_are_not_forecast_and_new_wells_take_the_typical_decline(monkeypatch):
    months = _months(2024, 24)
    days = np.array([O._days_in(m) for m in months])
    t = np.arange(24)
    old = 100 * np.exp(-0.03 * t)
    shut = old.copy()
    shut[-6:] = 0          # shut in for the last 6 months
    new = np.zeros(24)
    new[-2:] = [200, 190]  # on production for 2 months only
    matrix = np.vstack([old * days, shut * days, new * days])
    _cache(monkeypatch, {"operator": ["A1"] * 3, "province": ["BC"] * 3, "prow": [0, 1, 2]}, matrix, months)
    figures = O.operator_outlook(["A1"])["scopes"]["BC"]["figures"]
    assert figures["wells"] == 2, "the shut-in well isn't forecast"
    assert figures["fitted"] == 1 and figures["typical"] == 1


def test_all_adds_provinces_each_from_its_own_last_month(monkeypatch):
    months = _months(2024, 24)
    days = np.array([O._days_in(m) for m in months])
    ab = 100 * np.exp(-0.02 * np.arange(24))
    bc = 60 * np.exp(-0.02 * np.arange(24))
    bc[-2:] = 0            # BC reports two months later than Alberta: its last two months are empty for every operator
    matrix = np.vstack([ab * days, bc * days])
    _cache(monkeypatch, {"operator": ["A1", "A1"], "province": ["AB", "BC"], "prow": [0, 1]}, matrix, months)
    out = O.operator_outlook(["A1"])
    assert out["scopes"]["AB"]["last"] == "2025-12" and out["scopes"]["BC"]["last"] == "2025-10"
    every = out["scopes"]["All"]
    assert every["last"] == "2025-10"
    # Nov 2025: Alberta's actual month + BC's first forecast month
    k = months.index("2025-11")
    assert every["p50"][k] == pytest.approx(out["scopes"]["AB"]["actual"][k] + out["scopes"]["BC"]["p50"][k], rel=1e-3)
    assert every["actual"][k] is None


def test_an_operator_without_producing_wells_has_no_outlook(monkeypatch):
    months = _months(2024, 12)
    _cache(monkeypatch, {"operator": ["ZZ"], "province": ["AB"], "prow": [0]}, np.ones((1, 12)) * 3000, months)
    assert O.operator_outlook(["A1"])["scopes"] == {}


def test_new_wells_give_the_pace_the_first_year_share_and_an_average_curve(monkeypatch):
    months = _months(2023, 36)
    days = np.array([O._days_in(m) for m in months])
    rows = []
    old = 100 * np.exp(-0.01 * np.arange(36))
    rows.append(old)       # on since the data's first month: maybe older, never "new"
    for start in (6, 10, 14, 18, 22, 26, 30):   # a new well every 4 months, each the same curve
        well = np.zeros(36)
        age = np.arange(36 - start)
        well[start:] = 300 * np.exp(-0.05 * age)
        rows.append(well)
    matrix = np.vstack(rows) * days
    d = _cache(monkeypatch, {"operator": ["A1"] * len(rows), "province": ["AB"] * len(rows), "prow": list(range(len(rows)))},
               matrix, months)
    new = O.new_wells(d, np.arange(len(rows)), 35)
    assert new["wells_12"] == 2 and new["pace"] == pytest.approx(2 / 12), "the wells from months 26 and 30"
    assert new["new_rate"] == pytest.approx(300 * np.exp(-0.05 * 9) + 300 * np.exp(-0.05 * 5), rel=1e-3)
    assert new["curve_wells"] == 7
    assert new["curve"][0] == pytest.approx(300, rel=1e-3) and len(new["curve"]) == O.HORIZON
    assert new["curve"][1] == pytest.approx(300 * np.exp(-0.05), rel=1e-3)
    assert all(a >= b for a, b in zip(new["curve"], new["curve"][1:])), "it declines all the way"
    scope = O.operator_outlook(["A1"])["scopes"]["AB"]
    assert scope["new"]["wells_12"] == 2


def test_new_wells_counts_the_wells_producing_in_the_last_month(monkeypatch):
    months = _months(2024, 12)
    days = np.array([O._days_in(m) for m in months])
    on = np.full(12, 50.0)
    off_at_end = np.full(12, 50.0)
    off_at_end[-1] = 0
    never = np.zeros(12)
    matrix = np.vstack([on, on, off_at_end, never]) * days
    d = _cache(monkeypatch, {"operator": ["A1"] * 4, "province": ["AB"] * 4, "prow": [0, 1, 2, 3]}, matrix, months)
    new = O.new_wells(d, np.arange(4), 11)
    assert new["producing"] == 2, "only the wells with output in the last month count"
    assert new["base_rate"] == pytest.approx(100.0)
