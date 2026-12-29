"""The Water page's rankings and one well's haul on a map (pages/water.py calls these).

Each frac well comes from the gold table water_routes (step4_summaries/water_routes.py: road km to its filed sources,
the nearest known source by road, the nearest lake and river), with its first 12 producing months from the map cache
(the months from the first with production; none until 12 have passed), its company group and its formation.

  - wells(...): one province's wells completed in the window (WINDOW_YEARS unless given), each with its percentile among the province's
    wells completed the same year (water, boe per m³, road haul);
  - operators(...): every company group with MIN_WELLS or more of those wells: medians and each one's percentile
    among the groups;
  - operator(...): one group against its peers: medians by year, a sample of wells for the scatter;
  - route(...): one well's roads to its filed sources and to the nearest known source, with the lakes and rivers near.
Percentiles are the share of the others at or below the value (0-100)."""
import json
import threading

import numpy as np
import pandas as pd
from sqlalchemy import select

from ...core.provinces import licence_key
from ...db import (aer_frac_disclosures, bc_codes, bc_well_metrics, bcer_frac_disclosures, frac_water,
                   water_bodies, water_routes)
from . import map_data

WINDOW_YEARS = 3
MIN_WELLS = 5             # a company group needs this many wells to be ranked
WELL_ROWS = 500           # wells sent for one list (most water first)
SAMPLE = 400              # peer wells in the scatter
FIRST_MONTHS = 12
BEFORE_MONTHS = 12        # a well producing longer than this before its frac filing was fracked again, not new
NEAR_DEG = 0.12           # lakes and rivers drawn around a well (~13 km)
NEAR_MAX = 300
BOE_PER_M3_LIQUID = 6.2898
BOE_PER_E3M3_GAS = 35.3147 / 6

_roads, _roads_lock = {}, threading.Lock()


def _number(value, digits=0):
    if value is None or pd.isna(value):
        return None
    return round(float(value), digits)


def _first_months(keys):
    """{(province, licence key): (boe of the first FIRST_MONTHS producing months, the first month)} from the map cache;
    wells with fewer months since their first are left out."""
    d = map_data._data()
    wells = d["wells"]
    matrix = d.get("matrix")
    if matrix is None or not len(d["months"]):
        return pd.DataFrame(columns=["province", "licence", "boe_12", "first_month"])
    key = pd.Series([""] * len(wells), index=wells.index, dtype=object)
    for province in ("AB", "BC", "SK"):
        here = wells.province == province
        key[here] = province + "|" + licence_key(wells.licence_number[here], province)
    wanted = key.isin(set(keys)).to_numpy() & (wells.prow.to_numpy() >= 0)
    rows = wells.prow.to_numpy()[wanted]
    if not len(rows):
        return pd.DataFrame(columns=["province", "licence", "boe_12", "first_month"])
    block = np.asarray(matrix[rows], dtype=float)
    producing = block > 0
    first = producing.argmax(axis=1)
    has = producing.any(axis=1) & (first + FIRST_MONTHS <= block.shape[1])
    total = np.cumsum(block, axis=1)
    last = np.minimum(first + FIRST_MONTHS - 1, block.shape[1] - 1)
    picked = np.arange(len(rows))
    boe = total[picked, last] - total[picked, first] + block[picked, first]
    split = key[wanted].str.split("|", n=1)
    months = np.asarray(d["months"])
    out = pd.DataFrame({"province": split.str[0].to_numpy(), "licence": split.str[1].to_numpy(), "boe_12": boe,
                        "first_month": months[first]})
    return out[has].drop_duplicates(["province", "licence"])


def new_well_boe(w):
    """boe_12 where it measures the frac: one job, and production starting at most BEFORE_MONTHS before its filing
    (Alberta files after the job); NaN otherwise."""
    filed = pd.to_datetime(w.last_date, errors="coerce").dt.to_period("M")
    first = pd.PeriodIndex(w.first_month.fillna("1900-01"), freq="M")
    months_before = (filed.dt.year - first.year) * 12 + (filed.dt.month - first.month)
    keep = (w.jobs == 1) & w.first_month.notna() & (months_before <= BEFORE_MONTHS)
    return w.boe_12.where(keep)


def _formations(conn, wells):
    """A formation name per well: BC's target formation (BCER's name), else the map's (Alberta's pool formation)."""
    m = pd.read_sql(select(bc_well_metrics.c.wa_num, bc_well_metrics.c.target_formation, bc_well_metrics.c.frac_stages),
                    conn)
    fort = dict(conn.execute(select(bc_codes.c.code, bc_codes.c.description).where(bc_codes.c.table_id == "FORT")).all())
    m["licence"] = licence_key(m.wa_num, "BC")
    m["name"] = m.target_formation.map(lambda c: str(fort.get(c) or c or "").title() or None)
    m = m.drop_duplicates("licence").set_index("licence")
    d = map_data._data()["wells"]
    ab = d[d.province == "AB"].assign(licence=lambda x: licence_key(x.licence_number, "AB"))
    ab = ab.drop_duplicates("licence").set_index("licence").formation
    bc = wells.province == "BC"
    formation = pd.Series(None, index=wells.index, dtype=object)
    formation[bc] = wells.licence[bc].map(m.name)
    formation[~bc] = wells.licence[~bc].map(ab)
    stages = pd.Series(np.nan, index=wells.index)
    stages[bc] = wells.licence[bc].map(m.frac_stages)
    return formation, stages


def well_frame(conn, names):
    """Every frac well in water_routes with its group, year, first 12 months, boe per m³, formation and stages."""
    w = pd.read_sql(select(water_routes), conn)
    if w.empty:
        return w
    w["operator"] = w.operator_ba.map(names).fillna(w.operator_ba)
    w["year"] = w.last_date.str[:4]
    first = _first_months(set(w.province + "|" + w.licence))
    w = w.merge(first, on=["province", "licence"], how="left")
    w["boe_12"] = new_well_boe(w)
    w["boe_per_m3"] = w.boe_12 / w.water_m3.where(w.water_m3 > 0)
    w["excess_km"] = (w.road_km - w.best_road_km).clip(lower=0)
    w["formation"], w["stages"] = _formations(conn, w)
    w["m3_per_stage"] = w.water_m3 / w.stages.where(w.stages > 0)
    w["id"] = [map_data.map_id(p, n) for p, n in zip(w.province, w.licence)]
    for column, by in (("water", "water_m3"), ("boe", "boe_per_m3"), ("haul", "road_km")):
        w[f"pctl_{column}"] = (w.groupby(["province", "year"])[by].rank(pct=True) * 100).round()
    return w


def _recent(w, years=WINDOW_YEARS, end=None):
    """The wells completed in the last `years` of filings up to `end` (a year; the latest in `w` when None), the end
    year counted in full."""
    if w.empty:
        return w
    end = end or w.year.max()
    return w[(w.year >= str(int(end) - years + 1)) & (w.year <= end)]


WELL_FIELDS = ("id", "province", "licence", "operator", "last_date", "jobs", "formation", "water_m3", "m3_per_stage",
               "boe_12", "boe_per_m3", "straight_km", "road_km", "best_road_km", "excess_km", "best_label", "lake_km",
               "lake_km2", "river_km", "pctl_water", "pctl_boe", "pctl_haul", "lat", "lon")
DIGITS = {"boe_per_m3": 2, "straight_km": 1, "road_km": 1, "best_road_km": 1, "excess_km": 1, "lake_km": 1,
          "lake_km2": 2, "river_km": 1, "lat": 5, "lon": 5}


def wells(w, operator=None, years=WINDOW_YEARS, end=None):
    """The window's wells, most water first (at most WELL_ROWS); one group's when named, then the longest excess haul
    first (where its hauling could be shortest)."""
    recent = _recent(w, years, end)
    order = "water_m3"
    if operator:
        recent = recent[recent.operator == operator]
        order = "excess_km"
    recent = recent.sort_values(order, ascending=False, na_position="last").head(WELL_ROWS)
    out = []
    for r in recent.itertuples(index=False):
        row = {}
        for field in WELL_FIELDS:
            value = getattr(r, field)
            if isinstance(value, str) or value is None:
                row[field] = value
            else:
                row[field] = _number(value, DIGITS.get(field, 0))
        out.append(row)
    return out


def _median(values, digits=0):
    return _number(values.median(), digits)


OPERATOR_METRICS = (("wells", 0), ("water_m3", 0), ("m3_per_well", 0), ("boe_per_m3", 2), ("road_km", 1),
                    ("best_road_km", 1), ("excess_km", 1), ("m3_km", 0), ("excess_m3_km", 0), ("lake_km", 1))


def _operator_rows(recent):
    rows = []
    for name, g in recent.groupby("operator"):
        if len(g) < MIN_WELLS:
            continue
        routed = g.dropna(subset=["road_km"])
        rows.append({"name": name, "provinces": sorted(g.province.unique()), "wells": len(g),
                     "water_m3": float(g.water_m3.sum()), "m3_per_well": g.water_m3.median(),
                     "boe_per_m3": g.boe_per_m3.median(), "road_km": routed.road_km.median(),
                     "best_road_km": g.best_road_km.median(), "excess_km": routed.excess_km.median(),
                     "m3_km": float((routed.road_km * routed.routed_m3).sum()),
                     "excess_m3_km": float((routed.excess_km * routed.routed_m3).sum()), "lake_km": g.lake_km.median()})
    return pd.DataFrame(rows)


def operators(w, years=WINDOW_YEARS, end=None):
    """Each company group with MIN_WELLS or more wells in the window: its medians and their percentiles among the
    groups, most water first. m3_km: the water moved times its road km; excess_m3_km: times the km beyond the nearest
    known source (AB, where sources are filed)."""
    table = _operator_rows(_recent(w, years, end))
    if table.empty:
        return []
    for column in ("m3_km", "excess_m3_km"):
        if not (table[column] > 0).any():
            table[column] = np.nan
    for metric, _ in OPERATOR_METRICS:
        table[f"pctl_{metric}"] = (table[metric].rank(pct=True) * 100).round()
    table = table.sort_values("water_m3", ascending=False)
    out = []
    for r in table.to_dict("records"):
        row = {"name": r["name"], "provinces": r["provinces"]}
        for metric, digits in OPERATOR_METRICS:
            row[metric] = _number(r[metric], digits)
            row[f"pctl_{metric}"] = _number(r[f"pctl_{metric}"])
        row["wells"] = int(r["wells"])
        out.append(row)
    return out


def operator(w, name, ranked, years=WINDOW_YEARS, end=None):
    """One group against the others: its figures with their percentiles (from the ranking), medians by year beside
    the others' and a scatter of water against boe (its wells and a sample of the others')."""
    mine = w[w.operator == name]
    if mine.empty:
        return None
    figures = next((r for r in ranked if r["name"] == name), None)
    by_year = []
    for year, g in w[w.year >= str(int(w.year.max()) - 9)].groupby("year"):
        own, peers = g[g.operator == name], g[g.operator != name]
        by_year.append({"year": year, "wells": int(len(own)), "m3_per_well": _median(own.water_m3),
                        "peer_m3_per_well": _median(peers.water_m3), "road_km": _median(own.road_km, 1),
                        "peer_road_km": _median(peers.road_km, 1), "boe_per_m3": _median(own.boe_per_m3, 2),
                        "peer_boe_per_m3": _median(peers.boe_per_m3, 2)})
    recent = _recent(w, years, end).dropna(subset=["boe_12"])
    points = []
    others = recent[recent.operator != name]
    if len(others) > SAMPLE:
        others = others.sample(SAMPLE, random_state=0)
    for group, rows in (("peer", others), ("own", recent[recent.operator == name])):
        for r in rows.itertuples(index=False):
            points.append({"x": _number(r.water_m3), "y": _number(r.boe_12), "group": group, "id": r.id})
    return {"name": name, "figures": figures, "by_year": by_year, "scatter": points}


# ── one well's haul ─────────────────────────────────────────────────────────────────────────────────────────────

def _roads_for(conn, province):
    """The province's road graph, kept in memory after the first call (rebuilt when the roads reload)."""
    from ...db import loads
    from ...pipeline.step4_summaries.water_routes import load_roads
    from sqlalchemy import func
    stamp = conn.execute(select(func.max(loads.c.loaded_at)).where(loads.c.source == "nrn_roads")).scalar()
    with _roads_lock:
        held = _roads.get(province)
        if held and held[0] == stamp:
            return held[1]
    roads = load_roads(conn, province)
    with _roads_lock:
        _roads[province] = (stamp, roads)
    return roads


def _near_water(conn, province, lat, lon):
    """The lakes and rivers within NEAR_DEG of a place: [{kind, size, paths}], largest first."""
    c = water_bodies.c
    rows = conn.execute(select(c.kind, c.size, c.geometry).where(
        c.province == province, c.lat.between(lat - NEAR_DEG, lat + NEAR_DEG),
        c.lon.between(lon - NEAR_DEG * 2, lon + NEAR_DEG * 2)).order_by(c.size.desc()).limit(NEAR_MAX)).all()
    return [{"kind": kind, "size": _number(size, 2), "paths": json.loads(geometry)} for kind, size, geometry in rows]


def _line_km(line):
    """A drawn path's length in km (great circle between its points); None without a path."""
    if not line:
        return None
    xy = np.radians(np.asarray(line, dtype=float))
    lon, lat = xy[:, 0], xy[:, 1]
    a = np.sin(np.diff(lat) / 2) ** 2 + np.cos(lat[:-1]) * np.cos(lat[1:]) * np.sin(np.diff(lon) / 2) ** 2
    return _number((2 * 6371.0 * np.arcsin(np.sqrt(a))).sum(), 1)


def route(province, licence):
    """One well's place, its filed sources (AB) with their road paths, the nearest known source and its path, and the
    lakes and rivers around; None when the well has no row in water_routes."""
    from ...pipeline.step4_summaries.water_routes import route as road_path
    with map_data.get_engine().connect() as conn:
        c = water_routes.c
        well = conn.execute(select(water_routes).where(c.province == province, c.licence == licence)).mappings().first()
        if not well:
            return None
        roads = _roads_for(conn, province)
        f = frac_water.c
        filed = pd.read_sql(select(f.latitude, f.longitude, f.water_m3, f.supplier, f.source_type, f.kind, f.haul_km)
                            .where(f.province == province, f.licence == licence, f.latitude.isnot(None)), conn)
        water = _near_water(conn, province, well["lat"], well["lon"])
    sources = []
    places = filed.assign(lat=filed.latitude.round(5), lon=filed.longitude.round(5))  # as filed (~1 m)
    for (lat, lon), g in places.groupby(["lat", "lon"]):
        label = next((s for s in g.supplier if isinstance(s, str) and s.strip()), None) or str(g.source_type.iat[0])
        line = None
        if roads is not None:
            line = road_path(roads, well["lat"], well["lon"], lat, lon)
        sources.append({"label": label, "kind": str(g.kind.iat[0]), "water_m3": _number(g.water_m3.sum()),
                        "lat": float(lat), "lon": float(lon), "straight_km": _number(g.haul_km.iat[0], 1),
                        "road_km": _line_km(line), "line": line})
    sources.sort(key=lambda s: -(s["water_m3"] or 0))
    best = None
    if well["best_lat"] is not None and roads is not None:
        best = {"label": well["best_label"], "kind": well["best_kind"], "lat": well["best_lat"], "lon": well["best_lon"],
                "road_km": _number(well["best_road_km"], 1),
                "line": road_path(roads, well["lat"], well["lon"], well["best_lat"], well["best_lon"])}
    return {"id": map_data.map_id(province, licence), "lat": well["lat"], "lon": well["lon"],
            "road_km": _number(well["road_km"], 1), "straight_km": _number(well["straight_km"], 1),
            "sources": sources, "best": best, "water": water}


def _plain_rows(df):
    """A frame's rows as dicts with blanks (NaN) as None."""
    return [{k: _plain_value(v) for k, v in r.items()} for r in df.to_dict("records")]


def _plain_value(v):
    if isinstance(v, float) and np.isnan(v):
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    return v


def disclosure(province, licence):
    """One well's frac disclosure as filed with the regulator: its jobs (AB: AER frac disclosures with dates and stages;
    BC: BCER disclosures, proppant tonnes estimated) and every water source disclosed for it (frac_water: type as filed,
    supplier, diversion licence, m³, straight haul), oldest first. Empty lists for a well with none."""
    forms = {licence, licence.lstrip("0")}  # the regulators' own tables keep the licence as filed (padded or not)
    with map_data.get_engine().connect() as conn:
        if province == "AB":
            d = aer_frac_disclosures.c
            jobs = pd.read_sql(select(d.start_date.label("start"), d.end_date.label("end"), d.stages, d.water_m3,
                                      d.proppant_t).where(d.licence_number.in_(forms)).order_by(d.start_date), conn)
        elif province == "BC":
            d = bcer_frac_disclosures.c
            jobs = pd.read_sql(select(d.frac_date.label("start"), d.water_m3, d.proppant_t)
                               .where(d.wa_num.in_(forms)).order_by(d.frac_date), conn)
        else:
            jobs = pd.DataFrame()
        f = frac_water.c
        sources = pd.read_sql(select(f.date, f.kind, f.source_type, f.supplier, f.permit_id, f.permit_type, f.water_m3,
                                     f.haul_km).where(f.province == province, f.licence == licence)
                              .order_by(f.date, f.source_id), conn)
    if "stages" in jobs:
        jobs["stages"] = jobs.stages.astype("Int64").astype(object).where(jobs.stages.notna(), None)
    return {"jobs": _plain_rows(jobs), "sources": _plain_rows(sources)}
