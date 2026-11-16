"""The BC drilling and completions benchmark (backend/app/pages/bc_benchmark.py), on made-up bc_well_metrics rows."""
import pytest


@pytest.fixture
def bench(tmp_path, monkeypatch):
    """A temp database with horizontal Montney wells spudded in 2023 in one field: the target (BC00010) has 5 wells
    drilled in 10, 12, 14, 16 and 18 days per well; five other operators (BC00020-BC00060) 5 wells each at 20 days; BC00070
    2 wells at 5 days (too few to be listed, still peers). The target also has a 2018 well and a well in formation 4000."""
    from sqlalchemy import insert
    from backend import db
    from backend.app.pages import bc_benchmark
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'bench.db').as_posix()}")
    monkeypatch.setattr(bc_benchmark, "get_engine", lambda: engine)
    rows, n = [], 0

    def well(operator, days, year="2023", formation="5000", **extra):
        nonlocal n
        n += 1
        rows.append(dict(wa_num=f"{n:05d}", operator_ba=operator, field_name="NORTHERN MONTNEY", horizontal=1,
                         spud_date=f"{year}-03-01", rig_release_date=f"{year}-03-20", target_formation=formation,
                         campaign_days_per_well=days, td_m=5000.0, treated_m=2000.0, frac_stages=40,
                         frac_first=f"{year}-05-01", frac_last=f"{year}-05-10", gas_12=6000.0, liquids_12=100.0,
                         water_12=500.0, **extra))
    for days in (10, 12, 14, 16, 18):
        well("BC00010", days)
    for operator in ("BC00020", "BC00030", "BC00040", "BC00050", "BC00060"):
        for _ in range(5):
            well(operator, 20)
    well("BC00070", 5)
    well("BC00070", 5)
    well("BC00010", 30, year="2018")
    well("BC00010", 30, formation="4000")
    well("BC00020", 20, formation="6000")   # a formation only a peer drills
    with engine.begin() as conn:
        conn.execute(insert(db.bc_well_metrics), rows)
        conn.execute(insert(db.business_associates), [dict(ba_code=f"BC000{k}0", province="BC", legal_name=f"Company {k}")
                                                      for k in range(1, 8)])
        conn.execute(insert(db.bc_codes), [dict(table_id="FORT", code="5000", description="MONTNEY")])
    return bc_benchmark


def test_benchmark_percentile_rank_and_peer_distribution(bench):
    b = bench.benchmark({"BC00010"}, "Northwind", first_year=2019)
    assert b["group"]["formation"] == "5000", "the target's most common formation by default"
    assert (b["group"]["wells"], b["group"]["operators"]) == (32, 7), "the 2018 and formation-4000 wells left out"
    d = b["stats"]["days_per_well"]
    assert d["peer"]["n"] == 32 and d["peer"]["p50"] == 20
    assert (d["target"]["n"], d["target"]["median"]) == (5, 14)
    assert d["target"]["percentile"] == 84, "better (fewer days) than 27 of 32 peer wells"
    assert (d["target"]["rank"], d["target"]["ranked"]) == (1, 6), "BC00070's 2 wells are too few to rank"
    labels = [o[0] for o in d["operators"]]
    assert labels[0] == "Northwind" and sorted(labels[1:]) == [f"Operator {k}" for k in range(1, 6)]
    assert b["trend"]["days_per_well"] == {"years": [2023], "target": [14], "peer": [20]}
    assert len(b["wells"]["rows"]) == 5


def test_benchmark_derived_metrics_and_context(bench):
    b = bench.benchmark({"BC00010"}, "Northwind", first_year=2019)
    s = b["stats"]
    assert s["stage_spacing"]["target"]["median"] == 50, "2,000 m over 40 stages"
    assert s["stages_per_day"]["target"]["median"] == 4, "40 stages over 10 frac days"
    assert s["rr_to_frac"]["target"]["median"] == 42, "rig release 03-20 to first frac 05-01"
    boe = 6000 * 35.3147 / 6 + 100 * 6.2898
    assert s["boe_12"]["target"]["median"] == round(boe)
    assert s["boe_12_per_100m"]["target"]["median"] == round(boe / 20, 1)
    assert s["treated_m"]["target"]["rank"] is None, "a design choice: shown, never ranked"


def test_benchmark_names_on_request_and_filters(bench):
    b = bench.benchmark({"BC00010"}, "Northwind", first_year=2019, names=True)
    assert "Company 2" in [o[0] for o in b["stats"]["days_per_well"]["operators"]]
    old = bench.benchmark({"BC00010"}, "Northwind", first_year=2018, last_year=2018)
    assert old["group"]["wells"] == 1 and old["stats"]["days_per_well"]["target"]["median"] == 30
    other = bench.benchmark({"BC00010"}, "Northwind", formation="4000")
    assert other["group"]["wells"] == 1
    assert [f[0] for f in b["formations"]][:1] == ["5000"] and b["formations"][0][1] == "Montney"


def test_benchmark_formations_are_the_operators_own(bench):
    """Every formation the chosen operator drilled in the spud years, most wells first, with its own well count; one
    only peers drilled is not offered, and asking for it falls back to the operator's most common."""
    b = bench.benchmark({"BC00010"}, "Northwind", first_year=2019)
    assert b["formations"] == [["5000", "Montney", 5], ["4000", "4000", 1]]
    other = bench.benchmark({"BC00020"}, "Company 2", first_year=2019)
    assert [f[0] for f in other["formations"]] == ["5000", "6000"]
    assert bench.benchmark({"BC00010"}, "Northwind", formation="6000", first_year=2019)["group"]["formation"] == "5000"
