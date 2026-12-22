"""One map point's details (a well, facility, incident or pipeline segment), as the details panel shows them."""
import pandas as pd
from sqlalchemy import select
from ...core.metrics import BBL_PER_M3, BOE_PER_10E3M3_GAS
from ...core.months import days_in
from ...db import (bc_codes, bc_completions, bc_incidents, bc_well_injection, facility_operator_history,
                   facility_volumes, sk_incidents, volume_store as VS, well_infrastructure, well_production)
from .map_data import fort_name, km_between, to_number, with_coordinates, json_safe, row_of, map_id, NEARBY_KM
from .map_pipelines import pipeline_detail
from .map_well_facts import casings_of, chemicals_of, frac_fluid_totals, frac_jobs_of, well_facts
from . import map_data as M  # get_engine / _data through the module: the tests patch them there


def _records(df):
    return df.astype(object).where(df.notna(), None).to_dict("records")


def detail(kind, item_id):
    """One point's details and history: kind well (a map well id), facility (its Petrinex or BCER id), incident
    ("source:id"), pipeline (its segment id), land_sale ("<province>|<parcel>") or right ("<province>|<id>"); None
    if unknown."""
    if kind == "land_sale":   # its own table, not the map's cached frames
        from .land_sales import detail as land_sale_detail
        return json_safe(land_sale_detail(item_id))
    if kind == "right":
        from .mineral_rights import detail as right_detail
        return json_safe(right_detail(item_id))
    d = M._data()
    readers = {"well": _well_detail, "facility": _facility_detail, "incident": _incident_detail,
               "pipeline": pipeline_detail}
    if kind not in readers:
        return None
    with M.get_engine().connect() as conn:
        return json_safe(readers[kind](conn, d, item_id))


def _well_detail(conn, d, item_id):
    w = d["wells"]
    at = row_of(d, item_id)
    if at is None:
        return None
    r = w.iloc[at]
    province, licence = r.province, r.licence_number
    lat, lon = to_number(r.latitude), to_number(r.longitude)
    events = d["events"][(d["events"].province == province) & (d["events"].licence_number == licence)]
    if province == "BC":  # BC's production rows are per completion event: "<WA number>-<event>"
        ids = [f"{licence}-{e}" for e in _bc_events(conn, licence)]
    else:
        ids = list(events.well_id)
    raw = VS.read(conn, well_production, ["month", "formation", "gas_e3m3", "oil_m3", "cond_m3", "water_m3",
                                          "water_inj_m3", "gas_inj_e3m3", "steam_inj_m3"],
                  {"well_id": ids, "province": province})
    volumes = ["gas_e3m3", "oil_m3", "cond_m3", "water_m3"]
    raw[volumes] = raw[volumes].fillna(0)
    raw["boe"] = (raw.oil_m3 + raw.cond_m3) * BBL_PER_M3 + raw.gas_e3m3 * BOE_PER_10E3M3_GAS
    if province == "BC":  # the formations it produced from since 2022, largest (boe) first, by BCER's names
        names = dict(conn.execute(select(bc_codes.c.code, bc_codes.c.description).where(bc_codes.c.table_id == "FORT")).all())
        by_formation = raw.dropna(subset=["formation"]).groupby("formation").boe.sum().sort_values(ascending=False)
        formations = [fort_name(names, f) for f in by_formation.index]
    else:
        formations = []
        if isinstance(r.formation, str):
            formations = [r.formation]
    prod = raw[["month"] + volumes].groupby("month", as_index=False).sum().sort_values("month")
    boe = (prod.oil_m3 + prod.cond_m3) * BBL_PER_M3 + prod.gas_e3m3 * BOE_PER_10E3M3_GAS
    if province == "BC":
        c = bc_completions.c
        fracs = len(conn.execute(select(c.work_key).where((c.wa_num == licence) & (c.activity == "FRAC"))).all())
        j = bc_well_injection.c
        injection = pd.read_sql(select(j.kind, j.volume).where(j.wa_num == licence), conn).groupby("kind").volume.sum()
        injection = {k: round(float(v), 1) for k, v in injection.items()}
    else:
        fracs = None
        injection = {label: round(float(raw[column].sum()), 1) for column, label in
                     (("water_inj_m3", "water injected m3"), ("gas_inj_e3m3", "gas injected e3m3"),
                      ("steam_inj_m3", "steam injected m3")) if raw[column].fillna(0).sum() > 0}
    site = None
    if isinstance(r.surface_location, str):
        site = r.surface_location
    f = d["facilities"]
    linked = set(conn.execute(select(well_infrastructure.c.linked_facility_id).where(
        well_infrastructure.c.well_id.in_(list(events.well_id) or [""]))).scalars()) - {None}
    # the facilities linked to its events, and those at its surface location
    keep = f.facility_id.isin(linked)
    if site:
        keep = keep | ((f.location == site) & (f.province == province))
    facilities = f[keep]
    dormant = d["dormant"][(d["dormant"].province == province) & (d["dormant"].licence_number == licence)]
    nearby = []
    if lat is not None and len(d["incidents"]):
        i = with_coordinates(d["incidents"])
        box = (i.latitude.between(lat - 0.02, lat + 0.02)) & (i.longitude.between(lon - 0.04, lon + 0.04))
        i = i[box]
        km = km_between(lat, lon, i.latitude.values.astype(float), i.longitude.values.astype(float))
        close = i.assign(km=km)[km <= NEARBY_KM].sort_values("km")
        nearby = [{"id": x.key, "date": x.date, "product": x.substance, "km": round(float(x.km), 2)}
                  for x in close.itertuples()]
    spuds = sorted(v for (v,) in conn.execute(select(well_infrastructure.c.spud_date).where(
        (well_infrastructure.c.province == province) & (well_infrastructure.c.licence_number == licence))) if v)
    dormancy = None
    if len(dormant):
        first = dormant.iloc[0]
        dormancy = {"dormancy_status": first.status, "dormancy_date": first.since, "kind": first.kind}
    return {"kind": "well", "id": item_id, "province": province, "licence": licence, "label": r.label,
            "name": r.well_name, "lat": lat, "lon": lon, "location": site, "operator": r.operator,
            "operator_name": d["operators"].get(r.operator, [None])[0],
            "group": d["operators"].get(r.operator, [None, None])[1], "status": r.status, "fluid": r.fluid,
            "field": r.field, "formations": formations,
            "dormant": dormancy,
            "spud_dates": spuds, "boe_day_12m": float(r.boe_day),
            "production": {"months": prod.month.tolist(),
                           "boe_day": [round(float(b) / days_in(m), 1) for b, m in zip(boe, prod.month)],
                           **{k: prod[k].round(1).tolist() for k in volumes}},
            "fracs": fracs, "injection": injection, "drilling": well_facts(d, province, licence),
            "frac_fluids": frac_fluid_totals(d).get((province, licence)),
            "chemicals": chemicals_of(conn, province, licence),
            "frac_jobs": frac_jobs_of(conn, province, licence),
            "casings": casings_of(d, province, licence),
            "facilities": [{"id": x.facility_id, "name": x.facility_name} for x in facilities.itertuples()],
            "incidents_nearby": nearby}


def _bc_events(conn, licence):
    """A BC well's completion events with production ("00", ...): the well_ids "<licence>-<event>", found as a range on
    well_production's key ("<licence>-" up to "<licence>.": "." follows "-"), so a database searches the key instead of
    scanning every row (a LIKE can't use it), and the Parquet files are read for BC only."""
    ids = VS.read(conn, well_production, ["well_id"], {"well_id": VS.Range(f"{licence}-", f"{licence}."),
                                                       "province": "BC"}, distinct=True).well_id
    return sorted(i.split("-", 1)[1] for i in ids)


def _facility_detail(conn, d, facility_id):
    f = d["facilities"]
    rows = f[f.facility_id == facility_id]
    if rows.empty:
        return None
    r = rows.iloc[0]
    h = facility_operator_history.c
    history = pd.read_sql(select(h.operator_ba, h.operator_name, h.start_month, h.end_month)
                          .where(h.facility_id == facility_id).order_by(h.start_month), conn)
    if r.province == "BC":
        vols = d["facility_volumes"][d["facility_volumes"].facility_id == facility_id].copy()
    else:
        vols = VS.read(conn, facility_volumes, ["facility_id", "production_month", "activity_id", "product_id", "volume"],
                       {"facility_id": facility_id, "province": r.province})
    series = {}
    if len(vols):
        vols["key"] = vols.activity_id.str.lower() + "_" + vols.product_id.str.lower()
        table = vols.pivot_table(index="production_month", columns="key", values="volume", aggfunc="sum").sort_index()
        series = {"months": table.index.tolist(), **{k: table[k].fillna(0).round(1).tolist() for k in table.columns}}
    w = d["wells"]
    linked = pd.read_sql(select(well_infrastructure.c.province, well_infrastructure.c.licence_number)
                         .where(well_infrastructure.c.linked_facility_id == facility_id), conn).dropna().drop_duplicates()
    ids = {map_id(p, n) for p, n in zip(linked.province, linked.licence_number)}
    if isinstance(r.location, str) and r.province == "BC":
        ids |= set(w[(w.province == "BC") & (w.surface_location == r.location)].id)
    return {"kind": "facility", "id": facility_id, "province": r.province, "name": r.facility_name, "type": r.facility_type,
            "status": r.status, "lat": to_number(r.latitude), "lon": to_number(r.longitude), "location": r.location,
            "precision": r.location_precision, "operator": r.operator_ba,
            "operator_name": d["operators"].get(r.operator_ba, [None])[0],
            "operators": [{"operator": x.operator_ba, "name": x.operator_name, "start": x.start_month, "end": x.end_month}
                          for x in history.itertuples()],
            "production": series,
            "wells": [{"id": x.id, "name": x.well_name, "label": x.label} for x in w[w.id.isin(ids)].itertuples()]}


def _incident_detail(conn, d, incident_id):
    i = d["incidents"]
    rows = i[i.key == incident_id]
    if rows.empty:  # an incident id without its source ("I1"): the first match
        rows = i[i.incident_id == incident_id]
    if rows.empty:
        return None
    r = rows.iloc[0]
    out = {"kind": "incident", "id": r.key, "number": r.incident_id, "source": r.source, "province": r.province,
           "date": r.date, "operator": r.operator_ba, "holder": r.operator_name, "site_type": r.site_type,
           "product": r.substance, "volume_m3": to_number(r.volume_released),
           "volume_unit": r.volume_unit, "cause": r.cause_category, "cause_description": r.cause, "location": r.location,
           "lat": to_number(r.latitude), "lon": to_number(r.longitude)}
    if r.source == "bcer":
        extra = conn.execute(select(bc_incidents.c.spill, bc_incidents.c.volume_status)
                             .where(bc_incidents.c.incident_id == r.incident_id)).first()
        out.update(spill=None, volume_status=None)
        if extra:
            out.update(spill=extra.spill, volume_status=extra.volume_status)
    elif r.source == "sk":
        extra = conn.execute(select(sk_incidents.c.volume_recovered, sk_incidents.c.status)
                             .where(sk_incidents.c.incident_id == r.incident_id)).first()
        out.update(volume_recovered=None, status=None)
        if extra:
            out.update(volume_recovered=extra.volume_recovered, status=extra.status)
    return out
