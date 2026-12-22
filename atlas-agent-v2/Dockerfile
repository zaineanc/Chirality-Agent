# Atlas as one image: the React pages built in a Node stage, then the FastAPI backend (Python) serving them and the API
# on port 8000, as menu 1 does. Data, secrets and the confidential business context are NOT in the image: data/ and
# business_context/ are mounted volumes and the settings come from the environment (docker-compose.yml,
# deploy/README.md).
#   docker build -t atlas .        (from atlas-agent-v2/)

# ---- 1. the pages ----------------------------------------------------------------------------------------------------
FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# CI=true: a lint warning fails the build, as in development
RUN CI=true npm run build

# ---- 2. the backend --------------------------------------------------------------------------------------------------
FROM python:3.13-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    # no terminal progress bars in a container's log
    ATLAS_PROGRESS=0
WORKDIR /app

# PostgreSQL's driver too, so the same image runs on SQLite or on the postgres service (docker-compose.yml)
COPY requirements.txt requirements-postgres.txt constraints.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-postgres.txt

COPY main.py ./
COPY backend/ backend/
COPY reference/ reference/
COPY --from=frontend /build/build frontend/build

# runs as a plain user, never root; data/ and business_context/ are mounted over these empty folders
RUN useradd --create-home --uid 1000 atlas \
    && mkdir -p data business_context \
    && chown -R atlas:atlas /app
USER atlas

EXPOSE 8000
# up once the pages answer (the first start warms the map cache: give it a few minutes)
HEALTHCHECK --interval=30s --timeout=10s --start-period=300s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/', timeout=8)"
CMD ["uvicorn", "backend.app.server:app", "--host", "0.0.0.0", "--port", "8000"]
