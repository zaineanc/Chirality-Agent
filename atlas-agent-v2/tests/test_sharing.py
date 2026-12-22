"""The mock data sharing (backend/app/pages/sharing.py, routes/sharing.py): uploads wait for Chirality's review; only
approved public files reach the showcase and its operator profiles; private files stay with their organization and the
admin; only the uploading organization (or the admin) removes a file; the reviewer is warned when the well isn't the
uploader's in Atlas. Files go to a temporary folder and the map's well lookup is faked: nothing reads the real database."""
import json
import pytest

ACCOUNTS = [
    {"id": "admin", "name": "Admin", "role": "admin", "organization": "Chirality Research"},
    {"id": "rep", "name": "Beta Rep", "role": "reviewer", "organization": "Beta Oil Corp."},
    {"id": "neutral", "name": "Neutral", "role": "intermediary", "organization": "Neutral Party"},
    {"id": "verm", "name": "Verm User", "role": "member", "organization": "Alpha Energy Ltd.", "operator": "Alpha Energy Ltd."},
    {"id": "other", "name": "Other User", "role": "member", "organization": "Beta Oil Corp.", "operator": "Beta Oil Corp."}]
WELLS = {
    "AB-0000001": {"id": "AB-0000001", "licence": "0000001", "label": "Licence 0000001", "name": "ALPHA HZ 1",
                   "province": "AB", "location": "01-01-001-01W5", "lat": 52.0, "lon": -115.0, "field": "TEST FIELD",
                   "operator": "A001", "operator_name": "Alpha Energy Ltd.", "formations": ["Montney"]},
    "AB-0000002": {"id": "AB-0000002", "licence": "0000002", "label": "Licence 0000002", "name": "BETA 2",
                   "province": "AB", "location": "02-02-002-02W5", "lat": 52.1, "lon": -115.1, "field": "TEST FIELD",
                   "operator": "B002", "operator_name": "Beta Oil Corp.", "formations": []}}


@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.core import config
    from backend.app import server
    from backend.app.pages import sharing
    monkeypatch.setattr(config, "BUSINESS_CONTEXT_DIR", str(tmp_path))
    (tmp_path / "demo_accounts.json").write_text(json.dumps(ACCOUNTS))
    monkeypatch.setattr(sharing, "folder", lambda: str(tmp_path / "shared"))
    monkeypatch.setattr(sharing, "SEEDS", {v: (lambda: []) for v in range(1, sharing.SEED_VERSION + 1)})
    monkeypatch.setattr(sharing, "well_context", lambda well_id: json.loads(json.dumps(WELLS.get(str(well_id)))))
    from backend import db
    from backend.db import dead_queue
    engine = db.get_engine(f"sqlite:///{(tmp_path / 'sharing.db').as_posix()}")
    monkeypatch.setattr(sharing, "get_engine", lambda: engine)
    monkeypatch.setattr(dead_queue, "get_engine", lambda: engine)

    def resolve(id_text, province):
        for well in WELLS.values():
            if well["licence"].lstrip("0") == str(id_text).lstrip("0"):
                return json.loads(json.dumps(well))
        return None
    monkeypatch.setattr(sharing, "resolve_well", resolve)
    return TestClient(server.app)


def _as(account):
    return {"X-Atlas-Account": account}


def _upload(client, account, well="AB-0000001", access="public", category="Logs", name="log.csv"):
    return client.post("/sharing/upload", headers=_as(account),
                       data={"well_id": well, "category": category, "access": access, "title": "Gamma log"},
                       files={"file": (name, b"md,gamma\n1000,80\n", "text/csv")})


def test_an_upload_waits_for_review_then_reaches_the_showcase(client):
    made = _upload(client, "verm")
    assert made.status_code == 200
    record = made.json()
    assert record["status"] == "pending" and record["organization"] == "Alpha Energy Ltd."
    assert record["well"]["location"] == "01-01-001-01W5" and record["formation"] == "Montney"
    assert record["flags"] == [], "its own well: nothing for the reviewer to check"
    assert "stored" not in record, "where the file sits never reaches the browser"
    assert client.get("/sharing/files?scope=public", headers=_as("other")).json() == []
    assert [r["id"] for r in client.get("/sharing/files?scope=mine", headers=_as("verm")).json()] == [record["id"]]
    assert client.get("/sharing/files?scope=review", headers=_as("verm")).status_code == 403
    assert [r["id"] for r in client.get("/sharing/files?scope=review", headers=_as("admin")).json()] == [record["id"]]
    assert client.post(f"/sharing/{record['id']}/review", headers=_as("verm"), json={"approve": True}).status_code == 403
    assert client.post(f"/sharing/{record['id']}/review", headers=_as("admin"), json={"approve": True}).json()["status"] == "approved"
    public = client.get("/sharing/files?scope=public", headers=_as("other")).json()
    assert [r["id"] for r in public] == [record["id"]]
    got = client.get(f"/sharing/{record['id']}/download", headers=_as("other"))
    assert got.status_code == 200 and got.content.startswith(b"md,gamma")


def test_private_and_rejected_files_stay_out_of_other_operators_hands(client):
    private = _upload(client, "verm", access="private").json()
    client.post(f"/sharing/{private['id']}/review", headers=_as("admin"), json={"approve": True})
    rejected = _upload(client, "verm").json()
    client.post(f"/sharing/{rejected['id']}/review", headers=_as("admin"), json={"approve": False, "note": "Wrong well"})
    assert client.get("/sharing/files?scope=public", headers=_as("other")).json() == []
    assert client.get(f"/sharing/{private['id']}/download", headers=_as("other")).status_code == 403
    assert client.get(f"/sharing/{private['id']}/download", headers=_as("verm")).status_code == 200
    assert client.get(f"/sharing/{private['id']}/download", headers=_as("admin")).status_code == 200
    mine = {r["id"]: r for r in client.get("/sharing/files?scope=mine", headers=_as("verm")).json()}
    assert mine[rejected["id"]]["status"] == "rejected" and mine[rejected["id"]]["review_note"] == "Wrong well"


def test_only_the_uploading_operator_or_the_admin_removes_a_file(client):
    record = _upload(client, "verm").json()
    assert client.delete(f"/sharing/{record['id']}", headers=_as("other")).status_code == 403
    assert client.delete(f"/sharing/{record['id']}", headers=_as("verm")).status_code == 200
    assert client.get("/sharing/files?scope=mine", headers=_as("verm")).json() == []
    assert client.get(f"/sharing/{record['id']}/download", headers=_as("verm")).status_code == 404


def test_the_reviewer_is_warned_about_a_well_that_is_not_the_uploaders(client):
    record = _upload(client, "verm", well="AB-0000002").json()
    assert len(record["flags"]) == 1 and "isn't under this operator" in record["flags"][0]


def test_bad_uploads_are_refused(client):
    assert _upload(client, "verm", category="Gossip").status_code == 400
    assert _upload(client, "verm", access="secret").status_code == 400
    assert _upload(client, "verm", well="AB-9999999").status_code == 400
    assert client.post("/sharing/upload", data={"well_id": "AB-0000001", "category": "Logs", "access": "public"},
                       files={"file": ("x.csv", b"x", "text/csv")}).status_code == 401, "signed in only"


def test_a_wells_formations_come_as_names_whatever_shape_the_map_gives(monkeypatch):
    """The map's well detail lists formations as plain names (an entry may also be {name}): a file takes the names."""
    from backend.app.pages import map_details, sharing
    base = {"id": "AB-1", "licence": "1", "label": "Licence 1", "province": "AB", "lat": 52.0, "lon": -115.0}
    monkeypatch.setattr(map_details, "detail", lambda kind, item_id: {**base, "formations": ["Cardium", {"name": "Viking"}, None]})
    assert sharing.well_context("AB-1")["formations"] == ["Cardium", "Viking"]
    monkeypatch.setattr(map_details, "detail", lambda kind, item_id: None)
    assert sharing.well_context("AB-404") is None


def test_seeds_are_versioned_so_an_existing_folder_gets_new_ones_once(tmp_path, monkeypatch):
    """A folder from before seed versioning (an index, no seeded.json) counts as version 1 and gets later seeds once."""
    from backend.app.pages import sharing
    monkeypatch.setattr(sharing, "folder", lambda: str(tmp_path / "shared"))
    calls = []
    monkeypatch.setattr(sharing, "SEED_VERSION", 2)
    monkeypatch.setattr(sharing, "SEEDS", {1: lambda: calls.append(1) or [{"id": "one"}],
                                           2: lambda: calls.append(2) or [{"id": "two"}]})
    (tmp_path / "shared").mkdir()
    (tmp_path / "shared" / "index.json").write_text(json.dumps([{"id": "one"}]))
    assert [r["id"] for r in sharing._load()] == ["one", "two"] and calls == [2]
    assert [r["id"] for r in sharing._load()] == ["one", "two"] and calls == [2], "not seeded twice"


def test_a_wells_files_for_the_map_follow_who_may_see_them(client):
    """The map's Details panel: approved public files for everyone; an organization also sees its own pending or private
    files; other wells' files never."""
    public = _upload(client, "verm").json()
    client.post(f"/sharing/{public['id']}/review", headers=_as("admin"), json={"approve": True})
    private = _upload(client, "verm", access="private").json()          # pending and private
    _upload(client, "other", well="AB-0000002")                          # another well
    mine = [r["id"] for r in client.get("/sharing/well/AB-0000001", headers=_as("verm")).json()]
    theirs = [r["id"] for r in client.get("/sharing/well/AB-0000001", headers=_as("other")).json()]
    assert sorted(mine) == sorted([public["id"], private["id"]])
    assert theirs == [public["id"]], "another operator sees only the approved public file"
    assert client.get("/sharing/well/AB-9999999", headers=_as("verm")).json() == []


def test_a_csv_previews_as_a_table_without_its_note_lines(client):
    record = _upload(client, "verm").json()
    got = client.get(f"/sharing/{record['id']}/preview", headers=_as("verm")).json()
    assert got["columns"] == ["md", "gamma"] and got["rows"] == [["1000", "80"]] and got["total"] == 1
    assert client.get(f"/sharing/{record['id']}/preview", headers=_as("other")).status_code == 403, "pending: not theirs"


def test_a_workbook_previews_one_sheet_at_a_time(client, tmp_path):
    from openpyxl import Workbook
    book = Workbook()
    book.active.title = "Survey"
    book.active.append(["MD", "Inc"])
    book.active.append([100, 0.5])
    stages = book.create_sheet("Stages")
    stages.append(["Stage", "Proppant"])
    stages.append([1, 52.5])
    path = tmp_path / "w.xlsx"
    book.save(path)
    made = client.post("/sharing/upload", headers=_as("verm"), files={"file": ("well.xlsx", path.read_bytes())},
                       data={"well_id": "AB-0000001", "category": "Logs", "access": "public"}).json()
    first = client.get(f"/sharing/{made['id']}/preview", headers=_as("verm")).json()
    assert first["sheets"] == ["Survey", "Stages"] and first["sheet"] == "Survey" and first["rows"] == [[100, 0.5]]
    picked = client.get(f"/sharing/{made['id']}/preview?sheet=Stages", headers=_as("verm")).json()
    assert picked["columns"] == ["Stage", "Proppant"] and picked["rows"] == [[1, 52.5]]


# ---------- contracts, dead letters, roles, multi-well files, versions ----------

STAGES = ("licence,province,stage,top_md_m,base_md_m,frac_date,proppant_t,fluid_m3\n"
          "1,AB,1,3000,3050,2025-03-01,120,900\n"
          "1,AB,2,3050,3100,2025-03-01,9000,900\n"
          "2,AB,1,2000,2050,2025-04-01,100,800\n"
          "77,AB,1,2000,2050,2025-04-01,100,800\n")


def _contract_upload(client, account, content=STAGES, access="public", well=""):
    data = {"category": "Completion", "access": access, "title": "Stages", "format": "completion_stages"}
    if well:
        data["well_id"] = well
    return client.post("/sharing/upload", headers=_as(account), data=data,
                       files={"file": ("stages.csv", content.encode(), "text/csv")})


def test_an_operators_file_covers_its_wells_and_its_bad_rows_are_dead_letters(client):
    record = _contract_upload(client, "verm").json()
    assert record["asset"]["kind"] == "operator" and record["validation"] == "partial"
    assert record["wells"] == ["AB-0000001", "AB-0000002"] and record["rows_valid"] == 2 and record["rows_dead"] == 2
    assert record["row_flags"], "AB-0000002 is Beta's well: flagged, not rejected"
    on_two = [r["id"] for r in client.get("/sharing/well/AB-0000002", headers=_as("verm")).json()]
    assert on_two == [record["id"]], "the whole file shows on every well it names"
    letters = client.get("/dead-letters", headers=_as("verm")).json()
    assert sorted(r["check_name"] for r in letters["rows"]) == ["proppant_t above 2000", "unknown well"]
    assert all(not r["can_decide"] for r in letters["rows"]), "members see their own letters, never decide"
    assert letters["titles"] == {record["id"]: record["title"]}, "the Source filter names the file"
    assert client.get("/dead-letters", headers=_as("other")).json()["total"] == 0


def test_no_asset_needs_a_contract_format(client):
    made = client.post("/sharing/upload", headers=_as("verm"), data={"category": "Logs", "access": "public"},
                       files={"file": ("log.csv", b"md,gamma\n1,2\n", "text/csv")})
    assert made.status_code == 400


def test_the_same_file_twice_is_one_record(client):
    first = _contract_upload(client, "verm").json()
    again = _contract_upload(client, "verm").json()
    assert again["id"] == first["id"]
    assert len(client.get("/sharing/files?scope=mine", headers=_as("verm")).json()) == 1


def test_roles_keep_private_files_from_operator_representatives(client):
    public = _contract_upload(client, "verm").json()
    private = _contract_upload(client, "verm", access="private").json()
    own = _contract_upload(client, "other", access="public", well="AB-0000002").json()
    rep = [r["id"] for r in client.get("/sharing/files?scope=review", headers=_as("rep")).json()]
    assert rep == [public["id"]], "a representative reviews other operators' public files only"
    neutral = sorted(r["id"] for r in client.get("/sharing/files?scope=review", headers=_as("neutral")).json())
    assert neutral == sorted([public["id"], private["id"], own["id"]])
    assert client.post(f"/sharing/{private['id']}/review", headers=_as("rep"), json={"approve": True}).status_code == 403
    assert client.post(f"/sharing/{own['id']}/review", headers=_as("rep"), json={"approve": True}).status_code == 403
    assert client.get(f"/sharing/{private['id']}/download", headers=_as("rep")).status_code == 403
    rep_letters = {r["origin_key"] for r in client.get("/dead-letters", headers=_as("rep")).json()["rows"]}
    assert rep_letters == {public["id"], own["id"]}, "a private file's letters stay with intermediaries (its own: its org)"
    letter = next(r for r in client.get("/dead-letters", headers=_as("neutral")).json()["rows"]
                  if r["origin_key"] == private["id"])
    assert client.post(f"/dead-letters/{letter['id']}/decision", headers=_as("rep"),
                       json={"status": "dismissed"}).status_code == 404
    sent = client.post(f"/dead-letters/{letter['id']}/decision", headers=_as("neutral"),
                       json={"status": "sent_back", "note": "Fix the units"})
    assert sent.status_code == 200 and sent.json()["status"] == "sent_back"


def test_a_new_version_replaces_rows_and_letters_and_keeps_decisions(client):
    record = _contract_upload(client, "verm").json()
    letters = client.get("/dead-letters", headers=_as("admin")).json()["rows"]
    unknown = next(r for r in letters if r["check_name"] == "unknown well")
    client.post(f"/dead-letters/{unknown['id']}/decision", headers=_as("admin"), json={"status": "dismissed"})
    fixed = STAGES.replace(",9000,", ",900,")
    made = client.post(f"/sharing/{record['id']}/version", headers=_as("verm"),
                       files={"file": ("stages.csv", fixed.encode(), "text/csv")}).json()
    assert made["id"] == record["id"] and made["version"] == 2 and made["status"] == "pending"
    assert made["rows_valid"] == 3 and made["rows_dead"] == 1
    after = client.get("/dead-letters", headers=_as("admin")).json()["rows"]
    assert [(r["check_name"], r["status"]) for r in after] == [("unknown well", "dismissed")]
    assert client.post(f"/sharing/{record['id']}/version", headers=_as("other"),
                       files={"file": ("x.csv", b"a\n", "text/csv")}).status_code == 403
    client.delete(f"/sharing/{record['id']}", headers=_as("verm"))
    assert client.get("/dead-letters", headers=_as("admin")).json()["total"] == 0, "removed with its record"


def test_contracts_and_templates_are_served(client):
    names = [c["name"] for c in client.get("/sharing/contracts").json()]
    assert names == ["completion_stages", "production_monthly", "drilling_summary"]
    got = client.get("/sharing/contracts/production_monthly/template.csv")
    assert got.status_code == 200 and got.text.splitlines()[-1].startswith("uwi,licence,province,month")
    assert client.get("/sharing/contracts/nope/template.csv").status_code == 404
    odcs = client.get("/sharing/contracts/drilling_summary/contract.yaml")
    assert odcs.status_code == 200 and "apiVersion: v3.2.0" in odcs.text and "kind: DataContract" in odcs.text
    assert client.get("/sharing/contracts/nope/contract.yaml").status_code == 404


def test_the_mock_contract_files_pass_their_contracts_with_two_bad_stage_rows(tmp_path):
    from backend.app.pages import sharing
    from backend.sharing import validate
    known = {"100": {"id": "100"}, "200": {"id": "200"}, "300": {"id": "300"}}
    wells = [("100", 2024), ("200", 2024), ("300", 2024)]
    results = {}
    for name in ("completion_stages", "production_monthly", "drilling_summary"):
        path = tmp_path / f"{name}.csv"
        path.write_bytes(sharing._contract_csv(name, wells))
        header, rows = validate.read_table(str(path), path.name)
        assert validate.guess_format(header) == name
        results[name] = validate.check(name, header, rows, lambda i, p: known.get(i))
    stages = results["completion_stages"]
    assert stages["status"] == "partial" and len(stages["valid"]) == 90
    assert sorted(d["check"] for d in stages["dead"]) == ["proppant_t above 2000", "unknown well"]
    assert results["production_monthly"]["status"] == "passed" and len(results["production_monthly"]["valid"]) == 12
    assert results["drilling_summary"]["status"] == "passed" and results["drilling_summary"]["wells"] == ["100", "200", "300"]
