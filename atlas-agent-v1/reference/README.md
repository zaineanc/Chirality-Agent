# Hand-checked reference data

Checked by a person and committed. Public information only (names and codes from Petrinex, AER, ECCC), never the
confidential target list.

## company_review.csv: company links

Every Petrinex BA code is its own company; this file says which belong together so their numbers add up under one
parent. The data suggests rows; **nothing applies until `status` is `confirmed`**. Each update rebuilds the company
tables from the data plus the confirmed rows and writes new suggestions to `data/company_candidates.csv` to copy in.
Edit it only with the project lead's agreement.

| Column | Meaning |
|---|---|
| `kind` | `subsidiary` (child in the parent's group), `successor` (merged into the parent; its history counts under it), `alias` (another source's name for the parent, e.g. a GHGRP partnership) |
| `child_ba_code`, `child_name` | The child (an alias: the name only) |
| `parent_ba_code`, `parent_name` | The suggested parent; correct or fill in the code |
| `since` | A successor's merger date |
| `evidence`, `strength` | Why: `strong` (shared CRA Business Number, or most of the child's facilities now the parent's), `weak`, `check` (a shared brand word only) |
| `status` | `candidate`, `confirmed` (applied) or `rejected` (never suggested again) |
| `note` | Where you checked it |

A shared Business Number shows two codes are related, not which is the parent. Numbered companies and common words
("BLUE", "RED") are usually unrelated: reject them.
