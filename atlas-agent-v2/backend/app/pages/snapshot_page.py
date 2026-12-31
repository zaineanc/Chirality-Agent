"""The Snapshot page (GET /industry/snapshot): the whole industry at a glance, from every operator's production by
facility and month (pages/industry.py), for every province or one, as a daily or monthly rate.

- Each province uses its own latest month (they can lag one another); "All" adds the provinces up, each at its own
  latest month (and its own month before / a year before for MoM / YoY).
- Daily = a month's boe / its days ("avg boe/d"); Monthly = the month's boe ("boe/mo"). All adds each province's rate.
- A MoM / YoY needs its earlier month inside the data (else None).
- Activity (pages/snapshot_activity.py, 2026-12-21): rising / declining, buyers / sellers, new wells, drilling,
  entrants / exits, flaring, incidents and rights over the chosen window (3, 6 or 12 months).
- Filters: size (by the latest month's avg boe/d), kind (public / private: core/public_companies.py) and operator (a
  company group's exact name, the page's picker) narrow the operator lists only; the figures and the production chart
  stay industry-wide (user's choice). `names` = every operator in the lists the size and kind leave (the picker's).
- Operators are company groups (industry.production().operator); `target` is the target list's name when any code of
  the group is on it (industry.targets_by_code()), so the page links only those to the Operators page.
- Transfers: the Transfers page's moves (acquisitions), internal ones left out, from the last TRANSFER_MONTHS months,
  deals (DEAL_FACILITIES+ facilities) first, then the newest.
- Land sales: the next Offered sales per province (land_sale_parcels), parcels and hectares per sale date.

The province x month x operator sums are made once per production frame (one data build); a request's answer is kept
per (province, rate, window) for the same frame (< 0.1 s warm); the filters apply to a kept answer."""
import datetime
import threading

import pandas as pd
from sqlalchemy import func, select

from ...core import public_companies
from ...core.months import days_in, shift
from ...db import company_summary, land_sale_parcels
from ...pipeline.step4_summaries.transfers import DEAL_FACILITIES
from ...pipeline.step5_monthly import monthly as M
from . import industry
from . import snapshot_activity as A

PROVINCE_ORDER = ["AB", "SK", "BC"]
RATES = {"day": "avg boe/d", "month": "boe/mo"}
CHART_MONTHS = 24
TOP_OPERATORS = 10
WINDOWS = (3, 6, 12)
# Size by the latest month's avg boe/d: Large >= 10,000, Mid 1,000-10,000, Small < 1,000
SIZES = {"all": (0, float("inf")), "large": (10_000, float("inf")), "mid": (1_000, 10_000), "small": (0, 1_000)}
KINDS = ("all", "public", "private")
TRANSFER_MONTHS = 3     # the latest transfers: moves from the last 3 months of the data
TRANSFERS_SHOWN = 8
SALES_PER_PROVINCE = 3

_cache = {}
_lock = threading.Lock()


def _pct(now, before):
    """The change in %, or None without a base to compare with."""
    if before is None or now is None or before <= 0:
        return None
    return round(float(now / before - 1) * 100, 2)


def _round(v):
    if v is None:
        return None
    return round(float(v), 1)


def _base(frame, flares):
    """The production summed per province x month x operator, each province's first and latest month, each
    operator's BA codes, and the flared + vented gas per province x month x operator (producing facilities' and
    `flares`: the sites that flare and produce nothing)."""
    sums = frame.groupby(["province", "month", "operator"], sort=False)[["boe"]].sum().reset_index()
    parts = []
    for part in (frame, flares):
        if len(part) and "flared_e3m3" in part.columns:
            parts.append(part.assign(flared_vented=part.flared_e3m3 + part.vented_e3m3)
                         [["province", "month", "operator", "flared_vented"]])
    flare_sums = pd.DataFrame(columns=["province", "month", "operator", "flared_vented"])
    if parts:
        flare_sums = pd.concat(parts).groupby(["province", "month", "operator"], sort=False).flared_vented.sum() \
            .reset_index()
    codes = frame[["operator", "operator_ba"]].drop_duplicates()
    first = frame.groupby("province").month.min().to_dict()
    latest = frame.groupby("province").month.max().to_dict()
    provinces = [p for p in PROVINCE_ORDER if p in latest] + sorted(p for p in latest if p not in PROVINCE_ORDER)
    return {"sums": sums, "codes": codes, "first": first, "latest": latest, "provinces": provinces,
            "flare_sums": flare_sums}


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
    m = m.sort_values(["deal", "month", "facilities"], ascending=False)  # all of them: the filters narrow, then cut
    out = []
    for r in m.itertuples(index=False):
        out.append({"month": r.month, "province": r.province, "kind": r.kind,
                    "seller": _who(r.from_group, r.from_name, r.from_ba), "seller_target": targets.get(r.from_ba),
                    "buyer": _who(r.to_group, r.to_name, r.to_ba), "buyer_target": targets.get(r.to_ba),
                    "facilities": int(r.facilities), "deal": bool(r.deal)})
    return out


def _compute(base, province, rate, window, targets):
    scope = base["provinces"]
    if province != "All":
        scope = [province]
    first, latest = base["first"], base["latest"]
    sums = base["sums"]
    sums = sums[sums.province.isin(scope)].copy()
    if rate == "day":
        days = {m: days_in(m) for m in sums.month.unique()}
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

    # every operator by its latest value, each with its months for a sparkline (the filters keep the first
    # TOP_OPERATORS of those they leave)
    names = _targets_of_operators(base["codes"], targets)
    grand = total(now) or 0.0
    ranked = list(now[now > 0].sort_values(ascending=False).index)
    per_month = chart[chart.operator.isin(ranked)].groupby(["operator", "month"]).v.sum()
    top = []
    for name in ranked:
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

    # the activity over the window (pages/snapshot_activity.py)
    rising, declining = A.movers(base["sums"], scope, first, latest, window, rate, days_in)
    for row in rising + declining:
        row["target"] = names.get(row["operator"])
    entrants, exits = A.entrants_exits(base["sums"], scope, latest, window)
    buyers, sellers = A.deals(_transfer_moves(), scope, end, window)
    # each operator's latest-month avg boe/d, whatever the rate: the Size filter's measure
    size = {}
    for p in scope:
        rows = base["sums"][(base["sums"].province == p) & (base["sums"].month == latest[p])]
        for name, boe in rows.groupby("operator").boe.sum().items():
            size[name] = size.get(name, 0.0) + boe / days_in(latest[p])
    return {"province": province, "rate": rate, "unit": RATES[rate], "window": window, "provinces": base["provinces"],
            "latest": {p: latest[p] for p in scope}, "figures": figures, "months": months, "series": series,
            "top": top, "rising": rising, "declining": declining, "buyers": buyers, "sellers": sellers,
            "entrants": entrants, "exits": exits,
            "flaring": A.flaring(base["flare_sums"], scope, first, latest, window, days_in),
            "transfers": _transfers(_transfer_moves(), scope, targets), "_size": size,
            **_extras(scope, window, end)}


def _extras(scope, window, end):
    """The lists read from other stores than production: new wells (the map cache), drilling, incidents and rights
    (the database). Each empty when its store isn't there yet (a fresh build)."""
    from .incident_log import _full_log, _group_names
    from . import map_data
    start = shift(end, 1 - window)
    out = {"new_wells": [], "drilling": [], "incidents": [], "rights": []}
    with M.get_engine().connect() as conn:
        groups = _group_names(conn)
        out["drilling"] = A.drilling(conn, scope, start, end, groups)
        out["rights"] = A.rights_expiring(conn, scope, groups)
    out["incidents"] = A.incidents(_full_log(), scope, start, end)
    try:
        d = map_data._data()
    except Exception as e:  # no map cache yet: no new wells to show
        print(f"[snapshot] New wells left out: {e}")
        return out
    names = {c: v[0] for c, v in d["operators"].items()}
    out["new_wells"] = A.new_wells(d, scope, window, groups, names)
    return out


def _public_names():
    """The company groups whose own BA code is a confirmed listed company (core/public_companies.py)."""
    listed = public_companies.load()
    if not listed:
        return set()
    c = company_summary.c
    with M.get_engine().connect() as conn:
        rows = conn.execute(select(c.group_name).where(c.main_ba_code.in_(list(listed)))).all()
    return {name for (name,) in rows}


# the lists the filters narrow, and how many each keeps
LISTS = {"top": TOP_OPERATORS, "rising": A.TOP, "declining": A.TOP, "buyers": A.TOP, "sellers": A.TOP,
         "entrants": A.TOP, "exits": A.TOP, "flaring": A.TOP, "drilling": A.TOP, "incidents": A.TOP, "rights": A.TOP,
         "new_wells": A.NEW_WELLS}


def _narrowed(answer, size, kind, operator):
    """The answer with every operator list narrowed by size, kind and operator, then cut to its length (LISTS);
    transfers kept when either side matches. Figures, the chart and land sales untouched. Adds `names`: the operators
    the size and kind leave in any list (before the operator's narrowing), A-Z."""
    low, high = SIZES[size]
    public = set()
    if kind != "all":
        public = _public_names()
    sizes = answer["_size"]

    def fits(name):
        if not isinstance(name, str):
            return False
        if size != "all" and not low <= sizes.get(name, 0.0) < high:
            return False
        if kind == "public" and name not in public:
            return False
        if kind == "private" and name in public:
            return False
        return True

    def keep(name):
        if operator and name != operator:
            return False
        return fits(name)

    names = set()
    for key in LISTS:
        names.update(row["operator"] for row in answer[key] if fits(row["operator"]))
    for t in answer["transfers"]:
        names.update(n for n in (t["buyer"], t["seller"]) if fits(n))
    out = {k: v for k, v in answer.items() if k != "_size"}
    out["names"] = sorted(names)
    for key, length in LISTS.items():
        out[key] = [row for row in answer[key] if keep(row["operator"])][:length]
    moves = answer["transfers"]
    if size != "all" or kind != "all" or operator:
        moves = [t for t in moves if keep(t["buyer"]) or keep(t["seller"])]
    out["transfers"] = moves[:TRANSFERS_SHOWN]
    return out


def _empty(province, rate, window):
    out = {"province": province, "rate": rate, "unit": RATES[rate], "window": window, "provinces": [], "latest": {},
           "figures": [], "months": [], "series": [], "transfers": [], "land_sales": [], "names": []}
    for key in LISTS:
        out[key] = []
    return out


def snapshot(province="All", rate="day", window=12, size="all", kind="all", operator=""):
    """The page's data (see the module's docstring). Raises ValueError for an unknown rate, window, size or kind and
    LookupError for a province without data."""
    if rate not in RATES:
        raise ValueError(f"Unknown rate {rate!r}")
    if window not in WINDOWS:
        raise ValueError(f"Window must be one of {WINDOWS}")
    if size not in SIZES:
        raise ValueError(f"Unknown size {size!r}")
    if kind not in KINDS:
        raise ValueError(f"Unknown kind {kind!r}")
    frame = industry.production()
    with _lock:
        if _cache.get("frame") is not frame:
            _cache.clear()
            _cache.update(frame=frame, base=_base(frame, industry.flaring_only()), answers={})
        base = _cache["base"]
    if province != "All" and province not in base["latest"]:
        raise LookupError(f"No production for {province!r}")
    if base["sums"].empty:
        return _empty(province, rate, window)
    targets = industry.targets_by_code()
    key = (province, rate, window, tuple(sorted(targets.items())))
    answer = _cache["answers"].get(key)
    if answer is None:
        answer = _compute(base, province, rate, window, targets)
        _cache["answers"][key] = answer
    sales = _land_sales()
    if province != "All":
        sales = [s for s in sales if s["province"] == province]
    return {**_narrowed(answer, size, kind, operator or ""), "land_sales": sales}
