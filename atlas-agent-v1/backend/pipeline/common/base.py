class PipelineSource:
    """One source in the medallion pipeline. A source only says how to get its raw files, how to turn them into
    silver tables and how to check them; runner.run_source does the rest, the same way for every source:
    raw files → bronze (latest copy kept, unchanged downloads skipped) → silver (quality-checked, replaced in one
    transaction) → gold is rebuilt after all sources (gold.build_gold).

    To add a source: subclass this in pipeline/step1_sources/<name>.py, define its silver tables in backend/db/, and
    add it to SOURCES in pipeline/step1_sources/__init__.py."""

    key = ""            # names the source in loads, bronze_files, quality_checks and company_links
    name = ""           # shown in logs and the report's data line
    provinces = None    # None = the source owns its silver tables whole; ("AB", "SK") = it shares them, replacing only these provinces' rows
    rules_version = 1   # bump when to_silver's cleaning changes: silver is then rebuilt from bronze, no download

    def fetch(self, previous):
        """{file name: (url, content)} with content None when the server says the file hasn't changed.
        `previous` is {file name: bronze_files row} from the last run."""
        raise NotImplementedError

    def to_silver(self, raw):
        """({Table: DataFrame}, company links DataFrame) from {file name: bytes}. Pure: no database writes."""
        raise NotImplementedError

    def checks(self, tables, links):
        """The quality checks (pipeline.quality) for what to_silver returned."""
        return []
