# Summaries (pipeline steps 4 and 5): acquisitions, the dataset (operator and company summaries,
# permanent operator numbers) and each target's monthly series.
from sqlalchemy import Table, Column, String, Float, Integer, Index, PrimaryKeyConstraint
from .metadata import metadata

# Gold: facilities moving from one operator to another, per month (pipeline/step4_summaries/transfers.py). A deal shows as many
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

# Gold: the Transfers page's wells and pipelines, stored by the update right after facility_transfers
# (pipeline/step4_summaries/transfer_assets.py) so the app reads them instead of working them out at start.
# One row per facility move x well event: the wells reporting to (BC: sited with) a facility that changed operator.
well_transfers = Table(
    "well_transfers", metadata,
    Column("month", String(7), nullable=False),
    Column("from_ba", String(10), nullable=False),
    Column("from_name", String(150)),
    Column("to_ba", String(10), nullable=False),
    Column("to_name", String(150)),
    Column("province", String(2)),
    Column("licence_number", String(20)),
    Column("prod_id", String(40)),                 # the production key: AB / SK Petrinex well id, BC "<WA>-<event>"
    Column("uwi", String(30)),
    Column("surface_location", String(40)),
    Column("bh_location", String(40)),
    Column("boe_d_before", Float),                 # avg boe/d, 12 months before the move month
    Column("boe_d_after", Float),                  # avg boe/d, 12 months after
    Column("boe_d_latest", Float),
    Column("pipe_count", Integer),                 # Alberta lines at the site: their rows are in transfer_pipelines
    Column("licensee_ba", String(10)),
    Column("licensee", String(150)),
    Column("side", String(10)),                    # today's licensee is the Buyer, the Seller or Other
    Column("facility_id", String(20)),
    Index("ix_well_transfers_move", "month", "from_ba", "to_ba"),
    Index("ix_well_transfers_from", "from_ba"),
    Index("ix_well_transfers_to", "to_ba"),
)

# One row per facility move x moved well's site x Alberta licence-line starting or ending there (first normal form: a
# well joins to its lines by the move and its surface_location = site).
transfer_pipelines = Table(
    "transfer_pipelines", metadata,
    Column("month", String(7), nullable=False),
    Column("from_ba", String(10), nullable=False),
    Column("from_name", String(150)),
    Column("to_ba", String(10), nullable=False),
    Column("to_name", String(150)),
    Column("licence_line", String(30), nullable=False),
    Column("from_location", String(40)),
    Column("to_location", String(40)),
    Column("site", String(40), nullable=False),
    Column("substance", String(60)),
    Column("status", String(40)),
    Column("length_m", Float),
    Column("diameter_mm", Float),
    Column("licensee", String(150)),
    Column("side", String(10)),
    PrimaryKeyConstraint("month", "from_ba", "to_ba", "site", "licence_line"),
    Index("ix_transfer_pipelines_from", "from_ba"),
    Index("ix_transfer_pipelines_to", "to_ba"),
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
    # Company groups (pipeline/step2_companies/company_ids.py): only links confirmed in reference/company_review.csv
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
    # AER well licences (ST37), by licence status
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

# Each target's monthly series (gold, backend/pipeline/step5_monthly/monthly.py), rebuilt at the end of every update for the
# target list at that time; menu 6 / 7 copy this table to an external database. One row per target × month ×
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

# Gold: each frac well's water haul (pipeline/step4_summaries/water_routes.py, 2026-12-29). Alberta: the filed sources'
# straight and road distances (water-weighted); both provinces: the nearest known source by road (a point any job drew
# from in the last five years, AB; a short-term water use permit, BC), and the nearest permanent lake and river.
water_routes = Table(
    "water_routes", metadata,
    Column("province", String(2)),
    Column("licence", String(10)),                         # linked.licence_key form
    Column("operator_ba", String(10)),                     # the latest job's
    Column("last_date", String(10)),
    Column("jobs", Integer),
    Column("water_m3", Float),                             # every filed job
    Column("lat", Float),
    Column("lon", Float),
    Column("straight_km", Float),                          # AB: from the filed sources, water-weighted
    Column("road_km", Float),                              # AB: the same by road (with the walk to the nearest road)
    Column("routed_m3", Float),                            # AB: the water those distances cover
    Column("best_kind", String(10)),                       # source (a filed source point), permit (BC)
    Column("best_label", String(200)),
    Column("best_lat", Float),
    Column("best_lon", Float),
    Column("best_road_km", Float),
    Column("lake_km", Float),
    Column("lake_km2", Float),
    Column("river_km", Float),
    PrimaryKeyConstraint("province", "licence"),
)
