"""Data sources: Petrinex volumes (Alberta and Saskatchewan), the Petrinex reference lists, AER
snapshots, and the AER in-situ presentations in the vector DB."""
import os
from datetime import date
import pytest


# Optional: a real Petrinex monthly zip (e.g. .../Vol/2026-07/CSV saved as a file) for the parser test
REAL_ZIP_JULY = os.environ.get("PETRINEX_SAMPLE_ZIP", "")


def _stored(table, column, values, engine):
    """The stored rows of `table` whose `column` is one of `values` (read back after an update; always the test's
    own engine, never the real database)."""
    import pandas as pd
    from sqlalchemy import select
    with engine.connect() as conn:
        return pd.read_sql(select(table).where(table.c[column].in_(list(values))), conn)


# ---------- volumetric (temp database, fake downloader) ----------

def _count(engine, month=None):
    from sqlalchemy import select, func
    from backend.db import volumes
    query = select(func.count()).select_from(volumes)
    if month:
        query = query.where(volumes.c.production_month == month)
    with engine.connect() as conn:
        return conn.execute(query).scalar()


def test_months_across_years():
    from backend.pipeline.step1_sources.petrinex_volumes import _months
    assert _months("2025-11", "2026-02") == ["2025-11", "2025-12", "2026-01", "2026-02"]


@pytest.mark.skipif(not os.path.exists(REAL_ZIP_JULY), reason="set PETRINEX_SAMPLE_ZIP to a Petrinex monthly zip")
def test_summarize_real_file_and_reject_wrong_month():
    from backend.pipeline.step1_sources.petrinex_volumes import _operator_totals, _read
    data = open(REAL_ZIP_JULY, "rb").read()
    summary = _operator_totals(_read(data, "2026-07"))
    assert len(summary) > 10000 and set(summary.ProductionMonth) == {"2026-07"}
    with pytest.raises(ValueError, match="expected only 2026-06"):
        _read(data, "2026-06")
    with pytest.raises(Exception):
        _read(b"not a zip", "2026-07")


@pytest.mark.skipif(not os.path.exists(REAL_ZIP_JULY), reason="set PETRINEX_SAMPLE_ZIP to a Petrinex monthly zip")
def test_update_flow_new_unchanged_failed_unpublished(temp_volumetric, monkeypatch):
    V, engine = temp_volumetric
    real = open(REAL_ZIP_JULY, "rb").read()
    state = {"fail": False}

    def fake_download(month, province="AB"):
        if month == "2026-07":
            if state["fail"]:
                raise RuntimeError("simulated network error")
            return real
        return None  # every other month: "not published"

    monkeypatch.setattr(V, "FIRST_MONTH", "2026-06")
    monkeypatch.setattr(V, "_download", fake_download)
    today = date(2026, 8, 15)

    assert V.update_volumetric(today) == []                       # first run: 2026-07 new
    manifest = V.load_manifest()
    assert list(manifest) == ["2026-07"] and _count(engine, "2026-07") == manifest["2026-07"]["rows"] > 10000

    assert V.update_volumetric(today) == []                       # second run: unchanged
    assert V.load_manifest() == manifest and _count(engine) == manifest["2026-07"]["rows"]

    state["fail"] = True                                           # third run: download fails, data kept
    assert V.update_volumetric(today) == ["2026-07"]
    assert V.load_manifest() == manifest and _count(engine) == manifest["2026-07"]["rows"]

    cenovus = _stored(V.volumes, "operator_ba_id", {"A5D4"}, engine)
    assert cenovus.operator_name.iloc[-1].startswith("CENOVUS") and "PROD" in set(cenovus.activity_id)


def test_months_download_a_few_at_a_time_and_are_handled_in_order(monkeypatch):
    """Downloads overlap (DOWNLOAD_WORKERS at once, never more), while each month is read and saved one at a time in
    its order; a month that fails to download is noted and the rest go on."""
    import threading
    import time
    from backend.pipeline.step1_sources import petrinex_volumes as V
    state = {"now": 0, "most": 0}
    lock = threading.Lock()

    def fake_download(month, province="AB"):
        with lock:
            state["now"] += 1
            state["most"] = max(state["most"], state["now"])
        time.sleep(0.05)
        with lock:
            state["now"] -= 1
        if month == "2026-03":
            raise RuntimeError("simulated network error")
        return None  # "not published"

    class Bar:
        def item(self, label):
            pass

        def advance(self):
            pass
    monkeypatch.setattr(V, "_download", fake_download)
    monkeypatch.setattr(V.alerts, "record", lambda key, error: type("F", (), {"code": "E102"})())
    todo = [f"2026-{m:02d}" for m in range(1, 11)]
    new, updated, unchanged, unpublished, failed = [], [], [], [], []
    V._download_months(todo, "AB", "petrinex_volumetric", {}, set(), Bar(), new, updated, unchanged, unpublished, failed)
    assert failed == ["2026-03"]
    assert unpublished == [m for m in todo if m != "2026-03"], "handled in their order"
    assert 1 < state["most"] <= V.DOWNLOAD_WORKERS


def test_saving_a_month_twice_replaces_it(temp_volumetric):
    import pandas as pd
    V, engine = temp_volumetric
    rows = pd.DataFrame({"ProductionMonth": ["2026-01"] * 2, "OperatorBAID": ["X1", "X2"], "OperatorName": ["A", "B"],
                         "ActivityID": ["PROD"] * 2, "ProductID": ["OIL"] * 2, "Volume": [1.5, None]})
    V.save_month("2026-01", rows, "sha1")
    V.save_month("2026-01", rows.head(1), "sha2")
    assert _count(engine, "2026-01") == 1 and V.load_manifest()["2026-01"]["zip_sha256"] == "sha2"


def test_failed_save_leaves_nothing(temp_volumetric):
    import pandas as pd
    V, engine = temp_volumetric
    good = pd.DataFrame({"ProductionMonth": ["2026-02"], "OperatorBAID": ["X1"], "OperatorName": ["A"],
                         "ActivityID": ["PROD"], "ProductID": ["OIL"], "Volume": [1.0]})
    V.save_month("2026-02", good, "sha-good")
    bad = good.assign(ActivityID=[None])  # activity_id is required, so the insert fails halfway through the save
    with pytest.raises(Exception):
        V.save_month("2026-02", bad, "sha-bad")
    assert _count(engine, "2026-02") == 1 and V.load_manifest()["2026-02"]["zip_sha256"] == "sha-good",         "a failed save must leave the previous rows and load record untouched"


# ---------- AER (temp database, fake downloader) ----------

ST37_HEADER = ("Well_Licence_Number", "Licensee_BA_ID", "Licensee", "Licence_Status", "Licence_Status_Date",
               "Ground_Elevation", "Spud_Date", "Most_Recent_Final_Drill_Date", "Energy_Devlpmt_Category_Type",
               "Licence_Surface_Location_Label", "SH_Actual_Latitude", "SH_Actual_Longitude")


def _st37_zip(rows):
    """ST37's zip (V2/ST37_SH.xlsx, the surface-hole sheet as AER publishes it) holding these rows."""
    import io
    import zipfile
    import openpyxl
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append(ST37_HEADER)
    for licence, ba, status, day in rows:
        sheet.append((licence, ba, "Some Co.", status, day, 700.0, "20200101", "20200201", "x", "08-09-051-25W4", 55.0, -118.0))
    xlsx = io.BytesIO()
    book.save(xlsx)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("V2/ST37_SH.xlsx", xlsx.getvalue())
    return out.getvalue()


LICENCES = _st37_zip([("0000001", "T001", "Issued", "09/01/2026"), ("0000002", "T001", "Abandoned", "01/30/2015"),
                      ("0000003", "T002", "Issued", "01/01/2020")])


def test_parse_well_licences_from_st37():
    from backend.pipeline.step1_sources.aer import parse_well_licences
    rows = parse_well_licences(LICENCES)
    assert rows["ba_code"].tolist() == ["T001", "T001", "T002"]
    assert rows["licence_status_date"].tolist() == ["2026-09-01", "2015-01-30", "2020-01-01"], "month first"
    assert rows["licence_number"].iloc[0] == "0000001" and rows["licence_status"].iloc[1] == "Abandoned"


def test_aer_update_flow(temp_aer, monkeypatch):
    aer = temp_aer
    key = "aer_well_licences"
    state = {"content": LICENCES}
    monkeypatch.setattr(aer, "fetch", lambda url, since=None: state["content"])
    monkeypatch.setattr(aer, "DATASETS", {key: aer.DATASETS[key][:5] + (2,)})  # tiny test file: 2 rows minimum
    assert aer.update_dataset(key) == "new" and aer.load_record(key)["rows"] == 3
    assert aer.update_dataset(key) == "unchanged"                  # same bytes: fingerprint matches
    state["content"] = None
    assert aer.update_dataset(key) == "unchanged"                  # server said "not modified"
    state["content"] = _st37_zip([])  # header only: too few rows
    with pytest.raises(ValueError, match="too few|usable rows"):
        aer.update_dataset(key)
    monkeypatch.setattr(aer, "fetch", lambda url, since=None: (_ for _ in ()).throw(RuntimeError("network down")))
    assert aer.update_aer([key]) == [key]
    assert aer.load_record(key)["rows"] == 3 and len(_stored(aer.DATASETS[key][3], "ba_code", {"T001"}, aer.get_engine())) == 2, "old snapshot kept"
    # a new address for the dataset: downloaded whatever the old file's date (no "not modified" from the old load)
    asked = []
    monkeypatch.setattr(aer, "fetch", lambda url, since=None: asked.append(since) or LICENCES)
    monkeypatch.setattr(aer, "DATASETS", {key: (aer.DATASETS[key][0], "https://example.org/moved.zip") + aer.DATASETS[key][2:]})
    assert aer.update_dataset(key) == "updated" and asked == [None]
    assert aer.update_dataset(key) == "unchanged" and asked[-1] is not None, "then dated requests again"


# The AER release file's real header: 53 columns, then the substance columns repeated for up to 4 substances
RELEASE_HEADER = ["IncidentNumber", "IncidentType", "Location", "IncidentLSD", "IncidentSection", "IncidentTownship",
                  "IncidentRange", "IncidentMeridian", "LicenceNumber", "LicenceType", "IncidentDate",
                  "IncidentNotificationDate", "IncidentCompleteDate", "Source", "CauseCategory", "CauseType",
                  "FailureType", "StrikeArea", "FieldCentre", "LicenseeID", "LicenseeName", "InjuryCount",
                  "FatalityCount", "Jurisdiction", "ReleaseOffsite", "SensitiveArea", "CSUFileNumber",
                  "ReviewClosureType", "ReviewClosureTypeDesc", "PublicAffected", "EnvironmentAffected",
                  "WildlifeLivestockAffected", "AreaAffected", "PublicEvacuatedCount", "ReleaseCleanupDate",
                  "PipelineLicenceSegmentID", "PipelineLicenceLineNo", "PipeDamageType", "PipeTestFailure",
                  "PipelineOutsideDiameter(mm)", "PipeGrade", "PipeWallThickness(mm)", "SegmentLength", "SegmentStatus",
                  "SegmentCrossingType", "PipeType", "PipeMaterial", "PipeMaxOperatingPressure", "PipeStressLevel",
                  "PipeJointMethod", "PipeExternalCoating", "PipeInternalProtection", "CICReferenceNumber"]
SUBSTANCE = ["Substance Released", "Volume Released", "Volume Recovered", "Volume Unit"]


def _release_csv(rows):
    """A release file with the real header; each row = ({column: value}, [(substance, released, recovered, unit)])."""
    import csv
    import io
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(RELEASE_HEADER + SUBSTANCE * 4)
    for values, substances in rows:
        cells = [values.get(c, "") for c in RELEASE_HEADER]
        for n in range(4):
            if n < len(substances):
                cells += list(substances[n])
            else:
                cells += ["", "", "", ""]
        writer.writerow(cells)
    return out.getvalue().encode()


RELEASES_CSV = _release_csv([
    ({"IncidentNumber": "20262640", "IncidentType": "Release", "Location": "06-28-001-06W4", "LicenceNumber": "37949    ",
      "LicenceType": "Pipeline Licence", "IncidentDate": "04 Oct 2026", "IncidentNotificationDate": "04 Oct 2026",
      "Source": "Water Pipeline", "CauseCategory": "Operations", "CauseType": "Hydraulic Fracturing",
      "FailureType": "Leak", "FieldCentre": "Bonnyville", "LicenseeID": "T001", "LicenseeName": "Test Energy Ltd.",
      "InjuryCount": "1", "FatalityCount": "0", "ReleaseOffsite": "No", "SensitiveArea": "Yes",
      "PublicAffected": "No affect/Normal Notification", "EnvironmentAffected": "Air/Land",
      "WildlifeLivestockAffected": "No affect", "AreaAffected": "100 square meters or less",
      "ReleaseCleanupDate": "06 Oct 2026"},
     [("Produced Water", "7", "5", "m3"), ("Gas Production (Raw)", "0.1", "0", "103m3")]),
    ({"IncidentNumber": "19940265", "IncidentType": "Release", "Location": "01-01-001-01W4", "IncidentDate": "15 Jan 1994",
      "Source": "Oil Well", "LicenseeID": "T002", "LicenseeName": "Other Corp."}, [("Crude Oil", "1", "0", "m3")]),
    ({"IncidentNumber": "19750001", "IncidentType": "Release", "IncidentDate": "01 Jan 1975", "Source": "Oil Well"},
     [("Crude Oil", "2", "", "m3")]),  # no licensee code: skipped on update
])


def test_parse_incidents_keeps_the_log_columns():
    from backend.pipeline.step1_sources.aer import parse_incidents
    rows = parse_incidents(RELEASES_CSV).set_index("incident_number")
    first = rows.loc["20262640"]
    assert (first.substance, first.volume_released, first.volume_recovered, first.volume_unit) == ("Produced Water", 7, 5, "m3")
    assert first.other_substances == "Gas Production (Raw) 0.1 103m3 (0 recovered)", "2nd-4th substances as text"
    assert (first.location, first.licence_number, first.licence_type) == ("06-28-001-06W4", "37949", "Pipeline Licence")
    assert (first.incident_date, first.notification_date, first.cleanup_date) == ("2026-10-04", "2026-10-04", "2026-10-06")
    assert pd_isna(first.complete_date) and (first.injuries, first.fatalities) == (1, 0), "no date: blank (stored as NULL)"
    assert (first.sensitive_area, first.area_affected, first.field_centre) == ("Yes", "100 square meters or less", "Bonnyville")
    old = rows.loc["19940265"]
    assert pd_isna(old.other_substances) and pd_isna(old.injuries), "nothing more released; no count given: blank"


def pd_isna(value):
    import pandas as pd
    return pd.isna(value)


def test_aer_table_with_new_columns_is_rebuilt_on_the_next_update(temp_aer, monkeypatch):
    """A table whose columns changed in backend/db keeps working (old columns), then the next update loads the file again
    even though AER says it didn't change, and recreates the table with the new columns."""
    import hashlib
    from sqlalchemy import Column, Float, MetaData, String, Table, insert
    aer = temp_aer
    key, engine = "aer_incidents", aer.get_engine()

    def old_type(name):  # the old table kept every column as text but the volume
        if name == "volume_released":
            return Float
        return String(200)

    old = Table("incidents", MetaData(), *[Column(c.name, old_type(c.name))
                                           for c in aer.incidents.columns if c.name in (
        "incident_number", "incident_date", "incident_type", "source", "cause_category", "cause_type", "failure_type",
        "ba_code", "licensee_name", "substance", "volume_released", "volume_unit")])
    with engine.begin() as conn:  # the table as menu 3 stored it before the log's columns existed
        aer.incidents.drop(conn)
        old.create(conn)
        conn.execute(insert(old), [{"incident_number": "OLD1", "incident_date": "2020-01-01", "ba_code": "T001"}])
        conn.execute(insert(aer.loads).values(source=key, unit="snapshot", rows=1, loaded_at="2026-10-16T13:00:00",
                                              fingerprint=hashlib.sha256(RELEASES_CSV).hexdigest()))
    assert aer.columns_changed(aer.incidents)
    before = _stored(old, "ba_code", {"T001"}, aer.get_engine())
    assert before.incident_number.tolist() == ["OLD1"]

    asked = []
    def fetch(url, since=None):  # AER: "not modified" to a conditional request
        asked.append(since)
        if since:
            return None
        return RELEASES_CSV
    monkeypatch.setattr(aer, "fetch", fetch)
    monkeypatch.setattr(aer, "DATASETS", {key: aer.DATASETS[key][:5] + (1,)})
    assert aer.update_dataset(key) == "updated" and asked == [None], "same file, but loaded again for the new columns"
    assert not aer.columns_changed(aer.incidents)
    after = _stored(aer.incidents, "ba_code", {"T001", "T002"}, aer.get_engine()).set_index("incident_number")
    assert sorted(after.index) == ["19940265", "20262640"], "the file's rows replaced the old ones; no licensee: skipped"
    assert after.loc["20262640", "location"] == "06-28-001-06W4"
    assert aer.update_dataset(key) == "unchanged" and asked[-1] is not None, "back to conditional requests"


# ---------- Petrinex reference tables ----------

BA_CHUNK = {"title": "Petrinex — Business Associate (BA) Identifiers", "page": 3, "retrieved_at": "2026-09-26",
            "text": "A5D4 CENOVUS ENERGY INC. ACTIVE 2009-09-21 (403) 766-2000 2009-12\n"
                    "A629 CENOVUS TL ULC ACTIVE 2011-07-13 (403) 766-3875"}


FACILITY_CHUNKS = [
    {"title": "Petrinex — Facility IDs", "page": 7, "retrieved_at": "2026-09-26",
     "text": "ABIF0000001 ROCK 00-11-06-076-22W4 SUSPENDED 2017-12-01 CENOVUS ENERGY\n"  # cut by a page break
             "ABBT0000002 LLOYD BATTERY 00-14-01-050-01W4 RECCERTIFI\nED 2026-01-01 CENOVUS ENERGY INC.A5D4"},
    {"title": "Petrinex — Facility IDs", "page": 8, "retrieved_at": "2026-09-26",
     "text": "ABIF0000001 ROCK 00-11-06-076-22W4 SUSPENDED 2017-12-01 CENOVUS ENERGY\nINC.\nA5D4"},  # repeated
]


def test_reference_rows_parsing():
    from backend.pipeline.step1_sources.petrinex_reference import reference_rows
    ba, facilities = reference_rows([BA_CHUNK] + FACILITY_CHUNKS)
    assert [r["ba_code"] for r in ba] == ["A5D4", "A629"] and ba[0]["page"] == 3
    by_code = {f["facility_code"]: f for f in facilities}
    assert list(by_code) == ["ABIF0000001", "ABBT0000002"], "repeated rows collapse and keep their first position"
    rock = by_code["ABIF0000001"]
    assert rock["facility_type"] == "IF" and rock["status"] == "SUSPENDED" and rock["operator_ba"] == "A5D4"
    assert rock["row_text"].endswith("CENOVUS ENERGY INC. A5D4") and rock["page"] == 8, "the complete copy wins"
    assert by_code["ABBT0000002"]["status"] == "RECCERTIFIED", "the wrapped status is joined"


def test_facility_operator_code_in_every_layout():
    """The PDF text doesn't keep the Operator ID at the end of every row (layouts seen in the real list;
    the companies here are made up). Only real BA codes count."""
    from backend.pipeline.step1_sources.petrinex_reference import reference_rows
    ba = {"title": "Petrinex — Business Associate (BA) Identifiers", "page": 1, "retrieved_at": "2026-09-30",
          "text": "0T01 NORTHWIND RESOURCES LIMITED ACTIVE 1990-01-01 (403) 555-0101\n"
                  "A7X2 BLUEFIELD ENERGY INC. ACTIVE 2005-01-01 (403) 555-0102\n"
                  "A5Q9 GREYSTONE PARTNERSHIP ACTIVE 2010-01-01 (403) 555-0103\n"
                  "0Z44 HALDEN OIL CORP. STRUCK 2001-01-01 (403) 555-0104"}
    rows = [
        "ABBT0000101 NORMAL BATTERY 00-01-01-050-01W4 ACTIVE 2020-01-01 BLUEFIELD ENERGY INC. A7X2",
        # the name printed on both sides of the code
        "ABBT0000102 BOTH SIDES 00-01-02-050-01W4 SUSPENDED 2019-01-01 NORTHWIND RESOURCES LIMITED 0T01 "
        "NORTHWIND RESOURCES LIMITED",
        # the code glued after "INC.", with the next facility's name run into the row
        "ABBT0000103 GLUED DOT 00-01-03-050-01W4 ACTIVE 2021-01-01 BLUEFIELD ENERGY INC.A7X2 OTHER PLACE 13-24",
        # glued with no separator: accepted only because the text before it is the code's own name
        "ABBT0000104 GLUED NAME 00-01-04-050-01W4 Y ACTIVE 2022-01-01 Y GREYSTONE PARTNERSHIPA5Q9 FIELD 9-16-85- 12W6",
        # a location fragment at the end is not a BA code
        "ABGS0000105 LOCATION END 00-01-05-050-01W4 ACTIVE 2018-01-01 Y HALDEN OIL CORP.0Z44 MIKWAN 7-29- 36-22W4",
        # the NGL flag "Y" before the name, name on both sides
        "ABGS0000106 FLAG 00-01-06-050-01W4 ACTIVE 2018-01-01 Y NORTHWIND RESOURCES LIMITED 0T01 NORTHWIND RESOURCES LIMITED",
        # cut-off row: no status date, no operator
        "ABGS0000107 00-01-07-050-01W4 GGS FOR",
    ]
    facilities = {"title": "Petrinex — Facility IDs", "page": 2, "retrieved_at": "2026-09-30", "text": "\n".join(rows)}
    _, parsed = reference_rows([ba, facilities])
    operators = {f["facility_code"]: f["operator_ba"] for f in parsed}
    assert operators == {"ABBT0000101": "A7X2", "ABBT0000102": "0T01", "ABBT0000103": "A7X2", "ABBT0000104": "A5Q9",
                         "ABGS0000105": "0Z44", "ABGS0000106": "0T01", "ABGS0000107": None}
    # A glued code whose name doesn't match the text before it is not taken
    wrong_name = dict(facilities, text="ABBT0000108 X 00-01-08-050-01W4 ACTIVE 2020-01-01 SOMEONE ELSEA5Q9 FIELD")
    assert reference_rows([ba, wrong_name])[1][0]["operator_ba"] is None


def test_reference_tables_save(tmp_path, monkeypatch):
    """The BA and facility rows saved with their download date; a load with no facility rows is refused and the old
    tables are kept."""
    from sqlalchemy import select
    from backend import db
    from backend.pipeline import data_status
    from backend.pipeline.step1_sources import petrinex_reference as petrinex
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'ref.db').as_posix()}")
    monkeypatch.setattr(petrinex, "get_engine", lambda: engine)
    monkeypatch.setattr(data_status, "get_engine", lambda: engine)
    petrinex.save_reference_tables([BA_CHUNK] + FACILITY_CHUNKS)
    assert data_status.petrinex_retrieved() == "2026-09-26"

    def operators():
        with engine.connect() as conn:
            f = db.petrinex_facilities.c
            return dict(conn.execute(select(f.facility_code, f.operator_ba)).all())
    assert operators() == {"ABIF0000001": "A5D4", "ABBT0000002": "A5D4"}
    with pytest.raises(ValueError):
        petrinex.save_reference_tables([BA_CHUNK])  # no facility rows: refused, old tables kept
    assert data_status.petrinex_retrieved() == "2026-09-26" and len(operators()) == 2


# ---------- AER in-situ presentations and the vector DB (made-up decks, fake downloads and embeddings) ----------

def test_volumes_are_kept_per_province(temp_volumetric):
    import pandas as pd
    V, engine = temp_volumetric
    rows = pd.DataFrame({"ProductionMonth": ["2026-01"], "OperatorBAID": ["T001"], "OperatorName": ["NORTHWIND"],
                         "ActivityID": ["PROD"], "ProductID": ["OIL"], "Volume": [100.0]})
    V.save_month("2026-01", rows, "ab1")
    V.save_month("2026-01", rows.assign(OperatorBAID="10001", Volume=40.0), "sk1", province="SK")
    V.save_month("2026-01", rows.assign(Volume=120.0), "ab2")  # replacing Alberta's month leaves Saskatchewan's
    got = _stored(V.volumes, "operator_ba_id", {"T001", "10001"}, engine).set_index("operator_ba_id")
    assert (got.loc["T001", "volume"], got.loc["T001", "province"]) == (120.0, "AB")
    assert (got.loc["10001", "volume"], got.loc["10001", "province"]) == (40.0, "SK")
    assert V.load_manifest()["2026-01"]["zip_sha256"] == "ab2" and V.load_manifest("SK")["2026-01"]["zip_sha256"] == "sk1"
    assert V.source_key("SK") == "petrinex_volumetric_sk" and V.URL.format(province="SK", month="2026-01").endswith("/SK/Vol/2026-01/CSV")


def test_old_volumes_table_gets_its_province_column(tmp_path):
    import sqlite3
    from backend import db
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.execute("create table volumes (production_month varchar(7) not null, operator_ba_id varchar(10) not null, "
                "operator_name varchar(200), activity_id varchar(20) not null, product_id varchar(20) not null, volume float)")
    con.execute("insert into volumes values ('2026-01', 'T001', 'X', 'PROD', 'OIL', 1.0)")
    con.commit()
    con.close()
    db.get_engine(f"sqlite:///{path.as_posix()}")
    con = sqlite3.connect(path)
    assert con.execute("select province from volumes").fetchall() == [("AB",)], "existing rows are Alberta's"
    con.close()


# ---------- facility-level volumes (same download, temp database) ----------

VOLUME_HEADER = ("ProductionMonth,OperatorBAID,OperatorName,ReportingFacilityID,ReportingFacilityProvinceState,"
                 "ReportingFacilityType,ReportingFacilityIdentifier,ReportingFacilityName,ReportingFacilitySubType,"
                 "ReportingFacilitySubTypeDesc,ReportingFacilityLocation,FacilityLegalSubdivision,FacilitySection,"
                 "FacilityTownship,FacilityRange,FacilityMeridian,SubmissionDate,ActivityID,ProductID,FromToID,"
                 "FromToIDProvinceState,FromToIDType,FromToIDIdentifier,Volume,Energy,Hours,CCICode,ProrationProduct,"
                 "ProrationFactor,Heat\n")


def _volume_row(month, operator, facility, activity, product, volume, subtype="CRUDE OIL MULTIWELL PRORATION BATTERY",
                name="NORTHWIND BATTERY"):
    return (f"{month},{operator},NORTHWIND RESOURCES LTD.,{facility},AB,BT,0000001,{name},322,{subtype},"
            f"01-02-050-01W5,01,02,50,1,5,{month}-20,{activity},{product},ABWI100,AB,WI,100,{volume},,,,,,\n")


def test_facility_volumes_reconcile_and_backfill(temp_volumetric, monkeypatch):
    from sqlalchemy import select, func
    from backend.db import facility_volumes, volume_facilities, volumes
    from helpers import _petrinex_zip
    V, engine = temp_volumetric
    july = (VOLUME_HEADER + _volume_row("2026-07", "T001", "ABBT0000001", "PROD", "OIL", 100)
            + _volume_row("2026-07", "T001", "ABBT0000001", "PROD", "OIL", 50)        # a second well: summed
            + _volume_row("2026-07", "T001", "ABBT0000002", "PROD", "GAS", 0)         # zero: left out
            + _volume_row("2026-07", "T001", "ABBT0000001", "DISP", "WATER", 7)       # not a metric activity
            + _volume_row("2026-07", "T001", "ABBT0000003", "FLARE", "GAS", 4, subtype="GAS PLANT", name="PLANT"))
    df = V._read(_petrinex_zip(july), "2026-07")
    totals, details = V._facility_totals(df)
    assert sorted(zip(totals.facility_id, totals.activity_id, totals.volume)) == [
        ("ABBT0000001", "PROD", 150.0), ("ABBT0000003", "FLARE", 4.0)]
    assert set(details.facility_id) == {"ABBT0000001", "ABBT0000003"} and details.township.iloc[0] == "50"
    ops = V._operator_totals(df)
    assert ops[(ops.ActivityID == "PROD") & (ops.ProductID == "OIL")].Volume.sum() == totals[totals.activity_id == "PROD"].volume.sum()

    # A month stored before facility volumes existed (operator totals only) is downloaded again once, then not
    V.save_month("2026-07", ops, "old-sha")
    downloads = []

    def fake_download(month, province="AB"):
        downloads.append(month)
        if month == "2026-07":
            return _petrinex_zip(july)
        return None
    monkeypatch.setattr(V, "FIRST_MONTH", "2026-07")
    monkeypatch.setattr(V, "REFRESH_MONTHS", 0)
    monkeypatch.setattr(V, "_download", fake_download)
    assert V.update_volumetric(date(2026, 8, 15)) == [] and "2026-07" in downloads
    from helpers import stored
    assert len(stored(engine, facility_volumes)) == 2
    with engine.connect() as conn:
        assert conn.execute(select(volume_facilities.c.subtype_desc).where(volume_facilities.c.facility_id == "ABBT0000003")).scalar() == "GAS PLANT"
        assert conn.execute(select(func.sum(volumes.c.volume)).where(volumes.c.activity_id == "PROD")).scalar() == 150.0
    assert list(V.load_facility_manifest()) == ["2026-07"]
    downloads.clear()
    V.update_volumetric(date(2026, 8, 15))
    assert "2026-07" not in downloads, "backfilled once; afterwards only the refresh window is downloaded again"

    # An older month doesn't overwrite a facility's details from a later one
    june = july.replace("2026-07", "2026-06").replace("GAS PLANT", "OLD NAME")
    june_df = V._read(_petrinex_zip(june), "2026-06")
    V.save_month("2026-06", V._operator_totals(june_df), "x", facilities=V._facility_totals(june_df)[0],
                 details=V._facility_totals(june_df)[1])
    with engine.connect() as conn:
        row = conn.execute(select(volume_facilities.c.subtype_desc, volume_facilities.c.last_month)
                           .where(volume_facilities.c.facility_id == "ABBT0000003")).one()
    assert tuple(row) == ("GAS PLANT", "2026-07")


def _move_row(month, facility, activity, product, other, other_type, volume, operator="T001"):
    """A water receipt (REC) or delivery (DISP) between a facility and another (`other`, of type `other_type`)."""
    return (f"{month},{operator},NORTHWIND RESOURCES LTD.,{facility},AB,BT,0000001,NORTHWIND BATTERY,322,BATTERY,"
            f"01-02-050-01W5,01,02,50,1,5,{month}-20,{activity},{product},{other},AB,{other_type},1,{volume},,,,,,\n")


def test_water_movements_are_kept_and_older_months_backfilled(temp_volumetric, monkeypatch):
    """Petrinex's water receipts and deliveries between facilities (REC / DISP of WATER, FSHWTR, BRKWTR) with the other
    facility, per facility, operator and month (water_movements, through the volume store); a month stored before
    2026-12-29 is downloaded again once for them."""
    from backend.db import water_movements, loads
    from sqlalchemy import select
    from helpers import _petrinex_zip, stored
    V, engine = temp_volumetric
    july = (VOLUME_HEADER + _volume_row("2026-07", "T001", "ABBT0000001", "PROD", "OIL", 100)
            + _move_row("2026-07", "ABBT0000001", "DISP", "WATER", "ABIF0008797", "IF", 600)
            + _move_row("2026-07", "ABBT0000001", "DISP", "WATER", "ABIF0008797", "IF", 23)     # summed
            + _move_row("2026-07", "ABBT0000001", "REC", "FSHWTR", "ABWS0000005", "WS", 40)
            + _move_row("2026-07", "ABBT0000001", "DISP", "WATER", "***", "", 5)                # the other side masked
            + _move_row("2026-07", "ABBT0000001", "REC", "WATER", "ABBT0000002", "BT", 0)       # zero: left out
            + _move_row("2026-07", "ABBT0000001", "REC", "OIL", "ABBT0000002", "BT", 9))        # not water
    moves = V._water_movements(V._read(_petrinex_zip(july), "2026-07"))
    assert sorted(zip(moves.activity_id, moves.product_id, moves.from_to_id, moves.from_to_type, moves.volume)) == [
        ("DISP", "WATER", "***", "", 5.0), ("DISP", "WATER", "ABIF0008797", "IF", 623.0),
        ("REC", "FSHWTR", "ABWS0000005", "WS", 40.0)]
    assert set(moves.facility_id) == {"ABBT0000001"} and set(moves.operator_ba_id) == {"T001"}

    # stored before water movements were kept: facility and well totals, no water
    df = V._read(_petrinex_zip(july), "2026-07")
    V.save_month("2026-07", V._operator_totals(df), "old-sha", facilities=V._facility_totals(df)[0],
                 details=V._facility_totals(df)[1], wells=V._well_totals(df))
    downloads = []

    def fake_download(month, province="AB"):
        downloads.append(month)
        if month == "2026-07":
            return _petrinex_zip(july)
        return None
    monkeypatch.setattr(V, "FIRST_MONTH", "2026-07")
    monkeypatch.setattr(V, "REFRESH_MONTHS", 0)
    monkeypatch.setattr(V, "_download", fake_download)
    V.update_volumetric(date(2026, 8, 15))
    assert "2026-07" in downloads, "downloaded again for its water movements"
    assert sorted(stored(engine, water_movements).volume) == [5.0, 40.0, 623.0]
    with engine.connect() as conn:
        assert conn.execute(select(loads.c.rows).where((loads.c.source == "petrinex_water_movements")
                                                       & (loads.c.unit == "2026-07"))).scalar() == 3
    downloads.clear()
    V.update_volumetric(date(2026, 8, 15))
    assert "2026-07" not in downloads, "backfilled once"


# ── The large volume tables through the volume store (backend/db/volume_store.py) ──

def test_save_month_writes_volumes_files_and_loads_together(temp_volumetric, monkeypatch):
    import pandas as pd
    from sqlalchemy import select
    from backend.db import facility_volumes, well_production, loads
    from helpers import stored
    V, engine = temp_volumetric
    summary = pd.DataFrame({"ProductionMonth": ["2026-07"], "OperatorBAID": ["T001"], "OperatorName": ["N"],
                            "ActivityID": ["PROD"], "ProductID": ["OIL"], "Volume": [5.0]})
    facilities = pd.DataFrame({"facility_id": ["ABBT0000001"], "operator_ba_id": ["T001"], "activity_id": ["PROD"],
                               "product_id": ["OIL"], "volume": [5.0]})
    details = pd.DataFrame({"facility_id": ["ABBT0000001"], "facility_type": ["BT"], "subtype": ["311"],
                            "subtype_desc": ["BATTERY"], "facility_name": ["X"], "location": ["01-01-001-01W4"],
                            "township": ["1"], "range_number": ["1"], "meridian": ["4"]})
    w = pd.DataFrame({"well_id": ["ABWI100010100101W400"], "oil_m3": [5.0], "cond_m3": [0.0], "gas_e3m3": [0.0],
                      "water_m3": [1.0], "water_inj_m3": [None], "gas_inj_e3m3": [None], "steam_inj_m3": [None],
                      "formation": [None]})
    V.save_month("2026-07", summary, "sha", facilities=facilities, details=details, wells=w)
    assert list(stored(engine, facility_volumes).volume) == [5.0]
    assert list(stored(engine, well_production).well_id) == ["ABWI100010100101W400"]
    with engine.connect() as conn:
        sources = {s for (s,) in conn.execute(select(loads.c.source).where(loads.c.unit == "2026-07"))}
    assert sources == {"petrinex_volumetric", "petrinex_facility_volumes", "petrinex_well_volumes"}
    # the month's database part fails: no loads record for it, so the next update writes the month again
    bad = summary.assign(Volume="not a number")
    monkeypatch.setattr(V, "_records", lambda df: (_ for _ in ()).throw(RuntimeError("insert failed")))
    with pytest.raises(RuntimeError):
        V.save_month("2026-08", bad, "sha2", facilities=facilities, details=details, wells=w)
    with engine.connect() as conn:
        assert not conn.execute(select(loads.c.source).where(loads.c.unit == "2026-08")).first()


def test_month_without_files_is_downloaded_again(temp_volumetric, monkeypatch, tmp_path):
    """Parquet files lost while the loads records stay (the Parquet store only)."""
    import shutil
    from datetime import date
    from backend.db import volume_store as VS
    from helpers import _petrinex_zip
    V, engine = temp_volumetric
    monkeypatch.setenv("VOLUME_STORE", "parquet")
    july = VOLUME_HEADER + _volume_row("2026-07", "T001", "ABBT0000001", "PROD", "OIL", 100)
    downloads = []

    def fake_download(month, province="AB"):
        downloads.append(month)
        if month == "2026-07":
            return _petrinex_zip(july)
        return None
    monkeypatch.setattr(V, "FIRST_MONTH", "2026-07")
    monkeypatch.setattr(V, "REFRESH_MONTHS", 0)
    monkeypatch.setattr(V, "_download", fake_download)
    V.update_volumetric(date(2026, 8, 15))
    assert "2026-07" in downloads
    downloads.clear()
    V.update_volumetric(date(2026, 8, 15))
    assert "2026-07" not in downloads                              # stored, with its files: not downloaded again
    shutil.rmtree(VS.lake_dir(engine))                             # the files are lost, the loads records stay
    V.update_volumetric(date(2026, 8, 15))
    assert "2026-07" in downloads, "a month whose files are missing is downloaded again"


# ── Network: Atlas connects over IPv4 (backend/core/network.py, 2026-11-05) ──

def test_downloads_connect_over_ipv4():
    """On a network where IPv6 doesn't answer (seen 2026-11-05: Saskatchewan's map service and OpenRouter), each
    request lost ~80 s trying IPv6 first. Every download (requests / urllib3) resolves IPv4 addresses only."""
    import socket
    import backend  # noqa: F401  (applies it)
    import urllib3.util.connection as connection
    assert connection.allowed_gai_family() == socket.AF_INET


def test_ipv6_can_be_switched_back_on():
    from backend.core import network
    assert network.prefer_ipv4({"ATLAS_IPV6": "1"}) is False
    assert network.prefer_ipv4({}) is True


