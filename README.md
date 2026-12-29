# Atlas by Chirality

Chirality Research's internal tool for Western Canadian oil and gas operators. It loads public regulator data
(Petrinex, AER, BC Energy Regulator, Saskatchewan, federal) into a local database and shows it as a map, operator
pages (with quarters and a production outlook), industry views (Snapshot, Areas, Facilities, Well Rankings, Land
Sales), BC benchmarks, frac jobs and chemicals, transfers, incidents, shared operator files and ready-made exports. Its data-sharing platform is planned to move to a non-profit organization of Montney operators (see
[7. Handover](#7-handover)).

This file sets Atlas up from a fresh clone and hands it over. More detail:

| File | Covers |
|---|---|
| [`atlas-agent-v2/README.md`](atlas-agent-v2/README.md) | Menu, pages, data, error codes, storage, tests, code style |
| [`atlas-agent-v2/backend/README.md`](atlas-agent-v2/backend/README.md) | The backend's parts and how they depend on each other; each part has its own README ([core](atlas-agent-v2/backend/core/README.md), [db](atlas-agent-v2/backend/db/README.md), [app](atlas-agent-v2/backend/app/README.md), [sharing](atlas-agent-v2/backend/sharing/README.md)) |
| [`atlas-agent-v2/backend/pipeline/README.md`](atlas-agent-v2/backend/pipeline/README.md) | What an update does, step by step |
| [`atlas-agent-v2/frontend/README.md`](atlas-agent-v2/frontend/README.md) | The web app's folders, adding a page, styling rules ([components](atlas-agent-v2/frontend/src/components/README.md)) |
| [`atlas-agent-v2/tests/README.md`](atlas-agent-v2/tests/README.md) | What each test file covers and how to write a safe test |
| [`atlas-agent-v2/business_context/README.md`](atlas-agent-v2/business_context/README.md) | Company profile and target list |
| [`atlas-agent-v2/reference/README.md`](atlas-agent-v2/reference/README.md) | The company-links review file |
| [`atlas-agent-v2/deploy/README.md`](atlas-agent-v2/deploy/README.md) | Running Atlas for the team: Docker, Tailscale for access from anywhere |
| [`docs/diagram.md`](docs/diagram.md) | The data flow as a diagram |
| [`docs/README.md`](docs/README.md) | The project's record: history, briefs, research, plans (mostly kept out of git) |

**With an AI coding agent** (e.g. Claude Code): ask it to follow sections 1–5 below. It should never send email,
commit or change data sources during setup. (Agent instructions and working notes are kept out of git.)

## 1. Prerequisites

- Windows 11 (macOS / Linux untested), **Python 3.11–3.13**, **Node 18+** with npm, git.
- About **5 GB** free disk: `data/` grows to ~3.5 GB (database ~1.3 GB, raw downloads ~1.2 GB, map cache ~0.6 GB),
  and the first build also downloads ~1.5 GB of Petrinex files it doesn't keep.
- Not under a temp folder (`python -m venv` fails there on Windows).
- Email (error reports only) uses the team sender already in `.env.example`.

Not in the repo (git-ignored): `atlas-agent-v2/.env` (secrets), `business_context/target_operators.csv` and
`demo_accounts.json` (**confidential**: get them from the project lead by a secure channel,
or copy the `_example_*` files to try Atlas), and `data/` (built by the first update).

## 2. Install

From `atlas-agent-v2/`:

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1                         # macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt   # a few minutes
cd frontend && npm install && cd ..                # under a minute
```

Add `requirements-sqlserver.txt` only for a company SQL Server / Azure SQL database.

## 3. Settings

```bash
cp .env.example .env        # never overwrite an existing .env
```

Keep the sender and `ALERT_EMAIL` lines as given (the error report goes there); leave the database lines commented
(local SQLite). Nothing else is needed to run Atlas locally; the web block at the end is for a later public address
(`atlas-agent-v2/deploy/README.md`).

## 4. First data build

```bash
printf '8\ny\n' | python main.py     # shows the local SQLite file; changes nothing
printf '3\ny\n' | python main.py     # roughly 30+ min the first time; safe to stop and rerun
```

The update downloads the regulators' published files (no scraping, no logins) and prints its progress as it goes
(the shape of the log; counts and times vary):

```
Update started <date time>, N steps
   1. ...                                   (the plan, every step numbered)
[3/N] AER datasets: started
[aer] 2/n <dataset>: finished, unchanged (<rows> rows)
[3/N] AER datasets: finished in m:ss (m:ss so far)
...
==== Update finished at HH:MM after m:ss: N of N steps finished, 0 with failures ====
No failures: every source loaded or was unchanged.
```

It is finished when the `==== Update finished ... ====` line appears. A step or source that failed says
`finished WITH FAILURES (...)` or `FAILED [E1xx]`; the codes and what to do are listed at the end of the run and in the
project README. A failed source keeps its previous data and is retried on the next update.

## 5. Check and use

- `python -m pytest tests`: all pass and 2 skip with the real target list (a few fail with only the example list).
  Menu **10** checks the real data (stored months, company codes, summary totals). Never run tests during an update.
- GitHub Actions (`.github/workflows/ci.yml`) runs the tests, the frontend build and (on `main`) the Docker build on
  every push and pull request, with made-up data only.
- `python main.py` → **1** opens Atlas at http://localhost:8000 (**2** = developer mode on :3000).
- Menu **5** builds the Exports page's files; **9** lists the tables.
- Once, for operator logos: `python -m backend.app.pages.logos` (fetches each listed company's site icon into
  `data/logos/`; without it names show initials).
- Updates are manual: menu **3**, or **4** for failed / never-checked sources only. Petrinex and the AER's frac file
  are monthly, BCER every few weeks: weekly is plenty.
- After pulling new code that changes how a source is cleaned (its `rules_version`), run menu **3** (menu 4 skips
  sources that already loaded), then restart menu **1** and reload the tab.

## 6. Troubleshooting

| Symptom | Fix |
|---|---|
| `python -m venv` fails at `ensurepip` | Move the clone out of the temp folder (e.g. under Documents). |
| Port 8000 in use | Another Atlas is running; stop it first. |
| A source fails (`FAILED [E1xx]`) | The others still load and the old data is kept; the code says what to do. |
| "Another Atlas action is running" | One update at a time; wait for it. |
| An update is slow on one source with the CPU idle | IPv6 not answering: make sure `ATLAS_IPV6` isn't 1. |
| "database is locked" (`E301`) | Close the other program that has the database open. |
| "map cache not saved" during an update | Atlas was running and holds the file; the map rebuilds it on its next start. |
| A new tab, view or column is missing after pulling code | Run menu **3** if the data changed, restart menu **1**, reload the tab. |

## 7. Handover

**Where things stand (2026-12-09).**
- **Built and working:**
  - the map with layers, filters, Compare and well details (production, drilling, casing, frac chemicals, 3D);
  - Operators pages (summary, production, quarters, outlook, areas, water, flaring, activity, fracs);
  - industry views: Snapshot, Areas, Facilities, Well Rankings, Land Sales;
  - BC Benchmarks (with a saved dashboard per account), Transfers, Compare (operators side by side), Incidents;
  - a listed company's ticker after its name across the app (public = the company itself is listed; reviewed rows in
    `reference/public_companies.csv`);
  - the Exports page (monthly, registers, linked completions data, completions, land), the large files also as
    Parquet;
  - data contracts for shared tables (Open Data Contract Standard YAML) and a dead-letter queue for rows that are
    dropped or fail a check;
  - the front page, a sidebar with Ctrl K search and pinned operators, dark and light themes.
- **Mock, not production:**
  - sign-in (demo accounts, no security);
  - the Shared page's uploads and review (files on local disk).
- **Waiting on decisions:**
  - permission from the AER and the Province of BC to show their data outside Chirality;
  - real sign-in and hosting;
  - the Montney JIP's data dictionary and file types.
- The change log and agent notes are kept on the project lead's machine, out of git.

**Planned transfer to a non-profit (decided 2026-12-02).** Atlas's data-sharing platform is planned to move to a
non-profit organization that unites Montney operators. The non-profit, not Chirality, will hold operators' data and act
as its neutral administrator, so operators can trust that no company gains an advantage from what they share. Not
started; what it means for the code:
- **Chirality's own parts stay with Chirality:** the target-operator list, `business_context/`, operator reports and
  their emails, and the guided demo built around a target operator. The non-profit gets the platform: the map, operator
  data, the industry views, Benchmarks, Transfers, Incidents, Exports and data sharing. Operator logos are trademarks
  fetched for internal use; the non-profit decides its own use of them.
- **Organizations become members:** the non-profit's member operators (name, operator codes, users and roles) replace
  Chirality's target list wherever Atlas asks which operator an account belongs to.
- **Licences don't transfer:** the non-profit needs its own permission from the AER and the Province of BC, and its own
  agreement with each operator on how their data is used, kept and removed.
- **A clean handover:** a decision on code ownership and licence; a fresh repository or scrubbed history (it holds the
  shared sender's app password); hosting, accounts and secrets in the non-profit's own name.
- **Chirality's role afterwards:** if it keeps contributing, it does not see operators' raw submissions; reviewing them
  is the non-profit's administrator's job.

**Rules.**
- **Python computes every number** from exact database queries. (The LLM report was removed on 2026-11-30.)
- **Data terms:** internal research use. Petrinex: non-commercial with acknowledgement. AER, BCER and BC land sales:
  internal, credited; sharing outside Chirality needs the AER's or the Province's permission. fracfocus.ca is never
  copied (its terms forbid it); the regulators' own frac files are used instead. Details in the project README.
- **Never commit** `.env`, `data/` or the confidential `business_context/` files. Keep the repo private (the shared
  sender's app password is in `.env.example`).
- **Tests and checks never touch the real database:** tests use temp databases, browser checks a copy of the database on
  ports 3001 / 8001.
- Runs on one machine; hosting needs real sign-in first (not built).

**Upkeep.**
- Run menu 3 weekly and read the end of its log.
- A regulator changing a file's layout shows up as `FAILED` with the old data kept; the source's module in
  `backend/pipeline/step1_sources/` needs a fix.
- Rough guide (an estimate): about a day a month.

Contacts: Zaine, Laura. Current contributor: **Zaine Ancheta**.
