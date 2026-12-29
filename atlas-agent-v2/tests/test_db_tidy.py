"""The update's database tidy-up (backend/db/__init__.py tidy): the WAL file emptied into the database, and the file
compacted only when enough of it is unused."""
import os


def _filled_then_emptied(tmp_path):
    from sqlalchemy import text
    from backend.db.connection import make_engine
    path = tmp_path / "t.db"
    engine = make_engine(f"sqlite:///{path}")
    with engine.begin() as conn:
        conn.execute(text("PRAGMA journal_mode = WAL"))
        conn.execute(text("CREATE TABLE t (x TEXT)"))
        conn.execute(text("INSERT INTO t VALUES (:x)"), [{"x": "y" * 500} for _ in range(4000)])
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM t"))
    return engine, str(path)


def test_tidy_compacts_a_mostly_empty_file_and_empties_the_wal(tmp_path):
    from sqlalchemy import text
    from backend.db import tidy
    engine, path = _filled_then_emptied(tmp_path)
    before = os.path.getsize(path) + os.path.getsize(path + "-wal")
    done = tidy(engine)
    assert done["compacted"] is True and done["freed_mb"] > 1
    with engine.connect() as conn:
        assert conn.execute(text("PRAGMA freelist_count")).scalar() == 0
    assert os.path.getsize(path + "-wal") == 0, "the WAL's pages written into the database"
    assert os.path.getsize(path) < before / 4


def test_tidy_leaves_a_mostly_used_file_alone(tmp_path):
    from sqlalchemy import text
    from backend.db import tidy
    engine, _ = _filled_then_emptied(tmp_path)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO t VALUES (:x)"), [{"x": "y" * 500} for _ in range(4000)])
    done = tidy(engine)
    assert done["compacted"] is False, "under 10% unused: not worth rewriting the file"


def test_tidy_does_nothing_on_other_databases():
    from backend.db import tidy

    class Other:
        class dialect:
            name = "postgresql"
    assert tidy(Other()) == {"compacted": False, "freed_mb": 0.0, "wal_mb": 0.0, "note": None}
