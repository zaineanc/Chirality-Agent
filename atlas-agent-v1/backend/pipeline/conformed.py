# Conformed tables: one table per kind of data (incidents, ...), rebuilt from each source's own table after the sources
# and company groups load, before gold. Each source keeps its own table as published (AER's `incidents` holds every
# column AER gives); the conformed table holds the columns every source can fill, under `source` and `province`, so the
# report, the summaries and the Incidents page read one table and never branch by province. No heavy imports.
from datetime import datetime
import pandas as pd
from sqlalchemy import delete, insert, select
from .. import alerts
from ..db import get_engine, incidents, incident_events, loads
from .silver import records

SOURCE = "conformed"  # the `loads` record of the rebuild


def _aer_incidents(conn):
    """AER's releases (the `incidents` table) in incident_events' columns, values unchanged."""
    i = incidents.c
    df = pd.read_sql(select(i.incident_number, i.incident_date, i.ba_code, i.licensee_name, i.source, i.cause_category,
                            i.cause_type, i.failure_type, i.substance, i.volume_released, i.volume_unit, i.location), conn)
    return pd.DataFrame({
        "source": "aer", "incident_id": df.incident_number, "province": "AB", "date": df.incident_date,
        "operator_ba": df.ba_code, "operator_name": df.licensee_name, "site_type": df.source,
        "cause_category": df.cause_category, "cause": df.cause_type, "failure_type": df.failure_type,
        "substance": df.substance, "volume_released": df.volume_released, "volume_unit": df.volume_unit,
        "latitude": None, "longitude": None, "location": df.location})


TABLES = {incident_events: [_aer_incidents]}  # each conformed table and the functions that read each source into it


def incident_rows(ba_codes, source=None):
    """incident_events rows for these BA codes (one source's, or all)."""
    i = incident_events.c
    query = select(incident_events).where(i.operator_ba.in_(sorted(ba_codes)))
    with get_engine().connect() as conn:
        return pd.read_sql(query.where(i.source == source) if source else query, conn)


def build_conformed():
    """Rebuild every conformed table from the sources' tables, with a `loads` record, in one transaction. Returns the
    rows written."""
    rows = 0
    with get_engine().begin() as conn:
        for table, readers in TABLES.items():
            df = pd.concat([read(conn) for read in readers], ignore_index=True)
            conn.execute(delete(table))
            if len(df):
                conn.execute(insert(table), records(df[[c.name for c in table.columns]]))
            rows += len(df)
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
