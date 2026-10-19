import gzip
import json
import pandas as pd
from sqlalchemy import inspect, select
from .db import get_engine, incidents, companies, company_identifiers, loads

# The Incidents page's log: every AER release (the `incidents` table, one row per release with a licensee code) with
# its licensee's company group (our confirmed company links; blank for codes outside them). Read-only. No heavy imports.
# The whole log (~79k releases, ~33 MB of JSON, ~3.5 MB gzipped) is read once and kept until the releases or the company
# links are loaded again (their `loads` times are the cache key).

# The log's fields in order; columns the stored table doesn't have yet (added to db.py, loaded by the next update) are
# left out, so the page shows what is there
FIELDS = ["incident_number", "incident_date", "ba_code", "licensee_name", "group_name", "source", "cause_category",
          "cause_type", "failure_type", "substance", "volume_released", "volume_recovered", "volume_unit",
          "other_substances", "location", "licence_number", "licence_type", "field_centre", "jurisdiction",
          "notification_date", "complete_date", "cleanup_date", "injuries", "fatalities", "release_offsite",
          "sensitive_area", "public_affected", "environment_affected", "wildlife_affected", "area_affected"]
COUNTS = ["injuries", "fatalities"]  # whole numbers (read back as floats when some are blank)
DETAIL = "location"  # present once the richer columns are loaded

_cache = {}


def _group_names(conn):
    """{BA code: its company group's name} from the companies tables."""
    ids = pd.read_sql(select(company_identifiers.c.company_id, company_identifiers.c.value)
                      .where(company_identifiers.c.id_type == "ba_code"), conn)
    comp = pd.read_sql(select(companies.c.company_id, companies.c.name, companies.c.group_company_id), conn)
    name = dict(zip(comp.company_id, comp.name))
    group = {c: name.get(g or c) for c, g in zip(comp.company_id, comp.group_company_id)}
    return {code: group.get(cid) for cid, code in zip(ids.company_id, ids.value)}


def _read(conn):
    stored = {c["name"] for c in inspect(conn).get_columns(incidents.name)}
    cols = [incidents.c[f] for f in FIELDS if f in stored]
    df = pd.read_sql(select(*cols).order_by(incidents.c.incident_date, incidents.c.incident_number), conn)
    df["group_name"] = df.ba_code.map(_group_names(conn))
    for c in COUNTS:
        if c in df:
            df[c] = df[c].astype("Int64")
    record = conn.execute(select(loads.c.loaded_at).where(loads.c.source == "aer_incidents")).first()
    fields = [f for f in FIELDS if f in df.columns]
    df = df[fields].astype(object).where(df[fields].notna(), None)
    return {"fields": fields, "rows": df.values.tolist(), "retrieved_at": record[0][:10] if record else None,
            "detailed": DETAIL in stored}


def _full_log():
    with get_engine().connect() as conn:
        key = tuple(conn.execute(select(loads.c.source, loads.c.loaded_at)
                                 .where(loads.c.source.in_(["aer_incidents", "companies"]))
                                 .order_by(loads.c.source)).all())
        if _cache.get("key") != key:
            _cache.clear()
            _cache.update(key=key, log=_read(conn))
    return _cache["log"]


def incident_log(ba_codes=None):
    """{"fields", "rows" (lists in the order of fields, oldest release first), "retrieved_at", "detailed"} for every
    release, or only those of `ba_codes`."""
    log = _full_log()
    if ba_codes is None:
        return log
    at, codes = log["fields"].index("ba_code"), set(ba_codes)
    return {**log, "rows": [r for r in log["rows"] if r[at] in codes]}


def full_log_json(extra):
    """The whole log plus `extra` as gzipped JSON bytes, built once per cache key."""
    log = _full_log()
    if "gzip" not in _cache:
        _cache["gzip"] = gzip.compress(json.dumps({**log, **extra}, separators=(",", ":")).encode(), compresslevel=6)
    return _cache["gzip"]
