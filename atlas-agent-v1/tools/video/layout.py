"""The film's graphics, drawn once as 1920 x 1080 PNGs in the app's own fonts and dark colours (Inter, and Barlow Semi
Condensed for the ATLAS wordmark): the two full-screen cards, one caption bar per app beat, and the corner notice.
compose.py lays them over the recording.

    py tools/video/layout.py      writes out/layout/*.png

Layout of an app shot (1920 x 1080):
    the app fills the frame (a close-up crops into it)
    caption bar: centred, 48 px above the bottom: a small blue kicker (the page) over one line of white text
    notice: bottom-right corner, small grey text on a dark tag
"""
import os
import sys

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config  # noqa: E402
import script  # noqa: E402

LAYOUT = os.path.join(config.OUT, "layout")
FRONT = os.path.join(config.APP_ROOT, "frontend")
INTER = FRONT + "/node_modules/@fontsource-variable/inter/files/inter-latin-wght-normal.woff2"
BARLOW = FRONT + "/node_modules/@fontsource/barlow-semi-condensed/files/barlow-semi-condensed-latin-700-normal.woff2"
LOGO = FRONT + "/public/chirality-logo-white.gif"

# the app's dark tokens (frontend/src/styles/tokens.css)
INK = "#e6eaf0"
INK_SOFT = "#c0c8d4"
MUTED = "#8f99a9"
ACCENT = "#74a9fb"
GOLD = "#f2c230"
PANEL = "rgba(21, 26, 34, 0.92)"
LINE = "#252d3a"


def url(path):
    return "file:///" + path.replace("\\", "/")


HEAD = f"""<!doctype html><html><head><style>
@font-face {{ font-family: Inter; src: url('{url(INTER)}') format('woff2'); font-weight: 100 900; }}
@font-face {{ font-family: Wordmark; src: url('{url(BARLOW)}') format('woff2'); font-weight: 700; }}
html, body {{ margin: 0; background: transparent; }}
body {{ width: 1920px; height: 1080px; position: relative; overflow: hidden; font-family: Inter, sans-serif;
       color: {INK}; -webkit-font-smoothing: antialiased; }}
.card {{ position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center;
        gap: 22px; text-align: center; background: radial-gradient(ellipse at 50% 45%, #141b27 0%, #0b0f16 55%, #06080c 100%); }}
.card h1 {{ margin: 0; font-size: 84px; font-weight: 700; letter-spacing: -0.02em; }}
.card p {{ margin: 0; font-size: 40px; font-weight: 500; color: {ACCENT}; }}
.card .rule {{ width: 72px; height: 4px; border-radius: 2px; background: {GOLD}; margin: 6px 0 4px; }}
.card .mark {{ font-family: Wordmark; font-size: 150px; letter-spacing: 0.16em; margin-right: -0.16em; line-height: 1; }}
.card .by {{ position: absolute; bottom: 70px; display: flex; align-items: center; gap: 14px; font-size: 22px;
            color: {MUTED}; }}
.card .by img {{ height: 56px; }}
.cap {{ position: absolute; left: 50%; bottom: 48px; transform: translateX(-50%); padding: 16px 30px 18px;
       border-radius: 14px; background: {PANEL}; border: 1px solid {LINE}; box-shadow: 0 16px 44px rgba(0,0,0,.55);
       text-align: center; white-space: nowrap; }}
.cap b {{ display: block; font-size: 15px; letter-spacing: .16em; text-transform: uppercase; color: {ACCENT};
         font-weight: 600; margin-bottom: 4px; }}
.cap span {{ font-size: 30px; font-weight: 600; letter-spacing: -0.005em; }}
.note {{ position: absolute; right: 22px; bottom: 18px; padding: 6px 11px; border-radius: 7px; font-size: 14px;
        color: {INK_SOFT}; background: rgba(11, 14, 19, .82); border: 1px solid {LINE}; }}
</style></head><body>"""


def card_html(b):
    if b["key"] == "close":
        return (f'<div class="card"><div class="mark">{b["title"]}</div><div class="rule"></div><p>{b["line"]}</p>'
                f'<div class="by"><img src="{url(LOGO)}"></div></div>')
    return f'<div class="card"><h1>{b["title"]}</h1><div class="rule"></div><p>{b["line"]}</p></div>'


def caption_html(b):
    return f'<div class="cap"><b>{b["kicker"]}</b><span>{b["caption"]}</span></div>'


def pieces():
    """{file name: html body}: everything compose.py needs."""
    out = {"notice.png": f'<div class="note">{script.NOTICE}</div>'}
    for b in script.BEATS:
        if b["kind"] == "card":
            out[f"card_{b['key']}.png"] = card_html(b)
        else:
            out[f"caption_{b['key']}.png"] = caption_html(b)
    return out


def main():
    os.makedirs(LAYOUT, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": config.FILM_W, "height": config.FILM_H})
        for name, body in pieces().items():
            # a file page, so the fonts and the logo (local files) may load
            html = os.path.join(LAYOUT, "piece.html")
            with open(html, "w", encoding="utf-8") as f:
                f.write(HEAD + body + "</body></html>")
            page.goto(url(html))
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(250)
            page.screenshot(path=os.path.join(LAYOUT, name), omit_background=True)
            print("wrote", name)
        browser.close()


if __name__ == "__main__":
    main()
