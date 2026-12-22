"""Operator logos: each operator's icon, fetched once from its own website (reference/operator_logos.json lists the
checked domains) into a folder beside the database (data/logos for Atlas's own), and served to the pages, which show
initials for every operator without one.

Fetching (`python -m backend.app.pages.logos`, run by hand; `--force` fetches again): the site's home page is read for
its icons (apple-touch-icon first, then the largest `icon` link); when none is at least MIN_PX wide, Google's favicon
service (sz=128) is tried. Only the public company domains leave Atlas. index.json maps each operator's matching key
(`key()`) to its file. Logos are the companies' trademarks: internal use; ask before showing them on a public page."""
import io
import json
import os
import re
import sys
from urllib.parse import urljoin

from ...core.config import DATA_DIR, PROJECT_ROOT
from ...db import get_engine

DOMAINS_FILE = os.path.join(PROJECT_ROOT, "reference", "operator_logos.json")
MIN_PX = 64                     # an icon narrower than this is passed over for a larger one
MIN_VISIBLE = 0.03              # an icon showing on less of its square than this (after trimming) is passed over
TIMEOUT = 20
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; Atlas/1.0)"}
GOOGLE = "https://www.google.com/s2/favicons?domain={domain}&sz=128"
# words left out when matching names: "Tourmaline Oil Corp." and "TOURMALINE OIL CORP" are one operator
SUFFIXES = {"LTD", "LIMITED", "INC", "INCORPORATED", "CORP", "CORPORATION", "ULC", "CO", "COMPANY", "PARTNERSHIP", "THE",
            "LP", "LLC"}
TYPES = {"image/png": "png", "image/x-icon": "ico", "image/vnd.microsoft.icon": "ico", "image/svg+xml": "svg",
         "image/jpeg": "jpg", "image/webp": "webp", "image/gif": "gif"}


def key(name):
    """An operator's matching key: capitals and digits only, "&" as AND, company suffixes dropped
    ("Peyto Exploration & Development Corp." → "PEYTO EXPLORATION AND DEVELOPMENT"). The frontend's
    utils/logos.js `logoKey` does the same: keep them in step."""
    words = re.sub(r"[^A-Z0-9 ]", " ", (name or "").upper().replace("&", " AND ")).split()
    while words and words[-1] in SUFFIXES:
        words.pop()
    return " ".join(words)


def folder():
    """Beside the SQLite file (data/logos for Atlas's own database; a database copy keeps its own), else data/logos."""
    engine = get_engine()
    if engine.dialect.name == "sqlite" and engine.url.database not in (None, "", ":memory:"):
        return os.path.join(os.path.dirname(os.path.abspath(engine.url.database)), "logos")
    return os.path.join(DATA_DIR, "logos")


def domains():
    """{operator name: domain} from reference/operator_logos.json."""
    with open(DOMAINS_FILE, encoding="utf-8") as f:
        return json.load(f)["domains"]


def index():
    """{matching key: file name} of the logos fetched; empty before the first fetch."""
    path = os.path.join(folder(), "index.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def file_path(name):
    """The logo file `name` in the folder, or None for anything that isn't a plain file name there."""
    if not re.fullmatch(r"[a-z0-9-]+\.(png|ico|svg|jpg|webp|gif)", name or ""):
        return None
    path = os.path.join(folder(), name)
    if not os.path.isfile(path):
        return None
    return path


def icon_links(html, base):
    """[(url, size px, apple)] of the icons a home page declares (its <link rel=... icon> tags)."""
    out = []
    for tag in re.findall(r"<link\b[^>]*>", html, re.I):
        rel = re.search(r'rel=["\']([^"\']+)["\']', tag, re.I)
        href = re.search(r'href=["\']([^"\']+)["\']', tag, re.I)
        if not rel or not href or "icon" not in rel.group(1).lower():
            continue
        size = 0
        sizes = re.search(r'sizes=["\'](\d+)x\d+', tag, re.I)
        if sizes:
            size = int(sizes.group(1))
        apple = "apple-touch-icon" in rel.group(1).lower()
        if apple and not size:
            size = 180  # Apple's own default size
        if href.group(1).lower().endswith(".svg"):
            size = max(size, 512)  # a drawing scales to any size
        out.append((urljoin(base, href.group(1)), size, apple))
    out.sort(key=lambda x: (x[2], x[1]), reverse=True)
    return out


def _width(data, kind):
    """An image's width in px (an SVG counts as large; unreadable = 0)."""
    if kind == "svg":
        return 512
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as im:
            if kind == "ico":
                return max(s[0] for s in im.info.get("sizes", {im.size}))
            return im.size[0]
    except Exception:
        return 0


def _visible(data, kind):
    """The share of an image's pixels that show on a white tile (opaque and not near white); an SVG counts as 1.
    A mostly transparent or white icon draws as an empty tile."""
    if kind == "svg":
        return 1.0
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as im:
            small = im.convert("RGBA").resize((32, 32))
            pixels = [small.getpixel((x, y)) for x in range(32) for y in range(32)]
    except Exception:
        return 0.0
    shown = [p for p in pixels if p[3] > 128 and sum(p[:3]) < 690]
    return len(shown) / len(pixels)


def _trim(got):
    """(bytes, kind) of a raster icon cut to the square around what it draws (transparent padding removed), as PNG;
    an SVG or an unreadable file as it came. A small mark in a large empty square would draw tiny on the tile."""
    data, kind = got
    if kind == "svg":
        return got
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as im:
            rgba = im.convert("RGBA")
    except Exception:
        return got
    box = rgba.getchannel("A").point(lambda a: 255 * (a > 128)).getbbox()
    if not box:
        return got
    left, top, right, bottom = box
    side = max(right - left, bottom - top)
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(rgba.crop(box), ((side - (right - left)) // 2, (side - (bottom - top)) // 2))
    out = io.BytesIO()
    square.save(out, "PNG")
    return out.getvalue(), "png"


def _usable_width(got):
    """The width of a downloaded icon, or 0 when it would draw as an empty tile (under MIN_VISIBLE)."""
    if _visible(*got) < MIN_VISIBLE:
        return 0
    return _width(*got)


def _download(session, url):
    """(bytes, kind) of an image URL, or None."""
    try:
        r = session.get(url, timeout=TIMEOUT, headers=HEADERS)
    except Exception:
        return None
    kind = TYPES.get(r.headers.get("content-type", "").split(";")[0].strip().lower())
    if kind is None:
        ending = url.lower().split("?")[0].rsplit(".", 1)[-1]
        if ending in TYPES.values():
            kind = ending
    if r.status_code >= 400 or not kind or not r.content:
        return None
    return _trim((r.content, kind))


def best_icon(session, domain):
    """(bytes, kind) of the domain's best icon: the site's own (largest first) when one is MIN_PX wide, else Google's
    128 px favicon when larger than what the site gave, else the site's largest; None when there is nothing."""
    found = []
    try:
        page = session.get(f"https://{domain}", timeout=TIMEOUT, headers=HEADERS)
        links = icon_links(page.text[:400000], page.url)
    except Exception:
        links = []
    for url, _, _ in links[:4]:
        got = _download(session, url)
        if got:
            found.append((_usable_width(got), got))
            if found[-1][0] >= MIN_PX:
                return got
    got = _download(session, GOOGLE.format(domain=domain))
    if got:
        found.append((_usable_width(got), got))
    found = [f for f in found if f[0] > 0]
    if not found:
        return None
    return max(found, key=lambda f: f[0])[1]


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", key(name).lower()).strip("-")


def fetch(force=False, log=print):
    """Fetches every listed operator's logo into folder() (only the missing ones unless `force`) and rewrites
    index.json; returns it."""
    import requests
    os.makedirs(folder(), exist_ok=True)
    current = index()
    session = requests.Session()
    for name, domain in domains().items():
        k = key(name)
        if not force and k in current and file_path(current[k]):
            continue
        got = best_icon(session, domain)
        if not got:
            log(f"  no logo: {name} ({domain})")
            continue
        data, kind = got
        file = f"{slug(name)}.{kind}"
        with open(os.path.join(folder(), file), "wb") as f:
            f.write(data)
        current[k] = file
        log(f"  {name}: {file} ({_width(data, kind)} px)")
    with open(os.path.join(folder(), "index.json"), "w", encoding="utf-8") as f:
        json.dump(current, f, indent=1, sort_keys=True)
    return current


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"Fetching operator logos into {folder()}")
    result = fetch(force="--force" in sys.argv)
    print(f"{len(result)} logos")
