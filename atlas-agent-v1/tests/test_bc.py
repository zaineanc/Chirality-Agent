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
                        "petrinex_business_associates": ("AB", "SK")}
