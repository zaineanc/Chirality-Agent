import os
import shutil
from datetime import datetime
from sqlalchemy import insert, select, text, func
from . import quality_checks, loads
from . import volume_store as VS
from .catalog import table_rows
from ..core.config import DATA_DIR

# The database's health check: run at the end of every update (pipeline/run_update.py) and by menu 14. It reads only,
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
    return engine.url.database if engine.dialect.name == "sqlite" and engine.url.database not in (None, "", ":memory:") else None


def _integrity(conn, path):
    if not path:
        return _check("integrity", "pass", "n/a", "not SQLite: the database server checks itself")
    rows = [r[0] for r in conn.execute(text("PRAGMA quick_check")).fetchall()]
    if rows == ["ok"]:
        return _check("integrity", "pass", "ok")
    return _check("integrity", "fail", f"{len(rows)} problem(s)",
                  "; ".join(rows[:3]) + ". Restore data/metafor.db from a backup, or delete it and rebuild with menu 3.")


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
    mb = os.path.getsize(wal) / 1e6 if os.path.isfile(wal) else 0
    if mb > JOURNAL_MB:
        return _check("journal", "warn", f"{mb:,.0f} MB",
                      "the WAL journal folds back into the database once nothing reads it: stop Atlas, then start it again")
    return _check("journal", "pass", f"{mb:,.0f} MB")


def _disk(path):
    gb = _disk_free(os.path.dirname(os.path.abspath(path)) if path else DATA_DIR) / 1e9
    status = "fail" if gb < DISK_FAIL_GB else "warn" if gb < DISK_WARN_GB else "pass"
    return _check("disk", status, f"{gb:,.0f} GB free",
                  "" if status == "pass" else "an update downloads ~1.5 GB and rewrites tables: free some space")


def _names(names, more=8):
    names = sorted(names)
    return ", ".join(names[:more]) + (f" and {len(names) - more} more" if len(names) > more else "")


def _tables(rows):
    missing = [n for n, _, count, _, _ in rows if count is None]
    empty = [n for n, layer, count, _, _ in rows if count == 0 and layer != "Not used by Atlas"]
    leftover = [n for n, layer, count, _, _ in rows if layer == "Not used by Atlas" and count is not None]
    return [
        _check("missing", "warn" if missing else "pass", len(missing),
               f"{_names(missing)}: Atlas creates them when it starts or on the next update" if missing else ""),
        _check("empty", "warn" if empty else "pass", len(empty),
               f"{_names(empty)}: no rows yet, or their source failed" if empty else ""),
        _check("leftover", "warn" if leftover else "pass", len(leftover),
               f"{_names(leftover)}: not used by Atlas; drop them with Atlas stopped" if leftover else ""),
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
    emptied = [t for t, n in counts.items() if n == 0 and previous.get(t, 0) > 0]
    shrunk = [f"{t} {previous[t]:,} → {n:,}" for t, n in counts.items()
              if previous.get(t) and n < previous[t] * (1 - SHRINK_SHARE) and previous[t] - n >= SHRINK_ROWS and n > 0]
    if emptied:
        return _check("shrank", "fail", f"{len(emptied)} emptied", f"emptied since the last check: {_names(emptied)}")
    if shrunk:
        return _check("shrank", "warn", f"{len(shrunk)} shrank", "; ".join(shrunk[:6]))
    return _check("shrank", "pass", "none" if previous else "first check")


def _lake(engine):
    folder = _lake_dir(engine)
    parquet = VS.store_kind(engine) == "parquet" if _sqlite_path(engine) else False
    if not os.path.isdir(folder):
        # no folder: fine before the first volumes load (a fresh install), a failure once they have loaded
        with engine.connect() as conn:
            loaded = parquet and conn.execute(select(func.count()).select_from(loads).where(
                loads.c.source.like("petrinex_%_volumes%"))).scalar()
        return _check("lake", "fail" if loaded else "pass", "missing" if loaded else "not built yet" if parquet else "not used",
                      f"the volume files are missing: {folder}" if loaded else "")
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
                      f"{_names(bad, 4)}: run the update again (it rewrites the months it downloads), or menu 13 / 12")
    return _check("lake", "pass", f"{files} files, {rows:,} rows")


def _sources(engine):
    from ..pipeline import update_log  # the pipeline imports the database, not the other way round at import time
    fresh = update_log.freshness(engine)
    overdue = [s["label"] for s in fresh if s["overdue"]]
    failed = [s["label"] for s in fresh if s["last_result"] == "failed"]
    if not overdue and not failed:
        return _check("sources", "pass", f"{len(fresh)} sources")
    parts = ([f"overdue: {_names(overdue, 4)}"] if overdue else []) + ([f"last update failed: {_names(failed, 4)}"] if failed else [])
    return _check("sources", "warn", f"{len(overdue)} overdue, {len(failed)} failed", "; ".join(parts))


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
        checks = [_integrity(conn, path), _space(conn, path)]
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
    """The check's printout: its verdict, then a line per warning or failure."""
    checks = report.get("checks", [])
    n = {s: sum(c["status"] == s for c in checks) for s in ORDER}
    verdict = {"pass": "healthy", "warn": "healthy, with warnings", "fail": "NEEDS ATTENTION"}[report["status"]]
    lines = [f"[health] Database {verdict}: {n['pass']} passed, {n['warn']} warning(s), {n['fail']} failed"]
    for c in checks:
        if c["status"] != "pass":
            lines.append(f"[health]   {c['status']}: {c['check']} ({c['value']}){': ' + c['detail'] if c['detail'] else ''}")
    return lines


def print_health(settings=None):
    """Menu option 14: run every check and print the results. Changes nothing."""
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
        print(line)
    for c in report["checks"]:
        if c["status"] == "pass":
            print(f"[health]   pass: {c['check']} ({c['value']})")
    return report
