"""A map selection (picked wells and facilities, or drawn shapes): its totals, the details panel's mixes and
liability list, Compare by operator group, the wells inside shapes and the export zip."""
import io
import zipfile
from datetime import date, timedelta
import numpy as np
import pandas as pd
from ...core.metrics import BBL_PER_M3
from .map_compare import compare_wells, PICKS_MAX
from .map_data import as_text, json_safe, matrix_rows, status_keep, wells_mask, INCIDENT_YEARS, inside
from .map_well_facts import well_extra
from . import map_data as M  # get_engine / _data through the module: the tests patch them there


def check_shapes(shapes):
    """Raises ValueError for a shape with fewer than 3 points or coordinates off the globe."""
    for shape in shapes:
        if len(shape) < 3:
            raise ValueError("a shape needs at least 3 points")
        for point in shape:
            if len(point) != 2 or not (-180 <= point[0] <= 180 and -90 <= point[1] <= 90):
                raise ValueError(f"not a longitude, latitude pair: {point}")


def selection_masks(d, wells, facilities, shapes, codes, statuses=None, layers=None, province=None, formation=None, field=None, rate=None, top=None, has=None,
            facility_statuses=None, pipeline_statuses=None):
    """Masks over the cached wells, facilities and incidents for a selection, plus one well mask per shape. Only what
    the map shows counts: `codes` (an operator filter), `statuses` (the wells' statuses shown) and `layers` (the layers
    switched on); None = no such filter."""
    w, f, i = d["wells"], d["facilities"], d["incidents"]
    in_shapes = lambda df: [inside(df.longitude.values.astype(float), df.latitude.values.astype(float), s) for s in shapes]
    w_shapes, f_shapes, i_shapes = in_shapes(w), in_shapes(f), in_shapes(i)
    # the points picked by id, plus those inside any shape (incidents are only ever picked by a shape)
    w_mask = w.id.isin(wells).values
    f_mask = f.facility_id.isin(facilities).values
    i_mask = np.zeros(len(i), dtype=bool)
    if shapes:
        w_mask = w_mask | np.logical_or.reduce(w_shapes)
        f_mask = f_mask | np.logical_or.reduce(f_shapes)
        i_mask = np.logical_or.reduce(i_shapes)
    def shown(layer, df, operator):
        if layers is None or layer in layers:
            keep = np.ones(len(df), dtype=bool)
        else:
            keep = np.zeros(len(df), dtype=bool)  # its layer is off: none of its points count
        if codes is not None:
            keep &= df[operator].isin(codes).values
        if province is not None:
            keep &= (df.province == province).values
        sm = status_keep(df, layer, statuses, facility_statuses, pipeline_statuses)
        if sm is not None:
            keep &= sm
        if layer == "wells" and (formation or field or rate or top or has):
            keep &= wells_mask(d, formation, field, rate, top, has, codes, province)
        return keep
    w_keep, f_keep = shown("wells", w, "operator"), shown("facilities", f, "operator_ba")
    i_mask &= shown("incidents", i, "operator_ba")
    # pipelines: those with a route point inside a drawn area (counted whole)
    pipes, points = d["pipelines"], d["pipe_points"]
    p_mask = np.zeros(len(pipes), dtype=bool)
    if shapes and len(points["seg"]):
        box = [(min(p[0] for p in s), min(p[1] for p in s), max(p[0] for p in s), max(p[1] for p in s)) for s in shapes]
        near = np.logical_or.reduce([(points["lon"] >= b[0]) & (points["lon"] <= b[2]) & (points["lat"] >= b[1])
                                     & (points["lat"] <= b[3]) for b in box])
        idx = np.flatnonzero(near)
        hit = np.logical_or.reduce([inside(points["lon"][idx], points["lat"][idx], s) for s in shapes])
        p_mask[np.unique(points["seg"][idx[hit]])] = True
    p_mask &= shown("pipelines", pipes, "operator")
    return (w_mask & w_keep, f_mask & f_keep, i_mask, [m & w_keep for m in w_shapes], [m & f_keep for m in f_shapes],
            p_mask)


def selection(wells, facilities, shapes, codes=None, statuses=None, layers=None, province=None, formation=None, field=None, rate=None, top=None, has=None,
              facility_statuses=None, pipeline_statuses=None):
    """Combined numbers for the listed well and facility IDs plus everything inside any of `shapes` ([[lon, lat], ...]
    each), of what the map shows (see selection_masks); a point in several counts once. Production is the wells'
    (well_production), never facility totals."""
    check_shapes(shapes)
    return json_safe(_selection(wells, facilities, shapes, codes, statuses, layers, province, formation, field, rate, top, has,
                             facility_statuses, pipeline_statuses))


def _pipe_kind(pipes):
    """A pipeline's kind for a selection's lengths: its type (BC, SK), else its substance (Alberta gives no type)."""
    return as_text(pipes.line_type).fillna(as_text(pipes.substance)).fillna("Other")


def _selection(wells, facilities, shapes, codes, statuses, layers, province=None, formation=None, field=None, rate=None, top=None, has=None,
               facility_statuses=None, pipeline_statuses=None):
    d = M._data()
    w_mask, f_mask, i_mask, w_shapes, f_shapes, p_mask = selection_masks(d, wells, facilities, shapes, codes, statuses, layers,
                                                                 province, formation, field, rate, top, has, facility_statuses,
                                                                 pipeline_statuses)
    chosen_pipes = d["pipelines"][p_mask]
    by_type = (chosen_pipes.groupby(_pipe_kind(chosen_pipes)).length_m.sum() / 1000).sort_values(ascending=False)
    w, m, days, latest = d["wells"], d["matrix"], d["days"], d["latest"]
    rows = matrix_rows(d, w_mask)
    chosen = w[w_mask]
    latest_boe = 0.0
    if latest:
        latest_boe = float(m[rows, -1].sum() / days[-1])

    def latest_boe_day(mask):  # the boe/day of those wells in the latest month (0 with no production data)
        if not latest:
            return 0.0
        return round(float(m[matrix_rows(d, mask), -1].sum() / days[-1]), 1)

    since = (date.today() - timedelta(days=INCIDENT_YEARS * 365)).isoformat()
    incidents = d["incidents"][i_mask]
    selected_facilities = set(d["facilities"].facility_id[f_mask])
    by_operator = chosen.groupby("operator").boe_12m.sum()
    total = by_operator.sum()
    operators = [[c, d["operators"].get(c, [c])[0], round(float(v / total), 4)]
                 for c, v in by_operator.sort_values(ascending=False).items() if total and v > 0]
    return {
        "totals": {"wells": int(w_mask.sum()), "by_status": as_text(chosen.status).value_counts().to_dict(),
                   "dormant": int(chosen.dormant.sum()), "facilities": int(f_mask.sum()),
                   "boe_day_latest": round(latest_boe, 1), "incidents_5y": int((incidents.date >= since).sum()),
                   "moves_since_2022": int(d["moves"].facility_id.isin(selected_facilities).sum()),
                   "pipeline_km": round(float(chosen_pipes.length_m.sum()) / 1000, 1), "unplaced": 0},
        "pipelines": [[t, round(float(km), 1)] for t, km in by_type.items() if km > 0],
        "latest_month": latest,
        "monthly": {"months": d["months"], "boe_day": [round(float(v), 1) for v in m[rows].sum(axis=0, dtype=np.float64) / days]},
        "operators": operators,
        "shapes": [{"wells": int(ws.sum()), "facilities": int(fs.sum()), "boe_day_latest": latest_boe_day(ws)}
                   for ws, fs in zip(w_shapes, f_shapes)],
    }


TOP_WELLS = 10


TOP_OPERATORS = 5


def selection_details(wells, facilities, shapes, codes=None, statuses=None, layers=None, province=None, formation=None, field=None, rate=None, top=None, has=None,
                      facility_statuses=None, pipeline_statuses=None):
    """The selection's "More details": monthly volumes per product (per day: oil and condensate in bbl, gas in 10³m³,
    water in m³, boe) and wells reporting; the largest operators' monthly boe/day; formation shares (last 12 months);
    the largest wells; facilities by type; incidents (5 years) and operator changes since 2022 (month × seller
    × buyer), for the same selection as `selection`."""
    check_shapes(shapes)
    return json_safe(_selection_details(wells, facilities, shapes, codes, statuses, layers, province, formation, field, rate, top, has,
                                     facility_statuses, pipeline_statuses))


FLUID_NAMES = {"CR-OIL": "Oil", "OIL": "Oil", "GAS": "Gas", "WATER": "Water", "CR-BIT": "Bitumen", "BIT": "Bitumen",
               "COND": "Condensate", "CO2": "CO2", "STEAM": "Steam", "LIQ": "Liquids"}


MIX_TOP = 12  # bars per breakdown; the rest go into "Other"


def _fluid_name(code):
    """A well's fluid code as a word ("CR-OIL" → "Oil"); a code without a known name stays as filed; blank stays blank."""
    if not isinstance(code, str):
        return code
    return FLUID_NAMES.get(code, code)


def _counted(values, top=MIX_TOP):
    """[[label, n]] largest first, the rest summed into "Other" (blank values left out)."""
    counts = values.dropna()
    counts = counts[counts.astype(str).str.strip() != ""].value_counts()
    out = [[str(k), int(v)] for k, v in counts.head(top).items()]
    rest = int(counts.iloc[top:].sum())
    if rest:
        out.append(["Other", rest])
    return out


def _km_by(pipes, by, top=MIX_TOP):
    """[[label, km]] of the pipelines grouped by `by` (a series), largest first, the rest as "Other"."""
    km = (pipes.length_m.groupby(by.fillna("Other")).sum() / 1000).sort_values(ascending=False)
    km = km[km > 0]
    out = [[str(k), round(float(v), 1)] for k, v in km.head(top).items()]
    rest = float(km.iloc[top:].sum())
    if rest:
        out.append(["Other", round(rest, 1)])
    return out


def _mix(d, chosen, pipes, w_mask):
    """A selection's breakdowns for More details' Mix charts: its wells by fluid (Petrinex / BCER fluid, named), by
    drilling direction (the table's: any horizontal event = horizontal) and by formation (the formation filter's list:
    Alberta's pool formation, every one a Saskatchewan completion or a BC well produced from, so a well can count in
    several); its pipelines' km by status and by substance."""
    wf = d["well_formations"]
    in_selection = np.isin(wf.row.values, np.flatnonzero(w_mask))
    fluid = as_text(chosen.fluid).str.upper().map(_fluid_name)
    extra = well_extra(d)
    direction = pd.Series([(extra.get((p, n)) or (None, None))[1] for p, n in zip(chosen.province, chosen.licence_number)],
                          dtype=object)
    return {"wells_by_fluid": _counted(fluid), "wells_by_direction": _counted(direction),
            "wells_by_formation": _counted(as_text(wf.formation[in_selection])),
            "pipelines_by_status": _km_by(pipes, as_text(pipes.status_group)),
            "pipelines_by_substance": _km_by(pipes, as_text(pipes.substance))}


def _selection_details(wells, facilities, shapes, codes, statuses, layers, province=None, formation=None, field=None, rate=None, top=None, has=None,
                       facility_statuses=None, pipeline_statuses=None):
    d = M._data()
    w_mask, f_mask, i_mask, _, _, p_mask = selection_masks(d, wells, facilities, shapes, codes, statuses, layers, province, formation,
                                                   field, rate, top, has, facility_statuses, pipeline_statuses)
    days, m = d["days"], d["matrix"]
    rows = matrix_rows(d, w_mask)
    monthly = {"months": d["months"], **_monthly_products(d, rows)}
    chosen = d["wells"][w_mask]
    names = lambda c: d["operators"].get(c, [c])[0]
    top_ops = chosen.groupby("operator").boe_12m.sum().sort_values(ascending=False)
    top_ops = top_ops[top_ops > 0].head(TOP_OPERATORS)
    operators_monthly = [{"operator": c, "name": names(c),
                          "boe_day": [round(float(v), 1) for v in m[matrix_rows(d, w_mask & (d["wells"].operator == c).values)]
                                      .sum(axis=0, dtype=np.float64) / days]}
                         for c in top_ops.index]
    f = d["formations"]
    by_formation = f[f.prow.isin(rows)].groupby("formation").boe.sum().sort_values(ascending=False)
    share_total = by_formation.sum()
    best = chosen[chosen.boe_12m > 0].sort_values("boe_12m", ascending=False).head(TOP_WELLS)
    chosen_f = d["facilities"][f_mask]
    since = (date.today() - timedelta(days=INCIDENT_YEARS * 365)).isoformat()
    inc = d["incidents"][i_mask]
    inc = inc[inc.date >= since].sort_values("date", ascending=False)
    mv = d["moves"][d["moves"].facility_id.isin(set(chosen_f.facility_id))]
    mv = mv.groupby(["start_month", "previous", "operator_ba"], as_index=False).facility_id.nunique()
    return {
        "monthly": monthly, "operators_monthly": operators_monthly,
        "formations": [[n, round(float(v / share_total), 4)] for n, v in by_formation.items() if share_total and v > 0],
        "top_wells": [[r.id, r.well_name or r.label, names(r.operator), r.status, float(r.boe_day)] for r in best.itertuples()],
        "liability": _liability(d, chosen, names),
        "facilities_by_type": [[t, int(n)] for t, n in as_text(chosen_f.facility_type).fillna("Unknown").value_counts().items()],
        **_mix(d, chosen, d["pipelines"][p_mask], w_mask),
        "incidents": [{"id": r.key, "date": r.date, "product": r.substance, "volume_m3": r.volume_released,
                       "operator": r.operator_name} for r in inc.itertuples()],
        "moves": [{"month": r.start_month, "from": r.previous, "from_name": names(r.previous), "to": r.operator_ba,
                   "to_name": names(r.operator_ba), "facilities": int(r.facility_id)}
                  for r in mv.sort_values("start_month").itertuples()],
    }


LIABILITY_WELLS = 50  # the longest-inactive wells a selection lists


def _liability(d, chosen, names):
    """The selection's inactive (AB, Directive 013) and dormant (BC) wells, for its More details: how many, Alberta's
    non-compliant ones, years inactive (median, and 10+), the operators holding most, and the longest-inactive wells
    first ([id, name, operator, since, kind, status]). Empty counts without any."""
    x = d["dormant"]
    x = x[x.id.isin(set(chosen.id))]
    out = {"wells": int(len(x)), "ab_inactive": int((x.kind == "AB inactive").sum()),
           "ab_non_compliant": int(((x.kind == "AB inactive") & (as_text(x.status) == "Non Compliant")).sum()),
           "bc_dormant": int((x.kind == "BC dormant").sum()), "median_years": None, "over_10_years": 0,
           "by_operator": [], "oldest": []}
    if not len(x):
        return out
    since = pd.to_datetime(x.since, errors="coerce")
    years = (pd.Timestamp(date.today()) - since).dt.days / 365.25
    if years.notna().any():
        out["median_years"] = round(float(years.median()), 1)
        out["over_10_years"] = int((years >= 10).sum())
    held = x.groupby("operator").size().sort_values(ascending=False).head(TOP_OPERATORS)
    out["by_operator"] = [[names(c), int(n)] for c, n in held.items()]
    label = dict(zip(chosen.id, chosen.well_name.fillna(chosen.label)))
    oldest = x.assign(_since=since).sort_values("_since", na_position="last").head(LIABILITY_WELLS)
    out["oldest"] = [[r.id, label.get(r.id) or r.id, names(r.operator), r.since, r.kind, r.status]
                     for r in oldest.itertuples()]
    return out


def _monthly_products(d, rows):
    """The production matrices' rows summed per month, per day: boe, oil and condensate (bbl), gas (10³m³), water (m³),
    and the wells reporting."""
    days, m, p = d["days"], d["matrix"], d["products"]
    total = lambda k: p[k][rows].sum(axis=0, dtype=np.float64)
    per_day = lambda k, digits: [round(float(v), digits) for v in total(k) / days]
    return {"boe_day": [round(float(v), 1) for v in m[rows].sum(axis=0, dtype=np.float64) / days],
            "oil_bbl_day": [round(float(v) * BBL_PER_M3, 1) for v in total("oil_m3") / days],
            "cond_bbl_day": [round(float(v) * BBL_PER_M3, 1) for v in total("cond_m3") / days],
            "gas_e3m3_day": per_day("gas_e3m3", 2), "water_m3_day": per_day("water_m3", 1),
            "wells_reporting": [int(v) for v in (m[rows] > 0).sum(axis=0)]}


def compare(groups, statuses=None, layers=None, province=None, formation=None, field=None, rate=None, top=None, has=None, details=False, picks=None,
            scopes=None):
    """Home's Compare panel: for each group of BA codes (an operator's company group), its wells as the map shows
    them (the province, formation, field and status filters; none while the wells layer is off), with their production
    summed per month (_monthly_products: the wells' own volumes, never facility totals), and by producing month
    (compare_wells). A group whose scope is "picked" takes only its operator's wells among `picks` (well IDs picked on
    the map, whatever the filters); "auto" = "picked" when any of them is its operator's, else "all"; each group lists
    its operator's picks ([id, name]) whatever its scope. With `details` (its More details window), each group's wells by status, formation
    shares (last 12 months) and largest wells too."""
    d = M._data()
    w = d["wells"]
    if layers is None or "wells" in layers:
        keep = np.ones(len(w), dtype=bool)
    else:
        keep = np.zeros(len(w), dtype=bool)  # the wells layer is off: no wells
    if province is not None:
        keep &= (w.province == province).values
    status = status_keep(w, "wells", statuses)
    if status is not None:
        keep &= status
    if formation or field or rate or top or has:
        keep &= wells_mask(d, formation, field, rate, top, has, set().union(*[set(c) for c in groups]), province)
    out, masks, chosen_scopes = [], [], []
    picked_ids = w.id.isin(picks or []).values
    for k, codes in enumerate(groups):
        operator = w.operator.isin(list(codes)).values
        mine = operator & picked_ids
        asked = "all"
        if scopes and k < len(scopes):
            asked = scopes[k]
        scope = "all"
        if asked == "picked" or (asked == "auto" and mine.any()):
            scope = "picked"
        if scope == "picked":
            mask = mine
        else:
            mask = keep & operator
        masks.append(mask)
        chosen_scopes.append(scope)
        rows = matrix_rows(d, mask)
        named = w[mine]
        group = {"wells": int(mask.sum()), "monthly": _monthly_products(d, rows),
                 "picks": [[i, n or label] for i, n, label in zip(named.id, named.well_name, named.label)]}
        if details:
            chosen = w[mask]
            f = d["formations"]
            by_formation = f[f.prow.isin(rows)].groupby("formation").boe.sum().sort_values(ascending=False)
            share_total = by_formation.sum()
            top = chosen[chosen.boe_12m > 0].sort_values("boe_12m", ascending=False).head(TOP_WELLS)
            group.update({
                "by_status": as_text(chosen.status).value_counts().to_dict(),
                "formations": [[n, round(float(v / share_total), 4)] for n, v in by_formation.items() if share_total and v > 0],
                "top_wells": [[r.id, r.well_name or r.label, r.status, float(r.boe_day)] for r in top.itertuples()]})
        out.append(group)
    by_month, place = compare_wells(d, masks, chosen_scopes)
    for group, extra in zip(out, by_month):
        group.update(extra)
    return json_safe({"months": d["months"], "latest_month": d["latest"], "groups": out, "place": place})


def wells_in(shapes, codes, statuses=None, layers=None, province=None, formation=None, field=None, rate=None, top=None, has=None):
    """The IDs of the wells of the operators `codes` inside any of `shapes` (Compare's Area pick), of the wells the map
    shows (its status ticks, wells layer, province, formation and field), at most PICKS_MAX."""
    check_shapes(shapes)
    d = M._data()
    w = d["wells"]
    keep = w.operator.isin(list(codes)).values & w.longitude.notna().values
    if layers is not None and "wells" not in layers:
        return []
    if province is not None:
        keep &= (w.province == province).values
    status = status_keep(w, "wells", statuses)
    if status is not None:
        keep &= status
    if formation or field or rate or top or has:
        keep &= wells_mask(d, formation, field, rate, top, has, codes, province)
    lon, lat = w.longitude.values.astype(float), w.latitude.values.astype(float)
    inside_any = np.zeros(len(w), dtype=bool)
    for s in shapes:
        inside_any |= inside(lon, lat, s)
    return [str(i) for i in w.id.values[keep & inside_any][:PICKS_MAX]]


def export_zip(wells, facilities, shapes, codes=None, statuses=None, layers=None, province=None, formation=None, field=None, rate=None, top=None, has=None,
               facility_statuses=None, pipeline_statuses=None):
    """A zip with selected_wells.csv (one row per selected well) and monthly_totals.csv (the selection's boe/day per
    month), for the same selection as `selection`."""
    check_shapes(shapes)
    d = M._data()
    w_mask = selection_masks(d, wells, facilities, shapes, codes, statuses, layers, province, formation, field, rate, top, has,
                     facility_statuses, pipeline_statuses)[0]
    m, days = d["matrix"], d["days"]
    rows = matrix_rows(d, w_mask)
    chosen = d["wells"][w_mask].copy()
    chosen["operator_name"] = as_text(chosen.operator).map(lambda c: d["operators"].get(c, [None])[0])
    latest = np.zeros(len(chosen))
    has = chosen.prow.values >= 0
    if d["latest"]:
        latest[has] = m[chosen.prow.values[has], -1] / days[-1]
    chosen["boe_day_latest"] = latest.round(1)
    columns = {"id": "map_id", "province": "province", "licence_number": "licence", "well_name": "well_name",
               "operator": "operator", "operator_name": "operator_name", "status": "status", "dormant": "inactive_or_dormant",
               "latitude": "latitude", "longitude": "longitude", "boe_day": "boe_per_day_12m",
               "boe_day_latest": "boe_per_day_latest"}
    monthly = pd.DataFrame({"month": d["months"], "boe_per_day": (m[rows].sum(axis=0, dtype=np.float64) / days).round(1),
                            "wells_reporting": (m[rows] > 0).sum(axis=0)})
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("selected_wells.csv", chosen[list(columns)].rename(columns=columns).to_csv(index=False))
        z.writestr("monthly_totals.csv", monthly.to_csv(index=False))
    return out.getvalue()
