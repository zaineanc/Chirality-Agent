"""The Water page's Balance tab (the Montney playbook's use case 2, docs/projects/jip/README.md): how much water is used,
produced, disposed and injected, by area and month, how much produced water could be reused, and what it might save.

Areas are Atlas's own (Operators page): the Petrinex field (Alberta, BC) or pool (Saskatchewan) a well is in; a facility's
area is the one most of its linked wells are in (step5_monthly.monthly._facility_areas). Wells without one count under
"No area". Each part, per area and month (observed):
- demand: frac water filed (conformed frac_water), by the job's month; reused = its reused / wastewater share;
- produced: produced water per well (the map cache's monthly matrix, since 2022-01);
- disposal / injected: water injected at Petrinex injection facilities (AB, SK), disposal = a facility whose subtype says
  DISPOSAL, injected = the others (enhanced recovery); BC: BCER's water disposal and water injection per well.
Derived: remainder = produced - disposal - injected (water the filings don't place: trucked out, reused, stored, or the
reverse when negative); reuse potential = the smaller of demand and produced in the same area and window; extra = that
less what is already reused. Assumed (placeholders, playbook): $/m³ disposal 10, fresh 1, treatment 6; blended disposal
15-25. Savings per m³ reused = disposal + fresh - treatment. Areas only: no operator is named or ranked."""
import numpy as np
import pandas as pd

PARTS = ("demand", "reused", "produced", "disposal", "injected")
REUSED_KINDS = {"reused", "wastewater"}
NO_AREA = "No area"
PRICES = {"disposal": 10.0, "fresh": 1.0, "treatment": 6.0}   # $/m³, Assumed (playbook placeholders)
BLENDED_DISPOSAL = (15.0, 25.0)                              # $/m³, Assumed
TOP_AREAS = 40
WATER_PRODUCTS = ["WATER", "FSHWTR", "BRKWTR"]
COLUMNS = ["province", "area", "month", "part", "m3"]


def area_names(province, field, pool):
    """Each well's area: its field (AB, BC) or pool (SK), title case; NO_AREA when it has none."""
    out = []
    for p, f, o in zip(province, field, pool):
        name = f
        if p == "SK":
            name = o
        if not isinstance(name, str) or not name.strip() or name.strip() in ("UNDEFINED", "***"):
            out.append(NO_AREA)
        else:
            out.append(name.strip().title())
    return pd.Series(out, dtype=object)


def _empty():
    return pd.DataFrame(columns=COLUMNS)


def demand(fw, area_of):
    """Frac water by area and month: every filed m³ as demand, the reused kinds also as reused. `area_of` = {(province,
    licence key): area}."""
    if fw.empty:
        return _empty()
    rows = fw.dropna(subset=["date", "water_m3"])
    keys = list(zip(rows.province, rows.licence))
    base = pd.DataFrame({"province": rows.province.values, "area": [area_of.get(k, NO_AREA) for k in keys],
                         "month": rows.date.str[:7].values, "m3": rows.water_m3.astype(float).values})
    used = base.assign(part="demand")
    reused = base[rows.kind.isin(REUSED_KINDS).values].assign(part="reused")
    both = pd.concat([used, reused], ignore_index=True)
    return both.groupby(["province", "area", "month", "part"], as_index=False).m3.sum()[COLUMNS]


def produced(provinces, areas, prow, water, months):
    """Produced water by area and month from the map cache: `water` = its water matrix (producing wells × months),
    `prow` each map well's row in it (-1: none)."""
    has = prow >= 0
    if not has.any() or not len(months):
        return _empty()
    block = np.asarray(water[prow[has]], dtype=float)
    table = pd.DataFrame(block, columns=pd.Index(list(months), name="month"))
    table["province"] = np.asarray(provinces, dtype=object)[has]
    table["area"] = np.asarray(areas, dtype=object)[has]
    sums = table.groupby(["province", "area"]).sum()
    out = sums.stack().rename("m3").reset_index()
    out = out[out.m3 > 0].assign(part="produced")
    return out[COLUMNS]


def facility_sinks(volumes, subtypes, facility_area):
    """Water injected at injection facilities (type IF) by area and month: disposal where the facility's subtype says
    DISPOSAL, injected otherwise. `volumes` = facility_volumes rows (INJ, water products), `subtypes` = {facility ID:
    (type, subtype description)}, `facility_area` = {facility ID: area}."""
    if volumes.empty:
        return _empty()
    kinds = []
    for facility in volumes.facility_id:
        kind, subtype = subtypes.get(facility, (None, None))
        if kind != "IF":
            kinds.append(None)
        elif "DISPOSAL" in str(subtype or "").upper():
            kinds.append("disposal")
        else:
            kinds.append("injected")
    rows = pd.DataFrame({"province": volumes.province.values,
                         "area": [facility_area.get(f, NO_AREA) for f in volumes.facility_id],
                         "month": volumes.production_month.values, "part": kinds,
                         "m3": volumes.volume.astype(float).values}).dropna(subset=["part"])
    return rows.groupby(["province", "area", "month", "part"], as_index=False).m3.sum()[COLUMNS]


def bc_sinks(injection, area_of):
    """BCER water disposal and injection per well by area and month. `area_of` = {("BC", WA key): area}."""
    rows = injection[injection.kind.isin(["water_disposal", "water_injection"])]
    if rows.empty:
        return _empty()
    part = rows.kind.map({"water_disposal": "disposal", "water_injection": "injected"})
    out = pd.DataFrame({"province": "BC", "area": [area_of.get(("BC", k), NO_AREA) for k in rows.licence],
                        "month": rows.month.values, "part": part.values, "m3": rows.volume.astype(float).values})
    return out.groupby(["province", "area", "month", "part"], as_index=False).m3.sum()[COLUMNS]


def _window(frame, years):
    """(start, end) months: `years` × 12 months ending at the last month with produced water (production ends first)."""
    have = frame[frame.part == "produced"].month
    if have.empty:
        have = frame.month
    if have.empty:
        return None, None
    end = have.max()
    start = (pd.Period(end, "M") - (years * 12 - 1)).strftime("%Y-%m")
    return max(start, frame.month.min()), end


def _round(value):
    return int(round(float(value)))


def summary(frame, province=None, years=3):
    """The Balance tab: {start, end, years_covered, totals, monthly, areas, prices} for a province (every one when
    None) over the window; None when there's nothing to balance."""
    files_reused = set(frame[frame.part == "reused"].province)  # BC files no reused water: unknown there, not 0
    if province:
        frame = frame[frame.province == province]
    if frame.empty:
        return None
    start, end = _window(frame, years)
    frame = frame[(frame.month >= start) & (frame.month <= end)]
    if frame.empty:
        return None
    months = len(pd.period_range(start, end, freq="M"))
    per_year = 12 / months
    wide = frame.pivot_table(index=["province", "area"], columns="part", values="m3", aggfunc="sum").reindex(
        columns=list(PARTS)).fillna(0.0)
    wide["remainder"] = wide.produced - wide.disposal - wide.injected
    wide["potential"] = np.minimum(wide.demand, wide.produced)
    wide.loc[wide.index.get_level_values("area") == NO_AREA, "potential"] = 0.0  # not one place: nothing to pair
    wide["extra"] = (wide.potential - wide.reused).clip(lower=0)
    net_low = PRICES["disposal"] + PRICES["fresh"] - PRICES["treatment"]
    net_high = BLENDED_DISPOSAL[1] + PRICES["fresh"] - PRICES["treatment"]
    wide = wide.sort_values(["extra", "produced"], ascending=False)
    areas = []
    for (prov, area), r in wide.head(TOP_AREAS).iterrows():
        row = {"province": prov, "area": area}
        for name in (*PARTS, "remainder", "potential", "extra"):
            row[name] = _round(r[name] * per_year)
        row["surplus"] = _round((r.produced - r.demand) * per_year)
        if prov not in files_reused:
            row["reused"] = None
        areas.append(row)
    totals = {name: _round(wide[name].sum() * per_year) for name in (*PARTS, "remainder", "potential", "extra")}
    totals["savings_low"] = _round(wide.extra.sum() * per_year * net_low)
    totals["savings_high"] = _round(wide.extra.sum() * per_year * net_high)
    if not files_reused & set(wide.index.get_level_values("province")):
        totals["reused"] = None
    by_month = frame.pivot_table(index="month", columns="part", values="m3", aggfunc="sum").reindex(
        columns=list(PARTS)).fillna(0.0)
    by_month = by_month.reindex(pd.period_range(start, end, freq="M").strftime("%Y-%m"), fill_value=0.0)
    monthly = [{"month": m, **{p: _round(r[p]) for p in ("demand", "produced", "disposal", "injected")}}
               for m, r in by_month.iterrows()]
    prices = {**PRICES, "blended_low": BLENDED_DISPOSAL[0], "blended_high": BLENDED_DISPOSAL[1],
              "net_low": net_low, "net_high": net_high,
              "net_blended_low": BLENDED_DISPOSAL[0] + PRICES["fresh"] - PRICES["treatment"]}
    return {"start": start, "end": end, "months": months, "totals": totals,
            "reused_unknown": sorted(set(wide.index.get_level_values("province")) - files_reused), "monthly": monthly, "areas": areas,
            "area_count": int(len(wide)), "prices": prices}


def frame(conn, fw):
    """Every part by province, area and month from the stored data (the Water page's build)."""
    from sqlalchemy import select
    from ...core.provinces import licence_key
    from ...db import bc_well_injection, facility_volumes, volume_facilities
    from ...db import volume_store as VS
    from ...pipeline.step5_monthly.monthly import _facility_areas
    from . import map_data
    d = map_data._data()
    wells = d["wells"]
    provinces = wells.province.astype(str).values
    areas = area_names(provinces, wells.field.astype(object), wells.pool_name.astype(object)).values
    licences = pd.Series(index=wells.index, dtype=object)
    for p in ("AB", "BC", "SK"):
        here = provinces == p
        licences[here] = licence_key(wells.licence_number[here], p).astype(object)
    area_of = dict(zip(zip(provinces, licences), areas))
    parts = [demand(fw, area_of)]
    water = d.get("products", {}).get("water_m3")
    if water is not None:
        parts.append(produced(provinces, areas, wells.prow.to_numpy(), water, d["months"]))
    volumes = VS.read(conn, facility_volumes, ["production_month", "facility_id", "activity_id", "product_id", "volume",
                                               "province"], filters={"activity_id": "INJ", "product_id": WATER_PRODUCTS})
    vf = pd.read_sql(select(volume_facilities.c.facility_id, volume_facilities.c.facility_type,
                            volume_facilities.c.subtype_desc), conn)
    subtypes = {f: (t, s) for f, t, s in zip(vf.facility_id, vf.facility_type, vf.subtype_desc)}
    parts.append(facility_sinks(volumes, subtypes, _facility_areas(conn)))
    inj = pd.read_sql(select(bc_well_injection.c.wa_num, bc_well_injection.c.month, bc_well_injection.c.kind,
                             bc_well_injection.c.volume), conn)
    inj["licence"] = licence_key(inj.wa_num, "BC")
    parts.append(bc_sinks(inj, area_of))
    filled = [p for p in parts if len(p)]
    if not filled:
        return _empty()
    return pd.concat(filled, ignore_index=True)
