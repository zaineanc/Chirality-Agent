# The Shared page's Assets view: an operator's wells, facilities and pipelines as the public data has them today (the
# licensee in the map cache, through the operator's company group), filtered, searched by licence, sorted and paged on
# the server (a large operator holds tens of thousands of wells: the browser only ever gets one page), each with how many
# shared files the account may see on it.
import numpy as np
import pandas as pd

from . import map_data

KINDS = ("wells", "facilities", "pipelines")
ASSET_KIND = {"wells": "well", "facilities": "facility", "pipelines": "pipeline"}  # the kind a file record names
PAGE = 100
OPTION_MAX = 400   # values a filter offers at most (a select; the search narrows the rest)

# each kind's frame columns: (row key, frame column); None = not in this kind
COLUMNS = {
    "wells": {"id": "id", "licence": "licence_number", "label": "label", "name": "well_name", "province": "province",
              "location": "surface_location", "field": "field", "formation": "formation", "status": "status",
              "group": "status", "boe_day": "boe_day", "operator": "operator", "lat": "latitude", "lon": "longitude"},
    "facilities": {"id": "facility_id", "licence": "facility_id", "label": "facility_id", "name": "facility_name",
                   "province": "province", "location": "location", "type": "facility_type", "status": "status",
                   "group": "status_group", "operator": "operator_ba", "lat": "latitude", "lon": "longitude"},
    "pipelines": {"id": "segment_id", "licence": "segment_id", "label": "segment_id", "name": "line_type",
                  "province": "province", "type": "line_type", "status": "status", "group": "status_group",
                  "substance": "substance", "length_m": "length_m", "operator": "operator"},
}
# the filters each kind offers, in the order the page shows them (cascading: each narrows the next one's values)
FILTERS = {"wells": ("province", "field", "formation", "status"), "facilities": ("province", "type", "status"),
           "pipelines": ("province", "status", "substance")}
FILTER_COLUMN = {"status": "group"}   # status filters pick a status group (the map's ticks), not the registry's word
SORTS = {"wells": "boe_day", "facilities": "licence", "pipelines": "licence"}
DESCENDING_FIRST = {"boe_day", "length_m", "files"}


def _digits(text):
    return "".join(ch for ch in str(text) if ch.isdigit())


def _frame(d, kind):
    """The kind's cached frame with the page's columns (renamed to their row keys), built once per map cache and kept in
    it (the pipelines' licences take ~1.5 s to join)."""
    frames = d.setdefault("asset_frames", {})
    if kind not in frames:
        frames[kind] = _build_frame(d, kind)
    return frames[kind]


def _build_frame(d, kind):
    frame = d[kind]
    columns = COLUMNS[kind]
    out = pd.DataFrame({key: frame[column].values for key, column in columns.items()})
    if kind == "wells":  # the well's UWIs (one per event): searched, the first one shown
        uwis = _well_uwis(d)
        lists = [uwis.get(i, []) for i in out["id"].astype(str)]
        out["uwis"] = [[_formatted(u) for u in found] for found in lists]
        out["uwi"] = [first_or_none(found) for found in out["uwis"]]
    if kind == "pipelines":
        # the licence each segment is filed under (the cache holds segment ids only), and where it starts: its first
        # route point (rows without a route have none)
        out["licence"] = out["id"].astype(str).map(_licences(d)).fillna(out["id"].astype(str)).values
        out["label"] = out["licence"].values
        points = d["pipe_points"]
        first, last = frame["first"].values, frame["last"].values
        has = last > first
        lat = np.full(len(frame), np.nan)
        lon = np.full(len(frame), np.nan)
        lat[has] = points["lat"][first[has]]
        lon[has] = points["lon"][first[has]]
        out["lat"], out["lon"] = lat, lon
    out["hay"] = _hay(out)
    return out


def _licences(d):
    """{segment id: licence} for every pipeline: AB licence-line, SK licence, BC project-segment (its segment id), read
    once per map cache and kept in it."""
    if "asset_licences" not in d:
        from sqlalchemy import select
        from ...db import ab_pipelines, get_engine, sk_pipelines
        with get_engine().connect() as conn:
            found = dict(conn.execute(select(ab_pipelines.c.segment_id, ab_pipelines.c.licence_line)).all())
            found.update(conn.execute(select(sk_pipelines.c.segment_id, sk_pipelines.c.licence)).all())
        d["asset_licences"] = {str(k): str(v) for k, v in found.items() if v}
    return d["asset_licences"]


def first_or_none(values):
    if values:
        return values[0]
    return None


def _formatted(raw):
    """A raw UWI as it's written ("100/01-01-001-15W4/00"; anything else as it is)."""
    from .acquisitions import format_uwi
    return format_uwi(raw) or raw


def _well_uwis(d):
    """{map well id: [raw UWI, ...]} once per map cache: AB / SK from the map's well events (Petrinex's well id = "ABWI" /
    "SKWI" + the UWI), BC from BCER's production (one per WA number and event)."""
    if "asset_uwis" not in d:
        found = {}
        events = d["events"]
        for well_id, province, licence in zip(events.well_id, events.province, events.licence_number):
            text = str(well_id or "")
            if text[:4] in ("ABWI", "SKWI"):
                found.setdefault(map_data.map_id(province, licence), []).append(text[4:])
        from sqlalchemy import select
        from ...db import bc_well_production, get_engine
        b = bc_well_production.c
        with get_engine().connect() as conn:
            rows = conn.execute(select(b.wa_num, b.uwi).distinct()).all()
        for wa, uwi in rows:
            if wa and uwi:
                found.setdefault(map_data.map_id("BC", wa), []).append(str(uwi))
        d["asset_uwis"] = {k: sorted(set(v)) for k, v in found.items()}
    return d["asset_uwis"]


def _plain_text(value):
    """Letters and digits only, upper case: "100/01-01-001-15W4/00" and "100010100115W400" read the same."""
    return "".join(ch for ch in str(value or "").upper() if ch.isalnum())


def _matching_uwi(uwis, q):
    """The first of a well's UWIs that holds the search text (letters and digits only), or None."""
    text = _plain_text(q)
    if not text or not uwis:
        return None
    return next((u for u in uwis if text in _plain_text(u)), None)


def _owned(frame, codes):
    """The rows the company group holds (None = every operator's); rows with no operator code are nobody's."""
    keep = np.array(frame["operator"].notna().values, dtype=bool)
    if codes is not None:
        keep &= frame["operator"].isin(list(codes)).values
    return frame[keep]


def _hay(frame):
    """Each row's searchable text (licence, id, location, name, UWIs) as letters and digits, built with the frame."""
    hay = frame["licence"].map(_plain_text) + " " + frame["id"].map(_plain_text)
    if "location" in frame:  # wells and facilities: their location and name (Alberta facilities have no location in
        # the map's data, but their names usually carry it: "Niton 08-23-055-11w5 Oswb")
        hay = hay + " " + frame["location"].map(_plain_text) + " " + frame["name"].map(_plain_text)
    if "uwis" in frame:
        hay = hay + " " + frame["uwis"].map(lambda found: " ".join(_plain_text(u) for u in found))
    return hay.values


def _search(frame, q):
    """Rows whose licence, id, location or UWI holds the text, compared on letters and digits only (so
    "01-01-001-15W4", "100/01-01-001-15W4/00" and "100010100115W400" all find the same well), or whose licence digits
    hold the text's digits (so "523679" finds "0523679")."""
    text = _plain_text(q)
    if not text:
        return frame
    hit = frame["hay"].str.contains(text, regex=False)
    digits = _digits(text)
    if digits and digits == text:
        hit |= frame["licence"].astype(str).map(_digits).str.contains(digits.lstrip("0") or "0", regex=False)
    return frame[hit.values]


def _values(series):
    values = sorted({str(v) for v in series.dropna() if str(v).strip()})
    return values[:OPTION_MAX]


def _filtered(frame, kind, chosen):
    """The rows the kind's filters keep, and each filter's values given the filters before it (cascade)."""
    options = {}
    for name in FILTERS[kind]:
        column = FILTER_COLUMN.get(name, name)
        values = _values(frame[column])
        if values:
            options[name] = values
        picked = chosen.get(name)
        if picked:
            frame = frame[frame[column].astype(str).values == str(picked)]
    return frame, options


def _rate(frame, rate):
    bounds = map_data._rate_range(rate)
    if bounds is None:
        return frame
    lo, hi = bounds
    values = frame["boe_day"].astype(float).values
    keep = ~np.isnan(values)
    if lo is not None:
        keep &= values >= lo
    if hi is not None:
        keep &= values < hi
    return frame[keep]


def _cell(value):
    """A cell for JSON: missing → None, numpy numbers → Python numbers."""
    if value is None:
        return None
    if isinstance(value, float) and np.isnan(value):
        return None
    if isinstance(value, np.generic):
        value = value.item()
        if isinstance(value, float) and np.isnan(value):
            return None
    return value


def assets(codes, kind, q=None, province=None, field=None, formation=None, rate=None, files=None, ftype=None,
           status=None, substance=None, sort=None, desc=None, page=0, size=PAGE, file_counts=None):
    """One page of the operator's assets of `kind` (wells / facilities / pipelines) held by `codes` (None = every
    operator's). `files` = "with" / "without" (by `file_counts`, {(asset kind, id): n}); `rate` = "lo-hi" avg boe/d
    (wells). {kind, counts, total, page, pages, size, rows, options}."""
    if kind not in KINDS:
        raise ValueError(f"no assets of kind {kind!r}")
    d = map_data._data()
    file_counts = file_counts or {}
    counts = {k: int(len(_owned(d[k][[COLUMNS[k]["operator"]]].rename(columns={COLUMNS[k]["operator"]: "operator"}),
                                codes)))
              for k in KINDS}
    frame = _search(_owned(_frame(d, kind), codes), q)
    chosen = {"province": province, "field": field, "formation": formation, "type": ftype, "status": status,
              "substance": substance}
    frame, options = _filtered(frame, kind, chosen)
    if kind == "wells":
        frame = _rate(frame, rate)
    asset_kind = ASSET_KIND[kind]
    frame = frame.assign(files=[file_counts.get((asset_kind, str(i)), 0) for i in frame["id"]])
    if files == "with":
        frame = frame[frame["files"].values > 0]
    elif files == "without":
        frame = frame[frame["files"].values == 0]
    key = sort or SORTS[kind]
    if key not in frame.columns:
        raise ValueError(f"can't sort by {key!r}")
    if desc is None:
        desc = key in DESCENDING_FIRST
    column = frame[key]
    if column.dtype == object:
        column = column.astype(str).str.lower().where(frame[key].notna())
    order = column.sort_values(ascending=not desc, na_position="last", kind="stable").index
    frame = frame.loc[order]
    total = len(frame)
    pages = max(1, -(-total // size))
    page = min(max(int(page), 0), pages - 1)
    chunk = frame.iloc[page * size:(page + 1) * size]
    rows = []
    for record in chunk.to_dict("records"):
        row = {k: _cell(v) for k, v in record.items() if k != "hay"}
        row["kind"] = asset_kind
        row["id"] = str(row["id"])
        matched = _matching_uwi(row.get("uwis"), q)
        if matched:  # a search that hit one of the well's UWIs shows that one
            row["uwi"] = matched
        rows.append(row)
    return {"kind": kind, "counts": counts, "total": total, "page": page, "pages": pages, "size": size, "rows": rows,
            "options": options}


def empty(kind):
    """What an operator with no assets in Atlas sees."""
    return {"kind": kind, "counts": {k: 0 for k in KINDS}, "total": 0, "page": 0, "pages": 1, "size": PAGE, "rows": [],
            "options": {}}


def warm():
    """Build every kind's frame now (the server's start-up warm-up), so the first Assets page doesn't wait."""
    d = map_data._data()
    for kind in KINDS:
        _frame(d, kind)
