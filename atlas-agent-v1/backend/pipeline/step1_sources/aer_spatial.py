import io
import json
import zipfile
import pandas as pd
from ...db import ab_well_locations, ab_facility_locations, ab_release_locations, ab_pipelines
from ..common import quality, shapefile
from ..common.base import PipelineSource
from ..common.bronze import fetch, last_fetched
from ..common.silver import text

# AER spatial files for the map (checked 2026-10-26; all answer Last-Modified, so unchanged files come back 304):
# - ST37 List of Wells in Alberta (Excel, monthly): each licence's surface latitude/longitude (NAD83 degrees);
# - ST102 Facility List (shapefile, monthly): every facility's point, by Petrinex facility ID;
# - FIS release incidents (shapefile): one point per incident number (the AER table `incidents` has the details);
# - the Enhanced Pipeline file (shapefile, monthly): every licensed segment's route, with its licensee's BA code.
# The NAD83 geographic copies are read (degrees); the 10TM copies in the same zips are skipped. Terms
# (aer.ca/copyright-and-disclaimer): internal, non-commercial use with the AER named as the source; reselling or
# redistributing whole files needs the AER's written permission.

FILES = {
    "ST_37_Excel.zip": "https://static.aer.ca/prd/documents/sts/st37/ST_37_Excel.zip",
    "ST102-SHP.zip": "https://static.aer.ca/prd/data/codes/ST102-SHP.zip",
    "FIS_EDD_SHP.zip": "https://static.aer.ca/prd/documents/data/FIS_EDD_SHP.zip",
    "Pipelines_SHP.zip": "https://static.aer.ca/prd/data/pipeline/Pipelines_SHP.zip",
}
ST37_SHEET = "ST37_SH.xlsx"
ST37_COLUMNS = ["Well_Licence_Number", "Licensee", "Licence_Status", "SH_Actual_Latitude", "SH_Actual_Longitude",
                "Licence_Surface_Location_Label"]
MIN_WELLS = 500_000      # 540,380 (2026-10)
MIN_FACILITIES = 100_000  # 125,162
MIN_RELEASES = 70_000    # 86,317
MIN_PIPELINES = 280_000  # 323,533
# Alberta's box (degrees), with a margin: a point outside it is a bad coordinate, left unplaced
LAT_RANGE, LON_RANGE = (48.9, 60.1), (-120.1, -109.9)


def _in_alberta(lat, lon):
    return lat.between(*LAT_RANGE) & lon.between(*LON_RANGE)


def _wells(content):
    """ab_well_locations from ST37's surface-hole sheet (read as rows: openpyxl's read-only mode, ~30 s)."""
    import openpyxl
    zf = zipfile.ZipFile(io.BytesIO(content))
    workbook = openpyxl.load_workbook(io.BytesIO(zf.read(shapefile.find(zf, ST37_SHEET))), read_only=True)
    rows = workbook[workbook.sheetnames[0]].iter_rows(values_only=True)
    header = list(next(rows))
    missing = [c for c in ST37_COLUMNS if c not in header]
    if missing:
        raise quality.QualityError(f"ST37 surface holes: missing columns {missing}")
    at = [header.index(c) for c in ST37_COLUMNS]
    df = pd.DataFrame([[r[i] for i in at] for r in rows], columns=ST37_COLUMNS)
    workbook.close()
    lat, lon = pd.to_numeric(df.SH_Actual_Latitude, errors="coerce"), pd.to_numeric(df.SH_Actual_Longitude, errors="coerce")
    placed = _in_alberta(lat, lon)
    return pd.DataFrame({
        "licence_number": text(df.Well_Licence_Number.astype("string")).str[:10], "licensee_name": text(df.Licensee).str[:150],
        "licence_status": text(df.Licence_Status).str[:30], "surface_location": text(df.Licence_Surface_Location_Label).str[:20],
        "latitude": lat.where(placed), "longitude": lon.where(placed),
    }).dropna(subset=["licence_number"]).drop_duplicates("licence_number", keep="last")


def _first_point(shape):
    """A point shape as is; a multipoint (a list of points) as its first point."""
    if isinstance(shape, list) and shape:
        return shape[0]
    return shape


def _coordinate(point, axis):
    """Coordinate `axis` (0 = longitude, 1 = latitude) of `point`; None for a shape with no point."""
    if point:
        return point[axis]
    return None


def _points(content, layer):
    attributes, shapes = shapefile.read(zipfile.ZipFile(io.BytesIO(content)), layer)
    first = [_first_point(s) for s in shapes]
    lon = pd.Series([_coordinate(p, 0) for p in first], dtype="float")
    lat = pd.Series([_coordinate(p, 1) for p in first], dtype="float")
    placed = _in_alberta(lat, lon)
    return attributes, lat.where(placed), lon.where(placed)


def _facilities(content):
    a, lat, lon = _points(content, "ST102_Facility_GCS_NAD83")
    return pd.DataFrame({
        "facility_id": text(a.FAC_ID).str[:20], "facility_name": text(a.FAC_NAME).str[:150],
        "operator_ba": text(a.OP_BA_ID).str[:10], "subtype": text(a.FAC_SUB_TY).str[:80],
        "status": text(a.FAC_STATUS).str[:30], "latitude": lat.values, "longitude": lon.values,
    }).dropna(subset=["facility_id"]).drop_duplicates("facility_id", keep="last")


def _releases(content):
    a, lat, lon = _points(content, "Release_Incidents_GCS_NAD83")
    return pd.DataFrame({
        "incident_number": text(a.INCIDEN_NO).str[:20], "location": text(a.LOCATION).str[:20],
        "latitude": lat.values, "longitude": lon.values,
    }).dropna(subset=["incident_number"]).drop_duplicates("incident_number", keep="last")


def route(parts):
    """A line's parts as compact JSON [[[lon, lat], ...], ...], rounded to 5 decimals (~1 m), repeated points dropped."""
    out = []
    for part in parts or []:
        kept = []
        for x, y in part:
            point = [round(float(x), 5), round(float(y), 5)]
            if not kept or point != kept[-1]:
                kept.append(point)
        if len(kept) > 1:
            out.append(kept)
    return json.dumps(out, separators=(",", ":"))


def _ymd(values):
    """YYYYMMDD as YYYY-MM-DD (None where empty or not a date)."""
    parsed = pd.to_datetime(values, format="%Y%m%d", errors="coerce")
    return parsed.dt.strftime("%Y-%m-%d").replace({float("nan"): None})


def _pipelines(content):
    a, shapes = shapefile.read(zipfile.ZipFile(io.BytesIO(content)), "Pipelines_GCS_NAD83")
    return pd.DataFrame({
        "segment_id": text(a.PLLICSEGID).str[:20], "licence_line": text(a.LIC_LI_NO).str[:20],
        "status": text(a.SEG_STATUS).str[:30], "substance": text(a.SUBSTANCE1).str[:60],
        "length_m": pd.to_numeric(a.SEG_LENGTH, errors="coerce") * 1000,  # AER's SEG_LENGTH is in km
        "diameter_mm": pd.to_numeric(a.OUT_DIAMET, errors="coerce"), "material": text(a.PIP_MATERL).str[:40],
        "from_location": text(a.FROM_LOC).str[:20], "to_location": text(a.TO_LOC).str[:20],
        "approval_date": _ymd(a.LICAPPDATE).values, "operator_ba": text(a.BA_CODE).str[:10],
        "operator_name": text(a.COMP_NAME).str[:150], "paths": [route(s) for s in shapes],
    }).dropna(subset=["segment_id"]).drop_duplicates("segment_id", keep="last")


class AERSpatialSource(PipelineSource):
    key = "aer_spatial"
    name = "AER well, facility, release and pipeline locations"
    rules_version = 1

    def fetch(self, previous):
        return {name: (url, fetch(url, since=last_fetched(previous, name), timeout=900))
                for name, url in FILES.items()}

    def to_silver(self, raw):
        no_links = pd.DataFrame(columns=["published_name", "business_number", "ba_code", "method"])
        return {ab_well_locations: _wells(raw["ST_37_Excel.zip"]), ab_facility_locations: _facilities(raw["ST102-SHP.zip"]),
                ab_release_locations: _releases(raw["FIS_EDD_SHP.zip"]), ab_pipelines: _pipelines(raw["Pipelines_SHP.zip"])}, no_links

    def checks(self, tables, links):
        w, f, r, p = (tables[t] for t in (ab_well_locations, ab_facility_locations, ab_release_locations, ab_pipelines))
        placed = quality.share(w.latitude.notna(), empty=0.0)
        return [
            quality.min_rows(w, MIN_WELLS, "AB well locations"),
            quality.min_rows(f, MIN_FACILITIES, "AB facility locations"),
            quality.min_rows(r, MIN_RELEASES, "AB release locations"),
            quality.min_rows(p, MIN_PIPELINES, "AB pipeline segments"),
            quality.Check("AB wells placed", quality.pass_or(placed >= 0.95, "warn"), f"{placed:.1%} of {len(w):,}",
                          "ST37 licences with surface coordinates inside Alberta"),
        ]
