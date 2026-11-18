"""Moving the per-well and per-facility monthly volumes (well_production, facility_volumes) between the database and
the volume store's Parquet files (volume_store.py).

Menu 12, move_to_parquet: an older SQLite install keeps both tables in the database (~0.9 GB of a 2 GB file); this
copies them to Parquet one province × month at a time, checks every month against the database (rows, the sum of every
volume, distinct keys), and only then switches Atlas to the files (each table's lake folder gets its ready marker).
The old tables stay until the user answers yes; then they're dropped and the file compacted if there is free disk for
it. Run again later, it only asks about the old tables.

Menu 13, move_to_database: the other way, into the database Atlas is set to use: the way back, or onto a company SQL
Server after switching DB_TYPE. The copy is checked the same way, then the ready markers are removed."""
import os
import shutil
from dataclasses import dataclass, field

import pandas as pd
from sqlalchemy import Float, inspect, text

from . import get_engine, metadata, volume_store as VS
from .tables_downloaded import facility_volumes, well_production

TABLES = (well_production, facility_volumes)
# The old tables, when the user keeps them, are renamed: they stop being updated, so under their own names a lost marker
# would make Atlas read (and menu 12 copy back) out-of-date numbers
BACKUP = "_before_parquet"
TOLERANCE = 1e-9  # relative, for sums of volumes


@dataclass
class CopyReport:
    table: str
    partitions: int = 0
    rows: int = 0
    mismatches: list = field(default_factory=list)  # "AB 2026-07" for each month that doesn't match


def _has_table(engine, table):
    return inspect(engine).has_table(table.name)


def _summary(df, table):
    """What a month is checked by: its rows, the sum of each volume column, how many distinct keys."""
    key = [c.name for c in table.primary_key.columns]
    sums = {c.name: float(df[c.name].fillna(0).sum()) for c in table.columns if isinstance(c.type, Float)}
    return len(df), sums, len(df.drop_duplicates(key))


def _same(a, b):
    (rows_a, sums_a, keys_a), (rows_b, sums_b, keys_b) = a, b
    close = all(abs(sums_a[k] - sums_b[k]) <= TOLERANCE * max(1.0, abs(sums_a[k]), abs(sums_b[k])) for k in sums_a)
    return rows_a == rows_b and keys_a == keys_b and close


def _month(table, province, month):
    return {"province": province, VS.LAKE_TABLES[table.name]: month}


def verify_table(table, source, target, engine):
    """The months ("AB 2026-07") where the target store doesn't match the source: missing, extra or different."""
    with engine.connect() as conn:
        held = set(VS.partitions(conn, table, kind=source)) | set(VS.partitions(conn, table, kind=target))
        bad = []
        for province, month in sorted(held):
            a = VS.read(conn, table, filters=_month(table, province, month), kind=source)
            b = VS.read(conn, table, filters=_month(table, province, month), kind=target)
            if not _same(_summary(a, table), _summary(b, table)):
                bad.append(f"{province} {month}")
    return bad


def copy_table(table, source, target, engine):
    """Copy every month of `table` from one store ("database" | "parquet") to the other, then check it. Months the
    target holds that the source doesn't are removed, so the two end up the same."""
    report = CopyReport(table.name)
    with engine.connect() as conn:
        source_parts = VS.partitions(conn, table, kind=source)
        stale = set(VS.partitions(conn, table, kind=target)) - set(source_parts)
    for (province, month) in sorted(source_parts):
        with engine.begin() as conn:
            df = VS.read(conn, table, filters=_month(table, province, month), kind=source)
            report.rows += VS.replace_month(conn, table, province, month, df, kind=target)
            report.partitions += 1
    for (province, month) in sorted(stale):
        with engine.begin() as conn:
            VS.replace_month(conn, table, province, month, pd.DataFrame(), kind=target)
    report.mismatches = verify_table(table, source, target, engine)
    return report


def _vacuum(engine):
    with engine.connect() as conn:
        conn.exec_driver_sql("VACUUM")


def _checkpoint(engine):
    """Write SQLite's WAL file back into the database (it can hold a gigabyte), so the copy reads one settled file."""
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")


def _backups(engine):
    names = set(inspect(engine).get_table_names())
    return [t.name + BACKUP for t in TABLES if t.name + BACKUP in names]


def _rename_old_tables(engine):
    """The old tables under their kept names (see BACKUP); one already kept before is replaced by the newer copy."""
    with engine.begin() as conn:
        for table in TABLES:
            if _has_table(engine, table):
                conn.execute(text(f"DROP TABLE IF EXISTS {table.name}{BACKUP}"))
                conn.execute(text(f"ALTER TABLE {table.name} RENAME TO {table.name}{BACKUP}"))


def _remove_old_tables(engine, ask):
    path = engine.url.database
    kept = _backups(engine)
    answer = ask("Remove the old tables from the database and compact it now? [y/N] ").strip().lower()
    if answer != "y":
        print(f"Kept the old tables as {' and '.join(kept)} (unused, no longer updated). Run menu 12 again to remove them.")
        return
    with engine.begin() as conn:
        for name in kept:
            conn.execute(text(f"DROP TABLE IF EXISTS {name}"))
    print(f"Removed {' and '.join(kept)} from the database.")
    size = os.path.getsize(path)
    free = shutil.disk_usage(os.path.dirname(os.path.abspath(path))).free
    if free < size:
        print(f"Not compacted: compacting needs about {size / 1e9:,.1f} GB free, {free / 1e9:,.1f} GB is. The space "
              "is reused by later updates; free some disk and run menu 12 again to compact.")
        return
    print("Compacting the database (a few minutes for a large file)...")
    _vacuum(engine)
    print(f"Database file: {size / 1e6:,.0f} MB -> {os.path.getsize(path) / 1e6:,.0f} MB")


def move_to_parquet(engine=None, ask=input):
    """Menu 12. Returns True when Atlas reads the volumes from Parquet files afterwards (or there was nothing to do)."""
    engine = engine or get_engine()
    if engine.dialect.name != "sqlite":
        print("Menu 12 is for a local SQLite database. With SQL Server / Azure SQL the volumes stay in the database.")
        return False
    old = [t for t in TABLES if _has_table(engine, t)]
    if not old and not _backups(engine):
        print("Nothing to move: the per-well and per-facility volumes are already in Parquet files "
              f"({VS.lake_dir(engine)}).")
        return True
    if not all(VS.is_ready(engine, t) for t in TABLES):
        _checkpoint(engine)
        print(f"Copying the per-well and per-facility volumes to Parquet files in {VS.lake_dir(engine)}...")
        for table in TABLES:
            if _has_table(engine, table):
                report = copy_table(table, "database", "parquet", engine)
            else:
                report = CopyReport(table.name)  # nothing to copy: an empty report
            if report.mismatches:
                print(f"  [x] {table.name}: {len(report.mismatches)} months don't match the database "
                      f"({', '.join(report.mismatches[:5])}). Nothing switched; the database is unchanged.")
                for t in TABLES:
                    VS.unmark_ready(engine, t)
                return False
            print(f"  [ok] {table.name}: {report.rows:,} rows in {report.partitions} files, every month checked")
        for table in TABLES:
            with engine.connect() as conn:
                VS.mark_ready(engine, table, sum(VS.partitions(conn, table, kind="parquet").values()))
        size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(VS.lake_dir(engine)) for f in fs)
        print(f"Atlas now reads them from the Parquet files ({size / 1e6:,.0f} MB).")
    _rename_old_tables(engine)
    _remove_old_tables(engine, ask)
    VS.clear_store_cache()
    return True


def move_to_database(engine=None, ask=input):
    """Menu 13. Returns True when the database holds the volumes afterwards (and Atlas reads them from it)."""
    engine = engine or get_engine()
    with engine.connect() as conn:
        held = {t.name: sum(VS.partitions(conn, t, kind="parquet").values()) for t in TABLES}
    if not any(held.values()):
        print(f"Nothing to copy: no Parquet volume files in {VS.lake_dir(engine)}.")
        return False
    metadata.create_all(engine, tables=list(TABLES))
    print(f"Copying the Parquet volume files into the database ({engine.url.get_backend_name()})...")
    for table in TABLES:
        report = copy_table(table, "parquet", "database", engine)
        if report.mismatches:
            print(f"  [x] {table.name}: {len(report.mismatches)} months don't match the files "
                  f"({', '.join(report.mismatches[:5])}). Atlas still reads the files.")
            return False
        print(f"  [ok] {table.name}: {report.rows:,} rows, every month checked")
    for table in TABLES:
        VS.unmark_ready(engine, table)
    if os.environ.get("VOLUME_STORE", "").strip().lower() == "parquet":
        print("VOLUME_STORE=parquet is set in .env: change it to database (or remove it) for Atlas to read the database.")
    else:
        print("Atlas now reads the volumes from the database. The Parquet files are kept; delete the folder when you "
              f"no longer need them ({VS.lake_dir(engine)}).")
    return True
