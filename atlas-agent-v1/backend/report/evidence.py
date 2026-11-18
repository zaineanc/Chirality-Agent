# The report's evidence: picks the operators, expands each to its company group, and puts the sections together
# (one module per data provider in report/sections/) under a preamble that states the evidence's rules once.
from datetime import date
import pandas as pd
from sqlalchemy import select
from ..core.targets import TARGET_LIST_FILES, load_target_operators, search_term  # noqa: F401 (used by run.py, web)
from ..db import get_engine, loads, companies, volumes
from ..core.provinces import PROVINCES, code_province, province_name
from ..pipeline.step1_sources.aer import DATASETS as AER_DATASETS, load_record as aer_load_record
from ..pipeline.step1_sources.petrinex_reference import REPORTS_BY_TITLE, BA_TITLE, FACILITY_TITLE, TABLES_SOURCE, normalize
from ..pipeline.step1_sources.petrinex_volumes import load_manifest, operator_names as load_operator_names
from .sections.common import _loads_record, _silver_loaded
from .sections.petrinex import (_ba_evidence, _facility_evidence, _volume_evidence, _emissions_evidence,
                                _transfer_evidence, _well_evidence)
from .sections.aer import _aer_evidence, _insitu_evidence
from .sections.bcer import bc_evidence
from .sections.federal import _ghgrp_evidence, _grant_evidence
# Also reached through this module by the tests
from .sections.common import _fmt, _published_names  # noqa: F401
from .sections.petrinex import BCER_SITE, TRANSFERS_SITE, WELLS_SITE  # noqa: F401
from .sections.aer import INSITU_SITE, INSITU_TOPICS, INSITU_CHARS  # noqa: F401
from .sections.federal import GHGRP_SITE, GRANTS_SITE  # noqa: F401

# The emailed report's searches are the same every time, so they run here, in Python, and the LLM gets
# all the evidence in a single request. Letting the agent search took one request per search round,
# more than free OpenRouter models' rate limits allow. Every number the report needs (counts, totals,
# ratios, changes) is computed here too: LLMs are unreliable at arithmetic over raw rows.


def load_report_operators(count):
    """The first `count` operators of the target list, in file order (the report's default choice)."""
    return load_target_operators()[:count]


def pick_operators(names, limit):
    """The target-list rows for these operator names, in the order given. Raises ValueError for a name that
    isn't on the list or for more than `limit` names."""
    if len(names) > limit:
        noun = "operators"
        if limit == 1:
            noun = "operator"
        raise ValueError(f"Choose at most {limit} {noun} (got {len(names)})")
    by_name = {op["name"]: op for op in load_target_operators()}
    unknown = [n for n in names if n not in by_name]
    if unknown:
        raise ValueError(f"Not on the target list: {', '.join(unknown)}")
    return [by_name[n] for n in dict.fromkeys(names)]  # dict.fromkeys drops repeats, keeps order


def _company_group(ba_codes):
    """(every BA code in these codes' company groups, a line naming the members). Groups come from the confirmed
    links in reference/company_review.csv (companies table): a parent, its subsidiaries and the companies merged into
    it. Codes with no confirmed links stay as they are, with no line."""
    if not ba_codes:
        return set(), ""
    c = companies.c
    with get_engine().connect() as conn:
        groups = {g for (g,) in conn.execute(select(c.group_company_id).where(c.main_ba_code.in_(sorted(ba_codes))))}
        members = pd.DataFrame()
        if groups:
            members = pd.read_sql(select(c.main_ba_code, c.name, c.parent_company_id, c.relation, c.since,
                                         c.group_company_id).where(c.group_company_id.in_(sorted(groups))), conn)
    if members.empty or members.parent_company_id.isna().all():
        return set(ba_codes), ""  # no confirmed links: each code is its own company
    codes = set(ba_codes) | set(members.main_ba_code.dropna())
    with get_engine().connect() as conn:
        reporting = {code for (code,) in conn.execute(select(volumes.c.operator_ba_id).distinct()
                                                      .where(volumes.c.operator_ba_id.in_(sorted(codes))))}
    # Companies merged in before the data starts (no volumes since 2022; mostly from Petrinex's amalgamation records)
    # still count in every total, but are only listed by code, to keep the prompt lean
    earlier = members[(members.relation == "successor") & ~members.main_ba_code.isin(reporting)]
    members = members[~members.main_ba_code.isin(earlier.main_ba_code)]
    parents = members.relation.isna()
    described = []
    for m in pd.concat([members[parents], members[~parents].sort_values("name")]).itertuples():
        if pd.isna(m.relation):
            described.append(f"{m.main_ba_code} {m.name} (parent)")
        else:
            since = ""
            if isinstance(m.since, str) and m.since:
                since = f" since {m.since}"
            if m.relation == "same company":  # the company's own code in another province
                described.append(f"{m.main_ba_code} {m.name} (its {province_name(m.main_ba_code)} code, for {m.parent_company_id[3:]})")
            else:
                described.append(f"{m.main_ba_code} {m.name} ({m.relation} of {m.parent_company_id[3:]}{since})")
    if len(earlier):
        described.append(f"and {len(earlier)} companies merged in earlier, with no volumes since 2022: "
                         + ", ".join(sorted(earlier.main_ba_code)))
    return codes, (f"Company group (our confirmed company links and Petrinex's official amalgamation records, not a "
                   f"source): every number below covers these {len(codes)} BA codes together: "
                   + "; ".join(described) + ".")


def _operator_ba_codes(operator, term, operator_names):
    """The target list's BA code if given, else every BA code whose Petrinex operator name contains the search term."""
    if operator["ba_code"]:
        return {normalize(operator["ba_code"])}
    return {ba for ba, name in operator_names.items() if term in normalize(name)}


def petrinex_retrieved():
    """The date the Petrinex reference lists in the database were downloaded, or None if they aren't there."""
    with get_engine().connect() as conn:
        row = conn.execute(select(loads.c.loaded_at).where(loads.c.source == TABLES_SOURCE)).first()
    if not row:
        return None
    return row.loaded_at[:10]


def _pipeline_preamble(ghgrp_loaded, grants_loaded, transfers_loaded=None, wells_loaded=None):
    """The preamble's lines for the medallion pipeline sources."""
    text = ""
    if ghgrp_loaded:
        text += ("\nReported GHG emissions come from ECCC's Greenhouse Gas Reporting Program: measured or estimated "
                 "emissions that facilities over the reporting threshold report each year (published about 19 months "
                 "later), in tonnes CO2e. They cover only those facilities, so an operator's total understates its "
                 "footprint; the breakdown by source (combustion, flaring, venting, fugitive...) starts in 2022. "
                 "Reporting companies are linked to Petrinex operators by exact name, so subsidiaries and partnerships "
                 "reporting under their own names can be missing.")
    if grants_loaded:
        text += ("\nFederal funding comes from the Government of Canada's disclosure of grants and contributions: one "
                 "line per agreement at its latest amended total, with employment programs (such as Canada Summer Jobs) "
                 "left out. Agreement values are what the government committed, not necessarily what was paid.")
    if transfers_loaded:
        text += ("\nAcquisitions and divestitures come from Petrinex's facility operator history: facilities that "
                 "changed operator, counted by month. Many facilities moving from one operator to another in the same "
                 "month is a deal: \"merger\" when the seller's company was amalgamated into the buyer, \"asset "
                 "transfer\" when the seller carries on (an asset sale). Moves within a company group are left out. "
                 "Facility counts include inactive facilities, so they show a deal's size, not its production.")
    if wells_loaded:
        text += (f"\nWells come from Petrinex's well infrastructure list (retrieved {wells_loaded['loaded_at'][:10]}): one "
                 "entry per well event (a completed zone of a wellbore; a recompleted wellbore counts again), counted "
                 "under its current licensee, with its current status. Producing = flowing, pumping or gas lift. "
                 "Producing areas are Petrinex fields (BC: the regulator's areas; BC horizontal wells are judged by "
                 "'HZ' in the well name). A pool is usually named for its formation, so single-zone wells "
                 "show the producing zone; commingled wells produce from several zones reported together, so theirs "
                 "is not given. Drilling counts wellbores by spud date (the start of drilling).")
    return text


def _scope(province):
    """The preamble's SCOPE: every province Atlas covers, or the one a report is restricted to."""
    if not province:
        return ("\nSCOPE: production, water, injection, flaring and venting volumes, wells and drilling, acquisitions "
                "(facilities changing operator) and GHGRP emissions cover ALBERTA, SASKATCHEWAN AND BRITISH COLUMBIA "
                "(Petrinex runs the first two registries, the BC Energy Regulator the third); where a company reports in "
                "several, totals are combined and each province's part is given. British Columbia volumes are credited to "
                "each well's current operator (BCER publishes no operator history per well). Everything else (the facility "
                "list, AER licences, releases and inactive wells, AER presentations) covers ALBERTA ONLY; BC spills and "
                "inactive wells aren't in the data. Manitoba and US operations are never included. Federal funding is "
                "company-wide.")
    name = PROVINCES[province].upper()
    text = (f"\nSCOPE: this report covers {name} ONLY. Every figure below is for the company group's {PROVINCES[province]} "
            f"BA codes (listed under each operator) and, for GHGRP emissions, its facilities in {PROVINCES[province]}. "
            f"Operations in the other provinces are left out on purpose: never describe these figures as the whole "
            f"company. Federal funding is the exception: it is company-wide (agreements have no location).")
    if province == "AB":
        text += " AER licences, releases, inactive wells and AER presentations are Alberta's and are included."
    else:
        text += (" The Petrinex facility list and AER data (licences, releases, inactive wells, presentations) cover "
                 "Alberta only, so they aren't part of this report.")
    if province == "BC":
        text += (" British Columbia volumes are credited to each well's current operator (BCER publishes no operator "
                 "history per well); BC spills and inactive wells aren't in the data.")
    return text


def operator_provinces(operator, operator_names=None):
    """The provinces a target operator's company group has data in: those where its codes report volumes, plus Alberta
    whenever the group has an Alberta code (AER data). A province report can be written for these only."""
    if operator_names is None:
        operator_names = {}  # no Petrinex volumes stored: no operator names to search
        if load_manifest():
            operator_names = load_operator_names()
    codes, _ = _company_group(_operator_ba_codes(operator, search_term(operator["name"]), operator_names))
    if not codes:
        return []
    with get_engine().connect() as conn:
        reporting = {p for (p,) in conn.execute(select(volumes.c.province).distinct()
                                                .where(volumes.c.operator_ba_id.in_(sorted(codes))))}
    if any(code_province(c) == "AB" for c in codes):
        reporting.add("AB")
    return [p for p in PROVINCES if p in reporting]


def _preamble(retrieved, stored, aer_loads, province=None):
    """What the evidence's rows and numbers are, said once instead of once per operator."""
    text = (f"Petrinex reference lists retrieved {retrieved}. Rows are cited by their code, [BA-<BA code>] or "
            f"[FAC-<facility code>], followed by the rest of the row. BA row columns: "
            f"{REPORTS_BY_TITLE[BA_TITLE]['columns']}. Facility row columns: {REPORTS_BY_TITLE[FACILITY_TITLE]['columns']}.")
    if stored:
        text += (f"\nProduction and water volumes are computed by us from Petrinex volumetric data ({min(stored)} to "
                 f"{max(stored)}). They exclude experimental/confidential volumes, so totals may understate. Rounded to "
                 f"3 significant figures (k = thousand, M = million). Water/oil ratio = water produced ÷ oil. "
                 f"Flared, vented and fuel gas are natural-gas volumes reported to Petrinex: indicators of emissions, "
                 f"not emissions measurements; the share = (flared + vented) ÷ gas produced.")
    if any(aer_loads.values()) and province in (None, "AB"):  # AER data is Alberta's: not in an SK or BC report
        dates = sorted(r["loaded_at"][:10] for r in aer_loads.values() if r)
        retrieved_span = dates[0]
        if dates[-1] != dates[0]:
            retrieved_span += f" to {dates[-1]}"
        text += (f"\nAER data (retrieved {retrieved_span}" +
                 "): counts are totals computed by us from every row for the operator's BA codes. Releases are "
                 "attributed to the licensee at the time, so assets acquired later stay under the previous owner's code.")
    text += ("\nWhere an operator has a company group (a parent with its subsidiaries and the companies merged into it, "
             "from our confirmed company links), every count and total covers all of the group's BA codes together, "
             "including a merged company's history before the merger (pro forma). Facilities are counted by the "
             "facility's operator code.")
    text += _scope(province)
    text += ("\nReading the numbers: 'Last 12 months' rows are the current picture; calendar years marked 'partial' "
             "are incomplete, so don't compare them with full years. For thermal (steam) operations most produced "
             "water is returned steam, so the steam-oil ratio says more than the water/oil ratio. Release rates per "
             "1,000 well licences compare integrity records across operators of different sizes. AER failure-type and "
             "cause labels (e.g. 'VF-GSPIssue', 'CI-MultiMechanism') are AER's own category codes: quote them as given, "
             "don't expand the abbreviations.")
    return text


def build_report_evidence(operators, province=None):
    """(evidence text for the LLM, {source_id: citation info}) for the report's operators; `province` ("AB", "SK" or
    "BC") restricts it to that province's BA codes and GHGRP facilities (None = every province)."""
    retrieved = petrinex_retrieved()
    stored = load_manifest()
    operator_names = {}
    if stored:
        operator_names = load_operator_names()
    aer_loads = {key: aer_load_record(key) for key in AER_DATASETS}
    ghgrp_loaded, grants_loaded = _silver_loaded("ghgrp"), _silver_loaded("federal_grants")
    transfers_loaded = _loads_record("facility_transfers")  # a gold table
    wells_loaded = _silver_loaded("petrinex_well_infrastructure")
    today = date.today()

    blocks, sources = [_preamble(retrieved, stored, aer_loads, province)
                       + _pipeline_preamble(ghgrp_loaded, grants_loaded, transfers_loaded, wells_loaded)], {}
    for number, operator in enumerate(operators, start=1):
        term = search_term(operator["name"])
        group_codes, group_line = _company_group(_operator_ba_codes(operator, term, operator_names))
        ba_codes = group_codes
        if province:
            ba_codes = {c for c in group_codes if code_province(c) == province}
        sections = [f'## {operator["name"]} (searched as "{term}")']
        if group_line:
            sections.append(group_line)
        if province:
            sections.append(f"This report: {PROVINCES[province]} only, the group's {PROVINCES[province]} BA codes: "
                            + (", ".join(sorted(ba_codes)) or "none") + ".")
        if operator["notes"]:
            sections.append(f"Our notes (target list, not a source): {operator['notes']}")
        # Alberta's own sources (the Petrinex facility list, AER data, AER presentations) are left out of a
        # Saskatchewan or British Columbia report instead of saying "none" for codes they can't have
        alberta = province in (None, "AB")

        def skip(section):
            """An Alberta-only section's evidence; nothing in another province's report."""
            if not alberta:
                return "", {}
            return section()

        for text, found in (_ba_evidence(ba_codes, term, retrieved),
                            skip(lambda: _facility_evidence(ba_codes, number, retrieved)),
                            _volume_evidence(stored, operator_names, ba_codes, operator, term, number),
                            _emissions_evidence(stored, operator_names, ba_codes, number),
                            skip(lambda: _aer_evidence(aer_loads, ba_codes, number, today)),
                            _well_evidence(wells_loaded, ba_codes, number, today),
                            bc_evidence(ba_codes, number, today),
                            skip(lambda: _insitu_evidence(ba_codes, number)),
                            _ghgrp_evidence(ghgrp_loaded, ba_codes, number, province=province, name_codes=group_codes),
                            _grant_evidence(grants_loaded, group_codes, number),
                            _transfer_evidence(transfers_loaded, ba_codes, number, today)):
            if text:
                sections.append(text)
            sources.update(found)
        blocks.append("\n\n".join(sections))
    return "\n\n".join(blocks), sources
