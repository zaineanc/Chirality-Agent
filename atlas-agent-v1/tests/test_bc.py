"""British Columbia (BCER): the province registry, the BCER source and BC downstream."""


def test_code_province_tells_the_three_apart():
    from backend.provinces import code_province, PROVINCES
    assert [code_province(c) for c in ("0HE9", "00026", "BC00010", "A5D4")] == ["AB", "SK", "BC", "AB"]
    assert list(PROVINCES) == ["AB", "SK", "BC"]


EMPTY_LINKS_COLUMNS = ["published_name", "business_number", "ba_code", "method"]


def _ba(code, province):
    return {"ba_code": code, "province": province, "legal_name": f"CO {code}", "corporate_status": "ACTIVE",
            "status_date": None, "amalgamated_into": None, "amalgamated_into_name": None, "amalgamation_recorded": None}


def _provinces_stored(engine):
    from sqlalchemy import select, func
    from backend import db
    with engine.connect() as conn:
        rows = conn.execute(select(db.business_associates.c.province, func.count())
                            .group_by(db.business_associates.c.province)).all()
    return {province: n for province, n in rows}


def test_scoped_replace_keeps_other_provinces(temp_pipeline):
    import pandas as pd
    from backend import db
    from backend.pipeline import silver
    links = pd.DataFrame(columns=EMPTY_LINKS_COLUMNS)
    silver.replace("petrinex_business_associates", {db.business_associates: pd.DataFrame([_ba("A001", "AB")])},
                   links, "f1", provinces=("AB", "SK"))
    silver.replace("bcer_business_associates", {db.business_associates: pd.DataFrame([_ba("BC1", "BC"), _ba("BC2", "BC")])},
                   links, "f2", provinces=("BC",))
    assert _provinces_stored(temp_pipeline) == {"AB": 1, "BC": 2}
    # the Petrinex source runs again with a changed list: only its own provinces are replaced
    silver.replace("petrinex_business_associates", {db.business_associates: pd.DataFrame([_ba("A002", "AB")])},
                   links, "f3", provinces=("AB", "SK"))
    assert _provinces_stored(temp_pipeline) == {"AB": 1, "BC": 2}


def test_unscoped_replace_still_replaces_the_whole_table(temp_pipeline):
    import pandas as pd
    from backend import db
    from backend.pipeline import silver
    links = pd.DataFrame(columns=EMPTY_LINKS_COLUMNS)
    silver.replace("s", {db.business_associates: pd.DataFrame([_ba("A001", "AB"), _ba("BC1", "BC")])}, links, "f1")
    silver.replace("s", {db.business_associates: pd.DataFrame([_ba("A002", "AB")])}, links, "f2")
    assert _provinces_stored(temp_pipeline) == {"AB": 1}


def test_scoped_replace_refuses_a_changed_table(temp_pipeline):
    import pandas as pd
    import pytest
    from sqlalchemy import text
    from backend import db
    from backend.pipeline import silver
    with temp_pipeline.begin() as conn:
        conn.execute(text("ALTER TABLE business_associates ADD COLUMN old_extra VARCHAR(5)"))
        conn.execute(text("INSERT INTO business_associates (ba_code, province) VALUES ('BC1', 'BC')"))
    with pytest.raises(ValueError, match="rebuild every source"):
        silver.replace("petrinex_business_associates", {db.business_associates: pd.DataFrame([_ba("A001", "AB")])},
                       pd.DataFrame(columns=EMPTY_LINKS_COLUMNS), "f1", provinces=("AB", "SK"))
    assert _provinces_stored(temp_pipeline) == {"BC": 1}   # nothing dropped, nothing written


def test_only_the_shared_table_writers_declare_provinces():
    from backend.pipeline.sources import SOURCES
    declared = {s.key: s.provinces for s in SOURCES if s.provinces}
    assert declared == {"petrinex_well_infrastructure": ("AB", "SK"), "petrinex_operator_history": ("AB", "SK"),
                        "petrinex_business_associates": ("AB", "SK"), "bcer": ("BC",)}


def _fake_bcer(monkeypatch, drill):
    """BCERSource serving tiny files instead of downloading; the operator minimum is lowered for them."""
    from helpers import _bcer_prod_zip, _bcer_facindex
    from backend.pipeline.sources import bcer
    monkeypatch.setattr(bcer, "MIN_OPERATORS", 1)
    monkeypatch.setattr(bcer, "MIN_WELLS", 0)
    files = {"prod_csv.zip": _bcer_prod_zip(), "drill_csv.zip": drill, "facindex.csv": _bcer_facindex()}
    monkeypatch.setattr(bcer.BCERSource, "fetch", lambda self, previous: {n: (bcer.FILES[n], c) for n, c in files.items()})


def test_bcer_operators_become_business_associates(temp_pipeline, monkeypatch):
    import pandas as pd
    from backend import db
    from backend.pipeline import runner, silver
    from helpers import _bcer_drill_zip
    ab = {db.business_associates: pd.DataFrame([_ba("A001", "AB"), _ba("10001", "SK")])}
    silver.replace("petrinex_business_associates", ab, pd.DataFrame(columns=EMPTY_LINKS_COLUMNS), "f1", provinces=("AB", "SK"))
    _fake_bcer(monkeypatch, _bcer_drill_zip())
    assert runner.run_pipeline_sources(["bcer"]) == []
    ba = pd.read_sql(db.business_associates.select(), temp_pipeline)
    assert ba[ba.province == "BC"].set_index("ba_code").legal_name.to_dict() == {
        "BC00000": "No Operator or Non-Active Operator", "BC00010": "Northwind Resources Ltd.",
        "BC00011": "Prairie – Peace Energy Inc."}
    assert _provinces_stored(temp_pipeline) == {"AB": 1, "SK": 1, "BC": 3}


def test_bcer_member_without_title_line_fails_quality_and_keeps_old_rows(temp_pipeline, monkeypatch):
    from backend.pipeline import runner
    from helpers import _bcer_drill_zip
    _fake_bcer(monkeypatch, _bcer_drill_zip())
    assert runner.run_pipeline_sources(["bcer"]) == []
    # the clients member lost its title line: the header is read as data and its columns are missing
    _fake_bcer(monkeypatch, _bcer_drill_zip(clients_title=None))
    assert runner.run_pipeline_sources(["bcer"]) == ["bcer"]
    assert _provinces_stored(temp_pipeline) == {"BC": 3}, "the previous BC rows are kept"


def test_bcer_codes_and_scoped_check():
    import pandas as pd
    from backend import db
    from backend.pipeline.sources.bcer import BCERSource, bc_code
    assert [bc_code(c) for c in ("00010", "10", " 123 ")] == ["BC00010", "BC00010", "BC00123"]
    wells = pd.DataFrame({"well_id": ["BCWI00001000"], "province": "BC", "licensee_ba": "BC00001"})
    tables = {db.business_associates: pd.DataFrame([_ba("BC00001", "BC"), _ba("A001", "AB")]), db.well_infrastructure: wells}
    statuses = {c.name: c.status for c in BCERSource().checks(tables, None)}
    assert statuses["only BC rows in shared tables"] == "fail"


def _bc_wells_zip():
    """Three BC wells for Northwind (BC00010): 1 an active HZ gas producer drilled twice (the 2nd event spudded
    2025-03-04), 2 a suspended producer, 3 abandoned with no drilling event."""
    from helpers import _bcer_drill_zip
    status = lambda wa, mode, fluid, ops, eff, term=" ": (wa, mode, fluid, ops, eff, term)
    return _bcer_drill_zip(
        wells=[("", "NORTHWIND HZ 1-2", "00001", "", "", "N", "00010", "X"), ("", "NORTHWIND 3-4", "00002", "", "", "N", "00010", "X"),
               ("", "NORTHWIND 5-6", "00003", "", "", "N", "00010", "X")],
        w_status=[status("00001", "DRIL", "UND", "UND", "20240101", "20240601"), status("00001", "ACT", "GAS", "PROD", "20240601"),
                  status("00002", "SUSP", "GAS", "PROD", "20200101"), status("00003", "ABAN", "UND", "UND", "20150101")],
        drill_ev=[("u1", "00001", "00", "20190101"), ("u2", "00001", "01", "20250304"), ("u3", "00002", "00", "20100101")],
        compl_ev=[("u2", "0050", "4100", "A", "00001", "01", "00")],
        area=[("0050", "ADSETT")])


def test_bc_wells_counted_like_alberta(temp_pipeline, monkeypatch):
    import pandas as pd
    from datetime import date
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline import runner
    from backend.pipeline.gold import operator_summary as S
    from backend.pipeline.sources import bcer
    _fake_bcer(monkeypatch, _bc_wells_zip())
    assert runner.run_pipeline_sources(["bcer"]) == []
    w = pd.read_sql(db.well_infrastructure.select(), temp_pipeline).set_index("well_id")
    assert set(w.index) == {"BCWI00001000", "BCWI00001010", "BCWI00002000", "BCWI00003000"}, "one row per well x drilling event"
    assert w.loc["BCWI00001010", ["licence_number", "licensee_ba", "field_name", "status_mode", "status_fluid", "status_type",
                                  "status_date", "spud_date", "drill_direction"]].tolist() == [
        "00001", "BC00010", "ADSETT", "ACT", "GAS", "PROD", "2024-06-01", "2025-03-04", "HORIZONTAL"]
    assert pd.isna(w.loc["BCWI00001000"].status_mode) and w.loc["BCWI00001000"].spud_date == "2019-01-01", "status on the latest event only"
    assert pd.isna(w.loc["BCWI00003000"].spud_date) and pd.isna(w.loc["BCWI00003000"].drill_direction)
    with temp_pipeline.begin() as conn:  # a BC reporter (so it gets a summary row) and the load the well columns wait for
        conn.execute(insert(db.volumes), [{"production_month": "2026-08", "operator_ba_id": "BC00010", "operator_name": "NORTHWIND",
                                           "activity_id": "PROD", "product_id": "GAS", "volume": 1.0, "province": "BC"}])
        conn.execute(insert(db.loads), [{"source": "petrinex_well_infrastructure", "unit": "silver", "loaded_at": "2026-10-19T00:00:00",
                                         "rows": 1, "fingerprint": "x"}])
    s = S.compute_summary(date(2025, 12, 1)).set_index("ba_code").loc["BC00010"]
    assert (s.wells_producing, s.wells_suspended, s.wells_abandoned) == (1, 1, 1)
    assert s.wells_spudded_12m == 1 and s.wells_horizontal_spudded_12m == 1
