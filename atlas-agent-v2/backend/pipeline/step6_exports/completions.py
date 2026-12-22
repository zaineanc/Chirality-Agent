import pandas as pd
from sqlalchemy import select
from ..step4_summaries import operator_summary as S  # its get_engine, as every export uses (tests patch it there)
from ...db import well_transfers as stored_wells, transfer_pipelines as stored_pipelines
from ...db import (well_infrastructure, aer_frac_disclosures, bcer_frac_disclosures, frac_chemicals,
                   bc_well_metrics, bc_frac_stages, bc_casings, land_sale_parcels, operator_summary)

# The Exports page's completion, land and transfer files (exports.py lists them): frac jobs and their chemicals (AER and
# BCER disclosures), the products each operator pumps, BC's drilling and completion metrics, stages and casings, Crown
# land sales and the wells moved in facility transfers. Read-only, from the stored tables.

NOT_ADDITIVE = {"Carrier", "Proppant", "Energizer"}  # the base fluid, the proppant and an energizing gas
# water and sand are never additives, whatever a row is filed under (BC's "Multiple" system listings carry the system's
# own water and sand): by CAS number or name
BASE_CAS = {"7732-18-5", "14808-60-7"}
BASE_NAME = r"\bwater\b|\bsilica\b|\bsand\b|quartz"


def additives(chem):
    """The rows of `chem` (with purpose, cas, ingredient) that are additive chemicals: not the base fluid, proppant or
    an energizer, and not water or sand."""
    base = chem.cas.isin(BASE_CAS) | chem.ingredient.fillna("").str.contains(BASE_NAME, case=False)
    return chem[~chem.purpose.isin(NOT_ADDITIVE) & ~base]


def _keys(conn):
    """{BA code: operator_id, group_id, operator_name, group_name} from the operator summary."""
    s = operator_summary.c
    keys = pd.read_sql(select(s.ba_code, s.operator_id, s.group_id, s.operator_name, s.group_name), conn)
    return keys.set_index("ba_code")


def _with_operator(df, conn):
    """Today's licensee (well_infrastructure, by province and licence) as ba_code with its operator and group ids."""
    w = well_infrastructure.c
    held = pd.read_sql(select(w.province, w.licence_number, w.licensee_ba), conn).dropna(subset=["licensee_ba"])
    held = held.drop_duplicates(["province", "licence_number"]).rename(
        columns={"licence_number": "licence", "licensee_ba": "ba_code"})
    df = df.merge(held, on=["province", "licence"], how="left")
    keys = _keys(conn)
    df["operator_id"] = df.ba_code.map(keys.operator_id).astype("Int64")
    df["group_id"] = df.ba_code.map(keys.group_id).astype("Int64")
    df["group_name"] = df.ba_code.map(keys.group_name)
    return df


def _days(start, end):
    """Each job's length in days, start and end counted (a missing end: one day)."""
    first = pd.to_datetime(start, errors="coerce")
    last = pd.to_datetime(end, errors="coerce").fillna(first)
    return ((last - first).dt.days + 1).clip(lower=1).astype("Int64")


def _jobs(conn):
    """Both regulators' disclosures as one frame: province, licence, uwi, job_date, end_date, operator_filed, stages,
    water_m3, proppant_t, proppant_estimated."""
    ab = pd.read_sql(select(aer_frac_disclosures), conn).rename(columns={
        "licence_number": "licence", "start_date": "job_date", "licensee": "operator_filed"})
    bc = pd.read_sql(select(bcer_frac_disclosures), conn).rename(columns={
        "wa_num": "licence", "frac_date": "job_date", "operator": "operator_filed"})
    ab = ab.assign(province="AB", proppant_estimated=0)
    bc = bc.assign(province="BC", proppant_estimated=1, end_date=bc.job_date, uwi=None, stages=None)
    columns = ["province", "licence", "uwi", "job_date", "end_date", "operator_filed", "stages", "water_m3",
               "proppant_t",
               "proppant_estimated"]
    return pd.concat([ab[columns], bc[columns]], ignore_index=True)


def frac_jobs():
    """One row per frac job (AB and BC disclosures) with its additives worked out from its chemicals."""
    c = frac_chemicals.c
    with S.get_engine().connect() as conn:
        jobs = _jobs(conn)
        chem = pd.read_sql(select(c.province, c.licence, c.job_date, c.purpose, c.trade_name, c.cas, c.ingredient,
                                  c.pct_fluid,
                                  c.mass_kg), conn)
        if jobs.empty:
            return None
        jobs = _with_operator(jobs, conn)
    key = ["province", "licence", "job_date"]
    additive = additives(chem)
    biocide = chem[chem.purpose == "Biocide"]
    joined = lambda v: "; ".join(sorted(set(v.dropna())))
    per_job = pd.DataFrame({
        "products": chem.groupby(key).trade_name.nunique(),
        "ingredients": chem.groupby(key).size(),
        "trade_secret_ingredients": chem.assign(secret=chem.cas == "Trade secret").groupby(key).secret.sum(),
        "additive_pct": additive.groupby(key).pct_fluid.sum(),
        "additive_kg": additive.groupby(key).mass_kg.sum(min_count=1),
        "biocide_kg": biocide.groupby(key).mass_kg.sum(min_count=1),
        "biocide_products": biocide.groupby(key).trade_name.agg(joined)}).reset_index()
    jobs = jobs.merge(per_job, on=key, how="left")
    stages = pd.to_numeric(jobs.stages, errors="coerce")
    jobs["proppant_per_stage_t"] = (jobs.proppant_t / stages.where(stages > 0)).round(1)
    jobs["days"] = _days(jobs.job_date, jobs.end_date)
    for column in ("stages", "products", "ingredients", "trade_secret_ingredients"):
        jobs[column] = pd.to_numeric(jobs[column], errors="coerce").astype("Int64")
    jobs["additive_pct"] = jobs.additive_pct.round(4)
    jobs[["additive_kg", "biocide_kg"]] = jobs[["additive_kg", "biocide_kg"]].round(1)
    return jobs[["province", "licence", "uwi", "job_date", "end_date", "days", "operator_filed", "ba_code",
                 "operator_id",
                 "group_id", "group_name", "stages", "water_m3", "proppant_t", "proppant_estimated",
                 "proppant_per_stage_t", "products", "ingredients", "trade_secret_ingredients", "additive_pct",
                 "additive_kg", "biocide_kg", "biocide_products"]].sort_values(["job_date", "province", "licence"])


def frac_chemicals_rows():
    """Every ingredient of every frac job, with the job's operator as filed and today's licensee."""
    with S.get_engine().connect() as conn:
        chem = pd.read_sql(select(frac_chemicals), conn)
        if chem.empty:
            return None
        jobs = _jobs(conn)[["province", "licence", "job_date", "end_date", "operator_filed"]].drop_duplicates(
            ["province", "licence", "job_date"])
        chem = _with_operator(chem.merge(jobs, on=["province", "licence", "job_date"], how="left"), conn)
    chem["days"] = _days(chem.job_date, chem.end_date)
    return chem[["province", "licence", "job_date", "end_date", "days", "seq", "operator_filed", "ba_code",
                 "operator_id", "group_id",
                 "purpose", "purpose_filed", "trade_name", "supplier", "ingredient", "cas", "pct_fluid", "pct_additive",
                 "mass_kg"]].sort_values(["job_date", "province", "licence", "seq"])


def frac_products():
    """Operator × year × purpose × product: how many jobs and wells used each additive product (additives()) and its
    estimated mass, total and per job: which biocides, friction reducers... each operator pumps."""
    c = frac_chemicals.c
    with S.get_engine().connect() as conn:
        chem = additives(pd.read_sql(select(c.province, c.licence, c.job_date, c.purpose, c.trade_name, c.supplier,
                                            c.cas, c.ingredient, c.mass_kg), conn))
        if chem.empty:
            return None
        chem = _with_operator(chem, conn)
        names = _keys(conn).operator_name
    chem["year"] = chem.job_date.str[:4]
    chem["trade_name"] = chem.trade_name.fillna("(not named)")
    chem["supplier"] = chem.supplier.fillna("")
    # a product's ingredients make up its mass in a job: summed per job first
    key = ["province", "ba_code", "year", "purpose", "trade_name", "supplier"]
    per_job = chem.groupby(key + ["licence", "job_date"], dropna=False).mass_kg.sum(min_count=1).reset_index()
    by = per_job.groupby(key, dropna=False)
    out = pd.DataFrame({"jobs": by.size(), "wells": by.licence.nunique(), "est_kg": by.mass_kg.sum(min_count=1),
                        "median_kg_per_job": by.mass_kg.median()}).reset_index()
    out["operator_name"] = out.ba_code.map(names)
    out[["est_kg", "median_kg_per_job"]] = out[["est_kg", "median_kg_per_job"]].round(1)
    return out[["year", "province", "ba_code", "operator_name", "purpose", "trade_name", "supplier", "jobs", "wells",
                "est_kg", "median_kg_per_job"]].sort_values(["year", "ba_code", "purpose", "jobs"],
                                                            ascending=[True, True, True, False])


def bc_wells():
    """BC's drilling and completion metrics per well, with the Benchmarks page's derived ones (the same function)."""
    from ...app.pages.bc_benchmark import derive  # read-only helper; imported here so gold doesn't load the app
    with S.get_engine().connect() as conn:
        m = pd.read_sql(select(bc_well_metrics), conn)
        names = _keys(conn).operator_name
    if m.empty:
        return None
    m = derive(m)
    m["operator_name"] = m.operator_ba.map(names)
    derived = ["days_per_well", "metres_per_day", "days_per_1000m", "stage_spacing", "frac_days", "stages_per_day",
               "rr_to_frac", "boe_12", "boe_12_per_100m", "water_per_boe_12"]
    m[derived] = m[derived].astype(float).round(2)
    first = ["wa_num", "operator_ba", "operator_name"]
    m = m[first + [c for c in bc_well_metrics.c.keys() if c not in first] + derived].sort_values("wa_num")
    return _bc_key(m)


def _bc_key(df):
    """A BC export with province and licence (the WA number) first, so it joins the Linked files the same way."""
    df = df.copy()
    df.insert(0, "licence", df.wa_num)
    df.insert(0, "province", "BC")
    return df


def _table(table, order):
    def build():
        with S.get_engine().connect() as conn:
            df = pd.read_sql(select(table), conn)
        if df.empty:
            return None
        return _bc_key(df.sort_values(order))
    return build


bc_frac_stage_rows = _table(bc_frac_stages, ["wa_num", "event", "top_m"])
bc_casing_rows = _table(bc_casings, ["wa_num", "event", "seq"])


def land_sales():
    """Every Crown land sale parcel (AB, SK, BC) without its outline (lat / lon = its centre)."""
    columns = [c for c in land_sale_parcels.c if c.name != "geometry"]
    with S.get_engine().connect() as conn:
        df = pd.read_sql(select(*columns), conn)
    if df.empty:
        return None
    return df.sort_values(["sale_date", "province", "parcel_id"], ascending=[False, True, True])


def _stored(table, fields):
    """A table step 4 stored for the Transfers page, in the page's column order (None when it is empty)."""
    with S.get_engine().connect() as conn:
        df = pd.read_sql(select(table), conn)
    if df.empty:
        return None
    return df[fields]


def well_transfers():
    """Every well in a facility transfer (the Transfers page's Wells table, every row): the table step 4 stored, else
    (a database not updated since the table was added) the page's own rows, worked out."""
    from ...app.pages import acquisitions as A  # the page's column order and order of rows
    rows = _stored(stored_wells, A.WELL_TRANSFER_FIELDS)
    if rows is None:
        rows, _ = A._well_transfers()
        if rows.empty:
            return None
        return rows[A.WELL_TRANSFER_FIELDS]
    return A._sort_wells(rows)


def transfer_pipelines():
    """Every Alberta pipeline at a transferred well's site, one row per move x site x line (the Transfers page's
    Pipelines table, every row): the table step 4 stored, else the page's own rows. Joins to well_transfers by month,
    from_ba, to_ba and site = surface_location."""
    from ...app.pages import acquisitions as A
    pipes = _stored(stored_pipelines, A.PIPE_TRANSFER_FIELDS)
    if pipes is None:
        pipes = A._asset_tables()["pipelines"]
        if pipes.empty:
            return None
        return pipes[A.PIPE_TRANSFER_FIELDS]
    return A._sort_pipes(pipes)
