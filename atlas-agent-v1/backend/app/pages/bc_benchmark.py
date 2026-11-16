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
    ("days_per_well", "Drilling days per well", "days", "low", 1, "Drilling"),
    ("metres_per_day", "Metres per drilling day", "m/day", "high", 0, "Drilling"),
    ("td_m", "Measured depth", "m", None, 0, "Drilling"),
    ("treated_m", "Treated length", "m", None, 0, "Completions"),
    ("frac_stages", "Frac stages", "stages", None, 0, "Completions"),
    ("stage_spacing", "Stage spacing", "m", None, 0, "Completions"),
    ("stages_per_day", "Stages per frac day", "stages/day", "high", 1, "Completions"),
    ("rr_to_frac", "Rig release to frac", "days", None, 0, "Completions"),
    ("boe_12_per_100m", "First-year production per 100 m", "boe", "high", 1, "Results"),
    ("boe_12", "First-year production", "boe", "high", 0, "Results"),
    ("water_per_boe_12", "First-year water per boe", "m³/boe", "low", 3, "Results"),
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
    m["well_name"] = m.wa_num.map(names)
    return m, forms, legal, groups


def _standing(percentile):
    """Ahead of the peers at P60 or above, behind at P40 or below, else in line (None without a percentile)."""
    if percentile is None:
        return None
    return "ahead" if percentile >= 60 else "behind" if percentile <= 40 else "in line"


def _pct(values, q):
    return float(np.percentile(values, q)) if len(values) else None


def _round(v, digits):
    return None if v is None or pd.isna(v) else (round(float(v)) if digits == 0 else round(float(v), digits))


def benchmark(codes, group_name, formation=None, field=None, first_year=None, last_year=None, names=False):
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
        formation = formations.index[0] if len(formations) else "5000"
    own_years = mine_all[mine_all.target_formation == formation].year.dropna()
    span = [int(own_years.min()), int(own_years.max())] if len(own_years) else None
    if first_year is None:  # from DEFAULT_FIRST_YEAR, never before its first spud year there or after its last
        first_year = DEFAULT_FIRST_YEAR if not span else max(span[0], min(DEFAULT_FIRST_YEAR, span[1]))
    first_year = int(first_year)
    last_year = int(last_year or (span[1] if span else date.today().year))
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
    label = {c: (c if names else f"Operator {k + 1}") for k, c in enumerate(order)}
    label[group_name] = group_name
    peers = peers.assign(company=company.map(label))

    stats, trend = {}, {}
    for key, _, _, better, digits, _ in METRICS:
        values = peers[["company", "year", key]].dropna()
        v = values[key].values
        peer = {"n": int(len(v)), **{f"p{q}": _round(_pct(v, q), digits) for q in (10, 25, 50, 75, 90)}}
        by = values.groupby("company")[key]
        listed = by.size()[lambda s: s >= MIN_WELLS].index
        ops = [[c, int(by.size()[c]), _round(by.quantile(0.25)[c], digits), _round(by.median()[c], digits),
                _round(by.quantile(0.75)[c], digits), c == group_name] for c in listed]
        ops.sort(key=lambda o: o[3], reverse=better == "high")
        target = {"n": 0, "median": None, "p25": None, "p75": None, "percentile": None, "rank": None, "ranked": None,
                  "standing": None}
        own = values[values.company == group_name][key]
        if len(own):
            med = float(own.median())
            # the share of peer wells it does better than, a level well counting half
            beaten = ((v > med).mean() if better == "low" else (v < med).mean()) + (v == med).mean() / 2
            percentile = int(round(100 * beaten)) if len(v) else None
            target.update(n=int(len(own)), median=_round(med, digits), p25=_round(own.quantile(0.25), digits),
                          p75=_round(own.quantile(0.75), digits), percentile=percentile,
                          standing=_standing(percentile) if better else None)
            if better and group_name in listed:
                target.update(rank=[o[0] for o in ops].index(group_name) + 1, ranked=len(ops))
        stats[key] = {"peer": peer, "target": target, "operators": ops}
        years = sorted(int(y) for y in values.year.unique())
        yearly = values.groupby("year")[key]
        own_yearly = values[values.company == group_name].groupby("year")[key].median()
        trend[key] = {"years": years, "peer": [_round(yearly.median()[y], digits) for y in years],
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
        "stats": stats, "trend": trend,
        "wells": {"fields": columns, "rows": rows},
    }
