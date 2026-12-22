from datetime import date, datetime
from sqlalchemy import select
from ..db import get_engine, loads, volumes
from ..db.volume_store import NOT_MIGRATED_NOTE, not_moved
from .step1_sources.petrinex_volumes import load_manifest
from .step1_sources.aer import DATASETS as AER_DATASETS, load_record as aer_load_record
from .step1_sources.petrinex_reference import TABLES_SOURCE, NAME as PETRINEX_REFERENCE_NAME
from .step1_sources import SOURCES as PIPELINE_SOURCES
from .common.bronze import records as bronze_records
from .common.silver import loaded as silver_loaded

# How old the stored data is, for the app's status (/status: the Sources page's data line, "Needs an update" and the
# notes). Updates are manual, so the app says how old each source is and what an update would fix.

STALE_DAYS = 30   # Petrinex regenerates the reference lists daily
STALE_MONTHS = 3  # a month's volumes are published about a month later
# A province's latest month missing because its regulator publishes later (BCER about a month after Petrinex): worth
# saying, but no update can fix it, so the app shows it as a note, not as "Needs an update"
LAG_WARNING = "hasn't released"
BC_DATA_LINE = "BC volumes and wells (BCER)"  # what the BC Energy Regulator source feeds, for the data line


def is_lag(warning):
    return LAG_WARNING in warning


def lag_note(bc_last, ab_last):
    """The note when BC's latest volume month differs from Alberta's: which regulator hasn't published yet."""
    name = lambda ym: datetime.strptime(ym, "%Y-%m").strftime("%B %Y")
    if bc_last < ab_last:
        return (f"BC Energy Regulator {LAG_WARNING} {name(ab_last)} yet: BC volumes end {name(bc_last)}, while Alberta "
                f"and Saskatchewan reach {name(ab_last)}. Nothing is wrong with Atlas: the next update adds it once BCER "
                f"publishes.")
    return (f"Petrinex {LAG_WARNING} {name(bc_last)} yet: Alberta and Saskatchewan volumes end {name(ab_last)}, while BC "
            f"reaches {name(bc_last)}. Nothing is wrong with Atlas: the next update adds it once Petrinex publishes.")


def petrinex_retrieved():
    """The date the Petrinex reference lists in the database were downloaded, or None if they aren't there."""
    with get_engine().connect() as conn:
        row = conn.execute(select(loads.c.loaded_at).where(loads.c.source == TABLES_SOURCE)).first()
    if not row:
        return None
    return row.loaded_at[:10]


def bc_volume_months():
    """BC's stored volume months, oldest first (BC has no manifest: it comes with the BCER source's one load)."""
    with get_engine().connect() as conn:
        rows = conn.execute(select(volumes.c.production_month).where(volumes.c.province == "BC").distinct()).all()
    return sorted(r[0] for r in rows)


def data_status(today=None):
    """("Data: ..." line, [warnings]): each source's date or months, and what is missing or old."""
    today = today or date.today()
    parts, warnings = [], []
    retrieved = petrinex_retrieved()
    if retrieved:
        parts.append(f"{PETRINEX_REFERENCE_NAME} retrieved {retrieved}")
        if (today - date.fromisoformat(retrieved)).days > STALE_DAYS:
            warnings.append(f"Petrinex reference lists are more than {STALE_DAYS} days old; consider updating the data.")
    else:
        warnings.append("Petrinex reference lists not downloaded yet: run 'Update data sources' first.")

    months = sorted(load_manifest())
    if months:
        parts.append(f"Petrinex volumetric data {months[0]} to {months[-1]}")
        sk = sorted(load_manifest("SK"))
        if sk:
            parts.append(f"Saskatchewan volumes {sk[0]} to {sk[-1]}")
        behind = (today.year * 12 + today.month) - (int(months[-1][:4]) * 12 + int(months[-1][5:]))
        if behind > STALE_MONTHS:
            warnings.append("Petrinex volumetric data is older than expected; consider updating the data.")
    else:
        warnings.append("Petrinex volumetric data not downloaded yet: run 'Update data sources' first.")

    aer_dates = {key: aer_load_record(key).get("loaded_at", "")[:10] for key in AER_DATASETS}
    if any(aer_dates.values()):
        parts.append(f"AER data retrieved {min(d for d in aer_dates.values() if d)}")
    for key, loaded in aer_dates.items():
        if not loaded:
            warnings.append(f"{AER_DATASETS[key][0]} not downloaded yet; run 'Update data sources' to include it.")
        elif (today - date.fromisoformat(loaded)).days > STALE_DAYS:
            warnings.append(f"{AER_DATASETS[key][0]} is more than {STALE_DAYS} days old; consider updating the data.")

    # Medallion pipeline sources: when they were last checked (a check that finds nothing new still counts)
    for source in PIPELINE_SOURCES:
        checked = max((r["checked_at"] for r in bronze_records(source.key).values()), default="")[:10]
        if not silver_loaded(source.key):
            warnings.append(f"{source.name} not downloaded yet; run 'Update data sources' to include it.")
            continue
        label = source.name
        if source.key == "bcer":
            label = BC_DATA_LINE
        parts.append(f"{label} checked {checked}")
        if checked and (today - date.fromisoformat(checked)).days > STALE_DAYS:
            warnings.append(f"{source.name} was last checked more than {STALE_DAYS} days ago; consider updating the data.")
        if source.key == "bcer" and (bc := bc_volume_months()):
            # after the BCER "checked" part: the sources page matches the first part starting with "BC volumes"
            parts.append(f"BC volumes {bc[0]} to {bc[-1]}")
            if months and bc[-1] != months[-1]:
                warnings.append(lag_note(bc[-1], months[-1]))
    if not_moved(get_engine()):
        warnings.append(NOT_MIGRATED_NOTE)
    return "Data: " + "; ".join(parts), warnings
