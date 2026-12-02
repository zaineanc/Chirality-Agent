import calendar
import threading
import numpy as np
import pandas as pd
from sqlalchemy import select
from ...db import volume_store as VS
from ...db import (get_engine, facility_operator_history, facility_volumes, facility_transfers, loads,
                 volume_facilities, well_infrastructure, well_locations, facility_locations, ab_pipelines,
                 business_associates, bc_well_production, well_production)
# the stored Transfers tables, renamed: this module has functions called well_transfers / asset_transfers
from ...db import well_transfers as stored_wells, transfer_pipelines as stored_pipelines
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


# ---- a move's assets: the wells and pipelines behind its facilities, with their licences and locations ----
ASSET_LIMIT = 20_000  # wells or pipelines listed per move (a merger's thousands of facilities can tie to more)
IN_CHUNK = 900        # values per SQL IN (SQLite caps a statement's parameters)


def _side(ba, buyer, seller, groups):
    """Who holds a licence now, against the move: "Buyer" (the buyer's code or company group), "Seller", or "Other"."""
    if ba is None or ba != ba:
        return None
    for label, code in (("Buyer", buyer), ("Seller", seller)):
        if ba == code or (groups.get(ba) and groups.get(ba) == groups.get(code)):
            return label
    return "Other"


def _read_in(conn, query_of, values):
    """Rows of query_of(chunk) for every IN_CHUNK values, as one frame (empty without values)."""
    values = list(dict.fromkeys(v for v in values if v is not None and v == v))
    parts = [pd.read_sql(query_of(values[k:k + IN_CHUNK]), conn) for k in range(0, len(values), IN_CHUNK)]
    if not parts:
        return None
    return pd.concat(parts, ignore_index=True)


# ---- UWIs and each well's production around its move ----
# A well event's UWI: Alberta's and Saskatchewan's Petrinex well id is "ABWI" / "SKWI" + the 16-character UWI; BC's comes
# with BCER's production (one per WA number and event). The UWI's location is the well's bottom hole (its producing
# location), which differs from the surface location for directional and horizontal wells. Production is read per UWI
# (BC: per WA number and event) from well_production: the 12-month average before the move month and after it (avg boe/d:
# the window's boe over its calendar days; months a well didn't report count as zero), and the data's latest month.
WINDOW_MONTHS = 12
MIN_WINDOW_MONTHS = 3     # a window with fewer months inside the data (moves near its start or end) gives no figure
READ_CHUNK = 500_000


def _uwi_parts(raw):
    """(survey and exception, location, event) of a 16-character UWI, or None: DLS "100010100115W400" →
    ("100", "01-01-001-15W4", "00"); NTS (BC) "200C079J094A1100" → ("200", "C-079-J/094-A-11", "00")."""
    raw = str(raw or "").strip().upper()
    if len(raw) != 16:
        return None
    if raw[12] == "W" and raw[3:12].isdigit():
        return raw[:3], f"{raw[3:5]}-{raw[5:7]}-{raw[7:10]}-{raw[10:12]}W{raw[13]}", raw[14:16]
    if raw[0] == "2" and raw[4:7].isdigit() and raw[8:11].isdigit() and raw[12:14].isdigit():
        return raw[:3], f"{raw[3]}-{raw[4:7]}-{raw[7]}/{raw[8:11]}-{raw[11]}-{raw[12:14]}", raw[14:16]
    return None


def format_uwi(raw):
    """A UWI as it's written ("100/01-01-001-15W4/00"), or None."""
    parts = _uwi_parts(raw)
    if parts is None:
        return None
    return f"{parts[0]}/{parts[1]}/{parts[2]}"


def uwi_location(raw):
    """A UWI's location: the bottom hole ("01-01-001-15W4", "C-079-J/094-A-11"), or None."""
    parts = _uwi_parts(raw)
    if parts is None:
        return None
    return parts[1]


def _raw_uwi(well_id):
    """Petrinex's well id → its UWI ("ABWI100010100115W400" → "100010100115W400"); anything else as it is."""
    text = str(well_id or "")
    if text[:4] in ("ABWI", "SKWI"):
        return text[4:]
    return text or None


def _bc_events(conn):
    """BC's well events with a UWI (WA number, its production key "<WA>-<event>", the UWI), from BCER's production."""
    b = bc_well_production.c
    ev = pd.read_sql(select(b.wa_num, b.event, b.uwi).distinct(), conn).dropna(subset=["wa_num"])
    ev["prod_id"] = ev.wa_num + "-" + ev.event.fillna("00")
    return ev.drop_duplicates("prod_id").rename(columns={"wa_num": "licence_number", "uwi": "uwi_raw"})[
        ["licence_number", "prod_id", "uwi_raw"]]


def _with_events(wells, events):
    """Each well row once per well event: Alberta and Saskatchewan rows already are (their `well_id`); BC rows get one
    row per WA number's production event (a well that never produced keeps one row without a UWI)."""
    wells = wells.copy()
    bc = wells.province == "BC"
    other = wells[~bc].copy()
    other["prod_id"] = other.well_id
    other["uwi_raw"] = other.well_id.map(_raw_uwi)
    bc_rows = wells[bc].drop(columns=["well_id"], errors="ignore").merge(events, on="licence_number", how="left")
    return pd.concat([other, bc_rows], ignore_index=True).drop(columns=["well_id"], errors="ignore")


def production_windows(conn, keys):
    """For `keys` (columns prod_id, month: the move month "YYYY-MM"), in its order: boe_d_before, boe_d_after (the
    WINDOW_MONTHS months before / after the move month, avg boe/d) and boe_d_latest (the data's latest month). A well
    with no production at all gets none. Every production row is read once and placed with lookups and bincount (as
    map_data._production), so ~11 million rows take seconds."""
    out = pd.DataFrame({"boe_d_before": np.nan, "boe_d_after": np.nan, "boe_d_latest": np.nan}, index=keys.index)
    months = VS.months(conn, well_production)
    wanted = keys.prod_id.dropna().unique()
    if not months or not len(wanted):
        return out
    index = pd.Series(np.arange(len(wanted)), index=wanted)
    month_at = pd.Series(np.arange(len(months)), index=months)
    cells, weights = [], []
    chunks = VS.read(conn, well_production, ["well_id", "month", "oil_m3", "cond_m3", "gas_e3m3"], chunksize=READ_CHUNK)
    for chunk in chunks:
        r = chunk.well_id.map(index).to_numpy()
        c = chunk.month.map(month_at).to_numpy()
        keep = ~(np.isnan(r) | np.isnan(c))
        if not keep.any():
            continue
        values = ((chunk.oil_m3.fillna(0) + chunk.cond_m3.fillna(0)) * BBL_PER_M3
                  + chunk.gas_e3m3.fillna(0) * BOE_PER_10E3M3_GAS).to_numpy()
        cells.append(r[keep].astype(np.int64) * len(months) + c[keep].astype(np.int64))
        weights.append(values[keep])
    size = len(wanted) * len(months)
    boe = np.zeros(size)
    if cells:
        boe = np.bincount(np.concatenate(cells), weights=np.concatenate(weights), minlength=size)
    boe = boe.reshape(len(wanted), len(months))
    seen = np.zeros(len(wanted), bool)  # wells with any production row (none = not in the production data)
    seen[boe.any(axis=1)] = True
    days = np.array([calendar.monthrange(int(m[:4]), int(m[5:7]))[1] for m in months], float)
    cum = np.concatenate([np.zeros((len(wanted), 1)), boe.cumsum(axis=1)], axis=1)
    day_cum = np.concatenate([[0.0], days.cumsum()])
    has = keys.prod_id.isin(index.index).to_numpy()
    rows = index.reindex(keys.prod_id).fillna(0).astype(int).to_numpy()
    move = keys.month.astype(str).to_numpy()
    pos = np.searchsorted(np.array(months), move)            # the move month's place (or the next month's)
    in_data = (pos < len(months)) & (np.array(months + [""])[np.minimum(pos, len(months))] == move)
    n = len(months)

    def window(lo, hi):
        lo, hi = np.clip(lo, 0, n), np.clip(hi, 0, n)
        span = day_cum[hi] - day_cum[lo]
        total = cum[rows, hi] - cum[rows, lo]
        value = np.divide(total, span, out=np.full(len(rows), np.nan), where=span > 0)
        value[(hi - lo) < MIN_WINDOW_MONTHS] = np.nan
        return value

    after_lo = pos + in_data.astype(int)  # the month after the move (the move month itself is in neither window)
    ok = has & seen[rows]
    out["boe_d_before"] = np.where(ok, window(pos - WINDOW_MONTHS, pos), np.nan)
    out["boe_d_after"] = np.where(ok, window(after_lo, after_lo + WINDOW_MONTHS), np.nan)
    out["boe_d_latest"] = np.where(ok, boe[rows, -1] / days[-1], np.nan)
    return out.round(1)


def _add_uwi(rows):
    """`rows` (with uwi_raw) plus uwi and bh_location."""
    rows = rows.reset_index(drop=True)
    rows["uwi"] = rows.uwi_raw.map(format_uwi)
    rows["bh_location"] = rows.uwi_raw.map(uwi_location)
    return rows.drop(columns=["uwi_raw"])


def _add_uwi_and_production(conn, rows):
    """`rows` (with prod_id, uwi_raw, month) plus uwi, bh_location and the production windows."""
    rows = _add_uwi(rows)
    return pd.concat([rows, production_windows(conn, rows[["prod_id", "month"]])], axis=1)


WINDOW_FIELDS = ["boe_d_before", "boe_d_after", "boe_d_latest"]


def _move_windows(month, from_ba, to_ba, wells):
    """One move's wells plus their production windows, taken from the precomputed wells view (_well_transfers)."""
    rows, _ = _well_transfers()
    mine = rows[(rows.month == month) & (rows.from_ba == from_ba) & (rows.to_ba == to_ba)]
    mine = mine[["prod_id", *WINDOW_FIELDS]].drop_duplicates("prod_id")
    return wells.merge(mine, on="prod_id", how="left")


def _bc_wells_at(conn, moved_ids):
    """BC has no well-to-facility link: the wells at a moved facility's surface location (same normalized location),
    with the facility they sit with."""
    f, loc, w = facility_locations.c, well_locations.c, well_infrastructure.c
    sites = _read_in(conn, lambda ids: select(f.facility_id, f.location).where(f.facility_id.in_(ids) & (f.province == "BC")),
                     moved_ids)
    if sites is None or not len(sites.dropna()):
        return None
    sites = sites.dropna()
    near = _read_in(conn, lambda locs: select(loc.licence_number, loc.surface_location).where(
        (loc.province == "BC") & loc.surface_location.in_(locs)), sites.location)
    if near is None or not len(near):
        return None
    at = near.merge(sites, left_on="surface_location", right_on="location")[["licence_number", "facility_id"]]
    held = _read_in(conn, lambda lics: select(w.licence_number, w.licensee_ba, w.status_mode, w.status_fluid).where(
        (w.province == "BC") & w.licence_number.in_(lics)), at.licence_number).drop_duplicates("licence_number")
    return at.merge(held, on="licence_number", how="left").assign(province="BC")


def _bc_events_of(conn, wells):
    """_bc_events for the BC WA numbers in `wells` only (one move)."""
    b = bc_well_production.c
    was = list(wells.loc[wells.province == "BC", "licence_number"].dropna().unique())
    ev = _read_in(conn, lambda chunk: select(b.wa_num, b.event, b.uwi).distinct().where(b.wa_num.in_(chunk)), was)
    if ev is None or not len(ev):
        return pd.DataFrame(columns=["licence_number", "prod_id", "uwi_raw"])
    ev["prod_id"] = ev.wa_num + "-" + ev.event.fillna("00")
    return ev.drop_duplicates("prod_id").rename(columns={"wa_num": "licence_number", "uwi": "uwi_raw"})[
        ["licence_number", "prod_id", "uwi_raw"]]


def _move_frames(month, from_ba, to_ba):
    """(moved facilities, wells, pipelines, BA names) of one move as frames, each well and pipeline marked `side`
    (see move_assets); None when there's no such move."""
    w, loc, a = well_infrastructure.c, well_locations.c, ab_pipelines.c
    with get_engine().connect() as conn:
        moves = _facility_moves(conn)
        moved = moves[(moves.month == month) & (moves.from_ba == from_ba) & (moves.to_ba == to_ba)]
        if not len(moved):
            return None
        groups = _group_names(conn)
        names = dict(conn.execute(select(business_associates.c.ba_code, business_associates.c.legal_name)).all())
        ids = list(moved.facility_id)
        linked = _read_in(conn, lambda chunk: select(w.well_id, w.province, w.licence_number, w.linked_facility_id,
                                                     w.licensee_ba, w.status_mode, w.status_fluid)
                          .where(w.linked_facility_id.in_(chunk)), ids)
        frames = []
        if linked is not None and len(linked):
            frames.append(linked.rename(columns={"linked_facility_id": "facility_id"}))
        bc = _bc_wells_at(conn, ids)
        if bc is not None and len(bc):
            frames.append(bc)
        columns = ["well_id", "province", "licence_number", "facility_id", "licensee_ba", "status_mode", "status_fluid"]
        wells = pd.DataFrame(columns=columns)
        if frames:
            wells = pd.concat(frames, ignore_index=True).reindex(columns=columns)
        wells = _with_events(wells, _bc_events_of(conn, wells))
        wells = _add_uwi(wells.drop_duplicates(["province", "licence_number", "prod_id"]))
        places = _read_in(conn, lambda lics: select(loc.province, loc.licence_number, loc.well_name, loc.surface_location)
                          .where(loc.licence_number.in_(lics)), wells.licence_number)
        if places is None:
            places = pd.DataFrame(columns=["province", "licence_number", "well_name", "surface_location"])
        wells = wells.merge(places, on=["province", "licence_number"], how="left")
        sites = wells[wells.province == "AB"].surface_location
        pipes = _read_in(conn, lambda chunk: select(a.licence_line, a.from_location, a.to_location, a.substance, a.status,
                                                    a.length_m, a.diameter_mm, a.operator_ba)
                         .where(a.from_location.in_(chunk) | a.to_location.in_(chunk)), sites)
        if pipes is None:
            pipes = pd.DataFrame(columns=["licence_line", "from_location", "to_location", "substance", "status",
                                          "length_m", "diameter_mm", "operator_ba"])
        pipes = pipes.drop_duplicates("licence_line")
    wells = _move_windows(month, from_ba, to_ba, wells)
    side = lambda ba: _side(ba, to_ba, from_ba, groups)
    wells["side"] = [side(b) for b in wells.licensee_ba]
    wells["licensee"] = wells.licensee_ba.map(names)
    pipes["side"] = [side(b) for b in pipes.operator_ba]
    pipes["licensee"] = pipes.operator_ba.map(names)
    wells = wells.sort_values(["side", "licence_number"], na_position="last")
    pipes = pipes.sort_values(["side", "licence_line"], na_position="last")
    return moved, wells, pipes, names


def move_assets(month, from_ba, to_ba):
    """One move's (month x seller x buyer) assets, to corroborate it from the licences:
      facilities: the facilities that changed hands;
      wells: the well events reporting to them (Alberta, Saskatchewan: Petrinex's link), or, in BC (no such link), the
        wells at a facility's surface location; each with its licence, surface location, name, status and current
        licensee, and whether that licensee is the buyer's, the seller's or another company's (by company group);
      pipelines (Alberta): every pipeline whose from or to location is one of those wells' surface locations, with its
        licence and line, from, to, substance, status, length, diameter and licensee, side as for wells.
    The licensee is today's: a well or line sold on since, or never transferred, shows so. Each list is capped at
    ASSET_LIMIT rows (`truncated`). None when there's no such move."""
    frames = _move_frames(month, from_ba, to_ba)
    if frames is None:
        return None
    moved, wells, pipes, names = frames

    def counts(df):
        return {"total": int(len(df)), **{k: int((df.side == k).sum()) for k in ("Buyer", "Seller", "Other")}}

    return {
        "move": {"month": month, "from_ba": from_ba, "from_name": names.get(from_ba), "to_ba": to_ba,
                 "to_name": names.get(to_ba)},
        "counts": {"facilities": int(len(moved)), "wells": counts(wells), "pipelines": counts(pipes)},
        "truncated": {"wells": bool(len(wells) > ASSET_LIMIT), "pipelines": bool(len(pipes) > ASSET_LIMIT)},
        "facilities": _rows(moved, FACILITY_FIELDS),
        "wells": _rows(wells.head(ASSET_LIMIT), WELL_FIELDS),
        "pipelines": _rows(pipes.head(ASSET_LIMIT), PIPE_FIELDS),
    }


# The CSVs' columns (the window's, under the same names) for the zip
WELL_FIELDS = ["licence_number", "uwi", "province", "surface_location", "bh_location", "boe_d_before", "boe_d_after",
               "boe_d_latest", "well_name", "status_mode", "status_fluid",
               "licensee_ba", "licensee", "side", "facility_id"]
PIPE_FIELDS = ["licence_line", "from_location", "to_location", "substance", "status", "length_m", "diameter_mm",
               "operator_ba", "licensee", "side"]
FACILITY_FIELDS = ["facility_id", "facility_name", "subtype", "province"]
CSV_HEADERS = {"licence_number": "Licence", "uwi": "UWI", "bh_location": "Bottom-hole location (UWI)",
               "boe_d_before": "Before, 12-mo (avg boe/d)", "boe_d_after": "After, 12-mo (avg boe/d)",
               "boe_d_latest": "Latest month (avg boe/d)", "province": "Province", "surface_location": "Surface location",
               "well_name": "Name", "status_mode": "Status", "status_fluid": "Fluid", "licensee_ba": "Licensee BA",
               "licensee": "Licensee", "side": "Now (buyer, seller or other)", "facility_id": "Facility",
               "licence_line": "Licence-line", "from_location": "From", "to_location": "To", "substance": "Substance",
               "status": "Status", "length_m": "Length (m)", "diameter_mm": "Outside diameter (mm)",
               "operator_ba": "Licensee BA", "facility_name": "Facility name", "subtype": "Type"}


def move_assets_zip(month, from_ba, to_ba):
    """One move's assets as a zip of CSVs (wells.csv, pipelines.csv, facilities.csv: every row, no ASSET_LIMIT), or
    None when there's no such move."""
    import io
    import zipfile
    frames = _move_frames(month, from_ba, to_ba)
    if frames is None:
        return None
    moved, wells, pipes, _ = frames
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, df, fields in (("wells.csv", wells, WELL_FIELDS), ("pipelines.csv", pipes, PIPE_FIELDS),
                                 ("facilities.csv", moved, FACILITY_FIELDS)):
            z.writestr(name, df[fields].rename(columns=CSV_HEADERS).to_csv(index=False))
    return out.getvalue()


# ---- every move's wells (the Transfers page's Assets filter): licence, surface location, the pipelines at its site ----
WELL_ROWS = 20_000      # well rows sent to the page for every operator (newest first); one operator's are all sent
WELL_TRANSFER_FIELDS = ["month", "from_ba", "from_name", "to_ba", "to_name", "province", "licence_number", "uwi",
                        "surface_location", "bh_location", "boe_d_before", "boe_d_after", "boe_d_latest", "pipe_count", "licensee_ba",
                        "licensee", "side", "facility_id"]
WELL_TRANSFER_HEADERS = {"month": "Month", "from_ba": "Seller BA", "from_name": "Seller", "to_ba": "Buyer BA",
                         "to_name": "Buyer", "province": "Province", "licence_number": "Well licence", "uwi": "UWI",
                         "bh_location": "Bottom-hole location (UWI)", "boe_d_before": "Before, 12-mo (avg boe/d)",
                         "boe_d_after": "After, 12-mo (avg boe/d)", "boe_d_latest": "Latest month (avg boe/d)",
                         "surface_location": "Surface location", "pipe_count": "Pipelines at the site",
                         "licensee_ba": "Licensee BA now", "licensee": "Licensee now",
                         "side": "Now (buyer, seller or other)", "facility_id": "Facility"}
# the stored table also keeps each row's production key (a move's window reads it, _move_windows)
STORED_WELL_FIELDS = WELL_TRANSFER_FIELDS + ["prod_id"]


def _site_pipelines(conn):
    """Alberta's pipelines by the well site at either end (from or to location): how many lines each site has, and the
    (site, licence-line) pairs. A well row carries only the count (one value per cell, first normal form); the lines
    themselves are the Pipelines table's rows, which join to a well by its surface location = the site."""
    a = ab_pipelines.c
    p = pd.read_sql(select(a.licence_line, a.from_location, a.to_location), conn)
    from_ends = p[["from_location", "licence_line"]].rename(columns={"from_location": "site"})
    to_ends = p[["to_location", "licence_line"]].rename(columns={"to_location": "site"})
    pairs = pd.concat([from_ends, to_ends], ignore_index=True)
    pairs = pairs.dropna(subset=["site"]).drop_duplicates(["site", "licence_line"])
    pairs = pairs.sort_values(["site", "licence_line"]).reset_index(drop=True)
    per_site = pairs.groupby("site").size().rename("pipe_count").to_frame()
    return per_site, pairs


def _compute_well_transfers(conn):
    """(well rows, per-move counts): every facility move's wells (Alberta, Saskatchewan: the well events reporting to
    the facility; BC: the wells at its surface location), one row per well and move, with the licence, surface location,
    the Alberta pipelines at that location (from, to, licence-lines), today's licensee and whether that's the buyer's,
    the seller's or another company's (by company group); and per move (month x seller x buyer) its wells and the
    distinct pipelines at their sites."""
    moves = _facility_moves(conn)[["facility_id", "month", "from_ba", "to_ba"]]
    w, loc, f = well_infrastructure.c, well_locations.c, facility_locations.c
    linked = pd.read_sql(select(w.well_id, w.province, w.licence_number, w.linked_facility_id, w.licensee_ba)
                         .where(w.linked_facility_id.isnot(None)), conn).rename(columns={"linked_facility_id": "facility_id"})
    places = pd.read_sql(select(loc.province, loc.licence_number, loc.surface_location), conn)
    bc_sites = pd.read_sql(select(f.facility_id, f.location).where(f.province == "BC"), conn).dropna()
    bc_wells = places[places.province == "BC"].merge(bc_sites, left_on="surface_location", right_on="location")
    bc_held = pd.read_sql(select(w.licence_number, w.licensee_ba).where(w.province == "BC"), conn).drop_duplicates("licence_number")
    bc_wells = bc_wells.merge(bc_held, on="licence_number", how="left")[["province", "licence_number", "facility_id",
                                                                       "licensee_ba"]]
    wells = pd.concat([linked, bc_wells], ignore_index=True)
    wells = _with_events(wells, _bc_events(conn)).drop_duplicates(["province", "licence_number", "prod_id", "facility_id"])
    rows = moves.merge(wells, on="facility_id").drop_duplicates(["month", "from_ba", "to_ba", "province", "licence_number",
                                                                 "prod_id"])
    rows = rows.merge(places, on=["province", "licence_number"], how="left")
    per_site, pairs = _site_pipelines(conn)
    ab = rows.province == "AB"
    rows = rows.merge(per_site, left_on=rows.surface_location.where(ab), right_index=True, how="left")
    if "key_0" in rows:
        rows = rows.drop(columns=["key_0"])
    rows["pipe_count"] = rows.pipe_count.fillna(0).astype(int)
    groups = _group_names(conn)
    names = dict(conn.execute(select(business_associates.c.ba_code, business_associates.c.legal_name)).all())
    group_of = lambda s: s.map(groups)
    same = lambda a, b: (a == b) | (group_of(a).notna() & (group_of(a) == group_of(b)))
    side = np.select([same(rows.licensee_ba, rows.to_ba), same(rows.licensee_ba, rows.from_ba)], ["Buyer", "Seller"],
                     "Other")
    rows["side"] = np.where(rows.licensee_ba.notna(), side, None)
    rows["licensee"] = rows.licensee_ba.map(names)
    rows["from_name"] = rows.from_ba.map(names)
    rows["to_name"] = rows.to_ba.map(names)
    rows = _add_uwi_and_production(conn, rows)
    rows = _sort_wells(rows)
    key = ["month", "from_ba", "to_ba"]
    sites = rows.loc[rows.province == "AB", key + ["surface_location"]].drop_duplicates().rename(
        columns={"surface_location": "site"})
    return rows, _move_counts(rows, sites.merge(pairs, on="site"))


def _stored_is_current(conn):
    """True when the update stored the wells and pipelines tables after the latest facility_transfers build (step 4
    builds both one after the other; if storing failed, the tables are older and the rows are worked out instead)."""
    times = dict(conn.execute(select(loads.c.source, loads.c.loaded_at).where(
        loads.c.source.in_(["facility_transfers", "transfer_assets"]))).all())
    stored = times.get("transfer_assets")
    if not stored:
        return False
    built = times.get("facility_transfers")
    if not built:
        return True
    return stored >= built


def _sort_wells(rows):
    rows = rows.sort_values(["month", "from_ba", "to_ba", "licence_number", "uwi"], ascending=[False, True, True, True, True])
    return rows.reset_index(drop=True)


def _sort_pipes(pipes):
    pipes = pipes.sort_values(["month", "from_ba", "to_ba", "licence_line", "site"], ascending=[False, True, True, True, True])
    return pipes.reset_index(drop=True)


def _move_counts(rows, pipes):
    """Per move (month x seller x buyer): its wells (licences: a licence's legs and re-entries are its UWI rows) and the
    distinct pipelines at their sites."""
    key = ["month", "from_ba", "to_ba"]
    wells = rows.groupby(key).licence_number.nunique().rename("wells").to_frame()
    lines = pipes.drop_duplicates(key + ["licence_line"]).groupby(key).size().rename("pipelines")
    return wells.join(lines).fillna(0).astype(int).reset_index()


def _well_transfers():
    """The well rows and per-move counts: read from the tables the update stores (well_transfers, transfer_pipelines)
    when they are current, else worked out; either way once per data build (like _data)."""
    with _lock, get_engine().connect() as conn:
        times = conn.execute(select(loads.c.source, loads.c.loaded_at).where(
            loads.c.source.in_(["facility_transfers", "transfer_assets"]))).all()
        key = tuple(sorted(tuple(t) for t in times))
        if _cache.get("wells_key") != key or "wells" not in _cache:
            _cache.pop("stored_pipes", None)
            if _stored_is_current(conn):
                rows = _sort_wells(pd.read_sql(select(stored_wells), conn))
                pipes = _sort_pipes(pd.read_sql(select(stored_pipelines), conn))
                _cache["wells"] = (rows, _move_counts(rows, pipes))
                _cache["stored_pipes"] = pipes
            else:
                _cache["wells"] = _compute_well_transfers(conn)
            _cache["wells_key"] = key
    return _cache["wells"]


def _of_codes(df, ba_codes):
    """The rows of moves `ba_codes` bought or sold (all rows for None)."""
    if ba_codes is None:
        return df
    codes = set(ba_codes)
    return df[df.to_ba.isin(codes) | df.from_ba.isin(codes)]


def well_transfers(ba_codes=None):
    """The Transfers page's wells view: {"counts": each move's wells and pipelines, "wells": one row per well and move
    (newest first; for every operator the newest WELL_ROWS), "total", "truncated"}, for every move or `ba_codes`'."""
    rows, counts = _well_transfers()
    rows, counts = _of_codes(rows, ba_codes), _of_codes(counts, ba_codes)
    shown = rows
    if ba_codes is None:
        shown = rows.head(WELL_ROWS)
    return {"counts": _rows(counts, ["month", "from_ba", "to_ba", "wells", "pipelines"]),
            "wells": _rows(shown, WELL_TRANSFER_FIELDS), "total": int(len(rows)),
            "truncated": bool(len(shown) < len(rows))}


def well_transfers_csv(ba_codes=None):
    """Every well row (no cap) as CSV, readable headers."""
    rows, _ = _well_transfers()
    rows = _of_codes(rows, ba_codes)
    return rows[WELL_TRANSFER_FIELDS].rename(columns=WELL_TRANSFER_HEADERS).to_csv(index=False)


# ---- Transfers by asset type: every move's facilities and pipelines as tables (the page's Facilities and Pipelines
# tabs), beside the wells view; each as JSON (capped for every operator, like the wells) and CSV (every row) ----
FACILITY_TRANSFER_FIELDS = ["month", "from_ba", "from_name", "to_ba", "to_name", "province", "facility_id",
                            "facility_name", "subtype", "location", "wells", "operator_now", "side"]
FACILITY_TRANSFER_HEADERS = {"month": "Month", "from_ba": "Seller BA", "from_name": "Seller", "to_ba": "Buyer BA",
                             "to_name": "Buyer", "province": "Province", "facility_id": "Facility", "facility_name": "Name",
                             "subtype": "Type", "location": "Location", "wells": "Wells linked",
                             "operator_now": "Operator now", "side": "Now (buyer, seller or other)"}
PIPE_TRANSFER_FIELDS = ["month", "from_ba", "from_name", "to_ba", "to_name", "licence_line", "from_location",
                        "to_location", "site", "substance", "status", "length_m", "diameter_mm", "licensee", "side"]
PIPE_TRANSFER_HEADERS = {"month": "Month", "from_ba": "Seller BA", "from_name": "Seller", "to_ba": "Buyer BA",
                         "to_name": "Buyer", "licence_line": "Licence-line", "from_location": "Pipeline from",
                         "to_location": "Pipeline to", "site": "Well site matched", "substance": "Substance",
                         "status": "Status", "length_m": "Length (m)", "diameter_mm": "Outside diameter (mm)",
                         "licensee": "Licensee now", "side": "Now (buyer, seller or other)"}
ASSET_KINDS = {"facilities": (FACILITY_TRANSFER_FIELDS, FACILITY_TRANSFER_HEADERS),
               "pipelines": (PIPE_TRANSFER_FIELDS, PIPE_TRANSFER_HEADERS)}


def _sides(conn, rows, ba_column):
    """Buyer / Seller / Other per row: whether `ba_column` (today's operator or licensee) is the move's buyer's or
    seller's company group."""
    groups = _group_names(conn)
    group_of = lambda s: s.map(groups)
    same = lambda a, b: (a == b) | (group_of(a).notna() & (group_of(a) == group_of(b)))
    side = np.select([same(rows[ba_column], rows.to_ba), same(rows[ba_column], rows.from_ba)], ["Buyer", "Seller"],
                     "Other")
    return np.where(rows[ba_column].notna(), side, None)


def _compute_transfer_facilities(conn, wells):
    """Every move's facilities: name, type, location, how many of the move's wells report to it, today's operator and
    whether that's the buyer's."""
    names = dict(conn.execute(select(business_associates.c.ba_code, business_associates.c.legal_name)).all())
    f = facility_locations.c
    moves = _facility_moves(conn)
    h = facility_operator_history.c
    now = pd.read_sql(select(h.facility_id, h.operator_ba, h.start_month), conn).sort_values("start_month")
    now = now.drop_duplicates("facility_id", keep="last").set_index("facility_id").operator_ba
    places = pd.read_sql(select(f.facility_id, f.location), conn).drop_duplicates("facility_id").set_index("facility_id")
    key = ["month", "from_ba", "to_ba"]
    linked = wells.groupby(key + ["facility_id"]).licence_number.nunique().rename("wells")
    fac = moves.merge(linked, left_on=key + ["facility_id"], right_index=True, how="left")
    fac["wells"] = fac.wells.fillna(0).astype(int)
    fac["location"] = fac.facility_id.map(places.location)
    fac["operator_ba_now"] = fac.facility_id.map(now)
    fac["operator_now"] = fac.operator_ba_now.map(names)
    fac["side"] = _sides(conn, fac, "operator_ba_now")
    fac["from_name"] = fac.from_ba.map(names)
    fac["to_name"] = fac.to_ba.map(names)
    return fac.sort_values(key + ["facility_id"], ascending=[False, True, True, True]).reset_index(drop=True)


def _compute_transfer_pipelines(conn, wells):
    """Every Alberta pipeline at a moved well's site: one row per move, well site and line (from, to, the site it
    matched, substance, status, length, OD, today's licensee). A line between two moved wells' sites is listed under
    each site, so every well (by its surface location) finds all of its lines here."""
    names = dict(conn.execute(select(business_associates.c.ba_code, business_associates.c.legal_name)).all())
    a = ab_pipelines.c
    key = ["month", "from_ba", "to_ba"]
    _, pairs = _site_pipelines(conn)
    sites = wells.loc[wells.province == "AB", key + ["surface_location"]].dropna().drop_duplicates()
    pipes = sites.rename(columns={"surface_location": "site"}).merge(pairs, on="site")
    lines = pd.read_sql(select(a.licence_line, a.from_location, a.to_location, a.substance, a.status, a.length_m,
                               a.diameter_mm, a.operator_ba), conn).drop_duplicates("licence_line")
    pipes = pipes.merge(lines, on="licence_line", how="left")
    pipes["licensee"] = pipes.operator_ba.map(names)
    pipes["side"] = _sides(conn, pipes, "operator_ba")
    pipes["from_name"] = pipes.from_ba.map(names)
    pipes["to_name"] = pipes.to_ba.map(names)
    return _sort_pipes(pipes)


def _asset_tables():
    """The facilities and pipelines tables, once per data build: the facilities worked out from the wells view, the
    pipelines read from the stored table when _well_transfers read the stored tables, else worked out."""
    wells, _ = _well_transfers()
    with _lock, get_engine().connect() as conn:
        key = _cache.get("wells_key")
        if _cache.get("assets_key") != key or "assets" not in _cache:
            pipes = _cache.get("stored_pipes")
            if pipes is None:
                pipes = _compute_transfer_pipelines(conn, wells)
            _cache["assets"] = {"facilities": _compute_transfer_facilities(conn, wells), "pipelines": pipes}
            _cache["assets_key"] = key
    return _cache["assets"]


def asset_transfers(kind, ba_codes=None):
    """{"rows": the kind's table (newest first; for every operator the newest WELL_ROWS), "total", "truncated"}."""
    fields, _ = ASSET_KINDS[kind]
    rows = _of_codes(_asset_tables()[kind], ba_codes)
    shown = rows
    if ba_codes is None:
        shown = rows.head(WELL_ROWS)
    return {"rows": _rows(shown, fields), "total": int(len(rows)), "truncated": bool(len(shown) < len(rows))}


def asset_transfers_csv(kind, ba_codes=None):
    """The kind's table, every row, as CSV with readable headers."""
    fields, headers = ASSET_KINDS[kind]
    rows = _of_codes(_asset_tables()[kind], ba_codes)
    return rows[fields].rename(columns=headers).to_csv(index=False)

