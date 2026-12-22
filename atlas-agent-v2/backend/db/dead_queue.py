"""The dead-letter queue: rows a pipeline source dropped or blanked for a quality reason, rows of a shared file that broke
its contract, and loads that failed their checks, each kept with why (tables in tables_housekeeping.py).

How a rerun stays idempotent:
- a letter's id hashes what the row is (origin, key, check, column, content), so the same bad row keeps its id;
- identical rows collapse into one letter with a count, so a file full of repeats can't break the primary key;
- the writer replaces an origin's letters in the caller's transaction (with its silver tables, or its record);
- reviewers' decisions sit in their own table by id and are never replaced, so a dismissed row stays dismissed."""
import hashlib
import json
from datetime import datetime

from sqlalchemy import delete, func, insert, select

from . import get_engine
from .tables_housekeeping import dead_letters, dead_letter_decisions

DEAD_PER_CHECK = 5000      # letters kept per (origin key, check) in one load; the rest become one summary letter
ROW_CHARS = 4000           # row_json is cut here (a wide row stays readable, the table stays small)
STATUSES = ("dismissed", "sent_back")
PAGE_ROWS = 200


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _plain(value):
    """A cell as JSON can carry it: numbers and text as they are, blanks (None, NaN) as None, the rest as text."""
    if value is None:
        return None
    if isinstance(value, float) and value != value:   # NaN
        return None
    if isinstance(value, (int, float, str, bool)):
        return value
    if hasattr(value, "item"):                         # numpy numbers
        return _plain(value.item())
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def row_text(row):
    """A row (dict) as sorted JSON, cut to ROW_CHARS: the same row always gives the same text."""
    clean = {str(k): _plain(v) for k, v in dict(row).items()}
    return json.dumps(clean, sort_keys=True, default=str)[:ROW_CHARS]


def letter_id(origin, origin_key, check, text, column=None):
    parts = "\x1f".join([origin, origin_key, check, column or "", text])
    return hashlib.sha1(parts.encode("utf-8")).hexdigest()


def letter(origin, origin_key, target, kind, check, row, detail="", column=None, row_number=None):
    """One dead letter as a dict ready for collapse() / replace_letters(). `row` is a dict (or None for a load)."""
    text = ""
    if row is not None:
        text = row_text(row)
    return {"id": letter_id(origin, origin_key, check, text, column), "origin": origin, "origin_key": origin_key,
            "target": target, "kind": kind, "check_name": check[:100], "detail": str(detail or "")[:300],
            "column_name": column, "row_json": text, "row_number": row_number, "occurrences": 1}


def collapse(letters):
    """Identical letters (same id) become one with their count summed; then each (origin key, check) keeps at most
    DEAD_PER_CHECK letters, the rest counted in one summary letter."""
    by_id = {}
    order = []
    for item in letters:
        found = by_id.get(item["id"])
        if found is None:
            by_id[item["id"]] = dict(item)
            order.append(item["id"])
        else:
            found["occurrences"] += item["occurrences"]
    kept = []
    per_check = {}
    extra = {}
    for lid in order:
        item = by_id[lid]
        group = (item["origin"], item["origin_key"], item["check_name"])
        per_check[group] = per_check.get(group, 0) + 1
        if per_check[group] <= DEAD_PER_CHECK:
            kept.append(item)
        else:
            if group not in extra:
                extra[group] = {"letter": item, "rows": 0}
            extra[group]["rows"] += item["occurrences"]
    for (origin, key, check), more in extra.items():
        first = more["letter"]
        summary = letter(origin, key, first["target"], first["kind"], check, None,
                         f"+{more['rows']:,} more rows like this (only the first {DEAD_PER_CHECK:,} are kept)")
        summary["occurrences"] = more["rows"]
        kept.append(summary)
    return kept


def replace_letters(conn, origin, origin_key, letters, kinds=None, fingerprint=None):
    """Replace an origin's letters (only those of `kinds`, when given) with `letters`, inside the caller's transaction.
    first_seen is kept for a letter that was there before."""
    where = (dead_letters.c.origin == origin) & (dead_letters.c.origin_key == origin_key)
    if kinds:
        where = where & dead_letters.c.kind.in_(kinds)
    seen = {r.id: r.first_seen for r in conn.execute(select(dead_letters.c.id, dead_letters.c.first_seen).where(where))}
    conn.execute(delete(dead_letters).where(where))
    rows = collapse(letters)
    if not rows:
        return 0
    now = _now()
    # an id may already belong to another kind of this origin (kept above): leave that one alone
    others = set()
    if kinds:
        ids = [r["id"] for r in rows]
        for start in range(0, len(ids), 900):
            chunk = ids[start:start + 900]
            others |= {i for (i,) in conn.execute(select(dead_letters.c.id).where(dead_letters.c.id.in_(chunk)))}
    out = []
    for r in rows:
        if r["id"] in others:
            continue
        out.append({**r, "first_seen": seen.get(r["id"], now), "last_seen": now, "load_fingerprint": fingerprint})
    if out:
        conn.execute(insert(dead_letters), out)
    return len(out)


def write(origin, origin_key, letters, kinds=None, fingerprint=None):
    """replace_letters in a transaction of its own (a failed load's letter, a shared record's)."""
    with get_engine().begin() as conn:
        return replace_letters(conn, origin, origin_key, letters, kinds, fingerprint)


def _status(decision):
    if decision is None:
        return "open"
    return decision


def all_letters():
    """Every letter with its decision: [dict] (the reviewers' screen filters these by role)."""
    query = (select(dead_letters, dead_letter_decisions.c.status, dead_letter_decisions.c.note,
                    dead_letter_decisions.c.decided_by, dead_letter_decisions.c.decided_at)
             .select_from(dead_letters.outerjoin(dead_letter_decisions, dead_letters.c.id == dead_letter_decisions.c.id)))
    out = []
    with get_engine().connect() as conn:
        for r in conn.execute(query):
            item = dict(r._mapping)
            item["status"] = _status(item["status"])
            out.append(item)
    return out


def listing(visible, origin=None, key=None, status=None, check=None, page=0):
    """One page of the letters `visible(letter)` allows, newest first, filtered: {rows, total, options}. `options` =
    the values each filter has among the visible letters (so the screen offers only those)."""
    rows = [r for r in all_letters() if visible(r)]
    options = {"origin": sorted({r["origin"] for r in rows}), "key": sorted({r["origin_key"] for r in rows}),
               "status": sorted({r["status"] for r in rows}), "check": sorted({r["check_name"] for r in rows})}
    if origin:
        rows = [r for r in rows if r["origin"] == origin]
    if key:
        rows = [r for r in rows if r["origin_key"] == key]
    if status:
        rows = [r for r in rows if r["status"] == status]
    if check:
        rows = [r for r in rows if r["check_name"] == check]
    rows.sort(key=lambda r: (r["last_seen"], r["id"]), reverse=True)
    start = max(0, int(page)) * PAGE_ROWS
    return {"rows": rows[start:start + PAGE_ROWS], "total": len(rows), "options": options}


def counts(visible):
    """{origin_key: open letters} among those `visible` allows (the Sources page's counts)."""
    out = {}
    for r in all_letters():
        if r["status"] == "open" and visible(r):
            out[r["origin_key"]] = out.get(r["origin_key"], 0) + r["occurrences"]
    return out


def get(letter_id_):
    for r in all_letters():
        if r["id"] == letter_id_:
            return r
    return None


def decide(letter_id_, status, note, by):
    """Record a reviewer's decision (dismissed / sent_back); deciding the same thing again changes nothing. The letter
    with its decision, None if unknown. ValueError for another status."""
    if status not in STATUSES:
        raise ValueError(f"Status must be one of {', '.join(STATUSES)}")
    with get_engine().begin() as conn:
        known = conn.execute(select(func.count()).select_from(dead_letters).where(dead_letters.c.id == letter_id_)).scalar()
        if not known:
            return None
        current = conn.execute(select(dead_letter_decisions.c.status, dead_letter_decisions.c.note)
                               .where(dead_letter_decisions.c.id == letter_id_)).first()
        clean_note = (note or "").strip()[:500]
        if current is None or current.status != status or (current.note or "") != clean_note:
            conn.execute(delete(dead_letter_decisions).where(dead_letter_decisions.c.id == letter_id_))
            conn.execute(insert(dead_letter_decisions).values(id=letter_id_, status=status, note=clean_note,
                                                              decided_by=by, decided_at=_now()))
    return get(letter_id_)
