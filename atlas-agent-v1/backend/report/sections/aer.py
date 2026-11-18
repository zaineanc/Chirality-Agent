# The report's AER evidence sections: well licences, releases and inactive wells, and passages from the thermal
# operators' in-situ performance presentations (found by meaning in the vector DB).
import pandas as pd
import re
from collections import Counter
from datetime import date, timedelta
from sqlalchemy import select
from ...db import get_engine, insitu_presentations
from ...pipeline.step3_conformed.conformed import incident_rows
from ...pipeline.step1_sources.aer import DATASETS as AER_DATASETS, operator_rows as aer_rows
from .common import _counts, _top


def _site_kind(site_type):
    """A release's site type as the report's three groups: pipelines, wells, or facilities/other."""
    if "Pipeline" in site_type:
        return "pipelines"
    if "Well" in site_type:
        return "wells"
    return "facilities/other"


def _aer_evidence(aer_loads, ba_codes, number, today):
    """Well licences, integrity events (releases) and inactive wells from AER, as totals over every row for the
    operator's BA codes. `aer_loads` is {dataset key: its loads record}."""
    if not any(aer_loads.values()):
        return "AER data: not downloaded yet (run 'Update data sources').", {}
    codes = ", ".join(sorted(ba_codes)) or "none"
    sections, sources = [], {}

    def cite(key, prefix):
        source_id = f"{prefix}-{number}"
        name, _, landing, *_ = AER_DATASETS[key]
        sources[source_id] = {"source": f"{name}, BA code(s) {codes}", "url": landing,
                              "retrieved_at": aer_loads[key]["loaded_at"][:10]}
        return source_id

    licences_held = None
    if aer_loads.get("aer_well_licences"):
        rows = aer_rows("aer_well_licences", ba_codes)
        licences_held = len(rows)
        year_ago = (today - timedelta(days=365)).isoformat()
        new = rows[(rows["licence_status"] == "Issued") & rows["licence_status_date"].between(year_ago, today.isoformat())]
        sections.append(f"Well licences [{cite('aer_well_licences', 'WELLS')}]: {len(rows):,} held, all statuses. "
                        f"By status: {_counts(Counter(rows['licence_status'].dropna()))}. "
                        f"Newly issued in the last 12 months (still at Issued): {len(new):,}.")

    if aer_loads.get("aer_incidents"):
        rows = incident_rows(ba_codes, "aer")
        text = f"Integrity events [{cite('aer_incidents', 'INCIDENTS')}]: {len(rows):,} AER-recorded releases"
        if len(rows):
            years = rows["date"].str[:4]
            recent_years = [str(y) for y in range(today.year - 5, today.year + 1)]
            recent = rows[years.isin(recent_years)]
            by_year = ", ".join(f"{y} {int((years == y).sum())}" for y in recent_years)
            kinds = recent["site_type"].fillna("").map(_site_kind)
            this_year, elapsed = int((years == str(today.year)).sum()), (today - date(today.year, 1, 1)).days + 1
            text += (f" since {years.min()}. By year: {by_year} ({today.year} is partial: {elapsed} days to date, "
                     f"about {this_year * 365 / elapsed:.0f} for a full year at that pace).")
            five_years = int((rows["date"] >= (today - timedelta(days=5 * 365)).isoformat()).sum())
            if licences_held:
                text += (f" Releases in the last 5 years per 1,000 well licences held: "
                         f"{five_years / licences_held * 1000:.1f} ({five_years:,} ÷ {licences_held:,}).")
            if len(recent):
                shares = sorted(kinds.value_counts().items(), key=lambda kv: (-kv[1], kv[0]))  # ties A–Z, as _top
                text += (f" Since {recent_years[0]}: " + ", ".join(f"{k} {v / len(recent):.0%}" for k, v in shares) +
                         f"; top failure types: {_top(recent['failure_type'])}; top causes: {_top(recent['cause'])}.")
            liquid = rows[(rows["date"] >= (today - timedelta(days=365)).isoformat()) & (rows["volume_unit"] == "m3")]
            if len(liquid) and liquid["volume_released"].max() > 0:
                # ties: the latest, then the highest incident number (never the order the rows were read in)
                top = liquid.sort_values(["volume_released", "date", "incident_id"], ascending=False).iloc[0]
                text += (f" Largest liquid release in the last 12 months: {top['volume_released']:,.0f} m³ of "
                         f"{top['substance']} ({top['date']}, {top['site_type']}).")
        if not len(rows):
            text += "."  # no releases: the sentence ends at the count
        sections.append(text)

    if aer_loads.get("aer_inactive_wells"):
        rows = aer_rows("aer_inactive_wells", ba_codes)
        no_status = int(rows["compliance_status"].isna().sum())
        line = (f"Inactive wells [{cite('aer_inactive_wells', 'INACTIVE')}]: {len(rows):,} on the Directive 013 list. "
                f"Compliance: {_counts(Counter(rows['compliance_status'].dropna()))}")
        if no_status:
            line += f", no compliance status given in AER's list {no_status:,}"
        line += f". AER risk class: {_counts(Counter(rows['aer_risk_class'].dropna()))}."
        sections.append(line)
    return "\n".join(sections), sources


INSITU_SITE = "https://www.aer.ca/data-and-performance-reports/activity-and-data/in-situ-performance-presentations"
# Topics searched in each thermal operator's latest presentations (one best passage each), by meaning
INSITU_TOPICS = [
    ("technology", "technology pilot, solvent or non-condensable gas co-injection, new recovery technology, demonstration"),
    ("development plans", "future development plans, new well pads, expansion, upcoming activity and schedule"),
    ("water", "water use: source water wells, produced water recycle, water disposal volumes, water treatment"),
    ("emissions", "greenhouse gas emissions, GHG intensity, sulphur dioxide and air emissions, flaring, emission reduction"),
    ("compliance", "compliance history, contraventions, incidents, spills, caprock integrity, surface heave"),
]
INSITU_CHARS = 700       # characters per passage (a slide is ~800 on average)
# Below this a slide isn't about the topic (cosine, all-MiniLM-L6-v2). Measured 2026-10-02 on Cenovus, Suncor, CNRL and
# Strathcona decks: on-topic slides scored 0.41-0.59, off-topic best matches 0.28-0.35
INSITU_MIN_SIMILARITY = 0.4
# A passage needs this many words (3+ letters): chart and map slides match on their title alone and say little
INSITU_MIN_WORDS = 40
_word = re.compile(r"[A-Za-z]{3,}")


def _insitu_evidence(ba_codes, number):
    """A few passages from these BA codes' latest AER in-situ performance presentations, one per topic, found by
    meaning in the vector DB. Nothing for operators without a thermal in-situ scheme."""
    from ...documents.retrieval import search  # loads the vector DB on first use
    p = insitu_presentations.c
    decks = pd.DataFrame()
    with get_engine().connect() as conn:
        if ba_codes:
            decks = pd.read_sql(select(p.approval, p.scheme, p.year).where(p.holder_ba.in_(sorted(ba_codes))
                                                                           & (p.chars > 0)), conn)
    if decks.empty:
        return "", {}
    # The latest deck with text per scheme (a scanned deck has none)
    latest = decks.sort_values("year").drop_duplicates("approval", keep="last").sort_values("scheme")
    wanted = set(zip(latest.approval, latest.year))
    results = search("aer_insitu", [query for _, query in INSITU_TOPICS],
                     where=lambda c: (c.get("approval"), c.get("year")) in wanted
                     and len(_word.findall(c["text"])) >= INSITU_MIN_WORDS, per_query=3)
    seen, lines, sources = set(), [], {}
    for (topic, _), hits in zip(INSITU_TOPICS, results):
        hit = next((c for score, c in hits if score >= INSITU_MIN_SIMILARITY
                    and (c["url"], c["page"], c["text"][:40]) not in seen), None)
        if hit is None:
            continue
        seen.add((hit["url"], hit["page"], hit["text"][:40]))
        source_id = f"INSITU-{hit['approval']}-{hit['year']}-p{hit['page']}"
        sources[source_id] = {"source": f"{hit['title']}, p. {hit['page']}", "url": f"{hit['url']}#page={hit['page']}",
                              "retrieved_at": hit.get("retrieved_at")}
        text = " ".join(hit["text"].split())
        if len(text) > INSITU_CHARS:
            text = text[:INSITU_CHARS] + "…"
        lines.append(f"- {topic} [{source_id}] ({hit['scheme']} {hit['year']}, p. {hit['page']}): " + text)
    schemes = "; ".join(f"{r.scheme} ({r.approval}) {r.year}" for r in latest.itertuples())
    if not lines:
        return (f"AER in-situ performance presentations: decks exist ({schemes}) but their text isn't in the vector "
                f"database yet (run Update data)."), {}
    return (f"AER in-situ performance presentations (the operator's own statements to the AER, not figures computed "
            f"by Atlas; latest deck per scheme: {schemes}). Passages found by topic:\n" + "\n".join(lines)), sources
