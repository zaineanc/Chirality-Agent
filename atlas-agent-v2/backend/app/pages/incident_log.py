import csv
import io
import math
import re
import pandas as pd
from sqlalchemy import inspect, select
from ...db import get_engine, incidents, incident_events, companies, company_identifiers, loads

# The Incidents page's log: every release in the conformed incident_events (AER's with its own extra columns) with
# its licensee's company group (our confirmed company links; blank for codes outside them). Read-only. No heavy imports.
# The whole log (~131k releases) is read once and kept until the releases or the company links are loaded again (their
# `loads` times are the cache key); the page receives a summary and one page of rows at a time (incident_summary,
# incident_rows, incident_csv below), the Snapshot page's activity the log itself (incident_log).

# The log's fields in order; columns the stored table doesn't have yet (added to backend/db, loaded by the next update) are
# left out, so the page shows what is there
FIELDS = ["incident_number", "incident_date", "ba_code", "licensee_name", "group_name", "source", "cause_category",
          "cause_type", "failure_type", "substance", "volume_released", "volume_recovered", "volume_unit",
          "other_substances", "location", "licence_number", "licence_type", "field_centre", "jurisdiction",
          "notification_date", "complete_date", "cleanup_date", "injuries", "fatalities", "release_offsite",
          "sensitive_area", "public_affected", "environment_affected", "wildlife_affected", "area_affected"]
COUNTS = ["injuries", "fatalities"]  # whole numbers (read back as floats when some are blank)
DETAIL = "location"  # present once the richer columns are loaded

_cache = {}


def _group_names(conn):
    """{BA code: its company group's name} from the companies tables."""
    ids = pd.read_sql(select(company_identifiers.c.company_id, company_identifiers.c.value)
                      .where(company_identifiers.c.id_type == "ba_code"), conn)
    comp = pd.read_sql(select(companies.c.company_id, companies.c.name, companies.c.group_company_id), conn)
    name = dict(zip(comp.company_id, comp.name))
    group = {c: name.get(g or c) for c, g in zip(comp.company_id, comp.group_company_id)}
    return {code: group.get(cid) for cid, code in zip(ids.company_id, ids.value)}


# The log's fields that come from the conformed incident_events (every source), under the log's names; the rest are
# AER's own columns, joined from its `incidents` table by incident number
CORE = {"incident_number": "incident_id", "incident_date": "date", "ba_code": "operator_ba", "licensee_name": "operator_name",
        "source": "site_type", "cause_category": "cause_category", "cause_type": "cause", "failure_type": "failure_type",
        "substance": "substance", "volume_released": "volume_released", "volume_unit": "volume_unit", "location": "location"}


def _read(conn):
    e = incident_events.c
    df = pd.read_sql(select(e.source.label("dataset"), *[e[c].label(f) for f, c in CORE.items()]), conn)
    stored = {c["name"] for c in inspect(conn).get_columns(incidents.name)}
    details = [f for f in FIELDS if f in stored and f not in CORE and f != "group_name"]
    if details:
        aer = pd.read_sql(select(incidents.c.incident_number, *[incidents.c[f] for f in details]), conn)
        df = df.merge(aer.assign(dataset="aer"), how="left", on=["dataset", "incident_number"])
    df = df.sort_values(["incident_date", "incident_number"], na_position="first", kind="stable")
    df["group_name"] = df.ba_code.map(_group_names(conn))
    for c in COUNTS:
        if c in df:
            df[c] = df[c].astype("Int64")
    record = conn.execute(select(loads.c.loaded_at).where(loads.c.source == "aer_incidents")).first()
    fields = [f for f in FIELDS if f in df.columns]
    df = df[fields].astype(object).where(df[fields].notna(), None)
    retrieved = None  # the day the AER incidents were loaded
    if record:
        retrieved = record[0][:10]
    return {"fields": fields, "rows": df.values.tolist(), "retrieved_at": retrieved, "detailed": DETAIL in stored}


def _full_log():
    from ...pipeline.step3_conformed.conformed import ensure_built
    ensure_built(get_engine())  # a database no update has built the conformed table in yet
    with get_engine().connect() as conn:
        key = tuple(conn.execute(select(loads.c.source, loads.c.loaded_at)
                                 .where(loads.c.source.in_(["aer_incidents", "companies", "conformed"]))
                                 .order_by(loads.c.source)).all())
        if _cache.get("key") != key:
            _cache.clear()
            _cache.update(key=key, log=_read(conn))
    return _cache["log"]


def incident_log(ba_codes=None):
    """{"fields", "rows" (lists in the order of fields, oldest release first), "retrieved_at", "detailed"} for every
    release, or only those of `ba_codes`."""
    log = _full_log()
    if ba_codes is None:
        return log
    at, codes = log["fields"].index("ba_code"), set(ba_codes)
    return {**log, "rows": [r for r in log["rows"] if r[at] in codes]}


# ── The Incidents page's table, served a page at a time (2026-12-22) ─────────────────────────────────────────────
# The page used to receive the whole log (~44 MB of JSON, ~4.8 MB gzipped) and search, filter, sort and page it in the
# browser. Now it gets a summary (figures, columns, each column's filter choices) and asks for one page of rows; the
# rules are the browser table's (frontend components/tables/DataTable.js and TableFilters.js), so it behaves the same.

# The table's columns: the log's fields, with the released and recovered volumes split by unit (m³ for liquids, 10³m³
# for gases, never added together)
VOLUMES = {"released_m3": ("volume_released", "m3"), "released_e3m3": ("volume_released", "103m3"),
           "recovered_m3": ("volume_recovered", "m3"), "recovered_e3m3": ("volume_recovered", "103m3")}
PICK_LIMIT = 5000  # a text column with more values (incident numbers, locations, licences) filters by "contains" only
PAGE_SIZE = 100    # the table's page (DataTable.js PAGE_SIZE)
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MONTH = re.compile(r"^\d{4}-\d{2}$")


def _frame():
    """The whole log as the table's columns, oldest release first, built once per cache key."""
    log = _full_log()
    if "frame" not in _cache:
        df = pd.DataFrame(log["rows"], columns=log["fields"], dtype=object)
        if "volume_unit" in df:
            for key, (field, unit) in VOLUMES.items():
                if field in df:
                    df[key] = df[field].where(df.volume_unit == unit, None)
        columns = []
        for f in log["fields"]:
            if f in ("volume_released", "volume_recovered", "volume_unit"):
                continue
            columns.append(f)
            if f == "substance":  # the volumes sit after the substance, as the page groups them
                columns += [k for k in VOLUMES if k in df]
        _cache["frame"] = df[columns]
    return _cache["frame"]


def _texts():
    """Every cell of the table as text (the browser's String(v)) and in lower case, built once per cache key: the
    search, the text filters and the sort read these instead of converting 131k rows on every keystroke."""
    if "texts" not in _cache:
        texts = _frame().apply(lambda column: column.map(_text))
        _cache["texts"] = (texts, texts.apply(lambda column: column.str.lower()))
    return _cache["texts"]


def _scope(ba_codes):
    df = _frame()
    if ba_codes is None:
        return df
    return df[df.ba_code.isin(set(ba_codes))]


def _round2(v):
    """A number to two significant figures, for a filter's example (TableFilters.js roundExample)."""
    if not v:
        return 0
    return float(f"{v:.2g}")


def _quantile(ordered, q):
    """The value at fraction q of a sorted list (TableFilters.js quantile)."""
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def _kind(values):
    """A column's filter: number (examples), date (range), month (options) or values (options with counts; None when
    there are more than PICK_LIMIT, then "contains" only). TableFilters.js columnKinds, for the server."""
    values = values[values.notna() & (values != "")]
    numbers = pd.to_numeric(values[values.map(lambda v: isinstance(v, (int, float)) and not isinstance(v, bool))],
                            errors="coerce").dropna()
    if len(numbers):
        ordered = numbers.sort_values().tolist()
        return {"kind": "number", "example": {"mid": _round2(_quantile(ordered, 0.5)),
                                              "low": _round2(_quantile(ordered, 0.25)),
                                              "high": _round2(_quantile(ordered, 0.75))}}
    text = values.astype(str)
    distinct = text.unique()
    if len(distinct) and all(MONTH.match(v) for v in distinct):
        return {"kind": "month", "options": sorted(distinct)}
    if len(distinct) and all(DATE.match(v) for v in distinct):
        return {"kind": "date", "min": min(distinct), "max": max(distinct)}
    counts = text.value_counts()
    example = None
    if len(counts):
        example = counts.index[0]
    options = None
    if len(counts) <= PICK_LIMIT:
        options = [{"value": v, "label": v, "count": int(n)} for v, n in sorted(counts.items())]
    return {"kind": "values", "example": example, "options": options}


def incident_summary(ba_codes=None):
    """The page's opening answer: the columns, the figures and each column's filter choices, for every release or only
    those of `ba_codes`; no rows (they come a page at a time: incident_rows)."""
    log, df = _full_log(), _scope(ba_codes)
    key = None
    if ba_codes is not None:
        key = tuple(sorted(ba_codes))
    summaries = _cache.setdefault("summaries", {})
    if key not in summaries:
        summaries[key] = {"fields": list(df.columns), "kinds": {c: _kind(df[c]) for c in df.columns},
                          "figures": _figures(df), "retrieved_at": log["retrieved_at"], "detailed": log["detailed"]}
    return summaries[key]


def _figures(df):
    """The page's figures over the releases in scope (not the search or filters): releases, licensees, the first and
    latest release dates and the releases in the 12 months to the latest; None when there are none."""
    if not len(df):
        return None
    dates = df.incident_date.dropna()
    dates = dates[dates != ""]  # oldest first, as the log is
    figures = {"releases": len(df), "licensees": int(df.ba_code.nunique(dropna=False)),
               "first": None, "latest": None, "last_year": 0}
    if len(dates):
        figures["first"], figures["latest"] = dates.iloc[0], dates.iloc[-1]
        year_ago = (pd.Timestamp(figures["latest"]) - pd.Timedelta(days=365)).strftime("%Y-%m-%d")
        figures["last_year"] = int((dates > year_ago).sum())
    return figures


def _text(v):
    """A value as the browser's String(v): whole numbers without ".0", blank as ""."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and not (isinstance(v, float) and math.isnan(v))


def _decimals(a):
    """The decimals typed in a number (5.25 → 2), for "equal to" at the precision typed."""
    text = _text(a)
    if "." in text:
        return len(text.split(".")[1])
    return 0


def _test(f, values, text, lower):
    """A boolean Series: which values pass one filter (TableFilters.js filterTest); text and lower are the same values
    as text and in lower case."""
    op, a, b = f.get("op"), f.get("a"), f.get("b")
    if op in ("gte", "lte", "between", "eq"):
        numbers = values.map(_is_number)
        x = pd.to_numeric(values.where(numbers), errors="coerce")
        if op == "gte":
            return numbers & (x >= a)
        if op == "lte":
            return numbers & (x <= a)
        if op == "between":
            return numbers & (x >= min(a, b)) & (x <= max(a, b))
        return numbers & (x.round(_decimals(a)) == a)
    if op == "months":
        return (text >= a) & (text <= b) & (text != "")
    if op == "dates":
        kept = text != ""
        if a:
            kept &= text >= a
        if b:
            kept &= text <= b
        return kept
    if op == "in":
        return text.isin(set(f.get("values") or []))
    needle = (f.get("text") or "").strip().lower()
    return lower.str.contains(needle, regex=False)


def _natural(text):
    """A sort key like the browser's Intl.Collator(numeric, sensitivity base): case ignored, numbers inside text in
    order ("Well 9" before "Well 10")."""
    parts = []
    for run in re.findall(r"\d+|\D+", text.lower()):
        if run.isdigit():
            parts.append((0, int(run), ""))
        else:
            parts.append((1, 0, run))
    return parts


def _order(df, sort):
    """The kept rows' positions in the table's order: by the sorted column (numbers by value, text A–Z; blanks last;
    ties keep the log's order), or newest first."""
    if not sort or sort.get("key") not in df.columns:
        return list(range(len(df)))[::-1]
    column = sort["key"]
    values = df[column].tolist()
    texts = _texts()[0][column].loc[df.index].tolist()
    blank = [i for i, t in enumerate(texts) if t == ""]
    filled = [i for i, t in enumerate(texts) if t != ""]
    if all(_is_number(values[i]) for i in filled):
        keys = {i: values[i] for i in filled}
    else:
        natural = _natural_keys(column).loc[df.index].tolist()
        keys = {i: natural[i] for i in filled}
    filled.sort(key=keys.get, reverse=sort.get("dir") == "desc")  # Python's sort keeps ties in order either way
    return filled + blank


def _natural_keys(column):
    """A column's sort keys (_natural), built once per cache key."""
    keys = _cache.setdefault("natural", {})
    if column not in keys:
        keys[column] = _texts()[0][column].map(_natural)
    return keys[column]


def _kept(ba_codes, query):
    """The rows in scope that match the query's search and filters, in the table's order."""
    df = _scope(ba_codes)
    texts, lowers = _texts()
    texts, lowers = texts.loc[df.index], lowers.loc[df.index]
    mask = pd.Series(True, index=df.index)
    for f in query.get("filters") or []:
        key = f.get("key")
        if key in df.columns:
            mask &= _test(f, df[key], texts[key], lowers[key])
    needle = (query.get("search") or "").strip().lower()
    if needle:
        shown = [c for c in (query.get("columns") or df.columns) if c in df.columns]
        found = pd.Series(False, index=df.index)
        for c in shown:
            found |= lowers[c].str.contains(needle, regex=False)
        mask &= found
    kept = df[mask]
    return kept.iloc[_order(kept, query.get("sort"))], len(df)


def _plain(v):
    """A cell for JSON: a missing number (NaN, pandas' NA) as null."""
    if isinstance(v, float) and math.isnan(v):
        return None
    if v is pd.NA:
        return None
    return v


def incident_rows(ba_codes, query):
    """One page of the table: {"fields", "rows" (lists in the order of fields), "page", "matched", "total"}.
    query: {"search", "filters" (TableFilters.js filters), "sort" {"key", "dir"} or None, "page", "columns" (shown)}."""
    kept, total = _kept(ba_codes, query)
    pages = max(1, math.ceil(len(kept) / PAGE_SIZE))
    page = min(max(0, int(query.get("page") or 0)), pages - 1)
    part = kept.iloc[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]
    rows = [[_plain(v) for v in r] for r in part.itertuples(index=False, name=None)]
    return {"fields": list(kept.columns), "rows": rows, "page": page, "matched": len(kept), "total": total}


def _csv_value(v, digits):
    """A CSV cell as the browser's table export writes it: numbers rounded to the column's decimals."""
    if _is_number(v):
        return _text(round(float(v), digits))
    return _text(v)


def incident_csv(ba_codes, query, columns):
    """Every matching row (all pages) as CSV text, in the table's order; columns: [{"key", "label", "digits"}]."""
    kept, _ = _kept(ba_codes, query)
    columns = [c for c in columns if c.get("key") in kept.columns]
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow([c.get("label") or c["key"] for c in columns])
    for row in kept[[c["key"] for c in columns]].itertuples(index=False, name=None):
        writer.writerow([_csv_value(v, c.get("digits", 1)) for v, c in zip(row, columns)])
    return out.getvalue()


def warm():
    """Atlas's start-up warm-up (routes/status.py): the log, the page's summary for every operator and the table's text,
    so the first visit to Incidents doesn't wait for them (~3 s)."""
    incident_summary()
    _texts()
