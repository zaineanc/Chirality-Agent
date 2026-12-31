"""The Areas page: every operator's production by area (pages/industry.py's facility volumes, each facility in its area:
Petrinex field, SK pool, BC area, else its township), ranked across operators by each province's own latest month.

area_list(): every area that produced in its province's last SPARK_MONTHS months, compactly (operator names once,
rows as arrays): its boe per month over those months (in the month, not per day), the facilities reporting in the
latest month and the operators producing in it, largest first, with their boe.
area_detail(name, province): one area's months since the data starts, each operator's boe per month and facilities,
and its largest facilities (latest, the month before and a year earlier).
Prepared once per industry build (~2 s), then each call is a few milliseconds."""
import threading
import time

import pandas as pd

from . import industry

SPARK_MONTHS = 24     # the list's months per province (its sparklines, MoM and YoY)
FACILITY_ROWS = 100   # an area's largest facilities listed
UNKNOWN = "Unknown"   # a facility with neither an area nor a township
TARGET_SECONDS = 60   # the target links are kept this long (reading the target list's groups takes ~0.3 s)

_cache = {}
_lock = threading.Lock()
_linked = {}


def _prepare():
    """Every facility-month with its area, grouped once: the list's rows, the operator names and each operator's
    BA codes (for the target links), each province's months, and the row positions of every (province, area)."""
    prod = industry.production()
    facts = industry.facilities()
    frame = prod[["month", "province", "facility_id", "operator_ba", "operator", "boe"]].copy()
    area_of = dict(zip(facts.facility_id, facts.area))
    frame["area"] = frame.facility_id.map(area_of).fillna(UNKNOWN)
    frame = frame.reset_index(drop=True)

    months = {}
    for province, values in frame.groupby("province").month:
        months[province] = sorted(values.unique())
    codes = frame.groupby("operator").operator_ba.unique().to_dict()

    # the list: each province's last SPARK_MONTHS months
    names, index_of = [], {}
    rows = []
    spark_of = {}
    for province, all_months in months.items():
        window = all_months[-SPARK_MONTHS:]
        latest = all_months[-1]
        # the window's calendar months, so a month with no report anywhere still has its place
        spark = _calendar(latest, SPARK_MONTHS)
        part = frame[(frame.province == province) & (frame.month >= window[0])]
        monthly = part.groupby(["area", "month"]).boe.sum().unstack("month").reindex(columns=spark, fill_value=0.0)
        monthly = monthly.fillna(0.0)
        last = part[part.month == latest]
        facilities = last.groupby("area").facility_id.nunique().to_dict()
        by_operator = last.groupby(["area", "operator"]).boe.sum().reset_index()
        by_operator = by_operator.sort_values(["area", "boe"], ascending=[True, False])
        operators = {}
        for area, group in by_operator.groupby("area", sort=False):
            ids = []
            for name in group.operator:
                if name not in index_of:
                    index_of[name] = len(names)
                    names.append(name)
                ids.append(index_of[name])
            operators[area] = (ids, [round(float(v)) for v in group.boe])
        for area, values in monthly.iterrows():
            ints = [round(float(v)) for v in values]
            if not any(ints):
                continue
            ids, boe = operators.get(area, ([], []))
            rows.append([area, province, ints, int(facilities.get(area, 0)), ids, boe])
        spark_of[province] = {"latest": latest, "months": spark}
    rows.sort(key=lambda r: (-r[2][-1], r[0]))

    labels = facts.set_index("facility_id")[["label", "subtype", "location", "wells"]]
    return {"source": prod, "frame": frame, "months": months, "codes": codes, "names": names, "rows": rows,
            "spark": spark_of, "groups": frame.groupby(["province", "area"]).indices,
            "lookup": {(p, a.lower()): a for p, a in frame[["province", "area"]].drop_duplicates().itertuples(index=False)},
            "labels": labels}


def _calendar(latest, n):
    """The n calendar months ending at latest ("YYYY-MM")."""
    year, month = int(latest[:4]), int(latest[5:7])
    out = []
    for _ in range(n):
        out.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return out[::-1]


def _data():
    prod = industry.production()
    with _lock:
        if _cache.get("source") is not prod:
            prepared = _prepare()
            _cache.clear()
            _cache.update(prepared)
        return _cache


def _targets_by_code():
    """industry.targets_by_code(), kept TARGET_SECONDS so every page call doesn't read the target list again."""
    now = time.monotonic()
    if _linked.get("at") is None or now - _linked["at"] > TARGET_SECONDS:
        _linked.update(at=now, codes=industry.targets_by_code())
    return _linked["codes"]


def _target_of(names, codes):
    """Each operator's target-list name (any of its BA codes on the list), else None."""
    linked = _targets_by_code()
    out = []
    for name in names:
        found = None
        for code in codes.get(name, []):
            if code in linked:
                found = linked[code]
                break
        out.append(found)
    return out


def area_list(province=None):
    """Every area that produced in its province's last SPARK_MONTHS months (see the module's docstring), largest
    first; one province only when given. groups = each operator name's company groups (pages/groups.py; a name filed
    under several codes can be in more than one), for the site's chosen operator: the page narrows its lists by it
    itself, so the shares stay of the whole province."""
    from .groups import by_code
    d = _data()
    rows = d["rows"]
    if province:
        rows = [r for r in rows if r[1] == province]
    by = by_code()
    groups = [sorted({by.get(c) for c in d["codes"].get(name, [])} - {None}) for name in d["names"]]
    return {"provinces": d["spark"], "operators": d["names"], "targets": _target_of(d["names"], d["codes"]),
            "groups": groups,
            "fields": ["name", "province", "values", "facilities", "operators", "operator_boe"], "rows": rows}


def _value_at(series, month):
    """A month's boe from a month-indexed series: 0 when it didn't report that month, None when the province's data
    doesn't reach it (month None)."""
    if month is None:
        return None
    if month not in series.index:
        return 0
    return round(float(series[month]))


def _shifted(months, latest, back):
    """The month `back` months before latest, if the province has it."""
    target = _calendar(latest, back + 1)[0]
    if target in months:
        return target
    return None


def area_detail(name, province):
    """One area (any case), or None when the province has no such area (see the module's docstring)."""
    d = _data()
    area = d["lookup"].get((province, str(name).strip().lower()))
    if area is None:
        return None
    part = d["frame"].iloc[d["groups"][(province, area)]]
    all_months = d["months"][province]
    latest = all_months[-1]
    months = [m for m in _calendar_span(all_months[0], latest) if m >= part.month.min()]

    monthly = part.groupby(["operator", "month"]).boe.sum().unstack("month").reindex(columns=months).fillna(0.0)
    last = part[part.month == latest]
    reporting = last.groupby("operator").facility_id.nunique().to_dict()
    order = sorted(monthly.index, key=lambda n: (-monthly.loc[n, latest], -monthly.loc[n].sum(), n))
    targets = _target_of(order, d["codes"])
    operators = [{"name": n, "target": t, "values": [round(float(v)) for v in monthly.loc[n]],
                  "facilities": int(reporting.get(n, 0))} for n, t in zip(order, targets)]

    prev, year = _shifted(all_months, latest, 1), _shifted(all_months, latest, 12)
    by_facility = part.groupby(["facility_id", "month"]).boe.sum()
    owner = part.sort_values("month").groupby("facility_id").operator.last()
    shown = [m for m in (latest, prev, year) if m]
    recent = part[part.month.isin(shown)].groupby("facility_id").boe.sum()
    latest_boe = part[part.month == latest].groupby("facility_id").boe.sum()
    ranked = sorted(recent.index, key=lambda f: (-latest_boe.get(f, 0.0), -recent[f], f))[:FACILITY_ROWS]
    owner_targets = dict(zip(owner.index, _target_of(list(owner), d["codes"])))
    facilities = []
    for fid in ranked:
        series = by_facility.loc[fid]
        facts = {}
        if fid in d["labels"].index:
            facts = d["labels"].loc[fid].to_dict()
        wells = facts.get("wells")
        if wells is not None and pd.notna(wells):
            wells = int(wells)
        else:
            wells = None
        facilities.append({"id": fid, "label": _text(facts.get("label")) or fid, "type": _text(facts.get("subtype")),
                           "location": _text(facts.get("location")), "wells": wells, "operator": owner[fid],
                           "target": owner_targets.get(fid), "latest": _value_at(series, latest) or 0,
                           "prev": _value_at(series, prev), "year": _value_at(series, year)})
    is_township = area.startswith("Twp ") or area == UNKNOWN
    return {"name": area, "province": province, "latest": latest, "months": months, "map": not is_township,
            "operators": operators, "facilities": facilities}


def _text(value):
    """A fact as text, None for a blank (NaN isn't JSON)."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    return str(value)


def _calendar_span(first, latest):
    """The calendar months from first to latest."""
    out = []
    year, month = int(first[:4]), int(first[5:7])
    while f"{year:04d}-{month:02d}" <= latest:
        out.append(f"{year:04d}-{month:02d}")
        month += 1
        if month == 13:
            year, month = year + 1, 1
    return out


def warm():
    """Prepare once (after industry.warm), so the page's first visit doesn't wait."""
    _data()
