from collections import namedtuple
from datetime import datetime
from sqlalchemy import insert
from ...db import get_engine, quality_checks

# Quality checks on a source's silver tables, run on every build. Every result is recorded in quality_checks;
# a "fail" stops the build, so the previous silver data is kept; a "warn" is printed and recorded only.

Check = namedtuple("Check", "name status value detail")


class QualityError(ValueError):
    pass


def min_rows(df, minimum, name="rows"):
    """Fails if the table has fewer rows than a complete file would (e.g. a download cut short)."""
    ok = len(df) >= minimum
    return Check(name, "pass" if ok else "fail", f"{len(df):,}", f"at least {minimum:,} expected")


def unique(df, columns, name=None):
    duplicates = int(df.duplicated(columns).sum())
    return Check(name or f"unique {'+'.join(columns)}", "pass" if not duplicates else "fail", f"{duplicates:,} duplicates", "")


def share_filled(df, column, minimum, fail=False):
    share = float(df[column].notna().mean()) if len(df) else 1.0
    status = "pass" if share >= minimum else "fail" if fail else "warn"
    return Check(f"{column} filled", status, f"{share:.1%}", f"at least {minimum:.0%} expected")


def not_negative(df, column):
    negative = int((df[column] < 0).sum())
    return Check(f"{column} not negative", "pass" if not negative else "warn", f"{negative:,} negative", "")


def at_least(value, minimum, name, detail="", fail=False):
    ok = value >= minimum
    return Check(name, "pass" if ok else "fail" if fail else "warn", f"{value:.1%}" if isinstance(value, float) else str(value), detail)


def record(source, checks):
    """Save the checks, print a one-line summary (plus each warning or failure), and raise QualityError if any
    failed."""
    run_at = datetime.now().isoformat(timespec="seconds")
    if checks:  # an empty insert would try to add one blank row
        with get_engine().begin() as conn:
            conn.execute(insert(quality_checks), [{"run_at": run_at, "source": source, "check_name": c.name,
                                                   "status": c.status, "value": str(c.value)[:100],
                                                   "detail": str(c.detail)[:300]} for c in checks])
    counts = {s: sum(c.status == s for c in checks) for s in ("pass", "warn", "fail")}
    print(f"[{source}] quality: {counts['pass']} passed, {counts['warn']} warnings, {counts['fail']} failed")
    for c in checks:
        if c.status != "pass":
            print(f"[{source}]   {c.status}: {c.name} = {c.value} ({c.detail})")
    failed = [c.name for c in checks if c.status == "fail"]
    if failed:
        raise QualityError(f"quality checks failed: {', '.join(failed)}")
