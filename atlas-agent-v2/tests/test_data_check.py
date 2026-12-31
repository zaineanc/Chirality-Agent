"""The Exports page's Check group (backend/pipeline/step6_exports/data_check.py, the Montney playbook's week 1): one row
per dataset (pull date, period, rows, join key, wells matched, known problems, licence) and one row per well with what
links to it (completion, frac disclosure, production, water analyses), unmatched wells kept."""
from helpers import put_rows
from sqlalchemy import insert


def _wells(engine):
    from backend import db
    with engine.begin() as conn:
        conn.execute(insert(db.well_infrastructure), [
            {"well_id": "ABWI100010106001W500", "province": "AB", "licence_number": "0000123", "pool_name": "MONTNEY A"},
            {"well_id": "ABWI100020106001W500", "province": "AB", "licence_number": "0000456", "pool_name": "CARDIUM B"},
            {"well_id": "01234-00", "province": "BC", "licence_number": "01234", "pool_name": None},
            {"well_id": "05555-00", "province": "BC", "licence_number": "05555", "pool_name": None}])
        conn.execute(insert(db.bc_well_metrics), [{"wa_num": "01234", "target_formation": "5000"},
                                                  {"wa_num": "05555", "target_formation": "4800"}])
        conn.execute(insert(db.aer_frac_disclosures), [
            {"licence_number": "123", "uwi": "100/01-01-060-01W5/00", "start_date": "2019-04-02", "water_m3": 9000.0}])
        conn.execute(insert(db.bcer_frac_disclosures), [{"wa_num": "1234", "frac_date": "2021-07-01", "water_m3": 50.0}])
        conn.execute(insert(db.bc_water_analyses), [{"wa_num": "01234", "seq": 1, "sample_date": "2022-01-05"}])
        conn.execute(insert(db.bc_completion_events), [{"wa_num": "01234", "seq": 1, "compltn_date": "1196-01-24"},
                                                       {"wa_num": "01234", "seq": 2, "compltn_date": "2019-03-01"}])
        conn.execute(insert(db.loads), [
            {"source": "aer_frac", "unit": "silver", "rows": 1, "loaded_at": "2026-11-23T11:37:00"},
            {"source": "petrinex_volumetric", "unit": "2025-05", "rows": 10, "loaded_at": "2026-10-30T13:42:12"},
            {"source": "petrinex_volumetric", "unit": "2025-06", "rows": 12, "loaded_at": "2026-10-30T13:42:12"}])
        conn.execute(insert(db.quality_checks), [
            {"run_at": "2026-11-23T12:00:00", "source": "bcer", "check_name": "old check", "status": "fail"},
            {"run_at": "2026-11-24T12:00:00", "source": "bcer", "check_name": "wells have a spud date", "status": "warn"},
            {"run_at": "2026-11-24T12:00:00", "source": "bcer", "check_name": "rows", "status": "pass"}])
        conn.execute(insert(db.dead_letters), [
            {"id": "x1", "origin": "pipeline", "origin_key": "aer_frac", "kind": "row", "check_name": "no licence",
             "occurrences": 3, "first_seen": "2026-11-23T11:37:00", "last_seen": "2026-11-23T11:37:00"}])
    put_rows(engine, db.well_production, [
        {"well_id": "ABWI100010106001W500", "month": "2025-05", "province": "AB", "gas_e3m3": 900.0},
        {"well_id": "ABWI100010106001W500", "month": "2025-06", "province": "AB", "gas_e3m3": 850.0}])
    put_rows(engine, db.well_production, [{"well_id": "01234-00", "month": "2025-06", "province": "BC", "gas_e3m3": 5.0}])


def test_well_match_keeps_every_well_and_flags_montney(temp_pipeline):
    from backend.pipeline.step6_exports import data_check as D
    _wells(temp_pipeline)
    wells = D.well_match().set_index(["province", "licence"])
    assert len(wells) == 4, "unmatched wells stay"
    ab = wells.loc[("AB", "0000123")]
    assert bool(ab.montney) and ab.frac_disclosures == 1 and ab.production_months == 2
    assert (ab.first_month, ab.last_month, ab.well_id) == ("2025-05", "2025-06", "ABWI100010106001W500")
    other = wells.loc[("AB", "0000456")]
    assert not bool(other.montney) and other.frac_disclosures == 0 and other.production_months == 0
    assert other.formation == "Cardium"
    bc = wells.loc[("BC", "01234")]
    assert bool(bc.montney) and bc.frac_disclosures == 1 and bc.water_analyses == 1 and bc.production_months == 1
    assert bool(bc.completion), "a BC frac disclosure is a completion record"
    assert not bool(wells.loc[("BC", "05555")].montney)


def test_data_check_one_row_per_dataset(temp_pipeline):
    from backend.pipeline import update_log
    from backend.pipeline.step6_exports import data_check as D
    _wells(temp_pipeline)
    rows = D.data_check().set_index("source")
    assert list(rows.index) == [key for key, _, _ in update_log.SOURCES], "every dataset, in the update's order"
    frac = rows.loc["aer_frac"]
    assert frac.pulled == "2026-11-23T11:37:00" and frac.join_key == "AB licence"
    assert (frac.first_date, frac.last_date, frac.odd_dates) == ("2019-04-02", "2019-04-02", 0)
    detail = rows.loc["bcer_well_detail"]
    assert (detail.first_date, detail.odd_dates) == ("1196-01-24", 1), "a date before 1900 is counted, not dropped"
    assert (frac.wells_matched, frac.wells_matched_pct, frac.montney_wells_matched_pct) == (1, 50.0, 100.0)
    assert frac.open_dead_letters == 3 and "AER" in frac.licence
    volumes = rows.loc["petrinex_volumetric"]
    assert (volumes.first_date, volumes.last_date, volumes.rows) == ("2025-05", "2025-06", 22)
    assert rows.loc["bcer"].checks == "warn: wells have a spud date", "the latest run's warnings and failures only"
    assert rows.loc["ghgrp"].rows == 0, "a dataset never loaded is still listed"


def test_check_exports_registered_and_credited():
    from backend.core import credits
    from backend.pipeline.step6_exports import exports as X
    for key in ("data_check", "well_match"):
        assert X.EXPORTS_BY_KEY[key].group == "Check"
        assert credits.EXPORT_SOURCES[key]
