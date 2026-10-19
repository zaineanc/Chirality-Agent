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
    tables = {db.business_associates: pd.DataFrame([_ba("BC00001", "BC"), _ba("A001", "AB")])}
    statuses = {c.name: c.status for c in BCERSource().checks(tables, None)}
    assert statuses["only BC rows in shared tables"] == "fail"
