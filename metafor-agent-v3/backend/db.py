import os
from functools import lru_cache
from sqlalchemy import create_engine, MetaData, Table, Column, String, Float, Integer, Index
from .config import DATABASE_URL

# The structured data store. Tables are defined here once; new sources (e.g. AER wells, incidents) add theirs.
# Only portable SQL is used, so the same code runs on SQLite locally or on a company database via DATABASE_URL.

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
    Index("ix_volumes_operator", "operator_ba_id"),
    Index("ix_volumes_month", "production_month"),
)

# Petrinex reference lists (backend/ingestion/sources/petrinex.py), parsed from the same PDF rows as the
# vector DB. `row_text` is the whole table row with wrapped lines joined, as the report quotes it.
petrinex_ba = Table(
    "petrinex_ba", metadata,
    Column("position", Integer, nullable=False),        # row order in the Petrinex list
    Column("ba_code", String(10), nullable=False),
    Column("row_text", String(400), nullable=False),  # code, name, status, dates, phone
    Column("page", Integer),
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
    Index("ix_petrinex_facilities_code", "facility_code"),
)

# AER snapshots (backend/ingestion/aer.py). Each is replaced whole on update; operators are keyed by BA code,
# the same code Petrinex uses.
well_licences = Table(
    "well_licences", metadata,
    Column("licence_number", String(20), nullable=False),
    Column("ba_code", String(10), nullable=False),
    Column("licence_status", String(40)),        # Issued, Amended, Suspension, Abandoned, RecCertified...
    Column("licence_status_date", String(10)),   # "2015-01-30"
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
    Column("volume_unit", String(20)),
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
    Index("ix_inactive_wells_ba", "ba_code"),
)

# What each source has stored, so an update knows what is missing or unchanged
loads = Table(
    "loads", metadata,
    Column("source", String(50), primary_key=True),
    Column("unit", String(20), primary_key=True),  # what one download covers, e.g. the month "2026-08"
    Column("loaded_at", String(19), nullable=False),
    Column("rows", Integer, nullable=False),
    Column("fingerprint", String(64)),             # SHA-256 of the downloaded file
)


@lru_cache(maxsize=None)
def get_engine(url=DATABASE_URL):
    """The database connection for `url`, with any missing tables created on first use."""
    if url.startswith("sqlite:///"):
        os.makedirs(os.path.dirname(url[len("sqlite:///"):]), exist_ok=True)
    engine = create_engine(url)
    metadata.create_all(engine)
    return engine
