import re
from collections import Counter
from datetime import date, timedelta
import pandas as pd
from sqlalchemy import select, func
from ..targets import TARGET_LIST_FILES, load_target_operators, search_term  # noqa: F401 (used by run.py, web)
from ..db import (get_engine, loads, petrinex_ba, petrinex_facilities, company_links, ghgrp_emissions, ghgrp_sources,
                  federal_grants, facility_transfers, companies, company_identifiers, well_infrastructure,
                  insitu_presentations, volumes)
from ..pipeline.sources.aer import DATASETS as AER_DATASETS, load_record as aer_load_record, operator_rows as aer_rows
from ..pipeline.sources.petrinex_reference import (REPORTS_BY_TITLE, BA_TITLE, FACILITY_TITLE, TABLES_SOURCE, normalize,
                                          report_url)
from ..pipeline.sources.petrinex_volumes import load_manifest, operator_names as load_operator_names, operator_volumes, CITATION_URL
from ..pipeline.sources.petrinex_files import code_province
from ..pipeline.gold.operator_summary import producing_wells, injection_wells, ABANDONED_MODES, THERMAL_TYPES

# The emailed report's searches are the same every time, so they run here, in Python, and the LLM gets
# all the evidence in a single request. Letting the agent search took one request per search round,
# more than free OpenRouter models' rate limits allow. Every number the report needs (counts, totals,
# ratios, changes) is computed here too: LLMs are unreliable at arithmetic over raw rows.

FACILITY_ROWS = 12  # sample rows shown per operator; the counts cover all of them
WATER_TYPES = ("IF", "WS")  # injection/disposal and water source facilities

# (label, ActivityID, ProductIDs). PROD is only reported where volumes are first measured (batteries),
# and INJ at injection/disposal facilities, so neither is double counted across facilities.
VOLUME_METRICS = [
    ("Oil m³", "PROD", ["OIL"]),
    ("Gas 10³m³", "PROD", ["GAS"]),
    ("Condensate m³", "PROD", ["COND"]),
    ("Water produced m³", "PROD", ["WATER"]),
    ("Source water produced m³", "PROD", ["FSHWTR", "BRKWTR"]),
    ("Water injected m³", "INJ", ["WATER"]),
    ("Steam injected m³", "INJ", ["STEAM"]),
]
# Emissions indicators, in 10³m³: natural gas only (acid gas, and vented N2/CO2 streams, are left out).
# Each facility reports its own flaring, venting and fuel use, so the totals aren't double counted.
EMISSION_METRICS = [
    ("Flared gas 10³m³", "FLARE", ["GAS"]),
    ("Vented gas 10³m³", "VENT", ["GAS"]),
    ("Fuel gas 10³m³", "FUEL", ["GAS"]),
]
MIN_GAS_FOR_CHANGE = 1_000  # 10³m³; below this, % changes in flaring or venting are noise
BBL_PER_M3 = 6.2898
MCF_PER_10E3M3 = 35.3147
BOE_PER_10E3M3_GAS = MCF_PER_10E3M3 / 6  # 6 Mcf of gas = 1 barrel of oil equivalent
MIN_VOLUME_FOR_CHANGE = 10_000  # below this, % changes are noise (44 → 2 m³ of condensate reads as -95%)


def load_report_operators(count):
    """The first `count` high-priority operators of the target list (the report's default choice)."""
    return [op for op in load_target_operators() if op["priority"] == "high"][:count]


def pick_operators(names, limit):
    """The target-list rows for these operator names, in the order given. Raises ValueError for a name that
    isn't on the list or for more than `limit` names."""
    if len(names) > limit:
        raise ValueError(f"Choose at most {limit} operators (got {len(names)})")
    by_name = {op["name"]: op for op in load_target_operators()}
    unknown = [n for n in names if n not in by_name]
    if unknown:
        raise ValueError(f"Not on the target list: {', '.join(unknown)}")
    return [by_name[n] for n in dict.fromkeys(names)]  # dict.fromkeys drops repeats, keeps order


def _rows_containing(table, needle):
    """The table's rows whose text contains `needle` (upper case), in their Petrinex list order."""
    query = (select(table).where(table.c.row_text.contains(needle, autoescape=True))
             .order_by(table.c.position))
    with get_engine().connect() as conn:
        return [dict(row._mapping) for row in conn.execute(query)]


def _citation(source_id, title, page, retrieved):
    return source_id, {"source": f"{title}, p. {page}" if page else title,
                       "url": f"{report_url(title)}#page={page}" if page else report_url(title),
                       "retrieved_at": retrieved}


def _counts(counter):
    return ", ".join(f"{k} {v:,}" for k, v in counter.most_common()) or "none"


def _top(series, n=3):
    """The n most common values with their counts, e.g. "Corrosion Internal 42, Equipment 17"."""
    return ", ".join(f"{k} {v:,}" for k, v in Counter(series.dropna()).most_common(n)) or "none"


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
    with get_engine().connect() as conn:
        rows = [dict(r._mapping) for r in conn.execute(
            select(petrinex_facilities).where(petrinex_facilities.c.operator_ba.in_(sorted(ba_codes)))
            .order_by(petrinex_facilities.c.position))] if ba_codes else []
    codes = ", ".join(sorted(ba_codes))
    if not rows:
        return f"Facility rows: no facility is operated by BA code(s) {codes or '(none found)'}.", {}

    count_id = f"FACILITY-COUNT-{number}"
    sources = {count_id: {"source": f"{FACILITY_TITLE}, all facilities operated by BA code(s) {codes}",
                          "url": report_url(FACILITY_TITLE), "retrieved_at": retrieved}}
    by_code = Counter(r["operator_ba"] for r in rows)
    counts = (
        f"Facility counts [{count_id}], totals computed from all {len(rows):,} facilities operated by BA code(s) {codes}:\n"
        + (f"By operator code: {_counts(by_code)}\n" if len(by_code) > 1 else "")
        + f"By type: {_counts(Counter(r['facility_type'] for r in rows))}\n"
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


def _fmt(value):
    """3 significant figures: 29,060,678 → "29.1M". Precise enough for a report, and far fewer tokens."""
    rounded = float(f"{value:.3g}")
    for size, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "k")):
        if abs(rounded) >= size:
            return f"{rounded / size:g}{suffix}"
    return f"{rounded:g}"


def _company_group(ba_codes):
    """(every BA code in these codes' company groups, a line naming the members). Groups come from the confirmed
    links in reference/company_review.csv (companies table): a parent, its subsidiaries and the companies merged into
    it. Codes with no confirmed links stay as they are, with no line."""
    if not ba_codes:
        return set(), ""
    c = companies.c
    with get_engine().connect() as conn:
        groups = {g for (g,) in conn.execute(select(c.group_company_id).where(c.main_ba_code.in_(sorted(ba_codes))))}
        members = pd.read_sql(select(c.main_ba_code, c.name, c.parent_company_id, c.relation, c.since, c.group_company_id)
                              .where(c.group_company_id.in_(sorted(groups))), conn) if groups else pd.DataFrame()
    if members.empty or members.parent_company_id.isna().all():
        return set(ba_codes), ""  # no confirmed links: each code is its own company
    codes = set(ba_codes) | set(members.main_ba_code.dropna())
    with get_engine().connect() as conn:
        reporting = {code for (code,) in conn.execute(select(volumes.c.operator_ba_id).distinct()
                                                      .where(volumes.c.operator_ba_id.in_(sorted(codes))))}
    # Companies merged in before the data starts (no volumes since 2022; mostly from Petrinex's amalgamation records)
    # still count in every total, but are only listed by code, to keep the prompt lean
    earlier = members[(members.relation == "successor") & ~members.main_ba_code.isin(reporting)]
    members = members[~members.main_ba_code.isin(earlier.main_ba_code)]
    parents = members.relation.isna()
    described = []
    for m in pd.concat([members[parents], members[~parents].sort_values("name")]).itertuples():
        if pd.isna(m.relation):
            described.append(f"{m.main_ba_code} {m.name} (parent)")
        else:
            since = f" since {m.since}" if isinstance(m.since, str) and m.since else ""
            if m.relation == "same company":  # the company's own Saskatchewan code
                described.append(f"{m.main_ba_code} {m.name} (its Saskatchewan code, for {m.parent_company_id[3:]})")
            else:
                described.append(f"{m.main_ba_code} {m.name} ({m.relation} of {m.parent_company_id[3:]}{since})")
    if len(earlier):
        described.append(f"and {len(earlier)} companies merged in earlier, with no volumes since 2022: "
                         + ", ".join(sorted(earlier.main_ba_code)))
    return codes, (f"Company group (our confirmed company links and Petrinex's official amalgamation records, not a "
                   f"source): every number below covers these {len(codes)} BA codes together: "
                   + "; ".join(described) + ".")


def _operator_ba_codes(operator, term, operator_names):
    """The target list's BA code if given, else every BA code whose Petrinex operator name contains the search term."""
    if operator["ba_code"]:
        return {normalize(operator["ba_code"])}
    return {ba for ba, name in operator_names.items() if term in normalize(name)}


def _month_offset_str(month, months_back):
    """'2026-08', 12 -> '2025-08'."""
    index = int(month[:4]) * 12 + int(month[5:7]) - 1 - months_back
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def _window(months, end, length):
    """The stored months among the `length` calendar months ending at `end` (a month missing from the data is left
    out, not replaced by an older one)."""
    start = _month_offset_str(end, length)
    return [m for m in months if start < m <= end]


def _span(window):
    """'2025-09 to 2026-08', or with a note when months are missing from the window."""
    window = list(window)
    note = "" if len(window) == 12 else f", only {len(window)} of the 12 months in the data"
    return f"{window[0]} to {window[-1]}{note}"


def _volume_evidence(stored, operator_names, ba_codes, operator, term, number):
    """Yearly production and water totals, the latest month's rates and the change vs. a year earlier.
    `stored` is the Petrinex volumetric load record: {month: {"downloaded_at", ...}}."""
    if not stored:
        return "Production and water volumes: not downloaded yet (run 'Update data sources').", {}

    df = operator_volumes(ba_codes, {activity for _, activity, _ in VOLUME_METRICS}) if ba_codes else pd.DataFrame()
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

    def water_oil(totals):
        return f"{totals['Water produced m³'] / totals['Oil m³']:.1f}" \
            if totals.get("Oil m³", 0) and "Water produced m³" in totals else "n/a"

    years = monthly.groupby(monthly.index.str[:4])
    lines = ["Period | " + " | ".join(monthly.columns) + " | Water/oil ratio"]
    for year, table in years:
        totals = table.sum()
        label = year if len(table) == 12 else f"{year} ({len(table)} months, partial)"
        lines.append(f"{label} | " + " | ".join(_fmt(v) for v in totals) + f" | {water_oil(totals)}")
    # The last 12 stored months: the current picture, and what the operator summary uses
    last12 = monthly.loc[_window(months, months[-1], 12)]
    t12 = last12.sum()
    lines.append(f"Last 12 months ({_span(last12.index)}) | " + " | ".join(_fmt(v) for v in t12)
                 + f" | {water_oil(t12)}")
    days12 = sum(pd.Period(m).days_in_month for m in last12.index)
    liquids12 = t12.get("Oil m³", 0) + t12.get("Condensate m³", 0)
    boe12 = liquids12 * BBL_PER_M3 + t12.get("Gas 10³m³", 0) * BOE_PER_10E3M3_GAS
    ratios = [f"~{_fmt(boe12 / days12)} boe/d"] if boe12 else []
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
        for province, part in recent.groupby("province"):
            liquids = part[part["product_id"].isin(["OIL", "COND"])]["volume"].sum() * BBL_PER_M3
            boe = liquids + part[part["product_id"] == "GAS"]["volume"].sum() * BOE_PER_10E3M3_GAS
            if boe > 0:
                split.append(f"{PROVINCE_NAMES.get(province, province)} ~{_fmt(boe / days12)} boe/d "
                             f"({boe / boe12:.0%} of the total, liquids {liquids / boe:.0%})")
        if split:
            lines.append("By province, last 12 months: " + "; ".join(split))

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
        share = f"{(flared[in_year].sum() + vented[in_year].sum()) / gas:.1%}" if gas else "n/a (no gas produced)"
        label = year if len(in_year) == 12 else f"{year} ({len(in_year)} months, partial)"
        lines.append(f"{label} | " + " | ".join(_fmt(v) for v in totals) + f" | {share}")
    last12 = _window(months, months[-1], 12)
    gas12 = produced.reindex(last12).fillna(0).sum()
    share12 = f"{(flared[last12].sum() + vented[last12].sum()) / gas12:.1%}" if gas12 else "n/a (no gas produced)"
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
    return text, sources


def _aer_evidence(aer_loads, ba_codes, number, today):
    """Well licences, integrity events (releases) and inactive wells from AER, as totals over every row for the
    operator's BA codes. `aer_loads` is {dataset key: its loads record}."""
    if not any(aer_loads.values()):
        return "AER data: not downloaded yet (run 'Update data sources').", {}
    codes = ", ".join(sorted(ba_codes)) or "none"
    sections, sources = [], {}

    def cite(key, prefix):
        source_id = f"{prefix}-{number}"
        name, _, landing, *_ = AER_DATASETS[key]
        sources[source_id] = {"source": f"{name}, BA code(s) {codes}", "url": landing,
                              "retrieved_at": aer_loads[key]["loaded_at"][:10]}
        return source_id

    licences_held = None
    if aer_loads.get("aer_well_licences"):
        rows = aer_rows("aer_well_licences", ba_codes)
        licences_held = len(rows)
        year_ago = (today - timedelta(days=365)).isoformat()
        new = rows[(rows["licence_status"] == "Issued") & rows["licence_status_date"].between(year_ago, today.isoformat())]
        sections.append(f"Well licences [{cite('aer_well_licences', 'WELLS')}]: {len(rows):,} held, all statuses. "
                        f"By status: {_counts(Counter(rows['licence_status'].dropna()))}. "
                        f"Newly issued in the last 12 months (still at Issued): {len(new):,}.")

    if aer_loads.get("aer_incidents"):
        rows = aer_rows("aer_incidents", ba_codes)
        text = f"Integrity events [{cite('aer_incidents', 'INCIDENTS')}]: {len(rows):,} AER-recorded releases"
        if len(rows):
            years = rows["incident_date"].str[:4]
            recent_years = [str(y) for y in range(today.year - 5, today.year + 1)]
            recent = rows[years.isin(recent_years)]
            by_year = ", ".join(f"{y} {int((years == y).sum())}" for y in recent_years)
            kinds = recent["source"].fillna("").map(
                lambda s: "pipelines" if "Pipeline" in s else "wells" if "Well" in s else "facilities/other")
            this_year, elapsed = int((years == str(today.year)).sum()), (today - date(today.year, 1, 1)).days + 1
            text += (f" since {years.min()}. By year: {by_year} ({today.year} is partial: {elapsed} days to date, "
                     f"about {this_year * 365 / elapsed:.0f} for a full year at that pace).")
            five_years = int((rows["incident_date"] >= (today - timedelta(days=5 * 365)).isoformat()).sum())
            if licences_held:
                text += (f" Releases in the last 5 years per 1,000 well licences held: "
                         f"{five_years / licences_held * 1000:.1f} ({five_years:,} ÷ {licences_held:,}).")
            if len(recent):
                text += (f" Since {recent_years[0]}: " + ", ".join(f"{k} {v / len(recent):.0%}" for k, v in
                                                                    kinds.value_counts().items()) +
                         f"; top failure types: {_top(recent['failure_type'])}; top causes: {_top(recent['cause_type'])}.")
            liquid = rows[(rows["incident_date"] >= (today - timedelta(days=365)).isoformat()) & (rows["volume_unit"] == "m3")]
            if len(liquid) and liquid["volume_released"].max() > 0:
                top = liquid.loc[liquid["volume_released"].idxmax()]
                text += (f" Largest liquid release in the last 12 months: {top['volume_released']:,.0f} m³ of "
                         f"{top['substance']} ({top['incident_date']}, {top['source']}).")
        sections.append(text + ("" if len(rows) else "."))

    if aer_loads.get("aer_inactive_wells"):
        rows = aer_rows("aer_inactive_wells", ba_codes)
        no_status = int(rows["compliance_status"].isna().sum())
        sections.append(f"Inactive wells [{cite('aer_inactive_wells', 'INACTIVE')}]: {len(rows):,} on the Directive 013 list. "
                        f"Compliance: {_counts(Counter(rows['compliance_status'].dropna()))}"
                        + (f", no compliance status given in AER's list {no_status:,}" if no_status else "") + ". "
                        f"AER risk class: {_counts(Counter(rows['aer_risk_class'].dropna()))}.")
    return "\n".join(sections), sources


# Medallion pipeline sources (silver tables), cited once per operator
GHGRP_SITE = "https://open.canada.ca/data/en/dataset/a8ba14b7-7f23-462a-bdbb-83b0ef629823"
GRANTS_SITE = "https://open.canada.ca/data/en/dataset/432527ab-7aac-45b5-81d6-7597107a7013"
GHGRP_YEARS = 5         # years of totals shown
GHGRP_FACILITIES = 3    # largest facilities named
MINED_OIL_SANDS_NAICS = "211142"  # GHGRP's "Mined oil sands extraction": mines and upgraders, absent from Petrinex volumes
GRANT_ROWS = 8          # agreements listed (largest first); the count and total cover all of them


def _loads_record(source):
    """A source or table's `loads` row as a dict ({} if it was never built)."""
    with get_engine().connect() as conn:
        row = conn.execute(select(loads).where(loads.c.source == source)).first()
    return dict(row._mapping) if row else {}


def _silver_loaded(source):
    """The source's silver `loads` row as a dict ({} if not built)."""
    with get_engine().connect() as conn:
        row = conn.execute(select(loads).where((loads.c.source == source) & (loads.c.unit == "silver"))).first()
    return dict(row._mapping) if row else {}


def _published_names(source, ba_codes):
    """The names a source publishes for these BA codes: exact-rule links (company_links), plus names confirmed as a
    company's aliases in reference/company_review.csv (e.g. a partnership reporting to GHGRP under its own name)."""
    codes = sorted(ba_codes)
    with get_engine().connect() as conn:
        linked = {n for (n,) in conn.execute(select(company_links.c.published_name).where(
            (company_links.c.source == source) & company_links.c.ba_code.in_(codes)))}
        aliases = {n for (n,) in conn.execute(
            select(company_identifiers.c.value).join(companies, companies.c.company_id == company_identifiers.c.company_id)
            .where((company_identifiers.c.source == "review") & (company_identifiers.c.id_type == "name")
                   & companies.c.main_ba_code.in_(codes)))}
    return sorted(linked | aliases)


def _ghgrp_evidence(loaded, ba_codes, number):
    """Reported greenhouse gas emissions of the Alberta and Saskatchewan facilities whose reporting company is linked
    to these BA codes: yearly totals, the latest year's methane and sources, and the largest facilities."""
    if not loaded:
        return "", {}
    names = _published_names("ghgrp", ba_codes) if ba_codes else []
    if not names:
        return ("Reported GHG emissions (ECCC GHGRP): no reporting company is linked to these BA codes (only "
                "facilities over the reporting threshold report, and names are linked by exact rules only)."), {}
    e = ghgrp_emissions.c
    with get_engine().connect() as conn:
        rows = pd.read_sql(select(e.ghgrp_id, e.year, e.province, e.facility_name, e.city, e.naics_code, e.total_co2e_t,
                                  e.ch4_co2e_t).where(e.company_legal_name.in_(names)), conn)
        latest_overall = conn.execute(select(func.max(e.year))).scalar()
    source_id = f"GHGRP-{number}"
    where = "Alberta and Saskatchewan" if (rows.province == "SK").any() else "Alberta"
    sources = {source_id: {"source": f"ECCC Greenhouse Gas Reporting Program, {where} facilities reported by "
                                     f"{'; '.join(names)}", "url": GHGRP_SITE, "retrieved_at": loaded["loaded_at"][:10]}}
    years = sorted(rows.year.unique())[-GHGRP_YEARS:]
    by_year = rows.groupby("year").agg(t=("total_co2e_t", "sum"), n=("ghgrp_id", "nunique"))
    trend = ", ".join(f"{y} {_fmt(by_year.t[y])} ({by_year.n[y]} facilities)" for y in years)
    latest = int(years[-1])  # a plain int: SQLite can't compare a numpy integer with a stored year
    now = rows[rows.year == latest]
    text = (f"Reported GHG emissions [{source_id}] (reported as: {'; '.join(names)}), tonnes CO2e: {trend}.")
    if latest != latest_overall:
        text += f" No facility reported for {latest_overall}."
    if latest - 1 in by_year.index and by_year.t[latest - 1] > 0:
        text += f" {latest} vs. {latest - 1}: {by_year.t[latest] / by_year.t[latest - 1] - 1:+.0%}."
    total = now.total_co2e_t.sum()
    sk_now = now[now.province == "SK"]
    if len(sk_now):
        text += (f" Of {latest}'s total, Saskatchewan facilities: {_fmt(sk_now.total_co2e_t.sum())} "
                 f"({sk_now.ghgrp_id.nunique()} facilities).")
    text += f" Methane in {latest}: {_fmt(now.ch4_co2e_t.sum())} t CO2e"
    text += f" ({now.ch4_co2e_t.sum() / total:.1%} of the total)." if total else "."
    # Indicative intensity: the reported facilities' CO2e over all of the codes' Petrinex production that year. Left out
    # when the facilities include oil sands mines or upgraders: their production isn't in Petrinex's public volumes
    mines = now[now.naics_code == MINED_OIL_SANDS_NAICS].ghgrp_id.nunique()
    prod = operator_volumes(ba_codes, {"PROD"}) if not mines else pd.DataFrame()
    if mines:
        which = "is an oil sands mine or upgrader" if mines == 1 else "are oil sands mines or upgraders"
        text += (f" No intensity per boe: {mines} of these facilities {which} (GHGRP industry {MINED_OIL_SANDS_NAICS}, "
                 f"mined oil sands extraction), whose production isn't in Petrinex's public volumes.")
    if not prod.empty:
        prod = prod[(prod["production_month"].str[:4] == str(latest)) & prod["product_id"].isin(["OIL", "COND", "GAS"])]
    if not prod.empty and prod["production_month"].nunique() == 12:
        by_product = prod.groupby("product_id")["volume"].sum()
        boe = (by_product.get("OIL", 0) + by_product.get("COND", 0)) * BBL_PER_M3 + by_product.get("GAS", 0) * BOE_PER_10E3M3_GAS
        if boe and total:
            text += (f" Indicative intensity {latest}: {total / boe * 1000:.0f} kg CO2e per boe (these facilities' CO2e ÷ "
                     f"all Petrinex production of the same BA codes; the facilities can include plants that aren't "
                     f"production, e.g. upgraders or refineries, and exclude sites under the reporting threshold).")
    s = ghgrp_sources.c
    with get_engine().connect() as conn:
        by_source = pd.read_sql(select(s.source, s.total_co2e_t).where((s.year == latest) & s.ghgrp_id.in_(list(now.ghgrp_id))), conn)
    split = by_source.groupby("source").total_co2e_t.sum().sort_values(ascending=False)
    split = split[split > 0]
    if len(split):
        text += f" By source in {latest}: " + ", ".join(f"{k.lower()} {_fmt(v)}" for k, v in split.items()) + "."
    top = now.sort_values("total_co2e_t", ascending=False).head(GHGRP_FACILITIES)
    text += (f" Largest facilities in {latest}: " +
             "; ".join(f"{r.facility_name} ({r.city or PROVINCE_NAMES.get(r.province, 'Alberta')}) {_fmt(r.total_co2e_t)}"
                       for r in top.itertuples()) + ".")
    return text, sources


def _grant_evidence(loaded, ba_codes, number):
    """Federal grants and contributions to these BA codes' companies: latest amendment of each agreement,
    employment programs left out, largest first."""
    if not loaded:
        return "", {}
    names = _published_names("federal_grants", ba_codes) if ba_codes else []
    g = federal_grants.c
    with get_engine().connect() as conn:
        rows = pd.read_sql(select(g.recipient_legal_name, g.department, g.program, g.title, g.value, g.start_date,
                                  g.end_date).where(g.recipient_legal_name.in_(names) & (g.relevant == 1)), conn) \
            if names else pd.DataFrame()
    if rows.empty:
        return "Federal funding: no federal grant or contribution agreements found under these operators' names.", {}
    source_id = f"GRANTS-{number}"
    sources = {source_id: {"source": f"Government of Canada grants and contributions, recipients: "
                                     f"{'; '.join(sorted(rows.recipient_legal_name.unique()))}",
                           "url": GRANTS_SITE, "retrieved_at": loaded["loaded_at"][:10]}}
    # Missing values arrive as None or NaN (NaN is truthy, so `or` alone doesn't catch it)
    rows = rows.astype(object).where(rows.notna(), None).sort_values("value", ascending=False)
    lines = [f"- {r.start_date or 'undated'}: {r.program or 'program not named'} ({r.department}): "
             f"{(r.title or 'untitled')[:120]}; ${_fmt(r.value)}" for r in rows.head(GRANT_ROWS).itertuples()]
    more = f"\n(and {len(rows) - GRANT_ROWS} smaller agreements)" if len(rows) > GRANT_ROWS else ""
    return (f"Federal funding [{source_id}]: {len(rows)} agreements, ${_fmt(rows.value.sum())} in total, "
            f"{rows.start_date.min()} to {rows.start_date.max()}. Company-wide: the agreements carry no project "
            f"location, so some can be outside Alberta or outside upstream (e.g. refining, ethanol); only the title "
            f"says where:\n" + "\n".join(lines) + more), sources


TRANSFERS_SITE = "https://www.petrinex.ca/public-data/apd/"
TRANSFER_MONTHS = 36    # the window of moves shown
TRANSFER_ROWS = 6       # largest moves listed; the totals cover all of them


def _month_offset(today, months):
    index = today.year * 12 + today.month - 1 - months
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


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
    bought, sold = rows[rows.to_ba.isin(ba_codes)], rows[rows.from_ba.isin(ba_codes) & ~rows.to_ba.isin(ba_codes)]
    year = _month_offset(today, 12)
    text = (f"Acquisitions and divestitures [{source_id}] (facilities changing operator, since {since}): "
            f"acquired {bought.facilities.sum():,} facilities in {len(bought)} moves "
            f"({bought[bought.month >= year].facilities.sum():,} in the last 12 months); "
            f"divested {sold.facilities.sum():,} in {len(sold)} moves ({sold[sold.month >= year].facilities.sum():,} in the last 12 months). "
            f"Mergers, then the largest other moves:")
    # A merger is a whole company changing hands, so it is listed even when few facilities moved
    ranked = rows.assign(merger=rows.kind == "merger").sort_values(["merger", "facilities", "month"], ascending=False)
    sk = rows.from_ba.map(code_province) == "SK"  # a facility moves between two codes of one province
    if sk.any():
        text = text.replace(" Mergers, then the largest", (
            f" Of these in Saskatchewan: acquired {bought[sk[bought.index]].facilities.sum():,}, divested "
            f"{sold[sk[sold.index]].facilities.sum():,}. Mergers, then the largest"), 1)
    for r in ranked.head(TRANSFER_ROWS).itertuples():
        if r.to_ba in ba_codes:
            what = f"acquired {r.facilities:,} facilities from {r.from_name} ({r.from_ba})"
        else:
            what = f"divested {r.facilities:,} facilities to {r.to_name} ({r.to_ba})"
        where = " (Saskatchewan)" if code_province(r.from_ba) == "SK" else ""
        text += f"\n- {r.month}: {what}{where}; {r.facility_types}; {r.kind}"
    return text, sources


WELLS_SITE = "https://www.petrinex.ca/public-data/apd/"
# Well status rules (Alberta and Saskatchewan) are the operator summary's: producing_wells, injection_wells,
# ABANDONED_MODES and THERMAL_TYPES (thermal: active wells with a type but no mode) are imported from it
WELL_FIELDS = 6          # producing fields listed
WELL_ZONES = 6           # producing zones listed
FLUIDS = {"GAS": "gas", "CR-OIL": "crude oil", "CR-BIT": "crude bitumen", "CBMOT": "coalbed methane",
          "CBMCLS": "coalbed methane", "SHG": "shale gas", "WATER": "water", "OIL": "crude oil"}  # OIL: Saskatchewan
_pool_suffix = re.compile(r"\s+[A-Z]{1,3}\d*$")  # "CARDIUM A", "MONTNEY JJJ" -> the formation; "MONTNEY" stays


def _well_evidence(loaded, ba_codes, number, today):
    """Wells licensed to these BA codes (Petrinex Well Infrastructure, Alberta and Saskatchewan): well events by
    current status, producing wells by fluid, producing fields and zones (Alberta) or pools (Saskatchewan), and
    drilling (wellbores spudded) by year, with the Saskatchewan share when there is one."""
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
    conventional = df[producing_wells(df)]
    typed = df[df.status_mode.isna()]
    thermal = typed[typed.status_type.isin(THERMAL_TYPES)]
    injection = df[injection_wells(df)]
    modes = Counter(conventional.status_mode.map({"FLOW": "flowing", "PUMP": "pumping", "GASLFT": "gas lift",
                                                  "ACTIVE": "active in Saskatchewan"}))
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
        text += (f" Producing areas (Petrinex fields, by number of producing and thermal wells, not by volume): "
                 + ", ".join(f"{f.title()} {n:,} ({n / len(producing):.0%})" for f, n in top) + ".")
        areas = Counter(producing.area_name.dropna())
        if areas:
            text += f" Oil sands areas: {_counts(areas)}."
        pool = producing.pool_name.fillna("")
        commingled = pool.str.contains("COMMINGLED") | (producing.status_structure == "COMMIN")
        masked = pool.isin(["", "***"]) & ~commingled
        zones = Counter(pool[~commingled & ~masked].map(lambda p: _pool_suffix.sub("", p).strip()))
        text += (f" Producing zones (pool named for its formation, single-zone wells): "
                 + (", ".join(f"{z.title()} {n:,}" for z, n in zones.most_common(WELL_ZONES)) or "none named")
                 + f"; commingled (several zones reported together) {commingled.mean():.0%} of these wells; "
                 f"zone not given (confidential or unassigned) {masked.mean():.0%}.")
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
    text += (f" Drilling (wellbores spudded): " + ", ".join(f"{y} {by_year.get(y, 0):,}" for y in years)
             + f" ({today.year} to date)")
    sk_by_year = Counter(bores[bores.province == "SK"].spud_date.str[:4])
    if any(sk_by_year.get(y) for y in years):
        text += "; of these in Saskatchewan: " + ", ".join(f"{y} {sk_by_year.get(y, 0):,}" for y in years)
    if len(recent):
        text += f"; horizontal {(recent.drill_direction == 'HORIZONTAL').mean():.0%} of those since {years[0]}"
    text += "."
    orphans = int((df.orphan == "Y").sum())
    if orphans:
        text += f" Wells whose licence is designated to the Orphan Well Association: {orphans:,}."
    return text, sources


PROVINCE_NAMES = {"AB": "Alberta", "SK": "Saskatchewan"}
INSITU_SITE = "https://www.aer.ca/data-and-performance-reports/activity-and-data/in-situ-performance-presentations"
# Topics searched in each thermal operator's latest presentations (one best passage each), by meaning
INSITU_TOPICS = [
    ("technology", "technology pilot, solvent or non-condensable gas co-injection, new recovery technology, demonstration"),
    ("development plans", "future development plans, new well pads, expansion, upcoming activity and schedule"),
    ("water", "water use: source water wells, produced water recycle, water disposal volumes, water treatment"),
    ("emissions", "greenhouse gas emissions, GHG intensity, sulphur dioxide and air emissions, flaring, emission reduction"),
    ("compliance", "compliance history, contraventions, incidents, spills, caprock integrity, surface heave"),
]
INSITU_CHARS = 700       # characters per passage (a slide is ~800 on average)
# Below this a slide isn't about the topic (cosine, all-MiniLM-L6-v2). Measured 2026-10-02 on Cenovus, Suncor, CNRL and
# Strathcona decks: on-topic slides scored 0.41-0.59, off-topic best matches 0.28-0.35
INSITU_MIN_SIMILARITY = 0.4
# A passage needs this many words (3+ letters): chart and map slides match on their title alone and say little
INSITU_MIN_WORDS = 40
_word = re.compile(r"[A-Za-z]{3,}")


def _insitu_evidence(ba_codes, number):
    """A few passages from these BA codes' latest AER in-situ performance presentations, one per topic, found by
    meaning in the vector DB. Nothing for operators without a thermal in-situ scheme."""
    from ..documents.retrieval import search  # loads the vector DB on first use
    p = insitu_presentations.c
    with get_engine().connect() as conn:
        decks = pd.read_sql(select(p.approval, p.scheme, p.year).where(p.holder_ba.in_(sorted(ba_codes))
                                                                       & (p.chars > 0)), conn) \
            if ba_codes else pd.DataFrame()
    if decks.empty:
        return "", {}
    # The latest deck with text per scheme (a scanned deck has none)
    latest = decks.sort_values("year").drop_duplicates("approval", keep="last").sort_values("scheme")
    wanted = set(zip(latest.approval, latest.year))
    results = search("aer_insitu", [query for _, query in INSITU_TOPICS],
                     where=lambda c: (c.get("approval"), c.get("year")) in wanted
                     and len(_word.findall(c["text"])) >= INSITU_MIN_WORDS, per_query=3)
    seen, lines, sources = set(), [], {}
    for (topic, _), hits in zip(INSITU_TOPICS, results):
        hit = next((c for score, c in hits if score >= INSITU_MIN_SIMILARITY
                    and (c["url"], c["page"], c["text"][:40]) not in seen), None)
        if hit is None:
            continue
        seen.add((hit["url"], hit["page"], hit["text"][:40]))
        source_id = f"INSITU-{hit['approval']}-{hit['year']}-p{hit['page']}"
        sources[source_id] = {"source": f"{hit['title']}, p. {hit['page']}", "url": f"{hit['url']}#page={hit['page']}",
                              "retrieved_at": hit.get("retrieved_at")}
        text = " ".join(hit["text"].split())
        lines.append(f"- {topic} [{source_id}] ({hit['scheme']} {hit['year']}, p. {hit['page']}): "
                     + (text[:INSITU_CHARS] + "…" if len(text) > INSITU_CHARS else text))
    schemes = "; ".join(f"{r.scheme} ({r.approval}) {r.year}" for r in latest.itertuples())
    if not lines:
        return (f"AER in-situ performance presentations: decks exist ({schemes}) but their text isn't in the vector "
                f"database yet (run Update data)."), {}
    return (f"AER in-situ performance presentations (the operator's own statements to the AER, not figures computed "
            f"by Atlas; latest deck per scheme: {schemes}). Passages found by topic:\n" + "\n".join(lines)), sources


def petrinex_retrieved():
    """The date the Petrinex reference lists in the database were downloaded, or None if they aren't there."""
    with get_engine().connect() as conn:
        row = conn.execute(select(loads.c.loaded_at).where(loads.c.source == TABLES_SOURCE)).first()
    return row.loaded_at[:10] if row else None


def _pipeline_preamble(ghgrp_loaded, grants_loaded, transfers_loaded=None, wells_loaded=None):
    """The preamble's lines for the medallion pipeline sources."""
    text = ""
    if ghgrp_loaded:
        text += ("\nReported GHG emissions come from ECCC's Greenhouse Gas Reporting Program: measured or estimated "
                 "emissions that facilities over the reporting threshold report each year (published about 19 months "
                 "later), in tonnes CO2e. They cover only those facilities, so an operator's total understates its "
                 "footprint; the breakdown by source (combustion, flaring, venting, fugitive...) starts in 2022. "
                 "Reporting companies are linked to Petrinex operators by exact name, so subsidiaries and partnerships "
                 "reporting under their own names can be missing.")
    if grants_loaded:
        text += ("\nFederal funding comes from the Government of Canada's disclosure of grants and contributions: one "
                 "line per agreement at its latest amended total, with employment programs (such as Canada Summer Jobs) "
                 "left out. Agreement values are what the government committed, not necessarily what was paid.")
    if transfers_loaded:
        text += ("\nAcquisitions and divestitures come from Petrinex's facility operator history: facilities that "
                 "changed operator, counted by month. Many facilities moving from one operator to another in the same "
                 "month is a deal: \"merger\" when the seller's company was amalgamated into the buyer, \"asset "
                 "transfer\" when the seller carries on (an asset sale). Moves within a company group are left out. "
                 "Facility counts include inactive facilities, so they show a deal's size, not its production.")
    if wells_loaded:
        text += (f"\nWells come from Petrinex's well infrastructure list (retrieved {wells_loaded['loaded_at'][:10]}): one "
                 "entry per well event (a completed zone of a wellbore; a recompleted wellbore counts again), counted "
                 "under its current licensee, with its current status. Producing = flowing, pumping or gas lift. "
                 "Producing areas are Petrinex fields. A pool is usually named for its formation, so single-zone wells "
                 "show the producing zone; commingled wells produce from several zones reported together, so theirs "
                 "is not given. Drilling counts wellbores by spud date (the start of drilling).")
    return text


def _preamble(retrieved, stored, aer_loads):
    """What the evidence's rows and numbers are, said once instead of once per operator."""
    text = (f"Petrinex reference lists retrieved {retrieved}. Rows are cited by their code, [BA-<BA code>] or "
            f"[FAC-<facility code>], followed by the rest of the row. BA row columns: "
            f"{REPORTS_BY_TITLE[BA_TITLE]['columns']}. Facility row columns: {REPORTS_BY_TITLE[FACILITY_TITLE]['columns']}.")
    if stored:
        text += (f"\nProduction and water volumes are computed by us from Petrinex volumetric data ({min(stored)} to "
                 f"{max(stored)}). They exclude experimental/confidential volumes, so totals may understate. Rounded to "
                 f"3 significant figures (k = thousand, M = million). Water/oil ratio = water produced ÷ oil. "
                 f"Flared, vented and fuel gas are natural-gas volumes reported to Petrinex: indicators of emissions, "
                 f"not emissions measurements; the share = (flared + vented) ÷ gas produced.")
    if any(aer_loads.values()):
        dates = sorted(r["loaded_at"][:10] for r in aer_loads.values() if r)
        text += (f"\nAER data (retrieved {dates[0]}" + (f" to {dates[-1]}" if dates[-1] != dates[0] else "") +
                 "): counts are totals computed by us from every row for the operator's BA codes. Releases are "
                 "attributed to the licensee at the time, so assets acquired later stay under the previous owner's code.")
    text += ("\nWhere an operator has a company group (a parent with its subsidiaries and the companies merged into it, "
             "from our confirmed company links), every count and total covers all of the group's BA codes together, "
             "including a merged company's history before the merger (pro forma). Facilities are counted by the "
             "facility's operator code.")
    text += ("\nSCOPE: production, water, injection, flaring and venting volumes, wells and drilling, acquisitions "
             "(facilities changing operator) and GHGRP emissions cover ALBERTA AND SASKATCHEWAN (Petrinex runs both "
             "registries); where a company reports in both, totals are combined and the Saskatchewan part is given. "
             "Everything else (the facility list, AER licences, releases and inactive wells, AER presentations) covers "
             "ALBERTA ONLY. BC, Manitoba and US operations are never included. Federal funding is company-wide."
             "\nReading the numbers: 'Last 12 months' rows are the current picture; calendar years marked 'partial' "
             "are incomplete, so don't compare them with full years. For thermal (steam) operations most produced "
             "water is returned steam, so the steam-oil ratio says more than the water/oil ratio. Release rates per "
             "1,000 well licences compare integrity records across operators of different sizes. AER failure-type and "
             "cause labels (e.g. 'VF-GSPIssue', 'CI-MultiMechanism') are AER's own category codes: quote them as given, "
             "don't expand the abbreviations.")
    return text


def build_report_evidence(operators):
    """(evidence text for the LLM, {source_id: citation info}) for the report's operators."""
    retrieved = petrinex_retrieved()
    stored = load_manifest()
    operator_names = load_operator_names() if stored else {}
    aer_loads = {key: aer_load_record(key) for key in AER_DATASETS}
    ghgrp_loaded, grants_loaded = _silver_loaded("ghgrp"), _silver_loaded("federal_grants")
    transfers_loaded = _loads_record("facility_transfers")  # a gold table
    wells_loaded = _silver_loaded("petrinex_well_infrastructure")
    today = date.today()

    blocks, sources = [_preamble(retrieved, stored, aer_loads)
                       + _pipeline_preamble(ghgrp_loaded, grants_loaded, transfers_loaded, wells_loaded)], {}
    for number, operator in enumerate(operators, start=1):
        term = search_term(operator["name"])
        ba_codes, group_line = _company_group(_operator_ba_codes(operator, term, operator_names))
        sections = [f'## {operator["name"]} (searched as "{term}")']
        if group_line:
            sections.append(group_line)
        if operator["notes"]:
            sections.append(f"Our notes (target list, not a source): {operator['notes']}")
        for text, found in (_ba_evidence(ba_codes, term, retrieved),
                            _facility_evidence(ba_codes, number, retrieved),
                            _volume_evidence(stored, operator_names, ba_codes, operator, term, number),
                            _emissions_evidence(stored, operator_names, ba_codes, number),
                            _aer_evidence(aer_loads, ba_codes, number, today),
                            _well_evidence(wells_loaded, ba_codes, number, today),
                            _insitu_evidence(ba_codes, number),
                            _ghgrp_evidence(ghgrp_loaded, ba_codes, number),
                            _grant_evidence(grants_loaded, ba_codes, number),
                            _transfer_evidence(transfers_loaded, ba_codes, number, today)):
            if text:
                sections.append(text)
            sources.update(found)
        blocks.append("\n\n".join(sections))
    return "\n\n".join(blocks), sources
