import os
from datetime import datetime
from ..config import DATA_DIR, EMAIL_RECIPIENTS
from ..ingestion import update_all_sources
from ..rag.retrieval import reload_databases, get_databases
from ..rag.output import split_answer
from .evidence import load_report_operators, build_report_evidence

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
    "Their Petrinex data is below: BA identifier rows, facility counts by type and status, and sample "
    "facility rows (water source and injection/disposal facilities first). For each, give its BA identifier "
    "and status, and the facilities it operates (types, locations, operational status), especially water "
    "source or injection/disposal facilities. Then explain which of them we should approach first and why."
)

LOG_DIR = os.path.join(DATA_DIR, "logs")


def _save_raw_answer(answer):
    """Keep the LLM's raw reply so a bad report can be inspected later."""
    os.makedirs(LOG_DIR, exist_ok=True)
    path = os.path.join(LOG_DIR, f"report_{datetime.now():%Y%m%d_%H%M%S}.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(answer)
    return path


def run_email_report(update_data=True):
    if update_data:
        update_all_sources()
        reload_databases()

    if not get_databases():
        raise RuntimeError("No data has been ingested yet — run 'Update data sources' (menu option 3) first.")

    from ..rag.llm import ask_llm, answer_from_evidence  # imported here so a missing API key doesn't block data updates
    from .writer import send_email

    operators = load_report_operators(REPORT_OPERATORS)
    if operators:
        print(f"Gathering data on {', '.join(op['name'] for op in operators)}...")
        evidence, evidence_sources = build_report_evidence(operators)
        print("Querying LLM for the operator report...")
        query = EVIDENCE_QUERY.format(names=", ".join(op["name"] for op in operators))
        body, sources = answer_from_evidence(query, evidence, evidence_sources)
    else:
        print("No high-priority operators in a target list; letting the LLM search the data...")
        body, _, sources = ask_llm(REPORT_QUERY)
    raw_path = _save_raw_answer(body)

    # Free models sometimes return malformed or garbled text — never email a report without its operator table
    table, _ = split_answer(body)
    if not table.get("operators"):
        raise RuntimeError(f"The LLM's answer had no operator table, so no email was sent. Raw answer: {raw_path}")

    print(f"Sending email to {len(EMAIL_RECIPIENTS)} recipient(s)...")
    send_email(body=body, sources=sources, receiver_email_list=EMAIL_RECIPIENTS)
