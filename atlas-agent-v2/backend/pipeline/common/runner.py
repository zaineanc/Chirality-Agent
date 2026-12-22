import time
from . import bronze, silver, quality
from ...db import dead_queue
from ..step_log import say, result, failure


def run_source(source):
    """Bronze → silver for one source. Returns "new", "updated" or "unchanged"; raises on failure, in which
    case the previous silver data is kept (and a newly downloaded file stays in bronze for the next try)."""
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
    silver.replace(source.key, tables, links, fingerprint, source.provinces, source.dead)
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
        say(source.key, f"dead letter not saved: {e}")


def run_pipeline_sources(keys=None, label="Pipeline sources"):
    """Bronze → silver for every pipeline source (or just `keys`), one after another. One failing source doesn't
    stop the others. Returns the keys that failed."""
    from ..step1_sources import SOURCES
    from ...core.progress import progress
    failed = []
    todo = [source for source in SOURCES if not keys or source.key in keys]
    with progress(label, total=len(todo)) as bar:
        for source in todo:
            bar.item(source.key)
            started = time.time()
            try:
                outcome = run_source(source)
            except Exception as e:
                _load_letter(source, failure(source.key, e), e)
                failed.append(source.key)
            else:
                result(source.key, outcome, silver.loaded(source.key).get("rows"), time.time() - started)
            bar.advance()
    return failed
