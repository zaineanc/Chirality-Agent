import io
import pandas as pd
from sqlalchemy import select
from ...db import aer_frac_disclosures, aer_frac_water_sources, get_engine
from ...db.tables_well_detail import FILED
from ..common import quality, dead
from ..common.base import PipelineSource
from ..common.bronze import fetch, last_fetched
from .bcer_well_detail import as_filed, NO_LINKS

# AER frac water sources (added 2026-12-09, the linked completions dataset): the AER's "Hydraulic Fracturing Water
# Source Data" (WaterSourceData.csv, beside the chemical file Atlas already reads; pipe-delimited after a 7-line
# disclaimer, every line padded with ",,,,,"). One row per submission x water source, as filed: source type, location,
# supplier, zone, water well, source well, facility, diversion licence and its dates and rates, volume, TDS.
# The file names wells by UWI only; the AER licence is taken from the stored frac disclosures (same UWI), else left
# empty (never guessed). AER licence: internal use with attribution.

URL = "https://static.aer.ca/prd/documents/by-topic/hydraulic-fracturing/WaterSourceData.csv"
FILE = "WaterSourceData.csv"
DISCLAIMER_LINES = 7
SPEC = FILED["aer_frac_water_sources"]


def _lines(content):
    """The file's lines without the disclaimer and without the ",,,,," every line ends with."""
    text = content.decode("utf-8-sig", errors="replace")
    lines = text.splitlines()[DISCLAIMER_LINES:]
    return "\n".join(line.rstrip(",") for line in lines)


def water_sources(content, licences=None, source=None):
    """The file's rows as aer_frac_water_sources: `licences` = stored disclosures (uwi, licence_number). Rows with no
    UWI can't be linked: dead letters (with `source`)."""
    df = pd.read_csv(io.StringIO(_lines(content)), sep="|", dtype=str, keep_default_na=False, na_values=["NULL"])
    df.columns = [c.strip() for c in df.columns]
    missing = [h for h in SPEC["headers"] if h not in df.columns]
    if missing:
        raise quality.QualityError(f"{FILE}: missing columns {missing} (layout changed?)")
    df = df.fillna("")
    out = as_filed(df, SPEC, "uwi", source, "aer_frac_water_sources")
    no_uwi = out.uwi.isna()
    if source is not None:
        out = dead.drop(source, out, no_uwi, "no_uwi", "aer_frac_water_sources", "no UWI: the row can't be linked")
    else:
        out = out[~no_uwi]
    by_uwi = {}
    if licences is not None and len(licences):
        by_uwi = licences.drop_duplicates("uwi").set_index("uwi").licence_number.to_dict()
    out.insert(0, "licence", out.uwi.map(by_uwi))
    out["licence"] = out.licence.where(out.licence.notna(), None)
    out.insert(1, "seq", out.groupby("uwi").cumcount() + 1)
    columns = ["uwi", "seq", "licence"] + [c for c in out.columns if c not in ("uwi", "seq", "licence")]
    return out[columns].reset_index(drop=True)


class AERFracWaterSource(PipelineSource):
    key = "aer_frac_water"
    name = "AER hydraulic fracturing water sources"
    provinces = None
    rules_version = 2

    def fetch(self, previous):
        return {FILE: (URL, fetch(URL, since=last_fetched(previous, FILE), timeout=600))}

    def to_silver(self, raw):
        d = aer_frac_disclosures.c
        with get_engine().connect() as conn:
            licences = pd.read_sql(select(d.uwi, d.licence_number).distinct(), conn)
        return {aer_frac_water_sources: water_sources(raw[FILE], licences, self)}, NO_LINKS

    def checks(self, tables, links):
        df = tables[aer_frac_water_sources]
        return [quality.min_rows(df, SPEC["min_rows"], "water source rows"),
                quality.unique(df, ["uwi", "seq"]),
                # a UWI whose job has no chemical disclosure stays unlinked: warn, don't fail, when many are
                quality.share_filled(df, "licence", 0.80)]
