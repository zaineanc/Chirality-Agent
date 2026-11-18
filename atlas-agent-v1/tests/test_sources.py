"""Data sources: Petrinex volumes (Alberta and Saskatchewan), the Petrinex reference lists, AER
snapshots, and the AER in-situ presentations in the vector DB."""
import os
from datetime import date
import pytest


# Optional: a real Petrinex monthly zip (e.g. .../Vol/2026-07/CSV saved as a file) for the parser test
REAL_ZIP_JULY = os.environ.get("PETRINEX_SAMPLE_ZIP", "")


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
    from backend.pipeline.step1_sources.petrinex_volumes import _summarize
    data = open(REAL_ZIP_JULY, "rb").read()
    summary = _summarize(data, "2026-07")
    assert len(summary) > 10000 and set(summary.ProductionMonth) == {"2026-07"}
    with pytest.raises(ValueError, match="expected only 2026-06"):
        _summarize(data, "2026-06")
    with pytest.raises(Exception):
        _summarize(b"not a zip", "2026-07")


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

    names = V.operator_names()
    cenovus = V.operator_volumes({"A5D4"}, {"PROD"})
    assert names.get("A5D4", "").startswith("CENOVUS") and set(cenovus.activity_id) == {"PROD"}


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


def test_real_stored_data_is_consistent():
    from sqlalchemy import select, func
    from backend.db import get_engine, volumes
    from backend.pipeline.step1_sources.petrinex_volumes import load_manifest, _months
    for province in ("AB", "SK"):
        manifest = load_manifest(province)
        assert list(manifest) == _months("2022-01", max(manifest)), f"{province}: gap or duplicate in stored months"
        with get_engine().connect() as conn:
            per_month = dict(conn.execute(select(volumes.c.production_month, func.count())
                                          .where(volumes.c.province == province)
                                          .group_by(volumes.c.production_month)).all())
        assert per_month == {m: e["rows"] for m, e in manifest.items()}, province
    with get_engine().connect() as conn:
        key = [volumes.c.production_month, volumes.c.operator_ba_id, volumes.c.operator_name,
               volumes.c.activity_id, volumes.c.product_id]
        duplicates = conn.execute(select(*key).group_by(*key).having(func.count() > 1).limit(1)).first()
        both = conn.execute(select(volumes.c.operator_ba_id).group_by(volumes.c.operator_ba_id)
                            .having(func.count(volumes.c.province.distinct()) > 1).limit(1)).first()
    assert duplicates is None and both is None, "a code belongs to one province"


# ---------- AER (temp database, fake downloader) ----------

LICENCES_CSV = (b"01.Licence Number,02.Company Name,03.Latitude,04.Longitude,05.Surface Location,"
                b"06.Energy Development Category Type,07.Rating Level,08.Licence Status,09.Licence Status Date,"
                b"10.Non-Routine Licence (Y or N),11.Non-Routine Status\n"
                b"W 0000001,Test Energy Ltd.(T001),55,-118,x,140,J,Issued,01 Sep 2026,N,\n"
                b"W 0000002,Test Energy Ltd.(T001),55,-118,x,140,J,Abandoned,30 Jan 2015,N,\n"
                b"W 0000003,Other Corp.(T002),55,-118,x,140,J,Issued,01 Jan 2020,N,\n")


def test_parse_well_licences():
    from backend.pipeline.step1_sources.aer import parse_well_licences
    rows = parse_well_licences(LICENCES_CSV)
    assert rows["ba_code"].tolist() == ["T001", "T001", "T002"]
    assert rows["licence_status_date"].tolist() == ["2026-09-01", "2015-01-30", "2020-01-01"]
    assert rows["licence_number"].iloc[0] == "W 0000001"


def test_aer_update_flow(temp_aer, monkeypatch):
    aer = temp_aer
    key = "aer_well_licences"
    state = {"content": LICENCES_CSV}
    monkeypatch.setattr(aer, "fetch", lambda url, since=None: state["content"])
    monkeypatch.setattr(aer, "DATASETS", {key: aer.DATASETS[key][:5] + (2,)})  # tiny test file: 2 rows minimum
    assert aer.update_dataset(key) == "new" and aer.load_record(key)["rows"] == 3
    assert aer.update_dataset(key) == "unchanged"                  # same bytes: fingerprint matches
    state["content"] = None
    assert aer.update_dataset(key) == "unchanged"                  # server said "not modified"
    state["content"] = LICENCES_CSV.split(b"\n")[0] + b"\n"  # header only: too few rows
    with pytest.raises(ValueError, match="too few|usable rows"):
        aer.update_dataset(key)
    monkeypatch.setattr(aer, "fetch", lambda url, since=None: (_ for _ in ()).throw(RuntimeError("network down")))
    assert aer.update_aer([key]) == [key]
    assert aer.load_record(key)["rows"] == 3 and len(aer.operator_rows(key, {"T001"})) == 2, "old snapshot kept"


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
    before = aer.operator_rows(key, {"T001"})
    assert before.incident_number.tolist() == ["OLD1"] and "location" not in before, "reads the columns it has"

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
    after = aer.operator_rows(key, {"T001", "T002"}).set_index("incident_number")
    assert sorted(after.index) == ["19940265", "20262640"], "the file's rows replaced the old ones; no licensee: skipped"
    assert after.loc["20262640", "location"] == "06-28-001-06W4"
    assert aer.update_dataset(key) == "unchanged" and asked[-1] is not None, "back to conditional requests"


def test_aer_evidence_section(temp_aer):
    from datetime import date
    from backend.report import evidence
    aer = temp_aer
    aer.save_snapshot("aer_well_licences", aer.well_licences, aer.parse_well_licences(LICENCES_CSV), "x")
    loads = {k: aer.load_record(k) for k in aer.DATASETS}
    text, sources = evidence._aer_evidence(loads, {"T001"}, 3, date(2026, 9, 27))
    assert "Well licences [WELLS-3]: 2 held" in text and "Issued 1, Abandoned 1" in text
    assert "Newly issued in the last 12 months (still at Issued): 1." in text
    assert set(sources) == {"WELLS-3"} and "T001" in sources["WELLS-3"]["source"]
    assert "Integrity events" not in text  # datasets not loaded are left out


def test_real_aer_data_loaded():
    from backend.pipeline.step1_sources.aer import DATASETS, load_record, operator_rows
    for key in DATASETS:
        assert load_record(key).get("rows", 0) >= DATASETS[key][5], f"{key} not loaded"
    assert len(operator_rows("aer_incidents", {"A5D4"})) > 500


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


def test_reference_tables_save_and_evidence(tmp_path, monkeypatch):
    from backend import db
    from backend.pipeline.step1_sources import petrinex_reference as petrinex
    from backend.report import evidence, sections
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'ref.db').as_posix()}")
    monkeypatch.setattr(petrinex, "get_engine", lambda: engine)
    for module in (evidence, sections.common, sections.petrinex):
        monkeypatch.setattr(module, "get_engine", lambda: engine)
    petrinex.save_reference_tables([BA_CHUNK] + FACILITY_CHUNKS)
    assert evidence.petrinex_retrieved() == "2026-09-26"
    text, sources = evidence._ba_evidence({"A5D4"}, "CENOVUS ENERGY", "2026-09-26")
    assert "[BA-A5D4] CENOVUS ENERGY INC. ACTIVE" in text and "A629" not in text, "by exact code"
    assert sources["BA-A5D4"]["url"].endswith("PRABAIdentifiers.pdf#page=3")
    assert "A629" in evidence._ba_evidence(set(), "CENOVUS", "2026-09-26")[0], "no code known: the name search"
    text, sources = evidence._facility_evidence({"A5D4"}, 1, "2026-09-26")
    assert "from all 2 facilities operated by BA code(s) A5D4" in text and "By type: IF 1, BT 1" in text
    assert "By operator code" not in text, "shown only for several codes"
    assert "[FAC-ABIF0000001] ROCK" in text and {"FACILITY-COUNT-1", "FAC-ABIF0000001", "FAC-ABBT0000002"} <= set(sources)
    with pytest.raises(ValueError):
        petrinex.save_reference_tables([BA_CHUNK])  # no facility rows: refused, old tables kept
    assert evidence.petrinex_retrieved() == "2026-09-26" and "[FAC-ABIF0000001]" in evidence._facility_evidence(
        {"A5D4"}, 1, "x")[0]
    assert "no facility is operated" in evidence._facility_evidence({"ZZZZ"}, 1, "x")[0]


def test_ba_evidence_with_a_code_is_an_exact_lookup(tmp_path, monkeypatch):
    """With a BA code on the target list, only that code's row: not other rows that contain the code somewhere
    (e.g. in a phone number), and a row repeated at a page break only once. Made-up companies."""
    from sqlalchemy import insert
    from backend import db
    from backend.report import evidence, sections
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'ba.db').as_posix()}")
    for module in (evidence, sections.common, sections.petrinex):
        monkeypatch.setattr(module, "get_engine", lambda: engine)
    with engine.begin() as conn:
        conn.execute(insert(db.petrinex_ba), [
            {"position": 0, "ba_code": "0026", "row_text": "0026 NORTHWIND CANADA ULC ACTIVE 1984-12-01 (403) 555-1234", "page": 1},
            {"position": 1, "ba_code": "0026", "row_text": "0026 NORTHWIND CANADA ULC ACTIVE 1984-12-01 (403) 555-1234", "page": 2},
            {"position": 2, "ba_code": "A9Z9", "row_text": "A9Z9 OTHER CO. LTD. ACTIVE 2001-01-01 (403) 555-0026", "page": 3}])
    text, sources = evidence._ba_evidence({"0026"}, "NORTHWIND", "2026-09-30")
    assert list(sources) == ["BA-0026"] and text.count("[BA-0026]") == 1 and "OTHER CO." not in text
    text, sources = evidence._ba_evidence(set(), "OTHER CO", "2026-09-30")
    assert list(sources) == ["BA-A9Z9"], "without a code, the name search as before"


def test_real_reference_tables_loaded():
    from sqlalchemy import select, func
    from backend.db import get_engine, petrinex_ba, petrinex_facilities
    with get_engine().connect() as conn:
        assert conn.execute(select(func.count()).select_from(petrinex_ba)).scalar() > 10_000
        assert conn.execute(select(func.count()).select_from(petrinex_facilities)).scalar() > 100_000


# ---------- AER in-situ presentations and the vector DB (made-up decks, fake downloads and embeddings) ----------

INSITU_PAGE = ('<a href="/prd/documents/oilsands/insitu-presentations/2025-northwind-tarsands-9001.pdf">a</a>'
               '<a href="/documents/oilsands/insitu-presentations/2024-northwind-tarsands-9001.pdf">b</a>'
               '<a href="/documents/oilsands/insitu-presentations/2021%2520Athabasca%2520Bluefield%2520Lake%25209002.pdf">c</a>'
               '<a href="/documents/other/not-a-presentation.pdf">d</a>')


def _approvals_xlsx():
    import io
    import pandas as pd
    rows = [["Approval No.", "Well_Licence_Number", "Current Approval Holder Name", "Scheme Name",
             "Current Approval Holder ID"],
            ["9001B", "0000001", "Northwind Resources Ltd.", "Tarsands", "T001"],
            ["9001C", "0000002", "Northwind Resources Ltd.", "Tarsands", "T001"]]
    buffer = io.BytesIO()
    pd.DataFrame([["Active In Situ Scheme Approval Well List"], ["Date: 2026-07-31"]] + rows).to_excel(
        buffer, header=False, index=False)
    return buffer.getvalue()


def test_insitu_names_links_and_approvals():
    from backend.pipeline.step1_sources import aer_insitu as A
    urls = A.list_presentations(INSITU_PAGE)
    assert len(urls) == 3 and all(u.startswith("https://www.aer.ca/") for u in urls), "only presentation PDFs"
    assert A.parse_name(urls[0]) == ("2025", "9001", "northwind")
    assert A.parse_name(urls[2]) == ("2021", "9002", "bluefield"), "encoded spaces, region word skipped"
    assert A.approval_holders(_approvals_xlsx()) == {"9001": ("T001", "Northwind Resources Ltd.", "Tarsands")}, \
        "amendment letters dropped"
    assert A._boilerplate.sub("", "Overview\n© 2025 Northwind Resources Ltd.\nmore").split() == ["Overview", "more"]


def test_insitu_source_downloads_each_deck_once(temp_pipeline, tmp_path, monkeypatch):
    from sqlalchemy import select
    from backend import db
    from backend.pipeline.step1_sources import aer_insitu as A
    downloads = []

    def fake_fetch(url, since=None, timeout=600):
        downloads.append(url)
        if url == A.PAGE_URL:
            return INSITU_PAGE.encode()
        if url == A.APPROVALS_URL:
            return _approvals_xlsx()
        return b"%PDF fake"
    monkeypatch.setattr(A, "fetch", fake_fetch)
    monkeypatch.setattr(A, "extract_pages", lambda data: ["Title", "Pad 7 will start steam injection in 2026. " * 3])
    monkeypatch.setattr(A, "CACHE_DIR", str(tmp_path / "insitu"))
    monkeypatch.setattr(A, "FILE_NAME_HOLDERS", {"bluefield": "T002"})
    monkeypatch.setattr(A, "get_engine", lambda: temp_pipeline)
    source = A.AerInsituSource()
    docs = source.fetch_documents()
    assert len([u for u in downloads if u.endswith(".pdf")]) == 3
    assert len(docs) == 3, "the title slide (too little text) is left out"
    assert docs[0].metadata["holder_ba"] == "T001" and docs[0].metadata["page"] == 2
    source.save_tables([])
    with temp_pipeline.connect() as conn:
        rows = {r.file_name: r for r in conn.execute(select(db.insitu_presentations))}
    assert rows["2021-athabasca-bluefield-lake-9002.pdf"].linked_by == "file name"
    assert rows["2025-northwind-tarsands-9001.pdf"].linked_by == "AER approval list"
    downloads.clear()
    source.fetch_documents()
    assert not [u for u in downloads if u.endswith(".pdf")], "cached decks aren't downloaded again"


def test_structured_sources_are_not_embedded(tmp_path, monkeypatch):
    from langchain_core.documents import Document
    from backend.documents import vector_store
    from backend.documents.base import Source
    from backend.documents.registry import EMBEDDED, SOURCES
    from backend.pipeline import run_update as update
    assert "petrinex" in SOURCES and "petrinex" not in EMBEDDED and "aer_insitu" in EMBEDDED
    monkeypatch.setattr(vector_store, "VECTOR_DB_DIR", str(tmp_path))
    for path in vector_store.db_paths("rows"):
        open(path, "w").write("old")
    saved = []

    class Rows(Source):
        key, embed = "rows", False

        def fetch_documents(self):
            return [Document(page_content="T001 NORTHWIND", metadata={"title": "List", "url": "u", "page": 1})]

        def save_tables(self, chunks):
            saved.append(len(chunks))
    monkeypatch.setattr(update, "get_model", lambda: pytest.fail("tried to load the embedding model"))
    update.update_source(Rows())
    assert saved == [1] and not any(os.path.exists(p) for p in vector_store.db_paths("rows")), "old vectors removed"


def _fake_vector_db(monkeypatch, chunks):
    """retrieval sees `chunks`; a chunk's vector, and a query's, is a one-hot on its topic word."""
    import numpy as np
    from backend.documents import retrieval
    words = ["technology", "plans", "water", "emissions", "compliance"]
    topic = lambda text: next((i for i, w in enumerate(words) if w in text.lower()), 0)
    one_hot = lambda i: np.eye(len(words), dtype="float32")[i]
    monkeypatch.setattr(retrieval, "get_databases", lambda: {"aer_insitu": {
        "chunks": chunks, "vectors": np.array([one_hot(topic(c["text"])) for c in chunks])}})
    query_word = {"technology": 0, "development plans": 1, "water": 2, "emissions": 3, "compliance": 4}
    from backend.report.evidence import INSITU_TOPICS
    queries = {q: one_hot(query_word[t]) for t, q in INSITU_TOPICS}
    monkeypatch.setattr(retrieval, "_encode", lambda texts: np.array([queries.get(t, one_hot(0)) for t in texts]))


def test_insitu_evidence_takes_one_passage_per_topic_from_the_latest_decks(temp_pipeline, monkeypatch):
    from sqlalchemy import insert
    from backend import db
    from backend.report import evidence
    with temp_pipeline.begin() as conn:
        conn.execute(insert(db.insitu_presentations), [
            {"file_name": f"{y}-northwind-tarsands-9001.pdf", "url": f"https://x/{y}.pdf", "year": y, "approval": "9001",
             "scheme": "Tarsands", "holder_ba": "T001", "linked_by": "AER approval list", "chars": 5000}
            for y in ("2024", "2025")] + [
            {"file_name": "2026-northwind-tarsands-9001.pdf", "url": "https://x/2026.pdf", "year": "2026", "approval": "9001",
             "scheme": "Tarsands", "holder_ba": "T001", "linked_by": "AER approval list", "chars": 0}])  # scanned: no text

    def chunk(year, page, text):
        return {"text": text, "title": f"AER in-situ performance presentation: Tarsands (approval 9001), {year}",
                "url": f"https://x/{year}.pdf", "page": page, "retrieved_at": "2026-10-02", "approval": "9001",
                "year": year, "scheme": "Tarsands", "holder_ba": "T001"}
    body = " The scheme continued steady operations across every pad this year." * 6  # enough words to be a passage
    _fake_vector_db(monkeypatch, [
        chunk("2024", 3, "Old technology slide from 2024" + body),
        chunk("2025", 4, "Technology pilot results (chart)"),  # a chart's title only: too few words
        chunk("2025", 5, "Technology: NCG co-injection pilot on pad 12" + body),
        chunk("2025", 9, "Development plans: pad 14 drilling in 2026" + body),
        chunk("2025", 11, "Water: 92% produced water recycle " + body + " " + "x" * 900),
        chunk("2025", 14, "Compliance history: two contraventions" + body),
    ])
    text, sources = evidence._insitu_evidence({"T001"}, 3)
    assert text.startswith("AER in-situ performance presentations (the operator's own statements")
    assert "latest deck per scheme: Tarsands (9001) 2025" in text and "Old technology" not in text
    assert "- technology [INSITU-9001-2025-p5] (Tarsands 2025, p. 5): Technology: NCG co-injection" in text
    assert "[INSITU-9001-2025-p9]" in text and "[INSITU-9001-2025-p14]" in text
    water = next(line for line in text.split("\n") if line.startswith("- water"))
    assert water.endswith("…") and len(water.split("): ", 1)[1]) == evidence.INSITU_CHARS + 1, "a long passage is cut"
    assert "INSITU-9001-2025-p4" not in sources, "a chart title alone isn't a passage"
    assert sources["INSITU-9001-2025-p5"]["url"] == "https://x/2025.pdf#page=5"
    assert len(sources) == 4, "no topic repeats a passage another topic took (emissions had no slide of its own)"
    assert evidence._insitu_evidence({"T002"}, 1) == ("", {}), "no thermal scheme: no section"


# ---------- Saskatchewan: volumes by province, SK codes in Alberta company groups (temp DB, made-up companies) ----------

def test_volumes_are_kept_per_province(temp_volumetric):
    import pandas as pd
    V, engine = temp_volumetric
    rows = pd.DataFrame({"ProductionMonth": ["2026-01"], "OperatorBAID": ["T001"], "OperatorName": ["NORTHWIND"],
                         "ActivityID": ["PROD"], "ProductID": ["OIL"], "Volume": [100.0]})
    V.save_month("2026-01", rows, "ab1")
    V.save_month("2026-01", rows.assign(OperatorBAID="10001", Volume=40.0), "sk1", province="SK")
    V.save_month("2026-01", rows.assign(Volume=120.0), "ab2")  # replacing Alberta's month leaves Saskatchewan's
    got = V.operator_volumes({"T001", "10001"}).set_index("operator_ba_id")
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


def test_llm_client_connects_over_ipv4():
    """The report's LLM client (httpx, not requests) binds to an IPv4 address too."""
    from backend.core import network
    client = network.http_client(timeout=5)
    assert client._transport._pool._local_address == "0.0.0.0"
    assert network.http_client(timeout=5, env={"ATLAS_IPV6": "1"})._transport._pool._local_address is None
