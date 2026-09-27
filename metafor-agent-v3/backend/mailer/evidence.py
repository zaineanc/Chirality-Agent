import os
import re
from collections import Counter
import pandas as pd
from ..config import BUSINESS_CONTEXT_DIR
from ..ingestion.sources.petrinex import REPORTS_BY_TITLE
from ..rag.retrieval import get_databases, keyword_hits, format_results, normalize

# The emailed report's searches are the same every time, so they run here, in Python, and the LLM gets
# all the evidence in a single request. Letting the agent search took one request per search round,
# more than free OpenRouter models' rate limits allow.

TARGET_LIST_FILES = ("target_operators.csv", "target_operators.xlsx")
BA_TITLE = "Petrinex — Business Associate (BA) Identifiers"
FACILITY_TITLE = "Petrinex — Facility IDs"
BA_CHUNKS = 2
FACILITY_CHUNKS = 6  # sample rows shown per operator; the counts cover all of them
WATER_TYPES = ("IF", "WS")  # injection/disposal and water source facilities

_facility_start = re.compile("(?m)(?=" + REPORTS_BY_TITLE[FACILITY_TITLE]["record_start"] + ")")
_facility_code = re.compile(r"AB[A-Z]{2}\d{7}")
# The status is followed by its date. The narrow column wraps "RECCERTIFIED" into "RECCERTIFI ED".
_status = re.compile(r"\b([A-Z/]+(?: ED)?) \d{4}-\d{2}-\d{2}\b")
_legal_suffix = re.compile(r"\s+(INC|LTD|CORP|CORPORATION|LIMITED|ULC|LP)\.?$")


def load_report_operators(count):
    """[{"name", "ba_code"}] for the first `count` high-priority operators of the target list; [] without one."""
    for file in TARGET_LIST_FILES:
        path = os.path.join(BUSINESS_CONTEXT_DIR, file)
        if os.path.isfile(path):
            df = pd.read_csv(path, dtype=str) if file.endswith(".csv") else pd.read_excel(path, dtype=str)
            break
    else:
        return []

    df = df.fillna("")
    high = df[df["priority"].str.strip().str.lower() == "high"].head(count)
    return [{"name": row["operator_name"].strip(), "ba_code": row["ba_code"].strip()} for _, row in high.iterrows()]


def search_term(operator_name):
    """"Ovintiv Inc. (Canadian operations)" → "OVINTIV": Petrinex writes legal suffixes inconsistently."""
    name = normalize(re.sub(r"\(.*?\)", "", operator_name))
    return _legal_suffix.sub("", name).strip(" .,")


def _facility_rows(chunk_text, term):
    """The chunk's facility rows that contain `term`, normalized."""
    rows = (normalize(r) for r in _facility_start.split(chunk_text))
    return [r for r in rows if _facility_code.match(r) and term in r]


def _counts(counter):
    return ", ".join(f"{k} {v}" for k, v in counter.most_common()) or "none"


def _operator_evidence(databases, operator, number):
    term = search_term(operator["name"])
    sections = [f'## {operator["name"]} (searched as "{term}")']
    sources = {}

    ba_hits = keyword_hits(databases, operator["ba_code"] or term, BA_TITLE)
    if ba_hits:
        text, found = format_results(databases, ba_hits[:BA_CHUNKS])
        sections.append(f"BA identifier rows:\n{text}")
        sources.update(found)
    else:
        sections.append(f'BA identifier rows: none contain "{operator["ba_code"] or term}".')

    rows, water_chunks, other_chunks = {}, [], []
    for key, i in keyword_hits(databases, term, FACILITY_TITLE):
        chunk_rows = _facility_rows(databases[key]["chunks"][i]["text"], term)
        rows.update((row[:11], row) for row in chunk_rows)  # rows carried over a page break repeat
        (water_chunks if any(r[2:4] in WATER_TYPES for r in chunk_rows) else other_chunks).append((key, i))

    if not rows:
        sections.append(f'Facility rows: none contain "{term}".')
        return "\n\n".join(sections), sources

    chunks = water_chunks + other_chunks
    key, i = chunks[0]
    first = databases[key]["chunks"][i]
    count_id = f"FACILITY-COUNT-{number}"
    sources[count_id] = {
        "source": f'{FACILITY_TITLE}, all rows naming "{term}"',
        "url": first["url"],
        "retrieved_at": first.get("retrieved_at"),
    }
    status = {code: m.group(1).replace(" ", "") if (m := _status.search(row)) else "UNKNOWN"
              for code, row in rows.items()}
    sections.append(
        f'Facility counts [{count_id}], computed from all {len(rows)} Facility-ID rows naming "{term}" '
        f'(retrieved {first.get("retrieved_at")}). These are totals for rows matched by name.\n'
        f"By type: {_counts(Counter(code[2:4] for code in rows))}\n"
        f"By status: {_counts(Counter(status.values()))}\n"
        f"Water handling (IF/WS) by status: "
        f"{_counts(Counter(s for code, s in status.items() if code[2:4] in WATER_TYPES))}"
    )

    text, found = format_results(databases, chunks[:FACILITY_CHUNKS])
    sections.append(f"Sample facility rows (water handling first):\n{text}")
    sources.update(found)
    return "\n\n".join(sections), sources


def build_report_evidence(operators):
    """(evidence text for the LLM, {source_id: citation info}) for the report's operators."""
    databases = get_databases()
    blocks, sources = [], {}
    for number, operator in enumerate(operators, start=1):
        text, found = _operator_evidence(databases, operator, number)
        blocks.append(text)
        sources.update(found)
    return "\n\n".join(blocks), sources
