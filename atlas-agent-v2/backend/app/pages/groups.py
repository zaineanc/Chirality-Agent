"""Company groups by BA code, for the operator chosen across the site (user, 2026-12-31: "have that information on the
operator apply to the entire site ... This will synchronize their analysis"). The site's one operator is a company
group's name (the Snapshot page's names); a page filters its rows by the group's BA codes. Each caller passes the
engine its page reads through (the module tests patch: monthly.get_engine() for the industry pages, the default,
map_data.get_engine() for the map's); kept until the database or its companies load changes."""
import threading

from sqlalchemy import select

_lock = threading.Lock()
_cache = {}


def by_code(engine=None):
    """{BA code: its company group's name}."""
    from .incident_log import _group_names
    from ...db import loads
    if engine is None:
        from ...pipeline.step5_monthly import monthly
        engine = monthly.get_engine()
    with engine.connect() as conn:
        # the database and its companies loads: another database (a test's) or a new load reads the groups again
        key = (str(engine.url), tuple(conn.execute(select(loads.c.loaded_at).where(loads.c.source == "companies")).all()))
        with _lock:
            if _cache.get("key") != key:
                _cache.clear()
                _cache.update(key=key, groups=_group_names(conn))
            return _cache["groups"]


def codes_of(name, engine=None):
    """The BA codes of the company group named `name`; an empty set when there is none."""
    if not name:
        return set()
    return {code for code, group in by_code(engine).items() if group == name}


def names_of(codes, engine=None):
    """The company groups of these BA codes, A–Z (codes with no group left out)."""
    groups = by_code(engine)
    return sorted({groups[c] for c in codes if groups.get(c)})
