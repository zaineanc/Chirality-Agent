# Cleaned per-source tables (pipeline step 1): Petrinex lists and histories, AER and Saskatchewan
# locations, BC Energy Regulator, ECCC GHGRP and federal grants.
from sqlalchemy import Table, Column, String, Float, Integer, Index, Text, PrimaryKeyConstraint
from .metadata import metadata

# Silver: ECCC Greenhouse Gas Reporting Program, Alberta and Saskatchewan facilities (pipeline/step1_sources/ghgrp.py)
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

# Silver: Petrinex Well Infrastructure (pipeline/step1_sources/petrinex_well_infrastructure.py): every Alberta and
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

# Silver: BC Energy Regulator production (pipeline/step1_sources/bcer.py), from 2022-01: one row per well completion event x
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

# Silver: BC Energy Regulator injection and disposal (pipeline/step1_sources/bcer.py: wtr_inj, gas_inj, water_gas_disposal), from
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

# Silver: BC Energy Regulator frac stages (compl_wo.csv FRAC records, every year): one row per stage with its measured
# interval; stages BCER's summary says weren't fracked are left out
bc_frac_stages = Table(
    "bc_frac_stages", metadata,
    Column("work_key", String(12), primary_key=True),
    Column("wa_num", String(10), nullable=False),
    Column("event", String(4)),                            # completion event
    Column("date", String(10)),
    Column("formation_code", String(8)),
    Column("top_m", Float),                                # measured depth
    Column("base_m", Float),
    Index("ix_bc_frac_stages_wa", "wa_num"),
)

# Silver: one row per BC well for drilling and completion benchmarks (BCER drill_csv.zip + prod_csv.zip). Drilling from
# its first drilling event (drill_ev.csv): days spud to rig release, measured depth, reach (surface to bottom hole, where
# BCER gives bottom-hole coordinates: mostly wells from 2019 on), rig and contractor (the rig's name without its number).
# Fracs from bc_frac_stages; the target formation = the stages' (else the first completion's), its top from form_top.csv.
# Early production = the first 6 / 12 producing months (months with volume or producing days, every completion event
# summed) from the production history since 2007 (None when the well has fewer, or was producing in 2007-01: its start is
# unknown). The operator is the well's CURRENT one (wells.csv): BC records no operator at drilling time.
bc_well_metrics = Table(
    "bc_well_metrics", metadata,
    Column("wa_num", String(10), primary_key=True),
    Column("operator_ba", String(10)),
    Column("field_name", String(60)),
    Column("horizontal", Integer),                         # 1: HZ in its name, a reach over 500 m, or directional and 300+ m fracked
    Column("spud_date", String(10)),
    Column("rig_release_date", String(10)),
    Column("drill_days", Float),
    Column("td_m", Float),
    Column("reach_m", Float),
    Column("rig", String(40)),                             # "PRECISION 546"
    Column("contractor", String(40)),                      # "PRECISION"
    Column("drilling_events", Integer),
    # the pad: wells whose surface points are within 60 m (chained), named after its lowest WA number; its drilling
    # campaigns split where spuds are 120+ days apart. Days per well = (campaign's last rig release - first spud) / wells:
    # comparable between operators, unlike one well's spud to rig release (pads are batch drilled)
    Column("pad_id", String(12)),
    Column("campaign_wells", Integer),
    Column("campaign_days_per_well", Float),
    Column("target_formation", String(8)),                 # bc_codes FORT
    Column("target_top_md", Float),
    Column("target_top_tvd", Float),
    Column("frac_stages", Integer),
    Column("frac_first", String(10)),
    Column("frac_last", String(10)),
    Column("treated_m", Float),                            # deepest stage base - shallowest stage top
    Column("first_prod_month", String(7)),
    Column("prod_months", Integer),                        # producing months in the history
    Column("gas_6", Float), Column("liquids_6", Float), Column("water_6", Float),          # 10³m³; m³ oil + condensate; m³
    Column("gas_12", Float), Column("liquids_12", Float), Column("water_12", Float),
    Column("prod_days_12", Float),
    Index("ix_bc_well_metrics_operator", "operator_ba"),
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

# Silver: BC Energy Regulator pipeline incidents (pipeline/step1_sources/bcer_registers.py: the "Incidents in BC" map service,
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

# Silver: AER spatial files (pipeline/step1_sources/aer_spatial.py; AER copyright, internal non-commercial use with AER named as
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

# Silver: Saskatchewan Ministry of Energy and Resources map services (pipeline/step1_sources/sk_energy.py; Government of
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

# Silver: Petrinex Facility Operator History (pipeline/step1_sources/petrinex_operator_history.py): every Alberta and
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

# Silver: Petrinex Business Associate lists, Alberta and Saskatchewan (pipeline/step1_sources/petrinex_business_associates.py):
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


# Silver: BC Energy Regulator casing programs (pipeline/step1_sources/bcer.py, casings.csv): one row per string a well
# ran (conductor, surface, intermediate, production, liner, tubing). BCER lists a string once per cement entry; those
# rows are collapsed into one with every cement entry kept as filed ("C 50 t; UNC"; UNC isn't in BCER's code list:
# read as uncemented).
bc_casings = Table(
    "bc_casings", metadata,
    Column("wa_num", String(10), nullable=False),
    Column("event", String(4), nullable=False),           # the drilling event ("00")
    Column("seq", Integer, nullable=False),               # the string's place in the well's program, shallowest shoe first
    Column("casing_type", String(8)),                     # COND, SURF, INTR, PROD, LINE, TUBE
    Column("size_mm", Float),
    Column("grade", String(30)),
    Column("shoe_md", Float),                             # the casing shoe's measured depth, m
    Column("liner_top_md", Float),                        # a liner's top (hanger), m
    Column("joints", Integer),
    Column("weight_kg_m", Float),
    Column("set_date", String(10)),
    Column("cement", String(120)),                        # its cement entries as filed: "C 50 t; UNC"
    PrimaryKeyConstraint("wa_num", "event", "seq"),
)

# Silver: hydraulic fracturing disclosures (pipeline/step1_sources/frac_fluids.py), one row per well disclosure.
# Alberta: the AER's SummaryChemical-WaterUse.csv (one row per ingredient; water m3 from the carrier fluid, proppant in
# metric tonnes as reported). BC: BCER's FracFocus export (one row per ingredient; the total water volume, and proppant
# only as its share of the fluid's mass, so the tonnes are an estimate: water m3 x proppant % / (total % - proppant %)).
aer_frac_disclosures = Table(
    "aer_frac_disclosures", metadata,
    Column("licence_number", String(10), nullable=False),  # the AER well licence ("0002105")
    Column("uwi", String(30), nullable=False),
    Column("start_date", String(10), nullable=False),
    Column("end_date", String(10)),
    Column("licensee", String(150)),
    Column("stages", Integer),
    Column("water_m3", Float),
    Column("proppant_t", Float),
    PrimaryKeyConstraint("licence_number", "uwi", "start_date"),
    Index("ix_aer_frac_disclosures_licence", "licence_number"),
)

bcer_frac_disclosures = Table(
    "bcer_frac_disclosures", metadata,
    Column("wa_num", String(10), nullable=False),
    Column("frac_date", String(10), nullable=False),
    Column("operator", String(150)),
    Column("water_m3", Float),
    Column("proppant_pct", Float),        # proppant's share of the fluid's mass, %
    Column("total_pct", Float),           # every ingredient's share added up, % (~100; 200 = two filings on one date)
    Column("proppant_t", Float),          # estimated: water_m3 x proppant_pct / (total_pct - proppant_pct)
    PrimaryKeyConstraint("wa_num", "frac_date"),
)

# Silver: every ingredient of every frac disclosure, from the same two files (AB and BC rows, each source replacing its
# own province). Purpose = one list for both regulators (frac_fluids.purpose_of; BC files free text); cas = the CAS
# number, "Trade secret" (a trade secret or a federal HMIRC registry number), or none; mass_kg estimated as the job's
# water m3 x the ingredient's % of the fluid / the water rows' % (CAS 7732-18-5 or named water), only when water is
# 20 %+ of the fluid.
frac_chemicals = Table(
    "frac_chemicals", metadata,
    Column("province", String(2), nullable=False),
    Column("licence", String(10), nullable=False),        # AB well licence ("0002105"), BC WA number ("01234")
    Column("job_date", String(10), nullable=False),       # AB start date, BC frac date
    Column("seq", Integer, nullable=False),               # the ingredient's place in the disclosure
    Column("purpose", String(40)),
    Column("purpose_filed", String(200)),
    Column("trade_name", String(150)),
    Column("supplier", String(100)),
    Column("ingredient", String(200)),
    Column("cas", String(30)),
    Column("pct_fluid", Float),                           # % of the frac fluid by mass
    Column("pct_additive", Float),                        # % of its product (additive) by mass
    Column("mass_kg", Float),
    PrimaryKeyConstraint("province", "licence", "job_date", "seq"),
)

# Silver: Crown petroleum and natural gas land sales (pipeline/step1_sources/land_sales.py), one row per parcel. Alberta:
# Alberta Energy's public offering notices (land, hectares, zone rights) and sale results (status, bonus, $/ha, buyer), each
# parcel drawn as its sections from the Alberta Township System; the next sales' parcels as "Offered". Saskatchewan: the
# current dispositions that came from a sale (bonus bid in $/ha; the issue date stands for the sale) with their outlines.
# Two sources share it by province (each replaces only its own rows).
land_sale_parcels = Table(
    "land_sale_parcels", metadata,
    Column("province", String(2), nullable=False),
    Column("parcel_id", String(40), nullable=False),     # AB "2026-11-18 A0065" (numbers repeat per sale); SK DISPID
    Column("sale_date", String(10)),                     # AB the sale; SK the disposition's issue date
    Column("parcel", String(20)),                        # as the province shows it (AB "A0065", SK "EL01385")
    Column("contract_type", String(80)),                 # Lease, Licence; SK "Petroleum and Natural Gas Lease", ...
    Column("region", String(60)),
    Column("status", String(20)),                        # Sold, No bid, Offered, Pending, No result
    Column("hectares", Float),
    Column("bonus", Float),                              # $ in all
    Column("per_ha", Float),                             # $ per hectare
    Column("buyer", String(300)),                        # the winning bidder(s) (often a land broker), shares when split
    Column("rights", Text),                              # the zones the rights cover (up to ~1,850 characters)
    Column("lands", Text),                               # AB its sections ("W4 R10 T008: 20, 29"); SK its area
    Column("geometry", Text),                            # JSON: a list of rings, each [[lon, lat], ...]
    Column("lat", Float),
    Column("lon", Float),
    PrimaryKeyConstraint("province", "parcel_id"),
    Index("ix_land_sale_parcels_date", "province", "sale_date"),
)

# Silver: Crown mineral rights held today (ab_rights: Alberta's P&NG agreements, one row per tract; sk_rights:
# Saskatchewan's dispositions; bc_rights: BC's active tenure registry titles, drawn on the NTS / DLS grid)
mineral_rights = Table(
    "mineral_rights", metadata,
    Column("province", String(2), nullable=False),
    Column("right_id", String(40), nullable=False),      # AB "<type>-<number>-<tract>"; SK DISPID; BC the title number
    Column("agreement", String(40)),                     # as the province shows it
    Column("kind", String(80)),                          # Lease, Licence, Drilling licence; SK the disposition type
    Column("status", String(60)),                        # AB the term (Primary, Continued term...); SK after "Active - "
    Column("holder", String(600)),                       # the holders, a share only when split, largest first in BC
    Column("issued", String(10)),
    Column("expiry", String(10)),                        # AB the current expiry, BC the first term's; none for SK
    Column("hectares", Float),
    Column("rights", String(600)),                       # the zones held
    Column("geometry", Text),                            # JSON: a list of rings, each [[lon, lat], ...]
    Column("lat", Float),
    Column("lon", Float),
    PrimaryKeyConstraint("province", "right_id"),
)

# Silver: water sources for the Water page (pipeline/step1_sources/water_sources.py, 2026-12-29). The AER's Active
# Disposal Well List (one row per approval x production string, as filed; AER copyright, internal use with
# attribution) and BC's oil and gas short-term water use permits (BC Geographic Warehouse, "Access Only": internal).
ab_disposal_wells = Table(
    "ab_disposal_wells", metadata,
    Column("approval_no", String(12)),
    Column("uwi", String(24)),                             # the production string, e.g. 00/03-34-010-15W4/0
    Column("well_uwi", String(24)),
    Column("holder", String(150)),                         # the approval holder, as filed
    Column("scheme_status", String(20)),
    Column("scheme_type", String(40)),                     # Disposal & Storage...
    Column("sub_type", String(40)),                        # Class Ia, Ib, II, III (Directive 051)
    Column("field", String(60)),
    Column("well_status_date", String(10)),
    Column("approval_date", String(10)),
    Column("list_date", String(10)),                       # the list's own date
    PrimaryKeyConstraint("approval_no", "uwi"),
)

bc_water_permits = Table(
    "bc_water_permits", metadata,
    Column("permit_id", Integer, primary_key=True),
    Column("permit_number", String(14)),                   # the short-term water use number
    Column("pod_number", String(40)),                      # point of diversion
    Column("source_type", String(60)),                     # Surface Water, Groundwater...
    Column("source_name", String(150)),
    Column("purpose", String(60)),
    Column("per_day_m3", Float),
    Column("total_m3", Float),
    Column("start_date", String(10)),
    Column("end_date", String(10)),
    Column("status", String(30)),
    Column("approval_date", String(10)),
    Column("cancel_date", String(10)),
    Column("proponent", String(150)),
    Column("authority", String(20)),
    Column("land_type", String(40)),
    Column("latitude", Float),
    Column("longitude", Float),
)

# Silver: roads and water bodies for haul routes (pipeline/step1_sources/roads_and_water.py, 2026-12-29; Open
# Government Licence - Canada). The National Road Network as a graph per province, and CanVec's permanent lakes and
# rivers at 1:250,000 simplified to ~50 m.
road_nodes = Table(
    "road_nodes", metadata,
    Column("province", String(2)),
    Column("node", Integer),
    Column("lat", Float),
    Column("lon", Float),
    PrimaryKeyConstraint("province", "node"),
    sqlite_with_rowid=False,
)

road_edges = Table(
    "road_edges", metadata,
    Column("province", String(2)),
    Column("edge", Integer),
    Column("a", Integer),                                  # road_nodes.node at each end
    Column("b", Integer),
    Column("km", Float),                                   # along the road
    Column("paved", String(1)),                            # Y / N
    Column("road_class", String(30)),                      # Arterial, Collector, Local / Street, Resource / Recreation...
    PrimaryKeyConstraint("province", "edge"),
    sqlite_with_rowid=False,
)

water_bodies = Table(
    "water_bodies", metadata,
    Column("province", String(2)),
    Column("feature_id", String(40)),
    Column("kind", String(6)),                             # lake, river
    Column("name", String(150)),
    Column("size", Float),                                 # km² for a lake, km for a river
    Column("lat", Float),                                  # a point on it
    Column("lon", Float),
    Column("geometry", Text),                              # JSON: [[[lon, lat], ...], ...] (outline or line, ~50 m)
    PrimaryKeyConstraint("province", "feature_id"),
)
