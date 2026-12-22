"""The Map page's table (Home's bottom panel): its columns, a page of rows, the CSV and the next / previous
item (`step`)."""
import pandas as pd
from .map_data import filtered_rows, json_safe
from .map_selection import selection_masks, check_shapes
from .map_well_facts import bc_casing_programs, bc_facts, casing_columns, casing_list, frac_fluid_totals, well_extra
from . import map_data as M  # get_engine / _data through the module: the tests patch them there


# The map's table (Home's bottom panel): per kind, (field, cached column, CSV header); operator_name is looked up
TABLE_COLUMNS = {
    "wells": [("id", "id", "Map id"), ("label", "label", "Well"), ("name", "well_name", "Name"),
              ("operator", "operator", "Operator code"), ("operator_name", None, "Operator"), ("status", "status", "Status"),
              ("field", "field", "Field"), ("formation", "formation", "Formation"), ("province", "province", "Province"),
              ("boe_day", "boe_day", "Production (average boe/day, last 12 months)"),
              ("boe_12m", "boe_12m", "Production (boe, last 12 months)"), ("licence", "licence_number", "Licence"),
              ("fluid", "fluid", "Fluid"), ("pool", "pool_name", "Pool"), ("spud", "@spud", "Spud date"),
              ("direction", "@direction", "Direction"), ("md", "@td_m", "Measured depth (m, BC)"),
              ("reach", "@reach_m", "Reach, surface to bottom hole (m, BC)"), ("drill_days", "@drill_days", "Drilling days, spud to rig release (BC)"),
              ("drill_rate", "@metres_per_day", "Drill rate (m/day, BC)"), ("stages", "@frac_stages", "Frac stages (BC)"),
              ("treated", "@treated_m", "Treated length (m, BC)"),
              ("prod_casing", "@prod_casing_mm", "Production casing or liner, deepest string (mm, BC)"),
              ("liner", "@liner_mm", "Liner (mm, BC)"),
              ("frac_water", "@frac_water_m3", "Frac water (m3, AER and BCER disclosures)"),
              ("proppant", "@frac_proppant_t", "Proppant (t; BC estimated from mass shares)"), ("inactive", "dormant", "Inactive"),
              ("location", "surface_location", "Surface location"), ("lat", "latitude", "Latitude"),
              ("lon", "longitude", "Longitude")],
    "facilities": [("id", "facility_id", "Facility"), ("name", "facility_name", "Name"), ("type", "facility_type", "Type"),
                   ("operator", "operator_ba", "Operator code"), ("operator_name", None, "Operator"),
                   ("status", "status", "Status"), ("province", "province", "Province"), ("location", "location", "Location"),
                   ("lat", "latitude", "Latitude"), ("lon", "longitude", "Longitude")]}


TABLE_PAGE = 100


def _table_frame(d, kind, rows):
    """The table's columns for those rows of a kind's cache (in that order); "@" columns from well_extra."""
    df = d[kind].iloc[rows]
    names = {c: v[0] for c, v in d["operators"].items()}
    if kind == "wells":
        operator = "operator"
        extra = well_extra(d)
        keys = list(zip(df.province, df.licence_number))
    else:
        operator = "operator_ba"
        extra, keys = {}, []
    looked = {"@spud": [extra.get(k, (None, None))[0] for k in keys],
              "@direction": [extra.get(k, (None, None))[1] for k in keys]}
    if kind == "wells":  # frac water and proppant (AB and BC), then BC's drilling and completion facts ("@<fact>")
        fluids = frac_fluid_totals(d)
        looked["@frac_water_m3"] = [(fluids.get(k) or {}).get("water_m3") for k in keys]
        looked["@frac_proppant_t"] = [(fluids.get(k) or {}).get("proppant_t") for k in keys]
        casings = bc_casing_programs(d)
        columns = [casing_columns(casing_list(casings, p, lic)) for p, lic in keys]
        looked["@prod_casing_mm"] = [c[0] for c in columns]
        looked["@liner_mm"] = [c[1] for c in columns]
        facts = bc_facts(d)
        for name, column, _ in TABLE_COLUMNS[kind]:
            if column and column.startswith("@") and column not in looked:
                fact = column[1:]
                looked[column] = [_fact(facts, p, lic, fact) for p, lic in keys]
    columns = {}
    for name, column, _ in TABLE_COLUMNS[kind]:
        if column is None:  # operator_name: the operator code's name
            columns[name] = df[operator].map(names).values
        elif column in looked:
            columns[name] = looked[column]
        else:
            columns[name] = df[column].values
    return pd.DataFrame(columns)


def _fact(facts, province, licence, fact):
    """One BC well's fact for the table (None elsewhere or without it)."""
    if province != "BC":
        return None
    return (facts.get(licence) or {}).get(fact)


def _table_rows(d, kind, codes, statuses, province, formation, field, rate, top, has, bbox, sort, desc, selection=None,
                facility_statuses=None):
    if kind not in TABLE_COLUMNS:
        raise ValueError(f"no table for {kind!r}")
    if selection is not None:
        check_shapes(selection.get("shapes") or [])
    names = [f for f, _, _ in TABLE_COLUMNS[kind]]
    if sort is not None and sort not in names:
        raise ValueError(f"can't sort by {sort!r}")
    rows_w, rows_f = filtered_rows(d, codes, statuses, [kind], province, formation, field, rate, top, has, bbox, facility_statuses)
    if kind == "wells":
        rows = rows_w
    else:
        rows = rows_f
    if selection is not None:  # the points picked and those inside the drawn areas, as a selection counts them
        masks = selection_masks(d, selection.get("wells") or [], selection.get("facilities") or [], selection.get("shapes") or [],
                        codes, statuses, [kind], province, formation, field, rate, top, has, facility_statuses)
        if kind == "wells":
            mask = masks[0]
        else:
            mask = masks[1]
        rows = rows[mask[rows]]
    if sort is None:
        return rows
    key = _table_frame(d, kind, rows)[sort]
    if not pd.api.types.is_numeric_dtype(key):  # text sorts ignoring case; empty text counts as blank (last)
        text = key.astype(str).str.strip()
        key = text.str.lower().where(key.notna() & (text != ""))
    order = key.sort_values(ascending=not desc, na_position="last", kind="stable").index.values
    return rows[order]


def table(kind, page=0, size=TABLE_PAGE, sort=None, desc=False, codes=None, statuses=None, province=None, formation=None,
          field=None, rate=None, top=None, has=None, bbox=None, selection=None, facility_statuses=None):
    """One page of the map's table: the wells or facilities (`kind`) the filters keep (only a `selection`'s, {wells,
    facilities, shapes}, when given), in the stepper's order or sorted by `sort` (a field; `desc` = largest / Z first,
    blanks last). {kind, total, page, pages, size, fields, rows}."""
    d = M._data()
    rows = _table_rows(d, kind, codes, statuses, province, formation, field, rate, top, has, bbox, sort, desc, selection,
                       facility_statuses)
    pages = max(1, -(-len(rows) // size))
    page = min(max(int(page), 0), pages - 1)
    frame = _table_frame(d, kind, rows[page * size:(page + 1) * size])
    for c in ("lat", "lon"):
        frame[c] = frame[c].astype(float).round(5)
    return json_safe({"kind": kind, "total": int(len(rows)), "page": page, "pages": pages, "size": size,
                   "fields": list(frame.columns), "rows": frame.astype(object).where(frame.notna(), None).values.tolist()})


def table_csv(kind, sort=None, desc=False, codes=None, statuses=None, province=None, formation=None, field=None, rate=None, top=None, has=None, bbox=None,
              selection=None, facility_statuses=None):
    """Every row of the map's table as CSV text (headers in words), in the table's order."""
    d = M._data()
    rows = _table_rows(d, kind, codes, statuses, province, formation, field, rate, top, has, bbox, sort, desc, selection,
                       facility_statuses)
    frame = _table_frame(d, kind, rows)
    frame.columns = [header for _, _, header in TABLE_COLUMNS[kind]]
    return frame.to_csv(index=False)


def step(index=None, codes=None, statuses=None, layers=None, province=None, formation=None, field=None, rate=None, top=None, has=None,
         facility_statuses=None):
    """The points the map's filters keep, one at a time: wells (of `codes`, `statuses`, `province`, `formation`, `field`, placed
    ones) best producers first, then facilities (of `codes`, `province`), each only while its layer is shown (`layers`,
    None = both). `index` wraps both ways (-1 = the last); None = the counts only. {index, total, wells, facilities,
    item: {kind, id, label, name, status, boe_day, lat, lon} or None}."""
    d = M._data()
    wells, facilities = d["wells"], d["facilities"]
    rows_w, rows_f = filtered_rows(d, codes, statuses, layers, province, formation, field, rate, top, has, facility_statuses=facility_statuses)
    total = len(rows_w) + len(rows_f)
    out = {"index": None, "total": total, "wells": len(rows_w), "facilities": len(rows_f), "item": None}
    if index is None or not total:
        return json_safe(out)
    i = index % total
    out["index"] = i
    if i < len(rows_w):
        r = wells.iloc[rows_w[i]]
        out["item"] = {"kind": "well", "id": r.id, "label": r.label, "name": r.well_name, "status": r.status,
                       "boe_day": r.boe_day, "lat": float(r.latitude), "lon": float(r.longitude)}
    else:
        r = facilities.iloc[rows_f[i - len(rows_w)]]
        out["item"] = {"kind": "facility", "id": r.facility_id, "label": r.facility_id, "name": r.facility_name,
                       "status": r.status, "boe_day": None, "lat": float(r.latitude), "lon": float(r.longitude)}
    return json_safe(out)
