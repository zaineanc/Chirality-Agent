# Deploying Atlas with Docker

One Linux server runs two containers: **Atlas** (the FastAPI backend serving the built React pages and the API, as menu
2 does) and **Caddy** in front of it for HTTPS. All data stays on the server's disk in `data/`; nothing confidential is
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

- Linux (Ubuntu 24.04), **8 GB RAM**, a **50 GB** data disk, in a Canadian region (e.g. an Azure VM in Canada Central).
- Docker Engine with the compose plugin (Docker's own install guide for Ubuntu).
- A domain name pointing at the server, and ports **80** and **443** open (Caddy needs both for the certificate).
  Everything else closed; SSH from known addresses only.

## 2. The files

```bash
git clone <the repo> /srv/atlas
cd /srv/atlas/atlas-agent-v1
cp .env.example .env            # then fill it in: OPENROUTER_KEY, LLM_MODEL, EMAIL_*, and the web block at its end
```

- `.env`: set `ATLAS_DOMAIN`, `ATLAS_USER` and `ATLAS_PASSWORD_HASH` (make the hash with
  `docker run --rm caddy:2-alpine caddy hash-password --plaintext 'the-password'`, keep it in single quotes).
- `business_context/`: copy `company_profile.md`, `target_operators.csv` and `demo_accounts.json` from the project lead
  by a secure channel (never into the repo).
- `data/`: either copy the current folder from the machine Atlas runs on now (~3.5 GB; stop Atlas there first), or
  build it on the server in step 4.
- Put `data/` on the data disk (mount the disk at `/srv/atlas/atlas-agent-v1/data`, or link it there), and let the
  container's user (uid 1000) write it: `sudo chown -R 1000:1000 data`.
- Make the scripts runnable: `chmod +x deploy/*.sh`.

## 3. Start

```bash
docker compose up -d --build     # first build ~10-15 min (PyTorch, the React build)
docker compose logs -f atlas     # the first start warms the map cache: a few minutes
```

Open `https://<ATLAS_DOMAIN>`: the browser asks for the site password, then Atlas's front page.

## 4. Data

- No data yet: `docker compose exec atlas sh -c "printf '3\ny\n' | python main.py"` (roughly 30+ min the first time, no
  LLM requests). It is finished at the `==== Update finished ... ====` line.
- Every week: schedule `deploy/update.sh` with cron (the line is in the script). Its log goes to `data/logs/`.

## 5. Backups

Schedule `deploy/backup.sh` nightly with cron: an online copy of the database plus the volumes, uploads and raw files
in one dated archive in `backups/` (the last 7 kept). **Copy `backups/` off the server** (e.g. `azcopy sync` to Azure
Blob Storage in Canada East). Restore once to check it: stop Atlas, unpack an archive into `data/` (rename
`metafor_backup.db` to `metafor.db`), start Atlas.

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
- The embedding model downloads on first use into `data/cache/huggingface` (kept across image rebuilds).
- Logs: `docker compose logs atlas`; restart: `docker compose restart atlas`.
