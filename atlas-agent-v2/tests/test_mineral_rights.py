"""Crown mineral rights held today (pipeline/step1_sources/mineral_rights.py, app/pages/mineral_rights.py): Alberta's
P&NG agreements, Saskatchewan's dispositions and BC's tenure registry drawn on the land grid (core/geo.py), the map's
GeoJSON and one right's details. Made-up files in the provinces' formats; no downloads."""
import io
import json
import zipfile
import pandas as pd
from backend.core import geo
from backend.pipeline.step1_sources import mineral_rights as M

SQUARE = [[[-111.3, 49.6], [-111.2, 49.6], [-111.2, 49.7], [-111.3, 49.7], [-111.3, 49.6]]]


# ---------- the land grid (BC titles are described in NTS units and DLS sections) ----------

def test_nts_units_and_tract_cells():
    w, s, e, n = geo.nts_unit_box("094B16D", 45)
    assert round((e - w) * 60, 4) == 0.75 and round((n - s) * 60, 4) == 0.5, "a unit is 45\" by 30\""
    for quarter in "ABCD":
        lat, lon = geo.nts_point(f"{quarter}-045-D/094-B-16")
        assert s < lat < n and w < lon < e, "the well grid's own quarter units fall inside it"
    assert geo.nts_unit_box("094B16D", 0) is None and geo.nts_unit_box("", 5) is None
    assert geo.tract_cells("22NE 29FSW 71-73 71") == [(22, "NE", False), (29, "SW", True), (71, None, False),
                                                     (72, None, False), (73, None, False)]
    assert geo.tract_cells("ALL") == []
    boxes = [geo.nts_unit_box("094B16D", u) for u in (44, 45, 54)]   # 44 and 45 side by side, 54 above 44
    assert len(geo.merge_boxes(boxes + boxes[:1])) == 2, "neighbours in a row merge; a repeated box counts once"


def test_dls_fit_and_quarters_tile_the_section():
    import math
    truth = {"a": 49.05, "b": 0.0145, "c": -118.0, "e": -0.0146, "offsets": {}}
    wells = []
    for twp in (80, 81):
        for rng in (14, 15):
            for sec in range(1, 37, 5):
                for lsd in (1, 8, 16):
                    north, west = geo._nominal(lsd, sec, twp, rng)
                    lat = truth["a"] + truth["b"] * north
                    wells.append((lsd, sec, twp, rng, lat, truth["c"] + truth["e"] * west / math.cos(math.radians(lat))))
    model = geo.fit_dls(wells)
    assert abs(model["a"] - truth["a"]) < 1e-6 and abs(model["e"] - truth["e"]) < 1e-6
    assert geo.fit_dls(wells[:10]) == geo.DLS_FIT, "too few wells: the stored fit"
    w, s, e, n = geo.dls_section_box(model, "08014", 1)
    assert s < wells[0][4] < n and w < wells[0][5] < e, "LSD 1 of section 1 lies in its section"
    q = {k: geo.dls_quarter_box(model, "08014", 1, k) for k in ("NE", "NW", "SE", "SW")}
    assert (min(b[0] for b in q.values()), min(b[1] for b in q.values()), max(b[2] for b in q.values()),
            max(b[3] for b in q.values())) == (w, s, e, n), "the quarters cover the section"
    assert q["NE"][0] == q["NW"][2] and q["NE"][1] == q["SE"][3] and q["NE"][2:] == (e, n)
    assert geo.dls_quarter_box(model, "08014", 2, "SE")[2] == q["SW"][0], "edges shared across sections too"
    assert geo.dls_section_box(model, "08014", 37) is None


# ---------- Alberta ----------

def _ab(**over):
    a = {"BusinessKey": "002       924", "AgreementType": "002", "AgreementNumber": "       924", "TractIdentifier": "00",
         "MineralType": "NG", "AgreementGroup": "LEASE", "Status": "ACTIVE", "LicenceVintage": "CONTINUED TERM",
         "DesRepName": "SPOKE RESOURCES LTD.",
         "PartyName": "SABRE ENERGY LTD.(25.0000000%)SPOKE RESOURCES LTD.(75.0000000%)",
         "Zone": "NATURAL GAS IN THE PEACE RIVER FM(Z2279) NATURAL GAS IN THE GETHING FM(Z2279)",
         "AgreementArea": 512.0, "TermDate": "1964/02/17", "CurrentExpiryText": "INDEFINITE"}
    a.update(over)
    return {"attributes": a, "geometry": {"rings": SQUARE}}


def test_ab_agreements_one_row_per_tract_with_holders_and_expiry():
    features = [_ab(), _ab(TractIdentifier="01", PartyName="PINE CLIFF ENERGY LTD.(100.0000000%)",
                           CurrentExpiryText="2028/04/20", LicenceVintage="PRIMARY", AgreementGroup="LICENSE"),
                _ab(TractIdentifier="02", CurrentExpiryText="MULTIPLE"), _ab(TractIdentifier="03", Status="POSTED")]
    rows, names = M.ab_rights(json.dumps(features).encode())
    assert list(rows.right_id) == ["002-924-00", "002-924-01", "002-924-02"], "posted land (for sale) is left out"
    first, second = rows.iloc[0], rows.iloc[1]
    assert first.agreement == "002 924" and first.kind == "Lease" and first.status == "Continued term"
    assert first.holder == "SABRE ENERGY LTD. (25%); SPOKE RESOURCES LTD. (75%)"
    assert first.rights == "Natural gas in the Peace River Fm; Natural gas in the Gething Fm"
    assert (first.issued, first.hectares) == ("1964-02-17", 512.0) and pd.isna(first.expiry)
    assert (second.holder, second.expiry, second.kind) == ("PINE CLIFF ENERGY LTD.", "2028-04-20", "Licence")
    assert pd.isna(rows.iloc[2].expiry), "MULTIPLE: each tract its own; none given"
    assert json.loads(first.geometry) == SQUARE and first.lat == 49.64
    assert sorted(names) == ["PINE CLIFF ENERGY LTD.", "SABRE ENERGY LTD.", "SPOKE RESOURCES LTD."]


# ---------- Saskatchewan ----------

def test_sk_dispositions_all_held_land_not_only_sales():
    features = [{"attributes": {"DISPID": "PN00123", "DISPTYPE": "Petroleum and Natural Gas Lease",
                                "DISPSTATUS": "Active - Continued", "ISSUEDATE": 1791244800000,
                                "LESSEES": "A LTD. [1] - 50.00000%, B INC. [2] - 50.00000%", "BONUSBID": None,
                                "DSTRATRGHT": "TOP SURFACE [100] to TOP PRECAMBRIAN [19900]", "PARCELHECT": 64.0},
                 "geometry": {"rings": SQUARE}}]
    rows, names = M.sk_rights(json.dumps(features).encode())
    r = rows.iloc[0]
    assert (r.province, r.right_id, r.agreement, r.kind, r.status) == (
        "SK", "PN00123", "PN00123", "Petroleum and Natural Gas Lease", "Continued")
    assert (r.holder, r.rights, r.issued, r.expiry, r.hectares) == (
        "A LTD. (50%); B INC. (50%)", "Top Surface to Top Precambrian", "2026-10-06", None, 64.0)
    assert sorted(names) == ["A LTD.", "B INC."]


def test_sk_issue_dates_before_1970_are_read():
    old = [{"attributes": {"DISPID": "PN00001", "ISSUEDATE": -315619200000}, "geometry": {"rings": SQUARE}}]
    assert M.sk_rights(json.dumps(old).encode())[0].iloc[0].issued == "1960-01-01"


# ---------- British Columbia ----------

def _extract():
    """A tiny tenure registry extract: titles 1 (active, Prairie 60% + Northwind 40%, NTS units), 2 (active, DLS
    sections, Northwind) and 3 (cancelled)."""
    files = {
        "Titles.csv": ['Title Number Id|"Title Type Code"|"Title Status Code"|"Issue Date"|"Initial Term Expiry Date"|'
                       '"Area In Hectares"|"Expiry Date"',
                       '1|"PNG"|"A"|2022-03-01 12:00 AM|2027-03-01 12:00 AM|900|',
                       '2|"DL"|"A"|2019-01-01 12:00 AM|2023-01-01 12:00 AM|512|',
                       '3|"PNG"|"C"|1954-05-28 12:00 AM|1964-05-28 12:00 AM|1000|1960-01-01 12:00 AM'],
        "Title_Owner.csv": ['Title Number Id|"Client Code"|"Percentage Ownership"', '1|"NW"|40', '1|"PRAIRIE"|60', '2|"NW"|100'],
        "Clients.csv": ['Client Code|"Client Name"', '"NW"|"NORTHWIND RESOURCES LTD."', '"PRAIRIE"|"PRAIRIE GAS CORP."'],
        "Title_Tract_Locations.csv": ['Title Number Id|"Tract Number"|"Land Sys"|"High Level Desc"|"Low Level Desc"',
                                     '1|1|"NTS"|"094B16D"|"44-45 54F"', '2|1|"TWP"|"08014"|"1 2NE"', '3|1|"NTS"|"094B16D"|"1"'],
        "Title_Tract_Rights.csv": ['Title Number Id|"Tract Number"|"Tract Right Order"|"Include Exclude Ind"|"Description"',
                                   '1|1|1|"I"|"BASAL MONTNEY LAG-BELLOY-TAYLOR FLAT"', '1|1|2|"E"|"COALBED GAS"']}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, lines in files.items():
            z.writestr(f"ips_extract102026/{name}", "\n".join(lines) + "\n")
    return out.getvalue()


def test_bc_active_titles_drawn_on_the_grid_with_holders_and_rights():
    rows, names = M.bc_rights(_extract(), dict(geo.DLS_FIT))
    assert list(rows.right_id) == ["1", "2"], "cancelled titles are left out"
    one, two = rows.iloc[0], rows.iloc[1]
    assert (one.province, one.agreement, one.kind, one.status) == ("BC", "1", "Lease", "Active")
    assert one.holder == "PRAIRIE GAS CORP. (60%); NORTHWIND RESOURCES LTD. (40%)", "largest share first"
    assert one.rights == "Basal Montney Lag-Belloy-Taylor Flat", "excluded zones aren't rights held"
    assert (one.issued, one.expiry, one.hectares) == ("2022-03-01", "2027-03-01", 900.0)
    assert len(json.loads(one.geometry)) == 2, "units 44-45 merged, 54 on its own"
    assert two.kind == "Drilling licence" and two.holder == "NORTHWIND RESOURCES LTD."
    assert len(json.loads(two.geometry)) == 2, "section 1 in two rows of quarters; 2NE joins the north row"
    assert sorted(names) == ["NORTHWIND RESOURCES LTD.", "PRAIRIE GAS CORP."]


# ---------- the map ----------

def test_sources_load_by_province_and_the_map_serves_them(temp_pipeline, monkeypatch):
    """The AB and BC sources through the real runner into one table, each replacing only its own province; then the
    map's routes read them back."""
    from fastapi.testclient import TestClient
    from backend.app import server
    from backend.app.pages import mineral_rights as page
    from backend.pipeline.common import runner
    monkeypatch.setattr(M, "get_engine", lambda: temp_pipeline)
    monkeypatch.setattr(M, "MIN_ROWS", {"AB": 1, "SK": 1, "BC": 1})
    monkeypatch.setattr(M, "_features", lambda *a: json.dumps([_ab(), _ab(TractIdentifier="01", CurrentExpiryText="2028/04/20")]).encode())
    monkeypatch.setattr(M, "fetch", lambda *a, **k: _extract())
    monkeypatch.setattr(page, "get_engine", lambda: temp_pipeline)
    monkeypatch.setattr(page, "_cache", {})
    assert runner.run_source(M.ABRightsSource()) == "new"
    assert runner.run_source(M.BCRightsSource()) == "new"
    assert runner.run_source(M.ABRightsSource()) == "unchanged", "same file, nothing rebuilt"
    links = pd.read_sql("select source, published_name, ba_code from company_links where source = 'bc_rights'", temp_pipeline)
    assert links.set_index("published_name").ba_code.get("NORTHWIND RESOURCES LTD.") == "T001", "holder linked by name"

    client = TestClient(server.app)
    assert client.get("/map/rights/provinces").json() == {"AB": 2, "BC": 2}
    body = client.get("/map/rights", params={"province": "AB"}).json()
    assert [f["properties"] for f in body["features"]] == [{"_id": "AB|002-924-00"},
                                                           {"_id": "AB|002-924-01", "x": "2028-04-20"}]
    assert client.get("/map/rights", params={"province": "XX"}).status_code == 404
    found = client.get("/map/detail", params={"kind": "right", "id": "BC|1"}).json()
    assert (found["kind"], found["type"], found["holder"]) == ("right", "Lease", "PRAIRIE GAS CORP. (60%); NORTHWIND RESOURCES LTD. (40%)")
    assert client.get("/map/detail", params={"kind": "right", "id": "BC|3"}).status_code == 404, "cancelled title"
