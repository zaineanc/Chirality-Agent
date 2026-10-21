import calendar
import io
import json
import threading
import zipfile
from datetime import date, timedelta
import numpy as np
import pandas as pd
from sqlalchemy import select
from .db import (get_engine, loads, bc_well_locations, well_infrastructure, bc_well_production, bc_completions,
                 bc_well_injection, bc_facilities, facility_volumes, facility_operator_history, incident_events, bc_incidents,
                 bc_dormant_wells, business_associates, bc_codes, bc_pipelines, company_links)
from .incident_log import _group_names
from .metrics import BBL_PER_M3, BOE_PER_10E3M3_GAS, BC_NOT_BUILT

# The Map page's data (BC for now; every row carries its province): wells, facilities, pipeline incidents, dormant wells and
# facilities that changed operator, as compact tables, plus point details and the combined numbers of a selection. Read
# once and kept until BCER, its registers or the company groups load again (their `loads` times are the cache key); each
# well's monthly boe is a row of a numpy matrix, so a selection's totals are index sums. No heavy imports.

NEARBY_KM = 1.0          # incidents listed in a well's detail
MOVES_FROM = "2022-01"   # operator changes shown on the map (the volume data's start)
WINDOW = 12              # months behind a well's average boe/day
INCIDENT_YEARS = 5
KEY_SOURCES = ("bcer", "bcer_registers", "companies", "conformed")
_cache, _lock = {}, threading.Lock()


def _status(mode, kind):
    """A BC well's current status as the map colours it."""
    if mode == "ACT":
        return "producing" if kind == "PROD" else "injection" if kind in ("INJ", "DISP", "SRC", "STOR") else "other"
    if isinstance(mode, str) and mode.startswith("SUSP"):
        return "suspended"
    if mode in ("ABAN", "ABNZ"):
        return "abandoned"
    return "other"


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


def _build(conn):
    loc = pd.read_sql(select(bc_well_locations), conn)
    w = well_infrastructure.c
    events = pd.read_sql(select(w.well_id, w.licence_number, w.licensee_ba, w.field_name, w.status_mode, w.status_type,
                                w.status_fluid, w.spud_date).where(w.province == "BC").order_by(w.well_id), conn)
    current = events.dropna(subset=["status_mode"]).drop_duplicates("licence_number", keep="last").set_index("licence_number")
    last = events.drop_duplicates("licence_number", keep="last").set_index("licence_number")
    ids = sorted(set(loc.wa_num) | set(events.licence_number.dropna()))
    wells = pd.DataFrame({"id": ids}).merge(loc.rename(columns={"wa_num": "id"}), on="id", how="left")
    wells["operator"] = wells.id.map(last.licensee_ba)
    wells["field"] = wells.id.map(events.dropna(subset=["field_name"]).drop_duplicates("licence_number", keep="last")
                                  .set_index("licence_number").field_name)
    wells["fluid"] = wells.id.map(current.status_fluid)
    wells["status"] = [_status(m, k) for m, k in zip(wells.id.map(current.status_mode), wells.id.map(current.status_type))]
    dormant = pd.read_sql(select(bc_dormant_wells), conn)
    wells["dormant"] = wells.id.isin(dormant[dormant.dormancy_status == "Dormant"].wa_num).astype(int)
    wells["province"] = "BC"

    p = bc_well_production.c
    prod = pd.read_sql(select(p.wa_num, p.month, p.formation_code, p.gas_e3m3, p.oil_m3, p.cond_m3, p.water_m3), conn)
    for k in ("gas_e3m3", "oil_m3", "cond_m3", "water_m3"):
        prod[k] = prod[k].fillna(0)
    prod["boe"] = (prod.oil_m3 + prod.cond_m3) * BBL_PER_M3 + prod.gas_e3m3 * BOE_PER_10E3M3_GAS
    months = sorted(prod.month.unique())
    row, col = {wa: i for i, wa in enumerate(wells.id)}, {m: j for j, m in enumerate(months)}
    matrix = np.zeros((len(wells), len(months)))
    known = prod[prod.wa_num.isin(row)]
    at = (known.wa_num.map(row).values, known.month.map(col).values)
    np.add.at(matrix, at, known.boe.values)
    # each product's monthly volume per well, for a selection's details (float32: ~10 MB each)
    products = {}
    for k in ("oil_m3", "cond_m3", "gas_e3m3", "water_m3"):
        products[k] = np.zeros((len(wells), len(months)), dtype=np.float32)
        np.add.at(products[k], at, known[k].values.astype(np.float32))
    latest = months[-1] if months else None
    days = np.array([_days(m) for m in months], dtype=float)
    window = [j for j, m in enumerate(months) if latest and m > _month_back(latest, WINDOW)]
    window_days = sum(_days(_month_back(latest, k)) for k in range(WINDOW)) if latest else 1
    wells["boe_12m"] = matrix[:, window].sum(axis=1) if window else 0.0
    wells["boe_day"] = (wells.boe_12m / window_days).round(1)
    # each well's last-12-month boe by formation (BCER's names), for a selection's formation shares
    fort = dict(conn.execute(select(bc_codes.c.code, bc_codes.c.description).where(bc_codes.c.table_id == "FORT")).all())
    recent = known[known.month.isin([months[j] for j in window])].dropna(subset=["formation_code"])
    formations = recent.groupby(["wa_num", "formation_code"], as_index=False).boe.sum()
    formations["formation"] = [fort[f].title() if f in fort else f for f in formations.formation_code]
    formations["row"] = formations.wa_num.map(row)

    f = bc_facilities.c
    facilities = pd.read_sql(select(bc_facilities).where(f.status != BC_NOT_BUILT), conn)
    facilities["province"] = "BC"
    h = facility_operator_history.c
    history = pd.read_sql(select(h.facility_id, h.operator_ba, h.operator_name, h.start_month, h.end_month)
                          .where(h.province == "BC").order_by(h.facility_id, h.start_month), conn)
    history["previous"] = history.groupby("facility_id").operator_ba.shift()
    moves = history[history.previous.notna() & (history.previous != history.operator_ba)
                    & (history.start_month >= MOVES_FROM)]
    moves = moves.merge(facilities[["facility_id", "latitude", "longitude"]], on="facility_id", how="left")

    # BC facility volumes, kept here: facility_volumes' key starts with the month, so reading one facility from the
    # table scans all of it (~0.8 s); ~50k BC rows filter in memory in milliseconds
    v = facility_volumes.c
    facility_vols = pd.read_sql(select(v.facility_id, v.production_month, v.activity_id, v.product_id, v.volume)
                                .where(v.province == "BC"), conn)
    e = incident_events.c
    incidents = pd.read_sql(select(incident_events).where(e.source == "bcer"), conn)
    pipes, pipe_points = _pipelines_frame(conn)
    names = pd.read_sql(select(business_associates.c.ba_code, business_associates.c.legal_name)
                        .where(business_associates.c.province == "BC"), conn).drop_duplicates("ba_code")
    groups = _group_names(conn)
    codes = set(wells.operator.dropna()) | set(facilities.operator_ba.dropna()) | set(incidents.operator_ba.dropna()) \
        | set(moves.operator_ba) | set(moves.previous) | set(pipes.operator.dropna())
    name_of = dict(zip(names.ba_code, names.legal_name))
    operators = {c: [name_of.get(c) or c, groups.get(c)] for c in sorted(codes)}
    dormant = dormant.merge(wells[["id", "latitude", "longitude", "operator"]], left_on="wa_num", right_on="id", how="left")
    return {"wells": wells, "matrix": matrix, "products": products, "formations": formations[["row", "formation", "boe"]],
            "months": months, "days": days, "latest": latest, "window": window,
            "facilities": facilities, "facility_volumes": facility_vols, "moves": moves, "pipelines": pipes,
            "pipe_points": pipe_points, "incidents": incidents, "dormant": dormant, "operators": operators,
            "row": row}


def _data():
    with get_engine().connect() as conn:
        key = tuple(conn.execute(select(loads.c.source, loads.c.loaded_at).where(loads.c.source.in_(KEY_SOURCES))
                                 .order_by(loads.c.source, loads.c.unit)).all())
        with _lock:
            if _cache.get("key") != key:
                _cache.clear()
                _cache.update(_build(conn), key=key)
            return _cache


def _compact(df, columns):
    """{"fields": [names], "rows": [[values]]} from (field name, DataFrame column) pairs; NaN as None."""
    out = pd.DataFrame({name: df[column] for name, column in columns})
    for name in ("lat", "lon"):
        if name in out:
            out[name] = out[name].round(5)
    return {"fields": list(out.columns), "rows": out.astype(object).where(out.notna(), None).values.tolist()}


def _placed(df, lat="latitude", lon="longitude"):
    return df[df[lat].notna() & df[lon].notna()]


def layers(codes=None):
    """The map's layers (every operator, or only `codes`'s rows), compact; `unplaced` = rows with no coordinates."""
    return _plain(_layers(codes))


def _layers(codes):
    d = _data()
    keep = (lambda s: s.isin(codes)) if codes is not None else (lambda s: pd.Series(True, index=s.index))
    wells, facilities = d["wells"][keep(d["wells"].operator)], d["facilities"][keep(d["facilities"].operator_ba)]
    incidents, dormant = d["incidents"][keep(d["incidents"].operator_ba)], d["dormant"][keep(d["dormant"].operator)]
    moves = d["moves"][keep(d["moves"].operator_ba) | keep(d["moves"].previous)]
    return {
        "wells": _compact(_placed(wells), [("id", "id"), ("lat", "latitude"), ("lon", "longitude"), ("province", "province"),
                                           ("name", "well_name"), ("operator", "operator"), ("status", "status"),
                                           ("dormant", "dormant"), ("boe_day", "boe_day"),
                                           ("location", "surface_location")]),
        "facilities": _compact(_placed(facilities), [("id", "facility_id"), ("lat", "latitude"), ("lon", "longitude"),
                                                     ("province", "province"), ("name", "facility_name"),
                                                     ("type", "facility_type"), ("operator", "operator_ba"),
                                                     ("status", "status"), ("precision", "location_precision"),
                                                     ("location", "location")]),
        "incidents": _compact(_placed(incidents), [("id", "incident_id"), ("lat", "latitude"), ("lon", "longitude"),
                                                   ("date", "date"), ("operator", "operator_ba"), ("holder", "operator_name"),
                                                   ("product", "substance"), ("volume_m3", "volume_released")]),
        "dormant": _compact(_placed(dormant), [("id", "wa_num"), ("lat", "latitude"), ("lon", "longitude"),
                                               ("operator", "operator"), ("dormancy_status", "dormancy_status"),
                                               ("dormancy_date", "dormancy_date")]),
        "moves": _compact(_placed(moves), [("facility_id", "facility_id"), ("lat", "latitude"), ("lon", "longitude"),
                                           ("month", "start_month"), ("from", "previous"), ("to", "operator_ba")]),
        "operators": d["operators"],
        "latest_month": d["latest"],
        "unplaced": {"wells": int(wells.latitude.isna().sum()), "facilities": int(facilities.latitude.isna().sum())},
    }


def check_shapes(shapes):
    """Raises ValueError for a shape with fewer than 3 points or coordinates off the globe."""
    for shape in shapes:
        if len(shape) < 3:
            raise ValueError("a shape needs at least 3 points")
        for point in shape:
            if len(point) != 2 or not (-180 <= point[0] <= 180 and -90 <= point[1] <= 90):
                raise ValueError(f"not a longitude, latitude pair: {point}")


def _select(d, wells, facilities, shapes, codes, statuses=None, layers=None):
    """Masks over the cached wells, facilities and incidents for a selection, plus one well mask per shape. Only what
    the map shows counts: `codes` (an operator filter), `statuses` (the wells' statuses shown) and `layers` (the layers
    switched on); None = no such filter."""
    w, f, i = d["wells"], d["facilities"], d["incidents"]
    in_shapes = lambda df: [inside(df.longitude.values.astype(float), df.latitude.values.astype(float), s) for s in shapes]
    w_shapes, f_shapes, i_shapes = in_shapes(w), in_shapes(f), in_shapes(i)
    w_mask = w.id.isin(wells).values | np.logical_or.reduce(w_shapes) if shapes else w.id.isin(wells).values
    f_mask = f.facility_id.isin(facilities).values | np.logical_or.reduce(f_shapes) if shapes else f.facility_id.isin(facilities).values
    i_mask = np.logical_or.reduce(i_shapes) if shapes else np.zeros(len(i), dtype=bool)
    def shown(layer, df, operator):
        keep = np.ones(len(df), dtype=bool) if layers is None or layer in layers else np.zeros(len(df), dtype=bool)
        if codes is not None:
            keep &= df[operator].isin(codes).values
        if layer == "wells" and statuses is not None:
            keep &= df.status.isin(statuses).values
        return keep
    w_keep, f_keep = shown("wells", w, "operator"), shown("facilities", f, "operator_ba")
    i_mask &= shown("incidents", i, "operator_ba")
    # pipelines: those with a route point inside a drawn area (counted whole)
    pipes, points = d["pipelines"], d["pipe_points"]
    p_mask = np.zeros(len(pipes), dtype=bool)
    if shapes and len(points["seg"]):
        hit = np.logical_or.reduce([inside(points["lon"], points["lat"], s) for s in shapes])
        p_mask[np.unique(points["seg"][hit])] = True
    p_mask &= shown("pipelines", pipes, "operator")
    return (w_mask & w_keep, f_mask & f_keep, i_mask, [m & w_keep for m in w_shapes], [m & f_keep for m in f_shapes],
            p_mask)


def selection(wells, facilities, shapes, codes=None, statuses=None, layers=None):
    """Combined numbers for the listed well and facility IDs plus everything inside any of `shapes` ([[lon, lat], ...]
    each), of what the map shows (see _select); a point in several counts once. Production is the wells'
    (bc_well_production), never facility totals."""
    check_shapes(shapes)
    result = _plain(_selection(wells, facilities, shapes, codes, statuses, layers))
    if shapes and (layers is None or "land" in layers):  # titles are picked by drawn areas only
        from .land_data import land_selection
        try:
            result["land"] = land_selection(shapes, codes)
        except Exception:  # the land tables aren't built yet (before the first update with bc_tenure)
            result["land"] = None
    return result


def _selection(wells, facilities, shapes, codes, statuses, layers):
    d = _data()
    w_mask, f_mask, i_mask, w_shapes, f_shapes, p_mask = _select(d, wells, facilities, shapes, codes, statuses, layers)
    chosen_pipes = d["pipelines"][p_mask]
    by_type = (chosen_pipes.groupby("line_type").length_m.sum() / 1000).sort_values(ascending=False)
    w, m, days, latest = d["wells"], d["matrix"], d["days"], d["latest"]
    chosen = w[w_mask]
    latest_boe = float(m[w_mask, -1].sum() / days[-1]) if latest else 0.0
    since = (date.today() - timedelta(days=INCIDENT_YEARS * 365)).isoformat()
    incidents = d["incidents"][i_mask]
    selected_facilities = set(d["facilities"].facility_id[f_mask])
    by_operator = chosen.groupby("operator").boe_12m.sum()
    total = by_operator.sum()
    operators = [[c, d["operators"].get(c, [c])[0], round(float(v / total), 4)]
                 for c, v in by_operator.sort_values(ascending=False).items() if total and v > 0]
    return {
        "totals": {"wells": int(w_mask.sum()), "by_status": chosen.status.value_counts().to_dict(),
                   "dormant": int(chosen.dormant.sum()), "facilities": int(f_mask.sum()),
                   "boe_day_latest": round(latest_boe, 1), "incidents_5y": int((incidents.date >= since).sum()),
                   "moves_since_2022": int(d["moves"].facility_id.isin(selected_facilities).sum()),
                   "pipeline_km": round(float(chosen_pipes.length_m.sum()) / 1000, 1), "unplaced": 0},
        "pipelines": [[t, round(float(km), 1)] for t, km in by_type.items() if km > 0],
        "latest_month": latest,
        "monthly": {"months": d["months"], "boe_day": [round(float(v), 1) for v in m[w_mask].sum(axis=0) / days]},
        "operators": operators,
        "shapes": [{"wells": int(ws.sum()), "facilities": int(fs.sum()),
                    "boe_day_latest": round(float(m[ws, -1].sum() / days[-1]), 1) if latest else 0.0}
                   for ws, fs in zip(w_shapes, f_shapes)],
    }


TOP_WELLS = 10
TOP_OPERATORS = 5


def selection_details(wells, facilities, shapes, codes=None, statuses=None, layers=None):
    """The selection's "More details": monthly volumes per product (per day: oil and condensate in bbl, gas in 10³m³,
    water in m³, boe) and wells reporting; the largest operators' monthly boe/day; formation shares (last 12 months);
    the largest wells; facilities by type; pipeline incidents (5 years) and operator changes since 2022 (month × seller
    × buyer), for the same selection as `selection`."""
    check_shapes(shapes)
    return _plain(_selection_details(wells, facilities, shapes, codes, statuses, layers))


def _selection_details(wells, facilities, shapes, codes, statuses, layers):
    d = _data()
    w_mask, f_mask, i_mask = _select(d, wells, facilities, shapes, codes, statuses, layers)[:3]
    days, m, p = d["days"], d["matrix"], d["products"]
    per_day = lambda k, digits: [round(float(v), digits) for v in p[k][w_mask].sum(axis=0, dtype=np.float64) / days]
    monthly = {"months": d["months"], "boe_day": [round(float(v), 1) for v in m[w_mask].sum(axis=0) / days],
               "oil_bbl_day": [round(float(v) * BBL_PER_M3, 1) for v in p["oil_m3"][w_mask].sum(axis=0, dtype=np.float64) / days],
               "cond_bbl_day": [round(float(v) * BBL_PER_M3, 1) for v in p["cond_m3"][w_mask].sum(axis=0, dtype=np.float64) / days],
               "gas_e3m3_day": per_day("gas_e3m3", 2), "water_m3_day": per_day("water_m3", 1),
               "wells_reporting": [int(v) for v in (m[w_mask] > 0).sum(axis=0)]}
    chosen = d["wells"][w_mask]
    rows = np.flatnonzero(w_mask)
    names = lambda c: d["operators"].get(c, [c])[0]
    top_ops = chosen.groupby("operator").boe_12m.sum().sort_values(ascending=False)
    top_ops = top_ops[top_ops > 0].head(TOP_OPERATORS)
    operators_monthly = [{"operator": c, "name": names(c),
                          "boe_day": [round(float(v), 1) for v in m[rows[(chosen.operator == c).values]].sum(axis=0) / days]}
                         for c in top_ops.index]
    f = d["formations"]
    by_formation = f[f.row.isin(rows)].groupby("formation").boe.sum().sort_values(ascending=False)
    total = by_formation.sum()
    top = chosen[chosen.boe_12m > 0].sort_values("boe_12m", ascending=False).head(TOP_WELLS)
    chosen_f = d["facilities"][f_mask]
    since = (date.today() - timedelta(days=INCIDENT_YEARS * 365)).isoformat()
    inc = d["incidents"][i_mask]
    inc = inc[inc.date >= since].sort_values("date", ascending=False)
    mv = d["moves"][d["moves"].facility_id.isin(set(chosen_f.facility_id))]
    mv = mv.groupby(["start_month", "previous", "operator_ba"], as_index=False).facility_id.nunique()
    return {
        "monthly": monthly, "operators_monthly": operators_monthly,
        "formations": [[n, round(float(v / total), 4)] for n, v in by_formation.items() if total and v > 0],
        "top_wells": [[r.id, r.well_name, names(r.operator), r.status, float(r.boe_day)] for r in top.itertuples()],
        "facilities_by_type": [[t, int(n)] for t, n in chosen_f.facility_type.fillna("Unknown").value_counts().items()],
        "incidents": [{"id": r.incident_id, "date": r.date, "product": r.substance, "volume_m3": r.volume_released,
                       "operator": r.operator_name} for r in inc.itertuples()],
        "moves": [{"month": r.start_month, "from": r.previous, "from_name": names(r.previous), "to": r.operator_ba,
                   "to_name": names(r.operator_ba), "facilities": int(r.facility_id)}
                  for r in mv.sort_values("start_month").itertuples()],
    }


def export_zip(wells, facilities, shapes, codes=None, statuses=None, layers=None):
    """A zip with selected_wells.csv (one row per selected well) and monthly_totals.csv (the selection's boe/day per
    month), for the same selection as `selection`."""
    check_shapes(shapes)
    d = _data()
    w_mask = _select(d, wells, facilities, shapes, codes, statuses, layers)[0]
    m, days = d["matrix"], d["days"]
    chosen = d["wells"][w_mask].copy()
    chosen["operator_name"] = chosen.operator.map(lambda c: d["operators"].get(c, [None])[0])
    chosen["boe_day_latest"] = (m[w_mask, -1] / days[-1]).round(1) if d["latest"] else 0.0
    columns = {"id": "wa_number", "well_name": "well_name", "operator": "operator", "operator_name": "operator_name",
               "status": "status", "dormant": "dormant", "latitude": "latitude", "longitude": "longitude",
               "boe_day": "boe_per_day_12m", "boe_day_latest": "boe_per_day_latest"}
    monthly = pd.DataFrame({"month": d["months"], "boe_per_day": (m[w_mask].sum(axis=0) / days).round(1),
                            "wells_reporting": (m[w_mask] > 0).sum(axis=0)})
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("selected_wells.csv", chosen[list(columns)].rename(columns=columns).to_csv(index=False))
        z.writestr("monthly_totals.csv", monthly.to_csv(index=False))
    return out.getvalue()


def _records(df):
    return df.astype(object).where(df.notna(), None).to_dict("records")


def detail(kind, item_id):
    """One point's details and history: kind well (WA number), facility (BC + 8 digits), incident, pipeline or title (a
    BC petroleum and natural gas title number, from land_data); None if unknown."""
    if kind == "title":
        from .land_data import title_detail
        return title_detail(item_id)
    d = _data()
    readers = {"well": _well_detail, "facility": _facility_detail, "incident": _incident_detail,
               "pipeline": _pipeline_detail}
    if kind not in readers:
        return None
    with get_engine().connect() as conn:
        return _plain(readers[kind](conn, d, item_id))


def _pipelines_frame(conn):
    """(pipelines with their operator's code where the name links to one, every route point as arrays lon / lat / seg =
    the pipeline's row) for drawing and for selections."""
    pipes = pd.read_sql(select(bc_pipelines), conn)
    cl = company_links.c
    links = pd.read_sql(select(cl.published_name, cl.ba_code).where((cl.source == "bcer_registers") & cl.ba_code.isnot(None)), conn)
    pipes["operator"] = pipes.operator_name.map(links.drop_duplicates("published_name").set_index("published_name").ba_code)
    pipes["route"] = [json.loads(r) if r else [] for r in pipes.paths]
    lon, lat, seg = [], [], []
    for row, route in enumerate(pipes.route):
        for path in route:
            for x, y in path:
                lon.append(x)
                lat.append(y)
                seg.append(row)
    return pipes.drop(columns=["paths"]), {"lon": np.array(lon, dtype=float), "lat": np.array(lat, dtype=float),
                                           "seg": np.array(seg, dtype=int)}


def pipelines(codes=None):
    """The pipeline layer as GeoJSON (MultiLineString per segment; properties id, operator, operator_name, type, status,
    length_m), every operator's or only `codes`'s. Sent apart from the other layers: only when switched on."""
    d = _data()
    pipes = d["pipelines"] if codes is None else d["pipelines"][d["pipelines"].operator.isin(codes)]
    features = [{"type": "Feature", "geometry": {"type": "MultiLineString", "coordinates": r.route},
                 "properties": {"id": r.segment_id, "operator": r.operator, "operator_name": r.operator_name,
                                "type": r.line_type, "status": r.status, "length_m": r.length_m}}
                for r in pipes.itertuples()]
    return _plain({"type": "FeatureCollection", "features": features})


def _pipeline_detail(conn, d, segment_id):
    rows = d["pipelines"][d["pipelines"].segment_id == segment_id]
    if rows.empty:
        return None
    r = rows.iloc[0]
    return {"kind": "pipeline", "id": segment_id, "province": "BC", "operator": r.operator, "operator_name": r.operator_name,
            "type": r.line_type, "status": r.status, "length_m": r.length_m, "approval_date": r.approval_date,
            "cancel_date": r.cancel_date, "authority": r.authority, "project": r.project_number}


def _well_detail(conn, d, wa):
    w = d["wells"]
    rows = w[w.id == wa]
    if rows.empty:
        return None
    r = rows.iloc[0]
    lat, lon = (None if pd.isna(r.latitude) else float(r.latitude)), (None if pd.isna(r.longitude) else float(r.longitude))
    p = bc_well_production.c
    raw = pd.read_sql(select(p.month, p.formation_code, p.gas_e3m3, p.oil_m3, p.cond_m3, p.water_m3).where(p.wa_num == wa), conn)
    raw[["gas_e3m3", "oil_m3", "cond_m3", "water_m3"]] = raw[["gas_e3m3", "oil_m3", "cond_m3", "water_m3"]].fillna(0)
    # the formations it produced from since 2022, largest (boe) first, by BCER's names
    raw["boe"] = (raw.oil_m3 + raw.cond_m3) * BBL_PER_M3 + raw.gas_e3m3 * BOE_PER_10E3M3_GAS
    names = dict(conn.execute(select(bc_codes.c.code, bc_codes.c.description).where(bc_codes.c.table_id == "FORT")).all())
    by_formation = raw.dropna(subset=["formation_code"]).groupby("formation_code").boe.sum().sort_values(ascending=False)
    formations = [names[f].title() if f in names else f for f in by_formation.index]
    prod = raw.drop(columns=["formation_code", "boe"]).groupby("month", as_index=False).sum().sort_values("month")
    boe = (prod.oil_m3 + prod.cond_m3) * BBL_PER_M3 + prod.gas_e3m3 * BOE_PER_10E3M3_GAS
    c = bc_completions.c
    fracs = conn.execute(select(c.work_key).where((c.wa_num == wa) & (c.activity == "FRAC"))).all()
    j = bc_well_injection.c
    injection = pd.read_sql(select(j.kind, j.volume).where(j.wa_num == wa), conn).groupby("kind").volume.sum()
    s = bc_well_locations.c
    site = conn.execute(select(s.surface_location).where(s.wa_num == wa)).scalar()
    facilities = d["facilities"][d["facilities"].location == site] if site else d["facilities"].iloc[0:0]
    dormant = d["dormant"][d["dormant"].wa_num == wa]
    nearby = []
    if lat is not None and len(d["incidents"]):
        i = _placed(d["incidents"])
        km = _km(lat, lon, i.latitude.values.astype(float), i.longitude.values.astype(float))
        close = i.assign(km=km)[km <= NEARBY_KM].sort_values("km")
        nearby = [{"id": x.incident_id, "date": x.date, "product": x.substance, "km": round(float(x.km), 2)}
                  for x in close.itertuples()]
    e = well_infrastructure.c
    spuds = sorted(v for (v,) in conn.execute(select(e.spud_date).where((e.province == "BC") & (e.licence_number == wa)))
                   if v)
    return {"kind": "well", "id": wa, "province": "BC", "name": r.well_name, "lat": lat, "lon": lon,
            "location": site, "operator": r.operator, "operator_name": d["operators"].get(r.operator, [None])[0],
            "group": d["operators"].get(r.operator, [None, None])[1], "status": r.status, "fluid": r.fluid,
            "field": r.field, "formations": formations, "dormant": _records(dormant[["dormancy_status", "dormancy_date"]])[0] if len(dormant) else None,
            "spud_dates": spuds, "boe_day_12m": float(r.boe_day),
            "production": {"months": prod.month.tolist(),
                           "boe_day": [round(float(b) / _days(m), 1) for b, m in zip(boe, prod.month)],
                           **{k: prod[k].round(1).tolist() for k in ("gas_e3m3", "oil_m3", "cond_m3", "water_m3")}},
            "fracs": len(fracs), "injection": {k: round(float(v), 1) for k, v in injection.items()},
            "facilities": [{"id": x.facility_id, "name": x.facility_name} for x in facilities.itertuples()],
            "incidents_nearby": nearby}


def _facility_detail(conn, d, facility_id):
    f = d["facilities"]
    rows = f[f.facility_id == facility_id]
    if rows.empty:
        return None
    r = rows.iloc[0]
    h = facility_operator_history.c
    history = pd.read_sql(select(h.operator_ba, h.operator_name, h.start_month, h.end_month)
                          .where(h.facility_id == facility_id).order_by(h.start_month), conn)
    vols = d["facility_volumes"][d["facility_volumes"].facility_id == facility_id].copy()
    series = {}
    if len(vols):
        vols["key"] = vols.activity_id.str.lower() + "_" + vols.product_id.str.lower()
        table = vols.pivot_table(index="production_month", columns="key", values="volume", aggfunc="sum").sort_index()
        series = {"months": table.index.tolist(), **{k: table[k].fillna(0).round(1).tolist() for k in table.columns}}
    w = d["wells"]
    s = bc_well_locations.c
    at_site = [wa for (wa,) in conn.execute(select(s.wa_num).where(s.surface_location == r.location))] if r.location else []
    return {"kind": "facility", "id": facility_id, "province": "BC", "name": r.facility_name, "type": r.facility_type,
            "status": r.status, "lat": None if pd.isna(r.latitude) else float(r.latitude),
            "lon": None if pd.isna(r.longitude) else float(r.longitude), "location": r.location,
            "precision": r.location_precision, "operator": r.operator_ba,
            "operator_name": d["operators"].get(r.operator_ba, [None])[0],
            "operators": [{"operator": x.operator_ba, "name": x.operator_name, "start": x.start_month, "end": x.end_month}
                          for x in history.itertuples()],
            "production": series,
            "wells": [{"id": x.id, "name": x.well_name} for x in w[w.id.isin(at_site)].itertuples()]}


def _incident_detail(conn, d, incident_id):
    i = d["incidents"]
    rows = i[i.incident_id == incident_id]
    if rows.empty:
        return None
    r = rows.iloc[0]
    extra = conn.execute(select(bc_incidents.c.spill, bc_incidents.c.volume_status)
                         .where(bc_incidents.c.incident_id == incident_id)).first()
    return {"kind": "incident", "id": incident_id, "province": r.province, "date": r.date, "operator": r.operator_ba,
            "holder": r.operator_name, "site_type": r.site_type, "product": r.substance,
            "volume_m3": None if pd.isna(r.volume_released) else float(r.volume_released),
            "cause": r.cause_category, "cause_description": r.cause,
            "spill": extra.spill if extra else None, "volume_status": extra.volume_status if extra else None,
            "lat": None if pd.isna(r.latitude) else float(r.latitude),
            "lon": None if pd.isna(r.longitude) else float(r.longitude)}
