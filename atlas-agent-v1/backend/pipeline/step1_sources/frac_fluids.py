import io
from datetime import date
import pandas as pd
from ...db import aer_frac_disclosures, bcer_frac_disclosures
from ..common import quality
from ..common.base import PipelineSource
from ..common.bronze import fetch, last_fetched
from ..common.companies import link
from ..common.silver import text, number, iso_date

# Hydraulic fracturing disclosures: each well's water and proppant, from the regulators' own files (the FracFocus
# registry's terms forbid copying it, but both regulators publish what operators disclose to it):
#   Alberta: the AER's "Hydraulic Fracturing Summary Chemical and Water Use Data" (pipe-delimited, ~220 MB, monthly; a
#     7-line disclaimer, then one row per ingredient of each component). AER licence: internal use with attribution.
#   British Columbia: the BCER's "Complete FracFocus Data" export (CSV, ~40 MB, the whole history; one row per ingredient).
#     BCER licence: internal use, credited (the user's decision, 2026-10-19).
# Silver keeps one row per disclosure (a well can have several). Wells are matched to Atlas's by the AER licence and the
# BC WA number, so no company links are made (the operator comes from the well).

AER_URL = "https://static.aer.ca/prd/documents/by-topic/hydraulic-fracturing/SummaryChemical-WaterUse.csv"
AER_FILE = "SummaryChemical-WaterUse.csv"
AER_DISCLAIMER_LINES = 7
AER_COLUMNS = ["Well_Licence_Number", "Licensee", "UWI", "Number_Of_Stages", "Total_Water_Volume", "Start_Date",
               "End_Date", "Component_Type", "Component_Trade_Name", "Component_Quantity_UOM",
               "Total_Component_Volume_or_Weight", "Ingredient_Name"]
BCER_URL = "https://reports.bc-er.ca/ogc/f?p=200:2::CSV"
BCER_FILE = "Fracture Fluid Data.csv"
BCER_COLUMNS = ["Fracture Date", "WA Number", "Operator", "Purpose", "Ingredient Name",
                "Ingredient Concentration in HF Fluid % by Mass", "Total Water Volume (m^3)"]
CHUNK = 500_000  # rows read at a time from the AER's file (~2 M rows)
# Proppant a disclosure can plausibly report: more per stage, or in all, is a unit slip (kg as tonnes) and is dropped
# (2026-11 file: 4 of ~29,000 disclosures, 2,500-150,000 t per stage; the 99th percentile is ~900 t per stage)
MAX_PROPPANT_PER_STAGE_T = 2_000
MAX_PROPPANT_T = 100_000
NO_LINKS = link(pd.DataFrame({"published_name": pd.Series([], dtype="string")}), {})


def _aer_rows(content):
    """The AER file's rows as text, in chunks (its NULLs as missing)."""
    return pd.read_csv(io.BytesIO(content), sep="|", skiprows=AER_DISCLAIMER_LINES, dtype=str, usecols=AER_COLUMNS,
                       encoding="utf-8-sig", na_values=["NULL"], keep_default_na=False, chunksize=CHUNK)


def aer_disclosures(content):
    """One row per AER disclosure (licence, UWI, start date): its stages, water m3 (the carrier fluid's water rows) and
    proppant tonnes (the Proppant components reported in metric tonnes). A component lists one row per ingredient and
    repeats its totals on each, so a component counts once (by its type, trade name and totals)."""
    key = ["Well_Licence_Number", "UWI", "Start_Date"]
    parts = []
    for chunk in _aer_rows(content):
        chunk = chunk[chunk.Well_Licence_Number.notna() & chunk.UWI.notna() & chunk.Start_Date.notna()]
        parts.append(chunk)
    if parts:
        rows = pd.concat(parts, ignore_index=True)
    else:
        rows = pd.DataFrame(columns=AER_COLUMNS)
    rows["water"] = number(rows.Total_Water_Volume).fillna(0)
    rows["amount"] = number(rows.Total_Component_Volume_or_Weight)
    component = key + ["Component_Type", "Component_Trade_Name", "Component_Quantity_UOM", "Total_Component_Volume_or_Weight"]
    # water: once per component and water figure (only the carrier's water ingredient carries one)
    water = rows[rows.water > 0].drop_duplicates(component + ["Total_Water_Volume"]).groupby(key).water.sum()
    is_proppant = (rows.Component_Type.str.strip().str.lower() == "proppant") \
        & (rows.Component_Quantity_UOM.str.strip().str.lower() == "metric tonnes")
    proppant = rows[is_proppant].drop_duplicates(component).groupby(key).amount.sum()
    first = rows.groupby(key).agg(licensee=("Licensee", "first"), stages=("Number_Of_Stages", "first"),
                                  end_date=("End_Date", "first"))
    out = first.join(water.rename("water_m3")).join(proppant.rename("proppant_t")).reset_index()
    stages = number(out.stages)
    slip = (out.proppant_t > MAX_PROPPANT_T) | (out.proppant_t / stages.where(stages > 0) > MAX_PROPPANT_PER_STAGE_T)
    out["proppant_t"] = out.proppant_t.where(~slip)
    return pd.DataFrame({
        "licence_number": text(out.Well_Licence_Number).str.zfill(7),
        "uwi": text(out.UWI),
        "start_date": iso_date(out.Start_Date),
        "end_date": iso_date(out.end_date),
        "licensee": text(out.licensee),
        "stages": number(out.stages).round().astype("Int64"),
        "water_m3": out.water_m3.round(1),
        "proppant_t": out.proppant_t.round(1),
    }).dropna(subset=["start_date"]).drop_duplicates(["licence_number", "uwi", "start_date"])


PROPPANT_SHARE = (0.001, 0.6)  # proppant's share of a disclosure's mass that gives an estimate (outside: none)


def bcer_disclosures(content):
    """One row per BC disclosure (WA number, frac date): the total water m3, proppant's share of the fluid's mass (the
    ingredients whose purpose is proppant / propping agent) and every ingredient's share added up, with the proppant
    tonnes estimated as water m3 x proppant % / (total % - proppant %): the rest of the fluid is water and ~1-2 %
    additives, water ~1 t/m3. Operators file carrier water under varied purposes and names, and some disclosures add
    up to 200 % (two filings on one date), so the ratio to the total is used, never a named water share. No estimate
    where proppant's share of the total is outside PROPPANT_SHARE or there's no water volume."""
    # Windows-1252 text (trade names carry ® and ™); a byte it lacks is replaced, never fatal
    rows = pd.read_csv(io.BytesIO(content), dtype=str, usecols=BCER_COLUMNS, encoding="cp1252", encoding_errors="replace")
    rows["wa_num"] = text(rows["WA Number"]).str.zfill(5)
    rows["frac_date"] = iso_date(rows["Fracture Date"], "%d-%b-%Y")
    rows = rows[rows.wa_num.notna() & rows.frac_date.notna()]
    share = number(rows["Ingredient Concentration in HF Fluid % by Mass"]).fillna(0)
    purpose = rows.Purpose.fillna("").str.lower()
    rows = rows.assign(share=share, proppant=share.where(purpose.str.contains("proppant|propping"), 0),
                       water_m3=number(rows["Total Water Volume (m^3)"]))
    key = ["wa_num", "frac_date"]
    out = rows.groupby(key).agg(operator=("Operator", "first"), water_m3=("water_m3", "max"),
                                proppant_pct=("proppant", "sum"), total_pct=("share", "sum")).reset_index()
    low, high = PROPPANT_SHARE
    of_total = out.proppant_pct / out.total_pct.where(out.total_pct > 0)
    usable = of_total.between(low, high) & (out.water_m3 > 0)
    estimate = (out.water_m3 * out.proppant_pct / (out.total_pct - out.proppant_pct)).where(usable)
    return pd.DataFrame({
        "wa_num": out.wa_num, "frac_date": out.frac_date, "operator": text(out.operator),
        "water_m3": out.water_m3.round(1), "proppant_pct": out.proppant_pct.round(3),
        "total_pct": out.total_pct.round(3), "proppant_t": estimate.round(1),
    })


class AERFracSource(PipelineSource):
    key = "aer_frac"
    name = "AER hydraulic fracturing water and proppant"
    rules_version = 2  # 2: implausible proppant (a unit slip) dropped

    def fetch(self, previous):
        return {AER_FILE: (AER_URL, fetch(AER_URL, since=last_fetched(previous, AER_FILE), timeout=900))}

    def to_silver(self, raw):
        return {aer_frac_disclosures: aer_disclosures(raw[AER_FILE])}, NO_LINKS

    def checks(self, tables, links):
        d = tables[aer_frac_disclosures]
        latest = ""
        if len(d):
            latest = d.start_date.max()
        recent_year = date.today().year - 1
        return [
            quality.min_rows(d, 20_000, "disclosures"),
            quality.unique(d, ["licence_number", "uwi", "start_date"]),
            # ~27% of Alberta's disclosures use a carrier that isn't water (N2, CO2, oil): no water volume
            quality.share_filled(d, "water_m3", 0.65),
            quality.share_filled(d, "proppant_t", 0.70),
            quality.not_negative(d, "water_m3"),
            quality.not_negative(d, "proppant_t"),
            quality.at_least(int(latest[:4] or 0), recent_year, "latest disclosure year",
                             "the AER updates the file monthly"),
        ]


class BCERFracSource(PipelineSource):
    key = "bcer_frac"
    name = "BCER hydraulic fracturing disclosures"
    rules_version = 1

    def fetch(self, previous):
        return {BCER_FILE: (BCER_URL, fetch(BCER_URL, timeout=600))}  # APEX sends no Last-Modified: whole file each time

    def to_silver(self, raw):
        return {bcer_frac_disclosures: bcer_disclosures(raw[BCER_FILE])}, NO_LINKS

    def checks(self, tables, links):
        d = tables[bcer_frac_disclosures]
        latest = ""
        if len(d):
            latest = d.frac_date.max()
        return [
            quality.min_rows(d, 5_000, "disclosures"),
            quality.unique(d, ["wa_num", "frac_date"]),
            quality.share_filled(d, "water_m3", 0.80),
            quality.share_filled(d, "proppant_t", 0.80),
            quality.not_negative(d, "proppant_t"),
            quality.at_least(int(latest[:4] or 0), date.today().year - 1, "latest disclosure year",
                             "BCER adds disclosures within 30 days of a completion"),
        ]
