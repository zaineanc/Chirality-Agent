import time
from contextlib import contextmanager
from datetime import datetime

# The update's log of its steps (menu 3, the web panel's job log, a pipe or a file all see the same lines; the
# terminal's progress bar is drawn only on a real terminal): an outline of the steps first, then every step's start
# and finish, numbered, with how long it took and how long the update has run, then one summary at the end:
#
#   Update started 2026-11-30 10:12, 21 steps
#      1. Petrinex reference lists
#      ...
#   [3/21] AER datasets: started
#   [aer] ...                                    (the step's own lines)
#   [3/21] AER datasets: finished in 0:42 (4:10 so far)
#   ...
#   ==== Update finished at 10:43 after 31:02: 21 of 21 steps finished, 0 with failures ====
#
# ASCII only in these lines: a log or pipe in the Windows code page cannot print every character.


def _clock(seconds):
    seconds = int(seconds)
    if seconds >= 3600:
        return f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"
    return f"{seconds // 60}:{seconds % 60:02d}"


RULE = "=" * 4


class StepLog:
    """The steps of one update. `plan` = every step's label in the order they run; `bar` = the progress display the
    steps advance (core.progress)."""

    def __init__(self, plan, bar):
        self.plan, self.bar = plan, bar
        self.started = time.monotonic()
        self.at = 0
        self.done = []  # (label, the failures it added)

    def outline(self):
        print(f"Update started {datetime.now():%Y-%m-%d %H:%M}, {len(self.plan)} steps")
        for n, label in enumerate(self.plan, 1):
            print(f"  {n:>2}. {label}")

    def _since_start(self):
        return _clock(time.monotonic() - self.started)

    @contextmanager
    def step(self, label, failed):
        """One step: prints its start, then its finish (with the failures it added to `failed`, if any)."""
        self.at += 1
        tag = f"[{self.at}/{len(self.plan)}] {label}"
        before = len(failed)
        print(f"\n{tag}: started")
        self.bar.item(label)
        began = time.monotonic()
        try:
            yield
        except BaseException:
            print(f"{tag}: stopped by an error after {_clock(time.monotonic() - began)}")
            raise
        added = failed[before:]
        took = _clock(time.monotonic() - began)
        if added:
            print(f"{tag}: finished WITH FAILURES ({', '.join(added)}) in {took} ({self._since_start()} so far)")
        else:
            print(f"{tag}: finished in {took} ({self._since_start()} so far)")
        self.done.append((label, added))
        self.bar.advance()

    def summary(self, failed):
        """The last lines: when it finished, how long it took, how many steps finished, and what failed."""
        with_failures = [label for label, added in self.done if added]
        line = (f"Update finished at {datetime.now():%H:%M} after {self._since_start()}: {len(self.done)} of "
                f"{len(self.plan)} steps finished, {len(with_failures)} with failures")
        print(f"\n{RULE} {line} {RULE}")
        if failed:
            print(f"Failed: {', '.join(failed)} (codes and what to do at the end of the run)")
        else:
            print("No failures: every source loaded or was unchanged.")
