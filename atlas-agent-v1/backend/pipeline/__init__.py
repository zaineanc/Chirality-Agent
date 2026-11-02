"""Update data (menu 3, the panel's Update data): run_update.py runs these steps in this order, one after another (never
two writers at once). Each step reads what the steps before it wrote.

    1  step1_sources/     download and clean every source, one module per source: Petrinex (reference lists, volumes,
                          well infrastructure, operator history, business associates), AER (snapshots, locations,
                          in-situ decks), BC Energy Regulator, BC land titles, Saskatchewan, ECCC GHGRP, federal grants
    2  step2_companies/   company groups: confirmed review rows, official amalgamations, same-name links
    3  step3_conformed/   one table per kind of thing for every province (wells, facilities, pipelines, incidents,
                          inactive wells) from the per-source tables
    4  step4_summaries/   facility transfers (acquisitions), then the operator and company summaries (the dataset)
    5  step5_monthly/     each target's monthly series
    6  step6_exports/     the CSV exports in data/exports/
    7  map cache          backend/app/pages/map_data.py prepare(): data/cache/map.pkl, so the map opens at once
    8  link suggestions   step2_companies/company_candidates.py: new candidate company links for review
    9  statistics         backend/db optimize(): SQLite's query-planner statistics

    run_update.py         the conductor (imports the embedding model: not imported here, import it directly)
    update_log.py         what each update did, per source (the Sources page's history and retry list)
    common/               shared by the steps: base.py (the contract a source implements: fetch, to_silver, checks),
                          bronze.py (downloads, the latest raw copy of each file), silver.py (the load transaction),
                          quality.py (checks, recorded in quality_checks), runner.py (bronze → silver for each
                          source), companies.py (exact-rule name → BA code links), shapefile.py

Petrinex volumes and reference lists and the AER snapshots still load their own way (not the bronze → silver
contract). Nothing imported by this package's __init__ loads the embedding model (backend.documents.embeddings)."""
