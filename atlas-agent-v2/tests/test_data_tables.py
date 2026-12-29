"""The Tables page (backend/app/pages/data_tables.py): the silver, conformed and gold tables, read a page at a time with
the table's search, filters and sort run in SQL, and exported as CSV or Parquet. Made-up rows only."""
import io

import pandas as pd
import pytest
from sqlalchemy import insert


@pytest.fixture
def tables(tmp_path, monkeypatch):
    from backend import db
    from backend.app.pages import data_tables
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'tables.db').as_posix()}")
    monkeypatch.setattr(data_tables, "get_engine", lambda: engine)
    data_tables._cache.clear()
    rows = [
        {"province": "AB", "source_id": "s1", "licence": "0001", "date": "2024-01-05", "operator_ba": "A1",
         "kind": "fresh_surface", "water_m3": 1000.0, "haul_km": 4.0},
        {"province": "AB", "source_id": "s2", "licence": "0002", "date": "2024-03-10", "operator_ba": "A1",
         "kind": "fresh_ground", "water_m3": 2500.0, "haul_km": None},
        {"province": "BC", "source_id": "s3", "licence": "9003", "date": "2025-06-01", "operator_ba": "BC00001",
         "kind": "saline", "water_m3": 40000.0, "haul_km": 12.5},
        {"province": "BC", "source_id": "s4", "licence": "9004", "date": "2025-07-15", "operator_ba": "BC00001",
         "kind": "fresh_surface", "water_m3": 300.0, "haul_km": 1.0},
    ]
    with engine.begin() as conn:
        conn.execute(insert(db.frac_water), rows)
        conn.execute(insert(db.mineral_rights), [{"province": "AB", "right_id": "r1", "holder": "X Corp",
                                                   "geometry": '{"type": "Polygon"}', "hectares": 64.0}])
    return data_tables


def test_catalog_lists_silver_conformed_and_gold_tables_with_rows_and_leaves_bookkeeping_out(tables):
    listed = {t["name"]: t for t in tables.catalog()["tables"]}
    assert listed["frac_water"]["rows"] == 4
    assert listed["frac_water"]["layer"] == "Conformed"
    assert listed["mineral_rights"]["layer"] == "Silver"
    assert listed["water_routes"]["layer"] == "Gold"
    for hidden in ("loads", "update_runs", "dead_letters", "target_monthly", "operator_numbers", "petrinex_ba",
                   "well_production", "facility_volumes"):
        assert hidden not in listed


def test_summary_gives_each_column_a_filter_and_leaves_geometry_out(tables):
    s = tables.summary("frac_water")
    assert s["fields"][:3] == ["province", "source_id", "licence"]
    assert s["kinds"]["water_m3"]["kind"] == "number"
    assert s["kinds"]["date"] == {"kind": "date", "min": "2024-01-05", "max": "2025-07-15"}
    kinds = s["kinds"]["kind"]
    assert kinds["kind"] == "values"
    assert {o["value"]: o["count"] for o in kinds["options"]} == {"fresh_surface": 2, "fresh_ground": 1, "saline": 1}
    assert s["rows"] == 4
    assert "geometry" not in tables.summary("mineral_rights")["fields"]


def test_a_table_not_offered_is_refused(tables):
    for name in ("target_monthly", "loads", "nope"):
        with pytest.raises(KeyError):
            tables.summary(name)


def test_rows_apply_filters_search_sort_and_pages(tables):
    q = {"filters": [{"key": "water_m3", "op": "gte", "a": 500}], "sort": {"key": "water_m3", "dir": "desc"},
         "search": "", "page": 0, "columns": []}
    out = tables.rows("frac_water", q)
    at = out["fields"].index("water_m3")
    assert [r[at] for r in out["rows"]] == [40000.0, 2500.0, 1000.0]
    assert (out["matched"], out["total"]) == (3, 4)

    q = {"filters": [{"key": "kind", "op": "in", "values": ["fresh_surface"]},
                     {"key": "date", "op": "dates", "a": "2025-01-01", "b": ""}], "search": "", "page": 0}
    assert [r[out["fields"].index("source_id")] for r in tables.rows("frac_water", q)["rows"]] == ["s4"]

    q = {"filters": [], "search": "bc000", "columns": ["operator_ba"], "page": 0}
    assert tables.rows("frac_water", q)["matched"] == 2

    q = {"filters": [{"key": "licence", "op": "contains", "text": "%"}], "search": "", "page": 0}
    assert tables.rows("frac_water", q)["matched"] == 0  # a wildcard typed is a character, not a pattern

    q = {"filters": [], "search": "", "sort": {"key": "haul_km", "dir": "asc"}, "page": 0}
    hauls = [r[out["fields"].index("haul_km")] for r in tables.rows("frac_water", q)["rows"]]
    assert hauls == [1.0, 4.0, 12.5, None]  # blanks last


def test_unknown_columns_in_a_query_are_ignored(tables):
    q = {"filters": [{"key": "1=1; drop table frac_water", "op": "gte", "a": 0}],
         "sort": {"key": "nope", "dir": "asc"}, "search": "", "page": 0}
    assert tables.rows("frac_water", q)["matched"] == 4


def test_export_writes_the_kept_rows_in_order_as_csv_or_parquet(tables):
    q = {"filters": [{"key": "province", "op": "in", "values": ["BC"]}], "sort": {"key": "water_m3", "dir": "asc"},
         "search": "", "page": 0}
    columns = ["source_id", "water_m3"]
    text = b"".join(tables.export_csv("frac_water", q, columns)).decode("utf-8")
    assert text.splitlines() == ["source_id,water_m3", "s4,300.0", "s3,40000.0"]
    frame = pd.read_parquet(io.BytesIO(tables.export_parquet("frac_water", q, columns)))
    assert list(frame.columns) == columns
    assert frame.source_id.tolist() == ["s4", "s3"]


def test_routes_refuse_a_table_not_offered_and_stream_the_export(tables):
    from fastapi.testclient import TestClient
    from backend.app.server import app
    client = TestClient(app)
    assert client.get("/tables/target_monthly").status_code == 404
    assert client.post("/tables/loads/rows", json={}).status_code == 404
    body = {"filters": [{"key": "province", "op": "in", "values": ["AB"]}], "columns": ["source_id"]}
    answer = client.post("/tables/frac_water/export?format=csv", json=body)
    assert answer.status_code == 200
    assert answer.text.splitlines() == ["source_id", "s1", "s2"]
    assert client.post("/tables/frac_water/export?format=parquet", json=body).content[:4] == b"PAR1"
