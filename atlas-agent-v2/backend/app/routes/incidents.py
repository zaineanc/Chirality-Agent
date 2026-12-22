# The Incidents page: the incident log.
from fastapi import APIRouter, Request, Response
from .common import _target_codes

router = APIRouter()


@router.get("/data/incidents")
def incident_log_rows(request: Request, target: str | None = None):
    """The Incidents page's log: every AER release, or (target = a target-list name) those of its company group's
    codes, with each licensee's company group. Compact: field names once, then one list per release, oldest first.
    The whole log (~33 MB of JSON) is sent gzipped (~3.5 MB), built once until the next update."""
    from ..pages.incident_log import incident_log, full_log_json
    if not target:
        extra = {"target": None, "group_name": None, "ba_codes": None}
        if "gzip" in request.headers.get("accept-encoding", ""):
            return Response(full_log_json(extra), media_type="application/json", headers={"Content-Encoding": "gzip"})
        return {**incident_log(), **extra}
    group_name, codes = _target_codes(target)
    return {**incident_log(codes), "target": target, "group_name": group_name, "ba_codes": codes}
