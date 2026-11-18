"""The report: answer parsing and citations, the email, the prompt and business context, evidence,
the LLM request (with a fake model), operator choice, recipients and allowed email domains."""
import os
import json
from datetime import date
import pytest
from helpers import PROJECT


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
    assert split_answer("x\nwater【VOLUMES-1】【GHGRP-1】 and 5% 【S-2】.")[1].endswith(
        "water [VOLUMES-1] [GHGRP-1] and 5% [S-2]."), "a space before each citation, never two"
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
    from backend.pipeline.step1_sources.aer import DATASETS
    from backend.pipeline.step1_sources.petrinex_volumes import CITATION_URL
    from backend.pipeline.step1_sources.petrinex_reference import REPORTS, BASE_URL
    from backend.report.evidence import BCER_SITE, GHGRP_SITE, GRANTS_SITE, TRANSFERS_SITE, WELLS_SITE, INSITU_SITE
    from backend.pipeline.step1_sources.bcer import FILES as BCER_FILES
    js = open(os.path.join(PROJECT, "frontend", "src", "constants", "sources.js"), encoding="utf-8").read()
    cited = ([CITATION_URL] + [BASE_URL + r["file"] for r in REPORTS] + [d[2] for d in DATASETS.values()]
             + [GHGRP_SITE, GRANTS_SITE, TRANSFERS_SITE, WELLS_SITE, INSITU_SITE, BCER_SITE] + list(BCER_FILES.values()))
    # the BCER entry carries the data note's prefix, so the page shows its freshness
    assert 'fresh: "BC volumes"' in js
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


def test_report_operators_are_the_first_rows():
    import pandas as pd
    from backend.report.evidence import load_report_operators
    df = pd.read_csv(os.path.join(PROJECT, "business_context", "target_operators.csv"), dtype=str).fillna("")
    expected = df.operator_name.head(5).tolist()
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
    from backend.report.run import AER_DATASETS, PIPELINE_SOURCES
    # reference lists, volumes, each AER dataset and each medallion pipeline source (one not yet loaded warns too)
    assert len(warnings) == 2 + len(AER_DATASETS) + len(PIPELINE_SOURCES)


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
    # 2026-10-02: a real 2-operator request was 42,674 chars = 15,203 prompt tokens; the estimate stays just above it
    assert 15_203 < 42_674 / L.CHARS_PER_TOKEN < 15_203 * 1.05
    assert L.output_limits(42_674)[1] > 7_000, "about 1.5k more reasoning than with 2.5 chars per token"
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
    from backend.app import server
    from backend.app.routes import actions as actions_routes
    from backend.report.evidence import load_target_operators
    monkeypatch.setitem(actions_routes.ACTIONS, "report", lambda req: pytest.fail("must not start"))
    client = TestClient(server.app)
    names = [op["name"] for op in load_target_operators()]
    cases = [({"operators": ["No Such Energy Ltd."], "email": False}, "Not on the target list"),
             ({"operators": names[:2], "email": False}, "at most 1 operator "),
             ({"operators": names[:1], "email": True, "recipients": ["not-an-email"]}, "Not valid email"),
             ({"operators": names[:1], "email": True, "recipients": []}, "at least one recipient")]
    for body, message in cases:
        response = client.post("/jobs", json={"kind": "report", **body})
        assert response.status_code == 400 and message in response.json()["detail"], body


def test_report_with_chosen_operators_and_recipients(monkeypatch):
    from backend.report import llm as L
    from backend.report import run as executor, mail as writer
    from backend.report.evidence import load_target_operators
    names = [op["name"] for op in load_target_operators()]
    chosen = [names[10]]
    calls, sent = [], {}
    monkeypatch.setattr(L, "llm", _fake_chat_model("ok", calls))
    monkeypatch.setattr(writer, "send_email", lambda body, sources, receiver_email_list, data_note="":
                        sent.update(to=receiver_email_list))
    monkeypatch.setattr(executor, "_save_raw_answer", lambda answer: "not saved")
    result = executor.run_email_report(update_data=False, operator_names=chosen, recipients=["a@b.com", "c@d.org"])
    user_message = calls[0][1].content
    assert len(calls) == 1 and all(f"## {n}" in user_message for n in chosen)
    assert user_message.count("\n## ") == 1, "only the chosen operator is in the evidence"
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
    from backend.app import server
    from backend.app.routes import actions as actions_routes
    from backend.report import mail as writer
    monkeypatch.setattr(writer, "EMAIL_ALLOWED_DOMAINS", ["chiralityresearch.com"])
    monkeypatch.setitem(actions_routes.ACTIONS, "report", lambda req: pytest.fail("must not start"))
    response = TestClient(server.app).post("/jobs", json={"kind": "report", "email": True,
                                                          "recipients": ["someone@gmail.com"]})
    assert response.status_code == 400 and "@chiralityresearch.com" in response.json()["detail"]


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


# ---------- British Columbia in the report ----------

def test_report_evidence_for_a_three_province_group(temp_companies, monkeypatch):
    """A group with Alberta, Saskatchewan and BC codes: the volume lines split by province and cite BCER-n, wells list
    BC areas, GHGRP gets a BC line, and the preamble says once how BC volumes are attributed."""
    from datetime import date
    from sqlalchemy import delete, insert
    from backend import db
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.step1_sources import petrinex_volumes
    from backend.report import evidence
    monkeypatch.setattr(petrinex_volumes, "get_engine", lambda: company_ids.get_engine())
    base = {"activity_id": "PROD", "operator_name": "Northwind Resources Ltd", "production_month": "2026-08"}
    wells = [dict(well_id=f"BCWI1000{n}0000", province="BC", licensee_ba="BCT01", status_mode=mode, status_type=kind,
                  field_name=area, spud_date=spud)
             for n, (mode, kind, area, spud) in enumerate([("ACT", "PROD", "Montney", "2026-03-01"),
                                                          ("ACT", "PROD", "Montney", None), ("SUSP", "PROD", "Horn River", None),
                                                          ("ABAN", "PROD", None, None)])]

    def city(province):  # the BC facility gives no city
        if province == "BC":
            return None
        return "Town"

    ghgrp = [dict(ghgrp_id=f"G{n}", year=2024, province=p, facility_name=f"Plant {n}", city=city(p),
                  naics_code="211113", company_legal_name="Northwind Resources Incorporated",
                  total_co2e_t=t, ch4_co2e_t=t / 10)
             for n, (p, t) in enumerate([("AB", 1000.0), ("SK", 200.0), ("BC", 300.0)])]
    with company_ids.get_engine().begin() as conn:
        conn.execute(insert(db.volumes), [
            dict(base, operator_ba_id="10001", product_id="GAS", volume=500.0, province="SK"),
            dict(base, operator_ba_id="BCT01", product_id="GAS", volume=1700.0, province="BC")])
        conn.execute(insert(db.well_infrastructure), wells)
        conn.execute(insert(db.ghgrp_emissions), ghgrp)
        conn.execute(insert(db.loads), [{"source": "ghgrp", "unit": "silver", "rows": 3, "loaded_at": "2026-10-01T00:00:00"},
                                        {"source": "petrinex_well_infrastructure", "unit": "silver", "rows": 4,
                                         "loaded_at": "2026-10-01T00:00:00"}])
    codes = {"T001", "10001", "BCT01"}
    stored = {"2026-08": {"downloaded_at": "2026-09-01T00:00:00"}}
    text, sources = evidence._volume_evidence(stored, {c: c for c in codes}, codes, {"ba_code": "T001"}, "NORTHWIND", 2)
    assert "By province, last 12 months: Alberta ~" in text and "; Saskatchewan ~" in text and "; British Columbia ~" in text
    assert text.index("Alberta ~") < text.index("Saskatchewan ~") < text.index("British Columbia ~")
    assert "[BCER-2]" in text.split("British Columbia ~")[1]
    bcer = sources["BCER-2"]
    assert bcer["source"] == "BC Energy Regulator production data [BCOGC-42126], wells [BCOGC-41984]"
    assert bcer["url"] == "https://www.bcogc.ca/data-centre/"
    only_ab = evidence._volume_evidence(stored, {"T001": "T001"}, {"T001"}, {"ba_code": "T001"}, "NORTHWIND", 2)[1]
    assert "BCER-2" not in only_ab, "no BC code: no BC citation"

    loaded = evidence._silver_loaded("petrinex_well_infrastructure")
    wells_text, _ = evidence._well_evidence(loaded, {"BCT01"}, 3, date(2026, 10, 19))
    assert "producing 2 (active in British Columbia 2)" in wells_text and "suspended 1" in wells_text
    assert "British Columbia producing wells: 2 (its data names areas, not fields); top British Columbia areas: Montney 2" in wells_text
    assert "2026 1 (2026 to date)" in wells_text and "Producing areas (Petrinex fields" not in wells_text

    ghg, ghg_sources = evidence._ghgrp_evidence(evidence._silver_loaded("ghgrp"), {"T001"}, 2)
    assert "Of 2024's total, Saskatchewan facilities: 200 (1 facilities)" in ghg
    assert "Of 2024's total, British Columbia facilities: 300 (1 facilities)" in ghg
    assert "Plant 2 (British Columbia) 300" in ghg and "nan" not in ghg, "a facility with no city shows its province"
    assert "Alberta, Saskatchewan and British Columbia facilities" in ghg_sources["GHGRP-2"]["source"]
    with company_ids.get_engine().begin() as conn:
        conn.execute(delete(db.ghgrp_emissions).where(db.ghgrp_emissions.c.province != "BC"))
    only_bc = evidence._ghgrp_evidence(evidence._silver_loaded("ghgrp"), {"T001"}, 2)[1]["GHGRP-2"]["source"]
    assert "British Columbia facilities reported by" in only_bc and "Alberta" not in only_bc

    pre = evidence._preamble("2026-09-30", stored, {})
    assert pre.count("British Columbia volumes are credited to each well's current operator") == 1
    assert "(BCER publishes no operator history per well)." in pre
    assert "ALBERTA, SASKATCHEWAN AND BRITISH COLUMBIA" in pre and "BC, Manitoba" not in pre


def test_bc_flaring_evidence_names_bcer_and_leaves_out_fuel(temp_companies, monkeypatch):
    """A group with a BC code: the flaring section's source names the BCER facility receipts and one sentence says what BC's
    flaring covers and that its fuel gas is left out; an Alberta-only group reads as before."""
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.step1_sources import petrinex_volumes
    from backend.report import evidence
    monkeypatch.setattr(petrinex_volumes, "get_engine", lambda: company_ids.get_engine())
    row = {"production_month": "2026-08", "operator_name": "X", "product_id": "GAS"}
    with company_ids.get_engine().begin() as conn:
        conn.execute(insert(db.volumes), [dict(row, operator_ba_id="BCT01", activity_id="FLARE", volume=40.0, province="BC"),
                                          dict(row, operator_ba_id="BCT01", activity_id="PROD", volume=1000.0, province="BC"),
                                          dict(row, operator_ba_id="T001", activity_id="FLARE", volume=5.0, province="AB")])
    stored = {"2026-08": {"downloaded_at": "2026-09-01T00:00:00"}}
    text, sources = evidence._emissions_evidence(stored, {"BCT01": "BC ONLY"}, {"BCT01"}, 1)
    assert "BC Energy Regulator facility receipts" in sources["EMISSIONS-1"]["source"]
    assert text.count("British Columbia flared and vented gas") == 1 and "fuel gas is not included" in text
    ab_text, ab_sources = evidence._emissions_evidence(stored, {"T001": "T001"}, {"T001"}, 1)
    assert "British Columbia" not in ab_text and "BC Energy Regulator" not in ab_sources["EMISSIONS-1"]["source"]


def _bc_section_data(engine):
    """BCT01's BC data: 2026-08 production from the Montney (gas), the Gething (oil) and an unnamed formation 7777, plus
    a 2024 Montney month outside the 12-month window; injection, disposal and gas injection in 2026-08."""
    from sqlalchemy import insert
    from backend import db
    prod = lambda wa, month, formation, gas, oil: dict(wa_num=wa, event="00", month=month, formation_code=formation,
                                                      gas_e3m3=gas, oil_m3=oil, cond_m3=0.0, operator_ba="BCT01")
    inj = lambda wa, kind, volume, scheme: dict(wa_num=wa, event="00", month="2026-08", kind=kind, volume=volume,
                                                project_type=scheme, operator_ba="BCT01")
    with engine.begin() as conn:
        conn.execute(insert(db.bc_well_production), [prod("00001", "2026-08", "5000", 600.0, 0.0),
                                                     prod("00002", "2026-08", "2700", 0.0, 100.0),
                                                     prod("00003", "2026-08", "7777", 1.0, 0.0),
                                                     prod("00001", "2024-01", "5000", 1e6, 0.0)])
        conn.execute(insert(db.bc_well_injection), [inj("00001", "water_injection", 100.0, "PMWF"),
                                                    inj("00002", "water_disposal", 40.0, None),
                                                    inj("00003", "gas_injection", 50.0, None)])
        conn.execute(insert(db.bc_codes), [dict(table_id="FORT", code="5000", description="MONTNEY"),
                                           dict(table_id="FORT", code="2700", description="GETHING"),
                                           dict(table_id="PROJ", code="PMWF", description="PRESSURE MAINT. - WATER INJ")])
        conn.execute(insert(db.loads), [{"source": "bcer", "unit": "silver", "rows": 7, "loaded_at": "2026-10-20T00:00:00"}])


def test_bc_section_names_formations_by_boe_share(temp_pipeline):
    from datetime import date
    from backend.report.sections import bcer
    _bc_section_data(temp_pipeline)
    text, sources = bcer.bc_evidence({"BCT01", "T001"}, 2, date(2026, 10, 20))
    # boe: Montney 600 × 35.3147 ÷ 6 = 3,531.5; Gething 100 × 6.2898 = 629.0; 7777: 5.9 → 84.8%, 15.1%, 0.1%
    assert ("British Columbia production by formation [BCER-2], last 12 months (2026-08 to 2026-08, only 1 of the 12 "
            "months in the data), share of boe: Montney 84.8%, Gething 15.1%, 7777 0.1%.") in text
    assert sources["BCER-2"]["source"] == "BC Energy Regulator production data [BCOGC-42126], wells [BCOGC-41984]"


def test_bc_section_lists_injection_schemes(temp_pipeline):
    from datetime import date
    from backend.report.sections import bcer
    _bc_section_data(temp_pipeline)
    text, _ = bcer.bc_evidence({"BCT01"}, 1, date(2026, 10, 20))
    assert ("British Columbia injection and disposal [BCER-1], last 12 months: water injected 100 m³ (1 wells; schemes: "
            "pressure maint. - water inj 1 wells), water disposed 40 m³ (1 wells), gas injected 50 10³m³.") in text


def test_bc_section_counts_fractured_wells(temp_pipeline):
    """Fracs: wells fractured per calendar year (4 years to date), fracture operations in the 12-month window and the
    formations they were in."""
    from datetime import date
    from sqlalchemy import insert
    from backend import db
    from backend.report.sections import bcer
    _bc_section_data(temp_pipeline)
    frac = lambda key, wa, day, activity="FRAC", formation="5000": dict(work_key=key, wa_num=wa, event="00", date=day,
                                                                       activity=activity, formation_code=formation,
                                                                       operator_ba="BCT01")
    with temp_pipeline.begin() as conn:
        conn.execute(insert(db.bc_completions), [frac("1", "00001", "2024-05-01"), frac("2", "00001", "2025-10-01"),
                                                 frac("3", "00002", "2026-02-01", formation="2700"),
                                                 frac("4", "00002", "2026-02-02", formation="2700"),
                                                 frac("5", "00003", "2026-03-01", activity="PERF")])
    text, _ = bcer.bc_evidence({"BCT01"}, 1, date(2026, 10, 20))
    assert ("British Columbia completions [BCER-1] (completion and workover records): wells fractured 2023 0, 2024 1, "
            "2025 1, 2026 1 (2026 to date); fracture operations in the last 12 months 3, by formation: Gething 2, Montney 1.") in text


def test_bc_section_window_ends_at_the_latest_production_month(temp_pipeline):
    """Completions and injection come from the weekly drilling file, production from the monthly one: records after the
    latest production month are outside "the last 12 months" (they'd make it 13 or 14)."""
    from datetime import date
    from sqlalchemy import insert
    from backend import db
    from backend.report.sections import bcer
    _bc_section_data(temp_pipeline)
    with temp_pipeline.begin() as conn:
        conn.execute(insert(db.bc_completions), [dict(work_key="1", wa_num="00001", event="00", date="2026-08-20",
                                                      activity="FRAC", formation_code="5000", operator_ba="BCT01"),
                                                 dict(work_key="2", wa_num="00001", event="00", date="2026-09-15",
                                                      activity="FRAC", formation_code="5000", operator_ba="BCT01")])
        conn.execute(insert(db.bc_well_injection), [dict(wa_num="00009", event="00", month="2026-09", kind="water_injection",
                                                         volume=900.0, project_type="PMWF", operator_ba="BCT01")])
    text, _ = bcer.bc_evidence({"BCT01"}, 1, date(2026, 10, 20))
    assert "fracture operations in the last 12 months 1," in text
    assert "water injected 100 m³ (1 wells;" in text


def test_bc_section_is_empty_without_bc_codes(temp_pipeline):
    from datetime import date
    from backend.report.sections import bcer
    _bc_section_data(temp_pipeline)
    assert bcer.bc_evidence({"T001"}, 1, date(2026, 10, 20)) == ("", {})
    assert bcer.bc_evidence({"BC99999"}, 1, date(2026, 10, 20)) == ("", {}), "a BC code with no BC data adds nothing"


def test_bc_citations_and_nameless_bc_counterparts(temp_companies, monkeypatch):
    """A BC-only group cites BCER-n; wells and transfers sources name the BC Energy Regulator when BC rows are in; a BC
    counterpart with no name in the history reads as its code alone, never nan/None."""
    from datetime import date
    from sqlalchemy import insert
    from backend import db
    from backend.pipeline.step2_companies import company_ids
    from backend.pipeline.step1_sources import petrinex_volumes
    from backend.report import evidence
    monkeypatch.setattr(petrinex_volumes, "get_engine", lambda: company_ids.get_engine())
    with company_ids.get_engine().begin() as conn:
        conn.execute(insert(db.volumes), [{"production_month": "2026-08", "operator_ba_id": "BCT01", "operator_name": "BC ONLY",
                                           "activity_id": "PROD", "product_id": "GAS", "volume": 1700.0, "province": "BC"}])
        conn.execute(insert(db.well_infrastructure), [{"well_id": "BCWI100000000", "province": "BC", "licensee_ba": "BCT01",
                                                       "status_mode": "ACT", "status_type": "PROD", "field_name": "Montney"}])
        conn.execute(insert(db.facility_transfers), [
            {"month": "2026-05", "from_ba": "BC00092", "to_ba": "BCT01", "facilities": 238, "kind": "asset transfer"},
            {"month": "2026-06", "from_ba": "BCT01", "to_ba": "BC00093", "facilities": 12, "kind": "asset transfer"}])
        conn.execute(insert(db.loads), [{"source": "petrinex_well_infrastructure", "unit": "silver", "rows": 1,
                                         "loaded_at": "2026-10-01T00:00:00"},
                                        {"source": "facility_transfers", "unit": "gold", "rows": 2, "loaded_at": "2026-10-01T00:00:00"}])
    stored = {"2026-08": {"downloaded_at": "2026-09-01T00:00:00"}}
    text, sources = evidence._volume_evidence(stored, {"BCT01": "BC ONLY"}, {"BCT01"}, {"ba_code": "BCT01"}, "BC", 1)
    assert "BCER-1" in sources and "[BCER-1]" in text and "Petrinex volumetric data" in sources["VOLUMES-1"]["source"]
    wells_text, wells_sources = evidence._well_evidence(evidence._silver_loaded("petrinex_well_infrastructure"), {"BCT01"}, 1, date(2026, 10, 19))
    assert "BC Energy Regulator" in wells_sources["WELLINFRA-1"]["source"]
    tr_text, tr_sources = evidence._transfer_evidence(evidence._loads_record("facility_transfers"), {"BCT01"}, 1, date(2026, 10, 19))
    assert "BC Energy Regulator" in tr_sources["TRANSFERS-1"]["source"]
    assert "acquired 238 facilities from BC00092 (British Columbia); asset transfer" in tr_text
    assert "divested 12 facilities to BC00093 (British Columbia); asset transfer" in tr_text
    for part in (text, wells_text, tr_text):
        assert "nan" not in part and "None" not in part


def test_top_values_break_ties_alphabetically():
    """Ties in the report's "top" lists are A–Z (as the summaries' top failure type and cause), not row order."""
    import pandas as pd
    from backend.report.sections.common import _top
    assert _top(pd.Series(["Equipment", "Corrosion Internal", "Storage", "Storage"])) == "Storage 2, Corrosion Internal 1, Equipment 1"
    assert _top(pd.Series(["Equipment", "Corrosion Internal"])) == _top(pd.Series(["Corrosion Internal", "Equipment"]))


def test_release_evidence_does_not_depend_on_row_order(monkeypatch):
    """The release line reads the same whatever order the rows come in: tied kinds (wells / facilities) A–Z, and the
    largest liquid release on a tie is the latest one (then the highest incident number)."""
    from datetime import date
    import pandas as pd
    from backend.report.sections import aer as ev_aer
    rows = pd.DataFrame([
        {"incident_id": "A1", "date": "2026-03-01", "site_type": "Oil Well", "failure_type": "Fire", "cause": "Flare Stack",
         "substance": "Chemical", "volume_released": 0.3, "volume_unit": "m3"},
        {"incident_id": "A2", "date": "2026-05-01", "site_type": "Battery", "failure_type": "Equipment", "cause": "Corrosion",
         "substance": "Condensate", "volume_released": 0.3, "volume_unit": "m3"}])
    texts = set()
    for order in (rows, rows.iloc[::-1]):
        monkeypatch.setattr(ev_aer, "incident_rows", lambda codes, source, df=order.reset_index(drop=True): df)
        texts.add(ev_aer._aer_evidence({"aer_incidents": {"loaded_at": "2026-10-19T13:00:00"}}, {"T001"}, 1,
                                       date(2026, 10, 19))[0])
    assert len(texts) == 1
    text = texts.pop()
    assert "Since 2021: facilities/other 50%, wells 50%" in text
    assert "0 m³ of Condensate (2026-05-01, Battery)" in text


def test_bc_section_counts_facilities(temp_pipeline):
    """The BC section counts the group's BC facilities (cancelled permits left out) by status, active ones by type, and
    water handling (disposal stations, water hubs)."""
    from datetime import date
    from sqlalchemy import insert
    from backend import db
    from backend.report.sections import bcer
    _bc_section_data(temp_pipeline)
    fac = lambda code, kind, status: dict(facility_id=code, facility_type=kind, status=status, operator_ba="BCT01")
    with temp_pipeline.begin() as conn:
        conn.execute(insert(db.bc_facilities), [fac("BC00000001", "Battery Site", "Active"),
                                                fac("BC00000002", "Disposal Station", "Active"),
                                                fac("BC00000003", "Battery Site", "Suspended"),
                                                fac("BC00000004", "Test Facility", "Cancelled")])
    text, sources = bcer.bc_evidence({"BCT01"}, 1, date(2026, 10, 20))
    assert ("British Columbia facilities [BCER-1] (BCER facility list, 1 cancelled permits left out): 3 facilities; by "
            "status: Active 2, Suspended 1; active by type: Battery Site 1, Disposal Station 1; water handling (disposal "
            "stations, water hubs) by status: Active 1.") in text
    assert "facility list" in sources["BCER-1"]["source"]


def test_release_evidence_before_the_first_conformed_build(temp_pipeline):
    """Right after the merge the real database has AER releases but no conformed table yet: the first read builds it,
    so a report run before the next update still counts the releases (not "0 AER-recorded releases")."""
    from datetime import date
    from sqlalchemy import insert
    from backend import db
    from backend.report.sections import aer as ev_aer
    with temp_pipeline.begin() as conn:
        conn.execute(insert(db.incidents), [{"incident_number": "20260001", "incident_date": "2026-08-05", "ba_code": "T001",
                                             "source": "Oil Well", "volume_unit": "m3", "volume_released": 1.0}])
        conn.execute(insert(db.loads).values(source="aer_incidents", unit="snapshot", rows=1, loaded_at="2026-10-19T13:00:00"))
    text, _ = ev_aer._aer_evidence({"aer_incidents": {"loaded_at": "2026-10-19T13:00:00"}}, {"T001"}, 1, date(2026, 10, 19))
    assert "1 AER-recorded releases since 2026" in text


# ---------- one province ----------

def test_province_report_is_checked_before_it_starts(monkeypatch):
    """A report on one province: an unknown province, or an operator with no data there, is refused before anything
    runs; the panel's target list says which provinces each operator has data in."""
    from fastapi.testclient import TestClient
    from backend.app import server
    from backend.app.routes import actions as actions_routes, status as status_routes
    from backend.report.evidence import load_target_operators, operator_provinces
    monkeypatch.setitem(actions_routes.ACTIONS, "report", lambda req: pytest.fail("must not start"))
    monkeypatch.setattr(status_routes, "free_requests_left", lambda: {"used": 0, "limit": 50, "remaining": 50})
    client = TestClient(server.app)
    targets = load_target_operators()
    listed = {t["name"]: t["provinces"] for t in client.get("/status").json()["target_operators"]}
    assert set(listed) == {t["name"] for t in targets} and all(set(p) <= {"AB", "SK", "BC"} for p in listed.values())
    without_bc = next(t for t in targets if "BC" not in operator_provinces(t))
    assert listed[without_bc["name"]] == operator_provinces(without_bc)
    for body, message in (({"operators": [targets[0]["name"]], "province": "MB"}, "Unknown province"),
                          ({"operators": [without_bc["name"]], "province": "BC"}, "No British Columbia data")):
        response = client.post("/jobs", json={"kind": "report", "email": False, **body})
        assert response.status_code == 400 and message in response.json()["detail"], body


def test_province_evidence_keeps_that_province_only():
    from backend.core.provinces import code_province
    from backend.report.evidence import load_target_operators, operator_provinces, build_report_evidence
    target = next(t for t in load_target_operators() if {"AB", "BC"} <= set(operator_provinces(t)))
    everything, _ = build_report_evidence([target])
    bc, sources = build_report_evidence([target], province="BC")
    assert "SCOPE: this report covers BRITISH COLUMBIA ONLY" in bc and "British Columbia only, the group's" in bc
    assert len(bc) < len(everything) and not any(k.startswith(("INCIDENTS-", "INACTIVE-", "INSITU-")) for k in sources)
    codes = bc.split("British Columbia BA codes: ")[1].split(".")[0].split(", ")
    assert codes and all(code_province(c) == "BC" for c in codes)
