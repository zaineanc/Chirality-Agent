# Hand-checked reference data

Files here are checked by a person and committed. They hold public information only (company names and codes
from Petrinex, AER and ECCC), never the confidential target list.

## company_review.csv: company links

Atlas gives every Petrinex BA code its own company. This file says which companies belong together, so their
numbers can be added up under one parent. The data suggests each row; **nothing is applied until you set
`status` to `confirmed`**. Every update (menu 3) rebuilds the company tables from the data plus the confirmed
rows, and writes any new suggestions to `data/company_candidates.csv` to copy in here.

| Column | Meaning |
|---|---|
| `kind` | `subsidiary`: the child code belongs to the parent's group. `successor`: the child was merged into the parent (its history counts under the parent). `alias`: `child_name` is a name another source uses (e.g. a GHGRP reporting partnership) for the parent |
| `child_ba_code`, `child_name` | The child (for an alias, only the name) |
| `parent_ba_code`, `parent_name` | The suggested parent. Change the code if the suggestion is wrong, or fill it in where blank |
| `since` | For a successor: the merger date (from the BA list) |
| `evidence`, `strength` | Why it was suggested. `strong`: a shared CRA Business Number, or most facilities named after the child now run by the parent. `weak`: few facilities, or a common word. `check`: a shared brand word only |
| `status` | `candidate` (not applied), `confirmed` (applied), `rejected` (not applied, and not suggested again) |
| `note` | Anything worth remembering (e.g. where you checked it) |

Tips:
- A shared Business Number shows two codes are related, not which is the parent: check the direction.
- Families of numbered companies or common words (e.g. "BLUE", "RED") are usually not related: reject them.
- Only confirmed links change the operator summary and, later, the reports.
