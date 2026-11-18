"""The medallion pipeline: bronze, silver, quality checks, GHGRP, federal grants, Facility Operator
History (and the facility transfers built from it) and Well Infrastructure."""
import os
import pytest
from helpers import pd_isna, _review, _petrinex_zip


# ---------- medallion pipeline: bronze, silver, quality, GHGRP, federal grants (temp database, no network) ----------

def _ghgrp_csvs():
    """Tiny GHGRP files with the real bilingual headers (UTF-8 with a BOM, thousands separators)."""
    import csv, io
    gas_header = ["GHGRP ID No. / No d'identification du PDGES", "Reference Year / Année de référence",
                  "Facility Name / Nom de l'installation", "Facility City or District or Municipality / Ville",
                  "Facility Province or Territory / Province ou territoire", "Latitude", "Longitude",
                  "Facility NPRI ID / Numéro d'identification de l'INRP", "Facility NAICS Code / Code SCIAN",
                  "English Facility NAICS Code Description / Description anglaise",
                  "Reporting Company Legal Name / Dénomination sociale", "Reporting Company Trade Name / Nom commercial",
                  "Reporting Company Business Number / Numéro d'entreprise", "CO2 (tonnes)", "CH4 (tonnes)",
                  "CH4 (tonnes CO2e / tonnes éq. CO2)", "N2O (tonnes CO2e / tonnes éq. CO2)",
                  "Total Emissions (tonnes CO2e) / Émissions totales (tonnes éq. CO2) - excl. CO2bio"]
    gas_rows = [
        ["G1", "2023", "Northwind Gas Plant", "Grande Prairie", "Alberta", "55", "-118", "1", "211110", "Oil and gas",
         "Northwind Resources Incorporated", "", "123456789RC0001", "90,000", "400", "10,000", "500", "100,500"],
        ["G1", "2024", "Northwind Gas Plant", "Grande Prairie", "Alberta", "55", "-118", "1", "211110", "Oil and gas",
         "Northwind Resources Incorporated", "", "123456789RC0001", "99,000", "400", "10,000", "1,000", "110,000"],
        ["G2", "2024", "Greystone Plant", "Edson", "Alberta", "53", "-116", "2", "486210", "Pipelines",
         "Greystone Midstream Ltd.", "", "987654321", "50,000", "100", "2,500", "0", "52,500"],
        ["G3", "2024", "Ontario Mill", "Sudbury", "Ontario", "46", "-81", "3", "322", "Paper",
         "Somebody Else Inc.", "", "111222333", "1", "0", "0", "0", "1"]]
    src_header = ["GHGRP ID No. / No d'identification du PDGES", "Reference Year / Année de référence",
                  "Facility Province or Territory / Province ou territoire", "Emission Source / Source d'emission",
                  "CH4 (tonnes CO2e / tonnes éq. CO2)", "Total Emissions from Source (tonnes CO2e) / Émissions totales",
                  "Total Facility Emissions (tonnes CO2e) / Émissions totales de l'installation"]
    src_rows = [["G1", "2024", "Alberta", "EC_FlaringEmissions", "1,000", "30,000", "110,000"],
                ["G1", "2024", "Alberta", "EC_GeneralStationaryCombustionEmissions", "500", "80,000", "110,000"],
                ["G2", "2024", "Alberta", "", "", "", "52,500"],  # a facility total with no source breakdown
                ["G3", "2024", "Ontario", "EC_VentingEmissions", "0", "1", "1"]]

    def as_csv(header, rows):
        out = io.StringIO()
        csv.writer(out).writerows([header] + rows)
        return out.getvalue().encode("utf-8-sig")
    from backend.pipeline.step1_sources.ghgrp import BY_GAS, BY_SOURCE
    return {BY_GAS: as_csv(gas_header, gas_rows), BY_SOURCE: as_csv(src_header, src_rows)}


def test_cleaning_helpers():
    import pandas as pd
    from backend.pipeline.common.silver import match_key, business_number, number, text
    assert match_key("Headwater Exploration Incorporated") == match_key("HEADWATER EXPLORATION INC.") == "HEADWATER EXPLORATION"
    assert match_key("Westbrick Energy Ltd (1)") == "WESTBRICK ENERGY" and match_key("Oil & Gas Co.") == "OIL AND GAS"
    bns = business_number(pd.Series(["897686440RT0001", "897686440", "12345", None])).tolist()
    assert bns[:2] == ["897686440", "897686440"] and pd.isna(bns[2]) and pd.isna(bns[3]), "not 9 digits: missing"
    assert number(pd.Series(["1,234.5", "x"])).tolist()[0] == 1234.5 and text(pd.Series(["  a   b ", ""])).tolist()[:1] == ["a b"]


def test_bronze_keeps_latest_copy_and_spots_unchanged(temp_pipeline):
    from backend.pipeline.common import bronze
    assert bronze.save("demo", "file.csv", "http://x", b"one") is True
    first = bronze.records("demo")["file.csv"]
    assert bronze.save("demo", "file.csv", "http://x", b"one") is False, "same content: not a change"
    assert bronze.save("demo", "file.csv", "http://x", b"two") is True and bronze.read("demo", "file.csv") == b"two"
    again = bronze.records("demo")["file.csv"]
    assert again["fingerprint"] != first["fingerprint"] and again["bytes"] == 3
    assert not os.path.exists(bronze.path("demo", "file.csv") + ".part"), "no half-written file left"


def test_ghgrp_to_silver(temp_pipeline):
    from backend.db import ghgrp_emissions, ghgrp_sources
    from backend.pipeline.step1_sources.ghgrp import GHGRPSource
    tables, links = GHGRPSource().to_silver(_ghgrp_csvs())
    e, s = tables[ghgrp_emissions], tables[ghgrp_sources]
    assert sorted(e.ghgrp_id.unique()) == ["G1", "G2"], "Alberta only"
    g1 = e[(e.ghgrp_id == "G1") & (e.year == 2024)].iloc[0]
    assert (g1.total_co2e_t, g1.business_number, g1.company_legal_name) == (110000.0, "123456789", "Northwind Resources Incorporated")
    assert set(s.source) == {"Flaring", "Stationary combustion"} and s.attrs["dropped_without_source"] == 1
    by_name = dict(zip(links.published_name, links.ba_code))
    assert by_name["Northwind Resources Incorporated"] == "T001", "matches NORTHWIND RESOURCES LTD. by cleaned name"
    assert by_name["Greystone Midstream Ltd."] == "T003", "an ACTIVE BA-list company without volumes still links"


def test_grants_keep_latest_amendment_and_link(temp_pipeline):
    import json
    from sqlalchemy import insert
    from backend.db import company_links, federal_grants
    from backend.pipeline.step1_sources.grants import FederalGrantsSource, RESULTS, FIELDS
    with temp_pipeline.begin() as conn:  # GHGRP linked this business number to T001
        conn.execute(insert(company_links).values(source="ghgrp", published_name="Northwind Resources Incorporated",
                                                  business_number="123456789", ba_code="T001", method="name"))

    def grant(**kw):
        row = dict.fromkeys(FIELDS)
        row.update(owner_org="nrcan-rncan", owner_org_title="Natural Resources Canada | Ressources naturelles Canada",
                   prog_name_en="The Emissions Reduction Fund", agreement_title_en="Venting reduction")
        row.update(kw)
        return row
    records = [
        grant(ref_number="R1", agreement_number="ERF-1", amendment_number="0", agreement_value="1000000",
              recipient_legal_name="NORTHWIND RESOURCES LTD.", agreement_start_date="2022-03-10"),
        grant(ref_number="R2", agreement_number="ERF-1", amendment_number="1", amendment_date="2022-07-06",
              agreement_value="600000.0", recipient_legal_name="NORTHWIND RESOURCES LTD.", agreement_start_date="2022-03-10"),
        grant(ref_number="R3", agreement_number="CSJ-9", amendment_number="0", agreement_value="2500",
              owner_org="esdc-edsc", owner_org_title="Employment and Social Development Canada | Emploi",
              prog_name_en="Youth - Canada Summer Jobs", recipient_legal_name="Bluefield Energy Inc."),
        grant(ref_number="R4", agreement_number="X-1", amendment_number="0", agreement_value="50000",
              recipient_legal_name="Northwind Holdco", recipient_business_number="123456789RT0001")]
    raw = {RESULTS: json.dumps({"queried_names": [], "records": records}).encode()}
    tables, links = FederalGrantsSource().to_silver(raw)
    g = tables[federal_grants].set_index("ref_number")
    assert "R1" not in g.index and g.loc["R2", "value"] == 600000.0, "the latest amendment's total, not a sum"
    assert g.loc["R3", "relevant"] == 0 and g.loc["R2", "relevant"] == 1, "employment programs aren't initiatives"
    by_name = dict(zip(links.published_name, zip(links.ba_code, links.method)))
    assert by_name["NORTHWIND RESOURCES LTD."] == ("T001", "name") and by_name["Bluefield Energy Inc."] == ("T002", "name")
    assert by_name["Northwind Holdco"] == ("T001", "business number"), "linked through GHGRP's business number"


def test_runner_skips_unchanged_and_keeps_silver_when_checks_fail(temp_pipeline):
    import pandas as pd
    from sqlalchemy import select, func
    from backend.db import quality_checks, federal_grants
    from backend.pipeline.common import runner, quality, silver
    from backend.pipeline.common.base import PipelineSource

    class Fake(PipelineSource):
        key, name, content, fail = "fake", "Fake source", b"v1", False

        def fetch(self, previous):
            return {"f.txt": ("http://x", self.content)}

        def to_silver(self, raw):
            rows = pd.DataFrame([{c.name: None for c in federal_grants.columns}]).assign(
                agreement_key=raw["f.txt"].decode(), relevant=1)
            return {federal_grants: rows}, pd.DataFrame(columns=["published_name", "business_number", "ba_code", "method"])

        def checks(self, tables, links):
            status = "pass"
            if self.fail:
                status = "fail"
            return [quality.Check("demo", status, "", "")]

    src = Fake()
    assert runner.run_source(src) == "new" and runner.run_source(src) == "unchanged"
    src.content, src.fail = b"v2", True
    with pytest.raises(quality.QualityError):
        runner.run_source(src)
    with temp_pipeline.connect() as conn:
        assert conn.execute(select(federal_grants.c.agreement_key)).scalar() == "v1", "the previous silver data is kept"
        assert conn.execute(select(func.count()).select_from(quality_checks).where(quality_checks.c.status == "fail")).scalar() == 1
    src.fail = False
    assert runner.run_source(src) == "updated", "retried from the file already in bronze"
    assert silver.loaded("fake")["rows"] == 1


def test_ghgrp_and_grants_reach_gold_and_evidence(temp_pipeline, monkeypatch):
    import json
    from backend.pipeline.step4_summaries import operator_summary as S
    from backend.report import evidence
    from backend.pipeline.common import runner
    from backend.pipeline.step1_sources.ghgrp import GHGRPSource
    from backend.pipeline.step1_sources.grants import FederalGrantsSource, RESULTS

    class OfflineGHGRP(GHGRPSource):
        def fetch(self, previous):
            return {name: ("http://x", content) for name, content in _ghgrp_csvs().items()}

        def checks(self, tables, links):
            return []

    class OfflineGrants(FederalGrantsSource):
        def fetch(self, previous):
            record = {"ref_number": "R1", "agreement_number": "EIP-1", "amendment_number": "0", "agreement_value": "7000000",
                      "recipient_legal_name": "Northwind Resources Incorporated", "prog_name_en": "Energy Innovation Program",
                      "agreement_title_en": "CCUS pathways", "agreement_start_date": "2023-03-30", "owner_org": "nrcan",
                      "owner_org_title": "Natural Resources Canada | Ressources naturelles Canada"}
            return {RESULTS: ("http://x", json.dumps({"queried_names": [], "records": [record]}).encode())}

    assert runner.run_source(OfflineGHGRP()) == "new" and runner.run_source(OfflineGrants()) == "new"
    df = S.compute_summary().set_index("ba_code")
    t1, t2 = df.loc["T001"], df.loc["T002"]
    assert (t1.ghgrp_year, t1.ghgrp_facilities, t1.ghgrp_co2e_t, t1.ghgrp_flaring_co2e_t) == (2024, 1, 110000.0, 30000.0)
    assert round(t1.ghgrp_co2e_change, 4) == round(110000 / 100500 - 1, 4)
    assert (t1.grants, t1.grants_value, t1.grants_latest_start) == (1, 7000000.0, "2023-03-30")
    assert t2.ghgrp_facilities == 0 and pd_isna(t2.ghgrp_co2e_t) and t2.grants == 0, "not reported: blank, not zero"

    text, sources = evidence._ghgrp_evidence(evidence._silver_loaded("ghgrp"), {"T001"}, 2)
    assert "[GHGRP-2] (reported as: Northwind Resources Incorporated)" in text and "2024 110k (1 facilities)" in text
    assert "2024 vs. 2023: +9%" in text and "flaring 30k" in text and "Northwind Gas Plant (Grande Prairie) 110k" in text
    assert list(sources) == ["GHGRP-2"] and sources["GHGRP-2"]["url"] == evidence.GHGRP_SITE
    text, sources = evidence._grant_evidence(evidence._silver_loaded("federal_grants"), {"T001"}, 2)
    assert "[GRANTS-2]: 1 agreements, $7M" in text and "Energy Innovation Program (Natural Resources Canada): CCUS pathways" in text
    assert "no reporting company is linked" in evidence._ghgrp_evidence(evidence._silver_loaded("ghgrp"), {"T002"}, 1)[0]
    assert evidence._ghgrp_evidence({}, {"T001"}, 1) == ("", {}), "not loaded: no section"
    # An oil sands mine or upgrader among the facilities: its production isn't in Petrinex, so no intensity per boe
    # (here the made-up gas plant's industry code stands in for GHGRP's 211142)
    from backend.report.sections import federal
    monkeypatch.setattr(federal, "MINED_OIL_SANDS_NAICS", "211110")
    text = evidence._ghgrp_evidence(evidence._silver_loaded("ghgrp"), {"T001"}, 2)[0]
    assert "Indicative intensity" not in text and "No intensity per boe: 1 of these facilities is an oil sands mine" in text


def test_silver_table_gains_a_column(temp_pipeline):
    """A silver table whose columns changed in backend/db is recreated in the load's transaction: a failed load keeps the
    old table and its rows (the DROP must be undone too), the next good load gets the new column."""
    import pandas as pd
    from sqlalchemy import MetaData, Table, Column, String, insert, inspect, select
    from backend.pipeline.common import silver
    old = Table("test_silver", MetaData(), Column("id", String(10), primary_key=True), Column("a", String(10)))
    new = Table("test_silver", MetaData(), Column("id", String(10), primary_key=True), Column("a", String(10)),
                Column("b", String(10)))
    old.create(temp_pipeline)
    with temp_pipeline.begin() as conn:
        conn.execute(insert(old).values(id="old", a="x"))
    no_links = pd.DataFrame(columns=["published_name", "business_number", "ba_code", "method"])
    columns = lambda: {c["name"] for c in inspect(temp_pipeline).get_columns("test_silver")}

    with pytest.raises(KeyError):  # the new column is missing from the data: the load fails part-way
        silver.replace("test", {new: pd.DataFrame({"id": ["n1"], "a": ["y"]})}, no_links, "fp")
    assert columns() == {"id", "a"}, "the failed load's DROP was undone"
    with temp_pipeline.connect() as conn:
        assert [tuple(r) for r in conn.execute(select(old))] == [("old", "x")], "old rows kept"
    assert not silver.loaded("test")

    assert silver.replace("test", {new: pd.DataFrame({"id": ["n1"], "a": ["y"], "b": ["z"]})}, no_links, "fp") == 1
    assert columns() == {"id", "a", "b"}
    with temp_pipeline.connect() as conn:
        assert [tuple(r) for r in conn.execute(select(new))] == [("n1", "y", "z")]
    assert silver.loaded("test")["fingerprint"] == "fp"
    assert silver.replace("test", {new: pd.DataFrame({"id": ["n2"], "a": ["y"], "b": ["z"]})}, no_links, "fp2") == 1, \
        "unchanged columns: rows replaced, table kept"


def test_real_pipeline_sources_loaded():
    from sqlalchemy import select, func
    from backend.db import get_engine, ghgrp_emissions, federal_grants, company_links
    from backend.pipeline.common.silver import loaded
    assert loaded("ghgrp").get("rows", 0) > 10_000 and loaded("federal_grants").get("rows", 0) > 50
    with get_engine().connect() as conn:
        assert conn.execute(select(func.min(ghgrp_emissions.c.year))).scalar() == 2004
        linked = conn.execute(select(func.count()).select_from(company_links).where(
            (company_links.c.source == "federal_grants") & company_links.c.ba_code.is_(None))).scalar()
        assert linked == 0, "every grant recipient was queried by an operator's name, so every one links"
        assert conn.execute(select(func.count()).select_from(federal_grants).where(federal_grants.c.relevant == 1)).scalar() > 20


# ---------- company IDs and the review file (temp database, made-up companies) ----------


OPERATOR_HISTORY_CSV = (
    "FacilityID,FacilityProvinceState,FacilityType,FacilityIdentifier,FacilityName,FacilitySubType,FacilitySubTypeDesc,"
    "OperatorBAID,OperatorName,StartDate,EndDate\n"
    # F1: the merged company T006 (a confirmed successor of T002) hands over in 2026-02
    "ABBT0000001,AB,BT,0000001,SUEDECO BATTERY,322,CRUDE OIL,T006,SUEDECO ENERGY LTD.,2020-01,2026-01\n"
    "ABBT0000001,AB,BT,0000001,SUEDECO BATTERY,322,CRUDE OIL,T002,BLUEFIELD ENERGY INC.,2026-02,9999-12\n"
    # F2: an asset sale from T003 to T001 in 2026-01
    "ABGS0000002,AB,GS,0000002,GREYSTONE GATHERING,621,GAS GATHERING,T003,GREYSTONE MIDSTREAM LTD.,2020-01,2025-12\n"
    "ABGS0000002,AB,GS,0000002,GREYSTONE GATHERING,621,GAS GATHERING,T001,NORTHWIND RESOURCES LTD.,2026-01,9999-12\n"
    # F3: a reorganisation inside the T001 group (T004 is a confirmed subsidiary of T001)
    "ABBT0000003,AB,BT,0000003,NORTHWIND BATTERY,322,CRUDE OIL,T004,NORTHWIND MIDSTREAM LTD.,2019-01,2026-02\n"
    "ABBT0000003,AB,BT,0000003,NORTHWIND BATTERY,322,CRUDE OIL,T001,NORTHWIND RESOURCES LTD.,2026-03,9999-12\n"
    # F4: never moved
    "ABBT0000004,AB,BT,0000004,STAY PUT,322,CRUDE OIL,T001,NORTHWIND RESOURCES LTD.,2015-01,9999-12\n")
# Saskatchewan's file, same layout: SK1 sold by 10009 to 10001 (Northwind's Saskatchewan code) in 2026-04
OPERATOR_HISTORY_SK_CSV = (
    OPERATOR_HISTORY_CSV.split("\n")[0] + "\n"
    "SKBT0000001,SK,BT,0000001,PRAIRIE BATTERY,322,CRUDE OIL,10009,PRAIRIE OIL LTD.,2020-01,2026-03\n"
    "SKBT0000001,SK,BT,0000001,PRAIRIE BATTERY,322,CRUDE OIL,10001,NORTHWIND RESOURCES LTD,2026-04,9999-12\n")


# ---------- Facility Operator History and transfers ----------

def test_operator_history_silver_and_transfers(temp_companies):
    from datetime import date
    from backend.db import facility_operator_history
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.common import runner
    from backend.pipeline.step4_summaries import transfers, operator_summary as S
    from backend.pipeline.step1_sources.petrinex_operator_history import FacilityOperatorHistorySource, FILES
    from backend.report import evidence
    raw = {FILES["AB"]: _petrinex_zip(OPERATOR_HISTORY_CSV), FILES["SK"]: _petrinex_zip(OPERATOR_HISTORY_SK_CSV)}
    company_ids.build_companies(_review(temp_companies / "history.csv", [
        {"kind": "subsidiary", "child_ba_code": "T004", "parent_ba_code": "T001", "status": "confirmed"},
        {"kind": "successor", "child_ba_code": "T006", "parent_ba_code": "T002", "status": "confirmed"}]))

    source = FacilityOperatorHistorySource()
    tables, _ = source.to_silver(raw)
    h = tables[facility_operator_history]
    assert len(h) == 9 and h[h.facility_id == "ABBT0000004"].end_month.isna().all(), "9999-12 = still the operator"
    assert dict(h.groupby("province").size()) == {"AB": 7, "SK": 2}
    statuses = [c.status for c in source.checks(tables, None)]
    assert statuses[:2] == ["fail", "fail"] and set(statuses[2:]) == {"pass"}, \
        "only the minimum row counts fail on tiny files (5-digit SK codes are fine)"

    class Offline(FacilityOperatorHistorySource):
        def fetch(self, previous):
            return {name: ("http://x", content) for name, content in raw.items()}

        def checks(self, tables, links):
            return []  # the real file's minimum row count doesn't apply to this tiny one
    assert runner.run_source(Offline()) == "new"

    moves = transfers.compute_transfers().set_index("month")
    assert len(moves) == 4, "one row per month x from x to; F4 never moved"
    assert (moves.loc["2026-04", "from_ba"], moves.loc["2026-04", "to_ba"], moves.loc["2026-04", "kind"]) == \
        ("10009", "10001", "asset transfer"), "a Saskatchewan sale"
    assert (moves.loc["2026-02", "from_ba"], moves.loc["2026-02", "to_ba"], moves.loc["2026-02", "kind"]) == ("T006", "T002", "merger")
    assert (moves.loc["2026-01", "kind"], moves.loc["2026-01", "facility_types"]) == ("asset transfer", "GS 1")
    assert moves.loc["2026-03", "kind"] == "internal", "within a confirmed group, and not a successor"
    transfers.build_transfers()

    rows = S.compute_summary(date(2026, 9, 30)).set_index("ba_code")
    assert (rows.loc["T001", "facilities_acquired_12m"], rows.loc["T004", "facilities_divested_12m"]) == (1, 0), \
        "the asset transfer counts, the internal move doesn't (T003 has no volumes, so no summary row)"
    assert (rows.loc["T002", "facilities_acquired_12m"], rows.loc["T006", "facilities_divested_12m"]) == (1, 1), "a merger counts"
    assert pd_isna(rows.loc["T001", "last_deal_month"]), "a 1-facility move is not a deal (10+)"

    loaded = evidence._loads_record("facility_transfers")
    text, sources = evidence._transfer_evidence(loaded, {"T002"}, 4, date(2026, 9, 30))
    assert text.startswith("Acquisitions and divestitures [TRANSFERS-4]") and "acquired 1 facilities in 1 moves" in text
    assert "2026-02: acquired 1 facilities from SUEDECO ENERGY LTD. (T006); BT 1; merger" in text
    assert sources["TRANSFERS-4"]["url"] == evidence.TRANSFERS_SITE
    assert "Of these in Saskatchewan" not in text, "an Alberta-only operator reads as before"
    sk_text, _ = evidence._transfer_evidence(loaded, {"T001", "10001"}, 2, date(2026, 9, 30))
    assert "acquired 2 facilities in 2 moves" in sk_text and "Of these in Saskatchewan: acquired 1, divested 0." in sk_text
    assert "2026-04: acquired 1 facilities from PRAIRIE OIL LTD. (10009) (Saskatchewan); BT 1; asset transfer" in sk_text
    assert "no facility changed hands" in evidence._transfer_evidence(loaded, {"T999"}, 1, date(2026, 9, 30))[0]
    assert evidence._transfer_evidence({}, {"T002"}, 1, date(2026, 9, 30)) == ("", {}), "not built: no section"


def test_amalgamated_seller_merges_only_into_its_main_buyer(temp_companies):
    """No confirmed links: T006 (AMALGAMATED 2026-02) hands 5 facilities to T002 and 1 to T003 around its
    amalgamation. T002 got most of them: the merger. T003's single facility: an asset sale."""
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.common import runner
    from backend.pipeline.step4_summaries import transfers
    from backend.pipeline.step1_sources.petrinex_operator_history import FacilityOperatorHistorySource, FILES
    company_ids.build_companies(_review(temp_companies / "none.csv", []))
    header = OPERATOR_HISTORY_CSV.split("\n")[0]
    rows = [f"ABBT000009{n},AB,BT,000009{n},SUEDECO {n},322,CRUDE OIL,T006,SUEDECO ENERGY LTD.,2020-01,2026-01\n"
            f"ABBT000009{n},AB,BT,000009{n},SUEDECO {n},322,CRUDE OIL,T002,BLUEFIELD ENERGY INC.,2026-02,9999-12"
            for n in range(5)]
    rows.append("ABBT0000099,AB,BT,0000099,SUEDECO 9,322,CRUDE OIL,T006,SUEDECO ENERGY LTD.,2020-01,2026-02\n"
                "ABBT0000099,AB,BT,0000099,SUEDECO 9,322,CRUDE OIL,T003,GREYSTONE MIDSTREAM LTD.,2026-03,9999-12")

    class Offline(FacilityOperatorHistorySource):
        def fetch(self, previous):
            return {FILES["AB"]: ("http://x", _petrinex_zip(header + "\n" + "\n".join(rows) + "\n")),
                    FILES["SK"]: ("http://x", _petrinex_zip(header + "\n"))}  # no Saskatchewan rows

        def checks(self, tables, links):
            return []
    runner.run_source(Offline())
    kinds = transfers.compute_transfers().set_index("to_ba").kind.to_dict()
    assert kinds == {"T002": "merger", "T003": "asset transfer"}


# ---------- company IDs and the review file (temp database, made-up companies) ----------

WELL_COLUMNS = ["WellID", "LicenceNumber", "LicenseeID", "LinkedFacilityID", "LinkedFacilityOperatorBAID", "Field",
                "FieldName", "AreaName", "PoolDeposit", "PoolDepositName", "WellStatusFluid", "WellStatusMode",
                "WellStatusType", "WellStatusStructure", "WellStatusDate", "SpudDate", "HorizontalDrill",
                "LicenceStatus", "OrphanWellFlg", "WellName"]  # WellName: a column Atlas doesn't keep


def _well_csv(rows):
    return ",".join(WELL_COLUMNS) + "\n" + "\n".join(",".join(r) for r in rows) + "\n"


# Made-up wells: T001 (group with T004) and T002
WELL_ROWS = [
    # well id, licence, licensee, facility, facility operator, field, field name, area, pool, pool name,
    # fluid, mode, type, structure, status date, spud, direction, licence status, orphan, name
    ["ABWI100010100101W400", "0000001", "t001", "ABBT0000001", "T001", "0001", "PEMBINA", "", "0010001", "CARDIUM A",
     "CR-OIL", "PUMP", "N/A", "N/A", "2020-01-01", "2026-03-01", "HORIZONTAL", "ISSUED", "N", "W1"],
    ["ABWI100010100101W400", "0000001", "t001", "ABBT0000002", "T001", "0001", "PEMBINA", "", "0010001", "CARDIUM A",
     "CR-OIL", "PUMP", "N/A", "N/A", "2020-01-01", "2026-03-01", "HORIZONTAL", "ISSUED", "N", "W1"],  # 2nd link
    ["ABWI100010100101W402", "0000001", "T001", "", "", "0001", "PEMBINA", "", "", "",
     "GAS", "FLOW", "N/A", "COMMIN", "2021-01-01", "2026-03-01", "HORIZONTAL", "ISSUED", "N", "W1b"],  # same bore
    ["ABWI100020200202W500", "0000002", "T004", "", "", "0002", "KAYBOB", "", "0020001", "COMMINGLED POOL 001",
     "GAS", "FLOW", "N/A", "COMMIN", "2019-01-01", "2015-06-01", "VERTICAL", "ISSUED", "N", "W2"],
    ["ABWI100030300303W400", "0000003", "T001", "", "", "0998", "UNDEFINED", "", "", "",
     "N/A", "SUSP", "N/A", "N/A", "2018-01-01", "2010-01-01", "", "SUSPENSION", "Y", "W3"],
    ["ABWI100040400404W400", "0000004", "T002", "", "", "0003", "PROVOST", "", "", "",
     "N/A", "ABAN", "N/A", "N/A", "2012-01-01", "1990-01-01", "VERTICAL", "ABANDONED", "N", "W4"],
    # an active SAGD well: a type, no mode (thermal wells carry no mode in the data)
    ["ABWI100050500505W400", "0000005", "T004", "", "", "0004", "LEISMER", "ATHABASCA", "0040001", "***",
     "N/A", "N/A", "SAGD", "N/A", "2016-01-01", "2014-01-01", "HORIZONTAL", "ISSUED", "N", "W5"],
]
# Saskatchewan's file, same columns but its own values: no fields; ACTIVE plus the well's type instead of FLOW/PUMP
WELL_ROWS_SK = [
    ["SKWI101010100112W200", "87514", "10001", "", "", "", "", "", "511507", "TORQUAY MAIN TORQUAY POOL",
     "OIL", "ACTIVE", "PROD", "N/A", "2024-01-01", "2026-05-01", "HORIZONTAL", "ISSUED", "N", "S1"],
    ["SKWI101020100112W200", "87515", "10001", "", "", "", "", "", "511507", "TORQUAY MAIN TORQUAY POOL",
     "WATER", "ACTIVE", "INJ", "N/A", "2020-01-01", "2012-01-01", "VERTICAL", "ISSUED", "N", "S2"],
    ["SKWI101030100112W200", "87516", "10001", "", "", "", "", "", "", "",
     "N/A", "SUSP", "N/A", "N/A", "2019-01-01", "2008-01-01", "VERTICAL", "ISSUED", "N", "S3"],
]


# ---------- Well Infrastructure ----------

def test_well_infrastructure_silver_evidence_and_summary(temp_companies):
    from datetime import date
    from backend.db import well_infrastructure
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.common import runner
    from backend.pipeline.step4_summaries import operator_summary as S
    from backend.pipeline.step1_sources.petrinex_well_infrastructure import WellInfrastructureSource, FILES
    from backend.report import evidence
    raw = {FILES["AB"]: _petrinex_zip(_well_csv(WELL_ROWS)), FILES["SK"]: _petrinex_zip(_well_csv(WELL_ROWS_SK))}
    tables, _ = WellInfrastructureSource().to_silver(raw)
    wells = tables[well_infrastructure].set_index("well_id")
    assert len(wells) == 9, "a well linked to two facilities is kept once"
    assert dict(wells.groupby("province").size()) == {"AB": 6, "SK": 3}
    assert wells.loc["ABWI100010100101W400", "licensee_ba"] == "T001" and pd_isna(wells.loc["ABWI100010100101W400", "status_type"])

    class Offline(WellInfrastructureSource):
        def fetch(self, previous):
            return {name: ("http://x", content) for name, content in raw.items()}

        def checks(self, tables, links):
            return []
    assert runner.run_source(Offline()) == "new"
    company_ids.build_companies(_review(temp_companies / "wells.csv", [
        {"kind": "subsidiary", "child_ba_code": "T004", "parent_ba_code": "T001", "status": "confirmed"}]))

    loaded = evidence._silver_loaded("petrinex_well_infrastructure")
    text, sources = evidence._well_evidence(loaded, {"T001", "T004"}, 2, date(2026, 9, 30))
    assert text.startswith("Wells [WELLINFRA-2]") and sources["WELLINFRA-2"]["url"] == evidence.WELLS_SITE
    assert "5 in all; producing 3 (flowing 2, pumping 1), by fluid: gas 2, crude oil 1; thermal wells active" in text
    assert "not told apart in the data) 1; active injection, disposal and water source wells 0; suspended 1; abandoned (wells or zones) 0" in text
    assert "not by volume): Pembina 2 (50%), Kaybob 1 (25%), Leismer 1 (25%). Oil sands areas: ATHABASCA 1." in text
    assert "Producing zones (pool named for its formation, single-zone wells): Cardium 1; commingled" in text
    assert "commingled (several zones reported together) 50% of these wells; zone not given (confidential or unassigned) 25%" in text,         "a masked pool (***) is not a zone"
    assert "Drilling (wellbores spudded): 2023 0, 2024 0, 2025 0, 2026 1 (2026 to date); horizontal 100%" in text, \
        "the recompleted wellbore counts once"
    assert "Orphan Well Association: 1" in text
    assert "Saskatchewan" not in text, "an Alberta-only group reads as before"
    sk_text, _ = evidence._well_evidence(loaded, {"10001"}, 3, date(2026, 9, 30))
    assert "3 in all; producing 1 (active in Saskatchewan 1), by fluid: crude oil 1" in sk_text
    assert "active injection, disposal and water source wells 1; suspended 1" in sk_text
    assert "Saskatchewan producing wells: 1 (its data names pools, not fields); top Saskatchewan pools: Torquay Main Torquay Pool 1" in sk_text
    assert "2026 1 (2026 to date); of these in Saskatchewan: 2023 0, 2024 0, 2025 0, 2026 1" in sk_text
    assert "no well is licensed" in evidence._well_evidence(loaded, {"T006"}, 1, date(2026, 9, 30))[0]
    assert evidence._well_evidence({}, {"T001"}, 1, date(2026, 9, 30)) == ("", {}), "not loaded: no section"

    from sqlalchemy import insert
    from backend import db
    with company_ids.get_engine().begin() as conn:  # a Saskatchewan reporter, so it gets a summary row
        conn.execute(insert(db.volumes), [{"production_month": "2026-08", "operator_ba_id": "10001", "operator_name": "PRAIRIE",
                                           "activity_id": "PROD", "product_id": "OIL", "volume": 1.0, "province": "SK"}])
    rows = S.compute_summary(date(2026, 9, 30)).set_index("ba_code")
    assert (rows.loc["10001", "wells_producing"], rows.loc["10001", "wells_injection_active"],
            rows.loc["10001", "wells_suspended"], rows.loc["10001", "wells_spudded_12m"]) == (1, 1, 1, 1)
    assert (rows.loc["T001", "wells_producing"], rows.loc["T001", "wells_suspended"], rows.loc["T001", "wells_spudded_12m"],
            rows.loc["T001", "wells_horizontal_spudded_12m"]) == (2, 1, 1, 1)
    assert rows.loc["T002", "wells_abandoned"] == 1 and rows.loc["T004", "wells_producing"] == 1
    assert (rows.loc["T004", "wells_thermal_active"], rows.loc["T001", "wells_thermal_active"]) == (1, 0)
    groups = S.compute_company_summary(rows.reset_index(), date(2026, 9, 30)).set_index("main_ba_code")
    assert groups.loc["T001", "wells_producing"] == 3, "summed over the group"


def test_real_well_infrastructure_loaded():
    from backend.pipeline.common.silver import loaded
    from backend.pipeline.step4_summaries.operator_summary import stored_summary
    assert loaded("petrinex_well_infrastructure").get("rows", 0) > 500_000
    s = stored_summary()
    current = s[(s.last_production_month >= "2025-09") & (s.province == "AB")]  # the well list is Alberta's
    assert (current.wells_producing > 0).mean() > 0.8, "most current producers license producing wells"
    assert s.wells_producing.sum() > 100_000


# ---------- Facility Operator History and transfers ----------

def test_real_operator_history_loaded():
    from sqlalchemy import select, func
    from backend.db import get_engine, facility_operator_history, facility_transfers
    from backend.pipeline.common.silver import loaded
    assert loaded("petrinex_operator_history").get("rows", 0) > 300_000
    with get_engine().connect() as conn:
        open_periods = conn.execute(select(func.count()).select_from(facility_operator_history)
                                    .where(facility_operator_history.c.end_month.is_(None))).scalar()
        assert open_periods > 100_000, "most facilities have a current operator"
        kinds = dict(conn.execute(select(facility_transfers.c.kind, func.count()).group_by(facility_transfers.c.kind)).all())
        assert {"merger", "asset transfer"} <= set(kinds)


# ---------- Saskatchewan: GHGRP facilities and the name index ----------

def test_ghgrp_keeps_saskatchewan_facilities(temp_pipeline):
    from backend.db import ghgrp_emissions
    from backend.pipeline.step1_sources.ghgrp import GHGRPSource, BY_GAS
    raw = _ghgrp_csvs()
    raw[BY_GAS] = (raw[BY_GAS].decode("utf-8-sig") +
                   'G4,2024,Prairie Battery,Estevan,Saskatchewan,49,-103,4,211110,Oil and gas,'
                   'Northwind Resources Incorporated,,123456789RC0001,"9,000",10,250,0,"9,250"\r\n').encode("utf-8-sig")
    e = GHGRPSource().to_silver(raw)[0][ghgrp_emissions]
    assert sorted(set(zip(e.ghgrp_id, e.province))) == [("G1", "AB"), ("G2", "AB"), ("G4", "SK")], \
        "Alberta and Saskatchewan facilities, with their province; Ontario's left out"


def test_ghgrp_keeps_british_columbia_facilities_and_links_them_by_name(temp_pipeline):
    from backend.db import ghgrp_emissions
    from backend.pipeline.step1_sources.ghgrp import GHGRPSource, BY_GAS
    raw = _ghgrp_csvs()
    raw[BY_GAS] = (raw[BY_GAS].decode("utf-8-sig") +
                   'G5,2024,Montney Plant,Fort St. John,British Columbia,56,-120,5,211110,Oil and gas,'
                   'Northwind Resources Incorporated,,123456789RC0001,"8,000",10,250,0,"8,250"\r\n').encode("utf-8-sig")
    tables, links = GHGRPSource().to_silver(raw)
    e = tables[ghgrp_emissions]
    assert ("G5", "BC") in set(zip(e.ghgrp_id, e.province)), "the British Columbia facility is kept, as BC"
    assert "Northwind Resources Incorporated" in set(links[links.ba_code == "T001"].published_name), \
        "its company links to the operator's code by name"


def test_name_index_prefers_alberta_names_then_saskatchewan_then_the_ba_list(temp_pipeline):
    """A company in both provinces reports the same name under an Alberta and a Saskatchewan code in the same month:
    the name goes to the Alberta code (before 2026-10-02 such a name was dropped, which would have unlinked e.g.
    CNRL's GHGRP facilities). A Saskatchewan-only reporter keeps its code, and a reporting code wins over a BA-list
    name with no volumes."""
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.common.companies import ba_code_index, match_key
    rows = [("10001", "NORTHWIND RESOURCES LTD."), ("10003", "PRAIRIE OIL LTD."), ("10004", "GREYSTONE MIDSTREAM LTD.")]
    with temp_pipeline.begin() as conn:
        conn.execute(insert(db.volumes), [{"production_month": "2026-08", "operator_ba_id": code, "operator_name": name,
                                           "activity_id": "PROD", "product_id": "OIL", "volume": 1.0, "province": "SK"}
                                          for code, name in rows])
    index = ba_code_index()
    assert index[match_key("Northwind Resources Incorporated")] == "T001"
    assert index[match_key("Prairie Oil Ltd")] == "10003"
    assert index[match_key("Greystone Midstream Ltd.")] == "10004", "T003 is only in the BA list, with no volumes"


# ---------- Official amalgamations (Petrinex Business Associate lists) ----------

BA_HEADER = ("BAIdentifier,BALegalName,BAAddress,BAPhoneNumber,BACorporateStatus,BACorporateStatusEffectiveDate,"
             "AmalgamatedIntoBAID,AmalgamatedIntoBALegalName,BAAmalgamationEstablishedDate,BALicenceEligibilityType,"
             "BALicenceEligibiltyDesc,BAAbbreviatedName\n")


def test_business_associates_silver():
    from backend.db import business_associates
    from backend.pipeline.step1_sources.petrinex_business_associates import BusinessAssociatesSource, FILES
    raw = {FILES["AB"]: _petrinex_zip(BA_HEADER + "T001,NORTHWIND RESOURCES LTD.,x,1,ACTIVE,2000-01-01,,,,L,Licensee,NW\n"),
           FILES["SK"]: _petrinex_zip(BA_HEADER + "10001,NORTHWIND SK LTD.,x,1,AMALGAMATED,2025-05-12 00:00:00,10002,"
                                                  "PRAIRIE OIL LTD.,2025-08-31,L,Licensee,NW\n")}
    source = BusinessAssociatesSource()
    tables, _ = source.to_silver(raw)
    b = tables[business_associates].set_index("ba_code")
    assert (b.loc["10001", "province"], b.loc["10001", "amalgamated_into"], b.loc["10001", "status_date"]) == ("SK", "10002", "2025-05-12")
    statuses = {c.name: c.status for c in source.checks(tables, None)}
    assert statuses["amalgamated into a listed code"] == "warn", "10002 isn't in this tiny list"


# ---------- conformed tables (one table per kind of data, built from each source's own table) ----------

def test_conformed_incidents_project_aer_rows(temp_pipeline):
    """incident_events holds every AER release with the same values, under source "aer" and province AB."""
    import pandas as pd
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.step3_conformed import conformed
    with temp_pipeline.begin() as conn:
        conn.execute(insert(db.incidents), [
            {"incident_number": "20260001", "incident_date": "2026-08-05", "incident_type": "Release",
             "source": "Multiphase Pipeline", "cause_category": "Equipment Failure", "cause_type": "Corrosion",
             "failure_type": "Corrosion Internal", "ba_code": "T001", "licensee_name": "Northwind",
             "substance": "Crude Oil", "volume_released": 2.5, "volume_unit": "m3", "location": "06-28-001-06W4"}])
        conn.execute(insert(db.incidents), [{"incident_number": "19990002", "incident_date": "1999-01-01", "ba_code": "T002"}])
    conformed.build_conformed()
    e = pd.read_sql(db.incident_events.select(), temp_pipeline).set_index("incident_id")
    assert set(e.index) == {"19990002", "20260001"}
    one = e.loc["20260001"]
    assert (one.source, one.province, one.date, one.operator_ba, one.operator_name, one.site_type, one.cause_category,
            one.cause, one.failure_type, one.substance, one.volume_released, one.volume_unit, one.location) == (
        "aer", "AB", "2026-08-05", "T001", "Northwind", "Multiphase Pipeline", "Equipment Failure", "Corrosion",
        "Corrosion Internal", "Crude Oil", 2.5, "m3", "06-28-001-06W4")
    assert pd.isna(one.latitude) and pd.isna(e.loc["19990002"].site_type)


def test_first_conformed_build_stays_in_the_readers_database(temp_summary, tmp_path, monkeypatch):
    """A summary computed on a database with no conformed build builds it THERE, and never in another database (e.g.
    the real one a test didn't patch)."""
    from datetime import date
    import pandas as pd
    from backend import db
    from backend.pipeline.step3_conformed import conformed
    S, engine = temp_summary
    other = db.get_engine(f"sqlite:///{(tmp_path / 'other.db').as_posix()}")
    monkeypatch.setattr(conformed, "get_engine", lambda: other)
    S.compute_summary(date(2026, 9, 30))
    built = lambda e: len(pd.read_sql(db.loads.select().where(db.loads.c.source == "conformed"), e))
    assert (built(engine), built(other)) == (1, 0)


def test_conformed_replaces_only_bc_well_rows(temp_pipeline):
    """build_conformed copies BC's per-well production into well_production (through the volume store); Alberta's and
    Saskatchewan's rows, written by the Petrinex volumes step, stay."""
    import pandas as pd
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.step3_conformed import conformed
    from helpers import put_rows, stored
    put_rows(temp_pipeline, db.well_production, pd.DataFrame(
        {"well_id": ["ABWI1", "SKWI1", "OLD-00"], "month": ["2026-07"] * 3, "province": ["AB", "SK", "BC"],
         "oil_m3": [1.0, 2.0, 3.0]}))
    with temp_pipeline.begin() as conn:
        conn.execute(insert(db.bc_well_production), [{"wa_num": "12345", "event": "00", "month": "2026-06",
                                                      "oil_m3": 4.0, "cond_m3": 0.0, "gas_e3m3": 1.0, "water_m3": 0.0}])
    conformed.build_conformed(temp_pipeline)
    rows = stored(temp_pipeline, db.well_production)
    assert sorted(zip(rows.well_id, rows.province, rows.oil_m3)) == [
        ("12345-00", "BC", 4.0), ("ABWI1", "AB", 1.0), ("SKWI1", "SK", 2.0)]
