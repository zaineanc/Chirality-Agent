import re
from datetime import date
import pandas as pd
from sqlalchemy import select, func
from ...core.provinces import licence_key
from ...db import metadata
from ...db import (well_infrastructure, bc_well_metrics, aer_frac_disclosures, bcer_frac_disclosures, well_production,
                   loads, quality_checks, dead_letters, bc_codes, volume_store)
from ...db import tables_well_detail as T
from ...db import catalog
from .. import update_log
from ..step4_summaries import operator_summary as S  # its get_engine, as every export uses (tests patch it there)
from . import linked as L

# The Exports page's Check group: the Montney playbook's week 1 data check (docs/projects/jip/README.md), for every
# formation and province, with Montney counted on its own. Two files:
# - data_check: one row per dataset (each source an update loads): when it was pulled, the period it covers, rows, the
#   key it joins on, how many wells it reaches (all, Montney), the latest checks' warnings, open dead letters, terms.
# - well_match: one row per well licence in Petrinex / BCER well infrastructure, with what links to it on province +
#   licence (completion record, frac disclosure, production months, BC water analyses); unmatched wells are kept.
# Observed counts only: nothing is filled in. Production is the stored months (since 2022-01).

MONTNEY_FORT = {"5000", "4990", "4995", "4997"}  # BCER formation codes: Montney and its members
READ_CHUNK = 2_000_000

# source: (provinces, join key, the dated table and column, which well_match count it reaches, terms key, known gaps)
DATASETS = {
    "petrinex_reference": ("AB SK", "BA code; facility ID", None, None, "petrinex", ""),
    "petrinex_volumetric": ("AB", "BA code", None, None, "petrinex", "Operator totals; stored since 2022-01"),
    "petrinex_volumetric_sk": ("SK", "BA code", None, None, "petrinex", "Operator totals; stored since 2022-01"),
    "petrinex_business_associates": ("AB SK", "BA code", None, None, "petrinex", ""),
    "petrinex_operator_history": ("AB SK BC", "Facility ID", None, None, "petrinex", ""),
    "petrinex_well_infrastructure": ("AB SK BC", "Licence (BC: WA number); well ID",
                                     ("well_infrastructure", "spud_date"), None, "petrinex",
                                     "Alberta formations from pool names; commingled pools name none"),
    "aer_well_licences": ("AB", "AB licence", ("well_licences", "licence_status_date"), None, "aer", ""),
    "aer_incidents": ("AB", "AB licence (well, pipeline, facility)", ("incidents", "incident_date"), None, "aer", ""),
    "aer_inactive_wells": ("AB", "AB licence", ("inactive_wells", "inactive_date"), None, "aer", ""),
    "aer_spatial": ("AB", "AB licence", None, None, "aer", ""),
    "aer_frac": ("AB", "AB licence", ("aer_frac_disclosures", "start_date"), "frac_disclosures", "aer",
                 "Proppant tonnes as filed"),
    "aer_frac_water": ("AB", "AB licence", ("aer_frac_water_sources", "submission_date_time"), "frac_water_sources",
                       "aer", ""),
    "aer_disposal_wells": ("AB", "UWI; approval", ("ab_disposal_wells", "approval_date"), None, "aer", ""),
    "sk_energy": ("SK", "SK licence", ("sk_incidents", "date"), None, "saskatchewan",
                  "No SK facility list or releases"),
    "bcer": ("BC", "WA number", ("bc_well_metrics", "rig_release_date"), "production_months", "bcer",
             "No spills at wells / facilities or fuel gas"),
    "bcer_registers": ("BC", "WA number; pipeline", None, None, "bcer", ""),
    "bcer_frac": ("BC", "WA number", ("bcer_frac_disclosures", "frac_date"), "frac_disclosures", "bcer",
                  "Proppant tonnes estimated from the share of the fluid"),
    "bcer_well_detail": ("BC", "WA number + event", ("bc_completion_events", "compltn_date"), "completion", "bcer", ""),
    "bc_water_permits": ("BC", "Permit; location", ("bc_water_permits", "start_date"), None, "bcer",
                         "Access Only permits"),
    "ghgrp": ("AB SK BC", "Facility; company name", ("ghgrp_emissions", "year"), None, "ogl_canada",
              "Linked to operators by name"),
    "federal_grants": ("AB SK BC", "Company name", ("federal_grants", "start_date"), None, "ogl_canada",
                       "Linked to operators by name"),
    "ab_land_sales": ("AB", "Parcel", None, None, "ab_land_sales", "Buyers as filed (mostly land brokers)"),
    "sk_land_sales": ("SK", "Parcel", None, None, "saskatchewan", ""),
    "bc_land_sales": ("BC", "Parcel", None, None, "bc_land_sales", ""),
    "ab_rights": ("AB", "Agreement", None, None, "OGL-Alberta", "Holders linked by exact name"),
    "sk_rights": ("SK", "Disposition", None, None, "saskatchewan", "No expiry dates"),
    "bc_rights": ("BC", "Tenure", None, None, "OGL-BC", "Outlines drawn from NTS / DLS units"),
    "nrn_roads": ("AB SK BC", "Location", None, None, "ogl_canada", ""),
    "canvec_hydro": ("AB SK BC", "Location", None, None, "ogl_canada", "No names"),
}
MONTHS = r"\d{4}-\d{2}"


def _terms(key):
    from ...core import credits
    if key in credits.SOURCES:
        entry = credits.SOURCES[key]
        return f"{entry['name']}: {entry['terms']}"
    return f"{key}: open licence"


def _bc_formation_names(conn):
    return dict(conn.execute(select(bc_codes.c.code, bc_codes.c.description).where(bc_codes.c.table_id == "FORT")).all())


def _counts(keys, name):
    """Rows per (province, licence) as a column `name`."""
    if keys.empty:
        return pd.DataFrame(columns=["province", "licence", name])
    return keys.groupby(["province", "licence"]).size().rename(name).reset_index()


def _production(conn, wells):
    """First and last stored month and months stored per (province, licence), read a chunk at a time."""
    ids = wells[["well_id_all", "province", "licence"]].explode("well_id_all").rename(columns={"well_id_all": "well_id"})
    by_id = ids[ids.province != "BC"].set_index("well_id")
    parts = []
    for chunk in volume_store.read(conn, well_production, ["well_id", "month", "province"], chunksize=READ_CHUNK):
        bc = chunk.province == "BC"
        keyed = pd.DataFrame({"province": chunk.province, "month": chunk.month,
                              "licence": chunk.well_id.map(by_id.licence)})
        keyed.loc[bc, "licence"] = licence_key(chunk.well_id[bc].str.split("-").str[0], "BC")
        parts.append(keyed.dropna(subset=["licence"]).drop_duplicates())
    if not parts:
        return pd.DataFrame(columns=["province", "licence", "first_month", "last_month", "production_months"])
    months = pd.concat(parts, ignore_index=True).drop_duplicates()
    by = months.groupby(["province", "licence"]).month
    return pd.DataFrame({"first_month": by.min(), "last_month": by.max(), "production_months": by.size()}).reset_index()


def _wells(conn):
    """One row per (province, licence) in well infrastructure: the licence as filed, its well IDs, formation, Montney."""
    from ...app.pages.map_data import _formation_label, fort_name  # read-only helpers; imported here to keep gold light
    w = well_infrastructure.c
    events = pd.read_sql(select(w.well_id, w.province, w.licence_number, w.pool_name).order_by(w.well_id), conn)
    events = events.dropna(subset=["licence_number"])
    events = L._keyed(events, "licence_number", "province")
    by = events.groupby(["province", "licence"], sort=True)
    wells = pd.DataFrame({"licence_as_filed": by.licence_number.first(), "well_id": by.well_id.first(),
                          "well_ids": by.well_id.nunique(), "well_id_all": by.well_id.agg(list),
                          "pool_name": by.pool_name.last()}).reset_index()
    m = bc_well_metrics.c
    bc = L._keyed(pd.read_sql(select(m.wa_num, m.target_formation), conn), "wa_num", province="BC")
    wells = wells.merge(bc[["province", "licence", "target_formation"]], on=["province", "licence"], how="left")
    fort = _bc_formation_names(conn)
    formation = []
    montney = []
    for province, pool, code in zip(wells.province, wells.pool_name, wells.target_formation):
        if province == "BC":
            if isinstance(code, str):
                formation.append(fort_name(fort, code))
            else:
                formation.append(None)
            montney.append(code in MONTNEY_FORT)
        else:
            formation.append(_formation_label(pool))
            montney.append(isinstance(pool, str) and "MONTNEY" in pool.upper())
    wells["formation"] = formation
    wells["montney"] = montney
    return wells


def _links(conn, wells):
    """`wells` with what links to each on province + licence."""
    ab_frac = pd.read_sql(select(aer_frac_disclosures.c.licence_number), conn)
    ab_frac = L._keyed(ab_frac, "licence_number", province="AB")
    bc_frac = L._keyed(pd.read_sql(select(bcer_frac_disclosures.c.wa_num), conn), "wa_num", province="BC")
    water = L._keyed(pd.read_sql(select(T.bc_water_analyses.c.wa_num), conn), "wa_num", province="BC")
    sources = L._water(conn)
    counts = [_counts(pd.concat([ab_frac, bc_frac]), "frac_disclosures"),
              _counts(sources, "frac_water_sources"),
              _counts(water, "water_analyses")]
    out = wells
    for c in counts:
        out = out.merge(c, on=["province", "licence"], how="left")
    for name in ("frac_disclosures", "frac_water_sources", "water_analyses"):
        out[name] = out[name].fillna(0).astype(int)
    completed = L.hub(conn).assign(completion=True)
    out = out.merge(completed, on=["province", "licence"], how="left")
    out["completion"] = out.completion.fillna(False).astype(bool)
    out = out.merge(_production(conn, wells), on=["province", "licence"], how="left")
    out["production_months"] = out.production_months.fillna(0).astype(int)
    return out


def well_match():
    """One row per well licence with what links to it; every well kept (None: no wells stored)."""
    with S.get_engine().connect() as conn:
        wells = _wells(conn)
        if wells.empty:
            return None
        out = _links(conn, wells)
    columns = ["province", "licence", "licence_as_filed", "well_id", "well_ids", "formation", "montney", "completion",
               "frac_disclosures", "frac_water_sources", "production_months", "first_month", "last_month",
               "water_analyses"]
    return out[columns].sort_values(["province", "licence"]).reset_index(drop=True)


def _dates(conn, dated, today):
    """(first, last, odd) of a table's date column: first and last as text, odd = rows dated before 1900 or after
    `today`; (None, None, None) when the dataset has no date column."""
    if dated is None:
        return None, None, None
    table_name, column_name = dated
    column = metadata.tables[table_name].c[column_name]
    first, last = conn.execute(select(func.min(column), func.max(column))).one()
    if first is None:
        return None, None, 0
    if isinstance(first, int):  # a year
        odd = conn.execute(select(func.count()).where((column < 1900) | (column > int(today[:4])))).scalar()
    else:
        odd = conn.execute(select(func.count()).where((column < "1900") | (column > today))).scalar()
    return str(first)[:10], str(last)[:10], int(odd)


def _tables_of(source):
    """The catalog's tables dated by a source (menu 9's list)."""
    return [name for name, (_, sources, _) in catalog.TABLES.items() if source in sources]


def _loads(conn):
    rows = pd.read_sql(select(loads.c.source, loads.c.unit, loads.c.rows, loads.c.loaded_at), conn)
    return {source: part for source, part in rows.groupby("source")}


def _checks(conn):
    """{source: "warn: name; fail: name"} from each source's latest run of checks."""
    q = quality_checks.c
    rows = pd.read_sql(select(q.source, q.run_at, q.check_name, q.status), conn)
    out = {}
    for source, part in rows.groupby("source"):
        latest = part[(part.run_at == part.run_at.max()) & (part.status != "pass")]
        out[source] = "; ".join(f"{s}: {n}" for s, n in zip(latest.status, latest.check_name))
    return out


def _open_letters(conn):
    """{source: dead-letter rows} for the pipeline's letters no reviewer has decided."""
    d = dead_letters.c
    rows = conn.execute(select(d.origin_key, func.sum(d.occurrences)).where(d.origin == "pipeline")
                        .group_by(d.origin_key)).all()
    return {key: int(n) for key, n in rows}


def _share(part, flag):
    """(wells reached, % of the wells, % of the Montney wells); Nones when there are no wells."""
    if part.empty:
        return None, None, None
    reached = part[flag] > 0
    montney = part[part.montney]
    montney_pct = None
    if len(montney):
        montney_pct = round(100 * float((montney[flag] > 0).mean()), 1)
    return int(reached.sum()), round(100 * float(reached.mean()), 1), montney_pct


def data_check():
    """One row per dataset an update loads, in the update's order."""
    with S.get_engine().connect() as conn:
        loaded = _loads(conn)
        checks = _checks(conn)
        letters = _open_letters(conn)
        wells = _links(conn, _wells(conn))
        rows = []
        today = date.today().isoformat()
        for key, title, _ in update_log.SOURCES:
            provinces, join, dated, flag, terms, known = DATASETS[key]
            part = loaded.get(key, pd.DataFrame(columns=["unit", "rows", "loaded_at"]))
            first, last, odd = _dates(conn, dated, today)
            months = sorted(u for u in part.unit if re.fullmatch(MONTHS, u))
            if months:
                first, last = months[0], months[-1]
            pulled = None
            if len(part):
                pulled = part.loaded_at.max()
            reached, pct, montney_pct = None, None, None
            if flag:
                in_scope = wells[wells.province.isin(provinces.split())]
                if flag == "completion":
                    in_scope = in_scope.assign(completion=in_scope.completion.astype(int))
                reached, pct, montney_pct = _share(in_scope, flag)
            rows.append({"source": key, "dataset": title, "provinces": provinces,
                         "tables": ", ".join(_tables_of(key)), "pulled": pulled, "first_date": first,
                         "last_date": last, "odd_dates": odd, "rows": int(part.rows.sum()), "join_key": join,
                         "wells_matched": reached, "wells_matched_pct": pct, "montney_wells_matched_pct": montney_pct,
                         "checks": checks.get(key, ""), "open_dead_letters": letters.get(key, 0),
                         "known_problems": known, "licence": _terms(terms)})
    out = pd.DataFrame(rows)
    out["wells_matched"] = out.wells_matched.astype("Int64")
    out["odd_dates"] = out.odd_dates.astype("Int64")
    return out


DOCS = {
    "source": "Atlas's key for the dataset", "dataset": "Dataset", "provinces": "Provinces it covers",
    "tables": "Atlas tables it fills", "pulled": "When it was last stored", "first_date": "Earliest date it holds",
    "last_date": "Latest date it holds",
    "odd_dates": "Rows dated before 1900 or after today (as filed)", "rows": "Rows stored at its last load", "join_key": "What it joins on",
    "wells_matched": "Wells it reaches on province + licence (of its provinces' wells)",
    "wells_matched_pct": "% of its provinces' wells it reaches",
    "montney_wells_matched_pct": "% of its provinces' Montney wells it reaches",
    "checks": "The latest load's warnings and failures", "open_dead_letters": "Rows dropped or blanked, kept for review",
    "known_problems": "Known gaps", "licence": "Publisher and terms",
    "licence_as_filed": "The licence as the well list files it (BC: WA number)",
    "well_id": "First Petrinex well ID (UWI form) of the licence", "well_ids": "Well IDs (events) on the licence",
    "formation": "Formation (AB: from the pool name; BC: frac stages' formation; SK: blank)",
    "montney": "Montney well (AB pool name; BC formation codes 5000, 4990, 4995, 4997)",
    "completion": "Has a completion record (frac disclosure, BC frac stage / treatment, BC event since 2000)",
    "frac_disclosures": "Frac disclosures filed", "frac_water_sources": "AER frac water source rows",
    "production_months": "Production months stored (since 2022-01)", "first_month": "First stored production month",
    "last_month": "Last stored production month", "water_analyses": "BC water analyses filed",
}
