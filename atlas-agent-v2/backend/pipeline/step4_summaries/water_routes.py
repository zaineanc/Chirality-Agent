"""Each frac well's water haul, by road (gold table water_routes; design docs/superpowers/specs/2026-12-29-water-design.md).

The National Road Network (road_nodes, road_edges) is a graph per province; a place joins it at its nearest road node,
the straight walk to it added (lease roads are mostly not in the NRN). For each well with filed frac water:
  - Alberta: its filed sources' distance by road beside the straight line, water-weighted (one shortest-path search
    per well, ~10 ms each);
  - the nearest known source by road: any point an Alberta job drew from in the last five years, or a BC short-term
    water use permit in force in the last five years (one search from every candidate at once). Whether that source is
    open to the well's operator isn't known: it marks where water has been taken nearby;
  - the nearest permanent lake (with its size) and river, straight line (CanVec).
Saskatchewan files no frac water. route(...) draws one well's road paths for the page."""
import json
from datetime import datetime

import numpy as np
import pandas as pd
from sqlalchemy import delete, insert, select

from ...core.provinces import licence_key
from ...db import bc_water_permits, frac_water, get_engine, loads, road_edges, road_nodes, water_bodies, water_routes, \
    well_locations
from ..common.silver import records
from ..step_log import result

SOURCE = "water_routes"
PROVINCES = ("AB", "BC")
LIMIT_KM = 300            # no search goes further by road
SNAP_KM = 25              # a place further than this from any road is off the network (often filed with a wrong place)
CANDIDATE_YEARS = 5
EARTH_KM = 6371.0
WATER_STEP_DEG = 0.002    # lake outlines and rivers checked every ~200 m for the nearest one
JOB_GAP_DAYS = 30         # a well's filings within this many days of the one before are one job


def xyz(lat, lon):
    """Degrees as a point in km in 3D on the earth's sphere: the straight line between two points is the distance over
    the ground to within 0.1% up to ~250 km, with no projection to skew it (nearest points, snapping)."""
    lat, lon = np.radians(np.asarray(lat, dtype=float)), np.radians(np.asarray(lon, dtype=float))
    return EARTH_KM * np.column_stack([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)])


class Roads:
    """One province's road graph: node places, a symmetric sparse matrix of km and a tree of the nodes for snapping."""

    def __init__(self, nodes, edges):
        from scipy.sparse import csr_matrix
        from scipy.spatial import cKDTree
        self.lat, self.lon = nodes.lat.to_numpy(), nodes.lon.to_numpy()
        n = len(nodes)
        a, b, km = edges.a.to_numpy(), edges.b.to_numpy(), edges.km.to_numpy()
        self.graph = csr_matrix((np.r_[km, km], (np.r_[a, b], np.r_[b, a])), shape=(n, n))
        self.tree = cKDTree(xyz(self.lat, self.lon))

    def snap(self, lat, lon):
        """(nearest node, straight km to it) for each place; km is NaN beyond SNAP_KM."""
        km, node = self.tree.query(xyz(lat, lon))
        return node, np.where(km <= SNAP_KM, km, np.nan)


def load_roads(conn, province):
    """The province's Roads, or None before the roads source has loaded."""
    nodes = pd.read_sql(select(road_nodes.c.node, road_nodes.c.lat, road_nodes.c.lon)
                        .where(road_nodes.c.province == province).order_by(road_nodes.c.node), conn)
    if nodes.empty:
        return None
    edges = pd.read_sql(select(road_edges.c.a, road_edges.c.b, road_edges.c.km).where(road_edges.c.province == province),
                        conn)
    return Roads(nodes, edges)


def pair_km(roads, from_lat, from_lon, to_lat, to_lon):
    """Road km for each (from, to) pair (NaN when no road joins them within LIMIT_KM): one search per distinct start."""
    from scipy.sparse.csgraph import dijkstra
    start, start_km = roads.snap(from_lat, from_lon)
    end, end_km = roads.snap(to_lat, to_lon)
    out = np.full(len(start), np.nan)
    for node in np.unique(start):
        rows = np.flatnonzero(start == node)
        dist = dijkstra(roads.graph, indices=int(node), limit=LIMIT_KM)
        out[rows] = dist[end[rows]]
    out = out + start_km + end_km
    return np.where(np.isfinite(out), out, np.nan)


def nearest_by_road(roads, cand_lat, cand_lon, lat, lon):
    """For each place: (road km to the nearest candidate, that candidate's index); NaN and -1 when none is in reach."""
    from scipy.sparse.csgraph import dijkstra
    cand, cand_km = roads.snap(cand_lat, cand_lon)
    best_snap = {}
    for i, (node, km) in enumerate(zip(cand, cand_km)):  # several candidates on one node: the one nearest the road
        if np.isnan(km):
            continue
        if node not in best_snap or km < cand_km[best_snap[node]]:
            best_snap[node] = i
    nodes = np.array(sorted(best_snap))
    if not len(nodes):
        return np.full(len(lat), np.nan), np.full(len(lat), -1)
    dist, _, sources = dijkstra(roads.graph, indices=nodes, min_only=True, return_predecessors=True, limit=LIMIT_KM)
    place, place_km = roads.snap(lat, lon)
    found = np.where(np.isnan(place_km), -1, sources[place])
    index = np.array([best_snap.get(int(s), -1) for s in found])
    km = dist[place] + place_km + np.where(index >= 0, cand_km[np.maximum(index, 0)], np.nan)
    km = np.where(np.isfinite(km) & (index >= 0), km, np.nan)
    return km, index


def route(roads, from_lat, from_lon, to_lat, to_lon):
    """[[lon, lat], ...]: the straight walk to the road, the roads between, the walk off; None when out of reach."""
    from scipy.sparse.csgraph import dijkstra
    (start,), (start_km,) = roads.snap([from_lat], [from_lon])
    (end,), (end_km,) = roads.snap([to_lat], [to_lon])
    if np.isnan(start_km) or np.isnan(end_km):
        return None
    dist, previous = dijkstra(roads.graph, indices=int(start), limit=LIMIT_KM, return_predecessors=True)
    if not np.isfinite(dist[end]):
        return None
    path, node = [], int(end)
    while node >= 0 and node != start:
        path.append(node)
        node = int(previous[node])
    path.append(int(start))
    path.reverse()
    line = [[float(from_lon), float(from_lat)]]
    line += [[round(float(roads.lon[n]), 5), round(float(roads.lat[n]), 5)] for n in path]
    line.append([float(to_lon), float(to_lat)])
    return line


def nearest_water(conn, province, lat, lon):
    """(lake km, its km², river km) for each place, straight line to the nearest permanent lake outline and river
    (their lines checked every ~200 m); NaN when the water bodies aren't loaded."""
    import shapely
    from scipy.spatial import cKDTree
    w = pd.read_sql(select(water_bodies.c.kind, water_bodies.c.size, water_bodies.c.geometry)
                    .where(water_bodies.c.province == province), conn)
    nan = np.full(len(lat), np.nan)
    if w.empty or not len(lat):
        return nan, nan.copy(), nan.copy()
    places = xyz(lat, lon)
    out = []
    for kind in ("lake", "river"):
        rows = w[w.kind == kind].reset_index(drop=True)
        points, owner = [], []
        for i, text in enumerate(rows.geometry):
            for path in json.loads(text):
                if len(path) < 2:
                    continue
                dense = shapely.get_coordinates(shapely.segmentize(shapely.LineString(path), WATER_STEP_DEG))
                points.append(dense)
                owner.append(np.full(len(dense), i))
        if not points:
            out.append((nan.copy(), nan.copy()))
            continue
        coords = np.concatenate(points)
        km, hit = cKDTree(xyz(coords[:, 1], coords[:, 0])).query(places)
        out.append((km, rows["size"].to_numpy()[np.concatenate(owner)[hit]]))
    return out[0][0], out[0][1], out[1][0]


def _jobs(dates):
    """How many jobs a well's filing dates make (dates within JOB_GAP_DAYS of the one before are one job)."""
    days = pd.to_datetime(pd.Series(dates), errors="coerce").dropna().sort_values()
    if days.empty:
        return 0
    return int((days.diff().dt.days.fillna(JOB_GAP_DAYS + 1) > JOB_GAP_DAYS).sum())


def _wells(conn, fw, province):
    """One row per well with frac water in the province: jobs, water, the latest date and operator, its place."""
    here = fw[fw.province == province]
    if here.empty:
        return pd.DataFrame()
    ordered = here.sort_values("date")
    wells = ordered.groupby("licence").agg(water_m3=("water_m3", "sum"), last_date=("date", "max"),
                                           operator_ba=("operator_ba", "last"))
    wells["jobs"] = here.groupby("licence").date.apply(_jobs)
    places = pd.read_sql(select(well_locations.c.licence_number, well_locations.c.latitude, well_locations.c.longitude)
                         .where(well_locations.c.province == province), conn)
    places["licence"] = licence_key(places.licence_number, province)
    places = places.dropna(subset=["latitude"]).drop_duplicates("licence").set_index("licence")
    wells["lat"] = places.latitude.reindex(wells.index)
    wells["lon"] = places.longitude.reindex(wells.index)
    return wells.dropna(subset=["lat"]).reset_index()


def _ab_candidates(fw):
    """Every point an Alberta job drew from in the last CANDIDATE_YEARS (to ~100 m), named by its supplier, else its
    source type, as filed for most water there. Recycled water is left out: it sits at another operator's well."""
    ab = fw[(fw.province == "AB") & fw.latitude.notna() & (fw.kind != "reused")]
    if ab.empty:
        return pd.DataFrame(columns=["lat", "lon", "label"])
    start = f"{int(ab.date.max()[:4]) - CANDIDATE_YEARS}{ab.date.max()[4:]}"
    recent = ab[ab.date >= start].assign(lat=lambda x: x.latitude.round(3), lon=lambda x: x.longitude.round(3))
    recent = recent.assign(label=recent.supplier.where(recent.supplier.notna() & (recent.supplier != ""), recent.source_type))
    top = recent.sort_values("water_m3", ascending=False).drop_duplicates(["lat", "lon"])
    return top[["lat", "lon", "label"]].reset_index(drop=True)


def _bc_candidates(conn, fw):
    """BC short-term water use permits in force in the last CANDIDATE_YEARS of BC filings, named by source and holder."""
    bc = fw[fw.province == "BC"]
    p = pd.read_sql(select(bc_water_permits.c.latitude, bc_water_permits.c.longitude, bc_water_permits.c.source_name,
                           bc_water_permits.c.source_type, bc_water_permits.c.proponent, bc_water_permits.c.end_date),
                    conn)
    if p.empty or bc.empty:
        return pd.DataFrame(columns=["lat", "lon", "label"])
    start = f"{int(bc.date.max()[:4]) - CANDIDATE_YEARS}{bc.date.max()[4:]}"
    p = p[(p.end_date.fillna("9999") >= start) & p.latitude.notna()]
    where = p.source_name.where(p.source_name.notna(), p.source_type)
    label = where.fillna("Permit") + " · " + p.proponent.fillna("")
    return pd.DataFrame({"lat": p.latitude, "lon": p.longitude, "label": label.str[:200]}).reset_index(drop=True)


def _ab_hauls(roads, fw, wells):
    """Alberta wells' filed-source distances, water-weighted: straight_km, road_km, routed_m3."""
    rows = fw[(fw.province == "AB") & fw.latitude.notna() & fw.haul_km.notna()]
    rows = rows.merge(wells[["licence", "lat", "lon"]], on="licence")
    if rows.empty:
        return pd.DataFrame(columns=["licence", "straight_km", "road_km", "routed_m3"])
    rows = rows.assign(road=pair_km(roads, rows.lat, rows.lon, rows.latitude, rows.longitude))
    routed = rows.dropna(subset=["road"])
    out = pd.DataFrame({
        "straight_km": (rows.haul_km * rows.water_m3).groupby(rows.licence).sum() / rows.water_m3.groupby(rows.licence).sum(),
        "road_km": (routed.road * routed.water_m3).groupby(routed.licence).sum()
                   / routed.water_m3.groupby(routed.licence).sum(),
        "routed_m3": routed.water_m3.groupby(routed.licence).sum()})
    return out.reset_index().rename(columns={"index": "licence"})


def water_route_rows(conn):
    """The water_routes rows for every province with frac water (empty before the roads have loaded)."""
    fw = pd.read_sql(select(frac_water), conn)
    parts = []
    for province in PROVINCES:
        roads = load_roads(conn, province)
        wells = _wells(conn, fw, province)
        if roads is None or wells.empty:
            continue
        if province == "AB":
            wells = wells.merge(_ab_hauls(roads, fw, wells), on="licence", how="left")
            candidates, kind = _ab_candidates(fw), "source"
        else:
            candidates, kind = _bc_candidates(conn, fw), "permit"
        for column in ("straight_km", "road_km", "routed_m3"):
            if column not in wells:
                wells[column] = np.nan
        wells["best_kind"], wells["best_label"] = None, None
        wells["best_lat"], wells["best_lon"], wells["best_road_km"] = np.nan, np.nan, np.nan
        if len(candidates):
            km, index = nearest_by_road(roads, candidates.lat, candidates.lon, wells.lat, wells.lon)
            found = index >= 0
            pick = candidates.iloc[index[found]]
            wells.loc[found, "best_kind"] = kind
            wells.loc[found, "best_label"] = pick.label.to_numpy()
            wells.loc[found, "best_lat"] = pick.lat.to_numpy()
            wells.loc[found, "best_lon"] = pick.lon.to_numpy()
            wells.loc[found, "best_road_km"] = km[found]
        wells["lake_km"], wells["lake_km2"], wells["river_km"] = nearest_water(conn, province, wells.lat, wells.lon)
        wells["province"] = province
        parts.append(wells)
    if not parts:
        return pd.DataFrame(columns=[c.name for c in water_routes.columns])
    out = pd.concat(parts, ignore_index=True)
    for column in ("straight_km", "road_km", "best_road_km", "lake_km", "river_km"):
        out[column] = out[column].round(2)
    return out[[c.name for c in water_routes.columns]]


def build_water_routes(engine=None):
    """Rebuild water_routes with a `loads` record, in one transaction. Returns the rows written."""
    with (engine or get_engine()).begin() as conn:
        rows = water_route_rows(conn)
        conn.execute(delete(water_routes))
        if len(rows):
            conn.execute(insert(water_routes), records(rows))
        conn.execute(delete(loads).where(loads.c.source == SOURCE))
        conn.execute(insert(loads).values(source=SOURCE, unit=SOURCE, rows=len(rows),
                                          loaded_at=datetime.now().isoformat(timespec="seconds")))
    result(SOURCE, "built", len(rows))
    return len(rows)
