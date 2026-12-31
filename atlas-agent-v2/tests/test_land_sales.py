"""Crown land sales (pipeline/step1_sources/land_sales.py, app/pages/land_sales.py): Alberta's notices and results joined
by parcel with their outlines, Saskatchewan's dispositions, the map's GeoJSON and a parcel's details. Made-up files in
the provinces' formats; no downloads."""
import gzip
import json
from datetime import date, timedelta
from backend.pipeline.step1_sources import land_sales as L

NOTICE = """<?xml version="1.0" encoding="utf-8"?>
<PublicOfferingNotice xmlns="http://tempuri.org/PON.xsd">
  <MineralType>PETROLEUM AND NATURAL GAS</MineralType>
  <SaleDate>{date}</SaleDate>
  <Schedule><ContractType>LEASE</ContractType><Region><Name>PLAINS</Name>
    <Contract><ContractNo>A0001</ContractNo><Hectares>256</Hectares>
      <Tract><TractNo>0</TractNo>
        <LandDescription><Land><LandKey>41000820</LandKey></Land></LandDescription>
        <ZoneDescription><Line><Qualifier>BELOW THE BASE OF THE</Qualifier><ZoneName>SECOND WHITE SPECKS</ZoneName></Line>
          <Line><Qualifier>TO</Qualifier><ZoneName>BASEMENT</ZoneName></Line></ZoneDescription></Tract></Contract>
    <Contract><ContractNo>A0002</ContractNo><Hectares>128</Hectares>
      <Tract><TractNo>0</TractNo>
        <LandDescription><Land><LandKey>40802128SE</LandKey></Land><Land><LandKey>4090152802</LandKey></Land></LandDescription>
        <ZoneDescription><Line><Qualifier>FROM</Qualifier><ZoneName>SURFACE</ZoneName></Line></ZoneDescription></Tract></Contract>
  </Region></Schedule>
</PublicOfferingNotice>"""
RESULTS = """<ROOT><MineralType>PETROLEUM AND NATURAL GAS<SaleDate>2026/11/18
<Parcel><ParcelNumber>0001</ParcelNumber><Region>PLAINS REGION</Region><ContractFlag>A</ContractFlag><Status>ACCEPTED</Status>
<Bonus>512000.00</Bonus><DollarPerHectare>2000.00</DollarPerHectare>
<Clients><ClientName>BROKER LTD.</ClientName><Percentage>60.0000000</Percentage></Clients>
<Clients><ClientName>OTHER LTD.</ClientName><Percentage>40.0000000</Percentage></Clients></Parcel>
<Parcel><ParcelNumber>0002</ParcelNumber><ContractFlag>A</ContractFlag><Status>NO OFFERS</Status><Bonus>0</Bonus>
<DollarPerHectare>0</DollarPerHectare></Parcel>
</SaleDate></MineralType></ROOT>"""
BC_POINT_3005 = (1231091.528, 1629810.283)  # BC WFS, title polygon 11146, first corner
SQUARE = [[[-111.3, 49.6], [-111.2, 49.6], [-111.2, 49.7], [-111.3, 49.7], [-111.3, 49.6]]]


def test_land_keys_and_their_ats_parts():
    assert L.land_key("41000820") == "41000820"
    assert L.land_key("40802128SE") == "40802128SE"
    assert L.land_key("4030373510NE") == "4030373510", "a part of an LSD is drawn as its LSD"
    assert L.land_key("") is None and L.land_key("ABC") is None
    assert L._ats_part("41000820") == ("section", "410008200")
    assert L._ats_part("40802128SE") == ("quarter", "40802128500")
    assert L._ats_part("4090152802") == ("lsd", "40901528020")


def test_ab_parcels_join_the_notice_results_and_outlines():
    sections = {"41000820": SQUARE, "40802128SE": SQUARE, "4090152802": SQUARE}
    raw = {"20261118PON.xml": NOTICE.format(date="2026-11-18").encode(), "20261118PSR.xml": RESULTS.encode(),
           L.AB_SECTIONS: json.dumps(sections).encode()}
    d = L.ab_parcels(raw).set_index("parcel")
    sold = d.loc["A0001"]
    assert (sold.status, sold.bonus, sold.per_ha, sold.hectares) == ("Sold", 512000.0, 2000.0, 256.0)
    assert sold.buyer == "BROKER LTD. (60%); OTHER LTD. (40%)"
    assert sold.rights == "Below the base of the Second White Specks to Basement"
    assert sold.lands == "W4 R10 T008: 20" and sold.parcel_id == "2026-11-18 A0001"
    assert len(json.loads(sold.geometry)) == 1 and abs(sold.lat - 49.64) < 0.01
    unsold = d.loc["A0002"]
    assert unsold.status == "No bid" and unsold.lands == "W4 R8 T021: SE 28; W4 R9 T015: LSD 2-28"
    assert len(json.loads(unsold.geometry)) == 2, "a quarter and an LSD, each its own outline"


def test_ab_status_before_results():
    soon = (date.today() + timedelta(days=20)).isoformat()
    past = (date.today() - timedelta(days=3)).isoformat()
    raw = {f"{soon.replace('-', '')}PON.xml": NOTICE.format(date=soon).encode(),
           f"{past.replace('-', '')}PON.xml": NOTICE.format(date=past).encode()}
    d = L.ab_parcels(raw)
    assert set(d[d.sale_date == soon].status) == {"Offered"}
    assert set(d[d.sale_date == past].status) == {"Pending"}, "held, results not posted yet"


def test_ab_sale_ids_from_the_page():
    page = (b"<a href='/download/?s=png&amp;id=20261118PSR&amp;ft=.xml'></a>"
            b"<a href='/download/?s=png&amp;id=20270113PON&amp;ft=.xml'></a>"
            b"<a href='/download/?s=oil&amp;id=20261118PSR&amp;ft=.xml'></a>")
    assert L.ab_sale_ids(page) == {"notices": ["20270113"], "results": ["20261118"]}


def test_sk_parcels_bonus_is_per_hectare():
    features = [{"attributes": {"DISPID": "EL01385", "DISPTYPE": "Petroleum and Natural Gas EL", "ISSUEDATE": 1791244800000,
                                "LESSEES": "A LTD. [1] - 50.00000%, B INC. [2] - 50.00000%", "GEOAREA": "Estevan",
                                "BONUSBID": 1000.0, "DSTRATRGHT": "TOP SURFACE to TOP PRECAMBRIAN", "PARCELHECT": 2.5},
                 "geometry": {"rings": SQUARE}}]
    d = L.sk_parcels(json.dumps(features).encode()).iloc[0]
    assert (d.per_ha, d.bonus, d.status, d.sale_date) == (1000.0, 2500.0, "Sold", "2026-10-06")
    assert d.buyer == "A LTD. (50%); B INC. (50%)"
    assert d.rights == "Top Surface to Top Precambrian"


def test_map_layer_and_details(tmp_path, monkeypatch):
    from backend import db
    from backend.app.pages import land_sales as page
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'land.db').as_posix()}")
    monkeypatch.setattr(page, "get_engine", lambda: engine)
    monkeypatch.setattr(page, "_cache", {})
    raw = {"20261118PON.xml": NOTICE.format(date="2026-11-18").encode(), "20261118PSR.xml": RESULTS.encode(),
           L.AB_SECTIONS: json.dumps({"41000820": SQUARE}).encode()}
    with engine.begin() as conn:
        L.ab_parcels(raw).to_sql("land_sale_parcels", conn, if_exists="append", index=False)
    assert page.provinces() == {"AB": 2}
    body = json.loads(gzip.decompress(page.geojson_gzip("AB")))
    assert [f["properties"] for f in body["features"]] == [{"_id": "AB|2026-11-18 A0001", "s": "Sold", "d": "2026-11-18",
                                                            "h": 2000.0, "b": "BROKER LTD. (60%); OTHER LTD. (40%)"}], "a parcel without an outline isn't drawn"
    assert body["sales"] == ["2026-11-18"] and body["offered"] == []
    found = page.detail("AB|2026-11-18 A0001")
    assert found["kind"] == "land_sale" and found["rings"] == SQUARE and found["buyer"].startswith("BROKER")
    assert page.detail("AB|nope") is None


def test_bc_albers_matches_bcs_own_map_service():
    """Points of a petroleum title as BC's WFS serves them in EPSG:3005 and EPSG:4326 (fetched 2026-11-23)."""
    from backend.core.geo import bc_albers_to_lonlat
    assert bc_albers_to_lonlat(1_000_000, 0) == (-126.0, 45.0)
    lon, lat = bc_albers_to_lonlat(*BC_POINT_3005)
    assert abs(lon - -121.91412968) < 1e-6 and abs(lat - 59.59160195) < 1e-6


def test_bc_rights_owners_and_links():
    assert L._bc_rights(["I PNG DB 34012 ARTEX-HALFWAY-DOIG", None]) == "PNG down to the base of Artex-Halfway-Doig"
    assert L._bc_rights(["I PNG AZ", "E NG IN 33017 MONTNEY"]) == "PNG all zones; excl. NG in the Montney"
    assert L._bc_owners({"OWNER1": "MURPHY OIL COMPANY LTD. (100%)"}) == "MURPHY OIL COMPANY LTD."
    assert L._bc_owners({"OWNER1": "A LTD. (50%)", "OWNER2": "B LTD. (50%)"}) == "A LTD. (50%); B LTD. (50%)"
    page = (b'<a href="/assets/x/results-2026-2027/nov26_disposed.zip">S</a>'
            b'<a href="https://www2.gov.bc.ca/assets/x/nov26res.rpt">R</a><a href="/x/nov26res.pdf">P</a>')
    assert L.bc_page_links(page, r"(_disposed\.zip|res\.rpt)$") == [
        "https://www2.gov.bc.ca/assets/x/results-2026-2027/nov26_disposed.zip", "https://www2.gov.bc.ca/assets/x/nov26res.rpt"]


def _page_with(tmp_path, monkeypatch, parcels):
    """The Land Sales page (app/pages/land_sales_page.py) on a database holding `parcels`."""
    from sqlalchemy import insert
    from backend import db
    from backend.app.pages import land_sales_page as page
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'sales.db').as_posix()}")
    monkeypatch.setattr(page, "get_engine", lambda: engine)
    monkeypatch.setattr(page, "_cache", {})
    with engine.begin() as conn:
        conn.execute(insert(db.land_sale_parcels), [
            {"province": p, "parcel_id": pid, "sale_date": d, "parcel": pid, "status": st, "hectares": ha, "bonus": bonus,
             "buyer": buyer} for p, pid, d, st, ha, bonus, buyer in parcels])
    return page


def test_land_sales_page_sales_figures_and_buyers(tmp_path, monkeypatch):
    page = _page_with(tmp_path, monkeypatch, [
        ("AB", "A1", "2026-11-18", "Sold", 10.0, 1000.0, "A LTD. (60%); B LTD. (40%)"),
        ("AB", "A2", "2026-11-18", "No bid", 20.0, None, None),
        ("AB", "A3", "2027-01-13", "Offered", 5.0, None, None),
        ("SK", "S1", "2026-10-06", "Sold", 30.0, 3000.0, "B LTD."),
        ("SK", "S2", "2026-10-07", "Sold", 10.0, 500.0, "B LTD."),
        ("SK", "S0", "1999-05-01", "Sold", 99.0, 99.0, "OLD LTD.")])
    data = page.land_sales()
    keys = [(x["province"], x["key"], x["offered"]) for x in data["sales"]]
    assert keys == [("AB", "2027-01-13", True), ("AB", "2026-11-18", False), ("SK", "2026-10", False)], \
        "offered first; Saskatchewan by month; nothing before 2024"
    ab = data["sales"][1]
    assert (ab["parcels"], ab["sold"], ab["no_bid"], ab["hectares"], ab["bonus"], ab["per_ha"]) == (2, 1, 1, 10.0, 1000, 100.0)
    f = data["figures"]
    assert (f["parcels"], f["bonus"], f["hectares"], f["next"]["date"]) == (3, 4500, 50.0, "2027-01-13")
    buyers = {b["name"]: b for b in data["buyers"]}
    assert buyers["B LTD."]["bonus"] == 3900 and buyers["A LTD."]["bonus"] == 600, "a joint bid split by its shares"
    assert data["months"][0] == "2024-01" and data["months"][-1] == "2026-11"
    assert [m["province"] for m in page.land_sales("SK")["monthly"]] == ["SK"]


def test_land_sales_page_for_one_buyer(tmp_path, monkeypatch):
    """The Operator picker: the buyers to pick from (every sale since 2024, the province's), and the page narrowed to one
    buyer, a joint bid counted at its share; offered sales (no buyer yet) left out."""
    from fastapi.testclient import TestClient
    from backend.app import server
    page = _page_with(tmp_path, monkeypatch, [
        ("AB", "A1", "2026-11-18", "Sold", 10.0, 1000.0, "A LTD. (60%); B LTD. (40%)"),
        ("AB", "A2", "2026-11-18", "Sold", 20.0, 4000.0, "A LTD."),
        ("AB", "A3", "2026-11-18", "No bid", 20.0, None, None),
        ("AB", "A4", "2027-01-13", "Offered", 5.0, None, None),
        ("SK", "S1", "2026-10-06", "Sold", 30.0, 3000.0, "B LTD."),
        ("SK", "S0", "1999-05-01", "Sold", 99.0, 99.0, "OLD LTD.")])
    assert page.land_sales()["names"] == ["A LTD.", "B LTD."], "nothing before 2024"
    assert page.land_sales("SK")["names"] == ["B LTD."]

    data = page.land_sales(buyer="B LTD.")
    assert [(x["province"], x["key"], x["offered"]) for x in data["sales"]] == [
        ("AB", "2026-11-18", False), ("SK", "2026-10", False)], "only the sales it bought in; no offered sale"
    ab = data["sales"][0]
    assert (ab["parcels"], ab["sold"], ab["no_bid"], ab["hectares"], ab["bonus"]) == (1, 1, 0, 4.0, 400), "its 40%"
    f = data["figures"]
    assert (f["parcels"], f["bonus"], f["hectares"], f["next"]) == (2, 3400, 34.0, None)
    assert [b["name"] for b in data["buyers"]] == ["B LTD."]
    assert data["names"] == ["A LTD.", "B LTD."], "the picker keeps every buyer"
    assert page.land_sales(buyer="NOBODY")["sales"] == []

    client = TestClient(server.app)
    res = client.get("/industry/land-sales", params={"province": "AB", "operator": "A LTD."}).json()
    assert res["figures"]["bonus"] == 4600 and res["names"] == ["A LTD.", "B LTD."]


def test_land_sale_parcels_and_routes(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.app import server
    _page_with(tmp_path, monkeypatch, [("SK", "S1", "2026-10-06", "Sold", 30.0, 3000.0, "B LTD."),
                                       ("SK", "S2", "2026-10-07", "Sold", 10.0, 500.0, "B LTD.")])
    client = TestClient(server.app)
    sale = client.get("/industry/land-sale", params={"province": "SK", "key": "2026-10"}).json()
    assert [p["parcel"] for p in sale["parcels_list"]] == ["S1", "S2"] and sale["top_buyer"] == "B LTD."
    assert client.get("/industry/land-sale", params={"province": "SK", "key": "2025-01"}).status_code == 404
    assert client.get("/industry/land-sales").json()["provinces"] == ["SK"]


def test_land_sales_page_with_blank_hectares_or_bonus_is_valid_json(tmp_path, monkeypatch):
    """A sold parcel filed without hectares or a bonus (blank = NaN) counts as nothing, never as NaN, which JSON can't
    carry (the page failed with "Out of range float values are not JSON compliant: nan")."""
    from fastapi.testclient import TestClient
    from backend.app import server
    page = _page_with(tmp_path, monkeypatch, [("BC", "B1", "2026-10-06", "Sold", None, 3000.0, "A LTD."),
                                              ("BC", "B2", "2026-10-06", "Sold", 10.0, None, "A LTD."),
                                              ("BC", "B3", "2026-10-06", "Sold", 10.0, 1000.0, "B LTD.")])
    data = page.land_sales()
    json.dumps(data, allow_nan=False)
    buyers = {b["name"]: b for b in data["buyers"]}
    assert (buyers["A LTD."]["hectares"], buyers["A LTD."]["bonus"], buyers["A LTD."]["per_ha"]) == (10.0, 3000, 300.0)
    assert TestClient(server.app).get("/industry/land-sales").status_code == 200
