# backend/core/

## Purpose
The small shared pieces every other part of the backend uses. Nothing here imports pandas or the database at import
time, so the web server and the menu start fast and any module can depend on `core`.

## Structure
| File | What it does |
|---|---|
| `config.py` | Every setting in one place: secrets and per-machine choices from `atlas-agent-v2/.env`, the rest fixed here (paths, folders). |
| `provinces.py` | The provinces Atlas covers, code → name, in display order. A new province is one line here. |
| `months.py` | "YYYY-MM" arithmetic, the form every volume table uses. |
| `metrics.py` | The volume metrics and conversion factors (boe = (oil + condensate) m³ × 6.2898 + gas 10³m³ × 35.3147 ÷ 6), defined once. |
| `geo.py` | Survey-location text and coordinates for the map. |
| `alerts.py` | Error codes (E1xx downloads, E2xx checks and file formats, E3xx database and disk, E4xx settings, E6xx email, E7xx no data yet, E900 unexpected) and the error report emailed to `ALERT_EMAIL`. |
| `progress.py` | The terminal progress line for updates, downloads and exports. |
| `run_lock.py` | One Atlas action at a time across the menu and the web panel (`data/atlas.lock`), so the database never has two writers. |
| `targets.py` | Reads the target list (`business_context/target_operators.csv` or `.xlsx`). |
| `public_companies.py` | Whether a company group is public or private (from `reference/public_companies.csv`). |
| `network.py` | Forces IPv4 (some servers never answer over IPv6 on the office network); `ATLAS_IPV6=1` turns it off. |

## Maintenance
- Keep imports light: if a function needs pandas, import it inside that function.
- A new setting goes in `config.py` (and in `.env.example` if it is per machine); never read `os.environ` elsewhere.
- A new error code goes in `alerts.py` with its meaning and what to do; the README's error table lists them.
- Metrics and factors live only in `metrics.py`: pages and summaries import them rather than repeating numbers.
