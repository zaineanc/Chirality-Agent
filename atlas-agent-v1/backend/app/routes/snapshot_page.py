"""The Snapshot page routes (pages/snapshot_page.py). Built on pages/industry.py (every operator's production by facility)."""
from fastapi import APIRouter, HTTPException

router = APIRouter()


@router.get("/industry/snapshot")
def industry_snapshot(province: str = "All", rate: str = "day"):
    """The whole industry at a glance: figures by province, production by province, top operators, movers, the latest
    transfers and the next land sales. province = All or a province code; rate = day (avg boe/d) or month (boe/mo)."""
    from ..pages import snapshot_page
    try:
        return snapshot_page.snapshot(province, rate)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except LookupError as e:
        raise HTTPException(404, str(e))
