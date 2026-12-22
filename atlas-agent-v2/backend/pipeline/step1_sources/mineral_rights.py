import io
import json
import re
import zipfile
import pandas as pd
from sqlalchemy import select
from ...core import geo
from ...db import get_engine, mineral_rights, bc_well_locations
from ..common import quality
from ..common.base import PipelineSource
from ..common.bronze import fetch
from ..common.companies import ba_code_index, link
from .land_sales import SK_URL, SIMPLIFY, _centre, _query_json, _sk_buyer, _sk_date, _sk_rights

# Crown mineral rights held today: who holds which land, and to which zones (checked 2026-12-21). Freehold rights are in
# no open file. One table, a source per province, each replacing its own province's rows.
#   Alberta: Alberta Energy and Minerals' mineral agreement map service, layer 8 "Petroleum and Natural Gas Agreement"
#     (~70,200 active tracts; Open Government Licence – Alberta, every two months). One row per agreement tract: its own
#     outline and zones. POSTED land (offered at a sale) is in land sales instead.
#   Saskatchewan: the petroleum map service's Disposition layer (~19,300; Standard Unrestricted Use Data Licence v2.0),
#     the one land sales reads for its sold parcels; here every disposition. It gives no expiry dates.
#   British Columbia: the Provincial Oil and Gas Tenure Registry Extract (monthly zip of pipe-separated files; ~44,800
#     titles, ~11,000 active; Open Government Licence – BC). Its title polygons are "Access Only", so Atlas draws each
#     active title from its tract locations: NTS units and DLS quarter sections (geo.py, the DLS grid fitted to BC wells'
#     surveyed coordinates). A cell written "F" (only part of it held, which part not given) is drawn whole.
# Holders are linked to BA codes by exact name (company_links).

AB_URL = "https://geospatial.alberta.ca/titan/rest/services/energy/mineral_agreement/MapServer/8/query"
AB_FIELDS = ("AgreementType,AgreementNumber,TractIdentifier,AgreementGroup,Status,LicenceVintage,PartyName,Zone,"
             "AgreementArea,TermDate,CurrentExpiryText,OBJECTID")
AB_FILE = "agreements.json"
SK_FIELDS = "DISPTYPE,DISPID,DISPSTATUS,ISSUEDATE,LESSEES,DSTRATRGHT,PARCELHECT,OBJECTID"
SK_FILE = "dispositions.json"
BC_URL = ("https://catalogue.data.gov.bc.ca/dataset/300c0980-b5e3-4202-b0da-d816f14fadad/resource/"
          "c212a8a7-c625-4464-b9c8-4527c843f52f/download/ips_extract.zip")
BC_FILE = "ips_extract.zip"
BC_FILES = {"titles": "Titles.csv", "owners": "Title_Owner.csv", "clients": "Clients.csv",
            "tracts": "Title_Tract_Locations.csv", "rights": "Title_Tract_Rights.csv"}
BC_KINDS = {"PNG": "Lease", "DL": "Drilling licence"}
AB_KINDS = {"LEASE": "Lease", "LICENSE": "Licence"}
PAGE = 1000
COLUMNS = [c.name for c in mineral_rights.columns]
AB_PARTY = re.compile(r"(.+?)\(([\d.]+)%\)")
ZONE_CODE = re.compile(r"\s*\([A-Z]\d[\w-]*\)")
MIN_DRAWN = 0.97   # share of BC titles drawn before the check warns
MIN_ROWS = {"AB": 50_000, "SK": 15_000, "BC": 8_000}   # 70,221 / 19,297 / 11,043 (2026-12)


def _holders(pairs):
    """[(name, share %)] as "A LTD. (60%); B INC. (40%)", a share only when split; and the names."""
    names = [name for name, _ in pairs]
    if len(pairs) == 1:
        return names[0], names
    shown = [f"{name} ({share:g}%)" for name, share in pairs]
    return "; ".join(shown), names


def _ab_zone(text):
    """ "NATURAL GAS IN THE PEACE RIVER FM(Z2279) NATURAL GAS IN THE GETHING FM(Z2279)" ->
    "Natural gas in the Peace River Fm; Natural gas in the Gething Fm"."""
    parts = [p.strip() for p in ZONE_CODE.split(text or "") if p.strip()]
    return "; ".join(_sentence(p) for p in parts) or None


def _sentence(text):
    """Upper-case words as a sentence that keeps formation names capitalized: lower case for the joining words."""
    small = {"in", "the", "of", "to", "from", "and", "below", "above", "base", "top", "natural", "gas", "petroleum",
             "surface", "basement"}
    words = []
    for i, word in enumerate(text.split()):
        lower = word.lower()
        if i == 0:
            words.append(lower.capitalize())
        elif lower in small:
            words.append(lower)
        else:
            words.append(word.capitalize())
    return " ".join(words)


def _slash_date(text):
    """ "2028/04/20" -> "2028-04-20"; None for anything else (INDEFINITE, MULTIPLE, empty)."""
    text = (text or "").strip()
    if re.fullmatch(r"\d{4}/\d{2}/\d{2}", text):
        return text.replace("/", "-")
    return None


def _row(province, right_id, agreement, kind, status, holder, issued, expiry, hectares, rights, rings):
    lat, lon = _centre(rings)
    return {"province": province, "right_id": right_id, "agreement": agreement, "kind": kind, "status": status,
            "holder": holder, "issued": issued, "expiry": expiry, "hectares": hectares, "rights": rights,
            "geometry": json.dumps(rings, separators=(",", ":")), "lat": lat, "lon": lon}


def _frame(rows):
    d = pd.DataFrame(rows, columns=COLUMNS)
    return d.dropna(subset=["right_id"]).drop_duplicates(["province", "right_id"])


def ab_rights(content):
    """The agreements file (a JSON list of map service features) as (mineral_rights rows, holder names)."""
    rows, names = [], set()
    for f in json.loads(content):
        a = f.get("attributes", {})
        if (a.get("Status") or "").strip() != "ACTIVE":
            continue
        kind_code = (a.get("AgreementType") or "").strip()
        number = (a.get("AgreementNumber") or "").strip()
        tract = (a.get("TractIdentifier") or "").strip()
        pairs = [(m[1].strip(), float(m[2])) for m in AB_PARTY.finditer(a.get("PartyName") or "")]
        holder, held_by = None, []
        if pairs:
            holder, held_by = _holders(pairs)
        names.update(held_by)
        group = (a.get("AgreementGroup") or "").strip()
        status = (a.get("LicenceVintage") or "").strip().capitalize() or None
        rows.append(_row("AB", f"{kind_code}-{number}-{tract}", f"{kind_code} {number}", AB_KINDS.get(group, group.title()),
                         status, holder, _slash_date(a.get("TermDate")), _slash_date(a.get("CurrentExpiryText")),
                         a.get("AgreementArea"), _ab_zone(a.get("Zone")), (f.get("geometry") or {}).get("rings", [])))
    return _frame(rows), sorted(names)


def sk_rights(content):
    """The dispositions file (a JSON list of map service features) as (mineral_rights rows, holder names)."""
    rows, names = [], set()
    for f in json.loads(content):
        a = f.get("attributes", {})
        holder = _sk_buyer(a.get("LESSEES"))
        if holder:
            names.update(re.sub(r" \([\d.]+%\)$", "", part) for part in holder.split("; "))
        status = re.sub(r"^Active\s*-\s*", "", a.get("DISPSTATUS") or "") or None
        rows.append(_row("SK", a.get("DISPID"), a.get("DISPID"), a.get("DISPTYPE"), status, holder,
                         _sk_date(a.get("ISSUEDATE")), None, a.get("PARCELHECT"), _sk_rights(a.get("DSTRATRGHT")),
                         (f.get("geometry") or {}).get("rings", [])))
    return _frame(rows), sorted(names)


def _member(content, name):
    """One of the extract's files (its folder is named after the month, e.g. ips_extract102026/Titles.csv)."""
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        path = next((n for n in z.namelist() if n.rsplit("/", 1)[-1] == name), None)
        if not path:
            raise quality.QualityError(f"{BC_FILE}: no {name}")
        return pd.read_csv(z.open(path), sep="|", dtype=str, encoding="latin-1", on_bad_lines="skip").fillna("")


def _day(text):
    """The registry's "1954-05-28 12:00 AM" as 1954-05-28; None when empty."""
    text = (text or "").strip()[:10]
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return text
    return None


def _boxes(tracts, model):
    """A title's grid boxes from its tract rows (land system, high and low description)."""
    boxes = []
    for system, high, low in tracts:
        for n, part, _ in geo.tract_cells(low):
            if system == "NTS":
                cells = [geo.nts_unit_box(high, n)]
            elif system == "TWP":
                cells = [geo.dls_quarter_box(model, high, n, q) for q in geo.QUARTERS[part]]
            else:
                cells = []
            boxes += [c for c in cells if c]
    return geo.merge_boxes(boxes)


def _ring(box):
    w, s, e, n = box
    return [[w, s], [e, s], [e, n], [w, n], [w, s]]


def bc_rights(content, model):
    """The registry extract's active titles as (mineral_rights rows, holder names), drawn with the DLS model."""
    f = {key: _member(content, name) for key, name in BC_FILES.items()}
    t = f["titles"]
    active = t[t["Title Status Code"].str.strip() == "A"]
    clients = dict(zip(f["clients"]["Client Code"].str.strip(), f["clients"]["Client Name"].str.strip()))
    owners = {}
    for title, code, share in zip(f["owners"]["Title Number Id"], f["owners"]["Client Code"],
                                  f["owners"]["Percentage Ownership"]):
        name = clients.get(code.strip())
        if name:
            owners.setdefault(title.strip(), []).append((name, float(pd.to_numeric(share, errors="coerce") or 0)))
    rights = {}
    r = f["rights"]
    for title, include, words in zip(r["Title Number Id"], r["Include Exclude Ind"], r["Description"]):
        words = _sentence_title(words)
        if include.strip() == "I" and words and words not in rights.setdefault(title.strip(), []):
            rights[title.strip()].append(words)
    tracts = {}
    loc = f["tracts"]
    for title, system, high, low in zip(loc["Title Number Id"], loc["Land Sys"], loc["High Level Desc"],
                                        loc["Low Level Desc"]):
        tracts.setdefault(title.strip(), []).append((system.strip(), high.strip(), low.strip()))
    rows, names = [], set()
    for _, a in active.iterrows():
        title = a["Title Number Id"].strip()
        pairs = sorted(owners.get(title, []), key=lambda p: -p[1])
        holder, held_by = None, []
        if pairs:
            holder, held_by = _holders(pairs)
        names.update(held_by)
        code = a["Title Type Code"].strip()
        rings = [_ring(b) for b in _boxes(tracts.get(title, []), model)]
        rows.append(_row("BC", title, title, BC_KINDS.get(code, code), "Active", holder, _day(a["Issue Date"]),
                         _day(a["Initial Term Expiry Date"]), pd.to_numeric(a["Area In Hectares"], errors="coerce"),
                         "; ".join(rights.get(title, [])) or None, rings))
    return _frame(rows), sorted(names)


def _sentence_title(text):
    """ "BASAL MONTNEY LAG-BELLOY-TAYLOR FLAT" -> "Basal Montney Lag-Belloy-Taylor Flat"."""
    text = (text or "").strip()
    return re.sub(r"[A-Za-z]+", lambda m: m[0].capitalize(), text.lower())


def _dls_model():
    """The DLS grid fitted to BC wells with a DLS surface location and surveyed coordinates (geo.fit_dls)."""
    with get_engine().connect() as conn:
        rows = conn.execute(select(bc_well_locations.c.surface_location, bc_well_locations.c.latitude,
                                   bc_well_locations.c.longitude)).all()
    wells = []
    for location, lat, lon in rows:
        parts = geo.dls_parts(geo.normalize_location(location))
        if parts and lat is not None and lon is not None:
            wells.append((*parts, lat, lon))
    return geo.fit_dls(wells)


def _features(url, where, fields):
    """Every feature of an ArcGIS layer matching `where`, PAGE at a time, as compact JSON bytes."""
    features, offset = [], 0
    while True:
        page = _query_json(url, {"where": where, "outFields": fields, "returnGeometry": "true", "outSR": 4326,
                                 "geometryPrecision": 5, "maxAllowableOffset": SIMPLIFY, "orderByFields": "OBJECTID",
                                 "resultOffset": offset, "resultRecordCount": PAGE, "f": "json"})
        got = page.get("features", [])
        features += got
        if not got or (not page.get("exceededTransferLimit") and len(got) < PAGE):
            break
        offset += len(got)
    return json.dumps(features, separators=(",", ":"), sort_keys=True).encode()


def _links(names):
    return link(pd.DataFrame({"published_name": pd.Series(names, dtype="string")}), ba_code_index())


def _checks(tables, province):
    d = tables[mineral_rights]
    return [quality.min_rows(d, MIN_ROWS[province], f"{province} mineral rights"),
            quality.unique(d, ["province", "right_id"]),
            quality.share_filled(d, "lat", 0.95),
            quality.share_filled(d, "holder", 0.95)]


class ABRightsSource(PipelineSource):
    key = "ab_rights"
    name = "Alberta Crown P&NG agreements"
    provinces = ("AB",)

    def fetch(self, previous):
        return {AB_FILE: (AB_URL, _features(AB_URL, "Status='ACTIVE'", AB_FIELDS))}

    def to_silver(self, raw):
        rows, names = ab_rights(raw[AB_FILE])
        return {mineral_rights: rows}, _links(names)

    def checks(self, tables, links):
        return _checks(tables, "AB")


class SKRightsSource(PipelineSource):
    key = "sk_rights"
    name = "Saskatchewan Crown P&NG dispositions"
    provinces = ("SK",)

    def fetch(self, previous):
        return {SK_FILE: (SK_URL, _features(SK_URL, "1=1", SK_FIELDS))}

    def to_silver(self, raw):
        rows, names = sk_rights(raw[SK_FILE])
        return {mineral_rights: rows}, _links(names)

    def checks(self, tables, links):
        return _checks(tables, "SK")


class BCRightsSource(PipelineSource):
    key = "bc_rights"
    name = "BC Crown P&NG titles (tenure registry)"
    provinces = ("BC",)

    def fetch(self, previous):
        since = None
        if BC_FILE in previous:
            since = previous[BC_FILE]["fetched_at"]
        return {BC_FILE: (BC_URL, fetch(BC_URL, since=since, timeout=600))}

    def to_silver(self, raw):
        rows, names = bc_rights(raw[BC_FILE], _dls_model())
        return {mineral_rights: rows}, _links(names)

    def checks(self, tables, links):
        checks = _checks(tables, "BC")
        d = tables[mineral_rights]
        drawn = quality.share(d.geometry != "[]")
        checks.append(quality.Check("BC titles drawn on the grid", quality.pass_or(drawn >= MIN_DRAWN, "warn"),
                                    f"{drawn:.1%}", "titles whose units or sections the grid can't place aren't drawn"))
        return checks
