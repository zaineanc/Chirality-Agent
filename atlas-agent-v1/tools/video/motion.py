"""A hand on the mouse: pointer moves and scrolling that read as a person, not a script.

Pointer moves
  * the time grows with distance the way aimed movements do (Fitts's law): short hops are quick, long reaches slower;
  * the speed follows a minimum-jerk profile (starts gently, peaks mid-way, settles), the smoothest a wrist moves;
  * the path bows a little to one side, as an arm pivoting at the elbow does;
  * long reaches land a few pixels past the target and correct back in a short second movement;
  * the pointer rests a moment on a control before it presses, and the press lasts as long as a finger's does.

Scrolling
  * one flick is many small wheel steps at the screen's 60 Hz with a bell-shaped speed (the wheel's momentum), never
    one jump or a train of equal chunks; long scrolls are split into two or three flicks with a pause between.

Everything is timed by the clock, not by step counts, so a busy page never slows the hand down.
"""
import math
import random
import time

TICK_MS = 16            # one screen refresh
rng = random.Random(21)


def min_jerk(t):
    """Position along a minimum-jerk move at time fraction t (0..1)."""
    t = min(1.0, max(0.0, t))
    return t * t * t * (10 - 15 * t + 6 * t * t)


def fitts_seconds(distance, width=24.0):
    """How long an aimed move takes: a + b * log2(1 + D / W), kept between 0.25 and 1.1 s."""
    seconds = 0.22 + 0.12 * math.log2(1 + distance / width)
    return min(1.1, max(0.25, seconds))


def bezier(p0, p1, p2, p3, t):
    u = 1 - t
    x = u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0]
    y = u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1]
    return x, y


class Hand:
    """Drives a Playwright page's mouse. `log(kind, data)` is told about clicks, keys and scrolls (the sound track)."""

    def __init__(self, page, x, y, log=None):
        self.page = page
        self.x, self.y = float(x), float(y)
        self.log = log
        page.mouse.move(self.x, self.y)

    def _note(self, kind, data=None):
        if self.log:
            self.log(kind, data)

    def _wait(self, ms):
        self.page.wait_for_timeout(max(1, int(ms)))

    # ---------------------------------------------------------------- pointer
    def _stroke(self, tx, ty, seconds, bow):
        """One movement to (tx, ty) along a bowed curve with a minimum-jerk speed profile."""
        x0, y0 = self.x, self.y
        dx, dy = tx - x0, ty - y0
        dist = math.hypot(dx, dy)
        if dist < 1:
            return
        nx, ny = -dy / dist, dx / dist
        c1 = (x0 + dx * 0.25 + nx * bow * dist, y0 + dy * 0.25 + ny * bow * dist)
        c2 = (x0 + dx * 0.7 + nx * bow * 0.6 * dist, y0 + dy * 0.7 + ny * bow * 0.6 * dist)
        began = time.time()
        while True:
            done = min(1.0, (time.time() - began) / seconds)
            px, py = bezier((x0, y0), c1, c2, (tx, ty), min_jerk(done))
            # a slight tremor mid-move, none at the ends
            shake = math.sin(math.pi * done) * 0.35
            px += rng.uniform(-shake, shake)
            py += rng.uniform(-shake, shake)
            self.page.mouse.move(px, py)
            if done >= 1.0:
                break
            self._wait(TICK_MS)
        self.page.mouse.move(tx, ty)
        self.x, self.y = tx, ty

    def to(self, x, y, speed=1.0):
        """Move the pointer to (x, y) CSS px."""
        dist = math.hypot(x - self.x, y - self.y)
        if dist < 2:
            return
        seconds = fitts_seconds(dist) / speed
        bow = rng.choice((-1, 1)) * rng.uniform(0.04, 0.1)
        if dist > 220:
            # land a little past the target, then correct back
            ux, uy = (x - self.x) / dist, (y - self.y) / dist
            over = min(16.0, dist * 0.035)
            side = rng.uniform(-4, 4)
            self._stroke(x + ux * over - uy * side, y + uy * over + ux * side, seconds * 0.88, bow)
            self._stroke(x, y, rng.uniform(0.12, 0.17), 0.0)
            return
        self._stroke(x, y, seconds, bow)

    def box(self, locator, timeout=15000):
        """A visible element's box, scrolled into view with a natural scroll first when it is off screen."""
        loc = locator.locator("visible=true").first
        loc.wait_for(state="visible", timeout=timeout)
        box = loc.bounding_box()
        height = self.page.viewport_size["height"]
        if box["y"] < 60 or box["y"] + box["height"] > height - 20:
            self.scroll(box["y"] + box["height"] / 2 - height * 0.5)
            box = loc.bounding_box()
        return box

    def over(self, locator, fx=0.5, fy=0.5, speed=1.0):
        """Move onto an element (fx, fy = where on it, 0..1), with a slightly human landing spot."""
        b = self.box(locator)
        x = b["x"] + b["width"] * fx + rng.uniform(-0.08, 0.08) * min(b["width"], 40)
        y = b["y"] + b["height"] * fy + rng.uniform(-0.12, 0.12) * min(b["height"], 20)
        self.to(x, y, speed)
        return x, y

    def press(self):
        """A click where the pointer is: a short rest, then a finger-length press."""
        self._wait(rng.uniform(110, 230))
        self._note("click")
        self.page.mouse.down()
        self._wait(rng.uniform(70, 110))
        self.page.mouse.up()

    def click(self, locator, fx=0.5, fy=0.5, after=350):
        self.over(locator, fx, fy)
        self.press()
        self._wait(after)

    def hover(self, locator, ms=600, fx=0.5, fy=0.5):
        self.over(locator, fx, fy)
        self._wait(ms)

    def drift(self, dx, dy):
        """A small idle move, as a hand at rest does while someone reads."""
        self.to(self.x + dx, self.y + dy, speed=0.6)

    # ---------------------------------------------------------------- keyboard
    def type(self, text):
        for i, ch in enumerate(text):
            self._note("key")
            self.page.keyboard.type(ch)
            pause = rng.uniform(65, 130)
            if ch == " " or (i and text[i - 1] == " "):
                pause += rng.uniform(20, 60)
            self._wait(pause)

    # ---------------------------------------------------------------- scrolling
    def flick(self, dy, seconds=None, sideways=False):
        """One wheel flick of dy px (sideways: across): small steps at 60 Hz, speed rising and falling like a wheel's
        momentum."""
        if seconds is None:
            seconds = min(1.1, max(0.45, 0.35 + abs(dy) / 1400))
        sent = 0.0
        carry = 0.0
        began = time.time()
        while True:
            done = min(1.0, (time.time() - began) / seconds)
            target = dy * min_jerk(done)
            step = target - sent + carry
            whole = round(step)
            carry = step - whole
            if whole and sideways:
                self.page.mouse.wheel(whole, 0)
            elif whole:
                self.page.mouse.wheel(0, whole)
            sent = target
            if done >= 1.0:
                break
            self._wait(TICK_MS)

    def scroll(self, dy, at=None):
        """Scroll dy px (positive = down) where the pointer is, or over `at` (x, y); long scrolls in a few flicks."""
        if at is not None:
            self.to(at[0], at[1])
        self._note("scroll", dy)
        parts = 1
        if abs(dy) > 700:
            parts = 2
        if abs(dy) > 1500:
            parts = 3
        weights = [rng.uniform(0.8, 1.2) for _ in range(parts)]
        total = sum(weights)
        for i, w in enumerate(weights):
            self.flick(dy * w / total)
            if i < parts - 1:
                self._wait(rng.uniform(140, 260))
        self._wait(180)

    def scroll_across(self, dx, at=None):
        """Scroll a wide table sideways by dx px (positive = right), as a trackpad's sideways swipe."""
        if at is not None:
            self.to(at[0], at[1])
        self._note("scroll", dx)
        self.flick(dx, sideways=True)
        self._wait(180)

    def zoom_map(self, clicks, at=None, seconds=0.9):
        """Zoom a map in (clicks > 0) or out with the wheel, like a trackpad pinch: smooth, one gesture per click."""
        if at is not None:
            self.to(at[0], at[1])
        for _ in range(abs(clicks)):
            direction = -1
            if clicks < 0:
                direction = 1
            self.flick(direction * 240, seconds)
            self._wait(rng.uniform(220, 380))
