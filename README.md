# Atlas by Chirality

Chirality Research's internal tool for Western Canadian oil and gas operators. It loads public regulator data
(Petrinex, AER, BC Energy Regulator, Saskatchewan, federal) into a local database and shows it as a map, operator
pages, benchmarks, transfers, incidents, shared operator files and source-cited reports (one LLM request each).

This file sets Atlas up from a fresh clone. More detail:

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
- About **3 GB** free disk; the first build also downloads ~1.5 GB it doesn't keep.
- Not under a temp folder (`python -m venv` fails there on Windows).
- An **OpenRouter API key** for reports (free tier: 50 requests a day). Email uses the team sender already in
  `.env.example`.

Not in the repo (git-ignored): `atlas-agent-v1/.env` (secrets), `business_context/company_profile.md` and
`target_operators.csv` (**confidential**: get them from the project lead by a secure channel, or copy the `_example_*`
files to try Atlas), and `data/` (built by the first update).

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
printf '3\ny\n' | python main.py     # ~30 min, no LLM requests; safe to stop and rerun
```

It ends with any failures by error code (see the project README); a failed source retries on the next update.

## 5. Check and use

- `python -m pytest tests`: all pass and 2 skip with the real target list (a few fail with only the example list).
  Never run tests during an update.
- `python main.py` → **2** opens Atlas at http://localhost:8000 (**11** = developer mode on :3000).
- Menu **4** writes a report (1 of the day's 50 requests); **5** exports the dataset; **7** lists the tables.
- Updates are manual: menu **3** (or **10** for failed / unchecked sources only). Petrinex is monthly; weekly is plenty.

## 6. Troubleshooting

| Symptom | Fix |
|---|---|
| `python -m venv` fails at `ensurepip` | Move the clone out of the temp folder (e.g. under Documents). |
| First update sits at "embedding" | Embedding the AER decks on CPU (~10 min the first time only). |
| "unauthenticated requests to the HF Hub" | Harmless: the embedding model downloads without an account. |
| Port 8000 in use | Another Atlas is running; stop it first. |
| A source fails | The others still load and the old data is kept; the code (`E101`…) says what to do. |
| "Another Atlas action is running" | One update or report at a time; wait for it. |
| "volumes are still in the database: menu 12 moves them" | Stop Atlas, run menu **12**. |
| An update is slow on one source with the CPU idle | IPv6 not answering: make sure `ATLAS_IPV6` isn't 1. |
| "database is locked" (`E301`) | Close the other program that has the database open. |
| "rate limit" / no requests left | 50 a day; resets 00:00 UTC (6 PM MDT / 5 PM MST). |
| The app shows old pages or old behaviour after an update to the code | Restart menu 2, then reload the tab. |

## 7. Rules for handover

- **Python computes every number; the LLM only writes from cited evidence.**
- **Data terms:** internal research use. Petrinex: non-commercial with acknowledgement. AER and BCER: internal, credited;
  sharing outside Chirality needs their (the Province's) permission. Details in the project README.
- **Never commit** `.env`, `data/` or the confidential `business_context/` files. Keep the repo private (the shared
  sender's app password is in `.env.example`).
- Runs on one machine; hosting needs real sign-in first (not built).

Contacts: Zaine, Laura. Current contributor: **Zaine Ancheta**.
