"""The volume store (backend/db/volume_store.py): the per-well and per-facility monthly volumes, kept in Parquet files
read with DuckDB (SQLite installs) or in the database's own tables (SQL Server / Azure SQL). Every contract test runs
on both stores, on a temp SQLite database with its lake beside it."""
import os
import pandas as pd
import pytest
from sqlalchemy import insert

from backend import db
from backend.db import volume_store as V
from backend.db import well_production, facility_volumes


def _engine(tmp_path, monkeypatch, kind=None, name="store.db"):
    if kind:
        monkeypatch.setenv("VOLUME_STORE", kind)
    else:
        monkeypatch.delenv("VOLUME_STORE", raising=False)
    monkeypatch.delenv("LAKE_DIR", raising=False)
    V.clear_store_cache()
    return db.get_engine(f"sqlite:///{(tmp_path / name).as_posix()}")


@pytest.fixture(params=["parquet", "database"])
def store(request, tmp_path, monkeypatch):
    engine = _engine(tmp_path, monkeypatch, request.param)
    assert V.store_kind(engine) == request.param
    return engine


def wells(rows):
    """well_production rows from (well_id, month, province, oil) tuples; the other columns filled."""
    return pd.DataFrame([{"well_id": w, "month": m, "province": p, "oil_m3": o, "cond_m3": 0.0, "gas_e3m3": 1.5,
                          "water_m3": None, "water_inj_m3": None, "gas_inj_e3m3": None, "steam_inj_m3": None,
                          "formation": None} for w, m, p, o in rows])


def facilities(rows):
    """facility_volumes rows from (month, facility, operator, activity, product, province, volume) tuples."""
    keys = ["production_month", "facility_id", "operator_ba_id", "activity_id", "product_id", "province", "volume"]
    return pd.DataFrame([dict(zip(keys, r)) for r in rows])


def put_wells(engine, rows):
    df = wells(rows)
    with engine.begin() as conn:
        for (p, m), part in df.groupby(["province", "month"]):
            V.replace_month(conn, well_production, p, m, part)


def read(engine, table, **kw):
    with engine.connect() as conn:
        return V.read(conn, table, **kw)


def test_replace_month_then_read_back_in_key_order(store):
    put_wells(store, [("W2", "2026-07", "AB", 2.0), ("W1", "2026-08", "AB", 3.0), ("W1", "2026-07", "AB", 1.0)])
    got = read(store, well_production)
    assert list(zip(got.well_id, got.month)) == [("W1", "2026-07"), ("W1", "2026-08"), ("W2", "2026-07")]
    assert list(got.oil_m3) == [1.0, 3.0, 2.0]
    assert list(got.columns) == [c.name for c in well_production.columns]


def test_replace_month_keeps_other_months_and_provinces(store):
    put_wells(store, [("W1", "2026-06", "AB", 1.0), ("W1", "2026-07", "AB", 2.0), ("S1", "2026-07", "SK", 5.0)])
    with store.begin() as conn:
        V.replace_month(conn, well_production, "AB", "2026-07", wells([("W1", "2026-07", "AB", 9.0)]))
    got = read(store, well_production)
    assert dict(zip(got.well_id + "|" + got.month, got.oil_m3)) == {"W1|2026-06": 1.0, "W1|2026-07": 9.0, "S1|2026-07": 5.0}


def test_replace_provinces_replaces_every_month_of_bc_only(store):
    put_wells(store, [("A1", "2026-07", "AB", 1.0), ("B1-00", "2026-06", "BC", 2.0), ("B1-00", "2026-07", "BC", 3.0)])
    with store.begin() as conn:
        V.replace_provinces(conn, well_production, ["BC"], wells([("B2-00", "2026-05", "BC", 7.0)]))
    got = read(store, well_production)
    assert sorted(zip(got.well_id, got.month)) == [("A1", "2026-07"), ("B2-00", "2026-05")]


def test_filters_equality_in_list_and_range(store):
    put_wells(store, [("BC123-00", "2026-07", "BC", 1.0), ("BC123-01", "2026-07", "BC", 2.0),
                      ("BC1234-00", "2026-07", "BC", 3.0), ("A1", "2026-07", "AB", 4.0)])
    got = read(store, well_production, columns=["well_id"], filters={"well_id": V.Range("BC123-", "BC123."),
                                                                      "province": "BC"}, distinct=True)
    assert list(got.well_id) == ["BC123-00", "BC123-01"]
    got = read(store, well_production, columns=["well_id", "oil_m3"], filters={"well_id": ["A1", "BC1234-00", "nope"]})
    assert list(got.well_id) == ["A1", "BC1234-00"]


def test_in_list_over_2100_values(store):
    ids = [f"W{i:05d}" for i in range(2500)]
    put_wells(store, [(w, "2026-07", "AB", 1.0) for w in ids])
    assert len(read(store, well_production, columns=["well_id"], filters={"well_id": ids})) == 2500


def test_distinct_and_chunks(store):
    put_wells(store, [(f"W{i}", "2026-07", "AB", 1.0) for i in range(5)])
    parts = list(read(store, well_production, columns=["well_id", "month"], chunksize=2))
    assert [len(p) for p in parts] == [2, 2, 1]
    assert list(pd.concat(parts).well_id) == [f"W{i}" for i in range(5)]
    got = read(store, well_production, columns=["month"], distinct=True)
    assert list(got.month) == ["2026-07"]


def test_empty_cases_return_typed_empty_frames(store):
    empty = read(store, well_production, columns=["well_id", "oil_m3"])
    assert len(empty) == 0 and list(empty.columns) == ["well_id", "oil_m3"]
    put_wells(store, [("W1", "2026-07", "AB", 1.0)])
    assert len(read(store, well_production, filters={"well_id": []})) == 0
    assert len(read(store, well_production, filters={"province": "SK"})) == 0
    assert list(read(store, facility_volumes, columns=["volume"]).columns) == ["volume"]
    assert list(read(store, facility_volumes, columns=["volume"], chunksize=10)) == []


def test_months_and_partitions(store):
    put_wells(store, [("W1", "2026-06", "AB", 1.0), ("W2", "2026-06", "AB", 1.0), ("S1", "2026-07", "SK", 1.0)])
    with store.connect() as conn:
        assert V.months(conn, well_production) == ["2026-06", "2026-07"]
        assert V.months(conn, well_production, province="SK") == ["2026-07"]
        assert V.partitions(conn, well_production) == {("AB", "2026-06"): 2, ("SK", "2026-07"): 1}


def test_facility_table_round_trip(store):
    rows = [("2026-07", "ABBT1", "A001", "PROD", "GAS", "AB", 10.0), ("2026-07", "ABBT1", "A001", "PROD", "OIL", "AB", 2.0)]
    with store.begin() as conn:
        V.replace_month(conn, facility_volumes, "AB", "2026-07", facilities(rows))
    got = read(store, facility_volumes, filters={"facility_id": "ABBT1", "product_id": ["OIL"]})
    assert list(got.volume) == [2.0]


def test_failed_province_swap_leaves_old_rows(tmp_path, monkeypatch):
    engine = _engine(tmp_path, monkeypatch, "parquet")
    put_wells(engine, [("B1-00", "2026-07", "BC", 1.0)])
    real = os.replace

    def broken(src, dst):
        if src.endswith(".new"):
            raise OSError("disk full")
        return real(src, dst)
    monkeypatch.setattr(V.os, "replace", broken)
    with pytest.raises(OSError):
        with engine.begin() as conn:
            V.replace_provinces(conn, well_production, ["BC"], wells([("B9-00", "2026-07", "BC", 9.0)]))
    monkeypatch.setattr(V.os, "replace", real)
    assert list(read(engine, well_production).well_id) == ["B1-00"]


def test_file_in_use_retries_then_raises(tmp_path, monkeypatch):
    engine = _engine(tmp_path, monkeypatch, "parquet")
    monkeypatch.setattr(V, "RETRY_WAIT", 0)
    put_wells(engine, [("W1", "2026-07", "AB", 1.0)])
    real, calls = os.replace, []

    def busy(fails):
        def replace(src, dst):
            calls.append(src)
            if len(calls) <= fails:
                raise PermissionError("in use")
            return real(src, dst)
        return replace
    monkeypatch.setattr(V.os, "replace", busy(2))
    put_wells(engine, [("W1", "2026-07", "AB", 2.0)])
    assert list(read(engine, well_production).oil_m3) == [2.0]
    calls.clear()
    monkeypatch.setattr(V.os, "replace", busy(99))
    with pytest.raises(PermissionError):
        put_wells(engine, [("W1", "2026-07", "AB", 3.0)])
    monkeypatch.setattr(V.os, "replace", real)
    assert list(read(engine, well_production).oil_m3) == [2.0]


def test_lake_dir_beside_the_database_and_from_env(tmp_path, monkeypatch):
    engine = _engine(tmp_path, monkeypatch, "parquet")
    assert os.path.normpath(V.lake_dir(engine)) == os.path.normpath(str(tmp_path / "lake"))
    monkeypatch.setenv("LAKE_DIR", str(tmp_path / "elsewhere"))
    assert os.path.normpath(V.lake_dir(engine)) == os.path.normpath(str(tmp_path / "elsewhere"))


def test_store_kind_rules(tmp_path, monkeypatch):
    engine = _engine(tmp_path, monkeypatch, None, "empty.db")
    assert V.store_kind(engine) == "parquet"                     # a fresh install: nothing in the database
    old = _engine(tmp_path, monkeypatch, "database", "old.db")     # an install not migrated yet: rows in the database
    with old.begin() as conn:
        conn.execute(insert(well_production), wells([("W1", "2026-07", "AB", 1.0)]).to_dict("records"))
    monkeypatch.delenv("VOLUME_STORE")
    V.clear_store_cache()
    assert V.store_kind(old) == "database"
    V.mark_ready(old, well_production, 1)
    V.mark_ready(old, facility_volumes, 0)
    V.clear_store_cache()
    assert V.store_kind(old) == "parquet"                         # migrated: both markers
    assert V.is_ready(old, well_production)
    monkeypatch.setenv("VOLUME_STORE", "database")
    V.clear_store_cache()
    assert V.store_kind(old) == "database"                        # the setting wins
    monkeypatch.delenv("VOLUME_STORE")
    assert V.kind_for_url("mssql+pyodbc://server/db") == "database"


# ── The engine and the store (Task 2) ───────────────────────────────────────────────────────────────────────────

def test_parquet_store_creates_no_volume_tables_in_sqlite(tmp_path, monkeypatch):
    from sqlalchemy import inspect as sa_inspect
    engine = _engine(tmp_path, monkeypatch, None, "fresh.db")
    names = set(sa_inspect(engine).get_table_names())
    assert "well_production" not in names and "facility_volumes" not in names
    assert "volumes" in names and "volume_facilities" in names


def test_database_store_creates_them(tmp_path, monkeypatch):
    from sqlalchemy import inspect as sa_inspect
    engine = _engine(tmp_path, monkeypatch, "database", "db.db")
    assert {"well_production", "facility_volumes"} <= set(sa_inspect(engine).get_table_names())


def test_old_install_keeps_reading_sqlite_and_warns(tmp_path, monkeypatch):
    import sqlite3
    path = tmp_path / "old.db"
    old = _engine(tmp_path, monkeypatch, "database", "old.db")      # made by the code before this change
    with old.begin() as conn:
        conn.execute(insert(well_production), wells([("W1", "2026-07", "AB", 1.0)]).to_dict("records"))
    old.dispose()
    db.get_engine.cache_clear()
    engine = _engine(tmp_path, monkeypatch, None, "old.db")         # opened by the new code, no setting
    assert V.store_kind(engine) == "database"
    assert list(read(engine, well_production).well_id) == ["W1"]
    assert not os.path.exists(tmp_path / "lake")
    assert V.not_moved(engine)
    assert sqlite3.connect(path).execute("select count(*) from well_production").fetchone()[0] == 1


def test_add_missing_keys_skips_absent_tables(tmp_path, monkeypatch):
    from backend.db.migrate import _add_missing_keys, _add_missing_columns
    engine = _engine(tmp_path, monkeypatch, None, "keys.db")
    _add_missing_keys(engine)
    _add_missing_columns(engine)


def test_data_status_warns_while_not_moved(monkeypatch):
    from backend.pipeline import data_status as run
    monkeypatch.setattr(run, "not_moved", lambda engine: True)
    _, warnings = run.data_status()
    assert V.NOT_MIGRATED_NOTE in warnings
    monkeypatch.setattr(run, "not_moved", lambda engine: False)
    _, warnings = run.data_status()
    assert V.NOT_MIGRATED_NOTE not in warnings
