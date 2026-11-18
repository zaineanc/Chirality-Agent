import io
from datetime import date
from urllib.parse import quote
import pandas as pd
from ...db import ghgrp_emissions, ghgrp_sources
from ..common import quality
from ..common.base import PipelineSource
from ..common.bronze import fetch, last_fetched
from ..common.companies import ba_code_index, link
from ..common.silver import text, number, business_number, column

# ECCC Greenhouse Gas Reporting Program (GHGRP): emissions reported by every Canadian facility over the reporting
# threshold, from 2004, in two CSVs on ECCC's Data Mart (UTF-8 with a BOM, bilingual headers; the by-source file
# only starts in 2022). Open Government Licence – Canada. Silver keeps Alberta, Saskatchewan and British Columbia facilities
# (Saskatchewan since 2026-10-02, as Atlas covers its production too).

FOLDER = "/substances/monitor/greenhouse-gas-reporting-program-ghgrp-facility-greenhouse-gas-ghg-data/"
FILE_API = "https://data-donnees.az.ec.gc.ca/api/file?path="
BY_GAS = "PDGES-GHGRP-GHGEmissionsGES-2004-Present.csv"
BY_SOURCE = "PDGES-GHGRP-GHGEmissionsSourcesGES-2022-Present.csv"
SITE = "https://open.canada.ca/data/en/dataset/a8ba14b7-7f23-462a-bdbb-83b0ef629823"

# The by-source file's codes as readable labels
SOURCE_LABELS = {
    "EC_GeneralStationaryCombustionEmissions": "Stationary combustion",
    "EC_OnSiteTransportationEmissions": "On-site transportation",
    "EC_FugitiveEmissions": "Fugitive",
    "EC_FlaringEmissions": "Flaring",
    "EC_VentingEmissions": "Venting",
    "EC_IndustrialProcessEmissions": "Industrial process",
    "EC_WasteEmissions": "Waste",
    "EC_WastewaterEmissions": "Wastewater",
    "EC_CO2BiomassCombustion": "CO2 from biomass",
}
PROVINCES = {"Alberta": "AB", "Saskatchewan": "SK", "British Columbia": "BC"}  # as the file names them: our province codes
OIL_AND_GAS_NAICS = ("211", "486")  # oil and gas extraction, pipelines: the share the link check measures


def _read(content):
    return pd.read_csv(io.BytesIO(content), dtype=str, encoding="utf-8-sig", low_memory=False)


def _facility_columns(df):
    """The identity columns both files share, as silver columns."""
    return pd.DataFrame({
        "ghgrp_id": text(df[column(df, "GHGRP ID No.")]),
        "year": number(df[column(df, "Reference Year")]).astype("Int64"),
        "province": text(df[column(df, "Facility Province or Territory")]),
    })


class GHGRPSource(PipelineSource):
    key = "ghgrp"
    name = "ECCC Greenhouse Gas Reporting Program"
    rules_version = 3  # 2: Saskatchewan facilities kept too (province column); 3: British Columbia too

    def fetch(self, previous):
        out = {}
        for name in (BY_GAS, BY_SOURCE):
            url = FILE_API + quote(FOLDER + name)
            out[name] = (url, fetch(url, since=last_fetched(previous, name), timeout=300))
        return out

    def to_silver(self, raw):
        gas = _read(raw[BY_GAS])
        ids = _facility_columns(gas)
        emissions = pd.DataFrame({
            "ghgrp_id": ids.ghgrp_id, "year": ids.year, "province": ids.province.map(PROVINCES),
            "facility_name": text(gas[column(gas, "Facility Name")]),
            "city": text(gas[column(gas, "Facility City")]),
            "latitude": number(gas["Latitude"]), "longitude": number(gas["Longitude"]),
            "npri_id": text(gas[column(gas, "Facility NPRI ID")]),
            "naics_code": text(gas[column(gas, "Facility NAICS Code /")]),
            "naics_description": text(gas[column(gas, "English Facility NAICS")]),
            "company_legal_name": text(gas[column(gas, "Reporting Company Legal Name")]),
            "company_trade_name": text(gas[column(gas, "Reporting Company Trade Name")]),
            "business_number": business_number(gas[column(gas, "Reporting Company Business Number")]),
            "co2_t": number(gas["CO2 (tonnes)"]),
            "ch4_t": number(gas["CH4 (tonnes)"]),
            "ch4_co2e_t": number(gas[column(gas, "CH4 (tonnes CO2e")]),
            "n2o_co2e_t": number(gas[column(gas, "N2O (tonnes CO2e")]),
            "total_co2e_t": number(gas[column(gas, "Total Emissions (tonnes CO2e)")]),
        })[ids.province.isin(PROVINCES)]

        src = _read(raw[BY_SOURCE])
        src_ids = _facility_columns(src)
        codes = text(src[column(src, "Emission Source")])
        sources = pd.DataFrame({
            "ghgrp_id": src_ids.ghgrp_id, "year": src_ids.year,
            "source": codes.map(SOURCE_LABELS).fillna(codes),  # a new code stays visible as itself
            "ch4_co2e_t": number(src[column(src, "CH4 (tonnes CO2e")]),
            "total_co2e_t": number(src[column(src, "Total Emissions from Source")]),
        })[src_ids.province.isin(PROVINCES)]
        # Some facilities report only a facility total, with no source breakdown (their total is in the by-gas file)
        dropped = int(sources.source.isna().sum())
        sources = sources[sources.source.notna()]
        sources.attrs["dropped_without_source"] = dropped

        companies = emissions[["company_legal_name", "business_number"]].rename(
            columns={"company_legal_name": "published_name"}).dropna(subset=["published_name"])
        return {ghgrp_emissions: emissions, ghgrp_sources: sources}, link(companies, ba_code_index())

    def checks(self, tables, links):
        emissions, sources = tables[ghgrp_emissions], tables[ghgrp_sources]
        latest = 0
        if len(emissions):
            latest = emissions.year.max()
        oil_gas = emissions[(emissions.year == latest) & emissions.naics_code.str.startswith(OIL_AND_GAS_NAICS, na=False)]
        linked_names = set(links[links.ba_code.notna()].published_name)
        # share of the latest year's oil and gas emissions whose company is linked to a BA code (0 with none)
        linked_share = 0.0
        total = oil_gas.total_co2e_t.sum()
        if len(oil_gas) and total:
            linked_share = oil_gas[oil_gas.company_legal_name.isin(linked_names)].total_co2e_t.sum() / total
        return [
            quality.min_rows(emissions[emissions.province == "AB"], 5_000, "Alberta facility-years"),
            quality.min_rows(emissions[emissions.province == "SK"], 500, "Saskatchewan facility-years"),
            quality.min_rows(emissions[emissions.province == "BC"], 200, "British Columbia facility-years"),
            quality.min_rows(sources, 1_500, "source rows"),
            quality.unique(emissions, ["ghgrp_id", "year"]),
            quality.unique(sources, ["ghgrp_id", "year", "source"]),
            quality.Check("source rows without an emission source (dropped)", "pass",
                          str(sources.attrs.get("dropped_without_source", 0)), "facility total only; kept in the by-gas table"),
            quality.share_filled(emissions, "total_co2e_t", 0.95),
            quality.share_filled(emissions, "business_number", 0.95),
            quality.not_negative(emissions, "total_co2e_t"),
            quality.at_least(int(latest), date.today().year - 3, "latest reporting year",
                             "ECCC publishes each year's data about 19 months later"),
            quality.at_least(float(linked_share), 0.40, "oil & gas CO2e linked to a BA code",
                             "exact name rules only; subsidiaries and partnerships need the companies table"),
        ]
