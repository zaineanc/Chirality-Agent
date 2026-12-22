"""Copy Atlas's tables from one database to another: the one-time move from the local SQLite file to PostgreSQL (or any
database connection.py supports). The per-well and per-facility volumes stay in the Parquet lake (data/lake), which
PostgreSQL reads as SQLite does (volume_store.py); only the tables are copied.

    python -m backend.db.copy_database                 # data/atlas.db -> the database in .env (asks first)
    python -m backend.db.copy_database --to <url>      # or name the target; --from <url> names the source

Every table is replaced in its own transaction (its rows deleted, then copied in chunks) and its row count checked
against the source's; a table that fails rolls back and the copy stops with its name. Rerunning is safe. Takes the run
lock, so it never overlaps an update."""
import argparse
import sys
import time

from sqlalchemy import Integer, String, Text, func, inspect, select, text

CHUNK = 20_000  # rows per insert batch


def _source_columns(source, table):
    """The table's columns the source has (an older database can lack a column added since: it stays empty)."""
    have = {c["name"] for c in inspect(source).get_columns(table.name)}
    return [c for c in table.columns if c.name in have]


def _as_text(value):
    """A number found in a text column, as text: a whole number without ".0" (the filed "1", not "1.0")."""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _as_stored(row, text_columns):
    """A text column in an older SQLite file can still be declared a number (the BC stage labels were FLOAT before
    rules_version 2 kept them as text; create_all never changes a table that exists), so SQLite stored "1" as 1.0.
    PostgreSQL makes the column text, and the value goes in as text."""
    if not text_columns:
        return row
    row = dict(row)
    for name in text_columns:
        value = row[name]
        if value is not None and not isinstance(value, str):
            row[name] = _as_text(value)
    return row


def _copy_table(source, target, table, chunk):
    """Replace `table` in the target with the source's rows; returns the row count."""
    columns = _source_columns(source, table)
    names = [c.name for c in columns]
    text_columns = [c.name for c in columns if isinstance(c.type, (String, Text))]
    copied = 0
    with source.connect() as src, target.begin() as dst:
        dst.execute(table.delete())
        result = src.execution_options(stream_results=True).execute(select(*columns))
        while True:
            rows = result.mappings().fetchmany(chunk)
            if not rows:
                break
            dst.execute(table.insert(), [_as_stored(r, text_columns) for r in rows])
            copied += len(rows)
        stored = dst.execute(select(func.count()).select_from(table)).scalar()
        expected = src.execute(select(func.count()).select_from(table)).scalar()
        if stored != expected:
            raise RuntimeError(f"{table.name}: {stored:,} rows stored, the source has {expected:,}")
        _reset_sequence(dst, table, names)
    return copied


def _reset_sequence(conn, table, names):
    """PostgreSQL hands out generated ids from a sequence that copied rows don't advance: move it past the largest id,
    so the next row the app adds doesn't collide."""
    if conn.dialect.name != "postgresql":
        return
    keys = list(table.primary_key.columns)
    if len(keys) != 1 or not isinstance(keys[0].type, Integer) or keys[0].name not in names:
        return
    sequence = conn.execute(text("SELECT pg_get_serial_sequence(:t, :c)"),
                            {"t": table.name, "c": keys[0].name}).scalar()
    if sequence:
        conn.execute(text(f"SELECT setval('{sequence}', COALESCE((SELECT MAX(\"{keys[0].name}\") FROM "
                          f"\"{table.name}\"), 0) + 1, false)"))


def copy_database(source_url, target_url, chunk=CHUNK, out=print):
    """Copy every Atlas table the source has into the target (created there if missing). Returns {table: rows}."""
    from . import get_engine, metadata
    from .connection import make_engine
    from .volume_store import LAKE_TABLES, store_kind
    if str(source_url) == str(target_url):
        raise ValueError("The source and the target are the same database")
    source = make_engine(source_url)
    target = get_engine(target_url)
    present = set(inspect(source).get_table_names())
    lake = store_kind(target) == "parquet"
    counts = {}
    started = time.monotonic()
    for table in metadata.sorted_tables:
        if table.name not in present:
            continue
        if lake and table.name in LAKE_TABLES:
            with source.connect() as conn:
                held = conn.execute(select(func.count()).select_from(table)).scalar()
            if held:
                raise RuntimeError(f"{table.name}: the source holds {held:,} rows in the database, but the target "
                                   "keeps volumes in the Parquet lake. Set VOLUME_STORE=database to copy them.")
            continue
        table_started = time.monotonic()
        counts[table.name] = _copy_table(source, target, table, chunk)
        out(f"  {table.name}: {counts[table.name]:,} rows in {time.monotonic() - table_started:.1f} s")
    source.dispose()
    out(f"Copied {len(counts)} tables, {sum(counts.values()):,} rows in {time.monotonic() - started:.0f} s")
    return counts


def main(argv=None):
    from ..core.run_lock import Busy, RunLock
    from .connection import LOCAL_SQLITE_URL, DatabaseSettings, database_url, describe
    from sqlalchemy.engine import make_url
    parser = argparse.ArgumentParser(description="Copy Atlas's tables into another database.")
    parser.add_argument("--from", dest="source", default=LOCAL_SQLITE_URL, help="source URL (default: data/atlas.db)")
    parser.add_argument("--to", dest="target", help="target URL (default: the database in .env)")
    parser.add_argument("--yes", action="store_true", help="don't ask before replacing the target's tables")
    args = parser.parse_args(argv)
    target = args.target
    shown = None
    if not target:
        settings = DatabaseSettings.from_env()
        target = database_url(settings)
        shown = describe(settings)
    if shown is None:
        shown = make_url(target).render_as_string(hide_password=True)
    print(f"From: {make_url(args.source).render_as_string(hide_password=True)}")
    print(f"To:   {shown}")
    if not args.yes:
        answer = input("This replaces every Atlas table in the target. Continue? [y/n] ").strip().lower()
        if answer != "y":
            print("Nothing copied.")
            return 1
    try:
        with RunLock("copy the database", "terminal"):
            copy_database(args.source, target)
    except Busy as e:
        print(e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
