"""The recording server on :8002: the video home's data copy in place of data/ (database, lake, cache, shared files),
the frontend built for recording, every company name in every JSON answer swapped for a made-up one (anon.py), and
logos off. Never the real database.

    py tools/video/serve.py          (from atlas-agent-v1/)
"""
import json
import os
import sys
from urllib.parse import parse_qsl, urlencode

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config  # noqa: E402

DB = os.path.join(config.DATA, "metafor.db")
if not os.path.isfile(DB):
    raise SystemExit(f"no database copy at {DB}: copy atlas-agent-v1/data there first (see README)")
os.environ["DATABASE_URL"] = "sqlite:///" + DB.replace("\\", "/")
sys.path.insert(0, config.APP_ROOT)
os.chdir(config.APP_ROOT)
os.environ["ATLAS_ROOT"] = config.APP_ROOT
import backend.core.config as cfg  # noqa: E402
cfg.DATA_DIR = config.DATA            # before anything else imports it: every data/ path goes to the copy
import uvicorn  # noqa: E402
from backend.app import server  # noqa: E402
from backend.app.pages import map_data  # noqa: E402
import backend.app.pages.well_3d as well_3d  # noqa: E402
from anon import Anon  # noqa: E402

well_3d.WELL_DATA_DIR = os.path.join(config.DATA, "well_data")
assert os.path.abspath(cfg.DATA_DIR) == os.path.abspath(config.DATA)
anon = Anon()
anon.load(config.ANON_MAP)
anon.build(DB, map_data._data())
anon.save()
print("made-up names:", len(anon.fake), flush=True)
LOG = os.path.join(config.OUT, "anon_log.txt")


def write_log():
    """Every name swapped so far (real, made-up, count): the check that nothing real slipped through reads it."""
    anon.save()
    os.makedirs(config.OUT, exist_ok=True)
    with open(LOG, "w", encoding="utf-8") as f:
        for (orig, fake), n in anon.replaced.most_common():
            f.write(f"{n}\t{orig}\t{fake}\n")


async def send_json(send, status, body):
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})


class Anonymise:
    """ASGI wrapper: made-up names in requests back to real ones, real names in JSON answers to made-up ones."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope["path"]
        if path == "/logos":
            return await send_json(send, 200, b"{}")
        if path.startswith("/logos/"):
            return await send_json(send, 404, b'{"detail":"off"}')
        qs = scope.get("query_string", b"").decode("latin-1")
        scope = dict(scope)
        if qs:
            pairs = parse_qsl(qs, keep_blank_values=True)
            scope["query_string"] = urlencode([(k, anon.back(v)) for k, v in pairs]).encode("latin-1")
        scope["headers"] = [(k, v) for k, v in scope["headers"] if k != b"accept-encoding"]
        if dict(scope["headers"]).get(b"content-type", b"").startswith(b"application/json"):
            receive = await self._request_back(receive)
        start = {}
        parts = []

        async def wrapped(msg):
            if msg["type"] == "http.response.start":
                start.update(msg)
                headers = dict(msg.get("headers", []))
                start["json"] = headers.get(b"content-type", b"").startswith(b"application/json")
                if not start["json"]:
                    await send(msg)
                return
            if not start.get("json"):
                await send(msg)
                return
            parts.append(msg.get("body", b""))
            if msg.get("more_body"):
                return
            body = b"".join(parts)
            try:
                original = json.loads(body)
                rewritten = anon.walk(original)
                if path == "/auth/accounts":
                    anon.pin(original, rewritten)
                body = json.dumps(rewritten, ensure_ascii=False).encode("utf-8")
            except ValueError as e:
                print("anon: not rewritten", path, e, flush=True)
            headers = [(k, v) for k, v in start.get("headers", []) if k != b"content-length"]
            headers.append((b"content-length", str(len(body)).encode()))
            await send({"type": "http.response.start", "status": start["status"], "headers": headers})
            await send({"type": "http.response.body", "body": body})
            write_log()

        await self.app(scope, receive, wrapped)

    @staticmethod
    async def _request_back(receive):
        """A JSON request body with made-up names put back to the real ones."""
        chunks = []
        more = True
        while more:
            msg = await receive()
            chunks.append(msg.get("body", b""))
            more = msg.get("more_body", False)
        raw = b"".join(chunks)
        try:
            raw = json.dumps(anon.back_walk(json.loads(raw))).encode()
        except ValueError:
            pass
        sent = []

        async def replay():
            if sent:
                return {"type": "http.disconnect"}
            sent.append(True)
            return {"type": "http.request", "body": raw, "more_body": False}
        return replay


if not os.path.isfile(os.path.join(config.BUILD, "index.html")):
    raise SystemExit(f"no frontend build at {config.BUILD} (see README)")
server.app.routes[:] = [r for r in server.app.routes if getattr(r, "name", "") != "app"]
server.mount_frontend(server.app, config.BUILD)
uvicorn.run(Anonymise(server.app), host="127.0.0.1", port=config.PORT, log_level="warning")
