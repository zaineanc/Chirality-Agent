# Business context

Chirality's confidential files that shape what Atlas shows: which operators we follow, and the mock sign-in's accounts.

- **Confidential:** everything here except this README and the `_example_*` files is git-ignored. Never commit them or
  copy target names into committed files.

## Files

| File | What it does |
|---|---|
| `target_operators.csv` | The target list: `operator_name`, `ba_code` (optional; keep as text so `0045` keeps its zeros), `notes`. The operators shown across the app (Operators, Benchmarks, the map's picker), the target-list exports and the monthly series |
| `demo_accounts.json` | The mock sign-in's accounts (it names a target operator); example `_example_demo_accounts.json` |

`company_profile.md` was read only by the LLM report (removed 2026-11-30); Atlas no longer uses it.

To try Atlas without the real files, copy the `_example_*` files to their real names.

## Tips

- **Use the operator's Petrinex name** when ours differs (a subsidiary often reports under its own name). If an
  operator shows no volumes, look the name up in the BA list or set `ba_code`.
