"""The update log (backend/pipeline/update_log.py): every update's per-source result (changed / unchanged / failed, rows, new
months) kept as history, its "what's new" lines, and each source's freshness (last change, usual rhythm, overdue)."""
from datetime import datetime
from sqlalchemy import insert


def _load(conn, source, unit, at, rows):
    from backend import db
    conn.execute(db.loads.delete().where((db.loads.c.source == source) & (db.loads.c.unit == unit)))
    conn.execute(insert(db.loads), [{"source": source, "unit": unit, "loaded_at": at, "rows": rows}])


def test_update_log_records_what_changed(temp_pipeline):
    from backend.pipeline import update_log as U
    from backend.core.alerts import Failure
    with temp_pipeline.begin() as conn:
        _load(conn, "petrinex_volumetric", "2026-08", "2026-10-01T09:00:00", 1000)
        _load(conn, "ghgrp", "silver", "2026-09-30T09:00:00", 500)
        _load(conn, "bcer", "silver", "2026-10-01T09:00:00", 800)
    run = U.start(temp_pipeline, now=datetime(2026, 10, 26, 9, 0, 0))
    with temp_pipeline.begin() as conn:   # the update: September volumes arrive, GHGRP unchanged, BCER fails
        _load(conn, "petrinex_volumetric", "2026-09", "2026-10-26T09:05:00", 1100)
    failures = [Failure("bcer", "E102", "Connection failed", "download failed", "2026-10-26T09:06:00"),
                Failure("operator_summary", "E900", "Unexpected error", "boom", "2026-10-26T09:07:00")]
    steps = [{"step": "Alberta (AER)", "seconds": 61.5, "failed": True},
             {"step": "Company groups", "seconds": 4.0, "failed": False}]
    U.finish(temp_pipeline, run, failures, now=datetime(2026, 10, 26, 9, 10, 0), steps=steps)

    runs = U.history(temp_pipeline)
    assert len(runs) == 1
    last = runs[0]
    assert (last["run_id"], last["finished_at"], last["changed"], last["failed"]) == \
        ("2026-10-26T09:00:00", "2026-10-26T09:10:00", 1, 2)
    by = {s["source"]: s for s in last["sources"]}
    vol = by["petrinex_volumetric"]
    assert (vol["result"], vol["rows_before"], vol["rows_after"], vol["months_new"]) == ("changed", 1000, 2100, "2026-09")
    assert by["ghgrp"]["result"] == "unchanged"
    assert (by["bcer"]["result"], by["bcer"]["error_code"]) == ("failed", "E102")
    assert last["lines"][0] == "Sep 2026 volumes added: Petrinex volumes, Alberta"
    assert any("BC Energy Regulator failed [E102]" in line for line in last["lines"])
    assert any("Operator and company summaries failed [E900]" in line for line in last["lines"]), "steps after the sources too"
    assert last["steps"] == steps, "each step's time kept with the run"

    # a second update with nothing new
    run = U.start(temp_pipeline, now=datetime(2026, 10, 27, 9, 0, 0))
    U.finish(temp_pipeline, run, [], now=datetime(2026, 10, 27, 9, 5, 0))
    runs = U.history(temp_pipeline)
    assert [r["run_id"] for r in runs] == ["2026-10-27T09:00:00", "2026-10-26T09:00:00"], "newest first, history kept"
    assert runs[0]["lines"] == ["No new data: every source was unchanged"] and runs[0]["changed"] == 0
    assert runs[0]["steps"] == [], "a run logged without step times"


def test_step_log_times_each_step(capsys):
    from backend.pipeline.step_log import StepLog

    class Bar:
        def item(self, label):
            pass

        def advance(self):
            pass
    log = StepLog(["Company groups", "Exports"], Bar())
    failed = []
    with log.step("Company groups", failed):
        pass
    with log.step("Exports", failed):
        failed.append("exports")
    timings = log.timings()
    assert [(t["step"], t["failed"]) for t in timings] == [("Company groups", False), ("Exports", True)]
    assert all(isinstance(t["seconds"], float) and t["seconds"] >= 0 for t in timings)


def test_source_freshness_flags_overdue(temp_pipeline):
    from backend.pipeline import update_log as U
    with temp_pipeline.begin() as conn:
        _load(conn, "petrinex_volumetric", "2026-09", "2026-10-25T09:00:00", 1000)   # 1 day ago: fresh
        _load(conn, "bcer", "silver", "2026-08-01T09:00:00", 800)                      # 86 days: monthly → overdue
        _load(conn, "ghgrp", "silver", "2026-09-30T09:00:00", 500)                     # 26 days: yearly → fine
    run = U.start(temp_pipeline, now=datetime(2026, 10, 26, 9, 0, 0))
    U.finish(temp_pipeline, run, [], now=datetime(2026, 10, 26, 9, 5, 0))
    fresh = {s["source"]: s for s in U.freshness(temp_pipeline, now=datetime(2026, 10, 26, 10, 0, 0))}
    assert fresh["petrinex_volumetric"]["overdue"] is False and fresh["petrinex_volumetric"]["days_since_change"] == 1
    assert fresh["bcer"]["overdue"] is True and fresh["bcer"]["label"] == "BC Energy Regulator"
    assert fresh["ghgrp"]["overdue"] is False and fresh["ghgrp"]["expected_days"] >= 365
    assert fresh["bcer"]["last_checked"] == "2026-10-26T09:05:00", "the last update checked it"
    assert [s["source"] for s in U.freshness(temp_pipeline)][0] == "petrinex_reference", "in the update's order"


def test_update_log_never_breaks_the_update(temp_pipeline, monkeypatch):
    from backend.pipeline import update_log as U
    def broken(*a, **k):
        raise RuntimeError("database gone")
    monkeypatch.setattr(U, "_snapshot", broken)
    run = U.start(temp_pipeline)
    assert run is None
    U.finish(temp_pipeline, run, [])   # nothing recorded, nothing raised


def test_updates_endpoint(temp_pipeline, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.pipeline import update_log as U
    from backend.app import server
    run = U.start(temp_pipeline, now=datetime(2026, 10, 26, 9, 0, 0))
    U.finish(temp_pipeline, run, [], now=datetime(2026, 10, 26, 9, 5, 0))
    monkeypatch.setattr(U, "get_engine", lambda: temp_pipeline)
    body = TestClient(server.app).get("/updates").json()
    assert body["runs"][0]["run_id"] == "2026-10-26T09:00:00" and body["sources"]
    assert body["retry"] == [], "the full update checked every source and none failed"


def test_partial_update_logs_its_sources_and_retry_lists_failed_and_unchecked(temp_pipeline):
    """An update of some sources records only those (the others keep their last result); the sources to retry are the
    ones whose last result was a failure plus those no update has checked yet."""
    from backend.pipeline import update_log as U
    from backend.core.alerts import Failure
    with temp_pipeline.begin() as conn:
        _load(conn, "ghgrp", "silver", "2026-09-30T09:00:00", 500)
        _load(conn, "bcer", "silver", "2026-10-01T09:00:00", 800)
    run = U.start(temp_pipeline, now=datetime(2026, 10, 26, 9, 0, 0))   # a full update: BCER fails
    U.finish(temp_pipeline, run, [Failure("bcer", "E102", "Connection failed", "x", "2026-10-26T09:06:00")],
             now=datetime(2026, 10, 26, 9, 10, 0))
    run = U.start(temp_pipeline, now=datetime(2026, 10, 27, 9, 0, 0), sources=["ghgrp"])   # GHGRP only, unchanged
    U.finish(temp_pipeline, run, [], now=datetime(2026, 10, 27, 9, 5, 0))

    latest = U.history(temp_pipeline)[0]
    assert [s["source"] for s in latest["sources"]] == ["ghgrp"], "a partial update records only what it ran"
    assert latest["lines"] == ["No new data: every source was unchanged"]
    fresh = {s["source"]: s for s in U.freshness(temp_pipeline)}
    assert (fresh["bcer"]["last_result"], fresh["bcer"]["last_checked"]) == ("failed", "2026-10-26T09:10:00"), \
        "BCER keeps the failure of the update that last ran it"
    assert (fresh["ghgrp"]["last_result"], fresh["ghgrp"]["last_checked"]) == ("unchanged", "2026-10-27T09:05:00")
    assert fresh["sk_energy"]["last_checked"] is not None, "the full update checked every source"

    # a source the full update never reached (added since): never checked
    with temp_pipeline.begin() as conn:
        from backend import db
        conn.execute(db.update_log.delete().where(db.update_log.c.source == "sk_energy"))
    assert U.retry_sources(temp_pipeline) == ["sk_energy", "bcer"], "the failed and the never checked, in the update's order"
    assert U.covered(["petrinex_volumetric_sk", "sk_energy"]) == {"petrinex_volumetric_sk", "sk_energy"}
    assert U.covered(None) == {key for key, _, _ in U.SOURCES}


def test_an_older_update_history_gains_the_new_columns(tmp_path):
    """update_runs made before the step times and the build fingerprint (2026-12-29) gets both columns, empty, with
    its rows kept; the history then reads."""
    import sqlite3
    from backend import db
    from backend.pipeline import update_log as U
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as con:
        con.execute("CREATE TABLE update_runs (run_id VARCHAR(19) PRIMARY KEY, finished_at VARCHAR(19), "
                    "changed INTEGER NOT NULL, failed INTEGER NOT NULL, lines TEXT)")
        con.execute("INSERT INTO update_runs VALUES ('2026-12-20T09:00:00', '2026-12-20T09:30:00', 2, 0, '[\"x\"]')")
    db.get_engine.cache_clear()
    engine = db.get_engine(f"sqlite:///{path.as_posix()}")
    runs = U.history(engine)
    assert runs[0]["lines"] == ["x"] and runs[0]["steps"] == []
    assert U.last_inputs(engine) is None
    db.get_engine.cache_clear()
