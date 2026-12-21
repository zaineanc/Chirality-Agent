"""The Compare page routes (pages/compare.py). The member's own company group for the "You vs peer" starter is found
here, from the account's operator, so pages/compare.py never reads the target list."""
from fastapi import APIRouter, HTTPException, Query, Request

from .auth import HEADER, accounts

router = APIRouter()


@router.get("/compare/operators")
def compare_operators():
    """Every company group for the picker: name, main province, latest avg boe/d, public."""
    from ..pages import compare
    return compare.operators()


@router.get("/compare/starters")
def compare_starters(request: Request):
    """Ready-made comparisons; a member also gets its own group against the nearest in size."""
    from ..pages import compare
    own = None
    wanted = request.headers.get(HEADER)
    account = next((a for a in accounts() if wanted and a.get("id") == wanted), None)
    if account and account.get("role") == "member" and account.get("operator"):
        from .common import _target_codes
        try:
            own, _ = _target_codes(account["operator"])
        except HTTPException:
            own = None
    return compare.starters(own)


@router.get("/compare")
def compare_operators_side_by_side(op: list[str] = Query(default=[])):
    """2-4 company groups side by side: ?op=<name>&op=<name> (repeated: a name may hold any character)."""
    from ..pages import compare
    try:
        return compare.compare(op)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except LookupError as e:
        raise HTTPException(404, str(e))
