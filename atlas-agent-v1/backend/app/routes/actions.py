# The menu's data update from the web app (menu 3, or only some sources), run in the background (backend/app/jobs.py),
# checked before it starts; the last job; its error report.
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from .. import jobs
from ...core import alerts

router = APIRouter()


def _update_data(sources=None):
    """Menu 3, or only `sources` (the update log's names, e.g. the failed and unchecked ones)."""
    from ...pipeline.run_update import update_all_sources
    return {"failed": update_all_sources(sources or None), "sources": sources}


ACTIONS = {
    "update": lambda req: _update_data(req.sources),  # menu 3
}


class JobRequest(BaseModel):
    kind: str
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


UPDATES = ("update",)   # the jobs that write to the database: the admin's only (mock sign-in)


@router.post("/jobs", status_code=202)
def start_job(req: JobRequest, request: Request):
    from .auth import require_account
    if req.kind not in ACTIONS:
        raise HTTPException(status_code=400, detail=f"Unknown action '{req.kind}'")
    if req.kind in UPDATES and require_account(request).get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only an admin can update the data")
    if req.sources is not None:
        from ...pipeline import update_log
        unknown = [k for k in req.sources if k not in update_log.LABELS]
        if unknown or not req.sources:
            detail = "Pick at least one source"
            if unknown:
                detail = f"Unknown sources: {', '.join(unknown)}"
            raise HTTPException(status_code=400, detail=detail)
    try:
        return jobs.start(req.kind, lambda: ACTIONS[req.kind](req))
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.get("/jobs/current")
def current_job():
    return jobs.current()
