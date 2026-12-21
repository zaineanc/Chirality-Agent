"""Record the app beats of script.py in one take on the recording server (serve.py must be running on :8002).

    py tools/video/record.py

Signs in off camera as the member account, then records the browser's own screencast (2400 x 1350 frames) into
out/takes/main/: frames/*.jpg and timeline.json (frame times, cut spans, and events: beats, clicks, keys, zooms).
Each beat starts its line once the last one has ended and holds until its line is done, so the narration sets the
pace. Loading waits are cut from the film. The pointer is drawn into the page; operator lists stay hidden.
"""
import json
import os
import re
import shutil
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config  # noqa: E402
import script  # noqa: E402
from motion import Hand  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
OUT = os.path.join(config.TAKES, "main")
SAMPLE = os.path.join(config.DATA, "sample", "completion_stages_WA49366.csv")
WELL = "49366"
UPLOAD_TITLE = "Completion stages (sample)"
ACCOUNT_ID = "vermilion"

# drawn into every page: the pointer and its click ripple; target-list links shown as plain text; any operator
# picker's list hidden until something is typed (the recording never shows the operator list)
PAGE_JS = r"""
(() => {
  if (window.__videoReady) return;
  window.__videoReady = true;
  const css = `
    :root, :root[data-theme], .nav-chrome { --link: var(--ink) !important; }
    *:has(> input[placeholder="Search operators"]:placeholder-shown) > [role=listbox] { visibility: hidden !important; }
    [role=dialog][aria-label=Search]:has(input:placeholder-shown) [role=listbox] { visibility: hidden !important; }
    #v-cursor { position: fixed; left: 0; top: 0; width: 24px; height: 24px; z-index: 2147483647; pointer-events: none;
      transform: translate(-100px, -100px); filter: drop-shadow(0 1px 2px rgba(0,0,0,.6)); }
    .v-ripple { position: fixed; z-index: 2147483646; pointer-events: none; width: 36px; height: 36px;
      margin: -18px 0 0 -18px; border-radius: 50%; border: 2px solid rgba(255,255,255,.85);
      background: rgba(255,255,255,.16); animation: v-ripple .5s ease-out forwards; }
    @keyframes v-ripple { from { transform: scale(.3); opacity: 1; } to { transform: scale(1.2); opacity: 0; } }`;
  const go = () => {
    const st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);
    const c = document.createElement('div'); c.id = 'v-cursor';
    c.innerHTML = '<svg viewBox="0 0 24 24" width="24" height="24"><path d="M3 2 L3 19 L7.6 14.9 L10.6 21.6 L13.6 20.3 L10.7 13.7 L17 13.4 Z" fill="#fff" stroke="#111" stroke-width="1.3" stroke-linejoin="round"/></svg>';
    document.body.appendChild(c);
    addEventListener('mousemove', e => { c.style.transform = `translate(${e.clientX - 3}px, ${e.clientY - 2}px)`; }, true);
    addEventListener('mousedown', e => {
      const r = document.createElement('div'); r.className = 'v-ripple';
      r.style.left = e.clientX + 'px'; r.style.top = e.clientY + 'px';
      document.body.appendChild(r); setTimeout(() => r.remove(), 600);
    }, true);
  };
  if (document.body) go(); else document.addEventListener('DOMContentLoaded', go);
})();
"""

# the rect (CSS px) of the panel that holds a heading's text: the closest ancestor at least min_w x min_h
LEAVE_EARLY_S = -0.9   # the next page is opened while the last words are still being said

# the Shared page's details panel scrolled so its Upload heading sits at the top
UPLOAD_TOP_JS = """() => {
  const h = [...document.querySelectorAll('*')].find(e => e.childElementCount === 0 && e.textContent.trim() === 'Upload'
    && e.getBoundingClientRect().width > 0);
  if (h) h.scrollIntoView({block: 'start'});
}"""

PANEL_JS = """(el, [minW, minH]) => {
  while (el && el.parentElement) {
    const r = el.getBoundingClientRect();
    if (r.width >= minW && r.height >= minH) return [r.x, r.y, r.width, r.height];
    el = el.parentElement;
  }
  return null;
}"""


class Recorder:
    def __init__(self, page, out):
        self.page = page
        self.out = out
        self.frames = []
        self.cuts = []
        self.events = []
        self.misses = []
        self.texts = []
        self.started = None
        self.voice_end = 0.0
        self.secs, _ = script.voice_seconds()
        self.hand = Hand(page, config.CSS_W * 0.55, config.CSS_H * 0.5, self.event)
        os.makedirs(os.path.join(out, "frames"), exist_ok=True)

    # ---------------------------------------------------------------- capture
    def start(self):
        self.cdp = self.page.context.new_cdp_session(self.page)
        self.cdp.on("Page.screencastFrame", self._frame)
        self.started = time.time()
        self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 92, "everyNthFrame": 1,
                                               "maxWidth": int(config.CSS_W * config.DSF),
                                               "maxHeight": int(config.CSS_H * config.DSF)})

    def _frame(self, ev):
        stamp = ev["metadata"].get("timestamp") or time.time()
        name = os.path.join("frames", f"{len(self.frames):06d}.jpg")
        with open(os.path.join(self.out, name), "wb") as f:
            import base64
            f.write(base64.b64decode(ev["data"]))
        self.frames.append((stamp, name))
        try:
            self.cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})
        except Exception:
            pass

    def stop(self):
        ended = time.time()
        self.cdp.send("Page.stopScreencast")
        self.page.wait_for_timeout(300)
        with open(os.path.join(self.out, "timeline.json"), "w", encoding="utf-8") as f:
            json.dump({"start": self.started, "end": ended, "frames": self.frames, "cuts": self.cuts,
                       "events": self.events, "misses": self.misses,
                       "texts": self.texts}, f)

    # ---------------------------------------------------------------- time
    def event(self, kind, data=None):
        self.events.append((time.time(), kind, data))

    def film_now(self):
        gone = sum(b - a for a, b in self.cuts)
        return time.time() - self.started - gone

    def hold(self, ms):
        self.page.wait_for_timeout(int(ms))

    def cut(self, fn):
        """Run fn with its time cut from the film (waits and setup the viewer needn't see)."""
        began = time.time()
        fn()
        self.cuts.append((began, time.time()))

    def ready(self, timeout_s=120):
        """Wait for every "Loading" to go; the wait is cut."""
        def wait():
            self.page.wait_for_timeout(250)
            for _ in range(timeout_s * 4):
                if not self.page.get_by_text("Loading", exact=False).count():
                    break
                self.page.wait_for_timeout(250)
            self.page.wait_for_timeout(500)
        self.cut(wait)

    def beat(self, key):
        """Start a beat: its line begins once the last one has ended (plus the gap)."""
        wait = self.voice_end + script.GAP_S - self.film_now()
        if wait > 0:
            self.hold(wait * 1000)
        self.event("beat", key)
        self.voice_end = self.film_now() + self.secs[key]

    def settle(self, extra=0.0):
        """Hold until the current line has ended."""
        wait = self.voice_end + extra - self.film_now()
        if wait > 0:
            self.hold(wait * 1000)

    def zoom(self, rect=None, pad=30):
        """Camera close-up on a CSS rect [x, y, w, h]; None = the whole screen."""
        if rect is None:
            self.event("zoom", None)
            return
        x, y, w, h = rect
        self.event("zoom", [x - pad, y - pad, w + 2 * pad, h + 2 * pad])

    def panel(self, text, min_w=300, min_h=200):
        rect = None
        heading = self.page.get_by_text(text, exact=True).locator("visible=true")
        if heading.count():
            rect = heading.first.evaluate(PANEL_JS, [min_w, min_h])
        if rect is None:
            self.miss(f"panel {text}")
        return rect

    def chart_labels(self, pattern):
        """Centres (CSS px) of the chart labels (SVG text) matching a pattern, top-left first by row of panels."""
        found = self.page.evaluate("""(pat) => [...document.querySelectorAll('svg text')]
            .filter(e => new RegExp(pat).test(e.textContent.trim()))
            .map(e => { const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2, r.width]; })
            .filter(b => b[2] > 0)""", pattern)
        if not found:
            self.miss(f"chart labels {pattern}")
        found.sort(key=lambda b: (round(b[1] / 300), b[0]))
        return [(x, y) for x, y, _ in found]

    def miss(self, what):
        self.misses.append(what)
        print("  MISS", what)

    # ---------------------------------------------------------------- app moves
    def tap(self, name, after=350, scope=None, exact=True):
        root = scope or self.page
        for role in ("button", "tab", "link", "option", "radio"):
            loc = root.get_by_role(role, name=name, exact=exact)
            if isinstance(name, re.Pattern):
                loc = root.get_by_role(role, name=name)
            if loc.locator("visible=true").count():
                self.hand.click(loc, after=after)
                return True
        self.miss(f"control {name}")
        return False

    def nav(self, label, path):
        """Open a page from the sidebar (it unfolds under the pointer), then move off it so it folds back."""
        link = self.page.locator(f'nav.side-bar a[aria-label="{label}"]')
        self.hand.over(link)
        self.hold(260)
        self.hand.press()
        self.hold(150)
        here = self.page.evaluate("() => window.location.hash.replace(/^#[/]?/, '').split('?')[0]")
        if here != path:
            self.page.evaluate(f"window.location.hash = '#/{path}'")
        self.hand.to(config.CSS_W * 0.56, config.CSS_H * 0.46)
        self.ready()


# ------------------------------------------------------------------------------------------------ the beats
def take_map(r):
    r.beat("map")
    h = r.hand
    h.to(config.CSS_W * 0.5, config.CSS_H * 0.55)
    r.hold(400)
    # the Montney fairway (NE B.C. / NW Alberta), where the clusters thicken on the border
    h.to(645, 350)
    r.hold(200)
    h.zoom_map(3, seconds=0.85)
    r.hold(300)
    r.settle(LEAVE_EARLY_S)


def take_layers(r):
    r.beat("layers")
    page = r.page
    h = r.hand
    r.tap("Layers", after=400)
    r.tap("Production", after=900)
    for name in ("Pipelines", "Rights"):
        switch = page.get_by_role("switch", name=name, exact=True)
        if switch.count():
            h.click(switch, fx=0.85, after=650)
        else:
            r.miss(f"switch {name}")
    r.ready()
    r.hold(700)
    # rights off again: their fill would hide the wells the next beats pick out
    rights = page.get_by_role("switch", name="Rights", exact=True)
    if rights.count():
        h.click(rights, fx=0.85, after=300)
    r.tap("Close Layers", after=250)
    h.to(config.CSS_W * 0.62, config.CSS_H * 0.5)
    r.hold(500)
    r.settle(LEAVE_EARLY_S)


def take_filter(r):
    r.beat("filter")
    page = r.page
    h = r.hand
    r.tap("Filters", after=400)
    h.click(page.locator("button", has_text="All formations"), after=250)
    h.type("Montney")
    r.hold(250)
    h.click(page.get_by_role("option").filter(has_text=re.compile(r"^Montney[0-9,]+$")), after=200)
    r.ready()
    h.click(page.get_by_role("button", name="25", exact=True), after=200)
    r.ready()
    r.hold(300)
    r.tap("Close Filters", after=200)
    h.to(config.CSS_W * 0.7, config.CSS_H * 0.45)
    r.hold(500)
    r.settle(LEAVE_EARLY_S)


def take_table(r):
    r.beat("table")
    page = r.page
    h = r.hand
    r.tap("Show the table", after=200)
    r.ready()
    for name in ("avg boe/d", "Drill days"):
        head = page.get_by_role("button", name=name, exact=True)
        if head.count():
            h.hover(head, 380)
        else:
            r.miss(f"column {name}")
    h.scroll_across(700, at=(config.CSS_W * 0.6, config.CSS_H * 0.82))
    r.hold(300)
    head = page.get_by_role("button", name="Proppant (t)", exact=True)
    if head.count():
        h.hover(head, 400)
    r.settle(LEAVE_EARLY_S)


def take_well(r):
    page = r.page
    h = r.hand
    h.scroll_across(-700)
    r.ready()
    page.locator("table.atlas-table tbody tr").first.wait_for(timeout=60000)
    r.beat("well")
    h.click(page.locator("table.atlas-table tbody tr").first, fx=0.08, after=300)
    r.ready()
    r.tap("Details", after=300)
    r.ready()
    more = page.get_by_role("button", name=re.compile("^More details"))
    if more.count():
        h.click(more, after=200)
        r.ready()
    else:
        r.miss("More details")
    dialog = page.locator("[role=dialog]")
    for tab in ("Charts", "Chemicals"):
        loc = dialog.get_by_role("tab", name=tab, exact=True)
        if loc.count():
            h.click(loc, after=150)
            r.ready()
            r.hold(600)
        else:
            r.miss(f"tab {tab}")
    r.settle(LEAVE_EARLY_S)
    page.keyboard.press("Escape")
    r.hold(250)


def take_bench(r):
    r.nav("Benchmarks", "benchmarks")
    r.beat("bench")
    h = r.hand
    rows = r.chart_labels("^Northcote Ene")      # the member's own row in each ranked panel
    for x, y in rows[:2]:
        h.to(x, y)
        r.hold(550)
    rect = r.panel("12-mo boe/100 m", 400, 280)
    if rect:
        r.zoom(rect, pad=24)
        r.hold(350)
        if len(rows) >= 3:
            h.to(*rows[2])
        r.hold(1200)
        r.zoom(None)
    chip = r.page.get_by_role("button", name="Anonymous", exact=True)
    if chip.count():
        h.hover(chip, 600)
    r.settle(LEAVE_EARLY_S)


def take_snapshot(r):
    r.nav("Snapshot", "snapshot")
    r.beat("snapshot")
    h = r.hand
    r.tap("3-mo", after=150)
    r.ready()
    h.scroll(430, at=(config.CSS_W * 0.6, config.CSS_H * 0.55))
    r.hold(300)
    r.tap("British Columbia", after=150)
    r.ready()
    new_wells = r.page.get_by_text("New wells", exact=True)
    if new_wells.count():
        h.hover(new_wells, 400)
    r.settle(LEAVE_EARLY_S)


def take_compare(r):
    r.nav("Compare", "compare")
    r.beat("compare")
    h = r.hand
    starter = r.page.get_by_text("You vs peer", exact=True)
    h.click(starter, after=100)
    r.ready()
    h.to(config.CSS_W * 0.45, config.CSS_H * 0.38)
    r.hold(300)
    r.tap("Share", after=300)
    h.scroll(340, at=(config.CSS_W * 0.5, config.CSS_H * 0.55))
    r.settle(LEAVE_EARLY_S)


def take_share(r):
    r.nav("Shared", "shared")
    page = r.page
    h = r.hand

    def pick_well():
        page.locator("#asset-search").fill(WELL)
        row = page.locator("table.atlas-table tbody tr", has_text=WELL).first
        row.wait_for(timeout=60000)
        row.click()
        page.wait_for_timeout(800)
        # the details panel scrolled so its Upload form shows whole (nothing jumps on camera later)
        page.evaluate(UPLOAD_TOP_JS)
        page.wait_for_timeout(400)
    r.cut(pick_well)
    r.ready()
    r.beat("share")
    zone = page.get_by_label("Choose a file to upload")
    if not zone.count():
        zone = page.get_by_text("choose one")
    h.over(zone)
    r.hold(150)
    with page.expect_file_chooser() as chooser:
        r.event("click")
        zone.first.click()
    chooser.value.set_files(SAMPLE)
    r.hold(400)
    box = page.locator("#asset-format")
    if box.count():
        h.over(box)
        label = box.evaluate("s => [...s.options].map(o => o.text).find(t => /stages/i.test(t))")
        if label:
            r.hold(120)
            r.event("click")
            box.select_option(label=label)
        r.hold(250)
    else:
        r.miss("#asset-format")
    r.tap("Private", after=250)
    r.tap(re.compile("^Upload for review"), after=150)
    r.ready()
    r.event("chime")
    result = page.get_by_text(re.compile("rows passed")).first
    if result.count():
        rb = result.bounding_box()
        r.zoom([rb["x"], rb["y"], rb["width"], rb["height"]], pad=170)
        h.hover(result, 300)
    else:
        r.miss("rows passed")
    r.settle(0.3)
    r.zoom(None)
    r.hold(350)


def choose(r, select, wanted):
    """Pick a native select's option whose text matches `wanted` (its list never draws in a recording)."""
    if not select.count():
        r.miss(f"select for {wanted}")
        return
    r.hand.over(select)
    label = select.first.evaluate(f"s => [...s.options].map(o => o.text).find(t => /{wanted}/i.test(t))")
    if not label:
        r.miss(f"option {wanted}")
        return
    r.hold(120)
    r.event("click")
    select.first.select_option(label=label)
    r.hold(350)


def reset_map(page):
    """Off camera: the map's filters back to their defaults and the earlier well closed, so the Library's Map button
    can select the peer's well (a filtered-out well can't be selected); then back to the Shared page."""
    page.evaluate("window.location.hash = '#/'")
    wait_loaded(page)
    for name in ("Close Details", "Hide the table"):
        button = page.get_by_role("button", name=name, exact=True)
        if button.count():
            button.first.click()
            page.wait_for_timeout(300)
    page.get_by_role("button", name="Filters", exact=True).first.click()
    page.wait_for_timeout(400)
    page.get_by_role("button", name="Defaults").first.click()
    wait_loaded(page)
    page.get_by_role("button", name="Close Filters").first.click()
    page.evaluate("window.location.hash = '#/shared'")
    wait_loaded(page)


def take_access(r):
    page = r.page
    h = r.hand
    r.cut(lambda: reset_map(page))
    r.beat("access")
    r.tap("Library", after=200)
    r.ready()
    r.hold(500)
    choose(r, page.locator("select").filter(has_text="Formation"), "Montney")
    r.ready()
    choose(r, page.locator("select").filter(has_text="Type"), "Completion")
    r.ready()
    row = page.locator("table.atlas-table tbody tr", has_text="Completion summary (sample)").first
    if row.count():
        h.click(row.get_by_role("button", name=re.compile("^Open")), after=300)
        r.ready()
        r.hold(1200)
    else:
        r.miss("library row")
    r.tap("Map", after=200)
    r.ready()
    h.to(config.CSS_W * 0.6, config.CSS_H * 0.5)
    r.hold(1500)
    r.settle(0.6)


TAKES = {"map": take_map, "layers": take_layers, "filter": take_filter, "table": take_table, "well": take_well,
         "bench": take_bench, "snapshot": take_snapshot, "compare": take_compare, "share": take_share,
         "access": take_access}


# ------------------------------------------------------------------------------------------------ setup
def call(method, path, body=None):
    req = urllib.request.Request(config.BASE.rstrip("/") + path, data=body, method=method,
                                 headers={"X-Atlas-Account": ACCOUNT_ID})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read() or b"null")


def clear_upload():
    """Take the last recording's sample upload off, so the upload is new on camera."""
    for item in call("GET", "/sharing/files?scope=mine"):
        if item["title"].lower().startswith("completion"):
            call("DELETE", f"/sharing/{item['id']}")
            print("removed earlier upload", item["id"])


def open_page(browser):
    ctx = browser.new_context(viewport={"width": config.CSS_W, "height": config.CSS_H},
                              device_scale_factor=config.DSF, color_scheme="dark")
    ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=config.BASE.rstrip("/"))
    ctx.add_init_script(PAGE_JS)
    page = ctx.new_page()
    page.goto(config.BASE, timeout=180000)
    page.evaluate("localStorage.setItem('atlas.theme', 'dark'); localStorage.setItem('atlas.map.basemap', '\"dark\"')")
    page.reload()
    page.get_by_role("button", name="Sign in").first.click()
    page.locator("button", has_text=config.ACCOUNT).first.click()
    wait_loaded(page)
    # the map shows every province, with its panels closed
    province = page.locator("select").filter(has_text="British Columbia").first
    if province.count():
        province.select_option(label="All")
        wait_loaded(page)
    for name in ("Close Filters", "Close Layers", "Close Details", "Close Selection"):
        if page.get_by_role("button", name=name).count():
            page.get_by_role("button", name=name).first.click()
            page.wait_for_timeout(300)
    page.wait_for_timeout(4000)
    wait_loaded(page)
    return ctx, page


def wait_loaded(page):
    page.wait_for_timeout(800)
    for _ in range(360):
        if not page.get_by_text("Loading", exact=False).count():
            break
        page.wait_for_timeout(500)
    page.wait_for_timeout(1000)


def main():
    clear_upload()
    shutil.rmtree(OUT, ignore_errors=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", args=["--disable-smooth-scrolling"])
        ctx, page = open_page(browser)
        rec = Recorder(page, OUT)
        rec.start()
        for b in script.BEATS:
            if b["kind"] == "app":
                print("beat", b["key"], round(rec.film_now(), 1))
                TAKES[b["take"]](rec)
                rec.texts.append((b["key"], page.evaluate("document.body.innerText")))
        rec.settle(0.3)
        rec.stop()
        print("film length of the take:", round(rec.film_now(), 1), "s; misses:", rec.misses)
        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
