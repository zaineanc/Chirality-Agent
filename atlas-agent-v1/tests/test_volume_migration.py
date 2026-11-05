"""Moving the per-well and per-facility volumes between the database and Parquet files (backend/db/volume_migration.py:
menu 12 = database → Parquet, menu 13 = Parquet → database), on temp SQLite databases."""
import os
import pandas as pd
import pytest
from sqlalchemy import inspect

from backend import db
from backend.db import volume_store as V, volume_migration as M
from backend.db import well_production, facility_volumes
from helpers import put_rows

WELLS = pd.DataFrame({"well_id": ["W1", "W1", "S1"], "month": ["2026-06", "2026-07", "2026-07"],
                      "province": ["AB", "AB", "SK"], "oil_m3": [1.0, 2.5, 4.0], "gas_e3m3": [10.0, None, 3.0]})
FACILITIES = pd.DataFrame({"production_month": ["2026-07", "2026-07"], "facility_id": ["ABBT1", "BC00000001"],
                           "operator_ba_id": ["A001", "BC00010"], "activity_id": ["PROD", "PROD"],
                           "product_id": ["OIL", "GAS"], "province": ["AB", "BC"], "volume": [5.0, 7.0]})


@pytest.fixture
def old_install(tmp_path, monkeypatch):
    """A SQLite database made before the volume store: both tables in the database, with rows; no setting."""
    monkeypatch.setenv("VOLUME_STORE", "database")
    monkeypatch.delenv("LAKE_DIR", raising=False)
    V.clear_store_cache()
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'old.db').as_posix()}")
    put_rows(engine, well_production, WELLS)
    put_rows(engine, facility_volumes, FACILITIES)
    monkeypatch.delenv("VOLUME_STORE")
    V.clear_store_cache()
    assert V.store_kind(engine) == "database"
    return engine


def rows(engine, table, kind=None):
    with engine.connect() as conn:
        return V.read(conn, table, kind=kind)


def test_copy_verifies_every_partition(old_install):
    report = M.copy_table(well_production, "database", "parquet", old_install)
    assert (report.partitions, report.rows, report.mismatches) == (3, 3, [])
    pd.testing.assert_frame_equal(rows(old_install, well_production, "parquet"),
                                  rows(old_install, well_production, "database"))
    # a file that no longer matches the database is named
    with old_install.begin() as conn:
        V.replace_month(conn, well_production, "AB", "2026-07", WELLS[(WELLS.province == "AB") & (WELLS.month == "2026-07")]
                        .assign(oil_m3=99.0), kind="parquet")
    assert M.verify_table(well_production, "database", "parquet", old_install) == ["AB 2026-07"]


def test_move_to_parquet_switches_only_after_verifying(old_install, monkeypatch):
    monkeypatch.setattr(M, "verify_table", lambda *a: ["AB 2026-07"])
    assert M.move_to_parquet(old_install, ask=lambda q: "n") is False
    V.clear_store_cache()
    assert V.store_kind(old_install) == "database" and not V.is_ready(old_install, well_production)
    assert {"well_production", "facility_volumes"} <= set(inspect(old_install).get_table_names())


def test_move_to_parquet_removes_old_tables_only_on_yes(old_install, monkeypatch):
    before = {t.name: rows(old_install, t) for t in (well_production, facility_volumes)}
    assert M.move_to_parquet(old_install, ask=lambda q: "n") is True
    assert V.store_kind(old_install) == "parquet"
    kept = {"well_production_before_parquet", "facility_volumes_before_parquet"}
    assert kept <= set(inspect(old_install).get_table_names())                     # kept on "n", renamed
    for t in (well_production, facility_volumes):
        pd.testing.assert_frame_equal(rows(old_install, t), before[t.name])
    # run again: already moved, only asks about the old tables; too little free disk: dropped, not compacted
    vacuumed = []
    monkeypatch.setattr(M, "_vacuum", lambda engine: vacuumed.append(1))
    monkeypatch.setattr(M.shutil, "disk_usage", lambda path: type("U", (), {"free": 1})())
    assert M.move_to_parquet(old_install, ask=lambda q: "y") is True
    assert not kept & set(inspect(old_install).get_table_names())
    assert vacuumed == []
    monkeypatch.setattr(M.shutil, "disk_usage", lambda path: type("U", (), {"free": 10 ** 12})())
    for t in (well_production, facility_volumes):
        pd.testing.assert_frame_equal(rows(old_install, t), before[t.name])


def test_move_to_parquet_compacts_when_there_is_room(old_install, monkeypatch):
    vacuumed = []
    monkeypatch.setattr(M, "_vacuum", lambda engine: vacuumed.append(1))
    monkeypatch.setattr(M.shutil, "disk_usage", lambda path: type("U", (), {"free": 10 ** 12})())
    assert M.move_to_parquet(old_install, ask=lambda q: "y") is True
    assert vacuumed == [1]


def test_move_to_database_round_trip(old_install):
    before = {t.name: rows(old_install, t) for t in (well_production, facility_volumes)}
    assert M.move_to_parquet(old_install, ask=lambda q: "y") is True
    assert M.move_to_database(old_install) is True
    assert not V.is_ready(old_install, well_production) and not V.is_ready(old_install, facility_volumes)
    V.clear_store_cache()
    assert V.store_kind(old_install) == "database"
    for t in (well_production, facility_volumes):
        pd.testing.assert_frame_equal(rows(old_install, t, "database"), before[t.name])


def test_fresh_install_has_nothing_to_move(tmp_path, monkeypatch):
    monkeypatch.delenv("VOLUME_STORE", raising=False)
    V.clear_store_cache()
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'fresh.db').as_posix()}")
    assert M.move_to_parquet(engine, ask=lambda q: pytest.fail("nothing to ask")) is True
    assert not os.path.exists(tmp_path / "lake")


def test_menu_options_12_13_are_locked():
    import main
    assert {"12", "13"} <= set(main.OPTIONS) and {"12", "13"} <= main.LOCKED


def test_catalog_lists_lake_tables(old_install):
    from backend.db.catalog import table_rows
    assert M.move_to_parquet(old_install, ask=lambda q: "n") is True     # old tables kept: listed as an unused copy
    listed = {r[0]: r for r in table_rows(old_install)}
    assert "Parquet" in listed["well_production"][4] and "old copy" in listed["well_production"][4]
    assert M.move_to_parquet(old_install, ask=lambda q: "y") is True
    listed = {r[0]: r for r in table_rows(old_install)}
    assert listed["well_production"][2] == 3 and "Parquet" in listed["well_production"][4]
    assert listed["facility_volumes"][2] == 2


def test_store_choice_follows_the_markers_while_atlas_runs(old_install):
    """A running Atlas (its store choice made before menu 12 ran in another process) sees the move at once, and menu
    13's removal of the markers too."""
    assert V.store_kind(old_install) == "database"
    for t in (well_production, facility_volumes):           # what menu 12 leaves, written by another process
        folder = os.path.join(V.lake_dir(old_install), t.name)
        os.makedirs(folder, exist_ok=True)
        open(os.path.join(folder, V.READY), "w").write("{}")
    assert V.store_kind(old_install) == "parquet"            # no clear_store_cache(): the markers are read each time
    os.remove(os.path.join(V.lake_dir(old_install), well_production.name, V.READY))
    os.remove(os.path.join(V.lake_dir(old_install), facility_volumes.name, V.READY))
    assert V.store_kind(old_install) == "database"


def test_kept_old_tables_are_renamed_and_never_read_again(old_install):
    """Kept on "n", the old tables are renamed, so a lost marker can't make Atlas read them (they go stale with the
    first update); "y" later removes the renamed copies."""
    assert M.move_to_parquet(old_install, ask=lambda q: "n") is True
    names = set(inspect(old_install).get_table_names())
    assert {"well_production_before_parquet", "facility_volumes_before_parquet"} <= names
    assert not {"well_production", "facility_volumes"} & names
    os.remove(os.path.join(V.lake_dir(old_install), well_production.name, V.READY))     # a marker lost
    V.clear_store_cache()
    assert V.store_kind(old_install) == "parquet"
    assert M.move_to_parquet(old_install, ask=lambda q: "y") is True
    assert not {"well_production_before_parquet", "facility_volumes_before_parquet"} & set(inspect(old_install).get_table_names())


def test_every_locked_menu_option_has_a_run_label():
    """The menu takes the run lock with the option's label: a locked option without one crashed menu 12 (KeyError)."""
    import main
    assert main.LOCKED <= set(main.RUN_LABELS), sorted(main.LOCKED - set(main.RUN_LABELS))
