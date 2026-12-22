import struct
import numpy as np
import pandas as pd

# A small reader for ESRI shapefiles inside a zip (AER publishes its spatial files this way), without a GIS library:
# the attribute table (.dbf) as text columns and each record's geometry as plain coordinates. Only what Atlas reads:
# points, multipoints and lines (with or without Z / M values, which are ignored), in the file's own coordinates.

POINT_TYPES = {1, 11, 21}
MULTIPOINT_TYPES = {8, 18, 28}
LINE_TYPES = {3, 13, 23, 5, 15, 25}  # polylines (and polygons: their rings, read the same way)


def find(zf, suffix):
    """The one member of zip `zf` whose name ends with `suffix` (case-insensitive), e.g. "_GCS_NAD83.shp"; error if
    there is none or several."""
    names = [n for n in zf.namelist() if n.lower().endswith(suffix.lower())]
    if len(names) != 1:
        raise ValueError(f"expected one *{suffix} in the zip, found {names or 'none'}")
    return names[0]


def read_dbf(data, encoding=None):
    """(the .dbf's records as a DataFrame of stripped text, None for blanks, deleted records left out; the mask of the
    records kept, in file order)."""
    count, header, size = struct.unpack("<IHH", data[4:12])
    fields, at = [], 32
    while data[at] != 0x0D:
        name = data[at:at + 11].split(b"\x00")[0].decode("ascii")
        fields.append((name, data[at + 16]))
        at += 32
    layout = np.dtype([("_deleted", "S1")] + [(n, f"S{w}") for n, w in fields])
    if layout.itemsize != size:
        raise ValueError(f"dbf record size {size} doesn't match its fields ({layout.itemsize})")
    rows = np.frombuffer(data, dtype=layout, count=count, offset=header)
    keep = rows["_deleted"] != b"*"
    out = {}
    for name, _ in fields:
        values = pd.Series(rows[name][keep]).str.decode(encoding or "cp1252").str.strip()
        out[name] = values.where(values != "", None)
    return pd.DataFrame(out), keep


def read_shp(data):
    """Each record's geometry, in record order: (x, y) for a point, [(x, y), ...] for a multipoint, [[(x, y), ...], ...]
    (one list per part) for a line; None for an empty record."""
    out, at, end = [], 100, len(data)
    while at + 8 <= end:
        _, words = struct.unpack(">ii", data[at:at + 8])
        body, at = data[at + 8:at + 8 + 2 * words], at + 8 + 2 * words
        kind = struct.unpack("<i", body[:4])[0]
        if kind in POINT_TYPES:
            out.append(struct.unpack("<2d", body[4:20]))
        elif kind in MULTIPOINT_TYPES:
            n = struct.unpack("<i", body[36:40])[0]
            out.append([tuple(p) for p in np.frombuffer(body, "<f8", 2 * n, 40).reshape(n, 2)])
        elif kind in LINE_TYPES:
            parts, n = struct.unpack("<2i", body[36:44])
            starts = list(np.frombuffer(body, "<i4", parts, 44)) + [n]
            xy = np.frombuffer(body, "<f8", 2 * n, 44 + 4 * parts).reshape(n, 2)
            out.append([xy[a:b] for a, b in zip(starts[:-1], starts[1:])])
        else:  # 0 = null shape
            out.append(None)
    return out


def read(zf, stem_suffix, encoding=None):
    """(attributes DataFrame, geometries list) of the shapefile in zip `zf` whose .shp name ends with `stem_suffix` +
    ".shp" (e.g. "Pipelines_GCS_NAD83"); a .cpg next to it gives the text encoding when there is one."""
    shp = find(zf, f"{stem_suffix}.shp")
    stem = shp[:-4]
    cpg = [n for n in zf.namelist() if n.lower() == f"{stem}.cpg".lower()]
    if cpg and not encoding:
        encoding = zf.read(cpg[0]).decode("ascii", "replace").strip() or None
        if encoding:  # Python's name for the codec
            encoding = {"UTF-8": "utf-8", "UTF8": "utf-8"}.get(encoding.upper(), encoding)
    attributes, keep = read_dbf(zf.read(f"{stem}.dbf"), encoding)
    geometries = read_shp(zf.read(shp))
    if len(geometries) != len(keep):
        raise ValueError(f"{shp}: {len(geometries):,} shapes but {len(keep):,} attribute records")
    return attributes, [g for g, k in zip(geometries, keep) if k]
