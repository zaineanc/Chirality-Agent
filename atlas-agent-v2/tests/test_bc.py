"""British Columbia (BCER): the province registry, the BCER source and BC downstream."""


def test_code_province_tells_the_three_apart():
    from backend.core.provinces import code_province, PROVINCES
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
    from backend.pipeline.common import silver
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
    from backend.pipeline.common import silver
    links = pd.DataFrame(columns=EMPTY_LINKS_COLUMNS)
    silver.replace("s", {db.business_associates: pd.DataFrame([_ba("A001", "AB"), _ba("BC1", "BC")])}, links, "f1")
    silver.replace("s", {db.business_associates: pd.DataFrame([_ba("A002", "AB")])}, links, "f2")
    assert _provinces_stored(temp_pipeline) == {"AB": 1}


def test_scoped_replace_refuses_a_changed_table(temp_pipeline):
    import pandas as pd
    import pytest
    from sqlalchemy import text
    from backend import db
    from backend.pipeline.common import silver
    with temp_pipeline.begin() as conn:
        conn.execute(text("ALTER TABLE business_associates ADD COLUMN old_extra VARCHAR(5)"))
        conn.execute(text("INSERT INTO business_associates (ba_code, province) VALUES ('BC1', 'BC')"))
        conn.execute(text("INSERT INTO business_associates (ba_code, province) VALUES ('A009', 'AB')"))
    with pytest.raises(ValueError, match="rebuild every source"):
        silver.replace("petrinex_business_associates", {db.business_associates: pd.DataFrame([_ba("A001", "AB")])},
                       pd.DataFrame(columns=EMPTY_LINKS_COLUMNS), "f1", provinces=("AB", "SK"))
    # the scoped DELETE of the AB row rolled back with the failed load: nothing dropped, nothing written
    assert _provinces_stored(temp_pipeline) == {"AB": 1, "BC": 1}


def test_only_the_shared_table_writers_declare_provinces():
    from backend.pipeline.step1_sources import SOURCES
    declared = {s.key: s.provinces for s in SOURCES if s.provinces}
    assert declared == {"petrinex_well_infrastructure": ("AB", "SK"), "petrinex_operator_history": ("AB", "SK"),
                        "petrinex_business_associates": ("AB", "SK"), "bcer": ("BC",),
                        "ab_land_sales": ("AB",), "sk_land_sales": ("SK",),
                        "bc_land_sales": ("BC",),  # land_sale_parcels, one province each
                        "ab_rights": ("AB",), "sk_rights": ("SK",), "bc_rights": ("BC",),  # mineral_rights
                        "aer_frac": ("AB",), "bcer_frac": ("BC",)}  # frac_chemicals, one province each


def _fake_bcer(monkeypatch, drill, prod=None, facindex=None):
    """BCERSource serving tiny files instead of downloading; the operator minimum is lowered for them."""
    from helpers import _bcer_prod_zip, _bcer_facindex
    from backend.pipeline.step1_sources import bcer
    monkeypatch.setattr(bcer, "MIN_OPERATORS", 1)
    monkeypatch.setattr(bcer, "MIN_WELLS", 0)
    monkeypatch.setattr(bcer, "MIN_PROD_ROWS", 0)
    monkeypatch.setattr(bcer, "MIN_FACILITY_PERIODS", 0)
    monkeypatch.setattr(bcer, "MIN_PLACED_SHARE", 0)
    monkeypatch.setattr(bcer, "MIN_METRIC_WELLS", 0)
    monkeypatch.setattr(bcer, "MIN_CASINGS", 0)
    prod = prod or _bcer_prod_zip(new=[("00001", "00", _recent_month(), "1", "1", "1", "1", "30")])  # one current row
    files = {"prod_csv.zip": prod, "drill_csv.zip": drill, "facindex.csv": facindex or _bcer_facindex()}
    monkeypatch.setattr(bcer.BCERSource, "fetch", lambda self, previous: {n: (bcer.FILES[n], c) for n, c in files.items()})


def test_bcer_operators_become_business_associates(temp_pipeline, monkeypatch):
    import pandas as pd
    from backend import db
    from backend.pipeline.common import runner, silver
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
    from backend.pipeline.common import runner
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
    from backend.pipeline.step1_sources.bcer import BCERSource, bc_code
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
    from backend.pipeline.common import runner
    from backend.pipeline.step4_summaries import operator_summary as S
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


def _recent_month():
    """Last month as YYYYMM, so the "data is current" check holds whenever the tests run."""
    from datetime import date
    today = date.today()
    return f"{today.year - (today.month == 1)}{(today.month - 2) % 12 + 1:02d}"


def _bc_production(monkeypatch):
    """Production for _bc_wells_zip's wells: two completion events of well 1 and one of well 2 in the latest month, a
    well with no wells.csv row (09999), and two rows before 2022 or at its edge (202112 left out, 202201 kept)."""
    from helpers import _bcer_prod_zip
    m = _recent_month()
    old = [("00001", "00", "202112", "50", "5", "1", "0", "31"), ("00001", "00", "202201", "40", "4", "1", "0", "31")]
    new = [("00001", "00", m, "100", "10", "5", "1", "30"), ("00001", "01", m, "200", "20", "6", "2", "30"),
           ("00002", "00", m, "30", "", "0", "0", "30"), ("09999", "00", m, "7", "0.5", "0", "0", "30")]
    _fake_bcer(monkeypatch, _bc_wells_zip(), prod=_bcer_prod_zip(old, new))
    return m[:4] + "-" + m[4:]


def test_bc_production_sums_to_volumes_by_current_operator(temp_pipeline, monkeypatch):
    import pandas as pd
    from backend import db
    from backend.pipeline.common import runner
    month = _bc_production(monkeypatch)
    assert runner.run_pipeline_sources(["bcer"]) == []
    v = pd.read_sql(db.volumes.select(), temp_pipeline)
    v = v[v.province == "BC"]   # the fixture's two Petrinex rows stay (see the next test)
    assert set(v.activity_id) == {"PROD"}
    now = v[v.production_month == month]
    assert now.query("operator_ba_id == 'BC00010' and product_id == 'GAS'").volume.sum() == 330.0   # wells 1 and 2, all events
    assert now.query("operator_ba_id == 'BC00010' and product_id == 'OIL'").volume.sum() == 30.0
    assert now.query("operator_ba_id == 'BC00010' and product_id == 'COND'").volume.sum() == 3.0
    assert now.query("operator_ba_id == 'BC00010' and product_id == 'WATER'").volume.sum() == 11.0
    assert set(now[now.operator_ba_id == "BC00010"].operator_name) == {"Northwind Resources Ltd."}
    prod = pd.read_sql(db.bc_well_production.select(), temp_pipeline)
    assert v[v.product_id == "GAS"].volume.sum() == prod.gas_e3m3.sum(), "nothing dropped"
    orphan = now.query("product_id == 'GAS' and volume == 7.0")
    assert orphan.operator_ba_id.tolist() == ["BC00000"], "a well with no operator is credited to BC00000"


def test_bc_production_before_2022_is_left_out(temp_pipeline, monkeypatch):
    import pandas as pd
    from backend import db
    from backend.pipeline.common import runner
    _bc_production(monkeypatch)
    assert runner.run_pipeline_sources(["bcer"]) == []
    prod = pd.read_sql(db.bc_well_production.select(), temp_pipeline)
    assert prod.month.min() == "2022-01" and len(prod) == 5
    row = prod[(prod.wa_num == "00001") & (prod.event == "01")].iloc[0]
    assert (row.gas_e3m3, row.oil_m3, row.cond_m3, row.water_m3, row.days, row.operator_ba) == (200.0, 20.0, 2.0, 6.0, 30.0, "BC00010")
    assert row.uwi == "100010101" and row.area_code == "2000" and row.formation_code == "4535" and row.pool_seq == "A"


def test_bc_production_keeps_petrinex_rows(temp_pipeline, monkeypatch):
    from sqlalchemy import insert, select, func
    from backend import db
    from backend.pipeline.common import runner
    ab = [{"production_month": "2026-08", "operator_ba_id": "A001", "operator_name": "X", "activity_id": "PROD",
           "product_id": "GAS", "volume": 5.0, "province": p} for p in ("AB", "SK")]
    with temp_pipeline.begin() as conn:
        conn.execute(insert(db.volumes), ab)
    _bc_production(monkeypatch)
    assert runner.run_pipeline_sources(["bcer"]) == []
    with temp_pipeline.connect() as conn:
        rows = dict(conn.execute(select(db.volumes.c.province, func.count()).group_by(db.volumes.c.province)).all())
    assert rows["AB"] == 3 and rows["SK"] == 1   # AB: the fixture's 2 plus ours


def test_bc_production_checks(monkeypatch):
    from datetime import date
    import pandas as pd
    from backend import db
    from backend.pipeline.step1_sources import bcer
    monkeypatch.setattr(bcer, "MIN_PROD_ROWS", 2)
    prod = pd.DataFrame({"wa_num": ["1", "2"], "event": "00", "month": ["2026-05", "2026-06"], "gas_e3m3": [1.0, 2.0], "operator_ba": ["BC00010", "BC00000"]})
    vol = pd.DataFrame({"activity_id": "PROD", "product_id": ["GAS", "GAS"], "volume": [1.0, 2.0], "province": "BC"})
    tables = {db.business_associates: pd.DataFrame(columns=["province"]), db.well_infrastructure: pd.DataFrame(columns=["province"]),
              db.bc_well_production: prod, db.volumes: vol}
    status = lambda today: {c.name: c.status for c in bcer.BCERSource().production_checks(tables, today=today)}
    ok = status(date(2026, 8, 15))
    assert ok["BC production current"] == "pass" and ok["BC production gas equals volumes"] == "pass"
    assert ok["BC production rows"] == "pass"
    assert ok["BC production without an operator"] == "warn"
    assert status(date(2026, 11, 15))["BC production current"] == "fail"
    tables[db.volumes] = vol.assign(volume=[1.0, 2.5])
    assert status(date(2026, 8, 15))["BC production gas equals volumes"] == "fail"


def _bc_flaring(engine, monkeypatch, receipts):
    """Facility 1: Northwind (BC00010) from 2022-01 until 2022-07, then Prairie (BC00011); facility 2 has no operator
    period. Runs the BCER source with `receipts` = (facility, period, flared, vented, fuel) rows; returns BC volumes."""
    import pandas as pd
    from backend import db
    from backend.pipeline.common import runner
    from helpers import _bcer_drill_zip
    drill = _bcer_drill_zip(f_operator=[("00000001", "00010", "202201", "202207"), ("00000001", "00011", "202207", "")],
                            f_receipt=receipts)
    _fake_bcer(monkeypatch, drill)
    assert runner.run_pipeline_sources(["bcer"]) == []
    v = pd.read_sql(db.volumes.select(), engine)
    return v[(v.province == "BC") & (v.activity_id != "PROD")]  # the default files carry one production row


def test_bc_flaring_goes_to_the_facility_operator_of_the_month(temp_pipeline, monkeypatch):
    v = _bc_flaring(temp_pipeline, monkeypatch, [("00000001", "202112", "9", "9", "9"), ("00000001", "202203", "5", "1", "9"),
                                  ("00000001", "202207", "7", "0", "9")])
    rows = sorted(v[["production_month", "operator_ba_id", "activity_id", "product_id", "volume"]].itertuples(index=False, name=None))
    assert rows == [("2022-03", "BC00010", "FLARE", "GAS", 5.0), ("2022-03", "BC00010", "VENT", "GAS", 1.0),
                    ("2022-07", "BC00011", "FLARE", "GAS", 7.0)], "no fuel, nothing before 2022, the new operator from its first month"
    assert set(v.operator_name) == {"Northwind Resources Ltd.", "Prairie – Peace Energy Inc."}


def test_bc_flaring_without_an_operator_period_goes_to_no_operator(temp_pipeline, monkeypatch):
    from backend import db
    from backend.pipeline.step1_sources import bcer
    v = _bc_flaring(temp_pipeline, monkeypatch, [("00000002", "202203", "4", "0", "0")])
    assert v[["operator_ba_id", "activity_id", "volume"]].values.tolist() == [["BC00000", "FLARE", 4.0]]
    checks = {c.name: c for c in bcer.BCERSource().flaring_checks({db.volumes: v})}
    assert checks["BC flaring without an operator"].status == "warn"
    assert checks["BC flaring without an operator"].value == "4.0 10³m³"


def test_bc_flaring_and_injection_stop_at_the_latest_production_month(temp_pipeline, monkeypatch):
    """The drilling zip is published weekly, production monthly: a flaring or injection month after production's latest
    month would show BC with no production that month, so it waits for the production file."""
    import pandas as pd
    from backend import db
    from backend.pipeline.common import runner
    from helpers import _bcer_drill_zip
    m = _recent_month()  # the default production file's only month
    nxt = f"{int(m[:4]) + int(m[4:]) // 12}{int(m[4:]) % 12 + 1:02d}"
    drill = _bcer_drill_zip(f_operator=[("00000001", "00010", "202201", "")],
                            wells=[("", "NW 1", "00001", "", "", "N", "00010", "X")],
                            f_receipt=[("00000001", m, "5", "0", "0"), ("00000001", nxt, "7", "0", "0")],
                            wtr_inj=[("00001", "00", m, "2000", "4535", "A", "100", "03"),
                                     ("00001", "00", nxt, "2000", "4535", "A", "200", "03")])
    _fake_bcer(monkeypatch, drill)
    assert runner.run_pipeline_sources(["bcer"]) == []
    v = pd.read_sql(db.volumes.select(), temp_pipeline)
    v = v[(v.province == "BC") & (v.activity_id != "PROD")]
    later = nxt[:4] + "-" + nxt[4:]
    assert later not in set(v.production_month) and set(v.activity_id) == {"FLARE", "INJ"}
    inj = pd.read_sql(db.bc_well_injection.select(), temp_pipeline)
    assert later not in set(inj.month)


def test_bc_flaring_check_counts_gas_only(monkeypatch):
    """INJ WATER (m³) credited to BC00000 must not be added to the flared-gas (10³m³) warning."""
    import pandas as pd
    from backend import db
    from backend.pipeline.step1_sources import bcer
    v = pd.DataFrame({"activity_id": ["FLARE", "INJ"], "product_id": ["GAS", "WATER"], "operator_ba_id": "BC00000",
                      "volume": [4.0, 500.0], "province": "BC"})
    check = {c.name: c for c in bcer.BCERSource().flaring_checks({db.volumes: v})}["BC flaring without an operator"]
    assert check.value == "4.0 10³m³"


def test_bc_flaring_rows_keep_the_gas_check_passing(monkeypatch):
    from datetime import date
    import pandas as pd
    from backend import db
    from backend.pipeline.step1_sources import bcer
    monkeypatch.setattr(bcer, "MIN_PROD_ROWS", 1)
    prod = pd.DataFrame({"wa_num": ["1"], "event": "00", "month": ["2026-06"], "gas_e3m3": [2.0], "operator_ba": ["BC00010"]})
    vol = pd.DataFrame({"activity_id": ["PROD", "FLARE"], "product_id": ["GAS", "GAS"], "volume": [2.0, 3.0], "province": "BC"})
    checks = {c.name: c.status for c in bcer.BCERSource().production_checks({db.bc_well_production: prod, db.volumes: vol},
                                                                           today=date(2026, 8, 1))}
    assert checks["BC production gas equals volumes"] == "pass"


def _bc_injection(engine, monkeypatch):
    """Northwind's well 00001 injects 100 m³ of water under a PMWF scheme and disposes of 40 m³ in 2025-01; well 00002
    injects 50 10³m³ of gas outside any listed scheme. Returns (bc_well_injection, BC INJ volumes, bc_codes)."""
    import pandas as pd
    from backend import db
    from backend.pipeline.common import runner
    from helpers import _bcer_drill_zip
    drill = _bcer_drill_zip(
        wells=[("", "NW 1", "00001", "", "", "N", "00010", "X"), ("", "NW 2", "00002", "", "", "N", "00010", "X")],
        wtr_inj=[("00001", "00", "202501", "2000", "4535", "A", "100", "03"), ("00001", "00", "202112", "2000", "4535", "A", "9", "03")],
        gas_inj=[("00002", "00", "202501", "2000", "5000", "B", "50", "07")],
        disposal=[("00001", "00", "2025", "01", "40", ""), ("00001", "00", "2025", "02", "", "")],
        projects=[("2000", "4535", "A", "03", "NW PROJECT", "PMWF")],
        codes=[("FORT", "5000", "MONTNEY"), ("PROJ", "PMWF", "PRESSURE MAINT. - WATER INJ")])
    _fake_bcer(monkeypatch, drill)
    assert runner.run_pipeline_sources(["bcer"]) == []
    inj = pd.read_sql(db.bc_well_injection.select(), engine)
    v = pd.read_sql(db.volumes.select(), engine)
    return inj, v[(v.province == "BC") & (v.activity_id == "INJ")], pd.read_sql(db.bc_codes.select(), engine)


def test_bc_injection_and_disposal_both_count(temp_pipeline, monkeypatch):
    inj, v, _ = _bc_injection(temp_pipeline, monkeypatch)
    rows = sorted(inj[["wa_num", "month", "kind", "volume", "operator_ba"]].itertuples(index=False, name=None))
    assert rows == [("00001", "2025-01", "water_disposal", 40.0, "BC00010"), ("00001", "2025-01", "water_injection", 100.0, "BC00010"),
                    ("00002", "2025-01", "gas_injection", 50.0, "BC00010")], "before 2022 and empty months left out"
    assert v[["production_month", "operator_ba_id", "product_id", "volume"]].values.tolist() == [["2025-01", "BC00010", "WATER", 140.0]]


def test_bc_injection_scheme_type_from_projects(temp_pipeline, monkeypatch):
    inj, _, _ = _bc_injection(temp_pipeline, monkeypatch)
    by_kind = inj.set_index("kind")
    assert by_kind.loc["water_injection", "project_type"] == "PMWF" and by_kind.loc["water_injection", "formation_code"] == "4535"
    assert inj[inj.kind != "water_injection"].project_type.isna().all(), "no matching project, and disposal has none"


def test_bc_codes_loaded(temp_pipeline, monkeypatch):
    _, _, codes = _bc_injection(temp_pipeline, monkeypatch)
    assert codes.set_index(["table_id", "code"]).description.to_dict() == {
        ("FORT", "5000"): "MONTNEY", ("PROJ", "PMWF"): "PRESSURE MAINT. - WATER INJ"}


def test_bcer_member_with_an_undecodable_byte_still_reads():
    """compl_wo.csv holds byte 0x9d, which cp1252 can't decode: the member still reads, that byte replaced."""
    import io
    import zipfile
    from backend.pipeline.step1_sources.bcer import read_member
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("compl_wo.csv", b'"COMPL_WO FILE"\n"Wa_num","Compltn_summry"\n"00001","frac \x9d stage"\n')
    df = read_member(out.getvalue(), "compl_wo.csv")
    assert df.Wa_num.tolist() == ["00001"] and df.Compltn_summry.iloc[0].startswith("frac ")


def test_bc_completions_loaded_from_2022(temp_pipeline, monkeypatch):
    import pandas as pd
    from backend import db
    from backend.pipeline.common import runner
    from helpers import _bcer_drill_zip
    drill = _bcer_drill_zip(wells=[("", "NW 1", "00001", "", "", "N", "00010", "X")],
                            compl_wo=[("00001", "00", "20250310", "FRAC", "5000", "000000001"),
                                      ("00001", "00", "20250311", "PERF", "5000", "000000002"),
                                      ("00001", "00", "20211201", "FRAC", "5000", "000000003")])
    _fake_bcer(monkeypatch, drill)
    assert runner.run_pipeline_sources(["bcer"]) == []
    c = pd.read_sql(db.bc_completions.select(), temp_pipeline).sort_values("work_key")
    assert c[["work_key", "wa_num", "event", "date", "activity", "formation_code", "operator_ba"]].values.tolist() == [
        ["000000001", "00001", "00", "2025-03-10", "FRAC", "5000", "BC00010"],
        ["000000002", "00001", "00", "2025-03-11", "PERF", "5000", "BC00010"]], "2021 left out"


def _bc_facilities():
    """Facility 1: BC00010 until 2011-01, then BC00011 (current); facility 2 has no facindex row (name from
    facilities.csv); facility 3 stays with BC00010."""
    from helpers import _bcer_drill_zip, _bcer_facindex
    drill = _bcer_drill_zip(
        f_operator=[("00000001", "00011", "201101", ""), ("00000001", "00010", "200004", "201101"),
                    ("00000002", "00010", "201201", ""), ("00000003", "00010", "201301", "")],
        facilities=[("00000002", "FALLBACK NAME", "B")])
    return drill, _bcer_facindex([("00000001", "NORTH BATTERY", "Battery Site"), ("00000003", "X" * 80, "Gas Plant")])


def test_bc_facility_moves_reach_transfers(temp_pipeline, monkeypatch):
    import pandas as pd
    from backend import db
    from backend.pipeline.common import runner
    from backend.pipeline.step4_summaries import transfers
    drill, facindex = _bc_facilities()
    _fake_bcer(monkeypatch, drill, facindex=facindex)
    assert runner.run_pipeline_sources(["bcer"]) == []
    h = pd.read_sql(db.facility_operator_history.select(), temp_pipeline)
    h = h[h.province == "BC"].set_index(["facility_id", "start_month"])
    assert len(h) == 4
    one = h.loc[("BC00000001", "2011-01")]
    assert (one.operator_ba, one.operator_name) == ("BC00011", "Prairie – Peace Energy Inc.") and pd.isna(one.end_month)
    assert h.loc[("BC00000001", "2000-04")].end_month == "2011-01"
    assert (one.facility_name, one.facility_subtype_desc) == ("NORTH BATTERY", "Battery Site")
    assert pd.isna(one.facility_type) and pd.isna(one.facility_subtype)
    assert h.loc[("BC00000002", "2012-01")].facility_name == "FALLBACK NAME"
    assert len(h.loc[("BC00000003", "2013-01")].facility_name) == 60 and h.loc[("BC00000003", "2013-01")].facility_subtype_desc == "Gas Plant"
    monkeypatch.setattr(transfers, "get_engine", lambda: temp_pipeline)
    moves = transfers.compute_transfers()
    assert moves.query("from_ba == 'BC00010' and to_ba == 'BC00011'").facilities.iloc[0] == 1


def test_bc_facility_operator_name_falls_back_to_facindex(temp_pipeline, monkeypatch):
    import pandas as pd
    from backend import db
    from backend.pipeline.common import runner
    from backend.pipeline.step1_sources import bcer
    from helpers import _bcer_drill_zip, _bcer_csv
    drill = _bcer_drill_zip(f_operator=[("00000001", "00099", "201001", "201501"), ("00000001", "00098", "201501", ""),
                                        ("00000002", "00097", "201001", "")])
    # facindex names facility 1's current operator 00098 (in neither clients.csv nor the earlier 00099); facility 2's 00097 is unnamed
    header = ["Facility Code", "Facility Name", "Facility Type", "Operator Code", "Operator Name", "Location", "Class Code",
              "Compressor Power", "Date Status", "Operations Termination Date", "Operations Effective Date"]
    rows = [("00000001", "A", "Battery Site", "00098", "Fallback Energy Ltd.", "", "B", "0", "Active", "", ""),
            ("00000002", "B", "Battery Site", "", "", "", "B", "0", "Active", "", "")]
    _fake_bcer(monkeypatch, drill, facindex=_bcer_csv('"Print Date": 2026-OCT-18 02:10', header, rows))
    assert runner.run_pipeline_sources(["bcer"]) == []
    h = pd.read_sql(db.facility_operator_history.select(), temp_pipeline)
    h = h[h.province == "BC"]
    names = h.set_index(["facility_id", "operator_ba"]).operator_name
    assert names[("BC00000001", "BC00098")] == "Fallback Energy Ltd."
    assert pd.isna(names[("BC00000001", "BC00099")]), "facindex names only the operator it lists"
    assert pd.isna(names[("BC00000002", "BC00097")])
    check = {c.name: c for c in bcer.BCERSource().facility_history_checks({db.facility_operator_history: h})}
    assert check["BC facility periods without an operator name"].status == "warn"
    assert check["BC facility periods without an operator name"].value == "2 periods"


def test_bc_facility_history_check(monkeypatch):
    import pandas as pd
    from backend import db
    from backend.pipeline.step1_sources import bcer
    monkeypatch.setattr(bcer, "MIN_FACILITY_PERIODS", 2)
    row = dict(facility_id="BC00000001", province="BC", operator_ba="BC00010", operator_name="X", start_month="2000-01", end_month=None)
    good = pd.DataFrame([row, dict(row, facility_id="BC00000002")])
    status = lambda df: {c.name: c.status for c in bcer.BCERSource().facility_history_checks({db.facility_operator_history: df})}
    assert set(status(good).values()) == {"pass"}
    two_current = pd.DataFrame([row, dict(row, start_month="2005-01")])
    assert status(two_current)["BC facility one current operator"] == "fail"
    assert status(good.head(1))["BC facility operator periods"] == "fail"


def test_bc_code_joins_the_alberta_group_by_name(temp_companies):
    """BC00237 reports under the same cleaned name as Alberta's 0HE9 (and a same-named SK code 00237 joins it too);
    BC09999 has no Alberta twin and BC00300 matches two Alberta codes: both stay their own groups."""
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.step2_companies import company_ids
    from helpers import _review
    rows = [("0HE9", "AB", "CANADIAN NATURAL RESOURCES LIMITED"), ("BC00237", "BC", "Canadian Natural Resources Limited"),
            ("00237", "SK", "Canadian Natural Resources Limited"), ("BC09999", "BC", "Lonely Gas Ltd."),
            ("0AAA", "AB", "TWINNED ENERGY LTD."), ("0AAB", "AB", "TWINNED ENERGY INC."),
            ("BC00300", "BC", "Twinned Energy"), ("BC00400", "BC", "")]
    with company_ids.get_engine().begin() as conn:
        conn.execute(insert(db.volumes), [{"production_month": "2026-08", "operator_ba_id": code, "operator_name": name,
                                           "activity_id": "PROD", "product_id": "GAS", "volume": 1.0, "province": prov}
                                          for code, prov, name in rows])
    # PETRONAS reports volumes in BC only; its Alberta code is in the BA list (one ACTIVE, one AMALGAMATED twin)
    rows_extra = [("BC00691", "BC", "Petronas Energy Canada Ltd.")]
    with company_ids.get_engine().begin() as conn:
        conn.execute(insert(db.volumes), [{"production_month": "2026-08", "operator_ba_id": code, "operator_name": name,
                                           "activity_id": "PROD", "product_id": "GAS", "volume": 1.0, "province": prov}
                                          for code, prov, name in rows_extra])
        conn.execute(insert(db.petrinex_ba), [
            {"position": 20, "ba_code": "A0YZ", "row_text": "A0YZ PETRONAS ENERGY CANADA LTD. ACTIVE 2010-01-01"},
            {"position": 21, "ba_code": "A0YY", "row_text": "A0YY PETRONAS ENERGY CANADA ULC AMALGAMATED 2012-01-01"}])
    df, _, checks = company_ids.compute_companies(_review(temp_companies / "bc.csv", []))
    group = dict(zip(df.main_ba_code, df.group_company_id))
    assert group["BC00691"] == group["A0YZ"] == "CO-A0YZ", "no Alberta reporter: the one ACTIVE Alberta BA-list code"
    assert group["BC00237"] == group["0HE9"] == group["00237"] == "CO-0HE9"
    assert group["BC09999"] == "CO-BC09999", "no Alberta twin: its own group"
    assert group["BC00300"] == "CO-BC00300", "two Alberta matches link nothing"
    assert group["BC00400"] == "CO-BC00400", "a blank name never links"
    assert dict(zip(df.main_ba_code, df.relation))["BC00237"] == "same company"
    check = {c.name: c for c in checks}["British Columbia codes linked to an Alberta company"]
    assert check.value == "2 of 5"


def test_name_index_prefers_alberta_then_saskatchewan_then_bc_names(temp_pipeline):
    """A name both an Alberta and a BC code report maps to the Alberta code; a BC-only name maps to the BC code."""
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.common import companies
    rows = [("0HE9", "AB", "Shared Energy Ltd."), ("BC00237", "BC", "Shared Energy Ltd."),
            ("BC00500", "BC", "Coastal Gas Corp.")]
    with companies.get_engine().begin() as conn:
        conn.execute(insert(db.volumes), [{"production_month": "2026-08", "operator_ba_id": code, "operator_name": name,
                                           "activity_id": "PROD", "product_id": "GAS", "volume": 1.0, "province": prov}
                                          for code, prov, name in rows])
    index = companies.ba_code_index()
    assert index[companies.match_key("Shared Energy Ltd.")] == "0HE9"
    assert index[companies.match_key("Coastal Gas Corp.")] == "BC00500"


def test_group_with_three_provinces(temp_companies):
    """A group with Alberta, Saskatchewan and BC codes: the company summary splits production three ways and the
    monthly series has a BC row per month (wells, facility moves; no AER releases) that adds up to "All"."""
    from datetime import date
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.step3_conformed import conformed
    from backend.pipeline.step5_monthly import monthly as M
    from backend.pipeline.step4_summaries import operator_summary as S
    from helpers import pd_isna, _review
    from test_gold import TARGETS
    base = {"activity_id": "PROD", "operator_name": "Northwind Resources Ltd", "production_month": "2026-08"}
    with company_ids.get_engine().begin() as conn:
        conn.execute(insert(db.volumes), [   # (T001's Alberta gas for 2026-08 is in the fixture already)
            dict(base, operator_ba_id="10001", product_id="GAS", volume=500.0, province="SK"),
            dict(base, operator_ba_id="BCT01", product_id="GAS", volume=1700.0, province="BC")])
        conn.execute(insert(db.well_infrastructure), [
            {"well_id": "BCWI100010106603W400", "province": "BC", "licensee_ba": "BCT01", "spud_date": "2026-08-10"}])
        conn.execute(insert(db.facility_transfers), [
            {"month": "2026-08", "from_ba": "BC09999", "to_ba": "BCT01", "facilities": 5, "kind": "asset transfer"}])
        conn.execute(insert(db.incidents), [{"incident_number": "X1", "incident_date": "2026-08-05", "ba_code": "T001"}])
    company_ids.build_companies(_review(temp_companies / "bc3.csv", []))
    conformed.build_conformed()  # as the update does: the readers use the conformed tables
    S.build_operator_summary()
    rows = S.compute_summary(date(2026, 9, 30))
    groups = S.compute_company_summary(rows, date(2026, 9, 30)).set_index("main_ba_code")
    company = groups.loc["T001"]
    assert company.provinces == "AB; SK; BC"
    assert company.boe_per_day_bc > 0
    assert abs(company.boe_per_day - company.boe_per_day_ab - company.boe_per_day_sk - company.boe_per_day_bc) < 0.3

    df = M.compute_monthly(TARGETS)
    north = df[df.target_name == "Northwind"].set_index(["province", "month"])
    ab, sk, bc, all_row = (north.loc[(p, "2026-08")] for p in ("AB", "SK", "BC", "All"))
    assert abs(all_row.gas_e3m3 - (ab.gas_e3m3 + sk.gas_e3m3 + bc.gas_e3m3)) < 1e-6
    assert bc.gas_e3m3 == 1700 and bc.wells_spudded == 1 and bc.facilities_acquired == 5
    assert pd_isna(bc.releases) and pd_isna(sk.releases) and all_row.releases == 1


def test_bcer_runs_before_the_sources_that_link_names():
    """GHGRP and grants link names through ba_code_index, which includes BC volume names (BCER writes them)."""
    from backend.pipeline.step1_sources import SOURCES
    keys = [s.key for s in SOURCES]
    assert keys.index("bcer") < keys.index("ghgrp") < keys.index("federal_grants")


def test_data_line_names_bc_months_and_warns_when_they_lag(monkeypatch):
    from datetime import date
    from backend.pipeline import data_status as run
    monkeypatch.setattr(run, "bc_volume_months", lambda: ["2022-01", "2026-07"])
    monkeypatch.setattr(run, "load_manifest", lambda province="AB": {"2022-01": {}, "2026-08": {}})
    monkeypatch.setattr(run, "silver_loaded", lambda key: True)
    note, warnings = run.data_status(today=date(2026, 9, 27))
    assert "BC volumes 2022-01 to 2026-07" in note
    assert any(w.startswith("BC Energy Regulator hasn't released August 2026 yet: BC volumes end July 2026")
               and run.is_lag(w) for w in warnings), "BC behind Alberta: a publishing-lag note"
    monkeypatch.setattr(run, "bc_volume_months", lambda: ["2022-01", "2026-08"])
    assert not any("BC volumes end" in w for w in run.data_status(today=date(2026, 9, 27))[1])


def test_stored_company_summary_from_before_boe_per_day_bc_still_reads(temp_companies):
    """Between the merge and the first update the stored table lacks the new column: reads must not fail."""
    from sqlalchemy import text
    from helpers import _review
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.step4_summaries import operator_summary as S
    company_ids.build_companies(_review(temp_companies / "old.csv", []))
    S.build_operator_summary()
    with company_ids.get_engine().begin() as conn:
        conn.execute(text("ALTER TABLE company_summary DROP COLUMN boe_per_day_bc"))
    groups = S.stored_summary("company")
    assert "boe_per_day_bc" in groups.columns and groups.boe_per_day_bc.isna().all() and len(groups) > 0
    assert S.summary_record("company") is None, "still reported as not rebuilt"


# ---------- locations (the BC map) ----------

def test_geo_dms_and_locations():
    from backend.core import geo
    assert abs(geo.dms("49085314", west=False) - (49 + 8 / 60 + 53.14 / 3600)) < 1e-9
    assert abs(geo.dms("123065320", west=True) + (123 + 6 / 60 + 53.20 / 3600)) < 1e-9
    assert geo.dms("", west=False) is None and geo.dms("abc", west=True) is None
    assert geo.normalize_location("NTS B- 038-J/094-H-02") == "B-038-J/094-H-02"
    assert geo.normalize_location("DLS  16-12-084-14") == "16-12-084-14"


def test_bc_well_locations_loaded(temp_pipeline, monkeypatch):
    """wells.csv's NAD83 surface coordinates (DDMMSSss) are stored in degrees, longitude west negative; a well without
    them is kept with none."""
    import pandas as pd
    from backend import db
    from backend.pipeline.common import runner
    from helpers import _bcer_drill_zip
    _fake_bcer(monkeypatch, _bcer_drill_zip(wells=[
        ("D- 080-H/092-G-03", "ROYAL CITY NO. 1", "00001", "49085314", "123065320", "N", "00010", "X"),
        ("16-12-084-14", "NORTHWIND 16-12", "00002", "56175000", "120102500", "N", "00010", "X"),
        ("", "NORTHWIND 3", "00003", "", "", "N", "00010", "X")]))
    assert runner.run_pipeline_sources(["bcer"]) == []
    w = pd.read_sql(db.bc_well_locations.select(), temp_pipeline).set_index("wa_num")
    assert set(w.index) == {"00001", "00002", "00003"}
    assert (w.loc["00001"].well_name, w.loc["00001"].surface_location) == ("ROYAL CITY NO. 1", "D-080-H/092-G-03")
    assert abs(w.loc["00001"].latitude - 49.14809) < 1e-5 and abs(w.loc["00001"].longitude + 123.11478) < 1e-5
    assert w.loc["00002"].surface_location == "16-12-084-14" and w.loc["00002"].longitude < 0
    assert pd.isna(w.loc["00003"].latitude) and pd.isna(w.loc["00003"].longitude)


def test_bc_location_checks():
    """Coordinates outside BC, or too few wells with any, fail the load (the previous rows stay)."""
    import pandas as pd
    from backend import db
    from backend.pipeline.step1_sources.bcer import BCERSource
    status = lambda rows: {c.name: c.status for c in BCERSource().location_checks({db.bc_well_locations: pd.DataFrame(rows)})}
    row = lambda wa, lat, lon: {"wa_num": wa, "latitude": lat, "longitude": lon}
    good = status([row("00001", 56.2, -120.8), row("00002", 55.0, -121.0)])
    assert good["BC wells with coordinates"] == good["BC well coordinates inside BC"] == "pass"
    assert status([row("00001", 56.2, 120.8), row("00002", 55.0, -121.0)])["BC well coordinates inside BC"] == "fail"
    assert status([row("00001", None, None), row("00002", 55.0, -121.0)])["BC wells with coordinates"] == "fail"


def test_bc_nts_point_matches_well():
    """The NTS grid's quarter-unit centre lands within 1 km of real wells' surveyed coordinates (wells.csv), in three
    map series, including a unit written with a letter (D-A087-...)."""
    import math
    from backend.core import geo
    km = lambda a, b: math.hypot((a[0] - b[0]) * 111.2, (a[1] - b[1]) * 111.2 * math.cos(math.radians(a[0])))
    for location, lat, lon in (("D-080-H/092-G-03", "49085314", "123065320"), ("A-045-D/094-B-16", "56471066", "122254894"),
                               ("C-048-D/103-G-05", "53171412", "131575692")):
        assert km(geo.nts_point(location), (geo.dms(lat, False), geo.dms(lon, True))) < 1.0, location
    assert geo.nts_point("D-A087-D/094-A-13") is not None
    assert geo.nts_point("16-12-084-14") is None and geo.nts_point("") is None


def test_bc_facility_points_resolution():
    """A facility at a well's surface location takes that well's coordinates; else the NTS unit's centre; else (DLS) the
    mean of wells in its section, else its township; else none."""
    import pandas as pd
    from backend.core import geo
    from backend.pipeline.step1_sources.bcer import _facility_points
    wells = pd.DataFrame([("00001", "D-080-H/092-G-03", 49.148, -123.115), ("00002", "13-11-081-17", 56.0125, -120.5545),
                          ("00003", "05-11-081-17", 56.0100, -120.5600), ("00004", "16-30-081-17", 56.0400, -120.6000)],
                         columns=["wa_num", "surface_location", "latitude", "longitude"])
    facindex = pd.DataFrame({"Facility Code": ["00000001", "00000002", "00000003", "00000004", "00000005"],
                             "Location": ["NTS D- 080-H/092-G-03", "NTS A- 045-D/094-B-16", "DLS  01-11-081-17",
                                          "DLS  01-01-081-17", ""]})
    p = _facility_points(facindex, wells).set_index("facility_id")
    assert p.location_precision.tolist()[:4] == ["well site", "NTS unit", "section", "township"]
    assert pd.isna(p.loc["BC00000005"].location_precision) and pd.isna(p.loc["BC00000005"].latitude)
    assert (p.loc["BC00000001"].latitude, p.loc["BC00000001"].longitude) == (49.148, -123.115)
    assert p.loc["BC00000002"].latitude == geo.nts_point("A-045-D/094-B-16")[0]
    assert abs(p.loc["BC00000003"].latitude - 56.01125) < 1e-9, "mean of the two wells in section 11"
    assert abs(p.loc["BC00000004"].latitude - (56.0125 + 56.0100 + 56.0400) / 3) < 1e-9, "township 081-17"


def test_bc_facility_list_loaded(temp_pipeline, monkeypatch):
    """facindex.csv -> bc_facilities: codes BC + 8 digits, BC operator codes, ISO dates (two-digit years before this year
    stay in the 1900s), every status kept."""
    import pandas as pd
    from backend import db
    from backend.pipeline.common import runner
    from helpers import _bcer_facindex, _bcer_drill_zip
    _fake_bcer(monkeypatch, _bcer_drill_zip(), facindex=_bcer_facindex(full=[
        ("00000001", "NORTHWIND BATTERY", "Battery Site", "00010", "Northwind", "DLS  16-12-084-14", "B", "120", "Active", "",
         "01-APR-89"),
        ("00000002", "NORTHWIND OLD PLANT", "Gas Processing Plant", "00010", "Northwind", "NTS D- 080-H/092-G-03", "GP", "0",
         "Removed", "31-DEC-05", "15-JUN-58"),
        ("00000003", "NORTHWIND TEST", "Test Facility", "00011", "Prairie", "", "TF", "", "Cancelled", "", "")]))
    assert runner.run_pipeline_sources(["bcer"]) == []
    f = pd.read_sql(db.bc_facilities.select(), temp_pipeline).set_index("facility_id")
    assert list(f.index) == ["BC00000001", "BC00000002", "BC00000003"]
    one = f.loc["BC00000001"]
    assert (one.facility_name, one.facility_type, one.class_code, one.operator_ba, one.status, one.location,
            one.ops_effective, one.compressor_kw) == ("NORTHWIND BATTERY", "Battery Site", "B", "BC00010", "Active",
                                                      "16-12-084-14", "1989-04-01", 120.0)
    assert (f.loc["BC00000002"].ops_effective, f.loc["BC00000002"].ops_terminated) == ("1958-06-15", "2005-12-31")
    assert f.loc["BC00000003"].status == "Cancelled" and pd.isna(f.loc["BC00000003"].ops_effective)


def test_bc_locations_missing_text():
    """A well or facility with no location text (None / NaN) is simply not placed by it."""
    import pandas as pd
    from backend.core import geo
    from backend.pipeline.step1_sources.bcer import _facility_points
    for missing in (None, float("nan"), pd.NA):
        assert geo.nts_point(missing) is None and geo.dls_parts(missing) is None
        assert geo.normalize_location(missing) == ""
    wells = pd.DataFrame([("00001", None, 56.0, -120.5), ("00002", "13-11-081-17", 56.0125, -120.5545)],
                         columns=["wa_num", "surface_location", "latitude", "longitude"])
    p = _facility_points(pd.DataFrame({"Facility Code": ["00000001"], "Location": ["DLS  13-11-081-17"]}), wells)
    assert p.location_precision.tolist() == ["well site"]


def _bc_facility_volumes(engine, monkeypatch):
    """Facility 1 (Northwind until 2022-07, then Prairie) with gas, oil, water, flaring and venting in 2022-03 and 2022-07,
    a 2021 month left out; its facindex row has a DLS location. Returns facility_volumes and volume_facilities (BC)."""
    import pandas as pd
    from backend import db
    from backend.pipeline.common import runner
    from helpers import _bcer_drill_zip, _bcer_facindex
    drill = _bcer_drill_zip(f_operator=[("00000001", "00010", "202201", "202207"), ("00000001", "00011", "202207", "")],
                            f_receipt=[("00000001", "202112", "9", "9", "9", "9", "9", "9"),
                                       ("00000001", "202203", "5", "1", "9", "100", "10", "0"),
                                       ("00000001", "202207", "7", "0", "9", "50", "0", "3")])
    facindex = _bcer_facindex(full=[("00000001", "NORTHWIND BATTERY", "Battery Site", "00011", "Prairie",
                                     "DLS  16-12-084-14", "B", "0", "Active", "", "01-APR-89")])
    _fake_bcer(monkeypatch, drill, facindex=facindex)
    assert runner.run_pipeline_sources(["bcer"]) == []
    from helpers import stored
    return (stored(engine, db.facility_volumes, province="BC"),
            pd.read_sql(db.volume_facilities.select().where(db.volume_facilities.c.province == "BC"), engine))


def test_bc_facility_volumes_by_operator_of_the_month(temp_pipeline, monkeypatch):
    """f_receipt.csv -> facility_volumes: produced gas, oil and water, flared and vented gas per facility x month, under
    that month's operator; nothing before 2022, no fuel, no zeros. volume_facilities describes the facility."""
    fv, vf = _bc_facility_volumes(temp_pipeline, monkeypatch)
    rows = sorted(fv[["production_month", "facility_id", "operator_ba_id", "activity_id", "product_id", "volume"]]
                  .itertuples(index=False, name=None))
    assert rows == [("2022-03", "BC00000001", "BC00010", "FLARE", "GAS", 5.0), ("2022-03", "BC00000001", "BC00010", "PROD", "GAS", 100.0),
                    ("2022-03", "BC00000001", "BC00010", "PROD", "OIL", 10.0), ("2022-03", "BC00000001", "BC00010", "VENT", "GAS", 1.0),
                    ("2022-07", "BC00000001", "BC00011", "FLARE", "GAS", 7.0), ("2022-07", "BC00000001", "BC00011", "PROD", "GAS", 50.0),
                    ("2022-07", "BC00000001", "BC00011", "PROD", "WATER", 3.0)]
    one = vf.set_index("facility_id").loc["BC00000001"]
    assert (one.subtype_desc, one.facility_name, one.location, one.township, one.range_number, one.meridian, one.last_month) == (
        "Battery Site", "NORTHWIND BATTERY", "16-12-084-14W6", "84", "14", "6", "2022-07")


def test_bc_facility_volumes_survive_a_petrinex_month(temp_pipeline, monkeypatch):
    """Saving an Alberta month (facility totals and details) after the BC load leaves the BC rows alone."""
    import pandas as pd
    from backend import db
    from backend.pipeline.step1_sources import petrinex_volumes as V
    before = _bc_facility_volumes(temp_pipeline, monkeypatch)
    monkeypatch.setattr(V, "get_engine", lambda: temp_pipeline)
    summary = pd.DataFrame({"ProductionMonth": ["2022-03"], "OperatorBAID": ["A001"], "OperatorName": ["A"],
                            "ActivityID": ["PROD"], "ProductID": ["OIL"], "Volume": [1.0]})
    facilities = pd.DataFrame({"facility_id": ["ABBT0000001"], "operator_ba_id": ["A001"], "activity_id": ["PROD"],
                               "product_id": ["OIL"], "volume": [1.0]})
    details = pd.DataFrame({"facility_id": ["ABBT0000001"], "facility_type": ["BT"], "subtype": ["311"],
                            "subtype_desc": ["BATTERY"], "facility_name": ["X"], "location": ["01-01-001-01W4"],
                            "township": ["1"], "range_number": ["1"], "meridian": ["4"]})
    V.save_month("2022-03", summary, "sha", province="AB", facilities=facilities, details=details)
    from helpers import stored
    after = (stored(temp_pipeline, db.facility_volumes, province="BC"),
             pd.read_sql("select * from volume_facilities where province = 'BC'", temp_pipeline))
    assert len(after[0]) == len(before[0]) == 7 and len(after[1]) == len(before[1]) == 1


def test_bc_facility_area_from_wells_at_the_site(temp_pipeline):
    """The area breakdown names a BC facility's area after the BC area (field) of the wells at its surface location."""
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.step5_monthly import monthly as M
    with temp_pipeline.begin() as conn:
        conn.execute(insert(db.bc_facilities), [dict(facility_id="BC00000001", location="16-12-084-14", status="Active"),
                                                dict(facility_id="BC00000002", location="A-001-H/094-B-16", status="Active"),
                                                dict(facility_id="BC00000003", location="A-001-A/094-B-16", status="Active")])
        conn.execute(insert(db.bc_well_locations), [dict(wa_num="00001", surface_location="16-12-084-14", latitude=56.3,
                                                         longitude=-120.1),
                                                    dict(wa_num="00002", surface_location="D-080-H/094-B-16", latitude=56.9,
                                                         longitude=-122.1)])
        conn.execute(insert(db.well_infrastructure), [dict(well_id="BCWI00001000", province="BC", licence_number="00001",
                                                           field_name="ADSETT"),
                                                      dict(well_id="BCWI00002000", province="BC", licence_number="00002",
                                                           field_name="BLAIR")])
        # facility 2 has no well at its site: the wells in its NTS block (H/094-B-16); facility 3's block has none
        assert M._facility_areas(conn) == {"BC00000001": "Adsett", "BC00000002": "Blair"}


# ---------- BC registers: pipeline incidents and dormant wells ----------

DORMANT_HEADER = ("WA Number,Operator Name,Well Name,Well Surface Location,Current Status,Ops Type,Fluid Type,Field,"
                  "Last Spud Date,Last Rig Release Date,Last Completion Date,Last Active Production Year,"
                  "Last Active Inj/Disp Year,Abandonment Date,Priority Site Designation Date,"
                  "Canc With Surface Disturbance Indicator,Former Site Indicator,Shared Pad?,Site Dormancy Status,"
                  "Site Dormancy Year,Site Dormancy Type,Site Dormancy Date,Well Dormancy Date,"
                  "Decommissioning Stage Gate Complete,Assessment Stage Gate Complete,Restoration Stage Gate Complete,"
                  "COR Flag,COR Issue Date,Decommissioned Prior to Dormancy")


def _incident(oid, holder, date_ms=1234224000000, volume=None):
    return {"attributes": {"OBJECTID": oid, "INCIDENT_ID": f"00{oid}-001", "SITE_TYPE": "Pipeline", "PERMIT_HOLDER": holder,
                           "INCIDENT_DATE": date_ms, "SPILL_FLAG": "Yes", "SPILL_PRODUCT": "Sour Natural Gas",
                           "SPILL_VOLUME_M3": volume, "SPILL_VOLUME_STATUS": "Historical No Data", "CAUSE": "Metal Loss",
                           "CAUSE_DESCRIPTION": "Pipeline release due to corrosion."},
            "geometry": {"x": -121.3356690401351, "y": 58.8109908294128}}


def _fake_registers(monkeypatch, incidents, dormant_rows, page=2000, pipelines=()):
    """BCERRegistersSource answering from memory: the feature services page `incidents` and `pipelines` by resultOffset;
    the dormant CSV is DORMANT_HEADER + `dormant_rows` (comma-joined lines). Returns the incident offsets asked for."""
    import json
    from backend.pipeline.step1_sources import bcer_registers as R
    asked = []
    monkeypatch.setattr(R, "PAGE", page)
    monkeypatch.setattr(R, "MIN_INCIDENTS", 0)
    monkeypatch.setattr(R, "MIN_DORMANT", 0)
    monkeypatch.setattr(R, "MIN_PIPELINES", 0)

    def fake_fetch(url, since=None, timeout=600, params=None, **kwargs):
        if url in (R.INCIDENTS_URL, R.PIPELINES_URL):
            if url == R.INCIDENTS_URL:
                features = incidents
            else:
                features = list(pipelines)
            offset = params["resultOffset"]
            if url == R.INCIDENTS_URL:
                asked.append(offset)
            chunk = features[offset:offset + params["resultRecordCount"]]
            more = offset + len(chunk) < len(features)
            page = {"features": chunk}
            if more:  # ArcGIS flags a page that isn't the last
                page["exceededTransferLimit"] = True
            return json.dumps(page).encode()
        return ("\n".join([DORMANT_HEADER, *dormant_rows]) + "\n").encode()
    monkeypatch.setattr(R, "fetch", fake_fetch)
    return asked


DORMANT_ROW = ("12554,Peace Basin Gas Ltd.,NW BISSETTE B- 047-F/093-P-09,B- 047-F/093-P-09,SUSP,PROD,GAS,HERITAGE,"
               "22-DEC-1999,29-JAN-2000,19-FEB-2000,31-DEC-2018,,,,,N,N,Dormant,2023,B,31-DEC-2023,31-DEC-2023,Y,N,N,N,,N")


def test_bc_incidents_follow_pages(temp_pipeline, monkeypatch):
    import pandas as pd
    from backend import db
    from backend.pipeline.common import runner
    asked = _fake_registers(monkeypatch, [_incident(i, "Peace Basin Gas Ltd.") for i in range(1, 6)], [DORMANT_ROW], page=2)
    assert runner.run_pipeline_sources(["bcer_registers"]) == []
    assert asked == [0, 2, 4]
    assert len(pd.read_sql(db.bc_incidents.select(), temp_pipeline)) == 5


def test_bc_registers_dates(temp_pipeline, monkeypatch):
    """Epoch milliseconds (UTC) and DD-MON-YYYY both become YYYY-MM-DD; empty stays None; coordinates in degrees."""
    import pandas as pd
    from backend import db
    from backend.pipeline.common import runner
    _fake_registers(monkeypatch, [_incident(1, "Peace Basin Gas Ltd.", volume=2.5)], [DORMANT_ROW])
    assert runner.run_pipeline_sources(["bcer_registers"]) == []
    i = pd.read_sql(db.bc_incidents.select(), temp_pipeline).iloc[0]
    assert (i.incident_id, i.date, i.site_type, i.permit_holder, i["product"], i.volume_m3, i.cause) == (
        "001-001", "2009-02-10", "Pipeline", "Peace Basin Gas Ltd.", "Sour Natural Gas", 2.5, "Metal Loss")
    assert abs(i.latitude - 58.81099) < 1e-5 and abs(i.longitude + 121.33567) < 1e-5
    d = pd.read_sql(db.bc_dormant_wells.select(), temp_pipeline).iloc[0]
    assert (d.wa_num, d.operator_name, d.status, d.field, d.last_production_date, d.dormancy_status, d.dormancy_type,
            d.dormancy_date, d.well_dormancy_date, d.decommissioned, d.assessed, d.restored) == (
        "12554", "Peace Basin Gas Ltd.", "SUSP", "HERITAGE", "2018-12-31", "Dormant", "B", "2023-12-31", "2023-12-31",
        "Y", "N", "N")
    assert d.priority_site_date is None or pd.isna(d.priority_site_date)


def _bc_reporter(engine):
    """BC00010 reports BC volumes as Peace Basin Gas Ltd. (the name the registers link to)."""
    from sqlalchemy import insert
    from backend import db
    with engine.begin() as conn:
        conn.execute(insert(db.volumes), [{"production_month": "2026-08", "operator_ba_id": "BC00010",
                                           "operator_name": "Peace Basin Gas Ltd.", "activity_id": "PROD",
                                           "product_id": "GAS", "volume": 1.0, "province": "BC"}])


def test_bc_registers_link_names_to_bc_codes(temp_pipeline, monkeypatch):
    import pandas as pd
    from backend import db
    from backend.pipeline.common import runner
    _bc_reporter(temp_pipeline)
    _fake_registers(monkeypatch, [_incident(1, "Peace Basin Gas Ltd.")], [DORMANT_ROW])
    assert runner.run_pipeline_sources(["bcer_registers"]) == []
    links = pd.read_sql(db.company_links.select().where(db.company_links.c.source == "bcer_registers"), temp_pipeline)
    assert links.set_index("published_name").ba_code.to_dict() == {"Peace Basin Gas Ltd.": "BC00010"}


def test_bc_registers_keep_unlinked_names(temp_pipeline, monkeypatch):
    """A permit holder with no exact BA-code match stays in the table, unlinked, and the linked-share check warns."""
    import pandas as pd
    from backend import db
    from backend.pipeline.common import runner
    from backend.pipeline.step1_sources.bcer_registers import BCERRegistersSource
    _bc_reporter(temp_pipeline)
    _fake_registers(monkeypatch, [_incident(1, "Peace Basin Gas Ltd."), _incident(2, "Someone Unknown Inc."),
                                  _incident(3, "Someone Unknown Inc.")], [DORMANT_ROW])
    assert runner.run_pipeline_sources(["bcer_registers"]) == []
    assert len(pd.read_sql(db.bc_incidents.select(), temp_pipeline)) == 3
    links = pd.read_sql(db.company_links.select().where(db.company_links.c.source == "bcer_registers"), temp_pipeline)
    assert pd.isna(links.set_index("published_name").loc["Someone Unknown Inc."].ba_code)
    tables = {db.bc_incidents: pd.read_sql(db.bc_incidents.select(), temp_pipeline),
              db.bc_dormant_wells: pd.read_sql(db.bc_dormant_wells.select(), temp_pipeline)}
    statuses = {c.name: c.status for c in BCERRegistersSource().checks(tables, links)}
    assert statuses["BC registers rows linked to a BA code"] == "warn"


def test_conformed_tables_include_bc_rows(temp_pipeline, monkeypatch):
    """build_conformed adds BC pipeline incidents to incident_events (source bcer, province BC, the linked code)."""
    import pandas as pd
    from backend import db
    from backend.pipeline.common import runner
    from backend.pipeline.step3_conformed import conformed
    _bc_reporter(temp_pipeline)
    _fake_registers(monkeypatch, [_incident(1, "Peace Basin Gas Ltd.", volume=2.5), _incident(2, "Someone Unknown Inc.")],
                    [DORMANT_ROW])
    assert runner.run_pipeline_sources(["bcer_registers"]) == []
    conformed.build_conformed()
    e = pd.read_sql(db.incident_events.select(), temp_pipeline).set_index("incident_id")
    one = e.loc["001-001"]
    assert (one.source, one.province, one.date, one.operator_ba, one.operator_name, one.site_type, one.cause_category,
            one.cause, one.substance, one.volume_released, one.volume_unit) == (
        "bcer", "BC", "2009-02-10", "BC00010", "Peace Basin Gas Ltd.", "Pipeline", "Metal Loss",
        "Pipeline release due to corrosion.", "Sour Natural Gas", 2.5, "m3")
    assert abs(one.latitude - 58.81099) < 1e-5
    assert pd.isna(e.loc["002-001"].operator_ba) and pd.isna(e.loc["002-001"].volume_unit)



def _pipeline(oid, operator, status="Active", kind="Gathering", length=897.0, paths=((-121.0, 56.0), (-121.01, 56.01))):
    return {"attributes": {"OBJECTID": oid, "PROJECT_NUMBER": f"{oid:09d}", "SEGMENT_NUMBER": 1, "LINE_TYPE": "GA",
                           "LINE_TYPE_DESC": kind, "PHYSICAL_PIPE_LENGTH": length, "STATUS": status,
                           "APPLICATION_DETERMINATION_NUM": "100061454", "ACTIVITY_APPROVAL_DATE": 1189698420000,
                           "ACTIVITY_CANCEL_DATE": None, "LEGACY_OGC_FILE_NUMBER": "9700328", "PROPONENT": operator,
                           "AUTHORITY_TYPE": "ERAA", "DATA_SOURCE": "SNK"},
            "geometry": {"paths": [[list(p) for p in paths]]}}


def test_bc_pipelines_loaded(temp_pipeline, monkeypatch):
    """BCER's permitted pipeline segments (paged, simplified on the server): one row per project x segment, the route as
    JSON paths in degrees, ISO dates, and the operator's name linked to its code like the other registers."""
    import json
    import pandas as pd
    from backend import db
    from backend.pipeline.common import runner
    _bc_reporter(temp_pipeline)
    _fake_registers(monkeypatch, [_incident(1, "Peace Basin Gas Ltd.")], [DORMANT_ROW], page=1,
                    pipelines=[_pipeline(27, "Peace Basin Gas Ltd."), _pipeline(28, "Some Utility Inc.", kind="Distribution")])
    assert runner.run_pipeline_sources(["bcer_registers"]) == []
    p = pd.read_sql(db.bc_pipelines.select(), temp_pipeline).set_index("segment_id")
    assert list(p.index) == ["000000027-1", "000000028-1"]
    one = p.loc["000000027-1"]
    assert (one.line_type, one.status, one.length_m, one.approval_date, one.operator_name) == (
        "Gathering", "Active", 897.0, "2007-09-13", "Peace Basin Gas Ltd.")
    assert json.loads(one.paths) == [[[-121.0, 56.0], [-121.01, 56.01]]]
    links = pd.read_sql(db.company_links.select().where(db.company_links.c.source == "bcer_registers"), temp_pipeline)
    assert links.set_index("published_name").ba_code.get("Peace Basin Gas Ltd.") == "BC00010"


def test_bcer_silver_replaces_only_bc_facility_files(temp_pipeline, monkeypatch):
    """The BCER load writes BC's facility volumes through the volume store and leaves Alberta's files alone."""
    import pandas as pd
    from backend import db
    from helpers import put_rows, stored
    put_rows(temp_pipeline, db.facility_volumes, pd.DataFrame(
        {"production_month": ["2022-03"], "facility_id": ["ABBT0000001"], "operator_ba_id": ["A001"],
         "activity_id": ["PROD"], "product_id": ["OIL"], "province": ["AB"], "volume": [1.0]}))
    _bc_facility_volumes(temp_pipeline, monkeypatch)
    assert list(stored(temp_pipeline, db.facility_volumes, province="AB").volume) == [1.0]
    assert len(stored(temp_pipeline, db.facility_volumes, province="BC")) == 7



def test_bc_well_metrics_from_drilling_fracs_tops_and_production(temp_pipeline, monkeypatch):
    """bc_well_metrics: one row per BC well, from its first drilling event (days, depth, reach, rig), its frac stages
    (count, treated length, dates, formation; a stage BCER notes as not fracked left out), the formation's top, and its
    first 6 and 12 producing months from the full production history (unknown when it was producing at the history's
    start). bc_frac_stages keeps the stages."""
    import pandas as pd
    from backend import db
    from backend.pipeline.common import runner
    from helpers import _bcer_drill_zip, _bcer_prod_zip
    drill = _bcer_drill_zip(
        wells=[("A-001-A/094-A-01", "NW HZ ONE", "00001", "", "", "Y", "00010", "X", "6200000", "500000"),
               ("16-12-084-14", "NW TWO", "00002", "", "", "N", "00010", "X", "6100000", "400000")],
        drill_ev=[("u1", "00001", "00", "20230101", "20230131", "5000", "PRECISION 546", "6203000", "500000", "Y"),
                  ("u1b", "00001", "01", "20250101", "20250201", "5200", "OTHER 1", "", "", "Y"),
                  ("u2", "00002", "00", "20100101", "20100111", "1500", "ENSIGN 12", "", "", "N")],
        compl_wo=[("00001", "00", "20230301", "FRAC", "5000", "000000001", "3000", "3050"),
                  ("00001", "00", "20230302", "FRAC", "5000", "000000002", "3100", "3150"),
                  ("00001", "00", "20230303", "FRAC", "5000", "000000003", "4000", "4050"),
                  ("00001", "00", "20230303", "FRAC", "5000", "000000004", "4100", "4150", "No frac on stage 4."),
                  ("00001", "00", "20230225", "PERF", "5000", "000000005", "3000", "4150")],
        form_top=[("00001", "00", "5000", "2500", "2200"), ("00001", "00", "4000", "2000", "1900")])
    months = [f"{2023 + (3 + k) // 12}{(3 + k) % 12 + 1:02d}" for k in range(13)]  # 202304 .. 202404
    prod = _bcer_prod_zip(
        older=[("00002", "00", "200701", "50", "0", "1", "0", "31"), ("00002", "00", "200702", "50", "0", "1", "0", "28")],
        old=[("00001", "00", m, "300", "10", "5", "2", "30") for m in months[:9]],
        new=[("00001", "00", m, "300", "10", "5", "2", "30") for m in months[9:]]
            + [("00003", "00", _recent_month(), "1", "0", "0", "0", "30")])  # keeps the "data is current" check passing
    _fake_bcer(monkeypatch, drill, prod=prod)
    assert runner.run_pipeline_sources(["bcer"]) == []
    m = pd.read_sql(db.bc_well_metrics.select(), temp_pipeline).set_index("wa_num")
    one, two = m.loc["00001"], m.loc["00002"]
    assert (one.spud_date, one.rig_release_date, one.drill_days, one.td_m) == ("2023-01-01", "2023-01-31", 30, 5000)
    assert (one.reach_m, one.rig, one.contractor, one.drilling_events, one.horizontal) == (3000, "PRECISION 546", "PRECISION", 2, 1)
    assert (one.frac_stages, one.treated_m, one.frac_first, one.frac_last) == (3, 1050, "2023-03-01", "2023-03-03")
    assert (one.target_formation, one.target_top_md, one.target_top_tvd) == ("5000", 2500, 2200)
    assert (one.first_prod_month, one.prod_months, one.operator_ba) == ("2023-04", 13, "BC00010")
    assert (one.gas_6, one.gas_12, one.liquids_12, one.water_12, one.prod_days_12) == (1800, 3600, 144, 60, 360)
    assert (two.horizontal, two.drill_days, two.frac_stages) == (0, 10, 0)
    assert pd.isna(two.gas_12) and pd.isna(two.first_prod_month), "producing when the history starts: its first months are unknown"
    s = pd.read_sql(db.bc_frac_stages.select(), temp_pipeline)
    assert sorted(s.work_key) == ["000000001", "000000002", "000000003"] and s.top_m.min() == 3000



def test_bc_well_metrics_pads_and_drilling_campaigns(temp_pipeline, monkeypatch):
    """Wells whose surface points are within 60 m share a pad (chained: A-B 40 m and B-C 40 m put A and C together); a
    pad's drilling splits into campaigns where spuds are more than 120 days apart, and each campaign's days per well =
    (its last rig release - its first spud) / its wells: batch drilling makes one well's spud-to-release meaningless."""
    import pandas as pd
    from backend import db
    from backend.pipeline.common import runner
    from helpers import _bcer_drill_zip, _bcer_prod_zip
    well = lambda wa, north: ("", f"NW HZ {wa}", wa, "", "", "Y", "00010", "X", str(north), "500000")
    drill = _bcer_drill_zip(
        wells=[well("00001", 6200000), well("00002", 6200040), well("00003", 6200080), well("00004", 6300000)],
        drill_ev=[("u1", "00001", "00", "20230101", "20230120", "5000", "PRECISION 546"),
                  ("u2", "00002", "00", "20230105", "20230210", "5000", "PRECISION 546"),
                  ("u3", "00003", "00", "20250101", "20250131", "5000", "PRECISION 546"),
                  ("u4", "00004", "00", "20230101", "20230111", "5000", "ENSIGN 12")])
    _fake_bcer(monkeypatch, drill, prod=_bcer_prod_zip(new=[("00001", "00", _recent_month(), "1", "0", "0", "0", "30")]))
    assert runner.run_pipeline_sources(["bcer"]) == []
    m = pd.read_sql(db.bc_well_metrics.select(), temp_pipeline).set_index("wa_num")
    assert m.loc["00001", "pad_id"] == m.loc["00002", "pad_id"] == m.loc["00003", "pad_id"] != m.loc["00004", "pad_id"]
    assert m.loc["00001", "campaign_wells"] == m.loc["00002", "campaign_wells"] == 2
    assert m.loc["00001", "campaign_days_per_well"] == 20, "2023-01-01 to 2023-02-10 = 40 days over 2 wells"
    assert (m.loc["00003", "campaign_wells"], m.loc["00003", "campaign_days_per_well"]) == (1, 30), "two years later"
    assert (m.loc["00004", "campaign_wells"], m.loc["00004", "campaign_days_per_well"]) == (1, 10)


def test_bcer_casings_one_row_per_string_with_its_cement_entries():
    """casings.csv lists a string once per cement entry: one row per string, its entries kept ("C 50 t; UNC"), numbered
    shallowest shoe first; a liner keeps its top."""
    from helpers import _bcer_drill_zip
    from backend.pipeline.step1_sources.bcer import _casings
    drill = _bcer_drill_zip(casings=[
        ("1", "00", "PROD", "114.3", "TN110S", "4641.99", "", "C", "50", "20251016"),
        ("1", "00", "PROD", "114.3", "TN110S", "4641.99", "", "UNC", "", "20251016"),
        ("1", "00", "SURF", "177.8", "J55", "615.59", "", "C", "33.4", "20251007"),
        ("2", "00", "LINE", "114.3", "L80", "2302.92", "1135", "UNC", "", "20241011")])
    c = _casings(drill)
    one = c[c.wa_num == "00001"].reset_index(drop=True)
    assert list(one.casing_type) == ["SURF", "PROD"] and list(one.seq) == [1, 2], "shallowest shoe first"
    assert one.loc[1, "cement"] == "C 50 t; UNC" and one.loc[1, "size_mm"] == 114.3 and one.loc[1, "set_date"] == "2025-10-16"
    liner = c[c.wa_num == "00002"].iloc[0]
    assert (liner.casing_type, liner.liner_top_md, liner.shoe_md) == ("LINE", 1135.0, 2302.92)
