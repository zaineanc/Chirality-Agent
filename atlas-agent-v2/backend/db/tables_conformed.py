# Conformed tables (pipeline step 3): one table per kind of thing, every province.
from sqlalchemy import Table, Column, String, Float, Index, Text
from .metadata import metadata

# Conformed (backend/pipeline/step3_conformed/conformed.py): one table per kind of data, rebuilt from each source's own table after the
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

# Conformed (pipeline/step3_conformed/conformed.py): every province's map data in one shape, rebuilt after the sources. A map well is a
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


# Every province's frac water by source, in one vocabulary (step3_conformed/conformed_water.py; design
# docs/superpowers/specs/2026-12-29-water-design.md). AB: one row per filed water source of a job (AER frac water
# sources), with the straight-line haul from the filed source point to the well; BC: per completion date, the saline
# and fresh water pumped (the filed m³ split where given, else each stage's base fluid). No point, no haul.
frac_water = Table(
    "frac_water", metadata,
    Column("province", String(2), primary_key=True),
    Column("source_id", String(80), primary_key=True),     # AB "<uwi>|<seq>"; BC "<wa_num>|<date>|<kind>"
    Column("licence", String(10)),                         # the join key (core.provinces.licence_key)
    Column("uwi", String(30)),
    Column("date", String(10)),                            # AB the filing date; BC the completion date
    Column("operator_ba", String(10)),                     # AB the filer; BC the well's operator today
    Column("kind", String(20)),                            # fresh_surface, fresh_ground, fresh, saline, reused, central,
                                                           # wastewater, municipal, other
    Column("source_type", String(120)),                    # as filed (AB source type; BC "filed split" / base fluid)
    Column("water_m3", Float),
    Column("latitude", Float),                             # the source point (AB)
    Column("longitude", Float),
    Column("haul_km", Float),                              # straight line, source point to well
    Column("supplier", String(200)),
    Column("permit_id", String(120)),                      # AB the water diversion authorization
    Column("permit_type", String(120)),
    Index("ix_frac_water_licence", "province", "licence"),
)
