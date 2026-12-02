# The Benchmarks dashboard store: each account's own tiles (docs/superpowers/specs/2026-12-02-benchmark-dashboard-design.md).
# A tile = {"metric", "chart", "x" (the cross-plot's X metric)} or {"chart": "league"} (the Ranking). Kept in
# dashboards.json beside the SQLite file (a DB copy keeps its own), keyed by the account id. Nothing saved = None: the
# frontend shows its built-in default, so Reset is a delete.
import json
import os
import threading
from ...core.config import DATA_DIR
from ...db import get_engine

MAX_TILES = 6
CHARTS = ("box", "histogram", "cross", "years", "wells", "count")
LEAGUE = "league"   # the Ranking: no metric
_lock = threading.Lock()


def store_path():
    """dashboards.json beside the SQLite file (data/ for Atlas's own database), else in data/."""
    engine = get_engine()
    if engine.dialect.name == "sqlite" and engine.url.database not in (None, "", ":memory:"):
        return os.path.join(os.path.dirname(os.path.abspath(engine.url.database)), "dashboards.json")
    return os.path.join(DATA_DIR, "dashboards.json")


def _read():
    try:
        with open(store_path(), encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return {}


def _write(data):
    path = store_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp = path + ".tmp"
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(temp, path)   # a crash never leaves half a file


def clean_tiles(tiles):
    """The tiles as stored, or a ValueError naming what is wrong: at most MAX_TILES, known charts and metrics."""
    from .bc_benchmark import METRICS   # lazy: pandas
    known = {m[0] for m in METRICS}
    if not isinstance(tiles, list) or len(tiles) > MAX_TILES:
        raise ValueError(f"A dashboard holds at most {MAX_TILES} tiles")
    cleaned = []
    for tile in tiles:
        if not isinstance(tile, dict):
            raise ValueError("A tile is an object")
        chart = tile.get("chart")
        if chart == LEAGUE:
            cleaned.append({"chart": LEAGUE})
            continue
        if chart not in CHARTS:
            raise ValueError(f"Unknown chart {chart!r}")
        if tile.get("metric") not in known:
            raise ValueError(f"Unknown metric {tile.get('metric')!r}")
        row = {"metric": tile["metric"], "chart": chart}
        if chart == "cross" and tile.get("x") is not None:
            if tile["x"] not in known:
                raise ValueError(f"Unknown X metric {tile['x']!r}")
            row["x"] = tile["x"]
        cleaned.append(row)
    return cleaned


def get(account_id):
    """The account's saved tiles, or None (never saved, or reset)."""
    return _read().get(account_id)


def put(account_id, tiles):
    cleaned = clean_tiles(tiles)
    with _lock:
        data = _read()
        data[account_id] = cleaned
        _write(data)
    return cleaned


def reset(account_id):
    with _lock:
        data = _read()
        if data.pop(account_id, None) is not None:
            _write(data)
