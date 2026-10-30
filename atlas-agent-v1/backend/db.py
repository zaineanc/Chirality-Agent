from functools import lru_cache
from sqlalchemy import MetaData, Table, Column, String, Float, Integer, Index, Text, PrimaryKeyConstraint, inspect, text
from .db_connection import make_engine

# The structured data store. Tables are defined here once; new sources (e.g. AER wells, incidents) add theirs.
# Only portable SQL is used, so the same code runs on SQLite locally or on SQL Server / Azure SQL (db_connection.py).

metadata = MetaData()

# Petrinex volumetric totals: one row per production month × operator × activity × product
volumes = Table(
    "volumes", metadata,
    Column("production_month", String(7), nullable=False),  # "2026-08"
    Column("operator_ba_id", String(10), nullable=False),
    Column("operator_name", String(200)),
    Column("activity_id", String(20), nullable=False),      # PROD, INJ, DISP, VENT...
    Column("product_id", String(20), nullable=False),       # OIL, GAS, WATER, STEAM...
    Column("volume", Float),
    Column("province", String(2), nullable=False, server_default="AB"),  # AB, SK or BC (SK added 2026-10-02)
    PrimaryKeyConstraint("province", "production_month", "operator_ba_id", "activity_id", "product_id"),
    Index("ix_volumes_operator", "operator_ba_id"),
    Index("ix_volumes_month", "production_month"),
)

# Petrinex reference lists (backend/pipeline/sources/petrinex_reference.py), parsed from the same PDF rows as the
# vector DB. `row_text` is the whole table row with wrapped lines joined, as the report quotes it.
petrinex_ba = Table(
    "petrinex_ba", metadata,
    Column("position", Integer, nullable=False),        # row order in the Petrinex list
    Column("ba_code", String(10), nullable=False),
    Column("row_text", String(400), nullable=False),  # code, name, status, dates, phone
    Column("page", Integer),
    PrimaryKeyConstraint("position"),  # a few BA codes appear twice in the list, so the row's place is the key
    Index("ix_petrinex_ba_code", "ba_code"),
)

petrinex_facilities = Table(
    "petrinex_facilities", metadata,
    Column("position", Integer, nullable=False),        # row order in the Petrinex list
    Column("facility_code", String(11), nullable=False),  # "ABIF0007067"
    Column("facility_type", String(2)),                   # IF, WS, BT... (characters 3-4 of the code)
    Column("status", String(30)),                         # ACTIVE, SUSPENDED...
    Column("operator_ba", String(10)),                    # the row's trailing Operator ID
    Column("row_text", String(400), nullable=False),
    Column("page", Integer),
    PrimaryKeyConstraint("facility_code"),
    Index("ix_petrinex_facilities_code", "facility_code"),
)

# AER snapshots (backend/pipeline/sources/aer.py). Each is replaced whole on update; operators are keyed by BA code,
# the same code Petrinex uses.
well_licences = Table(
    "well_licences", metadata,
    Column("licence_number", String(20), nullable=False),
    Column("ba_code", String(10), nullable=False),
    Column("licence_status", String(40)),        # Issued, Amended, Suspension, Abandoned, RecCertified...
    Column("licence_status_date", String(10)),   # "2015-01-30"
    PrimaryKeyConstraint("licence_number"),
    Index("ix_well_licences_ba", "ba_code"),
)

incidents = Table(
    "incidents", metadata,
    Column("incident_number", String(20), nullable=False),
    Column("incident_date", String(10)),
    Column("incident_type", String(40)),
    Column("source", String(60)),                # "Multiphase Pipeline", "Oil Well"...
    Column("cause_category", String(60)),
    Column("cause_type", String(60)),
    Column("failure_type", String(60)),          # "Corrosion Internal"...
    Column("ba_code", String(10), nullable=False),  # licensee at the time of the incident
    Column("licensee_name", String(200)),
    Column("substance", String(60)),             # the first substance released
    Column("volume_released", Float),
    Column("volume_unit", String(20)),           # m3 or 103m3: never add the two together
    # The Incidents page's log (added 2026-10-19), as AER publishes it
    Column("volume_recovered", Float),           # of the first substance, in volume_unit
    Column("other_substances", String(300)),     # 2nd-4th substances: "Fresh Water 26.6 m3 (26.6 recovered); ..."
    Column("location", String(20)),              # "06-28-001-06W4" (LSD-section-township-range W meridian)
    Column("licence_number", String(20)),
    Column("licence_type", String(40)),          # Pipeline / Well / Facility Licence
    Column("field_centre", String(40)),          # AER field centre, e.g. "Bonnyville"
    Column("jurisdiction", String(60)),
    Column("notification_date", String(10)),
    Column("complete_date", String(10)),
    Column("cleanup_date", String(10)),
    Column("injuries", Integer),
    Column("fatalities", Integer),
    Column("release_offsite", String(10)),       # Yes / No
    Column("sensitive_area", String(10)),
    Column("public_affected", String(80)),
    Column("environment_affected", String(60)),
    Column("wildlife_affected", String(80)),
    Column("area_affected", String(80)),
    PrimaryKeyConstraint("incident_number"),
    Index("ix_incidents_ba", "ba_code"),
)

inactive_wells = Table(
    "inactive_wells", metadata,
    Column("licence_number", String(20), nullable=False),
    Column("ba_code", String(10), nullable=False),
    Column("uwi", String(30)),
    Column("licence_status", String(40)),
    Column("inactive_date", String(10)),         # Directive 13 inactive status date
    Column("aer_risk_class", String(20)),
    Column("compliance_status", String(30)),     # Compliant, Non Compliant
    PrimaryKeyConstraint("licence_number"),
    Index("ix_inactive_wells_ba", "ba_code"),
)

# Conformed (backend/pipeline/conformed.py): one table per kind of data, rebuilt from each source's own table after the
# sources and company groups load (before gold). Readers use these, so none branches by province or source; columns
# only one source has stay in its own table (AER's `incidents`). `source` = the dataset ("aer", ...).
incident_events = Table(
    "incident_events", metadata,
    Column("source", String(20), primary_key=True),
    Column("incident_id", String(30), primary_key=True),   # AER incident number
    Column("province", String(2), nullable=False),
    Column("date", String(10)),
    Column("operator_ba", String(10)),                     # the licensee's BA code (None: a name not linked to one)
    Column("operator_name", String(200)),
    Column("site_type", String(60)),                       # AER "source": "Multiphase Pipeline", "Oil Well"...
    Column("cause_category", String(60)),
    Column("cause", String(400)),                          # AER cause type
    Column("failure_type", String(60)),
    Column("substance", String(60)),                       # the first substance released
    Column("volume_released", Float),
    Column("volume_unit", String(20)),                     # m3 or 103m3: never add the two together
    Column("latitude", Float),
    Column("longitude", Float),
    Column("location", String(30)),
    Index("ix_incident_events_operator", "operator_ba"),
)

# The operator dataset (backend/operator_summary.py): one row per operator, with totals computed from the tables
# above. Rebuilt whole at the end of every update; menu option 5 exports it to CSV.
operator_summary = Table(
    "operator_summary", metadata,
    Column("operator_id", Integer),              # our number for the operator: 1, 2, 3... (operator_numbers)
    Column("ba_code", String(10), primary_key=True),
    Column("operator_name", String(200)),        # the name it last reported volumes under
    Column("province", String(2)),               # AB, SK or BC: each province's Petrinex registry has its own codes
    Column("ba_status", String(40)),             # Petrinex BA list: ACTIVE, AMALGAMATED, STRUCK... (Alberta codes)
    Column("ba_status_date", String(10)),
    # Company groups (pipeline/company_ids.py): only links confirmed in reference/company_review.csv
    Column("group_id", Integer),                 # the operator_id of the group's top parent (its own if none)
    Column("group_name", String(300)),
    Column("parent_ba_code", String(10)),        # the direct parent's BA code
    Column("relation", String(20)),              # to the parent: subsidiary, successor or same company (an SK code)
    Column("first_month", String(7)),            # first and last month in the Petrinex volumetric data
    Column("last_month", String(7)),
    Column("last_production_month", String(7)),  # last month with oil, gas or condensate produced
    Column("period_start", String(7)),           # the 12 months the volume columns cover
    Column("period_end", String(7)),
    # Petrinex volumes over the period
    Column("oil_m3", Float),
    Column("gas_e3m3", Float),                   # 10³m³
    Column("condensate_m3", Float),
    Column("water_produced_m3", Float),
    Column("source_water_m3", Float),
    Column("water_injected_m3", Float),
    Column("steam_injected_m3", Float),
    Column("boe_per_day", Float),                # oil + condensate + gas (6 Mcf = 1 boe), per day of the period
    Column("liquids_share", Float),              # oil + condensate share of boe, 0–1
    Column("water_oil_ratio", Float),            # water produced ÷ oil
    Column("oil_change", Float),                 # vs. the 12 months before, e.g. -0.12 = -12%
    Column("gas_change", Float),
    Column("oil_prior_m3", Float),               # the 12 months before the period (for group changes)
    Column("gas_prior_e3m3", Float),
    Column("flared_e3m3", Float),
    Column("vented_e3m3", Float),
    Column("fuel_e3m3", Float),
    Column("flared_vented_share", Float),        # (flared + vented) ÷ gas produced
    # Petrinex Facility IDs list, by the facility's Operator ID
    Column("facilities", Integer),
    Column("facilities_active", Integer),
    Column("active_batteries", Integer),
    Column("active_gas_plants", Integer),
    Column("active_gathering_systems", Integer),
    Column("active_compressor_stations", Integer),
    Column("active_injection_disposal", Integer),
    Column("active_water_source", Integer),
    Column("water_facilities", Integer),         # injection/disposal + water source, any status
    # AER Well Licence List, by licence status
    Column("well_licences", Integer),
    Column("licences_issued", Integer),
    Column("licences_amended", Integer),
    Column("licences_re_entered", Integer),
    Column("licences_suspension", Integer),
    Column("licences_abandoned", Integer),
    Column("licences_rec_certified", Integer),
    Column("licences_rec_exempt", Integer),
    Column("licences_cancelled", Integer),
    Column("new_licences_12m", Integer),         # still at Issued, status date in the last 12 months
    # AER FIS release incidents and Directive 013 inactive wells
    Column("incidents", Integer),
    Column("incidents_5y", Integer),
    Column("incidents_12m", Integer),
    Column("top_failure_type_5y", String(60)),
    Column("top_cause_type_5y", String(60)),
    Column("inactive_wells", Integer),
    Column("inactive_non_compliant", Integer),
    # ECCC GHGRP (reported emissions of Alberta facilities over the reporting threshold), latest year
    Column("ghgrp_year", Integer),
    Column("ghgrp_facilities", Integer),
    Column("ghgrp_co2e_t", Float),               # total, tonnes CO2e (excluding CO2 from biomass)
    Column("ghgrp_co2e_change", Float),          # vs. the year before, e.g. -0.05 = -5%
    Column("ghgrp_prior_co2e_t", Float),         # the year before
    Column("ghgrp_ch4_co2e_t", Float),           # methane, tonnes CO2e
    Column("ghgrp_flaring_co2e_t", Float),       # by source (reported from 2022)
    Column("ghgrp_venting_co2e_t", Float),
    Column("ghgrp_fugitive_co2e_t", Float),
    # Federal grants and contributions (excluding employment programs such as Canada Summer Jobs)
    Column("grants", Integer),
    Column("grants_value", Float),               # Canadian dollars, latest amendment of each agreement
    Column("grants_latest_start", String(10)),
    # Petrinex Facility Operator History: facilities that changed operator (gold facility_transfers; internal moves
    # within a confirmed company group left out)
    Column("facilities_acquired_12m", Integer),
    Column("facilities_divested_12m", Integer),
    Column("deals_bought_36m", Integer),         # moves of 10+ facilities from one operator in one month
    Column("deals_sold_36m", Integer),
    Column("last_deal_month", String(7)),
    # Petrinex Well Infrastructure: well events licensed to the code, by current status (FLOW/PUMP/GASLFT = producing)
    Column("wells_producing", Integer),
    Column("wells_thermal_active", Integer),     # active SAGD / cyclic-steam wells (producers and steam injectors)
    Column("wells_injection_active", Integer),   # active injection, disposal, water source and storage wells
    Column("wells_suspended", Integer),
    Column("wells_abandoned", Integer),          # abandoned wells and abandoned zones
    Column("wells_spudded_12m", Integer),        # wellbores whose drilling started in the last 12 months
    Column("wells_horizontal_spudded_12m", Integer),
    Column("built_at", String(19), nullable=False),
)

# Our own simple operator numbers: 1, 2, 3... Each BA code gets one the first time it appears (the first ones A–Z by
# name) and keeps it; new operators get the next number and numbers are never reused, so an ID in an old export
# still means the same operator. Never rebuilt (unlike the gold tables).
operator_numbers = Table(
    "operator_numbers", metadata,
    Column("ba_code", String(10), primary_key=True),
    Column("operator_id", Integer, nullable=False, unique=True),
    Column("assigned_at", String(19), nullable=False),
)

# One row per company group (gold, built with operator_summary): the group's BA codes added up. Sums for counts
# and volumes; shares, ratios and changes recalculated from the sums, never averaged. A successor's history counts
# under its buyer for the whole period (pro forma), so group totals can include months before a merger.
_COMPANY_IDENTITY = {"operator_id", "ba_code", "operator_name", "province", "ba_status", "ba_status_date", "group_id",
                     "group_name", "parent_ba_code", "relation", "built_at"}
company_summary = Table(
    "company_summary", metadata,
    Column("group_id", Integer, primary_key=True),  # the operator_id of the group's top parent
    Column("group_name", String(300)),
    Column("main_ba_code", String(10)),           # the group's own BA code
    Column("ba_status", String(40)),              # of the group's own BA code
    Column("members", Integer),                   # BA codes in the group (from the Petrinex volumetric data)
    Column("member_ba_codes", String(2000)),      # "0054; 0Y8H"
    Column("provinces", String(20)),              # "AB", "SK", "BC" or "AB; SK; BC": where the group produced in the period
    Column("boe_per_day_ab", Float),              # the group's production by province (boe_per_day = both)
    Column("boe_per_day_sk", Float),
    Column("boe_per_day_bc", Float),
    *[Column(c.name, c.type) for c in operator_summary.columns if c.name not in _COMPANY_IDENTITY],
    Column("built_at", String(19), nullable=False),
)

# Each target's monthly series (gold, backend/pipeline/gold/monthly.py), rebuilt at the end of every update for the
# target list at that time; menu 8/9 copy this table to an external database. One row per target × month ×
# province ("All", "AB", "SK", "BC"). Volumes as in VOLUME_METRICS / EMISSION_METRICS; releases are Alberta only (NULL on SK, BC).
target_monthly = Table(
    "target_monthly", metadata,
    Column("target_name", String(200), primary_key=True),
    Column("month", String(7), primary_key=True),       # YYYY-MM
    Column("province", String(3), primary_key=True),
    Column("year", Integer, nullable=False),
    Column("group_name", String(400)),
    Column("ba_codes", String(1000)),
    Column("days", Integer, nullable=False),
    *[Column(name, Float) for name in ("oil_m3", "gas_e3m3", "condensate_m3", "water_produced_m3", "source_water_m3",
                                       "water_injected_m3", "steam_injected_m3", "flared_e3m3", "vented_e3m3",
                                       "fuel_e3m3", "boe_per_day", "liquids_share", "water_oil_ratio",
                                       "flared_vented_share")],
    *[Column(name, Integer) for name in ("wells_spudded", "facilities_acquired", "facilities_divested", "releases")],
    Column("built_at", String(19), nullable=False),
)

# ── Medallion pipeline (backend/pipeline/) ──────────────────────────────────────────────────────────────────
# Bronze: every file as downloaded is kept on disk (data/bronze/<source>/), the latest copy of each; this table
# records them. Silver: one cleaned table per source (below). Gold: tables for use (operator_summary above).
bronze_files = Table(
    "bronze_files", metadata,
    Column("source", String(50), primary_key=True),
    Column("name", String(200), primary_key=True),   # file name under data/bronze/<source>/
    Column("url", String(500)),
    Column("fingerprint", String(64), nullable=False),  # SHA-256 of the content
    Column("bytes", Integer, nullable=False),
    Column("fetched_at", String(19), nullable=False),   # when this content was downloaded
    Column("checked_at", String(19), nullable=False),   # when the source was last checked (unchanged or not)
)

# The result of every quality check on every silver build, so each update's data quality can be looked up
quality_checks = Table(
    "quality_checks", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),  # a generated key (a check can repeat within a second)
    Column("run_at", String(19), nullable=False),
    Column("source", String(50), nullable=False),
    Column("check_name", String(100), nullable=False),
    Column("status", String(4), nullable=False),     # pass, warn, fail (fail keeps the previous silver data)
    Column("value", String(100)),
    Column("detail", String(300)),
    Index("ix_quality_checks_source", "source", "run_at"),
)

# Company names as each name-keyed source publishes them, linked to a BA code where a rule finds one. The
# seed of the companies table (roadmap step 2); only exact rules, never guesses.
company_links = Table(
    "company_links", metadata,
    # a generated key: one published name can have several rows (with and without a business number)
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("source", String(50), nullable=False),
    Column("published_name", String(300), nullable=False),
    Column("business_number", String(9)),            # CRA BN, 9 digits, where the source has one
    Column("ba_code", String(10)),                   # None: no rule found a BA code
    Column("method", String(30)),                    # "name", "business number"
    Index("ix_company_links_ba", "ba_code"),
)

# Companies (backend/pipeline/companies.py): our own company ID, so one company can have several BA codes, names and
# Business Numbers, and a parent (a subsidiary, or the buyer of a merged company). Rebuilt on every update from the
# data plus the hand-checked links in reference/company_review.csv (only rows marked "confirmed" are applied).
companies = Table(
    "companies", metadata,
    Column("company_id", String(20), primary_key=True),   # "CO-" + its main BA code, stable across rebuilds
    Column("name", String(300), nullable=False),
    Column("main_ba_code", String(10)),
    Column("parent_company_id", String(20)),              # direct parent (confirmed links only), or None
    Column("group_company_id", String(20), nullable=False),  # top of the parent chain; itself if no parent
    Column("relation", String(20)),                       # to the parent: subsidiary or successor
    Column("since", String(10)),                          # a successor's merger date, where known
)

company_identifiers = Table(
    "company_identifiers", metadata,
    Column("company_id", String(20), nullable=False),
    Column("id_type", String(20), nullable=False),        # ba_code, business_number, name
    Column("value", String(300), nullable=False),
    Column("source", String(50), nullable=False),         # petrinex, ghgrp, federal_grants, review
    Column("method", String(30)),                         # self, name, business number, confirmed
    PrimaryKeyConstraint("company_id", "id_type", "value", "source"),
    Index("ix_company_identifiers_value", "id_type", "value"),
    Index("ix_company_identifiers_company", "company_id"),
)

# Silver: ECCC Greenhouse Gas Reporting Program, Alberta and Saskatchewan facilities (pipeline/sources/ghgrp.py)
ghgrp_emissions = Table(
    "ghgrp_emissions", metadata,
    Column("ghgrp_id", String(20), nullable=False),
    Column("year", Integer, nullable=False),
    Column("province", String(2), nullable=False),           # AB, SK or BC
    Column("facility_name", String(300)),
    Column("city", String(100)),
    Column("latitude", Float),
    Column("longitude", Float),
    Column("npri_id", String(20)),
    Column("naics_code", String(10)),
    Column("naics_description", String(200)),
    Column("company_legal_name", String(300)),
    Column("company_trade_name", String(300)),
    Column("business_number", String(9)),
    Column("co2_t", Float),
    Column("ch4_t", Float),
    Column("ch4_co2e_t", Float),
    Column("n2o_co2e_t", Float),
    Column("total_co2e_t", Float),                   # excluding CO2 from biomass, as ECCC reports it
    PrimaryKeyConstraint("ghgrp_id", "year"),
    Index("ix_ghgrp_emissions_company", "company_legal_name"),
)

ghgrp_sources = Table(
    "ghgrp_sources", metadata,
    Column("ghgrp_id", String(20), nullable=False),
    Column("year", Integer, nullable=False),
    Column("source", String(40), nullable=False),    # Flaring, Venting, Fugitive, Stationary combustion...
    Column("ch4_co2e_t", Float),
    Column("total_co2e_t", Float),
    PrimaryKeyConstraint("ghgrp_id", "year", "source"),
    Index("ix_ghgrp_sources_facility", "ghgrp_id", "year"),
)

# AER in-situ performance presentations (pipeline/sources/aer_insitu.py): one row per deck, linked to the BA code
# that holds its scheme approval. Their text is in the vector DB (data/vector_db/aer_insitu_*), not here.
insitu_presentations = Table(
    "insitu_presentations", metadata,
    Column("file_name", String(200), primary_key=True),          # normalized file name, e.g. 2025-suncor-firebag-8870.pdf
    Column("url", String(500), nullable=False),
    Column("year", String(4)),
    Column("approval", String(10)),                         # AER scheme approval number (without the amendment letter)
    Column("scheme", String(100)),
    Column("holder_ba", String(10)),                        # the approval's current holder (or the presenter in the name)
    Column("holder_name", String(300)),
    Column("linked_by", String(30)),                        # "AER approval list" or "file name"
    Column("pages", Integer),
    Column("chars", Integer),
    Column("retrieved_at", String(10)),
    Index("ix_insitu_presentations_holder", "holder_ba"),
)

# Silver: Petrinex Well Infrastructure (pipeline/sources/petrinex_well_infrastructure.py): every Alberta and
# Saskatchewan well event (BC's come from bcer.py)
# (one completed zone of a wellbore; a wellbore drilled again or recompleted has several) with its current status,
# licensee, field and pool, as published nightly. Only the columns Atlas uses are kept.
well_infrastructure = Table(
    "well_infrastructure", metadata,
    Column("well_id", String(20), primary_key=True),       # e.g. ABWI100010106603W400 (last digit = event sequence)
    Column("province", String(2), nullable=False),         # AB, SK or BC (SK well IDs start SKWI, BC ones BCWI)
    Column("licence_number", String(10)),
    Column("licensee_ba", String(10)),                     # the current licensee's BA code: wells are counted by it
    Column("linked_facility_id", String(20)),              # the reporting facility (first link, if several)
    Column("facility_operator_ba", String(10)),
    Column("field_code", String(12)),
    Column("field_name", String(60)),                      # Alberta only (empty in Saskatchewan's file)
    Column("area_name", String(60)),                       # oil sands areas only (Athabasca, Cold Lake, Peace River)
    Column("pool_code", String(12)),
    Column("pool_name", String(60)),                       # masked for confidential wells
    Column("status_fluid", String(12)),                    # GAS, CR-OIL, CR-BIT...
    Column("status_mode", String(12)),                     # AB: FLOW, PUMP, GASLFT, SUSP, ABAN...; SK: ACTIVE, SUSP...
    Column("status_type", String(12)),                     # INJ, SAGD, DISP...; SK: PROD, PROD/INJ, INJ...
    Column("status_structure", String(12)),                # COMMIN (commingled)...
    Column("status_date", String(10)),
    Column("spud_date", String(10)),
    Column("drill_direction", String(20)),                 # HORIZONTAL, VERTICAL, DIRECTIONAL, SLANT
    Column("licence_status", String(20)),
    Column("orphan", String(1)),                           # Y = licence designated to the Orphan Well Association
    Index("ix_well_infrastructure_licensee", "licensee_ba"),
)

# Silver: BC Energy Regulator production (pipeline/sources/bcer.py), from 2022-01: one row per well completion event x
# month. BC-only, so replaced whole; the file has no operator, `operator_ba` is the well's CURRENT operator (pro forma).
bc_well_production = Table(
    "bc_well_production", metadata,
    Column("wa_num", String(10), primary_key=True),
    Column("event", String(4), primary_key=True),          # completion event sequence ("00")
    Column("month", String(7), primary_key=True),          # "2026-08"
    Column("uwi", String(20)),
    Column("area_code", String(10)),
    Column("formation_code", String(10)),
    Column("pool_seq", String(20)),
    Column("gas_e3m3", Float),
    Column("oil_m3", Float),
    Column("cond_m3", Float),
    Column("water_m3", Float),
    Column("days", Float),
    Column("operator_ba", String(10)),
)

# Silver: BC Energy Regulator injection and disposal (pipeline/sources/bcer.py: wtr_inj, gas_inj, water_gas_disposal), from
# 2022-01: one row per well completion event x month x kind. Water in m³, gas in 10³m³; `project_type` is the BCER scheme
# type (bc_codes table PROJ) of the injection's project, none for disposal; `operator_ba` = the well's current operator.
bc_well_injection = Table(
    "bc_well_injection", metadata,
    Column("wa_num", String(10), primary_key=True),
    Column("event", String(4), primary_key=True),
    Column("month", String(7), primary_key=True),
    Column("kind", String(16), primary_key=True),          # water_injection, water_disposal, gas_injection, gas_disposal
    Column("volume", Float),
    Column("formation_code", String(8)),
    Column("project_code", String(4)),
    Column("project_type", String(8)),                     # PMWF, PMGI, EOR, AGD, ... (bc_codes PROJ)
    Column("operator_ba", String(10)),
)

# Silver: BC Energy Regulator completion and workover records (compl_wo.csv) from 2022: one row per record
# (`work_key` = Compltn_workover_key); `activity` = FRAC, PERF, ACID, ... (bc_codes CSUB); the well's current operator
bc_completions = Table(
    "bc_completions", metadata,
    Column("work_key", String(12), primary_key=True),
    Column("wa_num", String(10)),
    Column("event", String(4)),
    Column("date", String(10)),                            # "2025-03-10"
    Column("activity", String(8)),
    Column("formation_code", String(8)),
    Column("operator_ba", String(10)),
)

# Silver: BC Energy Regulator code lists (codes.csv): formation names (table FORT), scheme types (PROJ) and the rest
bc_codes = Table(
    "bc_codes", metadata,
    Column("table_id", String(8), primary_key=True),
    Column("code", String(10), primary_key=True),
    Column("description", String(80)),
)

# Silver: BC Energy Regulator well surface coordinates (wells.csv, NAD83), one row per well, for the map.
# `surface_location` = geo.normalize_location of BCER's text ("D-080-H/092-G-03", "16-12-084-14"): facilities at the
# same location take the well's coordinates.
bc_well_locations = Table(
    "bc_well_locations", metadata,
    Column("wa_num", String(10), primary_key=True),        # "00001", as well_infrastructure.licence_number
    Column("well_name", String(100)),
    Column("surface_location", String(40)),
    Column("latitude", Float),
    Column("longitude", Float),                            # west negative
    Index("ix_bc_well_locations_location", "surface_location"),
)

# Silver: BC Energy Regulator facility list (facindex.csv), one row per facility, every status (12,000+ "Cancelled" are
# permits never built: counts and the map leave them out). Coordinates: a well's at the same surface location, else the
# NTS unit's centre, else the mean of wells in the DLS section / township (`location_precision` says which).
bc_facilities = Table(
    "bc_facilities", metadata,
    Column("facility_id", String(12), primary_key=True),   # "BC00000001"
    Column("facility_name", String(150)),
    Column("facility_type", String(60)),                   # BCER's text: "Battery Site", "Gas Processing Plant"...
    Column("class_code", String(4)),
    Column("operator_ba", String(10)),
    Column("status", String(30)),                          # Active, Cancelled, Removed, Suspended, Inactive...
    Column("location", String(40)),                        # geo.normalize_location of BCER's text
    Column("ops_effective", String(10)),
    Column("ops_terminated", String(10)),
    Column("compressor_kw", Float),
    Column("latitude", Float),
    Column("longitude", Float),
    Column("location_precision", String(12)),              # well site, NTS unit, section, township (None: not placed)
    Index("ix_bc_facilities_operator", "operator_ba"),
)

# Silver: BC Energy Regulator pipeline incidents (pipeline/sources/bcer_registers.py: the "Incidents in BC" map service,
# pipelines only), one row per incident; the permit holder is a name (company_links source bcer_registers)
bc_incidents = Table(
    "bc_incidents", metadata,
    Column("incident_id", String(20), primary_key=True),   # "005731106-001"
    Column("date", String(10)),
    Column("site_type", String(60)),
    Column("permit_holder", String(150)),
    Column("spill", String(3)),                            # Yes / No
    Column("product", String(60)),
    Column("volume_m3", Float),
    Column("volume_status", String(40)),
    Column("cause", String(60)),
    Column("cause_description", String(1000)),
    Column("latitude", Float),
    Column("longitude", Float),
)

# Silver: BC Energy Regulator permitted pipeline segments (bcer_registers: the PASR pipeline segment layer, routes recorded
# since 2016-07-11, which include older pipelines; Open Government Licence - BC). One row per project x segment; `paths`
# = the route as JSON [[[lon, lat], ...], ...] in degrees, simplified on the server to ~5 m for the map
bc_pipelines = Table(
    "bc_pipelines", metadata,
    Column("segment_id", String(20), primary_key=True),   # "000000027-1" (project number - segment number)
    Column("project_number", String(12)),
    Column("segment_number", Integer),
    Column("line_type", String(40)),                       # Gathering, Transmission, Fuel Gas, Flow, Distribution...
    Column("status", String(30)),                          # Active, New, Abandoned, Deactivated, Removed...
    Column("length_m", Float),                             # BCER's physical pipe length
    Column("approval_date", String(10)),
    Column("cancel_date", String(10)),
    Column("operator_name", String(150)),                  # the permit holder (company_links source bcer_registers)
    Column("authority", String(10)),                       # ERAA (BC) or CER (federal)
    Column("paths", Text),
)

# Silver: BC Crown petroleum and natural gas titles (bc_tenure: the Provincial Oil and Gas Tenure Registry Extract, Open
# Government Licence - BC, monthly): one row per title, active and cancelled
bc_titles = Table(
    "bc_titles", metadata,
    Column("title_id", Integer, primary_key=True),          # the title number
    Column("title_type", String(8)),                        # PNG lease, NG, DL (drilling licence), PD, GP...
    Column("status", String(2)),                            # A active, C cancelled
    Column("origin_type", String(4)),
    Column("origin_number", String(12)),
    Column("issue_date", String(10)),
    Column("effective_date", String(10)),
    Column("term", Integer),                                # years
    Column("initial_expiry_date", String(10)),
    Column("expiry_date", String(10)),
    Column("area_ha", Float),
    Column("bonus_paid", Float),                            # $ paid at the Crown sale
    Column("dollar_per_ha", Float),
)

# Silver: each title's holders and their share (bc_tenure); the holder is a client (company) name, linked to a BA code by
# exact name (company_links source bc_tenure)
bc_title_owners = Table(
    "bc_title_owners", metadata,
    Column("title_id", Integer, primary_key=True),
    Column("client_code", String(20), primary_key=True),
    Column("client_name", String(150)),
    Column("share", Float),                                 # percent
)

# Silver: each title tract's location as the registry gives it (bc_tenure): NTS block + units or DLS township + sections
bc_title_tracts = Table(
    "bc_title_tracts", metadata,
    Column("title_id", Integer, primary_key=True),
    Column("tract_number", Integer, primary_key=True),
    Column("row_number", Integer, primary_key=True),        # the location's place among the tract's rows
    Column("land_system", String(4)),                       # NTS or TWP
    Column("high_desc", String(12)),                        # "094H11G" (NTS block) or "08317" (township 83 range 17)
    Column("low_desc", String(200)),                        # the units or sections: "71-74 81-84"
)

# Silver: the rights each tract grants (bc_tenure): zones and formations, included or excluded
bc_title_rights = Table(
    "bc_title_rights", metadata,
    Column("title_id", Integer, primary_key=True),
    Column("tract_number", Integer, primary_key=True),
    Column("right_order", Integer, primary_key=True),
    Column("include", String(1)),                           # I include, E exclude
    Column("right_code", String(8)),                        # PNG, NG, PET...
    Column("zone_code", String(12)),
    Column("description", String(300)),                     # "BASAL MONTNEY LAG-BELLOY-TAYLOR FLAT"
)

# Silver: the wells on each title (bc_tenure), by BC well authorization number
bc_title_wells = Table(
    "bc_title_wells", metadata,
    Column("title_id", Integer, primary_key=True),
    Column("wa_num", String(10), primary_key=True),
)

# Silver: each active title's land for the map (bc_tenure), built by Atlas from its tract locations on the land grid
# (geo.nts_unit_box, geo.dls_section_box): the grid boxes merged along rows, and the outline (edges no two boxes share)
bc_title_shapes = Table(
    "bc_title_shapes", metadata,
    Column("title_id", Integer, primary_key=True),
    Column("boxes", Text),                                  # JSON [[west, south, east, north], ...]
    Column("outline", Text),                                # JSON [[[x, y], [x, y]], ...]
    Column("latitude", Float),                              # the land's centre (mean of its box centres)
    Column("longitude", Float),
    Column("cells", Integer),                               # NTS units and quarter sections placed
    Column("missing", Integer),                             # units or sections that couldn't be placed
    Column("fractional", Integer),                          # cells written "F" (only partly held): drawn whole
)

# Silver: BC Energy Regulator dormant well population (bcer_registers): BC's Dormancy and Shutdown Regulation (no activity
# for 5 years), not Alberta's Directive 013 "inactive"; one row per well, the operator a name (company_links)
bc_dormant_wells = Table(
    "bc_dormant_wells", metadata,
    Column("wa_num", String(10), primary_key=True),
    Column("operator_name", String(150)),
    Column("well_name", String(100)),
    Column("status", String(8)),                           # ABAN, SUSP, ACT...
    Column("ops_type", String(8)),
    Column("fluid_type", String(8)),
    Column("field", String(60)),
    Column("last_production_date", String(10)),
    Column("dormancy_status", String(20)),                 # Dormant, Reactivated...
    Column("dormancy_type", String(4)),
    Column("dormancy_date", String(10)),
    Column("well_dormancy_date", String(10)),
    Column("decommissioned", String(1)),                   # the three stage gates, Y / N
    Column("assessed", String(1)),
    Column("restored", String(1)),
    Column("priority_site_date", String(10)),
)

# Silver: AER spatial files (pipeline/sources/aer_spatial.py; AER copyright, internal non-commercial use with AER named as
# the source). Well surface locations from ST37 (one row per licence; NAD83 degrees, west negative)
ab_well_locations = Table(
    "ab_well_locations", metadata,
    Column("licence_number", String(10), primary_key=True),  # "0000007", as well_infrastructure.licence_number
    Column("licensee_name", String(150)),
    Column("licence_status", String(30)),
    Column("surface_location", String(20)),                # "07-21-057-21W4"
    Column("latitude", Float),
    Column("longitude", Float),
)

# Silver: AER facility locations (ST102 shapefile), one row per Petrinex facility ID, every status
ab_facility_locations = Table(
    "ab_facility_locations", metadata,
    Column("facility_id", String(20), primary_key=True),   # "ABBT0040162"
    Column("facility_name", String(150)),
    Column("operator_ba", String(10)),
    Column("subtype", String(80)),                         # "Crude Oil Single-Well Battery"...
    Column("status", String(30)),                          # Operating, Abandoned, Suspended...
    Column("latitude", Float),
    Column("longitude", Float),
)

# Silver: AER release locations (the FIS shapefile): one point per incident number, joined to `incidents` by number
ab_release_locations = Table(
    "ab_release_locations", metadata,
    Column("incident_number", String(20), primary_key=True),
    Column("location", String(20)),
    Column("latitude", Float),
    Column("longitude", Float),
)

# Silver: AER pipeline segments (the Enhanced Pipeline shapefile, low-pressure distribution lines excluded by AER);
# `paths` = the route as JSON [[[lon, lat], ...], ...] in degrees, simplified to ~5 m
ab_pipelines = Table(
    "ab_pipelines", metadata,
    Column("segment_id", String(20), primary_key=True),    # AER's PLLICSEGID
    Column("licence_line", String(20)),                    # "11130-1" (licence - line)
    Column("status", String(30)),                          # Operating, Abandoned, Discontinued, Removed, Permitted
    Column("substance", String(60)),
    Column("length_m", Float),
    Column("diameter_mm", Float),
    Column("material", String(40)),
    Column("from_location", String(20)),
    Column("to_location", String(20)),
    Column("approval_date", String(10)),
    Column("operator_ba", String(10)),
    Column("operator_name", String(150)),
    Column("paths", Text),
)

# Silver: Saskatchewan Ministry of Energy and Resources map services (pipeline/sources/sk_energy.py; Government of
# Saskatchewan Standard Unrestricted Use Data Licence v2.0). Well completions' surface locations, one row per completion
sk_well_locations = Table(
    "sk_well_locations", metadata,
    Column("well_id", String(20), primary_key=True),       # "SKWI141023103123W300", as well_infrastructure.well_id
    Column("sk_licence", String(12)),                      # Saskatchewan's own licence number ("53H051")
    Column("well_name", String(100)),
    Column("surface_location", String(20)),
    Column("latitude", Float),
    Column("longitude", Float),
    Column("status", String(40)),
    Column("formation", String(100)),
    Column("pool", String(100)),
)

# Silver: Saskatchewan oil and gas incidents (the Petroleum service's incident layer), one row per incident reference
sk_incidents = Table(
    "sk_incidents", metadata,
    Column("incident_id", String(20), primary_key=True),
    Column("date", String(10)),
    Column("incident_type", String(150)),
    Column("site_type", String(40)),                       # Well, Facility, Pipeline, Licenced Flowline...
    Column("operator_ba", String(10)),                     # the reporting company's 5-digit Petrinex code
    Column("operator_name", String(150)),
    Column("licence", String(20)),
    Column("substance", String(40)),                       # the substance with the largest volume released
    Column("volume_released", Float),
    Column("volume_recovered", Float),
    Column("location", String(20)),
    Column("status", String(20)),
    Column("latitude", Float),
    Column("longitude", Float),
)

# Silver: Saskatchewan pipelines and flowlines (the Pipelines service), one row per segment; `paths` as ab_pipelines
sk_pipelines = Table(
    "sk_pipelines", metadata,
    Column("segment_id", String(20), primary_key=True),    # "SK PS 00106558"
    Column("licence", String(20)),
    Column("line_type", String(20)),                       # Pipeline or Flowline
    Column("status", String(40)),
    Column("substance", String(60)),
    Column("length_m", Float),
    Column("approval_date", String(10)),
    Column("operator_ba", String(10)),
    Column("operator_name", String(150)),
    Column("name", String(150)),
    Column("paths", Text),
)

# Silver: monthly volumes per well from Petrinex's volumetric files (pipeline/sources/petrinex_volumes.py), Alberta and
# Saskatchewan, from 2022-01: one row per well event (FromToID) x month, products as columns, zeros as blanks. BC's
# rows are copied in by the conformed step (from bc_well_production; `formation` is BCER's code, blank in AB/SK).
well_production = Table(
    "well_production", metadata,
    Column("well_id", String(20), primary_key=True),       # ABWI.../SKWI... (BC: the WA number)
    Column("month", String(7), primary_key=True),
    Column("province", String(2), nullable=False),
    Column("oil_m3", Float),
    Column("cond_m3", Float),
    Column("gas_e3m3", Float),
    Column("water_m3", Float),
    Column("water_inj_m3", Float),
    Column("gas_inj_e3m3", Float),
    Column("steam_inj_m3", Float),
    Column("formation", String(10)),
    sqlite_with_rowid=False,
)

# Conformed (pipeline/conformed.py): every province's map data in one shape, rebuilt after the sources. A map well is a
# licence (BC: the WA number), placed at its surface location
well_locations = Table(
    "well_locations", metadata,
    Column("province", String(2), primary_key=True),
    Column("licence_number", String(10), primary_key=True),
    Column("well_name", String(100)),
    Column("surface_location", String(40)),
    Column("latitude", Float),
    Column("longitude", Float),
)

# Conformed: facilities with a place, every province (BC from bc_facilities, AB from ST102, SK placed at the wells of
# their surface location); `location_precision` says how a facility was placed
facility_locations = Table(
    "facility_locations", metadata,
    Column("facility_id", String(20), primary_key=True),
    Column("province", String(2), nullable=False),
    Column("facility_name", String(150)),
    Column("facility_type", String(80)),
    Column("operator_ba", String(10)),
    Column("status", String(30)),
    Column("location", String(40)),
    Column("latitude", Float),
    Column("longitude", Float),
    Column("location_precision", String(16)),
)

# Conformed: pipeline segments, every province; `paths` as bc_pipelines
pipeline_segments = Table(
    "pipeline_segments", metadata,
    Column("province", String(2), primary_key=True),
    Column("segment_id", String(24), primary_key=True),
    Column("line_type", String(40)),
    Column("status", String(40)),
    Column("substance", String(60)),
    Column("length_m", Float),
    Column("approval_date", String(10)),
    Column("cancel_date", String(10)),
    Column("operator_ba", String(10)),
    Column("operator_name", String(150)),
    Column("paths", Text),
)

# Conformed: wells each province flags as not producing for a long time (BC dormant, Alberta inactive (Directive 013));
# the rules differ by province, so `kind` names which one
inactive_well_events = Table(
    "inactive_well_events", metadata,
    Column("province", String(2), primary_key=True),
    Column("licence_number", String(10), primary_key=True),
    Column("kind", String(20)),                            # "BC dormant", "AB inactive"
    Column("status", String(30)),                          # BC dormancy status; AB compliance status
    Column("since", String(10)),
    Column("operator_ba", String(10)),
    Column("operator_name", String(150)),
)

# Silver: Petrinex Facility Operator History (pipeline/sources/petrinex_operator_history.py): every Alberta and
# Saskatchewan facility's operator periods, as published nightly (SK facility IDs start SK, SK BA codes have 5 digits)
facility_operator_history = Table(
    "facility_operator_history", metadata,
    # a generated key: BCER can give one facility two operator periods starting in the same month (409 facilities)
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("facility_id", String(20), nullable=False),     # "ABBT0030001"
    Column("province", String(2), nullable=False),         # AB, SK or BC
    Column("facility_type", String(2)),
    Column("facility_subtype", String(3)),
    Column("facility_subtype_desc", String(60)),
    Column("facility_name", String(60)),
    Column("operator_ba", String(10), nullable=False),
    Column("operator_name", String(150)),
    Column("start_month", String(7), nullable=False),      # the production month the operator took over
    Column("end_month", String(7)),                        # None while it is still the operator (published 9999-12)
    Index("ix_facility_operator_history_facility", "facility_id", "start_month"),
    Index("ix_facility_operator_history_operator", "operator_ba"),
)

# Petrinex monthly volumes per reporting facility (pipeline/sources/petrinex_volumes.py, saved with each month's
# `volumes` rows from the same download): month × facility × operator × activity × product, for the activities the
# metrics use (PROD, INJ, FLARE, VENT, FUEL), zero volumes left out. `volumes` (per operator) stays the report's source.
facility_volumes = Table(
    "facility_volumes", metadata,
    Column("production_month", String(7), primary_key=True),
    Column("facility_id", String(20), primary_key=True),   # e.g. ABBT0051211, SKBT0001288
    Column("operator_ba_id", String(10), primary_key=True),
    Column("activity_id", String(10), primary_key=True),
    Column("product_id", String(10), primary_key=True),
    Column("province", String(2), nullable=False),
    Column("volume", Float),
    # ~5M rows: stored in primary-key order (SQLite "WITHOUT ROWID"; SQL Server clusters on the key anyway), so the key
    # columns aren't kept twice, and no other index (the exports scan it once): ~1 GB → ~0.6 GB for the database
    sqlite_with_rowid=False,
)

# The reporting facilities in facility_volumes, as the latest month that reported them describes them
volume_facilities = Table(
    "volume_facilities", metadata,
    Column("facility_id", String(20), primary_key=True),
    Column("province", String(2), nullable=False),
    Column("facility_type", String(4)),                    # BT battery, GP gas plant, IF injection facility...
    Column("subtype", String(6)),
    Column("subtype_desc", String(80)),                    # e.g. IN-SITU OIL SANDS, CRUDE OIL MULTIWELL PRORATION BATTERY
    Column("facility_name", String(150)),
    Column("location", String(30)),                        # legal subdivision-section-township-range-meridian
    Column("township", String(4)),
    Column("range_number", String(4)),
    Column("meridian", String(4)),
    Column("last_month", String(7), nullable=False),       # the latest month these details come from
)

# Silver: Petrinex Business Associate lists, Alberta and Saskatchewan (pipeline/sources/petrinex_business_associates.py):
# every registered company with its corporate status and, for an amalgamated one, the code it was amalgamated into
# (official merger records: Saskatchewan's are applied to the company groups automatically, see company_ids.py)
business_associates = Table(
    "business_associates", metadata,
    Column("ba_code", String(10), primary_key=True),       # AB: 4 characters, SK: 5 digits, BC: BC + 5 digits (never the same)
    Column("province", String(2), nullable=False),
    Column("legal_name", String(200)),
    Column("corporate_status", String(40)),                # ACTIVE, AMALGAMATED, DISSOLVED...
    Column("status_date", String(10)),                     # when that status took effect (an amalgamation's date)
    Column("amalgamated_into", String(10)),                # the code it was amalgamated into, if any
    Column("amalgamated_into_name", String(200)),
    Column("amalgamation_recorded", String(10)),           # Petrinex's BAAmalgamationEstablishedDate (often later)
    Index("ix_business_associates_into", "amalgamated_into"),
)

# Gold: facilities moving from one operator to another, per month (pipeline/gold/transfers.py). A deal shows as many
# facilities moving together from one operator to another in the same month.
facility_transfers = Table(
    "facility_transfers", metadata,
    Column("month", String(7), nullable=False),
    Column("from_ba", String(10), nullable=False),
    Column("from_name", String(150)),
    Column("to_ba", String(10), nullable=False),
    Column("to_name", String(150)),
    Column("facilities", Integer, nullable=False),
    Column("facility_types", String(100)),                 # "BT 2,900; GS 150; IF 12"
    Column("kind", String(20), nullable=False),            # merger, asset transfer, internal (same company group)
    PrimaryKeyConstraint("month", "from_ba", "to_ba"),
    Index("ix_facility_transfers_from", "from_ba"),
    Index("ix_facility_transfers_to", "to_ba"),
)

# Silver: federal grants and contributions to our operators, one row per agreement (latest amendment)
federal_grants = Table(
    "federal_grants", metadata,
    Column("agreement_key", String(150), nullable=False),  # department + agreement number
    Column("department", String(200)),
    Column("program", String(300)),
    Column("title", String(500)),
    Column("description", String(1000)),
    Column("recipient_legal_name", String(300)),
    Column("recipient_operating_name", String(300)),
    Column("business_number", String(9)),
    Column("value", Float),                          # Canadian dollars, the agreement's latest total
    Column("start_date", String(10)),
    Column("end_date", String(10)),
    Column("amendment_number", Integer),
    Column("ref_number", String(50)),                # the published record, for citing
    Column("relevant", Integer, nullable=False),     # 0 for employment programs (e.g. Canada Summer Jobs)
    PrimaryKeyConstraint("agreement_key"),
    Index("ix_federal_grants_recipient", "recipient_legal_name"),
)

# What each source has stored, so an update knows what is missing or unchanged
# The update log (backend/update_log.py): every Update data run, kept (never overwritten), and what each source did in it
update_runs = Table(
    "update_runs", metadata,
    Column("run_id", String(19), primary_key=True),          # when the update started, YYYY-MM-DDTHH:MM:SS
    Column("finished_at", String(19)),
    Column("changed", Integer, nullable=False),              # sources whose stored data changed
    Column("failed", Integer, nullable=False),               # failures (sources and later steps)
    Column("lines", Text),                                   # JSON: the "what's new" lines, in order
)
update_log = Table(
    "update_log", metadata,
    Column("run_id", String(19), primary_key=True),
    Column("source", String(50), primary_key=True),          # a loads source key
    Column("result", String(10), nullable=False),            # changed, unchanged or failed
    Column("rows_before", Integer),
    Column("rows_after", Integer),
    Column("months_new", String(200)),                       # new months stored, "2026-08; 2026-09"
    Column("error_code", String(5)),
)

loads = Table(
    "loads", metadata,
    Column("source", String(50), primary_key=True),
    Column("unit", String(20), primary_key=True),  # what one download covers, e.g. the month "2026-08"
    Column("loaded_at", String(19), nullable=False),
    Column("rows", Integer, nullable=False),
    Column("fingerprint", String(64)),             # SHA-256 of the downloaded file
)


# Columns added to tables after they were first created: create_all only creates missing tables, so these are
# added to an existing table on first use: (table, column, SQL type, default for the existing rows)
ADDED_COLUMNS = [("volumes", "province", "VARCHAR(2)", "'AB'")]


def _add_missing_columns(engine):
    inspector = inspect(engine)
    for table, column, sql_type, default in ADDED_COLUMNS:
        if inspector.has_table(table) and column not in {c["name"] for c in inspector.get_columns(table)}:
            add = "ADD COLUMN" if engine.dialect.name == "sqlite" else "ADD"  # SQL Server has no COLUMN keyword
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE {table} {add} {column} {sql_type} NOT NULL DEFAULT {default}"))


def data_columns(table):
    """A table's columns that loads write: all but a generated `id` key, which the database fills in."""
    return [c.name for c in table.columns if not (c.name == "id" and c.autoincrement is True)]


def unique_rows(table, df):
    """`df` without rows that repeat an earlier row's primary key (the last copy kept), so one repeated row in a
    published file can't fail a whole load; prints how many were left out. Tables with a generated key: unchanged."""
    key = [c.name for c in table.primary_key.columns if c.name in data_columns(table)]
    if not key or not len(df) or not set(key) <= set(df.columns):
        return df
    unique = df.drop_duplicates(key, keep="last")
    if len(unique) < len(df):
        print(f"[db] {table.name}: {len(df) - len(unique):,} rows repeat a key ({', '.join(key)}), the last copy kept")
    return unique


def _add_missing_keys(engine):
    """Give tables made before their primary key was declared (2026-10-30: 14 tables had none) that key: each is
    rebuilt in place with its rows, in one transaction, so no update is needed. SQLite only: it can't add a key to an
    existing table, and other databases are created with their keys. A row whose key repeats an earlier one is left
    out and counted (none in the data when the keys were chosen)."""
    if engine.dialect.name != "sqlite":
        return
    inspector = inspect(engine)
    for table in metadata.sorted_tables:
        if not inspector.has_table(table.name):
            continue
        stored = inspector.get_pk_constraint(table.name).get("constrained_columns") or []
        wanted = [c.name for c in table.primary_key.columns]
        if not wanted or stored == wanted:
            continue
        kept = [c["name"] for c in inspector.get_columns(table.name)]
        columns = ", ".join(c for c in data_columns(table) if c in kept)
        indexes = [i["name"] for i in inspector.get_indexes(table.name)]  # they move with the rename; names needed again
        old = f"{table.name}__without_key"
        with engine.connect() as conn:
            # An explicit transaction: SQLite's driver would otherwise commit the RENAME at once (it only opens one at a
            # data change), and a failure part-way would leave the table under its temporary name
            conn.exec_driver_sql("BEGIN")
            try:
                conn.exec_driver_sql(f'ALTER TABLE "{table.name}" RENAME TO "{old}"')
                for name in indexes:
                    conn.exec_driver_sql(f'DROP INDEX IF EXISTS "{name}"')
                table.create(conn)
                before = conn.exec_driver_sql(f'SELECT COUNT(*) FROM "{old}"').scalar()
                conn.exec_driver_sql(f'INSERT OR IGNORE INTO "{table.name}" ({columns}) SELECT {columns} FROM "{old}"')
                after = conn.exec_driver_sql(f'SELECT COUNT(*) FROM "{table.name}"').scalar()
                conn.exec_driver_sql(f'DROP TABLE "{old}"')
                conn.exec_driver_sql("COMMIT")
            except BaseException:
                conn.exec_driver_sql("ROLLBACK")
                raise
        print(f"[db] {table.name}: primary key ({', '.join(wanted)}) added, {after:,} rows"
              + (f", {before - after:,} repeated keys left out" if before != after else ""))


def optimize(engine=None):
    """Refresh SQLite's query-planner statistics (sampled: ~7 s for the whole 2 GB database, measured on a copy), so
    queries choose the right index. The update's last step. Other databases keep their own statistics: nothing to do.
    Returns the seconds it took."""
    import time
    engine = engine or get_engine()
    if engine.dialect.name != "sqlite":
        return 0.0
    started = time.monotonic()
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA analysis_limit = 1000")
        conn.exec_driver_sql("ANALYZE")
        conn.commit()
    return time.monotonic() - started


@lru_cache(maxsize=None)
def get_engine(url=None):
    """The database connection, with any missing tables created on first use: the database chosen in .env
    (backend/db_connection.py: local SQLite by default, or SQL Server / Azure SQL), or `url` if given."""
    engine = make_engine(url)
    metadata.create_all(engine)
    _add_missing_columns(engine)
    _add_missing_keys(engine)
    return engine
