"""Suggests rows for reference/public_companies.csv (backend/core/public_companies.py) from TMX's TSX / TSXV issuers
list: the Excel published with the monthly MiG Report (tsx.com/mig), downloaded by hand (Atlas never fetches it).
Only exact name matches (silver.match_key against the BA code index, as every source links companies); each listed
company's code is mapped to its company group, keyed by the group's own BA code. New rows are appended as "suggested"
for the user to confirm or reject; existing rows are never changed.

    PYTHONPATH=. py -m backend.pipeline.step2_companies.public_companies_seed --issuers <the downloaded .xlsx>
"""
import argparse
import csv
import os

import pandas as pd
from sqlalchemy import select

from ...core import public_companies
from ...db import company_summary, get_engine
from ..common.companies import ba_code_index
from ..common.silver import match_key

SECTOR = "Oil & Gas"
# the issuers list's column names, as TMX writes them (matched case-insensitively, by their start)
NAME, TICKER, SECTOR_COLUMN, EXCHANGE = "name", "root ticker", "sector", "exchange"


def read_issuers(path):
    """The Oil & Gas issuers of every sheet of TMX's list: a frame with name, ticker, exchange."""
    frames = []
    for sheet, raw in pd.read_excel(path, sheet_name=None, header=None).items():
        header_row = None
        for k, values in raw.iterrows():
            cells = [str(v).strip().lower() for v in values]
            if any(c.startswith(NAME) for c in cells) and any(c.startswith(SECTOR_COLUMN) for c in cells):
                header_row = k
                break
        if header_row is None:
            continue
        table = raw.iloc[header_row + 1:].copy()
        table.columns = [str(v).strip().lower() for v in raw.iloc[header_row]]

        def column(start):
            for c in table.columns:
                if c.startswith(start):
                    return table[c]
            return pd.Series([None] * len(table), index=table.index)
        exchange = column(EXCHANGE).fillna(sheet.split()[0].upper())
        frame = pd.DataFrame({"name": column(NAME), "ticker": column(TICKER), "exchange": exchange,
                              "sector": column(SECTOR_COLUMN)})
        frames.append(frame[frame.sector.astype(str).str.strip() == SECTOR])
    if not frames:
        return pd.DataFrame(columns=["name", "ticker", "exchange"])
    return pd.concat(frames, ignore_index=True)[["name", "ticker", "exchange"]].dropna(subset=["name"])


def suggest(issuers, index, groups):
    """Rows (public_companies.COLUMNS, status "suggested") for the issuers whose name matches a BA code exactly;
    the key is the code's company group's own BA code (groups: main_ba_code, group_name, member_ba_codes)."""
    group_of = {}
    for g in groups.itertuples():
        for code in str(g.member_ba_codes).split("; "):
            group_of[code] = (g.main_ba_code, g.group_name)
    rows = []
    for issuer in issuers.itertuples():
        code = index.get(match_key(issuer.name))
        if code is None or code not in group_of:
            continue
        main, name = group_of[code]
        rows.append({"ba_code": main, "group_name": name, "ticker": issuer.ticker, "exchange": issuer.exchange,
                     "listed_name": issuer.name, "status": "suggested", "note": f"exact name match to {code}"})
    return pd.DataFrame(rows, columns=public_companies.COLUMNS).drop_duplicates("ba_code")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--issuers", required=True, help="TMX's TSX / TSXV issuers list (.xlsx), downloaded by hand")
    args = parser.parse_args()
    with get_engine().connect() as conn:
        groups = pd.read_sql(select(company_summary.c.main_ba_code, company_summary.c.group_name,
                                    company_summary.c.member_ba_codes), conn)
    rows = suggest(read_issuers(args.issuers), ba_code_index(), groups)
    known = set()
    if os.path.exists(public_companies.FILE):
        known = set(pd.read_csv(public_companies.FILE, dtype=str).ba_code.dropna())
    new = rows[~rows.ba_code.isin(known)]
    exists = os.path.exists(public_companies.FILE)
    with open(public_companies.FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=public_companies.COLUMNS)
        if not exists:
            writer.writeheader()
        writer.writerows(new.to_dict("records"))
    print(f"{len(new)} new suggestions written to {public_companies.FILE}; confirm or reject each.")


if __name__ == "__main__":
    main()
