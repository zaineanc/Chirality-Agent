# The menu's actions from the web app (update, report, update + report: menus 3, 4, 1), one at a time in
# the background (backend/app/jobs.py), checked before they start; the last job; its error report.
import re
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from .. import jobs
from ...core import alerts
from ...core.config import EMAIL_RECIPIENTS
from ...report.mail import check_recipients
from ...report.output import split_answer, link_sources

router = APIRouter()


def _update_data(sources=None):
    """Menu 3, or only `sources` (the update log's names, e.g. the failed and unchecked ones)."""
    from ...pipeline.run_update import update_all_sources
    return {"failed": update_all_sources(sources or None), "sources": sources}


def _report(update_data, send, operators, recipients, province=None):
    from ...report.run import run_email_report
    from ...report.mail import split_summary
    result = run_email_report(update_data=update_data, send=send, operator_names=operators, recipients=recipients,
                              province=province)
    table, report = split_answer(result["body"])
    summary, report = split_summary(report)
    sources = result["sources"]
    return {"table": table.get("operators", []), "summary": link_sources(summary, sources),
            "report": link_sources(report, sources), "sources": sources,
            "data_note": result["data_note"], "emailed": result["emailed"], "recipients": result["recipients"],
            "province": result.get("province")}


ACTIONS = {
    "update": lambda req: _update_data(req.sources),                                                 # menu 3
    "report": lambda req: _report(False, req.email, req.operators, req.recipients, req.province),       # menu 4
    "update_report": lambda req: _report(True, req.email, req.operators, req.recipients, req.province), # menu 1
}


MAX_RECIPIENTS = 20


_email = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$")


class JobRequest(BaseModel):
    kind: str
    email: bool = True
    operators: list[str] | None = None   # target-list names; None = the first rows of the list
    province: str | None = None          # "AB", "SK" or "BC": a report on that province only; None = every province
    recipients: list[str] | None = None  # this run only; None = EMAIL_RECIPIENTS from .env
    sources: list[str] | None = None     # an update of these sources only (update log names); None = every one


@router.post("/jobs/alert")
def email_error_report():
    """Email the last job's failures (codes and messages only) to ALERT_EMAIL."""
    job = jobs.current()
    if not job or job["status"] == "running":
        raise HTTPException(status_code=409, detail="No finished job to report on yet")
    if not job.get("failures"):
        raise HTTPException(status_code=404, detail="The last job had no failures")
    if not alerts.alert_configured():
        raise HTTPException(status_code=400, detail="Set ALERT_EMAIL (and the email settings) in .env first")
    items = [alerts.Failure(**f) for f in job["failures"]]
    try:
        alerts.send_alert(items, f"{job['kind']} (web panel, started {job['started_at']})")
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"[{alerts.classify(e)}] The error report could not be sent: {e}")
    return {"sent_to": alerts.ALERT_EMAIL, "failures": len(items)}


UPDATES = ("update", "update_report")   # the jobs that write to the database: the admin's only (mock sign-in)


@router.post("/jobs", status_code=202)
def start_job(req: JobRequest, request: Request):
    from ...report.run import REPORT_OPERATORS
    from ...report.evidence import pick_operators
    from .auth import require_account
    if req.kind not in ACTIONS:
        raise HTTPException(status_code=400, detail=f"Unknown action '{req.kind}'")
    if req.kind in UPDATES and require_account(request).get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only an admin can update the data")
    # Check the choices before starting, so a mistake is reported at once instead of after an update
    if req.operators or req.province:
        from ...report.evidence import load_report_operators
        from ...report.run import check_province
        try:
            if req.operators:
                chosen = pick_operators(req.operators, REPORT_OPERATORS)
            else:
                chosen = load_report_operators(REPORT_OPERATORS)
            if req.province:
                check_province(chosen, req.province)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    if req.sources is not None:
        from ...pipeline import update_log
        unknown = [k for k in req.sources if k not in update_log.LABELS]
        if req.kind != "update" or unknown or not req.sources:
            if unknown:
                detail = f"Unknown sources: {', '.join(unknown)}"
            elif not req.sources:
                detail = "Pick at least one source"
            else:
                detail = "Sources apply to an update only"
            raise HTTPException(status_code=400, detail=detail)
    if req.email and req.kind != "update":
        recipients = req.recipients
        if recipients is None:  # none given: the .env's EMAIL_RECIPIENTS
            recipients = EMAIL_RECIPIENTS
        bad = [r for r in recipients if not _email.match(r)]
        if bad or not recipients or len(recipients) > MAX_RECIPIENTS:
            if bad:
                detail = f"Not valid email addresses: {', '.join(bad)}"
            elif not recipients:
                detail = "Add at least one recipient"
            else:
                detail = f"At most {MAX_RECIPIENTS} recipients"
            raise HTTPException(status_code=400, detail=detail)
        try:
            check_recipients(recipients)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    try:
        return jobs.start(req.kind, lambda: ACTIONS[req.kind](req))
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.get("/jobs/current")
def current_job():
    return jobs.current()
