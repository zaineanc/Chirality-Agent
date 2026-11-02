# Shared by the route files: answers as gzipped JSON, and a target-list name's company group.
import gzip
import json
from fastapi import HTTPException, Response

def _json(request, data):
    """`data` as JSON, gzipped when the browser accepts it (the pages' tables are megabytes of JSON)."""
    body = json.dumps(data, separators=(",", ":")).encode()
    if "gzip" in request.headers.get("accept-encoding", ""):
        return Response(gzip.compress(body, compresslevel=6), media_type="application/json",
                        headers={"Content-Encoding": "gzip"})
    return Response(body, media_type="application/json")


def _target_codes(target):
    """(group name, BA codes) of a target-list name: its whole company group; 404 if it isn't on the list."""
    from ...pipeline.step5_monthly.monthly import target_groups
    from ...core.targets import load_target_operators
    chosen = [t for t in load_target_operators() if t["name"] == target]
    if not chosen:
        raise HTTPException(status_code=404, detail=f"{target!r} isn't on the target list.")
    _, group_name, codes = target_groups(chosen)[0]
    return group_name, codes
