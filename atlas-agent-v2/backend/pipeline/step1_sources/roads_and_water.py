import io
import os
import struct
import tempfile
import zipfile
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from ...core.provinces import PROVINCES
from ...db import road_edges, road_nodes, water_bodies
from ..common import quality
from ..common.base import PipelineSource
from ..common.bronze import fetch, last_fetched
from .bcer_well_detail import NO_LINKS

# Roads and water bodies for the Water page's haul routes (added 2026-12-29; design
# docs/superpowers/specs/2026-12-29-water-design.md), one file per province (AB, SK, BC):
#   - Statistics Canada's National Road Network (NRN, GeoPackage; Open Government Licence - Canada): every road segment
#     as a graph: road_nodes (segment ends, ~1 m apart merged) and road_edges (length in km, paved or not, class).
#   - NRCan's CanVec Hydro at 1:250,000 (shapefiles; Open Government Licence - Canada): permanent lakes and rivers,
#     simplified to ~50 m, for the distance from each well to the nearest one.
# Both change slowly and are large (roads ~540 MB, water ~175 MB for the three provinces): downloaded once a year.
# Coordinates are NAD83 degrees in both files, as Atlas stores them.

ROADS_URL = "https://geo.statcan.gc.ca/nrn_rrn/{p}/nrn_rrn_{p}_GPKG.zip"
WATER_URL = "https://ftp.maps.canada.ca/pub/nrcan_rncan/vector/canvec/shp/Hydro/canvec_250K_{P}_Hydro_shp.zip"
REFRESH_DAYS = 365
NODE_DIGITS = 5            # segment ends rounded to ~1 m become one node
SKIP_CLASSES = {"Rapid Transit"}  # not a road a truck can use
SIMPLIFY_DEG = 0.0005      # ~50 m
MIN_LAKE_KM2 = 0.01        # smaller ponds left out (thousands of them, no use as a source)
EARTH_KM = 6371.0
KM_PER_DEG_LAT = 110.57
KM_PER_DEG_LON = 111.32    # at the equator; times cos(latitude)
MIN_EDGES = {"AB": 300_000, "SK": 200_000, "BC": 150_000}   # AB 443,593 segments in NRN 17.0
MIN_WATER = {"AB": 30_000, "SK": 30_000, "BC": 30_000}


def _fresh(previous, name):
    """True when `name` was downloaded less than REFRESH_DAYS ago: no need to ask again."""
    when = last_fetched(previous, name)
    if not when:
        return False
    if isinstance(when, str):
        when = datetime.fromisoformat(when)
    return datetime.now() - when.replace(tzinfo=None) < timedelta(days=REFRESH_DAYS)


def _yearly(previous, files):
    """{name: (url, content)} for {name: url}: content None (kept) when downloaded within the year."""
    out = {}
    for name, url in files.items():
        if _fresh(previous, name):
            out[name] = (url, None)
        else:
            out[name] = (url, fetch(url, timeout=1800))
    return out


def _km_between(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_KM * np.arcsin(np.sqrt(a))


# ── roads ───────────────────────────────────────────────────────────────────────────────────────────────────────

def _wkb(blob):
    """A GeoPackage geometry blob's WKB: the 8-byte header and the envelope its flags announce dropped."""
    envelope = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[(blob[3] >> 1) & 7]
    return blob[8 + envelope:]


def _gpkg_roads(zipped):
    """(geometry blobs, road class, paved) of the English GeoPackage's road segments."""
    import sqlite3
    z = zipfile.ZipFile(io.BytesIO(zipped))
    name = [n for n in z.namelist() if n.lower().endswith("_en.gpkg")][0]
    handle, path = tempfile.mkstemp(suffix=".gpkg")
    try:
        with os.fdopen(handle, "wb") as f:
            f.write(z.read(name))
        conn = sqlite3.connect(path)
        try:
            table = conn.execute("SELECT table_name FROM gpkg_contents WHERE table_name LIKE '%ROADSEG'").fetchone()[0]
            rows = conn.execute(f'SELECT geom, ROADCLASS, PAVSTATUS FROM "{table}"').fetchall()
        finally:
            conn.close()
    finally:
        os.remove(path)
    return rows


def road_graph(zipped, province):
    """(road_nodes rows, road_edges rows) for one province's NRN GeoPackage zip: each segment's two ends as nodes
    (merged when they round to the same ~1 m point) and its length along the line in km."""
    import shapely
    rows = [r for r in _gpkg_roads(zipped) if r[0] and r[1] not in SKIP_CLASSES]
    lines = shapely.from_wkb([_wkb(r[0]) for r in rows])
    road_class = np.array([r[1] for r in rows], dtype=object)
    paved = np.array([str(r[2]) == "Paved" for r in rows])
    parts, owner = shapely.get_parts(lines, return_index=True)   # a multi-line segment's parts each become an edge
    coords, index = shapely.get_coordinates(parts, return_index=True)
    lon, lat = coords[:, 0], coords[:, 1]
    same = index[1:] == index[:-1]
    step = np.where(same, _km_between(lat[:-1], lon[:-1], lat[1:], lon[1:]), 0.0)
    km = np.bincount(index[:-1], weights=step, minlength=len(parts))
    first = np.searchsorted(index, np.arange(len(parts)))
    last = np.searchsorted(index, np.arange(len(parts)), side="right") - 1
    ends = pd.DataFrame({"lat": np.round(np.concatenate([lat[first], lat[last]]), NODE_DIGITS),
                         "lon": np.round(np.concatenate([lon[first], lon[last]]), NODE_DIGITS)})
    node, unique = pd.factorize(pd.MultiIndex.from_frame(ends))
    n = len(parts)
    edges = pd.DataFrame({"province": province, "a": node[:n], "b": node[n:], "km": np.round(km, 4),
                          "paved": np.where(paved[owner], "Y", "N"), "road_class": road_class[owner]})
    edges = edges[(edges.a != edges.b) & (edges.km > 0)].reset_index(drop=True)
    edges.insert(1, "edge", np.arange(len(edges)))
    nodes = pd.DataFrame({"province": province, "node": np.arange(len(unique)),
                          "lat": unique.get_level_values(0), "lon": unique.get_level_values(1)})
    return nodes, edges


# ── water bodies ────────────────────────────────────────────────────────────────────────────────────────────────

def read_shapes(shp):
    """Each record of a polygon or line shapefile as a list of parts ([[x, y], ...] arrays); None for a null shape.
    Only x and y are read (Z and M values, when present, follow the points and are skipped)."""
    out, pos = [], 100
    while pos + 8 <= len(shp):
        length = struct.unpack(">i", shp[pos + 4:pos + 8])[0] * 2
        content = shp[pos + 8:pos + 8 + length]
        pos += 8 + length
        if struct.unpack("<i", content[:4])[0] == 0:
            out.append(None)
            continue
        count, points = struct.unpack("<ii", content[36:44])
        starts = list(np.frombuffer(content, "<i4", count, 44)) + [points]
        xy = np.frombuffer(content, "<f8", points * 2, 44 + 4 * count).reshape(-1, 2)
        out.append([xy[a:b] for a, b in zip(starts[:-1], starts[1:])])
    return out


def read_dbf(dbf, fields):
    """{field: list of text} for the named fields of a dBASE table (latin-1, trimmed; "" when empty)."""
    count, header, size = struct.unpack("<IHH", dbf[4:12])
    layout, pos, offset = {}, 32, 1
    while dbf[pos] != 0x0D:
        name = dbf[pos:pos + 11].split(b"\0")[0].decode("latin-1")
        width = dbf[pos + 16]
        layout[name] = (offset, width)
        offset += width
        pos += 32
    records = np.frombuffer(dbf, f"S{size}", count, header)
    out = {}
    for field in fields:
        start, width = layout[field]
        out[field] = [r[start:start + width].decode("latin-1").strip() for r in records]
    return out


def _projected(parts):
    """Parts in km on a sinusoidal projection centred on the feature itself (x = (lon - its middle) x cos(lat)): areas
    true to well under 1% for a lake (centring matters: far from the centre the projection shears)."""
    middle = float(np.mean(parts[0][:, 0]))
    return [np.column_stack([(p[:, 0] - middle) * KM_PER_DEG_LON * np.cos(np.radians(p[:, 1])), p[:, 1] * KM_PER_DEG_LAT])
            for p in parts]


def _length_km(parts):
    """Along the parts, great circle between vertices."""
    return float(sum(_km_between(p[:-1, 1], p[:-1, 0], p[1:, 1], p[1:, 0]).sum() for p in parts))


def _name(values, *fields):
    for field in fields:
        if values[field] and values[field] != "None":
            return values[field][:150]
    return None


def water_layers(zipped, province):
    """water_bodies rows from one province's CanVec Hydro zip: permanent lakes (at least MIN_LAKE_KM2) and permanent
    rivers, each with a name when it has one, its size (km² or km), a point on it and its outline or line simplified
    to ~50 m (JSON [[[lon, lat], ...], ...] in 5 decimals)."""
    import json
    import shapely
    z = zipfile.ZipFile(io.BytesIO(zipped))
    names = z.namelist()
    rows = []
    for kind, prefix, name_fields in (("lake", "waterbody_", ("name_en", "namelk1en", "namerv1en")),
                                      ("river", "watercourse_", ("name_en", "name_1_en"))):
        shp_name = [n for n in names if os.path.basename(n).startswith(prefix) and n.endswith(".shp")][0]
        shapes = read_shapes(z.read(shp_name))
        table = read_dbf(z.read(shp_name[:-4] + ".dbf"), ["feature_id", "perm_en", *name_fields])
        for i, parts in enumerate(shapes):
            if parts is None or table["perm_en"][i] != "Permanent":
                continue
            if kind == "lake":
                flat = _projected(parts)
                size = abs(shapely.Polygon(flat[0], flat[1:]).area)
                if size < MIN_LAKE_KM2:
                    continue
            else:
                size = _length_km(parts)
            simple = [shapely.simplify(shapely.LineString(p), SIMPLIFY_DEG) for p in parts if len(p) >= 2]
            paths = [np.round(shapely.get_coordinates(s), 5).tolist() for s in simple]
            middle = parts[0][len(parts[0]) // 2]
            values = {f: table[f][i] for f in table}
            rows.append({"province": province, "feature_id": values["feature_id"][:40], "kind": kind,
                         "name": _name(values, *name_fields), "size": round(size, 3),
                         "lat": round(float(middle[1]), 5), "lon": round(float(middle[0]), 5),
                         "geometry": json.dumps(paths, separators=(",", ":"))})
    out = pd.DataFrame(rows, columns=[c.name for c in water_bodies.columns])
    return out.drop_duplicates(["province", "feature_id"], keep="first").reset_index(drop=True)


# ── the sources ─────────────────────────────────────────────────────────────────────────────────────────────────

def _file(province, kind):
    return f"{kind}_{province.lower()}.zip"


class RoadsSource(PipelineSource):
    key = "nrn_roads"
    name = "National Road Network (roads for haul routes)"
    provinces = None
    rules_version = 1

    def fetch(self, previous):
        return _yearly(previous, {_file(p, "roads"): ROADS_URL.format(p=p.lower()) for p in PROVINCES})

    def to_silver(self, raw):
        nodes, edges = [], []
        for province in PROVINCES:
            n, e = road_graph(raw[_file(province, "roads")], province)
            nodes.append(n)
            edges.append(e)
        return {road_nodes: pd.concat(nodes, ignore_index=True), road_edges: pd.concat(edges, ignore_index=True)}, NO_LINKS

    def checks(self, tables, links):
        edges = tables[road_edges]
        out = [quality.unique(tables[road_nodes], ["province", "node"], "road nodes unique")]
        for province, minimum in MIN_EDGES.items():
            out.append(quality.min_rows(edges[edges.province == province], minimum, f"{province} road segments"))
        return out


class WaterBodiesSource(PipelineSource):
    key = "canvec_hydro"
    name = "CanVec lakes and rivers"
    provinces = None
    rules_version = 1

    def fetch(self, previous):
        return _yearly(previous, {_file(p, "hydro"): WATER_URL.format(P=p) for p in PROVINCES})

    def to_silver(self, raw):
        parts = [water_layers(raw[_file(p, "hydro")], p) for p in PROVINCES]
        return {water_bodies: pd.concat(parts, ignore_index=True)}, NO_LINKS

    def checks(self, tables, links):
        df = tables[water_bodies]
        out = [quality.unique(df, ["province", "feature_id"], "water bodies unique")]
        for province, minimum in MIN_WATER.items():
            out.append(quality.min_rows(df[df.province == province], minimum, f"{province} lakes and rivers"))
        return out
