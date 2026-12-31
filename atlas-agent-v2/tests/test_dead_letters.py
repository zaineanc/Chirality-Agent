"""The dead-letter queue (backend/db/dead_queue.py) and the pipeline's collector (pipeline/common/dead.py): a letter's id is
stable for the same bad row, identical rows collapse, a check keeps at most DEAD_PER_CHECK letters, a rerun replaces
instead of duplicating, decisions survive reloads, and a failed load adds one load letter while the row letters stay.
Everything runs on the temp database of the temp_pipeline fixture."""
import pandas as pd
import pytest


def test_a_letters_id_is_stable_for_the_same_row_and_differs_by_column():
    from backend.db import dead_queue as Q
    a = Q.letter("pipeline", "src", "t", "row", "too big", {"x": 1, "y": "a"})
    b = Q.letter("pipeline", "src", "t", "row", "too big", {"y": "a", "x": 1})
    c = Q.letter("pipeline", "src", "t", "field", "too big", {"x": 1, "y": "a"}, column="x")
    assert a["id"] == b["id"], "key order doesn't matter"
    assert a["id"] != c["id"], "a blanked column is its own letter"


def test_identical_rows_collapse_and_a_check_is_capped(monkeypatch):
    from backend.db import dead_queue as Q
    monkeypatch.setattr(Q, "DEAD_PER_CHECK", 3)
    same = [Q.letter("pipeline", "src", "t", "row", "bad", {"x": 1}) for _ in range(4)]
    many = [Q.letter("pipeline", "src", "t", "row", "worse", {"x": i}) for i in range(10)]
    out = Q.collapse(same + many)
    bad = [r for r in out if r["check_name"] == "bad"]
    assert len(bad) == 1 and bad[0]["occurrences"] == 4
    worse = [r for r in out if r["check_name"] == "worse"]
    assert len(worse) == 4, "3 kept + one summary"
    summary = [r for r in worse if r["row_json"] == ""]
    assert summary[0]["occurrences"] == 7 and "+7 more rows" in summary[0]["detail"]


def test_replacing_twice_leaves_one_set_and_decisions_survive(temp_pipeline):
    from backend.db import dead_queue as Q
    rows = [Q.letter("pipeline", "src", "t", "row", "bad", {"x": i}) for i in range(3)]
    Q.write("pipeline", "src", rows)
    Q.write("pipeline", "src", rows)
    every = Q.listing(lambda r: True)
    assert every["total"] == 3
    first = every["rows"][0]["id"]
    assert Q.decide(first, "dismissed", "fine as dropped", "Admin")["status"] == "dismissed"
    Q.write("pipeline", "src", rows)
    assert Q.get(first)["status"] == "dismissed", "a reload keeps the decision"
    assert Q.listing(lambda r: True, status="open")["total"] == 2
    with pytest.raises(ValueError):
        Q.decide(first, "replayed", "", "Admin")
    assert Q.decide("nope", "dismissed", "", "Admin") is None


class _Source:
    key = "fake"
    name = "Fake source"
    provinces = None
    rules_version = 1

    def __init__(self, frame, fail=False):
        self.frame = frame
        self.fail = fail

    def fetch(self, previous):
        return {"file.csv": ("http://x", self.frame.to_csv(index=False).encode())}

    def to_silver(self, raw):
        from backend.pipeline.common import dead
        from backend.db import quality_checks  # any table: the test only needs somewhere to write
        df = self.frame.copy()
        df = dead.drop(self, df, df["value"] < 0, "value below zero", "fake_table")
        df = dead.blank(self, df, df["value"] > 100, "value", "value over 100", "fake_table")
        return {_table(): df}, pd.DataFrame(columns=["source_name", "company_id", "match_type"])

    def checks(self, tables, links):
        from backend.pipeline.common.quality import Check
        if self.fail:
            return [Check("always", "fail", "x", "")]
        return []


def _table():
    from sqlalchemy import Table, Column, String, Float, MetaData
    if not hasattr(_table, "made"):
        _table.made = Table("fake_table", MetaData(), Column("name", String(10), primary_key=True),
                            Column("value", Float))
    return _table.made


def test_a_load_records_its_drops_blanks_and_repeats_and_a_rerun_replaces_them(temp_pipeline, monkeypatch):
    from backend.pipeline.common import runner
    from backend.db import dead_queue as Q
    _table().create(temp_pipeline, checkfirst=True)
    frame = pd.DataFrame({"name": ["a", "b", "c", "c", "d"], "value": [1.0, -5.0, 500.0, 2.0, 3.0]})
    source = _Source(frame)
    assert runner.run_source(source) == "new"
    letters = Q.listing(lambda r: True)["rows"]
    checks = sorted(r["check_name"] for r in letters)
    assert checks == ["repeats a primary key", "value below zero", "value over 100"]
    field = next(r for r in letters if r["kind"] == "field")
    assert field["column_name"] == "value" and '"value": 500.0' in field["row_json"]
    source.rules_version = 2   # forces a rebuild from bronze
    runner.run_source(source)
    assert Q.listing(lambda r: True)["total"] == 3, "a rerun replaces, never duplicates"


def test_a_failed_load_adds_a_load_letter_and_keeps_the_row_letters(temp_pipeline, monkeypatch):
    from backend.pipeline.common import runner
    from backend.pipeline import step1_sources
    from backend.db import dead_queue as Q
    _table().create(temp_pipeline, checkfirst=True)
    good = _Source(pd.DataFrame({"name": ["a", "b"], "value": [1.0, -1.0]}))
    runner.run_source(good)
    bad = _Source(pd.DataFrame({"name": ["a"], "value": [1.0]}), fail=True)
    bad.rules_version = 2
    monkeypatch.setattr(step1_sources, "SOURCES", [bad])
    monkeypatch.setattr("backend.core.alerts.record", lambda key, e: type("A", (), {"code": "E201"})())
    assert runner.run_pipeline_sources() == ["fake"]
    kinds = sorted(r["kind"] for r in Q.listing(lambda r: True)["rows"])
    assert kinds == ["load", "row"], "the load letter joins the old row letter"
    good.rules_version = 3
    runner.run_source(good)
    assert [r["kind"] for r in Q.listing(lambda r: True)["rows"]] == ["row"], "a good load clears the load letter"


def test_drop_and_blank_change_the_frame_and_report_each_row():
    """drop removes the rows, blank empties the column there; the input frame is untouched and each row is reported."""
    from backend.pipeline.common import dead

    class Source:
        key = "fake"
    source = Source()
    frame = pd.DataFrame({"name": ["a", "b", "c"], "value": [1.0, -5.0, 500.0]})
    kept = dead.drop(source, frame, frame["value"] < 0, "value below zero", "fake_table")
    assert kept.name.tolist() == ["a", "c"] and len(frame) == 3, "the input frame stays whole"
    blanked = dead.blank(source, kept, kept["value"] > 100, "value", "value over 100", "fake_table")
    assert blanked.value.iloc[0] == 1.0 and pd.isna(blanked.value.iloc[1]), "only the flagged value is emptied"
    assert kept.value.tolist() == [1.0, 500.0], "blank works on a copy"
    assert [(d["check_name"], d["kind"]) for d in source.dead] == [("value below zero", "row"),
                                                                   ("value over 100", "field")]

