"""The Playbook page route (pages/playbook.py)."""
from fastapi import APIRouter, Request

from .common import _json

router = APIRouter()


@router.get("/playbook")
def playbook(request: Request, formation: str | None = None, province: str | None = None):
    """How far the loaded public data goes for each Montney playbook use case, for one formation (BC code) and
    province, and the gaps the data shows; gzipped."""
    from ..pages.playbook import DEFAULT_FORMATION, coverage
    return _json(request, coverage(formation or DEFAULT_FORMATION, province or None))
