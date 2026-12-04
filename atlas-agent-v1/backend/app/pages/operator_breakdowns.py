"""The Operators page's production splits (Summary and Areas): one target's facility volumes by area, by facility (its
largest assets, each with its asset type and linked wells), by asset type and by location (township and range), per
month and province, in one read of the facility volumes."""
import calendar

import pandas as pd
from sqlalchemy import func, select

from ...db import volume_facilities, well_infrastructure
from ...pipeline.step5_monthly import monthly as M
from ...pipeline.step5_monthly.monthly import asset_class

KINDS = ("area", "facility", "asset_type", "location")


def _compact(table, kind):
    """{areas: names (sorted), rows: [month, province, name index, boe in the month, facilities]}: boe/day x its days."""
    names, rows = [], []
    if len(table):
        names = sorted(table[kind].unique())
        index = {a: i for i, a in enumerate(names)}
        days = [calendar.monthrange(int(m[:4]), int(m[5:7]))[1] for m in table.month]
        rows = [[m, p, index[a], round(float(b) * d, 1), int(f)]
                for m, p, a, b, d, f in zip(table.month, table.province, table[kind], table.boe_per_day, days,
                                            table.facilities)]
    return {"areas": names, "rows": rows}


def _facility_facts(names):
    """(asset type, linked wells) for each facility label: the type of its subtype; the wells linked to it in
    well_infrastructure (Alberta and Saskatchewan; None when none are, e.g. BC's facilities)."""
    d, w = volume_facilities.c, well_infrastructure.c
    with M.get_engine().connect() as conn:
        details = pd.read_sql(select(d.facility_id, d.facility_name, d.subtype_desc), conn)
        wells = pd.read_sql(select(w.linked_facility_id, func.count().label("n"))
                            .where(w.linked_facility_id.isnot(None)).group_by(w.linked_facility_id), conn)
    labels = M._facility_labels(details)
    kinds = {labels[f]: asset_class(sub) for f, sub in zip(details.facility_id, details.subtype_desc)}
    counts = {}
    for facility_id, n in zip(wells.linked_facility_id, wells.n):
        label = labels.get(facility_id, facility_id)
        counts[label] = counts.get(label, 0) + int(n)
    types = [kinds.get(name, "Other") for name in names]
    linked = [counts.get(name) for name in names]
    return types, linked


def breakdowns(chosen):
    """{area, facility, asset_type, location}: each in the compact shape (_compact); facility adds types and wells."""
    tables = M.compute_breakdowns(chosen, kinds=KINDS)
    out = {kind: _compact(table, kind) for kind, table in zip(KINDS, tables)}
    types, wells = _facility_facts(out["facility"]["areas"])
    out["facility"]["types"] = types
    out["facility"]["wells"] = wells
    return out
