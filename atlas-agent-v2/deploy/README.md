# Deploying Atlas with Docker

One Linux server runs two containers: **Atlas** (the FastAPI backend serving the built React pages and the API, as menu
1 does) and **Caddy** in front of it for HTTPS. All data stays on the server's disk in `data/`; nothing confidential is
in the image.

```
Browser ──HTTPS──► Caddy (ports 80/443, password, certificate) ──► Atlas container (:8000)
                                                                     ├─ data/              (volume: the server's disk)
                                                                     └─ business_context/  (volume, read-only)
```

**Before going on the web:** Atlas's own sign-in is a demo picker, not security, so Caddy always asks for a username
and password (`ATLAS_USER`, `ATLAS_PASSWORD_HASH`). AER and BCER data is licensed for internal use: no one outside
Chirality may use the site until the AER and the Province of BC give permission and real sign-in (Entra or Auth0)
replaces the password.

## 1. The server

- Any Linux machine (e.g. Ubuntu 24.04) with **8 GB RAM** and **50 GB** free for `data/`: a company server, a laptop
  that stays on, or a cloud VM in a Canadian region.
- Docker Engine with the compose plugin (Docker's own install guide for Ubuntu).
- A domain name pointing at the server, and ports **80** and **443** open (Caddy needs both for the certificate).
  Everything else closed; SSH from known addresses only.

## 2. The files

```bash
git clone <the repo> /srv/atlas
cd /srv/atlas/atlas-agent-v2
cp .env.example .env            # then fill it in: the email lines (error reports) and the web block at its end
```

- `.env`: set `ATLAS_DOMAIN`, `ATLAS_USER` and `ATLAS_PASSWORD_HASH` (make the hash with
  `docker run --rm caddy:2-alpine caddy hash-password --plaintext 'the-password'`, keep it in single quotes).
- `business_context/`: copy `target_operators.csv` and `demo_accounts.json` from the project lead
  by a secure channel (never into the repo).
- `data/`: either copy the current folder from the machine Atlas runs on now (~3.5 GB; stop Atlas there first), or
  build it on the server in step 4.
- Put `data/` on the data disk (mount the disk at `/srv/atlas/atlas-agent-v2/data`, or link it there), and let the
  container's user (uid 1000) write it: `sudo chown -R 1000:1000 data`.
- Make the scripts runnable: `chmod +x deploy/*.sh`.

## 3. Start

```bash
docker compose up -d --build     # first build a few minutes (Python packages, the React build)
docker compose logs -f atlas     # the first start warms the map cache: a few minutes
```

Open `https://<ATLAS_DOMAIN>`: the browser asks for the site password, then Atlas's front page.

### With PostgreSQL (optional)

The tables in a `postgres` container instead of `data/atlas.db`; the volumes stay in `data/lake`. Needs Docker Compose
2.20 or newer. In `.env`: `DB_TYPE=postgres`, `DB_SERVER=postgres`, `DB_NAME=atlas`, `DB_USER=atlas` and a long random
`DB_PASSWORD` (the container creates that database and user on its first start). Then:

```bash
docker compose --profile postgres up -d --build
docker compose exec atlas sh -c "printf '8\ny\n' | python main.py"           # the connection check
docker compose exec atlas python -m backend.db.copy_database --yes            # the tables from data/atlas.db, if it exists
```

Without an `atlas.db` to copy, step 4's update fills the tables. The database lives in the `pgdata` volume; no port is
published, so only the app reaches it. Every later `docker compose` command takes `--profile postgres` too.

## 4. Data

- No data yet: `docker compose exec atlas sh -c "printf '3\ny\n' | python main.py"` (roughly 30+ min the first time). It is finished at the `==== Update finished ... ====` line.
- Every week: schedule `deploy/update.sh` with cron (the line is in the script). Its log goes to `data/logs/`.

## 5. Backups

Schedule `deploy/backup.sh` nightly with cron: an online copy of the database (a `pg_dump` when the postgres service
runs) plus the volumes, uploads and raw files in one dated archive in `backups/` (the last 7 kept). **Copy `backups/` off the machine** (another server, a NAS or an
external drive, e.g. with `rsync`; cloud storage in Canada if one is used). Restore once to check it: stop Atlas, unpack an archive into `data/` (rename
`atlas_backup.db` to `atlas.db`; with PostgreSQL, `pg_restore` the `atlas_backup.dump` as the script's header shows),
start Atlas.

## 6. Updating the code

```bash
git pull
docker compose up -d --build     # rebuilds the image; data/ is untouched
```

After a change to how a source is cleaned (`rules_version`), run the update (step 4) once.

## 7. Notes

- Tests stay on development machines (`python -m pytest tests`); the image leaves them out.
- A front end on another address (e.g. Vercel) needs its address in `ATLAS_CORS_ORIGINS`; this setup serves the pages
  itself and needs nothing.
- Logs: `docker compose logs atlas`; restart: `docker compose restart atlas`.
