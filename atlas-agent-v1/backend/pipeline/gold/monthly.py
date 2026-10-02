import io
import os
import re
import zipfile
from datetime import date
import pandas as pd
from sqlalchemy import select
from ...db import get_engine, volumes, well_infrastructure, facility_transfers, incidents
from .operator_summary import (EXPORT_DIR, VOLUME_METRICS, EMISSION_METRICS, BBL_PER_M3, BOE_PER_10E3M3_GAS,
                               target_summaries, summary_csv)

# Monthly series for each target operator, for time-series analysis: one row per month and province, from the
# stored data (computed on export, never stored; the data only changes when an update runs). A target covers its
# whole company group (as in the report and the company summary), merged companies pro forma.
#   province "All" = the group's total; "AB" / "SK" = each province the group reports volumes in.
#   Volumes use the same definitions as the summaries and the report (VOLUME_METRICS, EMISSION_METRICS).
#   Event counts (wells spudded, facilities bought and sold, AER releases) are Alberta data: on the "All" and "AB"
#   rows, blank on "SK" rows.
# Like operator_summary.py, this module must not import backend.documents (it would load the embedding model).

METRICS = VOLUME_METRICS + EMISSION_METRICS
EVENT_COLUMNS = ["wells_spudded", "facilities_acquired", "facilities_divested", "releases"]
COLUMNS = (["target_name", "group_name", "ba_codes", "month", "province", "days"] + [m[0] for m in METRICS]
           + ["boe_per_day", "liquids_share", "water_oil_ratio", "flared_vented_share"] + EVENT_COLUMNS)


def target_groups(targets):
    """[(target name, group name, sorted BA codes)] in the target list's order: every code of the company groups
    the target's own codes belong to (no match: no codes)."""
    ops, groups = target_summaries(targets)
    members = {int(g.group_id): g.member_ba_codes.split("; ") for g in groups.itertuples()}
    names = {int(g.group_id): g.group_name for g in groups.itertuples()}
    out = []
    for target in dict.fromkeys(ops.target_name):
        rows = ops[ops.target_name == target]
        ids = [int(i) for i in rows.group_id.dropna().unique()]
        codes = sorted({c for i in ids for c in members.get(i, [])} | set(rows.ba_code.dropna()))
        out.append((target, "; ".join(names[i] for i in ids) or target, codes))
    return out


def _events(conn, codes, months):
    """Alberta event counts per month for these codes: {column: Series indexed by month}."""
    first = months[0]
    w = well_infrastructure.c
    wells = pd.read_sql(select(w.well_id, w.spud_date).where(w.licensee_ba.in_(codes) & (w.spud_date >= first)), conn)
    wells = wells.assign(bore=wells.well_id.str[:-1], month=wells.spud_date.str[:7]).drop_duplicates("bore")
    t = facility_transfers.c
    moves = pd.read_sql(select(t.month, t.from_ba, t.to_ba, t.facilities, t.kind)
                        .where((t.month >= first) & (t.kind != "internal")
                               & (t.from_ba.in_(codes) | t.to_ba.in_(codes))), conn)
    inside = moves.from_ba.isin(codes) & moves.to_ba.isin(codes)
    moves = moves[~inside | (moves.kind == "merger")]  # moves between the group's own codes aren't deals
    i = incidents.c
    releases = pd.read_sql(select(i.incident_date).where(i.ba_code.in_(codes) & (i.incident_date >= first)), conn)
    return {
        "wells_spudded": wells.groupby("month").size(),
        "facilities_acquired": moves[moves.to_ba.isin(codes)].groupby("month").facilities.sum(),
        "facilities_divested": moves[moves.from_ba.isin(codes) & ~moves.to_ba.isin(codes)].groupby("month").facilities.sum(),
        "releases": releases.assign(month=releases.incident_date.str[:7]).groupby("month").size(),
    }


def _series(rows, months):
    """One province's (or all provinces') monthly metrics from its volume rows."""
    table = pd.DataFrame(index=months)
    for name, activity, products in METRICS:
        chosen = rows[(rows.activity_id == activity) & rows.product_id.isin(products)]
        table[name] = chosen.groupby("production_month").volume.sum()
    table = table.astype(float).fillna(0.0)  # float, so 0 ÷ 0 gives a blank ratio, not an error
    table["days"] = [pd.Period(m).days_in_month for m in months]
    liquids = (table.oil_m3 + table.condensate_m3) * BBL_PER_M3
    boe = liquids + table.gas_e3m3 * BOE_PER_10E3M3_GAS
    table["boe_per_day"] = boe / table.days
    table["liquids_share"] = (liquids / boe).where(boe > 0)
    table["water_oil_ratio"] = (table.water_produced_m3 / table.oil_m3).where(table.oil_m3 > 0)
    table["flared_vented_share"] = ((table.flared_e3m3 + table.vented_e3m3) / table.gas_e3m3).where(table.gas_e3m3 > 0)
    return table


def compute_monthly(targets):
    """The monthly series of every target, one DataFrame (columns as COLUMNS), in the target list's order. A target
    whose name and code match no BA code is left out."""
    groups = target_groups(targets)
    every_code = sorted({c for _, _, codes in groups for c in codes})
    activities = {activity for _, activity, _ in METRICS}
    v = volumes.c
    with get_engine().connect() as conn:
        months = [m for (m,) in conn.execute(select(v.production_month).distinct().order_by(v.production_month))]
        rows = pd.read_sql(select(v.production_month, v.operator_ba_id, v.activity_id, v.product_id, v.volume, v.province)
                           .where(v.operator_ba_id.in_(every_code) & v.activity_id.in_(activities)), conn) \
            if every_code else pd.DataFrame(columns=["production_month", "operator_ba_id", "activity_id", "product_id",
                                                     "volume", "province"])
        events = {target: _events(conn, codes, months) for target, _, codes in groups if codes and months}
    frames = []
    for target, group, codes in groups:
        if not codes:
            continue  # no BA code matched: no rows (zeros would read as "produced nothing")
        mine = rows[rows.operator_ba_id.isin(codes)]
        parts = [("All", mine)] + [(p, mine[mine.province == p]) for p in sorted(mine.province.dropna().unique())]
        for province, part in parts:
            table = _series(part, months)
            for column in EVENT_COLUMNS:
                if province in ("All", "AB"):
                    table[column] = events.get(target, {}).get(column, pd.Series(dtype=float)).reindex(months).fillna(0)
                else:
                    table[column] = None
            frames.append(table.assign(target_name=target, group_name=group, ba_codes="; ".join(codes),
                                       province=province).rename_axis("month").reset_index())
    if not frames:
        return pd.DataFrame(columns=COLUMNS)
    df = pd.concat(frames, ignore_index=True)[COLUMNS]
    amounts = [m[0] for m in METRICS] + ["boe_per_day"]
    df[amounts] = df[amounts].astype(float).round(1)
    ratios = ["liquids_share", "water_oil_ratio", "flared_vented_share"]
    df[ratios] = df[ratios].astype(float).round(4)
    df[EVENT_COLUMNS] = df[EVENT_COLUMNS].astype("Int64")
    return df


def _slug(name):
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:60] or "target"


def monthly_files(targets):
    """{file name: CSV bytes}: one file per target plus all_targets_monthly.csv with every target."""
    df = compute_monthly(targets)
    files, used = {"all_targets_monthly.csv": summary_csv(df)}, set()
    for target, part in df.groupby("target_name", sort=False):
        name = _slug(target)
        while name in used:
            name += "_"
        used.add(name)
        files[f"{name}.csv"] = summary_csv(part)
    return files


def monthly_zip(targets):
    """The monthly files as one zip (for the web panel)."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in monthly_files(targets).items():
            z.writestr(name, content)
    return buffer.getvalue()


def export_monthly(targets, folder=None):
    """Write the monthly files to data/exports/monthly_<date>/ (or `folder`). Returns the folder, or None without a
    target list."""
    if not targets:
        print("No target list (business_context/target_operators.csv): monthly export skipped.")
        return None
    folder = folder or os.path.join(EXPORT_DIR, f"monthly_{date.today():%Y%m%d}")
    os.makedirs(folder, exist_ok=True)
    files = monthly_files(targets)
    for name, content in files.items():
        with open(os.path.join(folder, name), "wb") as f:
            f.write(content)
    print(f"Exported monthly series for {len(files) - 1} targets to {folder} (one CSV each, plus all_targets_monthly.csv)")
    return folder
