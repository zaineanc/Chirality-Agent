import pandas as pd
from sqlalchemy import select
from ...db import frac_chemicals, well_transfers
from ...pipeline.step6_exports.linked import licence_key
from ...pipeline.step6_exports.completions import _jobs, additives
from . import map_data, map_well_facts

# The Operators page's Fracs view: the frac jobs (AER and BCER disclosures) on the wells an operator holds, each tied to
# its well on the map (the map's id and name: a job opens that well), with water, proppant, stages and its additives;
# and the additives it pumped per month (base fluid, proppant and energizer left out). "Holds" = the map's
# licensee today, through the company group's codes, as everywhere else in Atlas. Read-only.

JOB_FIELDS = ["id", "name", "province", "licence", "uwi", "date", "end", "days", "month", "stages", "water_m3",
              "proppant_t", "estimated", "products", "additive_pct", "additive_kg", "biocide_kg", "biocides",
              "held_by"]
PRODUCT_FIELDS = ["month", "province", "purpose", "trade", "supplier", "jobs", "kg"]


def _compact(df, fields):
    """{fields, rows}: one list per row, NaN as null."""
    df = df[fields].astype(object).where(df[fields].notna(), None)
    return {"fields": fields, "rows": df.values.tolist()}


def _held_wells(codes):
    """The map's wells licensed to `codes` today: province, licence, id, well_name (may be missing), label."""
    wells = map_data._data()["wells"]
    held = wells[wells.operator.isin(list(codes))]
    return pd.DataFrame({"province": held.province.values, "licence": held.licence_number.values,
                         "id": held.id.values, "well_name": held.well_name.values, "label": held.label.values})


def _held_by(jobs, conn, codes):
    """Who held each job's well when it was fracked, when that wasn't today's holder: the seller of the well's first
    move (Transfers' wells, stored by the update) after the job's month, else None. Regulators file every job under
    today's licensee, so a move after the job is the only sign that a previous operator did it. Moves between the
    holder's own codes (`codes`, its company group) don't count."""
    t = well_transfers.c
    moves = pd.read_sql(select(t.province, t.licence_number, t.month, t.from_ba, t.from_name), conn)
    moves = moves[~moves.from_ba.isin(list(codes))]
    if moves.empty:
        return pd.Series([None] * len(jobs), index=jobs.index, dtype=object)
    moves["licence"] = None
    for province in moves.province.dropna().unique():
        here = moves.province == province
        moves.loc[here, "licence"] = licence_key(moves.loc[here, "licence_number"], province)
    keys = pd.Series([None] * len(jobs), index=jobs.index, dtype=object)
    for province in jobs.province.dropna().unique():
        here = jobs.province == province
        keys[here] = licence_key(jobs.loc[here, "licence"], province)
    wanted = set(zip(jobs.province, keys))
    moves = moves[[pair in wanted for pair in zip(moves.province, moves.licence)]].sort_values("month")
    by_well = {}
    for province, licence, month, seller in zip(moves.province, moves.licence, moves.month, moves.from_name):
        by_well.setdefault((province, licence), []).append((month, seller))
    held = []
    for province, licence, month in zip(jobs.province, keys, jobs.date.str[:7]):
        name = None
        for moved, seller in by_well.get((province, licence), []):
            if moved > month:
                name = seller
                break
        held.append(name)
    return pd.Series(held, index=jobs.index, dtype=object)


def operator_fracs(codes):
    """{"jobs": {fields, rows}, "products": {fields, rows}} for the wells `codes` hold (JOB_FIELDS, PRODUCT_FIELDS),
    jobs oldest first."""
    wells = _held_wells(codes)
    c = frac_chemicals.c
    with map_data.get_engine().connect() as conn:  # the map's engine (tests patch it there)
        jobs = _jobs(conn).merge(wells, on=["province", "licence"])
        chem = pd.DataFrame()
        if len(jobs):
            chem = pd.read_sql(select(c.province, c.licence, c.job_date, c.purpose, c.trade_name, c.supplier, c.cas,
                                      c.ingredient,
                                      c.pct_fluid, c.mass_kg)
                               .where(c.licence.in_(sorted(set(jobs.licence)))), conn)
    if jobs.empty:
        return {"jobs": _compact(pd.DataFrame(columns=JOB_FIELDS), JOB_FIELDS),
                "products": _compact(pd.DataFrame(columns=PRODUCT_FIELDS), PRODUCT_FIELDS)}
    key = ["province", "licence", "job_date"]
    chem = chem.merge(jobs[key], on=key)  # licences repeat across provinces: keep the held jobs' rows only
    additive = additives(chem)
    biocide = chem[chem.purpose == "Biocide"]
    names = lambda v: "; ".join(sorted(set(v.dropna())))
    per_job = pd.DataFrame({
        "products": chem.groupby(key).trade_name.nunique(),
        "additive_pct": additive.groupby(key).pct_fluid.sum(),
        "additive_kg": additive.groupby(key).mass_kg.sum(min_count=1),
        "biocide_kg": biocide.groupby(key).mass_kg.sum(min_count=1),
        "biocides": biocide.groupby(key).trade_name.agg(names)}).reset_index()
    jobs = jobs.merge(per_job, on=key, how="left").rename(columns={"job_date": "date",
                                                                   "proppant_estimated": "estimated"})
    # a well's name, else its UWI (many Alberta wells have no name on the map), else the map's label
    jobs["name"] = jobs.well_name.fillna(jobs.uwi).fillna(jobs.label)
    jobs["end"] = jobs.end_date.fillna(jobs.date)  # BC files one frac date
    jobs["days"] = [map_well_facts.frac_days(s, e) for s, e in zip(jobs.date, jobs.end)]
    jobs["month"] = jobs.date.str[:7]
    jobs["stages"] = pd.to_numeric(jobs.stages, errors="coerce")
    jobs["additive_pct"] = jobs.additive_pct.round(4)
    jobs[["additive_kg", "biocide_kg"]] = jobs[["additive_kg", "biocide_kg"]].round(1)
    with map_data.get_engine().connect() as conn:
        jobs["held_by"] = _held_by(jobs, conn, codes)
    jobs = jobs.sort_values(["date", "province", "licence"])

    # products (the additives: base fluid, proppant and energizer left out, as in the additives figures): a product's
    # ingredients summed per job, then per month, province, purpose, product and supplier
    pumped = additive.assign(trade_name=lambda f: f.trade_name.fillna("(not named)"),
                                                    supplier=lambda f: f.supplier.fillna(""))
    one = pumped.groupby(key + ["purpose", "trade_name", "supplier"]).mass_kg.sum(min_count=1).reset_index()
    one["month"] = one.job_date.str[:7]
    by = one.groupby(["month", "province", "purpose", "trade_name", "supplier"])
    products = pd.DataFrame({"jobs": by.size(), "kg": by.mass_kg.sum(min_count=1).round(1)}).reset_index()
    products = products.rename(columns={"trade_name": "trade"}).sort_values(["month", "purpose", "trade"])
    return {"jobs": _compact(jobs, JOB_FIELDS), "products": _compact(products, PRODUCT_FIELDS)}
