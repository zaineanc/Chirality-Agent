import os
from sqlalchemy import inspect, select, func, table
from . import metadata, loads
from .connection import make_engine, database_url, DatabaseSettings, describe
from . import volume_store as VS

# Menu option 9: every table in the database, by layer, with its rows, when it was last updated and what it holds.
# Opens the database without creating anything (make_engine, not db.get_engine) and only reads.

LAYERS = ["Downloaded data", "Silver (cleaned sources)", "Companies", "Conformed (one table per kind)",
          "Gold (built for use)", "Bookkeeping"]

# table: (layer, the loads sources that date it, what it holds)
TABLES = {
    "volumes": ("Downloaded data", ["petrinex_volumetric", "petrinex_volumetric_sk"],
                "Petrinex monthly volumes per operator x activity x product, Alberta and Saskatchewan"),
    "facility_volumes": ("Downloaded data", ["petrinex_facility_volumes", "petrinex_facility_volumes_sk"],
                         "Petrinex monthly volumes per reporting facility x operator x activity x product, AB and SK"),
    "water_movements": ("Downloaded data", ["petrinex_water_movements", "petrinex_water_movements_sk"],
                        "Petrinex water received / delivered per facility and month, with the other facility, AB and SK"),
    "volume_facilities": ("Downloaded data", ["petrinex_facility_volumes", "petrinex_facility_volumes_sk"],
                          "The reporting facilities' type, name and location (from the latest month)"),
    "petrinex_ba": ("Downloaded data", ["petrinex_reference"], "Petrinex Business Associate list (BA codes, status)"),
    "petrinex_facilities": ("Downloaded data", ["petrinex_reference"], "Petrinex Facility ID list (type, status, operator)"),
    "well_licences": ("Downloaded data", ["aer_well_licences"], "AER well licences from ST37 (licensee, status)"),
    "incidents": ("Downloaded data", ["aer_incidents"], "AER FIS incident (release) reports: the Incidents page's log"),
    "inactive_wells": ("Downloaded data", ["aer_inactive_wells"], "AER Inactive Well Licence List (Directive 013)"),
    "ghgrp_emissions": ("Silver (cleaned sources)", ["ghgrp"], "ECCC GHGRP reported emissions per facility-year, Alberta and Saskatchewan"),
    "ghgrp_sources": ("Silver (cleaned sources)", ["ghgrp"], "ECCC GHGRP emissions by source (flaring, venting...)"),
    "federal_grants": ("Silver (cleaned sources)", ["federal_grants"], "Federal grants and contributions to operators"),
    "bc_casings": ("Silver (cleaned sources)", ["bcer"], "BC Energy Regulator casing programs: every string a well ran (liners too)"),
    "aer_frac_disclosures": ("Silver (cleaned sources)", ["aer_frac"],
                             "AER frac disclosures: each well's water (m3) and proppant (t), as reported"),
    "bcer_frac_disclosures": ("Silver (cleaned sources)", ["bcer_frac"],
                              "BCER frac disclosures: water (m3), proppant share and estimated tonnes"),
    "frac_chemicals": ("Silver (cleaned sources)", ["aer_frac", "bcer_frac"],
                       "Frac disclosures' ingredients, AB and BC: purpose, product, supplier, CAS, % of fluid, est. kg"),
    "bc_frac_treatments": ("Silver (cleaned sources)", ["bcer_well_detail"], "BCER frac treatments per stage as filed: fluid, acid, pressures, rate, proppant"),
    "bc_perforations": ("Silver (cleaned sources)", ["bcer_well_detail"], "BCER perforations per stage as filed: charge, shots/m, phasing"),
    "bc_completion_events": ("Silver (cleaned sources)", ["bcer_well_detail"], "BCER completion and workover events as filed: frac, perf, acid, squeezes, plugs"),
    "bc_well_status_history": ("Silver (cleaned sources)", ["bcer_well_detail"], "BCER well status periods as filed"),
    "bc_zone_status_history": ("Silver (cleaned sources)", ["bcer_well_detail"], "BCER completion-event status periods as filed"),
    "bc_aof_tests": ("Silver (cleaned sources)", ["bcer_well_detail"], "BCER absolute open flow tests as filed"),
    "bc_aof_rates": ("Silver (cleaned sources)", ["bcer_well_detail"], "BCER open flow test flow periods as filed"),
    "bc_pressure_surveys": ("Silver (cleaned sources)", ["bcer_well_detail"], "BCER pressure surveys as filed"),
    "bc_dsts": ("Silver (cleaned sources)", ["bcer_well_detail"], "BCER drill stem tests as filed"),
    "bc_pay_zones": ("Silver (cleaned sources)", ["bcer_well_detail"], "BCER pay zones as filed: depths, porosity, saturation"),
    "bc_cores": ("Silver (cleaned sources)", ["bcer_well_detail"], "BCER cores cut as filed"),
    "bc_abandonment_plugs": ("Silver (cleaned sources)", ["bcer_well_detail"], "BCER abandonment plugs as filed"),
    "bc_water_analyses": ("Silver (cleaned sources)", ["bcer_well_detail"], "BCER water analyses as filed: salinity, ions, H2S"),
    "bc_gas_analyses": ("Silver (cleaned sources)", ["bcer_well_detail"], "BCER gas analyses as filed: H2S, CO2, N2, C1-C10"),
    "bc_oil_analyses": ("Silver (cleaned sources)", ["bcer_well_detail"], "BCER oil analyses as filed: density, API, sulphur, BS&W"),
    "bc_logs_run": ("Silver (cleaned sources)", ["bcer_well_detail"], "BCER logs run as filed: type, interval, bottom-hole temperature"),
    "road_nodes": ("Silver (cleaned sources)", ["nrn_roads"], "Road junctions and segment ends (NRN), per province"),
    "road_edges": ("Silver (cleaned sources)", ["nrn_roads"], "Road segments as graph edges: length, paved, class"),
    "water_bodies": ("Silver (cleaned sources)", ["canvec_hydro"],
                     "Permanent lakes and rivers (CanVec 1:250K), simplified outlines and lines"),
    "ab_disposal_wells": ("Silver (cleaned sources)", ["aer_disposal_wells"],
                          "AER active disposal wells: approval, holder, class, production string"),
    "bc_water_permits": ("Silver (cleaned sources)", ["bc_water_permits"],
                         "BC short-term water use permits: proponent, source, approved volumes and dates, location"),
    "aer_frac_water_sources": ("Silver (cleaned sources)", ["aer_frac_water"], "AER frac jobs' water sources as filed: type, location, volume, TDS"),
    "land_sale_parcels": ("Silver (cleaned sources)", ["ab_land_sales", "sk_land_sales", "bc_land_sales"],
                          "Crown P&NG land sales, AB, SK and BC: each parcel's sale, bonus, $/ha, buyer, rights and outline"),
    "mineral_rights": ("Silver (cleaned sources)", ["ab_rights", "sk_rights", "bc_rights"],
                       "Crown mineral rights held today, AB, SK and BC: holders, zones, issue and expiry, outline"),
    "facility_operator_history": ("Silver (cleaned sources)", ["petrinex_operator_history"],
                                  "Petrinex: every facility's operator periods, AB and SK (builds facility_transfers)"),
    "well_infrastructure": ("Silver (cleaned sources)", ["petrinex_well_infrastructure"],
                            "Petrinex well events, AB and SK: status, field, pool, spud date, licensee"),
    "bc_well_production": ("Silver (cleaned sources)", ["bcer"],
                           "BC Energy Regulator production per well completion event x month, from 2022-01"),
    "bc_well_injection": ("Silver (cleaned sources)", ["bcer"],
                          "BC Energy Regulator water/gas injection and disposal per well x month, with scheme type"),
    "bc_codes": ("Silver (cleaned sources)", ["bcer"], "BC Energy Regulator code lists: formation names, scheme types"),
    "bc_well_locations": ("Silver (cleaned sources)", ["bcer"], "BC Energy Regulator well surface coordinates (the map)"),
    "bc_facilities": ("Silver (cleaned sources)", ["bcer"], "BC Energy Regulator facility list, with coordinates"),
    "bc_incidents": ("Silver (cleaned sources)", ["bcer_registers"], "BC Energy Regulator pipeline incidents (map points)"),
    "bc_pipelines": ("Silver (cleaned sources)", ["bcer_registers"], "BC Energy Regulator permitted pipeline routes (map lines)"),
    "bc_dormant_wells": ("Silver (cleaned sources)", ["bcer_registers"],
                         "BC Energy Regulator dormant wells (BC's dormancy rule, not Alberta's inactive list)"),
    "bc_completions": ("Silver (cleaned sources)", ["bcer"],
                       "BC Energy Regulator completion and workover records from 2022 (fracs, perforations...)"),
    "bc_frac_stages": ("Silver (cleaned sources)", ["bcer"], "BC Energy Regulator frac stages, every year, with depths"),
    "bc_well_metrics": ("Silver (cleaned sources)", ["bcer"],
                        "BC wells' drilling, frac and first-year production figures (the drilling and completions benchmark)"),
    "ab_well_locations": ("Silver (cleaned sources)", ["aer_spatial"], "AER ST37 well surface coordinates, per licence (the map)"),
    "ab_facility_locations": ("Silver (cleaned sources)", ["aer_spatial"], "AER ST102 facility points (the map)"),
    "ab_release_locations": ("Silver (cleaned sources)", ["aer_spatial"], "AER FIS release points, per incident number"),
    "ab_pipelines": ("Silver (cleaned sources)", ["aer_spatial"], "AER pipeline segments with routes (map lines)"),
    "sk_well_locations": ("Silver (cleaned sources)", ["sk_energy"],
                          "Saskatchewan well completions' surface coordinates, formation and pool (the map)"),
    "sk_incidents": ("Silver (cleaned sources)", ["sk_energy"], "Saskatchewan oil and gas incidents, with coordinates"),
    "sk_pipelines": ("Silver (cleaned sources)", ["sk_energy"], "Saskatchewan pipelines and flowlines with routes"),
    "well_production": ("Downloaded data", ["petrinex_well_volumes", "petrinex_well_volumes_sk", "conformed"],
                        "Monthly volumes per well, AB and SK from Petrinex, BC copied from bc_well_production"),
    "well_locations": ("Conformed (one table per kind)", ["conformed"], "Every province's wells with a place (the map)"),
    "facility_locations": ("Conformed (one table per kind)", ["conformed"], "Every province's facilities with a place"),
    "pipeline_segments": ("Conformed (one table per kind)", ["conformed"], "Every province's pipeline routes"),
    "inactive_well_events": ("Conformed (one table per kind)", ["conformed"],
                             "BC dormant and Alberta inactive wells (each province's own rule)"),
    "frac_water": ("Conformed (one table per kind)", ["conformed"],
                   "Frac water by source, every province: kind, volume, AB source point and haul km"),
    "business_associates": ("Silver (cleaned sources)", ["petrinex_business_associates"],
                            "Petrinex Business Associate lists, AB and SK: status and official amalgamations"),
    "company_links": ("Companies", ["ghgrp", "federal_grants"], "Published names (GHGRP, grants) linked to BA codes"),
    "companies": ("Companies", ["companies"], "Company groups: parent, subsidiaries, successors"),
    "company_identifiers": ("Companies", ["companies"], "Each company's BA codes, Business Numbers and names"),
    "facility_transfers": ("Gold (built for use)", ["facility_transfers"],
                           "Facilities changing operator, by month x seller x buyer (acquisitions)"),
    "well_transfers": ("Gold (built for use)", ["transfer_assets"],
                       "Wells in facility transfers, one row per move x well event (the Transfers page's Wells)"),
    "transfer_pipelines": ("Gold (built for use)", ["transfer_assets"],
                           "Alberta pipelines at transferred wells' sites, move x site x line (Transfers' Pipelines)"),
    "incident_events": ("Conformed (one table per kind)", ["conformed"],
                        "Every release / incident, all sources: what the report, summaries and Incidents page read"),
    "operator_summary": ("Gold (built for use)", ["operator_summary"], "The dataset: one row per BA code (menu 5)"),
    "company_summary": ("Gold (built for use)", ["company_summary"], "The dataset: one row per company group (menu 5)"),
    "water_routes": ("Gold (built for use)", ["water_routes"],
                     "One row per frac well: road km to its filed water sources and to the nearest known source, nearest lake and river"),
    "target_monthly": ("Gold (built for use)", ["target_monthly"],
                       "Each target's monthly series, month x province (menu 6 / 7 copy it to the export database)"),
    "operator_numbers": ("Gold (built for use)", [], "Our permanent operator_id per BA code (never rebuilt)"),
    "loads": ("Bookkeeping", [], "When each source, month and table was last loaded"),
    "update_runs": ("Bookkeeping", [], "Every Update data run: when, sources changed, failures, its \"what's new\" lines"),
    "update_log": ("Bookkeeping", [], "What each source did in each update: changed, unchanged or failed, rows, new months"),
    "bronze_files": ("Bookkeeping", [], "The latest raw download of each pipeline source (files in data/bronze/)"),
    "quality_checks": ("Bookkeeping", [], "Results of the pipeline's quality checks"),
    "dead_letters": ("Bookkeeping", [], "Rows dropped or rejected by a source or a shared file's contract, with why"),
    "dead_letter_decisions": ("Bookkeeping", [], "Reviewers' decisions on dead letters (dismissed, sent back)"),
    "shared_rows": ("Bookkeeping", [], "Rows of shared files that passed their contract"),
}


def _sqlite_path(engine):
    if engine.url.get_backend_name() == "sqlite":
        return engine.url.database
    return None


def _size(path):
    """Bytes in a file, or in every file under a folder; 0 when it doesn't exist."""
    if os.path.isfile(path):
        return os.path.getsize(path)
    if not os.path.isdir(path):
        return 0
    return sum(os.path.getsize(os.path.join(d, f)) for d, _, files in os.walk(path) for f in files)


def _table_order(name):
    """Sort key for menu 9: the table's layer in LAYERS order (tables backend/db doesn't describe last), then name."""
    if name in TABLES:
        return LAYERS.index(TABLES[name][0]), name
    return 99, name


def table_rows(engine):
    """[(table, layer, rows, updated, purpose)] for every table in the database, plus the backend/db tables it lacks
    (rows None). Tables that backend/db doesn't define come last with layer "Not used by Atlas"."""
    present = set(inspect(engine).get_table_names())
    updated = {}
    with engine.connect() as conn:
        if "loads" in present:
            updated = dict(conn.execute(select(loads.c.source, func.max(loads.c.loaded_at)).group_by(loads.c.source)).all())
        counts = {name: conn.execute(select(func.count()).select_from(table(name))).scalar() for name in sorted(present)}
        # the per-well and per-facility volumes, when they live in Parquet files (volume_store.py), are counted there
        lake = {}
        if VS.store_kind(engine) == "parquet":
            for name in VS.LAKE_TABLES:
                parts = VS.partitions(conn, metadata.tables[name], kind="parquet")
                folder = os.path.join(VS.lake_dir(engine), name)
                lake[name] = (sum(parts.values()), f" (Parquet files: {len(parts)} files, "
                                                   f"{_size(folder) / 1e6:,.1f} MB, {folder})")
                counts[name] = lake[name][0]
    out = []
    for name in sorted(set(metadata.tables) | present, key=_table_order):
        layer, keys, purpose = TABLES.get(name, ("Not used by Atlas", [], "Not defined in backend/db/: left over from "
                                                 "an earlier version, or created by hand"))
        if name in metadata.tables and name not in TABLES:
            layer, purpose = "Bookkeeping", "(no description yet: add one to TABLES in backend/db/catalog.py)"
        dates = [updated[k] for k in keys if updated.get(k)]
        last_loaded = ""
        if dates:
            last_loaded = max(dates)[:16].replace("T", " ")
        if name in lake:
            purpose += lake[name][1]
        out.append((name, layer, counts.get(name), last_loaded, purpose))
    return out


def list_tables(settings=None):
    """Menu option 9: print every table by layer. Changes nothing."""
    s = settings or DatabaseSettings.from_env()
    engine = make_engine(database_url(s), s)
    path = _sqlite_path(engine)
    print(f"Database: {describe(s)}")
    if path and not os.path.isfile(path):
        print("No database yet: run menu option 3 (Update data sources) to build it.")
        return []
    rows = table_rows(engine)
    layer = None
    for name, this_layer, count, updated, purpose in rows:
        if this_layer != layer:
            layer = this_layer
            print(f"\n{layer}")
        if count is None:
            shown = "not created yet"
        else:
            shown = f"{count:,} rows"
        print(f"  {name:<26} {shown:>16}  {updated or '':<16}  {purpose}")
    extra = [r[0] for r in rows if r[1] == "Not used by Atlas"]
    missing = [r[0] for r in rows if r[2] is None]
    summary = f"\n{len(rows) - len(missing)} tables, {sum(r[2] or 0 for r in rows):,} rows."
    if extra:
        summary += f" Not used by Atlas: {', '.join(extra)}."
    if missing:
        summary += f" Not created yet (menu 3 creates them): {', '.join(missing)}."
    print(summary)
    if path:
        print(f"Database file: {_size(path) / 1e6:,.0f} MB ({path})")
    return rows
