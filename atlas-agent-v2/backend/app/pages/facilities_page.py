"""The Facilities page: every facility that produced (pages/industry.py), ranked by its latest month, and one facility's
production by product.

Each province uses its own latest month. A facility's latest = its boe in that month; MoM / YoY against the month before
and the same month a year earlier (None when that month had none); its trend = the 24 months ending there (None before
the data's first month); share = its part of the province choice's total (every type). Daily = a month's boe / its days
(avg boe/d), Monthly = the month's boe. The ranked board is built once per industry read (~1 s) and filtered per call;
a call returns the first `limit` rows of what matches, with how many match."""
import threading

import numpy as np
import pandas as pd

from ...core.months import days_in
from . import industry
from ...pipeline.step5_monthly import monthly as M

WINDOW = 24          # months in a row's trend
TYPE_ORDER = ["Thermal", "Bitumen", "Heavy", "Crude", "Gas", "Other"]  # the Operators page's asset types, in its order
LIMIT, MAX_LIMIT = 500, 2000
PRODUCTS = [("oil", "Oil", "oil_m3", M.BBL_PER_M3), ("condensate", "Condensate", "condensate_m3", M.BBL_PER_M3),
            ("gas", "Gas", "gas_e3m3", M.BOE_PER_10E3M3_GAS)]

_cache = {}
_links_cache = {}
_lock = threading.Lock()


def _month_number(month):
    """"2026-08" -> a count of months, so two months can be subtracted."""
    return int(month[:4]) * 12 + int(month[5:7]) - 1


def _month_text(number):
    return f"{number // 12:04d}-{number % 12 + 1:02d}"


def _pct(now, before):
    """The change from `before` to `now` in %, None when there was nothing before."""
    if before is None or not before > 0:
        return None
    return round((now - before) / before * 100, 1)


def _number(value, digits=1):
    """A JSON number (rounded), None for a missing one."""
    if value is None or pd.isna(value):
        return None
    return round(float(value), digits)


def _build(prod, facts):
    """One row per facility, ranked (largest latest month first), with its WINDOW months of boe and their days."""
    latest = prod.groupby("province").month.max().to_dict()
    first = prod.groupby("province").month.min().to_dict()
    # its last reported row: the operator shown (a facility has one operator a month)
    last_rows = prod.sort_values("month").drop_duplicates("facility_id", keep="last").set_index("facility_id")
    board = facts.copy()
    board["asset_type"] = board.asset_type.fillna("Other")
    board["operator"] = board.facility_id.map(last_rows.operator)
    board["operator_ba"] = board.facility_id.map(last_rows.operator_ba)
    board["last_month"] = board.facility_id.map(last_rows.month)
    board = board.reset_index(drop=True)
    at = pd.Series(np.arange(len(board)), index=board.facility_id)

    # the WINDOW months ending at each province's latest: column WINDOW - 1 = the latest
    end = board.province.map(lambda p: _month_number(latest[p])).to_numpy()
    start = board.province.map(lambda p: _month_number(first[p])).to_numpy()
    numbers = end[:, None] - (WINDOW - 1) + np.arange(WINDOW)[None, :]
    boe = np.zeros((len(board), WINDOW))
    boe[numbers < start[:, None]] = np.nan  # before the data begins: unknown, not zero
    ends = prod.province.map(lambda p: _month_number(latest[p])).to_numpy()
    rows_at = prod.month.map(_month_number).to_numpy() - ends + (WINDOW - 1)
    inside = rows_at >= 0
    boe[at[prod.facility_id[inside]].to_numpy(), rows_at[inside]] = prod.boe.to_numpy()[inside]
    days = np.vectorize(lambda n: days_in(_month_text(n)))(numbers)

    board["latest"] = np.nan_to_num(boe[:, -1])
    board["total"] = np.nansum(boe, axis=1)
    order = np.lexsort((-board.total.to_numpy(), -board.last_month.map(_month_number).to_numpy(),
                        -board.latest.to_numpy()))
    board = board.iloc[order].reset_index(drop=True)
    boe, days = boe[order], days[order]
    board["search"] = (board.label.fillna("") + " " + board.facility_id + " " + board.operator.fillna("") + " "
                       + board.area.fillna("")).str.lower()
    return {"source": prod, "board": board, "boe": boe, "days": days, "latest": latest}


def _data():
    prod, facts = industry.production(), industry.facilities()
    with _lock:
        if _cache.get("source") is not prod:
            built = _build(prod, facts)
            _cache.clear()
            _cache.update(built)
        return dict(_cache)


def _links():
    """industry.targets_by_code(), kept while the target list and the data stay the same (it reads the company groups,
    ~0.7 s: too slow for every call)."""
    from ...core import targets
    key = (repr(targets.load_target_operators()), id(_cache.get("source")))
    with _lock:
        if _links_cache.get("key") != key:
            _links_cache.clear()
            _links_cache.update(key=key, links=industry.targets_by_code())
        return _links_cache["links"]


def _in_unit(d, rate):
    """Every row's WINDOW months in the unit asked for: avg boe/d or boe/mo."""
    if rate == "month":
        return d["boe"]
    return d["boe"] / d["days"]


def _province_mask(board, province):
    if province and province != "All":
        return (board.province == province).to_numpy()
    return np.ones(len(board), dtype=bool)


def ranked(province="All", asset_type="", q="", rate="day", limit=LIMIT, operator=""):
    """The page's list: {latest: {province: month}, provinces, types, names, matched, figures, rows: [...]} (module
    docstring). operator = a company group's name (the site's chosen operator): only its facilities; names = the
    company groups operating the province's facilities."""
    from .groups import codes_of, names_of
    d = _data()
    board = d["board"]
    values = _in_unit(d, rate)
    now = np.nan_to_num(values[:, -1])
    out = {"rate": rate, "latest": {p: d["latest"][p] for p in sorted(d["latest"])}, "provinces": sorted(d["latest"])}
    scope = _province_mask(board, province)
    present = set(board.asset_type[scope])
    out["types"] = [t for t in TYPE_ORDER if t in present]
    out["names"] = names_of(set(board.operator_ba[scope].dropna()))
    total = float(now[scope].sum())
    if operator:
        scope = scope & board.operator_ba.isin(codes_of(operator)).to_numpy()
    if asset_type:
        scope = scope & (board.asset_type == asset_type).to_numpy()
    out["figures"] = _figures(board, now, scope)
    kept = scope
    words = (q or "").strip().lower()
    if words:
        kept = kept & board.search.str.contains(words, regex=False).to_numpy()
    picked = np.flatnonzero(kept)
    out["matched"] = int(len(picked))
    picked = picked[:max(1, min(int(limit or LIMIT), MAX_LIMIT))]
    links = _links()
    rows = []
    for i, r in zip(picked, board.iloc[picked].itertuples(index=False)):
        trend = values[i]
        share = None
        if total > 0:
            share = round(now[i] / total * 100, 2)
        rows.append({"id": r.facility_id, "label": r.label, "operator": r.operator, "target": links.get(r.operator_ba),
                     "type": r.asset_type, "subtype": r.subtype, "area": r.area, "province": r.province,
                     "wells": _wells(r.wells), "latest": _number(now[i]),
                     "mom": _pct(now[i], _number(trend[-2], 6)), "yoy": _pct(now[i], _number(trend[-13], 6)),
                     "share": share, "trend": [_number(v) for v in trend]})
    out["rows"] = rows
    return out


def _wells(value):
    if value is None or pd.isna(value):
        return None
    return int(value)


def _figures(board, now, scope):
    """Producing (latest month above zero), the total, the top facility and the top 10's share, over `scope`."""
    shown = np.flatnonzero(scope)
    total = float(now[shown].sum())
    figures = {"producing": int((now[shown] > 0).sum()), "total": round(total, 1), "top": None, "top10_share": None}
    if len(shown) and now[shown[0]] > 0:
        top = board.iloc[shown[0]]
        figures["top"] = {"id": top.facility_id, "label": top.label, "latest": _number(now[shown[0]])}
    if total > 0:
        figures["top10_share"] = round(float(now[shown[:10]].sum()) / total * 100, 1)
    return figures


def _place(facility_id):
    """(latitude, longitude) of a facility from the map's cache, (None, None) when it has none (or no cache)."""
    try:
        from . import map_data
        frame = map_data._data()["facilities"]
        hit = frame[frame.facility_id == facility_id]
        if hit.empty or pd.isna(hit.latitude.iloc[0]) or pd.isna(hit.longitude.iloc[0]):
            return None, None
        return round(float(hit.latitude.iloc[0]), 5), round(float(hit.longitude.iloc[0]), 5)
    except Exception as e:  # the page works without the map: no Show on map position
        print(f"[facilities] no map position for {facility_id}: {e}")
        return None, None


def facility(facility_id, rate="day"):
    """One facility: {facility: facts, months, series: [{key, label, values}] (boe per product, only those produced),
    figures, operators: [{operator, target, first, last}]}; None when it never produced."""
    d = _data()
    board = d["board"]
    hits = np.flatnonzero((board.facility_id == facility_id).to_numpy())
    if not len(hits):
        return None
    i = int(hits[0])
    r = board.iloc[i]
    prod = d["source"]
    own = prod[prod.facility_id == facility_id].sort_values("month")
    first = _month_number(own.month.iloc[0])
    months = [_month_text(n) for n in range(first, _month_number(d["latest"][r.province]) + 1)]
    days = np.array([days_in(m) for m in months], dtype=float)
    if rate == "month":
        days = np.ones(len(months))
    by_month = own.set_index("month").reindex(months).fillna(0.0)
    series = []
    for key, label, column, factor in PRODUCTS:
        values = by_month[column].to_numpy() * factor / days
        if (values > 0).any():
            series.append({"key": key, "label": label, "values": [round(float(v), 1) for v in values]})
    links = _links()
    lat, lon = _place(facility_id)
    facts = {"id": r.facility_id, "label": r.label, "province": r.province, "subtype": r.subtype, "type": r.asset_type,
             "area": r.area, "location": r.location, "wells": _wells(r.wells), "operator": r.operator,
             "target": links.get(r.operator_ba), "lat": lat, "lon": lon}

    values = _in_unit(d, rate)
    now = np.nan_to_num(values[:, -1])
    trend = values[i]
    in_province = _province_mask(board, r.province)
    producing = in_province & (now > 0)
    total = float(now[in_province].sum())
    figures = {"latest": _number(now[i]), "month": d["latest"][r.province], "mom": _pct(now[i], _number(trend[-2], 6)),
               "yoy": _pct(now[i], _number(trend[-13], 6)), "share": None, "rank": None, "of": int(producing.sum()),
               "water": round(float(by_month.water_m3.iloc[-1] / days[-1]), 1), "first": months[0]}
    if total > 0:
        figures["share"] = round(now[i] / total * 100, 2)
    if now[i] > 0:
        figures["rank"] = int(producing[:i].sum()) + 1  # the board is ranked: those before it in its province
    operators = []
    for (ba, name), part in own.groupby(["operator_ba", "operator"], sort=False):
        operators.append({"operator": name, "target": links.get(ba), "first": part.month.min(), "last": part.month.max()})
    operators.sort(key=lambda o: o["first"])
    return {"rate": rate, "facility": facts, "months": months, "series": series, "figures": figures,
            "operators": operators}


def warm():
    """Build the board once (after industry's read), so the page's first call is fast."""
    _data()
