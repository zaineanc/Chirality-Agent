"""The Snapshot page routes (pages/snapshot_page.py). Built on pages/industry.py (every operator's production by facility)."""
from fastapi import APIRouter, HTTPException

router = APIRouter()


@router.get("/industry/snapshot")
def industry_snapshot(province: str = "All", rate: str = "day", window: int = 12, size: str = "all", kind: str = "all",
                       operator: str = ""):
    """The whole industry at a glance: figures by province, production by province, top operators, the activity over
    the window (rising, declining, buyers, sellers, new wells...), the latest transfers and the next land sales.
    province = All or a province code; rate = day (avg boe/d) or month (boe/mo); window = 3, 6 or 12 months;
    size = all / large / mid / small, kind = all / public / private and operator (a company group's name) narrow the
    operator lists."""
    from ..pages import snapshot_page
    try:
        return snapshot_page.snapshot(province, rate, window, size, kind, operator)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except LookupError as e:
        raise HTTPException(404, str(e))
