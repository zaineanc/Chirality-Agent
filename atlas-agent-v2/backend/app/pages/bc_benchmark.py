# The BC drilling and completions benchmark (docs/research/2026-11-13-bc-drilling-completions-benchmark.md): one
# operator's horizontal wells against a peer group (target formation x field x spud years) from bc_well_metrics.
# Every number is computed here; the page only draws them.
from datetime import date
import numpy as np
import pandas as pd
from sqlalchemy import select
from ...db import get_engine, bc_well_metrics, bc_codes, business_associates, bc_well_locations
from ...core.metrics import BBL_PER_M3, BOE_PER_10E3M3_GAS
from .incident_log import _group_names

MIN_WELLS = 5          # an operator is listed and ranked with this many wells with the metric
DEFAULT_FIRST_YEAR = 2019  # bottom-hole coordinates and today's pad drilling start about then
# key, label, unit, better ("low" / "high"; None = a design choice, shown but never ranked), digits, group
METRICS = [
    # labels short, in the app's abbreviations (12-mo = the first 12 producing months)
    ("days_per_well", "Days/well", "days", "low", 1, "Drilling"),
    ("metres_per_day", "Drill rate", "m/day", "high", 0, "Drilling"),
    ("days_per_1000m", "Days/1000 m", "days", "low", 2, "Drilling"),
    ("td_m", "MD", "m", None, 0, "Drilling"),
    ("treated_m", "Treated length", "m", None, 0, "Completions"),
    ("frac_stages", "Stages", "stages", None, 0, "Completions"),
    ("stage_spacing", "Stage spacing", "m", None, 0, "Completions"),
    ("stages_per_day", "Stages/day", "stages/day", "high", 1, "Completions"),
    ("rr_to_frac", "RR to frac", "days", None, 0, "Completions"),
    ("frac_days", "Frac days", "days", None, 0, "Completions"),
    ("boe_12_per_100m", "12-mo boe/100 m", "boe", "high", 0, "Results"),
    ("boe_12", "12-mo boe", "boe", "high", 0, "Results"),
    ("water_per_boe_12", "12-mo water/boe", "m³/boe", "low", 3, "Results"),
]


def _wells():
    """bc_well_metrics' horizontal wells with each metric worked out (NaN where a well lacks it), their well names, and
    the formation names."""
    with get_engine().connect() as conn:
        m = pd.read_sql(select(bc_well_metrics).where(bc_well_metrics.c.horizontal == 1), conn)
        names = dict(conn.execute(select(bc_well_locations.c.wa_num, bc_well_locations.c.well_name)).all())
        forms = dict(conn.execute(select(bc_codes.c.code, bc_codes.c.description).where(bc_codes.c.table_id == "FORT")).all())
        legal = dict(conn.execute(select(business_associates.c.ba_code, business_associates.c.legal_name)).all())
        groups = _group_names(conn)
    m = derive(m)
    m["well_name"] = m.wa_num.map(names)
    return m, forms, legal, groups


def derive(m):
    """bc_well_metrics rows with every metric worked out (NaN where a well lacks it): the Benchmarks page's, and the
    map's well Details and table (map_well_facts._bc_facts), so they always agree."""
    f = lambda c: pd.to_numeric(m[c], errors="coerce")
    day = lambda c: pd.to_datetime(m[c], errors="coerce")
    stages = f("frac_stages").where(lambda v: v > 0)
    treated = f("treated_m").where(lambda v: v > 0)
    boe = f("gas_12") * BOE_PER_10E3M3_GAS + f("liquids_12") * BBL_PER_M3
    frac_days = (day("frac_last") - day("frac_first")).dt.days + 1
    to_frac = (day("frac_first") - day("rig_release_date")).dt.days
    m = m.assign(
        year=pd.to_numeric(m.spud_date.str[:4], errors="coerce"), days_per_well=f("campaign_days_per_well").where(lambda v: v > 0),
        td_m=f("td_m"), treated_m=treated, frac_stages=stages, stage_spacing=treated / stages,
        stages_per_day=stages / frac_days.where(frac_days > 0), rr_to_frac=to_frac.where(to_frac >= 0),
        boe_12=boe.where(boe > 0), boe_12_per_100m=(boe / treated * 100).where(boe > 0),
        water_per_boe_12=(f("water_12") / boe).where(boe > 0))
    m["metres_per_day"] = m.td_m / m.days_per_well
    m["days_per_1000m"] = m.days_per_well / m.td_m.where(m.td_m > 0) * 1000
    m["frac_days"] = frac_days.where(frac_days > 0)
    return m


def _placed(med, values, better):
    """Where a median sits among the peer wells: 100 x the share it does better than (for a design choice: the share
    below it), a level well counting half."""
    if not len(values):
        return None
    if better == "low":
        beaten = (values > med).mean()
    else:
        beaten = (values < med).mean()
    return int(round(100 * (beaten + (values == med).mean() / 2)))


def _quartile(percentile):
    """1 = the best quarter of the peer wells (P75 and up), 2 = P50-75, 3 = P25-50, 4 = below P25."""
    if percentile is None:
        return None
    if percentile >= 75:
        return 1
    if percentile >= 50:
        return 2
    if percentile >= 25:
        return 3
    return 4


def _league(stats, wells_by_company, group_name):
    """The operators ranked on every ranked metric together: each listed (MIN_WELLS+ wells) on at least half of them,
    scored by the average percentile of its medians, per metric group and overall; best first, level scores sharing a
    rank (1, 2, 2, 4). Its quartile is its place in the table (the top quarter of the operators = 1): averages of
    percentiles crowd round P50, so a quartile of the score would put most operators in the middle two."""
    ranked = [(key, group) for key, _, _, better, _, group in METRICS if better]
    groups = list(dict.fromkeys(group for _, group in ranked))
    marks = {}
    for key, group in ranked:
        for op in stats[key]["operators"]:
            marks.setdefault(op[0], []).append((group, op[6]))
    rows = []
    for company, got in marks.items():
        if len(got) * 2 < len(ranked):
            continue
        scores = [[p for g, p in got if g == group] for group in groups]
        overall = int(round(sum(p for _, p in got) / len(got)))
        # the average percentile per metric group; None for a group with none of its metrics listed
        group_scores = []
        for s in scores:
            if s:
                group_scores.append(int(round(sum(s) / len(s))))
            else:
                group_scores.append(None)
        rows.append({"operator": company, "wells": int(wells_by_company.get(company, 0)), "mine": company == group_name,
                     "scores": group_scores, "overall": overall, "metrics": len(got)})
    rows.sort(key=lambda r: (-r["overall"], not r["mine"], r["operator"]))
    for k, r in enumerate(rows):
        if k and r["overall"] == rows[k - 1]["overall"]:
            r["rank"] = rows[k - 1]["rank"]  # a level score shares the rank above
        else:
            r["rank"] = k + 1
        r["quartile"] = min(4, (r["rank"] - 1) * 4 // len(rows) + 1)
    return {"groups": groups, "metrics": len(ranked), "rows": rows}


HIST_BINS = 20


def _histogram(values, own):
    """The peer wells (and the chosen operator's) in HIST_BINS equal bins between their P1 and P99 (the tails fold into
    the end bins)."""
    if not len(values):
        return {"edges": [], "peer": [], "own": []}
    lo, hi = float(np.percentile(values, 1)), float(np.percentile(values, 99))
    if hi <= lo:
        hi = lo + 1
    edges = np.linspace(lo, hi, HIST_BINS + 1)
    count = lambda x: np.histogram(np.clip(x, lo, hi), bins=edges)[0].astype(int).tolist()
    own_counts = [0] * HIST_BINS
    if len(own):
        own_counts = count(own)
    return {"edges": [round(float(e), 4) for e in edges], "peer": count(values), "own": own_counts}


def _single_well(peers, mine, wa_num):
    """One of the chosen operator's wells in the peer group, placed among the OTHER operators' wells (anonymous): per
    metric its value, percentile (as _placed), quartile and rank among them (ranked metrics), and their P50."""
    if not wa_num:
        return None
    hit = peers[mine & (peers.wa_num == wa_num)]
    if hit.empty:
        return None
    row, others = hit.iloc[0], peers[~mine]
    metrics = {}
    for key, _, _, better, digits, _ in METRICS:
        value, v = row[key], others[key].dropna().values
        if pd.isna(value):
            continue
        value = float(value)
        pct = _placed(value, v, better)
        # a design choice (better is None) gets a percentile but no quartile or rank
        quartile, rank = None, None
        if better:
            if better == "low":
                ahead = int((v < value).sum())
            else:
                ahead = int((v > value).sum())
            quartile, rank = _quartile(pct), ahead + 1
        metrics[key] = {"value": _round(value, digits), "percentile": pct, "quartile": quartile,
                        "rank": rank, "of": int(len(v)) + 1,
                        "peer_p50": _round(_pct(v, 50), digits)}
    return {"wa_num": wa_num, "name": row.get("well_name"), "spud_date": row.get("spud_date"),
            "field": row.get("field_name"), "peers": int(len(others)), "metrics": metrics}


def _points(peers, group_name):
    """Every peer well for cross-plots: [operator index, the chosen operator's, each metric (None where missing), its WA
    number (the chosen operator's wells only: peers stay anonymous)]."""
    names = list(dict.fromkeys([group_name] + peers.company.tolist()))
    index = {n: k for k, n in enumerate(names)}
    keys = [k for k, *_ in METRICS]
    digits = {k: d for k, _, _, _, d, _ in METRICS}
    rows = []
    for rec in peers[["company", "wa_num"] + keys].itertuples(index=False):
        # one more digit than the tables show; _round gives None for a missing value
        values = [_round(x, digits[k] + 1) for k, x in zip(keys, rec[2:])]
        own = rec[0] == group_name
        wa_num = None
        if own:
            wa_num = rec[1]
        rows.append([index[rec[0]], own, *values, wa_num])
    return {"operators": names, "fields": keys, "rows": rows}


def _pct(values, q):
    if not len(values):
        return None
    return float(np.percentile(values, q))


def _round(v, digits):
    """`v` rounded to `digits` (a whole number at 0), or None where it is missing."""
    if v is None or pd.isna(v):
        return None
    if digits == 0:
        return round(float(v))
    return round(float(v), digits)


def benchmark(codes, group_name, formation=None, field=None, first_year=None, last_year=None, names=False, well=None):
    """The chosen operator (`codes`: its company group's BA codes, named `group_name`) against its peers: for each metric
    the peers' well distribution (P10-P90), every operator's median and inter-quartile range (MIN_WELLS+ wells), the
    chosen one's percentile (100 x the share of peer wells it does better than, for a ranked metric; the share below it
    otherwise) and rank, a median per spud year (learning curve), and its own wells. Peers are named "Operator 1, 2..."
    (by well count) unless `names`. Every option follows the chosen operator: `formation` must be one it drilled (else its
    most common), `field` one it drilled in that formation; `years` is the span of its wells there, the default first
    year DEFAULT_FIRST_YEAR unless it stopped drilling that formation before then."""
    m, forms, legal, groups = _wells()
    codes = set(codes)
    # every list follows the chosen operator: its formations (any year), then its spud years and fields in that one
    mine_all = m[m.operator_ba.isin(codes)]
    formations = mine_all.target_formation.value_counts()
    if formation not in formations.index:
        if len(formations):
            formation = formations.index[0]
        else:
            formation = "5000"
    own_years = mine_all[mine_all.target_formation == formation].year.dropna()
    span = None
    if len(own_years):
        span = [int(own_years.min()), int(own_years.max())]
    if first_year is None:  # from DEFAULT_FIRST_YEAR, never before its first spud year there or after its last
        if span:
            first_year = max(span[0], min(DEFAULT_FIRST_YEAR, span[1]))
        else:
            first_year = DEFAULT_FIRST_YEAR
    first_year = int(first_year)
    if not last_year:  # its last spud year there, else this year
        if span:
            last_year = span[1]
        else:
            last_year = date.today().year
    last_year = int(last_year)
    in_formation = m[m.target_formation == formation]
    in_years = in_formation[in_formation.year.between(first_year, last_year)]
    fields = in_years[in_years.operator_ba.isin(codes)].field_name.value_counts()
    if field and field not in fields.index:
        field = None
    peers = in_years
    if field:
        peers = peers[peers.field_name == field]
    mine = peers.operator_ba.isin(codes)
    # an operator = its company group (the chosen one: its codes); peers anonymized by well count unless asked
    company = peers.operator_ba.map(lambda c: groups.get(c) or legal.get(c) or c).where(~mine, group_name)
    order = company[~mine].value_counts().index
    if names:
        label = {c: c for c in order}
    else:
        label = {c: f"Operator {k + 1}" for k, c in enumerate(order)}
    label[group_name] = group_name
    peers = peers.assign(company=company.map(label))

    stats, trend, histograms = {}, {}, {}
    for key, _, _, better, digits, _ in METRICS:
        values = peers[["company", "year", key]].dropna()
        v = values[key].values
        peer = {"n": int(len(v)), **{f"p{q}": _round(_pct(v, q), digits) for q in (10, 25, 50, 75, 90)},
                "min": None, "mean": None, "max": None}
        if len(v):
            peer.update(min=_round(v.min(), digits), mean=_round(v.mean(), digits), max=_round(v.max(), digits))
        # Rushmore's table order: P10 = the best tenth (the high end when higher is better, so the P-values flip)
        if better == "high":
            peer["perf"] = {f"p{q}": peer[f"p{100 - q}"] for q in (10, 25, 50, 75, 90)}
        else:
            peer["perf"] = {f"p{q}": peer[f"p{q}"] for q in (10, 25, 50, 75, 90)}
        by = values.groupby("company")[key]
        listed = by.size()[lambda s: s >= MIN_WELLS].index
        # [name, wells, P25, median, P75, is the chosen one, percentile among peer wells, quartile (ranked metrics),
        #  P10, P90 (box whiskers)]
        ops = []
        for c in listed:
            placed = None  # only ranked metrics place the operators
            if better:
                placed = _placed(float(by.median()[c]), v, better)
            ops.append([c, int(by.size()[c]), _round(by.quantile(0.25)[c], digits), _round(by.median()[c], digits),
                        _round(by.quantile(0.75)[c], digits), c == group_name, placed, _quartile(placed),
                        _round(by.quantile(0.1)[c], digits), _round(by.quantile(0.9)[c], digits)])
        ops.sort(key=lambda o: o[3], reverse=better == "high")
        target = {"n": 0, "median": None, "p25": None, "p75": None, "percentile": None, "rank": None, "ranked": None,
                  "quartile": None}
        own = values[values.company == group_name][key]
        if len(own):
            med = float(own.median())
            percentile = _placed(med, v, better)
            quartile = None
            if better:
                quartile = _quartile(percentile)
            target.update(n=int(len(own)), median=_round(med, digits), p25=_round(own.quantile(0.25), digits),
                          p75=_round(own.quantile(0.75), digits), percentile=percentile, quartile=quartile)
            if better and group_name in listed:
                target.update(rank=[o[0] for o in ops].index(group_name) + 1, ranked=len(ops))
        stats[key] = {"peer": peer, "target": target, "operators": ops}
        histograms[key] = _histogram(v, values[values.company == group_name][key].values)
        years = sorted(int(y) for y in values.year.unique())
        yearly = values.groupby("year")[key]
        own_yearly = values[values.company == group_name].groupby("year")[key].median()
        trend[key] = {"years": years, "peer": [_round(yearly.median()[y], digits) for y in years],
                      "peer_p25": [_round(yearly.quantile(0.25)[y], digits) for y in years],
                      "peer_p75": [_round(yearly.quantile(0.75)[y], digits) for y in years],
                      "target": [_round(own_yearly.get(y), digits) for y in years]}

    wells = peers[mine].sort_values("spud_date")
    columns = ["wa_num", "well_name", "spud_date", "pad_id", "field_name"] + [k for k, *_ in METRICS]
    rows = wells[columns].astype(object).where(wells[columns].notna(), None).values.tolist()
    rows = [r[:5] + [_round(v, d) for v, (_, _, _, _, d, _) in zip(r[5:], METRICS)] for r in rows]
    return {
        "group": {"formation": formation, "formation_name": (forms.get(formation) or formation).title(), "field": field,
                  "first_year": first_year, "last_year": last_year, "wells": int(len(peers)),
                  "operators": int(peers.company.nunique()), "target_wells": int(mine.sum())},
        "formations": [[c, (forms.get(c) or c).title(), int(n)] for c, n in formations.items()],
        "fields": [[f_, int(n)] for f_, n in fields.items()],
        "years": span,
        "in_formation": int(len(in_years)),
        "metrics": [{"key": k, "label": l, "unit": u, "better": b, "digits": d, "group": g} for k, l, u, b, d, g in METRICS],
        "stats": stats, "trend": trend, "league": _league(stats, peers.company.value_counts(), group_name),
        "histograms": histograms, "points": _points(peers, group_name), "well": _single_well(peers, mine, well),
        "counts": [[c, int(n), c == group_name] for c, n in peers.company.value_counts().items()],
        "wells": {"fields": columns, "rows": rows},
    }
