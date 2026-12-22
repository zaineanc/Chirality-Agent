# The dead-letter queue (backend/db/dead_queue.py): what sources dropped and shared files' rejected rows, for the
# reviewers. Each account sees only what its role allows (backend/sharing/roles.py): reviewers the pipeline's letters
# and other operators' public files', intermediaries and the admin every submission's, a member its own files'.
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from .auth import require_account

router = APIRouter()


def _filters(account):
    from ...sharing import roles
    from ..pages.sharing import records_by_id
    records = records_by_id()

    def visible(letter):
        return roles.sees_letter(account, letter, records)
    return records, visible


@router.get("/dead-letters")
def dead_letter_list(request: Request, origin: str | None = None, key: str | None = None, status: str | None = None,
                     check: str | None = None, page: int = 0):
    """One page of the letters the account may see, newest first, with each filter's values."""
    from ...db import dead_queue
    from ...sharing import roles
    account = require_account(request)
    records, visible = _filters(account)
    found = dead_queue.listing(visible, origin, key, status, check, page)
    for row in found["rows"]:
        row["can_decide"] = roles.decides_letter(account, row, records)
        record = records.get(row["origin_key"])
        row["record_title"] = None
        if record:
            row["record_title"] = record.get("title")
    # the Source filter's words: a shared file's title, a source's own key
    found["titles"] = {k: records[k].get("title") for k in found["options"]["key"] if k in records}
    return found


@router.get("/dead-letters/counts")
def dead_letter_counts(request: Request):
    """{source key or record id: open letters} the account may see."""
    from ...db import dead_queue
    _, visible = _filters(require_account(request))
    return dead_queue.counts(visible)


class Decision(BaseModel):
    status: str
    note: str = ""


@router.post("/dead-letters/{letter_id}/decision")
def dead_letter_decide(request: Request, letter_id: str, body: Decision):
    """Dismiss a letter (rightly dropped) or send it back to the uploader with a note (submissions only)."""
    from ...db import dead_queue
    from ...sharing import roles
    account = require_account(request)
    records, _ = _filters(account)
    found = dead_queue.get(letter_id)
    if found is None or not roles.sees_letter(account, found, records):
        raise HTTPException(status_code=404, detail="No such dead letter")
    if not roles.decides_letter(account, found, records):
        raise HTTPException(status_code=403, detail="Not yours to decide")
    if body.status == "sent_back" and found["origin"] != "submission":
        raise HTTPException(status_code=400, detail="Only a shared file's rows go back to their uploader")
    try:
        return dead_queue.decide(letter_id, body.status, body.note, account.get("name"))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
