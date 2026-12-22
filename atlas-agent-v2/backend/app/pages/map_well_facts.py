"""A map well's drilling and completion facts (BC well metrics, frac fluids and chemicals, frac jobs,
casings), read once per map data and shared by the table and the well details."""
import threading
from datetime import date
import pandas as pd
from sqlalchemy import case, func, select
from ...db import (aer_frac_disclosures, bc_casings, bc_codes, bc_well_metrics, bcer_frac_disclosures, frac_chemicals,
                   well_infrastructure)
from .map_data import fort_name
from . import map_data as M  # get_engine / _data through the module: the tests patch them there


_extra_lock = threading.Lock()


def well_extra(d):
    """{(province, licence): (first spud date, direction)} for the table, read once per map data: from the well records
    (any HORIZONTAL event makes the well horizontal), BC's well metrics where those are blank."""
    with _extra_lock:
        if "_well_extra" not in d:
            with M.get_engine().connect() as conn:
                w = well_infrastructure.c
                spud = func.nullif(func.trim(w.spud_date), "")
                way = func.upper(func.nullif(func.trim(w.drill_direction), ""))
                first = pd.read_sql(select(w.province, w.licence_number, func.min(spud).label("spud"),
                                           func.max(case((way == "HORIZONTAL", 1), else_=0)).label("hz"),
                                           func.min(way).label("direction"))
                                    .group_by(w.province, w.licence_number), conn)
                bc = pd.read_sql(select(bc_well_metrics.c.wa_num, bc_well_metrics.c.spud_date, bc_well_metrics.c.horizontal), conn)
            first["direction"] = first.direction.str.title().where(first.hz != 1, "Horizontal")
            first = first.astype(object).where(first.notna(), None)
            extra = dict(zip(zip(first.province, first.licence_number), zip(first.spud, first.direction)))
            for r in bc.itertuples(index=False):
                spud, direction = extra.get(("BC", r.wa_num), (None, None))
                if not spud:
                    spud = r.spud_date or None
                if not direction:
                    direction = None
                    if r.horizontal == 1:
                        direction = "Horizontal"
                extra[("BC", r.wa_num)] = (spud, direction)
            d["_well_extra"] = extra
        return d["_well_extra"]


# A BC well's drilling and completion facts (bc_well_metrics, worked out as Benchmarks does: bc_benchmark.derive) for its
# Details and the map's table: (key in the derived frame, field name)
BC_FACTS = ("spud_date", "rig_release_date", "drill_days", "days_per_well", "td_m", "reach_m", "metres_per_day",
            "days_per_1000m", "rig", "contractor", "target_formation", "target_top_md", "target_top_tvd", "frac_stages",
            "treated_m", "stage_spacing", "frac_first", "frac_last", "frac_days", "stages_per_day", "rr_to_frac",
            "first_prod_month", "boe_12", "boe_12_per_100m", "water_per_boe_12", "pad_id", "campaign_wells")


def bc_facts(d):
    """{WA number: {fact: value}} for every BC well in bc_well_metrics, read once per map data (empty without the table:
    an older database); the target formation by BCER's name."""
    with _extra_lock:
        if "_bc_facts" not in d:
            from .bc_benchmark import derive
            try:
                with M.get_engine().connect() as conn:
                    m = pd.read_sql(select(bc_well_metrics), conn)
                    fort = dict(conn.execute(select(bc_codes.c.code, bc_codes.c.description).where(
                        bc_codes.c.table_id == "FORT")).all())
            except Exception:
                m = None
            facts = {}
            if m is not None and len(m):
                m = derive(m)
                m["target_formation"] = [fort_name(fort, f) for f in m.target_formation]
                m["drill_days"] = pd.to_numeric(m.drill_days, errors="coerce")
                # reach = surface to bottom hole, straight; one longer than the hole itself is a bad coordinate
                m["reach_m"] = pd.to_numeric(m.reach_m, errors="coerce").where(lambda v: ~(v > m.td_m))
                rows = m[["wa_num", *BC_FACTS]].astype(object).where(m[["wa_num", *BC_FACTS]].notna(), None)
                for r in rows.itertuples(index=False):
                    facts[r[0]] = dict(zip(BC_FACTS, r[1:]))
            d["_bc_facts"] = facts
        return d["_bc_facts"]


def frac_fluid_totals(d):
    """{(province, licence): {water_m3, proppant_t, estimated, disclosures, first, last, stages}} from the regulators'
    frac disclosures (AER as reported, BC's proppant estimated): a well's water and proppant added up over its
    disclosures, its stages the largest one disclosed (a second filing for the same job repeats them, with no volumes);
    read once per map data (empty without the tables)."""
    with _extra_lock:
        if "_frac_fluids" not in d:
            out = {}
            try:
                with M.get_engine().connect() as conn:
                    ab = pd.read_sql(select(aer_frac_disclosures), conn)
                    bc = pd.read_sql(select(bcer_frac_disclosures), conn)
            except Exception:
                ab = bc = None
            frames = []
            if ab is not None and len(ab):
                frames.append(("AB", ab.rename(columns={"licence_number": "licence", "start_date": "first_date"})
                               .assign(last_date=ab.end_date.fillna(ab.start_date)), False))
            if bc is not None and len(bc):
                frames.append(("BC", bc.rename(columns={"wa_num": "licence", "frac_date": "first_date"})
                               .assign(last_date=bc.frac_date, stages=None), True))
            for province, f, estimated in frames:
                f["stages"] = pd.to_numeric(f.stages, errors="coerce")
                g = f.groupby("licence").agg(water_m3=("water_m3", "sum"), proppant_t=("proppant_t", "sum"),
                                             proppant_n=("proppant_t", "count"), disclosures=("first_date", "size"),
                                             first=("first_date", "min"), last=("last_date", "max"),
                                             stages=("stages", "max"), stages_n=("stages", "count"))
                for licence, r in g.iterrows():
                    proppant = None
                    if r.proppant_n:
                        proppant = round(float(r.proppant_t), 1)
                    stages = None
                    if r.stages_n:
                        stages = int(r.stages)
                    water = None
                    if r.water_m3 > 0:
                        water = round(float(r.water_m3), 1)
                    out[(province, licence)] = {"water_m3": water, "proppant_t": proppant, "estimated": estimated,
                                                "disclosures": int(r.disclosures), "first": r["first"], "last": r["last"],
                                                "stages": stages}
            d["_frac_fluids"] = out
        return d["_frac_fluids"]


def chemicals_of(conn, province, licence):
    """A well's frac chemicals (frac_chemicals: every ingredient of its disclosures), newest job first, disclosure order
    within a job: [{date, purpose, filed, trade, supplier, ingredient, cas, pct, pct_additive, kg}], or None without any
    (read per well, not cached: ~760,000 rows in all). A database built before the table has none."""
    c = frac_chemicals.c
    try:
        rows = conn.execute(select(c.job_date, c.purpose, c.purpose_filed, c.trade_name, c.supplier, c.ingredient, c.cas,
                                   c.pct_fluid, c.pct_additive, c.mass_kg)
                            .where((c.province == province) & (c.licence == licence))
                            .order_by(c.job_date.desc(), c.seq)).all()
    except Exception:
        return None
    if not rows:
        return None
    keys = ("date", "purpose", "filed", "trade", "supplier", "ingredient", "cas", "pct", "pct_additive", "kg")
    return [dict(zip(keys, r)) for r in rows]


def frac_days(start, end):
    """A frac job's length in days, start and end counted (1 for a one-day job; None without a start)."""
    if not start:
        return None
    first = date.fromisoformat(start)
    last = first
    if end:
        last = date.fromisoformat(end)
    return max((last - first).days + 1, 1)


def frac_jobs_of(conn, province, licence):
    """A well's frac jobs from the regulators' disclosures, newest first: [{date, end, days, stages, water_m3,
    proppant_t, estimated}] (BC files one frac date: end = date; its proppant is estimated), or None without any."""
    try:
        if province == "AB":
            a = aer_frac_disclosures.c
            rows = conn.execute(select(a.start_date, a.end_date, a.stages, a.water_m3, a.proppant_t)
                                .where(a.licence_number == licence)).all()
            estimated = 0
        elif province == "BC":
            b = bcer_frac_disclosures.c
            found = conn.execute(select(b.frac_date, b.water_m3, b.proppant_t).where(b.wa_num == licence)).all()
            # BC files one frac date and no stage count
            rows = [(day, day, None, water, proppant) for day, water, proppant in found]
            estimated = 1
        else:
            return None
    except Exception:  # a database built before the frac tables
        return None
    jobs = [{"date": start, "end": end or start, "days": frac_days(start, end), "stages": stages, "water_m3": water,
             "proppant_t": proppant, "estimated": estimated} for start, end, stages, water, proppant in rows]
    if not jobs:
        return None
    return sorted(jobs, key=lambda j: j["date"], reverse=True)


def bc_casing_programs(d):
    """{WA number: [string, ...]} of every BC well's casing program (bc_casings, shallowest shoe first; each string
    {type, size_mm, grade, shoe_md, liner_top_md, joints, set_date, cement}), read once per map data (empty without the
    table)."""
    with _extra_lock:
        if "_bc_casings" not in d:
            out = {}
            try:
                with M.get_engine().connect() as conn:
                    c = pd.read_sql(select(bc_casings).order_by(bc_casings.c.wa_num, bc_casings.c.event, bc_casings.c.seq), conn)
            except Exception:
                c = None
            if c is not None and len(c):
                c = c.astype(object).where(c.notna(), None)
                for r in c.itertuples(index=False):
                    out.setdefault(r.wa_num, []).append({
                        "type": r.casing_type, "size_mm": r.size_mm, "grade": r.grade, "shoe_md": r.shoe_md,
                        "liner_top_md": r.liner_top_md, "joints": r.joints, "set_date": r.set_date, "cement": r.cement})
            d["_bc_casings"] = out
        return d["_bc_casings"]


def casings_of(d, province, licence):
    """A BC well's casing program (None elsewhere or without one)."""
    if province != "BC":
        return None
    return bc_casing_programs(d).get(licence)


def casing_list(casings, province, licence):
    """A BC well's strings from the cache (none outside BC: licences of other provinces aren't WA numbers)."""
    if province != "BC":
        return None
    return casings.get(licence)


def casing_columns(strings):
    """A well's (production casing mm, liner mm) for the table: the deepest production or liner string's size, and the
    liner's size when it ran one (None for none)."""
    if not strings:
        return None, None
    lowest = [s for s in strings if s["type"] in ("PROD", "LINE") and s["size_mm"] is not None]
    prod = None
    if lowest:
        prod = max(lowest, key=lambda s: s["shoe_md"] or 0)["size_mm"]
    liners = [s for s in strings if s["type"] == "LINE" and s["size_mm"] is not None]
    liner = None
    if liners:
        liner = liners[-1]["size_mm"]
    return prod, liner


def well_facts(d, province, licence):
    """A well's drilling and completion facts (BC only), None without any."""
    if province != "BC":
        return None
    return bc_facts(d).get(licence)
