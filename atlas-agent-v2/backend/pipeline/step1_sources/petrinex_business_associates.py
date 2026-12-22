import re
import pandas as pd
from ...db import business_associates
from ..common import quality
from ..common.base import PipelineSource
from ..common.bronze import fetch
from ..common.silver import text
from .petrinex_files import PROVINCES, infra_url, read_zipped_csv

# Petrinex Business Associate lists, Alberta and Saskatchewan: every company registered with Petrinex, its corporate
# status and, for an amalgamated one, the code it was amalgamated into. Rebuilt by Petrinex nightly; ~0.8 MB each.
# The amalgamations are official merger records: company_ids.py applies Saskatchewan's as successor links (the user's
# decision, 2026-10-05); Alberta's are stored but not applied. The status date is the merger date (it matches when
# the merged company stopped reporting, e.g. Veren into Whitecap 2025-05-12); BAAmalgamationEstablishedDate is
# usually months later (when Petrinex recorded it).

FILES = {province: f"Business Associate-{province}.zip" for province in PROVINCES}
COLUMNS = {"BAIdentifier": "ba_code", "BALegalName": "legal_name", "BACorporateStatus": "corporate_status",
           "BACorporateStatusEffectiveDate": "status_date", "AmalgamatedIntoBAID": "amalgamated_into",
           "AmalgamatedIntoBALegalName": "amalgamated_into_name", "BAAmalgamationEstablishedDate": "amalgamation_recorded"}
_date = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class BusinessAssociatesSource(PipelineSource):
    key = "petrinex_business_associates"
    name = "Petrinex Business Associates"
    provinces = ("AB", "SK")  # BCER's source writes the same table for BC
    rules_version = 1

    def fetch(self, previous):
        out = {}
        for province in PROVINCES:
            url = infra_url("Business Associate", province)
            out[FILES[province]] = (url, fetch(url, timeout=300))
        return out

    def to_silver(self, raw):
        frames = []
        for province in PROVINCES:
            df = read_zipped_csv(raw[FILES[province]], usecols=list(COLUMNS))
            ba = pd.DataFrame({new: text(df[old]) for old, new in COLUMNS.items()})
            ba.insert(1, "province", province)
            frames.append(ba)
        ba = pd.concat(frames, ignore_index=True)
        for column in ("ba_code", "amalgamated_into"):
            ba[column] = ba[column].str.upper()
        for column in ("status_date", "amalgamation_recorded"):
            ba[column] = ba[column].str[:10]
        no_links = pd.DataFrame(columns=["published_name", "business_number", "ba_code", "method"])
        return {business_associates: ba}, no_links

    def checks(self, tables, links):
        b = tables[business_associates]
        merged = b[b.amalgamated_into.notna()]
        unknown = int((~merged.amalgamated_into.isin(b.ba_code)).sum())
        bad_dates = int((merged.status_date.notna() & ~merged.status_date.fillna("").str.match(_date)).sum())
        into_itself = merged.ba_code == merged.amalgamated_into
        return [
            quality.min_rows(b[b.province == "AB"], 15_000, "Alberta business associates"),
            quality.min_rows(b[b.province == "SK"], 15_000, "Saskatchewan business associates"),
            quality.unique(b, ["ba_code"]),
            quality.Check("amalgamated into a listed code", quality.pass_or(not unknown, "warn"),
                          f"{unknown} not listed",
                          "the code a company was amalgamated into should be in the lists"),
            quality.Check("amalgamation dates are YYYY-MM-DD", quality.pass_or(not bad_dates, "warn"),
                          f"{bad_dates} not", ""),
            quality.Check("no company amalgamated into itself", quality.pass_or(not into_itself.any()),
                          str(int(into_itself.sum())), ""),
        ]
