"""The Well Rankings page (user, 2026-12-04): every producing well across operators, ranked by its 12-month average
rate (the map cache's boe_day: the last 12 months' boe ÷ their days, as the map's Rate filter), within a province,
formation and field when picked. Built on the map cache (pages/map_data.py: its wells frame and production matrix), so
it agrees with the map; each call about a second. Wells with the status "injection" are left out: the ones reporting
production are gas storage (Aitken Creek, Carrot Creek, Wayne-Rosedale), whose withdrawals would top the ranking.

rankings(): the figures of the wells kept (count, total, median, top 10 share), the options for the next filter (the
provinces, then the formations of those wells, then their fields; each with its count of producing wells), and the
best LIMIT wells (or those matching `q`, keeping their place in the full ranking) with operator, formation, field,
status, the 12-month and latest-month rates, the liquids share of the 12 months' boe and the 12 months' boe."""
import numpy as np

from . import map_data as M

LIMIT = 1000            # the rows sent: the ranking's top (the page shows them in steps)
OIL_BOE = 6.2898        # boe per m3 of oil or condensate (core.metrics: boe = liquids m3 x 6.2898 + gas e3m3 x 35.3147 / 6)
GAS_BOE = 35.3147 / 6   # boe per e3m3 of gas


def _province_latest(d, wells, rows):
    """{province: the last month index any of its wells reported}, for the latest-month rate."""
    out = {}
    matrix = d["matrix"]
    for province in np.unique(wells.province.values[rows]):
        mine = rows[wells.province.values[rows] == province]
        prow = wells.prow.values[mine]
        prow = prow[prow >= 0]
        if not len(prow):
            continue
        totals = np.asarray(matrix[np.sort(prow)].sum(axis=0))
        reported = np.flatnonzero(totals > 0)
        if len(reported):
            out[province] = int(reported[-1])
    return out


def _counts(values):
    """[[value, value, count]] of the non-blank values, most first (SearchSelect's options)."""
    kept = [v for v in values if isinstance(v, str) and v]
    names, counts = np.unique(np.array(kept, dtype=object), return_counts=True)
    order = sorted(range(len(names)), key=lambda i: (-counts[i], names[i]))
    return [[names[i], names[i], int(counts[i])] for i in order]


def rankings(province=None, formation=None, field=None, q=None, limit=LIMIT, operator=None):
    """The page's data (see the module's docstring). Filters cascade: province, operator (a company group's name: the
    site's chosen operator), then formation, then field. names = the company groups with producing wells in the
    province."""
    from .groups import codes_of, names_of
    d = M._data()
    wells = d["wells"]
    boe_day = wells.boe_day.values
    producing = (boe_day > 0) & (wells.status.astype(object).values != "injection")
    provinces = _counts(wells.province.values[producing])

    keep = producing.copy()
    if province:
        keep &= wells.province.astype(object).values == province
    owners = wells.operator.astype(object).values
    names = names_of(set(owners[keep]), M.get_engine())
    if operator:
        keep &= np.isin(owners, list(codes_of(operator, M.get_engine())))
    # the formations of the wells kept so far; a well in several formations counts in each (the map's formation filter)
    wf = d["well_formations"]
    in_province = wf[keep[wf.row.values]]
    formations = _counts(in_province.formation.values)
    if formation:
        mask = np.zeros(len(wells), dtype=bool)
        mask[in_province.row.values[in_province.formation.values == formation]] = True
        keep &= mask
    field_values = wells.field.astype(object).values
    fields = _counts(field_values[keep])
    if field:
        keep &= field_values == field

    rows = np.flatnonzero(keep)
    rows = rows[np.argsort(-boe_day[rows], kind="stable")]
    rank = np.arange(1, len(rows) + 1)
    rates = boe_day[rows]
    total = float(rates.sum())
    figures = {"wells": int(len(rows)), "total": round(total, 1), "median": None, "top10_share": None}
    if len(rows):
        figures["median"] = round(float(np.median(rates)), 1)
    if total > 0:
        figures["top10_share"] = round(float(rates[:10].sum()) / total * 100, 1)

    if q:
        needle = "".join(ch for ch in q.lower() if ch.isalnum())
        names = {c: v[0] for c, v in d["operators"].items()}
        columns = [wells[c].astype(object).values[rows] for c in ("label", "well_name", "licence_number")]
        owners = [names.get(c) or "" for c in wells.operator.values[rows]]
        hit = np.zeros(len(rows), dtype=bool)
        for k in range(len(rows)):
            text = " ".join(str(col[k]) for col in columns if isinstance(col[k], str)) + " " + owners[k]
            hit[k] = needle in "".join(ch for ch in text.lower() if ch.isalnum())
        rows, rank = rows[hit], rank[hit]
    rows, rank = rows[:limit], rank[:limit]
    return {"provinces": provinces, "names": names, "formations": formations, "fields": fields, "figures": figures,
            "latest": d["latest"], "rows": _rows(d, wells, rows, rank, formation)}


def _rows(d, wells, rows, rank, picked=None):
    """The rows' facts and rates (production read for these wells only). A well's formation: the picked one, else its
    own (Alberta's pool formation), else the first of its listed formations (BC's and Saskatchewan's are only there)."""
    if not len(rows):
        return []
    wf = d["well_formations"]
    listed = wf[np.isin(wf.row.values, rows)].groupby("row").formation.first().to_dict()
    from .industry import targets_by_code
    names = {c: v[0] for c, v in d["operators"].items()}
    linked = targets_by_code()
    window = list(d["window"])
    days = d["days"]
    latest_of = _province_latest(d, wells, rows)
    prow = wells.prow.values[rows]
    has = prow >= 0
    safe = np.where(has, prow, 0)
    oil = np.asarray(d["products"]["oil_m3"][safe][:, window].sum(axis=1)) + np.asarray(
        d["products"]["cond_m3"][safe][:, window].sum(axis=1))
    gas = np.asarray(d["products"]["gas_e3m3"][safe][:, window].sum(axis=1))
    boe_window = oil * OIL_BOE + gas * GAS_BOE
    matrix = d["matrix"]
    months = d["months"]
    out = []
    for k, r in enumerate(rows):
        w = wells.iloc[r]
        latest = None
        latest_month = None
        at = latest_of.get(w.province)
        if has[k] and at is not None:
            latest = round(float(matrix[prow[k], at]) / float(days[at]), 1)
            latest_month = months[at]
        liquids = None
        if boe_window[k] > 0:
            liquids = round(float(oil[k] * OIL_BOE / boe_window[k]) * 100, 1)
        out.append({"rank": int(rank[k]), "id": w.id, "label": _text(w.label), "name": _text(w.well_name),
                    "operator": names.get(w.operator) or w.operator, "target": linked.get(w.operator),
                    "province": w.province, "formation": picked or _text(w.formation) or listed.get(r),
                    "field": _text(w.field),
                    "status": _text(w.status), "boe_day": float(w.boe_day), "boe_12m": round(float(w.boe_12m)),
                    "latest": latest, "latest_month": latest_month, "liquids": liquids,
                    "lat": float(w.latitude), "lon": float(w.longitude)})
    return out


def _text(value):
    """A fact as text, None for a blank (NaN isn't JSON)."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    return str(value)
