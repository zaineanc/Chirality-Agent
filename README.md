# Atlas by Chirality — setup and handover

Atlas is Chirality Research's internal tool for profiling Alberta (and Saskatchewan) oil & gas operators. It
downloads public regulatory data (Petrinex, AER, ECCC GHGRP, federal grants) into a local SQLite database, computes
each operator's metrics in Python, and has an LLM write a source-cited prospect report in **one request**. It also
exports the dataset: one row per operator or company, and each target's monthly series. You use it from a terminal
menu or a local web control panel.

This file covers setting Atlas up on your own machine from a fresh clone. For how it works, see:

| File | What it covers |
|---|---|
| [`atlas-agent-v1/README.md`](atlas-agent-v1/README.md) | Menu options, data sources, tables, summary columns, company database option |
| [`atlas-agent-v1/business_context/README.md`](atlas-agent-v1/business_context/README.md) | The company profile and the target operator list |
| [`atlas-agent-v1/reference/README.md`](atlas-agent-v1/reference/README.md) | The company-links review file (parents, subsidiaries, mergers) |
| [`CLAUDE.md`](CLAUDE.md) | Full project history: design decisions, measurements, roadmap; and the setup tasks an AI coding agent does for you |

### Using an AI coding agent (recommended)

If you use an AI coding agent, such as **Claude Code** in VS Code or a terminal, open this repository in it and ask
it to **read `CLAUDE.md` first** ("Read CLAUDE.md, then help me set up Atlas"). Claude Code reads it automatically.
`CLAUDE.md` holds the project's rules and history, and a list of setup tasks the agent does for you on a first build:
- checking the prerequisites;
- installing the packages;
- creating your `.env`;
- running the first data build;
- checking that everything works.

The agent asks you before anything that needs your input (your OpenRouter key) or takes a long time. During setup it
never runs a report, sends email or commits anything. The steps below are the same tasks, if you'd rather do them
by hand.

---

## 1. What you need

| | Version / note |
|---|---|
| OS | Developed and tested on **Windows 11**. macOS and Linux should work (all paths are built in Python), but haven't been tested. |
| Python | **3.11–3.13** (tested on 3.13). The pinned pandas and NumPy need 3.11 or newer. |
| Node.js + npm | Node 18 or newer (tested on Node 26, npm 11). Only needed for the web control panel. |
| Git | To clone the repository. |
| Disk | About **2.5 GB**: Python packages ~1.2 GB, frontend packages ~0.25 GB, data ~0.75 GB (the database ~620 MB). The first build also downloads ~1.5 GB it doesn't keep (the AER presentations). |
| Internet | Petrinex, AER, open.canada.ca, ECCC Data Mart and OpenRouter. Also Hugging Face, once, to download the embedding model (~90 MB). |
| Accounts | An **OpenRouter API key** for reports; the free tier allows 50 requests a day. Email needs nothing extra: the team's shared sender account (`SENDER_EMAIL`, `GMAIL_APP_PASSWORD`) is already filled in `.env.example`. |

## 2. What the repository does *not* contain

These are git-ignored on purpose. Get them as described before or after setup:

| Item | Why it's missing | How to get it |
|---|---|---|
| `atlas-agent-v1/.env` | Secrets (API key, email password) | Copy `.env.example` and fill it in (step 3.3) |
| `atlas-agent-v1/business_context/company_profile.md`, `target_operators.csv` | **Confidential** (our profile and prospect list) | Ask the project lead for the current files by a secure channel (not email to outside addresses). To try Atlas without them, copy the `_example_*` files. |
| `atlas-agent-v1/data/` | Generated: the database, raw downloads, logs, exports | Rebuilt by the first update (step 4), or copied from an existing install (section 7) |

## 3. Setup

Run everything from the project folder `atlas-agent-v1/`.

### 3.1 Clone

```bash
git clone <repository URL> Chirality-Agent
cd Chirality-Agent/atlas-agent-v1
```

### 3.2 Python environment and packages

```bash
python -m venv .venv
# Windows (PowerShell):   .venv\Scripts\Activate.ps1
# macOS / Linux:          source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
```

This takes about **13 minutes** the first time; PyTorch is most of it. Versions are pinned, so every machine
gets the same packages. `requirements-sqlserver.txt` is only needed for a company SQL Server or Azure SQL
database, which isn't used by default.

### 3.3 Settings

```bash
cp .env.example .env        # Windows PowerShell: Copy-Item .env.example .env
```

Edit `.env`:

| Setting | Needed for |
|---|---|
| `OPENROUTER_KEY` | Reports (the one LLM request). Updating data doesn't need it. |
| `LLM_MODEL` | Set to the model we use: `nvidia/nemotron-3-super-120b-a12b:free` |
| `SENDER_EMAIL`, `GMAIL_APP_PASSWORD`, `EMAIL_RECIPIENTS` | Only for emailing reports. The first two are the team's shared sender account, already filled in from `.env.example`; set `EMAIL_RECIPIENTS` to your own address(es) |
| `EMAIL_ALLOWED_DOMAINS=chiralityresearch.com` | Recommended: blocks sending reports outside the company |
| `ALERT_EMAIL` | Optional: where error reports go when a run has failures (error details only) |

Leave the database settings commented out to use the local SQLite file (section 8 covers using a company
database instead).

### 3.4 Business context

Put `company_profile.md` and `target_operators.csv` (from the project lead) in `business_context/`. Or, to try
Atlas first:

```bash
cp business_context/_example_company_profile.md business_context/company_profile.md
cp business_context/_example_target_operators.csv business_context/target_operators.csv
```

### 3.5 Frontend (for the web panel)

```bash
cd frontend && npm install && cd ..
```

This takes under a minute.

## 4. First data build

```bash
python main.py          # choose 3: Update data sources
```

This builds `data/` from nothing. It uses **no LLM requests** and is safe to stop and run again: everything
already stored is skipped.

| Step | First run | Later runs |
|---|---|---|
| Petrinex reference PDFs (~10,000 pages) → database | ~2 min | ~2 min |
| AER in-situ presentations (~130 PDFs, ~1.4 GB) → text cache → vector database | **~12 min** (download + embedding on CPU) | <1 min (new decks only) |
| Petrinex monthly volumes since 2022-01, Alberta (~8 MB a month) and Saskatchewan (~3 MB): per operator and per facility | ~10 min | ~1–2 min (only new months plus the last 12) |
| AER licences, releases, inactive wells | ~3 min | ~2 min |
| GHGRP, federal grants, Petrinex operator history, business associates and well infrastructure (Alberta and Saskatchewan) | ~3 min | ~1 min (skipped when unchanged) |
| Company groups and summary tables | <1 min | <1 min |
| **Total** | **about 30 min** | **about 5 min** |

When it finishes it prints `FAILED SOURCES: []`. If a source fails (e.g. a site is down), the others still load;
run option 3 again later.

The result is `data/metafor.db` (~620 MB, SQLite), `data/vector_db/` (~12 MB), `data/documents/` (~3 MB of
extracted text), `data/bronze/` (~110 MB of raw downloads) and `data/company_candidates.csv`.

## 5. Check that it works

Every menu option says what it will do and asks `Continue? [y/n]` first.

1. **`python main.py` → 6**: shows the database in use and that all its tables exist. Changes nothing.
   **→ 7** lists every table with its rows and last update.
2. **`python main.py` → 5**: exports the operator and company summaries (and the target-list cut) to
   `data/exports/`. Open one in Excel.
3. **Tests**: `python -m pytest tests` (about a minute). They never send email or call the LLM, and they check
   that `data/` is left untouched, so don't run them during an update.
   Expected results (measured on a fresh clone):
   - **Before step 4:** about 20 tests fail, because they check the real database. That's expected.
   - **After step 4 with the real target list:** all pass (122 as of 2026-10-05), 2 are skipped (they need a sample Petrinex file).
   - **After step 4 with only the example target list:** a few fail (7 when measured on 2026-10-01), because they
     assume the real list's size (30+ operators).
4. **A report** (uses 1 of the day's 50 LLM requests): `python main.py` → **4** for the first operator on the
   list, or use the web panel with email turned off.
5. **Web panel**: `python main.py` → **2** opens Atlas at `http://localhost:8000` (the first time, and after code changes, it builds the app first: about a minute). Option **11** is developer mode (live reload while editing, at `http://localhost:3000`). The backend starts on port 8000
   first; stop it with Ctrl+C. Pages:
   - **Control panel:** run updates and reports, and download exports.
   - **Report:** the latest report, with print or save as PDF.
   - **Data:** a target operator's monthly production as a chart (pick the operator, the province and what to plot:
     production in boe/d by product, oil, gas or water), with a table view.
   - **Data sources:** what each source covers.

## 6. Daily Usage

| Task | How |
|---|---|
| Refresh the data | Menu **3** (or **Update** in the web panel). Updates are manual. Weekly is plenty; Petrinex volumes are monthly. |
| A report on chosen operators | Web panel: pick the operator, choose recipients, run; read it on the **Report** page. Or menu 4 for the default (the list's first row). |
| Export the dataset | Menu **5**, or the panel's **Exports** card: operator and company summaries (all, or the target list) |
| Each target month by month | Menu 5 or the Exports card's **Monthly series**: per target, the monthly totals plus breakdowns by facility type and by area |
| Copy the monthly series to a company database | Menu **8** (or **9** to update first), with `EXPORT_DB_*` set in `.env` (see `.env.example`) |
| Change the prospect list | Edit `business_context/target_operators.csv` (see that folder's README; keep BA codes as text in Excel, e.g. `0045`) |
| Link a subsidiary or merged company | Mark its row `confirmed` in `reference/company_review.csv`, then run menu 3 |

Where things are written: everything Atlas generates goes in `atlas-agent-v1/data/` (database, `bronze/` raw
files, `vector_db/`, `exports/`, `logs/` with every report's raw answer). Nothing is written elsewhere.

## 7. Reproducibility: what a fresh build gives you

The database is **rebuilt entirely from public sources**, so anyone who clones the repository and runs step 4
gets a working, equivalent database. It isn't byte-for-byte identical to an existing install:

| | Fresh build | To keep it identical |
|---|---|---|
| Data | Today's snapshot of every source. Sources revise their data, so older figures may differ slightly, e.g. amended Petrinex volumes or AER's current lists. A fresh build tested on 2026-10-01 matched an existing install on every production, facility and GHGRP figure for all 612 operators; the only differences came from Petrinex's overnight well update. | Copy `data/` |
| Company groups and aliases | **Same**: they come from the committed `reference/company_review.csv` | — |
| `operator_id` numbers | **Assigned A–Z by name** over the operators present at the first build. The same today (612 of 612 matched in the test), but they drift as operators come and go | Copy `data/metafor.db`, which holds `operator_numbers` |
| Past reports and exports | Not included | Copy `data/logs/` and `data/exports/` |

`metafor.db` is a single portable SQLite file with no machine-specific paths inside, so copying `data/` to another
machine (any OS) works as is. Copy it while no update is running.

## 8. Database: local SQLite now, a company database later

**By default the data lives in a local SQLite file**, `atlas-agent-v1/data/metafor.db`. The first update (menu 3)
creates it automatically. There is nothing to install or configure, and it suits Atlas running on one machine.

**The same tables can live in a company database instead:** SQL Server (the kind managed in SSMS) or Azure SQL
Database. You switch with settings in `.env`; no code changes are needed.

1. Install the driver: `pip install -r requirements-sqlserver.txt` and
   [Microsoft ODBC Driver 18 for SQL Server](https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server).
2. IT creates an empty database, ideally with a UTF-8 collation, and a login for Atlas with `db_ddladmin`,
   `db_datareader` and `db_datawriter`. The exact SQL is in [`atlas-agent-v1/README.md`](atlas-agent-v1/README.md)
   ("Company database").
3. Add to `.env`: `DB_TYPE` (`sqlserver` or `azure_sql`), `DB_SERVER`, `DB_NAME` and `DB_AUTH`, the same sign-in
   choice as SSMS's Authentication list. Add `DB_USER` / `DB_PASSWORD` only if that sign-in needs them. Prefer a
   Microsoft Entra sign-in, so no password sits in the file. `.env.example` has filled-in examples.
4. Run **menu 6**. It checks the settings, driver, sign-in and permissions, and changes nothing.
5. Run **menu 3**. It creates the tables in the company database and fills them, as in a first build (section 4).

Good to know:
- **Only the tables move.** The vector database (`data/vector_db/`), raw downloads (`data/bronze/`), logs,
  exports, `business_context/` and `reference/` stay as files on the machine running Atlas.
- **The per-well and per-facility volumes** are Parquet files (`data/lake/`) with the local SQLite database, and
  tables in the company database once you switch. **Menu 13** copies the existing files into the company database
  (and checks them), so they don't need a fresh download.
- **Existing data isn't copied over.** The company database gets a fresh build, so `operator_id` numbers are
  renumbered unless the `operator_numbers` table is copied across. There's no copy tool yet.
- **To go back,** remove or comment out the `DB_` lines; Atlas uses the local file again.
- **Status: built and checked, never run against a real server.** The connection strings, the schema and
  today's data have been checked against SQL Server's rules, so the first real connection is the remaining test.
  Run menu 6, then menu 3, against an empty test database first.

## 9. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `python -m venv` fails at `ensurepip` | Seen when the folder sits under a Windows temp directory. Create the project somewhere else, e.g. under Documents. |
| First update seems stuck at "embedding" | It's embedding ~5,000 presentation slides on CPU (~9 min the first time); later runs embed only new decks. |
| "You are sending unauthenticated requests to the HF Hub" | Harmless: the embedding model downloads without a Hugging Face account. |
| Menu 2 says port 8000 is in use | Another copy of the backend is running; close it (or its terminal) first. |
| A source fails in an update | The previous data is kept and the other sources still load. The end-of-run summary lists each failure with an error code (`E101`, `E201`…) and what to do, and offers to email the report to `ALERT_EMAIL`. The codes are listed in [`atlas-agent-v1/README.md`](atlas-agent-v1/README.md) ("Failures and error codes"). |
| "Another Atlas action is running" | Atlas runs one update or report at a time, across the terminal and the web panel. Wait for it to finish. |
| The data status says "volumes are still in the database: menu 12 moves them" | The install was made before the volumes moved to Parquet files (2026-11-05). Stop Atlas, run **menu 12**; it copies and checks them, then asks before removing the old tables. Everything works meanwhile. |
| An update takes much longer than usual, mostly on one source, with the CPU idle | Usually a network where IPv6 connections don't answer: each request waits before falling back. Atlas connects over IPv4 for this reason; check `ATLAS_IPV6` isn't set to 1 in `.env`. |
| "database is locked" (`E301`) | Another program had the database open while Atlas wrote to it (e.g. a database viewer). Close it and try again. |
| A report says "rate limit" or shows no requests left | The free tier's 50 requests a day are used up. It resets at 00:00 UTC (6 PM Mountain in summer). |
| An operator shows no data in a report | Check its BA code in `target_operators.csv` (leading zeros lost in Excel are the usual cause). |

## 10. Handover notes

- **Rules that keep the numbers right:**
  - Python computes every number; the LLM only writes the report from the evidence it's given.
  - Every fact in a report is cited to its source.
  - Reports cover Alberta, plus Saskatchewan volumes, wells, acquisitions and GHGRP emissions. AER data (licences,
    releases, inactive wells) is Alberta's only.
- **Data terms: internal, non-commercial research only.** Petrinex is Crown copyright (non-commercial use); AER
  allows research use with attribution. Sharing reports or the dataset outside Chirality, or any commercial use,
  needs permission from the data owners first.
- **Never commit:** `.env`, `data/`, or the confidential `business_context/` files (`.gitignore` already
  excludes them).
- **Known limits:** listed in [`atlas-agent-v1/README.md`](atlas-agent-v1/README.md) ("Current limitations"). The
  open roadmap and every past decision are in [`CLAUDE.md`](CLAUDE.md).
- **Hosting it for the team** (sign-in, scheduled updates, backups) is planned but not built: Atlas runs on one
  machine as described here.
- **Shared email account:** reports are sent from the team's account in `.env.example`; error reports go to the
  developer (`ALERT_EMAIL`). Keep the repository private (the account's app password is in it).

## 11. Contacts

- Zaine
- Laura

## Contributors

- **Zaine Ancheta**, current contributor
