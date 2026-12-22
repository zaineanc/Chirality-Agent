"""Public or private (user, 2026-12-21: "a company that lists itself public or private"): a company group is public
when the company it is named after is itself listed on an exchange (any exchange; not through a listed parent), as of
today. The list is reference/public_companies.csv, one row per listed company keyed by its group's own BA code
(company_summary.main_ba_code, stable across renames). Rows start as "suggested" (the seed:
pipeline/step2_companies/public_companies_seed.py) and count only once the user marks them "confirmed", as with
reference/company_review.csv. No heavy imports: read with the csv module, kept until the file changes."""
import csv
import os

from .config import PROJECT_ROOT

FILE = os.path.join(PROJECT_ROOT, "reference", "public_companies.csv")
COLUMNS = ["ba_code", "group_name", "ticker", "exchange", "listed_name", "status", "note"]

_cache = {}


def load(path=None):
    """{group's own BA code: {"ticker", "exchange", "listed_name"}} for the confirmed rows; {} without the file."""
    path = str(path or FILE)
    if not os.path.exists(path):
        return {}
    stamp = (path, os.path.getmtime(path))
    if _cache.get("stamp") != stamp:
        found = {}
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if (row.get("status") or "").strip().lower() == "confirmed" and row.get("ba_code"):
                    found[row["ba_code"].strip()] = {"ticker": row["ticker"].strip(), "exchange": row["exchange"].strip(),
                                                     "listed_name": row["listed_name"].strip()}
        _cache.clear()
        _cache.update(stamp=stamp, rows=found)
    return _cache["rows"]


def kind_of(main_ba_code, path=None):
    """"public" when the group's own BA code is a confirmed listed company, else "private"."""
    if main_ba_code in load(path):
        return "public"
    return "private"
