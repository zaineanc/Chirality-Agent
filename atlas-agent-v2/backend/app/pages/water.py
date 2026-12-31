"""The Water page (design docs/superpowers/specs/2026-12-29-water-design.md): frac water by source, haul, reuse,
efficiency, operators completing near each other, produced water near new completions, and water moved between
facilities and operators. Every province through the conformed frac_water table, the map cache's monthly water per well
and Petrinex's water movements. Built once per data build, then a few milliseconds a call. Read-only.

water(province, operator, years, formation, source, kind): {provinces, options, by_year, sources, figures, operators,
suppliers, efficiency, sharing, nearby, movements, permits, disposal, ranking, wells, operator, operator_years,
balance}; each
part empty when the data has nothing for it (no data, no option). Ranking, wells and operator (one company group
against its peers) come from water_wells.py. The filters (the page's filter band): years = the window (1, 3 or 5);
formation (BC target formation, AB pool formation); source = a group of water kinds (SOURCE_KINDS); kind = public or
private company groups (Snapshot's list). Formation, source and kind narrow the frac water, the jobs and the wells;
movements, permits, disposal and balance (water_balance.py) take the province only. Permits: BC's short-term water
use permits in force against the frac water each company used; disposal: Alberta's active disposal wells by holder and
the distance from each recent job to the nearest."""
import re
import threading

import numpy as np
import pandas as pd
from sqlalchemy import func, select

from ...core.provinces import licence_key
from ...db import (ab_disposal_wells, aer_frac_disclosures, bc_codes, bc_water_permits, bc_well_metrics,
                   business_associates, company_summary, frac_water, loads, water_movements, well_infrastructure,
                   well_locations)
from ...db import volume_store as VS
from ...db.volume_store import Range
from . import map_data, water_balance, water_wells
from .water_wells import _number

FIRST_YEAR = "2014"       # frac water filings are thin before
WINDOW_YEARS = 3          # the operator and supplier tables: the last three years of filings
SHARE_KM, SHARE_DAYS = 5, 30   # two operators' jobs this close in place and time could have shared water
SHARE_MONTHS = 24         # sharing: jobs in the last two years
NEAR_KM = 10              # produced water "near" a completion
TOP = 40                  # rows in a list
EARTH_KM = 6371.0
BOE_PER_M3_LIQUID = 6.2898
BOE_PER_E3M3_GAS = 35.3147 / 6
REUSED, SALINE = "reused", "saline"
MOVES_MONTHS = 12
YEARS = (1, 3, 5)         # the window choices
SOURCE_KINDS = {"fresh": {"fresh_surface", "fresh", "municipal", "central"}, "ground": {"fresh_ground"},
                "saline": {"saline"}, "reused": {"reused", "wastewater"}}
FORMATION_MIN_WELLS = 10  # a formation offered as a filter needs this many frac wells

_cache, _lock = {}, threading.Lock()


# ── helpers ─────────────────────────────────────────────────────────────────────────────────────────────────────

def _km(lat, lon, lats, lons):
    """Straight-line km from one point to many."""
    lat, lon, lats, lons = np.radians(lat), np.radians(lon), np.radians(lats), np.radians(lons)
    a = np.sin((lats - lat) / 2) ** 2 + np.cos(lat) * np.cos(lats) * np.sin((lons - lon) / 2) ** 2
    return 2 * EARTH_KM * np.arcsin(np.sqrt(a))


def _weighted_median(values, weights):
    """The value half the weight lies below (None without any)."""
    keep = values.notna() & weights.notna() & (weights > 0)
    v, w = values[keep].to_numpy(dtype=float), weights[keep].to_numpy(dtype=float)
    if not len(v):
        return None
    order = np.argsort(v)
    cum = np.cumsum(w[order])
    return round(float(v[order][np.searchsorted(cum, cum[-1] / 2)]), 1)


def _pct(part, whole):
    if not whole:
        return None
    return round(part / whole * 100, 1)


def _share(part, whole):
    """A part of the whole as a fraction (0-1), for the bar lists."""
    if not whole:
        return None
    return round(part / whole, 4)


def _plain_name(name):
    """A company name to compare: upper case, letters and digits only ("Whitecap Resources Inc." = "WHITECAP
    RESOURCES INC")."""
    return "".join(ch for ch in str(name).upper() if ch.isalnum())


def _group_names(conn):
    """({BA code: its company group's name}, {plain legal name: the group's name}); codes outside every group named as
    the business associates list does. The second names a licensee filed by name only (AER frac disclosures)."""
    out = {}
    names = pd.read_sql(select(business_associates.c.ba_code, business_associates.c.legal_name), conn)
    for code, name in names.itertuples(index=False):
        if isinstance(name, str):
            out[code] = name
    summary = pd.read_sql(select(company_summary.c.group_name, company_summary.c.main_ba_code,
                                 company_summary.c.member_ba_codes), conn)
    for g in summary.itertuples():
        for code in str(g.member_ba_codes or g.main_ba_code).split("; "):
            out[code] = g.group_name
    by_name = {}
    for code, name in names.itertuples(index=False):
        if isinstance(name, str) and code in out:
            by_name.setdefault(_plain_name(name), out[code])
    for group in set(out.values()):
        by_name.setdefault(_plain_name(group), group)
    return out, by_name


def _key(conn):
    """What the page is built from: the conformed build, the water movements and the map cache's data."""
    stamps = conn.execute(select(loads.c.source, func.max(loads.c.loaded_at))
                          .where(loads.c.source.in_(["conformed", "petrinex_water_movements",
                                                     "petrinex_water_movements_sk", "aer_disposal_wells",
                                                     "bc_water_permits", "water_routes"]))
                          .group_by(loads.c.source)).all()
    return tuple(sorted(stamps)), map_data._data().get("key")


# ── the parts ───────────────────────────────────────────────────────────────────────────────────────────────────

JOB_GAP_DAYS = 30  # BC files a date per stage: a well's stages within this many days of the last are one job


def _bc_jobs(bc_fw):
    """BC's frac water per job: a well's stages grouped while each is within JOB_GAP_DAYS of the one before."""
    rows = bc_fw.assign(day=pd.to_datetime(bc_fw.date, errors="coerce")).dropna(subset=["day"])
    rows = rows.sort_values(["licence", "day"])
    gap = rows.day.diff().dt.days
    new_job = (rows.licence != rows.licence.shift()) | (gap > JOB_GAP_DAYS)
    rows = rows.assign(job=new_job.cumsum())
    return rows.groupby("job", as_index=False).agg(licence=("licence", "first"), date=("date", "min"),
                                                   water_m3=("water_m3", "sum"), operator_ba=("operator_ba", "first"))


def _jobs(conn, fw, names, by_name):
    """One row per frac job with a place: province, licence, date, operator (group), water_m3, lat, lon. AB from the
    AER disclosures (the job's start date and water; the operator is the filer of its water sources, else the
    licensee's group by name, else the licensee as filed); BC from frac_water (_bc_jobs)."""
    d = aer_frac_disclosures.c
    ab = pd.read_sql(select(d.licence_number, d.start_date, d.licensee, d.water_m3).where(d.water_m3 > 0), conn)
    ab_fw = fw[fw.province == "AB"].dropna(subset=["operator_ba"]).drop_duplicates("licence")
    filer = ab_fw.set_index("licence").operator_ba.map(names)
    ab = pd.DataFrame({"province": "AB", "licence": licence_key(ab.licence_number, "AB"), "date": ab.start_date,
                       "water_m3": ab.water_m3, "operator_filed": ab.licensee})
    named = ab.operator_filed.map(lambda n: by_name.get(_plain_name(n)))
    ab["operator"] = ab.licence.map(filer).fillna(named).fillna(ab.operator_filed)
    bc = _bc_jobs(fw[fw.province == "BC"])
    bc = pd.DataFrame({"province": "BC", "licence": bc.licence, "date": bc.date, "water_m3": bc.water_m3,
                       "operator": bc.operator_ba.map(names).fillna(bc.operator_ba)})
    jobs = pd.concat([ab.drop(columns="operator_filed"), bc], ignore_index=True)
    places = pd.read_sql(select(well_locations.c.province, well_locations.c.licence_number, well_locations.c.latitude,
                                well_locations.c.longitude), conn)
    places["licence"] = None
    for province in ("AB", "BC"):
        here = places.province == province
        places.loc[here, "licence"] = licence_key(places.loc[here, "licence_number"], province)
    places = places.dropna(subset=["licence", "latitude"]).drop_duplicates(["province", "licence"])
    jobs = jobs.merge(places[["province", "licence", "latitude", "longitude"]], on=["province", "licence"], how="left")
    jobs["date"] = pd.to_datetime(jobs.date, errors="coerce")
    return jobs.dropna(subset=["date"])


def _by_year(fw):
    """Each filing year from FIRST_YEAR: water, reused and saline shares, the water-weighted median haul (AB)."""
    fw = fw[fw.date.str[:4] >= FIRST_YEAR]
    out = []
    for year, g in fw.groupby(fw.date.str[:4]):
        total = float(g.water_m3.sum())
        if not total:
            continue
        out.append({"year": year, "water_m3": round(total),
                    "reused_pct": _pct(float(g.water_m3[g.kind == REUSED].sum()), total),
                    "saline_pct": _pct(float(g.water_m3[g.kind == SALINE].sum()), total),
                    "haul_km": _weighted_median(g.haul_km, g.water_m3)})
    return out


def _sources(fw, start):
    """The water by kind of source since `start`, largest first, with each kind's share."""
    recent = fw[fw.date >= start]
    total = float(recent.water_m3.sum())
    out = []
    for kind, m3 in recent.groupby("kind").water_m3.sum().sort_values(ascending=False).items():
        if m3 > 0:
            out.append({"kind": kind, "water_m3": round(float(m3)), "share": _share(float(m3), total)})
    return out


def _figures(fw, jobs, start):
    """The window's filings (from `start`): water, reused and saline shares, median haul (AB), jobs."""
    end = fw.date.max()
    year = fw[fw.date >= start]
    total = float(year.water_m3.sum())
    recent = jobs[jobs.date >= pd.Timestamp(start)]
    return {"start": start, "end": end, "water_m3": round(total), "jobs": int(len(recent)),
            "reused_pct": _pct(float(year.water_m3[year.kind == REUSED].sum()), total),
            "saline_pct": _pct(float(year.water_m3[year.kind == SALINE].sum()), total),
            "haul_km": _weighted_median(year.haul_km, year.water_m3)}


def _operators(fw, names, start):
    """Each company group's frac water since `start`: m³, reused and saline shares, median haul and m³·km (AB)."""
    recent = fw[fw.date >= start].assign(operator=lambda x: x.operator_ba.map(names).fillna(x.operator_ba))
    out = []
    for name, g in recent.dropna(subset=["operator"]).groupby("operator"):
        total = float(g.water_m3.sum())
        if not total:
            continue
        hauled = g.dropna(subset=["haul_km"])
        out.append({"name": name, "provinces": sorted(g.province.unique()), "water_m3": round(total),
                    "reused_pct": _pct(float(g.water_m3[g.kind == REUSED].sum()), total),
                    "saline_pct": _pct(float(g.water_m3[g.kind == SALINE].sum()), total),
                    "haul_km": _weighted_median(hauled.haul_km, hauled.water_m3),
                    "m3_km": _number((hauled.haul_km * hauled.water_m3).sum()) or None})
    out.sort(key=lambda r: -r["water_m3"])
    return out


def _suppliers(fw, names, start):
    """Named suppliers since `start` (AB files them) that supplied two or more company groups, largest first."""
    named = fw[(fw.date >= start) & fw.supplier.notna() & (fw.supplier.str.strip() != "")]
    named = named.assign(supplier=named.supplier.str.strip().str.upper(),
                         operator=named.operator_ba.map(names).fillna(named.operator_ba))
    out = []
    for supplier, g in named.groupby("supplier"):
        operators = sorted(g.operator.dropna().unique())
        out.append({"name": supplier, "water_m3": round(float(g.water_m3.sum())), "operators": len(operators),
                    "names": operators[:6], "haul_km": _weighted_median(g.haul_km, g.water_m3)})
    out = [r for r in out if r["operators"] >= 2]  # a supplier already shared between companies
    out.sort(key=lambda r: -r["water_m3"])
    return out[:TOP]


def _efficiency(conn, fw):
    """BC wells with 12 producing months: frac water per well against production, by first-production year, and the
    most common target formation's wells by quarter of water used (lowest first)."""
    m = pd.read_sql(select(bc_well_metrics.c.wa_num, bc_well_metrics.c.target_formation, bc_well_metrics.c.frac_stages,
                           bc_well_metrics.c.gas_12, bc_well_metrics.c.liquids_12, bc_well_metrics.c.water_12,
                           bc_well_metrics.c.first_prod_month)
                    .where(bc_well_metrics.c.gas_12.isnot(None) | bc_well_metrics.c.liquids_12.isnot(None)), conn)
    water = fw[fw.province == "BC"].groupby("licence").water_m3.sum()
    m["water_m3"] = licence_key(m.wa_num, "BC").map(water)
    m = m[m.water_m3 > 0].copy()
    if m.empty:
        return None
    m["boe_12"] = m.liquids_12.fillna(0) * BOE_PER_M3_LIQUID + m.gas_12.fillna(0) * BOE_PER_E3M3_GAS
    m["boe_per_m3"] = m.boe_12 / m.water_m3
    m["m3_per_stage"] = m.water_m3 / m.frac_stages.where(m.frac_stages > 0)
    m["back_pct"] = m.water_12 / m.water_m3 * 100
    m["year"] = m.first_prod_month.str[:4]
    by_year = []
    for year, g in m[m.year >= FIRST_YEAR].groupby("year"):
        by_year.append({"year": year, "wells": int(len(g)), "water_m3": _number(g.water_m3.median()),
                        "m3_per_stage": _number(g.m3_per_stage.median()), "boe_per_m3": _number(g.boe_per_m3.median(), 1),
                        "back_pct": _number(g.back_pct.median(), 1)})
    formation = m.target_formation.value_counts()
    quartiles = []
    top = None
    if len(formation):
        top = str(formation.index[0])
        wells = m[(m.target_formation == top) & (m.year >= str(int(m.year.max()) - 5))]
        if len(wells) >= 8:
            wells = wells.assign(q=pd.qcut(wells.water_m3.rank(method="first"), 4, labels=["Q1", "Q2", "Q3", "Q4"]))
            for q, g in wells.groupby("q", observed=True):
                quartiles.append({"quarter": str(q), "wells": int(len(g)), "water_m3": _number(g.water_m3.median()),
                                  "boe_12": _number(g.boe_12.median()), "boe_per_m3": _number(g.boe_per_m3.median(), 1),
                                  "back_pct": _number(g.back_pct.median(), 1)})
    name = top
    if top:
        name = conn.execute(select(bc_codes.c.description).where(bc_codes.c.table_id == "FORT", bc_codes.c.code == top)
                            ).scalar() or top
        name = str(name).title()
    return {"by_year": by_year, "formation": name, "quartiles": quartiles}


def _sharing(jobs, months=SHARE_MONTHS):
    """Jobs of different operators within SHARE_KM and SHARE_DAYS of each other in the last `months`: a summary and
    the pairs of operators, most water first."""
    end = jobs.date.max()
    recent = jobs[(jobs.date > end - pd.DateOffset(months=months)) & jobs.latitude.notna()]
    recent = recent.sort_values("date").reset_index(drop=True)
    lat, lon = recent.latitude.to_numpy(), recent.longitude.to_numpy()
    days = recent.date.to_numpy().astype("datetime64[D]").astype(np.int64)
    ops = recent.operator.to_numpy()
    paired = np.zeros(len(recent), bool)
    pairs = []
    for i in range(len(recent)):
        later = slice(i + 1, int(np.searchsorted(days, days[i] + SHARE_DAYS, side="right")))
        if later.start >= later.stop:
            continue
        km = _km(lat[i], lon[i], lat[later], lon[later])
        hit = np.flatnonzero((km <= SHARE_KM) & (ops[later] != ops[i]))
        for j in hit + later.start:
            paired[i] = paired[j] = True
            pairs.append((i, int(j), float(km[j - later.start])))
    # one row per pair of operators: their jobs that met, the closest two, the latest date, the water of those jobs
    by_pair = {}
    for i, j, km in pairs:
        a, b = sorted([str(ops[i]), str(ops[j])])
        key = (recent.province.iat[i], a, b)
        pair = by_pair.setdefault(key, {"jobs": set(), "km": km, "date": recent.date.iat[j]})
        pair["jobs"].update((i, j))
        pair["km"] = min(pair["km"], km)
        pair["date"] = max(pair["date"], recent.date.iat[j])
    water = recent.water_m3.to_numpy()
    rows = []
    for (province, a, b), pair in by_pair.items():
        jobs = sorted(pair["jobs"])
        rows.append({"province": province, "a": a, "b": b, "jobs": len(jobs), "km": round(pair["km"], 1),
                     "date": pair["date"].strftime("%Y-%m-%d"), "water_m3": round(float(water[jobs].sum()))})
    rows.sort(key=lambda r: -r["water_m3"])
    return {"jobs": int(len(recent)), "paired": int(paired.sum()), "paired_m3": round(float(recent.water_m3[paired].sum())),
            "pairs": len(rows), "rows": rows[:TOP], "km": SHARE_KM, "days": SHARE_DAYS, "months": months}


def _nearby(jobs):
    """Produced water within NEAR_KM of each job of the last 12 months (the map cache's last 12 months per well), per
    province: jobs, their water, the median nearby produced water and the jobs with more nearby than they used."""
    d = map_data._data()
    wells = d["wells"]
    rows = wells.prow.to_numpy()
    producing = rows >= 0
    water = np.zeros(len(wells))
    water[producing] = np.asarray(d["products"]["water_m3"])[rows[producing]][:, d["window"]].sum(axis=1)
    has = (water > 0) & wells.latitude.notna().to_numpy()
    order = np.argsort(wells.latitude.to_numpy()[has])  # by latitude: each job looks only at a narrow band
    lats = wells.latitude.to_numpy()[has][order]
    lons, volumes = wells.longitude.to_numpy()[has][order], water[has][order]
    band = NEAR_KM / 111.0  # degrees of latitude

    def near(a, b):
        lo, hi = np.searchsorted(lats, a - band), np.searchsorted(lats, a + band, side="right")
        return volumes[lo:hi][_km(a, b, lats[lo:hi], lons[lo:hi]) <= NEAR_KM].sum()
    end = jobs.date.max()
    recent = jobs[(jobs.date > end - pd.DateOffset(years=1)) & jobs.latitude.notna()]
    out = []
    for province, g in recent.groupby("province"):
        around = np.array([near(a, b) for a, b in zip(g.latitude, g.longitude)])
        if not len(around):
            continue
        out.append({"province": province, "jobs": int(len(g)), "water_m3": round(float(g.water_m3.sum())),
                    "nearby_median_m3": round(float(np.median(around))),
                    "covered_pct": _pct(int((around >= g.water_m3.to_numpy()).sum()), len(g))})
    produced = {}
    for province in sorted(wells.province.unique()):
        here = (wells.province.to_numpy()[producing]) == province
        produced[province] = round(float(water[producing][here].sum()))
    return {"km": NEAR_KM, "rows": out, "produced_12m": produced}


def _movement_rows(conn, month_end):
    """The last MOVES_MONTHS of water movements (empty before any update has kept them)."""
    if not month_end:
        return pd.DataFrame()
    start = (pd.Period(month_end, "M") - (MOVES_MONTHS - 1)).strftime("%Y-%m")
    hi = (pd.Period(month_end, "M") + 1).strftime("%Y-%m")
    return VS.read(conn, water_movements, ["production_month", "facility_id", "operator_ba_id", "activity_id",
                                            "product_id", "from_to_id", "from_to_type", "province", "volume"],
                   filters={"production_month": Range(start, hi)})


def _movements(rows, names):
    """Water delivered between facilities (Petrinex DISP rows: each move counted once, by its deliverer): by the
    receiving side's type, and the flows between different company groups, largest first."""
    if rows.empty:
        return None
    start, month_end = rows.production_month.min(), rows.production_month.max()
    operator_of = (rows.sort_values("production_month").drop_duplicates("facility_id", keep="last")
                   .set_index("facility_id").operator_ba_id)
    out = rows[rows.activity_id == "DISP"].copy()
    total = float(out.volume.sum())
    by_type = out.groupby(out.from_to_type.replace("", "hidden")).volume.sum().sort_values(ascending=False)
    out["to_ba"] = out.from_to_id.map(operator_of)
    out["from_name"] = out.operator_ba_id.map(names).fillna(out.operator_ba_id)
    out["to_name"] = out.to_ba.map(names).fillna(out.to_ba)
    cross = out[out.to_name.notna() & (out.to_name != out.from_name)]
    flows = cross.groupby(["from_name", "to_name"]).agg(m3=("volume", "sum"), facilities=("from_to_id", "nunique"),
                                                        type=("from_to_type", "first")).reset_index()
    flows = flows.sort_values("m3", ascending=False).head(TOP)
    received = rows[(rows.activity_id == "REC") & (rows.from_to_type == "WS")]
    sources = received.assign(name=received.operator_ba_id.map(names).fillna(received.operator_ba_id))
    sources = sources.groupby("name").volume.sum().sort_values(ascending=False).head(TOP)
    return {"start": start, "end": month_end, "delivered_m3": round(total),
            "cross_m3": round(float(cross.volume.sum())), "cross_pct": _pct(float(cross.volume.sum()), total),
            "by_type": [{"type": t, "m3": round(float(v)), "share": _share(float(v), total)} for t, v in by_type.items()],
            "flows": [{"from": r.from_name, "to": r.to_name, "m3": round(float(r.m3)), "facilities": int(r.facilities),
                       "type": r.type} for r in flows.itertuples()],
            "sources": [{"name": n, "m3": round(float(v))} for n, v in sources.items()]}


UWI = re.compile(r"^(\w{2})/(\d{2})-(\d{2})-(\d{3})-(\d{2})W(\d)/(\d)$")
CLASS = re.compile(r"\b(Ia|Ib|III|II)\b")  # Directive 051 classes in the list's "Scheme Sub Type"


def well_id_of(uwi):
    """An Alberta UWI ("00/05-02-022-07W4/0") as Petrinex's well ID ("ABWI100050202207W400"); None if not a UWI."""
    match = UWI.match(str(uwi or "").strip())
    if not match:
        return None
    le, lsd, sec, twp, rge, mer, event = match.groups()
    return f"ABWI1{le}{lsd}{sec}{twp}{rge}W{mer}0{event}"


def _group_of(name, by_name):
    return by_name.get(_plain_name(name)) or name


def _permits(permits, by_name, used, start, end):
    """BC short-term water use permits in force at any time from `start` to `end`, by company group: permits, approved
    m³, the BC frac water the group used in those months (`used`: {group: m³}) and its share of the approved."""
    live = permits[(permits.start_date <= end) & (permits.end_date >= start)]
    live = live.assign(name=live.proponent.map(lambda n: _group_of(n, by_name)))
    rows = []
    for name, g in live.dropna(subset=["name"]).groupby("name"):
        approved = float(g.total_m3.sum())
        row = {"name": name, "permits": int(len(g)), "approved_m3": round(approved), "used_m3": None, "used_pct": None,
               "source": str(g.source_type.mode().iat[0])}
        if used.get(name):
            row["used_m3"] = round(used[name])
            row["used_pct"] = _pct(used[name], approved)
        rows.append(row)
    rows.sort(key=lambda r: -r["approved_m3"])
    return {"start": start, "end": end, "permits": int(len(live)), "approved_m3": round(float(live.total_m3.sum())),
            "rows": rows[:TOP]}


def _disposal(wells, by_name, jobs):
    """Alberta's active disposal wells by holder (company group): production strings and their classes; and the
    median km from each Alberta job of the last 12 months to the nearest disposal well with a location."""
    named = wells.assign(name=wells.holder.map(lambda n: _group_of(n, by_name)))
    rows = []
    for name, g in named.dropna(subset=["name"]).groupby("name"):
        classes = g.sub_type.fillna("").map(lambda s: set(CLASS.findall(s)))
        rows.append({"name": name, "wells": int(len(g)),
                     "class_i": int(classes.map(lambda c: bool(c & {"Ia", "Ib"})).sum()),
                     "class_ii": int(classes.map(lambda c: "II" in c).sum()),
                     "class_iii": int(classes.map(lambda c: "III" in c).sum())})
    rows.sort(key=lambda r: -r["wells"])
    placed = wells.dropna(subset=["latitude", "longitude"])
    nearest = None
    if len(placed) and len(jobs):
        end = jobs.date.max()
        recent = jobs[(jobs.province == "AB") & (jobs.date > end - pd.DateOffset(years=1)) & jobs.latitude.notna()]
        lats, lons = placed.latitude.to_numpy(), placed.longitude.to_numpy()
        km = [float(_km(a, b, lats, lons).min()) for a, b in zip(recent.latitude, recent.longitude)]
        if km:
            nearest = round(float(np.median(km)), 1)
    return {"wells": int(len(wells)), "placed": int(len(placed)), "nearest_km": nearest, "rows": rows[:TOP * 2]}


def _disposal_wells(conn):
    """The active disposal wells with their surface location (UWI → Petrinex well ID → licence → well_locations)."""
    wells = pd.read_sql(select(ab_disposal_wells.c.uwi, ab_disposal_wells.c.holder, ab_disposal_wells.c.sub_type), conn)
    if wells.empty:
        return wells
    w = well_infrastructure.c
    ids = pd.read_sql(select(w.well_id, w.licence_number).where(w.province == "AB"), conn)
    licence = ids.dropna().set_index("well_id").licence_number
    wells["licence"] = licence_key(wells.uwi.map(well_id_of).map(licence), "AB")
    places = pd.read_sql(select(well_locations.c.licence_number, well_locations.c.latitude, well_locations.c.longitude)
                         .where(well_locations.c.province == "AB"), conn)
    places["licence"] = licence_key(places.licence_number, "AB")
    places = places.dropna(subset=["latitude"]).drop_duplicates("licence").set_index("licence")
    wells["latitude"] = wells.licence.map(places.latitude)
    wells["longitude"] = wells.licence.map(places.longitude)
    return wells


# ── the page ────────────────────────────────────────────────────────────────────────────────────────────────────

def _build(conn):
    fw = pd.read_sql(select(frac_water), conn)
    names, by_name = _group_names(conn)
    jobs = _jobs(conn, fw, names, by_name)
    month_end = conn.execute(select(func.max(loads.c.unit))
                             .where(loads.c.source.in_(["petrinex_water_movements", "petrinex_water_movements_sk"]))
                             ).scalar()
    return {"fw": fw, "names": names, "by_name": by_name, "jobs": jobs, "efficiency": _efficiency(conn, fw),
            "moves": _movement_rows(conn, month_end), "disposal": _disposal_wells(conn),
            "permits": pd.read_sql(select(bc_water_permits), conn), "wells": water_wells.well_frame(conn, names),
            "balance": water_balance.frame(conn, fw), "public": _public_groups(), "pages": {}}


def _public_groups():
    """The company groups Snapshot lists as public (none when that list can't be read)."""
    from .snapshot_page import _public_names
    try:
        return _public_names()
    except Exception as e:  # no list yet: no Type filter
        print(f"[water] Public companies left out: {e}")
        return set()


def _parts(fw, jobs, names, start):
    if fw.empty:
        return None
    out = {"by_year": _by_year(fw), "sources": _sources(fw, start), "figures": _figures(fw, jobs, start),
           "window_start": start,
           "operators": _operators(fw, names, start)[:TOP * 2], "suppliers": _suppliers(fw, names, start)}
    if not (fw.kind == REUSED).any():  # BC files no reused water: no share rather than 0%
        for row in [out["figures"], *out["by_year"], *out["operators"]]:
            row["reused_pct"] = None
    return out


def water(province=None, operator=None, years=WINDOW_YEARS, formation=None, source=None, kind=None):
    """The page's data for one province, or every province when None, one company group's view when named, narrowed
    by the filters (see the module's notes); each answer kept with the build."""
    if years not in YEARS:
        years = WINDOW_YEARS
    if source not in SOURCE_KINDS:
        source = None
    if kind not in ("public", "private"):
        kind = None
    ask = (province, operator, years, formation, source, kind)
    engine = map_data.get_engine()
    with engine.connect() as conn:
        key = _key(conn)
        with _lock:
            if _cache.get("key") != key:
                _cache.clear()
                _cache.update(key=key, built=_build(conn))
            built = _cache["built"]
    with _lock:
        page = built["pages"].get(ask)
    if page is None:
        page = _page(built, *ask)
        with _lock:
            built["pages"][ask] = page
    return page


def _options(fw, wells, public):
    """What the filters offer for the province (decided on the whole history): formations with FORMATION_MIN_WELLS
    frac wells or more, A-Z; the source groups filed; whether any company group is listed."""
    formations = []
    if len(wells):
        counts = wells.formation.dropna().value_counts()
        formations = sorted(str(f) for f, n in counts.items() if n >= FORMATION_MIN_WELLS)
    sources = [key for key, kinds in SOURCE_KINDS.items() if fw.kind.isin(kinds).any()]
    return {"years": list(YEARS), "formations": formations, "sources": sources, "listed": bool(public)}


def _keys(frame):
    return frame.province.astype(str) + "|" + frame.licence.astype(str)


def _narrow(built, fw, jobs, wells, formation, source, kind):
    """The frac water, jobs and wells narrowed by formation (the wells'), source (the water's kind; the jobs and wells
    that drew any of it) and kind (public / private company groups)."""
    if formation and len(wells):
        keep = set(_keys(wells[wells.formation == formation]))
        fw, jobs, wells = fw[_keys(fw).isin(keep)], jobs[_keys(jobs).isin(keep)], wells[_keys(wells).isin(keep)]
    if source:
        fw = fw[fw.kind.isin(SOURCE_KINDS[source])]
        keep = set(_keys(fw))
        jobs, wells = jobs[_keys(jobs).isin(keep)], wells[_keys(wells).isin(keep)]
    if kind:
        public = built["public"]
        names = fw.operator_ba.map(built["names"]).fillna(fw.operator_ba)
        listed = {"fw": names.isin(public), "jobs": jobs.operator.isin(public), "wells": wells.operator.isin(public)}
        if kind == "private":
            listed = {k: ~v for k, v in listed.items()}
        fw, jobs = fw[listed["fw"]], jobs[listed["jobs"]]
        if len(wells):
            wells = wells[listed["wells"]]
    return fw, jobs, wells


def _page(built, province, operator=None, years=WINDOW_YEARS, formation=None, source=None, kind=None):
    fw, jobs, moves, wells = built["fw"], built["jobs"], built["moves"], built["wells"]
    provinces = set(fw.province.dropna().unique())
    if len(moves):
        provinces |= set(moves.province.unique())
    provinces = sorted(provinces)
    end = fw.date.max()
    start = None
    end_year = None
    if isinstance(end, str):
        start = f"{int(end[:4]) - years + 1}-01-01"
        end_year = end[:4]
    if province:
        fw = fw[fw.province == province]
        jobs = jobs[jobs.province == province]
        if len(moves):
            moves = moves[moves.province == province]
        if len(wells):
            wells = wells[wells.province == province]
    options = _options(fw, wells, built["public"])
    fw, jobs, wells = _narrow(built, fw, jobs, wells, formation, source, kind)
    out = {"provinces": provinces, "province": province, "options": options, "years": years, "by_year": [],
           "sources": [], "figures": None, "operators": [], "suppliers": [], "efficiency": None, "sharing": None,
           "nearby": None, "movements": None, "permits": None, "disposal": None, "ranking": [], "wells": [],
           "operator": None, "operator_years": [], "balance": None}
    parts = None
    if start:
        parts = _parts(fw, jobs, built["names"], start)
    if parts:
        out.update(parts)
    if province in (None, "BC") and not (formation or source or kind):
        out["efficiency"] = built["efficiency"]
    if len(jobs):
        out["sharing"] = _sharing(jobs, years * 12)
        out["nearby"] = _nearby(jobs)
    out["movements"] = _movements(moves, built["names"])
    out["balance"] = water_balance.summary(built["balance"], province, years)
    if province in (None, "BC") and len(built["permits"]) and out["figures"]:
        bc = fw[(fw.province == "BC") & (fw.date >= out["figures"]["start"])]
        groups = bc.operator_ba.map(built["names"]).fillna(bc.operator_ba)
        used = bc.water_m3.groupby(groups).sum().to_dict()
        out["permits"] = _permits(built["permits"], built["by_name"], used, out["figures"]["start"], out["figures"]["end"])
    if province in (None, "AB") and len(built["disposal"]):
        out["disposal"] = _disposal(built["disposal"], built["by_name"], jobs)
    if len(wells):
        out["ranking"] = water_wells.operators(wells, years, end_year)
        out["wells"] = water_wells.wells(wells, operator, years, end_year)
        if operator:
            out["operator"] = water_wells.operator(wells, operator, out["ranking"], years, end_year)
    if operator and len(fw):
        mine = fw.operator_ba.map(built["names"]).fillna(fw.operator_ba) == operator
        out["operator_years"] = _by_year(fw[mine])
    return out
