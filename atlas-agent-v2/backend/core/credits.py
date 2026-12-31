"""Who to credit for each export, and on what terms (the API sends it with every file: routes/api.py).

SOURCES: each publisher with its credit line and its terms; EXPORT_SOURCES: the publishers whose data each export
holds (tests/test_api.py checks every export the API serves is listed, so a new export can't go out uncredited).
Terms as recorded in CLAUDE.md "Licences" (2026-12-31: Atlas is non-profit, for non-commercial use): Petrinex and
Alberta land sales may go outside Chirality with acknowledgement; AER, BCER and BC land sales are internal use only
until they agree. Credit lines use plain hyphens: HTTP headers carry Latin-1 only."""

SOURCES = {
    "petrinex": {"name": "Petrinex",
                 "credit": "Contains data from Petrinex. (c) Government of Alberta.",
                 "terms": "Crown copyright: non-commercial use with acknowledgement.", "outside": True},
    "aer": {"name": "Alberta Energy Regulator",
            "credit": "Contains data from the Alberta Energy Regulator.",
            "terms": "Internal use with attribution; outside Chirality needs the AER's permission.", "outside": False},
    "bcer": {"name": "BC Energy Regulator",
             "credit": "Contains data from the BC Energy Regulator.",
             "terms": "Internal use, credited; outside Chirality needs the Province of BC's permission.",
             "outside": False},
    "saskatchewan": {"name": "Government of Saskatchewan",
                     "credit": "Contains information from the Government of Saskatchewan, used under the Standard "
                               "Unrestricted Use Data Licence v2.0.",
                     "terms": "Standard Unrestricted Use Data Licence v2.0.", "outside": True},
    "ogl_canada": {"name": "Government of Canada (GHGRP, grants)",
                   "credit": "Contains information licensed under the Open Government Licence - Canada.",
                   "terms": "Open Government Licence - Canada.", "outside": True},
    "ab_land_sales": {"name": "Government of Alberta (Crown land sales)",
                      "credit": "Contains Crown land sale data from the Government of Alberta.",
                      "terms": "Non-commercial use with credit.", "outside": True},
    "bc_land_sales": {"name": "Province of British Columbia (Crown land sales)",
                      "credit": "Contains Crown petroleum and natural gas sale results from the Province of British "
                                "Columbia.",
                      "terms": "Internal use; outside Chirality needs the Province's permission.", "outside": False},
}

_FILED_BC = ["bc_frac_treatments", "bc_perforations", "bc_completion_events", "bc_well_status_history",
             "bc_zone_status_history", "bc_aof_tests", "bc_aof_rates", "bc_pressure_surveys", "bc_dsts", "bc_pay_zones",
             "bc_cores", "bc_abandonment_plugs", "bc_water_analyses", "bc_gas_analyses", "bc_oil_analyses",
             "bc_logs_run"]

EXPORT_SOURCES = {
    "operators_monthly": ["petrinex", "bcer", "aer"],          # volumes; spuds; AER releases, BC pipeline incidents
    "facilities_monthly": ["petrinex", "bcer"],
    "operators_yearly": ["petrinex", "bcer", "aer", "ogl_canada"],   # + GHGRP emissions and federal grants
    "wells": ["petrinex", "bcer"],
    "facilities": ["petrinex", "bcer"],
    "deals": ["petrinex", "bcer"],
    "incidents": ["aer", "bcer"],
    "well_transfers": ["petrinex", "bcer", "aer"],              # + AER pipeline counts
    "transfer_pipelines": ["aer", "petrinex"],
    "linked_wells": ["aer", "bcer", "petrinex"],
    "linked_well_production": ["petrinex", "bcer"],
    "linked_incidents": ["aer"],
    "linked_inactive": ["aer", "bcer"],
    "linked_transfers": ["petrinex", "bcer", "aer"],
    "frac_jobs": ["aer", "bcer"],
    "frac_chemicals": ["aer", "bcer"],
    "frac_products": ["aer", "bcer"],
    "bc_well_metrics": ["bcer"],
    "bc_frac_stages": ["bcer"],
    "bc_casings": ["bcer"],
    **{name: ["bcer"] for name in _FILED_BC},
    "aer_frac_water_sources": ["aer"],
    "land_sales": ["ab_land_sales", "saskatchewan", "bc_land_sales"],
    "operator_summary": ["petrinex", "bcer", "aer", "saskatchewan", "ogl_canada"],
    "company_summary": ["petrinex", "bcer", "aer", "saskatchewan", "ogl_canada"],
}

# Chirality's target list (business_context/): confidential, never served by the API
NOT_SERVED = {"targets_monthly", "target_operators", "target_companies"}


def sources_of(export_key):
    """The publishers an export holds data from, each {key, name, credit, terms, outside}; [] when unknown."""
    return [{"key": key, **SOURCES[key]} for key in EXPORT_SOURCES.get(export_key, [])]


def credit_line(export_key):
    """The export's credit lines joined in one line (the X-Atlas-Credit header)."""
    return " ".join(source["credit"] for source in sources_of(export_key))


def outside_ok(export_key):
    """True when every publisher in the export allows use outside Chirality (none does for AER / BCER data)."""
    sources = sources_of(export_key)
    return bool(sources) and all(source["outside"] for source in sources)
