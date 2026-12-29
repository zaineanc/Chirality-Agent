import csv
import io
import math
import re
from sqlalchemy import Float, Integer, Numeric, String, and_, cast, func, inspect, or_, select
from ...db import get_engine, loads, metadata
from ...db.catalog import TABLES
from ...db.volume_store import LAKE_TABLES

# The Tables page: the silver, conformed and gold tables as stored, read a page at a time with the table's search,
# filters and sort (frontend DataTable.js server mode, TableFilters.js filters) run in SQL, so tables of a million rows
# stay quick; exported as CSV or Parquet with the same query. Read-only. No heavy imports (pandas only for Parquet).

# catalog.py's layers as the page groups them; Bookkeeping (loads, runs, dead letters, shared rows) is left out
LAYERS = {"Downloaded data": "Silver", "Silver (cleaned sources)": "Silver", "Conformed (one table per kind)": "Conformed",
          "Companies": "Companies", "Gold (built for use)": "Gold"}
# business context (the target list's series), our own operator numbers, Petrinex's list pages as scraped text, and the
# volumes kept in Parquet files (the Exports page has them by month)
LEFT_OUT = {"target_monthly", "operator_numbers", "petrinex_ba", "petrinex_facilities"} | set(LAKE_TABLES)
LONG = {"geometry", "paths"}  # map outlines and routes: thousands of characters a row, of no use in a table
PAGE_SIZE = 100    # DataTable.js PAGE_SIZE
SAMPLE = 5000      # rows read to choose a column's filter
PICK_LIMIT = 5000  # a text column with more values filters by "contains" only (as the Incidents page)
WIDE_SAMPLE = 1000  # ... and one whose sample already has more distinct values isn't counted (ids, names, places)
CHUNK = 5000       # rows per read while exporting
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MONTH = re.compile(r"^\d{4}-\d{2}$")

_cache = {}


def _key(conn):
    """The cache key: when anything was last loaded."""
    return tuple(conn.execute(select(func.max(loads.c.loaded_at), func.count()).select_from(loads)).first())


def _cached(conn, name, build):
    key = _key(conn)
    if _cache.get("key") != key:
        _cache.clear()
        _cache["key"] = key
    if name not in _cache:
        _cache[name] = build()
    return _cache[name]


def _offered(conn):
    """{table name: (layer, purpose)} for the tables the page offers that the database holds."""
    present = set(inspect(conn).get_table_names())
    out = {}
    for name, (layer, _, purpose) in TABLES.items():
        if layer in LAYERS and name not in LEFT_OUT and name in present and name in metadata.tables:
            out[name] = (LAYERS[layer], purpose)
    return out


def _table(conn, name):
    """The table's SQLAlchemy definition; KeyError for one the page doesn't offer."""
    if name not in _offered(conn):
        raise KeyError(name)
    return metadata.tables[name]


def _fields(table):
    return [c.name for c in table.columns if c.name not in LONG]


def _numeric(column):
    return isinstance(column.type, (Integer, Float, Numeric))


def _updated(conn):
    """{table name: when its sources were last loaded (YYYY-MM-DD HH:MM)}."""
    last = dict(conn.execute(select(loads.c.source, func.max(loads.c.loaded_at)).group_by(loads.c.source)).all())
    out = {}
    for name, (_, sources, _) in TABLES.items():
        dates = [last[s] for s in sources if last.get(s)]
        if dates:
            out[name] = max(dates)[:16].replace("T", " ")
    return out


def _count(conn, table):
    return conn.execute(select(func.count()).select_from(table)).scalar()


def catalog():
    """{"tables": [{name, layer (Silver / Conformed / Companies / Gold), purpose, rows, updated}]} by layer, then name."""
    with get_engine().connect() as conn:
        def build():
            offered, updated = _offered(conn), _updated(conn)
            order = list(dict.fromkeys(LAYERS.values()))
            names = sorted(offered, key=lambda n: (order.index(offered[n][0]), n))
            return {"tables": [{"name": n, "layer": offered[n][0], "purpose": offered[n][1],
                                "rows": _count(conn, metadata.tables[n]), "updated": updated.get(n)} for n in names]}
        return _cached(conn, "catalog", build)


def _round2(v):
    """A number to two significant figures, for a filter's example (TableFilters.js roundExample)."""
    if not v:
        return 0
    return float(f"{v:.2g}")


def _kind(conn, table, name):
    """A column's filter (TableFilters.js columnKinds, for the server): number (examples from a sample), date (the
    column's range), month (every month), or values (every value with its count; None = "contains" only)."""
    column = table.c[name]
    if _numeric(column):
        sample = sorted(v for (v,) in conn.execute(select(column).where(column.isnot(None)).limit(SAMPLE)))
        if not sample:
            return {"kind": "values", "example": None, "options": []}
        at = lambda q: sample[min(len(sample) - 1, int(q * len(sample)))]  # noqa: E731
        return {"kind": "number", "example": {"mid": _round2(at(0.5)), "low": _round2(at(0.25)), "high": _round2(at(0.75))}}
    filled = and_(column.isnot(None), column != "")
    sample = [str(v) for (v,) in conn.execute(select(column).where(filled).limit(SAMPLE))]
    if sample and all(MONTH.match(v) for v in sample):
        months = [v for (v,) in conn.execute(select(column).where(filled).distinct().order_by(column))]
        return {"kind": "month", "options": months}
    if sample and all(DATE.match(v) for v in sample):
        low, high = conn.execute(select(func.min(column), func.max(column)).where(filled)).first()
        return {"kind": "date", "min": low, "max": high}
    example = None
    if sample:
        example = max(set(sample), key=sample.count)
    if len(set(sample)) > WIDE_SAMPLE:
        return {"kind": "values", "example": example, "options": None}
    counts = conn.execute(select(column, func.count()).where(filled).group_by(column).order_by(column)
                          .limit(PICK_LIMIT + 1)).all()
    options = None
    if len(counts) <= PICK_LIMIT:
        options = [{"value": str(v), "label": str(v), "count": n} for v, n in counts]
    return {"kind": "values", "example": example, "options": options}


def summary(name):
    """The page's opening answer for one table: {name, layer, purpose, rows, updated, fields, kinds}; no rows (they
    come a page at a time: rows). KeyError for a table the page doesn't offer."""
    with get_engine().connect() as conn:
        table = _table(conn, name)

        def build():
            listed = {t["name"]: t for t in catalog()["tables"]}[name]
            fields = _fields(table)
            return {**listed, "fields": fields, "kinds": {f: _kind(conn, table, f) for f in fields}}
        return _cached(conn, f"summary:{name}", build)


def _decimals(a):
    """The decimals typed in a number (5.25 → 2), for "equal to" at the precision typed."""
    text = str(a)
    if "." in text and not text.endswith(".0"):
        return len(text.split(".")[1])
    return 0


def _number(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _condition(column, f):
    """One filter (TableFilters.js filterTest) as SQL; None when it doesn't apply to the column."""
    op = f.get("op")
    if op in ("gte", "lte", "between", "eq"):
        a, b = _number(f.get("a")), _number(f.get("b"))
        if not _numeric(column) or a is None:
            return None
        if op == "gte":
            return column >= a
        if op == "lte":
            return column <= a
        if op == "between":
            if b is None:
                return None
            return and_(column >= min(a, b), column <= max(a, b))
        return func.round(column, _decimals(f.get("a"))) == a
    filled = and_(column.isnot(None), cast(column, String) != "")
    if op == "months":
        return and_(filled, column >= f.get("a"), column <= f.get("b"))
    if op == "dates":
        parts = [filled]
        if f.get("a"):
            parts.append(column >= f["a"])
        if f.get("b"):
            parts.append(column <= f["b"])
        return and_(*parts)
    if op == "in":
        return cast(column, String).in_([str(v) for v in f.get("values") or []])
    needle = (f.get("text") or "").strip().lower()
    if not needle:
        return None
    return func.lower(cast(column, String)).contains(needle, autoescape=True)


def _where(table, query):
    """The query's filters and search (any shown column contains it) as one SQL condition, or None."""
    fields = set(_fields(table))
    parts = []
    for f in query.get("filters") or []:
        if f.get("key") in fields:
            condition = _condition(table.c[f["key"]], f)
            if condition is not None:
                parts.append(condition)
    needle = (query.get("search") or "").strip().lower()
    if needle:
        shown = [c for c in (query.get("columns") or []) if c in fields] or [c for c in table.columns.keys() if c in fields]
        parts.append(or_(*[func.lower(cast(table.c[c], String)).contains(needle, autoescape=True) for c in shown]))
    if not parts:
        return None
    return and_(*parts)


def _select(table, columns, query):
    """SELECT columns FROM table with the query's filters, search and sort (blanks last; the stored order otherwise)."""
    statement = select(*[table.c[c] for c in columns])
    where = _where(table, query)
    if where is not None:
        statement = statement.where(where)
    sort = query.get("sort") or {}
    if sort.get("key") in set(_fields(table)):
        column = table.c[sort["key"]]
        if sort.get("dir") == "desc":
            statement = statement.order_by(column.is_(None), column.desc())
        else:
            statement = statement.order_by(column.is_(None), column.asc())
    return statement


def _plain(v):
    if isinstance(v, float) and math.isnan(v):
        return None
    return v


def rows(name, query):
    """One page of the table: {"fields", "rows" (lists in the order of fields), "page", "matched", "total"}."""
    with get_engine().connect() as conn:
        table = _table(conn, name)
        fields = _fields(table)
        total = _count(conn, table)
        matched = total
        where = _where(table, query)
        if where is not None:
            matched = conn.execute(select(func.count()).select_from(table).where(where)).scalar()
        pages = max(1, math.ceil(matched / PAGE_SIZE))
        page = min(max(0, int(query.get("page") or 0)), pages - 1)
        statement = _select(table, fields, query).limit(PAGE_SIZE).offset(page * PAGE_SIZE)
        out = [[_plain(v) for v in r] for r in conn.execute(statement)]
    return {"fields": fields, "rows": out, "page": page, "matched": matched, "total": total}


def _columns(table, columns):
    """The export's columns: those asked for that the table has, in the order asked; every column when none."""
    fields = _fields(table)
    kept = [c for c in columns or [] if c in fields]
    return kept or fields


def _cell(v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    return v


def export_csv(name, query, columns):
    """Every row the query keeps (all pages), in the table's order, as CSV: yields UTF-8 chunks (a table can be a
    million rows). KeyError for a table the page doesn't offer (raised before the first chunk)."""
    engine = get_engine()
    with engine.connect() as conn:
        table = _table(conn, name)
    chosen = _columns(table, columns)

    def chunks():
        with engine.connect() as conn:
            result = conn.execution_options(stream_results=True).execute(_select(table, chosen, query))
            out = io.StringIO()
            writer = csv.writer(out, lineterminator="\r\n")
            writer.writerow(chosen)
            while True:
                part = result.fetchmany(CHUNK)
                if not part:
                    break
                writer.writerows([[_cell(v) for v in r] for r in part])
                yield out.getvalue().encode("utf-8")
                out.seek(0)
                out.truncate()
            yield out.getvalue().encode("utf-8")
    return chunks()


def export_parquet(name, query, columns):
    """Every row the query keeps, in the table's order, as Parquet bytes."""
    import pandas as pd
    with get_engine().connect() as conn:
        table = _table(conn, name)
        chosen = _columns(table, columns)
        frame = pd.read_sql(_select(table, chosen, query), conn)
    out = io.BytesIO()
    frame.to_parquet(out, index=False)
    return out.getvalue()
