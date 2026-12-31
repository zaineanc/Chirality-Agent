"""The API's keys (routes/api.py): one per person or script, each with an end date, kept in data/api_keys.json
(git-ignored with the rest of data/; never commit or share it). Only a key's SHA-256 is stored: the key itself is shown
once, when it is made. Every key is internal for now (Chirality staff); `tier` is there for outside keys later.
Each download is logged in data/api_usage.jsonl (who, which export, when, allowed or refused); a key may download each
export `daily` times a day (DAILY_DOWNLOADS unless set when it is made), counted from that log.

From atlas-agent-v2/:
    PYTHONPATH=. py -m backend.app.api_keys add "Jane Doe" --until 2027-06-30 [--daily 3]
    PYTHONPATH=. py -m backend.app.api_keys list
    PYTHONPATH=. py -m backend.app.api_keys revoke "Jane Doe"
    PYTHONPATH=. py -m backend.app.api_keys usage
"""
import argparse
import datetime
import hashlib
import hmac
import json
import os
import secrets
import threading

from ..core.config import DATA_DIR

KEYS_FILE = os.path.join(DATA_DIR, "api_keys.json")
USAGE_FILE = os.path.join(DATA_DIR, "api_usage.jsonl")
PREFIX = "atl_"
DAILY_DOWNLOADS = 1     # downloads of one export per key per day (user, 2026-12-31: "limit request to one a day")
_usage_lock = threading.Lock()


def _digest(key):
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _read():
    if not os.path.isfile(KEYS_FILE):
        return []
    with open(KEYS_FILE, encoding="utf-8") as fh:
        return json.load(fh)


def _write(entries):
    os.makedirs(os.path.dirname(KEYS_FILE), exist_ok=True)
    temp = KEYS_FILE + ".tmp"
    with open(temp, "w", encoding="utf-8") as fh:
        json.dump(entries, fh, indent=2)
    os.replace(temp, KEYS_FILE)


def _check_date(text):
    """'YYYY-MM-DD' as given, or ValueError."""
    datetime.date.fromisoformat(text)
    return text


def add(name, until=None, tier="internal", daily=None):
    """A new key for `name` (unique), valid through `until` ('YYYY-MM-DD', None = no end date), allowed `daily`
    downloads of each export a day (None = DAILY_DOWNLOADS). Returns the key: it isn't stored and can't be shown
    again."""
    name = name.strip()
    if not name:
        raise ValueError("A key needs a name")
    if until:
        _check_date(until)
    if daily is not None and int(daily) < 1:
        raise ValueError("daily must be 1 or more")
    entries = _read()
    if any(e["name"] == name for e in entries):
        raise ValueError(f"{name!r} already has a key: revoke it first")
    key = PREFIX + secrets.token_urlsafe(32)
    entry = {"name": name, "sha256": _digest(key), "hint": key[:8], "tier": tier, "until": until,
             "created": datetime.date.today().isoformat()}
    if daily is not None:
        entry["daily"] = int(daily)
    entries.append(entry)
    _write(entries)
    return key


def revoke(name):
    """Remove `name`'s key; False when there is none."""
    entries = _read()
    kept = [e for e in entries if e["name"] != name]
    if len(kept) == len(entries):
        return False
    _write(kept)
    return True


def listing():
    """Every key's name, hint (its first characters), tier, end date and creation date: never the key."""
    return [{"name": e["name"], "hint": e["hint"], "tier": e["tier"], "until": e["until"], "created": e["created"],
             "daily": e.get("daily", DAILY_DOWNLOADS)} for e in _read()]


def check(key, today=None):
    """(entry, None) for a key in force; (None, "unknown") or (entry, "expired") otherwise."""
    if not key:
        return None, "unknown"
    digest = _digest(key)
    for entry in _read():
        if hmac.compare_digest(entry["sha256"], digest):
            today = today or datetime.date.today().isoformat()
            if entry.get("until") and today > entry["until"]:
                return entry, "expired"
            return entry, None
    return None, "unknown"


def _usage_lines():
    if not os.path.isfile(USAGE_FILE):
        return []
    with open(USAGE_FILE, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def take_download(entry, export, fmt, now=None):
    """Log one download of `export` by the key `entry`; True when it is within the key's daily allowance (its allowed
    downloads of that export today), False (logged as refused) once that is used up."""
    now = now or datetime.datetime.now()
    today = now.date().isoformat()
    allowed = entry.get("daily", DAILY_DOWNLOADS)
    with _usage_lock:
        used = sum(1 for u in _usage_lines() if u["name"] == entry["name"] and u["export"] == export
                   and u["time"][:10] == today and u["ok"])
        ok = used < allowed
        os.makedirs(os.path.dirname(USAGE_FILE), exist_ok=True)
        with open(USAGE_FILE, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"time": now.isoformat(timespec="seconds"), "name": entry["name"], "export": export,
                                 "format": fmt, "ok": ok}) + "\n")
    return ok


def usage(days=30, today=None):
    """The last `days` days of downloads: [{time, name, export, format, ok}], oldest first."""
    today = datetime.date.fromisoformat(today or datetime.date.today().isoformat())
    first = (today - datetime.timedelta(days=days - 1)).isoformat()
    return [u for u in _usage_lines() if u["time"][:10] >= first]


def main(argv=None):
    parser = argparse.ArgumentParser(prog="api_keys", description="Atlas API keys")
    commands = parser.add_subparsers(dest="command", required=True)
    made = commands.add_parser("add", help="make a key (shown once)")
    made.add_argument("name")
    made.add_argument("--until", help="last day it works, YYYY-MM-DD")
    made.add_argument("--daily", type=int, help=f"downloads of each export a day (default {DAILY_DOWNLOADS})")
    commands.add_parser("usage", help="the last 30 days of downloads")
    commands.add_parser("list", help="every key (names, hints and dates only)")
    gone = commands.add_parser("revoke", help="remove a key")
    gone.add_argument("name")
    args = parser.parse_args(argv)
    if args.command == "add":
        key = add(args.name, args.until, daily=args.daily)
        print(f"Key for {args.name} (shown once; send it privately):\n{key}")
    elif args.command == "list":
        for entry in listing():
            until = entry["until"] or "no end date"
            print(f"{entry['name']}\t{entry['hint']}...\t{entry['tier']}\tuntil {until}\t{entry['daily']} a day\t"
                  f"made {entry['created']}")
    elif args.command == "usage":
        for u in usage():
            result = "refused (daily limit)"
            if u["ok"]:
                result = "ok"
            print(f"{u['time']}\t{u['name']}\t{u['export']}\t{u['format']}\t{result}")
    elif not revoke(args.name):
        raise SystemExit(f"No key named {args.name!r}")
    else:
        print(f"Revoked {args.name}'s key")


if __name__ == "__main__":
    main()
