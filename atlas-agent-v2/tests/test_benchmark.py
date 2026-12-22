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
    assert d["target"]["percentile"] == 86, "better (fewer days) than 27 of 32 peer wells, level with 1 (counts half)"
    assert (d["target"]["rank"], d["target"]["ranked"]) == (1, 6), "BC00070's 2 wells are too few to rank"
    labels = [o[0] for o in d["operators"]]
    assert labels[0] == "Northwind" and sorted(labels[1:]) == [f"Operator {k}" for k in range(1, 6)]
    assert b["trend"]["days_per_well"] == {"years": [2023], "target": [14], "peer": [20], "peer_p25": [20], "peer_p75": [20]}
    assert len(b["wells"]["rows"]) == 5


def test_benchmark_derived_metrics_and_context(bench):
    b = bench.benchmark({"BC00010"}, "Northwind", first_year=2019)
    s = b["stats"]
    assert s["stage_spacing"]["target"]["median"] == 50, "2,000 m over 40 stages"
    assert s["stages_per_day"]["target"]["median"] == 4, "40 stages over 10 frac days"
    assert s["rr_to_frac"]["target"]["median"] == 42, "rig release 03-20 to first frac 05-01"
    boe = 6000 * 35.3147 / 6 + 100 * 6.2898
    assert s["boe_12"]["target"]["median"] == round(boe)
    assert s["boe_12_per_100m"]["target"]["median"] == round(boe / 20)
    assert s["treated_m"]["target"]["rank"] is None, "a design choice: shown, never ranked"


def test_benchmark_names_on_request_and_filters(bench):
    b = bench.benchmark({"BC00010"}, "Northwind", first_year=2019, names=True)
    assert "Company 2" in [o[0] for o in b["stats"]["days_per_well"]["operators"]]
    old = bench.benchmark({"BC00010"}, "Northwind", first_year=2018, last_year=2018)
    assert old["group"]["wells"] == 1 and old["stats"]["days_per_well"]["target"]["median"] == 30
    other = bench.benchmark({"BC00010"}, "Northwind", formation="4000")
    assert other["group"]["wells"] == 1
    assert [f[0] for f in b["formations"]][:1] == ["5000"] and b["formations"][0][1] == "Montney"


def test_benchmark_options_follow_the_operator(bench):
    """Formations: every one the chosen operator drilled (any year), most wells first, with its own well count; one only
    peers drilled is not offered, and asking for it falls back to the operator's most common. Fields and spud years:
    only where and when the operator drilled in that formation."""
    b = bench.benchmark({"BC00010"}, "Northwind", first_year=2019)
    assert b["formations"] == [["5000", "Montney", 6], ["4000", "4000", 1]], "the 2018 Montney well counts too"
    assert b["fields"] == [["NORTHERN MONTNEY", 5]], "its own wells in the field in these years"
    assert b["years"] == [2018, 2023], "the years it drilled Montney wells"
    other = bench.benchmark({"BC00020"}, "Company 2", first_year=2019)
    assert [f[0] for f in other["formations"]] == ["5000", "6000"]
    assert bench.benchmark({"BC00010"}, "Northwind", formation="6000", first_year=2019)["group"]["formation"] == "5000"
    assert bench.benchmark({"BC00010"}, "Northwind", formation="4000")["years"] == [2023, 2023]
    plain = bench.benchmark({"BC00010"}, "Northwind")["group"]
    assert (plain["first_year"], plain["last_year"]) == (2019, 2023), "from 2019 to its last Montney spud year"
    late = bench.benchmark({"BC00010"}, "Northwind", formation="4000")["group"]
    assert (late["first_year"], late["last_year"]) == (2023, 2023), "never before its first spud year there"


def test_benchmark_quartiles_for_every_operator(bench):
    """One ranking language: an operator's median placed among the peer wells (percentile, a level well counting half)
    gives its quartile (1 = best quarter: P75+, 2 = P50-75, 3 = P25-50, 4 = below P25), for the chosen operator and every
    listed one; none for a design choice. The operators come best first with their percentile and quartile."""
    s = bench.benchmark({"BC00010"}, "Northwind", first_year=2019)["stats"]
    assert s["days_per_well"]["target"]["quartile"] == 1, "P86"
    assert s["boe_12"]["target"]["quartile"] == 2, "every well the same: P50"
    assert s["treated_m"]["target"]["quartile"] is None
    first, other = s["days_per_well"]["operators"][0], s["days_per_well"]["operators"][1]
    assert (first[0], first[6], first[7]) == ("Northwind", 86, 1)
    assert (other[3], other[6], other[7]) == (20, 39, 3), "20 days: better than none, level with 25 of 32"
    assert s["treated_m"]["operators"][0][6:8] == [None, None]
    slow = bench.benchmark({"BC00070"}, "Company 7", first_year=2019)["stats"]["days_per_well"]["target"]
    assert slow["quartile"] == 1 and slow["rank"] is None, "2 wells: placed, not ranked"


def test_benchmark_trend_has_the_peers_middle_half(bench):
    t = bench.benchmark({"BC00010"}, "Northwind", first_year=2019)["trend"]["days_per_well"]
    assert (t["peer_p25"], t["peer"], t["peer_p75"]) == ([20], [20], [20])


def test_benchmark_league_table(bench):
    """Every operator listed (5+ wells) on at least half the ranked metrics, scored by the average percentile of its
    medians: per group (Drilling, Completions, Results) and overall; ranked best first, level scores sharing a rank;
    the quartile is the operator's place in the table (the top quarter of the operators = 1)."""
    lt = bench.benchmark({"BC00010"}, "Northwind", first_year=2019)["league"]
    assert lt["groups"] == ["Drilling", "Completions", "Results"] and lt["metrics"] == 7
    top = lt["rows"][0]
    assert top == {"operator": "Northwind", "wells": 5, "mine": True, "scores": [86, 50, 50], "overall": 65,
                   "quartile": 1, "rank": 1, "metrics": 7}
    assert [r["rank"] for r in lt["rows"]] == [1, 2, 2, 2, 2, 2], "five operators level at 45"
    assert lt["rows"][1]["overall"] == 45 and lt["rows"][1]["quartile"] == 1, "rank 2 of 6: still the top quarter"


def test_benchmark_rushmore_metrics_table(bench):
    """Rushmore's metrics table per metric: P10 / P25 / P50 / P75 / P90 in performance order (P10 = the best tenth: low
    values for a lower-is-better metric, high ones for higher-is-better; plain value order for a design choice), with min,
    mean, max and wells; days per 1,000 m and frac days added."""
    s = bench.benchmark({"BC00010"}, "Northwind", first_year=2019)["stats"]
    d = s["days_per_well"]["peer"]
    assert (d["min"], d["max"], d["n"]) == (5, 20, 32) and d["mean"] == round((70 + 25 * 20 + 10) / 32, 1)
    assert d["perf"]["p10"] <= d["perf"]["p90"], "lower is better: P10 the low end"
    m = s["metres_per_day"]["peer"]
    assert m["perf"]["p10"] >= m["perf"]["p90"] and m["p25"] <= m["p75"], "higher is better: P10 the high end"
    assert s["days_per_1000m"]["target"]["median"] == 2.8, "14 days over 5,000 m"
    assert s["frac_days"]["target"]["median"] == 10 and s["frac_days"]["target"]["quartile"] is None


def test_benchmark_operator_boxes_histogram_points_and_counts(bench):
    """Each listed operator also carries its P10 and P90 (box whiskers, value order); a histogram of the peer wells with
    the operator's own; every peer well as a point for cross-plots (operator index, own or not, every metric); wells per
    operator, most first."""
    b = bench.benchmark({"BC00010"}, "Northwind", first_year=2019)
    own = b["stats"]["days_per_well"]["operators"][0]
    assert own[0] == "Northwind" and own[8] <= own[2] <= own[4] <= own[9]
    h = b["histograms"]["days_per_well"]
    assert sum(h["peer"]) == 32 and sum(h["own"]) == 5 and len(h["edges"]) == len(h["peer"]) + 1
    pts = b["points"]
    assert len(pts["rows"]) == 32 and pts["fields"][:2] == ["days_per_well", "metres_per_day"]
    mine = [r for r in pts["rows"] if pts["operators"][r[0]] == "Northwind"]
    assert len(mine) == 5 and all(r[1] for r in mine)
    assert b["counts"][0] == ["Operator 1", 5, False] or b["counts"][0][1] == 5
    assert ["Northwind", 5, True] in b["counts"] and sum(c[1] for c in b["counts"]) == 32


def test_benchmark_single_well_against_other_operators(bench):
    """One of the operator's wells placed among the other operators' wells in the peer group (anonymous): its value,
    percentile (a level well counting half), quartile, rank among them and their P50, per metric. A well not in the
    group (or another operator's) gives none. Cross-plot points carry the WA only for the operator's own wells."""
    b = bench.benchmark({"BC00010"}, "Northwind", first_year=2019, well="00001")
    w = b["well"]
    assert w["wa_num"] == "00001" and w["peers"] == 27, "the other operators' 27 wells"
    d = w["metrics"]["days_per_well"]
    assert (d["value"], d["percentile"], d["quartile"]) == (10, 93, 1), "10 days: better than the 25 at 20, not the 2 at 5"
    assert (d["rank"], d["of"], d["peer_p50"]) == (3, 28, 20)
    assert w["metrics"]["treated_m"]["quartile"] is None and w["metrics"]["treated_m"]["rank"] is None
    assert bench.benchmark({"BC00010"}, "Northwind", first_year=2019, well="00006")["well"] is None, "BC00020's well"
    assert bench.benchmark({"BC00010"}, "Northwind", first_year=2019)["well"] is None
    rows = b["points"]["rows"]
    assert {r[-1] for r in rows if r[1]} == {"00001", "00002", "00003", "00004", "00005"}
    assert {r[-1] for r in rows if not r[1]} == {None}
