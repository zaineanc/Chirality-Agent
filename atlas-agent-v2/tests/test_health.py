"""The database health check (backend/db/health.py), run after every update and by menu 14: integrity, space, journal,
disk, missing / empty / leftover tables, tables that shrank since the last check, the Parquet lake, overdue sources."""
import pytest
from sqlalchemy import insert, delete, text, select


@pytest.fixture
def engine(tmp_path, monkeypatch):
    """A throwaway database with every Atlas table (empty) and plenty of free disk."""
    from backend import db
    from backend.db import health
    monkeypatch.setattr(health, "_disk_free", lambda path: 500e9)
    return db.get_engine(f"sqlite:///{(tmp_path / 'atlas.db').as_posix()}")


def _by(report):
    return {c["check"]: c for c in report["checks"]}


def _fill(engine, n):
    from backend.db import loads
    with engine.begin() as conn:
        conn.execute(delete(loads))
        conn.execute(insert(loads), [{"source": "x", "unit": str(k), "loaded_at": "2026-11-01T00:00:00", "rows": 1}
                                     for k in range(n)])


def test_a_sound_database_passes_integrity_space_journal_and_disk(engine):
    from backend.db.health import check_database
    report = check_database(engine, store=False)
    got = _by(report)
    for name in ("integrity", "space", "journal", "disk"):
        assert got[name]["status"] == "pass", got[name]
    assert report["status"] in ("pass", "warn")


def test_empty_and_leftover_tables_are_named(engine):
    from backend.db.health import check_database
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE old_thing (x INTEGER)"))
    got = _by(check_database(engine, store=False))
    assert got["empty"]["status"] == "warn" and "ab_facility_locations" in got["empty"]["detail"]  # A-Z, the first 8 named
    assert got["leftover"]["status"] == "warn" and "old_thing" in got["leftover"]["detail"]


def test_a_table_that_shrank_since_the_last_check_warns_and_one_emptied_fails(engine):
    from backend.db.health import check_database
    _fill(engine, 5000)
    first = check_database(engine)                     # stores each table's rows
    assert _by(first)["shrank"]["status"] == "pass"
    _fill(engine, 3000)                                # -40 %, 2,000 rows
    got = _by(check_database(engine))
    assert got["shrank"]["status"] == "warn" and "loads" in got["shrank"]["detail"]
    _fill(engine, 3000)
    check_database(engine)
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM loads"))
    report = check_database(engine)
    assert _by(report)["shrank"]["status"] == "fail" and report["status"] == "fail"


def test_store_false_writes_nothing(engine):
    from backend.db import quality_checks
    from backend.db.health import check_database
    check_database(engine, store=False)
    with engine.connect() as conn:
        assert conn.execute(select(quality_checks)).first() is None
    check_database(engine)
    with engine.connect() as conn:
        assert {r.source for r in conn.execute(select(quality_checks))} == {"db_health"}


def test_an_unreadable_parquet_file_fails(engine, tmp_path, monkeypatch):
    from backend.db import health
    lake = tmp_path / "lake" / "well_production"
    lake.mkdir(parents=True)
    (lake / "2026-01.parquet").write_bytes(b"not parquet at all")
    monkeypatch.setattr(health, "_lake_dir", lambda engine: str(tmp_path / "lake"))
    got = _by(health.check_database(engine, store=False))
    assert got["lake"]["status"] == "fail" and "2026-01.parquet" in got["lake"]["detail"]


def test_little_free_disk_warns_then_fails(engine, monkeypatch):
    from backend.db import health
    monkeypatch.setattr(health, "_disk_free", lambda path: 5e9)
    assert _by(health.check_database(engine, store=False))["disk"]["status"] == "warn"
    monkeypatch.setattr(health, "_disk_free", lambda path: 1e9)
    assert _by(health.check_database(engine, store=False))["disk"]["status"] == "fail"


def test_summary_lines_lead_with_the_verdict(engine):
    from backend.db.health import check_database, summary_lines
    lines = summary_lines(check_database(engine, store=False))
    assert lines[0].startswith("[health] Database")
    assert any("empty" in line for line in lines)


def test_stored_months_and_volume_rows_must_agree(engine):
    """A month missing between the first and last stored, a month whose rows differ from its load, or a code in two
    provinces fails; a consistent store passes."""
    from backend.db import loads, volumes
    from backend.db.health import check_database
    row = {"operator_ba_id": "T001", "operator_name": "NORTHWIND", "activity_id": "PROD", "product_id": "OIL",
           "volume": 1.0, "province": "AB"}
    with engine.begin() as conn:
        conn.execute(insert(loads), [{"source": "petrinex_volumetric", "unit": m, "loaded_at": "2026-11-01", "rows": 1}
                                     for m in ("2026-01", "2026-02")])
        conn.execute(insert(volumes), [{**row, "production_month": m} for m in ("2026-01", "2026-02")])
    got = _by(check_database(engine, store=False))
    assert got["months"]["status"] == "pass" and got["volumes"]["status"] == "pass"
    with engine.begin() as conn:
        conn.execute(insert(loads), {"source": "petrinex_volumetric", "unit": "2026-04", "loaded_at": "2026-11-01", "rows": 2})
        conn.execute(insert(volumes), [{**row, "production_month": "2026-04"},
                                       {**row, "production_month": "2026-04", "province": "SK"}])
    got = _by(check_database(engine, store=False))
    assert got["months"]["status"] == "fail" and "AB 2026-03 missing" in got["months"]["detail"]
    assert "AB 2026-04: 1 rows, load recorded 2" in got["months"]["detail"]
    assert got["volumes"]["status"] == "fail"
