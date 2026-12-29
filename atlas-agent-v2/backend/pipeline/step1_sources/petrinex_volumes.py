import io
import hashlib
import zipfile
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
import requests
import pandas as pd
from sqlalchemy import select, delete, insert
from ...db import get_engine, volumes, loads, facility_volumes, volume_facilities, well_production, water_movements
from ...db import volume_store as VS
from ..step_log import say
from ...core import alerts
from ...core.progress import progress

# Petrinex volumetric data, Alberta and Saskatchewan (Petrinex runs both registries; same API and file layout):
# one zipped CSV per province and production month (Alberta ~8 MB zipped, Saskatchewan ~3 MB). Rows carry their
# province; the provinces' operator codes never collide (Alberta: 4 characters, Saskatchewan: 5 digits).
# Each month is totalled per operator × activity × product and stored in
# the `volumes` table, and per reporting facility (for the activities the metrics use) in `facility_volumes`, with
# each facility's type and location in `volume_facilities`; the water moved between facilities in `water_movements`. A month's rows are only ever replaced whole, in one
# transaction together with its `loads` records, so no month can be stored twice or half-written. The `loads`
# records tell an update what is missing, and recent months are refreshed because operators amend volumes afterwards.

URL = "https://www.petrinex.gov.ab.ca/publicdata/API/Files/{province}/Vol/{month}/CSV"
FIRST_MONTH = "2022-01"  # earliest month Petrinex publishes
REFRESH_MONTHS = 12      # most amendments land within a year
DOWNLOAD_ATTEMPTS = 2
DOWNLOAD_WORKERS = 3     # months downloading at once (each is read and saved one at a time, in order)
DOWNLOAD_AHEAD = 4       # months downloaded ahead of the one being saved: memory stays a few files, even on a first build

SOURCE = "petrinex_volumetric"  # this source's key in the `loads` table (Alberta; other provinces add a suffix)
FACILITY_SOURCE = "petrinex_facility_volumes"  # the same for the facility-level totals (added 2026-10-05)
WELL_SOURCE = "petrinex_well_volumes"  # the same for the per-well volumes (added 2026-10-26, the map)
WATER_SOURCE = "petrinex_water_movements"  # the same for the water moved between facilities (added 2026-12-29)
PROVINCES = {"AB": "Alberta", "SK": "Saskatchewan"}


def _province_key(base, province):
    """`base` for Alberta (the first province, so its keys carry no suffix), `base`_<province> for another."""
    if province == "AB":
        return base
    return f"{base}_{province.lower()}"


def source_key(province="AB"):
    """The `loads` key of a province's volumes: petrinex_volumetric (Alberta), petrinex_volumetric_sk..."""
    return _province_key(SOURCE, province)


def facility_source_key(province="AB"):
    """The `loads` key of a province's facility-level volumes: petrinex_facility_volumes, ..._sk."""
    return _province_key(FACILITY_SOURCE, province)


def well_source_key(province="AB"):
    """The `loads` key of a province's per-well volumes: petrinex_well_volumes, ..._sk."""
    return _province_key(WELL_SOURCE, province)


def water_source_key(province="AB"):
    """The `loads` key of a province's water movements: petrinex_water_movements, ..._sk."""
    return _province_key(WATER_SOURCE, province)


KEY_COLUMNS = ["ProductionMonth", "OperatorBAID", "OperatorName", "ActivityID", "ProductID"]
DB_COLUMNS = {"ProductionMonth": "production_month", "OperatorBAID": "operator_ba_id", "OperatorName": "operator_name",
              "ActivityID": "activity_id", "ProductID": "product_id", "Volume": "volume"}
# Facility level: the activities the metrics use (production, injection, flaring, venting, fuel), and each reporting
# facility's description (as the file gives it)
FACILITY_ACTIVITIES = ("PROD", "INJ", "FLARE", "VENT", "FUEL")
FACILITY_COLUMNS = {"ReportingFacilityID": "facility_id", "ReportingFacilityType": "facility_type",
                    "ReportingFacilitySubType": "subtype", "ReportingFacilitySubTypeDesc": "subtype_desc",
                    "ReportingFacilityName": "facility_name", "ReportingFacilityLocation": "location",
                    "FacilityTownship": "township", "FacilityRange": "range_number", "FacilityMeridian": "meridian"}
IN_CHUNK = 500  # facility IDs per IN (...) list: SQL Server accepts at most 2,100 parameters per statement
# Per well (the map): rows whose From/To is a well (FromToIDType WI), each a well event's volume reported at its battery;
# the same products as the operator metrics (metrics.VOLUMES), so a well's totals add up to its operator's
WELL_COLUMNS = ["FromToID", "FromToIDType"]
WELL_PRODUCTS = {("PROD", "OIL"): "oil_m3", ("PROD", "COND"): "cond_m3", ("PROD", "GAS"): "gas_e3m3",
                 ("PROD", "WATER"): "water_m3", ("INJ", "WATER"): "water_inj_m3", ("INJ", "GAS"): "gas_inj_e3m3",
                 ("INJ", "STEAM"): "steam_inj_m3"}
# Water moved between facilities: receipts and deliveries of these products, with the other side (From/To)
WATER_MOVES = ("REC", "DISP")
WATER_PRODUCTS = ("WATER", "FSHWTR", "BRKWTR")


def _months(first, last):
    """["2022-01", "2022-02", ..., last]"""
    year, month = map(int, first.split("-"))
    months = []
    while f"{year:04d}-{month:02d}" <= last:
        months.append(f"{year:04d}-{month:02d}")
        if month == 12:
            year, month = year + 1, 1
        else:
            month += 1
    return months


def _manifest(source):
    query = select(loads).where(loads.c.source == source).order_by(loads.c.unit)
    with get_engine().connect() as conn:
        return {row.unit: {"downloaded_at": row.loaded_at, "rows": row.rows, "zip_sha256": row.fingerprint}
                for row in conn.execute(query)}


def load_manifest(province="AB"):
    """{month: {"downloaded_at", "rows", "zip_sha256"}} for every stored month of a province."""
    return _manifest(source_key(province))


def load_facility_manifest(province="AB"):
    """The same for the facility-level volumes (months stored before 2026-10-05 have none until re-downloaded)."""
    return _manifest(facility_source_key(province))


def load_well_manifest(province="AB"):
    """The same for the per-well volumes (months stored before 2026-10-26 have none until re-downloaded)."""
    return _manifest(well_source_key(province))


def load_water_manifest(province="AB"):
    """The same for the water movements (months stored before 2026-12-29 have none until re-downloaded)."""
    return _manifest(water_source_key(province))


def _records(df):
    return df.astype(object).where(df.notna(), None).to_dict("records")


def _save_facilities(conn, month, province, facilities, details):
    """Replace a month's facility totals (through the volume store), and update each facility's details unless a later
    month already did."""
    VS.replace_month(conn, facility_volumes, province, month, facilities.assign(production_month=month))
    ids = list(details.facility_id)
    newer = set()
    f = volume_facilities.c
    for start in range(0, len(ids), IN_CHUNK):
        chunk = ids[start:start + IN_CHUNK]
        conn.execute(delete(volume_facilities).where(f.facility_id.in_(chunk) & (f.last_month <= month)))
        newer |= {i for (i,) in conn.execute(select(f.facility_id).where(f.facility_id.in_(chunk)))}
    fresh = details[~details.facility_id.isin(newer)]
    if len(fresh):
        conn.execute(insert(volume_facilities), _records(fresh.assign(province=province, last_month=month)))


def save_month(month, summary, sha, loaded_at=None, province="AB", facilities=None, details=None, wells=None,
               water=None):
    """Replace a province's month (its rows and `loads` records; with `facilities`, also its facility totals and
    details; with `wells`, its per-well volumes; with `water`, its water movements) in one transaction: all of it is saved, or none. The per-facility and
    per-well volumes go through the volume store: with Parquet files, a month's files are swapped in before the
    transaction commits, and if it doesn't, the month has no `loads` record and the next update writes it again."""
    records = _records(summary.rename(columns=DB_COLUMNS).assign(province=province))
    loaded_at = loaded_at or datetime.now().isoformat(timespec="seconds")
    with get_engine().begin() as conn:
        conn.execute(delete(volumes).where((volumes.c.production_month == month) & (volumes.c.province == province)))
        conn.execute(insert(volumes), records)
        sources = [(source_key(province), len(records))]
        if facilities is not None:
            _save_facilities(conn, month, province, facilities, details)
            sources.append((facility_source_key(province), len(facilities)))
        if wells is not None:
            VS.replace_month(conn, well_production, province, month, wells.assign(month=month))
            sources.append((well_source_key(province), len(wells)))
        if water is not None:
            VS.replace_month(conn, water_movements, province, month, water.assign(production_month=month))
            sources.append((water_source_key(province), len(water)))
        for source, rows in sources:
            conn.execute(delete(loads).where((loads.c.source == source) & (loads.c.unit == month)))
            conn.execute(insert(loads).values(source=source, unit=month, rows=rows, fingerprint=sha, loaded_at=loaded_at))


def _download(month, province="AB"):
    """The month's zip as bytes, or None if Petrinex hasn't published it (404)."""
    last_error = None
    for _ in range(DOWNLOAD_ATTEMPTS):
        try:
            response = requests.get(URL.format(province=province, month=month), timeout=300)
        except requests.RequestException as e:
            last_error = e
            continue
        if response.status_code == 404:
            return None
        if response.ok:
            return response.content
        last_error = f"HTTP {response.status_code}"
    raise RuntimeError(f"download failed: {last_error}")


def _read(zip_bytes, month):
    """One month's rows (the columns Atlas uses), after checking the file is what we expect. The download is a zip
    holding a zipped CSV."""
    outer = zipfile.ZipFile(io.BytesIO(zip_bytes))
    inner = zipfile.ZipFile(io.BytesIO(outer.read(outer.namelist()[0])))
    with inner.open(inner.namelist()[0]) as f:
        df = pd.read_csv(f, usecols=lambda c: c in KEY_COLUMNS + ["Volume"] + list(FACILITY_COLUMNS) + WELL_COLUMNS,
                         dtype=str)

    if df.empty:
        raise ValueError("the file has no rows")
    months_in_file = set(df["ProductionMonth"].unique())
    if months_in_file != {month}:
        raise ValueError(f"expected only {month}, the file contains {sorted(months_in_file)}")
    df["Volume"] = pd.to_numeric(df["Volume"], errors="coerce")  # masked volumes ("***") count as missing
    return df


def _summarize(zip_bytes, month):
    """Total one month's volumes per operator × activity × product."""
    return _operator_totals(_read(zip_bytes, month))


def _operator_totals(df):
    return df.groupby(KEY_COLUMNS, as_index=False)["Volume"].sum()


def _facility_totals(df):
    """(totals per facility × operator × activity × product for FACILITY_ACTIVITIES, without zeros; each facility's
    details). Files without the facility columns give two empty tables."""
    if "ReportingFacilityID" not in df:
        return (pd.DataFrame(columns=["facility_id", "operator_ba_id", "activity_id", "product_id", "volume"]),
                pd.DataFrame(columns=list(FACILITY_COLUMNS.values())))
    used = df[df.ActivityID.isin(FACILITY_ACTIVITIES) & df.ReportingFacilityID.notna()]
    totals = (used.groupby(["ReportingFacilityID", "OperatorBAID", "ActivityID", "ProductID"], as_index=False).Volume.sum()
              .rename(columns={"ReportingFacilityID": "facility_id", "OperatorBAID": "operator_ba_id",
                               "ActivityID": "activity_id", "ProductID": "product_id", "Volume": "volume"}))
    totals = totals[totals.volume.fillna(0) != 0]
    present = [c for c in FACILITY_COLUMNS if c in df]
    details = (df[df.ReportingFacilityID.isin(totals.facility_id)][present].drop_duplicates("ReportingFacilityID")
               .rename(columns=FACILITY_COLUMNS))
    return totals, details


def _well_totals(df):
    """One row per well event (FromToID) with its month's volumes as columns (WELL_PRODUCTS), zeros as blanks; a well
    with none of these volumes is left out. Files without the From/To columns give an empty table."""
    columns = ["well_id"] + list(WELL_PRODUCTS.values())
    if "FromToIDType" not in df:
        return pd.DataFrame(columns=columns)
    rows = df[(df.FromToIDType == "WI") & df.FromToID.notna()]
    rows = rows.assign(column=[WELL_PRODUCTS.get(k) for k in zip(rows.ActivityID, rows.ProductID)]).dropna(subset=["column"])
    wide = rows.pivot_table(index="FromToID", columns="column", values="Volume", aggfunc="sum")
    wide = wide.reindex(columns=list(WELL_PRODUCTS.values()))
    wide = wide.where(wide != 0).dropna(how="all").reset_index().rename(columns={"FromToID": "well_id"})
    return wide[columns]


def _water_movements(df):
    """The month's water received and delivered per facility, operator, product and other side (From/To ID and type,
    "" where blank), without zeros. Files without the From/To columns give an empty table."""
    columns = ["facility_id", "operator_ba_id", "activity_id", "product_id", "from_to_id", "from_to_type", "volume"]
    if "FromToIDType" not in df or "ReportingFacilityID" not in df:
        return pd.DataFrame(columns=columns)
    rows = df[df.ActivityID.isin(WATER_MOVES) & df.ProductID.isin(WATER_PRODUCTS) & df.ReportingFacilityID.notna()]
    rows = rows.assign(FromToID=rows.FromToID.fillna(""), FromToIDType=rows.FromToIDType.fillna(""))
    totals = (rows.groupby(["ReportingFacilityID", "OperatorBAID", "ActivityID", "ProductID", "FromToID", "FromToIDType"],
                           as_index=False).Volume.sum()
              .rename(columns={"ReportingFacilityID": "facility_id", "OperatorBAID": "operator_ba_id",
                               "ActivityID": "activity_id", "ProductID": "product_id", "FromToID": "from_to_id",
                               "FromToIDType": "from_to_type", "Volume": "volume"}))
    return totals[totals.volume.fillna(0) != 0][columns]


def _months_with_files(province):
    """The months whose facility totals, per-well totals and water movements are all stored: a `loads` record for each,
    and, where that record counts rows, the month's rows in the volume store (Parquet files can go missing while the
    records stay; such a month is downloaded again)."""
    facility, well = load_facility_manifest(province), load_well_manifest(province)
    water = load_water_manifest(province)
    with get_engine().connect() as conn:
        held = {facility_volumes.name: VS.partitions(conn, facility_volumes),
                well_production.name: VS.partitions(conn, well_production),
                water_movements.name: VS.partitions(conn, water_movements)}
    ok = lambda manifest, table, m: not manifest[m]["rows"] or (province, m) in held[table.name]
    return {m for m in set(facility) & set(well) & set(water)
            if ok(facility, facility_volumes, m) and ok(well, well_production, m) and ok(water, water_movements, m)}


def update_volumetric(today=None, province="AB"):
    """Download every month of a province that isn't stored yet, the stored months that have no facility-level or
    per-well totals yet (one-time backfills after 2026-10-05 and 2026-10-26), and re-download the last REFRESH_MONTHS
    stored months (and those without water movements, 2026-12-29).
    A month that fails keeps its previous data and is retried on the next update. Returns the months that failed."""
    manifest = load_manifest(province)
    facility_months = _months_with_files(province)
    this_month = (today or date.today()).strftime("%Y-%m")
    label = source_key(province)  # the update log's name for this province's volumes, on every line

    stored = sorted(manifest)
    missing = [m for m in _months(FIRST_MONTH, this_month) if m not in stored]
    refresh = []
    if REFRESH_MONTHS:  # ([-0:] would be every month)
        refresh = stored[-REFRESH_MONTHS:]
    backfill = [m for m in stored if m not in facility_months and m not in refresh]
    backfilling = ""
    if backfill:
        backfilling = f"{len(backfill)} for their facility, well and water totals, "
    say(label, f"{len(stored)} months stored; downloading {len(missing)} missing, {backfilling}"
               f"refreshing the last {len(refresh)}")

    new, updated, unchanged, unpublished, failed = [], [], [], [], []
    todo = missing + backfill + refresh
    with progress(f"Petrinex volumes ({PROVINCES[province]})", total=len(todo)) as bar:
        _download_months(todo, province, label, manifest, facility_months, bar, new, updated, unchanged, unpublished,
                         failed)
    stored = sorted(load_manifest(province))
    failed_months = ""
    if failed:
        failed_months = f" ({', '.join(failed)})"
    stored_span = ""
    if stored:
        stored_span = f", {stored[0]} to {stored[-1]}"
    say(label, f"{len(new)} new, {len(updated)} updated, {len(unchanged)} unchanged, {len(failed)} failed"
               f"{failed_months}; {len(stored)} months stored{stored_span}")
    # Only the current month (or last month, early in the month) is normally unpublished; older gaps are worth knowing
    gaps = [m for m in unpublished if stored and m < stored[-1]]
    if gaps:
        say(label, f"not published on Petrinex: {', '.join(gaps)}")
    return failed


def _download_months(todo, province, label, manifest, facility_months, bar, new, updated, unchanged, unpublished,
                     failed):
    """Download and save each month in `todo`, sorting each into the lists it belongs to. The downloads overlap
    (DOWNLOAD_WORKERS at once, up to DOWNLOAD_AHEAD ahead); reading and saving stay here, one month at a time in order,
    so the database keeps one writer."""
    with ThreadPoolExecutor(DOWNLOAD_WORKERS) as pool:
        ahead = deque()
        waiting = iter(todo)

        def top_up():
            for month in waiting:
                ahead.append((month, pool.submit(_download, month, province)))
                if len(ahead) >= DOWNLOAD_AHEAD:
                    return
        top_up()
        while ahead:
            month, download = ahead.popleft()
            top_up()
            _handle_month(month, download, province, label, manifest, facility_months, bar, new, updated, unchanged,
                          unpublished, failed)


def _handle_month(month, download, province, label, manifest, facility_months, bar, new, updated, unchanged,
                  unpublished, failed):
    """One month: its download's result (`download`, a future), read and saved unless unchanged or unpublished."""
    bar.item(month)
    try:
        zip_bytes = download.result()
        if zip_bytes is None:
            unpublished.append(month)
            return
        sha = hashlib.sha256(zip_bytes).hexdigest()
        if manifest.get(month, {}).get("zip_sha256") == sha and month in facility_months:
            unchanged.append(month)
            return
        df = _read(zip_bytes, month)
        summary = _operator_totals(df)
        facilities, details = _facility_totals(df)
        wells = _well_totals(df)
        water = _water_movements(df)
        # per month: an interrupted update keeps its work
        save_month(month, summary, sha, province=province, facilities=facilities, details=details, wells=wells,
                   water=water)
        if month in manifest:
            outcome = "updated"
            updated.append(month)
        else:
            outcome = "new"
            new.append(month)
        say(label, f"{month} {outcome}, {len(summary):,} operator totals, {len(facilities):,} facility totals, "
                   f"{len(wells):,} wells, {len(water):,} water movements")
    except Exception as e:
        code = alerts.record(f"{label} {month}", e).code
        say(label, f"{month} FAILED [{code}], kept the stored month: {e}")
        failed.append(month)
    finally:
        bar.advance()  # every month counts, whatever happened to it


def operator_names():
    """{BA code: the operator name it reported under most recently}."""
    query = select(volumes.c.operator_ba_id, volumes.c.operator_name, volumes.c.production_month).distinct()
    with get_engine().connect() as conn:
        names = pd.read_sql(query, conn)
    latest = names.sort_values("production_month").drop_duplicates("operator_ba_id", keep="last")
    return dict(zip(latest["operator_ba_id"], latest["operator_name"]))


def operator_volumes(ba_codes, activities=None):
    """The stored totals for these BA codes (optionally only these activities), without loading the rest."""
    query = select(volumes).where(volumes.c.operator_ba_id.in_(list(ba_codes)))
    if activities:
        query = query.where(volumes.c.activity_id.in_(list(activities)))
    with get_engine().connect() as conn:
        return pd.read_sql(query, conn)
