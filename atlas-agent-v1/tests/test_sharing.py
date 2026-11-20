"""The mock data sharing (backend/app/pages/sharing.py, routes/sharing.py): uploads wait for Chirality's review; only
approved public files reach the showcase and its operator profiles; private files stay with their organization and the
admin; only the uploading organization (or the admin) removes a file; the reviewer is warned when the well isn't the
uploader's in Atlas. Files go to a temporary folder and the map's well lookup is faked: nothing reads the real database."""
import json
import pytest

ACCOUNTS = [
    {"id": "admin", "name": "Admin", "role": "admin", "organization": "Chirality Research"},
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
    profiles = client.get("/sharing/operators", headers=_as("other")).json()
    assert profiles[0]["name"] == "Alpha Energy Ltd." and profiles[0]["files"] == 1 and profiles[0]["formations"] == ["Montney"]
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
    from backend.app.pages import map_data, sharing
    base = {"id": "AB-1", "licence": "1", "label": "Licence 1", "province": "AB", "lat": 52.0, "lon": -115.0}
    monkeypatch.setattr(map_data, "detail", lambda kind, item_id: {**base, "formations": ["Cardium", {"name": "Viking"}, None]})
    assert sharing.well_context("AB-1")["formations"] == ["Cardium", "Viking"]
    monkeypatch.setattr(map_data, "detail", lambda kind, item_id: None)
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
