import os
from datetime import date, datetime
from sqlalchemy import select
from ..core.alerts import AtlasError
from ..core.progress import progress
from ..core.config import DATA_DIR, EMAIL_RECIPIENTS
from ..db import get_engine, volumes
from ..db.volume_store import NOT_MIGRATED_NOTE, not_moved
from ..pipeline.run_update import update_all_sources
from ..pipeline.step1_sources.petrinex_volumes import load_manifest
from ..pipeline.step1_sources.aer import DATASETS as AER_DATASETS, load_record as aer_load_record
from ..documents.registry import SOURCES
from ..pipeline.step1_sources import SOURCES as PIPELINE_SOURCES
from ..pipeline.common.bronze import records as bronze_records
from ..pipeline.common.silver import loaded as silver_loaded
from .output import split_answer
from .business_context import load_business_context
from ..core.provinces import PROVINCES
from .evidence import (operator_provinces, load_report_operators, pick_operators, build_report_evidence, petrinex_retrieved,
                       TARGET_LIST_FILES)

REPORT_OPERATORS = 1  # one operator per report (2026-10-21, user asked; was 2 from 2026-09-30, 5 before): the
                      # smaller prompt leaves more of the token budget to the model's reasoning (TOKEN_BUDGET in llm.py)

# The evidence is gathered in Python and the LLM answers in one request
EVIDENCE_QUERY = (
    "Build an operator intelligence report on this operator from our target list: {names}. "
    "Its data is below, with our own notes on it: Petrinex BA identifier rows, facility counts by type and "
    "status, sample facility rows (water source and injection/disposal facilities first), production and water "
    "volumes, flaring and venting, AER well licences, release incidents and inactive wells, reported GHG emissions "
    "(ECCC GHGRP), federal funding agreements, facilities bought or sold (Petrinex operator history) and wells by status, field, zone and drilling year (Petrinex well infrastructure). Give its BA identifier and status, the facilities it "
    "operates (types, locations, operational status), especially water source or injection/disposal facilities, "
    "its production, oil/gas weighting and produced water and injection volumes, including how they changed, its wells, producing areas and zones and drilling, what its AER in-situ presentations (thermal operators only) say about technology, plans, water, emissions and compliance, its "
    "flaring and venting, its reported emissions and their sources, its well count and integrity record (releases "
    "and their causes, inactive wells), its federally funded technology or emissions projects, and its "
    "acquisitions and divestitures (mergers and asset deals). Where it has a company group, its numbers "
    "cover the whole group. Then judge it on the normalized figures (rates, ratios, the last 12 months against the "
    "12 before) and explain whether and how we should approach it, weighing both need and winnability, and why."
)

# Updates are manual, so every report says how old its data is
STALE_DAYS = 30   # Petrinex regenerates the reference lists daily
# A province's latest month missing because its regulator publishes later (BCER about a month after Petrinex): worth
# saying in reports, but no update can fix it, so the web panel shows it as a note, not as "Needs an update"
LAG_WARNING = "hasn't released"


def is_lag(warning):
    return LAG_WARNING in warning


def lag_note(bc_last, ab_last):
    """The note when BC's latest volume month differs from Alberta's: which regulator hasn't published yet."""
    name = lambda ym: datetime.strptime(ym, "%Y-%m").strftime("%B %Y")
    if bc_last < ab_last:
        return (f"BC Energy Regulator {LAG_WARNING} {name(ab_last)} yet: BC volumes end {name(bc_last)}, while Alberta "
                f"and Saskatchewan reach {name(ab_last)}. Nothing is wrong with Atlas: the next update adds it once BCER "
                f"publishes.")
    return (f"Petrinex {LAG_WARNING} {name(bc_last)} yet: Alberta and Saskatchewan volumes end {name(ab_last)}, while BC "
            f"reaches {name(bc_last)}. Nothing is wrong with Atlas: the next update adds it once Petrinex publishes.")
STALE_MONTHS = 3  # a month's volumes are published about a month later

LOG_DIR = os.path.join(DATA_DIR, "logs")


def _save_raw_answer(answer):
    """Keep the LLM's raw reply so a bad report can be inspected later."""
    os.makedirs(LOG_DIR, exist_ok=True)
    path = os.path.join(LOG_DIR, f"report_{datetime.now():%Y%m%d_%H%M%S}.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(answer)
    return path


BC_DATA_LINE = "BC volumes and wells (BCER)"  # what the BC Energy Regulator source feeds, for the report's data line


def bc_volume_months():
    """BC's stored volume months, oldest first (BC has no manifest: it comes with the BCER source's one load)."""
    with get_engine().connect() as conn:
        rows = conn.execute(select(volumes.c.production_month).where(volumes.c.province == "BC").distinct()).all()
    return sorted(r[0] for r in rows)


def data_status(today=None):
    """("Data: ..." line for the top of the email, [warnings to print]). Updates are manual, so every
    report says how old its data is."""
    today = today or date.today()
    parts, warnings = [], []
    retrieved = petrinex_retrieved()
    if retrieved:
        parts.append(f"{SOURCES['petrinex'].name} retrieved {retrieved}")
        if (today - date.fromisoformat(retrieved)).days > STALE_DAYS:
            warnings.append(f"Petrinex reference lists are more than {STALE_DAYS} days old; consider updating the data.")
    else:
        warnings.append("Petrinex reference lists not downloaded yet: run 'Update data sources' first.")

    months = sorted(load_manifest())
    if months:
        parts.append(f"Petrinex volumetric data {months[0]} to {months[-1]}")
        sk = sorted(load_manifest("SK"))
        if sk:
            parts.append(f"Saskatchewan volumes {sk[0]} to {sk[-1]}")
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

    # Medallion pipeline sources: when they were last checked (a check that finds nothing new still counts)
    for source in PIPELINE_SOURCES:
        checked = max((r["checked_at"] for r in bronze_records(source.key).values()), default="")[:10]
        if not silver_loaded(source.key):
            warnings.append(f"{source.name} not downloaded yet; run 'Update data sources' to include it.")
            continue
        label = source.name
        if source.key == "bcer":
            label = BC_DATA_LINE
        parts.append(f"{label} checked {checked}")
        if checked and (today - date.fromisoformat(checked)).days > STALE_DAYS:
            warnings.append(f"{source.name} was last checked more than {STALE_DAYS} days ago; consider updating the data.")
        if source.key == "bcer" and (bc := bc_volume_months()):
            # after the BCER "checked" part: the sources page matches the first part starting with "BC volumes"
            parts.append(f"BC volumes {bc[0]} to {bc[-1]}")
            if months and bc[-1] != months[-1]:
                warnings.append(lag_note(bc[-1], months[-1]))
    if not_moved(get_engine()):
        warnings.append(NOT_MIGRATED_NOTE)
    return "Data: " + "; ".join(parts), warnings


def run_email_report(update_data=True, send=True, operator_names=None, recipients=None, province=None):
    """Build the operator report (optionally updating the data first) and email it unless `send` is False.
    `operator_names` picks up to REPORT_OPERATORS target-list operators (default: the first rows of the list);
    `recipients` replaces EMAIL_RECIPIENTS for this run only; `province` ("AB", "SK", "BC") restricts the report to
    that province (the operator must have data there), None = every province.
    Returns {"body", "sources", "data_note", "emailed", "raw_path"} so the web app can show the report."""
    # Checked before any update, so a bad name doesn't cost an update or a request
    if operator_names:
        operators = pick_operators(operator_names, REPORT_OPERATORS)
    else:
        operators = load_report_operators(REPORT_OPERATORS)
    if not operators:
        raise AtlasError("E702", "No operators to report on: mark some rows 'high' in business_context/target_operators.csv, "
                           "or pick operators in the web control panel.")
    if province:
        check_province(operators, province)
    recipients = recipients or EMAIL_RECIPIENTS
    if update_data:
        update_all_sources()

    if not petrinex_retrieved():
        raise AtlasError("E701", "No data has been ingested yet — run 'Update data sources' (menu option 3) first.")

    from .llm import answer_from_evidence  # imported here so a missing API key doesn't block data updates
    from .mail import send_email

    data_note, warnings = data_status()
    print(data_note)
    for warning in warnings:
        print(f"Warning: {warning}")
    step_count = 2  # gathering the evidence, the LLM request
    if send:
        step_count = 3  # and sending the email
    with progress("Writing the report", total=step_count) as steps:
        print(f"Gathering data on {', '.join(op['name'] for op in operators)}...")
        steps.item("Gathering evidence")
        evidence, evidence_sources = build_report_evidence(operators, province)
        steps.advance()
        print("Querying LLM for the operator report...")
        query = EVIDENCE_QUERY.format(names=", ".join(op["name"] for op in operators))
        if province:
            query += (f" This report covers {PROVINCES[province]} only: judge the operator on its {PROVINCES[province]} "
                      f"operations and say so; never present these figures as the whole company.")
        # The target list stays out of the system prompt: the report's operators carry their notes in the evidence
        business_context = load_business_context(skip=TARGET_LIST_FILES)
        with progress("Waiting for the LLM (one request; usually 1–5 min)"):
            body, sources = answer_from_evidence(query, evidence, evidence_sources, business_context)
        steps.advance()
        raw_path = _save_raw_answer(body)

        # Free models sometimes return malformed or garbled text — never email a report without its operator table
        table, _ = split_answer(body)
        if not table.get("operators"):
            raise AtlasError("E503", f"The LLM's answer had no operator table, so no email was sent. Raw answer: {raw_path}")

        if send:
            steps.item("Sending the email")
            print(f"Sending email to {len(recipients)} recipient(s)...")
            scope = {}  # every province: send_email's default subject
            if province:
                scope = {"scope": PROVINCES[province]}
            send_email(body=body, sources=sources, receiver_email_list=recipients, data_note=data_note, **scope)
            steps.advance()
        else:
            print("Report ready (not emailed).")
    emailed_to = []
    if send:
        emailed_to = recipients
    return {"body": body, "sources": sources, "data_note": data_note, "emailed": send, "raw_path": raw_path,
            "recipients": emailed_to, "province": province}


def check_province(operators, province):
    """Raises ValueError unless `province` is one Atlas covers and every operator has data there."""
    if province not in PROVINCES:
        raise ValueError(f"Unknown province '{province}' (choose {', '.join(PROVINCES)})")
    missing = [op["name"] for op in operators if province not in operator_provinces(op)]
    if missing:
        raise ValueError(f"No {PROVINCES[province]} data for {', '.join(missing)}")
