import re
import pandas as pd
from ...db import facility_operator_history
from .. import quality
from ..base import PipelineSource
from ..bronze import fetch
from ..silver import text
from .petrinex_files import SITE, infra_url, read_zipped_csv

# Petrinex Facility Operator History: every Alberta facility's operators over time, one row per operator period
# (StartDate/EndDate as production months; 9999-12 = still the operator). Rebuilt by Petrinex nightly; ~7 MB zip,
# ~375k rows. Facilities moving between operators in the same month show deals (gold/transfers.py).

FILE = "Facility Operator History-AB.zip"
COLUMNS = ["FacilityID", "FacilityType", "FacilitySubType", "FacilitySubTypeDesc", "FacilityName", "OperatorBAID",
           "OperatorName", "StartDate", "EndDate"]
_month = re.compile(r"^\d{4}-\d{2}$")


class FacilityOperatorHistorySource(PipelineSource):
    key = "petrinex_operator_history"
    name = "Petrinex Facility Operator History"
    site = SITE
    rules_version = 1

    def fetch(self, previous):
        url = infra_url("Facility Operator History")
        return {FILE: (url, fetch(url, timeout=300))}

    def to_silver(self, raw):
        df = read_zipped_csv(raw[FILE], usecols=COLUMNS)
        end = text(df.EndDate)
        history = pd.DataFrame({
            "facility_id": text(df.FacilityID), "facility_type": text(df.FacilityType),
            "facility_subtype": text(df.FacilitySubType), "facility_subtype_desc": text(df.FacilitySubTypeDesc),
            "facility_name": text(df.FacilityName), "operator_ba": text(df.OperatorBAID).str.upper(),
            "operator_name": text(df.OperatorName), "start_month": text(df.StartDate),
            "end_month": end.where(end != "9999-12", None),  # "end of time": still the operator
        })
        no_links = pd.DataFrame(columns=["published_name", "business_number", "ba_code", "method"])
        return {facility_operator_history: history}, no_links

    def checks(self, tables, links):
        h = tables[facility_operator_history]
        bad_months = int((~h.start_month.fillna("").str.match(_month)).sum())
        current = h[h.end_month.isna()]
        return [
            quality.min_rows(h, 300_000, "operator periods"),
            quality.unique(h, ["facility_id", "start_month"]),
            quality.share_filled(h, "operator_ba", 0.99, fail=True),
            quality.Check("start months are YYYY-MM", "pass" if not bad_months else "fail", f"{bad_months} not", ""),
            quality.Check("facilities with more than one current operator", "pass" if current.facility_id.is_unique else "warn",
                          f"{int(current.facility_id.duplicated().sum())}", "each facility should have one open period"),
            quality.Check("BA codes are 4 characters", "pass" if (h.operator_ba.str.len() == 4).all() else "warn",
                          f"{int((h.operator_ba.str.len() != 4).sum())} not", "leading zeros must be kept"),
        ]
