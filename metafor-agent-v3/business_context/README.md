# Business context

Everything in this folder is added to the LLM's system prompt, so it can tie public data back to
our business: who we are, what we sell, which operators we care about.

- **Supported files:** `.md`, `.txt`, `.csv`, `.xlsx` (every sheet is included).
- **Skipped:** this README and any file whose name starts with `_` or `.`. Use that for drafts and templates.
- **No restart needed:** files are re-read on every question, so edits apply straight away.
- **Size:** the combined text is capped at about 40,000 characters. Summarize large spreadsheets
  before adding them.

## Getting started

1. Copy `_example_company_profile.md` to `company_profile.md` and fill it in.
2. Copy `_example_target_operators.csv` to `target_operators.csv` and list the 30–50 operators to profile.
   The emailed report (menu option 1) profiles these first.

Everything here except this README and the `_example_` files is git-ignored, because it may
contain confidential information. Change `.gitignore` if you want to commit it.
