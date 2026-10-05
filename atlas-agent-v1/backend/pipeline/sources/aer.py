import io
import hashlib
from datetime import datetime
import pandas as pd
from sqlalchemy import select, delete, insert
from ...db import get_engine, loads, well_licences, incidents, inactive_wells
from ... import alerts
from ..download import fetch

# Alberta Energy Regulator (AER) public data. Each dataset is a snapshot of the whole province that AER
# replaces regularly, so an update replaces the table whole, in one transaction with its `loads` record.
# A download that fails or doesn't look right keeps the previous snapshot. Unchanged files are skipped:
# static.aer.ca answers "not modified", and for the Tableau export the file's fingerprint is compared.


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
    return dict(row._mapping) if row else {}


def save_snapshot(key, table, rows, fingerprint):
    """Replace the table's rows and the dataset's `loads` record in one transaction: all of it, or none."""
    records = rows.astype(object).where(rows.notna(), None).to_dict("records")
    with get_engine().begin() as conn:
        conn.execute(delete(table))
        conn.execute(insert(table), records)
        conn.execute(delete(loads).where(loads.c.source == key))
        conn.execute(insert(loads).values(source=key, unit="snapshot", rows=len(records), fingerprint=fingerprint,
                                          loaded_at=datetime.now().isoformat(timespec="seconds")))


def update_dataset(key):
    """Download, check and store one dataset. Returns "new", "updated" or "unchanged"; raises on failure."""
    name, url, _, table, parse, min_rows = DATASETS[key]
    previous = load_record(key)
    since = datetime.fromisoformat(previous["loaded_at"]).astimezone() if previous else None
    content = fetch(url, since=since)
    if content is None:
        return "unchanged"
    fingerprint = hashlib.sha256(content).hexdigest()
    if previous.get("fingerprint") == fingerprint:
        return "unchanged"

    rows = parse(content)
    rows = rows[rows["ba_code"].notna() & (rows["ba_code"] != "")]
    if len(rows) < min_rows:
        raise ValueError(f"only {len(rows):,} usable rows (expected at least {min_rows:,}); the file may be incomplete")
    save_snapshot(key, table, rows, fingerprint)
    return "updated" if previous else "new"


def update_aer(keys=None):
    """Update every AER dataset (or just `keys`). One failing dataset doesn't stop the others.
    Returns the keys that failed."""
    from ...progress import progress
    failed = []
    todo = list(keys or DATASETS)
    with progress("AER datasets", total=len(todo)) as bar:
        for key in todo:
            bar.item(DATASETS[key][0])
            try:
                result = update_dataset(key)
                rows = load_record(key).get("rows", 0)
                print(f"[aer] {DATASETS[key][0]}: {result} ({rows:,} rows)")
            except Exception as e:
                print(f"[aer] {DATASETS[key][0]} failed [{alerts.record(key, e).code}], keeping the previous data: {e}")
                failed.append(key)
            bar.advance()
    return failed


def operator_rows(key, ba_codes):
    """The dataset's stored rows for these BA codes."""
    table = DATASETS[key][3]
    with get_engine().connect() as conn:
        return pd.read_sql(select(table).where(table.c.ba_code.in_(list(ba_codes))), conn)
