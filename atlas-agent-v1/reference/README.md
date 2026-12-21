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

## public_companies.csv: listed companies

Which company groups are public: the company itself is listed on an exchange (a subsidiary of a listed parent is not;
status as of today). A listed company's ticker shows after its name across the app, and Type filters (Snapshot, Well
Rankings, Transfers) split public from private. **Only `confirmed` rows count**; with none, no ticker and no Type
filter appear.

To suggest rows: download TMX's listed issuers Excel by hand from tsx.com/mig (never automated), then run from
`atlas-agent-v1/` `PYTHONPATH=. py -m backend.pipeline.step2_companies.public_companies_seed --issuers <file.xlsx>`. It
appends exact name matches (TMX name = a company name in the data) as `suggested`, keyed by the group's main BA code;
rows already in the file are kept. Check each against the issuer's listing and set `status`.

| Column | Meaning |
|---|---|
| `ba_code` | The company group's main BA code (company_summary.main_ba_code) |
| `group_name` | The group's name when suggested (for reading; the code is the key) |
| `ticker`, `exchange`, `listed_name` | As TMX lists the issuer (TSX, TSXV) |
| `status` | `suggested`, `confirmed` (applied) or `rejected` |
| `note` | Where you checked it |
