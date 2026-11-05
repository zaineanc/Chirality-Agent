import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime
import pandas as pd
from sqlalchemy import select
from ...db import volume_store as VS
from ...db import (volumes, facility_volumes, volume_facilities, facility_operator_history, petrinex_facilities,
                   bc_facilities, well_infrastructure, bc_well_locations, facility_transfers, incident_events, bc_titles,
                   bc_title_owners, company_links, ghgrp_emissions, federal_grants, operator_summary, target_monthly)
from ...core.metrics import VOLUMES, EMISSIONS, BBL_PER_M3, BOE_PER_10E3M3_GAS
from ...core.provinces import code_province
from ..step4_summaries import operator_summary as S
from ..step5_monthly import monthly as M

# The Exports page's files, built ready to download at the end of every update (and by menu 5), so a download only
# streams a file: no query runs when someone clicks. Each export is one table at one grain, keys first, written gzipped to
# data/exports/latest/<key>.csv.gz and served with Content-Encoding: gzip (the browser saves a plain .csv). The index,
# manifest.json, holds each export's title, grain, rows, size, build time and its columns with what each holds (the data
# dictionary the page shows). Built from the stored tables only, read-only; one failing export doesn't stop the others.
# Like the rest of gold, this module must not import backend.documents (it would load the embedding model).

LATEST_DIR = os.path.join(S.EXPORT_DIR, "latest")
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


def bc_land_holdings():
    """Active BC petroleum and natural gas titles × holder: each holder's share and net hectares."""
    t, l = bc_titles.c, company_links.c
    with S.get_engine().connect() as conn:
        titles = pd.read_sql(select(t.title_id, t.title_type, t.issue_date, t.initial_expiry_date, t.area_ha,
                                    t.bonus_paid).where(t.status == "A"), conn)
        owners = pd.read_sql(select(bc_title_owners), conn)
        links = pd.read_sql(select(l.published_name, l.ba_code).where(l.source == "bc_tenure"), conn)
        keys = _keys(conn)
    if titles.empty:
        return None
    df = titles.merge(owners, on="title_id")
    df["ba_code"] = df.client_name.map(dict(zip(links.published_name, links.ba_code)))
    df["net_ha"] = (df.area_ha * df.share / 100).round(2)
    df = _with_ids(df, "ba_code", keys)
    return df.rename(columns={"initial_expiry_date": "first_term_ends", "client_name": "holder_name",
                              "client_code": "holder_code", "area_ha": "title_area_ha", "share": "share_pct"})[
        ["title_id", "title_type", "issue_date", "first_term_ends", "title_area_ha", "bonus_paid", "holder_code",
         "holder_name", "share_pct", "net_ha", "ba_code", "operator_id", "group_id"]].sort_values(["title_id", "holder_code"])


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
    return lambda: S.stored_summary(kind) if S.summary_record(kind) else None


def _targets(which):
    def build():
        from ...core.targets import load_target_operators
        targets = load_target_operators()
        return S.target_summaries(targets)[which] if targets else None
    return build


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
    Export("bc_land_holdings", "BC land holdings", "Registers", "Active title × holder",
           "Every active BC petroleum and natural gas title with each holder's share and net hectares.", bc_land_holdings,
           {"title_id": "Title number", "first_term_ends": "End of the title's first term",
            "title_area_ha": "Title's area, hectares", "share_pct": "Holder's share, %",
            "net_ha": "Title area × share", "ba_code": "Holder's operator code (exact name match; blank when unlinked)"}),
    Export("incidents", "Incidents", "Registers", "One row per incident",
           "AER releases (Alberta) and BC pipeline incidents, as on the Incidents page.", incidents,
           {"source": "aer or bcer", "volume_unit": "m3 or 103m3: never add the two together"}),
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
            print(f"[exports] {export.key} failed, keeping the previous file: {e}")
            continue
        if df is None or df.empty:
            index["exports"].pop(export.key, None)
            continue
        target = os.path.join(folder, f"{export.key}.csv.gz")
        df.to_csv(target + ".tmp", index=False, compression={"method": "gzip", "compresslevel": 6})
        os.replace(target + ".tmp", target)
        index["exports"][export.key] = {
            "title": export.title, "group": export.group, "grain": export.grain, "description": export.description,
            "rows": int(len(df)), "bytes": os.path.getsize(target), "csv_bytes": _unpacked_size(target),
            "built_at": built_at,
            "columns": [{"name": c, "about": export.columns.get(c, COLUMN_DOCS.get(c, ""))} for c in df.columns]}
        print(f"[exports] {export.key}: {len(df):,} rows, {os.path.getsize(target) / 1e6:.1f} MB in {time.time() - started:.0f} s")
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
    index["exports"] = dict(sorted(index.get("exports", {}).items(), key=lambda kv: order.index(kv[0]) if kv[0] in order else 99))
    return index


def export_file(key, folder=None):
    """The path of a built export's file, or None."""
    path = os.path.join(folder or LATEST_DIR, f"{key}.csv.gz")
    return path if key in EXPORTS_BY_KEY and os.path.isfile(path) else None
