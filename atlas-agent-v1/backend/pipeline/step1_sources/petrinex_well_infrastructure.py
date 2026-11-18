import re
import pandas as pd
from ...db import well_infrastructure
from ..common import quality
from ..common.base import PipelineSource
from ..common.bronze import fetch
from ..common.silver import text
from .petrinex_files import PROVINCES, infra_url, read_zipped_csv

# Petrinex Well Infrastructure: every Alberta and Saskatchewan well event with its current status, licensee, linked
# facility, field and pool. Rebuilt by Petrinex nightly; Alberta ~67 MB zip (295 MB CSV, ~680k rows), Saskatchewan
# ~13 MB (~160k rows), the same layout. One row per well event and linked facility (a well linked to two facilities
# has two rows: the first is kept). Confidential wells have the pool masked.
# Saskatchewan differs in its values, not its columns: no field names; statuses are ACTIVE / SUSP / ABAN... with the
# well's type (PROD, INJ...) instead of Alberta's FLOW / PUMP / GASLFT (the rules are in step4_summaries/operator_summary.py).

FILES = {province: f"Well Infrastructure-{province}.zip" for province in PROVINCES}
COLUMNS = {  # file column: silver column
    "WellID": "well_id", "LicenceNumber": "licence_number", "LicenseeID": "licensee_ba",
    "LinkedFacilityID": "linked_facility_id", "LinkedFacilityOperatorBAID": "facility_operator_ba",
    "Field": "field_code", "FieldName": "field_name", "AreaName": "area_name",
    "PoolDeposit": "pool_code", "PoolDepositName": "pool_name",
    "WellStatusFluid": "status_fluid", "WellStatusMode": "status_mode", "WellStatusType": "status_type",
    "WellStatusStructure": "status_structure", "WellStatusDate": "status_date", "SpudDate": "spud_date",
    "HorizontalDrill": "drill_direction", "LicenceStatus": "licence_status", "OrphanWellFlg": "orphan",
}
CODES = ("licensee_ba", "facility_operator_ba")
_date = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class WellInfrastructureSource(PipelineSource):
    key = "petrinex_well_infrastructure"
    name = "Petrinex Well Infrastructure"
    provinces = ("AB", "SK")  # BCER's source writes the same table for BC
    rules_version = 2  # 2: Saskatchewan added (province column)

    def fetch(self, previous):
        out = {}
        for province in PROVINCES:
            url = infra_url("Well Infrastructure", province)
            out[FILES[province]] = (url, fetch(url, timeout=600))
        return out

    def to_silver(self, raw):
        frames = []
        for province in PROVINCES:
            df = read_zipped_csv(raw[FILES[province]], usecols=list(COLUMNS)).drop_duplicates("WellID")  # first link
            wells = pd.DataFrame({new: text(df[old]) for old, new in COLUMNS.items()})
            wells.insert(1, "province", province)
            frames.append(wells)
        wells = pd.concat(frames, ignore_index=True)
        for column in CODES:
            wells[column] = wells[column].str.upper()
        wells.loc[wells.status_fluid == "N/A", "status_fluid"] = None
        for column in ("status_mode", "status_type", "status_structure"):
            wells.loc[wells[column] == "N/A", column] = None
        no_links = pd.DataFrame(columns=["published_name", "business_number", "ba_code", "method"])
        return {well_infrastructure: wells}, no_links

    def checks(self, tables, links):
        w = tables[well_infrastructure]
        ab, sk = w[w.province == "AB"], w[w.province == "SK"]
        bad_spud = int((w.spud_date.notna() & ~w.spud_date.fillna("").str.match(_date)).sum())
        return [
            quality.min_rows(ab, 500_000, "Alberta well events"),
            quality.min_rows(sk, 100_000, "Saskatchewan well events"),
            quality.unique(w, ["well_id"]),
            quality.share_filled(w, "licensee_ba", 0.99, fail=True),
            quality.share_filled(ab, "field_name", 0.95),
            quality.Check("spud dates are YYYY-MM-DD", quality.pass_or(not bad_spud, "warn"), f"{bad_spud} not", ""),
        ]
