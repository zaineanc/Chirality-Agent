"""The volume store: the only code that reads or writes the two largest tables, the per-well monthly volumes
(`well_production`, ~11.5M rows) and the per-facility monthly volumes (`facility_volumes`, ~5M rows).

Two stores behind one interface:
- **parquet** (SQLite installs): one Parquet file per table × province × month in a lake folder,
  `<lake>/<table>/province=<XX>/<month>.parquet`, every column in each file, rows sorted by the table's primary key,
  read with DuckDB. About a sixth of the space the tables took in SQLite, and bulk reads ~3× faster (measured on a copy
  of the real database, 2026-11-05).
- **database** (SQL Server / Azure SQL, or `VOLUME_STORE=database`): the tables in the database, through SQLAlchemy.

Which one (`store_kind`): `.env` VOLUME_STORE if set; SQL Server / Azure SQL → database; SQLite → parquet once the lake
is marked ready (menu 12 moves the old tables there) or when the database holds no rows in either table (a fresh
install), otherwise database (an install not moved yet keeps working on SQLite). Where the lake is (`lake_dir`):
LAKE_DIR if set, else beside the SQLite file (`data/lake` for Atlas's own database, its own folder for a copy or a test
database), else `data/lake`.

Writes replace a whole month or a whole province: the new file (or folder) is written beside the old one and swapped
in, retried while Windows reports the file in use, before the caller's transaction commits; if that transaction fails,
its `loads` record isn't written, so the next update writes the month again. Reads return rows in primary-key order (as
SQLite's key-ordered tables did), as pandas frames typed like the table. DuckDB and pyarrow load on first use only."""
import json
import os
import re
import shutil
import tempfile
import threading
import time
import uuid
from collections import namedtuple

import pandas as pd
from sqlalchemy import Float, Integer, delete, func, insert, inspect, select

from ..core.config import DATA_DIR

LAKE_TABLES = {"well_production": "month", "facility_volumes": "production_month"}  # table -> its month column
ROW_GROUP = 10_000   # rows per Parquet row group: small enough that one well's or facility's rows are found quickly
IN_CHUNK = 500       # values per IN (...) list against a database (SQL Server accepts 2,100 parameters per statement)
INSERT_BATCH = 50_000
RETRIES, RETRY_WAIT = 5, 0.2   # a file Windows reports in use (a reader has it open): tries and seconds between them
READY = "_ready.json"
Range = namedtuple("Range", "lo hi")  # a filter: lo <= value < hi
_PROVINCE_DIR = re.compile(r"^province=([A-Z]{2})$")
_kinds, _lock, _duck = {}, threading.Lock(), {}


# ── Which store, and where the lake is ──────────────────────────────────────────────────────────────────────────

def kind_for_url(url):
    """The store a database URL always uses ("database" for SQL Server / Azure SQL), or None when it depends."""
    if str(url).startswith("mssql"):
        return "database"
    return None


def lake_dir(engine):
    """The lake folder for this database: LAKE_DIR if set, else beside the SQLite file, else data/lake."""
    if os.environ.get("LAKE_DIR", "").strip():
        return os.environ["LAKE_DIR"].strip()
    if engine.dialect.name == "sqlite" and engine.url.database not in (None, "", ":memory:"):
        return os.path.join(os.path.dirname(os.path.abspath(engine.url.database)), "lake")
    return os.path.join(DATA_DIR, "lake")


def is_ready(engine, table):
    return os.path.isfile(os.path.join(lake_dir(engine), _name(table), READY))


def mark_ready(engine, table, rows):
    """Record that the lake holds this table (written by the move to Parquet, menu 12)."""
    folder = os.path.join(lake_dir(engine), _name(table))
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, READY), "w", encoding="utf-8") as f:
        json.dump({"rows": int(rows), "at": time.strftime("%Y-%m-%dT%H:%M:%S")}, f)
    clear_store_cache()


def unmark_ready(engine, table):
    path = os.path.join(lake_dir(engine), _name(table), READY)
    if os.path.isfile(path):
        os.remove(path)
    clear_store_cache()


def clear_store_cache():
    with _lock:
        _kinds.clear()


def store_kind(engine):
    """ "parquet" or "database" (see the module's notes). The lake's markers are read on every call, so a running Atlas
    follows menu 12 or 13 run from another process at once; only "the database holds rows" is remembered (per engine;
    clear_store_cache() resets it)."""
    setting = os.environ.get("VOLUME_STORE", "").strip().lower()
    if setting in ("parquet", "database"):
        return setting
    fixed = kind_for_url(engine.url)
    if not fixed and engine.dialect.name != "sqlite":
        fixed = "database"  # only SQLite can keep the volumes in Parquet files
    if fixed:
        return fixed
    from .metadata import metadata
    if any(is_ready(engine, metadata.tables[t]) for t in LAKE_TABLES):  # menu 12 marks both, after checking both
        return "parquet"
    key = str(engine.url)
    with _lock:
        if _kinds.get(key) == "database":
            return "database"
    names = set(inspect(engine).get_table_names())
    with engine.connect() as conn:
        stored = any(conn.execute(select(metadata.tables[t].c[LAKE_TABLES[t]]).limit(1)).first()
                     for t in LAKE_TABLES if t in names)
    if not stored:
        return "parquet"  # not remembered: menu 13 may fill the database later
    with _lock:
        _kinds[key] = "database"
    return "database"


NOT_MIGRATED_NOTE = "Per-well and per-facility volumes are still in the database: menu 12 moves them to Parquet files"


def not_moved(engine):
    """True for a SQLite install whose two tables haven't been moved to Parquet yet (and no VOLUME_STORE chosen)."""
    return (engine.dialect.name == "sqlite" and not os.environ.get("VOLUME_STORE", "").strip()
            and store_kind(engine) == "database")


def in_lake(table, engine):
    """True if this table is kept in Parquet files for this database."""
    return _name(table) in LAKE_TABLES and store_kind(engine) == "parquet"


def _name(table):
    if isinstance(table, str):
        return table
    return table.name


def _kind(conn, kind):
    return kind or store_kind(conn.engine)


# ── Shared: columns, types, order ───────────────────────────────────────────────────────────────────────────────

def _key(table):
    return [c.name for c in table.primary_key.columns]


def _typed(df, table, columns):
    """The frame with the table's column types: floats as float64, integers as Int64, text as str (missing = NaN)."""
    for c in columns:
        t = table.c[c].type
        if isinstance(t, Float):
            df[c] = pd.to_numeric(df[c], errors="coerce").astype("float64")
        elif isinstance(t, Integer):
            df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
        else:
            df[c] = df[c].astype("str").where(df[c].notna(), None).astype("str")
    return df


def _empty(table, columns):
    return _typed(pd.DataFrame({c: pd.Series([], dtype="object") for c in columns}), table, columns)


def _columns(table, columns):
    if columns:
        return list(columns)
    return [c.name for c in table.columns]


def _no_rows(table, columns, chunksize):
    """An empty result shaped like read()'s: an empty iterator with `chunksize`, else an empty typed frame."""
    if chunksize:
        return iter([])
    return _empty(table, columns)


def _order(table, columns, distinct):
    """The columns a read is sorted by: with `distinct`, the columns asked for; otherwise the primary key."""
    if distinct:
        return columns
    return _key(table)


# ── Reading ─────────────────────────────────────────────────────────────────────────────────────────────────────

def read(conn, table, columns=None, filters=None, distinct=False, chunksize=None, kind=None):
    """The table's rows (the `columns` asked for, every column if None) that match every filter: {column: value}
    (equal), {column: [values]} (any of them; an empty list matches nothing) or {column: Range(lo, hi)}
    (lo <= value < hi). Rows in primary-key order (with `distinct`: in the order of the columns). With `chunksize`, an
    iterator of frames of up to that many rows."""
    columns, filters = _columns(table, columns), dict(filters or {})
    if any(isinstance(v, (list, tuple, set)) and not isinstance(v, Range) and not len(v) for v in filters.values()):
        return _no_rows(table, columns, chunksize)
    if _kind(conn, kind) == "parquet":
        return _read_parquet(conn, table, columns, filters, distinct, chunksize)
    return _read_database(conn, table, columns, filters, distinct, chunksize)


def months(conn, table, province=None, kind=None):
    """The months stored (sorted), for one province or all."""
    if _kind(conn, kind) == "parquet":
        return sorted({m for (p, m) in _files(conn.engine, table) if province in (None, p)})
    m = table.c[LAKE_TABLES[_name(table)]]
    q = select(m).distinct()
    if province:
        q = q.where(table.c.province == province)
    return sorted(v for (v,) in conn.execute(q))


def partitions(conn, table, kind=None):
    """{(province, month): rows} for every stored month."""
    if _kind(conn, kind) == "parquet":
        import pyarrow.parquet as pq
        return {k: pq.ParquetFile(path).metadata.num_rows for k, path in sorted(_files(conn.engine, table).items())}
    m = table.c[LAKE_TABLES[_name(table)]]
    rows = conn.execute(select(table.c.province, m, func.count()).group_by(table.c.province, m))
    return {(p, mo): n for p, mo, n in rows}


def _files(engine, table, provinces=None, month_values=None):
    """{(province, month): path} of the table's files, narrowed to the provinces and months given."""
    root, out = os.path.join(lake_dir(engine), _name(table)), {}
    if not os.path.isdir(root):
        return out
    for folder in os.listdir(root):
        found = _PROVINCE_DIR.match(folder)
        if not found or (provinces is not None and found.group(1) not in provinces):
            continue
        for f in os.listdir(os.path.join(root, folder)):
            if f.endswith(".parquet") and (month_values is None or f[:-8] in month_values):
                out[(found.group(1), f[:-8])] = os.path.join(root, folder, f)
    return out


def _values(v):
    """A filter's values as a list (one text value = a list of one); None stays None."""
    if v is None:
        return None
    if isinstance(v, str):
        return [v]
    return list(v)


def _duckdb():
    """One DuckDB connection for the process (with Parquet metadata cached); each read takes its own cursor."""
    with _lock:
        if "con" not in _duck:
            import duckdb
            con = duckdb.connect()
            con.execute("SET parquet_metadata_cache = true")
            # where a large sort spills to disk: the system's temp folder (DuckDB's default is ./.tmp, the working folder)
            spill = os.path.join(tempfile.gettempdir(), "atlas-duckdb")
            con.execute("SET temp_directory = ?", [spill])
            _duck["con"] = con
        return _duck["con"].cursor()


def _read_parquet(conn, table, columns, filters, distinct, chunksize):
    month_col = LAKE_TABLES[_name(table)]

    def pick(c):
        """The values a filter on column `c` allows, to narrow the files read; None = any (no filter, or a Range)."""
        if c not in filters or isinstance(filters[c], Range):
            return None
        return _values(filters[c])

    files = _files(conn.engine, table, pick("province"), pick(month_col))
    if not files:
        return _no_rows(table, columns, chunksize)
    where, params = [], [sorted(files.values())]
    for c, v in filters.items():
        if isinstance(v, Range):
            where.append(f'"{c}" >= ? AND "{c}" < ?')
            params += [v.lo, v.hi]
        elif isinstance(v, (list, tuple, set)):
            v = list(v)
            if len(v) <= IN_CHUNK:
                where.append(f'"{c}" IN ({", ".join("?" * len(v))})')
                params += v
            else:
                where.append(f'"{c}" IN (SELECT UNNEST(?::VARCHAR[]))')
                params.append([str(x) for x in v])
        else:
            where.append(f'"{c}" = ?')
            params.append(v)
    order = _order(table, columns, distinct)
    distinct_sql, where_sql = "", ""
    if distinct:
        distinct_sql = "DISTINCT "
    if where:
        where_sql = " WHERE " + " AND ".join(where)
    sql = (f"SELECT {distinct_sql}{', '.join(f'{chr(34)}{c}{chr(34)}' for c in columns)} "
           f"FROM read_parquet(?){where_sql} "
           f"ORDER BY {', '.join(f'{chr(34)}{c}{chr(34)}' for c in order)}")
    result = _duckdb().sql(sql, params=params)
    if not chunksize:
        return _typed(result.df(), table, columns)
    return (_typed(batch.to_pandas(), table, columns) for batch in result.to_arrow_reader(chunksize) if batch.num_rows)


def _where(table, filters):
    out = []
    for c, v in filters.items():
        col = table.c[c]
        if isinstance(v, Range):
            out.append((col >= v.lo) & (col < v.hi))
        elif isinstance(v, (list, tuple, set)):
            out.append(col.in_(list(v)))
        else:
            out.append(col == v)
    return out


def query(table, columns, filters, distinct=False):
    """The database store's SELECT for a read (filters as in read(); no list over IN_CHUNK values)."""
    q = select(*[table.c[c] for c in columns])
    for w in _where(table, filters):
        q = q.where(w)
    if distinct:
        q = q.distinct()
    return q.order_by(*[table.c[c] for c in _order(table, columns, distinct)])


def _read_database(conn, table, columns, filters, distinct, chunksize):
    order = _order(table, columns, distinct)
    big = next((c for c, v in filters.items()
                if isinstance(v, (list, tuple, set)) and not isinstance(v, Range) and len(v) > IN_CHUNK), None)
    if big:  # IN lists over IN_CHUNK values: one query per chunk, then put together in order
        values = list(filters[big])
        parts = [_read_database(conn, table, columns, {**filters, big: values[i:i + IN_CHUNK]}, distinct, None)
                 for i in range(0, len(values), IN_CHUNK)]
        df = pd.concat(parts, ignore_index=True)
        if distinct:
            df = df.drop_duplicates()
        if all(c in df for c in order):
            df = df.sort_values(order, kind="stable").reset_index(drop=True)
        if not chunksize:
            return df
        return (df.iloc[i:i + chunksize].reset_index(drop=True) for i in range(0, len(df), chunksize))
    q = query(table, columns, filters, distinct)
    if conn.dialect.name == "sqlite" and chunksize:
        # SQLite's own driver (SQLAlchemy's row handling doubles the time of ~11 million rows)
        sql = str(q.compile(dialect=conn.dialect, compile_kwargs={"literal_binds": True}))
        frames = pd.read_sql_query(sql, conn.connection.driver_connection, chunksize=chunksize)
        return (_typed(f, table, columns) for f in frames if len(f))
    if chunksize:
        return (_typed(f, table, columns) for f in pd.read_sql(q, conn, chunksize=chunksize) if len(f))
    return _typed(pd.read_sql(q, conn), table, columns)


# ── Writing ─────────────────────────────────────────────────────────────────────────────────────────────────────

def replace_month(conn, table, province, month, df, kind=None):
    """Replace one province's month with `df`'s rows (in the caller's transaction for the database; for Parquet the
    file is swapped in now, before the caller commits). Returns the rows written."""
    df = _frame(table, df, province)
    if _kind(conn, kind) == "parquet":
        path = os.path.join(lake_dir(conn.engine), _name(table), f"province={province}", f"{month}.parquet")
        if len(df):
            _write_file(path, table, df)
        elif os.path.exists(path):
            _retry(os.remove, path)
        return len(df)
    m = table.c[LAKE_TABLES[_name(table)]]
    conn.execute(delete(table).where((m == month) & (table.c.province == province)))
    _insert(conn, table, df)
    return len(df)


def replace_provinces(conn, table, provinces, df, kind=None):
    """Replace every month of these provinces with `df`'s rows; other provinces' rows stay. Returns the rows written."""
    provinces = list(provinces)
    df = _frame(table, df)
    if _kind(conn, kind) == "database":
        conn.execute(delete(table).where(table.c.province.in_(provinces)))
        _insert(conn, table, df)
        return len(df)
    month_col = LAKE_TABLES[_name(table)]
    root = os.path.join(lake_dir(conn.engine), _name(table))
    for p in provinces:
        # The province's new folder is written beside the old one, then the two are swapped: a failure leaves the old
        # folder (or, after a crash between the two renames, puts it back on the next write)
        folder = os.path.join(root, f"province={p}")
        new, old = folder + ".new", folder + ".old"
        if os.path.isdir(old) and not os.path.isdir(folder):
            _retry(os.replace, old, folder)
        for leftover in (new, old):
            shutil.rmtree(leftover, ignore_errors=True)
        os.makedirs(new)
        for month, part in df[df.province == p].groupby(month_col):
            _write_file(os.path.join(new, f"{month}.parquet"), table, part, swap=False)
        try:
            if os.path.isdir(folder):
                _retry(os.replace, folder, old)
            _retry(os.replace, new, folder)
        except OSError:
            if os.path.isdir(old) and not os.path.isdir(folder):
                _retry(os.replace, old, folder)
            shutil.rmtree(new, ignore_errors=True)
            raise
        shutil.rmtree(old, ignore_errors=True)
    return int(df.province.isin(provinces).sum())


def _frame(table, df, province=None):
    """`df` with exactly the table's columns (missing ones blank), typed, sorted by the key; `province` filled in."""
    df = df.copy()
    if province is not None:
        df["province"] = province
    names = [c.name for c in table.columns]
    for c in names:
        if c not in df:
            df[c] = None
    df = _typed(df[names].reset_index(drop=True), table, names)
    return df.sort_values(_key(table), kind="stable").reset_index(drop=True)


def _schema(table):
    import pyarrow as pa

    def kind(t):
        """The Parquet type for a column type: floats, integers, everything else as text."""
        if isinstance(t, Float):
            return pa.float64()
        if isinstance(t, Integer):
            return pa.int64()
        return pa.string()

    return pa.schema([(c.name, kind(c.type)) for c in table.columns])


def _write_file(path, table, df, swap=True):
    import pyarrow as pa
    import pyarrow.parquet as pq
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = pa.Table.from_pandas(df.astype(object).where(df.notna(), None), schema=_schema(table), preserve_index=False)
    if not swap:
        pq.write_table(data, path, compression="zstd", row_group_size=ROW_GROUP)
        return
    tmp = f"{path}.{uuid.uuid4().hex}.tmp"
    pq.write_table(data, tmp, compression="zstd", row_group_size=ROW_GROUP)
    try:
        _retry(os.replace, tmp, path)
    except OSError:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def _retry(fn, *args):
    """Run a file operation, again a few times while Windows reports the file in use (a reader has it open)."""
    for attempt in range(RETRIES):
        try:
            return fn(*args)
        except PermissionError:
            if attempt == RETRIES - 1:
                raise
            time.sleep(RETRY_WAIT)


def _insert(conn, table, df):
    if not len(df):
        return
    records = df.astype(object).where(df.notna(), None).to_dict("records")
    for i in range(0, len(records), INSERT_BATCH):
        conn.execute(insert(table), records[i:i + INSERT_BATCH])
