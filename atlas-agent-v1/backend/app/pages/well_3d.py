"""PROTOTYPE: a well's 3D view from a client workbook (the sheet layout of TQN CAROL 12-18-34-5_DataBase.xlsx:
WellSurvey, Formations, FluidLosses, StripLog, WellLog, TreatmentSummary). Client data: the workbooks live in
data/well_data/ (git-ignored) with index.json = {map well id: {"file", "uwi"}}; nothing goes into the database yet.

Positions: the survey's X / Y offsets are taken as east / north of the surface location in metres (an assumption, to
confirm with the data's supplier) and TVD as depth; anything given by measured depth (formations, stages, logs,
losses) is placed on the path by interpolating the survey."""
import bisect
import json
import os
import re
import threading
from ...core.config import DATA_DIR

WELL_DATA_DIR = os.path.join(DATA_DIR, "well_data")
MISSING = -999.25          # the LAS convention for "no value", used by the WellLog sheet
LOG_STEP_M = 1.0           # log samples kept every metre along the hole (the sheet has one every 0.2 m)
LOG_CURVES = {"Gamma": "Gamma (API)", "TotalGas": "Total gas (units)", "ROP": "Rate of penetration (m/h)"}
# the composite log's curves, at the sheet's own resolution: gamma, ROP, total gas and the mud-gas components
TRACK_CURVES = ["Gamma", "ROP", "TotalGas", "C1", "C2", "C3", "C4", "C5"]
# the sheets the Data tab can show, as they are in the workbook
SHEETS = ["WellSurvey", "Formations", "FluidLosses", "TreatmentSummary", "HVFR_Gummy_per_Stage", "StripLog", "WellLog"]
_cache, _lock = {}, threading.Lock()
# rock types (the strip log's codes) and, for formations the strip log doesn't describe, the words in a formation's name
ROCK_CODES = ("SS", "SLTST", "SHALE", "SHGY")
MIN_ROCK_CELLS = 20  # strip-log cells a formation needs before its rock type is taken from them
ROCK_NAMES = [("COAL", re.compile(r"\bcoal", re.I)), ("SHALE", re.compile(r"\bshale", re.I)),
              ("SS", re.compile(r"\b(ss|sd|sand|sandstone)\b", re.I))]


def _index():
    try:
        with open(os.path.join(WELL_DATA_DIR, "index.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def available():
    """The map well ids that have a 3D view (a workbook in data/well_data/)."""
    return sorted(k for k, v in _index().items() if os.path.isfile(os.path.join(WELL_DATA_DIR, v.get("file", ""))))


def _num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if x == MISSING else x


def _rows(wb, sheet):
    rows = list(wb[sheet].iter_rows(values_only=True)) if sheet in wb.sheetnames else []
    if not rows:
        return [], []
    head = [str(h).strip() if h is not None else "" for h in rows[0]]
    return head, [r for r in rows[1:] if any(v is not None for v in r)]


def _path(wb):
    """The survey as [md, east, north, tvd] points, measured depth increasing."""
    head, rows = _rows(wb, "WellSurvey")
    col = {h.split("[")[0].split("(")[0].strip().lower(): i for i, h in enumerate(head)}
    md, tvd = col.get("md", 0), next((i for h, i in col.items() if h.startswith("true vertical")), 1)
    north, east = col.get("y", 2), col.get("x", 3)
    pts = [(_num(r[md]), _num(r[east]), _num(r[north]), _num(r[tvd])) for r in rows]
    return sorted(p for p in pts if None not in p)


def _at(path, mds, md):
    """[east, north, tvd] at a measured depth (linear between survey points; clamped to the survey's ends)."""
    i = bisect.bisect_left(mds, md)
    if i <= 0:
        return list(path[0][1:])
    if i >= len(path):
        return list(path[-1][1:])
    (m0, *a), (m1, *b) = path[i - 1], path[i]
    t = (md - m0) / (m1 - m0) if m1 > m0 else 0
    return [round(a[k] + t * (b[k] - a[k]), 2) for k in range(3)]


def _build(path_file):
    import openpyxl
    wb = openpyxl.load_workbook(path_file, read_only=True, data_only=True)
    path = _path(wb)
    mds = [p[0] for p in path]
    td = mds[-1] if mds else 0
    # formations: each from its top to the next formation's top (the last to total depth)
    _, frows = _rows(wb, "Formations")
    tops = sorted((_num(r[1]), str(r[0]).strip()) for r in frows if _num(r[1]) is not None and r[0])
    formations = [{"name": name, "top_md": top, "base_md": tops[k + 1][0] if k + 1 < len(tops) else td}
                  for k, (top, name) in enumerate(tops)]
    # frac stages (TreatmentSummary rows described "Frac")
    head, trows = _rows(wb, "TreatmentSummary")
    c = {h: i for i, h in enumerate(head)}
    pick = lambda r, name: r[c[name]] if name in c else None
    stages = []
    for r in trows:
        if str(pick(r, "Description") or "").strip().lower() != "frac" or _num(pick(r, "Interval Top, m")) is None:
            continue
        md = _num(pick(r, "Interval Top, m"))
        date = pick(r, "Zone Date")
        start = _num(pick(r, "Start Time:, hh:mm"))  # Excel's time of day: a fraction of the day
        stages.append({"zone": pick(r, "Zone"), "md": md, "xyz": _at(path, mds, md),
                       "date": date.date().isoformat() if hasattr(date, "date") else (str(date) if date else None),
                       "start": f"{int(start * 24):02d}:{round(start * 1440) % 60:02d}" if start is not None and 0 <= start < 1 else None,
                       "formation": pick(r, "Formation"),
                       "proppant_t": _num(pick(r, "Pumped Proppant Total, T")),
                       "clean_m3": _num(pick(r, "Clean Total, m³")),
                       "pressure_avg_mpa": _num(pick(r, "Pressures_Average, MPa")),
                       "pressure_max_mpa": _num(pick(r, "Pressures_Maximum, MPa")),
                       "rate_avg_m3min": _num(pick(r, "Fluid Rate_Combined Rate @ Wellhead Average, m³/min")),
                       "isip_mpa": _num(pick(r, "Pressures_Post ISIP, MPa"))})
    # logs: one sample per LOG_STEP_M of measured depth (the first in each step), -999.25 as no value
    head, lrows = _rows(wb, "WellLog")
    c = {h.lstrip("#"): i for i, h in enumerate(head)}
    curves = {k: [] for k in LOG_CURVES if k in c}
    log_md, last = [], None
    for r in lrows:
        md = _num(r[c.get("Depth", 0)])
        if md is None or (last is not None and md < last + LOG_STEP_M):
            continue
        last = md
        log_md.append(md)
        for k in curves:
            curves[k].append(_num(r[c[k]]))
    # porosity from the strip log: the mean of its cells per depth interval, on the same 1 m steps
    head, srows = _rows(wb, "StripLog")
    c = {h: i for i, h in enumerate(head)}
    poro = {}
    if "MD Top (m)" in c and "Porosity (%)" in c:
        for r in srows:
            md, p = _num(r[c["MD Top (m)"]]), _num(r[c["Porosity (%)"]])
            if md is not None and p is not None:
                poro.setdefault(int(md // LOG_STEP_M), []).append(p)
    if poro and log_md:
        curves["Porosity"] = [(lambda v: round(sum(v) / len(v), 2) if v else None)(poro.get(int(m // LOG_STEP_M)))
                              for m in log_md]
    # the composite log: every sample of the gamma, ROP and mud-gas curves (-999.25 = no value)
    head, lrows = _rows(wb, "WellLog")
    c = {h.lstrip("#"): i for i, h in enumerate(head)}
    track = {k: [] for k in TRACK_CURVES if k in c}
    track_md = []
    for r in lrows:
        md = _num(r[c.get("Depth", 0)])
        if md is None:
            continue
        track_md.append(md)
        for k in track:
            track[k].append(_num(r[c[k]]))
    # lithology from the strip log: per 0.5 m interval, how many of its cuttings cells are each rock type, the mean
    # visual porosity and the best show evaluation
    head, srows = _rows(wb, "StripLog")
    c = {h: i for i, h in enumerate(head)}
    lith, order = {}, []
    if {"MD Top (m)", "MD Base (m)", "Lithology"} <= set(c):
        for r in srows:
            top, base = _num(r[c["MD Top (m)"]]), _num(r[c["MD Base (m)"]])
            if top is None or base is None:
                continue
            code = str(r[c["Lithology"]] or "").strip() or "Not described"
            if code not in order:
                order.append(code)
            row = lith.setdefault((top, base), {"counts": {}, "poro": [], "eval": set()})
            row["counts"][code] = row["counts"].get(code, 0) + 1
            p = _num(r[c["Porosity (%)"]]) if "Porosity (%)" in c else None
            if p is not None:
                row["poro"].append(p)
            e = str(r[c["Evaluation"]] or "").strip() if "Evaluation" in c else ""
            if e:
                row["eval"].add(e)
    rank = {"Good": 3, "Fair": 2, "Poor": 1, "None": 0}
    lithology = {"codes": order, "rows": [
        [top, base, [v["counts"].get(k, 0) for k in order],
         round(sum(v["poro"]) / len(v["poro"]), 2) if v["poro"] else None,
         max(v["eval"], key=lambda e: rank.get(e, 0)) if v["eval"] else None]
        for (top, base), v in sorted(lith.items())]}
    # each formation's rock type: from the strip log's cuttings where it describes the formation (the most common rock
    # type of its cells, with each type's share), else from the formation's name (Shale, Sand / Sd / Ss, Coal), else none
    for f in formations:
        counts = {}
        for (top, base), v in lith.items():
            if f["top_md"] <= top < f["base_md"]:
                for code, n in v["counts"].items():
                    if code in ROCK_CODES:
                        counts[code] = counts.get(code, 0) + n
        total = sum(counts.values())
        if total >= MIN_ROCK_CELLS:
            code = max(counts, key=counts.get)
            f["rock"] = {"code": code, "source": "strip log",
                         "shares": {k: round(v / total, 3) for k, v in sorted(counts.items(), key=lambda kv: -kv[1])}}
        else:
            code = next((c for c, pattern in ROCK_NAMES if pattern.search(f["name"])), None)
            f["rock"] = {"code": code, "source": "name"} if code else None
    # drilling fluid losses as measured-depth intervals
    head, frows = _rows(wb, "FluidLosses")
    c = {h: i for i, h in enumerate(head)}
    losses = []
    for r in frows:
        a, b = _num(r[c.get("Start Depth (mKB)", 2)]), _num(r[c.get("End Depth (mKB)", 3)])
        if a is not None and b is not None:
            d = r[c.get("Date", 0)]
            losses.append({"from_md": a, "to_md": b, "volume_m3": _num(r[c.get("Volume (m³)", 1)]),
                           "date": d.date().isoformat() if hasattr(d, "date") else None})
    sheet_names = [n for n in SHEETS if n in wb.sheetnames]
    wb.close()
    labels = {**LOG_CURVES, "Porosity": "Porosity (%, strip log)"}
    return {"path": [[round(m, 2), round(e, 2), round(n, 2), round(t, 2)] for m, e, n, t in path],
            "td_md": td, "max_tvd": max((p[3] for p in path), default=0),
            "formations": formations, "stages": stages, "losses": losses, "lithology": lithology,
            "track": {"md": track_md, "curves": track},
            "sheets": sheet_names,
            "log": {"md": log_md, "curves": curves, "labels": {k: labels[k] for k in curves},
                    "xyz": [_at(path, mds, m) for m in log_md]}}


LOG_PARTS = ("track", "lithology")  # sent by well_logs (the Log tab), not with the 3D view


def well_3d(map_id):
    """One well's 3D view data, or None when it has no workbook. Kept until the workbook file changes."""
    data = _well(map_id)
    return None if data is None else {k: v for k, v in data.items() if k not in LOG_PARTS}


def well_logs(map_id):
    """The composite log's data (every log sample, the lithology intervals, the formations and stages to mark), or
    None."""
    data = _well(map_id)
    return None if data is None else {k: data[k] for k in (*LOG_PARTS, "formations", "stages", "td_md", "id")}


def _well(map_id):
    entry = _index().get(map_id)
    if not entry:
        return None
    path_file = os.path.join(WELL_DATA_DIR, entry.get("file", ""))
    if not os.path.isfile(path_file):
        return None
    key = (map_id, os.path.getmtime(path_file))
    with _lock:
        if _cache.get("key") != key:
            _cache.clear()
            _cache.update(key=key, data={**_build(path_file), "id": map_id, "uwi": entry.get("uwi"),
                                         "source": entry.get("file")})
        return _cache["data"]


def sheet(map_id, name):
    """One of the workbook's sheets as it is ({"columns", "rows"}; dates as ISO text, -999.25 as blank), for the Data
    tab; None when the well or the sheet isn't there."""
    entry = _index().get(map_id)
    if not entry or name not in SHEETS:
        return None
    path_file = os.path.join(WELL_DATA_DIR, entry.get("file", ""))
    if not os.path.isfile(path_file):
        return None
    import openpyxl
    wb = openpyxl.load_workbook(path_file, read_only=True, data_only=True)
    try:
        if name not in wb.sheetnames:
            return None
        head, rows = _rows(wb, name)
    finally:
        wb.close()
    keep = [i for i, h in enumerate(head) if h]
    plain = lambda v: (v.isoformat() if hasattr(v, "isoformat") else None if v == MISSING else
                       round(v, 6) if isinstance(v, float) else v)
    return {"name": name, "columns": [head[i] for i in keep], "rows": [[plain(r[i]) if i < len(r) else None for i in keep]
                                                                       for r in rows]}
