import re
import pandas as pd
from ...db import facility_operator_history
from ..common import quality
from ..common.base import PipelineSource
from ..common.bronze import fetch
from ..common.silver import text
from .petrinex_files import PROVINCES, infra_url, read_zipped_csv

# Petrinex Facility Operator History: every Alberta and Saskatchewan facility's operators over time, one row per
# operator period (StartDate/EndDate as production months; 9999-12 = still the operator). Rebuilt by Petrinex nightly;
# Alberta ~7 MB zip (~375k rows), Saskatchewan ~1.4 MB (~84k rows), the same layout. Facilities moving between
# operators in the same month show deals (step4_summaries/transfers.py). Alberta BA codes have 4 characters, Saskatchewan's 5 digits.

FILES = {province: f"Facility Operator History-{province}.zip" for province in PROVINCES}
COLUMNS = ["FacilityID", "FacilityType", "FacilitySubType", "FacilitySubTypeDesc", "FacilityName", "OperatorBAID",
           "OperatorName", "StartDate", "EndDate"]
CODE_LENGTH = {"AB": 4, "SK": 5}
_month = re.compile(r"^\d{4}-\d{2}$")


class FacilityOperatorHistorySource(PipelineSource):
    key = "petrinex_operator_history"
    name = "Petrinex Facility Operator History"
    provinces = ("AB", "SK")  # BCER's source writes the same table for BC
    rules_version = 2  # 2: Saskatchewan added (province column)

    def fetch(self, previous):
        out = {}
        for province in PROVINCES:
            url = infra_url("Facility Operator History", province)
            out[FILES[province]] = (url, fetch(url, timeout=300))
        return out

    def to_silver(self, raw):
        frames = []
        for province in PROVINCES:
            df = read_zipped_csv(raw[FILES[province]], usecols=COLUMNS)
            end = text(df.EndDate)
            frames.append(pd.DataFrame({
                "facility_id": text(df.FacilityID), "province": province, "facility_type": text(df.FacilityType),
                "facility_subtype": text(df.FacilitySubType), "facility_subtype_desc": text(df.FacilitySubTypeDesc),
                "facility_name": text(df.FacilityName), "operator_ba": text(df.OperatorBAID).str.upper(),
                "operator_name": text(df.OperatorName), "start_month": text(df.StartDate),
                "end_month": end.where(end != "9999-12", None),  # "end of time": still the operator
            }))
        no_links = pd.DataFrame(columns=["published_name", "business_number", "ba_code", "method"])
        return {facility_operator_history: pd.concat(frames, ignore_index=True)}, no_links

    def checks(self, tables, links):
        h = tables[facility_operator_history]
        bad_months = int((~h.start_month.fillna("").str.match(_month)).sum())
        current = h[h.end_month.isna()]
        bad_codes = int((h.operator_ba.str.len() != h.province.map(CODE_LENGTH)).sum())
        return [
            quality.min_rows(h[h.province == "AB"], 300_000, "Alberta operator periods"),
            quality.min_rows(h[h.province == "SK"], 50_000, "Saskatchewan operator periods"),
            quality.unique(h, ["facility_id", "start_month"]),
            quality.share_filled(h, "operator_ba", 0.99, fail=True),
            quality.Check("start months are YYYY-MM", quality.pass_or(not bad_months), f"{bad_months} not", ""),
            quality.Check("facilities with more than one current operator",
                          quality.pass_or(current.facility_id.is_unique, "warn"),
                          f"{int(current.facility_id.duplicated().sum())}", "each facility should have one open period"),
            quality.Check("BA codes have 4 characters (AB) or 5 (SK)", quality.pass_or(not bad_codes, "warn"),
                          f"{bad_codes} not", "leading zeros must be kept"),
        ]
