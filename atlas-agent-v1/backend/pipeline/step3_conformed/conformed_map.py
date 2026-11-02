import json
import re
import pandas as pd
from sqlalchemy import select
from ...db import (bc_well_locations, bc_facilities, bc_pipelines, bc_dormant_wells, bc_well_production, company_links,
                  well_infrastructure, volume_facilities, inactive_wells, incidents, ab_well_locations, ab_facility_locations,
                  ab_release_locations, ab_pipelines, sk_well_locations, sk_incidents, sk_pipelines)
from ...core.metrics import BC_NOT_BUILT

# The map's conformed tables (pipeline/step3_conformed/conformed.py builds them): each province's own tables, as published, turned into
# one shape, so backend/app/pages/map_data.py reads one table per kind and never branches by province. A map well is a licence
# (BC: the WA number) placed at its surface location; facilities without published coordinates are placed at the
# wells of their land location (the same way BC's are). No heavy imports.

DLS = re.compile(r"(?:(\d{1,2})-)?(\d{1,2})-(\d{1,3})-(\d{1,2})\s*W\s*(\d)")  # [LSD-]section-township-range W meridian


def dls_keys(location):
    """(lsd, section, township, range, meridian) as numbers from "07-21-057-21W4", "16-006-19W2" (no LSD) or a UWI
    such as "00/07-21-057-21W4/0"; None when it isn't a DLS location."""
    m = DLS.search(str(location or ""))
    if not m:
        return None
    lsd, sec, twp, rge, mer = m.groups()
    return (int(lsd) if lsd else None, int(sec), int(twp), int(rge), int(mer))


def place(locations, wells):
    """(latitude, longitude, precision) for each DLS location in `locations`, from `wells` (a frame with
    surface_location, latitude, longitude): the mean of the wells at the same LSD ("well site"), else in the same
    section, else in the same township; (None, None, None) where none."""
    sums = {"well site": {}, "section": {}, "township": {}}  # level: {key: [sum of latitudes, of longitudes, wells]}
    placed = wells.dropna(subset=["latitude", "longitude"])
    for location, lat, lon in zip(placed.surface_location, placed.latitude, placed.longitude):
        k = dls_keys(location)
        if not k:
            continue
        for level, key in (("well site", k), ("section", k[1:]), ("township", k[2:])):
            if level == "well site" and k[0] is None:
                continue
            total = sums[level].setdefault(key, [0.0, 0.0, 0])
            total[0] += lat
            total[1] += lon
            total[2] += 1
    out = []
    for location in locations:
        k = dls_keys(location)
        found = (None, None, None)
        for level, key in ((("well site", k), ("section", k[1:]), ("township", k[2:])) if k else ()):
            if level == "well site" and k[0] is None:
                continue
            if key in sums[level]:
                lat, lon, n = sums[level][key]
                found = (lat / n, lon / n, level)
                break
        out.append(found)
    return pd.DataFrame(out, columns=["latitude", "longitude", "location_precision"])


def _links(conn, source):
    cl = company_links.c
    links = pd.read_sql(select(cl.published_name, cl.ba_code).where((cl.source == source) & cl.ba_code.isnot(None)), conn)
    return links.drop_duplicates("published_name").set_index("published_name").ba_code


# ---- wells

def _licences(conn, province):
    """{well_id: licence_number} of a province's wells (Petrinex Well Infrastructure)."""
    w = well_infrastructure.c
    rows = pd.read_sql(select(w.well_id, w.licence_number).where(w.province == province), conn)
    return rows.dropna().set_index("well_id").licence_number


def well_location_rows(conn):
    bc = pd.read_sql(select(bc_well_locations), conn)
    ab = pd.read_sql(select(ab_well_locations), conn)
    sk = pd.read_sql(select(sk_well_locations), conn)
    sk["licence_number"] = sk.well_id.map(_licences(conn, "SK"))
    sk = sk.dropna(subset=["licence_number"]).sort_values(["licence_number", "well_id"])
    sk = sk[sk.latitude.notna()].drop_duplicates("licence_number")  # a licence's first placed completion
    frames = [
        pd.DataFrame({"province": "BC", "licence_number": bc.wa_num, "well_name": bc.well_name,
                      "surface_location": bc.surface_location, "latitude": bc.latitude, "longitude": bc.longitude}),
        pd.DataFrame({"province": "AB", "licence_number": ab.licence_number, "well_name": None,
                      "surface_location": ab.surface_location, "latitude": ab.latitude, "longitude": ab.longitude}),
        pd.DataFrame({"province": "SK", "licence_number": sk.licence_number, "well_name": sk.well_name,
                      "surface_location": sk.surface_location, "latitude": sk.latitude, "longitude": sk.longitude}),
    ]
    return pd.concat(frames, ignore_index=True).drop_duplicates(["province", "licence_number"])


# ---- facilities

def facility_location_rows(conn, wells):
    """BC from its facility list, AB from ST102 (Petrinex reporting facilities missing from it placed at their wells),
    SK placed at the wells of their section (Petrinex gives section-township-range only)."""
    bc = pd.read_sql(select(bc_facilities).where(bc_facilities.c.status != BC_NOT_BUILT), conn)
    ab = pd.read_sql(select(ab_facility_locations), conn)
    vf = pd.read_sql(select(volume_facilities).where(volume_facilities.c.province.in_(["AB", "SK"])), conn)
    frames = [pd.DataFrame({
        "facility_id": bc.facility_id, "province": "BC", "facility_name": bc.facility_name, "facility_type": bc.facility_type,
        "operator_ba": bc.operator_ba, "status": bc.status, "location": bc.location, "latitude": bc.latitude,
        "longitude": bc.longitude, "location_precision": bc.location_precision}),
        pd.DataFrame({
        "facility_id": ab.facility_id, "province": "AB", "facility_name": ab.facility_name, "facility_type": ab.subtype,
        "operator_ba": ab.operator_ba, "status": ab.status, "location": None, "latitude": ab.latitude,
        "longitude": ab.longitude, "location_precision": ab.latitude.notna().map({True: "surveyed", False: None})})]
    for province in ("AB", "SK"):
        rest = vf[(vf.province == province) & ~vf.facility_id.isin(ab.facility_id)].reset_index(drop=True)
        if rest.empty:
            continue
        placed = place(rest.location, wells[wells.province == province])
        frames.append(pd.DataFrame({
            "facility_id": rest.facility_id, "province": province, "facility_name": rest.facility_name,
            "facility_type": rest.subtype_desc.str.title(), "operator_ba": None, "status": None, "location": rest.location,
            "latitude": placed.latitude, "longitude": placed.longitude, "location_precision": placed.location_precision}))
    return pd.concat(frames, ignore_index=True).drop_duplicates("facility_id")


# ---- pipelines

def pipeline_rows(conn):
    bc = pd.read_sql(select(bc_pipelines), conn)
    ab = pd.read_sql(select(ab_pipelines), conn)
    sk = pd.read_sql(select(sk_pipelines), conn)
    return pd.concat([
        pd.DataFrame({"province": "BC", "segment_id": bc.segment_id, "line_type": bc.line_type, "status": bc.status,
                      "substance": None, "length_m": bc.length_m, "approval_date": bc.approval_date,
                      "cancel_date": bc.cancel_date, "operator_ba": bc.operator_name.map(_links(conn, "bcer_registers")),
                      "operator_name": bc.operator_name, "paths": bc.paths}),
        pd.DataFrame({"province": "AB", "segment_id": ab.segment_id, "line_type": None, "status": ab.status,
                      "substance": ab.substance, "length_m": ab.length_m, "approval_date": ab.approval_date,
                      "cancel_date": None, "operator_ba": ab.operator_ba, "operator_name": ab.operator_name, "paths": ab.paths}),
        pd.DataFrame({"province": "SK", "segment_id": sk.segment_id, "line_type": sk.line_type, "status": sk.status,
                      "substance": sk.substance, "length_m": sk.length_m, "approval_date": sk.approval_date,
                      "cancel_date": None, "operator_ba": sk.operator_ba, "operator_name": sk.operator_name, "paths": sk.paths}),
    ], ignore_index=True)


# ---- inactive wells

def inactive_rows(conn):
    bc = pd.read_sql(select(bc_dormant_wells), conn)
    ab = pd.read_sql(select(inactive_wells), conn)
    return pd.concat([
        pd.DataFrame({"province": "BC", "licence_number": bc.wa_num, "kind": "BC dormant", "status": bc.dormancy_status,
                      "since": bc.dormancy_date, "operator_ba": bc.operator_name.map(_links(conn, "bcer_registers")),
                      "operator_name": bc.operator_name}),
        pd.DataFrame({"province": "AB", "licence_number": ab.licence_number, "kind": "AB inactive",
                      "status": ab.compliance_status, "since": ab.inactive_date, "operator_ba": ab.ba_code,
                      "operator_name": None}),
    ], ignore_index=True).drop_duplicates(["province", "licence_number"])


# ---- incidents (the extra columns for incident_events)

def aer_release_points(conn):
    """{incident number: (latitude, longitude)} from the AER release file."""
    r = pd.read_sql(select(ab_release_locations), conn).dropna(subset=["latitude"])
    return r.set_index("incident_number")[["latitude", "longitude"]]


def sk_incident_rows(conn):
    df = pd.read_sql(select(sk_incidents), conn)
    return pd.DataFrame({
        "source": "sk", "incident_id": df.incident_id, "province": "SK", "date": df.date, "operator_ba": df.operator_ba,
        "operator_name": df.operator_name, "site_type": df.site_type, "cause_category": df.incident_type.str[:60],
        "cause": df.incident_type, "failure_type": None, "substance": df.substance, "volume_released": df.volume_released,
        "volume_unit": None, "latitude": df.latitude, "longitude": df.longitude, "location": df.location})


# ---- BC production, copied into well_production (AB and SK rows are written by the Petrinex volumes step)

def bc_production_rows(conn):
    p = pd.read_sql(select(bc_well_production), conn)
    return pd.DataFrame({
        "well_id": p.wa_num + "-" + p.event, "month": p.month, "province": "BC", "oil_m3": p.oil_m3, "cond_m3": p.cond_m3,
        "gas_e3m3": p.gas_e3m3, "water_m3": p.water_m3, "water_inj_m3": None, "gas_inj_e3m3": None, "steam_inj_m3": None,
        "formation": p.formation_code})


def paths_points(paths_json):
    """Every point of a stored route ([[[lon, lat], ...], ...] as JSON)."""
    return [p for part in json.loads(paths_json or "[]") for p in part]
