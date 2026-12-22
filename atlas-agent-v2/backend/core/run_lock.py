import json
import os
from datetime import datetime
from .config import DATA_DIR

# One Atlas action at a time on this computer, across processes: the terminal menu and the web panel are separate
# programs, so the panel's own one-job-at-a-time check can't stop a menu update and a panel update from writing to
# the database together. The operating system holds a lock on data/atlas.lock while an action runs and releases it
# when the action ends or its process stops, even after a crash, so a lock is never left behind. What holds it is
# written next to it (atlas.lock.json) for the "busy" message.

LOCK_PATH = os.path.join(DATA_DIR, "atlas.lock")


class Busy(RuntimeError):
    """Another Atlas action is running."""


def _info_path(path):
    return path + ".json"


def _lock(f):
    """Lock the file's first byte without waiting. True if this process now holds it."""
    f.seek(0)
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _unlock(f):
    f.seek(0)
    if os.name == "nt":
        import msvcrt
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def holder(path=None):
    """What holds the lock, as written by it ({"action", "where", "pid", "started_at"}), or None."""
    try:
        with open(_info_path(path or LOCK_PATH), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


class RunLock:
    """with RunLock("update", "terminal menu"): ... — raises Busy if another action holds the lock."""

    def __init__(self, action, where, path=None):
        self.action, self.where, self.path, self.file = action, where, path or LOCK_PATH, None

    def acquire(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        f = open(self.path, "a+")  # "a+": never empties a file another process has open
        if not _lock(f):
            f.close()
            h = holder(self.path)
            who = "another Atlas action"  # when the lock file says nothing about its holder
            if h:
                who = f"{h['action']} from the {h['where']}, started {h['started_at'][11:16]}"
            raise Busy(f"Another Atlas action is running ({who}). Wait until it finishes, then try again: "
                       "one action at a time keeps the database consistent.")
        self.file = f
        info = {"action": self.action, "where": self.where, "pid": os.getpid(),
                "started_at": datetime.now().isoformat(timespec="seconds")}
        with open(_info_path(self.path), "w", encoding="utf-8") as out:
            json.dump(info, out)
        return self

    def release(self):
        if self.file is None:
            return
        try:
            os.remove(_info_path(self.path))
        except OSError:
            pass
        try:
            _unlock(self.file)
        finally:
            self.file.close()
            self.file = None

    def __enter__(self):
        return self.acquire()

    def __exit__(self, *exc):
        self.release()
