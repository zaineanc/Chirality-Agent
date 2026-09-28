import os
from datetime import date, datetime
from ..config import DATA_DIR, EMAIL_RECIPIENTS
from ..ingestion import update_all_sources
from ..ingestion.volumetric import load_manifest
from ..ingestion.aer import DATASETS as AER_DATASETS, load_record as aer_load_record
from ..ingestion.sources import SOURCES
from ..rag.retrieval import reload_databases, get_databases
from ..rag.output import split_answer
from ..rag.business_context import load_business_context
from .evidence import load_report_operators, build_report_evidence, TARGET_LIST_FILES

REPORT_OPERATORS = 5  # one free-model answer can't reliably cover more than a handful

REPORT_QUERY = (
    f"Build an operator intelligence report on {REPORT_OPERATORS} operators: the first {REPORT_OPERATORS} "
    "'high' priority operators in our target list (or, without a target list, the operators in the data most "
    "relevant to our business). For each, look up its BA identifier and status, and the facilities it operates "
    "(types, locations, operational status), especially water source or injection/disposal facilities. "
    "Then explain which of them we should approach first and why."
)

# With a target list, the evidence is gathered in Python and the LLM answers in one request
EVIDENCE_QUERY = (
    "Build an operator intelligence report on these operators from our target list: {names}. "
    "Their data is below, with our own notes on each: Petrinex BA identifier rows, facility counts by type and "
    "status, sample facility rows (water source and injection/disposal facilities first), production and water "
    "volumes, and AER well licences, release incidents and inactive wells. For each, give its BA identifier and "
    "status, the facilities it operates (types, locations, operational status), especially water source or "
    "injection/disposal facilities, its production, oil/gas weighting and produced water and injection volumes, "
    "including how they changed, and its well count and integrity record (releases and their causes, inactive "
    "wells). Then explain which of them we should approach first and why."
)

# Updates are manual, so every report says how old its data is
STALE_DAYS = 30   # Petrinex regenerates the reference lists daily
STALE_MONTHS = 3  # a month's volumes are published about a month later

LOG_DIR = os.path.join(DATA_DIR, "logs")


def _save_raw_answer(answer):
    """Keep the LLM's raw reply so a bad report can be inspected later."""
    os.makedirs(LOG_DIR, exist_ok=True)
    path = os.path.join(LOG_DIR, f"report_{datetime.now():%Y%m%d_%H%M%S}.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(answer)
    return path


def _data_status(today=None):
    """("Data: ..." line for the top of the email, [warnings to print]). Updates are manual, so every
    report says how old its data is."""
    today = today or date.today()
    parts, warnings = [], []
    for key, db in get_databases().items():
        retrieved = max(c.get("retrieved_at") or "" for c in db["chunks"])
        parts.append(f"{SOURCES[key].name} retrieved {retrieved or 'on an unknown date'}")
        if retrieved and (today - date.fromisoformat(retrieved)).days > STALE_DAYS:
            warnings.append(f"{key} reference lists are more than {STALE_DAYS} days old; consider updating the data.")

    months = sorted(load_manifest())
    if months:
        parts.append(f"Petrinex volumetric data {months[0]} to {months[-1]}")
        behind = (today.year * 12 + today.month) - (int(months[-1][:4]) * 12 + int(months[-1][5:]))
        if behind > STALE_MONTHS:
            warnings.append("Petrinex volumetric data is older than expected; consider updating the data.")
    else:
        warnings.append("Petrinex volumetric data not downloaded yet: the report will have no production or water volumes. "
                        "Run 'Update data sources' first to include them.")

    aer_dates = {key: aer_load_record(key).get("loaded_at", "")[:10] for key in AER_DATASETS}
    if any(aer_dates.values()):
        parts.append(f"AER data retrieved {min(d for d in aer_dates.values() if d)}")
    for key, loaded in aer_dates.items():
        if not loaded:
            warnings.append(f"{AER_DATASETS[key][0]} not downloaded yet; run 'Update data sources' to include it.")
        elif (today - date.fromisoformat(loaded)).days > STALE_DAYS:
            warnings.append(f"{AER_DATASETS[key][0]} is more than {STALE_DAYS} days old; consider updating the data.")
    return "Data: " + "; ".join(parts), warnings


def run_email_report(update_data=True):
    if update_data:
        update_all_sources()
        reload_databases()

    if not get_databases():
        raise RuntimeError("No data has been ingested yet — run 'Update data sources' (menu option 3) first.")

    from ..rag.llm import ask_llm, answer_from_evidence  # imported here so a missing API key doesn't block data updates
    from .writer import send_email

    data_note, warnings = _data_status()
    print(data_note)
    for warning in warnings:
        print(f"Warning: {warning}")
    operators = load_report_operators(REPORT_OPERATORS)
    if operators:
        print(f"Gathering data on {', '.join(op['name'] for op in operators)}...")
        evidence, evidence_sources = build_report_evidence(operators)
        print("Querying LLM for the operator report...")
        query = EVIDENCE_QUERY.format(names=", ".join(op["name"] for op in operators))
        # The target list stays out of the system prompt: the report's operators carry their notes in the evidence
        business_context = load_business_context(skip=TARGET_LIST_FILES)
        body, sources = answer_from_evidence(query, evidence, evidence_sources, business_context)
    else:
        print("No high-priority operators in a target list; letting the LLM search the data...")
        body, _, sources = ask_llm(REPORT_QUERY)
    raw_path = _save_raw_answer(body)

    # Free models sometimes return malformed or garbled text — never email a report without its operator table
    table, _ = split_answer(body)
    if not table.get("operators"):
        raise RuntimeError(f"The LLM's answer had no operator table, so no email was sent. Raw answer: {raw_path}")

    print(f"Sending email to {len(EMAIL_RECIPIENTS)} recipient(s)...")
    send_email(body=body, sources=sources, receiver_email_list=EMAIL_RECIPIENTS, data_note=data_note)
