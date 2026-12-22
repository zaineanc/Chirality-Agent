"""Operator logos (backend/app/pages/logos.py, routes/logos.py): matching keys, the served files, padding trimmed.
No network: fetching isn't run here."""
import io
import json


def test_logo_key_drops_suffixes_and_punctuation():
    from backend.app.pages.logos import key
    assert key("Peyto Exploration & Development Corp.") == "PEYTO EXPLORATION AND DEVELOPMENT"
    assert key("TOURMALINE OIL CORP") == key("Tourmaline Oil Corp.") == "TOURMALINE OIL"


def test_trim_cuts_transparent_padding_to_a_square():
    from PIL import Image
    from backend.app.pages.logos import _trim, _visible
    im = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
    im.paste((200, 30, 40, 255), (40, 45, 60, 55))  # a 20 x 10 red mark in a large empty square
    buf = io.BytesIO()
    im.save(buf, "PNG")
    assert _visible(buf.getvalue(), "png") < 0.03, "untrimmed, the mark would be passed over"
    data, kind = _trim((buf.getvalue(), "png"))
    with Image.open(io.BytesIO(data)) as out:
        assert kind == "png" and out.size == (20, 20)
    assert _visible(data, kind) > 0.4


def test_logo_routes_list_and_serve_only_plain_files(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.app import server
    from backend.app.pages import logos
    (tmp_path / "peyto.png").write_bytes(b"\x89PNG fake")
    (tmp_path / "index.json").write_text(json.dumps({"PEYTO EXPLORATION AND DEVELOPMENT": "peyto.png"}))
    monkeypatch.setattr(logos, "folder", lambda: str(tmp_path))
    client = TestClient(server.app)
    assert client.get("/logos").json() == {"PEYTO EXPLORATION AND DEVELOPMENT": "/logos/file/peyto.png"}
    assert client.get("/logos/file/peyto.png").content == b"\x89PNG fake"
    assert client.get("/logos/file/index.json").status_code == 404
    assert client.get("/logos/file/..%2Findex.json").status_code == 404
