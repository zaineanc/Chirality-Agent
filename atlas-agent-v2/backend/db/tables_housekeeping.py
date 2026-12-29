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
    Column("steps", Text),                                   # JSON: each step's time, [{"step", "seconds", "failed"}]
    Column("inputs", String(64)),                            # what the later steps were built from, when all succeeded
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

# ── Dead letters (backend/db/dead_letters.py) ───────────────────────────────────────────────────────────────
# Every row a pipeline source drops or blanks for a quality reason, every row of a shared file that breaks its contract,
# and every load that failed its checks: kept with why, for the reviewers. A source's letters are replaced with its
# silver tables (one transaction), a submission's with its record, so a rerun never duplicates them. The id hashes what
# the row is (origin, key, check, column, content), so the same bad row next week keeps its id and its decision.
dead_letters = Table(
    "dead_letters", metadata,
    Column("id", String(40), primary_key=True),
    Column("origin", String(12), nullable=False),            # pipeline, submission
    Column("origin_key", String(50), nullable=False),        # a source key (aer_frac) or a shared record id
    Column("target", String(60)),                            # the silver table or contract it was meant for
    Column("kind", String(6), nullable=False),               # row, field (a value blanked), file, load
    Column("check_name", String(100), nullable=False),
    Column("detail", String(300)),
    Column("column_name", String(60)),                       # a field letter's column
    Column("row_json", Text),                                # the row as received, at most 4,000 characters
    Column("row_number", Integer),                           # its line in the file, when known
    Column("occurrences", Integer, nullable=False),          # identical rows collapse into one letter
    Column("first_seen", String(19), nullable=False),
    Column("last_seen", String(19), nullable=False),
    Column("load_fingerprint", String(64)),
    Index("ix_dead_letters_origin", "origin", "origin_key"),
)

# The reviewers' decisions, by letter id: never replaced by a load, so a dismissed row stays dismissed when it returns
dead_letter_decisions = Table(
    "dead_letter_decisions", metadata,
    Column("id", String(40), primary_key=True),
    Column("status", String(10), nullable=False),            # dismissed, sent_back
    Column("note", String(500)),
    Column("decided_by", String(100)),
    Column("decided_at", String(19), nullable=False),
)

# The rows of shared files that passed their contract, keyed so a new version or a recheck replaces them
shared_rows = Table(
    "shared_rows", metadata,
    Column("record_id", String(40), primary_key=True),
    Column("row_key", String(120), primary_key=True),        # the contract's key: well + stage, well + month, well
    Column("contract", String(40), nullable=False),
    Column("well_id", String(30)),
    Column("row_json", Text, nullable=False),
    Index("ix_shared_rows_well", "well_id"),
)
