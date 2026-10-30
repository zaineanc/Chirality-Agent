# Housekeeping: raw downloads, load times, quality checks and the update history.
from sqlalchemy import Table, Column, String, Integer, Index, Text
from .metadata import metadata

# ── Medallion pipeline (backend/pipeline/) ──────────────────────────────────────────────────────────────────
# Bronze: every file as downloaded is kept on disk (data/bronze/<source>/), the latest copy of each; this table
# records them. Silver: one cleaned table per source (below). Gold: tables for use (operator_summary above).
bronze_files = Table(
    "bronze_files", metadata,
    Column("source", String(50), primary_key=True),
    Column("name", String(200), primary_key=True),   # file name under data/bronze/<source>/
    Column("url", String(500)),
    Column("fingerprint", String(64), nullable=False),  # SHA-256 of the content
    Column("bytes", Integer, nullable=False),
    Column("fetched_at", String(19), nullable=False),   # when this content was downloaded
    Column("checked_at", String(19), nullable=False),   # when the source was last checked (unchanged or not)
)

loads = Table(
    "loads", metadata,
    Column("source", String(50), primary_key=True),
    Column("unit", String(20), primary_key=True),  # what one download covers, e.g. the month "2026-08"
    Column("loaded_at", String(19), nullable=False),
    Column("rows", Integer, nullable=False),
    Column("fingerprint", String(64)),             # SHA-256 of the downloaded file
)

# The result of every quality check on every silver build, so each update's data quality can be looked up
quality_checks = Table(
    "quality_checks", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),  # a generated key (a check can repeat within a second)
    Column("run_at", String(19), nullable=False),
    Column("source", String(50), nullable=False),
    Column("check_name", String(100), nullable=False),
    Column("status", String(4), nullable=False),     # pass, warn, fail (fail keeps the previous silver data)
    Column("value", String(100)),
    Column("detail", String(300)),
    Index("ix_quality_checks_source", "source", "run_at"),
)

# What each source has stored, so an update knows what is missing or unchanged
# The update log (backend/pipeline/update_log.py): every Update data run, kept (never overwritten), and what each source did in it
update_runs = Table(
    "update_runs", metadata,
    Column("run_id", String(19), primary_key=True),          # when the update started, YYYY-MM-DDTHH:MM:SS
    Column("finished_at", String(19)),
    Column("changed", Integer, nullable=False),              # sources whose stored data changed
    Column("failed", Integer, nullable=False),               # failures (sources and later steps)
    Column("lines", Text),                                   # JSON: the "what's new" lines, in order
)

update_log = Table(
    "update_log", metadata,
    Column("run_id", String(19), primary_key=True),
    Column("source", String(50), primary_key=True),          # a loads source key
    Column("result", String(10), nullable=False),            # changed, unchanged or failed
    Column("rows_before", Integer),
    Column("rows_after", Integer),
    Column("months_new", String(200)),                       # new months stored, "2026-08; 2026-09"
    Column("error_code", String(5)),
)
