import json
import os
import pickle
import re
import threading
import time
from dataclasses import dataclass
import numpy as np
import pandas as pd
from sqlalchemy import select
from ...core.config import DATA_DIR
from ...core.metrics import BBL_PER_M3, BOE_PER_10E3M3_GAS
from ...core.months import days_in, shift
from ...db import (get_engine, loads, well_locations, well_infrastructure, well_production, facility_locations,
                   facility_volumes, facility_operator_history, incident_events, inactive_well_events,
                   business_associates, bc_codes, pipeline_segments, sk_well_locations)
from ...db import volume_store as VS
from ...db.connection import LOCAL_SQLITE_URL, DatabaseSettings
from .incident_log import _group_names

# The Map page's data, every province (BC, Alberta, Saskatchewan), from the conformed tables (pipeline/step3_conformed/conformed.py):
# wells, facilities, incidents, inactive (AB) / dormant (BC) wells, operator changes and pipelines, plus point details and
# the combined numbers of a selection. Read once and kept until a source behind them loads again (their `loads` times
# are the cache key). A map well is a licence (BC: the WA number; AB and SK wells' ids are "AB-<licence>", "SK-<licence>");
# its monthly boe is a row of a numpy matrix (only wells that reported production have one), so a selection's totals
# are index sums. The points are sent per view (`view`): all of them when they fit, else a grid of counts. No heavy imports.
NEARBY_KM = 1.0          # incidents listed in a well's detail


MOVES_FROM = "2022-01"   # operator changes shown on the map (the volume data's start)


WINDOW = 12              # months behind a well's average boe/day


INCIDENT_YEARS = 5


KEY_SOURCES = ("bcer", "bcer_registers", "aer_spatial", "sk_energy", "companies", "conformed",
               "petrinex_well_volumes", "petrinex_well_volumes_sk")


PROVINCES = ("BC", "AB", "SK")


# A view sends a layer's points when this many or fewer are in it, else a grid of counts (GRID cells across the view)
VIEW_LIMITS = {"wells": 40_000, "facilities": 20_000, "incidents": 20_000, "dormant": 20_000, "moves": 20_000}


GRID = 64


PIPELINE_LIMIT = 10_000  # pipeline segments sent for one view; more = the longest ones, with `partial`


SEARCH_LIMIT = 20


TOP_COLOURED = 3          # "colour by operator": the operators with most wells on the map (the rest are "Other")


READ_CHUNK = 500_000     # well_production rows read at a time while building the matrices


_cache, _lock = {}, threading.Lock()


CACHE_VERSION = 4  # part of the cache key: bump when the cache's contents change (2: each well's formations; 3: cleaner AB


# names; 4: leaner layout, below)
# The cache's memory (785 MB measured on a copy of the real database, 2026-11-05) is kept down by: text that repeats
# stored as pandas categories (these columns, fixed so the layout never depends on the data); the route points' segment
# numbers as int32; a well's row found through an index made on first use (not a dictionary of 715k ids); and the five
# production matrices (~275 MB) saved as .npy files beside the cache and opened memory-mapped, so the operating system
# loads only the parts read.
CATEGORY_COLUMNS = {
    "wells": ["province", "status", "fluid", "operator", "field", "pool_name", "formation"],
    "facilities": ["province", "facility_type", "operator_ba", "status", "location_precision", "status_group"],
    "incidents": ["source", "province", "operator_ba", "operator_name", "site_type", "cause_category", "cause",
                  "failure_type", "substance", "volume_unit"],
    "pipelines": ["province", "line_type", "status", "substance", "operator", "operator_name", "status_group"],
    "dormant": ["province", "kind", "status", "operator_ba", "operator_name", "operator"],
}


MATRICES = ("matrix", "products")  # the cache's entries kept as .npy files once saved


# Facility and pipeline statuses, grouped for the map's filters (the registries' own words, AB / SK / BC, 2026-11-05);
# a value not listed falls in the last group of each
FACILITY_STATUS_GROUPS = {
    "active": ("Active", "New", "Construction Completed"),
    "planned": ("Permit Approved", "Under Construction"),
    "suspended": ("Suspended", "Inactive", "Nonreporting"),
    "closed": ("Abandoned", "Removed", "Retired", "Reccertified", "Recexempt", "Cancelled"),
    "unknown": (),
}


PIPELINE_STATUS_GROUPS = {
    "in_service": ("Operating", "Active", "New"),
    "planned": ("Permitted", "Under Construction - New", "Under Construction - Amendment", "To Be Constructed"),
    "discontinued": ("Discontinued", "Deactivated"),
    "abandoned": ("Abandoned", "Removed"),
    "other": (),
}


def _grouper(groups):
    of = {value.lower(): group for group, values in groups.items() for value in values}
    fallback = list(groups)[-1]

    def group_of(status):  # a status's group; a blank (not text) falls in the last group
        if isinstance(status, str):
            return of.get(str(status).strip().lower(), fallback)
        return fallback

    return group_of


facility_status_group, pipeline_status_group = _grouper(FACILITY_STATUS_GROUPS), _grouper(PIPELINE_STATUS_GROUPS)


def _cache_file(env=None):
    """Where the map's cache is saved: data/cache/map.pkl for Atlas's own database; for another SQLite file
    (DATABASE_URL, e.g. a copy used for checks) a cache folder beside that file. One shared file made a second backend
    on a copy replace the real database's cache, and the app then rebuilt it (~80 s) on its next start."""
    url = DatabaseSettings.from_env(env).url
    if url.startswith("sqlite:///") and url != LOCAL_SQLITE_URL:
        return os.path.join(os.path.dirname(os.path.normpath(url[len("sqlite:///"):])), "cache", "map.pkl")
    return os.path.join(DATA_DIR, "cache", "map.pkl")


# The built cache, saved between restarts with its key (the data version): building it reads ~11 million production rows
# (~1 minute); loading the saved one takes seconds. Rebuilt and saved again when the data changes. None = not saved.
CACHE_FILE = _cache_file()


# Well statuses (Petrinex / BCER codes) as the map colours them; a licence takes the most active of its events
PRODUCING_MODES = ("FLOW", "PUMP", "GASLFT")


ABANDONED_MODES = ("ABAN", "ABZONE", "ABRENT", "ABDWHP", "ABNZ")


THERMAL_TYPES = ("SAGD", "CYCL")


INJECTION_TYPES = ("INJ", "DISP", "SOURCE", "SRC", "STOR")


RANK = {"producing": 0, "injection": 1, "suspended": 2, "other": 3, "abandoned": 4}


POINT_FIELDS = {
    "wells": [("id", "id"), ("lat", "latitude"), ("lon", "longitude"), ("province", "province"), ("name", "well_name"),
              ("operator", "operator"), ("status", "status"), ("dormant", "dormant"), ("boe_day", "boe_day"),
              ("location", "surface_location"), ("label", "label")],
    "facilities": [("id", "facility_id"), ("lat", "latitude"), ("lon", "longitude"), ("province", "province"),
                   ("name", "facility_name"), ("type", "facility_type"), ("operator", "operator_ba"), ("status", "status"),
                   ("precision", "location_precision"), ("location", "location")],
    "incidents": [("id", "key"), ("lat", "latitude"), ("lon", "longitude"), ("province", "province"), ("date", "date"),
                  ("operator", "operator_ba"), ("holder", "operator_name"), ("product", "substance"),
                  ("volume_m3", "volume_released"), ("site", "site_type")],
    "dormant": [("id", "id"), ("lat", "latitude"), ("lon", "longitude"), ("province", "province"), ("operator", "operator"),
                ("kind", "kind"), ("dormancy_status", "status"), ("dormancy_date", "since")],
    "moves": [("facility_id", "facility_id"), ("lat", "latitude"), ("lon", "longitude"), ("province", "province"),
              ("month", "start_month"), ("from", "previous"), ("to", "operator_ba")],
}


OPERATOR_COLUMN = {"wells": "operator", "facilities": "operator_ba", "incidents": "operator_ba", "dormant": "operator",
                   "moves": None}


def _status(mode, kind):
    """A well event's status as the map colours it: Alberta's flowing / pumping / gas-lift modes, Saskatchewan's ACTIVE
    and BC's ACT with a producing type; active injection, disposal, source and storage wells (Alberta's have a type and
    no mode); suspended; abandoned (a zone too); else other."""
    if not isinstance(mode, str):
        mode = None
    if not isinstance(kind, str):
        kind = None
    if mode in PRODUCING_MODES:
        return "producing"
    if mode in ("ACT", "ACTIVE"):
        if kind in ("PROD", "PROD/INJ"):
            return "producing"
        if kind in INJECTION_TYPES:
            return "injection"
        return "other"
    if mode is None and kind:
        if kind in THERMAL_TYPES:
            return "producing"
        if kind in INJECTION_TYPES:
            return "injection"
        return "other"
    if mode and mode.startswith("SUSP"):
        return "suspended"
    if mode in ABANDONED_MODES:
        return "abandoned"
    return "other"


def map_id(province, licence):
    """The map's id of a well: BC's WA number as it is, "AB-0000007" / "SK-87514" for the others."""
    if province == "BC":
        return licence
    return f"{province}-{licence}"


def _label(province, licence):
    if province == "BC":
        return f"WA {licence}"
    return f"Licence {licence}"


def json_safe(value):
    """`value` with NaN / pandas NA as None and numpy numbers as Python ones, all the way down (JSON has no NaN)."""
    if isinstance(value, dict):
        return {k: json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    if isinstance(value, np.generic):
        value = value.item()
    if value is pd.NA or value is pd.NaT or (isinstance(value, float) and value != value):
        return None
    return value


def to_number(value):
    """`value` as a float, None where it is missing (None, NaN or pandas NA)."""
    if pd.isna(value):
        return None
    return float(value)


def _joined(parts, dtype):
    """The numpy arrays in `parts` end to end as `dtype` (an empty array when there are none)."""
    if not parts:
        return np.zeros(0, dtype=dtype)
    return np.concatenate(parts).astype(dtype, copy=False)


def fort_name(fort, code):
    """BCER's name of a formation code from its FORT list ({code: name}), title case; the code itself when unlisted."""
    if code in fort:
        return fort[code].title()
    return code


def _first_or_none(names):
    """The first of a list, None for an empty one."""
    if names:
        return names[0]
    return None


def inside(lon, lat, polygon):
    """Which points (numpy arrays of longitude / latitude) are inside `polygon` [(lon, lat), ...], by even-odd ray
    casting; points with NaN coordinates are outside."""
    result = np.zeros(len(lon), dtype=bool)
    xs, ys = [p[0] for p in polygon], [p[1] for p in polygon]
    j = len(polygon) - 1
    for i in range(len(polygon)):
        xi, yi, xj, yj = xs[i], ys[i], xs[j], ys[j]
        crosses = (yi > lat) != (yj > lat)
        with np.errstate(divide="ignore", invalid="ignore"):
            at = (xj - xi) * (lat - yi) / (yj - yi) + xi
        result ^= crosses & (lon < at)
        j = i
    return result


def km_between(lat1, lon1, lat2, lon2):
    """Great-circle distance in km (numpy-friendly)."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))


NOT_A_FORMATION = re.compile(r"commingled|temp |undefined|unknown", re.I)  # Alberta pool names that name no formation


POOL_CODE = re.compile(r"[A-Z]{1,3}|(?=[A-Z0-9]*\d)[A-Z0-9]{1,4}")      # a pool's letters or code: A, BBB, C2C, 2A


def _formation_label(pool):
    """The formation in a Petrinex pool name: its pool letters / codes and multi-field pool numbers left out ("CARDIUM A",
    "A CARDIUM A" -> "Cardium"; "CLEARWATER C2C" -> "Clearwater"; "MFP8528 BLUESKY" -> "Bluesky"); None for masked or
    empty names and for the pools that name no formation (commingled pools, "Temp Commingled Code")."""
    if not isinstance(pool, str) or not pool.strip() or "*" in pool or NOT_A_FORMATION.search(pool):
        return None
    words = [w for w in pool.strip().upper().split() if not re.fullmatch(r"MFP\d+", w)]
    while len(words) > 1 and POOL_CODE.fullmatch(words[-1]):
        words = words[:-1]
    while len(words) > 1 and re.fullmatch(r"[A-Z]", words[0]):
        words = words[1:]
    return " ".join(words).title() or None


def sk_formation_names(text):
    """The formations a Saskatchewan completion lists ("SPARKY MEMBER [6000] - 50.00%, GENERAL PETROLEUM MEMBER [6200]
    - 50.00%" -> ["Sparky Member", "General Petroleum Member"]), largest share first as given."""
    names = []
    for part in str(text or "").split(","):
        name = re.sub(r"\s*\[\d+\]", "", re.sub(r"\s*-\s*[\d.]+\s*%\s*$", "", part)).strip().title()
        if name and name not in names:
            names.append(name)
    return names


def _wells(conn):
    """One row per licence (BC: WA number) of every province: place, operator, status, field, formation, dormant."""
    w = well_infrastructure.c
    events = pd.read_sql(select(w.well_id, w.province, w.licence_number, w.licensee_ba, w.field_name, w.pool_name,
                                w.status_mode, w.status_type, w.status_fluid).order_by(w.well_id), conn)
    events = events.dropna(subset=["licence_number"])
    events["status"] = [_status(m, k) for m, k in zip(events.status_mode, events.status_type)]
    # events with no status at all (BC's older drilling events) count only when a licence has nothing else
    events["rank"] = events.status.map(RANK).where(events.status_mode.notna() | events.status_type.notna(), 9)
    key = ["province", "licence_number"]
    best = events.sort_values(key + ["rank"]).drop_duplicates(key)[key + ["status", "status_fluid"]]
    last = events.drop_duplicates(key, keep="last")[key + ["licensee_ba"]]
    field = events.dropna(subset=["field_name"]).drop_duplicates(key, keep="last")[key + ["field_name"]]
    pool = events.dropna(subset=["pool_name"]).drop_duplicates(key, keep="last")[key + ["pool_name"]]
    places = pd.read_sql(select(well_locations), conn)
    wells = (places[key].merge(events[key].drop_duplicates(), how="outer")
             .merge(places, how="left").merge(best, how="left").merge(last, how="left").merge(field, how="left")
             .merge(pool, how="left"))
    wells["status"] = wells.status.fillna("other")
    wells["id"] = [map_id(p, n) for p, n in zip(wells.province, wells.licence_number)]
    wells["label"] = [_label(p, n) for p, n in zip(wells.province, wells.licence_number)]
    wells = wells.rename(columns={"licensee_ba": "operator", "field_name": "field", "status_fluid": "fluid"})
    # formation: BC's come from production rows (by zone); Saskatchewan's completions name theirs; Alberta's pool names
    sk = pd.read_sql(select(sk_well_locations.c.well_id, sk_well_locations.c.formation), conn).dropna()
    sk_licence = events[events.province == "SK"].set_index("well_id").licence_number
    sk_form = sk.assign(licence_number=sk.well_id.map(sk_licence)).dropna().drop_duplicates("licence_number")
    sk_names = sk_form.set_index("licence_number").formation.map(sk_formation_names)
    wells["formation"] = np.where(wells.province == "SK", wells.licence_number.map(sk_names.map(_first_or_none)),
                                  wells.pool_name.map(_formation_label))
    wells["sk_formations"] = wells.licence_number.map(sk_names).where(wells.province == "SK")
    inactive = pd.read_sql(select(inactive_well_events), conn)
    flagged = inactive[(inactive.province != "BC") | (inactive.status == "Dormant")]
    wells["dormant"] = pd.MultiIndex.from_frame(wells[key]).isin(pd.MultiIndex.from_frame(flagged[key])).astype(int)
    events = events[["well_id", "province", "licence_number"]].astype({"province": "category"})
    return wells.reset_index(drop=True), events, inactive


PRODUCTS = ("oil_m3", "cond_m3", "gas_e3m3", "water_m3")


def _production_chunks(conn):
    """well_production in chunks (well_id, month, province, the products, formation), through the volume store."""
    return VS.read(conn, well_production, ["well_id", "month", "province", *PRODUCTS, "formation"], chunksize=READ_CHUNK)


def _production(conn, wells, events):
    """The production matrices: one row per well with production (wells["prow"]), one column per month. Each production
    row finds its map well by lookup tables (AB and SK: well event -> licence; BC: WA number), then the matrices are
    filled with bincount, so ~11 million rows take seconds, not minutes."""
    months = VS.months(conn, well_production)
    col = pd.Series(np.arange(len(months)), index=months)
    row_of_key = pd.Series(np.arange(len(wells)), index=(wells.province + "|" + wells.licence_number).values)
    ev = events[events.province != "BC"]
    row_of_event = pd.Series(row_of_key.reindex((ev.province.astype(str) + "|" + ev.licence_number).values).values,
                             index=ev.well_id.values).dropna()
    row_of_event = row_of_event[~row_of_event.index.duplicated()]
    latest = None
    if months:
        latest = months[-1]
    window = [j for j, m in enumerate(months) if latest and m > shift(latest, -WINDOW)]
    window_months = {months[j] for j in window}
    rows, cols, values, formations, bc_pairs = [], [], {k: [] for k in PRODUCTS}, [], []
    for chunk in _production_chunks(conn):
        bc = (chunk.province == "BC").values
        w = np.full(len(chunk), np.nan)
        if (~bc).any():
            w[~bc] = chunk.well_id[~bc].map(row_of_event).values
        if bc.any():
            w[bc] = ("BC|" + chunk.well_id[bc].str.split("-").str[0]).map(row_of_key).values
        keep = ~np.isnan(w)
        chunk = chunk[keep]
        rows.append(w[keep].astype(np.int64))
        cols.append(chunk.month.map(col).values.astype(np.int64))
        for k in PRODUCTS:
            values[k].append(pd.to_numeric(chunk[k], errors="coerce").fillna(0).values.astype(np.float64))
        named = chunk.formation.notna().values & bc[keep]
        if named.any():  # every formation a BC well produced from since 2022 (the formation filter)
            bc_pairs.append(pd.DataFrame({"w": rows[-1][named], "formation": chunk.formation.values[named]}).drop_duplicates())
        recent = chunk.formation.notna().values & chunk.month.isin(window_months).values
        if recent.any():
            f = chunk[recent]
            boe = ((f.oil_m3.fillna(0) + f.cond_m3.fillna(0)) * BBL_PER_M3 + f.gas_e3m3.fillna(0) * BOE_PER_10E3M3_GAS)
            formations.append(pd.DataFrame({"w": rows[-1][recent], "formation": f.formation.values, "boe": boe.values}))
    w = _joined(rows, np.int64)
    c = _joined(cols, np.int64)
    v = {k: _joined(values[k], np.float64) for k in PRODUCTS}
    producing = np.unique(w)
    prow = np.full(len(wells), -1)
    prow[producing] = np.arange(len(producing))
    cells, size = prow[w] * len(months) + c, len(producing) * len(months)
    shape = (len(producing), len(months))
    fill = lambda weights: np.bincount(cells, weights=weights, minlength=size).reshape(shape).astype(np.float32)
    products = {k: fill(v[k]) for k in PRODUCTS}
    matrix = ((products["oil_m3"] + products["cond_m3"]) * BBL_PER_M3
              + products["gas_e3m3"] * BOE_PER_10E3M3_GAS).astype(np.float32)
    # BC's last-12-month boe by formation (BCER's codes, named later), for a selection's formation shares
    if formations:
        form = pd.concat(formations, ignore_index=True)
    else:
        form = pd.DataFrame(columns=["w", "formation", "boe"])
    if len(form):
        form["prow"] = prow[form.w.values.astype(np.int64)]
    else:
        form["prow"] = []
    bc_form = form.groupby(["prow", "formation"], as_index=False).boe.sum()
    if bc_pairs:
        pairs = pd.concat(bc_pairs, ignore_index=True).drop_duplicates()
    else:
        pairs = pd.DataFrame(columns=["w", "formation"])
    return prow, matrix, products, months, window, bc_form, pairs


def _build(conn):
    wells, events, inactive = _wells(conn)
    prow, matrix, products, months, window, bc_form, bc_pairs = _production(conn, wells, events)
    wells["prow"] = prow
    latest = None
    if months:
        latest = months[-1]
    days = np.array([days_in(m) for m in months], dtype=float)
    window_days = 1  # no production at all: every boe/day is 0 anyway
    if latest:
        window_days = sum(days_in(shift(latest, -k)) for k in range(WINDOW))
    boe_12m = np.zeros(len(wells))
    has = prow >= 0
    if window:
        boe_12m[has] = matrix[prow[has]][:, window].sum(axis=1)
    wells["boe_12m"] = boe_12m
    wells["boe_day"] = (wells.boe_12m / window_days).round(1)
    fort = dict(conn.execute(select(bc_codes.c.code, bc_codes.c.description).where(bc_codes.c.table_id == "FORT")).all())
    bc_form["formation"] = [fort_name(fort, f) for f in bc_form.formation]
    # each well's formations, one row per well x formation (the formation filter): Alberta's pool formation, every
    # formation a Saskatchewan completion lists, every one a BC well produced from (BCER's names)
    sk = wells.sk_formations.dropna()
    well_formations = pd.concat([
        pd.DataFrame({"row": np.flatnonzero((wells.province == "AB").values & wells.formation.notna().values)}).assign(
            formation=lambda f: wells.formation.values[f.row.values]),
        pd.DataFrame({"row": np.repeat(sk.index.values, sk.map(len).values.astype(int)),
                      "formation": [n for names in sk for n in names]}),
        pd.DataFrame({"row": bc_pairs.w.values.astype(int),
                      "formation": [fort_name(fort, f) for f in bc_pairs.formation]}),
    ], ignore_index=True).drop_duplicates()
    wells = wells.drop(columns=["sk_formations"])
    named = wells[has & wells.formation.notna() & (wells.province != "BC")]
    formations = pd.concat([bc_form[["prow", "formation", "boe"]],
                            pd.DataFrame({"prow": named.prow, "formation": named.formation, "boe": named.boe_12m})],
                           ignore_index=True)

    facilities = pd.read_sql(select(facility_locations), conn)
    facilities["status_group"] = [facility_status_group(v) for v in facilities.status]
    h = facility_operator_history.c
    history = pd.read_sql(select(h.facility_id, h.province, h.operator_ba, h.operator_name, h.start_month, h.end_month)
                          .order_by(h.facility_id, h.start_month), conn)
    current = history[history.end_month.isna()].drop_duplicates("facility_id", keep="last").set_index("facility_id")
    facilities["operator_ba"] = facilities.facility_id.map(current.operator_ba).fillna(facilities.operator_ba)
    history["previous"] = history.groupby("facility_id").operator_ba.shift()
    moves = history[history.previous.notna() & (history.previous != history.operator_ba)
                    & (history.start_month >= MOVES_FROM)]
    moves = moves.merge(facilities[["facility_id", "latitude", "longitude"]], on="facility_id", how="left")

    # BC facility volumes, kept here: facility_volumes' key starts with the month, so reading one facility scans the
    # table (~1 s); BC's ~50k rows filter in memory in milliseconds (AB and SK facilities are read when asked for)
    facility_vols = VS.read(conn, facility_volumes, ["facility_id", "production_month", "activity_id", "product_id",
                                                     "volume"], {"province": "BC"})
    incidents = pd.read_sql(select(incident_events), conn)
    incidents["key"] = incidents.source + ":" + incidents.incident_id
    pipes, points = _pipelines_frame(conn)
    pipes["status_group"] = [pipeline_status_group(v) for v in pipes.status]
    names = pd.read_sql(select(business_associates.c.ba_code, business_associates.c.legal_name), conn)
    names = names.dropna().drop_duplicates("ba_code")
    groups = _group_names(conn)
    codes = (set(wells.operator.dropna()) | set(facilities.operator_ba.dropna()) | set(incidents.operator_ba.dropna())
             | set(moves.operator_ba) | set(moves.previous) | set(pipes.operator.dropna()))
    name_of = dict(zip(names.ba_code, names.legal_name))
    operators = {c: [name_of.get(c) or c, groups.get(c)] for c in sorted(codes)}
    key = ["province", "licence_number"]
    dormant = inactive.merge(wells[key + ["id", "latitude", "longitude", "operator"]], on=key, how="left")
    dormant["operator"] = dormant.operator.fillna(dormant.operator_ba)
    dormant["id"] = dormant.id.fillna(pd.Series([map_id(p, n) for p, n in zip(dormant.province, dormant.licence_number)],
                                                index=dormant.index))
    points["seg"] = points["seg"].astype(np.int32)
    built = {"wells": wells, "matrix": matrix, "products": products, "formations": formations,
             "months": months, "days": days, "latest": latest, "window": window, "events": events,
             "well_formations": well_formations,
             "facilities": facilities, "facility_volumes": facility_vols, "moves": moves, "pipelines": pipes,
             "pipe_points": points, "incidents": incidents, "dormant": dormant, "operators": operators}
    for name, columns in CATEGORY_COLUMNS.items():
        frame = built[name]
        for column in columns:
            if column in frame:
                frame[column] = frame[column].astype("category")
    return built


def as_text(series):
    """A cached column as plain text again: counting or filling a category column would list absent categories with 0,
    order ties by category, or refuse new values; as text it behaves exactly as before the cache stored categories."""
    if isinstance(series.dtype, pd.CategoricalDtype):
        return series.astype("str")
    return series


def status_keep(df, layer, statuses=None, facility_statuses=None, pipeline_statuses=None):
    """The rows a layer's status filter keeps (wells: their statuses; facilities and pipelines: their status groups);
    None = no filter for that layer. An empty list keeps none."""
    if layer == "wells" and statuses is not None:
        return df.status.isin(statuses).values
    if layer == "facilities" and facility_statuses is not None:
        return df.status_group.isin(facility_statuses).values
    if layer == "pipelines" and pipeline_statuses is not None:
        return df.status_group.isin(pipeline_statuses).values
    return None


def _group_counts(df, groups):
    """{group: rows} for every group (0 where there are none), in the groups' order."""
    counts = as_text(df.status_group).value_counts()
    return {g: int(counts.get(g, 0)) for g in groups}


def row_of(d, item_id):
    """A well's row in d["wells"] (None if it isn't on the map), through the index of the ids made with the cache
    (_data); never stored here, so a request can't leave an index of older wells in a cache rebuilt meanwhile."""
    index = d.get("_id_index")
    if index is None:
        index = pd.Index(d["wells"]["id"])
    at = index.get_indexer([item_id])[0]
    if at < 0:
        return None
    return int(at)


def _matrix_path(stamp, name):
    """A saved matrix's file beside the cache: map.<stamp>.<name>.npy (stamp = the build's, so a newer build never
    writes over files an older one still has open)."""
    return f"{os.path.splitext(CACHE_FILE)[0]}.{stamp}.{name}.npy"


def _mapped(saved):
    """The saved cache with its matrices opened memory-mapped from their files (KeyError / OSError if one is missing)."""
    stamp = saved["_stamp"]
    out = dict(saved)
    out["matrix"] = np.load(_matrix_path(stamp, "matrix"), mmap_mode="r")
    out["products"] = {k: np.load(_matrix_path(stamp, k), mmap_mode="r") for k in saved["_products"]}
    return out


def _saved(key):
    """The cache saved on disk if it was built for `key` (with its matrix files), else None."""
    if not CACHE_FILE or not os.path.exists(CACHE_FILE):
        return None
    try:
        with open(CACHE_FILE, "rb") as f:
            saved = pickle.load(f)
        if saved.get("key") != key:  # saved for older data
            return None
        return _mapped(saved)
    except Exception:  # unreadable (a different pandas, an interrupted write, a missing matrix file): built again
        return None


def _save(cache):
    """Save the cache: the matrices as .npy files, the rest pickled. Returns the cache with its matrices memory-mapped
    from the files (frees their memory), or the cache as it was if it couldn't be saved."""
    if not CACHE_FILE:
        return cache
    try:
        folder = os.path.dirname(CACHE_FILE)
        os.makedirs(folder, exist_ok=True)
        stamp = f"{time.time_ns():x}"
        arrays = {"matrix": cache["matrix"], **cache["products"]}
        for name, array in arrays.items():
            np.save(_matrix_path(stamp, name) + ".tmp.npy", np.ascontiguousarray(array))
            os.replace(_matrix_path(stamp, name) + ".tmp.npy", _matrix_path(stamp, name))
        rest = {k: v for k, v in cache.items() if k not in MATRICES and not k.startswith("_")}
        rest.update(_stamp=stamp, _products=list(cache["products"]))
        with open(CACHE_FILE + ".tmp", "wb") as f:
            pickle.dump(rest, f, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(CACHE_FILE + ".tmp", CACHE_FILE)
        prefix = os.path.basename(os.path.splitext(CACHE_FILE)[0]) + "."
        for f in os.listdir(folder):  # older builds' matrix files (one still open stays until the next save)
            if f.startswith(prefix) and f.endswith(".npy") and f".{stamp}." not in f:
                try:
                    os.remove(os.path.join(folder, f))
                except OSError:
                    pass
        return _mapped(rest)
    except Exception as e:
        print(f"  map_cache: not saved (built again next start): {e}")
        return cache


def _data(report=None):
    """The map's cache for the stored data: kept in memory, else the saved copy, else built (and saved). `report`, a
    list, gets True appended when it had to be built."""
    with get_engine().connect() as conn:
        key = (CACHE_VERSION,) + tuple(tuple(r) for r in conn.execute(select(loads.c.source, loads.c.loaded_at).where(
            loads.c.source.in_(KEY_SOURCES)).order_by(loads.c.source, loads.c.unit)))
        with _lock:
            if _cache.get("key") != key:
                _cache.clear()
                saved = _saved(key)
                if saved is not None:
                    _cache.update(saved)
                else:
                    built = _build(conn)
                    built["key"] = key
                    _cache.update(_save(built))
                    if report is not None:
                        report.append(True)
                _cache["_id_index"] = pd.Index(_cache["wells"]["id"])  # with the cache, under the lock (see row_of)
            return _cache


def prepare():
    """Get the map's cache ready for the stored data (an update's last step, so the map opens at once instead of
    building it on the first visit, ~1 minute): built and saved when the data changed, else nothing to do.
    (built?, seconds)."""
    started, built = time.monotonic(), []
    _data(built)
    return bool(built), time.monotonic() - started


def matrix_rows(d, mask):
    """The production matrices' rows of the wells in `mask`."""
    p = d["wells"].prow.values[mask]
    return p[p >= 0]


def _compact(df, columns):
    """{"fields": [names], "rows": [[values]]} from (field name, DataFrame column) pairs; NaN as None."""
    picked = {}
    for name, column in columns:
        if column in df:
            picked[name] = df[column]
        else:
            picked[name] = None  # a column this layer lacks comes out blank
    out = pd.DataFrame(picked)
    for name in ("lat", "lon"):
        if name in out:
            out[name] = out[name].astype(float).round(5)
    return {"fields": list(out.columns), "rows": out.astype(object).where(out.notna(), None).values.tolist()}


def with_coordinates(df, lat="latitude", lon="longitude"):
    return df[df[lat].notna() & df[lon].notna()]


def _layer_frames(d):
    return {"wells": d["wells"], "facilities": d["facilities"], "incidents": d["incidents"], "dormant": d["dormant"],
            "moves": d["moves"]}


def _keep(df, layer, codes, province=None):
    """The rows of a layer kept by an operator filter (`codes`, None = all) and a province (None = every one)."""
    if province is None:
        keep = np.ones(len(df), dtype=bool)
    else:
        keep = (df.province == province).values
    if codes is None:
        return keep
    if layer == "moves":
        return keep & (df.operator_ba.isin(codes) | df.previous.isin(codes)).values
    return keep & df[OPERATOR_COLUMN[layer]].isin(codes).values


def _formation_mask(d, formation):
    """Which cached wells have `formation` (a bool per well, worked out once per formation); None = no filter."""
    if not formation:
        return None
    masks = d.setdefault("formation_masks", {})
    if formation not in masks:
        wf = d["well_formations"]
        mask = np.zeros(len(d["wells"]), dtype=bool)
        mask[wf.row.values[(wf.formation == formation).values]] = True
        masks[formation] = mask
    return masks[formation]


def _field_mask(d, field):
    """Which cached wells are in `field` (a bool per well, worked out once per field); None = no filter."""
    if not field:
        return None
    masks = d.setdefault("field_masks", {})
    if field not in masks:
        masks[field] = (d["wells"].field == field).values
    return masks[field]


def rate_range(rate):
    """"lo-hi" (avg boe/d; either side may be blank: "500-", "-100") as (lo, hi) floats, None for no filter or one
    that isn't a range."""
    if not rate:
        return None
    parts = str(rate).split("-")
    if len(parts) != 2:
        return None
    bounds = []
    for part in parts:
        part = part.strip()
        if not part:
            bounds.append(None)
            continue
        try:
            bounds.append(float(part))
        except ValueError:
            return None
    if bounds[0] is None and bounds[1] is None:
        return None
    return bounds[0], bounds[1]


def _rate_mask(d, rate):
    """Which cached wells' 12-month average rate (boe_day, avg boe/d) is in the `rate` range: at least its low end and
    below its high end (a bool per well, worked out once per range); None = no filter."""
    bounds = rate_range(rate)
    if bounds is None:
        return None
    masks = d.setdefault("rate_masks", {})
    if bounds not in masks:
        lo, hi = bounds
        values = d["wells"].boe_day.values
        keep = np.ones(len(values), dtype=bool)
        if lo is not None:
            keep &= values >= lo
        if hi is not None:
            keep &= values < hi
        masks[bounds] = keep
    return masks[bounds]


TOP_MAX = 1000  # the most wells the Top filter keeps


def _top_count(top):
    """The Top filter's N as a positive int (at most TOP_MAX), None for no filter or one that isn't a number."""
    try:
        n = int(top)
    except (TypeError, ValueError):
        return None
    if n <= 0:
        return None
    return min(n, TOP_MAX)


DRILLING_FACTS = ("spud_date", "rig_release_date", "drill_days", "td_m")  # any of these = the well has drilling data


HAS_KINDS = ("files", "drilling", "frac", "casing")  # the data a well can be filtered by (Home's Filters, "Data")


@dataclass(frozen=True)
class Has:
    """The Data filter: wells that have every kind of data in `kinds` (HAS_KINDS); `files` = the map ids of the wells with
    shared files the account may see (the routes work it out from the account, sharing.file_counts); `water` = (lo, hi)
    m³ of frac water as disclosed (AB and BC; either end None), from a "water:lo-hi" item."""
    kinds: tuple
    files: frozenset = frozenset()
    water: tuple = None


def has_filter(text, file_wells=()):
    """A Has from "frac,files" (unknown kinds dropped, in HAS_KINDS order) and a "water:lo-hi" range (m³), None when
    nothing is asked for."""
    asked = set()
    if text:
        if isinstance(text, str):
            text = text.split(",")
        asked = {k.strip() for k in text}
    kinds = tuple(k for k in HAS_KINDS if k in asked)
    water = None
    for item in asked:
        if item.startswith("water:"):
            water = rate_range(item[len("water:"):])
    if not kinds and water is None:
        return None
    files = frozenset()
    if "files" in kinds:
        files = frozenset(file_wells)
    return Has(kinds, files, water)


def _has_kind(d, kind, has):
    """A bool per cached well: whether it has that kind of data. Drilling and casing are BC's (bc_well_metrics,
    bc_casings); frac = a frac disclosure (AB and BC: water, proppant, chemicals) or BC frac stages; files = shared files."""
    from .map_well_facts import bc_casing_programs, bc_facts, frac_fluid_totals  # they read the map data, so imported here
    w = d["wells"]
    if kind == "files":
        return w.id.isin(list(has.files)).values
    bc = (w.province == "BC").values
    if kind == "drilling":  # a drilling record with something in it (bc_well_metrics has a row for every BC well)
        drilled = [lic for lic, f in bc_facts(d).items() if any(f.get(k) is not None for k in DRILLING_FACTS)]
        return bc & w.licence_number.isin(drilled).values
    if kind == "casing":
        return bc & w.licence_number.isin(list(bc_casing_programs(d))).values
    disclosed = {f"{p}|{lic}" for p, lic in frac_fluid_totals(d)}
    staged = [lic for lic, f in bc_facts(d).items() if f.get("frac_stages")]
    keys = w.province.astype(str) + "|" + w.licence_number.astype(str)
    return keys.isin(disclosed).values | (bc & w.licence_number.isin(staged).values)


def _has_mask(d, has):
    """Which cached wells have every kind of data the Data filter asks for (worked out once per kind; files per set of
    wells); None = no filter."""
    if has is None:
        return None
    masks = d.setdefault("has_masks", {})
    keep = np.ones(len(d["wells"]), dtype=bool)
    for kind in has.kinds:
        key = kind
        if kind == "files":
            key = ("files", has.files)
        if key not in masks:
            masks[key] = _has_kind(d, kind, has)
        keep = keep & masks[key]
    if has.water is not None:
        key = ("water", has.water)
        if key not in masks:
            masks[key] = _water_kept(d, has.water)
        keep = keep & masks[key]
    return keep


def _water_kept(d, bounds):
    """A bool per cached well: its disclosed frac water (map_well_facts.frac_fluid_totals, the details window's figure)
    at least lo and below hi; a well without any is never kept."""
    from .map_well_facts import frac_fluid_totals
    w = d["wells"]
    water = {f"{p}|{lic}": f.get("water_m3") for (p, lic), f in frac_fluid_totals(d).items() if f.get("water_m3")}
    keys = w.province.astype(str) + "|" + w.licence_number.astype(str)
    values = keys.map(water).to_numpy(dtype=float)
    keep = ~np.isnan(values)
    lo, hi = bounds
    if lo is not None:
        keep &= values >= lo
    if hi is not None:
        keep &= values < hi
    return keep


def wells_mask(d, formation=None, field=None, rate=None, top=None, has=None, codes=None, province=None):
    """The wells kept by the formation, field and rate filters, then with `top` only the N best of those by 12-month
    rate among the wells of `codes` (None = every operator) in `province` (None = every one) that produced (a bool per
    well); None when no filter is set. Top ignores the status ticks and the view: the same N wells everywhere."""
    masks = [m for m in (_formation_mask(d, formation), _field_mask(d, field), _rate_mask(d, rate), _has_mask(d, has))
             if m is not None]
    n = _top_count(top)
    if not masks and n is None:
        return None
    w = d["wells"]
    keep = np.ones(len(w), dtype=bool)
    for m in masks:
        keep = keep & m
    if n is None:
        return keep
    key = (formation, field, rate, n, has, tuple(sorted(codes or [])), province)
    cache = d.setdefault("top_masks", {})
    if key not in cache:
        pool = keep & _keep(w, "wells", codes, province) & (w.boe_day.values > 0)
        rows = np.flatnonzero(pool)
        best = rows[np.argsort(-w.boe_day.values[rows], kind="stable")[:n]]
        chosen = np.zeros(len(w), dtype=bool)
        chosen[best] = True
        cache[key] = chosen
    return cache[key]


def _layer_mask(d, layer, formation=None, field=None, rate=None, top=None, has=None, codes=None, province=None):
    """The wells filters (formation, field, rate, top, has) for one layer's points: the wells themselves, and the inactive /
    dormant wells (the same wells, by id); None = no filter, or a layer they don't apply to."""
    fm = wells_mask(d, formation, field, rate, top, has, codes, province)
    if fm is None or layer not in ("wells", "dormant"):
        return None
    if layer == "wells":
        return fm
    masks = d.setdefault("dormant_masks", {})
    key = (formation, field, rate, top, has, tuple(sorted(codes or [])), province)
    if key not in masks:
        masks[key] = d["dormant"].id.isin(d["wells"].id.values[fm]).values
    return masks[key]


def _fields(d, codes, province, formation=None, field=None, rate=None, top=None, has=None):
    """The fields of the placed wells kept by `codes`, `province` and `formation`, A–Z: [[name, wells], ...]."""
    wells = d["wells"]
    keep = _keep(wells, "wells", codes, province) & wells.latitude.notna().values & wells.field.notna().values
    fm = _formation_mask(d, formation)
    if fm is not None:
        keep &= fm
    counts = as_text(wells.field[keep]).value_counts()
    return [[name, int(n)] for name, n in sorted(counts.items(), key=lambda x: str(x[0]).lower())]


def _formations(d, codes, province, field=None, rate=None, top=None, has=None):
    """The formations of the placed wells kept by `codes`, `province` and `field`, A–Z: [[name, wells], ...]."""
    wells = d["wells"]
    keep = _keep(wells, "wells", codes, province) & wells.latitude.notna().values
    fd = _field_mask(d, field)
    if fd is not None:
        keep &= fd
    wf = d["well_formations"]
    counts = as_text(wf[keep[wf.row.values]].formation).value_counts()
    return [[name, int(n)] for name, n in sorted(counts.items(), key=lambda x: x[0].lower())]


def _extent(frames):
    """[west, south, east, north] of the points in `frames`, from the 1st to the 99th percentile (a few stray
    coordinates far away don't widen it); None when there are none."""
    if not frames:
        return None
    lon = np.concatenate([f.longitude.values.astype(float) for f in frames])
    lat = np.concatenate([f.latitude.values.astype(float) for f in frames])
    if not len(lon):
        return None
    (w, e), (s, n) = np.percentile(lon, [1, 99]), np.percentile(lat, [1, 99])
    return [round(float(w), 4), round(float(s), 4), round(float(e), 4), round(float(n), 4)]


def layers(codes=None, province=None, formation=None, field=None, rate=None, top=None, has=None):
    """The map's summary for every operator (or only `codes`'s) in every province (or one), of the wells with
    `formation` only (None = every well): operator names, the latest month, where the data is (`extent` [west, south,
    east, north]: the wells shown, so picking a formation frames its wells), each layer's count (wells by status), the
    points with no coordinates, each province's wells and facilities (`provinces`, whatever province is picked) and the
    formations of the province and operators shown (`formations`, A–Z with their wells). The points come per view."""
    return json_safe(_layers(codes, province, formation, field, rate, top, has))


def _layers(codes, province=None, formation=None, field=None, rate=None, top=None, has=None):
    d = _data()
    frames = _layer_frames(d)
    fm = wells_mask(d, formation, field, rate, top, has, codes, province)
    counts, provinces, placed_points = {}, {}, {}
    for layer, df in frames.items():
        keep = _keep(df, layer, codes)
        lm = _layer_mask(d, layer, formation, field, rate, top, has, codes, province)
        if lm is not None:
            keep = keep & lm
        everywhere = with_coordinates(df[keep])
        placed = everywhere
        if province is not None:
            placed = everywhere[everywhere.province == province]
        counts[layer] = int(len(placed))
        if layer in ("wells", "facilities"):
            placed_points[layer] = placed
            for name, rows in everywhere.groupby("province"):
                provinces.setdefault(name, {})[layer] = int(len(rows))
    # framed on the wells (the oil and gas regions; BC's facilities include utilities across the province), else facilities
    if len(placed_points.get("wells", [])):
        extent = _extent([placed_points["wells"]])
    else:
        extent = _extent(list(placed_points.values()))
    well_keep = _keep(d["wells"], "wells", codes, province)
    if fm is not None:
        well_keep = well_keep & fm
    wells = d["wells"][well_keep]
    pipes = d["pipelines"][_keep(d["pipelines"].rename(columns={"operator": "operator_ba"}), "facilities", codes, province)]
    top = as_text(with_coordinates(wells).operator).value_counts().head(TOP_COLOURED).index.tolist()
    return {"operators": d["operators"], "latest_month": d["latest"], "extent": extent, "provinces": provinces,
            "top_operators": top, "formations": _formations(d, codes, province, field), "formation": formation,
            "fields": _fields(d, codes, province, formation), "field": field,
            "counts": {**counts, "pipelines": int(len(pipes)),
                       "statuses": as_text(with_coordinates(wells).status).value_counts().to_dict(),
                       "facility_statuses": _group_counts(placed_points.get("facilities", d["facilities"].iloc[0:0]),
                                                          FACILITY_STATUS_GROUPS),
                       "pipeline_statuses": _group_counts(pipes, PIPELINE_STATUS_GROUPS)},
            "unplaced": {"wells": int(wells.latitude.isna().sum()),
                         "facilities": int(d["facilities"][_keep(d["facilities"], "facilities", codes, province)]
                                           .latitude.isna().sum())}}


def _most(frame, column):
    """Each cell's most common value of `column` (None where the cell has none)."""
    counts = frame.dropna(subset=[column]).groupby(["cell", column]).size()
    if counts.empty:
        return pd.Series(dtype=object)
    return counts.reset_index().sort_values(0, ascending=False).drop_duplicates("cell").set_index("cell")[column]


def _grid(df, bbox, wells=False):
    """A view's points as GRID x GRID cells: [lat, lon, count] per non-empty cell, at the cell's points' mean. Well
    cells also carry their wells' most common status and operator and their average boe/day, so the map colours a cell
    the way it colours a well."""
    w, s, e, n = bbox
    lat, lon = df.latitude.values.astype(float), df.longitude.values.astype(float)
    i = np.clip(((lon - w) / max(e - w, 1e-9) * GRID).astype(int), 0, GRID - 1)
    j = np.clip(((lat - s) / max(n - s, 1e-9) * GRID).astype(int), 0, GRID - 1)
    frame = pd.DataFrame({"cell": j * GRID + i, "lat": lat, "lon": lon})
    out = frame.groupby("cell").agg(lat=("lat", "mean"), lon=("lon", "mean"), count=("lat", "size"))
    fields = ["lat", "lon", "count"]
    if wells:
        frame = frame.assign(status=df.status.values, operator=df.operator.values, boe_day=df.boe_day.values)
        out["status"] = _most(frame, "status")
        out["operator"] = _most(frame, "operator")
        out["boe_day"] = frame.groupby("cell").boe_day.mean().round(1)
        fields += ["status", "operator", "boe_day"]
    out["lat"], out["lon"] = out.lat.round(5), out.lon.round(5)
    return {"fields": fields, "rows": out[fields].astype(object).where(out[fields].notna(), None).values.tolist()}


def view(bbox, codes=None, statuses=None, layers=None, province=None, formation=None, field=None, rate=None, top=None, has=None, facility_statuses=None,
         pipeline_statuses=None):
    """The points in a view (`bbox` = [west, south, east, north] in degrees) for every layer switched on (`layers`;
    None = all), of every operator or only `codes`, in every province or one, wells of `statuses` only (None = all):
    each layer's points as compact
    rows when VIEW_LIMITS or fewer are in the view, else `grids[layer]` (GRID x GRID cells with their counts) and no
    points. `totals` = each layer's points in the view."""
    w, s, e, n = bbox
    d = _data()
    out, grids, totals = {}, {}, {}
    for layer, df in _layer_frames(d).items():
        if layers is not None and layer not in layers:
            out[layer] = {"fields": [f for f, _ in POINT_FIELDS[layer]], "rows": []}
            continue
        lat, lon = df.latitude.values.astype(float), df.longitude.values.astype(float)
        mask = _keep(df, layer, codes, province) & (lon >= w) & (lon <= e) & (lat >= s) & (lat <= n)
        sm = status_keep(df, layer, statuses, facility_statuses)
        if sm is not None:
            mask &= sm
        lm = _layer_mask(d, layer, formation, field, rate, top, has, codes, province)  # wells (and inactive wells) with that formation and field only
        if lm is not None:
            mask &= lm
        chosen = df[mask]
        totals[layer] = int(mask.sum())
        if totals[layer] > VIEW_LIMITS[layer]:
            grids[layer] = _grid(chosen, bbox, wells=layer == "wells")
            chosen = chosen.iloc[0:0]
        out[layer] = _compact(chosen, POINT_FIELDS[layer])
    return json_safe({**out, "grids": grids, "totals": totals, "latest_month": d["latest"]})


def search(text, codes=None, limit=SEARCH_LIMIT, province=None):
    """Wells and facilities whose id, licence, name or location contains `text` (case-insensitive), placed ones only,
    exact ids first: [{kind, id, label, sub, lat, lon}]."""
    q = str(text or "").strip().lower()
    if len(q) < 2:
        return []
    d = _data()
    found = []
    for kind, layer, df, columns, id_column, label in (
            ("well", "wells", d["wells"], ["id", "licence_number", "well_name", "surface_location"], "id", "well_name"),
            ("facility", "facilities", d["facilities"], ["facility_id", "facility_name", "location"], "facility_id",
             "facility_name")):
        placed = with_coordinates(df[_keep(df, layer, codes, province)])
        hit = np.zeros(len(placed), dtype=bool)
        exact = np.zeros(len(placed), dtype=bool)
        for c in columns:
            values = placed[c].astype("string").str.lower()
            hit |= values.str.contains(q, regex=False).fillna(False).values
            exact |= (values == q).fillna(False).values
        rows = placed[hit].assign(exact_match=exact[hit]).sort_values("exact_match", ascending=False).head(limit)
        for r in rows.itertuples():
            ident = getattr(r, id_column)
            # the line under the name: a well's licence label ("WA 12345") and surface location, a facility's id
            if kind == "well":
                code = r.label
                sub = r.label
                if isinstance(r.surface_location, str):
                    sub += f" · {r.surface_location}"
            else:
                code = ident
                sub = ident
            name = getattr(r, label)
            if not (isinstance(name, str) and name):  # no name: the licence label or id
                name = code
            found.append({"kind": kind, "id": ident, "label": name, "sub": sub,
                          "lat": float(r.latitude), "lon": float(r.longitude), "exact": bool(r.exact_match)})
    found.sort(key=lambda f: not f["exact"])
    return json_safe([{k: v for k, v in f.items() if k != "exact"} for f in found[:limit]])


def _orders(d):
    """The order the map steps through points (worked out once per cache): wells best producers first (average boe/day,
    none last, then by id), facilities by name."""
    if "step_orders" not in d:
        wells, facilities = d["wells"], d["facilities"]
        boe = wells.boe_day.astype(float).fillna(-1).values
        d["step_orders"] = (np.lexsort((wells.id.astype(str).values, -boe)),
                            np.lexsort((facilities.facility_id.astype(str).values,
                                        facilities.facility_name.fillna("").astype(str).str.lower().values)))
    return d["step_orders"]


def filtered_rows(d, codes=None, statuses=None, layers=None, province=None, formation=None, field=None, rate=None, top=None, has=None, bbox=None,
              facility_statuses=None):
    """The rows of the cached wells and facilities the map's filters keep (placed ones, inside `bbox` when given), in
    the stepper's order (wells best producers first, facilities by name): (well rows, facility rows). A layer not in
    `layers` (None = both) keeps none. The stepper, the table and its CSV all use this, so they always agree."""
    shown = lambda layer: layers is None or layer in layers
    well_order, facility_order = _orders(d)
    out = []
    for layer, df, order in (("wells", d["wells"], well_order), ("facilities", d["facilities"], facility_order)):
        keep = np.zeros(len(df), dtype=bool)
        if shown(layer):
            lat, lon = df.latitude.values.astype(float), df.longitude.values.astype(float)
            keep = _keep(df, layer, codes, province) & ~np.isnan(lat) & ~np.isnan(lon)
            if bbox is not None:
                w, s, e, n = bbox
                keep &= (lon >= w) & (lon <= e) & (lat >= s) & (lat <= n)
            sm = status_keep(df, layer, statuses, facility_statuses)
            if sm is not None:
                keep &= sm
            if layer == "wells":
                fm = wells_mask(d, formation, field, rate, top, has, codes, province)
                if fm is not None:
                    keep &= fm
        out.append(order[keep[order]])
    return tuple(out)


def _pipelines_frame(conn):
    """(pipelines, every route point as arrays lon / lat / seg = the pipeline's row, with `start` = where each part
    begins) for drawing and for selections. Points are flat arrays, not Python lists: Alberta has ~2.8 million."""
    pipes = pd.read_sql(select(pipeline_segments), conn).rename(columns={"operator_ba": "operator"})
    lon, lat, seg, start = [], [], [], []
    for row, paths in enumerate(pipes.paths):
        if not paths:
            continue
        for part in json.loads(paths):
            xy = np.asarray(part, dtype=float)
            if xy.ndim != 2 or len(xy) < 2:
                continue
            lon.append(xy[:, 0])
            lat.append(xy[:, 1])
            seg.append(np.full(len(xy), row))
            first = np.zeros(len(xy), dtype=bool)
            first[0] = True
            start.append(first)
    points = {"lon": _joined(lon, float), "lat": _joined(lat, float), "seg": _joined(seg, int),
              "start": _joined(start, bool)}
    bounds = np.searchsorted(points["seg"], np.arange(len(pipes) + 1))  # each row's points: [bounds[r], bounds[r + 1])
    pipes = pipes.drop(columns=["paths"])
    pipes["first"], pipes["last"] = bounds[:-1], bounds[1:]
    return pipes, points
