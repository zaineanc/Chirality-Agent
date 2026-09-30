import os
import re
from datetime import date, datetime, timedelta
import pandas as pd
from sqlalchemy import select, func, delete, insert, inspect, Integer, Float
from ...config import DATA_DIR
from ...db import (get_engine, loads, operator_summary, volumes, petrinex_ba, petrinex_facilities, well_licences,
                 incidents, inactive_wells, company_links, ghgrp_emissions, ghgrp_sources, federal_grants)

# The operator dataset: one row per operator (BA code), with totals from every table in the database.
# The source tables hold many rows per operator at different grains (months, facilities, wells, incidents), so
# they are never joined row to row: that pairs every row with every other row and multiplies the totals.
# Each table is totalled per BA code first, then those one-row-per-operator results are joined on the code.
# Operators = every BA code in the Petrinex volumetric data. Keyed by BA code only: a company that bought
# another is two rows until the `operators` name table (roadmap step 2) links them.
# This module doesn't import backend.documents or pipeline.update, which load the embedding model the export
# doesn't need.

SOURCE = "operator_summary"  # this table's key in the `loads` table
EXPORT_DIR = os.path.join(DATA_DIR, "exports")
PERIOD_MONTHS = 12

# Same definitions as the report's evidence (report/evidence.py; a test checks they match)
VOLUME_METRICS = [
    ("oil_m3", "PROD", ["OIL"]),
    ("gas_e3m3", "PROD", ["GAS"]),
    ("condensate_m3", "PROD", ["COND"]),
    ("water_produced_m3", "PROD", ["WATER"]),
    ("source_water_m3", "PROD", ["FSHWTR", "BRKWTR"]),
    ("water_injected_m3", "INJ", ["WATER"]),
    ("steam_injected_m3", "INJ", ["STEAM"]),
]
EMISSION_METRICS = [
    ("flared_e3m3", "FLARE", ["GAS"]),
    ("vented_e3m3", "VENT", ["GAS"]),
    ("fuel_e3m3", "FUEL", ["GAS"]),
]
MIN_VOLUME_FOR_CHANGE = 10_000  # below this, % changes are noise
BBL_PER_M3 = 6.2898
BOE_PER_10E3M3_GAS = 35.3147 / 6  # 6 Mcf of gas = 1 barrel of oil equivalent

WATER_TYPES = ("IF", "WS")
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
ZERO_WHEN_NONE = [c for c in INTEGER_COLUMNS if c != "ghgrp_year"]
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
    df = pd.DataFrame({"operator_name": latest["operator_name"],
                       "first_month": names.groupby("ba_code")["production_month"].min(),
                       "last_month": latest["production_month"]})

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
    for column, current, products in (("oil_change", "oil_m3", ["OIL"]), ("gas_change", "gas_e3m3", ["GAS"])):
        if len(prior) == PERIOD_MONTHS:
            before = total("PROD", products, prior)
            df[column] = (df[current] / before - 1).where(before >= MIN_VOLUME_FOR_CHANGE)
        else:
            df[column] = None  # fewer than two full periods stored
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
    """AER releases: all, last 5 years, last 12 months, and the most common failure type and cause in 5 years."""
    i = incidents.c
    five_years, year = (today - timedelta(days=5 * 365)).isoformat(), (today - timedelta(days=365)).isoformat()
    out = pd.DataFrame({"incidents": _count_by(conn, i.ba_code),
                        "incidents_5y": _count_by(conn, i.ba_code, i.incident_date >= five_years),
                        "incidents_12m": _count_by(conn, i.ba_code, i.incident_date >= year)})
    for column, field in (("top_failure_type_5y", i.failure_type), ("top_cause_type_5y", i.cause_type)):
        counts = pd.read_sql(select(i.ba_code, field.label("value"), func.count().label("n"))
                             .where(i.incident_date >= five_years, field.isnot(None), field != "")
                             .group_by(i.ba_code, field), conn)
        top = counts.sort_values(["n", "value"], ascending=[False, True]).drop_duplicates("ba_code")  # ties: A–Z
        out[column] = top.set_index("ba_code")["value"]
    return out


def _inactive_columns(conn, today):
    """AER Directive 013 inactive wells, and how many are non-compliant."""
    a = inactive_wells.c
    return pd.DataFrame({"inactive_wells": _count_by(conn, a.ba_code),
                         "inactive_non_compliant": _count_by(conn, a.ba_code, a.compliance_status == "Non Compliant")})


def _linked_names(conn, source):
    """(published name, BA code) pairs a source's names are linked to, one row per name."""
    return pd.read_sql(select(company_links.c.published_name, company_links.c.ba_code)
                       .where((company_links.c.source == source) & company_links.c.ba_code.isnot(None))
                       .distinct(), conn).drop_duplicates("published_name")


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


# (the `loads` record the part needs, the function that totals it per BA code)
PARTS = [
    ("petrinex_reference", _ba_columns),
    ("petrinex_reference", _facility_columns),
    ("aer_well_licences", _licence_columns),
    ("aer_incidents", _incident_columns),
    ("aer_inactive_wells", _inactive_columns),
    ("ghgrp", _ghgrp_columns),              # silver, from the medallion pipeline
    ("federal_grants", _grant_columns),
]


def compute_summary(today=None):
    """The operator summary as a DataFrame (one row per BA code, columns as in the table), without saving it.
    Counts are 0 for an operator with no rows in a dataset, and empty where the dataset isn't downloaded yet."""
    today = today or date.today()
    with get_engine().connect() as conn:
        df = _volume_columns(conn, today)
        if df.empty:
            return pd.DataFrame(columns=COLUMNS)
        loaded = {source for (source,) in conn.execute(select(loads.c.source).distinct())}
        for source, part_columns in PARTS:
            if source not in loaded:
                continue
            part = part_columns(conn, today)
            if not part.index.is_unique:
                raise ValueError(f"{part_columns.__name__} returned more than one row for a BA code")
            df = df.join(part)  # left join: keeps exactly the volumetric operators, one row each
            counts = [c for c in part.columns if c in ZERO_WHEN_NONE]
            df[counts] = df[counts].fillna(0)

    df.index.name = "ba_code"
    df = df.reset_index().reindex(columns=COLUMNS)
    volume_columns = [c for c in FLOAT_COLUMNS if c not in RATIO_COLUMNS]
    df[volume_columns] = df[volume_columns].astype(float).round(1)
    df[RATIO_COLUMNS] = df[RATIO_COLUMNS].astype(float).round(4)
    df[INTEGER_COLUMNS] = df[INTEGER_COLUMNS].astype("Int64")
    return df


def _plain(value):
    """numpy/pandas values as plain Python values (None for missing), so any database driver accepts them."""
    if pd.isna(value):
        return None
    return value.item() if hasattr(value, "item") else value


def _schema_current(engine):
    """True if the stored table has exactly the columns defined in db.py (the database can't add columns to an
    existing table, so a table from before new columns were added needs recreating)."""
    return {c["name"] for c in inspect(engine).get_columns(operator_summary.name)} == {c.name for c in operator_summary.columns}


def build_operator_summary(today=None):
    """Rebuild the table and its `loads` record in one transaction. Returns the number of operators."""
    df = compute_summary(today)
    if df.empty:
        print("[operator summary] No Petrinex volumetric data yet, so there is nothing to summarize.")
        return 0
    built_at = datetime.now().isoformat(timespec="seconds")
    records = [{k: _plain(v) for k, v in row.items()} for row in df.assign(built_at=built_at).to_dict("records")]
    engine = get_engine()
    if not _schema_current(engine):  # gold is rebuilt whole anyway, so recreating it loses nothing
        operator_summary.drop(engine)
        operator_summary.create(engine)
        print("[operator summary] Recreated the table with its new columns")
    with engine.begin() as conn:
        conn.execute(delete(operator_summary))
        conn.execute(insert(operator_summary), records)
        conn.execute(delete(loads).where(loads.c.source == SOURCE))
        conn.execute(insert(loads).values(source=SOURCE, unit="snapshot", rows=len(records), loaded_at=built_at,
                                          fingerprint=None))
    print(f"[operator summary] Saved {len(records):,} operators")
    return len(records)


def summary_record():
    """{"built_at", "rows"} of the stored table, or None if it has never been built (or was built before its
    current columns existed: the next update rebuilds it)."""
    engine = get_engine()
    with engine.connect() as conn:
        row = conn.execute(select(loads.c.loaded_at, loads.c.rows).where(loads.c.source == SOURCE)).first()
    return {"built_at": row.loaded_at, "rows": row.rows} if row and _schema_current(engine) else None


def stored_summary():
    """The stored table as it was last built (largest producers first), without rebuilding it."""
    with get_engine().connect() as conn:
        df = pd.read_sql(select(operator_summary), conn)
    df[INTEGER_COLUMNS] = df[INTEGER_COLUMNS].astype("Int64")  # not "3.0" where a column has blanks
    return df.sort_values(["boe_per_day", "operator_name"], ascending=[False, True], na_position="last")


def summary_csv(df):
    """The table as CSV bytes, with a BOM so Excel reads it as UTF-8."""
    return df.to_csv(index=False).encode("utf-8-sig")


def export_csv(path=None):
    """Write the table to a CSV and return its path. Builds the table first if it has never been built;
    otherwise it is as of the last update (menu option 3)."""
    if not summary_record():
        build_operator_summary()
    df = stored_summary()
    if df.empty:
        raise RuntimeError("The operator summary is empty: run 'Update data sources' (menu option 3) first.")
    path = path or os.path.join(EXPORT_DIR, f"operator_summary_{date.today():%Y%m%d}.csv")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(summary_csv(df))
    print(f"Exported {len(df):,} operators (built {df['built_at'].iloc[0]}) to {path}")
    return path
