import shutil
import sys
import threading
import time

# A reusable terminal progress display for everything that makes the user wait (updates, downloads, embedding, the
# report's LLM request, exports). One line at the bottom of the terminal, redrawn in place:
#
#   ⠹ Updating data 3/9 › Petrinex volumes (Alberta) [██████░░░░░░░░░] 24/56 43% · 2025-07 · 1:12 · ~1:30 left
#
#   with progress("Petrinex volumes (Alberta)", total=len(months)) as bar:
#       for month in months:
#           bar.item(month)          # what it's working on now
#           ...
#           bar.advance()
#   with progress("Waiting for the LLM"):      # no total: a spinner with the elapsed time
#       call()
#
# Nested displays share the line (outer steps › inner bar). Anything printed meanwhile appears above the bar, so code
# keeps using print(). It only draws on a real terminal: in the web panel's job log, a pipe, a file or the tests,
# it is silent and changes nothing. ATLAS_PROGRESS=0 turns it off.

_lock = threading.RLock()
_frames = []          # active displays, outermost first
_state = {"out": None, "proxy": None, "drawn": False, "at_line_start": True, "thread": None, "stop": None}
FRAMES_UNICODE, FRAMES_ASCII = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏", "|/-\\"
REFRESH = 0.12  # seconds between redraws


def _enabled(stream):
    import os
    if os.environ.get("ATLAS_PROGRESS", "1") == "0":
        return False
    try:
        return bool(stream.isatty())
    except Exception:  # a capturing wrapper (the web job log) has no isatty
        return False


def _clock(seconds):
    seconds = int(seconds)
    if seconds >= 3600:
        return f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"
    return f"{seconds // 60}:{seconds % 60:02d}"


class _Proxy:
    """Stands in for sys.stdout while a display is drawn: clears the bar before anything is printed, and draws it
    again once the printed line is complete."""

    def __init__(self, out):
        self.out = out

    def write(self, text):
        if not text:
            return 0
        with _lock:
            _clear()
            self.out.write(text)
            _state["at_line_start"] = text.endswith("\n")
            if _state["at_line_start"]:
                _draw()
        return len(text)

    def flush(self):
        self.out.flush()

    def isatty(self):
        return True

    def __getattr__(self, name):
        return getattr(self.out, name)


def _unicode_ok(out):
    try:
        (FRAMES_UNICODE + "█░›·").encode(getattr(out, "encoding", None) or "ascii")
        return True
    except (UnicodeEncodeError, LookupError):
        return False


def _line():
    """The display line for the current frames."""
    out = _state["out"]
    fancy = _unicode_ok(out)
    # a terminal that can't print the Unicode spinner and bar gets ASCII ones
    frames, bar_full, bar_empty, joiner = FRAMES_ASCII, "#", "-", " > "
    if fancy:
        frames, bar_full, bar_empty, joiner = FRAMES_UNICODE, "█", "░", " › "
    spin = frames[int(time.monotonic() / REFRESH) % len(frames)]
    parts = []
    for frame in _frames[:-1]:  # outer frames: their label and step
        if frame.total:
            parts.append(f"{frame.label} {frame.done + 1}/{frame.total}")
        else:
            parts.append(frame.label)
    inner = _frames[-1]
    elapsed = time.monotonic() - inner.started
    text = inner.label
    if inner.total:
        share = min(inner.done / inner.total, 1.0)
        width = 15
        filled = int(round(share * width))
        bar = bar_full * filled + bar_empty * (width - filled)
        text += f" [{bar}] {inner.done}/{inner.total} {share:.0%}"
    if inner.current:
        text += f" · {inner.current}"
    text += f" · {_clock(elapsed)}"
    if inner.total and 0 < inner.done < inner.total:
        text += f" · ~{_clock(elapsed / inner.done * (inner.total - inner.done))} left"
    parts.append(text)
    width = shutil.get_terminal_size((100, 20)).columns - 1
    line = f"{spin} " + joiner.join(parts)
    if len(line) > width:  # too long: the outer displays shrink to their step count, the inner one stays whole
        outer = []
        for f in _frames[:-1]:
            if f.total:
                outer.append(f"{f.done + 1}/{f.total}")
            else:
                outer.append("…")
        line = f"{spin} " + joiner.join(outer + [text])
    return line[:width]


def _draw():
    if not _frames or not _state["at_line_start"]:
        return
    line = _line()
    _state["out"].write("\r" + line)
    _state["out"].flush()
    _state["drawn"] = len(line)


def _clear():
    if _state["drawn"]:
        _state["out"].write("\r" + " " * _state["drawn"] + "\r")
        _state["drawn"] = False


def _refresh(stop):
    while not stop.wait(REFRESH):
        with _lock:
            if _state["at_line_start"]:  # never in the middle of a line someone is printing
                _clear()
                _draw()


class progress:
    """A progress display (see the top of this module). `total` = how many steps (a bar), None = a spinner."""

    def __init__(self, label, total=None):
        self.label, self.total, self.done, self.current = label, total, 0, None
        self.started = time.monotonic()
        self.active = False

    def __enter__(self):
        with _lock:
            if not _frames:
                out = sys.stdout
                if not _enabled(out):
                    return self
                _state.update(out=out, proxy=_Proxy(out), drawn=False, at_line_start=True, stop=threading.Event())
                sys.stdout = _state["proxy"]
                _state["thread"] = threading.Thread(target=_refresh, args=(_state["stop"],), daemon=True)
                _state["thread"].start()
            elif sys.stdout is not _state["proxy"]:  # a display was started where drawing is off
                return self
            _frames.append(self)
            self.active = True
            self.started = time.monotonic()
            _clear()
            _draw()
        return self

    def item(self, current):
        """What it's working on now (shown after the bar)."""
        with _lock:
            if current is not None:
                current = str(current)
            self.current = current
            self._redraw()

    def advance(self, n=1):
        with _lock:
            self.done += n
            self._redraw()

    def _redraw(self):
        if self.active and _state["at_line_start"]:
            _clear()
            _draw()

    def __exit__(self, *exc):
        with _lock:
            if not self.active:
                return False
            _clear()
            _frames.remove(self)
            self.active = False
            if _frames:
                _draw()
            else:
                _state["stop"].set()
                sys.stdout = _state["out"]
                _state.update(proxy=None, drawn=False)
        if not _frames and _state["thread"]:
            _state["thread"].join(timeout=1)
            _state["thread"] = None
        return False
