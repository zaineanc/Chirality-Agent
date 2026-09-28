import os
import re
from collections import Counter
from datetime import date, timedelta
import pandas as pd
from ..config import BUSINESS_CONTEXT_DIR
from ..ingestion.aer import DATASETS as AER_DATASETS, load_record as aer_load_record, operator_rows as aer_rows
from ..ingestion.sources.petrinex import REPORTS_BY_TITLE
from ..ingestion.volumetric import load_manifest, operator_names as load_operator_names, operator_volumes, CITATION_URL
from ..rag.retrieval import get_databases, keyword_hits, format_results, normalize

# The emailed report's searches are the same every time, so they run here, in Python, and the LLM gets
# all the evidence in a single request. Letting the agent search took one request per search round,
# more than free OpenRouter models' rate limits allow. Every number the report needs (counts, totals,
# ratios, changes) is computed here too: LLMs are unreliable at arithmetic over raw rows.

TARGET_LIST_FILES = ("target_operators.csv", "target_operators.xlsx")
BA_TITLE = "Petrinex — Business Associate (BA) Identifiers"
FACILITY_TITLE = "Petrinex — Facility IDs"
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
BBL_PER_M3 = 6.2898
MCF_PER_10E3M3 = 35.3147
BOE_PER_10E3M3_GAS = MCF_PER_10E3M3 / 6  # 6 Mcf of gas = 1 barrel of oil equivalent
MIN_VOLUME_FOR_CHANGE = 10_000  # below this, % changes are noise (44 → 2 m³ of condensate reads as -95%)


def _table(title):
    """(regex that splits a chunk into rows, regex that matches a row's start) for a Petrinex report."""
    start = REPORTS_BY_TITLE[title]["record_start"]
    return re.compile(f"(?m)(?={start})"), re.compile(start)


BA_TABLE = _table(BA_TITLE)
FACILITY_TABLE = _table(FACILITY_TITLE)
# The status is followed by its date. The narrow column wraps "RECCERTIFIED" into "RECCERTIFI ED".
_status = re.compile(r"\b([A-Z/]+(?: ED)?) \d{4}-\d{2}-\d{2}\b")
_legal_suffix = re.compile(r"\s+(INC|LTD|CORP|CORPORATION|LIMITED|ULC|LP)\.?$")


def load_report_operators(count):
    """[{"name", "ba_code", "notes"}] for the first `count` high-priority operators of the target list;
    [] without one."""
    for file in TARGET_LIST_FILES:
        path = os.path.join(BUSINESS_CONTEXT_DIR, file)
        if os.path.isfile(path):
            df = pd.read_csv(path, dtype=str) if file.endswith(".csv") else pd.read_excel(path, dtype=str)
            break
    else:
        return []

    df = df.fillna("")
    high = df[df["priority"].str.strip().str.lower() == "high"].head(count)
    return [{"name": row["operator_name"].strip(), "ba_code": row["ba_code"].strip(),
             "notes": row.get("notes", "").strip()} for _, row in high.iterrows()]


def search_term(operator_name):
    """"Ovintiv Inc. (Canadian operations)" → "OVINTIV": Petrinex writes legal suffixes inconsistently."""
    name = normalize(re.sub(r"\(.*?\)", "", operator_name))
    return _legal_suffix.sub("", name).strip(" .,")


def _rows(chunk_text, table, term):
    """The chunk's table rows that contain `term`, normalized (wrapped lines joined)."""
    split, start = table
    return [row for row in map(normalize, split.split(chunk_text)) if start.match(row) and term in row]


def _counts(counter):
    return ", ".join(f"{k} {v:,}" for k, v in counter.most_common()) or "none"


def _top(series, n=3):
    """The n most common values with their counts, e.g. "Corrosion Internal 42, Equipment 17"."""
    return ", ".join(f"{k} {v:,}" for k, v in Counter(series.dropna()).most_common(n)) or "none"


def _cited_rows(databases, rows_by_hit, heading):
    """Rows prefixed with the ID of the chunk they came from. The report name, retrieval date and columns
    are explained once in the evidence preamble instead of on every row. Returns (text, sources)."""
    hits = list(rows_by_hit)
    _, sources = format_results(databases, hits)  # IDs come back in the order of `hits`
    lines = [f"[{source_id}] {row}" for source_id, hit in zip(sources, hits) for row in rows_by_hit[hit]]
    return f"{heading}\n" + "\n".join(lines), sources


def _ba_evidence(databases, operator, term):
    needle = normalize(operator["ba_code"]) or term
    rows_by_hit = {}
    for hit in keyword_hits(databases, needle, BA_TITLE):
        if rows := _rows(databases[hit[0]]["chunks"][hit[1]]["text"], BA_TABLE, needle):
            rows_by_hit[hit] = rows
    if not rows_by_hit:
        return f'BA identifier rows: none contain "{needle}".', {}
    return _cited_rows(databases, rows_by_hit, "BA identifier rows:")


def _facility_evidence(databases, term, number):
    rows = {}  # facility code → (row, hit); rows carried over a page break repeat, so keyed by code
    for hit in keyword_hits(databases, term, FACILITY_TITLE):
        for row in _rows(databases[hit[0]]["chunks"][hit[1]]["text"], FACILITY_TABLE, term):
            rows[row[:11]] = (row, hit)
    if not rows:
        return f'Facility rows: none contain "{term}".', {}

    status = {code: m.group(1).replace(" ", "") if (m := _status.search(row)) else "UNKNOWN"
              for code, (row, _) in rows.items()}
    key, i = next(iter(rows.values()))[1]
    chunk = databases[key]["chunks"][i]
    count_id = f"FACILITY-COUNT-{number}"
    sources = {count_id: {"source": f'{FACILITY_TITLE}, all rows naming "{term}"',
                          "url": chunk["url"], "retrieved_at": chunk.get("retrieved_at")}}
    counts = (
        f'Facility counts [{count_id}], totals computed from all {len(rows):,} Facility-ID rows naming "{term}":\n'
        f"By type: {_counts(Counter(code[2:4] for code in rows))}\n"
        f"By status: {_counts(Counter(status.values()))}\n"
        f"Water handling (IF/WS) by status: "
        f"{_counts(Counter(s for code, s in status.items() if code[2:4] in WATER_TYPES))}"
    )

    # Water-handling facilities first, then active ones
    sample = sorted(rows, key=lambda code: (code[2:4] not in WATER_TYPES, status[code] != "ACTIVE"))[:FACILITY_ROWS]
    rows_by_hit = {}
    for code in sample:
        row, hit = rows[code]
        rows_by_hit.setdefault(hit, []).append(row)
    text, found = _cited_rows(databases, rows_by_hit, "Sample facility rows (water handling first, then active):")
    return f"{counts}\n\n{text}", {**sources, **found}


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


def _preamble(databases, stored, aer_loads):
    """What the evidence's rows and numbers are, said once instead of once per operator."""
    retrieved = max(db["chunks"][0].get("retrieved_at") or "" for db in databases.values())
    text = (f"Petrinex reference lists retrieved {retrieved}. BA row columns: {REPORTS_BY_TITLE[BA_TITLE]['columns']}. "
            f"Facility row columns: {REPORTS_BY_TITLE[FACILITY_TITLE]['columns']}.")
    if stored:
        text += (f"\nProduction and water volumes are computed by us from Petrinex volumetric data ({min(stored)} to "
                 f"{max(stored)}). They exclude experimental/confidential volumes, so totals may understate. Rounded to "
                 f"3 significant figures (k = thousand, M = million). Water/oil ratio = water produced ÷ oil.")
    if any(aer_loads.values()):
        dates = sorted(r["loaded_at"][:10] for r in aer_loads.values() if r)
        text += (f"\nAER data (retrieved {dates[0]}" + (f" to {dates[-1]}" if dates[-1] != dates[0] else "") +
                 "): counts are totals computed by us from every row for the operator's BA codes. Releases are "
                 "attributed to the licensee at the time, so assets acquired later stay under the previous owner's code.")
    return text


def build_report_evidence(operators):
    """(evidence text for the LLM, {source_id: citation info}) for the report's operators."""
    databases = get_databases()
    stored = load_manifest()
    operator_names = load_operator_names() if stored else {}
    aer_loads = {key: aer_load_record(key) for key in AER_DATASETS}
    today = date.today()

    blocks, sources = [_preamble(databases, stored, aer_loads)], {}
    for number, operator in enumerate(operators, start=1):
        term = search_term(operator["name"])
        ba_codes = _operator_ba_codes(operator, term, operator_names)
        sections = [f'## {operator["name"]} (searched as "{term}")']
        if operator["notes"]:
            sections.append(f"Our notes (target list, not a source): {operator['notes']}")
        for text, found in (_ba_evidence(databases, operator, term),
                            _facility_evidence(databases, term, number),
                            _volume_evidence(stored, operator_names, ba_codes, operator, term, number),
                            _aer_evidence(aer_loads, ba_codes, number, today)):
            sections.append(text)
            sources.update(found)
        blocks.append("\n\n".join(sections))
    return "\n\n".join(blocks), sources
