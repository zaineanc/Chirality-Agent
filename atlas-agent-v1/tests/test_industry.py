"""The cross-operator pages' shared data (backend/app/pages/industry.py): every operator's production by facility and
month, and each facility's facts. Also the fixture the Snapshot / Areas / Facilities page tests build on."""
from helpers import put_rows, _review
import pytest


def seed_facilities(temp_companies):
    """Four AB facilities of three operators in 2026-07 and 2026-08 (T004 is T001's subsidiary: one group), with
    wells linked to two of them. Returns nothing; the data is in the test database."""
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.step2_companies import company_ids
    volumes = []
    for month, scale in (("2026-07", 1.0), ("2026-08", 2.0)):
        for fac, op, prod, vol in (("ABBT0000001", "T001", "OIL", 100.0), ("ABBT0000001", "T001", "WATER", 50.0),
                                   ("ABBT0000002", "T001", "OIL", 10.0), ("ABGP0000003", "T004", "GAS", 300.0),
                                   ("ABBT0000009", "T002", "OIL", 40.0)):
            volumes.append({"production_month": month, "facility_id": fac, "operator_ba_id": op, "activity_id": "PROD",
                            "product_id": prod, "province": "AB", "volume": vol * scale})
        # a site that flares and produces nothing (left out of production(), kept in flaring_only())
        volumes.append({"production_month": month, "facility_id": "ABGS0000010", "operator_ba_id": "T002",
                        "activity_id": "FLARE", "product_id": "GAS", "province": "AB", "volume": 25.0 * scale})
    with company_ids.get_engine().begin() as conn:
        put_rows(conn, db.facility_volumes, volumes)
        conn.execute(insert(db.volume_facilities), [
            {"facility_id": fac, "province": "AB", "facility_name": name, "subtype_desc": sub, "township": "50",
             "range_number": "1", "meridian": "5", "last_month": "2026-08"}
            for fac, name, sub in (("ABBT0000001", "PEMBINA BATTERY 1", "CRUDE OIL MULTIWELL PRORATION BATTERY"),
                                   ("ABBT0000002", None, "CRUDE OIL MULTIWELL PRORATION BATTERY"),
                                   ("ABGP0000003", "KAYBOB PLANT", "GAS PLANT SWEET"),
                                   ("ABBT0000009", None, "CRUDE OIL SINGLE-WELL BATTERY"))])
        conn.execute(insert(db.well_infrastructure), [
            {"well_id": f"ABWI10001010010{n}W500", "province": "AB", "licensee_ba": "T001", "linked_facility_id": fac,
             "field_name": field}
            for n, (fac, field) in enumerate((("ABBT0000001", "PEMBINA"), ("ABBT0000001", "PEMBINA"),
                                              ("ABGP0000003", "KAYBOB SOUTH")))])
    company_ids.build_companies(_review(temp_companies / "industry.csv", [
        {"kind": "subsidiary", "child_ba_code": "T004", "parent_ba_code": "T001", "status": "confirmed"}]))


@pytest.fixture
def industry_data(temp_companies, monkeypatch):
    """The seeded facilities, with the industry cache emptied before and after."""
    from backend.app.pages import industry
    industry._cache.clear()
    seed_facilities(temp_companies)
    yield industry
    industry._cache.clear()


def test_every_operators_production_by_facility_and_month(industry_data):
    from backend.pipeline.step5_monthly import monthly as M
    prod = industry_data.production()
    assert set(prod.month) == {"2026-07", "2026-08"} and prod.facility_id.nunique() == 4
    aug = prod[prod.month == "2026-08"].set_index("facility_id")
    assert aug.loc["ABBT0000001", "oil_m3"] == 200.0 and aug.loc["ABBT0000001", "water_m3"] == 100.0
    assert abs(aug.loc["ABBT0000001", "boe"] - 200.0 * M.BBL_PER_M3) < 0.1, "boe in the month"
    assert aug.loc["ABGP0000003", "operator"] == aug.loc["ABBT0000001", "operator"], "one company group"
    assert aug.loc["ABBT0000009", "operator"] != aug.loc["ABBT0000001", "operator"]


def test_flaring_where_nothing_is_produced(industry_data):
    prod = industry_data.production()
    assert "ABGS0000010" not in set(prod.facility_id), "production() keeps producing facilities only"
    only = industry_data.flaring_only()
    aug = only[only.month == "2026-08"].set_index("facility_id")
    assert list(aug.index) == ["ABGS0000010"] and aug.loc["ABGS0000010", "flared_e3m3"] == 50.0
    assert aug.loc["ABGS0000010", "operator"] == prod[prod.operator_ba == "T002"].operator.iloc[0]


def test_each_facilitys_facts(industry_data):
    facts = industry_data.facilities().set_index("facility_id")
    assert facts.loc["ABBT0000001", "label"] == "Pembina Battery 1" and facts.loc["ABBT0000002", "label"] == "ABBT0000002"
    assert facts.loc["ABBT0000001", "asset_type"] == "Crude" and facts.loc["ABGP0000003", "asset_type"] == "Gas"
    assert facts.loc["ABBT0000001", "area"] == "Pembina", "the field most of its wells are in"
    assert facts.loc["ABBT0000002", "area"] == "Twp 50 Rge 1 W5", "no linked well: its township"
    assert facts.loc["ABBT0000001", "location"] == "Twp 50 Rge 1 W5"
    assert facts.loc["ABBT0000001", "wells"] == 2 and facts.loc["ABBT0000002", "wells"] is None


def test_target_codes_link_to_the_target_list(industry_data, monkeypatch):
    from backend.core import targets
    monkeypatch.setattr(targets, "load_target_operators", lambda: [{"name": "Northwind", "ba_code": ""}])
    linked = industry_data.targets_by_code()
    assert linked.get("T001") == "Northwind" and linked.get("T004") == "Northwind", "the whole company group"
    assert "T002" not in linked
