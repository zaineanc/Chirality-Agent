# The report's Petrinex evidence sections: BA rows, facilities, volumes, flaring and venting, acquisitions
# (facility operator history) and wells (well infrastructure).
import pandas as pd
import re
from collections import Counter
from sqlalchemy import select
from ...db import facility_transfers, get_engine, petrinex_ba, petrinex_facilities, well_infrastructure
from ...pipeline.step1_sources.petrinex_reference import BA_TITLE, FACILITY_TITLE, report_url
from ...pipeline.step1_sources.petrinex_volumes import CITATION_URL, operator_volumes
from ...pipeline.step1_sources.petrinex_files import SITE as PETRINEX_DATA_SITE
from ...core.provinces import code_province
from ...pipeline.step4_summaries.operator_summary import ABANDONED_MODES, THERMAL_TYPES, injection_wells, producing_wells
from .common import (BBL_PER_M3, BOE_PER_10E3M3_GAS, EMISSION_METRICS, MCF_PER_10E3M3, MIN_VOLUME_FOR_CHANGE,
                     PROVINCE_NAMES, VOLUME_METRICS, WATER_TYPES, _citation, _counts, _fmt, _month_offset,
                     _month_offset_str, _rows_containing, _silver_loaded, _span, _window)


BCER_PRODUCTION_SOURCE = "BC Energy Regulator production data [BCOGC-42126], wells [BCOGC-41984]"
BCER_SITE = "https://www.bcogc.ca/data-centre/"  # BC Energy Regulator Data Centre: production [BCOGC-42126], wells [BCOGC-41984]
FACILITY_ROWS = 12  # sample rows shown per operator; the counts cover all of them


MIN_GAS_FOR_CHANGE = 1_000  # 10³m³; below this, % changes in flaring or venting are noise


def _year_label(year, month_count):
    """A calendar year's row label: the year alone, or marked partial when fewer than 12 months are stored."""
    if month_count == 12:
        return year
    return f"{year} ({month_count} months, partial)"


def _flare_vent_share(flared_vented, gas):
    """Flared + vented gas as a share of the gas produced; a note instead when no gas was produced."""
    if not gas:
        return "n/a (no gas produced)"
    return f"{flared_vented / gas:.1%}"


def _ba_evidence(ba_codes, term, retrieved):
    """The BA list rows of these codes (the operator's company group), each cited by its BA code: [BA-A5D4].
    Looked up by exact code (a text search for "0026" would also find it inside other rows' phone numbers); only
    when no code is known, every row naming the operator."""
    if ba_codes:
        with get_engine().connect() as conn:
            rows = [dict(r._mapping) for r in conn.execute(select(petrinex_ba).where(petrinex_ba.c.ba_code.in_(sorted(ba_codes)))
                                                           .order_by(petrinex_ba.c.position))]
        rows = list({r["row_text"]: r for r in rows}.values())  # the list repeats a few rows at page breaks
        needle = ", ".join(sorted(ba_codes))
    else:
        needle = term
        rows = _rows_containing(petrinex_ba, needle)
    if not rows:
        return f'BA identifier rows: none contain "{needle}".', {}
    sources, lines = {}, []
    for row in rows:
        source_id, info = _citation(f"BA-{row['ba_code']}", BA_TITLE, row["page"], retrieved)
        sources[source_id] = info
        lines.append(f"[{source_id}] {row['row_text'][len(row['ba_code']) + 1:]}")  # the code is in the ID
    return "BA identifier rows:\n" + "\n".join(lines), sources


def _facility_evidence(ba_codes, number, retrieved):
    """Facility counts over every facility these BA codes operate (the Facility ID list's operator code, as in the
    operator summary), plus sample rows cited by facility code."""
    rows = []
    with get_engine().connect() as conn:
        if ba_codes:
            rows = [dict(r._mapping) for r in conn.execute(
                select(petrinex_facilities).where(petrinex_facilities.c.operator_ba.in_(sorted(ba_codes)))
                .order_by(petrinex_facilities.c.position))]
    codes = ", ".join(sorted(ba_codes))
    if not rows:
        return f"Facility rows: no facility is operated by BA code(s) {codes or '(none found)'}.", {}

    count_id = f"FACILITY-COUNT-{number}"
    sources = {count_id: {"source": f"{FACILITY_TITLE}, all facilities operated by BA code(s) {codes}",
                          "url": report_url(FACILITY_TITLE), "retrieved_at": retrieved}}
    by_code = Counter(r["operator_ba"] for r in rows)
    counts = (f"Facility counts [{count_id}], totals computed from all {len(rows):,} facilities operated by "
              f"BA code(s) {codes}:\n")
    if len(by_code) > 1:  # a company group: each code's count
        counts += f"By operator code: {_counts(by_code)}\n"
    counts += (
        f"By type: {_counts(Counter(r['facility_type'] for r in rows))}\n"
        f"By status: {_counts(Counter(r['status'] for r in rows))}\n"
        f"ACTIVE facilities by type (the live footprint): "
        f"{_counts(Counter(r['facility_type'] for r in rows if r['status'] == 'ACTIVE'))}\n"
        f"Water handling (IF/WS) by status: "
        f"{_counts(Counter(r['status'] for r in rows if r['facility_type'] in WATER_TYPES))}"
    )

    # Water-handling facilities first, then active ones
    sample = sorted(rows, key=lambda r: (r["facility_type"] not in WATER_TYPES, r["status"] != "ACTIVE"))[:FACILITY_ROWS]
    lines = []
    for row in sample:
        source_id, info = _citation(f"FAC-{row['facility_code']}", FACILITY_TITLE, row["page"], retrieved)
        sources[source_id] = info
        lines.append(f"[{source_id}] {row['row_text'][len(row['facility_code']) + 1:]}")  # the code is in the ID
    return f"{counts}\n\nSample facility rows (water handling first, then active):\n" + "\n".join(lines), sources


def _volume_evidence(stored, operator_names, ba_codes, operator, term, number):
    """Yearly production and water totals, the latest month's rates and the change vs. a year earlier.
    `stored` is the Petrinex volumetric load record: {month: {"downloaded_at", ...}}."""
    if not stored:
        return "Production and water volumes: not downloaded yet (run 'Update data sources').", {}

    df = pd.DataFrame()
    if ba_codes:
        df = operator_volumes(ba_codes, {activity for _, activity, _ in VOLUME_METRICS})
    if df.empty:
        return f'Production and water volumes: no Petrinex volumetric rows for "{operator["ba_code"] or term}".', {}

    months = sorted(stored)
    monthly = pd.DataFrame(index=months)
    for label, activity, products in VOLUME_METRICS:
        rows = df[(df["activity_id"] == activity) & df["product_id"].isin(products)]
        monthly[label] = rows.groupby("production_month")["volume"].sum()
    monthly = monthly.fillna(0)
    monthly = monthly.loc[:, (monthly != 0).any()]  # drop metrics this operator never reports
    if monthly.empty:
        return f'Production and water volumes: no production or injection reported for "{term}".', {}

    count_id = f"VOLUMES-{number}"
    names = ", ".join(f"{ba} {operator_names[ba]}" for ba in sorted(ba_codes) if ba in operator_names)
    retrieved = max(entry["downloaded_at"] for entry in stored.values())[:10]
    sources = {count_id: {"source": f"Petrinex volumetric data, {names}, {months[0]} to {months[-1]}",
                          "url": CITATION_URL, "retrieved_at": retrieved}}
    bc_id = f"BCER-{number}"
    if any(code_province(c) == "BC" for c in ba_codes):  # BC volumes come from the regulator, not Petrinex
        sources[bc_id] = {"source": BCER_PRODUCTION_SOURCE, "url": BCER_SITE,
                          "retrieved_at": _silver_loaded("bcer").get("loaded_at", retrieved)[:10]}

    def water_oil(totals):
        if totals.get("Oil m³", 0) and "Water produced m³" in totals:
            return f"{totals['Water produced m³'] / totals['Oil m³']:.1f}"
        return "n/a"

    years = monthly.groupby(monthly.index.str[:4])
    lines = ["Period | " + " | ".join(monthly.columns) + " | Water/oil ratio"]
    for year, table in years:
        totals = table.sum()
        label = _year_label(year, len(table))
        lines.append(f"{label} | " + " | ".join(_fmt(v) for v in totals) + f" | {water_oil(totals)}")
    # The last 12 stored months: the current picture, and what the operator summary uses
    last12 = monthly.loc[_window(months, months[-1], 12)]
    t12 = last12.sum()
    lines.append(f"Last 12 months ({_span(last12.index)}) | " + " | ".join(_fmt(v) for v in t12)
                 + f" | {water_oil(t12)}")
    days12 = sum(pd.Period(m).days_in_month for m in last12.index)
    liquids12 = t12.get("Oil m³", 0) + t12.get("Condensate m³", 0)
    boe12 = liquids12 * BBL_PER_M3 + t12.get("Gas 10³m³", 0) * BOE_PER_10E3M3_GAS
    ratios = []
    if boe12:
        ratios.append(f"~{_fmt(boe12 / days12)} boe/d")
    if t12.get("Steam injected m³", 0) and t12.get("Oil m³", 0):
        ratios.append(f"steam-oil ratio {t12['Steam injected m³'] / t12['Oil m³']:.1f} (steam injected ÷ all oil "
                      f"produced by these codes; a project's own SOR uses only its thermal oil)")
    if t12.get("Gas 10³m³", 0) and "Water produced m³" in t12:
        ratios.append(f"water/gas ratio {t12['Water produced m³'] / t12['Gas 10³m³']:.2f} m³ per 10³m³ gas")
    prior12 = monthly.loc[_window(months, _month_offset_str(months[-1], 12), 12)]
    if len(prior12) == 12 and len(last12) == 12:
        parts = [f"{label} {(t12[label] / prior12[label].sum() - 1):+.0%}"
                 for label in monthly.columns if prior12[label].sum() >= MIN_VOLUME_FOR_CHANGE]
        if parts:
            ratios.append(f"vs. the 12 months before ({prior12.index[0]} to {prior12.index[-1]}): " + ", ".join(parts))
    lines.append("Last 12 months: " + "; ".join(ratios))
    if "province" in df and df["province"].nunique() > 1:  # the company reports in both provinces: show the split
        recent = df[df["production_month"].isin(set(last12.index)) & (df["activity_id"] == "PROD")]
        split = []
        for province in [p for p in PROVINCE_NAMES if p in set(recent["province"])]:  # Alberta, Saskatchewan, BC
            part = recent[recent["province"] == province]
            liquids = part[part["product_id"].isin(["OIL", "COND"])]["volume"].sum() * BBL_PER_M3
            boe = liquids + part[part["product_id"] == "GAS"]["volume"].sum() * BOE_PER_10E3M3_GAS
            if boe > 0:
                cite = ""
                if province == "BC":  # BC volumes come from the regulator
                    cite = f" [{bc_id}]"
                split.append(f"{PROVINCE_NAMES.get(province, province)} ~{_fmt(boe / days12)} boe/d "
                             f"({boe / boe12:.0%} of the total, liquids {liquids / boe:.0%}){cite}")
        if split:
            lines.append("By province, last 12 months: " + "; ".join(split))
    elif bc_id in sources and set(df["province"]) == {"BC"}:
        lines.append(f"All of these volumes are British Columbia's [{bc_id}].")

    latest, days = months[-1], pd.Period(months[-1]).days_in_month
    now = monthly.loc[latest]
    oil = now.get("Oil m³", 0) + now.get("Condensate m³", 0)
    gas = now.get("Gas 10³m³", 0)
    boe = oil * BBL_PER_M3 + gas * BOE_PER_10E3M3_GAS
    rates = [f"oil + condensate {_fmt(oil / days)} m³/d (~{_fmt(oil / days * BBL_PER_M3)} bbl/d)",
             f"gas {_fmt(gas / days)} 10³m³/d (~{_fmt(gas / days * MCF_PER_10E3M3 / 1000)} MMcf/d)"]
    if boe:
        rates.append(f"liquids share {oil * BBL_PER_M3 / boe:.0%} of production (boe basis)")

    # Same months of the latest year vs. the year before, so a partial year compares fairly
    this_year = monthly[monthly.index.str[:4] == latest[:4]]
    last_year = monthly.loc[[m for m in (f"{int(latest[:4]) - 1}{m[4:]}" for m in this_year.index) if m in monthly.index]]
    change = ""
    if len(last_year) == len(this_year):
        parts = [f"{label} {(this_year[label].sum() / last_year[label].sum() - 1):+.0%}"
                 for label in monthly.columns if last_year[label].sum() >= MIN_VOLUME_FOR_CHANGE]
        first_month, last_month = (pd.Period(m).strftime("%b") for m in (this_year.index[0], latest))
        change = (f"\n{latest[:4]} {first_month}–{last_month} vs. same months of "
                  f"{int(latest[:4]) - 1}: " + ", ".join(parts))

    text = (f"Production and water volumes [{count_id}] for {names}:\n" + "\n".join(lines) +
            f"\nLatest month ({latest}): " + "; ".join(rates) + change)
    return text, sources


def _emissions_evidence(stored, operator_names, ba_codes, number):
    """Flared, vented and fuel gas by year, the share of produced gas flared or vented, and the change vs. the
    same months a year earlier. `stored` is the Petrinex volumetric load record."""
    if not stored or not ba_codes:
        return "", {}  # the production section already says the volumes are missing

    df = operator_volumes(ba_codes, {activity for _, activity, _ in EMISSION_METRICS} | {"PROD"})
    months = sorted(stored)
    monthly = pd.DataFrame(index=months)
    for label, activity, products in EMISSION_METRICS:
        rows = df[(df["activity_id"] == activity) & df["product_id"].isin(products)]
        monthly[label] = rows.groupby("production_month")["volume"].sum()
    produced = df[(df["activity_id"] == "PROD") & (df["product_id"] == "GAS")].groupby("production_month")["volume"].sum()
    monthly = monthly.fillna(0)
    if not monthly.to_numpy().any():
        return "Flaring and venting: none reported to Petrinex.", {}

    count_id = f"EMISSIONS-{number}"
    names = ", ".join(f"{ba} {operator_names[ba]}" for ba in sorted(ba_codes) if ba in operator_names)
    retrieved = max(entry["downloaded_at"] for entry in stored.values())[:10]
    sources = {count_id: {"source": f"Petrinex volumetric data (flaring, venting, fuel), {names}, "
                                    f"{months[0]} to {months[-1]}",
                          "url": CITATION_URL, "retrieved_at": retrieved}}

    flared, vented = monthly["Flared gas 10³m³"], monthly["Vented gas 10³m³"]
    lines = ["Year | " + " | ".join(monthly.columns) + " | Flared + vented share of gas produced"]
    for year in sorted({m[:4] for m in months}):
        in_year = [m for m in months if m.startswith(year)]
        totals = monthly.loc[in_year].sum()
        gas = produced.reindex(in_year).fillna(0).sum()
        share = _flare_vent_share(flared[in_year].sum() + vented[in_year].sum(), gas)
        label = _year_label(year, len(in_year))
        lines.append(f"{label} | " + " | ".join(_fmt(v) for v in totals) + f" | {share}")
    last12 = _window(months, months[-1], 12)
    gas12 = produced.reindex(last12).fillna(0).sum()
    share12 = _flare_vent_share(flared[last12].sum() + vented[last12].sum(), gas12)
    lines.append(f"Last 12 months ({_span(last12)}) | "
                 + " | ".join(_fmt(v) for v in monthly.loc[last12].sum()) + f" | {share12}")

    # Same months of the latest year vs. the year before, so a partial year compares fairly
    latest = months[-1]
    this_year = [m for m in months if m[:4] == latest[:4]]
    last_year = [f"{int(latest[:4]) - 1}{m[4:]}" for m in this_year]
    change = ""
    if all(m in monthly.index for m in last_year):
        parts = [f"{label.replace(' 10³m³', '')} {(monthly.loc[this_year, label].sum() / monthly.loc[last_year, label].sum() - 1):+.0%}"
                 for label in monthly.columns if monthly.loc[last_year, label].sum() >= MIN_GAS_FOR_CHANGE]
        if parts:
            first_month, last_month = (pd.Period(m).strftime("%b") for m in (this_year[0], latest))
            change = (f"\n{latest[:4]} {first_month}–{last_month} vs. same months of {int(latest[:4]) - 1}: "
                      + ", ".join(parts))

    text = f"Flaring and venting [{count_id}] for {names}:\n" + "\n".join(lines) + change
    if any(code_province(c) == "BC" for c in ba_codes):
        sources[count_id]["source"] = sources[count_id]["source"].replace(
            "Petrinex volumetric data (flaring, venting, fuel)",
            "Petrinex volumetric data (flaring, venting, fuel) and BC Energy Regulator facility receipts [BCOGC-41984]", 1)
        text += ("\nBritish Columbia flared and vented gas are BCER facility receipts (mostly gas plants and compressor "
                 "stations, credited to the facility's operator that month); British Columbia fuel gas is not included.")
    return text, sources


TRANSFERS_SITE = PETRINEX_DATA_SITE
TRANSFER_MONTHS = 36    # the window of moves shown
TRANSFER_ROWS = 6       # largest moves listed; the totals cover all of them


def _named(name, code):
    """"NAME (CODE)", or the code alone when the history gives no name (some BC codes)."""
    if isinstance(name, str) and name.strip():
        return f"{name} ({code})"
    return code


def _transfer_evidence(loaded, ba_codes, number, today):
    """Facilities that moved to or from these BA codes (Petrinex Facility Operator History, gold facility_transfers),
    moves within a confirmed company group left out: totals for 12 and 36 months, and the largest moves."""
    if not loaded or not ba_codes:
        return "", {}
    t = facility_transfers.c
    since = _month_offset(today, TRANSFER_MONTHS)
    with get_engine().connect() as conn:
        rows = pd.read_sql(select(facility_transfers).where(
            (t.month >= since) & (t.kind != "internal") & (t.from_ba.in_(list(ba_codes)) | t.to_ba.in_(list(ba_codes)))), conn)
    # Moves between the operator's own codes are reorganisations, except a merger into the group (e.g. Veren into
    # Whitecap Partnership): that is the acquisition itself, so it stays
    rows = rows[~(rows.from_ba.isin(ba_codes) & rows.to_ba.isin(ba_codes)) | (rows.kind == "merger")]
    if rows.empty:
        return f"Acquisitions and divestitures (Petrinex facility operator history): no facility changed hands to or from these BA codes since {since}.", {}
    source_id = f"TRANSFERS-{number}"
    sources = {source_id: {"source": f"Petrinex Facility Operator History, facilities moved to or from BA code(s) "
                                     f"{', '.join(sorted(ba_codes))}, {since} onwards",
                           "url": TRANSFERS_SITE, "retrieved_at": loaded["loaded_at"][:10]}}
    if rows.from_ba.map(code_province).eq("BC").any() or rows.to_ba.map(code_province).eq("BC").any():
        sources[source_id]["source"] = sources[source_id]["source"].replace(
            "Petrinex Facility Operator History", "Petrinex Facility Operator History and BC Energy Regulator facility operator history", 1)
    bought, sold = rows[rows.to_ba.isin(ba_codes)], rows[rows.from_ba.isin(ba_codes) & ~rows.to_ba.isin(ba_codes)]
    year = _month_offset(today, 12)
    text = (f"Acquisitions and divestitures [{source_id}] (facilities changing operator, since {since}): "
            f"acquired {bought.facilities.sum():,} facilities in {len(bought)} moves "
            f"({bought[bought.month >= year].facilities.sum():,} in the last 12 months); "
            f"divested {sold.facilities.sum():,} in {len(sold)} moves ({sold[sold.month >= year].facilities.sum():,} in the last 12 months). "
            f"Mergers, then the largest other moves:")
    # A merger is a whole company changing hands, so it is listed even when few facilities moved
    ranked = rows.assign(merger=rows.kind == "merger").sort_values(["merger", "facilities", "month"], ascending=False)
    for province in ("SK", "BC"):  # a facility moves between two codes of one province
        here = rows.from_ba.map(code_province) == province
        if here.any():
            text = text.replace(" Mergers, then the largest", (
                f" Of these in {PROVINCE_NAMES[province]}: acquired {bought[here[bought.index]].facilities.sum():,}, divested "
                f"{sold[here[sold.index]].facilities.sum():,}. Mergers, then the largest"), 1)
    for r in ranked.head(TRANSFER_ROWS).itertuples():
        if r.to_ba in ba_codes:
            what = f"acquired {r.facilities:,} facilities from {_named(r.from_name, r.from_ba)}"
        else:
            what = f"divested {r.facilities:,} facilities to {_named(r.to_name, r.to_ba)}"
        province = code_province(r.from_ba)
        where = ""
        if province != "AB":
            where = f" ({PROVINCE_NAMES[province]})"
        kinds = ""
        if isinstance(r.facility_types, str) and r.facility_types.strip():  # BC has no types
            kinds = f" {r.facility_types};"
        text += f"\n- {r.month}: {what}{where};{kinds} {r.kind}"
    return text, sources


WELLS_SITE = PETRINEX_DATA_SITE
# Well status rules (Alberta and Saskatchewan) are the operator summary's: producing_wells, injection_wells,
# ABANDONED_MODES and THERMAL_TYPES (thermal: active wells with a type but no mode) are imported from it
WELL_FIELDS = 6          # producing fields listed
WELL_ZONES = 6           # producing zones listed
FLUIDS = {"GAS": "gas", "CR-OIL": "crude oil", "CR-BIT": "crude bitumen", "CBMOT": "coalbed methane",
          "CBMCLS": "coalbed methane", "SHG": "shale gas", "WATER": "water", "OIL": "crude oil"}  # OIL: Saskatchewan
_pool_suffix = re.compile(r"\s+[A-Z]{1,3}\d*$")  # "CARDIUM A", "MONTNEY JJJ" -> the formation; "MONTNEY" stays


def _well_evidence(loaded, ba_codes, number, today):
    """Wells licensed to these BA codes (Petrinex Well Infrastructure, Alberta and Saskatchewan; BC Energy Regulator wells for BC): well events
    by current status, producing wells by fluid, producing fields and zones (Alberta), pools (Saskatchewan) or areas (BC), and
    drilling (wellbores spudded) by year, with the Saskatchewan and BC shares when there are any."""
    if not loaded or not ba_codes:
        return "", {}
    w = well_infrastructure.c
    with get_engine().connect() as conn:
        df = pd.read_sql(select(w.well_id, w.province, w.status_mode, w.status_type, w.status_fluid, w.status_structure,
                                w.field_name, w.area_name, w.pool_name, w.spud_date, w.drill_direction, w.orphan)
                         .where(w.licensee_ba.in_(sorted(ba_codes))), conn)
    if df.empty:
        return "Wells (Petrinex well infrastructure): no well is licensed to these BA codes.", {}
    source_id = f"WELLINFRA-{number}"
    sources = {source_id: {"source": f"Petrinex Well Infrastructure, wells licensed to BA code(s) {', '.join(sorted(ba_codes))}",
                           "url": WELLS_SITE, "retrieved_at": loaded["loaded_at"][:10]}}
    if (df.province == "BC").any():
        sources[source_id]["source"] = sources[source_id]["source"].replace(
            "Petrinex Well Infrastructure", "Petrinex Well Infrastructure and BC Energy Regulator well data", 1)
    conventional = df[producing_wells(df)]
    typed = df[df.status_mode.isna()]
    thermal = typed[typed.status_type.isin(THERMAL_TYPES)]
    injection = df[injection_wells(df)]
    modes = Counter(conventional.status_mode.map({"FLOW": "flowing", "PUMP": "pumping", "GASLFT": "gas lift",
                                                  "ACTIVE": "active in Saskatchewan", "ACT": "active in British Columbia"}))
    fluids = Counter(conventional.status_fluid.map(lambda f: FLUIDS.get(f, "other")))
    text = (f"Wells [{source_id}] (well events licensed to these codes, current status): {len(df):,} in all; producing "
            f"{len(conventional):,} ({_counts(modes)}), by fluid: {_counts(fluids)}; thermal wells active (SAGD and cyclic "
            f"steam; producers and steam injectors, not told apart in the data) {len(thermal):,}; active injection, "
            f"disposal and water source wells {len(injection):,}; suspended {int((df.status_mode == 'SUSP').sum()):,}; "
            f"abandoned (wells or zones) {int(df.status_mode.isin(ABANDONED_MODES).sum()):,}.")
    everywhere = pd.concat([conventional, thermal])  # where production happens, for areas and zones
    producing = everywhere[everywhere.province == "AB"]  # Saskatchewan's file has no fields: its pools are below
    if len(producing):
        fields = producing.field_name.fillna("UNDEFINED")
        top = Counter(fields[fields != "UNDEFINED"]).most_common(WELL_FIELDS)
        text += (" Producing areas (Petrinex fields, by number of producing and thermal wells, not by volume): "
                 + ", ".join(f"{f.title()} {n:,} ({n / len(producing):.0%})" for f, n in top) + ".")
        areas = Counter(producing.area_name.dropna())
        if areas:
            text += f" Oil sands areas: {_counts(areas)}."
        pool = producing.pool_name.fillna("")
        commingled = pool.str.contains("COMMINGLED") | (producing.status_structure == "COMMIN")
        masked = pool.isin(["", "***"]) & ~commingled
        zones = Counter(pool[~commingled & ~masked].map(lambda p: _pool_suffix.sub("", p).strip()))
        text += (" Producing zones (pool named for its formation, single-zone wells): "
                 + (", ".join(f"{z.title()} {n:,}" for z, n in zones.most_common(WELL_ZONES)) or "none named")
                 + f"; commingled (several zones reported together) {commingled.mean():.0%} of these wells; "
                 f"zone not given (confidential or unassigned) {masked.mean():.0%}.")
    bc_producing = everywhere[everywhere.province == "BC"]  # BC's file names areas (field_name), not Petrinex fields
    if len(bc_producing):
        areas = Counter(bc_producing.field_name.dropna())
        text += (f" British Columbia producing wells: {len(bc_producing):,} (its data names areas, not fields); top "
                 f"British Columbia areas: "
                 + (", ".join(f"{a.title()} {n:,}" for a, n in areas.most_common(WELL_FIELDS)) or "none named") + ".")
    sk_producing = everywhere[everywhere.province == "SK"]
    if len(sk_producing):
        pools = Counter(sk_producing.pool_name.dropna())
        text += (f" Saskatchewan producing wells: {len(sk_producing):,} (its data names pools, not fields); top "
                 f"Saskatchewan pools: "
                 + (", ".join(f"{p.title()} {n:,}" for p, n in pools.most_common(WELL_FIELDS)) or "none named") + ".")
    bores = df.assign(bore=df.well_id.str[:-1]).dropna(subset=["spud_date"]).drop_duplicates("bore")
    years = [str(y) for y in range(today.year - 3, today.year + 1)]
    by_year = Counter(bores.spud_date.str[:4])
    recent = bores[bores.spud_date.str[:4].isin(years)]
    text += (" Drilling (wellbores spudded): " + ", ".join(f"{y} {by_year.get(y, 0):,}" for y in years)
             + f" ({today.year} to date)")
    sk_by_year = Counter(bores[bores.province == "SK"].spud_date.str[:4])
    if any(sk_by_year.get(y) for y in years):
        text += "; of these in Saskatchewan: " + ", ".join(f"{y} {sk_by_year.get(y, 0):,}" for y in years)
    bc_by_year = Counter(bores[bores.province == "BC"].spud_date.str[:4])
    if any(bc_by_year.get(y) for y in years):
        text += "; of these in British Columbia: " + ", ".join(f"{y} {bc_by_year.get(y, 0):,}" for y in years)
    if len(recent):
        text += f"; horizontal {(recent.drill_direction == 'HORIZONTAL').mean():.0%} of those since {years[0]}"
    text += "."
    orphans = int((df.orphan == "Y").sum())
    if orphans:
        text += f" Wells whose licence is designated to the Orphan Well Association: {orphans:,}."
    return text, sources
