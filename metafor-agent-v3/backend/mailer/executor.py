import os
from datetime import datetime
from ..config import DATA_DIR, EMAIL_RECIPIENTS
from ..ingestion import update_all_sources
from ..rag.retrieval import reload_databases, get_databases
from ..rag.output import split_answer

REPORT_OPERATORS = 5  # one free-model answer can't reliably cover more than a handful

REPORT_QUERY = (
    f"Build an operator intelligence report on {REPORT_OPERATORS} operators: the first {REPORT_OPERATORS} "
    "'high' priority operators in our target list (or, without a target list, the operators in the data most "
    "relevant to our business). For each, look up its BA identifier and status, and the facilities it operates "
    "(types, locations, operational status), especially water source or injection/disposal facilities. "
    "Then explain which of them we should approach first and why."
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

    from ..rag.llm import ask_llm  # imported here so a missing API key doesn't block data updates
    from .writer import send_email

    print("Querying LLM for the operator report...")
    body, _, sources = ask_llm(REPORT_QUERY)
    raw_path = _save_raw_answer(body)

    # Free models sometimes return malformed or garbled text — never email a report without its operator table
    table, _ = split_answer(body)
    if not table.get("operators"):
        raise RuntimeError(f"The LLM's answer had no operator table, so no email was sent. Raw answer: {raw_path}")

    print(f"Sending email to {len(EMAIL_RECIPIENTS)} recipient(s)...")
    send_email(body=body, sources=sources, receiver_email_list=EMAIL_RECIPIENTS)
