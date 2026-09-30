"""The medallion pipeline: bronze (files as downloaded, data/bronze/) → silver (one cleaned, quality-checked table
per source) → gold (tables for reports and exports). Menu 3 runs it after the older sources.

    base.py        the contract a source implements (fetch, to_silver, checks)
    runner.py      bronze → silver for each source, one after another
    bronze.py      downloads and the latest raw copy of each file
    silver.py      the silver transaction and shared cleaning helpers
    quality.py     quality checks, recorded in the quality_checks table
    companies.py   links published company names to BA codes (exact rules only)
    gold.py        rebuilds the gold tables
    sources/       one module per source (GHGRP, federal grants)

Petrinex and AER still load through backend/ingestion/; they move into this pipeline in the cleaning phase.
Nothing here imports backend.ingestion, which would load the embedding model."""
from .runner import run_pipeline_sources
from .gold import build_gold
