import io
import os
import re
import zipfile
from datetime import date, datetime
import pandas as pd
from sqlalchemy import select, delete, insert, inspect
from ...db import (get_engine, volumes, well_infrastructure, facility_transfers, incident_events, target_monthly, loads,
                   bc_facilities, bc_well_locations,
                   facility_volumes, volume_facilities)
from ...provinces import PROVINCES, code_province
from ... import geo
from .operator_summary import (EXPORT_DIR, VOLUME_METRICS, EMISSION_METRICS, BBL_PER_M3, BOE_PER_10E3M3_GAS,
                               target_summaries, summary_csv)

# Monthly series for each target operator, for time-series analysis: one row per month and province, from the
# stored data. Stored as the gold table target_monthly at the end of every update (for the target list at that
# time) and copied to an external database by menu 8/9; the CSV exports (menu 5, web panel) compute it afresh, so
# they follow the current target list. A target covers its whole company group (as in the report and the company summary), merged companies pro forma.
#   province "All" = the group's total; "AB" / "SK" / "BC" = each province the group reports volumes in.
#   Volumes use the same definitions as the summaries and the report (VOLUME_METRICS, EMISSION_METRICS).
#   Event counts: wells spudded and facilities bought and sold cover both provinces (each province's row has its
#   own); AER releases are Alberta data, blank on "SK" and "BC" rows.
# Breakdowns (2026-10-05): the same volumes from facility_volumes, per month × province × facility type, and per
# month × province × area (Alberta: the Petrinex field of the wells linked to the facility; Saskatchewan: their pool,
# as its data has no fields; a facility with no linked well: its township and range). Exported next to the totals.
# Like operator_summary.py, this module must not import backend.documents (it would load the embedding model).

METRICS = VOLUME_METRICS + EMISSION_METRICS
EVENT_COLUMNS = ["wells_spudded", "facilities_acquired", "facilities_divested", "releases"]
COLUMNS = (["target_name", "group_name", "ba_codes", "month", "year", "province", "days"] + [m[0] for m in METRICS]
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
    """Event counts per month for these codes, {"All" / a province code: {column: Series indexed by month}}. Wells and
    facility moves cover both provinces; releases are AER's (Alberta), so Saskatchewan and BC have none."""
    first = months[0]
    w = well_infrastructure.c
    wells = pd.read_sql(select(w.well_id, w.province, w.spud_date)
                        .where(w.licensee_ba.in_(codes) & (w.spud_date >= first)), conn)
    wells = wells.assign(bore=wells.well_id.str[:-1], month=wells.spud_date.str[:7]).drop_duplicates("bore")
    t = facility_transfers.c
    moves = pd.read_sql(select(t.month, t.from_ba, t.to_ba, t.facilities, t.kind)
                        .where((t.month >= first) & (t.kind != "internal")
                               & (t.from_ba.in_(codes) | t.to_ba.in_(codes))), conn)
    inside = moves.from_ba.isin(codes) & moves.to_ba.isin(codes)
    moves = moves[~inside | (moves.kind == "merger")]  # moves between the group's own codes aren't deals
    moves = moves.assign(province=moves.from_ba.map(code_province))  # a facility moves within one province
    i = incident_events.c
    releases = pd.read_sql(select(i.date).where((i.source == "aer") & i.operator_ba.in_(codes) & (i.date >= first)), conn)
    releases = releases.assign(month=releases.date.str[:7])

    def counts(province):
        mine = (lambda df: df) if province == "All" else (lambda df: df[df.province == province])
        m = mine(moves)
        return {
            "wells_spudded": mine(wells).groupby("month").size(),
            "facilities_acquired": m[m.to_ba.isin(codes)].groupby("month").facilities.sum(),
            "facilities_divested": m[m.from_ba.isin(codes) & ~m.to_ba.isin(codes)].groupby("month").facilities.sum(),
            "releases": releases.groupby("month").size() if province in ("All", "AB") else None,  # AER: Alberta only
        }
    return {province: counts(province) for province in ("All", *PROVINCES)}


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
    from ..conformed import ensure_built
    ensure_built(get_engine())  # releases come from the conformed incident_events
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
                found = events.get(target, {}).get(province, {}).get(column, pd.Series(dtype=float))
                table[column] = None if found is None else found.reindex(months).fillna(0)
            frames.append(table.assign(target_name=target, group_name=group, ba_codes="; ".join(codes),
                                       province=province).rename_axis("month").reset_index())
            frames[-1]["year"] = frames[-1].month.str[:4].astype(int)
    if not frames:
        return pd.DataFrame(columns=COLUMNS)
    df = pd.concat(frames, ignore_index=True)[COLUMNS]
    amounts = [m[0] for m in METRICS] + ["boe_per_day"]
    df[amounts] = df[amounts].astype(float).round(1)
    ratios = ["liquids_share", "water_oil_ratio", "flared_vented_share"]
    df[ratios] = df[ratios].astype(float).round(4)
    df[EVENT_COLUMNS] = df[EVENT_COLUMNS].astype("Int64")
    return df


BREAKDOWN_METRICS = ["oil_m3", "gas_e3m3", "condensate_m3", "water_produced_m3", "water_injected_m3",
                     "steam_injected_m3", "flared_e3m3", "vented_e3m3", "fuel_e3m3"]
BREAKDOWN_COLUMNS = (["target_name", "month", "year", "province", "{kind}", "facilities"] + BREAKDOWN_METRICS
                     + ["boe_per_day"])


def _bc_facility_wells(conn):
    """BC wells aren't linked to facilities: a BC facility's wells are those at its surface location, else those in its
    NTS block or DLS section (geo.area_key). Rows linked_facility_id, province, field_name, pool_name."""
    w, f, loc = well_infrastructure.c, bc_facilities.c, bc_well_locations.c
    facilities = pd.read_sql(select(f.facility_id, f.location).where(f.location.isnot(None)), conn)
    wells = pd.read_sql(select(loc.surface_location, w.field_name)
                        .select_from(bc_well_locations.join(well_infrastructure,
                                                            (w.licence_number == loc.wa_num) & (w.province == "BC")))
                        .where(w.field_name.isnot(None)), conn)
    if facilities.empty or wells.empty:
        return pd.DataFrame(columns=["linked_facility_id", "province", "field_name", "pool_name"])
    at_site = facilities.merge(wells, left_on="location", right_on="surface_location")
    rest = facilities[~facilities.facility_id.isin(at_site.facility_id)]
    near = rest.assign(key=rest.location.map(geo.area_key)).merge(
        wells.assign(key=wells.surface_location.map(geo.area_key)).dropna(subset=["key"]), on="key")
    both = pd.concat([at_site, near], ignore_index=True)
    return pd.DataFrame({"linked_facility_id": both.facility_id, "province": "BC", "field_name": both.field_name,
                         "pool_name": None})


def _facility_areas(conn):
    """{facility ID: area}: the Petrinex field (Alberta) or pool (Saskatchewan), or BCER area (BC), most of its linked
    wells are in."""
    w = well_infrastructure.c
    wells = pd.read_sql(select(w.linked_facility_id, w.province, w.field_name, w.pool_name)
                        .where(w.linked_facility_id.isnot(None)), conn)
    wells = pd.concat([wells, _bc_facility_wells(conn)], ignore_index=True)
    wells["area"] = wells.field_name.where(wells.province.isin(["AB", "BC"]), wells.pool_name)
    wells = wells.dropna(subset=["area"])
    wells = wells[~wells.area.isin(["UNDEFINED", "***"])]
    if wells.empty:
        return {}
    counts = wells.groupby(["linked_facility_id", "area"]).size().reset_index(name="n")
    top = counts.sort_values(["linked_facility_id", "n", "area"], ascending=[True, False, True]).drop_duplicates("linked_facility_id")
    return dict(zip(top.linked_facility_id, top.area.str.title()))


def compute_breakdowns(targets):
    """(by facility type, by area): each target's group's volumes per month × province × facility type or area, from
    facility_volumes. Facilities = how many reported any of these volumes. Empty before facility volumes are stored."""
    groups = [(t, codes) for t, _, codes in target_groups(targets) if codes]
    every_code = sorted({c for _, codes in groups for c in codes})
    pairs = {(activity, product): name for name, activity, products in METRICS if name in BREAKDOWN_METRICS
             for product in products}
    f, d = facility_volumes.c, volume_facilities.c
    with get_engine().connect() as conn:
        rows = pd.read_sql(select(f.production_month, f.province, f.facility_id, f.operator_ba_id, f.activity_id,
                                  f.product_id, f.volume).where(f.operator_ba_id.in_(every_code)), conn) \
            if every_code else pd.DataFrame()
        details = pd.read_sql(select(d.facility_id, d.subtype_desc, d.township, d.range_number, d.meridian), conn)
        areas = _facility_areas(conn) if len(rows) else {}
    empty = tuple(pd.DataFrame(columns=[c.format(kind=k) for c in BREAKDOWN_COLUMNS])
                  for k in ("facility_type", "area"))
    if rows.empty:
        return empty
    rows["metric"] = [pairs.get(k) for k in zip(rows.activity_id, rows.product_id)]
    rows = rows.dropna(subset=["metric"]).merge(details, on="facility_id", how="left")
    township = ("Twp " + rows.township.fillna("?") + " Rge " + rows.range_number.fillna("?") + " W"
                + rows.meridian.fillna("?"))
    rows["facility_type"] = rows.subtype_desc.fillna("Unknown").str.capitalize()
    rows["area"] = rows.facility_id.map(areas).fillna(township)
    out = []
    for kind in ("facility_type", "area"):
        frames = []
        for target, codes in groups:
            mine = rows[rows.operator_ba_id.isin(codes)]
            if mine.empty:
                continue
            keys = ["production_month", "province", kind]
            table = mine.pivot_table(index=keys, columns="metric", values="volume", aggfunc="sum", fill_value=0.0)
            table = table.reindex(columns=BREAKDOWN_METRICS, fill_value=0.0)
            table["facilities"] = mine.groupby(keys).facility_id.nunique()
            frames.append(table.reset_index().assign(target_name=target))
        if not frames:
            out.append(pd.DataFrame(columns=[c.format(kind=kind) for c in BREAKDOWN_COLUMNS]))
            continue
        df = pd.concat(frames, ignore_index=True).rename(columns={"production_month": "month"})
        df["year"] = df.month.str[:4].astype(int)
        days = [pd.Period(m).days_in_month for m in df.month]
        boe = (df.oil_m3 + df.condensate_m3) * BBL_PER_M3 + df.gas_e3m3 * BOE_PER_10E3M3_GAS
        df["boe_per_day"] = (boe / days).round(1)
        df[BREAKDOWN_METRICS] = df[BREAKDOWN_METRICS].round(1)
        columns = [c.format(kind=kind) for c in BREAKDOWN_COLUMNS]
        order = {t: i for i, (t, _) in enumerate(groups)}
        df = df.sort_values(["target_name", "month", "province", "boe_per_day"], ascending=[True, True, True, False],
                            key=lambda s: s.map(order) if s.name == "target_name" else s)
        out.append(df[columns].reset_index(drop=True))
    return tuple(out)


def _slug(name):
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:60] or "target"


def monthly_files(targets):
    """{path: CSV bytes}: all_targets_monthly.csv, all_targets_by_facility_type.csv and all_targets_by_area.csv with
    every target, and a folder per target with the same three (monthly.csv, by_facility_type.csv, by_area.csv)."""
    tables = {"monthly": compute_monthly(targets)}
    tables["by_facility_type"], tables["by_area"] = compute_breakdowns(targets)
    files = {f"all_targets_{kind}.csv": summary_csv(df) for kind, df in tables.items()}
    used = set()
    for target in dict.fromkeys(tables["monthly"].target_name):
        name = _slug(target)
        while name in used:
            name += "_"
        used.add(name)
        for kind, df in tables.items():
            files[f"{name}/{kind}.csv"] = summary_csv(df[df.target_name == target])
    return files


def monthly_zip(targets, single=False):
    """The monthly files as one zip (for the web panel). `single`: one target's three files only, at the top."""
    files = monthly_files(targets)
    if single:
        files = {name.split("/", 1)[1]: content for name, content in files.items() if "/" in name}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in files.items():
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
        path = os.path.join(folder, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(content)
    targets_written = len({name.split("/")[0] for name in files if "/" in name})
    print(f"Exported monthly series for {targets_written} targets to {folder}: a folder per target (monthly, by "
          f"facility type, by area) and all_targets_*.csv with every target")
    return folder


# ── Stored in the database, and copied to an external one ────────────────────────────────────────────────────

def _records(df, built_at):
    """Rows ready to insert: NaN / <NA> as NULL, numpy numbers as plain Python ones."""
    def plain(v):
        return None if pd.isna(v) else v.item() if hasattr(v, "item") else v
    return [{**{k: plain(v) for k, v in row.items()}, "built_at": built_at} for row in df.to_dict("records")]


def write_monthly(engine, df, built_at=None):
    """Replace the target_monthly table in `engine`'s database with `df`, in one transaction: created if missing,
    recreated if its columns differ from db.py's. Only this table is touched. Returns the number of rows."""
    built_at = built_at or datetime.now().isoformat(timespec="seconds")
    rows = _records(df[COLUMNS], built_at)
    with engine.begin() as conn:
        exists = inspect(conn).has_table(target_monthly.name)
        if exists:
            conn.execute(delete(target_monthly))  # first, so the transaction is open before any DROP (SQLite)
            if [c["name"] for c in inspect(conn).get_columns(target_monthly.name)] != [c.name for c in target_monthly.c]:
                target_monthly.drop(conn)
                exists = False
        if not exists:
            target_monthly.create(conn)
        if rows:
            conn.execute(insert(target_monthly), rows)
    return len(rows)


def build_target_monthly(targets=None):
    """Store the target list's monthly series in target_monthly (end of every update). Returns the rows stored."""
    from ...targets import load_target_operators
    targets = load_target_operators() if targets is None else targets
    df = compute_monthly(targets) if targets else pd.DataFrame(columns=COLUMNS)
    built_at = datetime.now().isoformat(timespec="seconds")
    engine = get_engine()
    count = write_monthly(engine, df, built_at)
    with engine.begin() as conn:
        conn.execute(delete(loads).where(loads.c.source == "target_monthly"))
        conn.execute(insert(loads), [{"source": "target_monthly", "unit": "table", "rows": count, "loaded_at": built_at}])
    print(f"[monthly] Saved {count:,} rows for {df.target_name.nunique()} targets in target_monthly")
    return count


def stored_monthly():
    """The target_monthly table as the last update (or menu 8) built it."""
    with get_engine().connect() as conn:
        return pd.read_sql(select(target_monthly).order_by(target_monthly.c.target_name, target_monthly.c.month,
                                                           target_monthly.c.province), conn)


def export_settings(env=None):
    """The external database's settings from .env: the same names as the main database's with EXPORT_ in front
    (EXPORT_DB_TYPE, EXPORT_DB_SERVER, EXPORT_DB_NAME, EXPORT_DB_AUTH, ..., or EXPORT_DATABASE_URL). None if
    none are set."""
    from ...db_connection import DatabaseSettings
    env = os.environ if env is None else env
    mapped = {key[len("EXPORT_"):]: value for key, value in env.items() if key.startswith("EXPORT_D") and value}
    return DatabaseSettings.from_env(mapped) if mapped else None


def check_export_settings(settings=None):
    """(settings, url) of the external database, or AtlasError E401 naming the .env setting to fix. Opens no
    connection (menu 9 checks this before its update)."""
    from ...alerts import AtlasError
    from ...db_connection import make_engine, database_url, problems
    s = settings or export_settings()
    if s is None:
        raise AtlasError("E401", "No export database: set EXPORT_DB_TYPE (sqlserver or azure_sql) with EXPORT_DB_SERVER, "
                                 "EXPORT_DB_NAME and EXPORT_DB_AUTH in .env, or EXPORT_DATABASE_URL (see .env.example)")
    if s.type == "sqlite" and not s.url:
        raise AtlasError("E401", "EXPORT_DB_TYPE=sqlite would be Atlas's own database: use EXPORT_DATABASE_URL="
                                 "sqlite:///<path> for a separate file, or a SQL Server / Azure SQL database")
    found = problems(s)
    if found:
        raise AtlasError("E401", "Export database settings in .env (with EXPORT_ in front): " + "; ".join(found))
    url = database_url(s)
    if str(make_engine().url) == str(make_engine(url, s).url):
        raise AtlasError("E401", "The export database is Atlas's own database: point EXPORT_* at a different one")
    return s, url


def export_monthly_to_db(settings=None, rebuild=True):
    """Menu 8 (and the end of menu 9): write the target list's monthly series to the external database in .env
    (EXPORT_DB_*), replacing its target_monthly table in one transaction (only that table is touched). `rebuild`:
    recompute it for the current target list first (and store it in Atlas's own database too). Returns the rows
    written."""
    from ...db_connection import make_engine, describe
    from ...progress import progress
    s, url = check_export_settings(settings)
    with progress("Monthly series to the export database", total=2) as steps:
        steps.item("Rebuilding the monthly series" if rebuild else "Reading the monthly series")
        if rebuild:
            build_target_monthly()
        df = stored_monthly()
        steps.advance()
        if df.empty:
            print("No monthly series to export (no target list, or no update has run yet).")
            return 0
        print(f"Writing {len(df):,} monthly rows ({df.target_name.nunique()} targets, through {df.month.max()}) to "
              f"{describe(s).replace('DATABASE_URL', 'EXPORT_DATABASE_URL', 1)} ...")
        steps.item("Writing to the export database")
        count = write_monthly(make_engine(url, s), df.drop(columns="built_at"), df.built_at.iloc[0])
        steps.advance()
    print(f"Done: table target_monthly replaced with {count:,} rows.")
    return count
