import io
import re
from datetime import date
import pandas as pd
from ...db import aer_frac_disclosures, bcer_frac_disclosures, frac_chemicals
from ..common import quality, dead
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
# Silver keeps one row per disclosure (a well can have several) and, in frac_chemicals, every ingredient of each (its
# purpose, product, supplier, CAS number, % of the fluid and an estimated mass). Wells are matched to Atlas's by the AER
# licence and the BC WA number, so no company links are made (the operator comes from the well).

AER_URL = "https://static.aer.ca/prd/documents/by-topic/hydraulic-fracturing/SummaryChemical-WaterUse.csv"
AER_FILE = "SummaryChemical-WaterUse.csv"
AER_DISCLAIMER_LINES = 7
AER_COLUMNS = ["Well_Licence_Number", "Licensee", "UWI", "Number_Of_Stages", "Total_Water_Volume", "Start_Date",
               "End_Date", "Component_Type", "Component_Trade_Name", "Component_Quantity_UOM",
               "Total_Component_Volume_or_Weight", "Ingredient_Name", "Last_Submission_Date", "Component_Supplier_Name",
               "Additive_Purpose", "CAS#_HMIRC#", "Concentration_Component", "Concentration_HFF"]
BCER_URL = "https://reports.bc-er.ca/ogc/f?p=200:2::CSV"
BCER_FILE = "Fracture Fluid Data.csv"
BCER_COLUMNS = ["Fracture Date", "WA Number", "Operator", "Purpose", "Ingredient Name",
                "Ingredient Concentration in HF Fluid % by Mass", "Total Water Volume (m^3)", "Trade Name", "Supplier",
                "CAS Number", "Ingredient Percentage in Additive by % Mass"]
CHUNK = 500_000  # rows read at a time from the AER's file (~600,000 rows)
# Proppant a disclosure can plausibly report: more per stage, or in all, is a unit slip (kg as tonnes) and is dropped
# (2026-11 file: 4 of ~29,000 disclosures, 2,500-150,000 t per stage; the 99th percentile is ~900 t per stage)
MAX_PROPPANT_PER_STAGE_T = 2_000
MAX_PROPPANT_T = 100_000
NO_LINKS = link(pd.DataFrame({"published_name": pd.Series([], dtype="string")}), {})


def _aer_rows(content):
    """The AER file's rows as text, in chunks (its NULLs as missing)."""
    return pd.read_csv(io.BytesIO(content), sep="|", skiprows=AER_DISCLAIMER_LINES, dtype=str, usecols=AER_COLUMNS,
                       encoding="utf-8-sig", na_values=["NULL"], keep_default_na=False, chunksize=CHUNK)


def aer_tables(content, source=None):
    """The AER file's two silver tables from one read: (disclosures, chemicals). With the update's `source`, what the
    cleaning blanks is kept as dead letters (pipeline/common/dead.py)."""
    rows = _aer_frame(content)
    disclosures = _aer_disclosures(rows, source)
    water = disclosures.groupby(["licence_number", "start_date"]).water_m3.sum(min_count=1)
    return disclosures, _aer_chemicals(rows, water, source)


def aer_disclosures(content):
    return aer_tables(content)[0]


def _aer_frame(content):
    """Every AER row with a licence, UWI and start date, as text."""
    parts = []
    for chunk in _aer_rows(content):
        parts.append(chunk[chunk.Well_Licence_Number.notna() & chunk.UWI.notna() & chunk.Start_Date.notna()])
    if parts:
        return pd.concat(parts, ignore_index=True)
    return pd.DataFrame(columns=AER_COLUMNS)


def _aer_disclosures(rows, source=None):
    """One row per AER disclosure (licence, UWI, start date): its stages, water m3 (the carrier fluid's water rows) and
    proppant tonnes (the Proppant components reported in metric tonnes). A component lists one row per ingredient and
    repeats its totals on each, so a component counts once (by its type, trade name and totals)."""
    key = ["Well_Licence_Number", "UWI", "Start_Date"]
    rows = rows.copy()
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
    dead.note(source, out, slip, "proppant_t", "proppant unit slip", "aer_frac_disclosures",
              f"over {MAX_PROPPANT_PER_STAGE_T:,} t a stage or {MAX_PROPPANT_T:,} t in all")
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


def bcer_tables(content, source=None):
    """BCER's file's two silver tables from one read: (disclosures, chemicals); with `source`, blanks kept as dead
    letters."""
    rows = _repeated_filings(_bcer_frame(content), source)
    return _bcer_disclosures(rows, source), _bcer_chemicals(rows, source)


def _repeated_filings(rows, source=None):
    """BCER's file has no filing id, and some jobs were filed two (or more) times on one date: every row repeated the
    same number of times. Keep one copy (the others go to the dead-letter queue), so the job's shares and masses aren't
    multiplied. A job where only some rows repeat is one filing listing a row twice, kept as filed."""
    filed = list(rows.columns)
    counts = rows.assign(_n=1).groupby(filed, dropna=False)["_n"].transform("size")
    job = [rows.wa_num, rows.frac_date]
    repeated = (counts.groupby(job).transform("min") >= 2) & (counts.groupby(job).transform("max") ==
                                                               counts.groupby(job).transform("min"))
    extra = repeated & rows.duplicated(filed, keep="first")
    if source is None:
        return rows[~extra].reset_index(drop=True)
    kept = dead.drop(source, rows, extra, "repeated_filing", "frac_chemicals",
                     "the job's every row is filed again on the same date: one copy kept")
    return kept.reset_index(drop=True)


def bcer_disclosures(content):
    return bcer_tables(content)[0]


def _bcer_frame(content):
    """BCER's rows with a WA number and frac date, as text (wa_num and frac_date added)."""
    # Windows-1252 text (trade names carry ® and ™); a byte it lacks is replaced, never fatal
    rows = pd.read_csv(io.BytesIO(content), dtype=str, usecols=BCER_COLUMNS, encoding="cp1252", encoding_errors="replace")
    rows["wa_num"] = text(rows["WA Number"]).str.zfill(5)
    rows["frac_date"] = iso_date(rows["Fracture Date"], "%d-%b-%Y")
    return rows[rows.wa_num.notna() & rows.frac_date.notna()].reset_index(drop=True)


def _bcer_disclosures(rows, source=None):
    """One row per BC disclosure (WA number, frac date): the total water m3, proppant's share of the fluid's mass (the
    ingredients whose purpose is proppant / propping agent) and every ingredient's share added up, with the proppant
    tonnes estimated as water m3 x proppant % / (total % - proppant %): the rest of the fluid is water and ~1-2 %
    additives, water ~1 t/m3. Operators file carrier water under varied purposes and names, and some disclosures add
    up to 200 % (two filings on one date), so the ratio to the total is used, never a named water share. No estimate
    where proppant's share of the total is outside PROPPANT_SHARE or there's no water volume."""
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
    dead.note(source, out, (out.water_m3 > 0) & (out.proppant_pct > 0) & ~of_total.between(low, high), "proppant_t",
              "proppant share out of range", "bcer_frac_disclosures",
              f"proppant {low:.1%}-{high:.0%} of the filed total gives an estimate")
    estimate = (out.water_m3 * out.proppant_pct / (out.total_pct - out.proppant_pct)).where(usable)
    return pd.DataFrame({
        "wa_num": out.wa_num, "frac_date": out.frac_date, "operator": text(out.operator),
        "water_m3": out.water_m3.round(1), "proppant_pct": out.proppant_pct.round(3),
        "total_pct": out.total_pct.round(3), "proppant_t": estimate.round(1),
    })


# ── Chemicals: every ingredient ─────────────────────────────────────────────────────────────────────────────────

# Filed purposes -> one list for both regulators: the first pattern a purpose matches (order matters: "gel breaker" is a
# breaker, "non-emulsifier" a surfactant, a chelating agent iron control). AER files one of ~22 set purposes; BCER free text.
PURPOSES = [
    (r"biocid|bactericid|myacide|antimicrob|antibacter", "Biocide"),
    (r"friction", "Friction reducer"),
    (r"demulsif", "Demulsifier"),
    (r"surfact|sufract|emulsif|wetting|flowback", "Surfactant"),
    (r"corrosion", "Corrosion inhibitor"),
    (r"scale", "Scale inhibitor"),
    (r"iron|chelat|sequest", "Iron control"),
    (r"clay|kcl", "Clay control"),
    (r"cross ?-?link", "Crosslinker"),
    (r"breaker", "Breaker"),
    (r"gel|viscosi", "Gelling agent"),
    (r"buffer|\bph\b", "Buffer"),
    (r"defoam|antifoam|anti-foam", "Defoamer"),
    (r"foam", "Foamer"),
    (r"energiz|nitrogen|carbon dioxide|\bco2\b|\bn2\b", "Energizer"),
    (r"divert", "Diverter"),
    (r"tracer", "Tracer"),
    (r"solvent|mutual", "Solvent"),
    (r"oxygen", "Oxygen scavenger"),
    (r"conductiv", "Conductivity enhancer"),
    (r"activator", "Activator"),
    (r"proppant|propping|sand", "Proppant"),
    (r"acid|spearhead", "Acid"),
    (r"carrier|base ?fluid|water", "Carrier"),
]
_PURPOSE_RES = [(re.compile(pattern), name) for pattern, name in PURPOSES]
WATER_CAS = "7732-18-5"
MIN_WATER_PCT = 20  # a job whose water rows are less of the fluid gives no mass estimate (an N2 / CO2 / oil carrier)
CAS_RE = r"^\d{2,7}-\d{2}-\d$"
# The most of the fluid one additive product plausibly makes up, % by mass. Measured on the 2026-11 files: per product
# and job, 99 % of biocides are under 0.14 %, friction reducers 0.41 %, corrosion inhibitors' median 0.003 %; the few
# filed above 2 % held 50-93 % of each purpose's estimated mass (shares of the product filed as shares of the fluid).
# Acid can be a large share (spearheads, acid jobs); the base fluid, proppant, an energizer and BC's multi-product
# listings ("Multiple") aren't capped.
MAX_ADDITIVE_PCT = 2.0
MAX_PRODUCT_PCT = {"Acid": 25.0, "Carrier": float("inf"), "Proppant": float("inf"), "Energizer": float("inf"),
                   "Multiple": float("inf")}


def _one_purpose(part):
    for pattern, name in _PURPOSE_RES:
        if pattern.search(part):
            return name
    return "Other"


def purpose_of(filed):
    """A filed purpose in the shared list (PURPOSES), "Multiple" when one filing names several (BC lists a product's
    purposes for each ingredient: "Corrosion Inhibitor; Biocide; ..."), None when it names none."""
    if not isinstance(filed, str):
        return None
    filed = filed.strip().lower()
    if not filed:
        return None
    names = {_one_purpose(part.strip()) for part in filed.split(";") if part.strip()}
    if len(names) > 1:
        return "Multiple"
    return names.pop()


def _cas(series):
    """The CAS number as filed when it is one; trade secrets (the words, or an HMIRC registry number: digits only) as
    "Trade secret"; anything else (Not Available, blank) missing."""
    filed = series.fillna("").astype(str).str.strip()
    out = filed.where(filed.str.match(CAS_RE), None)
    secret = filed.str.contains("secret|propriet|confidential", case=False) | filed.str.fullmatch(r"\d+")
    return out.mask(secret, "Trade secret")


def _chemicals(province, licence, job_date, purpose, filed, trade, supplier, ingredient, cas, pct, pct_additive,
               water_m3, source=None):
    """The frac_chemicals rows from aligned series: seq numbers each job's ingredients; mass from the job's water (its
    m3 x the ingredient's % / the water rows' %, in kg; none when water is under MIN_WATER_PCT of the fluid)."""
    out = pd.DataFrame({"province": province, "licence": licence.values, "job_date": job_date.values,
                        "purpose": purpose.values, "purpose_filed": text(filed).str.slice(0, 200).values,
                        "trade_name": text(trade).str.slice(0, 150).values,
                        "supplier": text(supplier).str.slice(0, 100).values,
                        "ingredient": text(ingredient).str.slice(0, 200).values, "cas": cas.values,
                        "pct_fluid": number(pct).values, "pct_additive": number(pct_additive).round(4).values,
                        "water_m3": number(water_m3).values})
    out = out.dropna(subset=["licence", "job_date"]).reset_index(drop=True)
    out["seq"] = out.groupby(["licence", "job_date"]).cumcount() + 1
    # water rows: CAS 7732-18-5, or named water (about half the carrier water is filed with no CAS number); an
    # additive's own water counts too, a fraction of a percent
    is_water = (out.cas == WATER_CAS) | out.ingredient.fillna("").str.contains(r"\bwater\b", case=False)
    water_pct = out.pct_fluid.where(is_water).groupby([out.licence, out.job_date]).transform("sum")
    # an additive product whose ingredients add up to more than its plausible share of the fluid was filed as their
    # share of the product (or the acid), not of the fluid: its share stays as filed, but it gives no mass
    product = [out.licence, out.job_date, out.purpose.fillna(""), out.trade_name.fillna("")]
    product_pct = out.pct_fluid.groupby(product).transform("sum")
    cap = out.purpose.map(MAX_PRODUCT_PCT).fillna(MAX_ADDITIVE_PCT)
    # a negative share (a filing slip) gives no mass
    usable = (water_pct >= MIN_WATER_PCT) & (out.water_m3 > 0) & (out.pct_fluid >= 0) & (product_pct <= cap)
    has_water = (water_pct >= MIN_WATER_PCT) & (out.water_m3 > 0)
    dead.note(source, out, has_water & (out.pct_fluid < 0), "mass_kg", "negative share of the fluid", "frac_chemicals")
    dead.note(source, out, has_water & (out.pct_fluid >= 0) & (product_pct > cap), "mass_kg",
              "product share implausible", "frac_chemicals", "its ingredients add up to more than its plausible share")
    out["mass_kg"] = (out.water_m3 * out.pct_fluid / water_pct * 1000).where(usable).round(1)
    out["pct_fluid"] = out.pct_fluid.round(6)
    return out.drop(columns="water_m3")


def _aer_chemicals(rows, water, source=None):
    """Every ingredient of each AER disclosure's latest submission (a resubmission repeats the job in full): carrier
    and proppant by component type, additives by their purpose. `water` = the jobs' water m3 by (licence, start date)."""
    key = ["Well_Licence_Number", "UWI", "Start_Date"]
    submitted = rows.Last_Submission_Date.fillna("")
    rows = rows[submitted == submitted.groupby([rows[k] for k in key]).transform("max")]
    kind = rows.Component_Type.fillna("").str.strip().str.lower()
    filed = rows.Additive_Purpose.where(kind == "additive", rows.Component_Type)
    licence = text(rows.Well_Licence_Number).str.zfill(7)
    job_date = iso_date(rows.Start_Date)
    job_water = pd.Series(list(zip(licence, job_date)), index=rows.index).map(water.to_dict())
    return _chemicals("AB", licence, job_date, filed.map(purpose_of), filed, rows.Component_Trade_Name,
                      rows.Component_Supplier_Name, rows.Ingredient_Name, _cas(rows["CAS#_HMIRC#"]),
                      rows.Concentration_HFF, rows.Concentration_Component, job_water, source)


def _bcer_chemicals(rows, source=None):
    """Every ingredient of each BC disclosure, its purpose sorted into the list (the filed text kept)."""
    water = number(rows["Total Water Volume (m^3)"])
    job_water = water.groupby([rows.wa_num, rows.frac_date]).transform("max")
    return _chemicals("BC", rows.wa_num, rows.frac_date, rows.Purpose.map(purpose_of), rows.Purpose,
                      rows["Trade Name"], rows.Supplier, rows["Ingredient Name"], _cas(rows["CAS Number"]),
                      rows["Ingredient Concentration in HF Fluid % by Mass"],
                      rows["Ingredient Percentage in Additive by % Mass"], job_water, source)


def chemical_checks(c, minimum):
    """The quality checks one source's frac_chemicals rows must pass."""
    return [quality.min_rows(c, minimum, "chemical rows"),
            quality.unique(c, ["province", "licence", "job_date", "seq"]),
            quality.share_filled(c, "purpose", 0.80),
            quality.not_negative(c, "mass_kg")]


class AERFracSource(PipelineSource):
    key = "aer_frac"
    name = "AER hydraulic fracturing water, proppant and chemicals"
    rules_version = 5  # 2: proppant unit slips dropped; 3: frac_chemicals; 4: implausible additive shares; 5: dead letters
    provinces = ("AB",)  # frac_chemicals is shared with BCER's disclosures (each replaces its own province)

    def fetch(self, previous):
        return {AER_FILE: (AER_URL, fetch(AER_URL, since=last_fetched(previous, AER_FILE), timeout=900))}

    def to_silver(self, raw):
        disclosures, chemicals = aer_tables(raw[AER_FILE], self)
        return {aer_frac_disclosures: disclosures, frac_chemicals: chemicals}, NO_LINKS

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
            *chemical_checks(tables[frac_chemicals], 200_000),
        ]


class BCERFracSource(PipelineSource):
    key = "bcer_frac"
    name = "BCER hydraulic fracturing disclosures and chemicals"
    rules_version = 6  # 2: frac_chemicals; 3: no mass from a negative share; 4: implausible additive shares; 5: dead letters; 6: repeated filings once
    provinces = ("BC",)  # frac_chemicals is shared with the AER's disclosures (each replaces its own province)

    def fetch(self, previous):
        return {BCER_FILE: (BCER_URL, fetch(BCER_URL, timeout=600))}  # APEX sends no Last-Modified: whole file each time

    def to_silver(self, raw):
        disclosures, chemicals = bcer_tables(raw[BCER_FILE], self)
        return {bcer_frac_disclosures: disclosures, frac_chemicals: chemicals}, NO_LINKS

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
            *chemical_checks(tables[frac_chemicals], 50_000),
        ]
