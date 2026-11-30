import io
import hashlib
from datetime import datetime
import pandas as pd
from sqlalchemy import select, delete, insert, inspect
from ...db import get_engine, loads, well_licences, incidents, inactive_wells, unique_rows
from ...core import alerts
from ..common.bronze import fetch

# Alberta Energy Regulator (AER) public data. Each dataset is a snapshot of the whole province that AER
# replaces regularly, so an update replaces the table whole, in one transaction with its `loads` record.
# A download that fails or doesn't look right keeps the previous snapshot. Unchanged files are skipped:
# static.aer.ca answers "not modified", and for the Tableau export the file's fingerprint is compared. A table whose
# columns changed in backend/db is re-downloaded and rebuilt even if the file didn't change (and recreated in the same
# transaction, as silver tables are).


def _date(series, fmt=None):
    """Dates as "YYYY-MM-DD" strings (None where missing or unreadable)."""
    parsed = pd.to_datetime(series, format=fmt, errors="coerce")
    return parsed.dt.strftime("%Y-%m-%d").where(parsed.notna(), None)


def _strip(series):
    return series.astype("string").str.strip()


def parse_well_licences(content):
    df = pd.read_csv(io.BytesIO(content), dtype=str)
    company = _strip(df["02.Company Name"])  # "Cenovus Energy Inc.(A5D4)"
    return pd.DataFrame({
        "licence_number": _strip(df["01.Licence Number"]),
        "ba_code": company.str.extract(r"\((\w{4})\)$")[0],
        "licence_status": _strip(df["08.Licence Status"]),
        "licence_status_date": _date(df["09.Licence Status Date"], "%d %b %Y"),
    })


def _other_substances(df):
    """The 2nd to 4th substances of each release as text, e.g. "Gas Production (Raw) 0.1 103m3 (0 recovered)";
    None when there are none. The file repeats its substance columns 4 times (pandas suffixes .1, .2, .3)."""
    parts = []
    for n in (1, 2, 3):
        name = df.get(f"Substance Released.{n}")
        if name is None:
            continue
        name = _strip(name)
        released, recovered, unit = (_strip(df[f"{c}.{n}"]).fillna("") for c in ("Volume Released", "Volume Recovered", "Volume Unit"))
        text = (name + " " + released + " " + unit).str.replace(r"\s+", " ", regex=True).str.strip()
        text = text.where(recovered == "", text + " (" + recovered + " recovered)")
        parts.append(text.where(name.notna() & (name != "")))
    if not parts:
        return pd.Series(None, index=df.index, dtype=object)
    joined = pd.concat(parts, axis=1).apply(lambda row: "; ".join(row.dropna()), axis=1)
    return joined.where(joined != "", None)


def parse_incidents(content):
    df = pd.read_csv(io.BytesIO(content), dtype=str, low_memory=False)
    return pd.DataFrame({
        "incident_number": _strip(df["IncidentNumber"]),
        "incident_date": _date(df["IncidentDate"], "%d %b %Y"),
        "incident_type": _strip(df["IncidentType"]),
        "source": _strip(df["Source"]),
        "cause_category": _strip(df["CauseCategory"]),
        "cause_type": _strip(df["CauseType"]),
        "failure_type": _strip(df["FailureType"]),
        "ba_code": _strip(df["LicenseeID"]),
        "licensee_name": _strip(df["LicenseeName"]),
        # The file repeats the substance/volume columns for up to 4 substances; the first is the main one
        "substance": _strip(df["Substance Released"]),
        "volume_released": pd.to_numeric(df["Volume Released"], errors="coerce"),
        "volume_unit": _strip(df["Volume Unit"]),
        # The log's details, as AER publishes them (labels quoted as given, e.g. "Conversion from ENV system" on
        # records converted from AER's older system)
        "volume_recovered": pd.to_numeric(df["Volume Recovered"], errors="coerce"),
        "other_substances": _other_substances(df),
        "location": _strip(df["Location"]),               # "06-28-001-06W4" (LSD-section-township-range W meridian)
        "licence_number": _strip(df["LicenceNumber"]),
        "licence_type": _strip(df["LicenceType"]),        # Pipeline / Well / Facility Licence
        "field_centre": _strip(df["FieldCentre"]),        # the AER field centre, e.g. "Bonnyville"
        "jurisdiction": _strip(df["Jurisdiction"]),
        "notification_date": _date(df["IncidentNotificationDate"], "%d %b %Y"),
        "complete_date": _date(df["IncidentCompleteDate"], "%d %b %Y"),
        "cleanup_date": _date(df["ReleaseCleanupDate"], "%d %b %Y"),
        "injuries": pd.to_numeric(df["InjuryCount"], errors="coerce").astype("Int64"),
        "fatalities": pd.to_numeric(df["FatalityCount"], errors="coerce").astype("Int64"),
        "release_offsite": _strip(df["ReleaseOffsite"]),
        "sensitive_area": _strip(df["SensitiveArea"]),
        "public_affected": _strip(df["PublicAffected"]),
        "environment_affected": _strip(df["EnvironmentAffected"]),
        "wildlife_affected": _strip(df["WildlifeLivestockAffected"]),
        "area_affected": _strip(df["AreaAffected"]),
    })


def parse_inactive_wells(content):
    df = pd.read_excel(io.BytesIO(content), header=2, dtype=str)  # two title rows above the header
    return pd.DataFrame({
        "licence_number": _strip(df["Well Licence Number"]),
        "ba_code": _strip(df["BA Code"]),
        "uwi": _strip(df["UWI"]),
        "licence_status": _strip(df["Licence Status"]),
        "inactive_date": _date(df["Directive 13 Inactive Status Date"]),
        "aer_risk_class": _strip(df["AER Deemed Risk Class"]),
        "compliance_status": _strip(df["Directive 13 Compliance Status"]),
    })


# key: (name, URL, landing page to cite, table, parser, minimum rows for the file to count as complete)
DATASETS = {
    "aer_well_licences": (
        "AER Well Licence List (all Alberta)",
        "https://www2.aer.ca/t/Production/views/COM-WellLicenceAllList/WellLicenceAllAB.csv",
        "https://www.aer.ca/data-and-performance-reports/activity-and-data/licence-reports",
        well_licences, parse_well_licences, 400_000,
    ),
    "aer_incidents": (
        "AER FIS Incident Release Report",
        "https://static.aer.ca/prd/documents/data/FIS_EDD_Release_Report.csv",
        "https://www.aer.ca/data-and-performance-reports/activity-and-data/lists-and-activities/"
        "field-surveillance-incident-inspection-list",
        incidents, parse_incidents, 50_000,
    ),
    "aer_inactive_wells": (
        "AER Inactive Well Licence List (Directive 013)",
        "https://static.aer.ca/prd/data/codes/Inactive_Well_Licence_List.xlsx",
        "https://static.aer.ca/prd/data/codes/Inactive_Well_Licence_List.xlsx",
        inactive_wells, parse_inactive_wells, 30_000,
    ),
}


def load_record(key):
    """The dataset's `loads` row as a dict ({} if never loaded)."""
    with get_engine().connect() as conn:
        row = conn.execute(select(loads).where(loads.c.source == key)).first()
    if not row:
        return {}
    return dict(row._mapping)


def _stored_columns(conn, table):
    return {c["name"] for c in inspect(conn).get_columns(table.name)}


def columns_changed(table):
    """True if the stored table's columns differ from its definition in backend/db (a new column not loaded yet)."""
    with get_engine().connect() as conn:
        return _stored_columns(conn, table) != {c.name for c in table.columns}


def save_snapshot(key, table, rows, fingerprint):
    """Replace the table's rows and the dataset's `loads` record in one transaction: all of it, or none. A table whose
    columns changed in backend/db is recreated inside the transaction."""
    rows = unique_rows(table, rows)
    records = rows.astype(object).where(rows.notna(), None).to_dict("records")
    with get_engine().begin() as conn:
        # The DELETE comes first: SQLite's driver only opens the transaction at a data change, so a DROP issued first
        # would take effect at once instead of being undone when the load fails
        conn.execute(delete(table))
        if _stored_columns(conn, table) != {c.name for c in table.columns}:
            print(f"[aer] {table.name}: columns changed in backend/db, recreating the table")
            table.drop(conn)
            table.create(conn)
        conn.execute(insert(table), records)
        conn.execute(delete(loads).where(loads.c.source == key))
        conn.execute(insert(loads).values(source=key, unit="snapshot", rows=len(records), fingerprint=fingerprint,
                                          loaded_at=datetime.now().isoformat(timespec="seconds")))


def update_dataset(key):
    """Download, check and store one dataset. Returns "new", "updated" or "unchanged"; raises on failure."""
    name, url, _, table, parse, min_rows = DATASETS[key]
    previous = load_record(key)
    rebuild = columns_changed(table)  # new columns in backend/db: load the file again even if it didn't change
    since = None  # never loaded, or rebuilding: download the file whatever its date
    if previous and not rebuild:
        since = datetime.fromisoformat(previous["loaded_at"]).astimezone()
    content = fetch(url, since=since)
    if content is None:
        return "unchanged"
    fingerprint = hashlib.sha256(content).hexdigest()
    if previous.get("fingerprint") == fingerprint and not rebuild:
        return "unchanged"

    rows = parse(content)
    rows = rows[rows["ba_code"].notna() & (rows["ba_code"] != "")]
    if len(rows) < min_rows:
        raise ValueError(f"only {len(rows):,} usable rows (expected at least {min_rows:,}); the file may be incomplete")
    save_snapshot(key, table, rows, fingerprint)
    if previous:
        return "updated"
    return "new"


def update_aer(keys=None):
    """Update every AER dataset (or just `keys`). One failing dataset doesn't stop the others.
    Returns the keys that failed."""
    from ...core.progress import progress
    failed = []
    todo = list(keys or DATASETS)
    with progress("AER datasets", total=len(todo)) as bar:
        for n, key in enumerate(todo, 1):
            bar.item(DATASETS[key][0])
            place = f"[aer] {n}/{len(todo)} {DATASETS[key][0]}"
            try:
                result = update_dataset(key)
                rows = load_record(key).get("rows", 0)
                print(f"{place}: finished, {result} ({rows:,} rows)")
            except Exception as e:
                print(f"{place}: FAILED [{alerts.record(key, e).code}], keeping the previous data: {e}")
                failed.append(key)
            bar.advance()
    return failed


def operator_rows(key, ba_codes):
    """The dataset's stored rows for these BA codes (the columns the stored table has: one added to backend/db appears
    after the next update)."""
    table = DATASETS[key][3]
    with get_engine().connect() as conn:
        stored = _stored_columns(conn, table)
        columns = [c for c in table.columns if c.name in stored]
        return pd.read_sql(select(*columns).where(table.c.ba_code.in_(list(ba_codes))), conn)
