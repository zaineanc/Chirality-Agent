# Downloaded data: Petrinex and AER as published, stored their own way (volumes at operator,
# facility and well level; the Petrinex lists; AER snapshots).
from sqlalchemy import Table, Column, String, Float, Integer, Index, PrimaryKeyConstraint
from .metadata import metadata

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

# Petrinex reference lists (backend/pipeline/step1_sources/petrinex_reference.py), parsed from the PDFs' table rows.
# `row_text` is the whole table row with wrapped lines joined.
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

# AER snapshots (backend/pipeline/step1_sources/aer.py). Each is replaced whole on update; operators are keyed by BA code,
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

# Silver: monthly volumes per well from Petrinex's volumetric files (pipeline/step1_sources/petrinex_volumes.py), Alberta and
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

# Petrinex monthly volumes per reporting facility (pipeline/step1_sources/petrinex_volumes.py, saved with each month's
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

# Water moved between facilities (added 2026-12-29, docs/superpowers/specs/2026-12-29-water-design.md): Petrinex's
# receipts (REC) and deliveries (DISP) of water (WATER, FSHWTR fresh, BRKWTR brackish) at each reporting facility, with
# the other side (From/To ID and its type: IF injection / disposal, WS water source, BT battery...; "***" where Petrinex
# hides it), per month. Each move is filed by both facilities when both report. Through the volume store, like
# facility_volumes.
water_movements = Table(
    "water_movements", metadata,
    Column("production_month", String(7), primary_key=True),
    Column("facility_id", String(20), primary_key=True),
    Column("operator_ba_id", String(10), primary_key=True),
    Column("activity_id", String(10), primary_key=True),   # REC, DISP
    Column("product_id", String(10), primary_key=True),    # WATER, FSHWTR, BRKWTR
    Column("from_to_id", String(20), primary_key=True),    # the other facility or well, as filed ("***" hidden)
    Column("from_to_type", String(4)),                     # its type, as filed ("" when hidden)
    Column("province", String(2), nullable=False),
    Column("volume", Float),                               # m³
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
