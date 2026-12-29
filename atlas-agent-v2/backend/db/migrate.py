# Bringing an existing database up to the table definitions without losing its rows: columns added after a
# table was made (ADDED_COLUMNS), primary keys declared later (2026-10-30) and text columns an older definition made
# numbers (2026-12-22), and tables of removed features dropped (2026-12-29). get_engine() runs them all.
from sqlalchemy import String, Text, inspect, text
from .metadata import metadata
from .rows import data_columns


# Columns added to tables after they were first created: create_all only creates missing tables, so these are
# added to an existing table on first use: (table, column, SQL type, default for the existing rows; None = left
# empty, the column allows NULL). A new column on an existing table must be listed here as well as in its definition.
ADDED_COLUMNS = [("volumes", "province", "VARCHAR(2)", "'AB'"),
                 ("update_runs", "steps", "TEXT", None),          # 2026-12-29: each step's time
                 ("update_runs", "inputs", "VARCHAR(64)", None)]  # 2026-12-29: what the later steps were built from


def _add_missing_columns(engine):
    inspector = inspect(engine)
    for table, column, sql_type, default in ADDED_COLUMNS:
        if inspector.has_table(table) and column not in {c["name"] for c in inspector.get_columns(table)}:
            add = "ADD"  # SQL Server has no COLUMN keyword
            if engine.dialect.name == "sqlite":
                add = "ADD COLUMN"
            with engine.begin() as conn:
                if default is None:
                    conn.execute(text(f"ALTER TABLE {table} {add} {column} {sql_type}"))
                else:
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
        columns = [c for c in data_columns(table) if c in kept]
        before, after = _rebuild(engine, inspector, table, columns, columns, "INSERT OR IGNORE")
        message = f"[db] {table.name}: primary key ({', '.join(wanted)}) added, {after:,} rows"
        if before != after:
            message += f", {before - after:,} repeated keys left out"
        print(message)


NUMBER_TYPES = ("INT", "REAL", "FLOA", "DOUB", "NUM", "DEC")


def _fix_text_columns(engine):
    """A text column an older definition made a number (the BC stage labels were FLOAT before rules_version 2 kept them
    as filed text; create_all never changes a table that exists) is rebuilt as text, in one transaction. SQLite stored
    a filed "3" there as 3.0: whole numbers go back to "3", other values as they read. SQLite only (other databases
    are created from the current definitions). Rerun the update to restore labels exactly as filed (e.g. "03")."""
    if engine.dialect.name != "sqlite":
        return
    inspector = inspect(engine)
    for table in metadata.sorted_tables:
        if not inspector.has_table(table.name):
            continue
        stored = {c["name"]: str(c["type"]).upper() for c in inspector.get_columns(table.name)}
        wrong = [c.name for c in table.columns if c.name in stored and isinstance(c.type, (String, Text))
                 and any(k in stored[c.name] for k in NUMBER_TYPES)]
        if not wrong:
            continue
        columns = [c.name for c in table.columns if c.name in stored]
        values = []
        for name in columns:
            if name in wrong:
                column = f'"{name}"'
                values.append(f"CASE WHEN typeof({column}) = 'real' AND {column} = CAST({column} AS INTEGER) "
                              f"THEN CAST(CAST({column} AS INTEGER) AS TEXT) ELSE {column} END")
            else:
                values.append(f'"{name}"')
        _, after = _rebuild(engine, inspector, table, columns, values, "INSERT")
        print(f"[db] {table.name}: {', '.join(wrong)} made text, {after:,} rows")


def _rebuild(engine, inspector, table, columns, values, insert):
    """Make `table` again from its current definition with its rows: renamed aside, created, rows copied (`values`, SQL
    expressions in the order of `columns`, with `insert` = "INSERT" or "INSERT OR IGNORE"), the old one dropped, all in
    one transaction. Returns (rows before, rows after)."""
    indexes = [i["name"] for i in inspector.get_indexes(table.name)]  # they move with the rename; names needed again
    old = f"{table.name}__old"
    targets = ", ".join(f'"{c}"' for c in columns)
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
            conn.exec_driver_sql(f'{insert} INTO "{table.name}" ({targets}) SELECT {", ".join(values)} FROM "{old}"')
            after = conn.exec_driver_sql(f'SELECT COUNT(*) FROM "{table.name}"').scalar()
            conn.exec_driver_sql(f'DROP TABLE "{old}"')
            conn.exec_driver_sql("COMMIT")
        except BaseException:
            conn.exec_driver_sql("ROLLBACK")
            raise
    return before, after


# Tables of features that were removed, with the `loads` name they were recorded under: dropped on first use
RETIRED_TABLES = [("insitu_presentations", "aer_insitu")]   # the in-situ presentations (vector search, 2026-11-30)


def _drop_retired_tables(engine):
    """Drop the tables in RETIRED_TABLES and their `loads` records, if the database still has them."""
    inspector = inspect(engine)
    for table, source in RETIRED_TABLES:
        if not inspector.has_table(table):
            continue
        with engine.begin() as conn:
            conn.execute(text(f'DROP TABLE "{table}"'))
            if inspector.has_table("loads"):
                conn.execute(text("DELETE FROM loads WHERE source = :source"), {"source": source})
        print(f"[db] {table}: dropped (a removed feature's table)")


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
