"""Every operator's production by facility and month, for the cross-operator pages (Snapshot, Areas, Facilities):
read once from the stored facility volumes (~3 s for the whole lake) and kept until the next data build.

production(): one row per facility x month: month, province, facility_id, operator_ba, operator (its company group's
name, else the BA code), oil_m3, condensate_m3, gas_e3m3, water_m3, flared_e3m3, vented_e3m3, boe (in the month, not
per day).
facilities(): one row per facility that produced: facility_id, province, label (its name, as on the Operators page),
subtype, asset_type (monthly.asset_class), area (Petrinex field / SK pool / BC area, else its township), location
(township and range, else its area), wells (linked wells: AB / SK; None for none).
Both follow the Operators page's rules (pipeline/step5_monthly/monthly.py), so an operator's rows here add up to its own
Summary's splits."""
import threading

import pandas as pd
from sqlalchemy import func, select

from ...db import facility_volumes, volume_facilities, well_infrastructure
from ...db import volume_store as VS
from ...pipeline.step5_monthly import monthly as M
from .incident_log import _group_names

# the products kept: (activity, product) pairs of these monthly metrics, under these column names
KEPT = {"oil_m3": "oil_m3", "condensate_m3": "condensate_m3", "gas_e3m3": "gas_e3m3", "water_produced_m3": "water_m3",
        # Snapshot's Flaring list (2026-12-21); not part of boe. production() keeps producing facilities' rows only
        # (boe > 0); the rows of sites that flare or vent and produce nothing are kept apart (flaring_only())
        "flared_e3m3": "flared_e3m3", "vented_e3m3": "vented_e3m3"}
VOLUMES = list(KEPT.values())
FLARING_COLUMNS = ["month", "province", "facility_id", "operator_ba", "operator", "flared_e3m3", "vented_e3m3"]

_cache = {}
_lock = threading.Lock()


def _build_key():
    """The operator summary's build time: the data changes only with an update."""
    from ...pipeline.step4_summaries.operator_summary import summary_record
    return (summary_record() or {}).get("built_at")


def _read():
    pairs = {(activity, product): KEPT[name] for name, activity, products in M.METRICS if name in KEPT
             for product in products}
    d, w = volume_facilities.c, well_infrastructure.c
    with M.get_engine().connect() as conn:
        rows = VS.read(conn, facility_volumes, ["production_month", "province", "facility_id", "operator_ba_id",
                                                 "activity_id", "product_id", "volume"],
                       {"activity_id": sorted({a for a, _ in pairs})})
        details = pd.read_sql(select(d.facility_id, d.facility_name, d.subtype_desc, d.township, d.range_number,
                                     d.meridian), conn)
        wells = pd.read_sql(select(w.linked_facility_id, func.count().label("n"))
                            .where(w.linked_facility_id.isnot(None)).group_by(w.linked_facility_id), conn)
        areas = {}
        groups = {}
        if len(rows):
            areas = M._facility_areas(conn)
            groups = _group_names(conn)
    if rows.empty:
        return pd.DataFrame(columns=["month", "province", "facility_id", "operator_ba", "operator", *VOLUMES, "boe"]), \
            pd.DataFrame(columns=["facility_id", "province", "label", "subtype", "asset_type", "area", "location", "wells"]), \
            pd.DataFrame(columns=FLARING_COLUMNS)
    rows["metric"] = [pairs.get(k) for k in zip(rows.activity_id, rows.product_id)]
    rows = rows.dropna(subset=["metric"])
    keys = ["production_month", "province", "facility_id", "operator_ba_id"]
    table = rows.pivot_table(index=keys, columns="metric", values="volume", aggfunc="sum", fill_value=0.0)
    table = table.reindex(columns=VOLUMES, fill_value=0.0).reset_index()
    table = table.rename(columns={"production_month": "month", "operator_ba_id": "operator_ba"})
    table["operator"] = table.operator_ba.map(groups).fillna(table.operator_ba)
    table["boe"] = ((table.oil_m3 + table.condensate_m3) * M.BBL_PER_M3 + table.gas_e3m3 * M.BOE_PER_10E3M3_GAS).round(1)
    flares = table[(table.boe <= 0) & (table.flared_e3m3 + table.vented_e3m3 > 0)][FLARING_COLUMNS].reset_index(drop=True)
    table = table[table.boe > 0].reset_index(drop=True)

    produced = table.drop_duplicates("facility_id")[["facility_id", "province"]]
    facts = produced.merge(details, on="facility_id", how="left")
    labels = M._facility_labels(details)
    facts["label"] = facts.facility_id.map(labels).fillna(facts.facility_id)
    facts["subtype"] = facts.subtype_desc.fillna("Unknown").str.capitalize()
    facts["asset_type"] = facts.subtype_desc.map(M.asset_class)
    township = [M._township_label(t, r, m) for t, r, m in zip(facts.township, facts.range_number, facts.meridian)]
    facts["township"] = township
    facts["area"] = facts.facility_id.map(areas)
    facts["area"] = facts.area.fillna(facts.township)
    facts["location"] = facts.township.fillna(facts.area)
    linked = dict(zip(wells.linked_facility_id, wells.n.astype(int)))
    # whole numbers, None for none (object, so pandas doesn't turn them into floats and NaN)
    facts["wells"] = pd.Series([linked.get(f) for f in facts.facility_id], index=facts.index, dtype=object)
    facts = facts[["facility_id", "province", "label", "subtype", "asset_type", "area", "location", "wells"]]
    return table, facts.reset_index(drop=True), flares


def _data():
    key = _build_key()
    with _lock:
        if _cache.get("key") != key or "production" not in _cache:
            production_rows, facts, flares = _read()
            _cache.clear()
            _cache.update(key=key, production=production_rows, facilities=facts, flaring_only=flares)
        return _cache


def production():
    """Every facility's production per month (see the module's docstring). Don't modify the frame returned."""
    return _data()["production"]


def flaring_only():
    """The facility-months that flared or vented and produced nothing (gas plants, compressor stations...): month,
    province, facility_id, operator_ba, operator, flared_e3m3, vented_e3m3. Don't modify the frame returned."""
    return _data()["flaring_only"]


def facilities():
    """Every producing facility's facts (see the module's docstring). Don't modify the frame returned."""
    return _data()["facilities"]


def targets_by_code():
    """{BA code: the target list's name} for every code in a target's company group (pipeline monthly.target_groups):
    the pages link an operator to the Operators page only when it is on the target list (that page's operators). Read
    per call (the list is small); empty when there is no target list."""
    from ...core.targets import load_target_operators
    out = {}
    for target, _, codes in M.target_groups(load_target_operators()):
        for code in codes:
            out.setdefault(code, target)
    return out


def warm():
    """Read both once (the app's start-up warm-up), so the first page that needs them doesn't wait."""
    _data()
