# The report's federal evidence sections: ECCC GHGRP reported emissions and federal grants and contributions.
import pandas as pd
from sqlalchemy import func, select
from ...db import federal_grants, get_engine, ghgrp_emissions, ghgrp_sources
from ...pipeline.step1_sources.petrinex_volumes import operator_volumes
from ...pipeline.step1_sources.ghgrp import SITE as GHGRP_SITE
from ...pipeline.step1_sources.grants import SITE as GRANTS_SITE
from .common import BBL_PER_M3, BOE_PER_10E3M3_GAS, PROVINCE_NAMES, _fmt, _published_names


# Medallion pipeline sources (silver tables), cited once per operator
GHGRP_YEARS = 5         # years of totals shown
GHGRP_FACILITIES = 3    # largest facilities named
MINED_OIL_SANDS_NAICS = "211142"  # GHGRP's "Mined oil sands extraction": mines and upgraders, absent from Petrinex volumes
GRANT_ROWS = 8          # agreements listed (largest first); the count and total cover all of them


def _facility_place(r):
    """Where a GHGRP facility is: its city, else its province's name (Alberta when that is missing too)."""
    if isinstance(r.city, str) and r.city:
        return r.city
    return PROVINCE_NAMES.get(r.province, "Alberta")


def _ghgrp_evidence(loaded, ba_codes, number, province=None, name_codes=None):
    """Reported greenhouse gas emissions of the Alberta, Saskatchewan and BC facilities whose reporting company is linked
    to these BA codes: yearly totals, the latest year's methane and sources, and the largest facilities. For a province
    report, the reporting companies come from the whole group (`name_codes`) and only `province`'s facilities count."""
    if not loaded:
        return "", {}
    lookup = ba_codes
    if name_codes is not None:
        lookup = name_codes
    names = []
    if lookup:
        names = _published_names("ghgrp", lookup)
    if not names:
        return ("Reported GHG emissions (ECCC GHGRP): no reporting company is linked to these BA codes (only "
                "facilities over the reporting threshold report, and names are linked by exact rules only)."), {}
    e = ghgrp_emissions.c
    with get_engine().connect() as conn:
        rows = pd.read_sql(select(e.ghgrp_id, e.year, e.province, e.facility_name, e.city, e.naics_code, e.total_co2e_t,
                                  e.ch4_co2e_t).where(e.company_legal_name.in_(names)), conn)
        latest_overall = conn.execute(select(func.max(e.year))).scalar()
    if province:
        rows = rows[rows.province == province]
        if rows.empty:
            return (f"Reported GHG emissions (ECCC GHGRP): no {PROVINCE_NAMES[province]} facility reported by "
                    f"{'; '.join(names)}."), {}
    source_id = f"GHGRP-{number}"
    provinces = [n for p, n in PROVINCE_NAMES.items() if (rows.province == p).any()] or [PROVINCE_NAMES["AB"]]
    if len(provinces) > 2:  # "Alberta, Saskatchewan and British Columbia"
        where = " and ".join([", ".join(provinces[:-1]), provinces[-1]])
    else:
        where = " and ".join(provinces)
    sources = {source_id: {"source": f"ECCC Greenhouse Gas Reporting Program, {where} facilities reported by "
                                     f"{'; '.join(names)}", "url": GHGRP_SITE, "retrieved_at": loaded["loaded_at"][:10]}}
    years = sorted(rows.year.unique())[-GHGRP_YEARS:]
    by_year = rows.groupby("year").agg(t=("total_co2e_t", "sum"), n=("ghgrp_id", "nunique"))
    trend = ", ".join(f"{y} {_fmt(by_year.t[y])} ({by_year.n[y]} facilities)" for y in years)
    latest = int(years[-1])  # a plain int: SQLite can't compare a numpy integer with a stored year
    now = rows[rows.year == latest]
    text = (f"Reported GHG emissions [{source_id}] (reported as: {'; '.join(names)}), tonnes CO2e: {trend}.")
    if latest != latest_overall:
        text += f" No facility reported for {latest_overall}."
    if latest - 1 in by_year.index and by_year.t[latest - 1] > 0:
        text += f" {latest} vs. {latest - 1}: {by_year.t[latest] / by_year.t[latest - 1] - 1:+.0%}."
    total = now.total_co2e_t.sum()
    other_provinces = ("SK", "BC")
    if province:
        other_provinces = ()  # a province report has only that province's facilities
    for other in other_provinces:
        part = now[now.province == other]
        if len(part):
            text += (f" Of {latest}'s total, {PROVINCE_NAMES[other]} facilities: {_fmt(part.total_co2e_t.sum())} "
                     f"({part.ghgrp_id.nunique()} facilities).")
    text += f" Methane in {latest}: {_fmt(now.ch4_co2e_t.sum())} t CO2e"
    if total:
        text += f" ({now.ch4_co2e_t.sum() / total:.1%} of the total)."
    else:
        text += "."
    # Indicative intensity: the reported facilities' CO2e over all of the codes' Petrinex production that year. Left out
    # when the facilities include oil sands mines or upgraders: their production isn't in Petrinex's public volumes
    mines = now[now.naics_code == MINED_OIL_SANDS_NAICS].ghgrp_id.nunique()
    prod = pd.DataFrame()
    if not mines:
        prod = operator_volumes(ba_codes, {"PROD"})
    if mines:
        if mines == 1:
            which = "is an oil sands mine or upgrader"
        else:
            which = "are oil sands mines or upgraders"
        text += (f" No intensity per boe: {mines} of these facilities {which} (GHGRP industry {MINED_OIL_SANDS_NAICS}, "
                 f"mined oil sands extraction), whose production isn't in Petrinex's public volumes.")
    if not prod.empty:
        prod = prod[(prod["production_month"].str[:4] == str(latest)) & prod["product_id"].isin(["OIL", "COND", "GAS"])]
    if not prod.empty and prod["production_month"].nunique() == 12:
        by_product = prod.groupby("product_id")["volume"].sum()
        boe = (by_product.get("OIL", 0) + by_product.get("COND", 0)) * BBL_PER_M3 + by_product.get("GAS", 0) * BOE_PER_10E3M3_GAS
        if boe and total:
            text += (f" Indicative intensity {latest}: {total / boe * 1000:.0f} kg CO2e per boe (these facilities' CO2e ÷ "
                     f"all Petrinex production of the same BA codes; the facilities can include plants that aren't "
                     f"production, e.g. upgraders or refineries, and exclude sites under the reporting threshold).")
    s = ghgrp_sources.c
    with get_engine().connect() as conn:
        by_source = pd.read_sql(select(s.source, s.total_co2e_t).where((s.year == latest) & s.ghgrp_id.in_(list(now.ghgrp_id))), conn)
    split = by_source.groupby("source").total_co2e_t.sum().sort_values(ascending=False)
    split = split[split > 0]
    if len(split):
        text += f" By source in {latest}: " + ", ".join(f"{k.lower()} {_fmt(v)}" for k, v in split.items()) + "."
    top = now.sort_values("total_co2e_t", ascending=False).head(GHGRP_FACILITIES)
    text += (f" Largest facilities in {latest}: " +
             "; ".join(f"{r.facility_name} ({_facility_place(r)}) {_fmt(r.total_co2e_t)}"
                       for r in top.itertuples()) + ".")
    return text, sources


def _grant_evidence(loaded, ba_codes, number):
    """Federal grants and contributions to these BA codes' companies: latest amendment of each agreement,
    employment programs left out, largest first."""
    if not loaded:
        return "", {}
    names = []
    if ba_codes:
        names = _published_names("federal_grants", ba_codes)
    g = federal_grants.c
    rows = pd.DataFrame()
    with get_engine().connect() as conn:
        if names:
            rows = pd.read_sql(select(g.recipient_legal_name, g.department, g.program, g.title, g.value, g.start_date,
                                      g.end_date).where(g.recipient_legal_name.in_(names) & (g.relevant == 1)), conn)
    if rows.empty:
        return "Federal funding: no federal grant or contribution agreements found under these operators' names.", {}
    source_id = f"GRANTS-{number}"
    sources = {source_id: {"source": f"Government of Canada grants and contributions, recipients: "
                                     f"{'; '.join(sorted(rows.recipient_legal_name.unique()))}",
                           "url": GRANTS_SITE, "retrieved_at": loaded["loaded_at"][:10]}}
    # Missing values arrive as None or NaN (NaN is truthy, so `or` alone doesn't catch it)
    rows = rows.astype(object).where(rows.notna(), None).sort_values("value", ascending=False)
    lines = [f"- {r.start_date or 'undated'}: {r.program or 'program not named'} ({r.department}): "
             f"{(r.title or 'untitled')[:120]}; ${_fmt(r.value)}" for r in rows.head(GRANT_ROWS).itertuples()]
    more = ""
    if len(rows) > GRANT_ROWS:
        more = f"\n(and {len(rows) - GRANT_ROWS} smaller agreements)"
    return (f"Federal funding [{source_id}]: {len(rows)} agreements, ${_fmt(rows.value.sum())} in total, "
            f"{rows.start_date.min()} to {rows.start_date.max()}. Company-wide: the agreements carry no project "
            f"location, so some can be outside Alberta or outside upstream (e.g. refining, ethanol); only the title "
            f"says where:\n" + "\n".join(lines) + more), sources
