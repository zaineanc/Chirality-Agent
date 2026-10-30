import io
import json
import zipfile
import pandas as pd
from sqlalchemy import select
from ...db import (get_engine, bc_titles, bc_title_owners, bc_title_tracts, bc_title_rights, bc_title_wells, bc_title_shapes,
                   bc_well_locations)
from ...core import geo
from ..common import quality
from ..common.base import PipelineSource
from ..common.bronze import fetch
from ..common.companies import ba_code_index, link
from ..common.silver import text, number

# BC Crown petroleum and natural gas tenure (checked 2026-10-21): the Provincial Oil and Gas Tenure Registry Extract
# (non-confidential records), a monthly zip of pipe-separated files (Titles, Title_Owner, Clients, Title_Tract_Locations,
# Title_Tract_Rights, Title_Wells...; 40 MB; ~44,800 titles, ~11,000 active over ~5.8 million ha, ~230 holders). Licence:
# Open Government Licence - British Columbia (attribution "Contains information licensed under the Open Government
# Licence - British Columbia"). The registry's title polygons and PNG grid layers are "Access Only", so Atlas draws each
# active title's land itself from its tract locations: NTS units (geo.nts_unit_box) and DLS sections in quarters
# (geo.dls_quarter_box, fitted to BC wells' surveyed coordinates), so half and quarter sections are drawn as just that
# part. A cell written "F" (fractional: only part of it, which part not given) is drawn whole and counted. Holders are company names, linked to BA codes by exact name.

URL = ("https://catalogue.data.gov.bc.ca/dataset/300c0980-b5e3-4202-b0da-d816f14fadad/resource/"
       "c212a8a7-c625-4464-b9c8-4527c843f52f/download/ips_extract.zip")
SITE = "https://catalogue.data.gov.bc.ca/dataset/300c0980-b5e3-4202-b0da-d816f14fadad"
MIN_TITLES = 30_000      # 44,817 (2026-10)
MIN_ACTIVE = 8_000       # 11,043 (2026-10)
MIN_PLACED = 0.97        # share of the active titles' units and sections placed on the grid before the check warns
MIN_LINKED = 0.5         # share of the active titles' holders (by area) linked to a BA code before the check warns
FILES = {"titles": "Titles.csv", "owners": "Title_Owner.csv", "clients": "Clients.csv",
         "tracts": "Title_Tract_Locations.csv", "rights": "Title_Tract_Rights.csv", "wells": "Title_Wells.csv"}


def _member(content, name):
    """One of the extract's files (its folder is named after the month, e.g. ips_extract102026/Titles.csv)."""
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        path = next((n for n in z.namelist() if n.rsplit("/", 1)[-1] == name), None)
        if not path:
            raise quality.QualityError(f"ips_extract.zip: no {name}")
        return pd.read_csv(z.open(path), sep="|", dtype=str, encoding="latin-1", on_bad_lines="skip")


def _day(series):
    """The registry's "1954-05-28 12:00 AM" as 1954-05-28; None when empty."""
    parsed = pd.to_datetime(series.fillna("").str.slice(0, 10), format="%Y-%m-%d", errors="coerce")
    return parsed.dt.strftime("%Y-%m-%d").replace({float("nan"): None})


def _integer(series):
    return number(series).round().astype("Int64")


def _dls_model():
    """The DLS model fitted to BC wells with a DLS surface location and surveyed coordinates (geo.fit_dls)."""
    with get_engine().connect() as conn:
        rows = conn.execute(select(bc_well_locations.c.surface_location, bc_well_locations.c.latitude,
                                   bc_well_locations.c.longitude)).all()
    wells = []
    for location, lat, lon in rows:
        parts = geo.dls_parts(geo.normalize_location(location))
        if parts and lat is not None and lon is not None:
            wells.append((*parts, lat, lon))
    return geo.fit_dls(wells)


def _shapes(tracts, active, model):
    """Each active title's land: boxes, outline, centre, cells placed and missing (bc_title_shapes)."""
    out = []
    for title_id, rows in tracts[tracts.title_id.isin(active)].groupby("title_id"):
        boxes, missing, fractional = [], 0, 0
        for system, high, low in zip(rows.land_system, rows.high_desc, rows.low_desc):
            for n, part, partly in geo.tract_cells(low):
                if system == "NTS":
                    cell = [geo.nts_unit_box(high, n)]
                elif system == "TWP":
                    cell = [geo.dls_quarter_box(model, high, n, q) for q in geo.QUARTERS[part]]
                else:
                    cell = [None]
                if all(cell):
                    boxes += cell
                    fractional += partly
                else:
                    missing += 1
        if not boxes:
            out.append({"title_id": title_id, "boxes": None, "outline": None, "latitude": None, "longitude": None,
                        "cells": 0, "missing": missing, "fractional": fractional})
            continue
        merged, outline = geo.land_shape(boxes)
        out.append({"title_id": title_id, "boxes": json.dumps(merged, separators=(",", ":")),
                    "outline": json.dumps(outline, separators=(",", ":")),
                    "latitude": round(sum((b[1] + b[3]) / 2 for b in boxes) / len(boxes), 5),
                    "longitude": round(sum((b[0] + b[2]) / 2 for b in boxes) / len(boxes), 5),
                    "cells": len(set(boxes)), "missing": missing, "fractional": fractional})
    return pd.DataFrame(out, columns=[c.name for c in bc_title_shapes.c])


class BCTenureSource(PipelineSource):
    key = "bc_tenure"
    name = "BC petroleum and natural gas titles (tenure registry)"
    rules_version = 2   # 2: half and quarter sections drawn as that part; fractional cells counted

    def fetch(self, previous):
        since = previous["ips_extract.zip"]["fetched_at"] if "ips_extract.zip" in previous else None
        return {"ips_extract.zip": (URL, fetch(URL, since=since, timeout=600))}

    def to_silver(self, raw):
        content = raw["ips_extract.zip"]
        f = {key: _member(content, name) for key, name in FILES.items()}
        t = f["titles"]
        titles = pd.DataFrame({
            "title_id": _integer(t["Title Number Id"]), "title_type": text(t["Title Type Code"]),
            "status": text(t["Title Status Code"]), "origin_type": text(t["Origin Type Code"]),
            "origin_number": text(t["Origin Number"]), "issue_date": _day(t["Issue Date"]),
            "effective_date": _day(t["Effective Date"]), "term": _integer(t["Term"]),
            "initial_expiry_date": _day(t["Initial Term Expiry Date"]), "expiry_date": _day(t["Expiry Date"]),
            "area_ha": number(t["Area In Hectares"]), "bonus_paid": number(t["Bonus Paid"]),
            "dollar_per_ha": number(t["Dollar Per Ha"])}).dropna(subset=["title_id"]).drop_duplicates("title_id")
        clients = f["clients"].assign(code=text(f["clients"]["Client Code"]), name=text(f["clients"]["Client Name"]))
        names = clients.dropna(subset=["code"]).drop_duplicates("code").set_index("code").name
        o = f["owners"]
        owners = pd.DataFrame({"title_id": _integer(o["Title Number Id"]), "client_code": text(o["Client Code"]),
                               "share": number(o["Percentage Ownership"])}).dropna(subset=["title_id", "client_code"])
        owners = owners.drop_duplicates(["title_id", "client_code"])
        owners["client_name"] = owners.client_code.map(names)
        loc = f["tracts"]
        tracts = pd.DataFrame({"title_id": _integer(loc["Title Number Id"]), "tract_number": _integer(loc["Tract Number"]),
                               "land_system": text(loc["Land Sys"]), "high_desc": text(loc["High Level Desc"]),
                               "low_desc": text(loc["Low Level Desc"])}).dropna(subset=["title_id", "tract_number"])
        tracts["row_number"] = tracts.groupby(["title_id", "tract_number"]).cumcount() + 1
        r = f["rights"]
        rights = pd.DataFrame({"title_id": _integer(r["Title Number Id"]), "tract_number": _integer(r["Tract Number"]),
                               "right_order": _integer(r["Tract Right Order"]), "include": text(r["Include Exclude Ind"]),
                               "right_code": text(r["Tract Right Code"]), "zone_code": text(r["Standard Zone Code"]),
                               "description": text(r["Description"])})
        rights = rights.dropna(subset=["title_id", "tract_number", "right_order"]).drop_duplicates(
            ["title_id", "tract_number", "right_order"])
        w = f["wells"]
        wells = pd.DataFrame({"title_id": _integer(w["Title Number Id"]), "wa_num": text(w["Wa Number"])})
        wells = wells.dropna().drop_duplicates()
        active = set(titles[titles.status == "A"].title_id)
        shapes = _shapes(tracts, active, _dls_model())
        holders = pd.DataFrame({"published_name": owners.client_name.dropna()})
        return ({bc_titles: titles, bc_title_owners: owners, bc_title_tracts: tracts, bc_title_rights: rights,
                 bc_title_wells: wells, bc_title_shapes: shapes}, link(holders, ba_code_index()))

    def checks(self, tables, links):
        titles, shapes, owners = tables[bc_titles], tables[bc_title_shapes], tables[bc_title_owners]
        active = titles[titles.status == "A"]
        placed = shapes.cells.sum() / max(1, shapes.cells.sum() + shapes.missing.sum())
        linked = set(links[links.ba_code.notna()].published_name) if links is not None and len(links) else set()
        held = owners[owners.title_id.isin(active.title_id)].merge(active[["title_id", "area_ha"]], on="title_id")
        held = held.assign(ha=held.area_ha.fillna(0) * held.share.fillna(0) / 100)
        share = float(held[held.client_name.isin(linked)].ha.sum() / held.ha.sum()) if held.ha.sum() else 1.0
        return [
            quality.min_rows(titles, MIN_TITLES, "BC titles"),
            quality.min_rows(active, MIN_ACTIVE, "BC active titles"),
            quality.unique(titles, ["title_id"], "BC titles unique"),
            quality.unique(owners, ["title_id", "client_code"], "BC title holders unique"),
            quality.Check("BC title land placed on the grid", "pass" if placed >= MIN_PLACED else "warn",
                          f"{placed:.1%} of units and sections", "units or sections the grid can't place are left out"),
            quality.Check("BC active titles' area held by a linked company", "pass" if share >= MIN_LINKED else "warn",
                          f"{share:.1%}", "holders with no exact name match stay unlinked"),
        ]
