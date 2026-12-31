import os
import traceback
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from ..core.config import PROJECT_ROOT
from . import signin
from .routes import actions, api, auth, exports, map, sharing, status, wells
from .routes import (areas, benchmarks, companies, compare, dead_letters, facilities, incidents, land_sales,
                     logos, operators, snapshot, tables, transfers, water, well_rankings)

# The web app: its pages' data, plus the menu's data update (main.py menu 3) run in the background, the data's status
# and the exports.
# This file makes the app (startup, error answers, CORS) and serves the built pages; the endpoints are in routes/, one
# file per app page (operators, incidents, transfers, benchmarks, snapshot, areas, facilities, land_sales, compare,
# well_rankings, water, sharing) plus status.py (warm-up, /status, /updates), actions.py (/jobs), exports.py (downloads),
# api.py (/api/v1: the exports with a key) and map.py (/map/...). The computations behind the pages are in pages/
# (the map's in map_data.py and its map_*.py parts).


@asynccontextmanager
async def _lifespan(app):
    status._warm_pages()
    yield


app = FastAPI(lifespan=_lifespan)


class ErrorsAsJson:
    """An error inside a request answered as JSON (500, {"detail": ...}) inside the CORS middleware, so the browser
    can read it and the page shows what went wrong (an error that escapes reaches the browser without CORS headers,
    which it reports only as "Failed to fetch"). The traceback is printed in the backend's console."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        started = False

        async def sending(message):
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)
        try:
            await self.app(scope, receive, sending)
        except Exception as e:
            if started:  # the answer had begun: nothing more can be sent
                raise
            traceback.print_exc()
            await JSONResponse({"detail": f"{type(e).__name__}: {e}"}, status_code=500)(scope, receive, send)


app.add_middleware(ErrorsAsJson)  # added before CORS, so CORS wraps it and adds its headers to the error too
# the real sign-in's gate (ATLAS_SIGN_IN=passwords; off otherwise): every request but the built app's own files and the
# sign-in routes needs a signed-in person (backend/app/signin.py)
app.add_middleware(signin.Gate, build_dir=os.path.join(PROJECT_ROOT, "frontend", "build"))


def cors_origins(extra):
    """The addresses whose pages may call this backend: React's dev server (menu 2), plus `extra`, the
    ATLAS_CORS_ORIGINS setting (comma-separated: e.g. a Vercel front end). The built app served by this backend itself
    (menu 1, the Docker image) is the same address and needs none."""
    origins = ["http://localhost:3000"]
    for origin in (extra or "").split(","):
        origin = origin.strip().rstrip("/")
        if origin and origin not in origins:
            origins.append(origin)
    return origins


app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(os.getenv("ATLAS_CORS_ORIGINS")),
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "X-Atlas-Credit"],  # an export's file name; the API's credit
)

# one route file per app page, plus the shared ones (status, actions, exports, map, wells, auth, sharing, logos, ...)
for routes in (status, actions, exports, map, wells, auth, sharing, operators, incidents, transfers, benchmarks, snapshot,
               areas, facilities, land_sales, logos, well_rankings, dead_letters, companies, compare, water,
               tables, api):
    app.include_router(routes.router)


# ---------- the built app (menu 1) ----------

def mount_frontend(app, build_dir):
    """Serve the built frontend (npm run build) at / next to the endpoints above, which are matched first: one address
    for the pages and the backend. False (nothing mounted) when there is no build."""
    if not os.path.isfile(os.path.join(build_dir, "index.html")):
        return False
    app.mount("/", StaticFiles(directory=build_dir, html=True), name="app")
    return True


mount_frontend(app, os.path.join(PROJECT_ROOT, "frontend", "build"))
