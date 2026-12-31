# Deploying Atlas

One Linux machine (the laptop now, a company server later) runs Atlas; all data stays on its disk in `data/`, and
nothing confidential is in the image. **The way in is Tailscale**: a private network of the team's own devices. Atlas
listens on the machine itself only (`127.0.0.1:8000`), and `tailscale serve` shares it over HTTPS with the people
invited to the tailnet, wherever they are, with no open ports and no router setup.

```
Teammate's laptop / phone ──Tailscale (encrypted, invited devices only)──► the Atlas machine
                                                                            tailscale serve ──► 127.0.0.1:8000 Atlas
                                                                                                 ├─ data/
                                                                                                 └─ business_context/ (read-only)
```

**Who may use it:** Atlas's own sign-in is a demo picker, not security: the tailnet is the gate, so invite only people
allowed to see the data. AER and BCER data is licensed for internal use: no one outside Chirality until the AER and
the Province of BC give permission and real sign-in exists. Only then, a public address (Caddy, the
`public` profile, section 8).

## 1. The machine

- Linux (e.g. Ubuntu 24.04) with **8 GB RAM** and **50 GB** free for `data/`; disk encryption on (a laptop can be lost).
  It must be awake for others to reach Atlas: turn off sleep on lid close while it serves.
- Either Docker Engine with the compose plugin (2.20 or newer), or no Docker at all: Atlas from the terminal menu
  (`python main.py`, option 1) also listens on `127.0.0.1:8000`, and section 3 works the same.
- Tailscale (its install script for Linux, from tailscale.com/download).

## 2. The files

```bash
git clone <the repo> /srv/atlas
cd /srv/atlas/atlas-agent-v2
cp .env.example .env            # then fill it in: the email lines (error reports); nothing else is needed
```

- `business_context/`: copy `target_operators.csv` and `demo_accounts.json` from the project lead
  by a secure channel (never into the repo).
- `data/`: either copy the current folder from the machine Atlas runs on now (~3.5 GB; stop Atlas there first), or
  build it in step 5.
- With Docker, let the container's user (uid 1000) write `data/`: `sudo chown -R 1000:1000 data`.
- Make the scripts runnable: `chmod +x deploy/*.sh`.

## 3. Reach it from anywhere (Tailscale)

Once, in the Tailscale admin console (console.tailscale.com): **DNS** → MagicDNS on, then **HTTPS Certificates** →
Enable HTTPS. The machine's name goes into a public certificate log: name it something plain (`atlas`), never a
client's or person's name.

```bash
sudo tailscale up                                      # sign in; the machine joins the tailnet
sudo tailscale set --hostname=atlas                    # the plain name (or rename it in the console)
tailscale serve --bg http://127.0.0.1:8000             # HTTPS for the tailnet; stays on across reboots
tailscale serve status                                 # shows the address: https://atlas.<tailnet>.ts.net
```

Teammates: invite them from the console (**Users** → Invite), they install Tailscale on their laptop or phone and sign
in, then open `https://atlas.<tailnet>.ts.net`. Stop sharing: `tailscale serve --https=443 off`. Never
`tailscale funnel`: that publishes to the whole internet.

## 4. Start

```bash
docker compose up -d --build     # first build a few minutes (Python packages, the React build)
docker compose logs -f atlas     # the first start warms the map cache: a few minutes
```

Without Docker: `python main.py`, option 1 (setup in the root README).

### Sign-in

Docker turns on Atlas's own sign-in (`ATLAS_SIGN_IN=passwords`): each person has an email, a password (12+
characters, stored only as a scrypt hash) and an end date, kept in `data/users.json` (never commit or share it).
Until someone signs in only the front page loads; past their end date they are told whom to contact
(`ATLAS_CONTACT_EMAIL`). A browser stays signed in for 7 days; five wrong passwords for one email lock it for 15
minutes. Manage people on the machine (the password is asked for, never typed on the command line):

```bash
docker compose exec atlas python -m backend.app.users add jane@example.com "Jane Doe" --org "Chirality Research" --role admin --until 2027-06-30
docker compose exec atlas python -m backend.app.users list
docker compose exec atlas python -m backend.app.users extend jane@example.com 2027-12-31
docker compose exec atlas python -m backend.app.users password jane@example.com   # signs out their open browsers
docker compose exec atlas python -m backend.app.users revoke jane@example.com
```

Roles: `admin` (runs updates), `intermediary`, `reviewer`, `member` (add `--operator "<target operator>"` for a
member's own operator on Benchmarks). Add the first admin before inviting anyone. Without Docker:
`PYTHONPATH=. python -m backend.app.users ...` and `ATLAS_SIGN_IN=passwords` in `.env`.

### With PostgreSQL (optional)

The tables in a `postgres` container instead of `data/atlas.db`; the volumes stay in `data/lake`. Needs Docker Compose
2.20 or newer. In `.env`: `DB_TYPE=postgres`, `DB_SERVER=postgres`, `DB_NAME=atlas`, `DB_USER=atlas` and a long random
`DB_PASSWORD` (the container creates that database and user on its first start). Then:

```bash
docker compose --profile postgres up -d --build
docker compose exec atlas sh -c "printf '8\ny\n' | python main.py"           # the connection check
docker compose exec atlas python -m backend.db.copy_database --yes            # the tables from data/atlas.db, if it exists
```

Without an `atlas.db` to copy, step 5's update fills the tables. The database lives in the `pgdata` volume; no port is
published, so only the app reaches it. Every later `docker compose` command takes `--profile postgres` too.

## 5. Data

- No data yet: `docker compose exec atlas sh -c "printf '3\ny\n' | python main.py"` (roughly 30+ min the first time). It is finished at the `==== Update finished ... ====` line.
- Every week: schedule `deploy/update.sh` with cron (the line is in the script). Its log goes to `data/logs/`.

## 6. Backups

Schedule `deploy/backup.sh` nightly with cron: an online copy of the database (a `pg_dump` when the postgres service
runs) plus the volumes, uploads and raw files in one dated archive in `backups/` (the last 7 kept). **Copy `backups/` off the machine** (another server, a NAS or an
external drive, e.g. with `rsync`; cloud storage in Canada if one is used). Restore once to check it: stop Atlas, unpack an archive into `data/` (rename
`atlas_backup.db` to `atlas.db`; with PostgreSQL, `pg_restore` the `atlas_backup.dump` as the script's header shows),
start Atlas.

## 7. Updating the code

```bash
git pull
docker compose up -d --build     # rebuilds the image; data/ is untouched
```

After a change to how a source is cleaned (`rules_version`), run the update (step 5) once.

## 8. A public address (later)

Only with the AER's and BC's permission. Caddy in front of Atlas: HTTPS from Let's Encrypt for a domain pointing at
the machine (ports **80** and **443** open to the internet, everything else closed) and, for now, a second password
on the whole site in front of Atlas's own sign-in. In `.env`: `ATLAS_DOMAIN`, `ATLAS_USER` and `ATLAS_PASSWORD_HASH` (make the hash with
`docker run --rm caddy:2-alpine caddy hash-password --plaintext 'the-password'`, keep it in single quotes). Then
`docker compose --profile public up -d --build`.

## 9. Notes

- Tests stay on development machines (`python -m pytest tests`); the image leaves them out.
- A front end on another address (e.g. Vercel) needs its address in `ATLAS_CORS_ORIGINS`; this setup serves the pages
  itself and needs nothing.
- Logs: `docker compose logs atlas`; restart: `docker compose restart atlas`.
