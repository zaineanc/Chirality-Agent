import io
import json
import pandas as pd
from ...db import ab_disposal_wells, bc_water_permits
from ..common import quality
from ..common.base import PipelineSource
from ..common.bronze import fetch, last_fetched
from ..common.silver import text, number
from .bcer_registers import _epoch_date, _incident_pages
from .bcer_well_detail import NO_LINKS

# Water sources for the Water page (design docs/superpowers/specs/2026-12-29-water-design.md, added 2026-12-29), kept
# as filed:
#   - the AER's Active Disposal Well List (monthly spreadsheet; 2,160 production strings in 2026-12): where Alberta's
#     produced water can go, by approval holder and Directive 051 class. AER copyright: internal use, AER named.
#   - BC's oil and gas short-term water use permits (BC Geographic Warehouse layer OG_WATER_SOURCE_PERMIT_SP; 5,705 in
#     2026-12): who may take how much water, from which river, lake or well, over which dates. "Access Only": internal.
# No links to companies here: holders and proponents are names, matched by the Water page.

DISPOSAL_URL = "https://www.aer.ca/prd/documents/data/ActiveDisposalWellList.xlsx"
DISPOSAL_FILE = "ActiveDisposalWellList.xlsx"
PERMITS_URL = ("https://delivery.maps.gov.bc.ca/arcgis/rest/services/whse/bcgw_pub_whse_mineral_tenure/MapServer/4/"
               "query")
PERMITS_FILE = "water_permits.json"
MIN_DISPOSAL = 1_500     # 2,160 (2026-12)
MIN_PERMITS = 4_000      # 5,705 (2026-12)
HEADER = "Approval No."  # the first heading; the rows above it are the title and the list's date

DISPOSAL_COLUMNS = {"Approval No.": "approval_no", "Pretty Prod String UWI": "uwi", "Pretty Well UWI": "well_uwi",
                    "Approval Holder Name": "holder", "Scheme Status": "scheme_status", "Scheme Type": "scheme_type",
                    "Scheme Sub Type": "sub_type", "Area or Field Name": "field", "Well Status Date": "well_status_date",
                    "Approval Effective Date": "approval_date"}
DATES = ("well_status_date", "approval_date")


def _day(values):
    """Spreadsheet dates (or date text) as YYYY-MM-DD; None where empty."""
    parsed = pd.to_datetime(values, errors="coerce")
    return parsed.dt.strftime("%Y-%m-%d").astype(object).where(parsed.notna(), None)


def disposal_wells(content):
    """ab_disposal_wells rows from the list's spreadsheet (headers found by their first heading; spaces and line
    breaks in headings collapsed)."""
    sheet = pd.read_excel(io.BytesIO(content), header=None, dtype=object)
    starts = [i for i, value in enumerate(sheet[0]) if str(value).strip() == HEADER]
    if not starts:
        raise quality.QualityError(f"{DISPOSAL_FILE}: no '{HEADER}' heading (layout changed?)")
    top = starts[0]
    list_date = None
    for value in sheet.iloc[:top].to_numpy().ravel():
        if isinstance(value, str) and value.strip().startswith("Date:"):
            list_date = value.split(":", 1)[1].strip()[:10]
    headings = [" ".join(str(h).split()) for h in sheet.iloc[top]]
    df = sheet.iloc[top + 1:].copy()
    df.columns = headings
    missing = [h for h in DISPOSAL_COLUMNS if h not in df.columns]
    if missing:
        raise quality.QualityError(f"{DISPOSAL_FILE}: missing columns {missing} (layout changed?)")
    df = df[list(DISPOSAL_COLUMNS)].rename(columns=DISPOSAL_COLUMNS)
    out = pd.DataFrame({column: text(df[column]) for column in df.columns if column not in DATES})
    for column in DATES:
        out[column] = _day(df[column]).values
    out["list_date"] = list_date
    out = out.dropna(subset=["approval_no", "uwi"])  # the blank lines at the sheet's foot
    columns = [c.name for c in ab_disposal_wells.columns]
    return out[columns].drop_duplicates(["approval_no", "uwi"], keep="last").reset_index(drop=True)


def water_permits(content):
    """bc_water_permits rows from the layer's features (degrees: asked for in outSR 4326)."""
    features = json.loads(content)["features"]
    a = pd.DataFrame([f["attributes"] for f in features])
    g = pd.DataFrame([f.get("geometry") or {} for f in features], columns=["x", "y"])
    out = pd.DataFrame({
        "permit_id": pd.to_numeric(a.OG_WATER_SOURCE_PERMIT_ID, errors="coerce").astype("Int64"),
        "permit_number": text(a.SHORT_TERM_WATER_USE_NUM).str[:14], "pod_number": text(a.POD_NUMBER).str[:40],
        "source_type": text(a.WATER_SOURCE_TYPE_DESC).str[:60], "source_name": text(a.WATER_SOURCE_NAME).str[:150],
        "purpose": text(a.PURPOSE_DESC).str[:60], "per_day_m3": number(a.APPROVED_VOLUME_PER_DAY),
        "total_m3": number(a.APPROVED_TOTAL_VOLUME),
        "start_date": _epoch_date(a.APPROVED_START_DATE).values, "end_date": _epoch_date(a.APPROVED_END_DATE).values,
        "status": text(a.STATUS).str[:30], "approval_date": _epoch_date(a.ACTIVITY_APPROVAL_DATE).values,
        "cancel_date": _epoch_date(a.ACTIVITY_CANCEL_DATE).values, "proponent": text(a.PROPONENT).str[:150],
        "authority": text(a.AUTHORITY_TYPE).str[:20], "land_type": text(a.LAND_TYPE).str[:40],
        "latitude": pd.to_numeric(g.y, errors="coerce"), "longitude": pd.to_numeric(g.x, errors="coerce")})
    return out.dropna(subset=["permit_id"]).drop_duplicates("permit_id", keep="last").reset_index(drop=True)


class AERDisposalWellsSource(PipelineSource):
    key = "aer_disposal_wells"
    name = "AER active disposal wells"
    provinces = None
    rules_version = 1

    def fetch(self, previous):
        return {DISPOSAL_FILE: (DISPOSAL_URL, fetch(DISPOSAL_URL, since=last_fetched(previous, DISPOSAL_FILE),
                                                    timeout=300))}

    def to_silver(self, raw):
        return {ab_disposal_wells: disposal_wells(raw[DISPOSAL_FILE])}, NO_LINKS

    def checks(self, tables, links):
        df = tables[ab_disposal_wells]
        return [quality.min_rows(df, MIN_DISPOSAL, "AB disposal wells"),
                quality.unique(df, ["approval_no", "uwi"], "AB disposal wells unique"),
                quality.share_filled(df, "holder", 0.95)]


class BCWaterPermitsSource(PipelineSource):
    key = "bc_water_permits"
    name = "BC short-term water use permits"
    provinces = None
    rules_version = 1

    def fetch(self, previous):
        # pages of 1,000 (the layer's most), each offset by what came back
        return {PERMITS_FILE: (PERMITS_URL, _incident_pages(PERMITS_URL))}

    def to_silver(self, raw):
        return {bc_water_permits: water_permits(raw[PERMITS_FILE])}, NO_LINKS

    def checks(self, tables, links):
        df = tables[bc_water_permits]
        return [quality.min_rows(df, MIN_PERMITS, "BC water permits"),
                quality.unique(df, ["permit_id"], "BC water permits unique"),
                quality.share_filled(df, "latitude", 0.95)]
