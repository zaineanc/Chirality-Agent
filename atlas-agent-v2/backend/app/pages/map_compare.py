"""Compare by producing month (Home's Compare panel with picked wells): each side's wells aligned on their
first producing month, as bands or lines, with BC drilling and completion figures placed against each other."""
import numpy as np
from sqlalchemy import select
from ...core.metrics import BBL_PER_M3
from ...db import bc_well_metrics
from .map_data import _lock, to_number, matrix_rows
from . import map_data as M  # get_engine / _data through the module: the tests patch them there


# ---- Compare by producing month (Home's Compare panel with picked wells) ----
ALIGN_MIN = 3      # wells a side needs for a band (fewer: each well is its own line) and a month to count in figures


LIST_MAX = 200     # wells listed per side (More details' table)


PICKS_MAX = 2000   # wells one area pick adds


ALIGN_MEASURES = ("boe", "liquids", "gas", "water")


def _bc_metrics(d):
    """BCER's per-well figures Compare uses ({WA number: (first producing month, reach m, frac stages)}), read once per
    map cache (kept in memory with it, never saved). Empty when the table isn't built yet."""
    with _lock:
        if "_bc_metrics" in d:
            return d["_bc_metrics"]
    c = bc_well_metrics.c
    try:
        with M.get_engine().connect() as conn:
            rows = conn.execute(select(c.wa_num, c.first_prod_month, c.reach_m, c.frac_stages)).all()
        found = {r[0]: (r[1] or None, to_number(r[2]), to_number(r[3])) for r in rows}
    except Exception:
        found = {}  # an older database without the benchmark tables: no BC starts, reach or stages
    with _lock:
        d["_bc_metrics"] = found
    return found


def _starts(d, chosen, metrics):
    """Each chosen well's first producing month as a column of the map's months, or -1 when it isn't known: no
    production, producing already in the data's first month (it may have started earlier), or BCER's first producing
    month is before the data starts. A BC well takes BCER's month when it's inside the data (a well back after a gap
    would otherwise look new)."""
    months, m = d["months"], d["matrix"]
    prow = chosen.prow.values
    start = np.full(len(chosen), -1, dtype=np.int64)
    has = prow >= 0
    if has.any() and months:
        producing = m[prow[has]] > 0
        first = np.where(producing.any(axis=1), producing.argmax(axis=1), -1)
        first[first == 0] = -1
        start[has] = first
    column = {mo: i for i, mo in enumerate(months)}
    for k, (province, well_id) in enumerate(zip(chosen.province.values, chosen.id.values)):
        if province != "BC" or prow[k] < 0:
            continue
        first_month = metrics.get(well_id, (None,))[0]
        if not first_month:
            continue
        if months and first_month < months[0]:
            start[k] = -1
        elif first_month in column:
            start[k] = column[first_month]
    return start


def _producing_columns(boe, start):
    """wells × months boe → each well's producing months in order from its start, as columns of the data (-1 past its
    last): month N is the well's Nth month with production, so downtime and shut-ins don't count as months (the usual
    way a type curve is built). Every well in `start` has a known start (≥ 0)."""
    n, total = boe.shape
    cols = np.full((n, total), -1, dtype=np.int64)
    for k in range(n):
        found = np.flatnonzero(boe[k, start[k]:] > 0) + start[k]
        cols[k, :len(found)] = found
    return cols


def _aligned(volumes, days, cols):
    """wells × months volumes → (rates per day, volumes, days) by producing month (`cols`, from _producing_columns),
    NaN past each well's last producing month."""
    n = volumes.shape[0]
    ok = cols >= 0
    idx = np.where(ok, cols, 0)
    vol = np.where(ok, volumes[np.arange(n)[:, None], idx], np.nan)
    dd = np.where(ok, days[idx], np.nan)
    return vol / dd, vol, dd


def _rounded(values, digits=1):
    """Numbers rounded for JSON, NaN as None."""
    out = []
    for v in values:
        if v != v:
            out.append(None)
        else:
            out.append(round(float(v), digits))
    return out


def _median(values):
    """(median, count) of the finite values; (None, 0) without any."""
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    if not len(values):
        return None, 0
    return float(np.median(values)), int(len(values))


def _place(value, others):
    """`value`'s percentile among `others` (ties counted half, as Benchmarks does), 0-100."""
    others = np.asarray(others, dtype=float)
    others = others[np.isfinite(others)]
    below = (others < value).sum() + 0.5 * (others == value).sum()
    return round(float(below / len(others) * 100))


def _bc_figure(metrics, chosen, k):
    """BCER's reach (k=1) or frac stages (k=2) for each chosen well; NaN outside BC or without it (BCER keeps 0 for a
    well it has no figure for)."""
    out = []
    for well_id, province in zip(chosen.id.values, chosen.province.values):
        value = None
        if province == "BC":
            value = metrics.get(well_id, (None, None, None))[k]
        if not value:
            value = None
        out.append(value)
    return np.array(out, dtype=float)


def _compare_group(d, chosen, metrics, last):
    """One side's wells by producing month: per measure the P10 / P50 / P90 rate per day and the wells behind each
    month (each well's own line when under ALIGN_MIN wells), each well's 3-month rate (boe/d over its first 3 months),
    12-month cumulative (boe, first 12) and rate in month `last` (a column; -1 = none), and the side's medians of them
    (BC reach and stages too)."""
    m, p, days, months = d["matrix"], d["products"], d["days"], d["months"]
    start = _starts(d, chosen, metrics)
    known = start >= 0
    producing = chosen.prow.values >= 0
    rows = chosen.prow.values[known]
    out = {"aligned_wells": int(known.sum()), "older": int((producing & ~known).sum())}
    volumes = {"boe": m, "liquids": (p["oil_m3"] + p["cond_m3"]) * BBL_PER_M3, "gas": p["gas_e3m3"], "water": p["water_m3"]}
    ip3 = np.full(len(chosen), np.nan)
    cum12 = np.full(len(chosen), np.nan)
    span = np.zeros(len(chosen), dtype=np.int64)
    if known.any():
        series = {}
        where = np.flatnonzero(known)
        cols = _producing_columns(m[rows], start[known])
        for key in ALIGN_MEASURES:
            rate, vol, dd = _aligned(volumes[key][rows].astype(np.float64), days, cols)
            series[key] = rate
            if key != "boe":
                continue
            months_known = np.isfinite(vol).sum(axis=1)
            span[known] = months_known
            three = months_known >= 3
            ip3[where[three]] = np.nansum(vol[three, :3], axis=1) / np.nansum(dd[three, :3], axis=1)
            twelve = months_known >= 12
            cum12[where[twelve]] = np.nansum(vol[twelve, :12], axis=1)
        count = np.isfinite(series["boe"]).sum(axis=0)
        length = int(np.flatnonzero(count)[-1] + 1)
        aligned = {"count": [int(c) for c in count[:length]]}
        for key in ALIGN_MEASURES:
            low, mid, high = np.nanpercentile(series[key][:, :length], [10, 50, 90], axis=0)
            digits = 1
            if key == "gas":
                digits = 2
            aligned[key] = {"p10": _rounded(low, digits), "p50": _rounded(mid, digits), "p90": _rounded(high, digits)}
        if known.sum() < ALIGN_MIN:
            picked = chosen[known]
            lines = []
            for k in range(len(picked)):
                line = {"id": picked.id.values[k], "label": picked.well_name.values[k] or picked.label.values[k]}
                for key in ALIGN_MEASURES:
                    line[key] = _rounded(series[key][k, :length], 2)
                lines.append(line)
            aligned["lines"] = lines
        out["aligned"] = aligned
    latest = np.full(len(chosen), np.nan)
    if last >= 0:
        latest[producing] = m[chosen.prow.values[producing], last] / days[last]
    reach, stages = _bc_figure(metrics, chosen, 1), _bc_figure(metrics, chosen, 2)
    figures = {}
    for name, values in (("ip3", ip3), ("cum12", cum12), ("reach", reach), ("stages", stages)):
        figures[name], figures[f"{name}_n"] = _median(values)
    figures["latest"], figures["latest_n"] = _median(latest[latest > 0])
    out["figures"] = figures
    if len(chosen) <= LIST_MAX:
        listed = []
        for k in range(len(chosen)):
            first = None
            if start[k] >= 0:
                first = months[start[k]]
            listed.append([chosen.id.values[k], chosen.well_name.values[k] or chosen.label.values[k], chosen.status.values[k],
                           first, int(span[k]), ip3[k], cum12[k], latest[k], reach[k], stages[k]])
        out["list"] = listed
    out["_ip3"], out["_cum12"] = ip3, cum12
    return out


def _single_place(groups, masks):
    """When one side is a single well: its percentile among the other side's wells, by 12-month cumulative when both
    have it (3+ wells on the other side), else by 3-month rate; None otherwise."""
    if len(groups) != 2:
        return None
    for side in (0, 1):
        if int(masks[side].sum()) != 1:
            continue
        other = groups[1 - side]
        for metric in ("cum12", "ip3"):
            mine, theirs = groups[side][f"_{metric}"][0], other[f"_{metric}"]
            if np.isfinite(mine) and np.isfinite(theirs).sum() >= ALIGN_MIN:
                return {"side": side, "metric": metric, "pctl": _place(mine, theirs), "of": int(np.isfinite(theirs).sum())}
    return None


def compare_wells(d, masks, scopes):
    """Compare by producing month for each side's wells (`masks` over the cached wells; scope "picked" or "all")."""
    metrics = _bc_metrics(d)
    w = d["wells"]
    # "latest" is the last month either side reported (BC's newest month can still be all zeros)
    last = -1
    rows = matrix_rows(d, np.logical_or.reduce(masks))
    if len(rows) and d["months"]:
        reported = np.flatnonzero(d["matrix"][rows].sum(axis=0) > 0)
        if len(reported):
            last = int(reported[-1])
    groups = [_compare_group(d, w[mask], metrics, last) for mask in masks]
    place = _single_place(groups, masks)
    latest_month = None
    if last >= 0:
        latest_month = d["months"][last]
    for g, scope in zip(groups, scopes):
        g.pop("_ip3")
        g.pop("_cum12")
        g["scope"] = scope
        g["figures"]["latest_month"] = latest_month
    return groups, place
