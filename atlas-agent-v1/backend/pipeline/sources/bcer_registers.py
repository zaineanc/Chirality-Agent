import io
import json
import pandas as pd
from ...db import bc_incidents, bc_dormant_wells
from .. import quality
from ..base import PipelineSource
from ..bronze import fetch
from ..companies import ba_code_index, link
from ..silver import text, number

# BC Energy Regulator registers (checked 2026-10-20): pipeline incidents from the "Incidents in BC" map service (484, 2009
# on; pipelines only: BC publishes no well or facility spills by operator) and the Dormant Well Population report (10,523
# wells; BC's Dormancy and Shutdown Regulation, not Alberta's "inactive"). Neither answers Last-Modified: unchanged files
# are found by fingerprint. Operators are names, linked to BA codes by exact cleaned name (company_links). Licence: BCER
# Open Data Licence; internal use, as for the BCER files (the user's decision, 2026-10-19).

INCIDENTS_URL = "https://geoweb-ags.bc-er.ca/arcgis/rest/services/OPERATIONAL/INCIDENT_LOCATION_PT/FeatureServer/0/query"
DORMANT_URL = "https://reports.bc-er.ca/ogc/f?p=200:81::CSV"
PAGE = 2000             # the service's maxRecordCount
MIN_INCIDENTS = 400     # 484 (2026-10)
MIN_DORMANT = 9_000     # 10,523 (2026-10)
MIN_LINKED = 0.8        # share of rows whose operator name links to a BA code before the check warns


def _incident_pages():
    """Every incident as one JSON document {"features": [...]}, sorted by OBJECTID so an unchanged service gives the same
    bytes; coordinates asked for in degrees (outSR 4326; the service's own is BC Albers)."""
    features, offset = [], 0
    while True:
        page = json.loads(fetch(INCIDENTS_URL, params={"where": "1=1", "outFields": "*", "outSR": 4326, "f": "json",
                                                        "orderByFields": "OBJECTID", "resultOffset": offset,
                                                        "resultRecordCount": PAGE}, timeout=120))
        if "error" in page:
            raise RuntimeError(f"incident service: {page['error']}")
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
    rules_version = 1

    def fetch(self, previous):
        return {"incidents.json": (INCIDENTS_URL, _incident_pages()),
                "dormant_wells.csv": (DORMANT_URL, fetch(DORMANT_URL, timeout=300))}

    def to_silver(self, raw):
        incidents, dormant = _incidents(raw["incidents.json"]), _dormant(raw["dormant_wells.csv"])
        names = pd.DataFrame({"published_name": pd.concat([incidents.permit_holder, dormant.operator_name]).dropna()})
        return {bc_incidents: incidents, bc_dormant_wells: dormant}, link(names, ba_code_index())

    def checks(self, tables, links):
        i, d = tables[bc_incidents], tables[bc_dormant_wells]
        linked = set(links[links.ba_code.notna()].published_name) if links is not None and len(links) else set()
        names = pd.concat([i.permit_holder, d.operator_name])
        share = float(names.isin(linked).mean()) if len(names) else 1.0
        return [
            quality.min_rows(i, MIN_INCIDENTS, "BC incidents"),
            quality.unique(i, ["incident_id"], "BC incidents unique"),
            quality.min_rows(d, MIN_DORMANT, "BC dormant wells"),
            quality.unique(d, ["wa_num"], "BC dormant wells unique"),
            quality.Check("BC registers rows linked to a BA code", "pass" if share >= MIN_LINKED else "warn",
                          f"{share:.1%} of {len(names):,}", "names with no exact match stay unlinked"),
        ]
