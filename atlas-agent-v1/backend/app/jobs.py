import sys
import threading
import traceback
from datetime import datetime
from ..core import alerts
from ..core.run_lock import RunLock, Busy

# Runs the menu's actions for the web app in a background thread, one at a time: a second action can't
# start while one is running, so the database never has two writers. Each job also holds the shared run lock
# (backend/core/run_lock.py), so it can't start while the terminal menu runs an update or report, and vice versa.
# Everything the action prints goes into the job's log, which the web app shows live.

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

    def isatty(self):
        # Libraries ask before drawing colours or bars (transformers does when the embedding model loads); the job
        # log is not a terminal
        return False

    def __getattr__(self, name):  # anything else a library asks of stdout (encoding, fileno...): the console's
        return getattr(self.original, name)


def current():
    """The latest job (running or finished) as a dict, or None if none has run since the server started."""
    with _lock:
        if not _job:
            return None
        return dict(_job, log=list(_job["log"]))


def start(kind, action):
    """Start `action()` in the background as a job of this kind. Raises RuntimeError if one is running, here or
    in the terminal menu."""
    global _job
    with _lock:
        if _job and _job["status"] == "running":
            raise RuntimeError(f"'{_job['kind']}' is still running")
        run_lock = RunLock(kind, "web panel")
        try:
            run_lock.acquire()
        except Busy as e:
            raise RuntimeError(str(e)) from None
        _job = {"kind": kind, "status": "running", "started_at": datetime.now().isoformat(timespec="seconds"),
                "finished_at": None, "log": [], "result": None, "error": None, "error_code": None, "failures": []}
        job = _job
    try:
        threading.Thread(target=_run, args=(job, action, run_lock), daemon=True).start()
    except Exception:
        run_lock.release()
        raise
    return current()


def _run(job, action, run_lock=None):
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
        if run_lock:
            run_lock.release()
