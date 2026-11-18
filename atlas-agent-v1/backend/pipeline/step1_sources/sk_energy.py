import json
import pandas as pd
from ...db import sk_well_locations, sk_incidents, sk_pipelines
from ..common import quality
from ..common.base import PipelineSource
from .aer_spatial import route
from .bcer_registers import _incident_pages as pages, _epoch_date

# Saskatchewan Ministry of Energy and Resources map services (checked 2026-10-26; public ArcGIS REST, 2,000 features a
# page, refreshed about daily; no Last-Modified, so an unchanged layer is found by fingerprint):
# - Petroleum layers 0 and 1: vertical and non-vertical wells, one row per wellbore completion, with the surface
#   location in degrees (NAD83 CSRS). The completion's UWI without dashes is Petrinex's SK well ID (SKWI...);
# - Petroleum layer 21: oil and gas incidents (1961 on), each a point with its DLS location and the reporting company's
#   Petrinex code;
# - Pipelines layers 0 and 1: licensed pipelines and flowlines, with the owner's Petrinex code.
# Licence: Government of Saskatchewan Standard Unrestricted Use Data Licence v2.0 (the Petroleum service's licence
# information; the Pipelines service states none: assumed the same, to be confirmed with the ministry). Attribution:
# "Contains information licensed under the Government of Saskatchewan Standard Unrestricted Use Data Licence (Version 2.0)."

PETROLEUM = "https://gis.saskatchewan.ca/arcgis/rest/services/Economy/Petroleum/MapServer"
PIPELINES = "https://gis.saskatchewan.ca/arcgis/rest/services/Economy/Pipelines/MapServer"
WELL_FIELDS = ("OBJECTID,WELLBORECOMPLETION_UWI,WELLLICENCENUMBER,LEGACYWELLNAME,SURFACELANDLOCATION,SURFACELATITUDE,"
               "SURFACELONGITUDE,WELLBORECOMP_CURRENTSTATUS,WELLSTATUS,COMPLETIONFORMATIONS,COMPLETIONPOOL")
SUBSTANCE_FIELDS = ("OILRELEASED,PRODUCEDWATERRELEASED,GASRELEASED,NATURALGASRELEASED,CONDENSATERELEASED,FRESHWATERRELEASED,"
                    "WATERRELEASED,DRILLINGFLUIDRELEASED,FRACTUREFLUIDRELEASED,REFINEDPRODUCTORCHEMICALRELEAS,OTHERRELEASED")
INCIDENT_FIELDS = ("OBJECTID,INCIDENTREFID,INCIDENTVERSION,OCCURRENCEDATE,INCIDENTTYPE,INCIDENTSOURCEID,REPORTINGBAID,"
                   "REPORTINGBUSINESSASSOCIATENAME,SOURCELICENCENUMBER,TOTALVOLUMEOFTHESPILLEDRELEASE,TOTALVOLUMERECOVERED,"
                   "LANDDLSID,INCIDENTSTATUS," + SUBSTANCE_FIELDS)
LAYERS = {  # file name: (layer query URL, extra query parameters)
    "wells_vertical.json": (f"{PETROLEUM}/0/query", {"outFields": WELL_FIELDS, "returnGeometry": "false"}),
    "wells_non_vertical.json": (f"{PETROLEUM}/1/query", {"outFields": WELL_FIELDS, "returnGeometry": "false"}),
    "incidents.json": (f"{PETROLEUM}/21/query", {"outFields": INCIDENT_FIELDS}),
    "pipelines.json": (f"{PIPELINES}/0/query", {"maxAllowableOffset": 0.00005}),
    "flowlines.json": (f"{PIPELINES}/1/query", {"maxAllowableOffset": 0.00005}),
}
SUBSTANCES = {"OILRELEASED": "Oil", "PRODUCEDWATERRELEASED": "Produced water", "GASRELEASED": "Gas",
              "NATURALGASRELEASED": "Natural gas", "CONDENSATERELEASED": "Condensate", "FRESHWATERRELEASED": "Fresh water",
              "WATERRELEASED": "Water", "DRILLINGFLUIDRELEASED": "Drilling fluid", "FRACTUREFLUIDRELEASED": "Fracture fluid",
              "REFINEDPRODUCTORCHEMICALRELEAS": "Refined product or chemical", "OTHERRELEASED": "Other"}
VERSION_ORDER = {"Legacy": 0, "Legacy2025": 1, "Current": 2}  # an incident in several versions: the latest wins
MIN_WELLS = 150_000      # 187,606 completions (2026-10)
MIN_INCIDENTS = 40_000   # 51,752
MIN_PIPELINES = 80_000   # 99,695 pipelines and flowlines
LAT_RANGE, LON_RANGE = (48.9, 60.1), (-110.1, -101.3)


def _attributes(content):
    features = json.loads(content)["features"]
    return features, pd.DataFrame([f["attributes"] for f in features])


def _text(series, width):
    cleaned = series.astype("string").str.replace(r"\s+", " ", regex=True).str.strip()
    return cleaned.where(cleaned != "", None).str[:width]


def _wells(*contents):
    a = pd.concat([_attributes(c)[1] for c in contents], ignore_index=True)
    lat, lon = pd.to_numeric(a.SURFACELATITUDE, errors="coerce"), pd.to_numeric(a.SURFACELONGITUDE, errors="coerce")
    placed = lat.between(*LAT_RANGE) & lon.between(*LON_RANGE)
    status = a.WELLBORECOMP_CURRENTSTATUS.where(a.WELLBORECOMP_CURRENTSTATUS.notna(), a.WELLSTATUS)
    return pd.DataFrame({
        "well_id": a.WELLBORECOMPLETION_UWI.astype("string").str.replace("-", "", regex=False).str.strip(),
        "sk_licence": _text(a.WELLLICENCENUMBER, 12), "well_name": _text(a.LEGACYWELLNAME, 100),
        "surface_location": _text(a.SURFACELANDLOCATION, 20), "latitude": lat.where(placed), "longitude": lon.where(placed),
        "status": _text(status, 40), "formation": _text(a.COMPLETIONFORMATIONS, 100), "pool": _text(a.COMPLETIONPOOL, 100),
    }).dropna(subset=["well_id"]).drop_duplicates("well_id", keep="last")


def _incidents(content):
    features, a = _attributes(content)
    g = pd.DataFrame([f.get("geometry") or {} for f in features], columns=["x", "y"])
    volumes = a[[c for c in SUBSTANCES if c in a]].apply(pd.to_numeric, errors="coerce")
    largest = volumes.fillna(0).idxmax(axis=1).map(SUBSTANCES).where(volumes.fillna(0).max(axis=1) > 0)
    # the status and version columns are optional in the layer
    incident_status = None
    if "INCIDENTSTATUS" in a:
        incident_status = _text(a.INCIDENTSTATUS, 20)
    version = 0
    if "INCIDENTVERSION" in a:
        version = a.INCIDENTVERSION.map(VERSION_ORDER).fillna(-1)
    df = pd.DataFrame({
        "incident_id": a.INCIDENTREFID.astype("string").str.strip(), "date": _epoch_date(a.OCCURRENCEDATE).values,
        "incident_type": _text(a.INCIDENTTYPE, 150), "site_type": _text(a.INCIDENTSOURCEID, 40),
        "operator_ba": _text(a.REPORTINGBAID, 10), "operator_name": _text(a.REPORTINGBUSINESSASSOCIATENAME, 150),
        "licence": _text(a.SOURCELICENCENUMBER, 20), "substance": largest.values,
        "volume_released": pd.to_numeric(a.TOTALVOLUMEOFTHESPILLEDRELEASE, errors="coerce"),
        "volume_recovered": pd.to_numeric(a.TOTALVOLUMERECOVERED, errors="coerce"),
        "location": _text(a.LANDDLSID, 20), "status": incident_status,
        "latitude": pd.to_numeric(g.y, errors="coerce"), "longitude": pd.to_numeric(g.x, errors="coerce"),
        "_version": version,
    })
    return (df.dropna(subset=["incident_id"]).sort_values(["incident_id", "_version"])
            .drop_duplicates("incident_id", keep="last").drop(columns="_version"))


def _pipelines(*contents):
    frames = []
    for content in contents:
        features, a = _attributes(content)
        if a.empty:
            continue
        frames.append(pd.DataFrame({
            "segment_id": a.SEGMENTIDENTIFIER.astype("string").str.strip(), "licence": _text(a.LICENCENUMBER, 20),
            "line_type": _text(a.LICENCETYPE, 20), "status": _text(a.SEGMENTSTATUS, 40), "substance": _text(a.SUBSTANCE, 60),
            "length_m": pd.to_numeric(a["SHAPE.LEN"], errors="coerce"),
            "approval_date": _text(a.LICENCEISSUEDATE, 10), "operator_ba": _text(a.OWNERBAID, 10),
            "operator_name": _text(a.OWNERNAME, 150), "name": _text(a.PIPELINENAME, 150),
            "paths": [route((f.get("geometry") or {}).get("paths")) for f in features],
        }))
    if frames:
        df = pd.concat(frames, ignore_index=True)
    else:
        df = pd.DataFrame(columns=[c.name for c in sk_pipelines.columns])
    return df.dropna(subset=["segment_id"]).drop_duplicates("segment_id", keep="last")


class SKEnergySource(PipelineSource):
    key = "sk_energy"
    name = "Saskatchewan well, incident and pipeline locations"
    rules_version = 1

    def fetch(self, previous):
        return {name: (url, pages(url, **extra)) for name, (url, extra) in LAYERS.items()}

    def to_silver(self, raw):
        no_links = pd.DataFrame(columns=["published_name", "business_number", "ba_code", "method"])
        return {sk_well_locations: _wells(raw["wells_vertical.json"], raw["wells_non_vertical.json"]),
                sk_incidents: _incidents(raw["incidents.json"]),
                sk_pipelines: _pipelines(raw["pipelines.json"], raw["flowlines.json"])}, no_links

    def checks(self, tables, links):
        w, i, p = tables[sk_well_locations], tables[sk_incidents], tables[sk_pipelines]
        placed = quality.share(w.latitude.notna(), empty=0.0)
        return [
            quality.min_rows(w, MIN_WELLS, "SK well completions"),
            quality.min_rows(i, MIN_INCIDENTS, "SK incidents"),
            quality.min_rows(p, MIN_PIPELINES, "SK pipelines and flowlines"),
            quality.Check("SK wells placed", quality.pass_or(placed >= 0.95, "warn"), f"{placed:.1%} of {len(w):,}",
                          "completions with surface coordinates inside Saskatchewan"),
        ]
