# Conformed tables: one table per kind of data (incidents, the map's wells, facilities, pipelines and inactive wells,
# BC's per-well production), rebuilt from each source's own table after the sources and company groups load, before
# gold. Each source keeps its own table as published (AER's `incidents` holds every column AER gives); the conformed
# table holds the columns every source can fill, under `source` and `province`, so the report, the summaries, the
# Incidents page and the map read one table and never branch by province. No heavy imports.
from datetime import datetime
import pandas as pd
from sqlalchemy import delete, insert, select
from ...core import alerts
from ...db import (get_engine, incidents, incident_events, loads, bc_incidents, company_links, well_locations,
                  facility_locations, pipeline_segments, inactive_well_events, well_production)
from . import conformed_map as M
from ..common.silver import records

SOURCE = "conformed"  # the `loads` record of the rebuild


def _aer_incidents(conn):
    """AER's releases (the `incidents` table) in incident_events' columns, values unchanged."""
    i = incidents.c
    df = pd.read_sql(select(i.incident_number, i.incident_date, i.ba_code, i.licensee_name, i.source, i.cause_category,
                            i.cause_type, i.failure_type, i.substance, i.volume_released, i.volume_unit, i.location), conn)
    points = M.aer_release_points(conn)  # the AER release file's point for each incident number
    return pd.DataFrame({
        "source": "aer", "incident_id": df.incident_number, "province": "AB", "date": df.incident_date,
        "operator_ba": df.ba_code, "operator_name": df.licensee_name, "site_type": df.source,
        "cause_category": df.cause_category, "cause": df.cause_type, "failure_type": df.failure_type,
        "substance": df.substance, "volume_released": df.volume_released, "volume_unit": df.volume_unit,
        "latitude": df.incident_number.map(points.latitude), "longitude": df.incident_number.map(points.longitude),
        "location": df.location})


def _bc_incidents(conn):
    """BC Energy Regulator pipeline incidents (bc_incidents) in incident_events' columns: the permit holder's code is its
    company_links match (None when its name has none); BCER's cause is the category, its description the cause."""
    cl = company_links.c
    df = pd.read_sql(select(bc_incidents), conn)
    links = pd.read_sql(select(cl.published_name, cl.ba_code).where((cl.source == "bcer_registers") & cl.ba_code.isnot(None)), conn)
    code = df.permit_holder.map(links.drop_duplicates("published_name").set_index("published_name").ba_code)
    return pd.DataFrame({
        "source": "bcer", "incident_id": df.incident_id, "province": "BC", "date": df.date, "operator_ba": code,
        "operator_name": df.permit_holder, "site_type": df.site_type, "cause_category": df.cause,
        "cause": df.cause_description.str[:400], "failure_type": None, "substance": df["product"],
        "volume_released": df.volume_m3, "volume_unit": df.volume_m3.notna().map({True: "m3", False: None}),
        "latitude": df.latitude, "longitude": df.longitude, "location": None})


TABLES = {incident_events: [_aer_incidents, _bc_incidents, M.sk_incident_rows]}  # each table and its sources' readers


def _map_tables(conn):
    """The map's tables, every province: wells first (facilities without coordinates are placed at them)."""
    wells = M.well_location_rows(conn)
    return {well_locations: wells, facility_locations: M.facility_location_rows(conn, wells),
            pipeline_segments: M.pipeline_rows(conn), inactive_well_events: M.inactive_rows(conn)}


def ensure_built(engine=None):
    """Builds the conformed tables the first time they're read if no update has built them yet (right after this code
    reaches a database, the table exists but is empty: reports would count 0 releases). Reads local tables only.
    `engine` = the reader's own database, so the check and the build never reach another one."""
    engine = engine or get_engine()
    with engine.connect() as conn:
        built = conn.execute(select(loads.c.source).where(loads.c.source == SOURCE)).first()
    if not built:
        build_conformed(engine)


def incident_rows(ba_codes, source=None):
    """incident_events rows for these BA codes (one source's, or all)."""
    ensure_built()
    i = incident_events.c
    query = select(incident_events).where(i.operator_ba.in_(sorted(ba_codes)))
    with get_engine().connect() as conn:
        return pd.read_sql(query.where(i.source == source) if source else query, conn)


def build_conformed(engine=None):
    """Rebuild every conformed table from the sources' tables, with a `loads` record, in one transaction. Returns the
    rows written."""
    rows = 0
    with (engine or get_engine()).begin() as conn:
        built = {table: pd.concat([read(conn) for read in readers], ignore_index=True) for table, readers in TABLES.items()}
        built.update(_map_tables(conn))
        for table, df in built.items():
            conn.execute(delete(table))
            if len(df):
                conn.execute(insert(table), records(df[[c.name for c in table.columns]]))
            rows += len(df)
        # BC's per-well production joins AB's and SK's (written by the Petrinex volumes step): only BC's rows replaced
        bc = M.bc_production_rows(conn)
        conn.execute(delete(well_production).where(well_production.c.province == "BC"))
        if len(bc):
            conn.execute(insert(well_production), records(bc[[c.name for c in well_production.columns]]))
        rows += len(bc)
        conn.execute(delete(loads).where(loads.c.source == SOURCE))
        conn.execute(insert(loads).values(source=SOURCE, unit="conformed", rows=rows,
                                          loaded_at=datetime.now().isoformat(timespec="seconds")))
    print(f"[conformed] {rows:,} rows rebuilt")
    return rows


def build_conformed_safely():
    """build_conformed for the update: a failure keeps the previous tables and is recorded (returns False)."""
    try:
        build_conformed()
        return True
    except Exception as e:
        print(f"[conformed] Rebuild failed [{alerts.record(SOURCE, e).code}], keeping the previous tables: {e}")
        return False
