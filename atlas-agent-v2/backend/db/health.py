import os
import shutil
from datetime import datetime
from sqlalchemy import insert, select, text, func
from . import quality_checks, loads
from . import volume_store as VS
from .catalog import table_rows
from ..core.config import DATA_DIR

# The database's health check: run at the end of every update (pipeline/run_update.py) and by menu 10. It reads only,
# then (store=True, the update) keeps its results in quality_checks under the source "db_health", with every table's
# rows ("rows:<table>"), so the next check can tell a table that shrank. Each check: pass, warn or fail.
#   integrity  SQLite's quick_check (broken pages or indexes)
#   space      the file's size and its unused pages (VACUUM gives them back)
#   journal    the WAL journal's size (it folds back into the database when nothing reads it)
#   disk       free disk space where the database lives
#   missing    tables Atlas defines that the database lacks
#   empty      Atlas's tables with no rows
#   leftover   tables Atlas no longer uses (left from an earlier version)
#   shrank     tables that lost rows since the last check (a table emptied = fail)
#   lake       every Parquet file of the volume store reads
#   sources    sources overdue for new data, or whose last update failed
#   months     each Petrinex province's stored months: none missing, each with the rows its load recorded
#   volumes    an operator code reports in one province only
#   companies  every reporting code is a company; a BA code in one company only
#   summary    the operator summary: one row per reporting code, oil equal to the volumes table
#   grants     every federal grant recipient links to an operator code

SOURCE = "db_health"
ROWS = "rows:"                       # a stored table count: check_name "rows:<table>", value = rows
SHRINK_SHARE, SHRINK_ROWS = 0.2, 1000  # a table that lost 20 %+ and 1,000+ rows since the last check: warn
FREE_SHARE, FREE_MB = 0.25, 200        # unused pages: warn at a quarter of the file and 200 MB+
JOURNAL_MB = 512                       # a WAL journal this big: warn
DISK_WARN_GB, DISK_FAIL_GB = 10, 2     # free disk: warn under 10 GB, fail under 2 GB (an update needs ~1.5 GB)
ORDER = {"pass": 0, "warn": 1, "fail": 2}


def _disk_free(path):
    return shutil.disk_usage(path).free


def _lake_dir(engine):
    return VS.lake_dir(engine)


def _check(name, status, value="", detail=""):
    return {"check": name, "status": status, "value": str(value)[:100], "detail": str(detail)[:300]}


def _sqlite_path(engine):
    """The SQLite file's path; None for a database server or an in-memory database."""
    if engine.dialect.name == "sqlite" and engine.url.database not in (None, "", ":memory:"):
        return engine.url.database
    return None


def _integrity(conn, path):
    if not path:
        return _check("integrity", "pass", "n/a", "not SQLite: the database server checks itself")
    rows = [r[0] for r in conn.execute(text("PRAGMA quick_check")).fetchall()]
    if rows == ["ok"]:
        return _check("integrity", "pass", "ok")
    return _check("integrity", "fail", f"{len(rows)} problem(s)",
                  "; ".join(rows[:3]) + ". Restore data/atlas.db from a backup, or delete it and rebuild with menu 3.")


def _space(conn, path):
    if not path:
        return _check("space", "pass", "n/a")
    size = conn.execute(text("PRAGMA page_size")).scalar()
    pages = conn.execute(text("PRAGMA page_count")).scalar() or 0
    free = conn.execute(text("PRAGMA freelist_count")).scalar() or 0
    total_mb, free_mb = pages * size / 1e6, free * size / 1e6
    value = f"{total_mb:,.0f} MB, {free_mb:,.0f} MB unused"
    if pages and free / pages > FREE_SHARE and free_mb > FREE_MB:
        return _check("space", "warn", value, "unused pages: a VACUUM with Atlas stopped gives them back to the disk")
    return _check("space", "pass", value)


def _journal(path):
    if not path:
        return _check("journal", "pass", "n/a")
    wal = path + "-wal"
    mb = 0
    if os.path.isfile(wal):
        mb = os.path.getsize(wal) / 1e6
    if mb > JOURNAL_MB:
        return _check("journal", "warn", f"{mb:,.0f} MB",
                      "the WAL journal folds back into the database once nothing reads it: stop Atlas, then start it again")
    return _check("journal", "pass", f"{mb:,.0f} MB")


def _disk(path):
    folder = DATA_DIR  # a database server: the disk Atlas downloads to
    if path:
        folder = os.path.dirname(os.path.abspath(path))
    gb = _disk_free(folder) / 1e9
    value = f"{gb:,.0f} GB free"
    advice = "an update downloads ~1.5 GB and rewrites tables: free some space"
    if gb < DISK_FAIL_GB:
        return _check("disk", "fail", value, advice)
    if gb < DISK_WARN_GB:
        return _check("disk", "warn", value, advice)
    return _check("disk", "pass", value, "")


def _names(names, more=8):
    names = sorted(names)
    text = ", ".join(names[:more])
    if len(names) > more:
        text += f" and {len(names) - more} more"
    return text


def _list_check(name, names, why):
    """A warning naming the tables in `names`, followed by `why`; a pass when there are none."""
    if names:
        return _check(name, "warn", len(names), f"{_names(names)}: {why}")
    return _check(name, "pass", 0, "")


# Tables that are empty or shrink in a healthy database: the dead-letter queue empties as problems are fixed
VARYING = {"dead_letters", "dead_letter_decisions", "shared_rows"}


def _tables(rows):
    missing = [n for n, _, count, _, _ in rows if count is None]
    empty = [n for n, layer, count, _, _ in rows if count == 0 and layer != "Not used by Atlas" and n not in VARYING]
    leftover = [n for n, layer, count, _, _ in rows if layer == "Not used by Atlas" and count is not None]
    return [
        _list_check("missing", missing, "Atlas creates them when it starts or on the next update"),
        _list_check("empty", empty, "no rows yet, or their source failed"),
        _list_check("leftover", leftover, "not used by Atlas; drop them with Atlas stopped"),
    ]


def _previous(conn):
    """Each table's rows at the last stored check: {table: rows}."""
    last = conn.execute(select(func.max(quality_checks.c.run_at)).where(quality_checks.c.source == SOURCE)).scalar()
    if not last:
        return {}
    got = conn.execute(select(quality_checks.c.check_name, quality_checks.c.value).where(
        quality_checks.c.source == SOURCE, quality_checks.c.run_at == last, quality_checks.c.check_name.like(f"{ROWS}%")))
    return {name[len(ROWS):]: int(value) for name, value in got if value and value.isdigit()}


def _shrank(counts, previous):
    counts = {t: n for t, n in counts.items() if t not in VARYING}
    emptied = [t for t, n in counts.items() if n == 0 and previous.get(t, 0) > 0]
    shrunk = [f"{t} {previous[t]:,} → {n:,}" for t, n in counts.items()
              if previous.get(t) and n < previous[t] * (1 - SHRINK_SHARE) and previous[t] - n >= SHRINK_ROWS and n > 0]
    if emptied:
        return _check("shrank", "fail", f"{len(emptied)} emptied", f"emptied since the last check: {_names(emptied)}")
    if shrunk:
        return _check("shrank", "warn", f"{len(shrunk)} shrank", "; ".join(shrunk[:6]))
    if not previous:
        return _check("shrank", "pass", "first check")
    return _check("shrank", "pass", "none")


def _lake(engine):
    folder = _lake_dir(engine)
    parquet = False  # the volume files are only used with a SQLite database
    if _sqlite_path(engine):
        parquet = VS.store_kind(engine) == "parquet"
    if not os.path.isdir(folder):
        # no folder: fine before the first volumes load (a fresh install), a failure once they have loaded
        with engine.connect() as conn:
            loaded = parquet and conn.execute(select(func.count()).select_from(loads).where(
                loads.c.source.like("petrinex_%_volumes%"))).scalar()
        if loaded:
            return _check("lake", "fail", "missing", f"the volume files are missing: {folder}")
        if parquet:
            return _check("lake", "pass", "not built yet", "")
        return _check("lake", "pass", "not used", "")
    import pyarrow.parquet as pq
    files, bad, rows = 0, [], 0
    for root, _, names in os.walk(folder):
        for name in names:
            if not name.endswith(".parquet"):
                continue
            files += 1
            try:
                rows += pq.read_metadata(os.path.join(root, name)).num_rows
            except Exception:
                bad.append(os.path.relpath(os.path.join(root, name), folder))
    if bad:
        return _check("lake", "fail", f"{len(bad)} of {files} files unreadable",
                      f"{_names(bad, 4)}: run the update again (it rewrites the months it downloads)")
    return _check("lake", "pass", f"{files} files, {rows:,} rows")


def _sources(engine):
    from ..pipeline import update_log  # the pipeline imports the database, not the other way round at import time
    fresh = update_log.freshness(engine)
    overdue = [s["label"] for s in fresh if s["overdue"]]
    failed = [s["label"] for s in fresh if s["last_result"] == "failed"]
    if not overdue and not failed:
        return _check("sources", "pass", f"{len(fresh)} sources")
    parts = []
    if overdue:
        parts.append(f"overdue: {_names(overdue, 4)}")
    if failed:
        parts.append(f"last update failed: {_names(failed, 4)}")
    return _check("sources", "warn", f"{len(overdue)} overdue, {len(failed)} failed", "; ".join(parts))


def _stored_months(conn):
    """Each Petrinex province's stored months match its volumes: no month missing between the first and the last,
    and each month holds the rows its load recorded."""
    from ..core.months import shift
    from ..pipeline.step1_sources.petrinex_volumes import source_key
    from . import volumes
    problems = []
    for province in ("AB", "SK"):
        recorded = dict(conn.execute(select(loads.c.unit, loads.c.rows).where(loads.c.source == source_key(province))).all())
        if not recorded:
            continue
        month, last = min(recorded), max(recorded)
        while month <= last:
            if month not in recorded:
                problems.append(f"{province} {month} missing")
            month = shift(month, 1)
        stored = dict(conn.execute(select(volumes.c.production_month, func.count()).where(volumes.c.province == province)
                                   .group_by(volumes.c.production_month)).all())
        for month, rows in recorded.items():
            if stored.get(month, 0) != rows:
                problems.append(f"{province} {month}: {stored.get(month, 0):,} rows, load recorded {rows:,}")
    if problems:
        return _check("months", "fail", f"{len(problems)} problem(s)", "; ".join(problems[:4]) + ". Rerun menu 3.")
    return _check("months", "pass", "match")


def _volume_keys(conn):
    """An operator code reports in one province only (the table's key already keeps each row once)."""
    from . import volumes
    both = conn.execute(select(volumes.c.operator_ba_id).group_by(volumes.c.operator_ba_id)
                        .having(func.count(volumes.c.province.distinct()) > 1).limit(1)).first()
    if both:
        return _check("volumes", "fail", "code in two provinces", both[0])
    return _check("volumes", "pass", "one province per code")


def _company_codes(conn):
    """Every reporting operator code is a company, and a BA code belongs to one company."""
    from . import companies, company_identifiers, volumes
    if not conn.execute(select(func.count()).select_from(companies)).scalar():
        return _check("companies", "pass", "not built yet")
    reporters = {c for (c,) in conn.execute(select(volumes.c.operator_ba_id).distinct())}
    known = {c for (c,) in conn.execute(select(companies.c.main_ba_code))}
    twice = conn.execute(select(company_identifiers.c.value).where(company_identifiers.c.id_type == "ba_code")
                         .group_by(company_identifiers.c.value).having(func.count() > 1).limit(1)).first()
    if reporters - known:
        return _check("companies", "fail", f"{len(reporters - known)} codes not companies",
                      f"{_names(reporters - known, 4)}: rerun menu 3")
    if twice:
        return _check("companies", "fail", "code in two companies", twice[0])
    return _check("companies", "pass", f"{len(known):,} companies")


def _summary_totals(conn):
    """The operator summary has one row per reporting code and its oil matches the volumes table."""
    import pandas as pd
    from . import operator_summary, volumes
    rows = pd.read_sql(select(operator_summary.c.ba_code, operator_summary.c.period_start, operator_summary.c.period_end,
                              operator_summary.c.oil_m3), conn)
    if rows.empty:
        return _check("summary", "pass", "not built yet")
    codes = conn.execute(select(func.count(volumes.c.operator_ba_id.distinct()))).scalar()
    start, end = rows.period_start.iloc[0], rows.period_end.iloc[0]
    oil = conn.execute(select(func.sum(volumes.c.volume)).where(
        volumes.c.activity_id == "PROD", volumes.c.product_id == "OIL",
        volumes.c.production_month.between(start, end))).scalar() or 0
    if len(rows) != codes or not rows.ba_code.is_unique:
        return _check("summary", "fail", f"{len(rows):,} rows for {codes:,} codes", "rerun menu 3")
    if abs(rows.oil_m3.sum() - oil) >= len(rows):  # rows are rounded to 0.1 m³
        return _check("summary", "fail", "oil differs", f"summary {rows.oil_m3.sum():,.0f} m³, volumes {oil:,.0f} m³")
    return _check("summary", "pass", f"{len(rows):,} operators")


def _grant_links(conn):
    """Every federal grant recipient was searched by an operator's name, so every one links to a code."""
    from . import company_links
    unlinked = conn.execute(select(func.count()).select_from(company_links).where(
        (company_links.c.source == "federal_grants") & company_links.c.ba_code.is_(None))).scalar()
    if unlinked:
        return _check("grants", "warn", f"{unlinked} unlinked", "grant recipients with no operator code")
    return _check("grants", "pass", "linked")


def check_database(engine=None, store=True, now=None):
    """Every check on the database (read only); with `store`, the results and each table's rows are kept in
    quality_checks. {"run_at", "status": the worst check's, "checks": [{check, status, value, detail}]}."""
    if engine is None:
        from . import get_engine
        engine = get_engine()
    run_at = (now or datetime.now()).isoformat(timespec="seconds")
    path = _sqlite_path(engine)
    rows = table_rows(engine)
    counts = {n: c for n, _, c, _, _ in rows if c is not None}
    with engine.connect() as conn:
        previous = _previous(conn)
        checks = [_integrity(conn, path), _space(conn, path), _stored_months(conn), _volume_keys(conn),
                  _company_codes(conn), _summary_totals(conn), _grant_links(conn)]
    checks += [_journal(path), _disk(path), *_tables(rows), _shrank(counts, previous), _lake(engine), _sources(engine)]
    status = max((c["status"] for c in checks), key=ORDER.get)
    if store:
        with engine.begin() as conn:
            conn.execute(insert(quality_checks), [
                {"run_at": run_at, "source": SOURCE, "check_name": c["check"], "status": c["status"],
                 "value": c["value"], "detail": c["detail"]} for c in checks] + [
                {"run_at": run_at, "source": SOURCE, "check_name": f"{ROWS}{t}", "status": "pass", "value": str(n),
                 "detail": None} for t, n in counts.items()])
    return {"run_at": run_at, "status": status, "checks": checks}


def summary_lines(report):
    """The check's printout, in the update log's layout: its verdict, then a line per warning or failure."""
    checks = report.get("checks", [])
    n = {s: sum(c["status"] == s for c in checks) for s in ORDER}
    verdict = {"pass": "healthy", "warn": "healthy, with warnings", "fail": "NEEDS ATTENTION"}[report["status"]]
    lines = [f"{verdict}: checks {n['pass']} passed, {n['warn']} warned, {n['fail']} failed"]
    for c in checks:
        if c["status"] != "pass":
            lines.append(_check_line(c))
    return lines


def _check_line(c):
    line = f"  {c['status']}  {c['check']} ({c['value']})"
    if c["detail"]:
        line += ": " + c["detail"]
    return line


def print_health(settings=None):
    """Menu option 10: run every check and print the results. Changes nothing."""
    from .connection import make_engine, database_url, DatabaseSettings, describe
    s = settings or DatabaseSettings.from_env()
    engine = make_engine(database_url(s), s)
    path = _sqlite_path(engine)
    print(f"Database: {describe(s)}")
    if path and not os.path.isfile(path):
        print("No database yet: run menu option 3 (Update data sources) to build it.")
        return None
    report = check_database(engine, store=False)
    for line in summary_lines(report):
        print(f"  db_health: {line}")
    for c in report["checks"]:
        if c["status"] == "pass":
            print(f"  db_health: {_check_line(c)}")
    return report
