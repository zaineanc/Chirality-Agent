import json
import re
from datetime import datetime
from sqlalchemy import select, insert, delete, func
from ..db import get_engine, loads, bronze_files, update_runs, update_log  # noqa: F401 (get_engine: web /updates)

# The update log: what every Update data run did to each source, kept as history (update_runs, update_log), for the
# Data sources page's timeline and freshness, and the app's "What's new" notice. Worked out from outside the update: the
# `loads` and `bronze_files` records before and after the run, plus the run's failures (alerts). A source "changed" when
# its stored data was saved again (a newer loads time), with its rows before and after and any new months; "failed" when
# the run recorded a failure for it. Logging never breaks an update: any error here is printed and skipped.
# No heavy imports: the web server reads it.

# Each source in the update's order: (loads source key, label, the days it usually goes without changing). The rhythm is
# a judgement from how each publisher releases (Petrinex nightly lists, monthly volumes, ECCC's yearly GHGRP...); a source
# is "overdue" past 1.5 × its rhythm.
SOURCES = [
    ("petrinex_reference", "Petrinex reference lists", 7),
    ("petrinex_volumetric", "Petrinex volumes, Alberta", 35),
    ("petrinex_volumetric_sk", "Petrinex volumes, Saskatchewan", 35),
    ("aer_well_licences", "AER well licences", 14),
    ("aer_incidents", "AER releases", 45),
    ("aer_inactive_wells", "AER inactive wells", 45),
    ("bcer", "BC Energy Regulator", 35),
    ("bcer_registers", "BC incidents, dormant wells and pipelines", 35),
    ("aer_spatial", "AER well, facility, release and pipeline locations", 35),
    ("sk_energy", "Saskatchewan wells, incidents and pipelines", 14),
    ("ghgrp", "GHGRP emissions", 400),
    ("federal_grants", "Federal grants", 120),
    ("petrinex_operator_history", "Petrinex facility operator history", 14),
    ("petrinex_business_associates", "Petrinex business associates", 30),
    ("petrinex_well_infrastructure", "Petrinex well infrastructure", 14),
    ("aer_frac", "AER frac water and proppant", 45),
    ("bcer_frac", "BCER frac disclosures", 35),
    ("bcer_well_detail", "BCER well detail", 14),
    ("aer_frac_water", "AER frac water sources", 45),
    ("ab_land_sales", "Alberta land sales", 14),
    ("sk_land_sales", "Saskatchewan land sales", 60),
    ("bc_land_sales", "BC land sales", 60),
    ("ab_rights", "Alberta mineral rights", 70),
    ("sk_rights", "Saskatchewan mineral rights", 60),
    ("bc_rights", "BC mineral rights", 35),
]
LABELS = {key: label for key, label, _ in SOURCES}
# The update's later steps, as alerts name their failures
STEPS = {"companies": "Company groups", "conformed": "Conformed tables", "operator_summary": "Operator and company summaries",
         "target_monthly": "Monthly series", "exports": "Exports", "map_cache": "Map", "db_statistics": "Database statistics",
         "company_candidates": "Company link suggestions"}
# Failure keys that name a source differently from its loads key
ALIASES = {"volumetric": "petrinex_volumetric", "volumetric_sk": "petrinex_volumetric_sk", "petrinex": "petrinex_reference"}
# An update can run some sources only: by these names, by a group ("volumetric", "aer", "pipeline"), or under the name
# the update itself uses (UPDATE_NAMES; the rest are the same)
GROUPS = {"petrinex_volumetric": "volumetric", "petrinex_volumetric_sk": "volumetric",
          "aer_well_licences": "aer", "aer_incidents": "aer", "aer_inactive_wells": "aer",
          **{k: "pipeline" for k in ("bcer", "bcer_registers", "aer_spatial", "sk_energy", "ghgrp",
                                     "federal_grants", "petrinex_operator_history", "petrinex_business_associates",
                                     "petrinex_well_infrastructure", "aer_frac", "bcer_frac", "bcer_well_detail", "aer_frac_water",
                                     "ab_land_sales", "sk_land_sales", "bc_land_sales", "ab_rights", "sk_rights", "bc_rights")}}
UPDATE_NAMES = {"petrinex_reference": "petrinex", "petrinex_volumetric": "volumetric_ab", "petrinex_volumetric_sk": "volumetric_sk"}
OVERDUE_FACTOR = 1.5


def covered(keys):
    """The sources (by their names here) an update of `keys` runs; None = every one."""
    if not keys:
        return {key for key, _, _ in SOURCES}
    keys = set(keys)
    return {key for key, _, _ in SOURCES
            if key in keys or UPDATE_NAMES.get(key) in keys or GROUPS.get(key) in keys}
MONTH = re.compile(r"\d{4}-\d{2}$")


def _now(now=None):
    return (now or datetime.now()).isoformat(timespec="seconds")


def _snapshot(conn):
    """{source: {"loaded_at", "rows", "units"}} from loads."""
    out = {}
    for source, unit, at, rows in conn.execute(select(loads.c.source, loads.c.unit, loads.c.loaded_at, loads.c.rows)):
        s = out.setdefault(source, {"loaded_at": "", "rows": 0, "units": set()})
        s["loaded_at"] = max(s["loaded_at"], at or "")
        s["rows"] += rows or 0
        s["units"].add(unit)
    return out


def start(engine, now=None, sources=None):
    """The run's start: its id, the sources it runs (`sources` as an update names them; None = every one) and the
    records before it (None if they can't be read: nothing is then logged)."""
    try:
        with engine.connect() as conn:
            return {"run_id": _now(now), "before": _snapshot(conn), "covered": covered(sources)}
    except Exception as e:
        print(f"[update log] Not recording this update: {e}")
        return None


def _month(m):
    return datetime.strptime(m, "%Y-%m").strftime("%b %Y")


def _row_count(record):
    """A snapshot record's row count (None when the source had no record)."""
    if record:
        return record["rows"]
    return None


def _result(failed, changed):
    """A source's result in this update: "failed", "changed" or "unchanged"."""
    if failed:
        return "failed"
    if changed:
        return "changed"
    return "unchanged"


def _entries(before, after, failures, ran=None):
    """(per-source rows, failure lines for the later steps): only the sources the run ran (`ran`; None = every one)."""
    failed = {}
    for f in failures:
        key = f.source.split()[0]
        failed.setdefault(ALIASES.get(key, key), f.code)
    rows = []
    for key, _, _ in SOURCES:
        if ran is not None and key not in ran and key not in failed:
            continue
        b, a = before.get(key), after.get(key)
        new_months = sorted(u for u in (a or {}).get("units", set()) - (b or {}).get("units", set()) if MONTH.match(u))
        changed = a is not None and (b is None or a["loaded_at"] > b["loaded_at"])
        rows.append({"source": key, "result": _result(key in failed, changed), "rows_before": _row_count(b),
                     "rows_after": _row_count(a), "months_new": "; ".join(new_months) or None,
                     "error_code": failed.get(key)})
    steps = [(STEPS.get(k, k), code) for k, code in failed.items() if k not in LABELS]
    return rows, steps


def _lines(rows, steps):
    """The "what's new" lines: new months first, then sources updated, then failures."""
    months, updated, failures = [], [], []
    for r in rows:
        label = LABELS[r["source"]]
        if r["result"] == "failed":
            failures.append(f"{label} failed [{r['error_code']}]")
        elif r["result"] == "changed" and r["months_new"]:
            months.append(f"{', '.join(_month(m) for m in r['months_new'].split('; '))} volumes added: {label}")
        elif r["result"] == "changed":
            delta = (r["rows_after"] or 0) - (r["rows_before"] or 0)
            if delta:
                updated.append(f"{label} updated ({delta:+,} rows)")
            else:
                updated.append(f"{label} updated")
    failures += [f"{label} failed [{code}]" for label, code in steps]
    return months + updated + failures or ["No new data: every source was unchanged"]


def finish(engine, run, failures, now=None):
    """Record the run: each source's result and the "what's new" lines, in one transaction."""
    if run is None:
        return
    try:
        with engine.begin() as conn:
            rows, steps = _entries(run["before"], _snapshot(conn), failures, run.get("covered"))
            lines = _lines(rows, steps)
            conn.execute(delete(update_log).where(update_log.c.run_id == run["run_id"]))
            conn.execute(delete(update_runs).where(update_runs.c.run_id == run["run_id"]))
            conn.execute(insert(update_runs).values(
                run_id=run["run_id"], finished_at=_now(now), changed=sum(r["result"] == "changed" for r in rows),
                failed=sum(r["result"] == "failed" for r in rows) + len(steps), lines=json.dumps(lines)))
            conn.execute(insert(update_log), [{"run_id": run["run_id"], **r} for r in rows])
    except Exception as e:
        print(f"[update log] Could not record this update: {e}")


def history(engine, limit=20):
    """The latest runs, newest first, each with its lines and per-source results."""
    with engine.connect() as conn:
        runs = conn.execute(select(update_runs).order_by(update_runs.c.run_id.desc()).limit(limit)).mappings().all()
        ids = [r["run_id"] for r in runs]
        entries = []
        if ids:
            entries = conn.execute(select(update_log).where(update_log.c.run_id.in_(ids))).mappings().all()
    order = {key: i for i, (key, _, _) in enumerate(SOURCES)}
    out = []
    for r in runs:
        sources = sorted((dict(e, label=LABELS.get(e["source"], e["source"])) for e in entries if e["run_id"] == r["run_id"]),
                         key=lambda e: order.get(e["source"], 99))
        out.append({"run_id": r["run_id"], "started_at": r["run_id"], "finished_at": r["finished_at"],
                    "changed": r["changed"], "failed": r["failed"], "lines": json.loads(r["lines"] or "[]"),
                    "sources": sources})
    return out


def freshness(engine, now=None):
    """Each source, in the update's order: when its stored data last changed, when an update last checked it, its usual
    rhythm, days since it changed and whether that is overdue, and its result in the last update."""
    now = now or datetime.now()
    with engine.connect() as conn:
        changed = dict(conn.execute(select(loads.c.source, func.max(loads.c.loaded_at)).group_by(loads.c.source)).all())
        files = dict(conn.execute(select(bronze_files.c.source, func.max(bronze_files.c.fetched_at))
                                  .group_by(bronze_files.c.source)).all())
        checked_files = dict(conn.execute(select(bronze_files.c.source, func.max(bronze_files.c.checked_at))
                                          .group_by(bronze_files.c.source)).all())
        # each source's latest logged result and the end of the update that ran it (a partial update logs only its own)
        logged = conn.execute(select(update_log.c.source, update_log.c.result, update_runs.c.finished_at)
                              .join(update_runs, update_runs.c.run_id == update_log.c.run_id)
                              .order_by(update_log.c.run_id)).all()
    results = {source: result for source, result, _ in logged}
    checks = {source: finished for source, _, finished in logged}
    out = []
    for key, label, days in SOURCES:
        last = max(filter(None, [changed.get(key), files.get(key)]), default=None)
        since = None  # never loaded
        if last:
            since = (now - datetime.fromisoformat(last)).days
        checked = checks.get(key) or checked_files.get(key)
        out.append({"source": key, "label": label, "last_changed": last, "last_checked": checked,
                    "expected_days": days, "days_since_change": since,
                    "overdue": since is not None and since > days * OVERDUE_FACTOR, "last_result": results.get(key)})
    return out


def retry_sources(engine, fresh=None):
    """The sources an update of "the failed and the unchecked" runs, in the update's order: those whose last result
    was a failure and those no update has checked yet (from `fresh`, freshness's answer, when given)."""
    return [s["source"] for s in (fresh or freshness(engine)) if s["last_result"] == "failed" or s["last_checked"] is None]
