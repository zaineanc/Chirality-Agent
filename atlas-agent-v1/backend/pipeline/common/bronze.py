import os
import hashlib
from datetime import datetime, timezone
from email.utils import format_datetime
import requests
from sqlalchemy import select, delete, insert, update
from ...core.config import DATA_DIR
from ...db import get_engine, bronze_files

# Bronze: every file exactly as downloaded, the latest copy of each, under data/bronze/<source>/. Silver is
# always built from these files, so cleaning rules can change and silver be rebuilt without downloading again.

BRONZE_DIR = os.path.join(DATA_DIR, "bronze")
# AER rejects Python's default User-Agent; every source gets the same descriptive one
USER_AGENT = "MetaforAgent/1.0 (Chirality Research; oil and gas research tool)"
ATTEMPTS = 2


def _now():
    return datetime.now().isoformat(timespec="seconds")


def path(source, name):
    return os.path.join(BRONZE_DIR, source, name)


def records(source):
    """{file name: its bronze_files row as a dict} for the source."""
    with get_engine().connect() as conn:
        return {row.name: dict(row._mapping)
                for row in conn.execute(select(bronze_files).where(bronze_files.c.source == source))}


def fetch(url, since=None, timeout=600, **kwargs):
    """GET `url` (or POST if `json` is given) and return the content, or None if the server says it hasn't
    changed since `since` (the last download: a datetime or an ISO time; servers without Last-Modified support just
    send the file). Raises after ATTEMPTS failures. Every source downloads through this, bronze or not."""
    headers = {"User-Agent": USER_AGENT}
    if since:
        when = since
        if isinstance(since, str):
            when = datetime.fromisoformat(since)
        headers["If-Modified-Since"] = format_datetime(when.astimezone(timezone.utc), usegmt=True)
    last_error = None
    for _ in range(ATTEMPTS):
        try:
            if "json" in kwargs:
                response = requests.post(url, headers=headers, timeout=timeout, **kwargs)
            else:
                response = requests.get(url, headers=headers, timeout=timeout, **kwargs)
        except requests.RequestException as e:
            last_error = e
            continue
        if response.status_code == 304:
            return None
        if response.ok:
            return response.content
        last_error = f"HTTP {response.status_code}"
    raise RuntimeError(f"download failed: {last_error}")


def last_fetched(previous, name):
    """When file `name` was last downloaded, from a source's `previous` bronze records (None if never)."""
    if name in previous:
        return previous[name]["fetched_at"]
    return None


def save(source, name, url, content):
    """Keep `content` as the source's latest copy of `name`. Returns True if it differs from the copy before.
    The file is written to a temporary name first, so a failed write never leaves half a file."""
    fingerprint = hashlib.sha256(content).hexdigest()
    previous = records(source).get(name)
    now = _now()
    if previous and previous["fingerprint"] == fingerprint and os.path.isfile(path(source, name)):
        mark_checked(source, name)
        return False
    os.makedirs(os.path.dirname(path(source, name)), exist_ok=True)
    tmp = path(source, name) + ".part"
    with open(tmp, "wb") as f:
        f.write(content)
    os.replace(tmp, path(source, name))
    with get_engine().begin() as conn:
        conn.execute(delete(bronze_files).where((bronze_files.c.source == source) & (bronze_files.c.name == name)))
        conn.execute(insert(bronze_files).values(source=source, name=name, url=url, fingerprint=fingerprint,
                                                 bytes=len(content), fetched_at=now, checked_at=now))
    return True


def mark_checked(source, name):
    """Record that the source was checked and `name` hadn't changed."""
    with get_engine().begin() as conn:
        conn.execute(update(bronze_files).where((bronze_files.c.source == source) & (bronze_files.c.name == name))
                     .values(checked_at=_now()))


def read(source, name):
    with open(path(source, name), "rb") as f:
        return f.read()


def fingerprint(source, names, rules_version):
    """One fingerprint for the source's bronze files plus its cleaning rules' version: silver is up to date
    when it was built from exactly this."""
    recs = records(source)
    parts = [f"{n}={recs[n]['fingerprint']}" for n in sorted(names)] + [f"rules={rules_version}"]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()
