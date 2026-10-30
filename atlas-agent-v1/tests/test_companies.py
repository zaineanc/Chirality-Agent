"""Company IDs and groups: confirmed links, candidates and the review file, Saskatchewan
same-company links, and the report's evidence through company groups."""
from helpers import pd_isna, _review


# ---------- company IDs and the review file (temp database, made-up companies) ----------

def test_companies_apply_only_confirmed_links(temp_companies):
    from backend.pipeline.step2_companies.company_ids import compute_companies
    review = _review(temp_companies / "review.csv", [
        {"kind": "subsidiary", "child_ba_code": "T004", "parent_ba_code": "T001", "status": "confirmed"},
        {"kind": "successor", "child_ba_code": "T006", "parent_ba_code": "T002", "since": "2026-02-01", "status": "Confirmed"},
        {"kind": "alias", "child_name": "Northwind Oil Sands LP", "parent_ba_code": "T001", "status": "confirmed"},
        {"kind": "subsidiary", "child_ba_code": "T002", "parent_ba_code": "T001", "status": "candidate"},
        {"kind": "subsidiary", "child_ba_code": "T003", "parent_ba_code": "T001", "status": "rejected"},
        {"kind": "subsidiary", "child_ba_code": "T003", "parent_ba_code": "ZZZZ", "status": "confirmed"}])
    df, ids, checks = compute_companies(review)
    c = df.set_index("company_id")
    assert {"CO-T001", "CO-T002", "CO-T003", "CO-T004", "CO-T006"} <= set(c.index), "every code is a company"
    assert (c.loc["CO-T004", "parent_company_id"], c.loc["CO-T004", "group_company_id"], c.loc["CO-T004", "relation"]) == \
        ("CO-T001", "CO-T001", "subsidiary")
    assert (c.loc["CO-T006", "group_company_id"], c.loc["CO-T006", "since"]) == ("CO-T002", "2026-02-01")
    assert pd_isna(c.loc["CO-T002", "parent_company_id"]) and c.loc["CO-T002", "group_company_id"] == "CO-T002", \
        "candidate and rejected rows are not applied"
    alias = ids[(ids.id_type == "name") & (ids.value == "Northwind Oil Sands LP")]
    assert alias.company_id.tolist() == ["CO-T001"] and alias.source.tolist() == ["review"]
    assert set(ids[ids.id_type == "business_number"].company_id) == {"CO-T001", "CO-T004"}
    status = {chk.name: chk.status for chk in checks}
    assert status["review rows applied"] == "warn", "the row with an unknown parent code is reported, not applied"
    assert status["no cycles in parent links"] == "pass" and status["every Petrinex reporter has a company"] == "pass"
    assert status["business number in one group only"] == "pass", "T001 and T004 share a BN but are now one group"


def test_companies_refuse_a_parent_cycle(temp_companies):
    import pytest as _pytest
    from backend.pipeline.common import quality
    from backend.pipeline.step2_companies.company_ids import compute_companies, build_companies
    review = _review(temp_companies / "cycle.csv", [
        {"kind": "subsidiary", "child_ba_code": "T004", "parent_ba_code": "T001", "status": "confirmed"},
        {"kind": "subsidiary", "child_ba_code": "T001", "parent_ba_code": "T004", "status": "confirmed"}])
    _, _, checks = compute_companies(review)
    assert {c.name: c.status for c in checks}["no cycles in parent links"] == "fail"
    with _pytest.raises(quality.QualityError):
        build_companies(review)


def test_companies_skip_a_child_confirmed_under_two_parents(temp_companies):
    import pandas as pd
    from backend.pipeline.step2_companies.company_ids import compute_companies
    review = _review(temp_companies / "conflict.csv", [
        {"kind": "successor", "child_ba_code": "T006", "parent_ba_code": "T002", "status": "confirmed"},
        {"kind": "subsidiary", "child_ba_code": "T006", "parent_ba_code": "T001", "status": "confirmed"},
        {"kind": "subsidiary", "child_ba_code": "T004", "parent_ba_code": "T001", "status": "confirmed"}])
    df, _, checks = compute_companies(review)
    c = df.set_index("company_id")
    assert pd.isna(c.loc["CO-T006", "parent_company_id"]), "contradictory rows: neither applied"
    assert c.loc["CO-T004", "parent_company_id"] == "CO-T001", "the other rows still apply"
    applied = next(chk for chk in checks if chk.name == "review rows applied")
    assert applied.status == "warn" and "T006 is confirmed under different parents (T001, T002)" in applied.detail


def test_company_candidates_and_review_file(temp_companies):
    import pandas as pd
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.step2_companies.company_candidates import suggest, write_candidates
    company_ids.build_companies(_review(temp_companies / "empty.csv", []))
    found = suggest().set_index("child_ba_code")
    family = found.loc["T004"]
    assert (family.kind, family.parent_ba_code, family.strength) == ("subsidiary", "T001", "strong")
    assert "named NORTHWIND" in family.evidence and "Business Number 555666777" in family.evidence, "evidence merged"
    successor = found.loc["T006"]
    assert (successor.kind, successor.parent_ba_code, successor.strength, successor.since) == \
        ("successor", "T002", "strong", "2026-02-01")
    assert "6 of 6 facilities named SUEDECO now under T002" in successor.evidence
    assert set(suggest().status) == {"candidate"}, "nothing is suggested as confirmed"

    review, candidates = str(temp_companies / "review_new.csv"), str(temp_companies / "candidates.csv")
    assert write_candidates(review, candidates) == (review, len(found)), "first run writes the review file"
    assert write_candidates(review, candidates) == (candidates, 0), "then only new candidates"
    kept = pd.read_csv(review, dtype=str, keep_default_na=False)
    kept[kept.child_ba_code != "T006"].to_csv(review, index=False)
    assert write_candidates(review, candidates)[1] == 1


def test_group_members_without_volumes_count_in_the_company_summary(temp_companies):
    # T003 reports no volumes but a GHGRP facility; once it's a confirmed subsidiary of T002, the company summary
    # counts it (as the report's evidence does), while the operator summary stays one row per code with volumes
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.step4_summaries import operator_summary as S
    with company_ids.get_engine().begin() as conn:
        conn.execute(insert(db.company_links).values(source="ghgrp", published_name="Greystone Midstream LP",
                                                     ba_code="T003", method="name"))
        conn.execute(insert(db.ghgrp_emissions).values(ghgrp_id="G7", year=2024, province="AB", total_co2e_t=7_000.0,
                                                       company_legal_name="Greystone Midstream LP", ch4_co2e_t=0.0))
        conn.execute(insert(db.loads).values(source="ghgrp", unit="silver", rows=1, loaded_at="2026-09-30T00:00:00"))
    company_ids.build_companies(_review(temp_companies / "groups.csv", [
        {"kind": "subsidiary", "child_ba_code": "T003", "parent_ba_code": "T002", "status": "confirmed"}]))
    per_code = S.compute_summary()
    assert "T003" not in set(per_code.ba_code), "no volumes: not in the operator summary"
    group = S.compute_company_summary(per_code).set_index("main_ba_code").loc["T002"]
    assert group.member_ba_codes == "T002; T003" and group.ghgrp_co2e_t == 7_000.0 and group.ghgrp_facilities == 1


def test_company_groups_in_the_summaries(temp_companies):
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.step4_summaries import operator_summary as S
    with company_ids.get_engine().begin() as conn:
        conn.execute(insert(db.ghgrp_emissions), [  # a GHGRP reporter only a confirmed alias links to T001
            {"ghgrp_id": "G9", "year": y, "province": "AB", "company_legal_name": "Northwind Oil Sands LP", "total_co2e_t": t,
             "ch4_co2e_t": 1.0}
            for y, t in ((2023, 40_000.0), (2024, 50_000.0))])
        conn.execute(insert(db.loads).values(source="ghgrp", unit="silver", rows=2, loaded_at="2026-09-30T00:00:00"))
    company_ids.build_companies(_review(temp_companies / "groups.csv", [
        {"kind": "subsidiary", "child_ba_code": "T004", "parent_ba_code": "T001", "status": "confirmed"},
        {"kind": "successor", "child_ba_code": "T006", "parent_ba_code": "T002", "status": "confirmed"},
        {"kind": "alias", "child_name": "Northwind Oil Sands LP", "parent_ba_code": "T001", "status": "confirmed"}]))
    per_code = S.compute_summary()
    assert S.assign_operator_ids(per_code) == 0, "the fixture's build numbered them already; numbered once only"
    per_code = S.compute_summary()
    rows = per_code.set_index("ba_code")
    # A-Z by name: BLUEFIELD ENERGY (T002), NORTHWIND MIDSTREAM (T004), NORTHWIND RESOURCES (T001), SUEDECO (T006)
    assert rows.operator_id.to_dict() == {"T001": 3, "T002": 1, "T004": 2, "T006": 4}
    assert (rows.loc["T004", "group_id"], rows.loc["T004", "group_name"], rows.loc["T004", "parent_ba_code"],
            rows.loc["T004", "relation"]) == (3, "NORTHWIND RESOURCES LTD.", "T001", "subsidiary")
    assert rows.loc["T001", "group_id"] == 3 and pd_isna(rows.loc["T001", "parent_ba_code"]), "its own group"
    assert (rows.loc["T001", "ghgrp_co2e_t"], rows.loc["T001", "ghgrp_prior_co2e_t"]) == (50_000.0, 40_000.0),         "a confirmed alias counts under its company's own code"

    groups = S.compute_company_summary(per_code).set_index("group_id")
    assert len(groups) == 2 and groups.members.sum() == len(per_code), "every code in exactly one group"
    g = groups.loc[3]
    assert (g.members, g.member_ba_codes, g.main_ba_code, g.group_name) == (2, "T001; T004", "T001", "NORTHWIND RESOURCES LTD.")
    assert g.gas_e3m3 == rows.loc["T001", "gas_e3m3"] + rows.loc["T004", "gas_e3m3"], "volumes summed"
    assert g.boe_per_day == round(rows.loc["T001", "boe_per_day"] + rows.loc["T004", "boe_per_day"], 1)
    assert g.ghgrp_co2e_change == 0.25, "(50,000 / 40,000) - 1, from the group's sums"
    assert g.liquids_share == 0.0, "both members produce gas only"
    successor = groups.loc[1]
    assert successor.member_ba_codes == "T002; T006" and successor.oil_m3 == 905.0, "a successor's volumes count under its buyer"

    # A new operator later gets the next number; nobody else's number moves
    from sqlalchemy import insert as _insert
    with company_ids.get_engine().begin() as conn:
        conn.execute(_insert(db.volumes).values(production_month="2026-08", operator_ba_id="T007", operator_name="AARDVARK OIL LTD.",
                                                activity_id="PROD", product_id="OIL", volume=1.0))
    S.build_operator_summary()
    after = S.compute_summary().set_index("ba_code").operator_id.to_dict()
    assert after["T007"] == 5 and {k: after[k] for k in ("T001", "T002", "T004", "T006")} == {"T001": 3, "T002": 1, "T004": 2, "T006": 4}


def test_report_evidence_covers_the_company_group(temp_companies):
    """A target's evidence covers every BA code of its confirmed company group; aliases count; a merger into the
    group stays an acquisition while an internal move doesn't. Made-up companies."""
    from datetime import date
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.step2_companies import company_ids
    from backend.report import evidence
    company_ids.build_companies(_review(temp_companies / "report.csv", [
        {"kind": "subsidiary", "child_ba_code": "T004", "parent_ba_code": "T001", "status": "confirmed"},
        {"kind": "successor", "child_ba_code": "T006", "parent_ba_code": "T002", "since": "2026-02-01", "status": "confirmed"},
        {"kind": "alias", "child_name": "Northwind Oil Sands LP", "parent_ba_code": "T001", "status": "confirmed"}]))
    codes, line = evidence._company_group({"T001"})
    assert codes == {"T001", "T004"} and "T001 " in line and "(parent)" in line and "(subsidiary of T001)" in line
    assert evidence._company_group({"T004"})[0] == {"T001", "T004"}, "a subsidiary brings its whole group"
    assert evidence._company_group({"T003"}) == ({"T003"}, ""), "no confirmed links: unchanged, no line"
    assert "(successor of T002 since 2026-02-01)" in evidence._company_group({"T002"})[1]
    assert "Northwind Oil Sands LP" in evidence._published_names("ghgrp", codes), "a confirmed alias counts"
    assert "Northwind Oil Sands LP" not in evidence._published_names("ghgrp", {"T002"})

    with company_ids.get_engine().begin() as conn:
        conn.execute(insert(db.facility_transfers), [
            {"month": "2026-02", "from_ba": "T006", "from_name": "SUEDECO ENERGY LTD.", "to_ba": "T002",
             "to_name": "BLUEFIELD ENERGY INC.", "facilities": 12, "facility_types": "BT 12", "kind": "merger"},
            {"month": "2026-03", "from_ba": "T002", "from_name": "BLUEFIELD ENERGY INC.", "to_ba": "T006",
             "to_name": "SUEDECO ENERGY LTD.", "facilities": 3, "facility_types": "BT 3", "kind": "asset transfer"},
            {"month": "2026-04", "from_ba": "T002", "from_name": "BLUEFIELD ENERGY INC.", "to_ba": "T003",
             "to_name": "GREYSTONE MIDSTREAM LTD.", "facilities": 4, "facility_types": "GS 4", "kind": "asset transfer"}])
    text, _ = evidence._transfer_evidence({"loaded_at": "2026-09-30T00:00:00"}, {"T002", "T006"}, 1, date(2026, 9, 30))
    assert "acquired 12 facilities in 1 moves" in text and "divested 4 in 1 moves" in text, \
        "the merger into the group counts once, as acquired; a move between its own codes doesn't count"
    assert "acquired 12 facilities from SUEDECO ENERGY LTD. (T006); BT 12; merger" in text


def test_real_companies_built():
    from sqlalchemy import select, func
    from backend.db import get_engine, companies, company_identifiers, volumes
    with get_engine().connect() as conn:
        reporters = {c for (c,) in conn.execute(select(volumes.c.operator_ba_id).distinct())}
        codes = {c for (c,) in conn.execute(select(companies.c.main_ba_code))}
        assert reporters <= codes, "every Petrinex reporter is a company"
        dup = conn.execute(select(company_identifiers.c.value).where(company_identifiers.c.id_type == "ba_code")
                           .group_by(company_identifiers.c.value).having(func.count() > 1)).first()
        assert dup is None, "a BA code belongs to one company"


# ---------- Saskatchewan codes in Alberta company groups ----------

def test_saskatchewan_codes_join_the_alberta_company_with_the_same_name():
    from backend.pipeline.step2_companies.company_ids import same_company_links
    reported = {"T001": "NORTHWIND RESOURCES LTD.", "10001": "Northwind Resources Ltd", "T002": "BLUEFIELD ENERGY INC.",
                "T003": "BLUEFIELD ENERGY CORP.", "10002": "BLUEFIELD ENERGY", "10003": "PRAIRIE OIL LTD.", "10004": ""}
    provinces = {"T001": "AB", "T002": "AB", "T003": "AB", "10001": "SK", "10002": "SK", "10003": "SK", "10004": "SK"}
    assert same_company_links(reported, provinces) == {"10001": "T001"}, \
        "an exact cleaned name only; two Alberta matches (BLUEFIELD) or none link nothing; a blank name never links"


# ---------- Official amalgamations in the company groups ----------

def test_saskatchewan_amalgamations_become_successor_links(temp_companies):
    """10001 (an SK reporter) was amalgamated into 10002, itself later amalgamated into 10003 (neither reports
    volumes): both links apply and the missing companies are added. 10004's link is overridden by a confirmed review
    row. A link that would close a loop (10006 -> 10005 when 10005 already points to 10006) is skipped. Alberta's
    links are stored but not applied."""
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.step2_companies import company_ids
    with company_ids.get_engine().begin() as conn:
        conn.execute(insert(db.volumes), [{"production_month": "2026-08", "operator_ba_id": code, "operator_name": name,
                                           "activity_id": "PROD", "product_id": "OIL", "volume": 1.0, "province": "SK"}
                                          for code, name in (("10001", "PRAIRIE ONE"), ("10004", "PRAIRIE FOUR"),
                                                             ("10005", "PRAIRIE FIVE"), ("10006", "PRAIRIE SIX"))])
        ba = lambda code, into, when, province="SK": {"ba_code": code, "province": province, "legal_name": f"CO {code}",
                                                      "corporate_status": "AMALGAMATED", "status_date": when,
                                                      "amalgamated_into": into, "amalgamated_into_name": f"CO {into}"}
        conn.execute(insert(db.business_associates), [
            ba("10001", "10002", "2024-01-01"), ba("10002", "10003", "2025-01-01"), ba("10004", "10002", "2024-06-01"),
            ba("10005", "10006", "2023-01-01"), ba("10006", "10005", "2023-02-01"), ba("T003", "T001", "2020-01-01", "AB")])
    df, _, checks = company_ids.compute_companies(_review(temp_companies / "amal.csv", [
        {"kind": "subsidiary", "child_ba_code": "10004", "parent_ba_code": "T001", "status": "confirmed"}]))
    rows = df.set_index("main_ba_code")
    assert (rows.loc["10001", "parent_company_id"], rows.loc["10001", "relation"], rows.loc["10001", "since"]) == \
        ("CO-10002", "successor", "2024-01-01")
    assert rows.loc["10002", "parent_company_id"] == "CO-10003" and rows.loc["10001", "group_company_id"] == "CO-10003", \
        "a chain: the companies it was amalgamated into are added"
    assert rows.loc["10004", "parent_company_id"] == "CO-T001", "a confirmed review row wins"
    assert sorted(rows.loc[["10005", "10006"], "parent_company_id"].dropna()) == ["CO-10006"], "one side of a loop only"
    assert pd_isna(rows.loc["T003", "parent_company_id"]) if "T003" in rows.index else True, "Alberta's aren't applied"
    check = {c.name: c for c in checks}["official amalgamations applied"]
    assert check.value == "3 (SK)" and check.status == "warn" and "1 kept a confirmed review link" in check.detail
