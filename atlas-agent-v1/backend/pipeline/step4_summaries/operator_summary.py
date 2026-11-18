import os
import re
from datetime import date, datetime, timedelta
import pandas as pd
from sqlalchemy import select, func, delete, insert, inspect, Integer, Float
from ...core.config import DATA_DIR
from ...core.metrics import (VOLUMES, EMISSIONS, BBL_PER_M3, BOE_PER_10E3M3_GAS, MIN_VOLUME_FOR_CHANGE, WATER_TYPES,  # noqa: F401
                       BC_WATER_TYPES, BC_NOT_BUILT, by_column)
from ...core.provinces import PROVINCES
from ...core.targets import normalize, search_term
from ...db import (get_engine, loads, operator_summary, volumes, petrinex_ba, petrinex_facilities, well_licences,
                 incident_events, inactive_wells, company_links, ghgrp_emissions, ghgrp_sources, federal_grants,
                 companies, company_identifiers, company_summary, operator_numbers, facility_transfers,
                 well_infrastructure, bc_facilities)

# The operator dataset: one row per operator (BA code), with totals from every table in the database.
# The source tables hold many rows per operator at different grains (months, facilities, wells, incidents), so
# they are never joined row to row: that pairs every row with every other row and multiplies the totals.
# Each table is totalled per BA code first, then those one-row-per-operator results are joined on the code.
# Operators = every BA code in the Petrinex volumetric data. Keyed by BA code only: a company that bought
# another is two rows until the `operators` name table (roadmap step 2) links them.
# This module doesn't import backend.documents or pipeline.run_update, which load the embedding model the export
# doesn't need.

SOURCE = "operator_summary"  # this table's key in the `loads` table
EXPORT_DIR = os.path.join(DATA_DIR, "exports")
PERIOD_MONTHS = 12

# The metric definitions and factors shared with the report's evidence (backend/core/metrics.py)
VOLUME_METRICS = by_column(VOLUMES)
EMISSION_METRICS = by_column(EMISSIONS)

ACTIVE_FACILITY_TYPES = {"BT": "active_batteries", "GP": "active_gas_plants", "GS": "active_gathering_systems",
                         "CS": "active_compressor_stations", "IF": "active_injection_disposal",
                         "WS": "active_water_source"}
LICENCE_STATUSES = {"issued": "licences_issued", "amended": "licences_amended", "re-entered": "licences_re_entered",
                    "suspension": "licences_suspension", "abandoned": "licences_abandoned",
                    "reccertified": "licences_rec_certified", "recexempt": "licences_rec_exempt",
                    "cancelled": "licences_cancelled"}

COLUMNS = [c.name for c in operator_summary.columns if c.name != "built_at"]
INTEGER_COLUMNS = [c.name for c in operator_summary.columns if isinstance(c.type, Integer)]
FLOAT_COLUMNS = [c.name for c in operator_summary.columns if isinstance(c.type, Float)]
RATIO_COLUMNS = ["liquids_share", "water_oil_ratio", "oil_change", "gas_change", "flared_vented_share",
                 "ghgrp_co2e_change"]
# Counts that are 0 when a loaded dataset has no rows for the operator (a year is not a count)
ZERO_WHEN_NONE = [c for c in INTEGER_COLUMNS if c not in ("ghgrp_year", "operator_id", "group_id")]
GHGRP_SOURCE_COLUMNS = {"Flaring": "ghgrp_flaring_co2e_t", "Venting": "ghgrp_venting_co2e_t",
                        "Fugitive": "ghgrp_fugitive_co2e_t"}

# BA row: code, name, status, status date, phone... Three statuses are two words.
_ba_status = re.compile(r"^\S+ .*? (CONTINUED OUT/AMALGAMATED|CONTINUED OUT|NON REGISTERED|\S+) (\d{4}-\d{2}-\d{2})\b")


def _count_by(conn, key, *where):
    """{BA code: row count} as a Series, optionally only rows matching `where`."""
    query = select(key, func.count()).group_by(key)
    if where:
        query = query.where(*where)
    return pd.Series(dict(conn.execute(query).all()), dtype="float")


def _volume_columns(conn, today):
    """Name, months reported, totals over the last PERIOD_MONTHS stored months, rates, shares and changes vs. the
    PERIOD_MONTHS before. One row per BA code in the volumetric data; empty if there is none."""
    v = volumes.c
    months = [m for (m,) in conn.execute(select(v.production_month).distinct().order_by(v.production_month))]
    if not months:
        return pd.DataFrame()
    period = months[-PERIOD_MONTHS:]
    prior = months[-2 * PERIOD_MONTHS:-PERIOD_MONTHS]

    names = pd.read_sql(select(v.operator_ba_id.label("ba_code"), v.operator_name, v.production_month).distinct(), conn)
    latest = names.sort_values("production_month").groupby("ba_code").last()
    province = dict(conn.execute(select(v.operator_ba_id, v.province).distinct()).all())
    df = pd.DataFrame({"operator_name": latest["operator_name"],
                       "first_month": names.groupby("ba_code")["production_month"].min(),
                       "last_month": latest["production_month"]})
    df["province"] = df.index.map(province)

    activities = {activity for _, activity, _ in VOLUME_METRICS + EMISSION_METRICS}
    rows = pd.read_sql(select(v.operator_ba_id.label("ba_code"), v.production_month.label("month"),
                              v.activity_id.label("activity"), v.product_id.label("product"),
                              func.sum(v.volume).label("volume"))
                       .where(v.activity_id.in_(activities))
                       .group_by(v.operator_ba_id, v.production_month, v.activity_id, v.product_id), conn)
    produced = rows[(rows["activity"] == "PROD") & rows["product"].isin(["OIL", "GAS", "COND"]) & (rows["volume"] > 0)]
    df["last_production_month"] = produced.groupby("ba_code")["month"].max()
    df["period_start"], df["period_end"] = period[0], period[-1]

    def total(activity, products, in_months):
        chosen = rows[(rows["activity"] == activity) & rows["product"].isin(products) & rows["month"].isin(in_months)]
        return chosen.groupby("ba_code")["volume"].sum().reindex(df.index, fill_value=0.0)

    for column, activity, products in VOLUME_METRICS + EMISSION_METRICS:
        df[column] = total(activity, products, period)

    days = sum(pd.Period(m).days_in_month for m in period)
    liquids = (df["oil_m3"] + df["condensate_m3"]) * BBL_PER_M3
    boe = liquids + df["gas_e3m3"] * BOE_PER_10E3M3_GAS
    df["boe_per_day"] = boe / days
    df["liquids_share"] = (liquids / boe).where(boe > 0)
    df["water_oil_ratio"] = (df["water_produced_m3"] / df["oil_m3"]).where(df["oil_m3"] > 0)
    df["flared_vented_share"] = ((df["flared_e3m3"] + df["vented_e3m3"]) / df["gas_e3m3"]).where(df["gas_e3m3"] > 0)
    for column, current, products, prior_column in (("oil_change", "oil_m3", ["OIL"], "oil_prior_m3"),
                                                    ("gas_change", "gas_e3m3", ["GAS"], "gas_prior_e3m3")):
        if len(prior) == PERIOD_MONTHS:
            before = total("PROD", products, prior)
            df[prior_column] = before
            df[column] = (df[current] / before - 1).where(before >= MIN_VOLUME_FOR_CHANGE)
        else:
            df[column] = df[prior_column] = None  # fewer than two full periods stored
    return df


def _ba_columns(conn, today):
    """Petrinex BA status and its date, from the first BA list row for each code."""
    found = {}
    for code, text in conn.execute(select(petrinex_ba.c.ba_code, petrinex_ba.c.row_text).order_by(petrinex_ba.c.position)):
        match = _ba_status.match(text)
        if match and code not in found:
            found[code] = match.groups()
    return pd.DataFrame.from_dict(found, orient="index", columns=["ba_status", "ba_status_date"])


def _facility_columns(conn, today):
    """Facility counts by the facility list's Operator ID (the report's evidence still matches facilities by name)."""
    f = petrinex_facilities.c
    counts = pd.read_sql(select(f.operator_ba.label("ba_code"), f.facility_type, f.status, func.count().label("n"))
                         .where(f.operator_ba.isnot(None)).group_by(f.operator_ba, f.facility_type, f.status), conn)
    active = counts[counts["status"] == "ACTIVE"]

    def by_code(rows):
        return rows.groupby("ba_code")["n"].sum()

    out = pd.DataFrame({"facilities": by_code(counts), "facilities_active": by_code(active),
                        "water_facilities": by_code(counts[counts["facility_type"].isin(WATER_TYPES)])})
    for facility_type, column in ACTIVE_FACILITY_TYPES.items():
        out[column] = by_code(active[active["facility_type"] == facility_type])
    # BC codes: BCER's facility list (its types are text, not Petrinex's codes, so the by-type columns stay blank)
    b = bc_facilities.c
    bc = pd.read_sql(select(b.operator_ba.label("ba_code"), b.facility_type, b.status, func.count().label("n"))
                     .where(b.operator_ba.isnot(None), b.status != BC_NOT_BUILT)
                     .group_by(b.operator_ba, b.facility_type, b.status), conn)
    if len(bc):
        extra = pd.DataFrame({"facilities": by_code(bc), "facilities_active": by_code(bc[bc["status"] == "Active"]),
                              "water_facilities": by_code(bc[bc["facility_type"].isin(BC_WATER_TYPES)])})
        out = pd.concat([out, extra.loc[extra.index.difference(out.index)]])
    return out


def _licence_columns(conn, today):
    """AER well licences held, by status, and those newly issued in the last 12 months."""
    w = well_licences.c
    counts = pd.read_sql(select(w.ba_code, w.licence_status, func.count().label("n"))
                         .group_by(w.ba_code, w.licence_status), conn)
    counts["column"] = counts["licence_status"].str.lower().map(LICENCE_STATUSES)
    out = (counts.dropna(subset=["column"]).pivot_table(index="ba_code", columns="column", values="n", aggfunc="sum")
           .reindex(columns=list(LICENCE_STATUSES.values())))
    out["well_licences"] = counts.groupby("ba_code")["n"].sum()
    year_ago = (today - timedelta(days=365)).isoformat()
    out["new_licences_12m"] = _count_by(conn, w.ba_code, w.licence_status == "Issued",
                                        w.licence_status_date.between(year_ago, today.isoformat()))
    return out


def _incident_columns(conn, today):
    """AER releases: all, last 5 years, last 12 months, and the most common failure type and cause in 5 years (the
    conformed incident_events' AER rows)."""
    i = incident_events.c
    aer = i.source == "aer"
    five_years, year = (today - timedelta(days=5 * 365)).isoformat(), (today - timedelta(days=365)).isoformat()
    out = pd.DataFrame({"incidents": _count_by(conn, i.operator_ba, aer),
                        "incidents_5y": _count_by(conn, i.operator_ba, aer, i.date >= five_years),
                        "incidents_12m": _count_by(conn, i.operator_ba, aer, i.date >= year)})
    for column, counts in _release_counts(conn, five_years):
        top = counts.sort_values(["n", "value"], ascending=[False, True]).drop_duplicates("ba_code")  # ties: A–Z
        out[column] = top.set_index("ba_code")["value"]
    return out


def _release_counts(conn, since):
    """[(column, releases per BA code × value since `since`)] for the most-common failure type and cause columns."""
    i = incident_events.c
    return [(column, pd.read_sql(select(i.operator_ba.label("ba_code"), field.label("value"), func.count().label("n"))
                                 .where(i.source == "aer", i.date >= since, field.isnot(None), field != "")
                                 .group_by(i.operator_ba, field), conn))
            for column, field in (("top_failure_type_5y", i.failure_type), ("top_cause_type_5y", i.cause))]


def _inactive_columns(conn, today):
    """AER Directive 013 inactive wells, and how many are non-compliant."""
    a = inactive_wells.c
    return pd.DataFrame({"inactive_wells": _count_by(conn, a.ba_code),
                         "inactive_non_compliant": _count_by(conn, a.ba_code, a.compliance_status == "Non Compliant")})


def _linked_names(conn, source):
    """(published name, BA code) pairs a source's names are linked to, one row per name: the exact-rule links, then
    names a person confirmed as aliases in reference/company_review.csv (counted under the company's own code)."""
    links = pd.read_sql(select(company_links.c.published_name, company_links.c.ba_code)
                        .where((company_links.c.source == source) & company_links.c.ba_code.isnot(None)).distinct(), conn)
    aliases = pd.read_sql(select(company_identifiers.c.value.label("published_name"),
                                 companies.c.main_ba_code.label("ba_code"))
                          .join(companies, companies.c.company_id == company_identifiers.c.company_id)
                          .where((company_identifiers.c.source == "review") & (company_identifiers.c.id_type == "name")),
                          conn)
    return pd.concat([links, aliases]).drop_duplicates("published_name")


def _ghgrp_columns(conn, today):
    """ECCC GHGRP, the latest reporting year: facilities, total and methane CO2e, change vs. the year before,
    and flaring, venting and fugitive CO2e. Only facilities over the reporting threshold report."""
    e = ghgrp_emissions.c
    latest = conn.execute(select(func.max(e.year))).scalar()
    names = _linked_names(conn, "ghgrp")
    rows = pd.read_sql(select(e.ghgrp_id, e.year, e.company_legal_name, e.total_co2e_t, e.ch4_co2e_t)
                       .where(e.year >= latest - 1), conn)
    rows = rows.merge(names, left_on="company_legal_name", right_on="published_name")
    now, before = rows[rows.year == latest], rows[rows.year == latest - 1]
    out = pd.DataFrame({"ghgrp_facilities": now.groupby("ba_code").ghgrp_id.nunique(),
                        "ghgrp_co2e_t": now.groupby("ba_code").total_co2e_t.sum(),
                        "ghgrp_ch4_co2e_t": now.groupby("ba_code").ch4_co2e_t.sum()})
    out["ghgrp_year"] = latest
    prior = before.groupby("ba_code").total_co2e_t.sum().reindex(out.index)
    out["ghgrp_prior_co2e_t"] = prior
    out["ghgrp_co2e_change"] = (out.ghgrp_co2e_t / prior - 1).where(prior > 0)
    s = ghgrp_sources.c
    by_source = pd.read_sql(select(s.ghgrp_id, s.source, s.total_co2e_t).where(s.year == latest), conn)
    by_source = by_source.merge(now[["ghgrp_id", "ba_code"]].drop_duplicates(), on="ghgrp_id")
    for source, col in GHGRP_SOURCE_COLUMNS.items():
        out[col] = by_source[by_source.source == source].groupby("ba_code").total_co2e_t.sum()
    return out


def _grant_columns(conn, today):
    """Federal grants and contributions (latest amendment of each agreement; employment programs left out)."""
    g = federal_grants.c
    grants = pd.read_sql(select(g.recipient_legal_name, g.value, g.start_date).where(g.relevant == 1), conn)
    grants = grants.merge(_linked_names(conn, "federal_grants"), left_on="recipient_legal_name", right_on="published_name")
    by = grants.groupby("ba_code")
    return pd.DataFrame({"grants": by.size(), "grants_value": by.value.sum(), "grants_latest_start": by.start_date.max()})


def _company_columns(conn, today):
    """Each BA code's group (top parent, as its BA code) and direct parent (company IDs, confirmed links only)."""
    c = pd.read_sql(select(companies), conn).set_index("company_id")
    rows = c.reset_index().set_index("main_ba_code")
    return pd.DataFrame({"group_ba_code": rows.group_company_id.map(c.main_ba_code),
                         "group_name": rows.group_company_id.map(c.name),
                         "parent_ba_code": rows.parent_company_id.map(c.main_ba_code), "relation": rows.relation})



def _months_back(today, months):
    """The production month `months` before today's, as "YYYY-MM"."""
    index = today.year * 12 + today.month - 1 - months
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def _transfer_columns(conn, today):
    """Facilities that changed operator (gold facility_transfers; moves within a company group left out): acquired
    and divested in 12 months, deals (moves of DEAL_FACILITIES+ facilities) bought and sold in 36 months."""
    from .transfers import DEAL_FACILITIES
    t = pd.read_sql(select(facility_transfers).where(facility_transfers.c.kind != "internal"), conn)
    year, three = _months_back(today, 12), _months_back(today, 36)
    recent, deals = t[t.month >= year], t[(t.month >= three) & (t.facilities >= DEAL_FACILITIES)]
    return pd.DataFrame({
        "facilities_acquired_12m": recent.groupby("to_ba").facilities.sum(),
        "facilities_divested_12m": recent.groupby("from_ba").facilities.sum(),
        "deals_bought_36m": deals.groupby("to_ba").size(),
        "deals_sold_36m": deals.groupby("from_ba").size(),
        "last_deal_month": pd.concat([deals[["to_ba", "month"]].rename(columns={"to_ba": "ba"}),
                                      deals[["from_ba", "month"]].rename(columns={"from_ba": "ba"})]).groupby("ba").month.max(),
    })


# Well statuses (Petrinex Well Infrastructure; same definitions as report/evidence.py)
PRODUCING_MODES = ("FLOW", "PUMP", "GASLFT")
ABANDONED_MODES = ("ABAN", "ABZONE", "ABRENT", "ABDWHP", "ABNZ")
# Active wells with no mode, only a type: thermal (producers and steam injectors, not told apart) and injection
THERMAL_TYPES = ("SAGD", "CYCL")
INJECTION_TYPES = ("INJ", "DISP", "SOURCE", "STOR")
# Saskatchewan has no flowing/pumping modes: an operating well is ACTIVE, with its type (Alberta never uses ACTIVE)
SK_ACTIVE = "ACTIVE"
SK_PRODUCING_TYPES = ("PROD", "PROD/INJ")
# British Columbia: ACT (active) with a type; SUSP and ABAN are as in Alberta, ABNZ = abandoned zone
BC_ACTIVE = "ACT"
BC_PRODUCING_TYPES = ("PROD",)
BC_INJECTION_TYPES = ("INJ",)


def producing_wells(df):
    """Producing well events: Alberta's flowing, pumping and gas-lift modes, or Saskatchewan's and BC's active producers."""
    return (df.status_mode.isin(PRODUCING_MODES) | ((df.status_mode == SK_ACTIVE) & df.status_type.isin(SK_PRODUCING_TYPES))
            | ((df.status_mode == BC_ACTIVE) & df.status_type.isin(BC_PRODUCING_TYPES)))


def injection_wells(df):
    """Active injection, disposal, water source and storage wells: Alberta's have a type and no mode,
    Saskatchewan's are ACTIVE with that type, BC's ACT (type INJ)."""
    return ((df.status_mode.isna() | (df.status_mode == SK_ACTIVE)) & df.status_type.isin(INJECTION_TYPES)
            | ((df.status_mode == BC_ACTIVE) & df.status_type.isin(BC_INJECTION_TYPES)))


def _well_columns(conn, today):
    """Petrinex Well Infrastructure (Alberta and Saskatchewan), by licensee: well events producing (flowing, pumping,
    gas lift; Saskatchewan's active producers), suspended and abandoned; wellbores whose drilling started in the last 12 months, and how many of them are horizontal."""
    w = well_infrastructure.c
    df = pd.read_sql(select(w.well_id, w.licensee_ba, w.status_mode, w.status_type, w.spud_date, w.drill_direction), conn)
    year_ago = (today - timedelta(days=365)).isoformat()
    # one row per wellbore (the well ID without its event sequence, the last character)
    spudded = (df[df.spud_date.fillna("") > year_ago].assign(bore=lambda d: d.well_id.str[:-1])
               .drop_duplicates(["licensee_ba", "bore"]))
    active_typed = df[df.status_mode.isna()]
    return pd.DataFrame({
        "wells_producing": df[producing_wells(df)].groupby("licensee_ba").size(),
        "wells_thermal_active": active_typed[active_typed.status_type.isin(THERMAL_TYPES)].groupby("licensee_ba").size(),
        "wells_injection_active": df[injection_wells(df)].groupby("licensee_ba").size(),
        "wells_suspended": df[df.status_mode == "SUSP"].groupby("licensee_ba").size(),
        "wells_abandoned": df[df.status_mode.isin(ABANDONED_MODES)].groupby("licensee_ba").size(),
        "wells_spudded_12m": spudded.groupby("licensee_ba").size(),
        "wells_horizontal_spudded_12m": spudded[spudded.drill_direction == "HORIZONTAL"].groupby("licensee_ba").size(),
    })


# (the `loads` record the part needs, the function that totals it per BA code)
PARTS = [
    ("companies", _company_columns),
    ("petrinex_reference", _ba_columns),
    ("petrinex_reference", _facility_columns),
    ("aer_well_licences", _licence_columns),
    ("aer_incidents", _incident_columns),
    ("aer_inactive_wells", _inactive_columns),
    ("ghgrp", _ghgrp_columns),              # silver, from the medallion pipeline
    ("federal_grants", _grant_columns),
    ("facility_transfers", _transfer_columns),  # gold, built just before
    ("petrinex_well_infrastructure", _well_columns),
]


def _add_parts(df, conn, today):
    """Each dataset's per-code columns, left-joined onto `df` (indexed by BA code): exactly df's codes, one row each.
    Counts are 0 for a code with no rows in a dataset; a dataset not downloaded yet adds no columns."""
    loaded = {source for (source,) in conn.execute(select(loads.c.source).distinct())}
    for source, part_columns in PARTS:
        if source not in loaded:
            continue
        part = part_columns(conn, today)
        if not part.index.is_unique:
            raise ValueError(f"{part_columns.__name__} returned more than one row for a BA code")
        df = df.join(part)
        counts = [c for c in part.columns if c in ZERO_WHEN_NONE]
        df[counts] = df[counts].fillna(0)
    return df


def compute_summary(today=None):
    """The operator summary as a DataFrame (one row per BA code, columns as in the table), without saving it.
    Counts are 0 for an operator with no rows in a dataset, and empty where the dataset isn't downloaded yet."""
    from ..step3_conformed.conformed import ensure_built
    ensure_built(get_engine())  # the release columns read the conformed incident_events
    today = today or date.today()
    with get_engine().connect() as conn:
        df = _volume_columns(conn, today)
        if df.empty:
            return pd.DataFrame(columns=COLUMNS)
        df = _add_parts(df, conn, today)

    df.index.name = "ba_code"
    df = df.reset_index()
    if "group_ba_code" not in df:  # company tables not built yet: every code is its own group
        df["group_ba_code"] = None
    df["group_ba_code"] = df.group_ba_code.fillna(df.ba_code)  # used for groups and group_id, not stored
    df = _attach_ids(df.reindex(columns=COLUMNS + ["group_ba_code"]))
    volume_columns = [c for c in FLOAT_COLUMNS if c not in RATIO_COLUMNS]
    df[volume_columns] = df[volume_columns].astype(float).round(1)
    df[RATIO_COLUMNS] = df[RATIO_COLUMNS].astype(float).round(4)
    df[INTEGER_COLUMNS] = df[INTEGER_COLUMNS].astype("Int64")
    return df


def _attach_ids(df):
    """operator_id for each row and group_id (its group's top parent's operator_id), from operator_numbers."""
    with get_engine().connect() as conn:
        numbers = dict(conn.execute(select(operator_numbers.c.ba_code, operator_numbers.c.operator_id)).all())
    df["operator_id"] = df.ba_code.map(numbers)
    df["group_id"] = df.group_ba_code.map(numbers)
    return df


def assign_operator_ids(df):
    """Give every operator, and every group's top parent, a number the first time it appears: the next numbers,
    new ones A–Z by name. Existing numbers never change. Returns how many were assigned."""
    now = datetime.now().isoformat(timespec="seconds")
    with get_engine().begin() as conn:
        have = dict(conn.execute(select(operator_numbers.c.ba_code, operator_numbers.c.operator_id)).all())
        company_names = dict(conn.execute(select(companies.c.main_ba_code, companies.c.name)).all())
    names = {**company_names, **dict(zip(df.ba_code, df.operator_name))}
    new = sorted((set(df.ba_code) | set(df.group_ba_code.dropna())) - set(have),
                 key=lambda code: ((names.get(code) or "").upper(), code))
    start = max(have.values(), default=0)
    if new:
        with get_engine().begin() as conn:
            conn.execute(insert(operator_numbers), [{"ba_code": code, "operator_id": start + n, "assigned_at": now}
                                                    for n, code in enumerate(new, start=1)])
    return len(new)


def _plain(value):
    """numpy/pandas values as plain Python values (None for missing), so any database driver accepts them."""
    if pd.isna(value):
        return None
    if hasattr(value, "item"):  # a numpy scalar
        return value.item()
    return value


def _schema_current(engine, table=operator_summary):
    """True if the stored table has exactly the columns defined in backend/db (the database can't add columns to an
    existing table, so a table from before new columns were added needs recreating)."""
    return {c["name"] for c in inspect(engine).get_columns(table.name)} == {c.name for c in table.columns}


# ── Company groups ───────────────────────────────────────────────────────────────────────────────────────────
COMPANY_SOURCE = "company_summary"  # its key in the `loads` table
COMPANY_COLUMNS = [c.name for c in company_summary.columns if c.name != "built_at"]
# Added up across a group's codes: counts, and volumes/emissions/dollars (not shares, ratios or changes)
SUM_COLUMNS = [c for c in COMPANY_COLUMNS if (c in ZERO_WHEN_NONE) or (c in FLOAT_COLUMNS and c not in RATIO_COLUMNS)]


def _group_top_values(conn, codes_to_group, today):
    """The most common failure type and cause in 5 years over every code of each group: {column: {group: value}}."""
    five_years = (today - timedelta(days=5 * 365)).isoformat()
    out = {}
    for column, counts in _release_counts(conn, five_years):
        counts["group"] = counts.ba_code.map(codes_to_group)
        counts = counts.dropna(subset=["group"]).groupby(["group", "value"], as_index=False).n.sum()
        top = counts.sort_values(["n", "value"], ascending=[False, True]).drop_duplicates("group")  # ties: A–Z
        out[column] = dict(zip(top.group, top.value))
    return out


def _member_rows(df, today):
    """Per-code rows for the members of df's groups that report no volumes (e.g. a predecessor that holds AER
    licences and releases, or a subsidiary that reports to GHGRP): the same dataset columns as compute_summary, no
    volumes. The report's evidence covers every code of a group, so the group's totals do too."""
    groups = set(df.group_ba_code.fillna(df.ba_code))
    with get_engine().connect() as conn:
        c = pd.read_sql(select(companies.c.company_id, companies.c.main_ba_code, companies.c.name,
                               companies.c.group_company_id), conn)
        top = c.set_index("company_id").main_ba_code
        c["group_ba_code"] = c.group_company_id.map(top)
        extra = c[c.group_ba_code.isin(groups) & ~c.main_ba_code.isin(set(df.ba_code))]
        if extra.empty:
            return pd.DataFrame(columns=df.columns)
        rows = _add_parts(pd.DataFrame(index=pd.Index(extra.main_ba_code, name="ba_code")), conn, today)
    rows = rows.reset_index()
    rows["operator_name"] = rows.ba_code.map(dict(zip(extra.main_ba_code, extra.name)))
    rows["group_ba_code"] = rows.ba_code.map(dict(zip(extra.main_ba_code, extra.group_ba_code)))
    return rows.reindex(columns=df.columns)


def compute_company_summary(df, today=None):
    """One row per company group from the per-code summary `df` plus the group members that report no volumes
    (`_member_rows`): counts and volumes summed, shares, ratios and changes recalculated from the sums (never
    averaged). A code with no company yet is its own group."""
    today = today or date.today()
    members = _member_rows(df, today)
    if len(members):
        d = pd.concat([df, members], ignore_index=True)
    else:
        d = df.copy()
    d["group"] = d.group_ba_code.fillna(d.ba_code)
    with get_engine().connect() as conn:
        names = dict(conn.execute(select(companies.c.main_ba_code, companies.c.name)).all())
        loaded = {source for (source,) in conn.execute(select(loads.c.source).distinct())}
        tops = {}  # the groups' top incident values need the AER incidents
        if "aer_incidents" in loaded:
            tops = _group_top_values(conn, dict(zip(d.ba_code, d.group)), today)
    by = d.groupby("group")
    out = by[SUM_COLUMNS].sum(min_count=1)  # stays blank where every member is blank (e.g. no GHGRP facility)
    out["members"] = by.size()
    out["member_ba_codes"] = by.ba_code.agg(lambda codes: "; ".join(sorted(codes)))
    # Only provinces the table has a column for (a new province is added to backend/db's company_summary first)
    shown = [p for p in PROVINCES if f"boe_per_day_{p.lower()}" in company_summary.c]
    for province in shown:
        by_province = d[d.province == province].groupby("group").boe_per_day.sum()
        out[f"boe_per_day_{province.lower()}"] = by_province.reindex(out.index).fillna(0.0).round(1)
    # Where the group produced in the period; a code that only handles water doesn't count
    out["provinces"] = ["; ".join(p for p in shown if out.at[g, f"boe_per_day_{p.lower()}"] > 0) for g in out.index]
    out["main_ba_code"] = out.index
    out["group_id"] = by.group_id.first()
    own = d.set_index("ba_code")
    out["group_name"] = [names.get(g) or own.operator_name.get(g) or by.get_group(g).operator_name.iloc[0]
                         for g in out.index]
    out["ba_status"] = out.main_ba_code.map(own.ba_status)
    for column, how in (("first_month", "min"), ("last_month", "max"), ("last_production_month", "max"),
                        ("period_start", "first"), ("period_end", "first"), ("ghgrp_year", "max"),
                        ("grants_latest_start", "max"), ("last_deal_month", "max")):
        out[column] = by[column].agg(how)
    for column in ("top_failure_type_5y", "top_cause_type_5y"):
        out[column] = out.index.map(tops.get(column, {}))

    liquids = (out.oil_m3 + out.condensate_m3) * BBL_PER_M3
    boe = liquids + out.gas_e3m3 * BOE_PER_10E3M3_GAS
    out["liquids_share"] = (liquids / boe).where(boe > 0)
    out["water_oil_ratio"] = (out.water_produced_m3 / out.oil_m3).where(out.oil_m3 > 0)
    out["flared_vented_share"] = ((out.flared_e3m3 + out.vented_e3m3) / out.gas_e3m3).where(out.gas_e3m3 > 0)
    out["oil_change"] = (out.oil_m3 / out.oil_prior_m3 - 1).where(out.oil_prior_m3 >= MIN_VOLUME_FOR_CHANGE)
    out["gas_change"] = (out.gas_e3m3 / out.gas_prior_e3m3 - 1).where(out.gas_prior_e3m3 >= MIN_VOLUME_FOR_CHANGE)
    out["ghgrp_co2e_change"] = (out.ghgrp_co2e_t / out.ghgrp_prior_co2e_t - 1).where(out.ghgrp_prior_co2e_t > 0)

    out = out.reset_index(drop=True).reindex(columns=COMPANY_COLUMNS)
    amounts = [c for c in FLOAT_COLUMNS if c in COMPANY_COLUMNS and c not in RATIO_COLUMNS]
    out[amounts] = out[amounts].astype(float).round(1)
    out[RATIO_COLUMNS] = out[RATIO_COLUMNS].astype(float).round(4)
    ints = [c.name for c in company_summary.columns if isinstance(c.type, Integer)]
    out[ints] = out[ints].astype("Int64")
    return out


def _records(df, built_at):
    return [{k: _plain(v) for k, v in row.items()} for row in df.assign(built_at=built_at).to_dict("records")]


def build_operator_summary(today=None):
    """Rebuild operator_summary (one row per BA code) and company_summary (one row per company group), with their
    `loads` records, in one transaction. Returns the number of operators."""
    df = compute_summary(today)
    if df.empty:
        print("[operator summary] No Petrinex volumetric data yet, so there is nothing to summarize.")
        return 0
    if assign_operator_ids(df):  # new operators get the next numbers, then the numbers are read back
        df = _attach_ids(df)
    groups = compute_company_summary(df, today)
    built_at = datetime.now().isoformat(timespec="seconds")
    engine = get_engine()
    for table in (operator_summary, company_summary):
        if not _schema_current(engine, table):  # gold is rebuilt whole anyway, so recreating it loses nothing
            table.drop(engine, checkfirst=True)
            table.create(engine)
            print(f"[operator summary] Recreated {table.name} with its current columns")
    with engine.begin() as conn:
        for table, source, frame in ((operator_summary, SOURCE, df), (company_summary, COMPANY_SOURCE, groups)):
            conn.execute(delete(table))
            conn.execute(insert(table), _records(frame[[c.name for c in table.columns if c.name != "built_at"]], built_at))
            conn.execute(delete(loads).where(loads.c.source == source))
            conn.execute(insert(loads).values(source=source, unit="snapshot", rows=len(frame), loaded_at=built_at,
                                              fingerprint=None))
    print(f"[operator summary] Saved {len(df):,} operators in {len(groups):,} company groups")
    return len(df)


# kind → (table, its `loads` key, the name column to sort by)
TABLES = {"operator": (operator_summary, SOURCE, "operator_name"),
          "company": (company_summary, COMPANY_SOURCE, "group_name")}


def summary_record(kind="operator"):
    """{"built_at", "rows"} of the stored table ("operator" or "company"), or None if it has never been built (or
    was built before its current columns existed: the next update rebuilds it)."""
    table, source, _ = TABLES[kind]
    engine = get_engine()
    with engine.connect() as conn:
        row = conn.execute(select(loads.c.loaded_at, loads.c.rows).where(loads.c.source == source)).first()
    if not row or not _schema_current(engine, table):
        return None
    return {"built_at": row.loaded_at, "rows": row.rows}


def stored_summary(kind="operator"):
    """The stored table as it was last built (largest producers first), without rebuilding it."""
    table, _, name = TABLES[kind]
    engine = get_engine()
    stored = {c["name"] for c in inspect(engine).get_columns(table.name)}
    # a table from before new columns were added still reads (they are blank) until the next update recreates it
    with engine.connect() as conn:
        df = pd.read_sql(select(*[c for c in table.columns if c.name in stored]), conn)
    for c in table.columns:
        if c.name not in stored:
            df[c.name] = None
    df = df[[c.name for c in table.columns]]
    ints = [c.name for c in table.columns if isinstance(c.type, Integer)]
    df[ints] = df[ints].astype("Int64")  # not "3.0" where a column has blanks
    return df.sort_values(["boe_per_day", name], ascending=[False, True], na_position="last")


def target_summaries(targets):
    """The stored summaries cut to the target list (rows as backend.targets.load_target_operators gives them):
    (operators, companies). Operators: one row per target and BA code, in the list's order, with the codes the
    report uses (the list's BA code, else every code whose operator name contains the search term); a target with
    no match keeps a row with only its name, so gaps show. Companies: every company group holding one of those codes."""
    ops, groups = stored_summary("operator"), stored_summary("company")
    names = ops.set_index("ba_code").operator_name.map(normalize)
    rows = []
    for target in targets:
        code = normalize(target["ba_code"])
        if code:
            codes = [code]
        else:
            codes = list(names.index[names.str.contains(search_term(target["name"]), regex=False)])
        rows += [{"target_name": target["name"], "ba_code": c} for c in codes or [None]]
    operators = pd.DataFrame(rows, columns=["target_name", "ba_code"]).merge(ops, on="ba_code", how="left")
    matched = operators.dropna(subset=["group_id"])
    order = list(dict.fromkeys(matched.group_id))  # groups in the order their first target appears
    targets_by_group = matched.groupby("group_id").target_name.agg(lambda n: "; ".join(dict.fromkeys(n)))
    companies = groups[groups.group_id.isin(order)].set_index("group_id").loc[order].reset_index()
    companies.insert(0, "target_names", companies.group_id.map(targets_by_group))
    return operators, companies


def export_target_csv(targets, folder=None):
    """Write the target-list cut of both tables (target_operators_<date>.csv, target_companies_<date>.csv), as of
    the last update. Returns the two paths, or None without a target list."""
    if not targets:
        print("No target list (business_context/target_operators.csv): target export skipped.")
        return None
    folder = folder or EXPORT_DIR
    os.makedirs(folder, exist_ok=True)
    paths = []
    for what, label, df in zip(("operators", "companies"), ("operator rows", "company groups"), target_summaries(targets)):
        path = os.path.join(folder, f"target_{what}_{date.today():%Y%m%d}.csv")
        with open(path, "wb") as f:
            f.write(summary_csv(df))
        print(f"Exported {len(df):,} target-list {label} to {path}")
        paths.append(path)
    return paths


def summary_csv(df):
    """The table as CSV bytes, with a BOM so Excel reads it as UTF-8."""
    return df.to_csv(index=False).encode("utf-8-sig")


def export_csv(path=None, company_path=None):
    """Write both tables to CSVs (operator_summary_<date>.csv, company_summary_<date>.csv) and return the operator
    one's path. Builds them first if never built; otherwise they are as of the last update (menu option 3)."""
    if not summary_record() or not summary_record("company"):
        build_operator_summary()
    paths = {"operator": path or os.path.join(EXPORT_DIR, f"operator_summary_{date.today():%Y%m%d}.csv"),
             "company": company_path or os.path.join(EXPORT_DIR, f"company_summary_{date.today():%Y%m%d}.csv")}
    for kind, out in paths.items():
        df = stored_summary(kind)
        if df.empty:
            raise RuntimeError("The operator summary is empty: run 'Update data sources' (menu option 3) first.")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as f:
            f.write(summary_csv(df))
        what = "company groups"
        if kind == "operator":
            what = "operators"
        print(f"Exported {len(df):,} {what} (built {df['built_at'].iloc[0]}) to {out}")
    return paths["operator"]
