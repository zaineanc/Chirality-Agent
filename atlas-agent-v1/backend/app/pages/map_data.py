import calendar
import io
import json
import os
import pickle
import re
import threading
import time
import zipfile
from dataclasses import dataclass
from datetime import date, timedelta
import numpy as np
import pandas as pd
from sqlalchemy import select, func, case
from ...db import volume_store as VS
from ...db import (get_engine, loads, well_locations, well_infrastructure, bc_well_metrics, well_production, bc_completions, bc_well_injection,
                 facility_locations, facility_volumes, facility_operator_history, incident_events, bc_incidents,
                 inactive_well_events, business_associates, bc_codes, aer_frac_disclosures, bcer_frac_disclosures, frac_chemicals, bc_casings, pipeline_segments, ab_pipelines, sk_pipelines,
                 sk_well_locations, sk_incidents, bc_pipelines)
from ...core.config import DATA_DIR
from ...db.connection import LOCAL_SQLITE_URL, DatabaseSettings
from .incident_log import _group_names
from ...core.metrics import BBL_PER_M3, BOE_PER_10E3M3_GAS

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


def _plain(value):
    """`value` with NaN / pandas NA as None and numpy numbers as Python ones, all the way down (JSON has no NaN)."""
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, np.generic):
        value = value.item()
    if value is pd.NA or value is pd.NaT or (isinstance(value, float) and value != value):
        return None
    return value


def _number(value):
    """`value` as a float, None where it is missing (None, NaN or pandas NA)."""
    if pd.isna(value):
        return None
    return float(value)


def _joined(parts, dtype):
    """The numpy arrays in `parts` end to end as `dtype` (an empty array when there are none)."""
    if not parts:
        return np.zeros(0, dtype=dtype)
    return np.concatenate(parts).astype(dtype, copy=False)


def _fort_name(fort, code):
    """BCER's name of a formation code from its FORT list ({code: name}), title case; the code itself when unlisted."""
    if code in fort:
        return fort[code].title()
    return code


def _first_or_none(names):
    """The first of a list, None for an empty one."""
    if names:
        return names[0]
    return None


def _days(month):
    return calendar.monthrange(int(month[:4]), int(month[5:7]))[1]


def _month_back(month, n):
    y, m = int(month[:4]), int(month[5:7]) - n
    while m < 1:
        y, m = y - 1, m + 12
    return f"{y}-{m:02d}"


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


def _km(lat1, lon1, lat2, lon2):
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


# ---------- the cache ----------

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
    window = [j for j, m in enumerate(months) if latest and m > _month_back(latest, WINDOW)]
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
    days = np.array([_days(m) for m in months], dtype=float)
    window_days = 1  # no production at all: every boe/day is 0 anyway
    if latest:
        window_days = sum(_days(_month_back(latest, k)) for k in range(WINDOW))
    boe_12m = np.zeros(len(wells))
    has = prow >= 0
    if window:
        boe_12m[has] = matrix[prow[has]][:, window].sum(axis=1)
    wells["boe_12m"] = boe_12m
    wells["boe_day"] = (wells.boe_12m / window_days).round(1)
    fort = dict(conn.execute(select(bc_codes.c.code, bc_codes.c.description).where(bc_codes.c.table_id == "FORT")).all())
    bc_form["formation"] = [_fort_name(fort, f) for f in bc_form.formation]
    # each well's formations, one row per well x formation (the formation filter): Alberta's pool formation, every
    # formation a Saskatchewan completion lists, every one a BC well produced from (BCER's names)
    sk = wells.sk_formations.dropna()
    well_formations = pd.concat([
        pd.DataFrame({"row": np.flatnonzero((wells.province == "AB").values & wells.formation.notna().values)}).assign(
            formation=lambda f: wells.formation.values[f.row.values]),
        pd.DataFrame({"row": np.repeat(sk.index.values, sk.map(len).values.astype(int)),
                      "formation": [n for names in sk for n in names]}),
        pd.DataFrame({"row": bc_pairs.w.values.astype(int),
                      "formation": [_fort_name(fort, f) for f in bc_pairs.formation]}),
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


def _as_text(series):
    """A cached column as plain text again: counting or filling a category column would list absent categories with 0,
    order ties by category, or refuse new values; as text it behaves exactly as before the cache stored categories."""
    if isinstance(series.dtype, pd.CategoricalDtype):
        return series.astype("str")
    return series


def _status_keep(df, layer, statuses=None, facility_statuses=None, pipeline_statuses=None):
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
    counts = _as_text(df.status_group).value_counts()
    return {g: int(counts.get(g, 0)) for g in groups}


def _row_of(d, item_id):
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
        print(f"[map] cache not saved (built again next start): {e}")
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
                _cache["_id_index"] = pd.Index(_cache["wells"]["id"])  # with the cache, under the lock (see _row_of)
            return _cache


def prepare():
    """Get the map's cache ready for the stored data (an update's last step, so the map opens at once instead of
    building it on the first visit, ~1 minute): built and saved when the data changed, else nothing to do.
    (built?, seconds)."""
    started, built = time.monotonic(), []
    _data(built)
    return bool(built), time.monotonic() - started


def _rows_of(d, mask):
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


def _placed(df, lat="latitude", lon="longitude"):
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


def _rate_range(rate):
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
    bounds = _rate_range(rate)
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
    shared files the account may see (the routes work it out from the account, sharing.file_counts)."""
    kinds: tuple
    files: frozenset = frozenset()


def has_filter(text, file_wells=()):
    """A Has from "frac,files" (unknown kinds dropped, in HAS_KINDS order), None when no kind is asked for."""
    asked = set()
    if text:
        if isinstance(text, str):
            text = text.split(",")
        asked = {k.strip() for k in text}
    kinds = tuple(k for k in HAS_KINDS if k in asked)
    if not kinds:
        return None
    files = frozenset()
    if "files" in kinds:
        files = frozenset(file_wells)
    return Has(kinds, files)


def _has_kind(d, kind, has):
    """A bool per cached well: whether it has that kind of data. Drilling and casing are BC's (bc_well_metrics,
    bc_casings); frac = a frac disclosure (AB and BC: water, proppant, chemicals) or BC frac stages; files = shared files."""
    w = d["wells"]
    if kind == "files":
        return w.id.isin(list(has.files)).values
    bc = (w.province == "BC").values
    if kind == "drilling":  # a drilling record with something in it (bc_well_metrics has a row for every BC well)
        drilled = [lic for lic, f in _bc_facts(d).items() if any(f.get(k) is not None for k in DRILLING_FACTS)]
        return bc & w.licence_number.isin(drilled).values
    if kind == "casing":
        return bc & w.licence_number.isin(list(_bc_casings(d))).values
    disclosed = {f"{p}|{lic}" for p, lic in _frac_fluids(d)}
    staged = [lic for lic, f in _bc_facts(d).items() if f.get("frac_stages")]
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
    return keep


def _wells_mask(d, formation=None, field=None, rate=None, top=None, has=None, codes=None, province=None):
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
    fm = _wells_mask(d, formation, field, rate, top, has, codes, province)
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
    counts = _as_text(wells.field[keep]).value_counts()
    return [[name, int(n)] for name, n in sorted(counts.items(), key=lambda x: str(x[0]).lower())]


def _formations(d, codes, province, field=None, rate=None, top=None, has=None):
    """The formations of the placed wells kept by `codes`, `province` and `field`, A–Z: [[name, wells], ...]."""
    wells = d["wells"]
    keep = _keep(wells, "wells", codes, province) & wells.latitude.notna().values
    fd = _field_mask(d, field)
    if fd is not None:
        keep &= fd
    wf = d["well_formations"]
    counts = _as_text(wf[keep[wf.row.values]].formation).value_counts()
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


# ---------- what the map shows ----------

def layers(codes=None, province=None, formation=None, field=None, rate=None, top=None, has=None):
    """The map's summary for every operator (or only `codes`'s) in every province (or one), of the wells with
    `formation` only (None = every well): operator names, the latest month, where the data is (`extent` [west, south,
    east, north]: the wells shown, so picking a formation frames its wells), each layer's count (wells by status), the
    points with no coordinates, each province's wells and facilities (`provinces`, whatever province is picked) and the
    formations of the province and operators shown (`formations`, A–Z with their wells). The points come per view."""
    return _plain(_layers(codes, province, formation, field, rate, top, has))


def _layers(codes, province=None, formation=None, field=None, rate=None, top=None, has=None):
    d = _data()
    frames = _layer_frames(d)
    fm = _wells_mask(d, formation, field, rate, top, has, codes, province)
    counts, provinces, placed_points = {}, {}, {}
    for layer, df in frames.items():
        keep = _keep(df, layer, codes)
        lm = _layer_mask(d, layer, formation, field, rate, top, has, codes, province)
        if lm is not None:
            keep = keep & lm
        everywhere = _placed(df[keep])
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
    top = _as_text(_placed(wells).operator).value_counts().head(TOP_COLOURED).index.tolist()
    return {"operators": d["operators"], "latest_month": d["latest"], "extent": extent, "provinces": provinces,
            "top_operators": top, "formations": _formations(d, codes, province, field), "formation": formation,
            "fields": _fields(d, codes, province, formation), "field": field,
            "counts": {**counts, "pipelines": int(len(pipes)),
                       "statuses": _as_text(_placed(wells).status).value_counts().to_dict(),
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
        sm = _status_keep(df, layer, statuses, facility_statuses)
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
    return _plain({**out, "grids": grids, "totals": totals, "latest_month": d["latest"]})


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
        placed = _placed(df[_keep(df, layer, codes, province)])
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
    return _plain([{k: v for k, v in f.items() if k != "exact"} for f in found[:limit]])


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


def _filtered(d, codes=None, statuses=None, layers=None, province=None, formation=None, field=None, rate=None, top=None, has=None, bbox=None,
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
            sm = _status_keep(df, layer, statuses, facility_statuses)
            if sm is not None:
                keep &= sm
            if layer == "wells":
                fm = _wells_mask(d, formation, field, rate, top, has, codes, province)
                if fm is not None:
                    keep &= fm
        out.append(order[keep[order]])
    return tuple(out)


# The map's table (Home's bottom panel): per kind, (field, cached column, CSV header); operator_name is looked up
TABLE_COLUMNS = {
    "wells": [("id", "id", "Map id"), ("label", "label", "Well"), ("name", "well_name", "Name"),
              ("operator", "operator", "Operator code"), ("operator_name", None, "Operator"), ("status", "status", "Status"),
              ("field", "field", "Field"), ("formation", "formation", "Formation"), ("province", "province", "Province"),
              ("boe_day", "boe_day", "Production (average boe/day, last 12 months)"),
              ("boe_12m", "boe_12m", "Production (boe, last 12 months)"), ("licence", "licence_number", "Licence"),
              ("fluid", "fluid", "Fluid"), ("pool", "pool_name", "Pool"), ("spud", "@spud", "Spud date"),
              ("direction", "@direction", "Direction"), ("md", "@td_m", "Measured depth (m, BC)"),
              ("reach", "@reach_m", "Reach, surface to bottom hole (m, BC)"), ("drill_days", "@drill_days", "Drilling days, spud to rig release (BC)"),
              ("drill_rate", "@metres_per_day", "Drill rate (m/day, BC)"), ("stages", "@frac_stages", "Frac stages (BC)"),
              ("treated", "@treated_m", "Treated length (m, BC)"),
              ("prod_casing", "@prod_casing_mm", "Production casing or liner, deepest string (mm, BC)"),
              ("liner", "@liner_mm", "Liner (mm, BC)"),
              ("frac_water", "@frac_water_m3", "Frac water (m3, AER and BCER disclosures)"),
              ("proppant", "@frac_proppant_t", "Proppant (t; BC estimated from mass shares)"), ("inactive", "dormant", "Inactive"),
              ("location", "surface_location", "Surface location"), ("lat", "latitude", "Latitude"),
              ("lon", "longitude", "Longitude")],
    "facilities": [("id", "facility_id", "Facility"), ("name", "facility_name", "Name"), ("type", "facility_type", "Type"),
                   ("operator", "operator_ba", "Operator code"), ("operator_name", None, "Operator"),
                   ("status", "status", "Status"), ("province", "province", "Province"), ("location", "location", "Location"),
                   ("lat", "latitude", "Latitude"), ("lon", "longitude", "Longitude")]}
TABLE_PAGE = 100


_extra_lock = threading.Lock()


def _well_extra(d):
    """{(province, licence): (first spud date, direction)} for the table, read once per map data: from the well records
    (any HORIZONTAL event makes the well horizontal), BC's well metrics where those are blank."""
    with _extra_lock:
        if "_well_extra" not in d:
            with get_engine().connect() as conn:
                w = well_infrastructure.c
                spud = func.nullif(func.trim(w.spud_date), "")
                way = func.upper(func.nullif(func.trim(w.drill_direction), ""))
                first = pd.read_sql(select(w.province, w.licence_number, func.min(spud).label("spud"),
                                           func.max(case((way == "HORIZONTAL", 1), else_=0)).label("hz"),
                                           func.min(way).label("direction"))
                                    .group_by(w.province, w.licence_number), conn)
                bc = pd.read_sql(select(bc_well_metrics.c.wa_num, bc_well_metrics.c.spud_date, bc_well_metrics.c.horizontal), conn)
            first["direction"] = first.direction.str.title().where(first.hz != 1, "Horizontal")
            first = first.astype(object).where(first.notna(), None)
            extra = dict(zip(zip(first.province, first.licence_number), zip(first.spud, first.direction)))
            for r in bc.itertuples(index=False):
                spud, direction = extra.get(("BC", r.wa_num), (None, None))
                if not spud:
                    spud = r.spud_date or None
                if not direction:
                    direction = None
                    if r.horizontal == 1:
                        direction = "Horizontal"
                extra[("BC", r.wa_num)] = (spud, direction)
            d["_well_extra"] = extra
        return d["_well_extra"]


# A BC well's drilling and completion facts (bc_well_metrics, worked out as Benchmarks does: bc_benchmark.derive) for its
# Details and the map's table: (key in the derived frame, field name)
BC_FACTS = ("spud_date", "rig_release_date", "drill_days", "days_per_well", "td_m", "reach_m", "metres_per_day",
            "days_per_1000m", "rig", "contractor", "target_formation", "target_top_md", "target_top_tvd", "frac_stages",
            "treated_m", "stage_spacing", "frac_first", "frac_last", "frac_days", "stages_per_day", "rr_to_frac",
            "first_prod_month", "boe_12", "boe_12_per_100m", "water_per_boe_12", "pad_id", "campaign_wells")


def _bc_facts(d):
    """{WA number: {fact: value}} for every BC well in bc_well_metrics, read once per map data (empty without the table:
    an older database); the target formation by BCER's name."""
    with _extra_lock:
        if "_bc_facts" not in d:
            from .bc_benchmark import derive
            try:
                with get_engine().connect() as conn:
                    m = pd.read_sql(select(bc_well_metrics), conn)
                    fort = dict(conn.execute(select(bc_codes.c.code, bc_codes.c.description).where(
                        bc_codes.c.table_id == "FORT")).all())
            except Exception:
                m = None
            facts = {}
            if m is not None and len(m):
                m = derive(m)
                m["target_formation"] = [_fort_name(fort, f) for f in m.target_formation]
                m["drill_days"] = pd.to_numeric(m.drill_days, errors="coerce")
                # reach = surface to bottom hole, straight; one longer than the hole itself is a bad coordinate
                m["reach_m"] = pd.to_numeric(m.reach_m, errors="coerce").where(lambda v: ~(v > m.td_m))
                rows = m[["wa_num", *BC_FACTS]].astype(object).where(m[["wa_num", *BC_FACTS]].notna(), None)
                for r in rows.itertuples(index=False):
                    facts[r[0]] = dict(zip(BC_FACTS, r[1:]))
            d["_bc_facts"] = facts
        return d["_bc_facts"]


def _frac_fluids(d):
    """{(province, licence): {water_m3, proppant_t, estimated, disclosures, first, last, stages}} from the regulators'
    frac disclosures (AER as reported, BC's proppant estimated): a well's water and proppant added up over its
    disclosures, its stages the largest one disclosed (a second filing for the same job repeats them, with no volumes);
    read once per map data (empty without the tables)."""
    with _extra_lock:
        if "_frac_fluids" not in d:
            out = {}
            try:
                with get_engine().connect() as conn:
                    ab = pd.read_sql(select(aer_frac_disclosures), conn)
                    bc = pd.read_sql(select(bcer_frac_disclosures), conn)
            except Exception:
                ab = bc = None
            frames = []
            if ab is not None and len(ab):
                frames.append(("AB", ab.rename(columns={"licence_number": "licence", "start_date": "first_date"})
                               .assign(last_date=ab.end_date.fillna(ab.start_date)), False))
            if bc is not None and len(bc):
                frames.append(("BC", bc.rename(columns={"wa_num": "licence", "frac_date": "first_date"})
                               .assign(last_date=bc.frac_date, stages=None), True))
            for province, f, estimated in frames:
                f["stages"] = pd.to_numeric(f.stages, errors="coerce")
                g = f.groupby("licence").agg(water_m3=("water_m3", "sum"), proppant_t=("proppant_t", "sum"),
                                             proppant_n=("proppant_t", "count"), disclosures=("first_date", "size"),
                                             first=("first_date", "min"), last=("last_date", "max"),
                                             stages=("stages", "max"), stages_n=("stages", "count"))
                for licence, r in g.iterrows():
                    proppant = None
                    if r.proppant_n:
                        proppant = round(float(r.proppant_t), 1)
                    stages = None
                    if r.stages_n:
                        stages = int(r.stages)
                    water = None
                    if r.water_m3 > 0:
                        water = round(float(r.water_m3), 1)
                    out[(province, licence)] = {"water_m3": water, "proppant_t": proppant, "estimated": estimated,
                                                "disclosures": int(r.disclosures), "first": r["first"], "last": r["last"],
                                                "stages": stages}
            d["_frac_fluids"] = out
        return d["_frac_fluids"]


def _chemicals_of(conn, province, licence):
    """A well's frac chemicals (frac_chemicals: every ingredient of its disclosures), newest job first, disclosure order
    within a job: [{date, purpose, filed, trade, supplier, ingredient, cas, pct, pct_additive, kg}], or None without any
    (read per well, not cached: ~760,000 rows in all). A database built before the table has none."""
    c = frac_chemicals.c
    try:
        rows = conn.execute(select(c.job_date, c.purpose, c.purpose_filed, c.trade_name, c.supplier, c.ingredient, c.cas,
                                   c.pct_fluid, c.pct_additive, c.mass_kg)
                            .where((c.province == province) & (c.licence == licence))
                            .order_by(c.job_date.desc(), c.seq)).all()
    except Exception:
        return None
    if not rows:
        return None
    keys = ("date", "purpose", "filed", "trade", "supplier", "ingredient", "cas", "pct", "pct_additive", "kg")
    return [dict(zip(keys, r)) for r in rows]


def frac_days(start, end):
    """A frac job's length in days, start and end counted (1 for a one-day job; None without a start)."""
    if not start:
        return None
    first = date.fromisoformat(start)
    last = first
    if end:
        last = date.fromisoformat(end)
    return max((last - first).days + 1, 1)


def _frac_jobs_of(conn, province, licence):
    """A well's frac jobs from the regulators' disclosures, newest first: [{date, end, days, stages, water_m3,
    proppant_t, estimated}] (BC files one frac date: end = date; its proppant is estimated), or None without any."""
    try:
        if province == "AB":
            a = aer_frac_disclosures.c
            rows = conn.execute(select(a.start_date, a.end_date, a.stages, a.water_m3, a.proppant_t)
                                .where(a.licence_number == licence)).all()
            estimated = 0
        elif province == "BC":
            b = bcer_frac_disclosures.c
            found = conn.execute(select(b.frac_date, b.water_m3, b.proppant_t).where(b.wa_num == licence)).all()
            # BC files one frac date and no stage count
            rows = [(day, day, None, water, proppant) for day, water, proppant in found]
            estimated = 1
        else:
            return None
    except Exception:  # a database built before the frac tables
        return None
    jobs = [{"date": start, "end": end or start, "days": frac_days(start, end), "stages": stages, "water_m3": water,
             "proppant_t": proppant, "estimated": estimated} for start, end, stages, water, proppant in rows]
    if not jobs:
        return None
    return sorted(jobs, key=lambda j: j["date"], reverse=True)


def _bc_casings(d):
    """{WA number: [string, ...]} of every BC well's casing program (bc_casings, shallowest shoe first; each string
    {type, size_mm, grade, shoe_md, liner_top_md, joints, set_date, cement}), read once per map data (empty without the
    table)."""
    with _extra_lock:
        if "_bc_casings" not in d:
            out = {}
            try:
                with get_engine().connect() as conn:
                    c = pd.read_sql(select(bc_casings).order_by(bc_casings.c.wa_num, bc_casings.c.event, bc_casings.c.seq), conn)
            except Exception:
                c = None
            if c is not None and len(c):
                c = c.astype(object).where(c.notna(), None)
                for r in c.itertuples(index=False):
                    out.setdefault(r.wa_num, []).append({
                        "type": r.casing_type, "size_mm": r.size_mm, "grade": r.grade, "shoe_md": r.shoe_md,
                        "liner_top_md": r.liner_top_md, "joints": r.joints, "set_date": r.set_date, "cement": r.cement})
            d["_bc_casings"] = out
        return d["_bc_casings"]


def _casings_of(d, province, licence):
    """A BC well's casing program (None elsewhere or without one)."""
    if province != "BC":
        return None
    return _bc_casings(d).get(licence)


def _casing_list(casings, province, licence):
    """A BC well's strings from the cache (none outside BC: licences of other provinces aren't WA numbers)."""
    if province != "BC":
        return None
    return casings.get(licence)


def _casing_columns(strings):
    """A well's (production casing mm, liner mm) for the table: the deepest production or liner string's size, and the
    liner's size when it ran one (None for none)."""
    if not strings:
        return None, None
    lowest = [s for s in strings if s["type"] in ("PROD", "LINE") and s["size_mm"] is not None]
    prod = None
    if lowest:
        prod = max(lowest, key=lambda s: s["shoe_md"] or 0)["size_mm"]
    liners = [s for s in strings if s["type"] == "LINE" and s["size_mm"] is not None]
    liner = None
    if liners:
        liner = liners[-1]["size_mm"]
    return prod, liner


def _well_facts(d, province, licence):
    """A well's drilling and completion facts (BC only), None without any."""
    if province != "BC":
        return None
    return _bc_facts(d).get(licence)


def _table_frame(d, kind, rows):
    """The table's columns for those rows of a kind's cache (in that order); "@" columns from _well_extra."""
    df = d[kind].iloc[rows]
    names = {c: v[0] for c, v in d["operators"].items()}
    if kind == "wells":
        operator = "operator"
        extra = _well_extra(d)
        keys = list(zip(df.province, df.licence_number))
    else:
        operator = "operator_ba"
        extra, keys = {}, []
    looked = {"@spud": [extra.get(k, (None, None))[0] for k in keys],
              "@direction": [extra.get(k, (None, None))[1] for k in keys]}
    if kind == "wells":  # frac water and proppant (AB and BC), then BC's drilling and completion facts ("@<fact>")
        fluids = _frac_fluids(d)
        looked["@frac_water_m3"] = [(fluids.get(k) or {}).get("water_m3") for k in keys]
        looked["@frac_proppant_t"] = [(fluids.get(k) or {}).get("proppant_t") for k in keys]
        casings = _bc_casings(d)
        columns = [_casing_columns(_casing_list(casings, p, lic)) for p, lic in keys]
        looked["@prod_casing_mm"] = [c[0] for c in columns]
        looked["@liner_mm"] = [c[1] for c in columns]
        facts = _bc_facts(d)
        for name, column, _ in TABLE_COLUMNS[kind]:
            if column and column.startswith("@") and column not in looked:
                fact = column[1:]
                looked[column] = [_fact(facts, p, lic, fact) for p, lic in keys]
    columns = {}
    for name, column, _ in TABLE_COLUMNS[kind]:
        if column is None:  # operator_name: the operator code's name
            columns[name] = df[operator].map(names).values
        elif column in looked:
            columns[name] = looked[column]
        else:
            columns[name] = df[column].values
    return pd.DataFrame(columns)


def _fact(facts, province, licence, fact):
    """One BC well's fact for the table (None elsewhere or without it)."""
    if province != "BC":
        return None
    return (facts.get(licence) or {}).get(fact)


def _table_rows(d, kind, codes, statuses, province, formation, field, rate, top, has, bbox, sort, desc, selection=None,
                facility_statuses=None):
    if kind not in TABLE_COLUMNS:
        raise ValueError(f"no table for {kind!r}")
    if selection is not None:
        check_shapes(selection.get("shapes") or [])
    names = [f for f, _, _ in TABLE_COLUMNS[kind]]
    if sort is not None and sort not in names:
        raise ValueError(f"can't sort by {sort!r}")
    rows_w, rows_f = _filtered(d, codes, statuses, [kind], province, formation, field, rate, top, has, bbox, facility_statuses)
    if kind == "wells":
        rows = rows_w
    else:
        rows = rows_f
    if selection is not None:  # the points picked and those inside the drawn areas, as a selection counts them
        masks = _select(d, selection.get("wells") or [], selection.get("facilities") or [], selection.get("shapes") or [],
                        codes, statuses, [kind], province, formation, field, rate, top, has, facility_statuses)
        if kind == "wells":
            mask = masks[0]
        else:
            mask = masks[1]
        rows = rows[mask[rows]]
    if sort is None:
        return rows
    key = _table_frame(d, kind, rows)[sort]
    if not pd.api.types.is_numeric_dtype(key):  # text sorts ignoring case; empty text counts as blank (last)
        text = key.astype(str).str.strip()
        key = text.str.lower().where(key.notna() & (text != ""))
    order = key.sort_values(ascending=not desc, na_position="last", kind="stable").index.values
    return rows[order]


def table(kind, page=0, size=TABLE_PAGE, sort=None, desc=False, codes=None, statuses=None, province=None, formation=None,
          field=None, rate=None, top=None, has=None, bbox=None, selection=None, facility_statuses=None):
    """One page of the map's table: the wells or facilities (`kind`) the filters keep (only a `selection`'s, {wells,
    facilities, shapes}, when given), in the stepper's order or sorted by `sort` (a field; `desc` = largest / Z first,
    blanks last). {kind, total, page, pages, size, fields, rows}."""
    d = _data()
    rows = _table_rows(d, kind, codes, statuses, province, formation, field, rate, top, has, bbox, sort, desc, selection,
                       facility_statuses)
    pages = max(1, -(-len(rows) // size))
    page = min(max(int(page), 0), pages - 1)
    frame = _table_frame(d, kind, rows[page * size:(page + 1) * size])
    for c in ("lat", "lon"):
        frame[c] = frame[c].astype(float).round(5)
    return _plain({"kind": kind, "total": int(len(rows)), "page": page, "pages": pages, "size": size,
                   "fields": list(frame.columns), "rows": frame.astype(object).where(frame.notna(), None).values.tolist()})


def table_csv(kind, sort=None, desc=False, codes=None, statuses=None, province=None, formation=None, field=None, rate=None, top=None, has=None, bbox=None,
              selection=None, facility_statuses=None):
    """Every row of the map's table as CSV text (headers in words), in the table's order."""
    d = _data()
    rows = _table_rows(d, kind, codes, statuses, province, formation, field, rate, top, has, bbox, sort, desc, selection,
                       facility_statuses)
    frame = _table_frame(d, kind, rows)
    frame.columns = [header for _, _, header in TABLE_COLUMNS[kind]]
    return frame.to_csv(index=False)


def step(index=None, codes=None, statuses=None, layers=None, province=None, formation=None, field=None, rate=None, top=None, has=None,
         facility_statuses=None):
    """The points the map's filters keep, one at a time: wells (of `codes`, `statuses`, `province`, `formation`, `field`, placed
    ones) best producers first, then facilities (of `codes`, `province`), each only while its layer is shown (`layers`,
    None = both). `index` wraps both ways (-1 = the last); None = the counts only. {index, total, wells, facilities,
    item: {kind, id, label, name, status, boe_day, lat, lon} or None}."""
    d = _data()
    wells, facilities = d["wells"], d["facilities"]
    rows_w, rows_f = _filtered(d, codes, statuses, layers, province, formation, field, rate, top, has, facility_statuses=facility_statuses)
    total = len(rows_w) + len(rows_f)
    out = {"index": None, "total": total, "wells": len(rows_w), "facilities": len(rows_f), "item": None}
    if index is None or not total:
        return _plain(out)
    i = index % total
    out["index"] = i
    if i < len(rows_w):
        r = wells.iloc[rows_w[i]]
        out["item"] = {"kind": "well", "id": r.id, "label": r.label, "name": r.well_name, "status": r.status,
                       "boe_day": r.boe_day, "lat": float(r.latitude), "lon": float(r.longitude)}
    else:
        r = facilities.iloc[rows_f[i - len(rows_w)]]
        out["item"] = {"kind": "facility", "id": r.facility_id, "label": r.facility_id, "name": r.facility_name,
                       "status": r.status, "boe_day": None, "lat": float(r.latitude), "lon": float(r.longitude)}
    return _plain(out)


def check_shapes(shapes):
    """Raises ValueError for a shape with fewer than 3 points or coordinates off the globe."""
    for shape in shapes:
        if len(shape) < 3:
            raise ValueError("a shape needs at least 3 points")
        for point in shape:
            if len(point) != 2 or not (-180 <= point[0] <= 180 and -90 <= point[1] <= 90):
                raise ValueError(f"not a longitude, latitude pair: {point}")


def _select(d, wells, facilities, shapes, codes, statuses=None, layers=None, province=None, formation=None, field=None, rate=None, top=None, has=None,
            facility_statuses=None, pipeline_statuses=None):
    """Masks over the cached wells, facilities and incidents for a selection, plus one well mask per shape. Only what
    the map shows counts: `codes` (an operator filter), `statuses` (the wells' statuses shown) and `layers` (the layers
    switched on); None = no such filter."""
    w, f, i = d["wells"], d["facilities"], d["incidents"]
    in_shapes = lambda df: [inside(df.longitude.values.astype(float), df.latitude.values.astype(float), s) for s in shapes]
    w_shapes, f_shapes, i_shapes = in_shapes(w), in_shapes(f), in_shapes(i)
    # the points picked by id, plus those inside any shape (incidents are only ever picked by a shape)
    w_mask = w.id.isin(wells).values
    f_mask = f.facility_id.isin(facilities).values
    i_mask = np.zeros(len(i), dtype=bool)
    if shapes:
        w_mask = w_mask | np.logical_or.reduce(w_shapes)
        f_mask = f_mask | np.logical_or.reduce(f_shapes)
        i_mask = np.logical_or.reduce(i_shapes)
    def shown(layer, df, operator):
        if layers is None or layer in layers:
            keep = np.ones(len(df), dtype=bool)
        else:
            keep = np.zeros(len(df), dtype=bool)  # its layer is off: none of its points count
        if codes is not None:
            keep &= df[operator].isin(codes).values
        if province is not None:
            keep &= (df.province == province).values
        sm = _status_keep(df, layer, statuses, facility_statuses, pipeline_statuses)
        if sm is not None:
            keep &= sm
        if layer == "wells" and (formation or field or rate or top or has):
            keep &= _wells_mask(d, formation, field, rate, top, has, codes, province)
        return keep
    w_keep, f_keep = shown("wells", w, "operator"), shown("facilities", f, "operator_ba")
    i_mask &= shown("incidents", i, "operator_ba")
    # pipelines: those with a route point inside a drawn area (counted whole)
    pipes, points = d["pipelines"], d["pipe_points"]
    p_mask = np.zeros(len(pipes), dtype=bool)
    if shapes and len(points["seg"]):
        box = [(min(p[0] for p in s), min(p[1] for p in s), max(p[0] for p in s), max(p[1] for p in s)) for s in shapes]
        near = np.logical_or.reduce([(points["lon"] >= b[0]) & (points["lon"] <= b[2]) & (points["lat"] >= b[1])
                                     & (points["lat"] <= b[3]) for b in box])
        idx = np.flatnonzero(near)
        hit = np.logical_or.reduce([inside(points["lon"][idx], points["lat"][idx], s) for s in shapes])
        p_mask[np.unique(points["seg"][idx[hit]])] = True
    p_mask &= shown("pipelines", pipes, "operator")
    return (w_mask & w_keep, f_mask & f_keep, i_mask, [m & w_keep for m in w_shapes], [m & f_keep for m in f_shapes],
            p_mask)


def selection(wells, facilities, shapes, codes=None, statuses=None, layers=None, province=None, formation=None, field=None, rate=None, top=None, has=None,
              facility_statuses=None, pipeline_statuses=None):
    """Combined numbers for the listed well and facility IDs plus everything inside any of `shapes` ([[lon, lat], ...]
    each), of what the map shows (see _select); a point in several counts once. Production is the wells'
    (well_production), never facility totals."""
    check_shapes(shapes)
    return _plain(_selection(wells, facilities, shapes, codes, statuses, layers, province, formation, field, rate, top, has,
                             facility_statuses, pipeline_statuses))


def _pipe_kind(pipes):
    """A pipeline's kind for a selection's lengths: its type (BC, SK), else its substance (Alberta gives no type)."""
    return _as_text(pipes.line_type).fillna(_as_text(pipes.substance)).fillna("Other")


def _selection(wells, facilities, shapes, codes, statuses, layers, province=None, formation=None, field=None, rate=None, top=None, has=None,
               facility_statuses=None, pipeline_statuses=None):
    d = _data()
    w_mask, f_mask, i_mask, w_shapes, f_shapes, p_mask = _select(d, wells, facilities, shapes, codes, statuses, layers,
                                                                 province, formation, field, rate, top, has, facility_statuses,
                                                                 pipeline_statuses)
    chosen_pipes = d["pipelines"][p_mask]
    by_type = (chosen_pipes.groupby(_pipe_kind(chosen_pipes)).length_m.sum() / 1000).sort_values(ascending=False)
    w, m, days, latest = d["wells"], d["matrix"], d["days"], d["latest"]
    rows = _rows_of(d, w_mask)
    chosen = w[w_mask]
    latest_boe = 0.0
    if latest:
        latest_boe = float(m[rows, -1].sum() / days[-1])

    def latest_boe_day(mask):  # the boe/day of those wells in the latest month (0 with no production data)
        if not latest:
            return 0.0
        return round(float(m[_rows_of(d, mask), -1].sum() / days[-1]), 1)

    since = (date.today() - timedelta(days=INCIDENT_YEARS * 365)).isoformat()
    incidents = d["incidents"][i_mask]
    selected_facilities = set(d["facilities"].facility_id[f_mask])
    by_operator = chosen.groupby("operator").boe_12m.sum()
    total = by_operator.sum()
    operators = [[c, d["operators"].get(c, [c])[0], round(float(v / total), 4)]
                 for c, v in by_operator.sort_values(ascending=False).items() if total and v > 0]
    return {
        "totals": {"wells": int(w_mask.sum()), "by_status": _as_text(chosen.status).value_counts().to_dict(),
                   "dormant": int(chosen.dormant.sum()), "facilities": int(f_mask.sum()),
                   "boe_day_latest": round(latest_boe, 1), "incidents_5y": int((incidents.date >= since).sum()),
                   "moves_since_2022": int(d["moves"].facility_id.isin(selected_facilities).sum()),
                   "pipeline_km": round(float(chosen_pipes.length_m.sum()) / 1000, 1), "unplaced": 0},
        "pipelines": [[t, round(float(km), 1)] for t, km in by_type.items() if km > 0],
        "latest_month": latest,
        "monthly": {"months": d["months"], "boe_day": [round(float(v), 1) for v in m[rows].sum(axis=0, dtype=np.float64) / days]},
        "operators": operators,
        "shapes": [{"wells": int(ws.sum()), "facilities": int(fs.sum()), "boe_day_latest": latest_boe_day(ws)}
                   for ws, fs in zip(w_shapes, f_shapes)],
    }


TOP_WELLS = 10
TOP_OPERATORS = 5


def selection_details(wells, facilities, shapes, codes=None, statuses=None, layers=None, province=None, formation=None, field=None, rate=None, top=None, has=None,
                      facility_statuses=None, pipeline_statuses=None):
    """The selection's "More details": monthly volumes per product (per day: oil and condensate in bbl, gas in 10³m³,
    water in m³, boe) and wells reporting; the largest operators' monthly boe/day; formation shares (last 12 months);
    the largest wells; facilities by type; incidents (5 years) and operator changes since 2022 (month × seller
    × buyer), for the same selection as `selection`."""
    check_shapes(shapes)
    return _plain(_selection_details(wells, facilities, shapes, codes, statuses, layers, province, formation, field, rate, top, has,
                                     facility_statuses, pipeline_statuses))


FLUID_NAMES = {"CR-OIL": "Oil", "OIL": "Oil", "GAS": "Gas", "WATER": "Water", "CR-BIT": "Bitumen", "BIT": "Bitumen",
               "COND": "Condensate", "CO2": "CO2", "STEAM": "Steam", "LIQ": "Liquids"}
MIX_TOP = 12  # bars per breakdown; the rest go into "Other"


def _fluid_name(code):
    """A well's fluid code as a word ("CR-OIL" → "Oil"); a code without a known name stays as filed; blank stays blank."""
    if not isinstance(code, str):
        return code
    return FLUID_NAMES.get(code, code)


def _counted(values, top=MIX_TOP):
    """[[label, n]] largest first, the rest summed into "Other" (blank values left out)."""
    counts = values.dropna()
    counts = counts[counts.astype(str).str.strip() != ""].value_counts()
    out = [[str(k), int(v)] for k, v in counts.head(top).items()]
    rest = int(counts.iloc[top:].sum())
    if rest:
        out.append(["Other", rest])
    return out


def _km_by(pipes, by, top=MIX_TOP):
    """[[label, km]] of the pipelines grouped by `by` (a series), largest first, the rest as "Other"."""
    km = (pipes.length_m.groupby(by.fillna("Other")).sum() / 1000).sort_values(ascending=False)
    km = km[km > 0]
    out = [[str(k), round(float(v), 1)] for k, v in km.head(top).items()]
    rest = float(km.iloc[top:].sum())
    if rest:
        out.append(["Other", round(rest, 1)])
    return out


def _mix(d, chosen, pipes, w_mask):
    """A selection's breakdowns for More details' Mix charts: its wells by fluid (Petrinex / BCER fluid, named), by
    drilling direction (the table's: any horizontal event = horizontal) and by formation (the formation filter's list:
    Alberta's pool formation, every one a Saskatchewan completion or a BC well produced from, so a well can count in
    several); its pipelines' km by status and by substance."""
    wf = d["well_formations"]
    in_selection = np.isin(wf.row.values, np.flatnonzero(w_mask))
    fluid = _as_text(chosen.fluid).str.upper().map(_fluid_name)
    extra = _well_extra(d)
    direction = pd.Series([(extra.get((p, n)) or (None, None))[1] for p, n in zip(chosen.province, chosen.licence_number)],
                          dtype=object)
    return {"wells_by_fluid": _counted(fluid), "wells_by_direction": _counted(direction),
            "wells_by_formation": _counted(_as_text(wf.formation[in_selection])),
            "pipelines_by_status": _km_by(pipes, _as_text(pipes.status_group)),
            "pipelines_by_substance": _km_by(pipes, _as_text(pipes.substance))}


def _selection_details(wells, facilities, shapes, codes, statuses, layers, province=None, formation=None, field=None, rate=None, top=None, has=None,
                       facility_statuses=None, pipeline_statuses=None):
    d = _data()
    w_mask, f_mask, i_mask, _, _, p_mask = _select(d, wells, facilities, shapes, codes, statuses, layers, province, formation,
                                                   field, rate, top, has, facility_statuses, pipeline_statuses)
    days, m = d["days"], d["matrix"]
    rows = _rows_of(d, w_mask)
    monthly = {"months": d["months"], **_monthly_products(d, rows)}
    chosen = d["wells"][w_mask]
    names = lambda c: d["operators"].get(c, [c])[0]
    top_ops = chosen.groupby("operator").boe_12m.sum().sort_values(ascending=False)
    top_ops = top_ops[top_ops > 0].head(TOP_OPERATORS)
    operators_monthly = [{"operator": c, "name": names(c),
                          "boe_day": [round(float(v), 1) for v in m[_rows_of(d, w_mask & (d["wells"].operator == c).values)]
                                      .sum(axis=0, dtype=np.float64) / days]}
                         for c in top_ops.index]
    f = d["formations"]
    by_formation = f[f.prow.isin(rows)].groupby("formation").boe.sum().sort_values(ascending=False)
    share_total = by_formation.sum()
    best = chosen[chosen.boe_12m > 0].sort_values("boe_12m", ascending=False).head(TOP_WELLS)
    chosen_f = d["facilities"][f_mask]
    since = (date.today() - timedelta(days=INCIDENT_YEARS * 365)).isoformat()
    inc = d["incidents"][i_mask]
    inc = inc[inc.date >= since].sort_values("date", ascending=False)
    mv = d["moves"][d["moves"].facility_id.isin(set(chosen_f.facility_id))]
    mv = mv.groupby(["start_month", "previous", "operator_ba"], as_index=False).facility_id.nunique()
    return {
        "monthly": monthly, "operators_monthly": operators_monthly,
        "formations": [[n, round(float(v / share_total), 4)] for n, v in by_formation.items() if share_total and v > 0],
        "top_wells": [[r.id, r.well_name or r.label, names(r.operator), r.status, float(r.boe_day)] for r in best.itertuples()],
        "liability": _liability(d, chosen, names),
        "facilities_by_type": [[t, int(n)] for t, n in _as_text(chosen_f.facility_type).fillna("Unknown").value_counts().items()],
        **_mix(d, chosen, d["pipelines"][p_mask], w_mask),
        "incidents": [{"id": r.key, "date": r.date, "product": r.substance, "volume_m3": r.volume_released,
                       "operator": r.operator_name} for r in inc.itertuples()],
        "moves": [{"month": r.start_month, "from": r.previous, "from_name": names(r.previous), "to": r.operator_ba,
                   "to_name": names(r.operator_ba), "facilities": int(r.facility_id)}
                  for r in mv.sort_values("start_month").itertuples()],
    }


LIABILITY_WELLS = 50  # the longest-inactive wells a selection lists


def _liability(d, chosen, names):
    """The selection's inactive (AB, Directive 013) and dormant (BC) wells, for its More details: how many, Alberta's
    non-compliant ones, years inactive (median, and 10+), the operators holding most, and the longest-inactive wells
    first ([id, name, operator, since, kind, status]). Empty counts without any."""
    x = d["dormant"]
    x = x[x.id.isin(set(chosen.id))]
    out = {"wells": int(len(x)), "ab_inactive": int((x.kind == "AB inactive").sum()),
           "ab_non_compliant": int(((x.kind == "AB inactive") & (_as_text(x.status) == "Non Compliant")).sum()),
           "bc_dormant": int((x.kind == "BC dormant").sum()), "median_years": None, "over_10_years": 0,
           "by_operator": [], "oldest": []}
    if not len(x):
        return out
    since = pd.to_datetime(x.since, errors="coerce")
    years = (pd.Timestamp(date.today()) - since).dt.days / 365.25
    if years.notna().any():
        out["median_years"] = round(float(years.median()), 1)
        out["over_10_years"] = int((years >= 10).sum())
    held = x.groupby("operator").size().sort_values(ascending=False).head(TOP_OPERATORS)
    out["by_operator"] = [[names(c), int(n)] for c, n in held.items()]
    label = dict(zip(chosen.id, chosen.well_name.fillna(chosen.label)))
    oldest = x.assign(_since=since).sort_values("_since", na_position="last").head(LIABILITY_WELLS)
    out["oldest"] = [[r.id, label.get(r.id) or r.id, names(r.operator), r.since, r.kind, r.status]
                     for r in oldest.itertuples()]
    return out


def _monthly_products(d, rows):
    """The production matrices' rows summed per month, per day: boe, oil and condensate (bbl), gas (10³m³), water (m³),
    and the wells reporting."""
    days, m, p = d["days"], d["matrix"], d["products"]
    total = lambda k: p[k][rows].sum(axis=0, dtype=np.float64)
    per_day = lambda k, digits: [round(float(v), digits) for v in total(k) / days]
    return {"boe_day": [round(float(v), 1) for v in m[rows].sum(axis=0, dtype=np.float64) / days],
            "oil_bbl_day": [round(float(v) * BBL_PER_M3, 1) for v in total("oil_m3") / days],
            "cond_bbl_day": [round(float(v) * BBL_PER_M3, 1) for v in total("cond_m3") / days],
            "gas_e3m3_day": per_day("gas_e3m3", 2), "water_m3_day": per_day("water_m3", 1),
            "wells_reporting": [int(v) for v in (m[rows] > 0).sum(axis=0)]}


def compare(groups, statuses=None, layers=None, province=None, formation=None, field=None, rate=None, top=None, has=None, details=False, picks=None,
            scopes=None):
    """Home's Compare panel: for each group of BA codes (an operator's company group), its wells as the map shows
    them (the province, formation, field and status filters; none while the wells layer is off), with their production
    summed per month (_monthly_products: the wells' own volumes, never facility totals), and by producing month
    (compare_wells). A group whose scope is "picked" takes only its operator's wells among `picks` (well IDs picked on
    the map, whatever the filters); "auto" = "picked" when any of them is its operator's, else "all"; each group lists
    its operator's picks ([id, name]) whatever its scope. With `details` (its More details window), each group's wells by status, formation
    shares (last 12 months) and largest wells too."""
    d = _data()
    w = d["wells"]
    if layers is None or "wells" in layers:
        keep = np.ones(len(w), dtype=bool)
    else:
        keep = np.zeros(len(w), dtype=bool)  # the wells layer is off: no wells
    if province is not None:
        keep &= (w.province == province).values
    status = _status_keep(w, "wells", statuses)
    if status is not None:
        keep &= status
    if formation or field or rate or top or has:
        keep &= _wells_mask(d, formation, field, rate, top, has, set().union(*[set(c) for c in groups]), province)
    out, masks, chosen_scopes = [], [], []
    picked_ids = w.id.isin(picks or []).values
    for k, codes in enumerate(groups):
        operator = w.operator.isin(list(codes)).values
        mine = operator & picked_ids
        asked = "all"
        if scopes and k < len(scopes):
            asked = scopes[k]
        scope = "all"
        if asked == "picked" or (asked == "auto" and mine.any()):
            scope = "picked"
        if scope == "picked":
            mask = mine
        else:
            mask = keep & operator
        masks.append(mask)
        chosen_scopes.append(scope)
        rows = _rows_of(d, mask)
        named = w[mine]
        group = {"wells": int(mask.sum()), "monthly": _monthly_products(d, rows),
                 "picks": [[i, n or label] for i, n, label in zip(named.id, named.well_name, named.label)]}
        if details:
            chosen = w[mask]
            f = d["formations"]
            by_formation = f[f.prow.isin(rows)].groupby("formation").boe.sum().sort_values(ascending=False)
            share_total = by_formation.sum()
            top = chosen[chosen.boe_12m > 0].sort_values("boe_12m", ascending=False).head(TOP_WELLS)
            group.update({
                "by_status": _as_text(chosen.status).value_counts().to_dict(),
                "formations": [[n, round(float(v / share_total), 4)] for n, v in by_formation.items() if share_total and v > 0],
                "top_wells": [[r.id, r.well_name or r.label, r.status, float(r.boe_day)] for r in top.itertuples()]})
        out.append(group)
    by_month, place = compare_wells(d, masks, chosen_scopes)
    for group, extra in zip(out, by_month):
        group.update(extra)
    return _plain({"months": d["months"], "latest_month": d["latest"], "groups": out, "place": place})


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
        with get_engine().connect() as conn:
            rows = conn.execute(select(c.wa_num, c.first_prod_month, c.reach_m, c.frac_stages)).all()
        found = {r[0]: (r[1] or None, _number(r[2]), _number(r[3])) for r in rows}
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
    rows = _rows_of(d, np.logical_or.reduce(masks))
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


def wells_in(shapes, codes, statuses=None, layers=None, province=None, formation=None, field=None, rate=None, top=None, has=None):
    """The IDs of the wells of the operators `codes` inside any of `shapes` (Compare's Area pick), of the wells the map
    shows (its status ticks, wells layer, province, formation and field), at most PICKS_MAX."""
    check_shapes(shapes)
    d = _data()
    w = d["wells"]
    keep = w.operator.isin(list(codes)).values & w.longitude.notna().values
    if layers is not None and "wells" not in layers:
        return []
    if province is not None:
        keep &= (w.province == province).values
    status = _status_keep(w, "wells", statuses)
    if status is not None:
        keep &= status
    if formation or field or rate or top or has:
        keep &= _wells_mask(d, formation, field, rate, top, has, codes, province)
    lon, lat = w.longitude.values.astype(float), w.latitude.values.astype(float)
    inside_any = np.zeros(len(w), dtype=bool)
    for s in shapes:
        inside_any |= inside(lon, lat, s)
    return [str(i) for i in w.id.values[keep & inside_any][:PICKS_MAX]]


def export_zip(wells, facilities, shapes, codes=None, statuses=None, layers=None, province=None, formation=None, field=None, rate=None, top=None, has=None,
               facility_statuses=None, pipeline_statuses=None):
    """A zip with selected_wells.csv (one row per selected well) and monthly_totals.csv (the selection's boe/day per
    month), for the same selection as `selection`."""
    check_shapes(shapes)
    d = _data()
    w_mask = _select(d, wells, facilities, shapes, codes, statuses, layers, province, formation, field, rate, top, has,
                     facility_statuses, pipeline_statuses)[0]
    m, days = d["matrix"], d["days"]
    rows = _rows_of(d, w_mask)
    chosen = d["wells"][w_mask].copy()
    chosen["operator_name"] = _as_text(chosen.operator).map(lambda c: d["operators"].get(c, [None])[0])
    latest = np.zeros(len(chosen))
    has = chosen.prow.values >= 0
    if d["latest"]:
        latest[has] = m[chosen.prow.values[has], -1] / days[-1]
    chosen["boe_day_latest"] = latest.round(1)
    columns = {"id": "map_id", "province": "province", "licence_number": "licence", "well_name": "well_name",
               "operator": "operator", "operator_name": "operator_name", "status": "status", "dormant": "inactive_or_dormant",
               "latitude": "latitude", "longitude": "longitude", "boe_day": "boe_per_day_12m",
               "boe_day_latest": "boe_per_day_latest"}
    monthly = pd.DataFrame({"month": d["months"], "boe_per_day": (m[rows].sum(axis=0, dtype=np.float64) / days).round(1),
                            "wells_reporting": (m[rows] > 0).sum(axis=0)})
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("selected_wells.csv", chosen[list(columns)].rename(columns=columns).to_csv(index=False))
        z.writestr("monthly_totals.csv", monthly.to_csv(index=False))
    return out.getvalue()


def _records(df):
    return df.astype(object).where(df.notna(), None).to_dict("records")


def detail(kind, item_id):
    """One point's details and history: kind well (a map well id), facility (its Petrinex or BCER id), incident
    ("source:id"), pipeline (its segment id), land_sale ("<province>|<parcel>") or right ("<province>|<id>"); None
    if unknown."""
    if kind == "land_sale":   # its own table, not the map's cached frames
        from .land_sales import detail as land_sale_detail
        return _plain(land_sale_detail(item_id))
    if kind == "right":
        from .mineral_rights import detail as right_detail
        return _plain(right_detail(item_id))
    d = _data()
    readers = {"well": _well_detail, "facility": _facility_detail, "incident": _incident_detail,
               "pipeline": _pipeline_detail}
    if kind not in readers:
        return None
    with get_engine().connect() as conn:
        return _plain(readers[kind](conn, d, item_id))


# ---------- pipelines ----------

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


def _route(points, row, tolerance=None, decimals=5):
    """A pipeline's parts as [[[lon, lat], ...], ...] from the flat point arrays. With `tolerance` (degrees), points
    that fall in the same tolerance-sized cell as the point before are dropped (each part keeps its first and last), so
    a route has about one point per screen pixel at the zoom it is drawn at."""
    a, b = row["first"], row["last"]
    xy = np.column_stack([points["lon"][a:b], points["lat"][a:b]])
    cuts = list(np.flatnonzero(points["start"][a:b])) + [b - a]
    parts = []
    for i, j in zip(cuts[:-1], cuts[1:]):
        part = xy[i:j]
        if tolerance and len(part) > 2:
            cell = np.round(part / tolerance)
            keep = np.ones(len(part), dtype=bool)
            keep[1:] = np.any(cell[1:] != cell[:-1], axis=1)
            keep[-1] = True
            part = part[keep]
        parts.append(np.round(part, decimals).tolist())
    return parts


def _text(value):
    """A cell as text or None (missing values are None, NaN or pandas NA depending on the column's type)."""
    if isinstance(value, str) and value:
        return value
    return None


def pipelines(codes=None, bbox=None, limit=PIPELINE_LIMIT, province=None, zoom=None, pipeline_statuses=None):
    """The pipeline layer as GeoJSON (MultiLineString per segment; properties id, province, operator, operator_name,
    type, substance, status, length_m), every operator's or only `codes`'s, in `bbox` ([west, south, east, north];
    None = everywhere). At most `limit` segments (PIPELINE_LIMIT at most), the longest first, with `partial` when some
    were left out. With `zoom` (the map's), routes are thinned to about one point per pixel and rounded to match:
    zoomed out to a province that keeps ~5% of the points."""
    limit = min(limit, PIPELINE_LIMIT)
    tolerance, decimals = None, 5
    if zoom is not None:
        tolerance = 360 / (256 * 2 ** zoom)  # degrees per pixel at that zoom
    if tolerance:
        # one decimal finer than a pixel, 3 to 5 decimals
        decimals = int(min(5, max(3, np.ceil(-np.log10(tolerance)) + 1)))
    d = _data()
    pipes, points = d["pipelines"], d["pipe_points"]
    if codes is None:
        keep = np.ones(len(pipes), dtype=bool)
    else:
        # a copy: pandas hands the mask out read-only, and it is narrowed in place below
        keep = pipes.operator.isin(codes).to_numpy(copy=True)
    if province is not None:
        keep &= (pipes.province == province).values
    if pipeline_statuses is not None:
        keep &= _status_keep(pipes, "pipelines", pipeline_statuses=pipeline_statuses)
    if bbox is not None and len(points["seg"]):
        w, s, e, n = bbox
        near = (points["lon"] >= w) & (points["lon"] <= e) & (points["lat"] >= s) & (points["lat"] <= n)
        in_view = np.zeros(len(pipes), dtype=bool)
        in_view[np.unique(points["seg"][near])] = True
        keep &= in_view
    chosen = pipes[keep]
    partial = len(chosen) > limit
    if partial:
        chosen = chosen.sort_values("length_m", ascending=False).head(limit)
    # properties made JSON-safe; coordinates are plain floats already (walking millions of them would take seconds)
    features = [{"type": "Feature",
                 "geometry": {"type": "MultiLineString", "coordinates": _route(points, r, tolerance, decimals)},
                 "properties": _plain({"id": r["segment_id"], "province": r["province"], "operator": _text(r["operator"]),
                                       "operator_name": _text(r["operator_name"]),
                                       "type": _text(r["line_type"]) or _text(r["substance"]),
                                       "substance": _text(r["substance"]), "status": _text(r["status"]),
                                       "length_m": r["length_m"]})}
                for r in chosen.to_dict("records")]
    return {"type": "FeatureCollection", "features": features, "partial": bool(partial), "total": int(keep.sum())}


def _pipeline_detail(conn, d, segment_id):
    rows = d["pipelines"][d["pipelines"].segment_id == segment_id]
    if rows.empty:
        return None
    r = rows.iloc[0]
    out = {"kind": "pipeline", "id": segment_id, "province": r.province, "operator": r.operator,
           "operator_name": r.operator_name, "type": r.line_type or r.substance, "substance": r.substance,
           "status": r.status, "length_m": r.length_m, "approval_date": r.approval_date, "cancel_date": r.cancel_date}
    if r.province == "BC":
        extra = conn.execute(select(bc_pipelines.c.authority, bc_pipelines.c.project_number)
                             .where(bc_pipelines.c.segment_id == segment_id)).first()
        out.update(authority=None, project=None)
        if extra:
            out.update(authority=extra.authority, project=extra.project_number)
    elif r.province == "AB":
        a = ab_pipelines.c
        extra = conn.execute(select(a.licence_line, a.diameter_mm, a.material, a.from_location, a.to_location)
                             .where(a.segment_id == segment_id)).first()
        if extra:
            out.update(licence=extra.licence_line, diameter_mm=extra.diameter_mm, material=extra.material,
                       from_location=extra.from_location, to_location=extra.to_location)
    else:
        extra = conn.execute(select(sk_pipelines.c.licence, sk_pipelines.c.name)
                             .where(sk_pipelines.c.segment_id == segment_id)).first()
        if extra:
            out.update(licence=extra.licence, name=extra.name)
    return out


# ---------- details ----------

def _well_detail(conn, d, item_id):
    w = d["wells"]
    at = _row_of(d, item_id)
    if at is None:
        return None
    r = w.iloc[at]
    province, licence = r.province, r.licence_number
    lat, lon = _number(r.latitude), _number(r.longitude)
    events = d["events"][(d["events"].province == province) & (d["events"].licence_number == licence)]
    if province == "BC":  # BC's production rows are per completion event: "<WA number>-<event>"
        ids = [f"{licence}-{e}" for e in _bc_events(conn, licence)]
    else:
        ids = list(events.well_id)
    raw = VS.read(conn, well_production, ["month", "formation", "gas_e3m3", "oil_m3", "cond_m3", "water_m3",
                                          "water_inj_m3", "gas_inj_e3m3", "steam_inj_m3"],
                  {"well_id": ids, "province": province})
    volumes = ["gas_e3m3", "oil_m3", "cond_m3", "water_m3"]
    raw[volumes] = raw[volumes].fillna(0)
    raw["boe"] = (raw.oil_m3 + raw.cond_m3) * BBL_PER_M3 + raw.gas_e3m3 * BOE_PER_10E3M3_GAS
    if province == "BC":  # the formations it produced from since 2022, largest (boe) first, by BCER's names
        names = dict(conn.execute(select(bc_codes.c.code, bc_codes.c.description).where(bc_codes.c.table_id == "FORT")).all())
        by_formation = raw.dropna(subset=["formation"]).groupby("formation").boe.sum().sort_values(ascending=False)
        formations = [_fort_name(names, f) for f in by_formation.index]
    else:
        formations = []
        if isinstance(r.formation, str):
            formations = [r.formation]
    prod = raw[["month"] + volumes].groupby("month", as_index=False).sum().sort_values("month")
    boe = (prod.oil_m3 + prod.cond_m3) * BBL_PER_M3 + prod.gas_e3m3 * BOE_PER_10E3M3_GAS
    if province == "BC":
        c = bc_completions.c
        fracs = len(conn.execute(select(c.work_key).where((c.wa_num == licence) & (c.activity == "FRAC"))).all())
        j = bc_well_injection.c
        injection = pd.read_sql(select(j.kind, j.volume).where(j.wa_num == licence), conn).groupby("kind").volume.sum()
        injection = {k: round(float(v), 1) for k, v in injection.items()}
    else:
        fracs = None
        injection = {label: round(float(raw[column].sum()), 1) for column, label in
                     (("water_inj_m3", "water injected m3"), ("gas_inj_e3m3", "gas injected e3m3"),
                      ("steam_inj_m3", "steam injected m3")) if raw[column].fillna(0).sum() > 0}
    site = None
    if isinstance(r.surface_location, str):
        site = r.surface_location
    f = d["facilities"]
    linked = set(conn.execute(select(well_infrastructure.c.linked_facility_id).where(
        well_infrastructure.c.well_id.in_(list(events.well_id) or [""]))).scalars()) - {None}
    # the facilities linked to its events, and those at its surface location
    keep = f.facility_id.isin(linked)
    if site:
        keep = keep | ((f.location == site) & (f.province == province))
    facilities = f[keep]
    dormant = d["dormant"][(d["dormant"].province == province) & (d["dormant"].licence_number == licence)]
    nearby = []
    if lat is not None and len(d["incidents"]):
        i = _placed(d["incidents"])
        box = (i.latitude.between(lat - 0.02, lat + 0.02)) & (i.longitude.between(lon - 0.04, lon + 0.04))
        i = i[box]
        km = _km(lat, lon, i.latitude.values.astype(float), i.longitude.values.astype(float))
        close = i.assign(km=km)[km <= NEARBY_KM].sort_values("km")
        nearby = [{"id": x.key, "date": x.date, "product": x.substance, "km": round(float(x.km), 2)}
                  for x in close.itertuples()]
    spuds = sorted(v for (v,) in conn.execute(select(well_infrastructure.c.spud_date).where(
        (well_infrastructure.c.province == province) & (well_infrastructure.c.licence_number == licence))) if v)
    dormancy = None
    if len(dormant):
        first = dormant.iloc[0]
        dormancy = {"dormancy_status": first.status, "dormancy_date": first.since, "kind": first.kind}
    return {"kind": "well", "id": item_id, "province": province, "licence": licence, "label": r.label,
            "name": r.well_name, "lat": lat, "lon": lon, "location": site, "operator": r.operator,
            "operator_name": d["operators"].get(r.operator, [None])[0],
            "group": d["operators"].get(r.operator, [None, None])[1], "status": r.status, "fluid": r.fluid,
            "field": r.field, "formations": formations,
            "dormant": dormancy,
            "spud_dates": spuds, "boe_day_12m": float(r.boe_day),
            "production": {"months": prod.month.tolist(),
                           "boe_day": [round(float(b) / _days(m), 1) for b, m in zip(boe, prod.month)],
                           **{k: prod[k].round(1).tolist() for k in volumes}},
            "fracs": fracs, "injection": injection, "drilling": _well_facts(d, province, licence),
            "frac_fluids": _frac_fluids(d).get((province, licence)),
            "chemicals": _chemicals_of(conn, province, licence),
            "frac_jobs": _frac_jobs_of(conn, province, licence),
            "casings": _casings_of(d, province, licence),
            "facilities": [{"id": x.facility_id, "name": x.facility_name} for x in facilities.itertuples()],
            "incidents_nearby": nearby}


def _bc_events(conn, licence):
    """A BC well's completion events with production ("00", ...): the well_ids "<licence>-<event>", found as a range on
    well_production's key ("<licence>-" up to "<licence>.": "." follows "-"), so a database searches the key instead of
    scanning every row (a LIKE can't use it), and the Parquet files are read for BC only."""
    ids = VS.read(conn, well_production, ["well_id"], {"well_id": VS.Range(f"{licence}-", f"{licence}."),
                                                       "province": "BC"}, distinct=True).well_id
    return sorted(i.split("-", 1)[1] for i in ids)


def _facility_detail(conn, d, facility_id):
    f = d["facilities"]
    rows = f[f.facility_id == facility_id]
    if rows.empty:
        return None
    r = rows.iloc[0]
    h = facility_operator_history.c
    history = pd.read_sql(select(h.operator_ba, h.operator_name, h.start_month, h.end_month)
                          .where(h.facility_id == facility_id).order_by(h.start_month), conn)
    if r.province == "BC":
        vols = d["facility_volumes"][d["facility_volumes"].facility_id == facility_id].copy()
    else:
        vols = VS.read(conn, facility_volumes, ["facility_id", "production_month", "activity_id", "product_id", "volume"],
                       {"facility_id": facility_id, "province": r.province})
    series = {}
    if len(vols):
        vols["key"] = vols.activity_id.str.lower() + "_" + vols.product_id.str.lower()
        table = vols.pivot_table(index="production_month", columns="key", values="volume", aggfunc="sum").sort_index()
        series = {"months": table.index.tolist(), **{k: table[k].fillna(0).round(1).tolist() for k in table.columns}}
    w = d["wells"]
    linked = pd.read_sql(select(well_infrastructure.c.province, well_infrastructure.c.licence_number)
                         .where(well_infrastructure.c.linked_facility_id == facility_id), conn).dropna().drop_duplicates()
    ids = {map_id(p, n) for p, n in zip(linked.province, linked.licence_number)}
    if isinstance(r.location, str) and r.province == "BC":
        ids |= set(w[(w.province == "BC") & (w.surface_location == r.location)].id)
    return {"kind": "facility", "id": facility_id, "province": r.province, "name": r.facility_name, "type": r.facility_type,
            "status": r.status, "lat": _number(r.latitude), "lon": _number(r.longitude), "location": r.location,
            "precision": r.location_precision, "operator": r.operator_ba,
            "operator_name": d["operators"].get(r.operator_ba, [None])[0],
            "operators": [{"operator": x.operator_ba, "name": x.operator_name, "start": x.start_month, "end": x.end_month}
                          for x in history.itertuples()],
            "production": series,
            "wells": [{"id": x.id, "name": x.well_name, "label": x.label} for x in w[w.id.isin(ids)].itertuples()]}


def _incident_detail(conn, d, incident_id):
    i = d["incidents"]
    rows = i[i.key == incident_id]
    if rows.empty:  # an incident id without its source ("I1"): the first match
        rows = i[i.incident_id == incident_id]
    if rows.empty:
        return None
    r = rows.iloc[0]
    out = {"kind": "incident", "id": r.key, "number": r.incident_id, "source": r.source, "province": r.province,
           "date": r.date, "operator": r.operator_ba, "holder": r.operator_name, "site_type": r.site_type,
           "product": r.substance, "volume_m3": _number(r.volume_released),
           "volume_unit": r.volume_unit, "cause": r.cause_category, "cause_description": r.cause, "location": r.location,
           "lat": _number(r.latitude), "lon": _number(r.longitude)}
    if r.source == "bcer":
        extra = conn.execute(select(bc_incidents.c.spill, bc_incidents.c.volume_status)
                             .where(bc_incidents.c.incident_id == r.incident_id)).first()
        out.update(spill=None, volume_status=None)
        if extra:
            out.update(spill=extra.spill, volume_status=extra.volume_status)
    elif r.source == "sk":
        extra = conn.execute(select(sk_incidents.c.volume_recovered, sk_incidents.c.status)
                             .where(sk_incidents.c.incident_id == r.incident_id)).first()
        out.update(volume_recovered=None, status=None)
        if extra:
            out.update(volume_recovered=extra.volume_recovered, status=extra.status)
    return out
