import re
from datetime import datetime
import pandas as pd
from sqlalchemy import select, delete, insert, inspect
from ...db import get_engine, loads, company_links, data_columns, unique_rows, dead_queue
from ...db.rows import split_unique
from ...db import volume_store as VS
from ..step_log import say

# Silver: one cleaned table per source, replaced whole in one transaction together with the source's company
# links and its `loads` record (fingerprint = the bronze files + rules it was built from). Shared cleaning
# helpers live here too, so every source cleans values the same way.


def loaded(source):
    """The source's silver `loads` row as a dict ({} if silver was never built)."""
    with get_engine().connect() as conn:
        row = conn.execute(select(loads).where((loads.c.source == source) & (loads.c.unit == "silver"))).first()
    if not row:
        return {}
    return dict(row._mapping)


def _plain(value):
    """numpy/pandas values as plain Python values (None for missing), so any database driver accepts them."""
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return None
    if hasattr(value, "item"):  # a numpy scalar
        return value.item()
    return value


def records(df):
    return [{k: _plain(v) for k, v in row.items()} for row in df.to_dict("records")]


def _columns_changed(conn, table):
    """True if the stored table's columns differ from its definition in backend/db."""
    return {c["name"] for c in inspect(conn).get_columns(table.name)} != {c.name for c in table.columns}


def repeated_letters(source, table, df):
    """`df` without rows that repeat a later row's primary key, and those rows as dead letters."""
    kept, repeated = split_unique(table, df)
    letters = [dead_queue.letter("pipeline", source, table.name, "row", "repeats a primary key", row,
                                 "a later row with the same key was kept") for row in repeated.to_dict("records")]
    return kept, letters


def replace(source, tables, links, fingerprint, provinces=None, dead=None):
    """Replace each {Table: DataFrame} and the source's company links in one transaction, with its loads
    record: all of it is saved, or none. A table whose columns changed in backend/db is recreated in the same
    transaction (a database can't change an existing table's columns; silver is rebuilt whole anyway).

    `provinces` (e.g. ("BC",)) is for tables several sources share, one per province group: in a table with a
    `province` column only those provinces' rows are replaced, so another source's rows stay. Tables without
    a province column are replaced whole. A scoped table whose columns changed can't be recreated without
    dropping the other provinces' rows, so that raises: rebuild every source that writes it. A table the volume store
    keeps in Parquet files (facility_volumes, from BCER) is replaced there, the same provinces only.

    `dead` = the letters the source collected while cleaning (pipeline/common/dead.py); they, and any rows that repeat
    a primary key, replace the source's dead letters in the same transaction (a load letter from a failed run too)."""
    rows = 0
    letters = list(dead or [])
    with get_engine().begin() as conn:
        for table, df in tables.items():
            df, repeats = repeated_letters(source, table, df)
            letters += repeats
            if VS.in_lake(table, conn.engine):
                every = provinces or sorted({p for p, _ in VS.partitions(conn, table)} | set(df.province))
                rows += VS.replace_provinces(conn, table, every, unique_rows(table, df))
                continue
            # The DELETE comes first: SQLite's driver only opens the transaction at a data change, so a DROP issued
            # first would take effect at once instead of being undone when the load fails
            scoped = provinces and "province" in table.c
            if scoped:
                conn.execute(delete(table).where(table.c.province.in_(provinces)))
            else:
                conn.execute(delete(table))
            if _columns_changed(conn, table):
                if scoped:
                    raise ValueError(f"{table.name} columns changed: rebuild every source that writes it")
                say(source, f"{table.name}: columns changed in backend/db, recreating the table")
                table.drop(conn)
                table.create(conn)
            if len(df):
                conn.execute(insert(table), records(unique_rows(table, df)[data_columns(table)]))
            rows += len(df)
        conn.execute(delete(company_links).where(company_links.c.source == source))
        if len(links):
            conn.execute(insert(company_links), records(links.assign(source=source)[data_columns(company_links)]))
        dead_queue.replace_letters(conn, "pipeline", source, letters, fingerprint=fingerprint)
        conn.execute(delete(loads).where((loads.c.source == source) & (loads.c.unit == "silver")))
        conn.execute(insert(loads).values(source=source, unit="silver", rows=rows, fingerprint=fingerprint,
                                          loaded_at=datetime.now().isoformat(timespec="seconds")))
    return rows


# ── Cleaning helpers ─────────────────────────────────────────────────────────────────────────────────────────

def text(series):
    """Trimmed text, with runs of spaces collapsed; empty strings become missing."""
    cleaned = series.astype("string").str.replace(r"\s+", " ", regex=True).str.strip()
    return cleaned.where(cleaned != "", None)


def number(series):
    """Numbers written with thousands separators ("1,234.5") as floats; anything else missing."""
    return pd.to_numeric(series.astype("string").str.replace(",", "", regex=False).str.strip(), errors="coerce")


def iso_date(series, fmt=None):
    parsed = pd.to_datetime(series, format=fmt, errors="coerce")
    return parsed.dt.strftime("%Y-%m-%d").where(parsed.notna(), None)


def business_number(series):
    """CRA Business Numbers as their 9 digits ("897686440RT0001" → "897686440"); missing if not 9 digits."""
    digits = series.astype("string").str.replace(r"\D", "", regex=True).str[:9]
    return digits.where(digits.str.len() == 9, None)


def column(df, english_start):
    """The column whose (bilingual) header starts with this English text."""
    matches = [c for c in df.columns if c.startswith(english_start)]
    if len(matches) != 1:
        raise KeyError(f"expected one column starting with {english_start!r}, found {matches}")
    return matches[0]


_legal_words = re.compile(r"\b(INCORPORATED|INC|LTD|LIMITED|CORP|CORPORATION|ULC|LLP|LP|L P|PARTNERSHIP|COMPANY|CO|THE)\b")


def match_key(name):
    """A company name reduced for exact matching across sources: upper case, "&" as AND, no punctuation,
    numbered suffixes or legal words ("Headwater Exploration Incorporated" → "HEADWATER EXPLORATION")."""
    if name is None or (not isinstance(name, str) and pd.isna(name)):
        return ""
    key = str(name).upper().replace("&", " AND ")
    key = re.sub(r"\(\d+\)", " ", key)
    key = re.sub(r"[^A-Z0-9 ]", " ", key)
    return " ".join(_legal_words.sub(" ", key).split())
