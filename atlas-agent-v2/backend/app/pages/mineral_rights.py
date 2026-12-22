"""Home's "Rights" layer: Crown mineral rights held today (mineral_rights, from pipeline/step1_sources/mineral_rights.py)
as GeoJSON per province, how many each province has (no data, no option), and one right's details.

A feature's id is "<province>|<right_id>"; its only other property is x, the expiry date when the province gives one
(the layer marks what expires within a year). The GeoJSON is built once per load of the province's source, gzipped."""
import gzip
import json
import threading
from sqlalchemy import func, select
from ...db import get_engine, mineral_rights, loads

SOURCE_OF = {"AB": "ab_rights", "SK": "sk_rights", "BC": "bc_rights"}
_cache, _lock = {}, threading.Lock()


def provinces():
    """{province: rights} for the provinces with mineral rights."""
    t = mineral_rights.c
    with get_engine().connect() as conn:
        return {p: int(n) for p, n in conn.execute(select(t.province, func.count()).group_by(t.province)).all() if n}


def _feature(row):
    rings = json.loads(row.geometry or "[]")
    props = {"_id": f"{row.province}|{row.right_id}"}
    if row.expiry:
        props["x"] = row.expiry
    return {"type": "Feature", "properties": props,
            "geometry": {"type": "MultiPolygon", "coordinates": [[ring] for ring in rings]}}


def geojson_gzip(province):
    """The province's rights as gzipped GeoJSON."""
    if province not in SOURCE_OF:
        raise ValueError(f"No mineral rights for {province!r}")
    t = mineral_rights.c
    with _lock, get_engine().connect() as conn:
        key = conn.execute(select(loads.c.loaded_at).where(loads.c.source == SOURCE_OF[province])).scalar()
        if province not in _cache or _cache[province][0] != key:
            rows = conn.execute(select(t.province, t.right_id, t.expiry, t.geometry)
                                .where(t.province == province).order_by(t.right_id)).all()
            features = [_feature(r) for r in rows if r.geometry and r.geometry != "[]"]
            body = {"type": "FeatureCollection", "features": features}
            _cache[province] = (key, gzip.compress(json.dumps(body, separators=(",", ":")).encode(), 6))
        return _cache[province][1]


def detail(item_id):
    """One right ("<province>|<right_id>") with its outline rings, or None."""
    province, _, right_id = (item_id or "").partition("|")
    t = mineral_rights.c
    with get_engine().connect() as conn:
        row = conn.execute(select(mineral_rights).where((t.province == province) & (t.right_id == right_id))).first()
    if row is None:
        return None
    d = dict(row._mapping)
    d["rings"] = json.loads(d.pop("geometry") or "[]")
    d["type"] = d.pop("kind")   # Lease, Licence...: "kind" names what was picked
    return {"kind": "right", "id": item_id, **d}
