# backend/sharing/

## Purpose
The data-sharing parts that go to the non-profit with the Montney joint industry project: what a shared file must look
like, how it is checked, and who may see and review what. Kept separate so it can be handed over on its own.

## Structure
| Path | What it does |
|---|---|
| `contracts.py` | Reads the data contracts: for each kind of table an operator shares, its columns, units, identifiers and allowed values. |
| `odcs/` | The contracts themselves, one YAML file per table in the Open Data Contract Standard v3.2.0 (`<table>.odcs.yaml`). |
| `validate.py` | Checks a shared file against its contract: file-level problems reject the file, row-level problems reject the row (kept in the dead-letter queue with the reason). |
| `roles.py` | Who may see and review what: admin, intermediary, reviewer, member. |

## Maintenance
- **Never import** business-context or target-list code here (`core/targets.py`, `business_context/`): the handover
  rule. Today it uses only the standard library and PyYAML.
- A new kind of shared table = a new `odcs/<table>.odcs.yaml`; `tests/test_contracts.py` checks files against them.
- Roles are enforced by the routes (`app/routes/sharing.py`, `dead_letters.py`); real sign-in will replace the mock
  accounts, not these rules.
- Private uploads must only ever feed anonymous aggregates (≥5 wells, ≥3 operators), per the project brief.
