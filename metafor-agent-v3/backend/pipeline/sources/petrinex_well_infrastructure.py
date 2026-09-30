import re
import pandas as pd
from ...db import well_infrastructure
from .. import quality
from ..base import PipelineSource
from ..bronze import fetch
from ..silver import text
from .petrinex_files import SITE, infra_url, read_zipped_csv

# Petrinex Well Infrastructure: every Alberta well event with its current status, licensee, linked facility, field
# and pool. Rebuilt by Petrinex nightly; ~67 MB zip (295 MB CSV), ~680k rows, one per well event and linked facility
# (a well linked to two facilities has two rows: the first is kept). Confidential wells have the pool masked.

FILE = "Well Infrastructure-AB.zip"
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
    site = SITE
    rules_version = 1

    def fetch(self, previous):
        url = infra_url("Well Infrastructure")
        return {FILE: (url, fetch(url, timeout=600))}

    def to_silver(self, raw):
        df = read_zipped_csv(raw[FILE], usecols=list(COLUMNS)).drop_duplicates("WellID")  # first facility link
        wells = pd.DataFrame({new: text(df[old]) for old, new in COLUMNS.items()})
        for column in CODES:
            wells[column] = wells[column].str.upper()
        wells.loc[wells.status_fluid == "N/A", "status_fluid"] = None
        for column in ("status_mode", "status_type", "status_structure"):
            wells.loc[wells[column] == "N/A", column] = None
        no_links = pd.DataFrame(columns=["published_name", "business_number", "ba_code", "method"])
        return {well_infrastructure: wells}, no_links

    def checks(self, tables, links):
        w = tables[well_infrastructure]
        bad_spud = int((w.spud_date.notna() & ~w.spud_date.fillna("").str.match(_date)).sum())
        return [
            quality.min_rows(w, 500_000, "well events"),
            quality.unique(w, ["well_id"]),
            quality.share_filled(w, "licensee_ba", 0.99, fail=True),
            quality.share_filled(w, "field_name", 0.95),
            quality.Check("spud dates are YYYY-MM-DD", "pass" if not bad_spud else "warn", f"{bad_spud} not", ""),
        ]
