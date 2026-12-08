import time
from . import bronze, silver, quality
from ...core import alerts
from ...db import dead_queue


def run_source(source):
    """Bronze → silver for one source. Returns "new", "updated" or "unchanged"; raises on failure, in which
    case the previous silver data is kept (and a newly downloaded file stays in bronze for the next try)."""
    started = time.time()
    fetched = source.fetch(bronze.records(source.key))
    changed = False
    for name, (url, content) in fetched.items():
        if content is None:
            bronze.mark_checked(source.key, name)
        else:
            changed |= bronze.save(source.key, name, url, content)

    fingerprint = bronze.fingerprint(source.key, fetched, source.rules_version)
    previous = silver.loaded(source.key)
    if not changed and previous.get("fingerprint") == fingerprint:
        return "unchanged"

    source.dead = []   # what to_silver drops or blanks for a quality reason (pipeline/common/dead.py)
    tables, links = source.to_silver({name: bronze.read(source.key, name) for name in fetched})
    quality.record(source.key, source.checks(tables, links))
    rows = silver.replace(source.key, tables, links, fingerprint, source.provinces, source.dead)
    print(f"[{source.key}] silver: {rows:,} rows saved in {time.time() - started:.0f} s")
    if previous:
        return "updated"
    return "new"


def _load_letter(source, code, error):
    """A failed load as one dead letter (kind load), beside the source's row letters, which stay as they were; the
    next successful load clears it. Never stops the update."""
    found = dead_queue.letter("pipeline", source.key, None, "load", f"load failed [{code}]", None, str(error))
    try:
        dead_queue.write("pipeline", source.key, [found], kinds=["load"])
    except Exception as e:  # the queue is a record, never a reason to fail
        print(f"[{source.key}] dead letter not saved: {e}")


# run_source's result, as the update's log says it
RESULT_WORDS = {"new": "loaded for the first time", "updated": "updated", "unchanged": "unchanged (nothing new)"}


def run_pipeline_sources(keys=None):
    """Bronze → silver for every pipeline source (or just `keys`), one after another. One failing source doesn't
    stop the others. Returns the keys that failed."""
    from ..step1_sources import SOURCES
    from ...core.progress import progress
    failed = []
    todo = [source for source in SOURCES if not keys or source.key in keys]
    with progress("Pipeline sources", total=len(todo)) as bar:
        for n, source in enumerate(todo, 1):
            bar.item(source.name)
            place = f"[{source.key}] {n}/{len(todo)} {source.name}"
            started = time.time()
            try:
                result = run_source(source)
                print(f"{place}: finished, {RESULT_WORDS[result]} ({time.time() - started:.0f} s)")
            except Exception as e:
                code = alerts.record(source.key, e).code
                print(f"{place}: FAILED [{code}], keeping the previous data: {e}")
                _load_letter(source, code, e)
                failed.append(source.key)
            bar.advance()
    return failed
