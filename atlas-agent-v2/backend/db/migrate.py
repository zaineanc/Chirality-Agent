# Bringing an existing database up to the table definitions without losing its rows: columns added after a
# table was made (ADDED_COLUMNS) and primary keys declared later (2026-10-30). get_engine() runs both.
from sqlalchemy import inspect, text
from .metadata import metadata
from .rows import data_columns


# Columns added to tables after they were first created: create_all only creates missing tables, so these are
# added to an existing table on first use: (table, column, SQL type, default for the existing rows)
ADDED_COLUMNS = [("volumes", "province", "VARCHAR(2)", "'AB'")]


def _add_missing_columns(engine):
    inspector = inspect(engine)
    for table, column, sql_type, default in ADDED_COLUMNS:
        if inspector.has_table(table) and column not in {c["name"] for c in inspector.get_columns(table)}:
            add = "ADD"  # SQL Server has no COLUMN keyword
            if engine.dialect.name == "sqlite":
                add = "ADD COLUMN"
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE {table} {add} {column} {sql_type} NOT NULL DEFAULT {default}"))


def _add_missing_keys(engine):
    """Give tables made before their primary key was declared (2026-10-30: 14 tables had none) that key: each is
    rebuilt in place with its rows, in one transaction, so no update is needed. SQLite only: it can't add a key to an
    existing table, and other databases are created with their keys. A row whose key repeats an earlier one is left
    out and counted (none in the data when the keys were chosen)."""
    if engine.dialect.name != "sqlite":
        return
    inspector = inspect(engine)
    for table in metadata.sorted_tables:
        if not inspector.has_table(table.name):
            continue
        stored = inspector.get_pk_constraint(table.name).get("constrained_columns") or []
        wanted = [c.name for c in table.primary_key.columns]
        if not wanted or stored == wanted:
            continue
        kept = [c["name"] for c in inspector.get_columns(table.name)]
        columns = ", ".join(c for c in data_columns(table) if c in kept)
        indexes = [i["name"] for i in inspector.get_indexes(table.name)]  # they move with the rename; names needed again
        old = f"{table.name}__without_key"
        with engine.connect() as conn:
            # An explicit transaction: SQLite's driver would otherwise commit the RENAME at once (it only opens one at a
            # data change), and a failure part-way would leave the table under its temporary name
            conn.exec_driver_sql("BEGIN")
            try:
                conn.exec_driver_sql(f'ALTER TABLE "{table.name}" RENAME TO "{old}"')
                for name in indexes:
                    conn.exec_driver_sql(f'DROP INDEX IF EXISTS "{name}"')
                table.create(conn)
                before = conn.exec_driver_sql(f'SELECT COUNT(*) FROM "{old}"').scalar()
                conn.exec_driver_sql(f'INSERT OR IGNORE INTO "{table.name}" ({columns}) SELECT {columns} FROM "{old}"')
                after = conn.exec_driver_sql(f'SELECT COUNT(*) FROM "{table.name}"').scalar()
                conn.exec_driver_sql(f'DROP TABLE "{old}"')
                conn.exec_driver_sql("COMMIT")
            except BaseException:
                conn.exec_driver_sql("ROLLBACK")
                raise
        message = f"[db] {table.name}: primary key ({', '.join(wanted)}) added, {after:,} rows"
        if before != after:
            message += f", {before - after:,} repeated keys left out"
        print(message)


def _recreate_stale_empty_tables(engine):
    """An empty table made from an older definition (a column added since, before any update filled it: 2026-11-13,
    bc_well_metrics made by an app started mid-change) is dropped and made again from the current definition.
    create_all never changes a table that exists, and with no rows nothing is lost. Tables with rows are left alone."""
    inspector = inspect(engine)
    for table in metadata.sorted_tables:
        if not inspector.has_table(table.name):
            continue
        stored = {c["name"] for c in inspector.get_columns(table.name)}
        if {c.name for c in table.columns} <= stored:
            continue
        with engine.begin() as conn:
            if conn.execute(text(f'SELECT 1 FROM "{table.name}"')).first() is not None:
                continue
            table.drop(conn)
            table.create(conn)
        print(f"[db] {table.name}: empty table made again with its current columns")
