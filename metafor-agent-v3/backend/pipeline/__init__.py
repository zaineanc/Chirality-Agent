"""The medallion pipeline: bronze (files as downloaded, data/bronze/) → silver (one cleaned, quality-checked table
per source) → gold (tables for reports and exports). Menu 3 runs it after the older sources.

    update.py      menu 3: every source in order, then gold (imports the embedding model: not imported here)
    base.py        the contract a source implements (fetch, to_silver, checks)
    runner.py      bronze → silver for each source, one after another
    bronze.py      downloads and the latest raw copy of each file (download.py: the older sources' download)
    silver.py      the silver transaction and shared cleaning helpers
    quality.py     quality checks, recorded in the quality_checks table
    companies.py   links published company names to BA codes (exact rules only)
    gold/          rebuilds the gold tables (operator_summary.py)
    sources/       one module per source: GHGRP and grants follow the contract; Petrinex (reference lists,
                   volumes) and AER still load their own way

Petrinex and AER move onto the bronze → silver contract in the cleaning phase. Nothing imported by this package's
__init__ loads the embedding model (backend.documents.embeddings); update.py does, so import it directly."""
from .runner import run_pipeline_sources
from .gold import build_gold
