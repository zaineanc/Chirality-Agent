"""Home's "Land sales" layer: Crown P&NG land sale parcels (land_sale_parcels, from pipeline/step1_sources/land_sales.py)
as GeoJSON per province, how many each province has (no data, no option), and one parcel's details.

A feature's id is "<province>|<parcel_id>"; its properties are what the map draws and filters on: s (status), d (sale
date), h ($/ha), b (the buyer, or SK's holder). The GeoJSON is built once per load of the province's source and kept gzipped."""
import gzip
import json
import threading
from sqlalchemy import func, select
from ...db import get_engine, land_sale_parcels, loads

SOURCE_OF = {"AB": "ab_land_sales", "SK": "sk_land_sales", "BC": "bc_land_sales"}
_cache, _lock = {}, threading.Lock()


def _loaded(conn, province):
    return conn.execute(select(loads.c.loaded_at).where(loads.c.source == SOURCE_OF[province])).scalar()


def provinces():
    """{province: parcels} for the provinces with land sales."""
    t = land_sale_parcels.c
    with get_engine().connect() as conn:
        return {p: int(n) for p, n in conn.execute(select(t.province, func.count()).group_by(t.province)).all() if n}


def _feature(row):
    """One parcel as a GeoJSON feature (a Polygon per part, as a MultiPolygon: parcels are often several sections)."""
    rings = json.loads(row.geometry or "[]")
    props = {"_id": f"{row.province}|{row.parcel_id}", "s": row.status, "d": row.sale_date}
    if row.per_ha is not None:
        props["h"] = round(row.per_ha, 2)
    if row.buyer:
        props["b"] = row.buyer
    return {"type": "Feature", "properties": props,
            "geometry": {"type": "MultiPolygon", "coordinates": [[ring] for ring in rings]}}


def geojson_gzip(province):
    """The province's parcels as gzipped GeoJSON (with "sales": the sale dates, newest first, for the layer's options)."""
    if province not in SOURCE_OF:
        raise ValueError(f"No land sales for {province!r}")
    t = land_sale_parcels.c
    with _lock, get_engine().connect() as conn:
        key = _loaded(conn, province)
        if province not in _cache or _cache[province][0] != key:
            rows = conn.execute(select(t.province, t.parcel_id, t.status, t.sale_date, t.per_ha, t.buyer, t.geometry)
                                .where(t.province == province)).all()
            features = [_feature(r) for r in rows if r.geometry and r.geometry != "[]"]
            sold = sorted({r.sale_date for r in rows if r.sale_date and r.status != "Offered"}, reverse=True)
            offered = sorted({r.sale_date for r in rows if r.sale_date and r.status == "Offered"})
            body = {"type": "FeatureCollection", "features": features, "sales": sold, "offered": offered}
            _cache[province] = (key, gzip.compress(json.dumps(body, separators=(",", ":")).encode(), 6))
        return _cache[province][1]


def detail(item_id):
    """One parcel ("<province>|<parcel_id>") with its outline rings, or None."""
    province, _, parcel_id = (item_id or "").partition("|")
    t = land_sale_parcels.c
    with get_engine().connect() as conn:
        row = conn.execute(select(land_sale_parcels).where((t.province == province) & (t.parcel_id == parcel_id))).first()
    if row is None:
        return None
    d = dict(row._mapping)
    d["rings"] = json.loads(d.pop("geometry") or "[]")
    return {"kind": "land_sale", "id": item_id, **d}
