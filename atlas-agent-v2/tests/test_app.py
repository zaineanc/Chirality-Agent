"""Running Atlas: the terminal menu, the web panel's API and jobs, menu 1's launcher, the shared run
lock, error codes and the error-report email, the database connection and the table listing."""
import pytest
from helpers import PROJECT


# ---------- database tables (menu 9) ----------

def test_list_tables_reads_only_and_flags_leftover_and_missing_tables(tmp_path):
    import sqlite3
    from sqlalchemy import create_engine
    from backend.db.catalog import table_rows, TABLES
    from backend.db import metadata
    assert set(TABLES) == set(metadata.tables), "every table in backend/db has a layer and a description"
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.execute("create table loads (source varchar(60), unit varchar(20), rows integer, loaded_at varchar(19))")
    con.execute("insert into loads values ('aer_incidents', 'snapshot', 2, '2026-09-27T14:37:44')")
    con.execute("create table incidents (incident_number varchar(20), ba_code varchar(10))")
    con.execute("insert into incidents values ('X1', 'T001'), ('X2', 'T001')")
    con.execute("create table old_stuff (x integer)")
    con.commit()
    con.close()
    rows = {r[0]: r for r in table_rows(create_engine(f"sqlite:///{path.as_posix()}"))}
    assert rows["incidents"][1:4] == ("Downloaded data", 2, "2026-09-27 14:37")
    assert rows["old_stuff"][1:3] == ("Not used by Atlas", 0)
    assert rows["volumes"][2] is None, "a backend/db table the database lacks is listed as not created"
    con = sqlite3.connect(path)
    names = {n for (n,) in con.execute("select name from sqlite_master where type='table'")}
    assert names == {"loads", "incidents", "old_stuff"}, "listing created nothing"
    con.close()


# ---------- web API (control panel) ----------

def test_api_status(monkeypatch):
    from fastapi.testclient import TestClient
    from backend.app import server
    from backend.core.targets import load_target_operators
    data = TestClient(server.app).get("/status").json()
    assert data["data_note"].startswith("Data: ")
    assert len(data["target_operators"]) == len(load_target_operators()), "the target list as it is (none in CI)"
    assert "requests" not in data and "report_operators" not in data, "no LLM report since 2026-11-30"


def test_api_status_keeps_publishing_lag_out_of_the_update_warnings(monkeypatch):
    from fastapi.testclient import TestClient
    from backend.pipeline import data_status as run
    from backend.app import server
    lag = run.lag_note("2026-08", "2026-09")
    assert lag.startswith("BC Energy Regulator hasn't released September 2026 yet: BC volumes end August 2026")
    assert "Nothing is wrong with Atlas" in lag and run.lag_note("2026-09", "2026-08").startswith("Petrinex hasn't released")
    stale = "AER Well Licence List is more than 30 days old; consider updating the data."
    monkeypatch.setattr(run, "data_status", lambda: ("Data: x", [lag, stale]))
    data = TestClient(server.app).get("/status").json()
    assert data["warnings"] == [stale], "only what an update can fix turns on 'Needs an update'"
    assert data["notes"] == [lag], "a publisher's lag is a note: updating can't change it"
    monkeypatch.setattr(run, "data_status", lambda: ("Data: x", [lag]))
    assert TestClient(server.app).get("/status").json()["warnings"] == []


def test_api_jobs_run_one_at_a_time(monkeypatch):
    import threading, time
    from fastapi.testclient import TestClient
    from backend.app import server
    from backend.app.routes import actions as actions_routes
    release = threading.Event()

    def slow_action(email):
        print("step one")
        release.wait(5)
        return {"failed": []}

    monkeypatch.setitem(actions_routes.ACTIONS, "update", slow_action)
    client = TestClient(server.app)
    assert client.post("/jobs", json={"kind": "nope"}).status_code == 400
    first = client.post("/jobs", json={"kind": "update"}, headers={"X-Atlas-Account": "admin"})  # updates: the admin's (routes/auth.py)
    assert first.status_code == 202 and first.json()["status"] == "running"
    second = client.post("/jobs", json={"kind": "update"}, headers={"X-Atlas-Account": "admin"})
    assert second.status_code == 409, "a second action must not start"
    release.set()
    for _ in range(50):
        job = client.get("/jobs/current").json()
        if job["status"] != "running":
            break
        time.sleep(0.1)
    assert job["status"] == "done" and job["result"] == {"failed": []} and "step one" in job["log"]


def test_api_failed_job_reports_error(monkeypatch):
    import time
    from fastapi.testclient import TestClient
    from backend.app import server
    from backend.app.routes import actions as actions_routes

    def broken(email):
        raise RuntimeError("no data")

    monkeypatch.setitem(actions_routes.ACTIONS, "report", broken)
    client = TestClient(server.app)
    client.post("/jobs", json={"kind": "report", "email": False})
    for _ in range(50):
        job = client.get("/jobs/current").json()
        if job["status"] != "running":
            break
        time.sleep(0.1)
    assert job["status"] == "failed" and job["error"] == "no data" and "Stopped: report: FAILED [E900] Unexpected error. no data" in job["log"]


def test_job_log_answers_like_a_console(monkeypatch):
    # transformers calls sys.stdout.isatty() when the embedding model loads: a report in the web panel stopped
    # with E900 "'_Tee' object has no attribute 'isatty'"
    import time, sys
    from fastapi.testclient import TestClient
    from backend.app import server
    from backend.app.routes import actions as actions_routes

    def asks_stdout(email):
        print("loading model")
        return {"tty": sys.stdout.isatty(), "encoding": sys.stdout.encoding}

    monkeypatch.setitem(actions_routes.ACTIONS, "report", asks_stdout)
    client = TestClient(server.app)
    client.post("/jobs", json={"kind": "report", "email": False})
    for _ in range(50):
        job = client.get("/jobs/current").json()
        if job["status"] != "running":
            break
        time.sleep(0.1)
    assert job["status"] == "done" and job["result"]["tty"] is False and job["result"]["encoding"]
    assert "loading model" in job["log"]


# ---------- the update's order of steps ----------

def test_update_rebuilds_operator_summary_last(monkeypatch):
    from backend.pipeline import run_update as build_db
    calls = []
    monkeypatch.setattr(build_db, "build_companies", lambda: calls.append("companies"))
    monkeypatch.setattr(build_db, "build_gold", lambda: calls.append("summary"))
    monkeypatch.setattr(build_db, "build_water_routes", lambda: calls.append("routes"))   # nor its water routes
    monkeypatch.setattr(build_db, "build_target_monthly", lambda: calls.append("monthly"))
    monkeypatch.setattr(build_db, "build_exports", lambda: calls.append("exports"))
    monkeypatch.setattr(build_db, "build_conformed_safely", lambda: True)   # never the real database's conformed tables
    monkeypatch.setattr(build_db, "prepare_map", lambda: calls.append("map") or (True, 1.0))   # nor its map cache
    monkeypatch.setattr(build_db, "optimize_database", lambda: calls.append("stats") or 1.0)   # nor its statistics
    monkeypatch.setattr(build_db, "tidy_database",                                            # nor its file
                        lambda: {"compacted": False, "freed_mb": 0.0, "wal_mb": 0.0, "note": None})
    from backend.pipeline import update_log
    monkeypatch.setattr(update_log, "start", lambda engine, sources=None: None)   # no update log written to the real database
    monkeypatch.setattr(build_db, "write_candidates", lambda: (calls.append("candidates"), ("x", 0))[1])
    healthy = {"status": "pass", "checks": []}
    monkeypatch.setattr(build_db, "check_health", lambda: calls.append("health") or healthy)   # nor its health check
    assert build_db.update_all_sources(keys=["nothing"]) == []
    assert calls == ["companies", "candidates", "summary", "routes", "monthly", "stats", "exports", "map", "health"], \
        "companies and their suggestions first; the planner's statistics once every table is written; then the exports " \
        "and the map's cache from the final data; the health check last"
    # a database that fails its health check is a failure of the update; a warning isn't
    monkeypatch.setattr(build_db, "check_health", lambda: {"status": "fail", "checks": [
        {"check": "integrity", "status": "fail", "value": "", "detail": "page 3 broken"}]})
    assert build_db.update_all_sources(keys=["nothing"]) == ["db_health"]
    monkeypatch.setattr(build_db, "check_health", lambda: {"status": "warn", "checks": []})
    assert build_db.update_all_sources(keys=["nothing"]) == []
    monkeypatch.setattr(build_db, "check_health", lambda: healthy)

    def fail():
        raise ValueError("boom")
    monkeypatch.setattr(build_db, "build_gold", fail)
    assert build_db.update_all_sources(keys=["nothing"]) == ["operator_summary"]
    monkeypatch.setattr(build_db, "build_companies", fail)
    assert build_db.update_all_sources(keys=["nothing"]) == ["companies", "operator_summary"]
    monkeypatch.setattr(build_db, "build_target_monthly", fail)
    assert build_db.update_all_sources(keys=["nothing"]) == ["companies", "operator_summary", "target_monthly"]
    monkeypatch.setattr(build_db, "prepare_map", fail)   # a map that can't be built is a failure, the update goes on
    assert build_db.update_all_sources(keys=["nothing"]) == ["companies", "operator_summary", "target_monthly", "map_cache"]



def test_update_runs_only_the_sources_named(monkeypatch):
    """Sources named one by one (the update log's names): only those run, each through its own step; the later steps
    (company groups, summaries...) always run."""
    from backend.pipeline import run_update as build_db
    from backend.pipeline import update_log
    calls = []
    for name in ("build_companies", "build_gold", "build_water_routes", "build_target_monthly", "build_exports"):
        monkeypatch.setattr(build_db, name, lambda name=name: calls.append(name))
    monkeypatch.setattr(build_db, "build_conformed_safely", lambda: calls.append("conformed") or True)
    monkeypatch.setattr(build_db, "prepare_map", lambda: (False, 0.1))   # never the real database's map cache
    monkeypatch.setattr(build_db, "optimize_database", lambda: 0.1)        # nor its statistics
    monkeypatch.setattr(build_db, "tidy_database", lambda: {"compacted": False, "freed_mb": 0.0, "wal_mb": 0.0, "note": None})
    monkeypatch.setattr(build_db, "check_health", lambda: {"status": "pass", "checks": []})   # nor its health check
    monkeypatch.setattr(build_db, "write_candidates", lambda: ("x", 0))
    monkeypatch.setattr(build_db, "update_petrinex_reference", lambda: calls.append("reference lists"))
    monkeypatch.setattr(build_db, "update_volumetric", lambda province: calls.append(f"volumes {province}") and [])
    monkeypatch.setattr(build_db, "update_aer", lambda keys=None: calls.append(f"aer {keys}") or [])
    monkeypatch.setattr(build_db, "run_pipeline_sources",
                        lambda keys=None, label=None: calls.append(f"pipeline {keys}") or [k for k in keys if k == "sk_energy"])
    monkeypatch.setattr(update_log, "start", lambda engine, sources=None: None)
    failed = build_db.update_all_sources(keys=["sk_energy", "aer_incidents", "petrinex_volumetric_sk", "bcer"])
    assert failed == ["sk_energy"]
    assert calls[:4] == ["volumes SK", "aer ['aer_incidents']", "pipeline ['sk_energy']", "pipeline ['bcer']"], \
        "Petrinex, then Alberta, Saskatchewan, British Columbia"
    assert "build_gold" in calls and "reference lists" not in calls
    calls.clear()
    build_db.update_all_sources(keys=["petrinex_reference", "aer_spatial", "aer_incidents"])
    assert calls[:3] == ["reference lists", "aer ['aer_incidents']", "pipeline ['aer_spatial']"], \
        "the AER snapshots open the Alberta step"


def test_update_job_takes_sources(monkeypatch):
    """The web panel's update can name sources; unknown names are refused before anything starts."""
    from fastapi.testclient import TestClient
    from backend.app import server
    from backend.app.routes import actions as actions_routes
    asked = []
    monkeypatch.setattr(actions_routes, "_update_data", lambda sources=None: asked.append(sources) or {"failed": []})
    client = TestClient(server.app)
    assert client.post("/jobs", json={"kind": "update", "email": False, "sources": ["nope"]}, headers={"X-Atlas-Account": "admin"}).status_code == 400
    assert client.post("/jobs", json={"kind": "update", "email": False, "sources": ["bcer", "sk_energy"]}, headers={"X-Atlas-Account": "admin"}).status_code == 202
    for _ in range(50):
        if asked:
            break
        import time
        time.sleep(0.1)
    assert asked == [["bcer", "sk_energy"]]

# ---------- menu 1: backend first, then frontend ----------

class _FakeProcess:
    def __init__(self, exit_code=None):
        self.exit_code = exit_code

    def poll(self):
        return self.exit_code

    def wait(self):
        return self.exit_code


def test_wait_for_backend(monkeypatch):
    import requests
    from backend.app import launcher as R
    answers = iter([requests.ConnectionError("not yet"), requests.ConnectionError("not yet")])

    class Ok:
        ok = True

    def fake_get(url, timeout):
        try:
            raise next(answers)
        except StopIteration:
            return Ok()

    monkeypatch.setattr(R.requests, "get", fake_get)
    assert R.wait_for_backend(_FakeProcess(), timeout=5, interval=0) is True, "ready after two refused attempts"
    assert R.wait_for_backend(_FakeProcess(exit_code=1), timeout=5, interval=0) is False, "backend crashed"
    monkeypatch.setattr(R.requests, "get", lambda url, timeout: (_ for _ in ()).throw(requests.ConnectionError()))
    assert R.wait_for_backend(_FakeProcess(), timeout=0.2, interval=0.05) is False, "never answered: timed out"


def test_menu2_refuses_when_port_is_taken(monkeypatch, capsys):
    from backend.app import launcher as R
    monkeypatch.setattr(R, "_has_node_modules", lambda folder: True)   # a checkout without npm install (CI) too
    monkeypatch.setattr(R, "_port_in_use", lambda host, port: True)
    monkeypatch.setattr(R.subprocess, "Popen", lambda *a, **k: pytest.fail("must not start anything"))
    R.startup_frontend_and_backend()
    assert "already in use" in capsys.readouterr().out


def test_menu2_does_not_start_frontend_if_backend_fails(monkeypatch, capsys):
    from backend.app import launcher as R
    started = []

    def fake_popen(cmd, **kwargs):
        started.append(cmd)
        return _FakeProcess(exit_code=1)  # the backend exits at once

    monkeypatch.setattr(R, "_has_node_modules", lambda folder: True)
    monkeypatch.setattr(R, "_port_in_use", lambda host, port: False)
    monkeypatch.setattr(R.subprocess, "Popen", fake_popen)
    R.startup_frontend_and_backend()
    assert len(started) == 1 and "uvicorn" in started[0], "only the backend was started"
    assert "the frontend was not started" in capsys.readouterr().out


def _frontend(tmp_path, built=True):
    """A made-up frontend folder: src and package.json, and (built) a build whose index.html is newer."""
    import os
    import time
    front = tmp_path / "frontend"
    (front / "src").mkdir(parents=True)
    (front / "node_modules").mkdir()
    (front / "src" / "App.js").write_text("app")
    (front / "package.json").write_text("{}")
    if built:
        (front / "build").mkdir()
        (front / "build" / "index.html").write_text("<html>Atlas</html>")
        later = time.time() + 5
        os.utime(front / "build" / "index.html", (later, later))
    return front


def test_build_is_stale_when_missing_or_older_than_the_code(tmp_path):
    import os
    import time
    from backend.app import launcher as R
    assert R.build_is_stale(str(_frontend(tmp_path / "a", built=False))) is True, "no build yet"
    front = _frontend(tmp_path / "b")
    assert R.build_is_stale(str(front)) is False, "built after the last code change"
    later = time.time() + 60
    os.utime(front / "src" / "App.js", (later, later))
    assert R.build_is_stale(str(front)) is True, "the code changed since the build"


def test_menu2_builds_when_stale_then_serves_one_app_without_reload(tmp_path, monkeypatch, capsys):
    """Menu 1: build the frontend only when it is out of date, then start one backend (no --reload) that serves it;
    the browser opens on the backend's address."""
    from backend.app import launcher as R
    front = _frontend(tmp_path, built=False)
    monkeypatch.setattr(R, "FRONTEND", str(front))
    monkeypatch.setattr(R, "_port_in_use", lambda host, port: False)
    monkeypatch.setattr(R, "wait_for_backend", lambda process: True)
    opened, built, started = [], [], []
    monkeypatch.setattr(R.webbrowser, "open", opened.append)

    class Done:
        returncode = 0
    monkeypatch.setattr(R.subprocess, "run", lambda cmd, **kw: built.append(cmd) or Done())
    monkeypatch.setattr(R.subprocess, "Popen", lambda cmd, **kw: started.append(cmd) or _FakeProcess(exit_code=0))
    R.start_app()
    assert built == ["npm run build"], "out of date: built first"
    assert len(started) == 1 and "uvicorn" in started[0] and "--reload" not in started[0], "one backend, no reload"
    assert opened == [f"http://localhost:{R.BACKEND_PORT}"]
    assert f"http://localhost:{R.BACKEND_PORT}" in capsys.readouterr().out

    built.clear()
    (front / "build").mkdir()
    (front / "build" / "index.html").write_text("<html></html>")
    import os
    import time
    later = time.time() + 5
    os.utime(front / "build" / "index.html", (later, later))
    R.start_app()
    assert built == [], "up to date: not built again"


def test_menu2_stops_when_the_build_fails(tmp_path, monkeypatch, capsys):
    from backend.app import launcher as R
    monkeypatch.setattr(R, "FRONTEND", str(_frontend(tmp_path, built=False)))
    monkeypatch.setattr(R, "_port_in_use", lambda host, port: False)

    class Failed:
        returncode = 1
    monkeypatch.setattr(R.subprocess, "run", lambda cmd, **kw: Failed())
    monkeypatch.setattr(R.subprocess, "Popen", lambda *a, **k: pytest.fail("must not start the backend"))
    R.start_app()
    assert "build failed" in capsys.readouterr().out.lower()


def test_backend_serves_the_built_app_next_to_its_endpoints(tmp_path):
    """The built frontend is served at / by the backend; the backend's own endpoints still answer."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from backend.app import server
    build = tmp_path / "build"
    (build / "static" / "js").mkdir(parents=True)
    (build / "index.html").write_text("<html>Atlas</html>")
    (build / "static" / "js" / "main.js").write_text("console.log(1)")
    app = FastAPI()
    app.get("/jobs/current")(lambda: {"job": None})
    assert server.mount_frontend(app, str(build)) is True
    client = TestClient(app)
    assert "Atlas" in client.get("/").text
    assert client.get("/static/js/main.js").text == "console.log(1)"
    assert client.get("/jobs/current").json() == {"job": None}, "the endpoints come first"
    assert server.mount_frontend(FastAPI(), str(tmp_path / "missing")) is False, "no build: nothing mounted"


def test_engine_is_made_once_and_statistics_refresh_every_time(tmp_path):
    """get_engine() keeps one engine per address (each web request asks for it: a new engine each time re-checked every
    table and opened a new connection), while optimize() runs ANALYZE whenever it is called (every update)."""
    from backend import db
    url = f"sqlite:///{(tmp_path / 'atlas.db').as_posix()}"
    assert db.get_engine(url) is db.get_engine(url)
    assert not hasattr(db.optimize, "cache_clear"), "optimize() must not be cached: a second update would skip it"


def test_tables_made_without_keys_get_them_in_place(tmp_path, monkeypatch):
    """A table stored before its primary key was declared is rebuilt with the key, its rows and indexes kept (a row
    repeating a key left out); run again it does nothing; and a failure part-way leaves the table exactly as it was."""
    import sqlite3
    from sqlalchemy import text
    from backend import db
    from backend.db.connection import make_engine
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)   # the old layout: no key
    con.execute("CREATE TABLE well_licences (licence_number VARCHAR(20) NOT NULL, ba_code VARCHAR(10) NOT NULL, "
                "licence_status VARCHAR(40), licence_status_date VARCHAR(10))")
    con.execute("CREATE INDEX ix_well_licences_ba ON well_licences (ba_code)")
    con.executemany("INSERT INTO well_licences VALUES (?, ?, ?, ?)",
                    [("0001", "A1", "Issued", None), ("0002", "A2", None, None), ("0002", "A3", None, None)])
    con.commit()
    con.close()
    engine = make_engine(f"sqlite:///{path.as_posix()}")
    from sqlalchemy import Table
    real_create = Table.create
    monkeypatch.setattr(Table, "create", lambda self, *a, **k: (_ for _ in ()).throw(RuntimeError("disk full")))
    try:
        db._add_missing_keys(engine)
    except RuntimeError:
        pass
    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM well_licences")).scalar() == 3, "a failure changes nothing"
        names = [r[0] for r in conn.execute(text("SELECT name FROM sqlite_master")).all()]
        assert not [n for n in names if n.endswith("__old")], "no table left under its temporary name"
    monkeypatch.setattr(Table, "create", real_create)
    db._add_missing_keys(engine)
    with engine.connect() as conn:
        pk = [r[1] for r in sorted(conn.execute(text("PRAGMA table_info(well_licences)")).all(), key=lambda r: r[5]) if r[5]]
        assert pk == ["licence_number"]
        assert conn.execute(text("SELECT COUNT(*) FROM well_licences")).scalar() == 2, "the repeated licence left out"
        assert "ix_well_licences_ba" in [r[1] for r in conn.execute(text("PRAGMA index_list(well_licences)")).all()]
    db._add_missing_keys(engine)   # nothing left to do
    assert db.unique_rows(db.incidents, __import__("pandas").DataFrame(
        {"incident_number": ["1", "1", "2"], "ba_code": ["A", "B", "C"]})).ba_code.tolist() == ["B", "C"]


def test_text_columns_made_as_numbers_become_text_in_place(tmp_path):
    """A text column an older definition made FLOAT (the BC stage labels before rules_version 2) is rebuilt as text:
    whole numbers SQLite turned into 1.0 back to "1", other values as they read; run again it does nothing."""
    import sqlite3
    from sqlalchemy import text
    from backend import db
    from backend.db.connection import make_engine
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as con:
        con.execute("CREATE TABLE company_links (id INTEGER PRIMARY KEY AUTOINCREMENT, source VARCHAR(50) NOT NULL, "
                    "published_name FLOAT NOT NULL, business_number VARCHAR(9), ba_code VARCHAR(10), method VARCHAR(30))")
        con.executemany("INSERT INTO company_links (source, published_name, method) VALUES ('bcer', ?, 'name')",
                        [("3",), ("2.5",), ("DFIT",)])
    engine = make_engine(f"sqlite:///{path.as_posix()}")
    db._fix_text_columns(engine)
    with engine.connect() as conn:
        types = {r[1]: r[2] for r in conn.execute(text("PRAGMA table_info(company_links)")).all()}
        assert types["published_name"] == "VARCHAR(300)"
        got = conn.execute(text("SELECT published_name, typeof(published_name) FROM company_links ORDER BY id")).all()
        assert got == [("3", "text"), ("2.5", "text"), ("DFIT", "text")]
    db._fix_text_columns(engine)   # nothing left to do
    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM company_links")).scalar() == 3


def test_sqlite_opens_in_wal_mode_and_statistics_are_kept(tmp_path):
    """Atlas's SQLite engines use WAL (readers aren't blocked while an update writes), wait for a lock instead of failing
    at once, and optimize() leaves the planner statistics for every table."""
    from sqlalchemy import text
    from backend import db
    from backend.db.connection import make_engine
    engine = make_engine(f"sqlite:///{tmp_path / 'atlas.db'}")
    with engine.connect() as conn:
        assert conn.execute(text("pragma journal_mode")).scalar() == "wal"
        assert conn.execute(text("pragma busy_timeout")).scalar() >= 30000
        assert conn.execute(text("pragma synchronous")).scalar() == 1, "NORMAL: safe with WAL"
    db.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(db.loads.insert(), [{"source": "x", "unit": "u", "loaded_at": "2026-10-30", "rows": 1}])
    seconds = db.optimize(engine)
    with engine.connect() as conn:
        assert seconds >= 0 and conn.execute(text("select count(*) from sqlite_stat1")).scalar() > 0


# ---------- database connection (no server, no network: connection strings, settings checks, schema) ----------

def _db(**env):
    from backend.db.connection import DatabaseSettings
    return DatabaseSettings.from_env(env)


def test_database_defaults_to_the_local_sqlite_file():
    from backend.db.connection import database_url, problems, LOCAL_SQLITE_URL, describe
    s = _db()
    assert s.type == "sqlite" and problems(s) == [] and database_url(s) == LOCAL_SQLITE_URL
    assert describe(s).startswith("Local SQLite file") and LOCAL_SQLITE_URL.endswith("data/atlas.db")
    assert database_url(_db(DATABASE_URL="postgresql+psycopg://u:p@h/db")) == "postgresql+psycopg://u:p@h/db", \
        "DATABASE_URL overrides everything"


def test_sql_server_connection_strings_are_encrypted_and_escaped():
    from backend.db.connection import odbc_connection_string
    azure = odbc_connection_string(_db(DB_TYPE="azure_sql", DB_SERVER="atlas.database.windows.net", DB_NAME="atlas",
                                       DB_AUTH="sql", DB_USER="atlas_app", DB_PASSWORD="p;a}ss"))
    parts = azure.split(";")
    assert parts[0] == "Driver={ODBC Driver 18 for SQL Server}" and "Server=tcp:atlas.database.windows.net,1433" in parts
    assert {"Encrypt=yes", "TrustServerCertificate=no", "UID=atlas_app", "Database=atlas"} <= set(parts)
    assert azure.endswith("PWD={p;a}}ss}"), "a ; or } in a password is wrapped in braces, } doubled"
    mfa = odbc_connection_string(_db(DB_TYPE="azure_sql", DB_SERVER="a.database.windows.net", DB_PORT="1444",
                                     DB_NAME="m", DB_AUTH="entra_mfa", DB_USER="zaine@example.com"))
    assert "Authentication=ActiveDirectoryInteractive" in mfa and "PWD" not in mfa and "Server=tcp:a.database.windows.net,1444" in mfa
    msi = odbc_connection_string(_db(DB_TYPE="azure_sql", DB_SERVER="a", DB_NAME="m", DB_AUTH="entra_managed_identity"))
    assert "Authentication=ActiveDirectoryMsi" in msi and "UID" not in msi, "system-assigned identity: no client ID"
    win = odbc_connection_string(_db(DB_TYPE="sqlserver", DB_SERVER=r"sql01\SQLEXPRESS", DB_NAME="m", DB_AUTH="windows",
                                     DB_USER="ignored", DB_TRUST_SERVER_CERTIFICATE="yes"))
    assert r"Server=sql01\SQLEXPRESS;" in win and "Trusted_Connection=yes" in win and "UID" not in win
    assert "TrustServerCertificate=yes" in win and "Encrypt=yes" in win, "still encrypted when the certificate isn't checked"


def test_database_settings_problems_name_the_setting_to_fix():
    from backend.db.connection import problems, database_url
    assert problems(_db(DB_TYPE="oracle")) == ["DB_TYPE='oracle' is not one of: sqlite, sqlserver, azure_sql, postgres"]
    found = problems(_db(DB_TYPE="sqlserver", DB_AUTH="sql", DB_USER="u"))
    assert found == ["DB_SERVER is not set", "DB_NAME is not set", "DB_PASSWORD is not set (needed for DB_AUTH=sql)"]
    base = dict(DB_TYPE="azure_sql", DB_SERVER="a.database.windows.net", DB_NAME="m")
    assert "doesn't work with Azure SQL Database" in problems(_db(**base, DB_AUTH="windows"))[0]
    assert "doesn't use one" in problems(_db(**base, DB_AUTH="entra_integrated", DB_PASSWORD="x"))[0]
    assert "isn't needed for Azure SQL" in problems(_db(**base, DB_AUTH="entra_integrated", DB_TRUST_SERVER_CERTIFICATE="yes"))[0]
    assert "not one of" in problems(_db(**base, DB_AUTH="kerberos"))[0]
    assert problems(_db(**base, DB_AUTH="entra_service_principal", DB_USER="app-id", DB_PASSWORD="secret")) == []
    with pytest.raises(ValueError, match="DB_SERVER is not set"):
        database_url(_db(DB_TYPE="sqlserver", DB_NAME="m", DB_AUTH="windows"))


def test_database_description_never_shows_a_password():
    from backend.db.connection import describe
    s = _db(DB_TYPE="azure_sql", DB_SERVER="a.database.windows.net", DB_NAME="m", DB_AUTH="sql", DB_USER="u",
            DB_PASSWORD="hunter2secret")
    assert "hunter2secret" not in describe(s) and "hunter2secret" not in repr(s)
    assert describe(s) == "Azure SQL Database a.database.windows.net / m (SQL Server Authentication as u)"
    for url in ("mssql+pyodbc://u:hunter2secret@host/db?driver=ODBC+Driver+18+for+SQL+Server",
                "mssql+pyodbc:///?odbc_connect=Driver%3D%7BODBC%7D%3BPWD%3Dhunter2secret%3BUID%3Du",
                "mssql+pyodbc:///?odbc_connect=Driver={ODBC};PWD=hunter2secret;UID=u"):
        assert "hunter2secret" not in describe(_db(DATABASE_URL=url)), url


def test_postgres_settings_build_a_psycopg_url_and_hide_the_password(monkeypatch):
    import sys
    from backend.db.connection import database_url, describe, engine_options, make_engine, problems
    assert problems(_db(DB_TYPE="postgres", DB_SERVER="db", DB_NAME="atlas")) == [
        "DB_USER is not set (PostgreSQL signs in with a user and password)",
        "DB_PASSWORD is not set (PostgreSQL signs in with a user and password)"]
    s = _db(DB_TYPE="postgres", DB_SERVER="db", DB_PORT="5432", DB_NAME="atlas", DB_USER="atlas",
            DB_PASSWORD="p@ss/w:rd", DB_AUTH="windows")  # DB_AUTH is SQL Server's: ignored here
    assert problems(s) == []
    url = database_url(s)
    assert url.drivername == "postgresql+psycopg" and (url.host, url.port, url.database) == ("db", 5432, "atlas")
    assert url.password == "p@ss/w:rd", "special characters survive (the URL escapes them)"
    assert describe(s) == "PostgreSQL db:5432 / atlas (as atlas)" and "p@ss" not in describe(s)
    assert engine_options(url, s)["pool_pre_ping"]
    monkeypatch.setitem(sys.modules, "psycopg", None)  # as if not installed
    with pytest.raises(RuntimeError, match="requirements-postgres.txt"):
        make_engine(settings=s)


def test_sql_server_engine_needs_pyodbc_and_uses_bulk_inserts(monkeypatch):
    import sys
    from backend.db.connection import make_engine, engine_options, database_url
    s = _db(DB_TYPE="azure_sql", DB_SERVER="a.database.windows.net", DB_NAME="m", DB_AUTH="entra_integrated", DB_TIMEOUT="60")
    options = engine_options(database_url(s), s)
    assert options["fast_executemany"] and options["pool_pre_ping"] and options["connect_args"] == {"timeout": 60}
    assert engine_options("sqlite:///x.db") == {}
    monkeypatch.setitem(sys.modules, "pyodbc", None)  # as if not installed
    with pytest.raises(RuntimeError, match="requirements-sqlserver.txt"):
        make_engine(settings=s)


def test_schema_compiles_for_sql_server():
    """Every table must also work on SQL Server / Azure SQL: text in keys and indexes needs a length (VARCHAR(max)
    can't be indexed), key sizes within SQL Server's limits (900 bytes clustered, 1,700 other), no reserved words."""
    from sqlalchemy import String
    from sqlalchemy.schema import CreateTable, CreateIndex
    from sqlalchemy.dialects import mssql
    from sqlalchemy.dialects.mssql.base import RESERVED_WORDS
    from backend.db import metadata
    dialect = mssql.dialect()

    def key_bytes(column):  # a String's declared length; 8 bytes for any other type
        if isinstance(column.type, String):
            return column.type.length
        return 8

    for table in metadata.sorted_tables:
        str(CreateTable(table).compile(dialect=dialect))
        for index in table.indexes:
            str(CreateIndex(index).compile(dialect=dialect))
        keys = [("primary key", list(table.primary_key.columns), 900)] + \
               [(i.name, list(i.columns), 1700) for i in table.indexes]
        for name, columns, limit in keys:
            for c in columns:
                assert not (isinstance(c.type, String) and c.type.length is None), f"{table.name}.{c.name} needs a length"
            size = sum(key_bytes(c) for c in columns)
            assert size <= limit, f"{table.name} {name}: {size} bytes"
        assert not [c.name for c in table.columns if c.name.lower() in RESERVED_WORDS], table.name


def test_check_connection_on_a_local_file(tmp_path, capsys):
    from backend.db.connection import check_connection
    from backend.db import get_engine
    url = f"sqlite:///{(tmp_path / 'check.db').as_posix()}"
    assert check_connection(_db(DATABASE_URL=url)) and "No Atlas tables yet" in capsys.readouterr().out
    get_engine(url)  # creates every table
    assert check_connection(_db(DATABASE_URL=url))
    out = capsys.readouterr().out
    assert "[ok] Connected" in out and " of " in out and "Atlas tables exist" in out
    assert not check_connection(_db(DB_TYPE="sqlserver")) and "DB_SERVER is not set" in capsys.readouterr().out


# ---------- failures: error codes, end-of-run summary, the emailed error report (no real email) ----------

def _wait_for_job():
    import time
    from backend.app import jobs
    for _ in range(200):
        if jobs.current()["status"] != "running":
            return jobs.current()
        time.sleep(0.05)
    pytest.fail("job didn't finish")


def test_errors_get_codes():
    import smtplib, sqlite3, zipfile
    import requests
    from sqlalchemy.exc import OperationalError
    from backend.core import alerts
    from backend.pipeline.common.quality import QualityError
    response = requests.Response()
    response.status_code = 403
    cases = {
        "E101": requests.exceptions.ReadTimeout("read timed out"),
        "E102": requests.exceptions.ConnectionError("no route"),
        "E103": requests.exceptions.HTTPError("403 Forbidden", response=response),
        "E201": QualityError("quality checks failed: well events"),
        "E202": zipfile.BadZipFile("not a zip"),
        "E301": OperationalError("insert", {}, sqlite3.OperationalError("database is locked")),
        "E302": OperationalError("select", {}, sqlite3.OperationalError("no such table: x")),
        "E303": PermissionError("file in use"),
        "E601": smtplib.SMTPAuthenticationError(535, b"bad password"),
        "E701": alerts.AtlasError("E701", "No data has been ingested yet"),
        "E900": ZeroDivisionError("x"),
    }
    for code, error in cases.items():
        assert alerts.classify(error) == code, (code, type(error).__name__)
    assert set(alerts.CODES) >= set(cases) and all(len(v) == 2 for v in alerts.CODES.values())
    assert isinstance(alerts.AtlasError("E701", "x"), RuntimeError), "callers catching RuntimeError still work"


def test_failures_are_recorded_and_summarized(monkeypatch):
    from backend.core import alerts
    from backend.pipeline.step1_sources import aer

    def slow(key):
        raise TimeoutError("AER slow")
    alerts.start_run()
    key = next(iter(aer.DATASETS))
    monkeypatch.setattr(aer, "update_dataset", slow)
    assert aer.update_aer([key]) == [key], "the source fails, the run goes on"
    [failure] = alerts.failures()
    assert (failure.source, failure.code, failure.message) == (key, "E101", "AER slow")
    lines = alerts.summary_lines()
    assert lines[0].startswith("1 failure(s)") and "[E101]" in lines[1] and lines[-1].startswith("  E101: The site is slow")
    alerts.start_run()
    assert alerts.failures() == [] and alerts.summary_lines() == ["No failures."]


def test_error_report_email_holds_error_details_only(monkeypatch):
    from backend.core import alerts
    sent = []

    class FakeSMTP:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self):
            pass

        def login(self, user, password):
            sent.append(("login", user))

        def sendmail(self, sender, to, message):
            sent.append((sender, to, message))

    monkeypatch.setattr(alerts.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(alerts, "SENDER_EMAIL", "atlas@example.com")
    monkeypatch.setattr(alerts, "GMAIL_APP_PASSWORD", "x")
    monkeypatch.setattr(alerts, "ALERT_EMAIL", "me@example.org")  # outside EMAIL_ALLOWED_DOMAINS on purpose
    alerts.start_run()
    alerts.record("aer_incidents", TimeoutError("AER slow"))
    alerts.record("exports", alerts.AtlasError("E202", "a column was renamed"))
    alerts.send_alert(alerts.failures(), "update (menu 3)")
    sender, to, message = sent[-1]
    assert (sender, to) == ("atlas@example.com", "me@example.org")
    assert "Subject: Atlas: 2 failure(s) in update (menu 3)" in message and "(E101, E202)" in message
    subject, body = alerts.build_alert(alerts.failures(), "x")
    assert "aer_incidents: FAILED [E101]" in body and "E202: Atlas couldn't read the file" in body

    monkeypatch.setattr(alerts, "ALERT_EMAIL", "")
    with pytest.raises(alerts.AtlasError, match="ALERT_EMAIL"):
        alerts.send_alert(alerts.failures(), "x")


def test_end_of_run_offers_the_error_report(monkeypatch, capsys):
    import types
    from backend.core import alerts
    sent = []
    monkeypatch.setattr(alerts, "send_alert", lambda items, label: sent.append((len(items), label)))
    monkeypatch.setattr(alerts, "alert_configured", lambda: True)
    monkeypatch.setattr(alerts, "ALERT_EMAIL", "me@example.org")
    monkeypatch.setattr(alerts.sys, "stdin", types.SimpleNamespace(isatty=lambda: True))
    alerts.start_run()
    alerts.finish_run("update (menu 3)", ask=lambda prompt: pytest.fail("no failures: no question"))
    assert "No failures." in capsys.readouterr().out
    alerts.record("ghgrp", TimeoutError("slow"))
    alerts.finish_run("update (menu 3)", ask=lambda prompt: "")      # Enter = yes
    alerts.finish_run("update (menu 3)", ask=lambda prompt: "n")
    assert sent == [(1, "update (menu 3)")]
    monkeypatch.setattr(alerts.sys, "stdin", types.SimpleNamespace(isatty=lambda: False))
    alerts.finish_run("update (menu 3)", ask=lambda prompt: pytest.fail("not interactive: no question"))
    assert "Not interactive" in capsys.readouterr().out and len(sent) == 1


def test_menu_records_a_stopped_export(monkeypatch, capsys):
    import main
    from backend.core import alerts
    from backend.pipeline.step4_summaries import operator_summary
    asked = []

    def stopped(*args, **kwargs):
        raise alerts.AtlasError("E701", "No data has been ingested yet")
    replies = iter(["5", "y", "q"])  # the option, yes to "Continue?", then quit at the menu
    monkeypatch.setattr("builtins.input", lambda prompt="": next(replies))
    monkeypatch.setattr(operator_summary, "export_csv", stopped)
    monkeypatch.setattr(alerts, "finish_run", lambda label, ask=None: asked.append((label, [f.code for f in alerts.failures()])))
    main.main()
    assert "Stopped: export: FAILED [E701] No data yet." in capsys.readouterr().out
    assert asked == [("export (menu 5)", ["E701"])]


def test_web_job_failures_and_error_report(monkeypatch):
    from fastapi.testclient import TestClient
    from backend.core import alerts
    from backend.app import jobs, server
    sent = []
    monkeypatch.setattr(alerts, "send_alert", lambda items, label: sent.append(([f.code for f in items], label)))
    monkeypatch.setattr(alerts, "alert_configured", lambda: True)
    monkeypatch.setattr(alerts, "ALERT_EMAIL", "me@example.org")
    monkeypatch.setattr(jobs, "_job", None)

    def update():
        alerts.record("aer_incidents", TimeoutError("slow"))  # a source failed, the job carried on
        return {"failed": ["aer_incidents"]}
    jobs.start("update", update)
    job = _wait_for_job()
    assert job["status"] == "done" and [f["code"] for f in job["failures"]] == ["E101"]
    assert any("What to do:" in line for line in job["log"])
    client = TestClient(server.app)
    res = client.post("/jobs/alert")
    assert res.status_code == 200 and res.json() == {"sent_to": "me@example.org", "failures": 1}
    assert sent[0][0] == ["E101"] and sent[0][1].startswith("update (web panel")

    def report():
        raise alerts.AtlasError("E202", "a column was renamed")
    jobs.start("report", report)
    job = _wait_for_job()
    assert (job["status"], job["error_code"], [f["code"] for f in job["failures"]]) == ("failed", "E202", ["E202"])

    jobs.start("update", lambda: {"failed": []})
    _wait_for_job()
    assert client.post("/jobs/alert").status_code == 404, "no failures: nothing to send"
    jobs._job["failures"] = [vars(alerts.record("x", TimeoutError("t")))]
    monkeypatch.setattr(alerts, "alert_configured", lambda: False)
    assert client.post("/jobs/alert").status_code == 400


# ---------- Terminal menu: every option asks y/n first ----------

def test_menu_options_ask_to_confirm(monkeypatch, capsys):
    import main
    answers = iter(["maybe", "Y"])
    assert main.confirm("3", ask=lambda _: next(answers)) is True, "asked again until y or n"
    assert "Please type y or n." in capsys.readouterr().out
    assert main.confirm("5", ask=lambda _: "no") is False and "Cancelled" in capsys.readouterr().out

    def eof(_):
        raise EOFError
    assert main.confirm("6", ask=eof) is False, "no answer counts as no"
    assert set(main.OPTIONS) >= set(main.RUN_LABELS) and all(effect for _, effect in main.OPTIONS.values())

    ran = []
    monkeypatch.setattr(main, "run", lambda choice: ran.append(choice))
    replies = iter(["3", "n", "q"])
    monkeypatch.setattr("builtins.input", lambda _="": next(replies))
    main.main()
    assert ran == [], "cancelled: the option never runs"
    replies = iter(["6", "y", "q"])
    main.main()
    assert ran == ["6"]


def test_menu_returns_after_each_option_until_quit(monkeypatch, capsys):
    import main
    ran = []
    monkeypatch.setattr(main, "run", lambda choice: ran.append(choice))
    replies = iter(["9", "y", "3", "n", "8", "y", "q"])
    monkeypatch.setattr("builtins.input", lambda _="": next(replies))
    main.main()
    assert ran == ["9", "8"], "back to the menu after a run and after a cancel"
    assert capsys.readouterr().out.count("Atlas by Chirality") == 4, "the menu again after each option"

    def eof(_=""):
        raise EOFError
    ran.clear()
    replies = iter(["9", "y"])
    monkeypatch.setattr("builtins.input", lambda _="": next(replies, None) or eof())
    main.main()
    assert ran == ["9"], "piped input (printf '9\\ny\\n' | python main.py) runs once, then quits at the end of input"


# ---------- Shared run lock: one action at a time across the terminal and the web panel ----------

def test_run_lock_is_shared_between_processes_and_freed_when_one_ends(tmp_path):
    import subprocess
    import sys
    import pytest as _pytest
    from backend.core.run_lock import RunLock, Busy, holder
    path = str(tmp_path / "atlas.lock")
    child = ("import sys, time; sys.path.insert(0, {root!r}); from backend.core.run_lock import RunLock; "
             "held = RunLock('update (menu 3)', 'terminal menu', {path!r}).acquire(); print('held', flush=True); "
             "time.sleep({hold})").format(root=PROJECT, path=path, hold=60)
    proc = subprocess.Popen([sys.executable, "-c", child], stdout=subprocess.PIPE, text=True)
    try:
        assert proc.stdout.readline().strip() == "held"
        with _pytest.raises(Busy) as e:
            RunLock("update", "web panel", path).acquire()
        assert "update (menu 3) from the terminal menu" in str(e.value)
        assert holder(path)["where"] == "terminal menu"
    finally:
        proc.kill()  # ends without releasing: the operating system frees the lock
        proc.wait()
    with RunLock("update", "web panel", path):
        assert holder(path)["where"] == "web panel"
        with _pytest.raises(Busy):
            RunLock("report", "terminal menu", path).acquire()  # another handle, even in the same process
    assert holder(path) is None, "released on exit"
    RunLock("report", "terminal menu", path).acquire().release()


def test_menu_and_web_jobs_wait_for_the_run_lock(monkeypatch, capsys):
    import main
    from backend.core.run_lock import RunLock
    from backend.app import jobs
    monkeypatch.setattr(jobs, "_job", None)
    ran = []
    monkeypatch.setattr(main, "run", lambda choice: ran.append(choice))
    with RunLock("update", "web panel"):
        replies = iter(["3", "y", "q"])
        monkeypatch.setattr("builtins.input", lambda _="": next(replies))
        main.main()
        assert ran == [] and "Another Atlas action is running (update from the web panel" in capsys.readouterr().out
        replies = iter(["9", "y", "q"])
        main.main()
        assert ran == ["9"], "read-only options don't need the lock"
        with pytest.raises(RuntimeError, match="Another Atlas action is running"):
            jobs.start("report", lambda: None)
    jobs.start("report", lambda: "ok")
    for _ in range(100):
        if jobs.current()["status"] != "running":
            break
        __import__("time").sleep(0.05)
    assert jobs.current()["status"] == "done"
    RunLock("update", "terminal menu").acquire().release()  # the finished job released it


# ---------- Terminal progress display ----------

class _FakeTerminal:
    """A stream that says it is a terminal, keeping everything written to it."""
    encoding = "utf-8"

    def __init__(self):
        self.parts = []

    def write(self, text):
        self.parts.append(text)
        return len(text)

    def flush(self):
        pass

    def isatty(self):
        return True

    def text(self):
        return "".join(self.parts)


def test_progress_draws_on_a_terminal_and_keeps_printed_lines(monkeypatch):
    import sys
    from backend.core import progress as P
    term = _FakeTerminal()
    monkeypatch.setattr(sys, "stdout", term)
    monkeypatch.delenv("ATLAS_PROGRESS", raising=False)
    with P.progress("Updating data", total=2) as steps:
        steps.item("Petrinex volumes")
        with P.progress("Months", total=4) as bar:
            bar.item("2026-07")
            bar.advance(2)
            print("[petrinex volumetric] 2026-07: saved")
        steps.advance()
        with P.progress("Waiting for the LLM"):
            pass
        steps.advance()
    assert sys.stdout is term, "the terminal is given back"
    out = term.text()
    assert "[petrinex volumetric] 2026-07: saved\n" in out, "a printed line arrives whole"
    assert "Updating data 1/2 › Months [" in out and "2/4 50%" in out and "· 2026-07" in out and "left" in out
    assert "Waiting for the LLM" in out
    assert out.endswith("\r"), "the line is cleared at the end, leaving no bar behind"


def test_progress_is_silent_off_a_terminal(monkeypatch, capsys):
    import io
    import sys
    from backend.core import progress as P
    with P.progress("Updating data", total=3) as steps:  # pytest's capture: not a terminal (like the web job log)
        print("a line")
        steps.advance()
    assert capsys.readouterr().out == "a line\n"
    term = _FakeTerminal()
    monkeypatch.setattr(sys, "stdout", term)
    monkeypatch.setenv("ATLAS_PROGRESS", "0")
    with P.progress("Updating data", total=3):
        print("b")
    assert term.text() == "b\n", "ATLAS_PROGRESS=0 turns it off"
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    monkeypatch.delenv("ATLAS_PROGRESS")
    with P.progress("x"):
        pass
    assert not P._frames


def test_warmup_reports_each_step_map_first(monkeypatch):
    """The backend's start-up warm-up (shown by the frontend's loading screen): the map first, each step's state and
    time, a failed step recorded without stopping the rest; /warmup reports it."""
    from fastapi.testclient import TestClient
    from backend.app import server
    from backend.app.routes import status as status_routes
    ran = []
    def broken():
        ran.append("incidents")
        raise RuntimeError("no data yet")
    readers = {"layers": lambda: ran.append("layers"), "incidents": broken,
               "acquisitions": lambda: ran.append("acquisitions")}
    monkeypatch.setattr(status_routes, "_data_version", lambda: "2026-10-26T11:44:42")
    status_routes.reset_warmup("2026-10-26T11:44:42")
    client = TestClient(server.app)
    before = client.get("/warmup").json()
    assert before["done"] is False and [s["state"] for s in before["steps"]] == ["waiting"] * 3
    status_routes.run_warmup(readers)
    after = client.get("/warmup").json()
    assert ran == ["layers", "incidents", "acquisitions"], "the map (Home) first"
    assert [s["key"] for s in after["steps"]] == ["layers", "incidents", "acquisitions"]
    assert [s["state"] for s in after["steps"]] == ["done", "error", "done"] and after["done"] is True
    assert all(s["seconds"] is not None for s in after["steps"]) and after["elapsed"] >= 0
    assert after["version"] == "2026-10-26T11:44:42"


def test_warmup_runs_again_once_an_update_changed_the_data(monkeypatch):
    """After an update the pages' data is prepared again (the frontend then reloads them): /warmup starts a new
    warm-up for the newer data, but not while an update still holds the run lock."""
    from fastapi.testclient import TestClient
    from backend.app import server
    from backend.app.routes import status as status_routes
    started = []
    monkeypatch.setattr(status_routes, "_warm_pages", lambda version=None: (started.append(version), status_routes.reset_warmup(version)))
    version = {"v": "2026-10-26T09:00:00"}
    monkeypatch.setattr(status_routes, "_data_version", lambda: version["v"])
    held = {"h": None}
    monkeypatch.setattr(status_routes, "lock_holder", lambda: held["h"])
    status_routes.reset_warmup("2026-10-26T09:00:00")
    status_routes.run_warmup({"layers": lambda: None, "incidents": lambda: None, "acquisitions": lambda: None})
    client = TestClient(server.app)

    assert client.get("/warmup").json()["done"] is True and started == [], "same data: nothing to do"
    version["v"], held["h"] = "2026-10-26T11:44:42", {"action": "update"}
    assert client.get("/warmup").json()["done"] is True and started == [], "an update is still writing: wait"
    held["h"] = None
    w = client.get("/warmup").json()
    assert started == ["2026-10-26T11:44:42"] and w["done"] is False and w["version"] == "2026-10-26T11:44:42"
    client.get("/warmup")
    assert started == ["2026-10-26T11:44:42"], "one warm-up per data version"


def test_empty_table_behind_its_definition_is_recreated(tmp_path):
    """An empty table made from an older definition (a missing column) is made again from the current one; a table
    holding rows is never touched."""
    import sqlite3
    from sqlalchemy import inspect
    from backend import db
    from backend.db.connection import make_engine
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE bc_well_metrics (wa_num VARCHAR(10) NOT NULL PRIMARY KEY, operator_ba VARCHAR(10))")
    con.execute("CREATE TABLE bc_frac_stages (work_key VARCHAR(40) NOT NULL PRIMARY KEY, wa_num VARCHAR(10))")
    con.execute("INSERT INTO bc_frac_stages VALUES ('1', '100')")
    con.commit()
    con.close()
    engine = make_engine(f"sqlite:///{path.as_posix()}")
    db._recreate_stale_empty_tables(engine)
    columns = lambda t: {c["name"] for c in inspect(engine).get_columns(t)}
    assert "pad_id" in columns("bc_well_metrics")
    assert columns("bc_frac_stages") == {"work_key", "wa_num"}, "a table with rows is left alone"


def test_cors_origins_add_the_deployments_to_the_dev_server():
    """ATLAS_CORS_ORIGINS (comma-separated, e.g. a Vercel address) adds to React's dev server; spaces, a trailing slash
    and repeats are tidied; none set keeps the dev server only."""
    from backend.app.server import cors_origins
    assert cors_origins(None) == ["http://localhost:3000"]
    assert cors_origins(" https://atlas.vercel.app/ , https://atlas.example.ca,https://atlas.vercel.app") == [
        "http://localhost:3000", "https://atlas.vercel.app", "https://atlas.example.ca"]


def test_update_skips_the_later_steps_when_nothing_changed_since_the_last_full_build(monkeypatch, temp_pipeline):
    """The steps after the sources rebuild from what is stored: with the same stored data, reference files, target list
    and code as the last update that built them all, they are skipped (the health check still runs). A failed build is
    never the reference: the next update builds again."""
    from backend.pipeline import run_update as build_db
    from backend.pipeline import update_log
    calls = []
    for name in ("build_companies", "build_gold", "build_water_routes", "build_target_monthly", "build_exports"):
        monkeypatch.setattr(build_db, name, lambda name=name: calls.append(name))
    monkeypatch.setattr(build_db, "build_conformed_safely", lambda: calls.append("conformed") or True)
    monkeypatch.setattr(build_db, "prepare_map", lambda: calls.append("map") or (False, 0.1))
    monkeypatch.setattr(build_db, "optimize_database", lambda: calls.append("stats") or 0.1)
    monkeypatch.setattr(build_db, "tidy_database", lambda: {"compacted": False, "freed_mb": 0.0, "wal_mb": 0.0, "note": None})
    monkeypatch.setattr(build_db, "check_health", lambda: calls.append("health") or {"status": "pass", "checks": []})
    monkeypatch.setattr(build_db, "write_candidates", lambda: calls.append("candidates") or ("x", 0))
    monkeypatch.setattr(update_log, "get_engine", lambda: temp_pipeline)
    monkeypatch.setattr(build_db, "get_engine", lambda: temp_pipeline)
    inputs = {"hash": "a"}
    monkeypatch.setattr(build_db, "_inputs", lambda engine: inputs["hash"])

    build_db.update_all_sources(keys=["nothing"])
    assert "build_gold" in calls and calls[-1] == "health", "first update: everything built"
    calls.clear()
    build_db.update_all_sources(keys=["nothing"])
    assert calls == ["health"], "nothing changed: only the health check"
    calls.clear()
    inputs["hash"] = "b"   # new data, a reference file, the target list or the code changed
    build_db.update_all_sources(keys=["nothing"])
    assert "build_gold" in calls
    calls.clear()

    def fail():
        raise ValueError("boom")
    monkeypatch.setattr(build_db, "build_gold", fail)
    inputs["hash"] = "c"
    assert build_db.update_all_sources(keys=["nothing"]) == ["operator_summary"]
    monkeypatch.setattr(build_db, "build_gold", lambda: calls.append("build_gold"))
    calls.clear()
    build_db.update_all_sources(keys=["nothing"])
    assert "build_gold" in calls, "after a failed build the same inputs build again"


def test_update_inputs_fingerprint_follows_data_reference_and_code(temp_pipeline, monkeypatch, tmp_path):
    from backend.pipeline import run_update as build_db
    from sqlalchemy import insert
    from backend import db
    ref, code, ctx = tmp_path / "reference", tmp_path / "backend", tmp_path / "business_context"
    for d in (ref, code, ctx):
        d.mkdir()
    (ref / "company_review.csv").write_text("a\n")
    (code / "x.py").write_text("x = 1\n")
    monkeypatch.setattr(build_db, "INPUT_FOLDERS", [(str(ref), ".csv"), (str(code), ".py"), (str(ctx), ".csv")])
    first = build_db._inputs(temp_pipeline)
    assert build_db._inputs(temp_pipeline) == first
    (ref / "company_review.csv").write_text("b\n")
    second = build_db._inputs(temp_pipeline)
    assert second != first
    (code / "x.py").write_text("x = 2\n")
    third = build_db._inputs(temp_pipeline)
    assert third != second
    with temp_pipeline.begin() as conn:
        conn.execute(insert(db.loads), [{"source": "bcer", "unit": "silver", "loaded_at": "2026-12-29T09:00:00", "rows": 5}])
    assert build_db._inputs(temp_pipeline) != third, "newly stored data"


def test_retired_tables_are_dropped(tmp_path):
    """Tables of removed features (the in-situ presentations, removed with the vector search on 2026-11-30) are dropped
    with their `loads` records; run again it does nothing."""
    import sqlite3
    from sqlalchemy import inspect, select
    from backend import db
    path = tmp_path / "old.db"
    engine = db.get_engine(f"sqlite:///{path.as_posix()}")
    with engine.begin() as conn:
        conn.execute(db.loads.insert(), [{"source": "aer_insitu", "unit": "silver", "loaded_at": "2026-11-01", "rows": 1},
                                         {"source": "bcer", "unit": "silver", "loaded_at": "2026-11-01", "rows": 1}])
    engine.dispose()
    with sqlite3.connect(path) as con:   # the table as an older Atlas left it
        con.execute("CREATE TABLE insitu_presentations (id INTEGER PRIMARY KEY, title TEXT)")
        con.execute("INSERT INTO insitu_presentations (title) VALUES ('x')")
    db.get_engine.cache_clear()
    engine = db.get_engine(f"sqlite:///{path.as_posix()}")
    assert not inspect(engine).has_table("insitu_presentations")
    with engine.connect() as conn:
        assert [r.source for r in conn.execute(select(db.loads.c.source))] == ["bcer"]
    db.get_engine.cache_clear()
    db.get_engine(f"sqlite:///{path.as_posix()}")   # again: nothing to do
