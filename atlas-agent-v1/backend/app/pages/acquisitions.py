import calendar
import threading
import numpy as np
import pandas as pd
from sqlalchemy import select
from ...db import volume_store as VS
from ...db import (get_engine, facility_operator_history, facility_volumes, facility_transfers, loads,
                 volume_facilities, well_infrastructure, well_locations, facility_locations, ab_pipelines,
                 business_associates)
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
        linked = _read_in(conn, lambda chunk: select(w.province, w.licence_number, w.linked_facility_id, w.licensee_ba,
                                                     w.status_mode, w.status_fluid).where(w.linked_facility_id.in_(chunk)),
                          ids)
        frames = []
        if linked is not None and len(linked):
            frames.append(linked.rename(columns={"linked_facility_id": "facility_id"}))
        bc = _bc_wells_at(conn, ids)
        if bc is not None and len(bc):
            frames.append(bc)
        columns = ["province", "licence_number", "facility_id", "licensee_ba", "status_mode", "status_fluid"]
        wells = pd.DataFrame(columns=columns)
        if frames:
            wells = pd.concat(frames, ignore_index=True)[columns].drop_duplicates(["province", "licence_number"])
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
WELL_FIELDS = ["licence_number", "province", "surface_location", "well_name", "status_mode", "status_fluid",
               "licensee_ba", "licensee", "side", "facility_id"]
PIPE_FIELDS = ["licence_line", "from_location", "to_location", "substance", "status", "length_m", "diameter_mm",
               "operator_ba", "licensee", "side"]
FACILITY_FIELDS = ["facility_id", "facility_name", "subtype", "province"]
CSV_HEADERS = {"licence_number": "Licence", "province": "Province", "surface_location": "Surface location",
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
PIPES_PER_SITE = 10     # pipelines listed per well site (the count says how many there are)
WELL_TRANSFER_FIELDS = ["month", "from_ba", "from_name", "to_ba", "to_name", "province", "licence_number",
                        "surface_location", "pipe_from", "pipe_to", "pipe_lines", "pipe_count", "licensee_ba",
                        "licensee", "side", "facility_id"]
WELL_TRANSFER_HEADERS = {"month": "Month", "from_ba": "Seller BA", "from_name": "Seller", "to_ba": "Buyer BA",
                         "to_name": "Buyer", "province": "Province", "licence_number": "Well licence",
                         "surface_location": "Surface location", "pipe_from": "Pipeline from", "pipe_to": "Pipeline to",
                         "pipe_lines": "Pipeline licence-lines", "pipe_count": "Pipelines at the site",
                         "licensee_ba": "Licensee BA now", "licensee": "Licensee now",
                         "side": "Now (buyer, seller or other)", "facility_id": "Facility"}


def _site_pipelines(conn):
    """Alberta's pipelines by the well site at either end (from or to location): per site its licence-lines, their from
    and to locations ("; " between lines, the first PIPES_PER_SITE) and how many there are; and the (site, line) pairs."""
    a = ab_pipelines.c
    p = pd.read_sql(select(a.licence_line, a.from_location, a.to_location), conn)
    ends = pd.concat([p.rename(columns={"from_location": "site"}).assign(from_location=p.from_location),
                      p.rename(columns={"to_location": "site"}).assign(to_location=p.to_location)], ignore_index=True)
    ends = ends.dropna(subset=["site"]).drop_duplicates(["site", "licence_line"]).sort_values(["site", "licence_line"])
    ends = ends.reset_index(drop=True)
    count = ends.groupby("site", sort=True).size()
    # the first PIPES_PER_SITE lines of each site, joined in one pass over the sorted rows (a groupby with a Python
    # function per group took ~90 s for ~700,000 sites)
    kept = ends[ends.groupby("site").cumcount() < PIPES_PER_SITE]
    sites = kept.site.to_numpy()
    starts = np.r_[0, np.flatnonzero(sites[1:] != sites[:-1]) + 1]
    stops = np.r_[starts[1:], len(sites)]
    joined = lambda column: [
        "; ".join(values[a:b]) for values in [kept[column].fillna("").astype(str).tolist()] for a, b in zip(starts, stops)]
    per_site = pd.DataFrame({"pipe_lines": joined("licence_line"), "pipe_from": joined("from_location"),
                             "pipe_to": joined("to_location")}, index=sites[starts])
    per_site["pipe_count"] = count.reindex(per_site.index).values
    return per_site, ends[["site", "licence_line"]]


def _compute_well_transfers(conn):
    """(well rows, per-move counts): every facility move's wells (Alberta, Saskatchewan: the well events reporting to
    the facility; BC: the wells at its surface location), one row per well and move, with the licence, surface location,
    the Alberta pipelines at that location (from, to, licence-lines), today's licensee and whether that's the buyer's,
    the seller's or another company's (by company group); and per move (month x seller x buyer) its wells and the
    distinct pipelines at their sites."""
    moves = _facility_moves(conn)[["facility_id", "month", "from_ba", "to_ba"]]
    w, loc, f = well_infrastructure.c, well_locations.c, facility_locations.c
    linked = pd.read_sql(select(w.province, w.licence_number, w.linked_facility_id, w.licensee_ba)
                         .where(w.linked_facility_id.isnot(None)), conn).rename(columns={"linked_facility_id": "facility_id"})
    places = pd.read_sql(select(loc.province, loc.licence_number, loc.surface_location), conn)
    bc_sites = pd.read_sql(select(f.facility_id, f.location).where(f.province == "BC"), conn).dropna()
    bc_wells = places[places.province == "BC"].merge(bc_sites, left_on="surface_location", right_on="location")
    bc_held = pd.read_sql(select(w.licence_number, w.licensee_ba).where(w.province == "BC"), conn).drop_duplicates("licence_number")
    bc_wells = bc_wells.merge(bc_held, on="licence_number", how="left")[["province", "licence_number", "facility_id",
                                                                       "licensee_ba"]]
    wells = pd.concat([linked, bc_wells], ignore_index=True).drop_duplicates(["province", "licence_number", "facility_id"])
    rows = moves.merge(wells, on="facility_id").drop_duplicates(["month", "from_ba", "to_ba", "province", "licence_number"])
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
    rows = rows.sort_values(["month", "from_ba", "to_ba", "licence_number"], ascending=[False, True, True, True])
    key = ["month", "from_ba", "to_ba"]
    sites = rows.loc[rows.province == "AB", key + ["surface_location"]].drop_duplicates().rename(
        columns={"surface_location": "site"})
    lines = sites.merge(pairs, on="site").drop_duplicates(key + ["licence_line"]).groupby(key).size().rename("pipelines")
    counts = rows.groupby(key).size().rename("wells").to_frame().join(lines).fillna(0).astype(int).reset_index()
    return rows.reset_index(drop=True), counts


def _well_transfers():
    """The well rows and per-move counts, worked out once per data build (like _data)."""
    with _lock, get_engine().connect() as conn:
        key = conn.execute(select(loads.c.loaded_at).where(loads.c.source == "facility_transfers")).scalar()
        if _cache.get("wells_key") != key or "wells" not in _cache:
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
