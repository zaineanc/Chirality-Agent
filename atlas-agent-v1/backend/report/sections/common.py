# Helpers shared by the report's evidence sections: citations, counts, number formatting, month windows and the
# load records the sections check before reading a table. The metric definitions come from backend/core/metrics.py.
from collections import Counter
from sqlalchemy import select
from ...db import companies, company_identifiers, company_links, get_engine, loads
from ...pipeline.step1_sources.petrinex_reference import report_url
from ...core.provinces import PROVINCES
from ...core.metrics import (VOLUMES, EMISSIONS, BBL_PER_M3, MCF_PER_10E3M3, BOE_PER_10E3M3_GAS,  # noqa: F401
                        MIN_VOLUME_FOR_CHANGE, WATER_TYPES, by_label)

# The metrics as the evidence names them ('Oil m³', ...): the same definitions as the summaries
VOLUME_METRICS = by_label(VOLUMES)
EMISSION_METRICS = by_label(EMISSIONS)


def _rows_containing(table, needle):
    """The table's rows whose text contains `needle` (upper case), in their Petrinex list order."""
    query = (select(table).where(table.c.row_text.contains(needle, autoescape=True))
             .order_by(table.c.position))
    with get_engine().connect() as conn:
        return [dict(row._mapping) for row in conn.execute(query)]


def _citation(source_id, title, page, retrieved):
    source, url = title, report_url(title)
    if page:  # cite the page within the report
        source, url = f"{title}, p. {page}", f"{url}#page={page}"
    return source_id, {"source": source, "url": url, "retrieved_at": retrieved}


def _counts(counter):
    return ", ".join(f"{k} {v:,}" for k, v in counter.most_common()) or "none"


def _top(series, n=3):
    """The n most common values with their counts, e.g. "Corrosion Internal 42, Equipment 17"; ties A–Z (as the
    summaries' top values), so the order never depends on the order rows were read in."""
    ranked = sorted(Counter(series.dropna()).items(), key=lambda kv: (-kv[1], kv[0]))
    return ", ".join(f"{k} {v:,}" for k, v in ranked[:n]) or "none"


def _fmt(value):
    """3 significant figures: 29,060,678 → "29.1M". Precise enough for a report, and far fewer tokens."""
    rounded = float(f"{value:.3g}")
    for size, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "k")):
        if abs(rounded) >= size:
            return f"{rounded / size:g}{suffix}"
    return f"{rounded:g}"


def _month_offset_str(month, months_back):
    """'2026-08', 12 -> '2025-08'."""
    index = int(month[:4]) * 12 + int(month[5:7]) - 1 - months_back
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def _window(months, end, length):
    """The stored months among the `length` calendar months ending at `end` (a month missing from the data is left
    out, not replaced by an older one)."""
    start = _month_offset_str(end, length)
    return [m for m in months if start < m <= end]


def _span(window):
    """'2025-09 to 2026-08', or with a note when months are missing from the window."""
    window = list(window)
    note = ""
    if len(window) != 12:
        note = f", only {len(window)} of the 12 months in the data"
    return f"{window[0]} to {window[-1]}{note}"


def _month_offset(today, months):
    index = today.year * 12 + today.month - 1 - months
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


PROVINCE_NAMES = PROVINCES


def _loads_record(source):
    """A source or table's `loads` row as a dict ({} if it was never built)."""
    with get_engine().connect() as conn:
        row = conn.execute(select(loads).where(loads.c.source == source)).first()
    if not row:
        return {}
    return dict(row._mapping)


def _silver_loaded(source):
    """The source's silver `loads` row as a dict ({} if not built)."""
    with get_engine().connect() as conn:
        row = conn.execute(select(loads).where((loads.c.source == source) & (loads.c.unit == "silver"))).first()
    if not row:
        return {}
    return dict(row._mapping)


def _published_names(source, ba_codes):
    """The names a source publishes for these BA codes: exact-rule links (company_links), plus names confirmed as a
    company's aliases in reference/company_review.csv (e.g. a partnership reporting to GHGRP under its own name)."""
    codes = sorted(ba_codes)
    with get_engine().connect() as conn:
        linked = {n for (n,) in conn.execute(select(company_links.c.published_name).where(
            (company_links.c.source == source) & company_links.c.ba_code.in_(codes)))}
        aliases = {n for (n,) in conn.execute(
            select(company_identifiers.c.value).join(companies, companies.c.company_id == company_identifiers.c.company_id)
            .where((company_identifiers.c.source == "review") & (company_identifiers.c.id_type == "name")
                   & companies.c.main_ba_code.in_(codes)))}
    return sorted(linked | aliases)
