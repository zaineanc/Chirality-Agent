import time
from contextlib import contextmanager
from datetime import datetime
from ..core.progress import clock

# The update's log (menu 3, the web panel's job log, a pipe or a file all see the same lines; the terminal's progress
# bar is drawn only on a real terminal). One layout for every step and every source:
#
#   ==== Update started 2026-12-22 10:12: 16 steps ====
#      1. Petrinex reference lists
#      ...
#
#   ---- [4/16] Alberta (AER) ----
#     aer_well_licences: unchanged, 512,345 rows, 3 s
#     aer_spatial: checks 9 passed, 1 warning, 0 failed
#     aer_spatial:   warn  wells without coordinates = 12 (...)
#     aer_spatial: updated, 1,234,567 rows, 41 s
#     aer_frac: FAILED [E104], kept the previous data: ...
#   [4/16] Alberta (AER): done with failures (aer_frac) in 1:02, 4:10 so far
#   ...
#   ==== Update finished 10:43 after 31:02: 16 of 16 steps, 1 with failures ====
#
# Every line inside a step starts with the name the update log, the error report and menu 4 use for that source or
# step (petrinex_volumetric_sk, bcer, operator_summary...), so a line can be traced to its source. A source's result is
# one of RESULTS; a failure is "FAILED [code], kept ...". ASCII only: a log or pipe in the Windows code page cannot
# print every character.

RESULTS = ("new", "updated", "unchanged", "built", "skipped")


def say(key, text):
    """One line of a step: "  <key>: <text>"."""
    print(f"  {key}: {text}")


def result(key, outcome, rows=None, seconds=None):
    """A source's or step's result: "  <key>: <outcome>[, <rows> rows][, <seconds> s]"."""
    parts = [outcome]
    if rows is not None:
        parts.append(f"{rows:,} rows")
    if seconds is not None:
        parts.append(f"{seconds:.0f} s")
    say(key, ", ".join(parts))


def failure(key, error, kept="kept the previous data"):
    """A failure: recorded for the error report (core.alerts) and logged as "  <key>: FAILED [code], <kept>: <error>".
    Returns the code."""
    from ..core import alerts
    code = alerts.record(key, error).code
    say(key, f"FAILED [{code}], {kept}: {error}")
    return code


class StepLog:
    """The steps of one update. `plan` = every step's label in the order they run; `bar` = the progress display the
    steps advance (core.progress)."""

    def __init__(self, plan, bar):
        self.plan, self.bar = plan, bar
        self.started = time.monotonic()
        self.at = 0
        self.done = []  # (label, the failures it added, seconds)

    def outline(self):
        print(f"==== Update started {datetime.now():%Y-%m-%d %H:%M}: {len(self.plan)} steps ====")
        for n, label in enumerate(self.plan, 1):
            print(f"  {n:>2}. {label}")

    def _since_start(self):
        return clock(time.monotonic() - self.started)

    @contextmanager
    def step(self, label, failed):
        """One step: a heading, then its lines, then how it ended (with the failures it added to `failed`, if any)."""
        self.at += 1
        tag = f"[{self.at}/{len(self.plan)}] {label}"
        before = len(failed)
        print(f"\n---- {tag} ----")
        self.bar.item(label)
        began = time.monotonic()
        try:
            yield
        except BaseException:
            print(f"{tag}: stopped by an error after {clock(time.monotonic() - began)}")
            raise
        added = failed[before:]
        ended = "done"
        if added:
            ended = f"done with failures ({', '.join(added)})"
        seconds = time.monotonic() - began
        print(f"{tag}: {ended} in {clock(seconds)}, {self._since_start()} so far")
        self.done.append((label, added, seconds))
        self.bar.advance()

    def timings(self):
        """Each finished step's time, for the update log: [{"step", "seconds", "failed"}] in the order they ran."""
        return [{"step": label, "seconds": round(seconds, 1), "failed": bool(added)}
                for label, added, seconds in self.done]

    def summary(self, failed):
        """The last lines: when it finished, how long it took, how many steps finished, and what failed."""
        with_failures = [label for label, added, _ in self.done if added]
        print(f"\n==== Update finished {datetime.now():%H:%M} after {self._since_start()}: {len(self.done)} of "
              f"{len(self.plan)} steps, {len(with_failures)} with failures ====")
        slowest = sorted(self.done, key=lambda d: d[2], reverse=True)[:3]
        if slowest:
            print("Slowest: " + ", ".join(f"{label} {clock(seconds)}" for label, _, seconds in slowest))
        if failed:
            print(f"Failed: {', '.join(failed)} (codes and what to do below)")
