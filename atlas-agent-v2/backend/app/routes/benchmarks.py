# The Benchmarks page: an operator's BC wells against its peers, and each account's dashboard tiles.
from fastapi import APIRouter, Body, HTTPException, Request
from .common import _json, _target_codes

router = APIRouter()


@router.get("/data/bc-benchmark")
def bc_benchmark(request: Request, target: str, formation: str | None = None, field: str | None = None,
                 first_year: int | None = None, last_year: int | None = None, names: bool = False, well: str | None = None):
    """The Benchmarks page: a target-list operator's (whole company group's) BC horizontal wells against a peer group
    (target formation x field x spud years) on drilling, completion and first-year production metrics
    (pages/bc_benchmark.py); peers anonymized unless `names`; `well` (WA number) adds one of its wells against the other
    operators' wells."""
    from ..pages import bc_benchmark
    from .auth import require_account, member_limits
    member_limits(require_account(request), target)   # mock sign-in: a member benchmarks its own operator
    group_name, codes = _target_codes(target)
    return _json(request, {"target": target, **bc_benchmark.benchmark(codes, group_name, formation or None, field or None, first_year,
                                                         last_year, names, well or None)})


@router.get("/data/bench-dashboard")
def bench_dashboard(request: Request):
    """The signed-in account's Benchmarks dashboard tiles (pages/dashboards.py); null = the built-in default."""
    from ..pages import dashboards
    from .auth import require_account
    return {"tiles": dashboards.get(require_account(request)["id"])}


@router.put("/data/bench-dashboard")
def save_bench_dashboard(request: Request, body: dict = Body(...)):
    """Save the account's tiles (at most 6, known charts and metrics; 422 otherwise)."""
    from ..pages import dashboards
    from .auth import require_account
    account = require_account(request)
    try:
        return {"tiles": dashboards.put(account["id"], body.get("tiles"))}
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.delete("/data/bench-dashboard")
def reset_bench_dashboard(request: Request):
    """Forget the account's tiles: it sees the built-in default again."""
    from ..pages import dashboards
    from .auth import require_account
    dashboards.reset(require_account(request)["id"])
    return {"tiles": None}
