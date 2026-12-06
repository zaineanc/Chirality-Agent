"""The Snapshot page (GET /industry/snapshot): the whole industry at a glance, from every operator's production by
facility and month (pages/industry.py), for every province or one, as a daily or monthly rate.

- Each province uses its own latest month (they can lag one another); "All" adds the provinces up, each at its own
  latest month (and its own month before / a year before for MoM / YoY).
- Daily = a month's boe / its days ("avg boe/d"); Monthly = the month's boe ("boe/mo"). All adds each province's rate.
- A MoM / YoY needs its earlier month inside the data (else None); the movers need the year-ago month.
- Operators are company groups (industry.production().operator); `target` is the target list's name when any code of
  the group is on it (industry.targets_by_code()), so the page links only those to the Operators page.
- Transfers: the Transfers page's moves (acquisitions), internal ones left out, from the last TRANSFER_MONTHS months,
  deals (DEAL_FACILITIES+ facilities) first, then the newest.
- Land sales: the next Offered sales per province (land_sale_parcels), parcels and hectares per sale date.

The province x month x operator sums are made once per production frame (one data build); a request's answer is kept
per (province, rate) for the same frame (< 0.1 s warm)."""
import calendar
import datetime
import threading

import pandas as pd
from sqlalchemy import func, select

from ...db import land_sale_parcels
from ...pipeline.step4_summaries.transfers import DEAL_FACILITIES
from ...pipeline.step5_monthly import monthly as M
from . import industry

PROVINCE_ORDER = ["AB", "SK", "BC"]
RATES = {"day": "avg boe/d", "month": "boe/mo"}
CHART_MONTHS = 24
TOP_OPERATORS = 10
MOVERS = 5
TRANSFER_MONTHS = 3     # the latest transfers: moves from the last 3 months of the data
TRANSFERS_SHOWN = 8
SALES_PER_PROVINCE = 3

_cache = {}
_lock = threading.Lock()


def shift(month, k):
    """The month k months after `month` ("YYYY-MM"; k may be negative)."""
    y, m = divmod(int(month[:4]) * 12 + int(month[5:7]) - 1 + k, 12)
    return f"{y:04d}-{m + 1:02d}"


def _days(month):
    return calendar.monthrange(int(month[:4]), int(month[5:7]))[1]


def _pct(now, before):
    """The change in %, or None without a base to compare with."""
    if before is None or now is None or before <= 0:
        return None
    return round(float(now / before - 1) * 100, 2)


def _round(v):
    if v is None:
        return None
    return round(float(v), 1)


def _base(frame):
    """The production summed per province x month x operator, each province's first and latest month, and each
    operator's BA codes."""
    sums = frame.groupby(["province", "month", "operator"], sort=False).boe.sum().reset_index()
    codes = frame[["operator", "operator_ba"]].drop_duplicates()
    first = frame.groupby("province").month.min().to_dict()
    latest = frame.groupby("province").month.max().to_dict()
    provinces = [p for p in PROVINCE_ORDER if p in latest] + sorted(p for p in latest if p not in PROVINCE_ORDER)
    return {"sums": sums, "codes": codes, "first": first, "latest": latest, "provinces": provinces}


def _transfer_moves():
    """The Transfers page's moves (one row per month x seller x buyer), or an empty frame when there are none yet."""
    from . import acquisitions
    try:
        return acquisitions._data()["moves"]
    except Exception:  # no transfers in this database yet (a fresh build): the page shows none
        return pd.DataFrame()


def _land_sales():
    """The next Offered land sales (today or later): [{province, date, parcels, hectares}], up to SALES_PER_PROVINCE
    sale dates per province, by province then date."""
    t = land_sale_parcels.c
    today = datetime.date.today().isoformat()
    query = (select(t.province, t.sale_date, func.count().label("parcels"), func.sum(t.hectares).label("hectares"))
             .where((t.status == "Offered") & (t.sale_date >= today))
             .group_by(t.province, t.sale_date).order_by(t.province, t.sale_date))
    with M.get_engine().connect() as conn:
        rows = conn.execute(query).all()
    out, per = [], {}
    for r in rows:
        per[r.province] = per.get(r.province, 0) + 1
        if per[r.province] > SALES_PER_PROVINCE:
            continue
        out.append({"province": r.province, "date": r.sale_date, "parcels": int(r.parcels),
                    "hectares": round(float(r.hectares or 0), 1)})
    rank = {p: i for i, p in enumerate(PROVINCE_ORDER)}
    return sorted(out, key=lambda s: (rank.get(s["province"], len(rank)), s["date"]))


def _targets_of_operators(codes, targets):
    """{operator (group name): the target list's name} for the groups with a code on the list."""
    out = {}
    for operator, code in zip(codes.operator, codes.operator_ba):
        name = targets.get(code)
        if name and operator not in out:
            out[operator] = name
    return out


def _who(group, name, code):
    """A side of a move: its company group, else the name it filed under, else its code."""
    for value in (group, name, code):
        if isinstance(value, str) and value:
            return value
    return code


def _transfers(moves, scope, targets):
    if moves is None or not len(moves):
        return []
    m = moves[(moves.kind != "internal") & moves.province.isin(scope)]
    if not len(m):
        return []
    m = m[m.month >= shift(m.month.max(), 1 - TRANSFER_MONTHS)].copy()
    m["deal"] = m.facilities >= DEAL_FACILITIES
    m = m.sort_values(["deal", "month", "facilities"], ascending=False).head(TRANSFERS_SHOWN)
    out = []
    for r in m.itertuples(index=False):
        out.append({"month": r.month, "province": r.province, "kind": r.kind,
                    "seller": _who(r.from_group, r.from_name, r.from_ba), "seller_target": targets.get(r.from_ba),
                    "buyer": _who(r.to_group, r.to_name, r.to_ba), "buyer_target": targets.get(r.to_ba),
                    "facilities": int(r.facilities), "deal": bool(r.deal)})
    return out


def _compute(base, province, rate, targets):
    scope = base["provinces"]
    if province != "All":
        scope = [province]
    first, latest = base["first"], base["latest"]
    sums = base["sums"]
    sums = sums[sums.province.isin(scope)].copy()
    if rate == "day":
        days = {m: _days(m) for m in sums.month.unique()}
        sums["v"] = sums.boe / sums.month.map(days)
    else:
        sums["v"] = sums.boe

    def at(offset):
        """Each operator's value at each province's latest month + offset, summed over the scope's provinces; None
        when that month is before a province's data."""
        parts = []
        for p in scope:
            month = shift(latest[p], offset)
            if month < first[p]:
                return None
            parts.append(sums[(sums.province == p) & (sums.month == month)])
        rows = pd.concat(parts)
        return rows.groupby("operator").v.sum()

    now, before, year_ago = at(0), at(-1), at(-12)

    def total(series):
        if series is None:
            return None
        return float(series.sum())

    figures = []
    for p in scope:
        rows = sums[sums.province == p]
        value = rows[rows.month == latest[p]].v.sum()
        prev = rows[rows.month == shift(latest[p], -1)].v.sum()
        old = rows[rows.month == shift(latest[p], -12)].v.sum()
        mom, yoy = None, None
        if shift(latest[p], -1) >= first[p]:
            mom = _pct(value, prev)
        if shift(latest[p], -12) >= first[p]:
            yoy = _pct(value, old)
        reporting = rows[(rows.month == latest[p]) & (rows.boe > 0)].operator.nunique()
        figures.append({"province": p, "month": latest[p], "value": _round(value), "mom": mom, "yoy": yoy,
                        "operators": int(reporting)})
    if province == "All":
        reporting = set()
        for p in scope:
            rows = sums[(sums.province == p) & (sums.month == latest[p]) & (sums.boe > 0)]
            reporting.update(rows.operator)
        figures.insert(0, {"province": "All", "month": max(latest[p] for p in scope), "value": _round(total(now)),
                           "mom": _pct(total(now), total(before)), "yoy": _pct(total(now), total(year_ago)),
                           "operators": len(reporting)})

    # the chart's months: the last CHART_MONTHS up to the latest month, inside the data
    end = max(latest[p] for p in scope)
    start = max(shift(end, 1 - CHART_MONTHS), min(first[p] for p in scope))
    months = []
    month = start
    while month <= end:
        months.append(month)
        month = shift(month, 1)
    chart = sums[sums.month >= start]
    by_province = chart.groupby(["province", "month"]).v.sum()
    series = []
    for p in scope:
        values = []
        for month in months:
            if month > latest[p] or month < first[p]:
                values.append(None)  # nothing reported yet (or before its data): a gap, not zero
            else:
                values.append(_round(by_province.get((p, month), 0.0)))
        series.append({"province": p, "values": values})

    # top operators by their latest value, each with its months for a sparkline
    names = _targets_of_operators(base["codes"], targets)
    grand = total(now) or 0.0
    top_names = list(now.sort_values(ascending=False).head(TOP_OPERATORS).index)
    per_month = chart[chart.operator.isin(top_names)].groupby(["operator", "month"]).v.sum()
    top = []
    for name in top_names:
        value = float(now[name])
        share = 0.0
        if grand > 0:
            share = round(value / grand * 100, 2)
        mom, yoy = None, None
        if before is not None:
            mom = _pct(value, float(before.get(name, 0.0)))
        if year_ago is not None:
            yoy = _pct(value, float(year_ago.get(name, 0.0)))
        top.append({"operator": name, "target": names.get(name), "latest": _round(value), "share": share,
                    "mom": mom, "yoy": yoy, "values": [_round(per_month.get((name, m), 0.0)) for m in months]})

    # the largest changes over a year, by operator
    gains, declines = [], []
    if year_ago is not None:
        both = pd.DataFrame({"now": now, "old": year_ago}).fillna(0.0)
        both["delta"] = both.now - both.old

        def mover(name, r):
            return {"operator": name, "target": names.get(name), "latest": _round(r.now), "delta": _round(r.delta),
                    "yoy": _pct(r.now, r.old)}
        up = both[both.delta > 0].sort_values("delta", ascending=False).head(MOVERS)
        down = both[both.delta < 0].sort_values("delta").head(MOVERS)
        gains = [mover(name, r) for name, r in up.iterrows()]
        declines = [mover(name, r) for name, r in down.iterrows()]

    return {"province": province, "rate": rate, "unit": RATES[rate], "provinces": base["provinces"],
            "latest": {p: latest[p] for p in scope}, "figures": figures, "months": months, "series": series,
            "top": top, "gains": gains, "declines": declines,
            "transfers": _transfers(_transfer_moves(), scope, targets)}


def snapshot(province="All", rate="day"):
    """The page's data (see the module's docstring). Raises ValueError for an unknown rate and LookupError for a
    province without data."""
    if rate not in RATES:
        raise ValueError(f"Unknown rate {rate!r}")
    frame = industry.production()
    with _lock:
        if _cache.get("frame") is not frame:
            _cache.clear()
            _cache.update(frame=frame, base=_base(frame), answers={})
        base = _cache["base"]
    if province != "All" and province not in base["latest"]:
        raise LookupError(f"No production for {province!r}")
    if base["sums"].empty:
        return {"province": province, "rate": rate, "unit": RATES[rate], "provinces": [], "latest": {}, "figures": [],
                "months": [], "series": [], "top": [], "gains": [], "declines": [], "transfers": [],
                "land_sales": []}
    targets = industry.targets_by_code()
    key = (province, rate, tuple(sorted(targets.items())))
    answer = _cache["answers"].get(key)
    if answer is None:
        answer = _compute(base, province, rate, targets)
        _cache["answers"][key] = answer
    sales = _land_sales()
    if province != "All":
        sales = [s for s in sales if s["province"] == province]
    return {**answer, "land_sales": sales}
