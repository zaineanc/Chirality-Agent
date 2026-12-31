import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime
import pandas as pd
from sqlalchemy import select
from ...db import volume_store as VS
from ...db import (volumes, facility_volumes, volume_facilities, facility_operator_history, petrinex_facilities,
                   bc_facilities, well_infrastructure, bc_well_locations, facility_transfers, incident_events,
                   ghgrp_emissions, federal_grants, operator_summary, target_monthly)
from ...core.metrics import VOLUMES, EMISSIONS, BBL_PER_M3, BOE_PER_10E3M3_GAS
from ...core.provinces import code_province
from ..step4_summaries import operator_summary as S
from ..step5_monthly import monthly as M
from . import completions as C
from . import linked as L
from . import data_check as D
from ...db.tables_well_detail import FILED, BC_FILED, column_name
from ..step_log import say

# The Exports page's files, built ready to download at the end of every update (and by menu 5), so a download only
# streams a file: no query runs when someone clicks. Each export is one table at one grain, keys first, written gzipped to
# data/exports/latest/<key>.csv.gz and served with Content-Encoding: gzip (the browser saves a plain .csv). The index,
# manifest.json, holds each export's title, grain, rows, size, build time and its columns with what each holds (the data
# dictionary the page shows). Built from the stored tables only, read-only; one failing export doesn't stop the others.

LATEST_DIR = os.path.join(S.EXPORT_DIR, "latest")
# Large exports are also written as Parquet (typed columns, a fraction of the CSV's size, read whole by pandas / Power
# BI / DuckDB): <key>.parquet beside the CSV, from the same frame
PARQUET = {"linked_well_production", "frac_chemicals", "bc_completion_events", "bc_frac_treatments"}
MANIFEST = "manifest.json"
DEAL_FACILITIES = 10


@dataclass
class Export:
    key: str
    title: str
    group: str
    grain: str
    description: str
    build: object                      # a function returning a DataFrame (None or empty: nothing to export)
    columns: dict = field(default_factory=dict)   # column → what it holds (the shared COLUMN_DOCS fill the rest)


# What the common columns hold (an export's own `columns` add to or replace these)
COLUMN_DOCS = {
    "month": "Production month, YYYY-MM", "year": "Calendar year",
    "province": "AB, SK or BC", "ba_code": "Operator code (Petrinex BA ID; BC codes are BC + 5 digits)",
    "operator_name": "Operator's name as last reported", "operator_id": "Atlas operator number (joins operator_summary)",
    "group_id": "Atlas company group number (joins company_summary)", "group_name": "Company group's name",
    "group_ba_code": "Company group's main operator code", "days": "Days in the month",
    "boe_per_day": "Oil + condensate + gas as barrels of oil equivalent per day (6 Mcf = 1 boe)",
    "liquids_share": "Oil + condensate share of boe (0–1)", "water_oil_ratio": "Water produced ÷ oil",
    "flared_vented_share": "Flared + vented gas ÷ gas produced (0–1)",
    "wells_spudded": "Wellbores spudded (licensed to the code)",
    "facilities_acquired": "Facilities taken over from other operators (internal moves left out; mergers counted)",
    "facilities_divested": "Facilities handed to other operators", "facilities_reporting": "Facilities reporting volumes",
    "releases": "AER releases (Alberta only; blank elsewhere)",
    "bc_pipeline_incidents": "BC pipeline incidents (BC only; blank elsewhere)",
    "facility_id": "Facility ID (Petrinex; BC facilities are BC + 8 digits)", "facility_name": "Facility name",
    "well_id": "Well ID (Petrinex UWI form; BC wells are BCWI + WA number + event)",
    **{column: label for column, label, _, _ in VOLUMES + EMISSIONS},
}


def _keys(conn):
    """{BA code: (operator_id, group_id)} from the operator summary, for joining any export to it."""
    s = operator_summary.c
    rows = pd.read_sql(select(s.ba_code, s.operator_id, s.group_id), conn)
    return rows.set_index("ba_code")


def _with_ids(df, code_column, keys, prefix=""):
    df[f"{prefix}operator_id"] = df[code_column].map(keys.operator_id).astype("Int64")
    df[f"{prefix}group_id"] = df[code_column].map(keys.group_id).astype("Int64")
    return df


# ── Monthly ─────────────────────────────────────────────────────────────────────────────────────────────────────

def operators_monthly():
    return M.compute_operator_monthly()


def facilities_monthly():
    """Facility × month: each facility's volumes that month under the operator that reported them."""
    columns = {(activity, product): name for name, _, activity, products in VOLUMES + EMISSIONS for product in products}
    d = volume_facilities.c
    with S.get_engine().connect() as conn:
        rows = VS.read(conn, facility_volumes, ["production_month", "province", "facility_id", "operator_ba_id",
                                                 "activity_id", "product_id", "volume"])
        details = pd.read_sql(select(d.facility_id, d.facility_name, d.subtype_desc), conn)
        keys = _keys(conn)
    if rows.empty:
        return None
    rows["metric"] = [columns.get(k) for k in zip(rows.activity_id, rows.product_id)]
    rows = rows.dropna(subset=["metric"])
    table = rows.pivot_table(index=["production_month", "province", "facility_id", "operator_ba_id"], columns="metric",
                             values="volume", aggfunc="sum").reset_index()
    names = [c for c, _, _, _ in VOLUMES + EMISSIONS]
    for name in names:
        if name not in table:
            table[name] = None
    table = table.rename(columns={"production_month": "month", "operator_ba_id": "ba_code"})
    table = table.merge(details.rename(columns={"subtype_desc": "facility_type"}), on="facility_id", how="left")
    table = _with_ids(table, "ba_code", keys)
    table[names] = table[names].astype(float).round(1)
    return table[["month", "province", "facility_id", "facility_name", "facility_type", "ba_code", "operator_id",
                  "group_id"] + names].sort_values(["facility_id", "month"])


def targets_monthly():
    with S.get_engine().connect() as conn:
        return pd.read_sql(select(target_monthly), conn)


# ── Yearly ──────────────────────────────────────────────────────────────────────────────────────────────────────

def operators_yearly():
    """Operator code × year: the monthly series summed, plus GHGRP reported emissions and federal grants by start year."""
    monthly = M.compute_operator_monthly()
    if monthly.empty:
        return None
    names = [c for c, _, _, _ in VOLUMES + EMISSIONS]
    events = M.OPERATOR_EVENTS
    keys = ["ba_code", "year"]
    first = monthly.groupby(keys)[["province", "operator_name", "operator_id", "group_id", "group_name",
                                   "group_ba_code"]].first()
    sums = monthly.groupby(keys)[names + ["days"]].sum(min_count=1)
    sums["months_reported"] = monthly.dropna(subset=["oil_m3"]).groupby(keys).size()
    counts = monthly.groupby(keys)[events].sum(min_count=1)
    df = first.join(sums).join(counts).reset_index()
    liquids = (df.oil_m3.fillna(0) + df.condensate_m3.fillna(0)) * BBL_PER_M3
    boe = liquids + df.gas_e3m3.fillna(0) * BOE_PER_10E3M3_GAS
    df["boe"] = boe.round(1)
    df["boe_per_day"] = (boe / df.days).where(df.days > 0).round(1)
    df["liquids_share"] = (liquids / boe).where(boe > 0).round(4)
    df["flared_vented_share"] = ((df.flared_e3m3 + df.vented_e3m3) / df.gas_e3m3).where(df.gas_e3m3 > 0).round(4)
    # GHGRP: each linked facility's reported emissions, by its reporting year
    e, g = ghgrp_emissions.c, federal_grants.c
    with S.get_engine().connect() as conn:
        first_year = int(df.year.min())
        ghgrp = pd.read_sql(select(e.ghgrp_id, e.year, e.company_legal_name, e.total_co2e_t, e.ch4_co2e_t)
                            .where(e.year >= first_year), conn)
        ghgrp = ghgrp.merge(S._linked_names(conn, "ghgrp"), left_on="company_legal_name", right_on="published_name")
        grants = pd.read_sql(select(g.recipient_legal_name, g.value, g.start_date).where(g.relevant == 1), conn)
        grants = grants.merge(S._linked_names(conn, "federal_grants"), left_on="recipient_legal_name",
                              right_on="published_name")
    grants["year"] = pd.to_numeric(grants.start_date.str[:4], errors="coerce")
    by = ghgrp.groupby(["ba_code", "year"])
    extra = pd.DataFrame({"ghgrp_facilities": by.ghgrp_id.nunique(), "ghgrp_co2e_t": by.total_co2e_t.sum(),
                          "ghgrp_ch4_co2e_t": by.ch4_co2e_t.sum()})
    gb = grants.dropna(subset=["year"]).astype({"year": int}).groupby(["ba_code", "year"])
    extra = extra.join(pd.DataFrame({"grants_started": gb.size(), "grants_started_value": gb.value.sum()}), how="outer")
    df = df.merge(extra.reset_index(), on=keys, how="left")
    df[names] = df[names].round(1)
    for column in ("ghgrp_facilities", "grants_started", "months_reported", *events):
        df[column] = df[column].astype("Int64")
    return df[["year", "province", "ba_code", "operator_name", "operator_id", "group_id", "group_name", "group_ba_code",
               "months_reported", "days"] + names + ["boe", "boe_per_day", "liquids_share", "flared_vented_share"]
              + events + ["ghgrp_facilities", "ghgrp_co2e_t", "ghgrp_ch4_co2e_t", "grants_started",
                          "grants_started_value"]].sort_values(["ba_code", "year"])


# ── Registers ───────────────────────────────────────────────────────────────────────────────────────────────────

def wells():
    loc = bc_well_locations.c
    with S.get_engine().connect() as conn:
        df = pd.read_sql(select(well_infrastructure), conn)
        places = pd.read_sql(select(loc.wa_num, loc.well_name, loc.latitude, loc.longitude), conn)
        keys = _keys(conn)
    if df.empty:
        return None
    df = df.merge(places.rename(columns={"wa_num": "licence_number"}).assign(province="BC"),
                  on=["licence_number", "province"], how="left")
    df = df.rename(columns={"licensee_ba": "ba_code"})
    df = _with_ids(df, "ba_code", keys)
    return df[["well_id", "province", "licence_number", "well_name", "ba_code", "operator_id", "group_id",
               "linked_facility_id", "facility_operator_ba", "field_name", "area_name", "pool_name", "status_fluid",
               "status_mode", "status_type", "status_structure", "status_date", "spud_date", "drill_direction",
               "licence_status", "orphan", "latitude", "longitude"]].sort_values("well_id")


def facilities():
    """Every facility with its current operator (Petrinex / BCER operator history), status where the regulator gives it,
    its last month with volumes, and coordinates for BC."""
    h, p, b, d = facility_operator_history.c, petrinex_facilities.c, bc_facilities.c, volume_facilities.c
    with S.get_engine().connect() as conn:
        current = pd.read_sql(select(h.facility_id, h.province, h.facility_name, h.facility_subtype_desc,
                                     h.operator_ba, h.operator_name, h.start_month).where(h.end_month.is_(None)), conn)
        ab = pd.read_sql(select(p.facility_code, p.status), conn)
        bc = pd.read_sql(select(b.facility_id, b.status, b.location, b.latitude, b.longitude, b.location_precision), conn)
        last = pd.read_sql(select(d.facility_id, d.last_month, d.location.label("dls_location")), conn)
        keys = _keys(conn)
    if current.empty:
        return None
    df = current.drop_duplicates("facility_id").rename(columns={"facility_subtype_desc": "facility_type",
                                                                "operator_ba": "ba_code", "start_month": "operator_since"})
    status = pd.concat([ab.rename(columns={"facility_code": "facility_id"}), bc[["facility_id", "status"]]])
    df = df.merge(status.drop_duplicates("facility_id"), on="facility_id", how="left")
    df = df.merge(last, on="facility_id", how="left").merge(bc.drop(columns="status"), on="facility_id", how="left")
    df["location"] = df.location.fillna(df.dls_location)
    df = _with_ids(df, "ba_code", keys)
    return df[["facility_id", "province", "facility_name", "facility_type", "status", "ba_code", "operator_name",
               "operator_id", "group_id", "operator_since", "last_month", "location", "latitude", "longitude",
               "location_precision"]].rename(columns={"last_month": "last_month_with_volumes"}).sort_values("facility_id")


def deals():
    with S.get_engine().connect() as conn:
        df = pd.read_sql(select(facility_transfers), conn)
        keys = _keys(conn)
    if df.empty:
        return None
    df["province"] = df.from_ba.map(code_province)
    df["deal"] = (df.facilities >= DEAL_FACILITIES).astype(int)
    df = _with_ids(df, "from_ba", keys, "from_")
    df = _with_ids(df, "to_ba", keys, "to_")
    return df[["month", "province", "kind", "deal", "facilities", "facility_types", "from_ba", "from_name",
               "from_operator_id", "from_group_id", "to_ba", "to_name", "to_operator_id", "to_group_id"]] \
        .sort_values(["month", "facilities"], ascending=[True, False])


def incidents():
    with S.get_engine().connect() as conn:
        df = pd.read_sql(select(incident_events), conn)
        keys = _keys(conn)
    if df.empty:
        return None
    df = df.rename(columns={"operator_ba": "ba_code"})
    df = _with_ids(df, "ba_code", keys)
    return df.sort_values("date", ascending=False)


# ── Summaries and the target list ───────────────────────────────────────────────────────────────────────────────

def _summary(kind):
    def build():
        if not S.summary_record(kind):  # never built
            return None
        return S.stored_summary(kind)
    return build


def _targets(which):
    def build():
        from ...core.targets import load_target_operators
        targets = load_target_operators()
        if not targets:
            return None
        return S.target_summaries(targets)[which]
    return build


# What the frac exports' columns hold
FRAC_DOCS = {
    "licence": "Well licence (AB) or WA number (BC)", "uwi": "UWI as the AER files it (AB only)",
    "job_date": "Frac start (AB) or frac date (BC)", "end_date": "Frac end (BC: the frac date)",
    "days": "The job's length in days, start and end counted", "operator_filed": "Operator as disclosed",
    "ba_code": "Today's licensee (operator code)", "stages": "Stages disclosed (AB only)", "water_m3": "Water, m3",
    "proppant_t": "Proppant, tonnes (BC: estimated from its share of the fluid)",
    "proppant_estimated": "1 when the proppant is an estimate (BC)", "proppant_per_stage_t": "Proppant ÷ stages, t",
    "products": "Products (trade names) disclosed", "ingredients": "Ingredients disclosed",
    "trade_secret_ingredients": "Ingredients filed as a trade secret (no chemical name)",
    "additive_pct": "Additives' share of the fluid by mass, % (base fluid, proppant and energizer left out)",
    "additive_kg": "Additives' estimated mass, kg", "biocide_kg": "Biocides' estimated mass, kg",
    "biocide_products": "Biocide products used",
    "seq": "Ingredient's place in the disclosure",
    "purpose": "Purpose, one list for both regulators (Multiple = several filed for one ingredient)",
    "purpose_filed": "Purpose as filed", "trade_name": "Product (trade name)", "supplier": "Supplier",
    "ingredient": "Ingredient (chemical) name", "cas": "CAS number, or Trade secret",
    "pct_fluid": "Share of the frac fluid by mass, %", "pct_additive": "Share of its product by mass, %",
    "mass_kg": "Estimated mass, kg: the job's water m3 × its share ÷ the water's share (none when water is under 20 %)",
}
BC_WELL_DOCS = {
    "wa_num": "BC well authorization number", "operator_ba": "Operator code", "horizontal": "1 for a horizontal well",
    "rig_release_date": "Rig release date", "drill_days": "Spud to rig release, days", "td_m": "Total depth, m MD",
    "reach_m": "Surface to bottom hole, m (straight line)", "rig": "Rig", "contractor": "Drilling contractor",
    "drilling_events": "Drilling events", "pad_id": "Pad (wells within 60 m)",
    "campaign_wells": "Wells drilled on the pad in the same campaign (split at 120-day gaps)",
    "campaign_days_per_well": "Campaign days per well", "target_formation": "Target formation",
    "target_top_md": "Target top, m MD", "target_top_tvd": "Target top, m TVD", "frac_stages": "Frac stages",
    "frac_first": "First frac date", "frac_last": "Last frac date", "treated_m": "Treated length, m",
    "first_prod_month": "First producing month", "prod_months": "Producing months",
    "gas_6": "Gas in the first 6 producing months, 10³m³", "liquids_6": "Oil + condensate, first 6 months, m3",
    "water_6": "Water, first 6 months, m3", "gas_12": "Gas, first 12 producing months, 10³m³",
    "liquids_12": "Oil + condensate, first 12 months, m3", "water_12": "Water, first 12 months, m3",
    "prod_days_12": "Producing days in the first 12 months", "year": "Spud year",
    "days_per_well": "Days per well (campaign)", "metres_per_day": "Metres drilled per day",
    "days_per_1000m": "Days per 1,000 m", "stage_spacing": "Treated length ÷ stages, m", "frac_days": "Frac days",
    "stages_per_day": "Stages per frac day", "rr_to_frac": "Rig release to first frac, days",
    "boe_12": "First 12 producing months, boe", "boe_12_per_100m": "12-month boe per 100 m treated",
    "water_per_boe_12": "12-month water per boe, m3",
}

KEY_DOCS = {"province": "AB or BC", "licence": "Well key: AER licence (AB, 7 digits) or WA number (BC, 5 digits)",
            "wa_num": "BC well authorization number", "seq": "Row's place among the well's rows in the regulator's file",
            "uwi": "Unique well identifier as filed"}
LINKED_DOCS = {
    **KEY_DOCS, "well_name": "Well name", "surface_location": "Surface location", "latitude": "Surface latitude",
    "longitude": "Surface longitude", "ba_code": "Today's licensee (operator code)",
    "operator_name": "Today's licensee's name", "field_name": "Field", "pool_name": "Pool (AB)",
    "status_fluid": "Status: fluid", "status_mode": "Status: mode", "status_type": "Status: type",
    "status_date": "Status date", "spud_date": "Spud date", "drill_direction": "Drilling direction",
    "horizontal": "Horizontal (BC, 1 = yes)", "rig_release_date": "Rig release (BC)", "td_m": "Total depth, m MD (BC)",
    "reach_m": "Surface to bottom hole, m (BC)", "target_formation": "Frac stages' formation (BC)",
    "frac_stages": "Frac stages (BC)", "treated_m": "Treated length, m (BC)",
    "first_prod_month": "First producing month (BC)", "frac_jobs": "Frac disclosures (AB, BC)",
    "first_job": "First frac disclosure date", "last_job": "Latest frac disclosure date",
    "rows_production_months": "Months in linked_well_production",
    "register": "AER inactive (Directive 013) or BCER dormant", "well_id": "Production well id (AB/SK Petrinex; BC WA-event)",
    "month": "Production month, YYYY-MM", "oil_m3": "Oil, m3", "cond_m3": "Condensate, m3", "gas_e3m3": "Gas, 10³m3",
    "water_m3": "Water produced, m3", "water_inj_m3": "Water injected, m3", "gas_inj_e3m3": "Gas injected, 10³m3",
    "steam_inj_m3": "Steam injected, m3", "formation": "Formation code (BC)",
}
for _name in list(BC_FILED) + ["aer_frac_water_sources", "frac_chemicals", "incidents", "inactive", "bc_frac_stages",
                                "bc_casings"]:
    LINKED_DOCS[f"rows_{_name}"] = f"Rows in {_name} for the well"


def _filed_docs(name):
    """Each column of an as-filed table: the header it holds, as the regulator writes it."""
    spec = FILED[name]
    docs = dict(KEY_DOCS)
    for header in spec["headers"]:
        if header not in spec["skip"]:
            docs.setdefault(column_name(spec, header), f"As filed: {header.strip()} ({spec['member']})")
    if name == "aer_frac_water_sources":
        docs["licence"] = "AER licence of the UWI (from the frac disclosures; empty when none)"
    return docs


FILED_TITLES = {
    "bc_frac_treatments": ("BC frac treatments", "BC frac stage", "Each frac stage's treatment: fluid, gel, energizer, acid spearhead and type, pressures, rate, frac gradient, fluids, proppant types."),
    "bc_perforations": ("BC perforations", "BC perforation stage", "Each perforation stage: charge type and size, shots per metre, phasing."),
    "bc_completion_events": ("BC completion and workover events", "BC completion event row", "Every completion and workover event: frac, perf, acid, cement squeezes, bridge plugs, remedial work, with dates and summaries."),
    "bc_well_status_history": ("BC well status history", "BC well status period", "Every status period of each well."),
    "bc_zone_status_history": ("BC zone status history", "BC completion-event status period", "Every status period of each completion event."),
    "bc_aof_tests": ("BC open flow tests", "BC AOF test", "Absolute open flow tests."),
    "bc_aof_rates": ("BC open flow test rates", "BC AOF flow period", "Each flow period of the open flow tests."),
    "bc_pressure_surveys": ("BC pressure surveys", "BC pressure survey", "Pressure surveys: type, shut-in, run depth, pressures, gradients."),
    "bc_dsts": ("BC drill stem tests", "BC DST", "Drill stem tests: interval, pressures, times, recovery."),
    "bc_pay_zones": ("BC pay zones", "BC pay zone", "Pay zones: depths, contacts, porosity, saturation, lithology."),
    "bc_cores": ("BC cores", "BC core", "Cores cut: interval, formation, metres cut and recovered, analysis type."),
    "bc_abandonment_plugs": ("BC abandonment plugs", "BC plug", "Abandonment plugs: type, interval, cement, bridge plug depth, date."),
    "bc_water_analyses": ("BC water analyses", "BC water sample", "Water analyses: salinity, TDS, ions, H2S."),
    "bc_gas_analyses": ("BC gas analyses", "BC gas sample", "Gas analyses: H2S, CO2, N2, C1-C10, heating value."),
    "bc_oil_analyses": ("BC oil analyses", "BC oil sample", "Oil analyses: density, API, sulphur, BS&W, distillation."),
    "bc_logs_run": ("BC logs run", "BC log run", "Logs run: type, date, interval, bottom-hole temperature."),
    "aer_frac_water_sources": ("Frac water sources", "AB frac job x water source", "Where each Alberta frac job's water came from: type, location, supplier, licence, volume, TDS."),
}


def _filed_exports():
    out = []
    for name, (title, grain, about) in FILED_TITLES.items():
        out.append(Export(name, title, "Completions", grain, about, L.filed_export(name), _filed_docs(name)))
    return out


EXPORTS = [
    Export("operators_monthly", "Every operator, monthly", "Monthly", "Operator code × month",
           "Each operator code's volumes, ratios and activity per month since January 2022, in its own province.",
           operators_monthly),
    Export("facilities_monthly", "Every facility, monthly", "Monthly", "Facility × month × operator",
           "Each facility's volumes per month, under the operator that reported them that month.", facilities_monthly,
           {"facility_type": "Facility subtype as the regulator describes it"}),
    Export("targets_monthly", "Target list, monthly", "Monthly", "Target × month × province",
           "Each target's whole company group per month: province All plus each province it reports in.", targets_monthly,
           {"target_name": "Target as named on the target list", "ba_codes": "The group's operator codes"}),
    Export("operators_yearly", "Every operator, yearly", "Yearly", "Operator code × year",
           "The monthly series summed per year, with GHGRP reported emissions and federal grants by the year they "
           "started.", operators_yearly,
           {"months_reported": "Months with volumes that year", "days": "Days in those months",
            "boe": "Barrels of oil equivalent produced that year",
            "boe_per_day": "boe ÷ days in the months reported",
            "ghgrp_facilities": "GHGRP facilities reported under the operator that year",
            "ghgrp_co2e_t": "GHGRP total emissions, tonnes CO2e (facilities over the reporting threshold)",
            "ghgrp_ch4_co2e_t": "GHGRP methane, tonnes CO2e",
            "grants_started": "Federal grant and contribution agreements starting that year (employment programs left out)",
            "grants_started_value": "Their committed value, $"}),
    Export("wells", "Wells", "Registers", "One row per well (BC: per well × drilling event)",
           "Every well Petrinex and BCER list, with its licensee, field, status and spud date; coordinates for BC.",
           wells, {"ba_code": "Licensee's operator code", "licence_number": "Licence number (BC: WA number)",
                   "linked_facility_id": "Facility the well reports to", "facility_operator_ba": "That facility's operator",
                   "latitude": "Surveyed latitude (BC only)", "longitude": "Surveyed longitude (BC only)"}),
    Export("facilities", "Facilities", "Registers", "One row per facility",
           "Every facility with its current operator, status, last month with volumes and, in BC, its coordinates.",
           facilities, {"ba_code": "Current operator's code", "operator_since": "Month the current operator took over",
                        "status": "Status as the regulator lists it (Alberta and BC)",
                        "last_month_with_volumes": "Latest month it reported volumes",
                        "location_precision": "BC: how its position was found (well site, NTS unit, section...)"}),
    Export("deals", "Deals between operators", "Registers", "Month × seller × buyer",
           "Facilities moving from one operator to another (Petrinex and BCER operator history).", deals,
           {"kind": "merger, internal (same company group) or asset transfer",
            "deal": f"1 when {DEAL_FACILITIES} or more facilities moved", "facilities": "Facilities moved",
            "facility_types": "Main facility types moved", "from_ba": "Seller's code", "to_ba": "Buyer's code"}),
    Export("incidents", "Incidents", "Registers", "One row per incident",
           "AER releases (Alberta) and BC pipeline incidents, as on the Incidents page.", incidents,
           {"source": "aer or bcer", "volume_unit": "m3 or 103m3: never add the two together"}),
    Export("well_transfers", "Wells in transfers", "Registers", "Well × facility move",
           "Every well reporting to (or, in BC, sited with) a facility that changed operator: UWI, locations, how "
           "many Alberta pipelines are at its site, production before and after, and who holds it now.", C.well_transfers,
           {"from_ba": "Seller's code", "to_ba": "Buyer's code", "licence_number": "Well licence (BC: WA number)",
            "uwi": "Unique well identifier (DLS or BC NTS form)", "surface_location": "Surface location",
            "bh_location": "Bottom-hole location (from the UWI)",
            "boe_d_before": "Avg boe/d in the 12 months before the move", "boe_d_after": "Avg boe/d in the 12 months after",
            "boe_d_latest": "Avg boe/d in the latest month",
            "pipe_count": "Alberta pipelines starting or ending at the site (the lines: the Transfers page's Pipelines)",
            "licensee_ba": "Licensee's code today", "licensee": "Licensee today",
            "side": "Licensee today is the Buyer, the Seller or Other (by company group)",
            "facility_id": "The facility that moved"}),
    Export("transfer_pipelines", "Pipelines in transfers", "Registers", "Facility move × well site × pipeline",
           "Every Alberta pipeline starting or ending at a transferred well's site: from, to, substance, status, "
           "length and who holds it now. Joins to Wells in transfers by month, from_ba, to_ba and site = "
           "surface_location.", C.transfer_pipelines,
           {"from_ba": "Seller's code", "to_ba": "Buyer's code", "licence_line": "AER pipeline licence and line",
            "from_location": "Where the line starts", "to_location": "Where the line ends",
            "site": "The transferred well's surface location it matched (the line's from or to)",
            "substance": "Substance carried", "status": "Licence status", "length_m": "Length, m",
            "diameter_mm": "Outside diameter, mm", "licensee": "Licensee today",
            "side": "Licensee today is the Buyer, the Seller or Other (by company group)"}),
    Export("linked_wells", "Completed wells", "Linked", "One row per well (province + licence)",
           "Every well with a completion record: its facts and how many rows each linked file holds for it. "
           "Every Linked and Completions file joins on province + licence.", L.linked_wells, LINKED_DOCS),
    Export("linked_well_production", "Completed wells' production", "Linked", "Well event × month",
           "Every stored production month of the completed wells.", L.linked_well_production, LINKED_DOCS),
    Export("linked_incidents", "Completed wells' incidents", "Linked", "AER incident on a well licence",
           "AER incidents filed against a completed well's licence, as published.", L.linked_incidents, LINKED_DOCS),
    Export("linked_inactive", "Completed wells' inactive and dormant status", "Linked", "Well × register",
           "AER inactive (Directive 013) and BCER dormant rows for the completed wells.", L.linked_inactive, LINKED_DOCS),
    Export("linked_transfers", "Completed wells' transfers", "Linked", "Well × facility transfer",
           "The Transfers page's wells, for the completed wells: who held each well when.", L.linked_transfers,
           LINKED_DOCS),
    Export("data_check", "Data check", "Check", "One row per dataset",
           "Each dataset Atlas loads: when it was stored, the period it covers, rows, what it joins on, the share of "
           "wells (and Montney wells) it reaches, the latest checks' warnings, open dead letters and its terms.",
           D.data_check, D.DOCS),
    Export("well_match", "Well match", "Check", "One row per well licence (province + licence)",
           "Every well licence with what links to it on province + licence: completion record, frac disclosures, "
           "production months, BC water analyses. Unmatched wells are kept.", D.well_match, D.DOCS),
    Export("frac_jobs", "Frac jobs", "Completions", "One row per frac job (AB and BC disclosures)",
           "Each disclosed frac job: water, proppant, stages and its additives (share of the fluid, estimated mass, "
           "biocide), with today's licensee.", C.frac_jobs, FRAC_DOCS),
    Export("frac_chemicals", "Frac chemicals", "Completions", "Frac job × ingredient",
           "Every ingredient of every disclosed frac job: purpose, product, supplier, CAS number, share of the fluid "
           "and estimated mass.", C.frac_chemicals_rows, FRAC_DOCS),
    Export("frac_products", "Frac products by operator", "Completions", "Year × operator × purpose × product",
           "Which additive products each operator pumped each year (no water, sand or energizer): jobs, wells, est. mass.",
           C.frac_products, {**FRAC_DOCS, "ba_code": "Today's licensee of the wells (operator code)",
                             "jobs": "Frac jobs that used the product", "wells": "Wells (licences) those jobs were on",
                             "est_kg": "Estimated mass pumped, kg (jobs with a water volume)",
                             "median_kg_per_job": "Median estimated mass per job, kg"}),
    Export("bc_well_metrics", "BC drilling and completions", "Completions", "One row per BC well (WA number)",
           "BCER's drilling and completion facts per well with the Benchmarks page's derived metrics.", C.bc_wells,
           BC_WELL_DOCS),
    Export("bc_frac_stages", "BC frac stages", "Completions", "One row per BC frac stage",
           "Every frac stage BCER lists: interval and formation.", C.bc_frac_stage_rows,
           {"wa_num": "BC well authorization number", "event": "Drilling event", "work_key": "BCER's completion work key",
            "date": "Stage date", "formation_code": "Formation", "top_m": "Interval top, m MD",
            "base_m": "Interval base, m MD"}),
    Export("bc_casings", "BC casing programs", "Completions", "BC well × casing string",
           "Every casing string BCER lists, liners included.", C.bc_casing_rows,
           {"wa_num": "BC well authorization number", "event": "Drilling event", "seq": "String order, shallowest first",
            "casing_type": "COND, SURF, INTR, PROD, LINE or TUBE", "size_mm": "Outside diameter, mm", "grade": "Steel grade",
            "shoe_md": "Shoe depth, m MD", "liner_top_md": "Liner top, m MD", "joints": "Joints run",
            "weight_kg_m": "Weight, kg/m", "set_date": "Date set",
            "cement": "Cement entries as filed (UNC = uncemented)"}),
    *_filed_exports(),
    Export("land_sales", "Land sales", "Land", "One row per Crown land sale parcel",
           "Crown petroleum and natural gas land sales, AB, SK and BC (offered and sold), without the outline.",
           C.land_sales,
           {"parcel_id": "Parcel ID (AB: sale date + parcel)", "sale_date": "Sale date (SK: issue date)",
            "parcel": "Parcel number", "contract_type": "Licence or lease", "region": "Sale region",
            "status": "Offered, Sold or No bid", "hectares": "Area, ha", "bonus": "Bonus paid, $", "per_ha": "Bonus, $/ha",
            "buyer": "Buyer (SK: today's holder)", "rights": "Rights (zones)", "lands": "Lands",
            "lat": "Centre latitude", "lon": "Centre longitude"}),
    Export("operator_summary", "Operator summary", "Summaries", "One row per operator code",
           "The operator summary as the last update built it.", _summary("operator")),
    Export("company_summary", "Company summary", "Summaries", "One row per company group",
           "The company summary as the last update built it.", _summary("company")),
    Export("target_operators", "Target list: operators", "Target list", "Target × operator code",
           "The operator summary's rows for the target list, in its order.", _targets(0)),
    Export("target_companies", "Target list: companies", "Target list", "Company group",
           "The company groups holding the target list's operators.", _targets(1)),
]
EXPORTS_BY_KEY = {e.key: e for e in EXPORTS}


def _unpacked_size(path):
    """A gzip file's unpacked size, from its last 4 bytes (the size mod 2³², so exact under 4 GB)."""
    with open(path, "rb") as fh:
        fh.seek(-4, os.SEEK_END)
        return int.from_bytes(fh.read(4), "little")


def _data_through():
    with S.get_engine().connect() as conn:
        return conn.execute(select(volumes.c.production_month).order_by(volumes.c.production_month.desc()).limit(1)).scalar()


def _blank(v):
    return v is None or (isinstance(v, float) and pd.isna(v))


def _as_text(v):
    """A value as text; a blank stays blank."""
    if _blank(v):
        return None
    return str(v)


def _write_parquet(df, path):
    """`df` as a Parquet file (pyarrow), written to a temporary name first. A text column that also holds numbers
    (filed labels: BC stages 1, 2, "1INJ") is written as text, as the CSV has it; Parquet needs one type a column."""
    mixed = {}
    for column in df.columns[df.dtypes == object]:
        kinds = {type(v) for v in df[column] if not _blank(v)}
        if len(kinds) > 1:
            mixed[column] = df[column].map(_as_text)
    if mixed:
        df = df.assign(**mixed)
    df.to_parquet(path + ".tmp", index=False)
    os.replace(path + ".tmp", path)


def _parquet(export, df, folder):
    """Write the export's Parquet file when it is a large one; its size, or None. A failed write removes the old file:
    a Parquet older than the CSV beside it is never served."""
    path = os.path.join(folder, f"{export.key}.parquet")
    if export.key not in PARQUET:
        return None
    try:
        _write_parquet(df, path)
    except Exception as e:
        say("exports", f"{export.key}: Parquet failed, CSV only: {e}")
        if os.path.exists(path):
            os.remove(path)
        return None
    return os.path.getsize(path)


def build_exports(folder=None, keys=None):
    """Write every export (or just `keys`) to `folder` (data/exports/latest), then its index. Returns the index."""
    folder = folder or LATEST_DIR
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, MANIFEST)
    index = read_manifest(folder) or {"exports": {}}
    built_at = datetime.now().isoformat(timespec="seconds")
    for export in EXPORTS:
        if keys and export.key not in keys:
            continue
        started = time.time()
        try:
            df = export.build()
        except Exception as e:
            say("exports", f"{export.key}: FAILED, kept the previous file: {e}")
            continue
        if df is None or df.empty:
            # nothing to export now: drop it from the index and remove its old files, so no link serves stale data
            index["exports"].pop(export.key, None)
            for name in (f"{export.key}.csv.gz", f"{export.key}.parquet"):
                if os.path.exists(os.path.join(folder, name)):
                    os.remove(os.path.join(folder, name))
            continue
        target = os.path.join(folder, f"{export.key}.csv.gz")
        df.to_csv(target + ".tmp", index=False, compression={"method": "gzip", "compresslevel": 6})
        os.replace(target + ".tmp", target)
        parquet_bytes = _parquet(export, df, folder)
        index["exports"][export.key] = {
            "title": export.title, "group": export.group, "grain": export.grain, "description": export.description,
            "rows": int(len(df)), "bytes": os.path.getsize(target), "csv_bytes": _unpacked_size(target),
            "built_at": built_at,
            "columns": [{"name": c, "about": export.columns.get(c, COLUMN_DOCS.get(c, ""))} for c in df.columns]}
        if parquet_bytes:
            index["exports"][export.key]["parquet_bytes"] = parquet_bytes
        say("exports", f"{export.key}: built, {len(df):,} rows, {os.path.getsize(target) / 1e6:.1f} MB, "
                       f"{time.time() - started:.0f} s")
    index["built_at"] = built_at
    index["data_through"] = _data_through()
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(index, fh, indent=1)
    os.replace(path + ".tmp", path)
    return index


def read_manifest(folder=None):
    """The exports' index, or None before any build. Exports listed in the order of EXPORTS."""
    path = os.path.join(folder or LATEST_DIR, MANIFEST)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as fh:
        index = json.load(fh)
    order = [e.key for e in EXPORTS]

    def position(item):
        """An export's place in EXPORTS; one no longer listed goes last."""
        key = item[0]
        if key in order:
            return order.index(key)
        return 99
    index["exports"] = dict(sorted(index.get("exports", {}).items(), key=position))
    return index


def export_file(key, folder=None, fmt="csv"):
    """The path of a built export's file (fmt "csv" or "parquet"), or None. Only what the index lists is served: a file
    an older build left behind (an export since emptied or taken off the Parquet list) never is."""
    folder = folder or LATEST_DIR
    entry = (read_manifest(folder) or {"exports": {}})["exports"].get(key)
    if key not in EXPORTS_BY_KEY or entry is None:
        return None
    name = f"{key}.csv.gz"
    if fmt == "parquet":
        if not entry.get("parquet_bytes"):
            return None
        name = f"{key}.parquet"
    path = os.path.join(folder, name)
    if os.path.isfile(path):
        return path
    return None
