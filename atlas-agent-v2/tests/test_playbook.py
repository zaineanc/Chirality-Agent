"""The Playbook page (app/pages/playbook.py): how far the loaded public data goes for each use case of the Montney
playbook, for any formation, and the gaps the data shows. Made-up data only."""
import pytest
from sqlalchemy import insert


def put(conn, table, rows):
    """Rows with different columns, one insert each."""
    for row in rows:
        conn.execute(insert(table), [row])


@pytest.fixture
def loaded(temp_pipeline, monkeypatch):
    from backend import db
    from backend.app.pages import map_data
    monkeypatch.setattr(map_data, "get_engine", lambda: temp_pipeline)
    with temp_pipeline.begin() as conn:
        put(conn, db.bc_codes, [{"table_id": "FORT", "code": "5000", "description": "MONTNEY"},
                                {"table_id": "FORT", "code": "4800", "description": "DOIG"}])
        put(conn, db.bc_well_metrics, [
            {"wa_num": "100", "horizontal": 1, "target_formation": "5000", "frac_stages": 40, "treated_m": 2500.0,
             "gas_12": 9000.0, "water_12": 800.0},
            {"wa_num": "101", "horizontal": 1, "target_formation": "5000", "frac_stages": 30, "treated_m": None,
             "gas_12": 7000.0, "water_12": 600.0},
            {"wa_num": "102", "horizontal": 1, "target_formation": "5000", "frac_stages": 20, "treated_m": 1800.0},
            {"wa_num": "200", "horizontal": 1, "target_formation": "4800", "frac_stages": 10, "treated_m": 900.0}])
        put(conn, db.frac_water, [
            {"province": "BC", "source_id": "b|1", "licence": "100", "date": "2025-01-01", "kind": "fresh",
             "water_m3": 20000.0},
            {"province": "BC", "source_id": "b|2", "licence": "200", "date": "2025-01-01", "kind": "saline",
             "water_m3": 5000.0},
            {"province": "AB", "source_id": "a|1", "licence": "0000001", "date": "2025-02-01", "kind": "fresh_surface",
             "water_m3": 3000.0},
            {"province": "AB", "source_id": "a|2", "licence": "0000002", "date": "2025-03-01", "kind": "reused",
             "water_m3": 1000.0}])
        put(conn, db.bc_water_analyses, [
            {"wa_num": "100", "seq": 1, "formtn_code": "5000", "sample_date": "2019-05-01", "ba_contnt_mg_l": 4.0},
            {"wa_num": "100", "seq": 2, "formtn_code": "5000", "sample_date": "2021-07-01", "ba_contnt_mg_l": 6.0},
            {"wa_num": "100", "seq": 3, "formtn_code": "5000", "sample_date": "2021-07-01"},
            {"wa_num": "101", "seq": 1, "formtn_code": "5000", "sample_date": "1998-02-01"},
            {"wa_num": "200", "seq": 1, "formtn_code": "4800", "sample_date": "2010-01-01"}])
    return temp_pipeline


def figures(out, case):
    """A use case's figures as {key: value}."""
    found = next(c for c in out["cases"] if c["key"] == case)
    return {f["key"]: f["value"] for f in found["figures"]}


def test_formations_are_listed_with_their_wells_largest_first(loaded):
    from backend.app.pages.playbook import coverage
    out = coverage("5000")
    assert out["formations"] == [["5000", "Montney", 3], ["4800", "Doig", 1]]
    assert out["formation"] == "5000"


def test_production_coverage_counts_the_formations_wells_and_what_each_carries(loaded):
    from backend.app.pages.playbook import coverage
    bc = figures(coverage("5000"), "production")
    assert (bc["wells"], bc["stages"], bc["treated"], bc["first12"], bc["water"]) == (3, 3, 2, 2, 1)


def test_chemistry_and_repeat_samples_count_the_formations_analyses(loaded):
    from backend.app.pages.playbook import coverage
    out = coverage("5000")
    chem = figures(out, "chemistry")
    assert (chem["samples"], chem["wells"], chem["first"], chem["last"], chem["barium"]) == (4, 2, "1998", "2021", 2)
    change = figures(out, "change")
    assert (change["twice"], change["thrice"]) == (1, 0), "well 100: two dates (two samples on one day count once)"


def test_alberta_has_no_formation_so_it_is_a_gap_and_its_water_is_counted_for_every_formation(loaded):
    from backend.app.pages.playbook import coverage
    out = coverage("5000")
    gaps = {g["key"]: g for g in out["gaps"]}
    assert gaps["ab_formation"]["count"] == 2, "Alberta frac wells, none with a formation"
    assert gaps["treated"]["count"] == 1 and gaps["first12"]["count"] == 1
    assert gaps["analyses"]["count"] == 1, "well 102 has no water analysis"
    water = figures(out, "water")
    assert (water["bc_wells"], water["ab_wells"], water["ab_reused"]) == (1, 2, 1)


def test_a_province_keeps_only_its_own_figures_and_gaps(loaded):
    from backend.app.pages.playbook import coverage
    ab = coverage("5000", "AB")
    assert [c["key"] for c in ab["cases"]] == ["water"], "Alberta: no formation, no BC analyses"
    assert [g["key"] for g in ab["gaps"]] == ["ab_formation"]
    bc = coverage("5000", "BC")
    assert "ab_formation" not in {g["key"] for g in bc["gaps"]}


def test_an_unknown_formation_falls_back_to_the_largest(loaded):
    from backend.app.pages.playbook import coverage
    assert coverage("9999")["formation"] == "5000"


def test_the_playbook_route_serves_the_page(loaded):
    from fastapi.testclient import TestClient
    from backend.app import server
    data = TestClient(server.app).get("/playbook?formation=4800&province=BC").json()
    assert data["formation"] == "4800" and data["province"] == "BC"
