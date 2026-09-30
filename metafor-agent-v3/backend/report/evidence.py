from collections import Counter
from datetime import date, timedelta
import pandas as pd
from sqlalchemy import select, func
from ..targets import TARGET_LIST_FILES, load_target_operators, search_term  # noqa: F401 (used by run.py, web)
from ..db import (get_engine, loads, petrinex_ba, petrinex_facilities, company_links, ghgrp_emissions, ghgrp_sources,
                  federal_grants, facility_transfers)
from ..pipeline.sources.aer import DATASETS as AER_DATASETS, load_record as aer_load_record, operator_rows as aer_rows
from ..pipeline.sources.petrinex_reference import (REPORTS_BY_TITLE, BA_TITLE, FACILITY_TITLE, TABLES_SOURCE, normalize,
                                          report_url)
from ..pipeline.sources.petrinex_volumes import load_manifest, operator_names as load_operator_names, operator_volumes, CITATION_URL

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


def _ba_evidence(operator, term, retrieved):
    """The operator's BA list rows, each cited by its BA code: [BA-A5D4]. With a BA code from the target list, the
    row with exactly that code (a text search for "0026" would also find it inside other rows' phone numbers);
    without one, every row naming the operator."""
    code = normalize(operator["ba_code"])
    if code:
        with get_engine().connect() as conn:
            rows = [dict(r._mapping) for r in conn.execute(select(petrinex_ba).where(petrinex_ba.c.ba_code == code)
                                                           .order_by(petrinex_ba.c.position))]
        rows = list({r["row_text"]: r for r in rows}.values())  # the list repeats a few rows at page breaks
        needle = code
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


def _facility_evidence(term, number, retrieved):
    """Facility counts over every row naming the operator, plus sample rows cited by facility code."""
    rows = _rows_containing(petrinex_facilities, term)
    if not rows:
        return f'Facility rows: none contain "{term}".', {}

    count_id = f"FACILITY-COUNT-{number}"
    sources = {count_id: {"source": f'{FACILITY_TITLE}, all rows naming "{term}"',
                          "url": report_url(FACILITY_TITLE), "retrieved_at": retrieved}}
    counts = (
        f'Facility counts [{count_id}], totals computed from all {len(rows):,} Facility-ID rows naming "{term}":\n'
        f"By type: {_counts(Counter(r['facility_type'] for r in rows))}\n"
        f"By status: {_counts(Counter(r['status'] for r in rows))}\n"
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


def _operator_ba_codes(operator, term, operator_names):
    """The target list's BA code if given, else every BA code whose Petrinex operator name contains the search term."""
    if operator["ba_code"]:
        return {normalize(operator["ba_code"])}
    return {ba for ba, name in operator_names.items() if term in normalize(name)}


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

    years = monthly.groupby(monthly.index.str[:4])
    lines = ["Year | " + " | ".join(monthly.columns) + " | Water/oil ratio"]
    for year, table in years:
        totals = table.sum()
        label = year if len(table) == 12 else f"{year} ({len(table)} months)"
        ratio = f"{totals['Water produced m³'] / totals['Oil m³']:.1f}" \
            if totals.get("Oil m³", 0) and "Water produced m³" in totals else "n/a"
        lines.append(f"{label} | " + " | ".join(_fmt(v) for v in totals) + f" | {ratio}")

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
        label = year if len(in_year) == 12 else f"{year} ({len(in_year)} months)"
        lines.append(f"{label} | " + " | ".join(_fmt(v) for v in totals) + f" | {share}")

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

    if aer_loads.get("aer_well_licences"):
        rows = aer_rows("aer_well_licences", ba_codes)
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
            text += f" since {years.min()}. By year: {by_year} ({today.year} to date)."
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
        sections.append(f"Inactive wells [{cite('aer_inactive_wells', 'INACTIVE')}]: {len(rows):,} on the Directive 013 list. "
                        f"Compliance: {_counts(Counter(rows['compliance_status'].dropna()))}. "
                        f"AER risk class: {_counts(Counter(rows['aer_risk_class'].dropna()))}.")
    return "\n".join(sections), sources


# Medallion pipeline sources (silver tables), cited once per operator
GHGRP_SITE = "https://open.canada.ca/data/en/dataset/a8ba14b7-7f23-462a-bdbb-83b0ef629823"
GRANTS_SITE = "https://open.canada.ca/data/en/dataset/432527ab-7aac-45b5-81d6-7597107a7013"
GHGRP_YEARS = 5         # years of totals shown
GHGRP_FACILITIES = 3    # largest facilities named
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
    """The names a source publishes for these BA codes (company_links, exact rules only)."""
    with get_engine().connect() as conn:
        return sorted({n for (n,) in conn.execute(select(company_links.c.published_name).where(
            (company_links.c.source == source) & company_links.c.ba_code.in_(list(ba_codes))))})


def _ghgrp_evidence(loaded, ba_codes, number):
    """Reported greenhouse gas emissions of the Alberta facilities whose reporting company is linked to these BA
    codes: yearly totals, the latest year's methane and sources, and the largest facilities."""
    if not loaded:
        return "", {}
    names = _published_names("ghgrp", ba_codes) if ba_codes else []
    if not names:
        return ("Reported GHG emissions (ECCC GHGRP): no reporting company is linked to these BA codes (only "
                "facilities over the reporting threshold report, and names are linked by exact rules only)."), {}
    e = ghgrp_emissions.c
    with get_engine().connect() as conn:
        rows = pd.read_sql(select(e.ghgrp_id, e.year, e.facility_name, e.city, e.total_co2e_t, e.ch4_co2e_t)
                           .where(e.company_legal_name.in_(names)), conn)
        latest_overall = conn.execute(select(func.max(e.year))).scalar()
    source_id = f"GHGRP-{number}"
    sources = {source_id: {"source": f"ECCC Greenhouse Gas Reporting Program, Alberta facilities reported by "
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
    text += f" Methane in {latest}: {_fmt(now.ch4_co2e_t.sum())} t CO2e."
    s = ghgrp_sources.c
    with get_engine().connect() as conn:
        by_source = pd.read_sql(select(s.source, s.total_co2e_t).where((s.year == latest) & s.ghgrp_id.in_(list(now.ghgrp_id))), conn)
    split = by_source.groupby("source").total_co2e_t.sum().sort_values(ascending=False)
    split = split[split > 0]
    if len(split):
        text += f" By source in {latest}: " + ", ".join(f"{k.lower()} {_fmt(v)}" for k, v in split.items()) + "."
    top = now.sort_values("total_co2e_t", ascending=False).head(GHGRP_FACILITIES)
    text += (f" Largest facilities in {latest}: " +
             "; ".join(f"{r.facility_name} ({r.city or 'Alberta'}) {_fmt(r.total_co2e_t)}" for r in top.itertuples()) + ".")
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
    rows = rows.sort_values("value", ascending=False)
    lines = [f"- {r.start_date or 'undated'}: {r.program or 'program not named'} ({r.department}): "
             f"{(r.title or 'untitled')[:120]}; ${_fmt(r.value)}" for r in rows.head(GRANT_ROWS).itertuples()]
    more = f"\n(and {len(rows) - GRANT_ROWS} smaller agreements)" if len(rows) > GRANT_ROWS else ""
    return (f"Federal funding [{source_id}]: {len(rows)} agreements, ${_fmt(rows.value.sum())} in total, "
            f"{rows.start_date.min()} to {rows.start_date.max()}:\n" + "\n".join(lines) + more), sources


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
    rows = rows[~(rows.from_ba.isin(ba_codes) & rows.to_ba.isin(ba_codes))]  # between the operator's own codes
    if rows.empty:
        return f"Acquisitions and divestitures (Petrinex facility operator history): no facility changed hands to or from these BA codes since {since}.", {}
    source_id = f"TRANSFERS-{number}"
    sources = {source_id: {"source": f"Petrinex Facility Operator History, facilities moved to or from BA code(s) "
                                     f"{', '.join(sorted(ba_codes))}, {since} onwards",
                           "url": TRANSFERS_SITE, "retrieved_at": loaded["loaded_at"][:10]}}
    bought, sold = rows[rows.to_ba.isin(ba_codes)], rows[rows.from_ba.isin(ba_codes)]
    year = _month_offset(today, 12)
    text = (f"Acquisitions and divestitures [{source_id}] (facilities changing operator, since {since}): "
            f"acquired {bought.facilities.sum():,} facilities in {len(bought)} moves "
            f"({bought[bought.month >= year].facilities.sum():,} in the last 12 months); "
            f"divested {sold.facilities.sum():,} in {len(sold)} moves ({sold[sold.month >= year].facilities.sum():,} in the last 12 months). "
            f"Mergers, then the largest other moves:")
    # A merger is a whole company changing hands, so it is listed even when few facilities moved
    ranked = rows.assign(merger=rows.kind == "merger").sort_values(["merger", "facilities", "month"], ascending=False)
    for r in ranked.head(TRANSFER_ROWS).itertuples():
        if r.to_ba in ba_codes:
            what = f"acquired {r.facilities:,} facilities from {r.from_name} ({r.from_ba})"
        else:
            what = f"divested {r.facilities:,} facilities to {r.to_name} ({r.to_ba})"
        text += f"\n- {r.month}: {what}; {r.facility_types}; {r.kind}"
    return text, sources


def petrinex_retrieved():
    """The date the Petrinex reference lists in the database were downloaded, or None if they aren't there."""
    with get_engine().connect() as conn:
        row = conn.execute(select(loads.c.loaded_at).where(loads.c.source == TABLES_SOURCE)).first()
    return row.loaded_at[:10] if row else None


def _pipeline_preamble(ghgrp_loaded, grants_loaded, transfers_loaded=None):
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
    return text


def build_report_evidence(operators):
    """(evidence text for the LLM, {source_id: citation info}) for the report's operators."""
    retrieved = petrinex_retrieved()
    stored = load_manifest()
    operator_names = load_operator_names() if stored else {}
    aer_loads = {key: aer_load_record(key) for key in AER_DATASETS}
    ghgrp_loaded, grants_loaded = _silver_loaded("ghgrp"), _silver_loaded("federal_grants")
    transfers_loaded = _loads_record("facility_transfers")  # a gold table
    today = date.today()

    blocks, sources = [_preamble(retrieved, stored, aer_loads)
                       + _pipeline_preamble(ghgrp_loaded, grants_loaded, transfers_loaded)], {}
    for number, operator in enumerate(operators, start=1):
        term = search_term(operator["name"])
        ba_codes = _operator_ba_codes(operator, term, operator_names)
        sections = [f'## {operator["name"]} (searched as "{term}")']
        if operator["notes"]:
            sections.append(f"Our notes (target list, not a source): {operator['notes']}")
        for text, found in (_ba_evidence(operator, term, retrieved),
                            _facility_evidence(term, number, retrieved),
                            _volume_evidence(stored, operator_names, ba_codes, operator, term, number),
                            _emissions_evidence(stored, operator_names, ba_codes, number),
                            _aer_evidence(aer_loads, ba_codes, number, today),
                            _ghgrp_evidence(ghgrp_loaded, ba_codes, number),
                            _grant_evidence(grants_loaded, ba_codes, number),
                            _transfer_evidence(transfers_loaded, ba_codes, number, today)):
            if text:
                sections.append(text)
            sources.update(found)
        blocks.append("\n\n".join(sections))
    return "\n\n".join(blocks), sources
