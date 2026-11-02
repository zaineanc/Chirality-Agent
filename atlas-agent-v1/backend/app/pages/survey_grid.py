"""The map's township grid (Home's "Township grid" layer): every Dominion Land Survey township as an outline with its
label, from the governments' own grids. Alberta's from the Government of Alberta's Alberta Township System (ATS v4.1,
Open Government Licence – Alberta); Saskatchewan's, Manitoba's and BC's Peace River Block's from Indigenous Services
Canada's Dominion Land Survey grid (every meridian E1–W6). A township both have is taken from Alberta's.

Fetched once from their map services (about 30 requests) and kept, gzipped, in data/cache/survey_grid.json.gz: the
survey grid doesn't change, so delete the file to fetch it again. Sections, quarters and legal subdivisions are not
here: the page draws Alberta's straight from its map service when zoomed in."""
import gzip
import json
import os
import threading
import requests
from ...core.config import DATA_DIR
from ...pipeline.common.bronze import USER_AGENT

GRID_FILE = os.path.join(DATA_DIR, "cache", "survey_grid.json.gz")
ALBERTA = "https://geospatial.alberta.ca/titan/rest/services/base/alberta_township_system/MapServer/7"
CANADA = "https://geo.sac-isc.gc.ca/geomatics/rest/services/ATRIS_PRD/DOMINION_LAND_SURVEY_E/MapServer/2"
PAGE = 1000          # both services answer at most 1,000 (Alberta) or 2,000 (Canada) features a request
SIMPLIFY = 0.0001    # degrees (~10 m): township outlines are straight lines between survey corners
_lock = threading.Lock()


def _layer(url, fields):
    """Every feature of a map service layer (attributes `fields`, outlines in degrees), a page at a time."""
    features, offset = [], 0
    while True:
        answer = requests.get(f"{url}/query", timeout=60, headers={"User-Agent": USER_AGENT}, params={
            "where": "1=1", "outFields": fields, "returnGeometry": "true", "outSR": 4326, "geometryPrecision": 5,
            "maxAllowableOffset": SIMPLIFY, "orderByFields": "OBJECTID", "resultOffset": offset,
            "resultRecordCount": PAGE, "f": "json"})
        answer.raise_for_status()
        page = answer.json()
        if "error" in page:
            raise RuntimeError(f"{url}: {page['error'].get('message')}")
        features += page.get("features", [])
        if not page.get("exceededTransferLimit") and len(page.get("features", [])) < PAGE:
            return features
        offset += len(page["features"])


def _label_point(rings):
    """Where a township's label goes: the middle of its outline's extent."""
    xs = [x for ring in rings for x, _ in ring]
    ys = [y for ring in rings for _, y in ring]
    return [round((min(xs) + max(xs)) / 2, 5), round((min(ys) + max(ys)) / 2, 5)]


def build():
    """The township grid as GeoJSON: one outline (Polygon) and one label point per township, each with `twp`, `rge`,
    `mer` (e.g. "W5"), `label` ("T24 R1 W5") and `source` ("ab" or "canada"); outline features carry `line` = 1."""
    townships = {}
    for row in _layer(ALBERTA, "TWP,RGE,M"):
        a = row["attributes"]
        townships[(int(a["TWP"]), int(a["RGE"]), f"W{int(a['M'])}")] = ("ab", row["geometry"]["rings"])
    for row in _layer(CANADA, "TWP,RGE,MERIDIAN"):
        a = row["attributes"]
        key = (int(a["TWP"]), int(a["RGE"]), a["MERIDIAN"].strip())
        townships.setdefault(key, ("canada", row["geometry"]["rings"]))
    features = []
    for (twp, rge, mer), (source, rings) in sorted(townships.items(), key=lambda kv: (kv[0][2], kv[0][1], kv[0][0])):
        props = {"twp": twp, "rge": rge, "mer": mer, "label": f"T{twp} R{rge} {mer}", "source": source}
        features.append({"type": "Feature", "properties": {**props, "line": 1},
                         "geometry": {"type": "Polygon", "coordinates": rings}})
        features.append({"type": "Feature", "properties": props,
                         "geometry": {"type": "Point", "coordinates": _label_point(rings)}})
    return {"type": "FeatureCollection", "features": features}


def grid_gzip():
    """The township grid as gzipped GeoJSON bytes: the kept copy, else fetched now and kept."""
    with _lock:
        if GRID_FILE and os.path.exists(GRID_FILE):
            with open(GRID_FILE, "rb") as f:
                return f.read()
        body = gzip.compress(json.dumps(build(), separators=(",", ":")).encode(), compresslevel=6)
        if GRID_FILE:
            os.makedirs(os.path.dirname(GRID_FILE), exist_ok=True)
            with open(GRID_FILE + ".tmp", "wb") as f:
                f.write(body)
            os.replace(GRID_FILE + ".tmp", GRID_FILE)
        return body
