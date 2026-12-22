import io
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
import pandas as pd
from ...db import land_sale_parcels
from ...core.geo import bc_albers_to_lonlat
from ..common import quality, shapefile
from ..common.base import PipelineSource
from ..common.bronze import fetch, read
from ..common.companies import link

# Crown petroleum and natural gas land sales: what was offered, who bought it, for how much, and where.
#   Alberta: Alberta Energy's "Petroleum and natural gas tenure public offerings and results" page lists every sale since
#     2024 with a Public Offering Notice (XML: each parcel's land keys, hectares, zone rights) and, once held, its Public
#     Sales Results (XML: status, bonus, $/ha, the bidder). A notice for a sale still to come gives its parcels as
#     "Offered". Each parcel is drawn as its sections, from the Alberta Township System (ATS v4.1, Open Government
#     Licence – Alberta), kept in sections.json and only fetched for sections not seen before (the grid doesn't change).
#     Licence: non-commercial, unmodified, with credit (Alberta's copyright terms); internal use with attribution.
#   Saskatchewan: the Government of Saskatchewan's petroleum map service, Disposition layer (Standard Unrestricted Use
#     Data Licence v2.0): every current disposition with a bonus bid came from a sale; the bid is $ per hectare (checked:
#     bid x hectares over the 2026-10 sale's 76 parcels = $29.1 M, the $29 M the Province announced). Only dispositions
#     still in force are there, so older sales thin out with time. The issue date stands for the sale date.
# No company links: buyers are mostly land brokers bidding for someone else.

AB_PAGE_URL = "https://content2.energy.alberta.ca/petroleum-and-natural-gas-tenure-public-offerings-and-results"
AB_PAGE = "public_offerings.html"
AB_FILE_URL = "https://content2.energy.alberta.ca/download/?s=png&id={id}&ft=.xml"
# The ATS layers a land key is drawn from, by its level: a section (8 digits: M RR TTT SS), a quarter ("40802128SE") or a
# legal subdivision ("4090152802"; a 12-character key, part of an LSD, is drawn as its LSD). Their PIDs: the section's
# key, then "0"; the quarter's 5 / 6 / 7 / 8 (SE / SW / NW / NE) and "00"; the LSD's number and "0" (no road allowance).
ATS_URL = "https://geospatial.alberta.ca/titan/rest/services/base/alberta_township_system/MapServer/{layer}/query"
ATS_LAYERS = {"section": 15, "quarter": 19, "lsd": 20}
QUARTER_DIGIT = {"SE": "5", "SW": "6", "NW": "7", "NE": "8"}
AB_SECTIONS = "sections.json"   # {land key: rings} for every land key drawn so far
SECTIONS_PER_QUERY = 150
SK_URL = "https://gis.saskatchewan.ca/arcgis/rest/services/Economy/Petroleum/MapServer/7/query"
SK_FILE = "dispositions.json"
SK_PAGE = 1000
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
SIMPLIFY = 0.0002  # degrees (~20 m): outlines for a map, not a survey
NO_LINKS = link(pd.DataFrame({"published_name": pd.Series([], dtype="string")}), {})
COLUMNS = [c.name for c in land_sale_parcels.columns]
AB_STATUS = {"ACCEPTED": "Sold", "NO OFFERS": "No bid"}
AB_TYPES = {"LEASE": "Lease", "LICENCE": "Licence"}


def _tag(element):
    """An XML element's name without its namespace."""
    return element.tag.split("}")[-1]


def _child_text(element, name):
    for child in element:
        if _tag(child) == name:
            return (child.text or "").strip()
    return ""


def _children(element, name):
    return [e for e in element.iter() if _tag(e) == name]


def ab_sale_ids(page):
    """{"notices": [YYYYMMDD...], "results": [...]} from the public offerings page (P&NG files only)."""
    text = page.decode("utf-8", errors="replace")
    return {"notices": sorted(set(re.findall(r"s=png&amp;id=(\d{8})PON&amp;ft=\.xml", text))),
            "results": sorted(set(re.findall(r"s=png&amp;id=(\d{8})PSR&amp;ft=\.xml", text)))}


def _zone_text(tract):
    """A tract's rights in words: "Below the base of the Second White Specks to Basement"."""
    parts = []
    for line in _children(tract, "Line"):
        qualifier, zone = _child_text(line, "Qualifier"), _child_text(line, "ZoneName")
        words = " ".join(w for w in (qualifier.lower(), zone.title()) if w)
        if words:
            parts.append(words)
    text = " ".join(parts)
    return text[:1].upper() + text[1:]


def ab_notice(content):
    """A Public Offering Notice's parcels: [{sale_date, parcel, contract_type, region, hectares, rights, keys}]."""
    root = ET.fromstring(content.decode("utf-8-sig", errors="replace"))
    sale = ""
    for e in root.iter():
        if _tag(e) == "SaleDate":
            sale = (e.text or "").strip()[:10].replace("/", "-")
            break
    parcels = []
    for schedule in _children(root, "Schedule"):
        kind = _child_text(schedule, "ContractType")
        for region in _children(schedule, "Region"):
            name = _child_text(region, "Name").title()
            for contract in _children(region, "Contract"):
                keys = [land_key(k.text) for k in _children(contract, "LandKey")]
                keys = [k for k in keys if k]
                rights = []
                for tract in _children(contract, "Tract"):
                    words = _zone_text(tract)
                    if words and words not in rights:
                        rights.append(words)
                parcels.append({"sale_date": sale, "parcel": _child_text(contract, "ContractNo"),
                                "contract_type": AB_TYPES.get(kind, kind.title()), "region": name,
                                "hectares": pd.to_numeric(_child_text(contract, "Hectares"), errors="coerce"),
                                "rights": "; ".join(rights), "keys": keys})
    return parcels


def ab_results(content):
    """A Public Sales Results file: {parcel ("A0065"): {status, bonus, per_ha, buyer}}."""
    root = ET.fromstring(content.decode("utf-8-sig", errors="replace"))
    out = {}
    for p in _children(root, "Parcel"):
        clients = []
        for c in _children(p, "Clients"):
            name, share = _child_text(c, "ClientName"), pd.to_numeric(_child_text(c, "Percentage"), errors="coerce")
            if not name:
                continue
            if pd.notna(share) and share < 99.99:
                name = f"{name} ({share:g}%)"
            clients.append(name)
        status = _child_text(p, "Status")
        out[_child_text(p, "ContractFlag") + _child_text(p, "ParcelNumber")] = {
            "status": AB_STATUS.get(status, status.title()), "buyer": "; ".join(clients) or None,
            "bonus": pd.to_numeric(_child_text(p, "Bonus"), errors="coerce"),
            "per_ha": pd.to_numeric(_child_text(p, "DollarPerHectare"), errors="coerce")}
    return out


def _part_label(key):
    """A land key's part of its township: "20" (a section), "SE 28" (a quarter), "LSD 2-28" (a legal subdivision)."""
    section = str(int(key[6:8]))
    if len(key) == 8:
        return section
    if key[8:10] in QUARTER_DIGIT:
        return f"{key[8:10]} {section}"
    return f"LSD {int(key[8:10])}-{section}"


def _lands(keys):
    """Land keys as "W4 R10 T008: 20, 29; W4 R8 T021: SE 28, NE 28"."""
    townships = {}
    for k in keys:
        townships.setdefault(f"W{k[0]} R{int(k[1:3])} T{k[3:6]}", []).append(_part_label(k))
    return "; ".join(f"{t}: {', '.join(s)}" for t, s in townships.items())


def _centre(rings):
    """The mean of the rings' corners (lat, lon), or (None, None)."""
    points = [p for ring in rings for p in ring]
    if not points:
        return None, None
    return (round(sum(p[1] for p in points) / len(points), 5), round(sum(p[0] for p in points) / len(points), 5))


def land_key(text):
    """A notice's land key as Atlas draws it: a section (8 digits), a quarter ("40802128SE") or an LSD ("4090152802");
    a part of an LSD is drawn as its LSD. None when it isn't one of these."""
    key = (text or "").strip().upper()
    if len(key) >= 10 and key[:10].isdigit():
        return key[:10]
    if len(key) >= 10 and key[:8].isdigit() and key[8:10] in QUARTER_DIGIT:
        return key[:10]
    if len(key) == 8 and key.isdigit():
        return key
    return None


def _ats_part(key):
    """(ATS level, PID) of a land key."""
    if len(key) == 8:
        return "section", f"{key}0"
    if key[8:10] in QUARTER_DIGIT:
        return "quarter", f"{key[:8]}{QUARTER_DIGIT[key[8:10]]}00"
    return "lsd", f"{key}0"


def _ab_status(sale_date, has_results, result):
    """Sold / No bid from the results; a parcel missing from held results had none; before results, Offered or Pending."""
    if result:
        return result["status"]
    if has_results:
        return "No result"
    if sale_date >= date.today().isoformat():
        return "Offered"
    return "Pending"


def ab_parcels(raw):
    """Every notice's parcels with their results and section outlines, as land_sale_parcels rows."""
    sections = json.loads(raw.get(AB_SECTIONS, b"{}") or b"{}")
    rows = []
    for name in sorted(n for n in raw if n.endswith("PON.xml")):
        day = name[:8]
        results = {}
        has_results = f"{day}PSR.xml" in raw
        if has_results:
            results = ab_results(raw[f"{day}PSR.xml"])
        for p in ab_notice(raw[name]):
            sale_date = p["sale_date"] or f"{day[:4]}-{day[4:6]}-{day[6:]}"
            result = results.get(p["parcel"]) or {}
            rings = [ring for k in p["keys"] for ring in sections.get(k, [])]
            lat, lon = _centre(rings)
            rows.append({"province": "AB", "parcel_id": f"{sale_date} {p['parcel']}", "sale_date": sale_date,
                         "parcel": p["parcel"], "contract_type": p["contract_type"], "region": p["region"],
                         "status": _ab_status(sale_date, has_results, result), "hectares": p["hectares"],
                         "bonus": result.get("bonus"), "per_ha": result.get("per_ha"), "buyer": result.get("buyer"),
                         "rights": p["rights"] or None, "lands": _lands(p["keys"]) or None,
                         "geometry": json.dumps(rings, separators=(",", ":")), "lat": lat, "lon": lon})
    return pd.DataFrame(rows, columns=COLUMNS).drop_duplicates(["province", "parcel_id"])


def _query_json(url, params):
    """One ArcGIS map service query, as JSON (raises on an error answer)."""
    answer = json.loads(fetch(url, params=params, timeout=120))
    if "error" in answer:
        raise RuntimeError(f"{url}: {answer['error'].get('message')}")
    return answer


def ab_section_rings(keys):
    """{land key: [ring, ...]} for the given land keys, from the ATS layer of each one's level, SECTIONS_PER_QUERY at a
    time."""
    out = {}
    by_level = {}
    for key in keys:
        level, pid = _ats_part(key)
        by_level.setdefault(level, {})[pid] = key
    for level, keys_of in by_level.items():
        pids = sorted(keys_of)
        for i in range(0, len(pids), SECTIONS_PER_QUERY):
            ids = ",".join(f"'{p}'" for p in pids[i:i + SECTIONS_PER_QUERY])
            answer = _query_json(ATS_URL.format(layer=ATS_LAYERS[level]), {
                "where": f"PID IN ({ids})", "outFields": "PID", "returnGeometry": "true", "outSR": 4326,
                "geometryPrecision": 5, "maxAllowableOffset": SIMPLIFY, "f": "json"})
            for f in answer.get("features", []):
                key = keys_of.get(f["attributes"]["PID"])
                if key:
                    out[key] = f.get("geometry", {}).get("rings", [])
    return out


class ABLandSaleSource(PipelineSource):
    key = "ab_land_sales"
    name = "Alberta Crown P&NG land sales"
    provinces = ("AB",)
    rules_version = 2  # 2: quarters and LSDs drawn as themselves (1 drew their whole section)

    def fetch(self, previous):
        page = fetch(AB_PAGE_URL, timeout=120)
        ids = ab_sale_ids(page)
        files = {AB_PAGE: (AB_PAGE_URL, page)}
        today = date.today().strftime("%Y%m%d")
        for kind, days in (("PON", ids["notices"]), ("PSR", ids["results"])):
            for day in days:
                name = f"{day}{kind}.xml"
                url = AB_FILE_URL.format(id=f"{day}{kind}")
                # a past sale's files don't change; a notice for a sale still to come can (parcels withdrawn)
                if name in previous and not (kind == "PON" and day >= today):
                    files[name] = (url, None)
                else:
                    files[name] = (url, fetch(url, timeout=120))
        # sections not drawn before
        known = {}
        if AB_SECTIONS in previous:
            known = json.loads(read(self.key, AB_SECTIONS))
        wanted = set()
        for name, (_, content) in files.items():
            if not name.endswith("PON.xml"):
                continue
            if content is None:
                content = read(self.key, name)
            for p in ab_notice(content):
                wanted.update(p["keys"])
        missing = wanted - set(known)
        sections_content = None
        if missing or AB_SECTIONS not in previous:
            known.update(ab_section_rings(missing))
            sections_content = json.dumps(known, separators=(",", ":"), sort_keys=True).encode()
        files[AB_SECTIONS] = (ATS_URL.format(layer=ATS_LAYERS["section"]), sections_content)
        return files

    def to_silver(self, raw):
        return {land_sale_parcels: ab_parcels(raw)}, NO_LINKS

    def checks(self, tables, links):
        d = tables[land_sale_parcels]
        sold = d[d.status == "Sold"]
        latest = ""
        if len(sold):
            latest = sold.sale_date.max()
        return [quality.min_rows(d, 1_000, "parcels"),
                quality.unique(d, ["province", "parcel_id"]),
                quality.share_filled(sold, "per_ha", 0.99),
                quality.share_filled(d, "lat", 0.95),
                quality.not_negative(d, "bonus"),
                quality.at_least(int(latest[:4] or 0), date.today().year - 1, "latest sale year", "every two weeks")]


SK_FIELDS = "DISPTYPE,DISPID,DISPSTATUS,ISSUEDATE,LESSEES,GEOAREA,BONUSBID,DSTRATRGHT,PARCELHECT,OBJECTID"


def _sk_buyer(lessees):
    """ "MILLENNIUM LAND (444) LTD. [36387] - 100.00000%" → the names, a share only when split."""
    if not lessees:
        return None
    names = []
    for part in re.split(r"\s*[;,]\s*(?=[^\[]*\[)", lessees):
        m = re.match(r"\s*(.*?)\s*\[\d+\]\s*-\s*([\d.]+)%", part)
        if not m:
            names.append(part.strip())
            continue
        name, share = m.group(1), float(m.group(2))
        if share < 99.99:
            name = f"{name} ({share:g}%)"
        names.append(name)
    return "; ".join(n for n in names if n) or None


def _sk_rights(text):
    """ "TOP SURFACE [100] to TOP PRECAMBRIAN [19900]" → "Top Surface to Top Precambrian" (the zone codes dropped)."""
    if not text:
        return None
    words = re.sub(r"\s*\[\d+\]", "", text).strip()
    return " ".join(_rights_word(w) for w in words.split())


def _rights_word(word):
    """One word of a rights description: "to" stays lower case, the zone names capitalized."""
    if word.lower() == "to":
        return "to"
    return word.capitalize()


def _sk_date(ms):
    """Milliseconds since 1970 (negative before it) as a date; added to the epoch, as Windows can't convert negatives."""
    if ms is None:
        return None
    return (EPOCH + timedelta(milliseconds=ms)).strftime("%Y-%m-%d")


def sk_parcels(content):
    """The dispositions file (a JSON list of map service features) as land_sale_parcels rows."""
    rows = []
    for f in json.loads(content):
        a = f.get("attributes", {})
        rings = (f.get("geometry") or {}).get("rings", [])
        lat, lon = _centre(rings)
        per_ha, hectares = a.get("BONUSBID"), a.get("PARCELHECT")
        bonus = None
        if per_ha is not None and hectares is not None:
            bonus = round(per_ha * hectares, 2)
        rows.append({"province": "SK", "parcel_id": a.get("DISPID"), "sale_date": _sk_date(a.get("ISSUEDATE")),
                     "parcel": a.get("DISPID"), "contract_type": a.get("DISPTYPE"), "region": a.get("GEOAREA"),
                     "status": "Sold", "hectares": hectares, "bonus": bonus, "per_ha": per_ha,
                     "buyer": _sk_buyer(a.get("LESSEES")), "rights": _sk_rights(a.get("DSTRATRGHT")), "lands": a.get("GEOAREA"),
                     "geometry": json.dumps(rings, separators=(",", ":")), "lat": lat, "lon": lon})
    d = pd.DataFrame(rows, columns=COLUMNS)
    return d.dropna(subset=["parcel_id"]).drop_duplicates(["province", "parcel_id"])


class SKLandSaleSource(PipelineSource):
    key = "sk_land_sales"
    name = "Saskatchewan Crown P&NG land sales"
    provinces = ("SK",)
    rules_version = 2  # 2: rights without their zone codes

    def fetch(self, previous):
        features, offset = [], 0
        while True:
            page = _query_json(SK_URL, {"where": "BONUSBID > 0", "outFields": SK_FIELDS, "returnGeometry": "true",
                                        "outSR": 4326, "geometryPrecision": 5, "maxAllowableOffset": SIMPLIFY,
                                        "orderByFields": "OBJECTID", "resultOffset": offset,
                                        "resultRecordCount": SK_PAGE, "f": "json"})
            got = page.get("features", [])
            features += got
            if not got or (not page.get("exceededTransferLimit") and len(got) < SK_PAGE):
                break
            offset += len(got)
        content = json.dumps(features, separators=(",", ":"), sort_keys=True).encode()
        return {SK_FILE: (SK_URL, content)}

    def to_silver(self, raw):
        return {land_sale_parcels: sk_parcels(raw[SK_FILE])}, NO_LINKS

    def checks(self, tables, links):
        d = tables[land_sale_parcels]
        latest = ""
        if len(d):
            latest = d.sale_date.dropna().max() or ""
        return [quality.min_rows(d, 5_000, "parcels"),
                quality.unique(d, ["province", "parcel_id"]),
                quality.share_filled(d, "lat", 0.95),
                quality.not_negative(d, "per_ha"),
                quality.at_least(int(latest[:4] or 0), date.today().year - 1, "latest issue year", "map service")]


# ---- British Columbia: the Ministry's Crown P&NG sale notices and results ----
#   Each sale (about every two months) has a notice with an "Offered" shapefile (every parcel offered, its title number,
#   type, hectares and rights) and, once held, results: a report (.rpt) and a "Disposed" shapefile (the parcels sold, with
#   bonus, $/ha and the buyers' shares). Both shapefiles are in BC Albers (core/geo.py turns them into degrees). An offered
#   parcel missing from the sold ones had no acceptable bid once the sale's results are out; before, it's Offered (still to
#   come) or Pending. The notices page lists the current year's notices only, so earlier sales' unsold parcels aren't drawn.
#   Licence: the Province's sale files are for internal use; Atlas is an internal research tool (the user, 2026-11-23),
#   credited. Showing them outside Chirality needs the Province's permission (pngtitles@gov.bc.ca).
BC_SITE = "https://www2.gov.bc.ca"
BC_RESULTS_URL = f"{BC_SITE}/gov/content/industry/natural-gas-oil/petroleum-natural-gas-tenure/sales-results-statistics"
BC_NOTICES_URL = f"{BC_SITE}/gov/content/industry/natural-gas-oil/petroleum-natural-gas-tenure/crown-sales-notices"
BC_RESULTS_PAGE = "sales_results.html"
BC_NOTICES_PAGE = "sales_notices.html"
BC_FIRST_YEAR = 2024            # results pages read from this year on (Alberta's sales start in 2024 too)
BC_FILE = re.compile(r"([a-z]{3}\d{2})(_disposed\.zip|res\.rpt|_offered\.zip)$")
BC_TYPES = {"PNG": "Lease", "DL": "Drilling licence", "PERMIT": "Permit"}
# a right's zone part as BC files it: AZ = all zones, DB = down to the base of, BB = below the base of, IN = in the
BC_RIGHTS = {"AZ": "all zones", "DB": "down to the base of", "BB": "below the base of", "IN": "in the"}


def bc_page_links(page, pattern):
    """The absolute URLs of `page`'s links matching `pattern` (a regular expression on the URL)."""
    text = page.decode("utf-8", errors="replace")
    out = []
    for href in re.findall(r'href="([^"]+)"', text):
        if not re.search(pattern, href):
            continue
        if href.startswith("/"):
            href = BC_SITE + href
        if href not in out:
            out.append(href)
    return out


def _bc_rights(fields):
    """A tract's rights in words: "I PNG DB 34012 ARTEX-HALFWAY-DOIG" → "PNG down to the base of Artex-Halfway-Doig"."""
    out = []
    for right in fields:
        if not right:
            continue
        words = right.split()
        flag = ""  # each right starts I (included) or E (excluded from the title)
        if words and words[0] in ("I", "E"):
            if words[0] == "E":
                flag = "excl. "
            words = words[1:]
        text = flag + " ".join(words)
        if len(words) >= 2 and words[1] in BC_RIGHTS:
            rest = [w for w in words[2:] if not w.isdigit()]  # the zone's number is BC's code for it
            text = flag + " ".join([words[0], BC_RIGHTS[words[1]], " ".join(rest).title()]).strip()
        if text not in out:
            out.append(text)
    return "; ".join(out) or None


def _bc_owners(row):
    """The buyers ("MURPHY OIL COMPANY LTD. (100%)" → the name; shares kept when split)."""
    names = []
    for i in range(1, 11):
        owner = row.get(f"OWNER{i}")
        if not owner:
            continue
        names.append(re.sub(r"\s*\(100(\.0+)?%\)$", "", owner.strip()))
    return "; ".join(names) or None


def _bc_rings(parts):
    """A shapefile record's parts (BC Albers) as rings of [lon, lat]."""
    rings = []
    for part in parts or []:
        ring = []
        for x, y in part:
            lon, lat = bc_albers_to_lonlat(float(x), float(y))
            ring.append([round(lon, 5), round(lat, 5)])
        if len(ring) > 3:
            rings.append(ring)
    return rings


def _bc_shapes(content, suffix):
    """A sale's shapefile zip as [(attributes dict, rings)]."""
    with zipfile.ZipFile(io.BytesIO(content)) as zf:
        attributes, geometries = shapefile.read(zf, suffix)
    rows = attributes.astype(object).where(attributes.notna(), None).to_dict("records")
    return [(row, _bc_rings(g)) for row, g in zip(rows, geometries)]


def _bc_date(text):
    """ "20261104" → "2026-11-04" (None when it isn't a date)."""
    text = str(text or "").strip()[:8]
    if len(text) != 8 or not text.isdigit():
        return None
    return f"{text[:4]}-{text[4:6]}-{text[6:]}"


def _bc_number(value):
    number = pd.to_numeric(value, errors="coerce")
    if pd.isna(number):
        return None
    return float(number)


def _bc_row(row, rings, status, sold):
    """One land_sale_parcels row from a shapefile record (`sold`: the Disposed file's, with bonus and buyers)."""
    sale_date = _bc_date(row.get("SALE_DATE"))
    title = str(row.get("TITLE_NO") or "").strip()
    lat, lon = _centre(rings)
    out = {"province": "BC", "parcel_id": f"{sale_date} {title}", "sale_date": sale_date, "parcel": title,
           "contract_type": BC_TYPES.get(str(row.get("TYPE") or "").strip(), row.get("TYPE")), "region": None,
           "status": status, "hectares": _bc_number(row.get("HECTARES")), "bonus": None, "per_ha": None, "buyer": None,
           "rights": _bc_rights([row.get(f"TRCRGHT{i}") for i in range(9)]), "lands": None,
           "geometry": json.dumps(rings, separators=(",", ":")), "lat": lat, "lon": lon}
    if sold:
        out.update(bonus=_bc_number(row.get("BONUS")), per_ha=_bc_number(row.get("DOLLAR_HA")), buyer=_bc_owners(row))
    return out


def bc_parcels(raw):
    """Every BC sale's parcels: sold ones from the Disposed files, the rest of each notice's Offered parcels as No bid
    (results out), Offered (sale still to come) or Pending."""
    files = {}
    for name in raw:
        m = BC_FILE.search(name)
        if m:
            files.setdefault(m.group(1), {})[m.group(2)] = raw[name]
    rows, sold_keys = [], set()
    for sale in sorted(files):
        parts = files[sale]
        if "_disposed.zip" in parts:
            for row, rings in _bc_shapes(parts["_disposed.zip"], "_disposed"):
                r = _bc_row(row, rings, "Sold", True)
                sold_keys.add(r["parcel_id"])
                rows.append(r)
    today = date.today().isoformat()
    for sale in sorted(files):
        parts = files[sale]
        if "_offered.zip" not in parts:
            continue
        held = "res.rpt" in parts or "_disposed.zip" in parts
        for row, rings in _bc_shapes(parts["_offered.zip"], "_offered"):
            r = _bc_row(row, rings, "Pending", False)
            if r["parcel_id"] in sold_keys:
                continue
            if held:
                r["status"] = "No bid"
            elif (r["sale_date"] or "") >= today:
                r["status"] = "Offered"
            rows.append(r)
    d = pd.DataFrame(rows, columns=COLUMNS)
    return d.dropna(subset=["sale_date"]).drop_duplicates(["province", "parcel_id"])


class BCLandSaleSource(PipelineSource):
    key = "bc_land_sales"
    name = "British Columbia Crown P&NG land sales"
    provinces = ("BC",)
    rules_version = 2  # 2: excluded rights and "IN" zones in words

    def fetch(self, previous):
        results = fetch(BC_RESULTS_URL, timeout=120)
        notices = fetch(BC_NOTICES_URL, timeout=120)
        files = {BC_RESULTS_PAGE: (BC_RESULTS_URL, results), BC_NOTICES_PAGE: (BC_NOTICES_URL, notices)}
        # this year's results are on the main page; earlier years each on their own page
        links = bc_page_links(results, r"(_disposed\.zip|res\.rpt)$")
        for page_url in bc_page_links(results, r"sales-results-statistics/\d{4}-sale-results$"):
            year = int(re.search(r"(\d{4})-sale-results$", page_url).group(1))
            if year >= BC_FIRST_YEAR:
                links += bc_page_links(fetch(page_url, timeout=120), r"(_disposed\.zip|res\.rpt)$")
        links += bc_page_links(notices, r"_offered\.zip$")
        for url in links:
            name = url.rsplit("/", 1)[-1]
            if not BC_FILE.search(name) or name in files:
                continue
            # a sale's files don't change once posted, except a notice before its sale (parcels withdrawn)
            if name in previous and not name.endswith("_offered.zip"):
                files[name] = (url, None)
            else:
                files[name] = (url, fetch(url, timeout=120))
        return files

    def to_silver(self, raw):
        return {land_sale_parcels: bc_parcels(raw)}, NO_LINKS

    def checks(self, tables, links):
        d = tables[land_sale_parcels]
        sold = d[d.status == "Sold"]
        latest = ""
        if len(sold):
            latest = sold.sale_date.max()
        return [quality.min_rows(d, 20, "parcels"),
                quality.unique(d, ["province", "parcel_id"]),
                quality.share_filled(sold, "per_ha", 0.95),
                quality.share_filled(d, "lat", 0.95),
                quality.not_negative(d, "bonus"),
                quality.at_least(int(latest[:4] or 0), date.today().year - 1, "latest sale year", "about every two months")]

