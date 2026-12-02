"""Gold: the Transfers page's wells and pipelines (well_transfers, transfer_pipelines), stored by the update right after
facility_transfers. The rows are worked out by the Transfers page's own code (app/pages/acquisitions.py), so the page,
its CSVs and the exports all show the same thing; storing them means the app reads them instead of spending ~30 s
working them out when it starts, and they sit in the database beside the rest of the gold tables."""
from datetime import datetime
import pandas as pd
from sqlalchemy import select, delete, insert
from ...db import get_engine, loads, well_transfers, transfer_pipelines

SOURCE = "transfer_assets"  # its `loads` record: the app trusts the tables only when this is newer than facility_transfers'
CHUNK = 20_000              # rows per insert (the real database has ~600k well rows)


def _records(frame, columns):
    """The frame's `columns` as a list of dicts with plain Python values (None for missing), for any database driver."""
    frame = frame[columns].astype(object)
    frame = frame.where(frame.notna(), None)
    records = []
    for row in frame.values.tolist():
        record = {}
        for name, value in zip(columns, row):
            if hasattr(value, "item"):  # a numpy scalar
                value = value.item()
            record[name] = value
        records.append(record)
    return records


def _insert(conn, table, records):
    for start in range(0, len(records), CHUNK):
        conn.execute(insert(table), records[start:start + CHUNK])


def build_transfer_assets():
    """Rebuild well_transfers and transfer_pipelines (and their `loads` record) in one transaction.
    Returns (well rows, pipeline rows)."""
    from ...app.pages import acquisitions as A  # the page's code works the rows out; imported here to keep imports light
    with get_engine().connect() as conn:
        wells, _ = A._compute_well_transfers(conn)
        pipes = A._compute_transfer_pipelines(conn, wells)
    well_rows = _records(wells, A.STORED_WELL_FIELDS)
    pipe_rows = _records(pipes, A.PIPE_TRANSFER_FIELDS)
    with get_engine().begin() as conn:
        conn.execute(delete(well_transfers))
        conn.execute(delete(transfer_pipelines))
        _insert(conn, well_transfers, well_rows)
        _insert(conn, transfer_pipelines, pipe_rows)
        conn.execute(delete(loads).where(loads.c.source == SOURCE))
        conn.execute(insert(loads).values(source=SOURCE, unit="table", rows=len(well_rows), fingerprint=None,
                                          loaded_at=datetime.now().isoformat(timespec="seconds")))
    print(f"[transfers] stored {len(well_rows):,} well rows and {len(pipe_rows):,} pipeline rows")
    return len(well_rows), len(pipe_rows)
