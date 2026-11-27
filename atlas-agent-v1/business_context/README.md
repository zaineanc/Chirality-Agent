# Business context

Tells the report's LLM who we are and which operators we care about, so it explains what the data means **for us**.

- Files: `.md`, `.txt`, `.csv`, `.xlsx` (every sheet). Skipped: this README and names starting with `_` or `.` (drafts,
  templates, or a file switched off).
- Re-read on every report: no restart needed.
- **Confidential:** everything here except this README and the `_example_*` files is git-ignored. Never commit them or
  copy target names into committed files.

## Files

| File | What it does |
|---|---|
| `company_profile.md` | Joined into the report's instructions: who we are, what we offer, ideal customer, buying signals, existing relationships. Shapes **Relevance to our business**; never a source for facts |
| `target_operators.csv` | The target list: `operator_name`, `ba_code` (optional; keep as text so `0045` keeps its zeros), `notes`. Decides who a report covers (the first row, or the operator picked in the app) and the operators shown across the app |
| `demo_accounts.json` | The mock sign-in's accounts (it names a target operator); example `_example_demo_accounts.json` |

To try Atlas without the real files, copy the `_example_*` files to their real names.

## Tips

- **Use the operator's Petrinex name** when ours differs (a subsidiary often reports under its own name). If a report
  finds no volumes, look the name up in the BA list or set `ba_code`.
- **Notes are sent with that operator's data**: keep them short, dated and marked "unverified" when unconfirmed (the
  LLM may repeat them as fact).
- **Write buying signals the data can show** (water / oil ratio rising, steam injected, deals, falling volumes,
  suspended facilities). Signals it can't show go under **Data gaps**, which is still useful.
- **Keep it short** (~2,000 tokens in all): everything here goes in every report's prompt. Summarize spreadsheets before
  adding them.
- After a report that misreads us, the fix is usually in `company_profile.md`.
