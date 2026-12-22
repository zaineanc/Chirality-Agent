"""Pipelines on the map: the segments for a view (the longest when there are too many) and one segment's
details."""
import numpy as np
from sqlalchemy import select
from ...db import ab_pipelines, bc_pipelines, sk_pipelines
from .map_data import json_safe, status_keep, PIPELINE_LIMIT
from . import map_data as M  # get_engine / _data through the module: the tests patch them there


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
    d = M._data()
    pipes, points = d["pipelines"], d["pipe_points"]
    if codes is None:
        keep = np.ones(len(pipes), dtype=bool)
    else:
        # a copy: pandas hands the mask out read-only, and it is narrowed in place below
        keep = pipes.operator.isin(codes).to_numpy(copy=True)
    if province is not None:
        keep &= (pipes.province == province).values
    if pipeline_statuses is not None:
        keep &= status_keep(pipes, "pipelines", pipeline_statuses=pipeline_statuses)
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
                 "properties": json_safe({"id": r["segment_id"], "province": r["province"], "operator": _text(r["operator"]),
                                       "operator_name": _text(r["operator_name"]),
                                       "type": _text(r["line_type"]) or _text(r["substance"]),
                                       "substance": _text(r["substance"]), "status": _text(r["status"]),
                                       "length_m": r["length_m"]})}
                for r in chosen.to_dict("records")]
    return {"type": "FeatureCollection", "features": features, "partial": bool(partial), "total": int(keep.sum())}


def pipeline_detail(conn, d, segment_id):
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
