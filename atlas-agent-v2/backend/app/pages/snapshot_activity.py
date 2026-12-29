"""The Snapshot page's activity lists (user, 2026-12-21: "track operators that have been declining, recently rising,
recent buyers, recent sellers and strong new wells"; design docs/superpowers/specs/2026-12-21-compare-snapshot-public-
design.md). Each looks at the chosen window (3, 6 or 12 months up to each province's latest month):

- movers: the window's rate against the same months a year earlier (seasonally fair), largest rise / fall;
- entrants / exits: a first producing month inside the window (after the data's first month); a last producing month
  in the window's span ending 3 months before the latest (quiet for at least 3 months since);
- flaring: flared + vented gas, the window against the same months a year earlier, largest increases;
- deals: moves that aren't internal in the window, by buying / selling company group;
- new wells: wells whose first producing month is in the window, with 3+ producing months, by avg boe/d over them;
- drilling, incidents, rights: wells spudded, releases reported in the window; mineral rights expiring within a year.
Each list comes whole, largest first: snapshot_page narrows it with the filters, then keeps TOP (new wells NEW_WELLS).
None is filled from a window the data can't cover (no data, no option)."""
import datetime
import re

import numpy as np
import pandas as pd
from sqlalchemy import select

from ...core.months import shift
from ...core.provinces import code_province
from ...db import company_links, mineral_rights, well_infrastructure

TOP = 5
NEW_WELLS = 10
NEW_WELLS_KEPT = 500     # the best new wells kept before the filters narrow them
MIN_PRODUCING_MONTHS = 3
QUIET_MONTHS = 3
EXPIRING_DAYS = 365
RIGHTS_SOURCES = ("ab_rights", "sk_rights", "bc_rights")
SHARE = re.compile(r"\s*\([\d.]+%\)\s*$")


def _months(first, last):
    out, m = [], first
    while m <= last:
        out.append(m)
        m = shift(m, 1)
    return out


def _pct(now, before):
    if before is None or before <= 0:
        return None
    return round(float(now / before - 1) * 100, 2)


def _window_rates(sums, column, scope, first, latest, window, rate, days_of):
    """Each operator's rate over the window and over the same months a year earlier, summed over the provinces in scope;
    None when a province's year-earlier months start before its data. rate "day": the months' total ÷ their days;
    "month": ÷ the months."""
    now_parts, old_parts = [], []
    for p in scope:
        recent = _months(shift(latest[p], 1 - window), latest[p])
        earlier = [shift(m, -12) for m in recent]
        if earlier[0] < first[p]:
            return None, None
        rows = sums[sums.province == p]
        for months, parts in ((recent, now_parts), (earlier, old_parts)):
            mine = rows[rows.month.isin(months)].groupby("operator")[column].sum()
            if rate == "day":
                parts.append(mine / sum(days_of(m) for m in months))
            else:
                parts.append(mine / len(months))
    now = pd.concat(now_parts).groupby(level=0).sum()
    old = pd.concat(old_parts).groupby(level=0).sum()
    return now, old


def movers(sums, scope, first, latest, window, rate, days_of):
    """(rising, declining): [{operator, latest, delta, change}] by the change in the window's rate."""
    now, old = _window_rates(sums, "boe", scope, first, latest, window, rate, days_of)
    if now is None:
        return [], []
    both = pd.DataFrame({"now": now, "old": old}).fillna(0.0)
    both["delta"] = both.now - both.old

    def row(name, r):
        return {"operator": name, "latest": round(float(r.now), 1), "delta": round(float(r.delta), 1),
                "change": _pct(r.now, r.old)}
    up = both[both.delta > 0].sort_values("delta", ascending=False)
    down = both[both.delta < 0].sort_values("delta")
    return [row(n, r) for n, r in up.iterrows()], [row(n, r) for n, r in down.iterrows()]


def flaring(sums, scope, first, latest, window, days_of):
    """[{operator, latest, delta, change}]: the largest increases in flared + vented gas (10³m³ a month)."""
    if "flared_vented" not in sums.columns:
        return []
    now, old = _window_rates(sums, "flared_vented", scope, first, latest, window, "month", days_of)
    if now is None:
        return []
    both = pd.DataFrame({"now": now, "old": old}).fillna(0.0)
    both["delta"] = both.now - both.old
    up = both[both.delta > 0].sort_values("delta", ascending=False)
    return [{"operator": n, "latest": round(float(r.now), 1), "delta": round(float(r.delta), 1),
             "change": _pct(r.now, r.old)} for n, r in up.iterrows()]


def entrants_exits(sums, scope, latest, window):
    """(entrants, exits): [{operator, month, boe}] (the first / last producing month and its boe), largest first."""
    rows = sums[sums.province.isin(scope) & (sums.boe > 0)]
    if rows.empty:
        return [], []
    end = max(latest[p] for p in scope)
    data_first = rows.month.min()
    span = rows.groupby("operator").month.agg(["min", "max"])
    at = rows.groupby(["operator", "month"]).boe.sum()
    start = shift(end, 1 - window)
    new = span[(span["min"] >= start) & (span["min"] > data_first)]
    gone = span[(span["max"] >= shift(end, -window - QUIET_MONTHS + 1)) & (span["max"] <= shift(end, -QUIET_MONTHS))]

    def listed(frame, column):
        out = [{"operator": n, "month": r[column], "boe": round(float(at[(n, r[column])]), 1)} for n, r in frame.iterrows()]
        return sorted(out, key=lambda x: -x["boe"])
    return listed(new, "min"), listed(gone, "max")


def _side(r, prefix):
    """A move's side as its company group, else its filed name, else its code."""
    for column in (f"{prefix}_group", f"{prefix}_name", f"{prefix}_ba"):
        value = r.get(column)
        if isinstance(value, str) and value:
            return value
    return None


def deals(moves, scope, end, window):
    """(buyers, sellers): [{operator, facilities, moves, boe_d}] over the window's moves that aren't internal (boe_d:
    the production moved, as the Transfers page measures it, where known)."""
    if moves is None or not len(moves):
        return [], []
    m = moves[(moves.kind != "internal") & moves.province.isin(scope) & (moves.month >= shift(end, 1 - window))]
    if not len(m):
        return [], []
    out = []
    for prefix in ("to", "from"):
        totals = {}
        for r in m.to_dict("records"):
            name = _side(r, prefix)
            row = totals.setdefault(name, {"operator": name, "facilities": 0, "moves": 0, "boe_d": None})
            row["facilities"] += int(r["facilities"])
            row["moves"] += 1
            rate = r.get("boe_d_before")
            if isinstance(rate, (int, float)) and not pd.isna(rate):
                row["boe_d"] = round((row["boe_d"] or 0.0) + float(rate), 1)  # None: no move's production known
        out.append(sorted(totals.values(), key=lambda x: (-x["facilities"], -(x["boe_d"] or 0.0))))
    return out[0], out[1]


def new_wells(d, scope, window, group_of_code, names):
    """[{id, label, operator, province, first, months, boe_d}]: from the map cache (pages/map_data.py: wells, their
    monthly boe matrix), the best NEW_WELLS wells first producing inside the window, MIN_PRODUCING_MONTHS+ months."""
    wells, months, days = d["wells"], list(d["months"]), np.asarray(d["days"], dtype=float)
    if d.get("latest") not in months:
        return []
    last = months.index(d["latest"])
    start = last - window + 1
    keep = np.flatnonzero(np.isin(wells.province.values, scope) & (wells.prow.values >= 0))
    if not len(keep) or start <= 0:
        return []
    matrix = np.asarray(d["matrix"][np.sort(wells.prow.values[keep])])[:, :last + 1]
    order = np.argsort(wells.prow.values[keep])
    keep = keep[order]
    producing = matrix > 0
    any_production = producing.any(axis=1)
    first = np.where(any_production, producing.argmax(axis=1), -1)
    count = producing.sum(axis=1)
    picked = (first >= start) & (count >= MIN_PRODUCING_MONTHS)
    if not picked.any():
        return []
    total = (matrix * producing).sum(axis=1)
    day_count = (producing * days[:last + 1]).sum(axis=1)
    rate = np.divide(total, day_count, out=np.zeros_like(total), where=day_count > 0)
    best = np.flatnonzero(picked)[np.argsort(-rate[picked])][:NEW_WELLS_KEPT]
    out = []
    for k in best:
        w = wells.iloc[keep[k]]
        code = w.operator
        out.append({"id": w.id, "label": w.label, "operator": group_of_code.get(code) or names.get(code) or code,
                    "province": w.province, "first": months[int(first[k])], "months": int(count[k]),
                    "boe_d": round(float(rate[k]), 1)})
    return out


def drilling(conn, scope, start_month, end_month, group_of_code):
    """[{operator, wells}]: wells spudded in the window's months, by the licensee's company group. A well = a bore
    (its well events, the last character of well_id, counted once), as the monthly tables count spuds."""
    w = well_infrastructure.c
    rows = pd.read_sql(select(w.well_id, w.licensee_ba, w.province)
                       .where(w.spud_date >= f"{start_month}-01", w.spud_date < f"{shift(end_month, 1)}-01"), conn)
    rows = rows[rows.province.isin(scope)]
    rows = rows.assign(bore=rows.well_id.str[:-1]).drop_duplicates("bore")
    if rows.empty:
        return []
    counts = rows.licensee_ba.map(lambda c: group_of_code.get(c) or c).value_counts()
    return [{"operator": n, "wells": int(v)} for n, v in counts.items()]


def incidents(log, scope, start_month, end_month):
    """[{operator, incidents}]: releases since the window's first month (the Incidents page's log), by company group."""
    f = log["fields"]
    at_date, at_code, at_group, at_name = (f.index("incident_date"), f.index("ba_code"), f.index("group_name"),
                                           f.index("licensee_name"))
    start, stop = f"{start_month}-01", f"{shift(end_month, 1)}-01"
    counts = {}
    for r in log["rows"]:
        if not r[at_date] or r[at_date] < start or r[at_date] >= stop or code_province(r[at_code]) not in scope:
            continue
        name = r[at_group] or r[at_name] or r[at_code]
        counts[name] = counts.get(name, 0) + 1
    best = sorted(counts.items(), key=lambda kv: -kv[1])
    return [{"operator": n, "incidents": v} for n, v in best]


def rights_expiring(conn, scope, group_of_code):
    """[{operator, tracts, hectares}]: mineral rights expiring within EXPIRING_DAYS, by each linked holder's group."""
    links = pd.read_sql(select(company_links.c.published_name, company_links.c.ba_code)
                        .where(company_links.c.source.in_(RIGHTS_SOURCES), company_links.c.ba_code.isnot(None)), conn)
    code_of = dict(zip(links.published_name, links.ba_code))
    today = datetime.date.today()
    r = mineral_rights.c
    rows = pd.read_sql(select(r.province, r.holder, r.hectares)
                       .where(r.expiry >= today.isoformat(),
                              r.expiry <= (today + datetime.timedelta(days=EXPIRING_DAYS)).isoformat()), conn)
    totals = {}
    for province, holder, hectares in rows.itertuples(index=False):
        if province not in scope:
            continue
        groups = set()
        for part in str(holder or "").split(";"):
            code = code_of.get(SHARE.sub("", part).strip())
            if code:
                groups.add(group_of_code.get(code) or code)
        for g in groups:
            row = totals.setdefault(g, {"operator": g, "tracts": 0, "hectares": 0.0})
            row["tracts"] += 1
            if not pd.isna(hectares):  # a blank is NaN here (`NaN or 0` is NaN, which JSON can't carry)
                row["hectares"] += float(hectares)
    best = sorted(totals.values(), key=lambda x: -x["hectares"])
    for row in best:
        row["hectares"] = round(row["hectares"], 1)
    return best
