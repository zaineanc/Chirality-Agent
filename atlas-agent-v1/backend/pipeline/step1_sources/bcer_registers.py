import io
import json
import pandas as pd
from ...db import bc_incidents, bc_dormant_wells, bc_pipelines
from ..common import quality
from ..common.base import PipelineSource
from ..common.bronze import fetch
from ..common.companies import ba_code_index, link
from ..common.silver import text

# BC Energy Regulator registers (checked 2026-10-20): pipeline incidents from the "Incidents in BC" map service (484, 2009
# on; pipelines only: BC publishes no well or facility spills by operator) and the Dormant Well Population report (10,523
# wells; BC's Dormancy and Shutdown Regulation, not Alberta's "inactive"). Neither answers Last-Modified: unchanged files
# are found by fingerprint. Operators are names, linked to BA codes by exact cleaned name (company_links). Licence: BCER
# Open Data Licence; internal use, as for the BCER files (the user's decision, 2026-10-19).

INCIDENTS_URL = "https://geoweb-ags.bc-er.ca/arcgis/rest/services/OPERATIONAL/INCIDENT_LOCATION_PT/FeatureServer/0/query"
DORMANT_URL = "https://reports.bc-er.ca/ogc/f?p=200:81::CSV"
# Permitted pipeline segments (6,145 in 2026-10; routes recorded since 2016-07-11, older pipelines included when their
# route was recorded since): Open Government Licence - British Columbia (catalogue record "Oil and Gas Commission
# Pipeline Segment Permits"), attribution "Contains information licensed under the Open Government Licence - BC"
PIPELINES_URL = "https://geoweb-ags.bc-er.ca/arcgis/rest/services/PASR/PASR_PL_SEGMENT_LN/FeatureServer/0/query"
SIMPLIFY_DEGREES = 0.00005  # ~5 m: the routes shrink from ~375k to ~78k points (5.75 -> 0.65 MB gzipped), same on the map
PAGE = 2000             # the service's maxRecordCount
MIN_INCIDENTS = 400     # 484 (2026-10)
MIN_DORMANT = 9_000     # 10,523 (2026-10)
MIN_PIPELINES = 5_000   # 6,145 (2026-10)
MIN_LINKED = 0.8        # share of rows whose operator name links to a BA code before the check warns


def _incident_pages(url=INCIDENTS_URL, **extra):
    """Every feature of a feature service layer (`url`'s query) as one JSON document {"features": [...]}, sorted by
    OBJECTID so an unchanged layer gives the same bytes; coordinates asked for in degrees (outSR 4326; the services' own
    is BC Albers). `extra` = more query parameters."""
    features, offset = [], 0
    while True:
        page = json.loads(fetch(url, params={"where": "1=1", "outFields": "*", "outSR": 4326, "f": "json",
                                             "orderByFields": "OBJECTID", "resultOffset": offset,
                                             "resultRecordCount": PAGE, **extra}, timeout=120))
        if "error" in page:
            raise RuntimeError(f"feature service: {page['error']}")
        features += page.get("features", [])
        if not page.get("exceededTransferLimit") or not page.get("features"):
            break
        offset += len(page["features"])
    features.sort(key=lambda f: f["attributes"].get("OBJECTID") or 0)
    return json.dumps({"features": features}, sort_keys=True).encode()


def _dmy(dates):
    """DD-MON-YYYY as YYYY-MM-DD (None where empty or not a date)."""
    parsed = pd.to_datetime(dates.fillna("").str.strip().str.title(), format="%d-%b-%Y", errors="coerce")
    return parsed.dt.strftime("%Y-%m-%d").replace({float("nan"): None})


def _incidents(content):
    features = json.loads(content)["features"]
    a = pd.DataFrame([f["attributes"] for f in features])
    g = pd.DataFrame([f.get("geometry") or {} for f in features], columns=["x", "y"])
    when = pd.to_datetime(a.INCIDENT_DATE, unit="ms", utc=True, errors="coerce")  # a date stored as midnight UTC
    return pd.DataFrame({
        "incident_id": a.INCIDENT_ID.astype("string").str.strip(), "date": when.dt.strftime("%Y-%m-%d").replace({float("nan"): None}),
        "site_type": text(a.SITE_TYPE).str[:60], "permit_holder": text(a.PERMIT_HOLDER).str[:150],
        "spill": text(a.SPILL_FLAG).str[:3], "product": text(a.SPILL_PRODUCT).str[:60],
        "volume_m3": pd.to_numeric(a.SPILL_VOLUME_M3, errors="coerce"), "volume_status": text(a.SPILL_VOLUME_STATUS).str[:40],
        "cause": text(a.CAUSE).str[:60], "cause_description": text(a.CAUSE_DESCRIPTION).str[:1000],
        "latitude": pd.to_numeric(g.y, errors="coerce"), "longitude": pd.to_numeric(g.x, errors="coerce")}
    ).dropna(subset=["incident_id"]).drop_duplicates("incident_id", keep="last")


def _epoch_date(values):
    """ArcGIS epoch milliseconds (UTC) as YYYY-MM-DD; None where empty."""
    when = pd.to_datetime(pd.Series(values, dtype="float"), unit="ms", utc=True, errors="coerce")
    return when.dt.strftime("%Y-%m-%d").replace({float("nan"): None})


def _pipelines(content):
    """bc_pipelines rows from the pipeline layer's features: the route rounded to 5 decimals (~1 m)."""
    features = json.loads(content)["features"]
    a = pd.DataFrame([f["attributes"] for f in features])
    if a.empty:
        return pd.DataFrame(columns=[c.name for c in bc_pipelines.columns])
    routes = [json.dumps([[[round(x, 5), round(y, 5)] for x, y in path] for path in (f.get("geometry") or {}).get("paths", [])],
                         separators=(",", ":")) for f in features]
    project = a.PROJECT_NUMBER.astype("string").str.strip()
    segment = pd.to_numeric(a.SEGMENT_NUMBER, errors="coerce").astype("Int64")
    return pd.DataFrame({
        "segment_id": project + "-" + segment.astype("string"), "project_number": project, "segment_number": segment,
        "line_type": text(a.LINE_TYPE_DESC).str[:40], "status": text(a.STATUS).str[:30],
        "length_m": pd.to_numeric(a.PHYSICAL_PIPE_LENGTH, errors="coerce"),
        "approval_date": _epoch_date(a.ACTIVITY_APPROVAL_DATE).values, "cancel_date": _epoch_date(a.ACTIVITY_CANCEL_DATE).values,
        "operator_name": text(a.PROPONENT).str[:150], "authority": text(a.AUTHORITY_TYPE).str[:10], "paths": routes,
    }).dropna(subset=["segment_id"]).drop_duplicates("segment_id", keep="last")


def _dormant(content):
    d = pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False, encoding="utf-8-sig")
    d.columns = [c.strip() for c in d.columns]
    yes_no = lambda c: text(d[c]).str[:1]
    return pd.DataFrame({
        "wa_num": d["WA Number"].str.strip().str.zfill(5), "operator_name": text(d["Operator Name"]).str[:150],
        "well_name": text(d["Well Name"]).str[:100], "status": text(d["Current Status"]).str[:8],
        "ops_type": text(d["Ops Type"]).str[:8], "fluid_type": text(d["Fluid Type"]).str[:8], "field": text(d["Field"]).str[:60],
        "last_production_date": _dmy(d["Last Active Production Year"]),  # a date, despite its name
        "dormancy_status": text(d["Site Dormancy Status"]).str[:20], "dormancy_type": text(d["Site Dormancy Type"]).str[:4],
        "dormancy_date": _dmy(d["Site Dormancy Date"]), "well_dormancy_date": _dmy(d["Well Dormancy Date"]),
        "decommissioned": yes_no("Decommissioning Stage Gate Complete"), "assessed": yes_no("Assessment Stage Gate Complete"),
        "restored": yes_no("Restoration Stage Gate Complete"), "priority_site_date": _dmy(d["Priority Site Designation Date"]),
    }).drop_duplicates("wa_num", keep="last")


class BCERRegistersSource(PipelineSource):
    key = "bcer_registers"
    name = "BC Energy Regulator incidents and dormant wells"
    rules_version = 2  # 2: pipeline segments

    def fetch(self, previous):
        return {"incidents.json": (INCIDENTS_URL, _incident_pages()),
                "pipelines.json": (PIPELINES_URL, _incident_pages(PIPELINES_URL, maxAllowableOffset=SIMPLIFY_DEGREES)),
                "dormant_wells.csv": (DORMANT_URL, fetch(DORMANT_URL, timeout=300))}

    def to_silver(self, raw):
        incidents, dormant = _incidents(raw["incidents.json"]), _dormant(raw["dormant_wells.csv"])
        pipelines = _pipelines(raw["pipelines.json"])
        names = pd.DataFrame({"published_name": pd.concat([incidents.permit_holder, dormant.operator_name,
                                                           pipelines.operator_name]).dropna()})
        return {bc_incidents: incidents, bc_dormant_wells: dormant, bc_pipelines: pipelines}, link(names, ba_code_index())

    def checks(self, tables, links):
        i, d = tables[bc_incidents], tables[bc_dormant_wells]
        linked = set()
        if links is not None and len(links):
            linked = set(links[links.ba_code.notna()].published_name)
        names = pd.concat([i.permit_holder, d.operator_name])
        share = quality.share(names.isin(linked))
        pipeline_checks = []
        if bc_pipelines in tables:
            pipelines = tables[bc_pipelines]
            pipeline_checks = [quality.min_rows(pipelines, MIN_PIPELINES, "BC pipeline segments"),
                               quality.unique(pipelines, ["segment_id"], "BC pipeline segments unique")]
        return [
            quality.min_rows(i, MIN_INCIDENTS, "BC incidents"),
            quality.unique(i, ["incident_id"], "BC incidents unique"),
            quality.min_rows(d, MIN_DORMANT, "BC dormant wells"),
            quality.unique(d, ["wa_num"], "BC dormant wells unique"),
            *pipeline_checks,
            quality.Check("BC registers rows linked to a BA code", quality.pass_or(share >= MIN_LINKED, "warn"),
                          f"{share:.1%} of {len(names):,}", "names with no exact match stay unlinked"),
        ]
