import gzip
import json
import pandas as pd
from sqlalchemy import inspect, select
from ...db import get_engine, incidents, incident_events, companies, company_identifiers, loads

# The Incidents page's log: every release in the conformed incident_events (AER's with its own extra columns) with
# its licensee's company group (our confirmed company links; blank for codes outside them). Read-only. No heavy imports.
# The whole log (~79k releases, ~33 MB of JSON, ~3.5 MB gzipped) is read once and kept until the releases or the company
# links are loaded again (their `loads` times are the cache key).

# The log's fields in order; columns the stored table doesn't have yet (added to backend/db, loaded by the next update) are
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


# The log's fields that come from the conformed incident_events (every source), under the log's names; the rest are
# AER's own columns, joined from its `incidents` table by incident number
CORE = {"incident_number": "incident_id", "incident_date": "date", "ba_code": "operator_ba", "licensee_name": "operator_name",
        "source": "site_type", "cause_category": "cause_category", "cause_type": "cause", "failure_type": "failure_type",
        "substance": "substance", "volume_released": "volume_released", "volume_unit": "volume_unit", "location": "location"}


def _read(conn):
    e = incident_events.c
    df = pd.read_sql(select(e.source.label("dataset"), *[e[c].label(f) for f, c in CORE.items()]), conn)
    stored = {c["name"] for c in inspect(conn).get_columns(incidents.name)}
    details = [f for f in FIELDS if f in stored and f not in CORE and f != "group_name"]
    if details:
        aer = pd.read_sql(select(incidents.c.incident_number, *[incidents.c[f] for f in details]), conn)
        df = df.merge(aer.assign(dataset="aer"), how="left", on=["dataset", "incident_number"])
    df = df.sort_values(["incident_date", "incident_number"], na_position="first", kind="stable")
    df["group_name"] = df.ba_code.map(_group_names(conn))
    for c in COUNTS:
        if c in df:
            df[c] = df[c].astype("Int64")
    record = conn.execute(select(loads.c.loaded_at).where(loads.c.source == "aer_incidents")).first()
    fields = [f for f in FIELDS if f in df.columns]
    df = df[fields].astype(object).where(df[fields].notna(), None)
    retrieved = None  # the day the AER incidents were loaded
    if record:
        retrieved = record[0][:10]
    return {"fields": fields, "rows": df.values.tolist(), "retrieved_at": retrieved, "detailed": DETAIL in stored}


def _full_log():
    from ...pipeline.step3_conformed.conformed import ensure_built
    ensure_built(get_engine())  # a database no update has built the conformed table in yet
    with get_engine().connect() as conn:
        key = tuple(conn.execute(select(loads.c.source, loads.c.loaded_at)
                                 .where(loads.c.source.in_(["aer_incidents", "companies", "conformed"]))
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
