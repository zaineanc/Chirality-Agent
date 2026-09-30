# Business context

This folder tells the LLM who we are and which operators we care about, so its reports explain what
public data means **for us**, not just what the data says.

- **Supported files:** `.md`, `.txt`, `.csv`, `.xlsx` (every sheet is included).
- **Skipped:** this README and any file whose name starts with `_` or `.`. Use that for drafts,
  templates, or to switch a file off without deleting it.
- **No restart needed:** files are re-read on every question, so edits apply straight away.
- **Confidential:** everything here except this README and the `_example_` files is git-ignored.

## Getting started

1. Copy `_example_company_profile.md` to `company_profile.md` and fill it in.
2. Copy `_example_target_operators.csv` to `target_operators.csv` and list the operators to profile.
3. Run menu option 4 (email the report). Check the report's **Relevance to our business** section:
   if it misreads us, the fix is usually in `company_profile.md`.

## How the folder is used

Two different things happen, and it helps to keep them apart:

**1. The files become part of the LLM's instructions.** All the files are joined into one block
of text and added to the system prompt for every web UI question. The emailed report gets every
file **except** `target_operators.csv` (see 2). The LLM uses it to interpret the data: which findings matter to us, which operators to
approach first, and what to pitch them. It does **not** change which data is collected or what the
data says. Every fact in a report must still cite a source, and anything drawn from our context
about relevance is labelled "Inference".

**2. `target_operators.csv` also decides who the emailed report covers.** Before the LLM is
called, the code takes the **first 2 rows with priority `high`, in file order** (or the operators picked in the
web panel, up to 2), and gathers their
Petrinex data: BA identifier, facility counts and sample facilities, and production and water
volumes since 2022. Only those operators are reported on, and their `notes` are sent next to
their data. The rest of the list isn't sent with the report, which saves tokens.

```
target_operators.csv ──(first 2 "high" rows + their notes)──▶ Python gathers their Petrinex data ──┐
                                                                                                   ├─▶ LLM (1 request) ─▶ report
every other file in this folder ──────────────────────▶ system prompt ────────────────────────────┘
```

## `company_profile.md`

The profile is how the LLM judges relevance when writing a report. Each section feeds a different part of the report:

| Section | What the LLM uses it for |
|---|---|
| Who we are | Framing: the report is written from our point of view |
| What we offer | What to pitch each operator ("their water/oil ratio is rising → produced water chemistry") |
| Ideal customer | Which operators fit: size, commodity, regions, facility types |
| Buying signals | What in the data counts as a reason to approach an operator now |
| How our signals show up in the data | Maps each signal to evidence the report actually has (see below) |
| Existing relationships | Prioritizing warm leads, and not pitching current clients as new ones |

### Write signals the data can show

The report's data is Petrinex (Alberta): operator identity, facilities, and monthly production,
water and injection volumes. A signal only helps a report if that data can show it:

| Buying signal | What the report can see |
|---|---|
| Growing water handling | Water produced and water injected by year, water/oil ratio, injection/disposal (IF) and water source (WS) facility counts |
| Rising water cut | Water/oil ratio by year and its change |
| Acquisitions / consolidation | Jumps in volumes vs. the same months last year; BA status (e.g. AMALGAMATED) |
| Heavy oil / thermal | Steam injected; oil sands (OS) facilities |
| Gas operators with integrity exposure | Gas volumes and liquids share; gas plant (GP), compressor (CS) and gathering (GS) facilities |
| Declining or restructuring assets | Falling volumes; large numbers of SUSPENDED or ABANDONED facilities |

Signals the data **cannot** show (staff cuts, chemical spend, RFPs, emissions targets, technology
programs, incidents) are still worth listing: the LLM puts them under **Data gaps**, which tells us
what to look up by hand or which source to add next. Keep the section "How our signals show up in
the data" in the profile so the LLM makes these connections consistently.

## `target_operators.csv`

| Column | Used by | Notes |
|---|---|---|
| `operator_name` | Code and LLM | Searched in Petrinex with legal suffixes (Inc., Ltd., Corp.) and anything in brackets removed: "Ovintiv Inc. (Canadian operations)" is searched as `OVINTIV`. |
| `ba_code` | Code | Optional. When set, BA rows and volumes are looked up by this code instead of the name. Facilities are still searched by name. |
| `priority` | Code | `high`, `medium` or `low`. The report takes the first 5 `high` rows, in file order. |
| `notes` | LLM only | Sent with that operator's data in the report. Not used for searching. |

**Rules of thumb:**

- **Use the Petrinex name when ours differs.** A subsidiary often reports under its own name, and
  then nothing is found. Examples from our list: *CNOOC International Canada (Nexen)* reports as
  `CNOOC PETROLEUM NORTH AMERICA ULC` (A6LC), *International Petroleum Corp.* as `IPC CANADA LTD.`
  (A868), and *Gran Tierra Energy Inc.* as `GRAN TIERRA CANADA LTD.` (A8HW). If a report says
  "none contain" or "no Petrinex volumetric rows" for an operator, look up its Petrinex name in the BA list
  and use that.
- **Row order and priority decide the report.** To profile different operators, move them to the
  top of the `high` rows or change priorities, or pick them in the web panel. Two per report leaves the
  model more room to reason (`REPORT_OPERATORS` in `backend/report/run.py`).
- **Keep notes short and factual, and mark anything unconfirmed.** The LLM may repeat notes as
  facts, so write "unverified: acquired MEG Energy in 2025" rather than stating it outright. Dated
  notes ("2025: merged with Veren") age better.
- **Petrinex covers Alberta only.** Saskatchewan, BC and U.S. operations won't appear, so a
  company like Whitecap will look smaller than it is. Say so in its notes.

## Using the folder efficiently

- **Keep it short.** The folder is sent with every request, and in web UI chat that can be up
  to 4 times per question. The profile is about 850 tokens and the target list about 850; around
  2,000 tokens in total (roughly 8,000 characters) is plenty. The hard cap is 40,000 characters, but a longer context mostly adds
  noise: the LLM weighs everything it is given.
- **Specific beats long.** "Oil producers with water/oil ratio above 3 and rising" steers a report;
  "companies with water challenges" doesn't.
- **One topic per file.** For example `company_profile.md`, `target_operators.csv`,
  `existing_clients.md`. Switch a file off by renaming it with a leading `_`.
- **Summarize spreadsheets before adding them.** A 5,000-row CRM export costs thousands of tokens on
  every request; a 20-line summary of the relevant accounts costs almost nothing.
- **Update after each report.** If the LLM misjudged an operator, add a note or sharpen a buying
  signal. Changes apply to the next report.

## Checklist before emailing a report

1. The 2 operators you want are the first 2 `high` rows in `target_operators.csv` (or pick them in the web panel).
2. Their names match Petrinex (see the rules of thumb above).
3. Notes on those operators are current, and unconfirmed items are marked "unverified".
4. The data is current: the report prints the Petrinex retrieval date and Petrinex volumetric months before
   querying. Run "Update data sources" (menu option 3) if it warns that the data is old.
