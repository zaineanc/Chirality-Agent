import io
import hashlib
import zipfile
from datetime import date, datetime
import requests
import pandas as pd
from sqlalchemy import select, delete, insert
from ...db import get_engine, volumes, loads
from ... import alerts

# Petrinex volumetric data, Alberta and Saskatchewan (Petrinex runs both registries; same API and file layout):
# one zipped CSV per province and production month (Alberta ~8 MB zipped, Saskatchewan ~3 MB). Rows carry their
# province; the provinces' operator codes never collide (Alberta: 4 characters, Saskatchewan: 5 digits).
# It is not text for the vector DB: each month is totalled per operator × activity × product and stored in
# the `volumes` table. A month's rows are only ever replaced whole, in one transaction together with its
# `loads` record, so no month can be stored twice or half-written. The `loads` records tell an update what
# is missing, and recent months are refreshed because operators amend volumes afterwards.

URL = "https://www.petrinex.gov.ab.ca/publicdata/API/Files/{province}/Vol/{month}/CSV"
CITATION_URL = "https://www.petrinex.ca/PD/Pages/default.aspx"
FIRST_MONTH = "2022-01"  # earliest month Petrinex publishes
REFRESH_MONTHS = 12      # most amendments land within a year
DOWNLOAD_ATTEMPTS = 2

SOURCE = "petrinex_volumetric"  # this source's key in the `loads` table (Alberta; other provinces add a suffix)
PROVINCES = {"AB": "Alberta", "SK": "Saskatchewan"}


def source_key(province="AB"):
    """The `loads` key of a province's volumes: petrinex_volumetric (Alberta), petrinex_volumetric_sk..."""
    return SOURCE if province == "AB" else f"{SOURCE}_{province.lower()}"
KEY_COLUMNS = ["ProductionMonth", "OperatorBAID", "OperatorName", "ActivityID", "ProductID"]
DB_COLUMNS = {"ProductionMonth": "production_month", "OperatorBAID": "operator_ba_id", "OperatorName": "operator_name",
              "ActivityID": "activity_id", "ProductID": "product_id", "Volume": "volume"}


def _months(first, last):
    """["2022-01", "2022-02", ..., last]"""
    year, month = map(int, first.split("-"))
    months = []
    while f"{year:04d}-{month:02d}" <= last:
        months.append(f"{year:04d}-{month:02d}")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return months


def load_manifest(province="AB"):
    """{month: {"downloaded_at", "rows", "zip_sha256"}} for every stored month of a province."""
    query = select(loads).where(loads.c.source == source_key(province)).order_by(loads.c.unit)
    with get_engine().connect() as conn:
        return {row.unit: {"downloaded_at": row.loaded_at, "rows": row.rows, "zip_sha256": row.fingerprint}
                for row in conn.execute(query)}


def save_month(month, summary, sha, loaded_at=None, province="AB"):
    """Replace a province's month (its rows and `loads` record) in one transaction: all of it is saved, or none."""
    records = summary.rename(columns=DB_COLUMNS).assign(province=province)
    records = records.astype(object).where(records.notna(), None).to_dict("records")
    source = source_key(province)
    with get_engine().begin() as conn:
        conn.execute(delete(volumes).where((volumes.c.production_month == month) & (volumes.c.province == province)))
        conn.execute(insert(volumes), records)
        conn.execute(delete(loads).where((loads.c.source == source) & (loads.c.unit == month)))
        conn.execute(insert(loads).values(source=source, unit=month, rows=len(records), fingerprint=sha,
                                          loaded_at=loaded_at or datetime.now().isoformat(timespec="seconds")))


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


def _summarize(zip_bytes, month):
    """Total one month's volumes per operator × activity × product, after checking the file is what we expect.
    The download is a zip holding a zipped CSV."""
    outer = zipfile.ZipFile(io.BytesIO(zip_bytes))
    inner = zipfile.ZipFile(io.BytesIO(outer.read(outer.namelist()[0])))
    with inner.open(inner.namelist()[0]) as f:
        df = pd.read_csv(f, usecols=KEY_COLUMNS + ["Volume"], dtype=str)

    if df.empty:
        raise ValueError("the file has no rows")
    months_in_file = set(df["ProductionMonth"].unique())
    if months_in_file != {month}:
        raise ValueError(f"expected only {month}, the file contains {sorted(months_in_file)}")

    df["Volume"] = pd.to_numeric(df["Volume"], errors="coerce")  # masked volumes ("***") count as missing
    return df.groupby(KEY_COLUMNS, as_index=False)["Volume"].sum()


def update_volumetric(today=None, province="AB"):
    """Download every month of a province that isn't stored yet, and re-download the last REFRESH_MONTHS stored
    months. A month that fails keeps its previous data and is retried on the next update.
    Returns the months that failed."""
    manifest = load_manifest(province)
    this_month = (today or date.today()).strftime("%Y-%m")
    label = "petrinex volumetric" + ("" if province == "AB" else f" {province}")

    stored = sorted(manifest)
    missing = [m for m in _months(FIRST_MONTH, this_month) if m not in stored]
    refresh = stored[-REFRESH_MONTHS:]
    print(f"[{label}] {len(stored)} months stored; downloading {len(missing)} missing, "
          f"refreshing the last {len(refresh)}...")

    new, updated, unchanged, unpublished, failed = [], [], [], [], []
    for month in missing + refresh:
        try:
            zip_bytes = _download(month, province)
            if zip_bytes is None:
                unpublished.append(month)
                continue
            sha = hashlib.sha256(zip_bytes).hexdigest()
            if manifest.get(month, {}).get("zip_sha256") == sha:
                unchanged.append(month)
                continue
            summary = _summarize(zip_bytes, month)
            save_month(month, summary, sha, province=province)  # per month: an interrupted update keeps its work
        except Exception as e:
            print(f"[{label}] {month} failed [{alerts.record(f'{source_key(province)} {month}', e).code}], "
                  f"keeping what was stored before: {e}")
            failed.append(month)
            continue

        (updated if month in manifest else new).append(month)
        print(f"[{label}] {month}: {len(summary):,} totals saved")

    stored = sorted(load_manifest(province))
    print(f"[{label}] Done: {len(new)} new, {len(updated)} updated, {len(unchanged)} unchanged, "
          f"{len(failed)} failed{' (' + ', '.join(failed) + ')' if failed else ''}. "
          f"Stored: {len(stored)} months" + (f", {stored[0]} to {stored[-1]}" if stored else ""))
    # Only the current month (or last month, early in the month) is normally unpublished; older gaps are worth knowing
    gaps = [m for m in unpublished if stored and m < stored[-1]]
    if gaps:
        print(f"[{label}] Not available on Petrinex: {', '.join(gaps)}")
    return failed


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
