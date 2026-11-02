"""BC land (petroleum and natural gas titles): the land grid in geo.py, the bc_tenure source (the tenure registry extract),
and the map's land layer, title details and land in a selection (land_data.py)."""
import io
import zipfile
import pytest
from backend.core import geo


def test_nts_unit_box_holds_its_quarter_units():
    w, s, e, n = geo.nts_unit_box("094B16D", 45)
    assert round((e - w) * 60, 4) == 0.75 and round((n - s) * 60, 4) == 0.5, "a unit is 45\" by 30\""
    for quarter in "ABCD":
        lat, lon = geo.nts_point(f"{quarter}-045-D/094-B-16")
        assert s < lat < n and w < lon < e, quarter
    assert geo.nts_unit_box("094B16D", 0) is None and geo.nts_unit_box("094B16Z", 5) is None and geo.nts_unit_box("", 5) is None


def test_tract_numbers_expand_ranges():
    assert geo.tract_numbers("71-74 81 99F 81") == [71, 72, 73, 74, 81, 99]
    assert geo.tract_numbers(None) == [] and geo.tract_numbers("ALL") == []


def test_tract_cells_read_parts_and_fractional_cells():
    assert geo.tract_cells("14 15 22NE 22S 23") == [(14, None, False), (15, None, False), (22, "NE", False),
                                                     (22, "S", False), (23, None, False)]
    assert geo.tract_cells("29FSW 30S 17FW") == [(29, "SW", True), (30, "S", False), (17, "W", True)]
    assert geo.tract_cells("71-73 99F") == [(71, None, False), (72, None, False), (73, None, False), (99, None, True)]
    assert geo.tract_cells(None) == [] and geo.tract_cells("ALL") == []
    assert geo.QUARTERS[None] == ("NE", "NW", "SE", "SW") and geo.QUARTERS["S"] == ("SE", "SW")


def test_dls_quarters_tile_their_section():
    model = dict(geo.DLS_FIT)
    w, s, e, n = geo.dls_section_box(model, "08014", 1)
    q = {k: geo.dls_quarter_box(model, "08014", 1, k) for k in ("NE", "NW", "SE", "SW")}
    assert min(b[0] for b in q.values()) == w and max(b[2] for b in q.values()) == e
    assert min(b[1] for b in q.values()) == s and max(b[3] for b in q.values()) == n, "the quarters cover the section"
    assert q["NE"][0] == q["NW"][2] and q["NE"][1] == q["SE"][3], "neighbouring quarters share their edges"
    assert q["NE"][2] == e and q["NE"][3] == n, "NE is the north-east corner"
    assert geo.dls_quarter_box(model, "08014", 2, "SE")[2] == q["SW"][0], "and across sections too"
    assert geo.dls_quarter_box(model, "08014", 1, "X") is None


def test_dls_fit_recovers_the_grid_and_sections_share_edges():
    # wells placed by a known model: the fit gives the model back, and a section holds its LSD centres
    truth = {"a": 49.05, "b": 0.0145, "c": -118.0, "e": -0.0146, "offsets": {}}
    import math
    wells = []
    for twp in (80, 81):
        for rng in (14, 15):
            for sec in range(1, 37, 5):
                for lsd in (1, 8, 16):
                    n, w = geo._nominal(lsd, sec, twp, rng)
                    lat = truth["a"] + truth["b"] * n
                    wells.append((lsd, sec, twp, rng, lat, truth["c"] + truth["e"] * w / math.cos(math.radians(lat))))
    model = geo.fit_dls(wells)
    assert abs(model["a"] - truth["a"]) < 1e-6 and abs(model["e"] - truth["e"]) < 1e-6
    w, s, e, n = geo.dls_section_box(model, "08014", 1)
    lat, lon = wells[0][4], wells[0][5]   # LSD 1 of section 1, township 80 range 14
    assert s < lat < n and w < lon < e
    west_neighbour = geo.dls_section_box(model, "08014", 2)   # section 2 is west of section 1
    assert west_neighbour[2] == w, "one township's sections share their edges"
    assert geo.fit_dls(wells[:10]) == geo.DLS_FIT, "too few wells: the stored fit"
    assert geo.dls_section_box(model, "08014", 37) is None and geo.dls_section_box(model, "8014", 1) is None


def test_land_shape_merges_rows_and_keeps_the_outline():
    boxes = [geo.nts_unit_box("094B16D", u) for u in (44, 45, 54)]   # 44 and 45 side by side, 54 above 44
    merged, outline = geo.land_shape(boxes + boxes[:1])
    assert len(merged) == 2, "44 and 45 merge along their row; a repeated box counts once"
    lengths = sorted(round(abs(b[0] - a[0]) * 60 / 0.75 + abs(b[1] - a[1]) * 60 / 0.5, 6) for a, b in outline)
    assert round(sum(lengths), 3) == 8, "the L shape's perimeter is 8 unit edges"


# ---------- the source ----------

def _extract():
    """A tiny tenure extract: titles 1 (active, Prairie 60% + Northwind 40%, NTS units, one well), 2 (active, DLS
    sections, Northwind) and 3 (cancelled)."""
    files = {
        "Titles.csv": ['Title Number Id|"Title Type Code"|"Origin Number"|"Origin Type Code"|"Title Status Code"|"Issue Date"|'
                       '"Effective Date"|"Term"|"Initial Term Expiry Date"|"Area In Hectares"|"Expiry Date"|"Bonus Paid"|'
                       '"Dollar Per Ha"|"Fee Paid"|"Rent Paid"',
                       '1|"PNG"|50001|"PS"|"A"|2022-03-01 12:00 AM|2022-03-01 12:00 AM|5|2027-03-01 12:00 AM|900||450000|500||',
                       '2|"DL"|50002|"PS"|"A"|2019-01-01 12:00 AM|2019-01-01 12:00 AM|4|2023-01-01 12:00 AM|512||0|0||',
                       '3|"PNG"|20012|"PA"|"C"|1954-05-28 12:00 AM|1954-05-28 12:00 AM|10|1964-05-28 12:00 AM|1000|1960-01-01 12:00 AM|||'],
        "Title_Owner.csv": ['Title Number Id|"Client Code"|"Percentage Ownership"', '1|"NW"|40', '1|"PRAIRIE"|60', '2|"NW"|100', '3|""|'],
        "Clients.csv": ['Client Code|"Client Name"|"Address Line 1"', '"NW"|"NORTHWIND RESOURCES LTD."|""', '"PRAIRIE"|"PRAIRIE GAS CORP."|""'],
        "Title_Tract_Locations.csv": ['Title Number Id|"Tract Number"|"Land Sys"|"High Level Desc"|"Low Level Desc"',
                                     '1|1|"NTS"|"094B16D"|"44-45 54F"', '2|1|"TWP"|"08014"|"1 2NE"', '3|1|"NTS"|"094B16D"|"1"'],
        "Title_Tract_Rights.csv": ['Title Number Id|"Tract Number"|"Tract Right Order"|"Include Exclude Ind"|"Tract Right Code"|'
                                   '"Strata Zone Code"|"Standard Zone Code"|"Description"',
                                   '1|1|1|"I"|"PNG"|"DB"|"31501"|"BASAL MONTNEY LAG-BELLOY-TAYLOR FLAT"'],
        "Title_Wells.csv": ['Title Number Id|"Uwi"|"Wa Number"', '1|""|"00001"', '2|""|']}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, lines in files.items():
            z.writestr(f"ips_extract102026/{name}", "\n".join(lines) + "\n")
    return out.getvalue()


@pytest.fixture
def land_db(temp_pipeline, monkeypatch):
    """temp_pipeline with the tiny extract loaded by the bc_tenure source (minimum row counts lowered)."""
    from backend.pipeline.common import runner
    from backend.pipeline.step1_sources import bc_tenure
    from backend.app.pages import land_data
    monkeypatch.setattr(bc_tenure, "fetch", lambda *a, **k: _extract())
    monkeypatch.setattr(bc_tenure, "get_engine", lambda: temp_pipeline)
    monkeypatch.setattr(bc_tenure, "MIN_TITLES", 1)
    monkeypatch.setattr(bc_tenure, "MIN_ACTIVE", 1)
    monkeypatch.setattr(land_data, "get_engine", lambda: temp_pipeline)
    land_data._cache.clear()
    assert runner.run_source(bc_tenure.BCTenureSource()) == "new"
    return land_data


def test_bc_tenure_source_builds_titles_holders_and_land(land_db, temp_pipeline):
    import pandas as pd
    from backend import db
    with temp_pipeline.connect() as conn:
        titles = pd.read_sql("select * from bc_titles order by title_id", conn)
        owners = pd.read_sql("select * from bc_title_owners order by title_id, client_code", conn)
        shapes = pd.read_sql("select * from bc_title_shapes order by title_id", conn)
        links = pd.read_sql("select * from company_links where source = 'bc_tenure'", conn)
    assert titles.status.tolist() == ["A", "A", "C"] and titles.initial_expiry_date.tolist()[:2] == ["2027-03-01", "2023-01-01"]
    assert titles.expiry_date.isna().tolist() == [True, True, False], "only an ended title has an expiry date"
    assert owners[["title_id", "client_name", "share"]].values.tolist() == [
        [1, "NORTHWIND RESOURCES LTD.", 40.0], [1, "PRAIRIE GAS CORP.", 60.0], [2, "NORTHWIND RESOURCES LTD.", 100.0]]
    assert shapes.title_id.tolist() == [1, 2], "land for active titles only"
    assert shapes.cells.tolist() == [3, 5] and shapes.missing.tolist() == [0, 0], "title 2: section 1's 4 quarters + 2NE"
    assert shapes.fractional.tolist() == [1, 0], "unit 54F is fractional: drawn whole, counted"
    import json
    boxes = json.loads(shapes.boxes[1])
    area = sum((e - w) * (n - s) for w, s, e, n in boxes)
    whole = geo.dls_section_box(geo.DLS_FIT, "08014", 1)
    assert 1.2 < area / ((whole[2] - whole[0]) * (whole[3] - whole[1])) < 1.3, "1 section + 1 quarter, roughly"
    linked = dict(zip(links.published_name, links.ba_code))
    assert linked["NORTHWIND RESOURCES LTD."] == "T001" and pd.isna(linked["PRAIRIE GAS CORP."])
    assert db.bc_title_shapes is not None


def test_land_layer_detail_and_selection(land_db):
    layer = land_db.land()
    polys = [f for f in layer["features"] if f["geometry"]["type"] == "MultiPolygon"]
    lines = [f for f in layer["features"] if f["geometry"]["type"] == "MultiLineString"]
    assert sorted(f["properties"]["id"] for f in polys) == [1, 2] and len(lines) == 2
    t1 = next(f["properties"] for f in polys if f["properties"]["id"] == 1)
    assert t1["holder"] == "PRAIRIE" and t1["holders"] == 2 and t1["wells"] == 1, "the main holder is the largest share"
    assert t1["split"] == "PRAIRIE GAS CORP. 60% · NORTHWIND RESOURCES LTD. 40%", "every holder's share, largest first"
    t2 = next(f["properties"] for f in polys if f["properties"]["id"] == 2)
    assert t2["split"] == "NORTHWIND RESOURCES LTD. 100%"
    assert [f["properties"]["id"] for f in land_db.land({"NOPE"})["features"]] == []
    mine = [f["properties"] for f in land_db.land({"T001"})["features"]]
    assert {(p["id"], p["holder"], p["holder_name"], p.get("share")) for p in mine if not p.get("line")} == {
        (1, "T001", "NORTHWIND RESOURCES LTD.", 40.0), (2, "T001", "NORTHWIND RESOURCES LTD.", 100.0)},         "filtered to an operator: every title is shown as that operator's, with its share"
    assert all(p["holder"] == "T001" for p in mine), "outlines too"
    assert next(p for p in mine if p["id"] == 1 and not p.get("line"))["split"] == t1["split"],         "filtered to an operator, the hover still shows every holder's share"
    d = land_db.title_detail("1")
    assert [(h["name"], h["share"], h["ba_code"]) for h in d["holders"]] == [
        ("PRAIRIE GAS CORP.", 60.0, None), ("NORTHWIND RESOURCES LTD.", 40.0, "T001")]
    assert d["rights"][0]["zone"].startswith("BASAL MONTNEY") and [w["id"] for w in d["wells"]] == ["00001"]
    assert d["tracts"] == [{"tract": 1, "system": "NTS", "where": "094B16D", "cells": "44-45 54F"}]
    assert d["fractional"] == 1, "a title says how many of its cells are fractional (drawn whole)"
    assert land_db.title_detail("3")["status"] == "C" and land_db.title_detail("999") is None
    w, s, e, n = geo.nts_unit_box("094B16D", 44)
    around = [(w - 0.01, s - 0.01), (e + 0.03, s - 0.01), (e + 0.03, n + 0.02), (w - 0.01, n + 0.02)]
    from datetime import date
    sel = land_db.land_selection([around], today=date(2026, 10, 21))
    assert sel["titles"] == 1 and sel["area_ha"] == 900 and sel["expiring"] == 1 and sel["no_wells"] == 0, "first term ends 2027-03"
    whole = [(-140, 40), (-100, 40), (-100, 70), (-140, 70)]
    both = land_db.land_selection([whole], today=date(2026, 10, 21))
    assert both["titles"] == 2 and both["expiring"] == 1 and both["no_wells"] == 1, "title 2 is past its first term"
    assert [h[:2] for h in sel["holders"]] == [["PRAIRIE GAS CORP.", 540.0], ["NORTHWIND RESOURCES LTD.", 360.0]]
