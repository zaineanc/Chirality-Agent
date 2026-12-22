import pandas as pd
from sqlalchemy import select
from ..step4_summaries import operator_summary as S  # its get_engine, as every export uses (tests patch it there)
from ...db import (well_infrastructure, well_locations, well_production, incidents, inactive_wells, bc_dormant_wells,
                   aer_frac_disclosures, bcer_frac_disclosures, bc_frac_stages, bc_well_metrics, bc_casings,
                   frac_chemicals, volume_store)
from ...db import tables_well_detail as T
from ...db.tables_well_detail import BC_FILED
from . import completions as C

# The Exports page's Linked group (added 2026-12-09, docs/superpowers/specs/2026-12-09-linked-completions-dataset-
# design.md): every public fact Atlas holds about a completed well, joinable on one key, province + licence (AB: the AER
# licence, 7 digits; BC: the WA number, 5 digits). Nothing is inferred: rows as stored, joined only where the key is
# the same (an incident joins by its well licence; a BC incident, which has none, is not matched by distance). The team
# does its own analysis. Read-only, from the stored tables.

WIDTH = {"AB": 7, "SK": 7, "BC": 5}
FIRST_WORKOVER_YEAR = "2000"  # a BC well whose only record is an older workover stays out (pre-2000 vertical wells)


def licence_key(values, province):
    """Licences in one written form: all-digit ones without leading zeros padded to the province's width ("123" and
    "0000123" match); others (AB's "X0000095") as filed, trimmed."""
    s = values.astype("string").str.strip()
    digits = s.str.fullmatch(r"\d+").fillna(False)
    padded = s.str.lstrip("0").str.zfill(WIDTH[province])
    return s.where(~digits, padded)


def _bc_licences(conn, table, column="wa_num", where=None):
    q = select(table.c[column])
    if where is not None:
        q = q.where(where)
    rows = pd.read_sql(q, conn)
    return pd.DataFrame({"province": "BC", "licence": licence_key(rows[column], "BC")})


def hub(conn):
    """(province, licence) of every well with a completion record: an AER or BCER frac disclosure, a BC frac stage or
    treatment, a BC completion / workover event since 2000."""
    d = aer_frac_disclosures.c
    ab = pd.read_sql(select(d.licence_number), conn)
    parts = [pd.DataFrame({"province": "AB", "licence": licence_key(ab.licence_number, "AB")}),
             _bc_licences(conn, bcer_frac_disclosures),
             _bc_licences(conn, bc_frac_stages),
             _bc_licences(conn, T.bc_frac_treatments),
             _bc_licences(conn, T.bc_completion_events,
                          where=T.bc_completion_events.c.compltn_date >= FIRST_WORKOVER_YEAR)]
    wells = pd.concat(parts, ignore_index=True).dropna().drop_duplicates()
    return wells.sort_values(["province", "licence"]).reset_index(drop=True)


def _keyed(df, column, province_column=None, province=None):
    """`df` with province and licence (from `column`) first."""
    df = df.copy()
    if province_column:
        df["province"] = df[province_column]
    else:
        df["province"] = province
    filed = df[column].copy()  # read before "licence" is written: the column may itself be "licence"
    keys = pd.Series([None] * len(df), index=df.index, dtype="object")
    for p in df.province.dropna().unique():
        rows = df.province == p
        keys[rows] = licence_key(filed[rows], p).astype(object)
    df["licence"] = keys
    first = ["province", "licence"]
    return df[first + [c for c in df.columns if c not in first]]


def _in_hub(df, wells):
    return df.merge(wells, on=["province", "licence"], how="inner")


def _counts(df, name):
    """Rows per (province, licence) as a column `rows_<name>`."""
    if df.empty:
        return pd.DataFrame(columns=["province", "licence", f"rows_{name}"])
    return df.groupby(["province", "licence"]).size().rename(f"rows_{name}").reset_index()


def _well_facts(conn, wells):
    """Each hub well's name, location, today's licensee and status (the licence's latest status among its events)."""
    w = well_infrastructure.c
    infra = pd.read_sql(select(w.province, w.licence_number, w.licensee_ba, w.field_name, w.pool_name, w.status_fluid,
                               w.status_mode, w.status_type, w.status_date, w.spud_date, w.drill_direction), conn)
    infra = _keyed(infra[infra.province.isin(["AB", "BC"])], "licence_number", "province")
    infra = infra.sort_values("status_date", na_position="first").drop_duplicates(["province", "licence"], keep="last")
    infra = infra.drop(columns=["licence_number"]).rename(columns={"licensee_ba": "ba_code"})
    loc = well_locations.c
    places = pd.read_sql(select(loc.province, loc.licence_number, loc.well_name, loc.surface_location, loc.latitude,
                                loc.longitude), conn)
    places = _keyed(places[places.province.isin(["AB", "BC"])], "licence_number", "province").drop(
        columns=["licence_number"]).drop_duplicates(["province", "licence"])
    m = bc_well_metrics.c
    bc = pd.read_sql(select(m.wa_num, m.horizontal, m.rig_release_date, m.td_m, m.reach_m, m.target_formation,
                            m.frac_stages, m.treated_m, m.first_prod_month), conn)
    bc = _keyed(bc, "wa_num", province="BC").drop(columns=["wa_num"])
    facts = wells.merge(places, on=["province", "licence"], how="left")
    facts = facts.merge(infra, on=["province", "licence"], how="left")
    facts = facts.merge(bc, on=["province", "licence"], how="left")
    keys = C._keys(conn)
    facts["operator_id"] = facts.ba_code.map(keys.operator_id).astype("Int64")
    facts["group_id"] = facts.ba_code.map(keys.group_id).astype("Int64")
    facts["operator_name"] = facts.ba_code.map(keys.operator_name)
    facts["group_name"] = facts.ba_code.map(keys.group_name)
    return facts


def _jobs_per_well(conn):
    jobs = C._jobs(conn)
    jobs = _keyed(jobs, "licence", "province")
    by = jobs.groupby(["province", "licence"])
    out = pd.DataFrame({"frac_jobs": by.size(), "first_job": by.job_date.min(), "last_job": by.job_date.max()})
    uwis = jobs.dropna(subset=["uwi"]).groupby(["province", "licence"]).uwi.first()
    out["uwi"] = uwis
    return out.reset_index()


def _production_keys(conn, wells):
    """{well_id: (province, licence)} for the hub wells' production: AB / SK well events through well_infrastructure,
    BC's "WA-event" ids by their WA number."""
    w = well_infrastructure.c
    infra = pd.read_sql(select(w.well_id, w.province, w.licence_number).where(w.province.in_(["AB", "SK"])), conn)
    infra = _in_hub(_keyed(infra, "licence_number", "province"), wells)
    return infra[["well_id", "province", "licence"]]


def _production(conn, wells):
    """Every stored production month of the hub wells, province + licence first."""
    ids = _production_keys(conn, wells)
    parts = []
    ab = volume_store.read(conn, well_production, filters={"well_id": list(ids.well_id)})
    if len(ab):
        parts.append(ab.merge(ids, on=["well_id", "province"], how="inner"))
    bc = volume_store.read(conn, well_production, filters={"province": "BC"})
    if len(bc):
        bc = bc.assign(licence=licence_key(bc.well_id.str.split("-").str[0], "BC"))
        parts.append(_in_hub(bc, wells))
    if not parts:
        return pd.DataFrame(columns=["province", "licence", "well_id", "month"])
    out = pd.concat(parts, ignore_index=True)
    first = ["province", "licence", "well_id", "month"]
    return out[first + [c for c in out.columns if c not in first]].sort_values(first).reset_index(drop=True)


def _incidents(conn, wells):
    i = incidents.c
    rows = pd.read_sql(select(incidents).where(i.licence_type.like("Well%")), conn)
    return _in_hub(_keyed(rows, "licence_number", province="AB"), wells)


def _inactive(conn, wells):
    """AER inactive (Directive 013) and BCER dormant rows for hub wells, each register's columns as stored."""
    ab = pd.read_sql(select(inactive_wells), conn)
    ab = _keyed(ab, "licence_number", province="AB").assign(register="AER inactive (Directive 013)")
    bc = pd.read_sql(select(bc_dormant_wells), conn)
    bc = _keyed(bc, "wa_num", province="BC").assign(register="BCER dormant")
    both = pd.concat([ab, bc], ignore_index=True)
    first = ["province", "licence", "register"]
    return _in_hub(both[first + [c for c in both.columns if c not in first]], wells)


def _filed(conn, name):
    """A stored as-filed BC table with province + licence first."""
    table = getattr(T, name)
    return _keyed(pd.read_sql(select(table), conn), "wa_num", province="BC")


def _water(conn):
    rows = pd.read_sql(select(T.aer_frac_water_sources), conn)
    rows["province"] = "AB"
    rows["licence"] = licence_key(rows["licence"], "AB")
    first = ["province", "licence"]
    return rows[first + [c for c in rows.columns if c not in first]]


def linked_wells():
    """One row per hub well: its facts and how many rows each linked file holds for it."""
    with S.get_engine().connect() as conn:
        wells = hub(conn)
        if wells.empty:
            return None
        facts = _well_facts(conn, wells).merge(_jobs_per_well(conn), on=["province", "licence"], how="left")
        chem = pd.read_sql(select(frac_chemicals.c.province, frac_chemicals.c.licence), conn)
        counts = [_counts(_keyed(chem, "licence", "province"), "frac_chemicals"),
                  _counts(_water(conn), "aer_frac_water_sources"),
                  _counts(_incidents(conn, wells), "incidents"),
                  _counts(_inactive(conn, wells), "inactive"),
                  _counts(_keyed(pd.read_sql(select(bc_frac_stages.c.wa_num), conn), "wa_num", province="BC"),
                          "bc_frac_stages"),
                  _counts(_keyed(pd.read_sql(select(bc_casings.c.wa_num), conn), "wa_num", province="BC"),
                          "bc_casings")]
        for name in BC_FILED:
            column = getattr(T, name).c.wa_num
            counts.append(_counts(_keyed(pd.read_sql(select(column), conn), "wa_num", province="BC"), name))
        production = _production(conn, wells)
    months = production.drop_duplicates(["province", "licence", "month"])
    counts.append(_counts(months, "production_months"))
    for c in counts:
        facts = facts.merge(c, on=["province", "licence"], how="left")
    for column in [c for c in facts.columns if c.startswith("rows_")] + ["frac_jobs"]:
        facts[column] = facts[column].fillna(0).astype("Int64")
    first = ["province", "licence", "uwi", "well_name", "surface_location", "latitude", "longitude", "ba_code",
             "operator_name", "operator_id", "group_id", "group_name"]
    return facts[first + [c for c in facts.columns if c not in first]]


def linked_well_production():
    with S.get_engine().connect() as conn:
        wells = hub(conn)
        if wells.empty:
            return None
        return _production(conn, wells)


def linked_incidents():
    with S.get_engine().connect() as conn:
        return _incidents(conn, hub(conn))


def linked_inactive():
    with S.get_engine().connect() as conn:
        return _inactive(conn, hub(conn))


def linked_transfers():
    """The Transfers page's wells (stored well_transfers, else worked out) for hub wells."""
    rows = C.well_transfers()
    if rows is None or rows.empty:
        return None
    with S.get_engine().connect() as conn:
        wells = hub(conn)
    rows = rows[rows.province.isin(["AB", "BC"])]
    return _in_hub(_keyed(rows, "licence_number", "province"), wells)


def filed_export(name):
    """The export function for a stored as-filed table (BC tables by WA number, the AER water sources by licence)."""
    def build():
        with S.get_engine().connect() as conn:
            if name == "aer_frac_water_sources":
                return _water(conn)
            return _filed(conn, name)
    return build
