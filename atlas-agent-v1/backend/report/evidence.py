# The report's evidence: picks the operators, expands each to its company group, and puts the sections together
# (one module per data provider in report/sections/) under a preamble that states the evidence's rules once.
from datetime import date
import pandas as pd
from sqlalchemy import select
from ..targets import TARGET_LIST_FILES, load_target_operators, search_term  # noqa: F401 (used by run.py, web)
from ..db import get_engine, loads, companies, volumes
from ..provinces import province_name
from ..pipeline.sources.aer import DATASETS as AER_DATASETS, load_record as aer_load_record
from ..pipeline.sources.petrinex_reference import REPORTS_BY_TITLE, BA_TITLE, FACILITY_TITLE, TABLES_SOURCE, normalize
from ..pipeline.sources.petrinex_volumes import load_manifest, operator_names as load_operator_names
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
        raise ValueError(f"Choose at most {limit} operator{'' if limit == 1 else 's'} (got {len(names)})")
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
        members = pd.read_sql(select(c.main_ba_code, c.name, c.parent_company_id, c.relation, c.since, c.group_company_id)
                              .where(c.group_company_id.in_(sorted(groups))), conn) if groups else pd.DataFrame()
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
            since = f" since {m.since}" if isinstance(m.since, str) and m.since else ""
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
    return row.loaded_at[:10] if row else None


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


def _preamble(retrieved, stored, aer_loads):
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
    if any(aer_loads.values()):
        dates = sorted(r["loaded_at"][:10] for r in aer_loads.values() if r)
        text += (f"\nAER data (retrieved {dates[0]}" + (f" to {dates[-1]}" if dates[-1] != dates[0] else "") +
                 "): counts are totals computed by us from every row for the operator's BA codes. Releases are "
                 "attributed to the licensee at the time, so assets acquired later stay under the previous owner's code.")
    text += ("\nWhere an operator has a company group (a parent with its subsidiaries and the companies merged into it, "
             "from our confirmed company links), every count and total covers all of the group's BA codes together, "
             "including a merged company's history before the merger (pro forma). Facilities are counted by the "
             "facility's operator code.")
    text += ("\nSCOPE: production, water, injection, flaring and venting volumes, wells and drilling, acquisitions "
             "(facilities changing operator) and GHGRP emissions cover ALBERTA, SASKATCHEWAN AND BRITISH COLUMBIA "
             "(Petrinex runs the first two registries, the BC Energy Regulator the third); where a company reports in "
             "several, totals are combined and each province's part is given. British Columbia volumes are credited to "
             "each well's current operator (BCER publishes no operator history per well). Everything else (the facility "
             "list, AER licences, releases and inactive wells, AER presentations) covers ALBERTA ONLY; BC spills and "
             "inactive wells aren't in the data. Manitoba and US operations are never included. Federal funding is "
             "company-wide."
             "\nReading the numbers: 'Last 12 months' rows are the current picture; calendar years marked 'partial' "
             "are incomplete, so don't compare them with full years. For thermal (steam) operations most produced "
             "water is returned steam, so the steam-oil ratio says more than the water/oil ratio. Release rates per "
             "1,000 well licences compare integrity records across operators of different sizes. AER failure-type and "
             "cause labels (e.g. 'VF-GSPIssue', 'CI-MultiMechanism') are AER's own category codes: quote them as given, "
             "don't expand the abbreviations.")
    return text


def build_report_evidence(operators):
    """(evidence text for the LLM, {source_id: citation info}) for the report's operators."""
    retrieved = petrinex_retrieved()
    stored = load_manifest()
    operator_names = load_operator_names() if stored else {}
    aer_loads = {key: aer_load_record(key) for key in AER_DATASETS}
    ghgrp_loaded, grants_loaded = _silver_loaded("ghgrp"), _silver_loaded("federal_grants")
    transfers_loaded = _loads_record("facility_transfers")  # a gold table
    wells_loaded = _silver_loaded("petrinex_well_infrastructure")
    today = date.today()

    blocks, sources = [_preamble(retrieved, stored, aer_loads)
                       + _pipeline_preamble(ghgrp_loaded, grants_loaded, transfers_loaded, wells_loaded)], {}
    for number, operator in enumerate(operators, start=1):
        term = search_term(operator["name"])
        ba_codes, group_line = _company_group(_operator_ba_codes(operator, term, operator_names))
        sections = [f'## {operator["name"]} (searched as "{term}")']
        if group_line:
            sections.append(group_line)
        if operator["notes"]:
            sections.append(f"Our notes (target list, not a source): {operator['notes']}")
        for text, found in (_ba_evidence(ba_codes, term, retrieved),
                            _facility_evidence(ba_codes, number, retrieved),
                            _volume_evidence(stored, operator_names, ba_codes, operator, term, number),
                            _emissions_evidence(stored, operator_names, ba_codes, number),
                            _aer_evidence(aer_loads, ba_codes, number, today),
                            _well_evidence(wells_loaded, ba_codes, number, today),
                            bc_evidence(ba_codes, number, today),
                            _insitu_evidence(ba_codes, number),
                            _ghgrp_evidence(ghgrp_loaded, ba_codes, number),
                            _grant_evidence(grants_loaded, ba_codes, number),
                            _transfer_evidence(transfers_loaded, ba_codes, number, today)):
            if text:
                sections.append(text)
            sources.update(found)
        blocks.append("\n\n".join(sections))
    return "\n\n".join(blocks), sources
