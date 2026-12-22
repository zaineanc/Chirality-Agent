"""The move to PostgreSQL: the copy tool (backend/db/copy_database.py) between two SQLite files always; against a real
PostgreSQL server only when ATLAS_TEST_POSTGRES_URL names one (CI's postgres job), e.g.
    ATLAS_TEST_POSTGRES_URL=postgresql+psycopg://atlas:atlas@localhost:5432/atlas_test
That database is emptied: never point it at one that matters."""
import os

import pytest
from sqlalchemy import func, select

from backend.db import company_links, get_engine, metadata, well_production
from backend.db.copy_database import copy_database

POSTGRES_URL = os.environ.get("ATLAS_TEST_POSTGRES_URL", "").strip()
needs_postgres = pytest.mark.skipif(not POSTGRES_URL, reason="set ATLAS_TEST_POSTGRES_URL to test against PostgreSQL")


def _source(tmp_path):
    """A SQLite database like Atlas's: a generated id, and a text column made as FLOAT by an older definition (as the
    real database's BC stage labels are), so SQLite stored the filed "1" as 1.0 and "2.5" as 2.5."""
    import sqlite3
    path = tmp_path / "source.db"
    with sqlite3.connect(path) as raw:
        raw.execute("CREATE TABLE company_links (id INTEGER PRIMARY KEY AUTOINCREMENT, source VARCHAR(50) NOT NULL, "
                    "published_name FLOAT NOT NULL, business_number VARCHAR(9), ba_code VARCHAR(10), method VARCHAR(30))")
    engine = get_engine(f"sqlite:///{path.as_posix()}")
    with engine.begin() as conn:
        conn.execute(company_links.insert(), [
            {"source": "petrinex", "published_name": "Alpha Energy Ltd.", "ba_code": "A1B2", "method": "name"},
            {"source": "bcer", "published_name": "1", "ba_code": None, "method": "name"},
            {"source": "bcer", "published_name": "2.5", "ba_code": None, "method": "name"},
        ])
    return engine


def _rows(engine, table):
    with engine.connect() as conn:
        return [dict(r) for r in conn.execute(select(table).order_by(*table.primary_key.columns)).mappings()]


def test_copy_moves_every_row_and_writes_numbers_in_text_columns_as_text(tmp_path):
    source = _source(tmp_path)
    target_url = f"sqlite:///{(tmp_path / 'target.db').as_posix()}"
    counts = copy_database(str(source.url), target_url, chunk=1, out=lambda line: None)
    target = get_engine(target_url)
    assert counts["company_links"] == 3
    assert [r["published_name"] for r in _rows(source, company_links)][1:] == [1.0, 2.5], "as the real database has"
    got = _rows(target, company_links)
    assert [r["published_name"] for r in got] == ["Alpha Energy Ltd.", "1", "2.5"]
    assert [r["id"] for r in got] == [r["id"] for r in _rows(source, company_links)], "ids kept"
    copy_database(str(source.url), target_url, out=lambda line: None)
    assert len(_rows(target, company_links)) == 3, "a rerun replaces the rows, never adds to them"


def test_copy_refuses_the_same_database_and_volumes_the_target_would_drop(tmp_path, monkeypatch):
    source = _source(tmp_path)
    with pytest.raises(ValueError, match="same database"):
        copy_database(str(source.url), str(source.url))
    monkeypatch.setenv("VOLUME_STORE", "database")  # an older install: volumes in the database
    old = get_engine(f"sqlite:///{(tmp_path / 'old.db').as_posix()}")
    with old.begin() as conn:
        conn.execute(well_production.insert(), {"well_id": "W1", "month": "2026-01", "province": "AB", "oil_m3": 1.0})
    monkeypatch.delenv("VOLUME_STORE")
    with pytest.raises(RuntimeError, match="well_production: the source holds 1 rows"):
        copy_database(str(old.url), f"sqlite:///{(tmp_path / 'new.db').as_posix()}", out=lambda line: None)


@needs_postgres
def test_postgres_takes_every_table_and_the_copy(tmp_path):
    """Every Atlas table is created on PostgreSQL; the copied rows read back the same; new rows get fresh ids."""
    from sqlalchemy import inspect
    from backend.db import optimize
    from backend.db.volume_store import LAKE_TABLES
    target = get_engine(POSTGRES_URL)
    have = set(inspect(target).get_table_names())
    assert {t.name for t in metadata.sorted_tables if t.name not in LAKE_TABLES} <= have
    assert not (set(LAKE_TABLES) & have), "the volumes stay in the Parquet lake"
    source = _source(tmp_path)
    copy_database(str(source.url), POSTGRES_URL, out=lambda line: None)
    expected = _rows(source, company_links)
    expected[1]["published_name"], expected[2]["published_name"] = "1", "2.5"
    assert _rows(target, company_links) == expected
    with target.begin() as conn:  # the sequence was moved past the copied ids: no collision
        conn.execute(company_links.insert(), {"source": "ghgrp", "published_name": "Beta Corp", "method": "name"})
        assert conn.execute(select(func.count()).select_from(company_links)).scalar() == 4
    optimize(target)
