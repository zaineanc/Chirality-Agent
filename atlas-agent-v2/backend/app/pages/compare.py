"""The Compare page (user, 2026-12-21; design docs/superpowers/specs/2026-12-21-compare-snapshot-public-design.md):
2-4 company groups side by side on public data. Built on what the pipeline already keeps for every operator:
- the gold company_summary (one row per company group: its BA codes added up, ratios recalculated from the sums);
- every operator's production by facility and month (pages/industry.py; `operator` = the company group's name);
- the mineral rights held (mineral_rights, holders linked by exact name in company_links).
A group is named as both of those name it (company_summary.group_name = industry's operator). Nothing here reads the
target list or business context: the page works for every operator (the hand-over to the non-profit keeps them apart).

operators(): the picker's list. starters(own_group): ready-made pairs. compare(names): the dashboard's data.
Everything is kept per data build (the production frame and the summary's build time)."""
import datetime
import threading

import pandas as pd
from sqlalchemy import select

from ...core import public_companies
from ...core.months import days_in, shift
from ...core.metrics import BBL_PER_M3, BOE_PER_10E3M3_GAS
from ...db import company_links, company_summary, mineral_rights
from . import industry, map_data
from .snapshot_activity import EXPIRING_DAYS, RIGHTS_SOURCES, SHARE

MIN_OPS, MAX_OPS = 2, 4
CHART_MONTHS = 24
MIX_MONTHS = 12

# The side-by-side table: (key, label, where the value comes from). The best value is marked only where better is
# clear: LOWER_BETTER lowest, HIGHER_BETTER highest; every other row unmarked.
TABLE = [("boe_d", "avg boe/d", "figures"), ("yoy", "YoY %", "figures"), ("liquids_share", "Liquids", "summary"),
         ("wells_producing", "Producing", "summary"), ("wells_suspended", "Suspended", "summary"),
         ("wells_abandoned", "Abandoned", "summary"), ("inactive_wells", "Inactive", "summary"),
         ("inactive_non_compliant", "Non-compliant", "summary"), ("well_licences", "Licences", "summary"),
         ("new_licences_12m", "Licences 12-mo", "summary"), ("wells_spudded_12m", "Spuds 12-mo", "summary"),
         ("facilities_active", "Facilities", "summary"), ("facilities_acquired_12m", "Acquired 12-mo", "summary"),
         ("facilities_divested_12m", "Divested 12-mo", "summary"), ("deals_bought_36m", "Bought 36-mo", "summary"),
         ("deals_sold_36m", "Sold 36-mo", "summary"), ("last_deal_month", "Last deal", "summary"),
         ("incidents_5y", "Incidents 5-yr", "summary"), ("incidents_12m", "Incidents 12-mo", "summary"),
         ("ghgrp_co2e_t", "CO2e t", "summary"), ("ghgrp_co2e_change", "CO2e YoY", "summary"),
         ("ghgrp_ch4_co2e_t", "CH4 CO2e t", "summary"), ("ghgrp_flaring_co2e_t", "Flaring CO2e t", "summary"),
         ("ghgrp_venting_co2e_t", "Venting CO2e t", "summary"), ("ghgrp_fugitive_co2e_t", "Fugitive CO2e t", "summary"),
         ("flared_vented_share", "Flared + vented", "summary"),
         ("tracts", "Rights", "rights"), ("hectares", "Rights ha", "rights"), ("expiring", "Expiring 12-mo", "rights")]
LOWER_BETTER = {"incidents_5y", "incidents_12m", "inactive_wells", "inactive_non_compliant", "flared_vented_share",
                "ghgrp_co2e_t", "ghgrp_co2e_change", "ghgrp_ch4_co2e_t", "ghgrp_flaring_co2e_t", "ghgrp_venting_co2e_t",
                "ghgrp_fugitive_co2e_t"}
HIGHER_BETTER = {"boe_d", "wells_producing"}

_cache = {}
_lock = threading.Lock()


def _plain(v):
    """A JSON-safe value: None for NaN, Python numbers for numpy ones."""
    if v is None:
        return None
    if isinstance(v, float) and pd.isna(v):
        return None
    if hasattr(v, "item"):
        v = v.item()
        if isinstance(v, float) and pd.isna(v):
            return None
    if isinstance(v, float):
        return round(v, 2)
    return v


def _pct(now, before):
    if now is None or before is None or before <= 0:
        return None
    return round((now / before - 1) * 100, 2)


def _rights_by_group(conn, group_of_code):
    """{group: {"tracts", "hectares", "expiring"}}: every right a group's linked holder holds (a split tract counts for
    each holder's group), expiring = expiry within EXPIRING_DAYS from today."""
    links = pd.read_sql(select(company_links.c.published_name, company_links.c.ba_code)
                        .where(company_links.c.source.in_(RIGHTS_SOURCES), company_links.c.ba_code.isnot(None)), conn)
    code_of = dict(zip(links.published_name, links.ba_code))
    rights = pd.read_sql(select(mineral_rights.c.holder, mineral_rights.c.hectares, mineral_rights.c.expiry), conn)
    today = datetime.date.today().isoformat()
    soon = (datetime.date.today() + datetime.timedelta(days=EXPIRING_DAYS)).isoformat()
    out = {}
    for holder, hectares, expiry in rights.itertuples(index=False):
        groups = set()
        for part in str(holder or "").split(";"):
            code = code_of.get(SHARE.sub("", part).strip())
            if code in group_of_code:
                groups.add(group_of_code[code])
        expiring = isinstance(expiry, str) and today <= expiry <= soon
        for g in groups:
            row = out.setdefault(g, {"tracts": 0, "hectares": 0.0, "expiring": 0})
            row["tracts"] += 1
            if not pd.isna(hectares):  # a blank is NaN here (`NaN or 0` is NaN, which JSON can't carry)
                row["hectares"] += float(hectares)
            if expiring:
                row["expiring"] += 1
    return out


class UnknownOperators(LookupError):
    """Names compare() doesn't know (after an update a shared link may name a group that is gone)."""
    def __init__(self, names):
        super().__init__(f"Not found: {', '.join(names)}")
        self.names = names


def _unique_names(summary):
    """The summary with every group named once: a later group sharing a name gets its main BA code after it."""
    summary = summary.sort_values("group_id").copy()
    taken = summary.group_name.duplicated()
    summary.loc[taken, "group_name"] = summary.group_name[taken] + " (" + summary.main_ba_code[taken] + ")"
    return summary


def _build(frame):
    """Everything the page needs once per data build: production sums per group, each province's months, the summary
    rows by group and the rights by group. A BA code is named as its summary group names it (production's name only for
    codes the summary doesn't have), so the picker lists each group once."""
    with map_data.get_engine().connect() as conn:
        summary = _unique_names(pd.read_sql(select(company_summary), conn))
        group_of_code = {}
        for g in summary.itertuples():
            for code in str(g.member_ba_codes or g.main_ba_code).split("; "):
                group_of_code[code] = g.group_name
        for code, name in frame[["operator_ba", "operator"]].drop_duplicates().itertuples(index=False):
            group_of_code.setdefault(code, name)
        rights = _rights_by_group(conn, group_of_code)
    summary = summary.set_index("group_name")
    frame = frame.assign(operator=frame.operator_ba.map(group_of_code).fillna(frame.operator))
    sums = frame.groupby(["operator", "province", "month"], sort=False)[
        ["oil_m3", "condensate_m3", "gas_e3m3", "boe"]].sum().reset_index()
    first = frame.groupby("province").month.min().to_dict()
    latest = frame.groupby("province").month.max().to_dict()
    codes_of = {}
    for code, name in group_of_code.items():
        codes_of.setdefault(name, []).append(code)

    def rate_at(offset):
        """Each group's avg boe/d at each province's latest month + offset, summed over provinces; None when that month
        is before a province's data."""
        parts = []
        for p, month in latest.items():
            at = shift(month, offset)
            if at < first[p]:
                return None
            rows = sums[(sums.province == p) & (sums.month == at)]
            parts.append(rows.groupby("operator").boe.sum() / days_in(at))
        if not parts:  # no production at all (a fresh build)
            return pd.Series(dtype=float)
        return pd.concat(parts).groupby(level=0).sum()

    now, year_ago = rate_at(0), rate_at(-12)
    by_province = {}
    for p, month in latest.items():
        rows = sums[(sums.province == p) & (sums.month == month)]
        by_province[p] = rows.groupby("operator").boe.sum() / days_in(month)
    return {"sums": sums, "first": first, "latest": latest, "summary": summary, "rights": rights,
            "now": now, "year_ago": year_ago, "by_province": by_province, "codes_of": codes_of}


def _data():
    """The built data for the current production frame; a new build replaces the dict (never cleared in place, so a
    request still reading the old one finishes on it)."""
    global _cache
    frame = industry.production()
    key = industry._build_key()
    with _lock:
        if _cache.get("frame") is not frame or _cache.get("key") != key:
            built = _build(frame)
            built.update(frame=frame, key=key, answers={})
            _cache = built
        return _cache


def member_codes(name):
    """A group's BA codes (the route links a group to the Operators page by them)."""
    return list(_data()["codes_of"].get(name, []))


def _known(d):
    return set(d["summary"].index) | set(d["sums"].operator.unique())


def _main_province(d, name):
    """The province where the group produced most in its latest month, else the first in its summary."""
    best, value = None, 0.0
    for p, rates in d["by_province"].items():
        if rates.get(name, 0.0) > value:
            best, value = p, float(rates[name])
    if best is None and name in d["summary"].index:
        provinces = d["summary"].at[name, "provinces"]
        if isinstance(provinces, str) and provinces:
            best = provinces.split("; ")[0]
    return best


def _kind(d, name):
    if name in d["summary"].index:
        return public_companies.kind_of(d["summary"].at[name, "main_ba_code"])
    return "private"


def operators():
    """[{name, province, boe_d, public}] for every group, largest first (None rates last)."""
    d = _data()
    rows = []
    for name in _known(d):
        boe_d = None
        if name in d["now"].index:
            boe_d = round(float(d["now"][name]), 1)
        rows.append({"name": name, "province": _main_province(d, name), "boe_d": boe_d,
                     "public": _kind(d, name) == "public"})
    rows.sort(key=lambda r: (r["boe_d"] is None, -(r["boe_d"] or 0.0), r["name"]))
    return rows


def starters(own_group=None):
    """Ready-made pairs [{key, label, ops}], each left out without the data for it: the two largest; the largest YoY
    gain against the largest decline; the most deals bought against the most sold (36 months); and for a member, its
    own group against the group nearest in size in its main province."""
    d = _data()
    out = []
    largest = list(d["now"].sort_values(ascending=False).index[:2])
    if len(largest) == 2:
        out.append({"key": "top", "label": "Top 2", "ops": largest})
    if d["year_ago"] is not None:
        both = pd.DataFrame({"now": d["now"], "old": d["year_ago"]}).fillna(0.0)
        delta = both.now - both.old
        if (delta > 0).any() and (delta < 0).any():
            out.append({"key": "riser", "label": "Riser vs Decliner", "ops": [delta.idxmax(), delta.idxmin()]})
    s = d["summary"]
    bought, sold = s.deals_bought_36m.fillna(0), s.deals_sold_36m.fillna(0)
    if len(s) and bought.max() > 0 and sold.max() > 0 and bought.idxmax() != sold.idxmax():
        out.append({"key": "buyer", "label": "Buyer vs Seller", "ops": [bought.idxmax(), sold.idxmax()]})
    if own_group and own_group in d["now"].index:
        province = _main_province(d, own_group)
        rates = d["by_province"].get(province, pd.Series(dtype=float)).drop(own_group, errors="ignore")
        if len(rates):
            own = float(d["by_province"][province].get(own_group, d["now"][own_group]))
            peer = (rates - own).abs().idxmin()
            out.append({"key": "you", "label": "You vs peer", "ops": [own_group, peer]})
    return out


def _summary_value(d, name, key):
    if name in d["summary"].index and key in d["summary"].columns:
        return _plain(d["summary"].at[name, key])
    return None


def compare(names):
    """The dashboard's data for 2-4 groups (see the module's docstring). ValueError for too few or too many names,
    LookupError naming the unknown ones."""
    names = list(dict.fromkeys(names))
    if not MIN_OPS <= len(names) <= MAX_OPS:
        raise ValueError(f"Pick {MIN_OPS} to {MAX_OPS} operators")
    d = _data()
    unknown = [n for n in names if n not in _known(d)]
    if unknown:
        raise UnknownOperators(unknown)
    key = tuple(names)
    if key not in d["answers"]:
        d["answers"][key] = _compute(d, names)
    return d["answers"][key]


def _compute(d, names):
    sums = d["sums"]
    picked = sums[sums.operator.isin(names)]

    # the chart's months: up to the earliest latest month of the provinces the picked groups produce in (none at all
    # before the first production is loaded)
    months = []
    end = ""
    if d["latest"]:
        provinces = sorted(picked.province.unique())
        end = max(d["latest"].values())
        if provinces:
            end = min(d["latest"][p] for p in provinces)
        month = max(shift(end, 1 - CHART_MONTHS), min(d["first"].values()))
        while month <= end:
            months.append(month)
            month = shift(month, 1)
    monthly = picked.groupby(["operator", "month"]).boe.sum()
    series = []
    for name in names:
        mine = picked[picked.operator == name]
        began = None
        if len(mine):
            began = mine.month.min()
        values = []
        for m in months:
            if began is None or m < began:
                values.append(None)
            else:
                values.append(round(float(monthly.get((name, m), 0.0)) / days_in(m), 1))
        series.append({"name": name, "values": values})

    figures, mix, by_province, operators_out = [], [], [], []
    mix_from = end
    if end:
        mix_from = shift(end, 1 - MIX_MONTHS)
    for name in names:
        boe_d, yoy = None, None
        if name in d["now"].index:
            boe_d = round(float(d["now"][name]), 1)
            if d["year_ago"] is not None:
                yoy = _pct(float(d["now"][name]), float(d["year_ago"].get(name, 0.0)))
        public = _kind(d, name) == "public"
        operators_out.append({"name": name, "province": _main_province(d, name), "public": public})
        figures.append({"name": name, "boe_d": boe_d, "yoy": yoy,
                        **{k: _summary_value(d, name, k) for k in ("liquids_share", "wells_producing", "well_licences",
                                                                   "incidents_5y", "ghgrp_co2e_t")}})
        recent = picked[(picked.operator == name) & (picked.month >= mix_from)]
        parts = {"oil": float(recent.oil_m3.sum()) * BBL_PER_M3,
                 "condensate": float(recent.condensate_m3.sum()) * BBL_PER_M3,
                 "gas": float(recent.gas_e3m3.sum()) * BOE_PER_10E3M3_GAS}
        total = sum(parts.values())
        shares = None
        if total > 0:
            shares = {k: round(v / total * 100, 2) for k, v in parts.items()}
        mix.append({"name": name, "shares": shares})
        by_province.append({"name": name, "values": {p: round(float(r.get(name, 0.0)), 1)
                                                      for p, r in d["by_province"].items() if r.get(name, 0.0) > 0}})

    def group_rows(keys):
        return [{"name": n, **{label: _summary_value(d, n, key) for label, key in keys}} for n in names]

    wells = group_rows([("producing", "wells_producing"), ("suspended", "wells_suspended"),
                        ("abandoned", "wells_abandoned"), ("inactive", "inactive_wells"),
                        ("spudded_12m", "wells_spudded_12m"), ("licences_12m", "new_licences_12m")])
    deals = group_rows([("acquired_12m", "facilities_acquired_12m"), ("divested_12m", "facilities_divested_12m"),
                        ("bought_36m", "deals_bought_36m"), ("sold_36m", "deals_sold_36m"),
                        ("last_deal", "last_deal_month")])
    incidents = group_rows([("incidents_5y", "incidents_5y"), ("incidents_12m", "incidents_12m"),
                            ("top_failure", "top_failure_type_5y"), ("top_cause", "top_cause_type_5y")])
    emissions = group_rows([("year", "ghgrp_year"), ("co2e", "ghgrp_co2e_t"), ("change", "ghgrp_co2e_change"),
                            ("ch4", "ghgrp_ch4_co2e_t"), ("flaring", "ghgrp_flaring_co2e_t"),
                            ("venting", "ghgrp_venting_co2e_t"), ("fugitive", "ghgrp_fugitive_co2e_t"),
                            ("flared_vented_share", "flared_vented_share")])
    rights = []
    for name in names:
        held = d["rights"].get(name, {"tracts": 0, "hectares": 0.0, "expiring": 0})
        rights.append({"name": name, "tracts": held["tracts"], "hectares": round(held["hectares"], 1),
                       "expiring": held["expiring"]})

    figure_of = {f["name"]: f for f in figures}
    rights_of = {r["name"]: r for r in rights}
    table = []
    for key, label, source in TABLE:
        values = []
        for name in names:
            if source == "figures":
                values.append(figure_of[name][key])
            elif source == "rights":
                values.append(rights_of[name][key])
            else:
                values.append(_summary_value(d, name, key))
        table.append({"key": key, "label": label, "values": values, "best": _best(key, values)})

    return {"operators": operators_out, "figures": figures, "production": {"months": months, "series": series},
            "mix": mix, "provinces": by_province, "wells": wells, "deals": deals, "incidents": incidents,
            "emissions": emissions, "rights": rights, "table": table}


def _best(key, values):
    """The index of the single best value, or None (no direction for this row, fewer than two values, or a tie)."""
    numbers = [(v, i) for i, v in enumerate(values) if isinstance(v, (int, float))]
    if len(numbers) < 2:
        return None
    if key in LOWER_BETTER:
        target = min(v for v, _ in numbers)
    elif key in HIGHER_BETTER:
        target = max(v for v, _ in numbers)
    else:
        return None
    winners = [i for v, i in numbers if v == target]
    if len(winners) != 1:
        return None
    return winners[0]
