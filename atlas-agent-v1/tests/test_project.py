"""Run from atlas-agent-v1/:  python -m pytest tests

Non-destructive tests: no email is sent, no OpenRouter request is made, and nothing under data/ or
business_context/ is written (volumetric update tests run in a temp folder with a fake downloader)."""
import os
import json
import hashlib
from datetime import date
import pytest

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # atlas-agent-v1/
# Optional: a real Petrinex monthly zip (e.g. .../Vol/2026-07/CSV saved as a file) for the parser test
REAL_ZIP_JULY = os.environ.get("PETRINEX_SAMPLE_ZIP", "")


def _tree_fingerprint(*folders):
    """Hash of every file under the folders, to prove the tests changed nothing."""
    digest = {}
    for folder in folders:
        for root, _, files in os.walk(folder):
            for name in files:
                path = os.path.join(root, name)
                with open(path, "rb") as f:
                    digest[os.path.relpath(path, PROJECT)] = hashlib.sha256(f.read()).hexdigest()
    return digest


@pytest.fixture(scope="session", autouse=True)
def nothing_written():
    folders = [os.path.join(PROJECT, "data"), os.path.join(PROJECT, "business_context")]
    before = _tree_fingerprint(*folders)
    yield
    assert _tree_fingerprint(*folders) == before, "a test modified data/ or business_context/"


@pytest.fixture(autouse=True)
def no_network_llm_or_email(monkeypatch):
    """Any real OpenRouter call or SMTP connection fails the test."""
    import smtplib
    from langchain_openai import ChatOpenAI
    monkeypatch.setattr(smtplib, "SMTP", lambda *a, **k: pytest.fail("tried to send email"))
    monkeypatch.setattr(ChatOpenAI, "_generate", lambda *a, **k: pytest.fail("tried to call OpenRouter"))


# ---------- output parsing and citations ----------

def test_split_answer_json_then_markdown():
    from backend.report.output import split_answer
    table, report = split_answer('{"operators": [{"operator": "X"}]}\n### SUMMARY\nhi')
    assert table["operators"][0]["operator"] == "X" and report.startswith("### SUMMARY")


def test_split_answer_fenced_and_conversational_and_broken():
    from backend.report.output import split_answer
    table, _ = split_answer('```json\n{"operators": [{"operator": "Y"}]}\n```\ntext')
    assert table["operators"][0]["operator"] == "Y"
    assert split_answer("Hello there")[0] == {"operators": []}
    assert split_answer('{"operators": [ broken')[0] == {"operators": []}


def test_list_tables_reads_only_and_flags_leftover_and_missing_tables(tmp_path):
    import sqlite3
    from sqlalchemy import create_engine
    from backend.db_tables import table_rows, TABLES
    from backend.db import metadata
    assert set(TABLES) == set(metadata.tables), "every table in db.py has a layer and a description"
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
    assert rows["volumes"][2] is None, "a db.py table the database lacks is listed as not created"
    con = sqlite3.connect(path)
    names = {n for (n,) in con.execute("select name from sqlite_master where type='table'")}
    assert names == {"loads", "incidents", "old_stuff"}, "listing created nothing"
    con.close()


def test_split_answer_repairs_an_unquoted_value_and_cjk_citations():
    from backend.report.output import split_answer
    # As in the 2026-10-02 report: one value left unquoted; the other lines are valid and must stay as they are
    answer = ('{\n  "operators": [\n    {\n      "operator": "X Energy",\n      "wells": 12,\n'
              '      "areas": ["A", "B"],\n      "sources":[BA-T001],[VOLUMES-1]\n    }\n  ]\n}\n\n'
              '### SUMMARY\nOil rose 5% 【VOLUMES-1】.\n"note": [not table]')
    table, report = split_answer(answer)
    row = table["operators"][0]
    assert row == {"operator": "X Energy", "wells": 12, "areas": ["A", "B"], "sources": "[BA-T001],[VOLUMES-1]"}
    assert report.startswith("### SUMMARY") and "[VOLUMES-1]" in report and "【" not in report
    assert report.endswith('"note": [not table]'), "the report after the table is never changed"
    assert split_answer('{\n  "operators": [\n    {"operator": oops\n  ]\n}')[0] == {"operators": []}, \
        "still broken after the repair: no table"


def test_citation_ids_do_not_match_longer_ids():
    from backend.report.output import cited_sources, link_sources
    sources = {"PETRINEX-1": {"url": "u1"}, "PETRINEX-12": {"url": "u12"}, "VOLUMES-1": {"url": "v1"}}
    assert set(cited_sources("see [PETRINEX-12] and [VOLUMES-1]", sources)) == {"PETRINEX-12", "VOLUMES-1"}
    linked = link_sources("[PETRINEX-12]", sources)
    assert "(u12)" in linked and "(u1)" not in linked
    assert cited_sources("no citations", sources) == sources  # falls back to all


def test_split_summary():
    from backend.report.mail import split_summary
    summary, rest = split_summary("### SUMMARY\nGo to A first.\n\n### OPERATOR PROFILES\n- a")
    assert summary == "Go to A first." and rest.startswith("### OPERATOR PROFILES")
    assert split_summary("### OPERATOR PROFILES\n- a") == ("", "### OPERATOR PROFILES\n- a")


def test_report_with_two_heading_levels():
    """A real report (2026-09-30) used ## for its sections and ### for each operator: the summary still goes on
    top, and headings still become <h2> sections with <h3> operators."""
    from backend.report.mail import split_summary, format_report_to_html
    report = ("## SUMMARY\nGo to A first.\n\n## OPERATOR PROFILES\n### Operator A\n- big\n### Operator B\n- small\n\n"
              "## DATA GAPS\n- priorities")
    summary, rest = split_summary(report)
    assert summary == "Go to A first." and rest.startswith("## OPERATOR PROFILES") and "### Operator B" in rest
    html = format_report_to_html(rest, {})
    assert "<h2>OPERATOR PROFILES</h2>" in html and "<h3>Operator A</h3>" in html and "<h2>DATA GAPS</h2>" in html
    assert "#" not in html
    assert "<h2>SUMMARY</h2>" in format_report_to_html("### SUMMARY\nx", {}), "the usual ### sections are unchanged"


# ---------- email (built, never sent) ----------

def test_email_layout_and_escaping():
    from backend.report.mail import build_email_from_body
    body = json.dumps({"operators": [{"operator": "<script>x</script>", "status": "Active [S-1]",
                                      "production": "Not in sources", "sources": "[S-1]"}]})
    body += "\n### SUMMARY\nApproach A [S-1].\n\n### OPERATOR PROFILES\n- **A** <b>raw</b>"
    html = build_email_from_body(body, {"S-1": {"url": "https://x", "source": "Src", "retrieved_at": "2026-09-26"}},
                                 data_note="Data: test")
    order = [html.index(s) for s in ("Data: test", "<h2>Summary</h2>", "<h2>Operators</h2>",
                                     "<h2>Detailed Report</h2>", "<h2>Sources</h2>")]
    assert order == sorted(order), "sections out of order"
    assert "<script>" not in html and "&lt;script&gt;" in html, "model output not escaped"
    assert "Production</th>" not in html, "all-empty column should be hidden"


def test_send_email_refuses_without_recipients():
    from backend.report.mail import send_email
    with pytest.raises(ValueError):
        send_email("{}", {}, [])


# ---------- prompt and business context ----------

def test_prompt():
    from backend.report.prompt import system_prompt, OPERATOR_FIELDS, NOT_IN_DATA, REPORT_WORDS, PROFILE_BULLETS
    text = system_prompt("CTX", "SRC")
    assert "already been retrieved" in text and "keyword_search" not in text and "CONVERSATIONAL" not in text
    assert "CTX" in text and "SRC" in text and f"Aim for {REPORT_WORDS} words" in text and "### SUMMARY" in text
    assert f"then {PROFILE_BULLETS} bullet points" in text and "[GHGRP-2]" in text and "[GRANTS-3]" in text
    assert all(f'"{field}"' in text for field in OPERATOR_FIELDS)
    assert ", ".join(NOT_IN_DATA) in text and "well counts, " not in text
    assert "per our notes" in text and "counts given, which cover every matching row" in text


def test_frontend_fields_match_backend():
    import re
    from backend.report.prompt import OPERATOR_FIELDS
    js = open(os.path.join(PROJECT, "frontend", "src", "constants", "operatorFields.js"), encoding="utf-8").read()
    block = re.search(r"const OPERATOR_FIELDS = \[(.*?)\];", js, re.DOTALL).group(1)
    assert re.findall(r'"(\w+)"', block) == OPERATOR_FIELDS


def test_source_info_page_links_every_cited_source():
    from backend.pipeline.sources.aer import DATASETS
    from backend.pipeline.sources.petrinex_volumes import CITATION_URL
    from backend.pipeline.sources.petrinex_reference import REPORTS, BASE_URL
    from backend.report.evidence import GHGRP_SITE, GRANTS_SITE, TRANSFERS_SITE, WELLS_SITE, INSITU_SITE
    js = open(os.path.join(PROJECT, "frontend", "src", "constants", "sources.js"), encoding="utf-8").read()
    cited = ([CITATION_URL] + [BASE_URL + r["file"] for r in REPORTS] + [d[2] for d in DATASETS.values()]
             + [GHGRP_SITE, GRANTS_SITE, TRANSFERS_SITE, WELLS_SITE, INSITU_SITE])
    missing = [url for url in cited if f'"{url}"' not in js]
    assert not missing, f"Source info page is missing links the reports cite: {missing}"


def test_business_context_skip():
    from backend.report.business_context import load_business_context
    full, report = load_business_context(), load_business_context(skip=("target_operators.csv",))
    assert "#### target_operators.csv" in full and "#### target_operators.csv" not in report
    assert "#### company_profile.md" in report and "README" not in full and "_example" not in full


# ---------- evidence ----------

@pytest.mark.parametrize("name, term", [
    ("Ovintiv Inc. (Canadian operations)", "OVINTIV"),
    ("Cenovus Energy Inc.", "CENOVUS ENERGY"),
    ("CNOOC Petroleum North America ULC", "CNOOC PETROLEUM NORTH AMERICA"),
    ("Peyto Exploration & Development Corp.", "PEYTO EXPLORATION & DEVELOPMENT"),
    ("Tourmaline Oil Corp", "TOURMALINE OIL"),
])
def test_search_term(name, term):
    from backend.report.evidence import search_term
    assert search_term(name) == term


@pytest.mark.parametrize("value, text", [
    (29060678, "29.1M"), (999600, "1M"), (6314, "6.31k"), (44, "44"), (0, "0"), (1.8, "1.8"), (-2500, "-2.5k"),
])
def test_rounding(value, text):
    from backend.report.evidence import _fmt
    assert _fmt(value) == text


def test_report_operators_are_first_five_high():
    import pandas as pd
    from backend.report.evidence import load_report_operators
    df = pd.read_csv(os.path.join(PROJECT, "business_context", "target_operators.csv"), dtype=str).fillna("")
    expected = df[df.priority.str.lower() == "high"].operator_name.head(5).tolist()
    operators = load_report_operators(5)
    assert [o["name"] for o in operators] == expected and all("notes" in o for o in operators)


def test_evidence_for_every_target_operator():
    """Every operator on the list builds evidence without errors, and each citation ID resolves."""
    import re
    import pandas as pd
    from backend.report.evidence import build_report_evidence
    df = pd.read_csv(os.path.join(PROJECT, "business_context", "target_operators.csv"), dtype=str).fillna("")
    operators = [{"name": r.operator_name, "ba_code": r.ba_code, "notes": r.notes} for r in df.itertuples()]
    evidence, sources = build_report_evidence(operators)
    ids = set(re.findall(r"\[((?:BA|FAC)-\w+|(?:FACILITY-COUNT|VOLUMES|WELLS|INCIDENTS|INACTIVE)-\d+)\]", evidence))
    assert ids and ids <= set(sources), f"unresolved IDs: {ids - set(sources)}"
    missing = [o["name"] for o in operators if f'"{o["name"]}' not in evidence and f'## {o["name"]}' not in evidence]
    assert not missing
    assert evidence.count("none contain") <= 3, "more name mismatches than expected"


def test_evidence_size_for_report():
    import tiktoken
    from backend.report.evidence import load_report_operators, build_report_evidence
    from backend.report.run import REPORT_OPERATORS
    evidence, _ = build_report_evidence(load_report_operators(REPORT_OPERATORS))
    tokens = len(tiktoken.get_encoding("o200k_base").encode(evidence))
    # A 2-operator report's evidence (2026-09-30, with company groups and the normalized metrics): well inside the
    # prompt budget in CLAUDE.md, leaving TOKEN_BUDGET's rest to reasoning and the answer
    assert 3000 < tokens < 10000, tokens


def test_data_status_staleness():
    from backend.report.run import data_status
    note, warnings = data_status(today=date(2026, 9, 27))
    assert note.startswith("Data: ") and "2022-01 to 2026-08" in note and not warnings
    _, warnings = data_status(today=date(2027, 6, 1))
    assert len(warnings) == 9  # reference lists, volumes, the 3 AER datasets, GHGRP, grants, operator history, wells


# ---------- volumetric (temp database, fake downloader) ----------

@pytest.fixture
def temp_volumetric(tmp_path, monkeypatch):
    """The volumetric module pointed at an empty throwaway SQLite database."""
    from backend import db
    from backend.pipeline.sources import petrinex_volumes as V
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    monkeypatch.setattr(V, "get_engine", lambda: engine)
    return V, engine


def _count(engine, month=None):
    from sqlalchemy import select, func
    from backend.db import volumes
    query = select(func.count()).select_from(volumes)
    if month:
        query = query.where(volumes.c.production_month == month)
    with engine.connect() as conn:
        return conn.execute(query).scalar()


def test_months_across_years():
    from backend.pipeline.sources.petrinex_volumes import _months
    assert _months("2025-11", "2026-02") == ["2025-11", "2025-12", "2026-01", "2026-02"]


@pytest.mark.skipif(not os.path.exists(REAL_ZIP_JULY), reason="set PETRINEX_SAMPLE_ZIP to a Petrinex monthly zip")
def test_summarize_real_file_and_reject_wrong_month():
    from backend.pipeline.sources.petrinex_volumes import _summarize
    data = open(REAL_ZIP_JULY, "rb").read()
    summary = _summarize(data, "2026-07")
    assert len(summary) > 10000 and set(summary.ProductionMonth) == {"2026-07"}
    with pytest.raises(ValueError, match="expected only 2026-06"):
        _summarize(data, "2026-06")
    with pytest.raises(Exception):
        _summarize(b"not a zip", "2026-07")


@pytest.mark.skipif(not os.path.exists(REAL_ZIP_JULY), reason="set PETRINEX_SAMPLE_ZIP to a Petrinex monthly zip")
def test_update_flow_new_unchanged_failed_unpublished(temp_volumetric, monkeypatch):
    V, engine = temp_volumetric
    real = open(REAL_ZIP_JULY, "rb").read()
    state = {"fail": False}

    def fake_download(month, province="AB"):
        if month == "2026-07":
            if state["fail"]:
                raise RuntimeError("simulated network error")
            return real
        return None  # every other month: "not published"

    monkeypatch.setattr(V, "FIRST_MONTH", "2026-06")
    monkeypatch.setattr(V, "_download", fake_download)
    today = date(2026, 8, 15)

    assert V.update_volumetric(today) == []                       # first run: 2026-07 new
    manifest = V.load_manifest()
    assert list(manifest) == ["2026-07"] and _count(engine, "2026-07") == manifest["2026-07"]["rows"] > 10000

    assert V.update_volumetric(today) == []                       # second run: unchanged
    assert V.load_manifest() == manifest and _count(engine) == manifest["2026-07"]["rows"]

    state["fail"] = True                                           # third run: download fails, data kept
    assert V.update_volumetric(today) == ["2026-07"]
    assert V.load_manifest() == manifest and _count(engine) == manifest["2026-07"]["rows"]

    names = V.operator_names()
    cenovus = V.operator_volumes({"A5D4"}, {"PROD"})
    assert names.get("A5D4", "").startswith("CENOVUS") and set(cenovus.activity_id) == {"PROD"}


def test_saving_a_month_twice_replaces_it(temp_volumetric):
    import pandas as pd
    V, engine = temp_volumetric
    rows = pd.DataFrame({"ProductionMonth": ["2026-01"] * 2, "OperatorBAID": ["X1", "X2"], "OperatorName": ["A", "B"],
                         "ActivityID": ["PROD"] * 2, "ProductID": ["OIL"] * 2, "Volume": [1.5, None]})
    V.save_month("2026-01", rows, "sha1")
    V.save_month("2026-01", rows.head(1), "sha2")
    assert _count(engine, "2026-01") == 1 and V.load_manifest()["2026-01"]["zip_sha256"] == "sha2"


def test_failed_save_leaves_nothing(temp_volumetric):
    import pandas as pd
    V, engine = temp_volumetric
    good = pd.DataFrame({"ProductionMonth": ["2026-02"], "OperatorBAID": ["X1"], "OperatorName": ["A"],
                         "ActivityID": ["PROD"], "ProductID": ["OIL"], "Volume": [1.0]})
    V.save_month("2026-02", good, "sha-good")
    bad = good.assign(ActivityID=[None])  # activity_id is required, so the insert fails halfway through the save
    with pytest.raises(Exception):
        V.save_month("2026-02", bad, "sha-bad")
    assert _count(engine, "2026-02") == 1 and V.load_manifest()["2026-02"]["zip_sha256"] == "sha-good",         "a failed save must leave the previous rows and load record untouched"


def test_real_stored_data_is_consistent():
    from sqlalchemy import select, func
    from backend.db import get_engine, volumes
    from backend.pipeline.sources.petrinex_volumes import load_manifest, _months
    for province in ("AB", "SK"):
        manifest = load_manifest(province)
        assert list(manifest) == _months("2022-01", max(manifest)), f"{province}: gap or duplicate in stored months"
        with get_engine().connect() as conn:
            per_month = dict(conn.execute(select(volumes.c.production_month, func.count())
                                          .where(volumes.c.province == province)
                                          .group_by(volumes.c.production_month)).all())
        assert per_month == {m: e["rows"] for m, e in manifest.items()}, province
    with get_engine().connect() as conn:
        key = [volumes.c.production_month, volumes.c.operator_ba_id, volumes.c.operator_name,
               volumes.c.activity_id, volumes.c.product_id]
        duplicates = conn.execute(select(*key).group_by(*key).having(func.count() > 1).limit(1)).first()
        both = conn.execute(select(volumes.c.operator_ba_id).group_by(volumes.c.operator_ba_id)
                            .having(func.count(volumes.c.province.distinct()) > 1).limit(1)).first()
    assert duplicates is None and both is None, "a code belongs to one province"


# ---------- AER (temp database, fake downloader) ----------

LICENCES_CSV = (b"01.Licence Number,02.Company Name,03.Latitude,04.Longitude,05.Surface Location,"
                b"06.Energy Development Category Type,07.Rating Level,08.Licence Status,09.Licence Status Date,"
                b"10.Non-Routine Licence (Y or N),11.Non-Routine Status\n"
                b"W 0000001,Test Energy Ltd.(T001),55,-118,x,140,J,Issued,01 Sep 2026,N,\n"
                b"W 0000002,Test Energy Ltd.(T001),55,-118,x,140,J,Abandoned,30 Jan 2015,N,\n"
                b"W 0000003,Other Corp.(T002),55,-118,x,140,J,Issued,01 Jan 2020,N,\n")


@pytest.fixture
def temp_aer(tmp_path, monkeypatch):
    from backend import db
    from backend.pipeline.sources import aer
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'aer.db').as_posix()}")
    monkeypatch.setattr(aer, "get_engine", lambda: engine)
    return aer


def test_parse_well_licences():
    from backend.pipeline.sources.aer import parse_well_licences
    rows = parse_well_licences(LICENCES_CSV)
    assert rows["ba_code"].tolist() == ["T001", "T001", "T002"]
    assert rows["licence_status_date"].tolist() == ["2026-09-01", "2015-01-30", "2020-01-01"]
    assert rows["licence_number"].iloc[0] == "W 0000001"


def test_aer_update_flow(temp_aer, monkeypatch):
    aer = temp_aer
    key = "aer_well_licences"
    state = {"content": LICENCES_CSV}
    monkeypatch.setattr(aer, "fetch", lambda url, since=None: state["content"])
    monkeypatch.setattr(aer, "DATASETS", {key: aer.DATASETS[key][:5] + (2,)})  # tiny test file: 2 rows minimum
    assert aer.update_dataset(key) == "new" and aer.load_record(key)["rows"] == 3
    assert aer.update_dataset(key) == "unchanged"                  # same bytes: fingerprint matches
    state["content"] = None
    assert aer.update_dataset(key) == "unchanged"                  # server said "not modified"
    state["content"] = LICENCES_CSV.split(b"\n")[0] + b"\n"  # header only: too few rows
    with pytest.raises(ValueError, match="too few|usable rows"):
        aer.update_dataset(key)
    monkeypatch.setattr(aer, "fetch", lambda url, since=None: (_ for _ in ()).throw(RuntimeError("network down")))
    assert aer.update_aer([key]) == [key]
    assert aer.load_record(key)["rows"] == 3 and len(aer.operator_rows(key, {"T001"})) == 2, "old snapshot kept"


def test_aer_evidence_section(temp_aer):
    from datetime import date
    from backend.report import evidence
    aer = temp_aer
    aer.save_snapshot("aer_well_licences", aer.well_licences, aer.parse_well_licences(LICENCES_CSV), "x")
    loads = {k: aer.load_record(k) for k in aer.DATASETS}
    text, sources = evidence._aer_evidence(loads, {"T001"}, 3, date(2026, 9, 27))
    assert "Well licences [WELLS-3]: 2 held" in text and "Issued 1, Abandoned 1" in text
    assert "Newly issued in the last 12 months (still at Issued): 1." in text
    assert set(sources) == {"WELLS-3"} and "T001" in sources["WELLS-3"]["source"]
    assert "Integrity events" not in text  # datasets not loaded are left out


def test_real_aer_data_loaded():
    from backend.pipeline.sources.aer import DATASETS, load_record, operator_rows
    for key in DATASETS:
        assert load_record(key).get("rows", 0) >= DATASETS[key][5], f"{key} not loaded"
    assert len(operator_rows("aer_incidents", {"A5D4"})) > 500


# ---------- LLM paths with a fake model ----------

def _fake_chat_model(mode, calls):
    """Stands in for ChatOpenAI: records every call and never touches the network."""
    from langchain_core.language_models.chat_models import BaseChatModel
    from langchain_core.messages import AIMessage
    from langchain_core.outputs import ChatGeneration, ChatResult

    class Fake(BaseChatModel):
        @property
        def _llm_type(self):
            return "fake"

        def _generate(self, messages, stop=None, run_manager=None, **kw):
            calls.append(messages)
            if mode == "empty":
                msg = AIMessage(content="")
            else:
                msg = AIMessage(content='{"operators": [{"operator": "A", "sources": "[VOLUMES-1]"}]}\n'
                                        '### SUMMARY\nA first [VOLUMES-1].')
            return ChatResult(generations=[ChatGeneration(message=msg)])

    return Fake()


def test_report_is_one_request_with_report_prompt(monkeypatch):
    from backend.report import llm as L
    from backend.report import run as executor, mail as writer
    calls, sent = [], {}
    monkeypatch.setattr(L, "llm", _fake_chat_model("ok", calls))
    monkeypatch.setattr(writer, "send_email", lambda body, sources, receiver_email_list, data_note="":
                        sent.update(body=body, sources=sources, note=data_note))
    monkeypatch.setattr(executor, "_save_raw_answer", lambda answer: "not saved")
    executor.run_email_report(update_data=False)
    assert len(calls) == 1
    system, user = calls[0][0].content, calls[0][1].content
    assert "#### target_operators.csv" not in system
    assert "Our notes (target list, not a source)" in user and "RETRIEVED DATA" in user
    assert list(sent["sources"]) == ["VOLUMES-1"] and sent["note"].startswith("Data: ")


def test_report_empty_answers_stop_after_three(monkeypatch):
    from backend.report import llm as L
    from backend.report import run as executor
    calls = []
    monkeypatch.setattr(L, "llm", _fake_chat_model("empty", calls))
    monkeypatch.setattr(executor, "_save_raw_answer", lambda answer: "not saved")
    with pytest.raises(RuntimeError, match="empty answer"):
        executor.run_email_report(update_data=False)
    assert len(calls) == 3


def test_rate_limit_stops_immediately(monkeypatch):
    import httpx
    from openai import RateLimitError
    from backend.report import llm as L
    calls = []

    class Limited:
        def invoke(self, messages, **kwargs):
            calls.append(1)
            raise RateLimitError("limit", response=httpx.Response(429, request=httpx.Request("POST", "http://x")),
                                 body=None)
    with pytest.raises(RuntimeError, match="rate limit"):
        L._write_answer(Limited(), "sys", [], attempts=3)
    assert len(calls) == 1


def test_request_stays_within_the_token_budget():
    """Output cap = budget - prompt; reasoning = cap - the answer's share. Fewer operators leave more reasoning."""
    from langchain_core.messages import AIMessage, HumanMessage
    from backend.report import llm as L
    five, two = L.output_limits(43_678), L.output_limits(26_133)  # the request sizes measured for 5 and 2 operators
    assert two[1] > 2 * five[1] - 1_000, "2 operators: about twice the reasoning of 5"
    for chars, (cap, reasoning) in ((43_678, five), (26_133, two)):
        assert chars / L.CHARS_PER_TOKEN + cap <= L.TOKEN_BUDGET and cap - reasoning == L.ANSWER_TOKENS
    with pytest.raises(RuntimeError, match="fewer operators"):
        L.output_limits(80_000)
    sent = []

    class Model:
        def invoke(self, messages, **kwargs):
            sent.append(kwargs)
            return AIMessage(content="answer", response_metadata={"token_usage": {
                "prompt_tokens": 10_000, "completion_tokens": 15_000, "total_tokens": 25_000,
                "completion_tokens_details": {"reasoning_tokens": 11_000}}})
    reply = L._write_answer(Model(), "s" * 10_450, [HumanMessage(content="e" * 15_683)], attempts=1)
    body = sent[0]["extra_body"]
    assert body == {"max_tokens": two[0], "reasoning": {"max_tokens": two[1]}}, "sent as OpenRouter names them"
    assert L._usage(reply) == "prompt 10,000 + reasoning 11,000 + answer 4,000 = 25,000 tokens (budget 30,000)"
    assert L._usage(AIMessage(content="x")) == "token usage not reported"


# ---------- web API (control panel) ----------

def test_api_status(monkeypatch):
    from fastapi.testclient import TestClient
    from backend.web import server
    monkeypatch.setattr(server, "free_requests_left", lambda: {"used": 3, "limit": 50, "remaining": 47})
    data = TestClient(server.app).get("/status").json()
    assert data["data_note"].startswith("Data: ") and data["requests"]["remaining"] == 47
    from backend.report.run import REPORT_OPERATORS
    assert len(data["report_operators"]) == REPORT_OPERATORS == 2 and "email_configured" in data
    assert len(data["target_operators"]) >= 30 and data["max_operators"] == 2 and isinstance(data["recipients"], list)


def test_api_jobs_run_one_at_a_time(monkeypatch):
    import threading, time
    from fastapi.testclient import TestClient
    from backend.web import server
    release = threading.Event()

    def slow_action(email):
        print("step one")
        release.wait(5)
        return {"failed": []}

    monkeypatch.setitem(server.ACTIONS, "update", slow_action)
    client = TestClient(server.app)
    assert client.post("/jobs", json={"kind": "nope"}).status_code == 400
    first = client.post("/jobs", json={"kind": "update"})
    assert first.status_code == 202 and first.json()["status"] == "running"
    assert client.post("/jobs", json={"kind": "report"}).status_code == 409, "a second action must not start"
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
    from backend.web import server

    def broken(email):
        raise RuntimeError("no data")

    monkeypatch.setitem(server.ACTIONS, "report", broken)
    client = TestClient(server.app)
    client.post("/jobs", json={"kind": "report", "email": False})
    for _ in range(50):
        job = client.get("/jobs/current").json()
        if job["status"] != "running":
            break
        time.sleep(0.1)
    assert job["status"] == "failed" and job["error"] == "no data" and "Stopped: [E900] report: Unexpected error. no data" in job["log"]


def test_report_without_email(monkeypatch):
    from backend.report import llm as L
    from backend.report import run as executor, mail as writer
    calls = []
    monkeypatch.setattr(L, "llm", _fake_chat_model("ok", calls))
    monkeypatch.setattr(writer, "send_email", lambda *a, **k: pytest.fail("must not email"))
    monkeypatch.setattr(executor, "_save_raw_answer", lambda answer: "not saved")
    result = executor.run_email_report(update_data=False, send=False)
    assert len(calls) == 1 and result["emailed"] is False and result["body"].startswith('{"operators"')


# ---------- operator choice and recipients ----------

def test_pick_operators():
    from backend.report.evidence import load_target_operators, pick_operators
    names = [op["name"] for op in load_target_operators()]
    assert len(names) >= 30
    picked = pick_operators([names[7], names[2], names[7]], 5)
    assert [op["name"] for op in picked] == [names[7], names[2]] and "notes" in picked[0]
    with pytest.raises(ValueError, match="Not on the target list"):
        pick_operators(["No Such Energy Ltd."], 5)
    with pytest.raises(ValueError, match="at most 5"):
        pick_operators(names[:6], 5)


def test_api_rejects_bad_choices(monkeypatch):
    from fastapi.testclient import TestClient
    from backend.web import server
    from backend.report.evidence import load_target_operators
    monkeypatch.setitem(server.ACTIONS, "report", lambda req: pytest.fail("must not start"))
    client = TestClient(server.app)
    names = [op["name"] for op in load_target_operators()]
    cases = [({"operators": ["No Such Energy Ltd."], "email": False}, "Not on the target list"),
             ({"operators": names[:6], "email": False}, "at most"),
             ({"operators": names[:2], "email": True, "recipients": ["not-an-email"]}, "Not valid email"),
             ({"operators": names[:2], "email": True, "recipients": []}, "at least one recipient")]
    for body, message in cases:
        response = client.post("/jobs", json={"kind": "report", **body})
        assert response.status_code == 400 and message in response.json()["detail"], body


def test_report_with_chosen_operators_and_recipients(monkeypatch):
    from backend.report import llm as L
    from backend.report import run as executor, mail as writer
    from backend.report.evidence import load_target_operators
    names = [op["name"] for op in load_target_operators()]
    chosen = [names[10], names[20]]
    calls, sent = [], {}
    monkeypatch.setattr(L, "llm", _fake_chat_model("ok", calls))
    monkeypatch.setattr(writer, "send_email", lambda body, sources, receiver_email_list, data_note="":
                        sent.update(to=receiver_email_list))
    monkeypatch.setattr(executor, "_save_raw_answer", lambda answer: "not saved")
    result = executor.run_email_report(update_data=False, operator_names=chosen, recipients=["a@b.com", "c@d.org"])
    user_message = calls[0][1].content
    assert len(calls) == 1 and all(f"## {n}" in user_message for n in chosen)
    assert user_message.count("\n## ") == 2, "only the chosen operators are in the evidence"
    assert sent["to"] == ["a@b.com", "c@d.org"] and result["recipients"] == ["a@b.com", "c@d.org"]


# ---------- allowed email domains ----------

def test_check_recipients(monkeypatch):
    from backend.report import mail as writer
    monkeypatch.setattr(writer, "EMAIL_ALLOWED_DOMAINS", [])
    writer.check_recipients(["anyone@anywhere.com"])  # no restriction when unset
    monkeypatch.setattr(writer, "EMAIL_ALLOWED_DOMAINS", ["chiralityresearch.com"])
    writer.check_recipients(["a@chiralityresearch.com", "B@ChiralityResearch.com"])
    with pytest.raises(ValueError, match="not allowed: x@gmail.com"):
        writer.check_recipients(["a@chiralityresearch.com", "x@gmail.com"])
    with pytest.raises(ValueError):
        writer.check_recipients(["a@chiralityresearch.com.evil.io"])  # look-alike domains don't pass


def test_send_email_blocks_outside_domain_before_connecting(monkeypatch):
    from backend.report import mail as writer
    monkeypatch.setattr(writer, "SENDER_EMAIL", "sender@gmail.com")
    monkeypatch.setattr(writer, "GMAIL_APP_PASSWORD", "x")
    monkeypatch.setattr(writer, "EMAIL_ALLOWED_DOMAINS", ["chiralityresearch.com"])
    with pytest.raises(ValueError, match="not allowed"):
        writer.send_email("{}", {}, ["someone@gmail.com"])  # the autouse fixture fails the test if SMTP is opened


def test_api_rejects_outside_domain(monkeypatch):
    from fastapi.testclient import TestClient
    from backend.web import server
    from backend.report import mail as writer
    monkeypatch.setattr(writer, "EMAIL_ALLOWED_DOMAINS", ["chiralityresearch.com"])
    monkeypatch.setitem(server.ACTIONS, "report", lambda req: pytest.fail("must not start"))
    response = TestClient(server.app).post("/jobs", json={"kind": "report", "email": True,
                                                          "recipients": ["someone@gmail.com"]})
    assert response.status_code == 400 and "@chiralityresearch.com" in response.json()["detail"]


# ---------- Petrinex reference tables ----------

BA_CHUNK = {"title": "Petrinex — Business Associate (BA) Identifiers", "page": 3, "retrieved_at": "2026-09-26",
            "text": "A5D4 CENOVUS ENERGY INC. ACTIVE 2009-09-21 (403) 766-2000 2009-12\n"
                    "A629 CENOVUS TL ULC ACTIVE 2011-07-13 (403) 766-3875"}
FACILITY_CHUNKS = [
    {"title": "Petrinex — Facility IDs", "page": 7, "retrieved_at": "2026-09-26",
     "text": "ABIF0000001 ROCK 00-11-06-076-22W4 SUSPENDED 2017-12-01 CENOVUS ENERGY\n"  # cut by a page break
             "ABBT0000002 LLOYD BATTERY 00-14-01-050-01W4 RECCERTIFI\nED 2026-01-01 CENOVUS ENERGY INC.A5D4"},
    {"title": "Petrinex — Facility IDs", "page": 8, "retrieved_at": "2026-09-26",
     "text": "ABIF0000001 ROCK 00-11-06-076-22W4 SUSPENDED 2017-12-01 CENOVUS ENERGY\nINC.\nA5D4"},  # repeated
]


def test_reference_rows_parsing():
    from backend.pipeline.sources.petrinex_reference import reference_rows
    ba, facilities = reference_rows([BA_CHUNK] + FACILITY_CHUNKS)
    assert [r["ba_code"] for r in ba] == ["A5D4", "A629"] and ba[0]["page"] == 3
    by_code = {f["facility_code"]: f for f in facilities}
    assert list(by_code) == ["ABIF0000001", "ABBT0000002"], "repeated rows collapse and keep their first position"
    rock = by_code["ABIF0000001"]
    assert rock["facility_type"] == "IF" and rock["status"] == "SUSPENDED" and rock["operator_ba"] == "A5D4"
    assert rock["row_text"].endswith("CENOVUS ENERGY INC. A5D4") and rock["page"] == 8, "the complete copy wins"
    assert by_code["ABBT0000002"]["status"] == "RECCERTIFIED", "the wrapped status is joined"


def test_facility_operator_code_in_every_layout():
    """The PDF text doesn't keep the Operator ID at the end of every row (layouts seen in the real list;
    the companies here are made up). Only real BA codes count."""
    from backend.pipeline.sources.petrinex_reference import reference_rows
    ba = {"title": "Petrinex — Business Associate (BA) Identifiers", "page": 1, "retrieved_at": "2026-09-30",
          "text": "0T01 NORTHWIND RESOURCES LIMITED ACTIVE 1990-01-01 (403) 555-0101\n"
                  "A7X2 BLUEFIELD ENERGY INC. ACTIVE 2005-01-01 (403) 555-0102\n"
                  "A5Q9 GREYSTONE PARTNERSHIP ACTIVE 2010-01-01 (403) 555-0103\n"
                  "0Z44 HALDEN OIL CORP. STRUCK 2001-01-01 (403) 555-0104"}
    rows = [
        "ABBT0000101 NORMAL BATTERY 00-01-01-050-01W4 ACTIVE 2020-01-01 BLUEFIELD ENERGY INC. A7X2",
        # the name printed on both sides of the code
        "ABBT0000102 BOTH SIDES 00-01-02-050-01W4 SUSPENDED 2019-01-01 NORTHWIND RESOURCES LIMITED 0T01 "
        "NORTHWIND RESOURCES LIMITED",
        # the code glued after "INC.", with the next facility's name run into the row
        "ABBT0000103 GLUED DOT 00-01-03-050-01W4 ACTIVE 2021-01-01 BLUEFIELD ENERGY INC.A7X2 OTHER PLACE 13-24",
        # glued with no separator: accepted only because the text before it is the code's own name
        "ABBT0000104 GLUED NAME 00-01-04-050-01W4 Y ACTIVE 2022-01-01 Y GREYSTONE PARTNERSHIPA5Q9 FIELD 9-16-85- 12W6",
        # a location fragment at the end is not a BA code
        "ABGS0000105 LOCATION END 00-01-05-050-01W4 ACTIVE 2018-01-01 Y HALDEN OIL CORP.0Z44 MIKWAN 7-29- 36-22W4",
        # the NGL flag "Y" before the name, name on both sides
        "ABGS0000106 FLAG 00-01-06-050-01W4 ACTIVE 2018-01-01 Y NORTHWIND RESOURCES LIMITED 0T01 NORTHWIND RESOURCES LIMITED",
        # cut-off row: no status date, no operator
        "ABGS0000107 00-01-07-050-01W4 GGS FOR",
    ]
    facilities = {"title": "Petrinex — Facility IDs", "page": 2, "retrieved_at": "2026-09-30", "text": "\n".join(rows)}
    _, parsed = reference_rows([ba, facilities])
    operators = {f["facility_code"]: f["operator_ba"] for f in parsed}
    assert operators == {"ABBT0000101": "A7X2", "ABBT0000102": "0T01", "ABBT0000103": "A7X2", "ABBT0000104": "A5Q9",
                         "ABGS0000105": "0Z44", "ABGS0000106": "0T01", "ABGS0000107": None}
    # A glued code whose name doesn't match the text before it is not taken
    wrong_name = dict(facilities, text="ABBT0000108 X 00-01-08-050-01W4 ACTIVE 2020-01-01 SOMEONE ELSEA5Q9 FIELD")
    assert reference_rows([ba, wrong_name])[1][0]["operator_ba"] is None


def test_reference_tables_save_and_evidence(tmp_path, monkeypatch):
    from backend import db
    from backend.pipeline.sources import petrinex_reference as petrinex
    from backend.report import evidence
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'ref.db').as_posix()}")
    monkeypatch.setattr(petrinex, "get_engine", lambda: engine)
    monkeypatch.setattr(evidence, "get_engine", lambda: engine)
    petrinex.save_reference_tables([BA_CHUNK] + FACILITY_CHUNKS)
    assert evidence.petrinex_retrieved() == "2026-09-26"
    text, sources = evidence._ba_evidence({"A5D4"}, "CENOVUS ENERGY", "2026-09-26")
    assert "[BA-A5D4] CENOVUS ENERGY INC. ACTIVE" in text and "A629" not in text, "by exact code"
    assert sources["BA-A5D4"]["url"].endswith("PRABAIdentifiers.pdf#page=3")
    assert "A629" in evidence._ba_evidence(set(), "CENOVUS", "2026-09-26")[0], "no code known: the name search"
    text, sources = evidence._facility_evidence({"A5D4"}, 1, "2026-09-26")
    assert "from all 2 facilities operated by BA code(s) A5D4" in text and "By type: IF 1, BT 1" in text
    assert "By operator code" not in text, "shown only for several codes"
    assert "[FAC-ABIF0000001] ROCK" in text and {"FACILITY-COUNT-1", "FAC-ABIF0000001", "FAC-ABBT0000002"} <= set(sources)
    with pytest.raises(ValueError):
        petrinex.save_reference_tables([BA_CHUNK])  # no facility rows: refused, old tables kept
    assert evidence.petrinex_retrieved() == "2026-09-26" and "[FAC-ABIF0000001]" in evidence._facility_evidence(
        {"A5D4"}, 1, "x")[0]
    assert "no facility is operated" in evidence._facility_evidence({"ZZZZ"}, 1, "x")[0]


def test_ba_evidence_with_a_code_is_an_exact_lookup(tmp_path, monkeypatch):
    """With a BA code on the target list, only that code's row: not other rows that contain the code somewhere
    (e.g. in a phone number), and a row repeated at a page break only once. Made-up companies."""
    from sqlalchemy import insert
    from backend import db
    from backend.report import evidence
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'ba.db').as_posix()}")
    monkeypatch.setattr(evidence, "get_engine", lambda: engine)
    with engine.begin() as conn:
        conn.execute(insert(db.petrinex_ba), [
            {"position": 0, "ba_code": "0026", "row_text": "0026 NORTHWIND CANADA ULC ACTIVE 1984-12-01 (403) 555-1234", "page": 1},
            {"position": 1, "ba_code": "0026", "row_text": "0026 NORTHWIND CANADA ULC ACTIVE 1984-12-01 (403) 555-1234", "page": 2},
            {"position": 2, "ba_code": "A9Z9", "row_text": "A9Z9 OTHER CO. LTD. ACTIVE 2001-01-01 (403) 555-0026", "page": 3}])
    text, sources = evidence._ba_evidence({"0026"}, "NORTHWIND", "2026-09-30")
    assert list(sources) == ["BA-0026"] and text.count("[BA-0026]") == 1 and "OTHER CO." not in text
    text, sources = evidence._ba_evidence(set(), "OTHER CO", "2026-09-30")
    assert list(sources) == ["BA-A9Z9"], "without a code, the name search as before"


def test_real_reference_tables_loaded():
    from sqlalchemy import select, func
    from backend.db import get_engine, petrinex_ba, petrinex_facilities
    with get_engine().connect() as conn:
        assert conn.execute(select(func.count()).select_from(petrinex_ba)).scalar() > 10_000
        assert conn.execute(select(func.count()).select_from(petrinex_facilities)).scalar() > 100_000


# ---------- emissions indicators (Petrinex flaring, venting, fuel) ----------

def test_emissions_evidence(temp_volumetric):
    import pandas as pd
    from backend.report import evidence
    V, _ = temp_volumetric

    def month(m, flare, vent, fuel, gas, operator="T001"):
        rows = [("FLARE", "GAS", flare), ("VENT", "GAS", vent), ("FUEL", "GAS", fuel), ("PROD", "GAS", gas),
                ("VENT", "CO2", 99_999)]  # a non-natural-gas vent stream, which must be left out
        return pd.DataFrame([{"ProductionMonth": m, "OperatorBAID": operator, "OperatorName": "TEST ENERGY LTD.",
                              "ActivityID": a, "ProductID": p, "Volume": v} for a, p, v in rows])

    V.save_month("2025-01", month("2025-01", 3000, 1000, 20000, 100000), "a")
    V.save_month("2026-01", month("2026-01", 6000, 500, 20000, 100000), "b")
    stored = V.load_manifest()
    text, sources = evidence._emissions_evidence(stored, {"T001": "TEST ENERGY LTD."}, {"T001"}, 2)
    assert text.startswith("Flaring and venting [EMISSIONS-2] for T001 TEST ENERGY LTD.")
    assert "2025 (1 months, partial) | 3k | 1k | 20k | 4.0%" in text, text   # (3000 + 1000) / 100000
    assert "2026 (1 months, partial) | 6k | 500 | 20k | 6.5%" in text
    assert "Last 12 months (2026-01 to 2026-01, only 1 of the 12 months in the data)" in text, "a calendar window"
    assert "Flared gas +100%" in text and "Vented gas -50%" in text and "Fuel gas +0%" in text
    assert list(sources) == ["EMISSIONS-2"]
    assert evidence._emissions_evidence(stored, {}, set(), 1) == ("", {})  # no BA codes: nothing to add
    V.save_month("2025-01", month("2025-01", 0, 0, 0, 100000), "c")
    V.save_month("2026-01", month("2026-01", 0, 0, 0, 100000), "d")
    assert evidence._emissions_evidence(V.load_manifest(), {}, {"T001"}, 1)[0] == "Flaring and venting: none reported to Petrinex."


# ---------- operator summary (one row per operator) ----------

@pytest.fixture
def temp_summary(tmp_path, monkeypatch):
    """A temp database with two volumetric operators (T001, T002) and one code with no volumes (T999)."""
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.gold import operator_summary as S
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'summary.db').as_posix()}")
    monkeypatch.setattr(S, "get_engine", lambda: engine)
    monkeypatch.setattr(S, "PERIOD_MONTHS", 1)  # period = 2026-08, compared with 2026-07

    def vol(month, ba, activity, product, volume):
        return {"production_month": month, "operator_ba_id": ba, "operator_name": f"{ba} ENERGY",
                "activity_id": activity, "product_id": product, "volume": volume}

    def facility(n, code, ftype, status):
        return {"position": n, "facility_code": f"AB{ftype}000000{n}", "facility_type": ftype, "status": status,
                "operator_ba": code, "row_text": "x", "page": 1}

    def licence(number, code, status, when):
        return {"licence_number": number, "ba_code": code, "licence_status": status, "licence_status_date": when}

    with engine.begin() as conn:
        conn.execute(insert(db.volumes), [
            vol("2026-07", "T001", "PROD", "OIL", 20_000), vol("2026-08", "T001", "PROD", "OIL", 30_000),
            vol("2026-08", "T001", "PROD", "GAS", 12_000), vol("2026-08", "T001", "PROD", "WATER", 60_000),
            vol("2026-08", "T001", "FLARE", "GAS", 600), vol("2026-08", "T001", "VENT", "GAS", 300),
            vol("2026-08", "T001", "DISP", "WATER", 999_999),  # not a summarized activity
            vol("2026-07", "T002", "PROD", "GAS", 500)])      # stopped producing before the period
        conn.execute(insert(db.petrinex_ba), [
            {"position": 0, "ba_code": "T001", "row_text": "T001 TEST ENERGY LTD. ACTIVE 2020-01-01 (403) 555-0000"},
            {"position": 1, "ba_code": "T002",
             "row_text": "T002 OLD CORP. CONTINUED OUT/AMALGAMATED 2026-01-01 (403) 555-0001"},
            {"position": 2, "ba_code": "T999", "row_text": "T999 NO VOLUMES INC. ACTIVE 2020-01-01"}])
        conn.execute(insert(db.petrinex_facilities), [
            facility(1, "T001", "IF", "ACTIVE"), facility(2, "T001", "BT", "ACTIVE"),
            facility(3, "T001", "BT", "SUSPENDED"), facility(4, "T999", "BT", "ACTIVE")])
        conn.execute(insert(db.well_licences), [
            licence("1", "T001", "Issued", "2026-09-01"), licence("2", "T001", "Abandoned", "2015-01-30"),
            licence("3", "T001", "Re-entered", "2020-01-01"), licence("4", "T999", "Issued", "2026-09-01")])
        # Incidents are never loaded here; inactive wells are loaded but have no rows for these operators
        conn.execute(insert(db.loads), [{"source": s, "unit": "snapshot", "loaded_at": "2026-09-28T00:00:00", "rows": 1}
                                        for s in ("petrinex_reference", "aer_well_licences", "aer_inactive_wells")])
    return S, engine


def test_operator_summary_totals_each_table_per_operator(temp_summary):
    import pandas as pd
    from datetime import date
    S, _ = temp_summary
    df = S.compute_summary(date(2026, 9, 29)).set_index("ba_code")
    assert list(df.index) == ["T001", "T002"], "one row per volumetric operator; T999 has no volumes"
    a, b = df.loc["T001"], df.loc["T002"]

    assert (a.operator_name, a.ba_status, a.ba_status_date) == ("T001 ENERGY", "ACTIVE", "2020-01-01")
    assert (a.period_start, a.period_end, a.first_month, a.last_month) == ("2026-08", "2026-08", "2026-07", "2026-08")
    assert (a.oil_m3, a.gas_e3m3, a.water_produced_m3, a.oil_change) == (30_000, 12_000, 60_000, 0.5)
    assert a.boe_per_day == round((30_000 * 6.2898 + 12_000 * 35.3147 / 6) / 31, 1)
    assert a.water_oil_ratio == 2.0 and a.flared_vented_share == 0.075  # (600 + 300) / 12,000
    assert (a.facilities, a.facilities_active, a.active_batteries, a.active_injection_disposal, a.water_facilities) \
        == (3, 2, 1, 1, 1)
    assert (a.well_licences, a.licences_issued, a.licences_re_entered, a.new_licences_12m) == (3, 1, 1, 1)
    assert a.inactive_wells == 0, "dataset loaded, no rows for the operator: zero"
    assert pd.isna(a.incidents) and pd.isna(a.top_failure_type_5y), "dataset not loaded: blank, not zero"

    assert b.ba_status == "CONTINUED OUT/AMALGAMATED" and b.last_production_month == "2026-07"
    assert b.oil_m3 == 0 and b.boe_per_day == 0 and pd.isna(b.liquids_share)
    assert pd.isna(b.gas_change), "500 10³m³ before is under the change threshold"
    assert b.facilities == 0 and b.well_licences == 0


def test_operator_summary_build_replaces_and_exports(temp_summary, tmp_path):
    import pandas as pd
    from sqlalchemy import select, func
    from backend.db import operator_summary, loads
    S, engine = temp_summary
    assert S.build_operator_summary() == 2
    assert S.build_operator_summary() == 2  # a rebuild replaces the rows instead of adding to them
    with engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(operator_summary)).scalar() == 2
        assert conn.execute(select(loads.c.rows).where(loads.c.source == "operator_summary")).scalar() == 2

    path = S.export_csv(str(tmp_path / "out.csv"), str(tmp_path / "out_companies.csv"))
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    assert list(df.columns[:5]) == ["operator_id", "ba_code", "operator_name", "province", "ba_status"]
    assert list(df.ba_code) == ["T001", "T002"], "largest producer first"
    assert df.facilities.tolist() == ["3", "0"] and df.incidents.tolist() == ["", ""], "whole numbers; blanks stay blank"


def test_operator_summary_export_builds_it_when_missing(temp_summary, tmp_path):
    S, _ = temp_summary
    path = S.export_csv(str(tmp_path / "first.csv"), str(tmp_path / "first_companies.csv"))
    assert open(path, encoding="utf-8-sig").read().count("\n") == 3  # header + 2 operators


def test_operator_summary_uses_the_report_definitions():
    from backend.pipeline.gold import operator_summary as S
    from backend.report import evidence as E
    assert [m[1:] for m in S.VOLUME_METRICS] == [m[1:] for m in E.VOLUME_METRICS]
    assert [m[1:] for m in S.EMISSION_METRICS] == [m[1:] for m in E.EMISSION_METRICS]
    assert (S.MIN_VOLUME_FOR_CHANGE, S.BBL_PER_M3, S.BOE_PER_10E3M3_GAS, S.WATER_TYPES) == \
        (E.MIN_VOLUME_FOR_CHANGE, E.BBL_PER_M3, E.BOE_PER_10E3M3_GAS, E.WATER_TYPES)


def test_update_rebuilds_operator_summary_last(monkeypatch):
    from backend.pipeline import update as build_db
    calls = []
    monkeypatch.setattr(build_db, "build_companies", lambda: calls.append("companies"))
    monkeypatch.setattr(build_db, "build_gold", lambda: calls.append("summary"))
    monkeypatch.setattr(build_db, "build_target_monthly", lambda: calls.append("monthly"))
    monkeypatch.setattr(build_db, "write_candidates", lambda: (calls.append("candidates"), ("x", 0))[1])
    assert build_db.update_all_sources(keys=["nothing"]) == []
    assert calls == ["companies", "summary", "monthly", "candidates"]

    def fail():
        raise ValueError("boom")
    monkeypatch.setattr(build_db, "build_gold", fail)
    assert build_db.update_all_sources(keys=["nothing"]) == ["operator_summary"]
    monkeypatch.setattr(build_db, "build_companies", fail)
    assert build_db.update_all_sources(keys=["nothing"]) == ["companies", "operator_summary"]
    monkeypatch.setattr(build_db, "build_target_monthly", fail)
    assert build_db.update_all_sources(keys=["nothing"]) == ["companies", "operator_summary", "target_monthly"]


def test_api_exports_the_stored_summary(temp_summary):
    from fastapi.testclient import TestClient
    from backend.web import server
    S, _ = temp_summary
    client = TestClient(server.app)
    missing = client.get("/export/operator_summary")
    assert missing.status_code == 404 and "Update data" in missing.json()["detail"], "never built: nothing to export"
    assert client.get("/status").json()["summary"] is None

    S.build_operator_summary()
    built_at = S.summary_record()["built_at"]
    res = client.get("/export/operator_summary")
    assert res.status_code == 200 and res.headers["content-type"].startswith("text/csv")
    assert f'filename="operator_summary_{built_at[:10].replace("-", "")}.csv"' in res.headers["content-disposition"]
    lines = res.content.decode("utf-8-sig").splitlines()
    assert lines[0].startswith("operator_id,ba_code,operator_name") and [l.split(",")[1] for l in lines[1:]] == ["T001", "T002"]
    assert client.get("/status").json()["summary"] == {"built_at": built_at, "rows": 2}
    assert client.get("/status").json()["company_summary"] == {"built_at": built_at, "rows": 2}, "no links: 2 groups"
    res = client.get("/export/company_summary")
    assert res.status_code == 200 and "company_summary_" in res.headers["content-disposition"]
    assert res.content.decode("utf-8-sig").splitlines()[0].startswith("group_id,group_name,main_ba_code")


def test_api_export_does_not_rebuild(temp_summary, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.web import server
    S, _ = temp_summary
    S.build_operator_summary()
    monkeypatch.setattr(S, "build_operator_summary", lambda *a: pytest.fail("the export must not rebuild the table"))
    monkeypatch.setattr(S, "compute_summary", lambda *a: pytest.fail("the export must not recompute the table"))
    assert TestClient(server.app).get("/export/operator_summary").status_code == 200


def test_real_operator_summary_matches_source_tables():
    import pandas as pd
    from sqlalchemy import select, func
    from backend.db import get_engine, operator_summary, volumes
    with get_engine().connect() as conn:
        rows = pd.read_sql(select(operator_summary), conn)
        codes = conn.execute(select(func.count(volumes.c.operator_ba_id.distinct()))).scalar()
        start, end = rows.period_start.iloc[0], rows.period_end.iloc[0]
        oil = conn.execute(select(func.sum(volumes.c.volume)).where(
            volumes.c.activity_id == "PROD", volumes.c.product_id == "OIL",
            volumes.c.production_month.between(start, end))).scalar()
    assert len(rows) == codes and rows.ba_code.is_unique, "one row per operator in the volumetric data"
    assert abs(rows.oil_m3.sum() - oil) < len(rows), "totals match the volumes table (rows rounded to 0.1 m³)"


# ---------- menu 2: backend first, then frontend ----------

class _FakeProcess:
    def __init__(self, exit_code=None):
        self.exit_code = exit_code

    def poll(self):
        return self.exit_code

    def wait(self):
        return self.exit_code


def test_wait_for_backend(monkeypatch):
    import requests
    from backend.web import launcher as R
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
    from backend.web import launcher as R
    monkeypatch.setattr(R, "_port_in_use", lambda host, port: True)
    monkeypatch.setattr(R.subprocess, "Popen", lambda *a, **k: pytest.fail("must not start anything"))
    R.startup_frontend_and_backend()
    assert "already in use" in capsys.readouterr().out


def test_menu2_does_not_start_frontend_if_backend_fails(monkeypatch, capsys):
    from backend.web import launcher as R
    started = []

    def fake_popen(cmd, **kwargs):
        started.append(cmd)
        return _FakeProcess(exit_code=1)  # the backend exits at once

    monkeypatch.setattr(R, "_port_in_use", lambda host, port: False)
    monkeypatch.setattr(R.subprocess, "Popen", fake_popen)
    R.startup_frontend_and_backend()
    assert len(started) == 1 and "uvicorn" in started[0], "only the backend was started"
    assert "the frontend was not started" in capsys.readouterr().out


# ---------- medallion pipeline: bronze, silver, quality, GHGRP, federal grants (temp database, no network) ----------

@pytest.fixture
def temp_pipeline(tmp_path, monkeypatch):
    """A temp database and bronze folder, with two made-up Petrinex operators: T001 (NORTHWIND RESOURCES LTD.)
    and T002 (BLUEFIELD ENERGY INC.)."""
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.gold import operator_summary
    from backend.report import evidence
    from backend.pipeline import bronze, silver, quality, companies, company_ids, company_candidates
    from backend.pipeline.gold import transfers, monthly
    from backend.pipeline.sources import grants
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'pipeline.db').as_posix()}")
    for module in (bronze, silver, quality, companies, company_ids, company_candidates, grants, evidence, operator_summary,
                   transfers, monthly):
        monkeypatch.setattr(module, "get_engine", lambda: engine)
    monkeypatch.setattr(bronze, "BRONZE_DIR", str(tmp_path / "bronze"))
    with engine.begin() as conn:
        conn.execute(insert(db.volumes), [
            {"production_month": "2026-08", "operator_ba_id": "T001", "operator_name": "NORTHWIND RESOURCES LTD.",
             "activity_id": "PROD", "product_id": "GAS", "volume": 5000.0},
            {"production_month": "2026-08", "operator_ba_id": "T002", "operator_name": "BLUEFIELD ENERGY INC.",
             "activity_id": "PROD", "product_id": "OIL", "volume": 900.0}])
        conn.execute(insert(db.petrinex_ba), [
            {"position": 0, "ba_code": "T001", "row_text": "T001 NORTHWIND RESOURCES LTD. ACTIVE 2000-01-01"},
            {"position": 1, "ba_code": "T002", "row_text": "T002 BLUEFIELD ENERGY INC. ACTIVE 2000-01-01"},
            {"position": 2, "ba_code": "T003", "row_text": "T003 GREYSTONE MIDSTREAM LTD. ACTIVE 2000-01-01"}])
    return engine


def _ghgrp_csvs():
    """Tiny GHGRP files with the real bilingual headers (UTF-8 with a BOM, thousands separators)."""
    import csv, io
    gas_header = ["GHGRP ID No. / No d'identification du PDGES", "Reference Year / Année de référence",
                  "Facility Name / Nom de l'installation", "Facility City or District or Municipality / Ville",
                  "Facility Province or Territory / Province ou territoire", "Latitude", "Longitude",
                  "Facility NPRI ID / Numéro d'identification de l'INRP", "Facility NAICS Code / Code SCIAN",
                  "English Facility NAICS Code Description / Description anglaise",
                  "Reporting Company Legal Name / Dénomination sociale", "Reporting Company Trade Name / Nom commercial",
                  "Reporting Company Business Number / Numéro d'entreprise", "CO2 (tonnes)", "CH4 (tonnes)",
                  "CH4 (tonnes CO2e / tonnes éq. CO2)", "N2O (tonnes CO2e / tonnes éq. CO2)",
                  "Total Emissions (tonnes CO2e) / Émissions totales (tonnes éq. CO2) - excl. CO2bio"]
    gas_rows = [
        ["G1", "2023", "Northwind Gas Plant", "Grande Prairie", "Alberta", "55", "-118", "1", "211110", "Oil and gas",
         "Northwind Resources Incorporated", "", "123456789RC0001", "90,000", "400", "10,000", "500", "100,500"],
        ["G1", "2024", "Northwind Gas Plant", "Grande Prairie", "Alberta", "55", "-118", "1", "211110", "Oil and gas",
         "Northwind Resources Incorporated", "", "123456789RC0001", "99,000", "400", "10,000", "1,000", "110,000"],
        ["G2", "2024", "Greystone Plant", "Edson", "Alberta", "53", "-116", "2", "486210", "Pipelines",
         "Greystone Midstream Ltd.", "", "987654321", "50,000", "100", "2,500", "0", "52,500"],
        ["G3", "2024", "Ontario Mill", "Sudbury", "Ontario", "46", "-81", "3", "322", "Paper",
         "Somebody Else Inc.", "", "111222333", "1", "0", "0", "0", "1"]]
    src_header = ["GHGRP ID No. / No d'identification du PDGES", "Reference Year / Année de référence",
                  "Facility Province or Territory / Province ou territoire", "Emission Source / Source d'emission",
                  "CH4 (tonnes CO2e / tonnes éq. CO2)", "Total Emissions from Source (tonnes CO2e) / Émissions totales",
                  "Total Facility Emissions (tonnes CO2e) / Émissions totales de l'installation"]
    src_rows = [["G1", "2024", "Alberta", "EC_FlaringEmissions", "1,000", "30,000", "110,000"],
                ["G1", "2024", "Alberta", "EC_GeneralStationaryCombustionEmissions", "500", "80,000", "110,000"],
                ["G2", "2024", "Alberta", "", "", "", "52,500"],  # a facility total with no source breakdown
                ["G3", "2024", "Ontario", "EC_VentingEmissions", "0", "1", "1"]]

    def as_csv(header, rows):
        out = io.StringIO()
        csv.writer(out).writerows([header] + rows)
        return out.getvalue().encode("utf-8-sig")
    from backend.pipeline.sources.ghgrp import BY_GAS, BY_SOURCE
    return {BY_GAS: as_csv(gas_header, gas_rows), BY_SOURCE: as_csv(src_header, src_rows)}


def test_cleaning_helpers():
    import pandas as pd
    from backend.pipeline.silver import match_key, business_number, number, text
    assert match_key("Headwater Exploration Incorporated") == match_key("HEADWATER EXPLORATION INC.") == "HEADWATER EXPLORATION"
    assert match_key("Westbrick Energy Ltd (1)") == "WESTBRICK ENERGY" and match_key("Oil & Gas Co.") == "OIL AND GAS"
    bns = business_number(pd.Series(["897686440RT0001", "897686440", "12345", None])).tolist()
    assert bns[:2] == ["897686440", "897686440"] and pd.isna(bns[2]) and pd.isna(bns[3]), "not 9 digits: missing"
    assert number(pd.Series(["1,234.5", "x"])).tolist()[0] == 1234.5 and text(pd.Series(["  a   b ", ""])).tolist()[:1] == ["a b"]


def test_bronze_keeps_latest_copy_and_spots_unchanged(temp_pipeline):
    from backend.pipeline import bronze
    assert bronze.save("demo", "file.csv", "http://x", b"one") is True
    first = bronze.records("demo")["file.csv"]
    assert bronze.save("demo", "file.csv", "http://x", b"one") is False, "same content: not a change"
    assert bronze.save("demo", "file.csv", "http://x", b"two") is True and bronze.read("demo", "file.csv") == b"two"
    again = bronze.records("demo")["file.csv"]
    assert again["fingerprint"] != first["fingerprint"] and again["bytes"] == 3
    assert not os.path.exists(bronze.path("demo", "file.csv") + ".part"), "no half-written file left"


def test_ghgrp_to_silver(temp_pipeline):
    from backend.db import ghgrp_emissions, ghgrp_sources
    from backend.pipeline.sources.ghgrp import GHGRPSource
    tables, links = GHGRPSource().to_silver(_ghgrp_csvs())
    e, s = tables[ghgrp_emissions], tables[ghgrp_sources]
    assert sorted(e.ghgrp_id.unique()) == ["G1", "G2"], "Alberta only"
    g1 = e[(e.ghgrp_id == "G1") & (e.year == 2024)].iloc[0]
    assert (g1.total_co2e_t, g1.business_number, g1.company_legal_name) == (110000.0, "123456789", "Northwind Resources Incorporated")
    assert set(s.source) == {"Flaring", "Stationary combustion"} and s.attrs["dropped_without_source"] == 1
    by_name = dict(zip(links.published_name, links.ba_code))
    assert by_name["Northwind Resources Incorporated"] == "T001", "matches NORTHWIND RESOURCES LTD. by cleaned name"
    assert by_name["Greystone Midstream Ltd."] == "T003", "an ACTIVE BA-list company without volumes still links"


def test_grants_keep_latest_amendment_and_link(temp_pipeline):
    import json
    from sqlalchemy import insert
    from backend.db import company_links, federal_grants
    from backend.pipeline.sources.grants import FederalGrantsSource, RESULTS, FIELDS
    with temp_pipeline.begin() as conn:  # GHGRP linked this business number to T001
        conn.execute(insert(company_links).values(source="ghgrp", published_name="Northwind Resources Incorporated",
                                                  business_number="123456789", ba_code="T001", method="name"))

    def grant(**kw):
        row = dict.fromkeys(FIELDS)
        row.update(owner_org="nrcan-rncan", owner_org_title="Natural Resources Canada | Ressources naturelles Canada",
                   prog_name_en="The Emissions Reduction Fund", agreement_title_en="Venting reduction")
        row.update(kw)
        return row
    records = [
        grant(ref_number="R1", agreement_number="ERF-1", amendment_number="0", agreement_value="1000000",
              recipient_legal_name="NORTHWIND RESOURCES LTD.", agreement_start_date="2022-03-10"),
        grant(ref_number="R2", agreement_number="ERF-1", amendment_number="1", amendment_date="2022-07-06",
              agreement_value="600000.0", recipient_legal_name="NORTHWIND RESOURCES LTD.", agreement_start_date="2022-03-10"),
        grant(ref_number="R3", agreement_number="CSJ-9", amendment_number="0", agreement_value="2500",
              owner_org="esdc-edsc", owner_org_title="Employment and Social Development Canada | Emploi",
              prog_name_en="Youth - Canada Summer Jobs", recipient_legal_name="Bluefield Energy Inc."),
        grant(ref_number="R4", agreement_number="X-1", amendment_number="0", agreement_value="50000",
              recipient_legal_name="Northwind Holdco", recipient_business_number="123456789RT0001")]
    raw = {RESULTS: json.dumps({"queried_names": [], "records": records}).encode()}
    tables, links = FederalGrantsSource().to_silver(raw)
    g = tables[federal_grants].set_index("ref_number")
    assert "R1" not in g.index and g.loc["R2", "value"] == 600000.0, "the latest amendment's total, not a sum"
    assert g.loc["R3", "relevant"] == 0 and g.loc["R2", "relevant"] == 1, "employment programs aren't initiatives"
    by_name = dict(zip(links.published_name, zip(links.ba_code, links.method)))
    assert by_name["NORTHWIND RESOURCES LTD."] == ("T001", "name") and by_name["Bluefield Energy Inc."] == ("T002", "name")
    assert by_name["Northwind Holdco"] == ("T001", "business number"), "linked through GHGRP's business number"


def test_runner_skips_unchanged_and_keeps_silver_when_checks_fail(temp_pipeline):
    import pandas as pd
    from sqlalchemy import select, func
    from backend.db import quality_checks, federal_grants
    from backend.pipeline import runner, quality, silver
    from backend.pipeline.base import PipelineSource

    class Fake(PipelineSource):
        key, name, content, fail = "fake", "Fake source", b"v1", False

        def fetch(self, previous):
            return {"f.txt": ("http://x", self.content)}

        def to_silver(self, raw):
            rows = pd.DataFrame([{c.name: None for c in federal_grants.columns}]).assign(
                agreement_key=raw["f.txt"].decode(), relevant=1)
            return {federal_grants: rows}, pd.DataFrame(columns=["published_name", "business_number", "ba_code", "method"])

        def checks(self, tables, links):
            return [quality.Check("demo", "fail" if self.fail else "pass", "", "")]

    src = Fake()
    assert runner.run_source(src) == "new" and runner.run_source(src) == "unchanged"
    src.content, src.fail = b"v2", True
    with pytest.raises(quality.QualityError):
        runner.run_source(src)
    with temp_pipeline.connect() as conn:
        assert conn.execute(select(federal_grants.c.agreement_key)).scalar() == "v1", "the previous silver data is kept"
        assert conn.execute(select(func.count()).select_from(quality_checks).where(quality_checks.c.status == "fail")).scalar() == 1
    src.fail = False
    assert runner.run_source(src) == "updated", "retried from the file already in bronze"
    assert silver.loaded("fake")["rows"] == 1


def test_ghgrp_and_grants_reach_gold_and_evidence(temp_pipeline):
    import json
    from sqlalchemy import insert
    from backend.db import loads
    from backend.pipeline.gold import operator_summary as S
    from backend.report import evidence
    from backend.pipeline import runner
    from backend.pipeline.sources.ghgrp import GHGRPSource
    from backend.pipeline.sources.grants import FederalGrantsSource, RESULTS

    class OfflineGHGRP(GHGRPSource):
        def fetch(self, previous):
            return {name: ("http://x", content) for name, content in _ghgrp_csvs().items()}

        def checks(self, tables, links):
            return []

    class OfflineGrants(FederalGrantsSource):
        def fetch(self, previous):
            record = {"ref_number": "R1", "agreement_number": "EIP-1", "amendment_number": "0", "agreement_value": "7000000",
                      "recipient_legal_name": "Northwind Resources Incorporated", "prog_name_en": "Energy Innovation Program",
                      "agreement_title_en": "CCUS pathways", "agreement_start_date": "2023-03-30", "owner_org": "nrcan",
                      "owner_org_title": "Natural Resources Canada | Ressources naturelles Canada"}
            return {RESULTS: ("http://x", json.dumps({"queried_names": [], "records": [record]}).encode())}

    assert runner.run_source(OfflineGHGRP()) == "new" and runner.run_source(OfflineGrants()) == "new"
    df = S.compute_summary().set_index("ba_code")
    t1, t2 = df.loc["T001"], df.loc["T002"]
    assert (t1.ghgrp_year, t1.ghgrp_facilities, t1.ghgrp_co2e_t, t1.ghgrp_flaring_co2e_t) == (2024, 1, 110000.0, 30000.0)
    assert round(t1.ghgrp_co2e_change, 4) == round(110000 / 100500 - 1, 4)
    assert (t1.grants, t1.grants_value, t1.grants_latest_start) == (1, 7000000.0, "2023-03-30")
    assert t2.ghgrp_facilities == 0 and pd_isna(t2.ghgrp_co2e_t) and t2.grants == 0, "not reported: blank, not zero"

    text, sources = evidence._ghgrp_evidence(evidence._silver_loaded("ghgrp"), {"T001"}, 2)
    assert "[GHGRP-2] (reported as: Northwind Resources Incorporated)" in text and "2024 110k (1 facilities)" in text
    assert "2024 vs. 2023: +9%" in text and "flaring 30k" in text and "Northwind Gas Plant (Grande Prairie) 110k" in text
    assert list(sources) == ["GHGRP-2"] and sources["GHGRP-2"]["url"] == evidence.GHGRP_SITE
    text, sources = evidence._grant_evidence(evidence._silver_loaded("federal_grants"), {"T001"}, 2)
    assert "[GRANTS-2]: 1 agreements, $7M" in text and "Energy Innovation Program (Natural Resources Canada): CCUS pathways" in text
    assert "no reporting company is linked" in evidence._ghgrp_evidence(evidence._silver_loaded("ghgrp"), {"T002"}, 1)[0]
    assert evidence._ghgrp_evidence({}, {"T001"}, 1) == ("", {}), "not loaded: no section"


def test_silver_table_gains_a_column(temp_pipeline):
    """A silver table whose columns changed in db.py is recreated in the load's transaction: a failed load keeps the
    old table and its rows (the DROP must be undone too), the next good load gets the new column."""
    import pandas as pd
    from sqlalchemy import MetaData, Table, Column, String, insert, inspect, select
    from backend.pipeline import silver
    old = Table("test_silver", MetaData(), Column("id", String(10), primary_key=True), Column("a", String(10)))
    new = Table("test_silver", MetaData(), Column("id", String(10), primary_key=True), Column("a", String(10)),
                Column("b", String(10)))
    old.create(temp_pipeline)
    with temp_pipeline.begin() as conn:
        conn.execute(insert(old).values(id="old", a="x"))
    no_links = pd.DataFrame(columns=["published_name", "business_number", "ba_code", "method"])
    columns = lambda: {c["name"] for c in inspect(temp_pipeline).get_columns("test_silver")}

    with pytest.raises(KeyError):  # the new column is missing from the data: the load fails part-way
        silver.replace("test", {new: pd.DataFrame({"id": ["n1"], "a": ["y"]})}, no_links, "fp")
    assert columns() == {"id", "a"}, "the failed load's DROP was undone"
    with temp_pipeline.connect() as conn:
        assert [tuple(r) for r in conn.execute(select(old))] == [("old", "x")], "old rows kept"
    assert not silver.loaded("test")

    assert silver.replace("test", {new: pd.DataFrame({"id": ["n1"], "a": ["y"], "b": ["z"]})}, no_links, "fp") == 1
    assert columns() == {"id", "a", "b"}
    with temp_pipeline.connect() as conn:
        assert [tuple(r) for r in conn.execute(select(new))] == [("n1", "y", "z")]
    assert silver.loaded("test")["fingerprint"] == "fp"
    assert silver.replace("test", {new: pd.DataFrame({"id": ["n2"], "a": ["y"], "b": ["z"]})}, no_links, "fp2") == 1, \
        "unchanged columns: rows replaced, table kept"


def pd_isna(value):
    import pandas as pd
    return pd.isna(value)


def test_real_pipeline_sources_loaded():
    from sqlalchemy import select, func
    from backend.db import get_engine, ghgrp_emissions, federal_grants, company_links
    from backend.pipeline.silver import loaded
    assert loaded("ghgrp").get("rows", 0) > 10_000 and loaded("federal_grants").get("rows", 0) > 50
    with get_engine().connect() as conn:
        assert conn.execute(select(func.min(ghgrp_emissions.c.year))).scalar() == 2004
        linked = conn.execute(select(func.count()).select_from(company_links).where(
            (company_links.c.source == "federal_grants") & company_links.c.ba_code.is_(None))).scalar()
        assert linked == 0, "every grant recipient was queried by an operator's name, so every one links"
        assert conn.execute(select(func.count()).select_from(federal_grants).where(federal_grants.c.relevant == 1)).scalar() > 20


# ---------- company IDs and the review file (temp database, made-up companies) ----------

@pytest.fixture
def temp_companies(temp_pipeline, tmp_path):
    """temp_pipeline plus: T004 NORTHWIND MIDSTREAM LTD. (a NORTHWIND family member sharing T001's Business Number)
    and T006 SUEDECO ENERGY LTD. (AMALGAMATED; its facilities now run by T002), and an operator summary."""
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.gold import operator_summary as S
    with temp_pipeline.begin() as conn:
        conn.execute(insert(db.volumes), [
            {"production_month": "2026-08", "operator_ba_id": "T004", "operator_name": "NORTHWIND MIDSTREAM LTD.",
             "activity_id": "PROD", "product_id": "GAS", "volume": 10.0},
            {"production_month": "2026-08", "operator_ba_id": "T006", "operator_name": "SUEDECO ENERGY LTD.",
             "activity_id": "PROD", "product_id": "OIL", "volume": 5.0}])
        conn.execute(insert(db.petrinex_ba), [
            {"position": 3, "ba_code": "T004", "row_text": "T004 NORTHWIND MIDSTREAM LTD. ACTIVE 2010-01-01"},
            {"position": 4, "ba_code": "T006", "row_text": "T006 SUEDECO ENERGY LTD. AMALGAMATED 2026-02-01"}])
        conn.execute(insert(db.petrinex_facilities), [
            {"position": n, "facility_code": f"ABBT000010{n}", "facility_type": "BT", "status": "ACTIVE",
             "operator_ba": "T002", "row_text": f"ABBT000010{n} SUEDECO BATTERY {n} 00-01-0{n}-050-01W4 ACTIVE 2026-03-01 T002",
             "page": 1} for n in range(6)])
        conn.execute(insert(db.company_links), [
            {"source": "ghgrp", "published_name": "Northwind Resources Incorporated", "business_number": "555666777",
             "ba_code": "T001", "method": "name"},
            {"source": "ghgrp", "published_name": "Northwind Midstream Ltd.", "business_number": "555666777",
             "ba_code": "T004", "method": "name"}])
        conn.execute(insert(db.loads), [{"source": "petrinex_reference", "unit": "snapshot", "rows": 5,
                                         "loaded_at": "2026-09-30T00:00:00"}])
    S.build_operator_summary()
    return tmp_path


def _review(path, rows):
    import csv
    from backend.pipeline.company_ids import REVIEW_COLUMNS
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=REVIEW_COLUMNS)
        writer.writeheader()
        writer.writerows([dict(dict.fromkeys(REVIEW_COLUMNS, ""), **r) for r in rows])
    return str(path)


def test_companies_apply_only_confirmed_links(temp_companies):
    from backend.pipeline.company_ids import compute_companies
    review = _review(temp_companies / "review.csv", [
        {"kind": "subsidiary", "child_ba_code": "T004", "parent_ba_code": "T001", "status": "confirmed"},
        {"kind": "successor", "child_ba_code": "T006", "parent_ba_code": "T002", "since": "2026-02-01", "status": "Confirmed"},
        {"kind": "alias", "child_name": "Northwind Oil Sands LP", "parent_ba_code": "T001", "status": "confirmed"},
        {"kind": "subsidiary", "child_ba_code": "T002", "parent_ba_code": "T001", "status": "candidate"},
        {"kind": "subsidiary", "child_ba_code": "T003", "parent_ba_code": "T001", "status": "rejected"},
        {"kind": "subsidiary", "child_ba_code": "T003", "parent_ba_code": "ZZZZ", "status": "confirmed"}])
    df, ids, checks = compute_companies(review)
    c = df.set_index("company_id")
    assert {"CO-T001", "CO-T002", "CO-T003", "CO-T004", "CO-T006"} <= set(c.index), "every code is a company"
    assert (c.loc["CO-T004", "parent_company_id"], c.loc["CO-T004", "group_company_id"], c.loc["CO-T004", "relation"]) == \
        ("CO-T001", "CO-T001", "subsidiary")
    assert (c.loc["CO-T006", "group_company_id"], c.loc["CO-T006", "since"]) == ("CO-T002", "2026-02-01")
    assert pd_isna(c.loc["CO-T002", "parent_company_id"]) and c.loc["CO-T002", "group_company_id"] == "CO-T002", \
        "candidate and rejected rows are not applied"
    alias = ids[(ids.id_type == "name") & (ids.value == "Northwind Oil Sands LP")]
    assert alias.company_id.tolist() == ["CO-T001"] and alias.source.tolist() == ["review"]
    assert set(ids[ids.id_type == "business_number"].company_id) == {"CO-T001", "CO-T004"}
    status = {chk.name: chk.status for chk in checks}
    assert status["review rows applied"] == "warn", "the row with an unknown parent code is reported, not applied"
    assert status["no cycles in parent links"] == "pass" and status["every Petrinex reporter has a company"] == "pass"
    assert status["business number in one group only"] == "pass", "T001 and T004 share a BN but are now one group"


def test_companies_refuse_a_parent_cycle(temp_companies):
    import pytest as _pytest
    from backend.pipeline import quality
    from backend.pipeline.company_ids import compute_companies, build_companies
    review = _review(temp_companies / "cycle.csv", [
        {"kind": "subsidiary", "child_ba_code": "T004", "parent_ba_code": "T001", "status": "confirmed"},
        {"kind": "subsidiary", "child_ba_code": "T001", "parent_ba_code": "T004", "status": "confirmed"}])
    _, _, checks = compute_companies(review)
    assert {c.name: c.status for c in checks}["no cycles in parent links"] == "fail"
    with _pytest.raises(quality.QualityError):
        build_companies(review)


def test_companies_skip_a_child_confirmed_under_two_parents(temp_companies):
    import pandas as pd
    from backend.pipeline.company_ids import compute_companies
    review = _review(temp_companies / "conflict.csv", [
        {"kind": "successor", "child_ba_code": "T006", "parent_ba_code": "T002", "status": "confirmed"},
        {"kind": "subsidiary", "child_ba_code": "T006", "parent_ba_code": "T001", "status": "confirmed"},
        {"kind": "subsidiary", "child_ba_code": "T004", "parent_ba_code": "T001", "status": "confirmed"}])
    df, _, checks = compute_companies(review)
    c = df.set_index("company_id")
    assert pd.isna(c.loc["CO-T006", "parent_company_id"]), "contradictory rows: neither applied"
    assert c.loc["CO-T004", "parent_company_id"] == "CO-T001", "the other rows still apply"
    applied = next(chk for chk in checks if chk.name == "review rows applied")
    assert applied.status == "warn" and "T006 is confirmed under different parents (T001, T002)" in applied.detail


def test_company_candidates_and_review_file(temp_companies):
    import pandas as pd
    from backend.pipeline import company_ids
    from backend.pipeline.company_candidates import suggest, write_candidates
    company_ids.build_companies(_review(temp_companies / "empty.csv", []))
    found = suggest().set_index("child_ba_code")
    family = found.loc["T004"]
    assert (family.kind, family.parent_ba_code, family.strength) == ("subsidiary", "T001", "strong")
    assert "named NORTHWIND" in family.evidence and "Business Number 555666777" in family.evidence, "evidence merged"
    successor = found.loc["T006"]
    assert (successor.kind, successor.parent_ba_code, successor.strength, successor.since) == \
        ("successor", "T002", "strong", "2026-02-01")
    assert "6 of 6 facilities named SUEDECO now under T002" in successor.evidence
    assert set(suggest().status) == {"candidate"}, "nothing is suggested as confirmed"

    review, candidates = str(temp_companies / "review_new.csv"), str(temp_companies / "candidates.csv")
    assert write_candidates(review, candidates) == (review, len(found)), "first run writes the review file"
    assert write_candidates(review, candidates) == (candidates, 0), "then only new candidates"
    kept = pd.read_csv(review, dtype=str, keep_default_na=False)
    kept[kept.child_ba_code != "T006"].to_csv(review, index=False)
    assert write_candidates(review, candidates)[1] == 1


def test_company_groups_in_the_summaries(temp_companies):
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline import company_ids
    from backend.pipeline.gold import operator_summary as S
    with company_ids.get_engine().begin() as conn:
        conn.execute(insert(db.ghgrp_emissions), [  # a GHGRP reporter only a confirmed alias links to T001
            {"ghgrp_id": "G9", "year": y, "company_legal_name": "Northwind Oil Sands LP", "total_co2e_t": t, "ch4_co2e_t": 1.0}
            for y, t in ((2023, 40_000.0), (2024, 50_000.0))])
        conn.execute(insert(db.loads).values(source="ghgrp", unit="silver", rows=2, loaded_at="2026-09-30T00:00:00"))
    company_ids.build_companies(_review(temp_companies / "groups.csv", [
        {"kind": "subsidiary", "child_ba_code": "T004", "parent_ba_code": "T001", "status": "confirmed"},
        {"kind": "successor", "child_ba_code": "T006", "parent_ba_code": "T002", "status": "confirmed"},
        {"kind": "alias", "child_name": "Northwind Oil Sands LP", "parent_ba_code": "T001", "status": "confirmed"}]))
    per_code = S.compute_summary()
    assert S.assign_operator_ids(per_code) == 0, "the fixture's build numbered them already; numbered once only"
    per_code = S.compute_summary()
    rows = per_code.set_index("ba_code")
    # A-Z by name: BLUEFIELD ENERGY (T002), NORTHWIND MIDSTREAM (T004), NORTHWIND RESOURCES (T001), SUEDECO (T006)
    assert rows.operator_id.to_dict() == {"T001": 3, "T002": 1, "T004": 2, "T006": 4}
    assert (rows.loc["T004", "group_id"], rows.loc["T004", "group_name"], rows.loc["T004", "parent_ba_code"],
            rows.loc["T004", "relation"]) == (3, "NORTHWIND RESOURCES LTD.", "T001", "subsidiary")
    assert rows.loc["T001", "group_id"] == 3 and pd_isna(rows.loc["T001", "parent_ba_code"]), "its own group"
    assert (rows.loc["T001", "ghgrp_co2e_t"], rows.loc["T001", "ghgrp_prior_co2e_t"]) == (50_000.0, 40_000.0),         "a confirmed alias counts under its company's own code"

    groups = S.compute_company_summary(per_code).set_index("group_id")
    assert len(groups) == 2 and groups.members.sum() == len(per_code), "every code in exactly one group"
    g = groups.loc[3]
    assert (g.members, g.member_ba_codes, g.main_ba_code, g.group_name) == (2, "T001; T004", "T001", "NORTHWIND RESOURCES LTD.")
    assert g.gas_e3m3 == rows.loc["T001", "gas_e3m3"] + rows.loc["T004", "gas_e3m3"], "volumes summed"
    assert g.boe_per_day == round(rows.loc["T001", "boe_per_day"] + rows.loc["T004", "boe_per_day"], 1)
    assert g.ghgrp_co2e_change == 0.25, "(50,000 / 40,000) - 1, from the group's sums"
    assert g.liquids_share == 0.0, "both members produce gas only"
    successor = groups.loc[1]
    assert successor.member_ba_codes == "T002; T006" and successor.oil_m3 == 905.0, "a successor's volumes count under its buyer"

    # A new operator later gets the next number; nobody else's number moves
    from sqlalchemy import insert as _insert
    with company_ids.get_engine().begin() as conn:
        conn.execute(_insert(db.volumes).values(production_month="2026-08", operator_ba_id="T007", operator_name="AARDVARK OIL LTD.",
                                                activity_id="PROD", product_id="OIL", volume=1.0))
    S.build_operator_summary()
    after = S.compute_summary().set_index("ba_code").operator_id.to_dict()
    assert after["T007"] == 5 and {k: after[k] for k in ("T001", "T002", "T004", "T006")} == {"T001": 3, "T002": 1, "T004": 2, "T006": 4}


TARGETS = [
    {"name": "Northwind Resources Ltd.", "ba_code": "", "priority": "high"},  # name search: T001 only
    {"name": "Northwind", "ba_code": "", "priority": "high"},                 # name search: T001 and T004
    {"name": "Bluefield", "ba_code": "t002", "priority": "low"},              # the list's code, any case
    {"name": "Nobody Energy Inc.", "ba_code": "", "priority": "low"},         # no match: kept, blank
]


def test_target_summaries_cut_both_tables_to_the_list(temp_companies, monkeypatch):
    from fastapi.testclient import TestClient
    from backend import targets
    from backend.pipeline import company_ids
    from backend.pipeline.gold import operator_summary as S
    from backend.web import server
    company_ids.build_companies(_review(temp_companies / "targets.csv", [
        {"kind": "subsidiary", "child_ba_code": "T004", "parent_ba_code": "T001", "status": "confirmed"}]))
    S.build_operator_summary()
    ops, groups = S.target_summaries(TARGETS)
    assert list(ops.columns[:4]) == ["target_name", "target_priority", "ba_code", "operator_id"]
    assert [(r.target_name, r.ba_code) for r in ops.iloc[:-1].itertuples()] == [
        ("Northwind Resources Ltd.", "T001"), ("Northwind", "T001"), ("Northwind", "T004"), ("Bluefield", "T002")], \
        "the list's order; the same codes the report would search"
    last = ops.iloc[-1]
    assert last.target_name == "Nobody Energy Inc." and pd_isna(last.ba_code) and pd_isna(last.operator_id), \
        "a target with no match keeps its row, blank"
    t001_group = int(ops.iloc[0].group_id)
    assert list(groups.group_id) == [t001_group, int(ops.iloc[3].group_id)], "groups in the list's order, no repeats"
    assert groups.iloc[0].target_names == "Northwind Resources Ltd.; Northwind" and groups.iloc[0].members == 2
    assert groups.columns[0] == "target_names"

    paths = S.export_target_csv(TARGETS, str(temp_companies / "exports"))
    assert [os.path.basename(p)[:15] for p in paths] == ["target_operator", "target_companie"]
    assert S.export_target_csv([]) is None, "no target list: nothing written"

    client = TestClient(server.app)
    monkeypatch.setattr(targets, "load_target_operators", lambda: TARGETS)
    res = client.get("/export/target_operator_summary")
    assert res.status_code == 200 and "target_operator_summary_" in res.headers["content-disposition"]
    assert len(res.content.decode("utf-8-sig").splitlines()) == 1 + len(ops)
    res = client.get("/export/target_company_summary")
    assert res.status_code == 200 and res.content.decode("utf-8-sig").startswith("target_names,group_id")
    monkeypatch.setattr(targets, "load_target_operators", lambda: [])
    assert client.get("/export/target_operator_summary").status_code == 404


def test_real_target_summaries_match_report_codes():
    from backend.targets import load_target_operators
    from backend.pipeline.gold.operator_summary import target_summaries, summary_record
    targets = load_target_operators()
    if not targets or not summary_record():
        pytest.skip("no target list or summary")
    ops, groups = target_summaries(targets)
    assert list(dict.fromkeys(ops.target_name)) == [t["name"] for t in targets], "every target, in order"
    assert set(groups.group_id) == set(ops.group_id.dropna())


def _petrinex_zip(csv_text):
    """A Petrinex-style download: a zip holding a zipped CSV."""
    import zipfile
    inner = io_bytes()
    with zipfile.ZipFile(inner, "w") as z:
        z.writestr("Facility Operator History-AB.CSV", csv_text)
    outer = io_bytes()
    with zipfile.ZipFile(outer, "w") as z:
        z.writestr("Facility Operator History-AB.csv.zip", inner.getvalue())
    return outer.getvalue()


def io_bytes():
    import io
    return io.BytesIO()


OPERATOR_HISTORY_CSV = (
    "FacilityID,FacilityProvinceState,FacilityType,FacilityIdentifier,FacilityName,FacilitySubType,FacilitySubTypeDesc,"
    "OperatorBAID,OperatorName,StartDate,EndDate\n"
    # F1: the merged company T006 (a confirmed successor of T002) hands over in 2026-02
    "ABBT0000001,AB,BT,0000001,SUEDECO BATTERY,322,CRUDE OIL,T006,SUEDECO ENERGY LTD.,2020-01,2026-01\n"
    "ABBT0000001,AB,BT,0000001,SUEDECO BATTERY,322,CRUDE OIL,T002,BLUEFIELD ENERGY INC.,2026-02,9999-12\n"
    # F2: an asset sale from T003 to T001 in 2026-01
    "ABGS0000002,AB,GS,0000002,GREYSTONE GATHERING,621,GAS GATHERING,T003,GREYSTONE MIDSTREAM LTD.,2020-01,2025-12\n"
    "ABGS0000002,AB,GS,0000002,GREYSTONE GATHERING,621,GAS GATHERING,T001,NORTHWIND RESOURCES LTD.,2026-01,9999-12\n"
    # F3: a reorganisation inside the T001 group (T004 is a confirmed subsidiary of T001)
    "ABBT0000003,AB,BT,0000003,NORTHWIND BATTERY,322,CRUDE OIL,T004,NORTHWIND MIDSTREAM LTD.,2019-01,2026-02\n"
    "ABBT0000003,AB,BT,0000003,NORTHWIND BATTERY,322,CRUDE OIL,T001,NORTHWIND RESOURCES LTD.,2026-03,9999-12\n"
    # F4: never moved
    "ABBT0000004,AB,BT,0000004,STAY PUT,322,CRUDE OIL,T001,NORTHWIND RESOURCES LTD.,2015-01,9999-12\n")


def test_operator_history_silver_and_transfers(temp_companies):
    from datetime import date
    from backend.db import facility_operator_history
    from backend.pipeline import company_ids, runner
    from backend.pipeline.gold import transfers, operator_summary as S
    from backend.pipeline.sources.petrinex_operator_history import FacilityOperatorHistorySource, FILE
    from backend.report import evidence
    company_ids.build_companies(_review(temp_companies / "history.csv", [
        {"kind": "subsidiary", "child_ba_code": "T004", "parent_ba_code": "T001", "status": "confirmed"},
        {"kind": "successor", "child_ba_code": "T006", "parent_ba_code": "T002", "status": "confirmed"}]))

    source = FacilityOperatorHistorySource()
    tables, _ = source.to_silver({FILE: _petrinex_zip(OPERATOR_HISTORY_CSV)})
    h = tables[facility_operator_history]
    assert len(h) == 7 and h[h.facility_id == "ABBT0000004"].end_month.isna().all(), "9999-12 = still the operator"
    statuses = [c.status for c in source.checks(tables, None)]
    assert statuses[0] == "fail" and set(statuses[1:]) == {"pass"}, "only the minimum row count fails on a tiny file"

    class Offline(FacilityOperatorHistorySource):
        def fetch(self, previous):
            return {FILE: ("http://x", _petrinex_zip(OPERATOR_HISTORY_CSV))}

        def checks(self, tables, links):
            return []  # the real file's minimum row count doesn't apply to this tiny one
    assert runner.run_source(Offline()) == "new"

    moves = transfers.compute_transfers().set_index("month")
    assert len(moves) == 3, "one row per month x from x to; F4 never moved"
    assert (moves.loc["2026-02", "from_ba"], moves.loc["2026-02", "to_ba"], moves.loc["2026-02", "kind"]) == ("T006", "T002", "merger")
    assert (moves.loc["2026-01", "kind"], moves.loc["2026-01", "facility_types"]) == ("asset transfer", "GS 1")
    assert moves.loc["2026-03", "kind"] == "internal", "within a confirmed group, and not a successor"
    transfers.build_transfers()

    rows = S.compute_summary(date(2026, 9, 30)).set_index("ba_code")
    assert (rows.loc["T001", "facilities_acquired_12m"], rows.loc["T004", "facilities_divested_12m"]) == (1, 0), \
        "the asset transfer counts, the internal move doesn't (T003 has no volumes, so no summary row)"
    assert (rows.loc["T002", "facilities_acquired_12m"], rows.loc["T006", "facilities_divested_12m"]) == (1, 1), "a merger counts"
    assert pd_isna(rows.loc["T001", "last_deal_month"]), "a 1-facility move is not a deal (10+)"

    loaded = evidence._loads_record("facility_transfers")
    text, sources = evidence._transfer_evidence(loaded, {"T002"}, 4, date(2026, 9, 30))
    assert text.startswith("Acquisitions and divestitures [TRANSFERS-4]") and "acquired 1 facilities in 1 moves" in text
    assert "2026-02: acquired 1 facilities from SUEDECO ENERGY LTD. (T006); BT 1; merger" in text
    assert sources["TRANSFERS-4"]["url"] == evidence.TRANSFERS_SITE
    assert "no facility changed hands" in evidence._transfer_evidence(loaded, {"T999"}, 1, date(2026, 9, 30))[0]
    assert evidence._transfer_evidence({}, {"T002"}, 1, date(2026, 9, 30)) == ("", {}), "not built: no section"


def test_amalgamated_seller_merges_only_into_its_main_buyer(temp_companies):
    """No confirmed links: T006 (AMALGAMATED 2026-02) hands 5 facilities to T002 and 1 to T003 around its
    amalgamation. T002 got most of them: the merger. T003's single facility: an asset sale."""
    from backend.pipeline import company_ids, runner
    from backend.pipeline.gold import transfers
    from backend.pipeline.sources.petrinex_operator_history import FacilityOperatorHistorySource, FILE
    company_ids.build_companies(_review(temp_companies / "none.csv", []))
    header = OPERATOR_HISTORY_CSV.split("\n")[0]
    rows = [f"ABBT000009{n},AB,BT,000009{n},SUEDECO {n},322,CRUDE OIL,T006,SUEDECO ENERGY LTD.,2020-01,2026-01\n"
            f"ABBT000009{n},AB,BT,000009{n},SUEDECO {n},322,CRUDE OIL,T002,BLUEFIELD ENERGY INC.,2026-02,9999-12"
            for n in range(5)]
    rows.append("ABBT0000099,AB,BT,0000099,SUEDECO 9,322,CRUDE OIL,T006,SUEDECO ENERGY LTD.,2020-01,2026-02\n"
                "ABBT0000099,AB,BT,0000099,SUEDECO 9,322,CRUDE OIL,T003,GREYSTONE MIDSTREAM LTD.,2026-03,9999-12")

    class Offline(FacilityOperatorHistorySource):
        def fetch(self, previous):
            return {FILE: ("http://x", _petrinex_zip(header + "\n" + "\n".join(rows) + "\n"))}

        def checks(self, tables, links):
            return []
    runner.run_source(Offline())
    kinds = transfers.compute_transfers().set_index("to_ba").kind.to_dict()
    assert kinds == {"T002": "merger", "T003": "asset transfer"}


WELL_COLUMNS = ["WellID", "LicenceNumber", "LicenseeID", "LinkedFacilityID", "LinkedFacilityOperatorBAID", "Field",
                "FieldName", "AreaName", "PoolDeposit", "PoolDepositName", "WellStatusFluid", "WellStatusMode",
                "WellStatusType", "WellStatusStructure", "WellStatusDate", "SpudDate", "HorizontalDrill",
                "LicenceStatus", "OrphanWellFlg", "WellName"]  # WellName: a column Atlas doesn't keep


def _well_csv(rows):
    return ",".join(WELL_COLUMNS) + "\n" + "\n".join(",".join(r) for r in rows) + "\n"


# Made-up wells: T001 (group with T004) and T002
WELL_ROWS = [
    # well id, licence, licensee, facility, facility operator, field, field name, area, pool, pool name,
    # fluid, mode, type, structure, status date, spud, direction, licence status, orphan, name
    ["ABWI100010100101W400", "0000001", "t001", "ABBT0000001", "T001", "0001", "PEMBINA", "", "0010001", "CARDIUM A",
     "CR-OIL", "PUMP", "N/A", "N/A", "2020-01-01", "2026-03-01", "HORIZONTAL", "ISSUED", "N", "W1"],
    ["ABWI100010100101W400", "0000001", "t001", "ABBT0000002", "T001", "0001", "PEMBINA", "", "0010001", "CARDIUM A",
     "CR-OIL", "PUMP", "N/A", "N/A", "2020-01-01", "2026-03-01", "HORIZONTAL", "ISSUED", "N", "W1"],  # 2nd link
    ["ABWI100010100101W402", "0000001", "T001", "", "", "0001", "PEMBINA", "", "", "",
     "GAS", "FLOW", "N/A", "COMMIN", "2021-01-01", "2026-03-01", "HORIZONTAL", "ISSUED", "N", "W1b"],  # same bore
    ["ABWI100020200202W500", "0000002", "T004", "", "", "0002", "KAYBOB", "", "0020001", "COMMINGLED POOL 001",
     "GAS", "FLOW", "N/A", "COMMIN", "2019-01-01", "2015-06-01", "VERTICAL", "ISSUED", "N", "W2"],
    ["ABWI100030300303W400", "0000003", "T001", "", "", "0998", "UNDEFINED", "", "", "",
     "N/A", "SUSP", "N/A", "N/A", "2018-01-01", "2010-01-01", "", "SUSPENSION", "Y", "W3"],
    ["ABWI100040400404W400", "0000004", "T002", "", "", "0003", "PROVOST", "", "", "",
     "N/A", "ABAN", "N/A", "N/A", "2012-01-01", "1990-01-01", "VERTICAL", "ABANDONED", "N", "W4"],
    # an active SAGD well: a type, no mode (thermal wells carry no mode in the data)
    ["ABWI100050500505W400", "0000005", "T004", "", "", "0004", "LEISMER", "ATHABASCA", "0040001", "***",
     "N/A", "N/A", "SAGD", "N/A", "2016-01-01", "2014-01-01", "HORIZONTAL", "ISSUED", "N", "W5"],
]


def test_well_infrastructure_silver_evidence_and_summary(temp_companies):
    from datetime import date
    from backend.db import well_infrastructure
    from backend.pipeline import company_ids, runner
    from backend.pipeline.gold import operator_summary as S
    from backend.pipeline.sources.petrinex_well_infrastructure import WellInfrastructureSource, FILE
    from backend.report import evidence
    zipped = _petrinex_zip(_well_csv(WELL_ROWS))
    tables, _ = WellInfrastructureSource().to_silver({FILE: zipped})
    wells = tables[well_infrastructure].set_index("well_id")
    assert len(wells) == 6, "a well linked to two facilities is kept once"
    assert wells.loc["ABWI100010100101W400", "licensee_ba"] == "T001" and pd_isna(wells.loc["ABWI100010100101W400", "status_type"])

    class Offline(WellInfrastructureSource):
        def fetch(self, previous):
            return {FILE: ("http://x", zipped)}

        def checks(self, tables, links):
            return []
    assert runner.run_source(Offline()) == "new"
    company_ids.build_companies(_review(temp_companies / "wells.csv", [
        {"kind": "subsidiary", "child_ba_code": "T004", "parent_ba_code": "T001", "status": "confirmed"}]))

    loaded = evidence._silver_loaded("petrinex_well_infrastructure")
    text, sources = evidence._well_evidence(loaded, {"T001", "T004"}, 2, date(2026, 9, 30))
    assert text.startswith("Wells [WELLINFRA-2]") and sources["WELLINFRA-2"]["url"] == evidence.WELLS_SITE
    assert "5 in all; producing 3 (flowing 2, pumping 1), by fluid: gas 2, crude oil 1; thermal wells active" in text
    assert "not told apart in the data) 1; active injection, disposal and water source wells 0; suspended 1; abandoned (wells or zones) 0" in text
    assert "not by volume): Pembina 2 (50%), Kaybob 1 (25%), Leismer 1 (25%). Oil sands areas: ATHABASCA 1." in text
    assert "Producing zones (pool named for its formation, single-zone wells): Cardium 1; commingled" in text
    assert "commingled (several zones reported together) 50% of these wells; zone not given (confidential or unassigned) 25%" in text,         "a masked pool (***) is not a zone"
    assert "Drilling (wellbores spudded): 2023 0, 2024 0, 2025 0, 2026 1 (2026 to date); horizontal 100%" in text, \
        "the recompleted wellbore counts once"
    assert "Orphan Well Association: 1" in text
    assert "no well is licensed" in evidence._well_evidence(loaded, {"T006"}, 1, date(2026, 9, 30))[0]
    assert evidence._well_evidence({}, {"T001"}, 1, date(2026, 9, 30)) == ("", {}), "not loaded: no section"

    rows = S.compute_summary(date(2026, 9, 30)).set_index("ba_code")
    assert (rows.loc["T001", "wells_producing"], rows.loc["T001", "wells_suspended"], rows.loc["T001", "wells_spudded_12m"],
            rows.loc["T001", "wells_horizontal_spudded_12m"]) == (2, 1, 1, 1)
    assert rows.loc["T002", "wells_abandoned"] == 1 and rows.loc["T004", "wells_producing"] == 1
    assert (rows.loc["T004", "wells_thermal_active"], rows.loc["T001", "wells_thermal_active"]) == (1, 0)
    groups = S.compute_company_summary(rows.reset_index(), date(2026, 9, 30)).set_index("main_ba_code")
    assert groups.loc["T001", "wells_producing"] == 3, "summed over the group"


def test_real_well_infrastructure_loaded():
    from backend.pipeline.silver import loaded
    from backend.pipeline.gold.operator_summary import stored_summary
    assert loaded("petrinex_well_infrastructure").get("rows", 0) > 500_000
    s = stored_summary()
    current = s[(s.last_production_month >= "2025-09") & (s.province == "AB")]  # the well list is Alberta's
    assert (current.wells_producing > 0).mean() > 0.8, "most current producers license producing wells"
    assert s.wells_producing.sum() > 100_000


def test_real_operator_history_loaded():
    from sqlalchemy import select, func
    from backend.db import get_engine, facility_operator_history, facility_transfers
    from backend.pipeline.silver import loaded
    assert loaded("petrinex_operator_history").get("rows", 0) > 300_000
    with get_engine().connect() as conn:
        open_periods = conn.execute(select(func.count()).select_from(facility_operator_history)
                                    .where(facility_operator_history.c.end_month.is_(None))).scalar()
        assert open_periods > 100_000, "most facilities have a current operator"
        kinds = dict(conn.execute(select(facility_transfers.c.kind, func.count()).group_by(facility_transfers.c.kind)).all())
        assert {"merger", "asset transfer"} <= set(kinds)


def test_report_evidence_covers_the_company_group(temp_companies):
    """A target's evidence covers every BA code of its confirmed company group; aliases count; a merger into the
    group stays an acquisition while an internal move doesn't. Made-up companies."""
    from datetime import date
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline import company_ids
    from backend.report import evidence
    company_ids.build_companies(_review(temp_companies / "report.csv", [
        {"kind": "subsidiary", "child_ba_code": "T004", "parent_ba_code": "T001", "status": "confirmed"},
        {"kind": "successor", "child_ba_code": "T006", "parent_ba_code": "T002", "since": "2026-02-01", "status": "confirmed"},
        {"kind": "alias", "child_name": "Northwind Oil Sands LP", "parent_ba_code": "T001", "status": "confirmed"}]))
    codes, line = evidence._company_group({"T001"})
    assert codes == {"T001", "T004"} and "T001 " in line and "(parent)" in line and "(subsidiary of T001)" in line
    assert evidence._company_group({"T004"})[0] == {"T001", "T004"}, "a subsidiary brings its whole group"
    assert evidence._company_group({"T003"}) == ({"T003"}, ""), "no confirmed links: unchanged, no line"
    assert "(successor of T002 since 2026-02-01)" in evidence._company_group({"T002"})[1]
    assert "Northwind Oil Sands LP" in evidence._published_names("ghgrp", codes), "a confirmed alias counts"
    assert "Northwind Oil Sands LP" not in evidence._published_names("ghgrp", {"T002"})

    with company_ids.get_engine().begin() as conn:
        conn.execute(insert(db.facility_transfers), [
            {"month": "2026-02", "from_ba": "T006", "from_name": "SUEDECO ENERGY LTD.", "to_ba": "T002",
             "to_name": "BLUEFIELD ENERGY INC.", "facilities": 12, "facility_types": "BT 12", "kind": "merger"},
            {"month": "2026-03", "from_ba": "T002", "from_name": "BLUEFIELD ENERGY INC.", "to_ba": "T006",
             "to_name": "SUEDECO ENERGY LTD.", "facilities": 3, "facility_types": "BT 3", "kind": "asset transfer"},
            {"month": "2026-04", "from_ba": "T002", "from_name": "BLUEFIELD ENERGY INC.", "to_ba": "T003",
             "to_name": "GREYSTONE MIDSTREAM LTD.", "facilities": 4, "facility_types": "GS 4", "kind": "asset transfer"}])
    text, _ = evidence._transfer_evidence({"loaded_at": "2026-09-30T00:00:00"}, {"T002", "T006"}, 1, date(2026, 9, 30))
    assert "acquired 12 facilities in 1 moves" in text and "divested 4 in 1 moves" in text, \
        "the merger into the group counts once, as acquired; a move between its own codes doesn't count"
    assert "acquired 12 facilities from SUEDECO ENERGY LTD. (T006); BT 12; merger" in text


def test_real_companies_built():
    from sqlalchemy import select, func
    from backend.db import get_engine, companies, company_identifiers, volumes
    with get_engine().connect() as conn:
        reporters = {c for (c,) in conn.execute(select(volumes.c.operator_ba_id).distinct())}
        codes = {c for (c,) in conn.execute(select(companies.c.main_ba_code))}
        assert reporters <= codes, "every Petrinex reporter is a company"
        dup = conn.execute(select(company_identifiers.c.value).where(company_identifiers.c.id_type == "ba_code")
                           .group_by(company_identifiers.c.value).having(func.count() > 1)).first()
        assert dup is None, "a BA code belongs to one company"


# ---------- database connection (no server, no network: connection strings, settings checks, schema) ----------

def _db(**env):
    from backend.db_connection import DatabaseSettings
    return DatabaseSettings.from_env(env)


def test_database_defaults_to_the_local_sqlite_file():
    from backend.db_connection import database_url, problems, LOCAL_SQLITE_URL, describe
    s = _db()
    assert s.type == "sqlite" and problems(s) == [] and database_url(s) == LOCAL_SQLITE_URL
    assert describe(s).startswith("Local SQLite file") and LOCAL_SQLITE_URL.endswith("data/metafor.db")
    assert database_url(_db(DATABASE_URL="postgresql+psycopg://u:p@h/db")) == "postgresql+psycopg://u:p@h/db", \
        "DATABASE_URL overrides everything"


def test_sql_server_connection_strings_are_encrypted_and_escaped():
    from backend.db_connection import odbc_connection_string
    azure = odbc_connection_string(_db(DB_TYPE="azure_sql", DB_SERVER="atlas.database.windows.net", DB_NAME="metafor",
                                       DB_AUTH="sql", DB_USER="atlas_app", DB_PASSWORD="p;a}ss"))
    parts = azure.split(";")
    assert parts[0] == "Driver={ODBC Driver 18 for SQL Server}" and "Server=tcp:atlas.database.windows.net,1433" in parts
    assert {"Encrypt=yes", "TrustServerCertificate=no", "UID=atlas_app", "Database=metafor"} <= set(parts)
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
    from backend.db_connection import problems, database_url
    assert problems(_db(DB_TYPE="oracle")) == ["DB_TYPE='oracle' is not one of: sqlite, sqlserver, azure_sql"]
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
    from backend.db_connection import describe
    s = _db(DB_TYPE="azure_sql", DB_SERVER="a.database.windows.net", DB_NAME="m", DB_AUTH="sql", DB_USER="u",
            DB_PASSWORD="hunter2secret")
    assert "hunter2secret" not in describe(s) and "hunter2secret" not in repr(s)
    assert describe(s) == "Azure SQL Database a.database.windows.net / m (SQL Server Authentication as u)"
    for url in ("mssql+pyodbc://u:hunter2secret@host/db?driver=ODBC+Driver+18+for+SQL+Server",
                "mssql+pyodbc:///?odbc_connect=Driver%3D%7BODBC%7D%3BPWD%3Dhunter2secret%3BUID%3Du",
                "mssql+pyodbc:///?odbc_connect=Driver={ODBC};PWD=hunter2secret;UID=u"):
        assert "hunter2secret" not in describe(_db(DATABASE_URL=url)), url


def test_sql_server_engine_needs_pyodbc_and_uses_bulk_inserts(monkeypatch):
    import sys
    from backend.db_connection import make_engine, engine_options, database_url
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
    for table in metadata.sorted_tables:
        str(CreateTable(table).compile(dialect=dialect))
        for index in table.indexes:
            str(CreateIndex(index).compile(dialect=dialect))
        keys = [("primary key", list(table.primary_key.columns), 900)] + \
               [(i.name, list(i.columns), 1700) for i in table.indexes]
        for name, columns, limit in keys:
            for c in columns:
                assert not (isinstance(c.type, String) and c.type.length is None), f"{table.name}.{c.name} needs a length"
            size = sum(c.type.length if isinstance(c.type, String) else 8 for c in columns)
            assert size <= limit, f"{table.name} {name}: {size} bytes"
        assert not [c.name for c in table.columns if c.name.lower() in RESERVED_WORDS], table.name


def test_check_connection_on_a_local_file(tmp_path, capsys):
    from backend.db_connection import check_connection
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
    from backend.web import jobs
    for _ in range(200):
        if jobs.current()["status"] != "running":
            return jobs.current()
        time.sleep(0.05)
    pytest.fail("job didn't finish")


def test_errors_get_codes():
    import smtplib, sqlite3, zipfile
    import requests
    from sqlalchemy.exc import OperationalError
    from backend import alerts
    from backend.pipeline.quality import QualityError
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
    from backend import alerts
    from backend.pipeline.sources import aer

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
    from backend import alerts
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
    alerts.record("report", alerts.AtlasError("E501", "rate limit reached"))
    alerts.send_alert(alerts.failures(), "update + report (menu 1)")
    sender, to, message = sent[-1]
    assert (sender, to) == ("atlas@example.com", "me@example.org")
    assert "Subject: Atlas: 2 failure(s) in update + report (menu 1)" in message and "(E101, E501)" in message
    subject, body = alerts.build_alert(alerts.failures(), "x")
    assert "[E101] aer_incidents" in body and "E501: The free requests are used up" in body

    monkeypatch.setattr(alerts, "ALERT_EMAIL", "")
    with pytest.raises(alerts.AtlasError, match="ALERT_EMAIL"):
        alerts.send_alert(alerts.failures(), "x")


def test_end_of_run_offers_the_error_report(monkeypatch, capsys):
    import types
    from backend import alerts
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


def test_menu_records_a_stopped_report(monkeypatch, capsys):
    import main
    from backend import alerts
    import backend.report as report
    asked = []

    def stopped(**kwargs):
        raise alerts.AtlasError("E701", "No data has been ingested yet")
    replies = iter(["4", "y"])  # the option, then yes to "Continue?"
    monkeypatch.setattr("builtins.input", lambda prompt="": next(replies))
    monkeypatch.setattr(report, "run_email_report", stopped)
    monkeypatch.setattr(alerts, "finish_run", lambda label, ask=None: asked.append((label, [f.code for f in alerts.failures()])))
    main.main()
    assert "Stopped: [E701] report: No data yet." in capsys.readouterr().out
    assert asked == [("report (menu 4)", ["E701"])]


def test_web_job_failures_and_error_report(monkeypatch):
    from fastapi.testclient import TestClient
    from backend import alerts
    from backend.web import jobs, server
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
        raise alerts.AtlasError("E501", "rate limit")
    jobs.start("report", report)
    job = _wait_for_job()
    assert (job["status"], job["error_code"], [f["code"] for f in job["failures"]]) == ("failed", "E501", ["E501"])

    jobs.start("update", lambda: {"failed": []})
    _wait_for_job()
    assert client.post("/jobs/alert").status_code == 404, "no failures: nothing to send"
    jobs._job["failures"] = [vars(alerts.record("x", TimeoutError("t")))]
    monkeypatch.setattr(alerts, "alert_configured", lambda: False)
    assert client.post("/jobs/alert").status_code == 400


# ---------- AER in-situ presentations and the vector DB (made-up decks, fake downloads and embeddings) ----------

INSITU_PAGE = ('<a href="/prd/documents/oilsands/insitu-presentations/2025-northwind-tarsands-9001.pdf">a</a>'
               '<a href="/documents/oilsands/insitu-presentations/2024-northwind-tarsands-9001.pdf">b</a>'
               '<a href="/documents/oilsands/insitu-presentations/2021%2520Athabasca%2520Bluefield%2520Lake%25209002.pdf">c</a>'
               '<a href="/documents/other/not-a-presentation.pdf">d</a>')


def _approvals_xlsx():
    import io
    import pandas as pd
    rows = [["Approval No.", "Well_Licence_Number", "Current Approval Holder Name", "Scheme Name",
             "Current Approval Holder ID"],
            ["9001B", "0000001", "Northwind Resources Ltd.", "Tarsands", "T001"],
            ["9001C", "0000002", "Northwind Resources Ltd.", "Tarsands", "T001"]]
    buffer = io.BytesIO()
    pd.DataFrame([["Active In Situ Scheme Approval Well List"], ["Date: 2026-07-31"]] + rows).to_excel(
        buffer, header=False, index=False)
    return buffer.getvalue()


def test_insitu_names_links_and_approvals():
    from backend.pipeline.sources import aer_insitu as A
    urls = A.list_presentations(INSITU_PAGE)
    assert len(urls) == 3 and all(u.startswith("https://www.aer.ca/") for u in urls), "only presentation PDFs"
    assert A.parse_name(urls[0]) == ("2025", "9001", "northwind")
    assert A.parse_name(urls[2]) == ("2021", "9002", "bluefield"), "encoded spaces, region word skipped"
    assert A.approval_holders(_approvals_xlsx()) == {"9001": ("T001", "Northwind Resources Ltd.", "Tarsands")}, \
        "amendment letters dropped"
    assert A._boilerplate.sub("", "Overview\n© 2025 Northwind Resources Ltd.\nmore").split() == ["Overview", "more"]


def test_insitu_source_downloads_each_deck_once(temp_pipeline, tmp_path, monkeypatch):
    from sqlalchemy import select
    from backend import db
    from backend.pipeline.sources import aer_insitu as A
    downloads = []

    def fake_fetch(url, since=None, timeout=600):
        downloads.append(url)
        if url == A.PAGE_URL:
            return INSITU_PAGE.encode()
        if url == A.APPROVALS_URL:
            return _approvals_xlsx()
        return b"%PDF fake"
    monkeypatch.setattr(A, "fetch", fake_fetch)
    monkeypatch.setattr(A, "extract_pages", lambda data: ["Title", "Pad 7 will start steam injection in 2026. " * 3])
    monkeypatch.setattr(A, "CACHE_DIR", str(tmp_path / "insitu"))
    monkeypatch.setattr(A, "FILE_NAME_HOLDERS", {"bluefield": "T002"})
    monkeypatch.setattr(A, "get_engine", lambda: temp_pipeline)
    source = A.AerInsituSource()
    docs = source.fetch_documents()
    assert len([u for u in downloads if u.endswith(".pdf")]) == 3
    assert len(docs) == 3, "the title slide (too little text) is left out"
    assert docs[0].metadata["holder_ba"] == "T001" and docs[0].metadata["page"] == 2
    source.save_tables([])
    with temp_pipeline.connect() as conn:
        rows = {r.file_name: r for r in conn.execute(select(db.insitu_presentations))}
    assert rows["2021-athabasca-bluefield-lake-9002.pdf"].linked_by == "file name"
    assert rows["2025-northwind-tarsands-9001.pdf"].linked_by == "AER approval list"
    downloads.clear()
    source.fetch_documents()
    assert not [u for u in downloads if u.endswith(".pdf")], "cached decks aren't downloaded again"


def test_structured_sources_are_not_embedded(tmp_path, monkeypatch):
    from langchain_core.documents import Document
    from backend.documents import vector_store
    from backend.documents.base import Source
    from backend.documents.registry import EMBEDDED, SOURCES
    from backend.pipeline import update
    assert "petrinex" in SOURCES and "petrinex" not in EMBEDDED and "aer_insitu" in EMBEDDED
    monkeypatch.setattr(vector_store, "VECTOR_DB_DIR", str(tmp_path))
    for path in vector_store.db_paths("rows"):
        open(path, "w").write("old")
    saved = []

    class Rows(Source):
        key, embed = "rows", False

        def fetch_documents(self):
            return [Document(page_content="T001 NORTHWIND", metadata={"title": "List", "url": "u", "page": 1})]

        def save_tables(self, chunks):
            saved.append(len(chunks))
    monkeypatch.setattr(update, "model", None)  # an embedding attempt would fail
    update.update_source(Rows())
    assert saved == [1] and not any(os.path.exists(p) for p in vector_store.db_paths("rows")), "old vectors removed"


def _fake_vector_db(monkeypatch, chunks):
    """retrieval sees `chunks`; a chunk's vector, and a query's, is a one-hot on its topic word."""
    import numpy as np
    from backend.documents import retrieval
    words = ["technology", "plans", "water", "emissions", "compliance"]
    topic = lambda text: next((i for i, w in enumerate(words) if w in text.lower()), 0)
    one_hot = lambda i: np.eye(len(words), dtype="float32")[i]
    monkeypatch.setattr(retrieval, "get_databases", lambda: {"aer_insitu": {
        "chunks": chunks, "vectors": np.array([one_hot(topic(c["text"])) for c in chunks])}})
    query_word = {"technology": 0, "development plans": 1, "water": 2, "emissions": 3, "compliance": 4}
    from backend.report.evidence import INSITU_TOPICS
    queries = {q: one_hot(query_word[t]) for t, q in INSITU_TOPICS}
    monkeypatch.setattr(retrieval, "_encode", lambda texts: np.array([queries.get(t, one_hot(0)) for t in texts]))


def test_insitu_evidence_takes_one_passage_per_topic_from_the_latest_decks(temp_pipeline, monkeypatch):
    from sqlalchemy import insert
    from backend import db
    from backend.report import evidence
    with temp_pipeline.begin() as conn:
        conn.execute(insert(db.insitu_presentations), [
            {"file_name": f"{y}-northwind-tarsands-9001.pdf", "url": f"https://x/{y}.pdf", "year": y, "approval": "9001",
             "scheme": "Tarsands", "holder_ba": "T001", "linked_by": "AER approval list", "chars": 5000}
            for y in ("2024", "2025")] + [
            {"file_name": "2026-northwind-tarsands-9001.pdf", "url": "https://x/2026.pdf", "year": "2026", "approval": "9001",
             "scheme": "Tarsands", "holder_ba": "T001", "linked_by": "AER approval list", "chars": 0}])  # scanned: no text

    def chunk(year, page, text):
        return {"text": text, "title": f"AER in-situ performance presentation: Tarsands (approval 9001), {year}",
                "url": f"https://x/{year}.pdf", "page": page, "retrieved_at": "2026-10-02", "approval": "9001",
                "year": year, "scheme": "Tarsands", "holder_ba": "T001"}
    body = " The scheme continued steady operations across every pad this year." * 6  # enough words to be a passage
    _fake_vector_db(monkeypatch, [
        chunk("2024", 3, "Old technology slide from 2024" + body),
        chunk("2025", 4, "Technology pilot results (chart)"),  # a chart's title only: too few words
        chunk("2025", 5, "Technology: NCG co-injection pilot on pad 12" + body),
        chunk("2025", 9, "Development plans: pad 14 drilling in 2026" + body),
        chunk("2025", 11, "Water: 92% produced water recycle " + body + " " + "x" * 900),
        chunk("2025", 14, "Compliance history: two contraventions" + body),
    ])
    text, sources = evidence._insitu_evidence({"T001"}, 3)
    assert text.startswith("AER in-situ performance presentations (the operator's own statements")
    assert "latest deck per scheme: Tarsands (9001) 2025" in text and "Old technology" not in text
    assert "- technology [INSITU-9001-2025-p5] (Tarsands 2025, p. 5): Technology: NCG co-injection" in text
    assert "[INSITU-9001-2025-p9]" in text and "[INSITU-9001-2025-p14]" in text
    water = next(line for line in text.split("\n") if line.startswith("- water"))
    assert water.endswith("…") and len(water.split("): ", 1)[1]) == evidence.INSITU_CHARS + 1, "a long passage is cut"
    assert "INSITU-9001-2025-p4" not in sources, "a chart title alone isn't a passage"
    assert sources["INSITU-9001-2025-p5"]["url"] == "https://x/2025.pdf#page=5"
    assert len(sources) == 4, "no topic repeats a passage another topic took (emissions had no slide of its own)"
    assert evidence._insitu_evidence({"T002"}, 1) == ("", {}), "no thermal scheme: no section"


# ---------- Saskatchewan: volumes by province, SK codes in Alberta company groups (temp DB, made-up companies) ----------

def test_volumes_are_kept_per_province(temp_volumetric):
    import pandas as pd
    V, engine = temp_volumetric
    rows = pd.DataFrame({"ProductionMonth": ["2026-01"], "OperatorBAID": ["T001"], "OperatorName": ["NORTHWIND"],
                         "ActivityID": ["PROD"], "ProductID": ["OIL"], "Volume": [100.0]})
    V.save_month("2026-01", rows, "ab1")
    V.save_month("2026-01", rows.assign(OperatorBAID="10001", Volume=40.0), "sk1", province="SK")
    V.save_month("2026-01", rows.assign(Volume=120.0), "ab2")  # replacing Alberta's month leaves Saskatchewan's
    got = V.operator_volumes({"T001", "10001"}).set_index("operator_ba_id")
    assert (got.loc["T001", "volume"], got.loc["T001", "province"]) == (120.0, "AB")
    assert (got.loc["10001", "volume"], got.loc["10001", "province"]) == (40.0, "SK")
    assert V.load_manifest()["2026-01"]["zip_sha256"] == "ab2" and V.load_manifest("SK")["2026-01"]["zip_sha256"] == "sk1"
    assert V.source_key("SK") == "petrinex_volumetric_sk" and V.URL.format(province="SK", month="2026-01").endswith("/SK/Vol/2026-01/CSV")


def test_old_volumes_table_gets_its_province_column(tmp_path):
    import sqlite3
    from backend import db
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.execute("create table volumes (production_month varchar(7) not null, operator_ba_id varchar(10) not null, "
                "operator_name varchar(200), activity_id varchar(20) not null, product_id varchar(20) not null, volume float)")
    con.execute("insert into volumes values ('2026-01', 'T001', 'X', 'PROD', 'OIL', 1.0)")
    con.commit()
    con.close()
    db.get_engine(f"sqlite:///{path.as_posix()}")
    con = sqlite3.connect(path)
    assert con.execute("select province from volumes").fetchall() == [("AB",)], "existing rows are Alberta's"
    con.close()


def test_saskatchewan_codes_join_the_alberta_company_with_the_same_name():
    from backend.pipeline.company_ids import same_company_links
    reported = {"T001": "NORTHWIND RESOURCES LTD.", "10001": "Northwind Resources Ltd", "T002": "BLUEFIELD ENERGY INC.",
                "T003": "BLUEFIELD ENERGY CORP.", "10002": "BLUEFIELD ENERGY", "10003": "PRAIRIE OIL LTD.", "10004": ""}
    provinces = {"T001": "AB", "T002": "AB", "T003": "AB", "10001": "SK", "10002": "SK", "10003": "SK", "10004": "SK"}
    assert same_company_links(reported, provinces) == {"10001": "T001"}, \
        "an exact cleaned name only; two Alberta matches (BLUEFIELD) or none link nothing; a blank name never links"


def test_company_summary_splits_production_by_province(temp_companies):
    from datetime import date
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline import company_ids
    from backend.pipeline.gold import operator_summary as S
    from backend.report import evidence
    with company_ids.get_engine().begin() as conn:
        conn.execute(insert(db.volumes), [
            {"production_month": "2026-08", "operator_ba_id": "10001", "operator_name": "Northwind Resources Ltd",
             "activity_id": "PROD", "product_id": "OIL", "volume": 300.0, "province": "SK"},
            {"production_month": "2026-08", "operator_ba_id": "10009", "operator_name": "WATER ONLY CORP.",
             "activity_id": "DISP", "product_id": "WATER", "volume": 50.0, "province": "SK"}])
    company_ids.build_companies(_review(temp_companies / "sk.csv", []))
    S.build_operator_summary()
    rows = S.compute_summary(date(2026, 9, 30)).set_index("ba_code")
    assert (rows.loc["10001", "province"], rows.loc["10001", "relation"]) == ("SK", "same company")
    groups = S.compute_company_summary(rows.reset_index(), date(2026, 9, 30)).set_index("main_ba_code")
    t001 = groups.loc["T001"]
    assert t001.provinces == "AB; SK" and t001.boe_per_day_sk > 0 and t001.boe_per_day_ab > 0
    assert abs(t001.boe_per_day - t001.boe_per_day_ab - t001.boe_per_day_sk) < 0.2, "the split adds up"
    assert groups.loc["10009", "provinces"] == "", "water handling isn't production"
    codes, line = evidence._company_group({"T001"})
    assert "10001" in codes and "(its Saskatchewan code, for T001)" in line


# ---------- Monthly series per target (temp DB, made-up companies) ----------

def test_monthly_series_per_target(temp_companies, monkeypatch):
    import zipfile
    from sqlalchemy import insert
    from fastapi.testclient import TestClient
    from backend import db, targets
    from backend.pipeline import company_ids
    from backend.pipeline.gold import monthly as M
    from backend.pipeline.gold import operator_summary as S
    from backend.web import server
    with company_ids.get_engine().begin() as conn:
        conn.execute(insert(db.volumes), [
            {"production_month": "2026-07", "operator_ba_id": "T001", "operator_name": "NORTHWIND RESOURCES LTD.",
             "activity_id": "PROD", "product_id": "GAS", "volume": 3100.0, "province": "AB"},
            {"production_month": "2026-08", "operator_ba_id": "10001", "operator_name": "Northwind Resources Ltd",
             "activity_id": "PROD", "product_id": "OIL", "volume": 300.0, "province": "SK"}])
        conn.execute(insert(db.well_infrastructure), [
            {"well_id": "ABWI100010106603W400", "licensee_ba": "T001", "spud_date": "2026-07-15"},
            {"well_id": "ABWI100010106603W402", "licensee_ba": "T001", "spud_date": "2026-07-15"},  # same wellbore
            {"well_id": "ABWI100020106603W400", "licensee_ba": "T004", "spud_date": "2026-08-01"},
            {"well_id": "ABWI100030106603W400", "licensee_ba": "T001", "spud_date": "2021-05-01"}])  # before the data
        conn.execute(insert(db.facility_transfers), [
            {"month": "2026-08", "from_ba": "T006", "to_ba": "T001", "facilities": 12, "kind": "merger"},
            {"month": "2026-07", "from_ba": "T001", "to_ba": "T003", "facilities": 4, "kind": "asset transfer"},
            {"month": "2026-08", "from_ba": "T001", "to_ba": "T004", "facilities": 2, "kind": "asset transfer"}])
        conn.execute(insert(db.incidents), [
            {"incident_number": "X1", "incident_date": "2026-08-05", "ba_code": "T004"},
            {"incident_number": "X2", "incident_date": "2026-08-20", "ba_code": "T002"}])
    company_ids.build_companies(_review(temp_companies / "monthly.csv", [
        {"kind": "subsidiary", "child_ba_code": "T004", "parent_ba_code": "T001", "status": "confirmed"}]))
    S.build_operator_summary()

    df = M.compute_monthly(TARGETS)
    assert list(df.columns) == M.COLUMNS
    assert list(dict.fromkeys(df.target_name)) == ["Northwind Resources Ltd.", "Northwind", "Bluefield"], \
        "the list's order; a target matching no code has no rows"
    north = df[df.target_name == "Northwind"].set_index(["province", "month"])
    assert north.iloc[0].ba_codes == "10001; T001; T004", "the whole group, with its Saskatchewan code"
    assert set(north.index) == {(p, m) for p in ("All", "AB", "SK") for m in ("2026-07", "2026-08")}
    aug = north.loc[("All", "2026-08")]
    assert (aug.gas_e3m3, aug.oil_m3, aug.days) == (5010.0, 300.0, 31)
    assert abs(aug.boe_per_day - (300 * S.BBL_PER_M3 + 5010 * S.BOE_PER_10E3M3_GAS) / 31) < 0.1
    assert north.loc[("AB", "2026-08")].oil_m3 == 0 and north.loc[("SK", "2026-08")].oil_m3 == 300
    jul_ab = north.loc[("AB", "2026-07")]
    assert jul_ab.gas_e3m3 == 3100 and jul_ab.liquids_share == 0 and pd_isna(jul_ab.water_oil_ratio), "no oil: no ratio"
    jul = north.loc[("All", "2026-07")]
    assert (jul.wells_spudded, jul.facilities_divested, jul.facilities_acquired) == (1, 4, 0), \
        "one wellbore (two events); the sale to an outside code"
    assert (aug.wells_spudded, aug.facilities_acquired, aug.facilities_divested, aug.releases) == (1, 12, 0, 1), \
        "the merger counts as acquired; a move between the group's own codes doesn't count"
    assert pd_isna(north.loc[("SK", "2026-08")].releases), "Alberta-only events are blank on Saskatchewan rows"
    assert set(df[df.target_name == "Bluefield"].province) == {"All", "AB"}

    folder = M.export_monthly(TARGETS, str(temp_companies / "monthly"))
    assert sorted(os.listdir(folder)) == ["all_targets_monthly.csv", "bluefield.csv", "northwind.csv",
                                          "northwind_resources_ltd.csv"]
    assert M.export_monthly([]) is None

    client = TestClient(server.app)
    monkeypatch.setattr(targets, "load_target_operators", lambda: TARGETS)
    res = client.get("/export/target_monthly", params={"target": "Northwind"})
    assert res.status_code == 200 and 'filename="monthly_northwind_' in res.headers["content-disposition"]
    assert len(res.content.decode("utf-8-sig").splitlines()) == 1 + len(north)
    res = client.get("/export/target_monthly")
    assert res.headers["content-type"] == "application/zip"
    assert "northwind.csv" in zipfile.ZipFile(__import__("io").BytesIO(res.content)).namelist()
    assert client.get("/export/target_monthly", params={"target": "Someone Else"}).status_code == 404
    assert list(df.year.unique()) == [2026] and df.columns[4] == "year"


def test_monthly_series_stored_and_copied_to_an_export_database(temp_companies, tmp_path, monkeypatch):
    import sqlite3
    import pytest as _pytest
    from backend import db
    from backend.alerts import AtlasError
    from backend.db_connection import DatabaseSettings, LOCAL_SQLITE_URL
    from backend.pipeline.gold import monthly as M
    assert M.build_target_monthly(TARGETS) == len(M.compute_monthly(TARGETS))
    stored = M.stored_monthly()
    assert set(stored.target_name) == {"Northwind Resources Ltd.", "Northwind", "Bluefield"}
    assert stored.built_at.nunique() == 1 and stored.year.dtype.kind == "i"

    path = tmp_path / "company.db"
    con = sqlite3.connect(path)
    con.execute("create table target_monthly (target_name varchar(200), month varchar(7))")  # an older layout
    con.execute("create table their_own_table (x integer)")
    con.execute("insert into their_own_table values (7)")
    con.commit()
    con.close()
    settings = DatabaseSettings(url=f"sqlite:///{path.as_posix()}")
    monkeypatch.setattr(M, "build_target_monthly", lambda: None)  # export what's stored
    assert M.export_monthly_to_db(settings) == len(stored)
    assert M.export_monthly_to_db(settings) == len(stored), "replaced, never appended"
    con = sqlite3.connect(path)
    assert con.execute("select count(*) from target_monthly").fetchone()[0] == len(stored)
    columns = [r[1] for r in con.execute("pragma table_info(target_monthly)")]
    assert columns == [c.name for c in db.target_monthly.c], "an older layout is recreated"
    assert con.execute("select x from their_own_table").fetchall() == [(7,)], "nothing else in their database changes"
    assert con.execute("select count(*) from sqlite_master where type='table'").fetchone()[0] == 2
    con.close()

    assert M.export_settings({"EXPORT_DB_TYPE": "azure_sql", "EXPORT_DB_SERVER": "s.database.windows.net",
                              "EXPORT_DB_NAME": "atlas", "EXPORT_DB_AUTH": "entra_mfa", "EXPORT_DB_USER": "a@b.com",
                              "DB_TYPE": "sqlserver"}).type == "azure_sql", "EXPORT_ names only"
    assert M.export_settings({"DB_TYPE": "sqlserver"}) is None
    for bad, message in ((None, "No export database"), (DatabaseSettings(type="sqlite"), "Atlas's own"),
                         (DatabaseSettings(type="sqlserver"), "DB_SERVER"), (DatabaseSettings(url=LOCAL_SQLITE_URL), "own database")):
        monkeypatch.setattr(M, "export_settings", lambda: None)
        with _pytest.raises(AtlasError) as e:
            M.check_export_settings(bad)
        assert e.value.code == "E401" and message in str(e.value)


# ---------- Terminal menu: every option asks y/n first ----------

def test_menu_options_ask_to_confirm(monkeypatch, capsys):
    import main
    answers = iter(["maybe", "Y"])
    assert main.confirm("3", ask=lambda _: next(answers)) is True, "asked again until y or n"
    assert "Please type y or n." in capsys.readouterr().out
    assert main.confirm("4", ask=lambda _: "no") is False and "Cancelled" in capsys.readouterr().out

    def eof(_):
        raise EOFError
    assert main.confirm("1", ask=eof) is False, "no answer counts as no"
    assert set(main.OPTIONS) >= set(main.RUN_LABELS) and all(effect for _, effect in main.OPTIONS.values())

    ran = []
    monkeypatch.setattr(main, "run", lambda choice: ran.append(choice))
    replies = iter(["3", "n"])
    monkeypatch.setattr("builtins.input", lambda _="": next(replies))
    main.main()
    assert ran == [], "cancelled: the option never runs"
    replies = iter(["6", "y"])
    main.main()
    assert ran == ["6"]
