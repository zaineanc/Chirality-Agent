import calendar
import threading
import numpy as np
import pandas as pd
from sqlalchemy import select
from ...db import volume_store as VS
from ...db import (get_engine, facility_operator_history, facility_volumes, facility_transfers, loads,
                 volume_facilities)
from ...core.metrics import BBL_PER_M3, BOE_PER_10E3M3_GAS
from ...core.provinces import code_province
from .incident_log import _group_names
from ...pipeline.step4_summaries.transfers import DEAL_FACILITIES

# The Acquisitions page: every operator move from the gold table `facility_transfers` (month × seller × buyer, with its
# kind), and for the moves inside the volume data, how the moved facilities produced in the WINDOW months after the
# move against the WINDOW months before, next to how facilities of the same subtype and province that didn't change
# hands did over the same months (the decline baseline: "typical change"; "vs typical" = actual ÷ expected − 1).
# Read-only; no heavy imports. Computed once per data build (key = the transfers' loads time).
#
# Production = each facility's reported PROD oil + condensate (bbl) + gas (6 Mcf = 1 boe), Petrinex facility totals
# (`facility_volumes`, 2022-01 onward). The move's own month is left out of both windows. A facility's production can
# also move for reasons the data can't show (wells tied in or out, a new reporting facility after the deal), so a
# change is read for many facilities together, not for one.
WINDOW = 6
MIN_BASELINE = 20  # facilities a province × subtype needs for its own baseline (else the province's)

_cache = {}
_lock = threading.Lock()  # one computation at a time: a second request waits for it


def _shift(month, k):
    y, m = int(month[:4]), int(month[5:7]) - 1 + k
    return f"{y + m // 12:04d}-{m % 12 + 1:02d}"


def _days(months):
    return sum(calendar.monthrange(int(m[:4]), int(m[5:7]))[1] for m in months)


def _facility_moves(conn):
    """Every facility's operator changes: facility, province, subtype, name, month, from_ba, to_ba."""
    h = facility_operator_history.c
    rows = pd.read_sql(select(h.facility_id, h.province, h.facility_subtype_desc, h.facility_name, h.operator_ba,
                              h.start_month), conn).sort_values(["facility_id", "start_month"])
    rows["from_ba"] = rows.groupby("facility_id").operator_ba.shift()
    moves = rows[rows.from_ba.notna() & (rows.from_ba != rows.operator_ba)]
    return moves.rename(columns={"start_month": "month", "operator_ba": "to_ba", "facility_subtype_desc": "subtype"})


def _production(conn):
    """Monthly production in boe: a facilities × months frame (0 where nothing was reported)."""
    factor = {"OIL": BBL_PER_M3, "COND": BBL_PER_M3, "GAS": BOE_PER_10E3M3_GAS}
    # The rows as stored (~2M), summed here, read through the volume store
    df = VS.read(conn, facility_volumes, ["facility_id", "production_month", "product_id", "volume"],
                 {"activity_id": "PROD", "product_id": list(factor)})
    df["boe"] = df.volume * df.product_id.map(factor)
    return df.groupby(["facility_id", "production_month"]).boe.sum().unstack(fill_value=0.0)


def _compute(conn):
    t = facility_transfers.c
    transfers = pd.read_sql(select(t.month, t.from_ba, t.from_name, t.to_ba, t.to_name, t.facilities, t.facility_types,
                                   t.kind), conn)
    moves = _facility_moves(conn)
    prod = _production(conn)
    vf = volume_facilities.c
    subtype = dict(conn.execute(select(vf.facility_id, vf.subtype_desc)).all())
    months = list(prod.columns)
    first, last, n = months[0], months[-1], len(months)
    col = {m: i for i, m in enumerate(months)}
    row = {f: i for i, f in enumerate(prod.index)}
    # Running totals per facility: production over any run of months is a difference of two columns
    run = np.concatenate([np.zeros((len(prod), 1)), np.cumsum(prod.to_numpy(), axis=1)], axis=1)
    moved = np.zeros((len(prod), n))
    for f, m in zip(moves.facility_id, moves.month):
        if f in row and m in col:
            moved[row[f], col[m]] = 1
    moved_run = np.concatenate([np.zeros((len(prod), 1)), np.cumsum(moved, axis=1)], axis=1)
    province = np.array([f[:2] for f in prod.index])
    kind_of = np.array([subtype.get(f) or "?" for f in prod.index])

    # The baseline per move month: facilities that didn't change operator within WINDOW months of it, their production
    # after ÷ before per province × subtype (fewer than MIN_BASELINE facilities: the province's), only those that
    # produced before
    inside = moves[(moves.month >= _shift(first, WINDOW)) & (moves.month <= _shift(last, -WINDOW))].copy()
    ratios = {}
    for m in sorted(inside.month.unique()):
        c = col[m]
        near = moved_run[:, min(n, c + WINDOW + 1)] - moved_run[:, max(0, c - WINDOW)]
        b, a = run[:, c] - run[:, c - WINDOW], run[:, c + 1 + WINDOW] - run[:, c + 1]
        keep = (near == 0) & (b > 0)
        df = pd.DataFrame({"p": province[keep], "s": kind_of[keep], "b": b[keep], "a": a[keep]})
        by_p = df.groupby("p")[["a", "b"]].sum()
        by_s = df.groupby(["p", "s"]).agg(a=("a", "sum"), b=("b", "sum"), n=("a", "size"))
        ratios[m] = ({p: r.a / r.b for p, r in by_p.iterrows()},
                     {k: r.a / r.b for k, r in by_s.iterrows() if r.n >= MIN_BASELINE})

    # Each facility move inside the data: production before, after and expected (before × its baseline)
    b_list, a_list, e_list = [], [], []
    for f, m in zip(inside.facility_id, inside.month):
        r = row.get(f)
        if r is None:
            b_list.append(0.0), a_list.append(0.0), e_list.append(0.0)
            continue
        c = col[m]
        b, a = run[r, c] - run[r, c - WINDOW], run[r, c + 1 + WINDOW] - run[r, c + 1]
        by_p, by_s = ratios[m]
        b_list.append(b), a_list.append(a), e_list.append(b * by_s.get((f[:2], kind_of[r]), by_p.get(f[:2], 1.0)))
    inside["before"], inside["after"], inside["expected"] = b_list, a_list, e_list

    # Per move (month × seller × buyer): totals over its facilities
    key = ["month", "from_ba", "to_ba"]
    inside["producing"] = (inside.before > 0).astype(int)
    per = inside.groupby(key).agg(producing=("producing", "sum"), before=("before", "sum"), after=("after", "sum"),
                                  expected=("expected", "sum"), province=("province", "first")).reset_index()
    per["days_before"] = [_days([_shift(m, -k) for k in range(1, WINDOW + 1)]) for m in per.month]
    per["days_after"] = [_days([_shift(m, k) for k in range(1, WINDOW + 1)]) for m in per.month]
    out = transfers.merge(per, on=key, how="left")
    out["province"] = out.province.fillna(out.from_ba.map(code_province))
    has = out.before > 0
    out["boe_d_before"] = np.where(has, out.before / out.days_before, np.nan)
    out["boe_d_after"] = np.where(has, out.after / out.days_after, np.nan)
    out["change"] = np.where(has, (out.after / out.before - 1) * 100, np.nan)
    out["typical_change"] = np.where(has, (out.expected / out.before - 1) * 100, np.nan)
    out["vs_typical"] = np.where(has & (out.expected > 0), (out.after / out.expected - 1) * 100, np.nan)
    groups = _group_names(conn)
    out["from_group"] = out.from_ba.map(groups)
    out["to_group"] = out.to_ba.map(groups)
    out = out.sort_values(["month", "facilities"]).reset_index(drop=True)
    return {"moves": out, "range": {"first": first, "last": last, "window": WINDOW,
                                    "compared_from": _shift(first, WINDOW), "compared_to": _shift(last, -WINDOW)}}


def _data():
    with _lock, get_engine().connect() as conn:
        key = conn.execute(select(loads.c.loaded_at).where(loads.c.source == "facility_transfers")).scalar()
        if _cache.get("key") != key or "data" not in _cache:
            _cache.clear()
            _cache.update(key=key, data=_compute(conn))
    return _cache["data"]


MOVE_FIELDS = ["month", "province", "kind", "from_ba", "from_name", "from_group", "to_ba", "to_name", "to_group",
               "facilities", "facility_types", "producing", "boe_d_before", "boe_d_after", "change", "typical_change",
               "vs_typical"]
BUYER_FIELDS = ["buyer", "moves", "facilities", "producing", "boe_d_before", "boe_d_after", "change", "typical_change",
                "vs_typical", "first_month", "last_month"]


def _clean(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        return round(float(v), 2)
    return v


def _rows(df, fields):
    return {"fields": fields, "rows": [[_clean(v) for v in r] for r in df[fields].astype(object).values.tolist()]}


def buyers(moves):
    """Per buying company group (or code, outside our company links): the moves it made (not internal) with production
    before, how much it took on and how that production did after, against the baseline (each facility's expected
    production = its production before × its subtype's baseline for that month)."""
    m = moves[(moves.kind != "internal") & (moves.before > 0)].copy()
    if m.empty:
        return pd.DataFrame(columns=BUYER_FIELDS)
    m["buyer"] = m.to_group.fillna(m.to_name)
    g = m.groupby("buyer").agg(moves=("month", "size"), facilities=("facilities", "sum"), producing=("producing", "sum"),
                               before=("before", "sum"), after=("after", "sum"), expected=("expected", "sum"),
                               days_before=("days_before", "mean"), days_after=("days_after", "mean"),
                               first_month=("month", "min"), last_month=("month", "max")).reset_index()
    g["boe_d_before"] = g.before / g.days_before  # the production taken on, per day, in the WINDOW months before
    g["boe_d_after"] = g.after / g.days_after
    g["change"] = (g.after / g.before - 1) * 100
    g["typical_change"] = (g.expected / g.before - 1) * 100
    g["vs_typical"] = (g.after / g.expected - 1) * 100
    return g.sort_values("boe_d_before", ascending=False)


def _summary(moves, taken_on):
    """The page's figures: moves that aren't internal, deals (DEAL_FACILITIES+ facilities), facilities moved, mergers,
    the latest deal, and over `taken_on` (the compared moves whose production was taken on) production before and
    after against typical."""
    real = moves[moves.kind != "internal"]
    deals = real[real.facilities >= DEAL_FACILITIES]
    latest_deal = None
    if len(deals):
        latest_deal = deals.month.max()
    out = {"moves": len(real), "deals": len(deals), "facilities": int(real.facilities.sum()),
           "mergers": int((real.kind == "merger").sum()), "latest_deal": latest_deal}
    m = taken_on[(taken_on.kind != "internal") & (taken_on.before > 0)]
    if len(m):
        before, after, expected = m.before.sum(), m.after.sum(), m.expected.sum()
        out.update(compared=len(m), boe_d_before=_clean(before / m.days_before.mean()),
                   boe_d_after=_clean(after / m.days_after.mean()), change=_clean((after / before - 1) * 100),
                   typical_change=_clean((expected / before - 1) * 100), vs_typical=_clean((after / expected - 1) * 100))
    return out


def acquisitions(ba_codes=None):
    """{"moves", "buyers" (each {fields, rows}), "summary", "range"} for every operator move, or the moves of
    `ba_codes` (bought, sold or between them), with a "side" for each."""
    d = _data()
    moves = d["moves"]
    if ba_codes is not None:
        codes = set(ba_codes)
        bought, sold = moves.to_ba.isin(codes), moves.from_ba.isin(codes)
        moves = moves[bought | sold].copy()
        moves["side"] = np.where(moves.to_ba.isin(codes) & moves.from_ba.isin(codes), "Within the group",
                                 np.where(moves.to_ba.isin(codes), "Bought", "Sold"))
        fields = MOVE_FIELDS[:3] + ["side"] + MOVE_FIELDS[3:]
        taken_on = moves[moves.side != "Sold"]
    else:
        fields, taken_on = MOVE_FIELDS, moves
    return {"moves": _rows(moves, fields), "buyers": _rows(buyers(taken_on), BUYER_FIELDS),
            "summary": _summary(moves, taken_on), "range": d["range"]}
