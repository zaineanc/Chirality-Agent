from collections import namedtuple
from datetime import datetime
from sqlalchemy import insert
from ...db import get_engine, quality_checks
from ..step_log import say

# Quality checks on a source's silver tables, run on every build. Every result is recorded in quality_checks;
# a "fail" stops the build, so the previous silver data is kept; a "warn" is printed and recorded only.

Check = namedtuple("Check", "name status value detail")


class QualityError(ValueError):
    pass


def pass_or(ok, otherwise="fail"):
    """A check's status: "pass" when `ok`, else `otherwise` ("fail" or "warn")."""
    if ok:
        return "pass"
    return otherwise


def _shortfall(fail):
    """The status of a check that falls short: "fail" when it must stop the build, else "warn"."""
    if fail:
        return "fail"
    return "warn"


def share(mask, empty=1.0):
    """The share of rows where the boolean Series `mask` is true, as a float; `empty` when it has no rows."""
    if len(mask):
        return float(mask.mean())
    return empty


def min_rows(df, minimum, name="rows"):
    """Fails if the table has fewer rows than a complete file would (e.g. a download cut short)."""
    ok = len(df) >= minimum
    return Check(name, pass_or(ok), f"{len(df):,}", f"at least {minimum:,} expected")


def unique(df, columns, name=None):
    duplicates = int(df.duplicated(columns).sum())
    return Check(name or f"unique {'+'.join(columns)}", pass_or(not duplicates), f"{duplicates:,} duplicates", "")


def share_filled(df, column, minimum, fail=False):
    filled = share(df[column].notna())  # an empty table has nothing missing
    status = pass_or(filled >= minimum, _shortfall(fail))
    return Check(f"{column} filled", status, f"{filled:.1%}", f"at least {minimum:.0%} expected")


def not_negative(df, column):
    negative = int((df[column] < 0).sum())
    return Check(f"{column} not negative", pass_or(not negative, "warn"), f"{negative:,} negative", "")


def at_least(value, minimum, name, detail="", fail=False):
    ok = value >= minimum
    if isinstance(value, float):  # a share
        shown = f"{value:.1%}"
    else:
        shown = str(value)
    return Check(name, pass_or(ok, _shortfall(fail)), shown, detail)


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
    say(source, f"checks {counts['pass']} passed, {counts['warn']} warned, {counts['fail']} failed")
    for c in checks:
        if c.status != "pass":
            say(source, f"  {c.status}  {c.name} = {c.value} ({c.detail})")
    failed = [c.name for c in checks if c.status == "fail"]
    if failed:
        raise QualityError(f"quality checks failed: {', '.join(failed)}")
