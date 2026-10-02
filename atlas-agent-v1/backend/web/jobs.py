import sys
import threading
import traceback
from datetime import datetime
from .. import alerts

# Runs the menu's actions for the web app in a background thread, one at a time: a second action can't
# start while one is running, so the database never has two writers. Everything the action prints goes into
# the job's log, which the web app shows live.

MAX_LOG_LINES = 400
_lock = threading.Lock()
_job = None


class _Tee:
    """Passes printed text through to the console and collects complete lines into the job log."""

    def __init__(self, original, log):
        self.original, self.log, self.partial = original, log, ""

    def write(self, text):
        self.original.write(text)
        self.partial += text
        *lines, self.partial = self.partial.split("\n")
        for line in lines:
            if line.strip():
                self.log.append(line.rstrip())
        del self.log[:-MAX_LOG_LINES]
        return len(text)

    def flush(self):
        self.original.flush()


def current():
    """The latest job (running or finished) as a dict, or None if none has run since the server started."""
    with _lock:
        return dict(_job, log=list(_job["log"])) if _job else None


def start(kind, action):
    """Start `action()` in the background as a job of this kind. Raises RuntimeError if one is running."""
    global _job
    with _lock:
        if _job and _job["status"] == "running":
            raise RuntimeError(f"'{_job['kind']}' is still running")
        _job = {"kind": kind, "status": "running", "started_at": datetime.now().isoformat(timespec="seconds"),
                "finished_at": None, "log": [], "result": None, "error": None, "error_code": None, "failures": []}
        job = _job
    threading.Thread(target=_run, args=(job, action), daemon=True).start()
    return current()


def _run(job, action):
    original = sys.stdout
    sys.stdout = _Tee(original, job["log"])
    alerts.start_run()  # one job at a time, so the run's failures are this job's
    code = None
    try:
        result, status, error = action(), "done", None
    except Exception as e:
        traceback.print_exc(file=original)
        failure = alerts.record(job["kind"], e)
        print(f"Stopped: {failure.line()}")
        result, status, error, code = None, "failed", str(e), failure.code
    finally:
        failures = alerts.failures_as_dicts()
        if failures:
            print("\n".join(alerts.summary_lines()))
        sys.stdout = original
    with _lock:
        job.update(result=result, status=status, error=error, error_code=code, failures=failures,
                   finished_at=datetime.now().isoformat(timespec="seconds"))
