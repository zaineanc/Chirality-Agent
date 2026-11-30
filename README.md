# Atlas by Chirality

Chirality Research's internal tool for Western Canadian oil and gas operators. It loads public regulator data
(Petrinex, AER, BC Energy Regulator, Saskatchewan, federal) into a local database and shows it as a map, operator
pages, benchmarks, frac jobs and chemicals, transfers, incidents, land sales, shared operator files, ready-made
exports and source-cited reports (one LLM request each).

This file sets Atlas up from a fresh clone and hands it over. More detail:

| File | Covers |
|---|---|
| [`atlas-agent-v1/README.md`](atlas-agent-v1/README.md) | Menu, pages, data, error codes, storage, tests, code style |
| [`atlas-agent-v1/backend/pipeline/README.md`](atlas-agent-v1/backend/pipeline/README.md) | What an update does, step by step |
| [`atlas-agent-v1/business_context/README.md`](atlas-agent-v1/business_context/README.md) | Company profile and target list |
| [`atlas-agent-v1/reference/README.md`](atlas-agent-v1/reference/README.md) | The company-links review file |
| [`CLAUDE.md`](CLAUDE.md) | Rules, current state and recent changes; full history in `docs/history.md` |

**With an AI coding agent** (e.g. Claude Code): open the repo and ask it to read `CLAUDE.md` and set Atlas up. It runs
the steps below, asks for your OpenRouter key, and never runs a report, sends email or commits during setup.

## 1. Prerequisites

- Windows 11 (macOS / Linux untested), **Python 3.11–3.13**, **Node 18+** with npm, git.
- About **5 GB** free disk: `data/` grows to ~3.5 GB (database ~1.3 GB, raw downloads ~1.2 GB, map cache ~0.6 GB),
  and the first build also downloads ~1.5 GB of Petrinex files it doesn't keep.
- Not under a temp folder (`python -m venv` fails there on Windows).
- An **OpenRouter API key** for reports (free tier: 50 requests a day). Email uses the team sender already in
  `.env.example`.

Not in the repo (git-ignored): `atlas-agent-v1/.env` (secrets), `business_context/company_profile.md`,
`target_operators.csv` and `demo_accounts.json` (**confidential**: get them from the project lead by a secure channel,
or copy the `_example_*` files to try Atlas), and `data/` (built by the first update).

## 2. Install

From `atlas-agent-v1/`:

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1                         # macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt   # ~13 min, mostly PyTorch
cd frontend && npm install && cd ..                # under a minute
```

Add `requirements-sqlserver.txt` only for a company SQL Server / Azure SQL database.

## 3. Settings

```bash
cp .env.example .env        # never overwrite an existing .env
```

| Setting | Value |
|---|---|
| `OPENROUTER_KEY` | Your key (reports only) |
| `LLM_MODEL` | `minimax/minimax-m3.1-flash:free` |
| `EMAIL_RECIPIENTS` | Your address(es) |
| `EMAIL_ALLOWED_DOMAINS` | Uncomment: `chiralityresearch.com` |

Keep the sender and `ALERT_EMAIL` lines as given; leave the database lines commented (local SQLite).

## 4. First data build

```bash
printf '6\ny\n' | python main.py     # shows the local SQLite file; changes nothing
printf '3\ny\n' | python main.py     # roughly 30+ min the first time, no LLM requests; safe to stop and rerun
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

- `python -m pytest tests`: all pass and 2 skip with the real target list (a few fail with only the example list;
  `test_data_status_staleness` fails when the data is weeks old). Never run tests during an update.
- `python main.py` → **2** opens Atlas at http://localhost:8000 (**11** = developer mode on :3000).
- Menu **4** writes a report (1 of the day's 50 requests); **5** builds the Exports page's files; **7** lists the tables.
- Updates are manual: menu **3**, or **10** for failed / never-checked sources only. Petrinex and the AER's frac file
  are monthly, BCER every few weeks: weekly is plenty.
- After pulling new code that changes how a source is cleaned (its `rules_version`), run menu **3** (menu 10 skips
  sources that already loaded), then restart menu **2** and reload the tab.

## 6. Troubleshooting

| Symptom | Fix |
|---|---|
| `python -m venv` fails at `ensurepip` | Move the clone out of the temp folder (e.g. under Documents). |
| First update sits at "embedding" | Embedding the AER decks on CPU (~10 min the first time only). |
| "unauthenticated requests to the HF Hub" | Harmless: the embedding model downloads without an account. |
| Port 8000 in use | Another Atlas is running; stop it first. |
| A source fails (`FAILED [E1xx]`) | The others still load and the old data is kept; the code says what to do. |
| "Another Atlas action is running" | One update or report at a time; wait for it. |
| "volumes are still in the database: menu 12 moves them" | Stop Atlas, run menu **12**. |
| An update is slow on one source with the CPU idle | IPv6 not answering: make sure `ATLAS_IPV6` isn't 1. |
| "database is locked" (`E301`) | Close the other program that has the database open. |
| "map cache not saved" during an update | Atlas was running and holds the file; the map rebuilds it on its next start. |
| "rate limit" / no requests left | 50 a day; resets 00:00 UTC (6 PM MDT / 5 PM MST). |
| A new tab, view or column is missing after pulling code | Run menu **3** if the data changed, restart menu **2**, reload the tab. |
| The AER well licence list times out (HTTP 504) | Known AER-side problem; the rest loads. See CLAUDE.md "Open items". |

## 7. Handover

**Where things stand (2026-11-30).**
- **Built and working:**
  - the map with layers, filters, Compare and well details (production, drilling, casing, frac chemicals, 3D);
  - Operators pages (production, areas, water, flaring, activity, fracs);
  - BC Benchmarks, Transfers, Incidents, land sales;
  - the Exports page (monthly, registers, completions, land);
  - one-request operator reports.
- **Mock, not production:**
  - sign-in (demo accounts, no security);
  - the Shared page's uploads and review (files on local disk).
- **Waiting on decisions:**
  - permission from the AER and the Province of BC to show their data outside Chirality;
  - real sign-in and hosting;
  - the Montney JIP's data dictionary and file types.
- Every change and decision is in `CLAUDE.md` ("Recent changes", "Open items") and `docs/history.md`.

**Rules.**
- **Python computes every number; the LLM only writes from cited evidence.** Data updates use no LLM.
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
