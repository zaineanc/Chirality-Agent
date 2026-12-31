"""The people who may sign in to Atlas (the real sign-in, ATLAS_SIGN_IN=passwords; user, 2026-12-31: "lets create a real
sign in"), as the hosting brief proposes: a password and an end date per person, like the K1 app. Kept in
data/users.json (git-ignored with the rest of data/; never commit or share it). Only a scrypt hash of each password is
stored (Python's own hashlib: no extra package). `session` counts up on every password change or revoke, which signs
out every browser that person had open (backend/app/signin.py puts it in the cookie).

An entry: {email, name, organization, role: admin | intermediary | reviewer | member (backend/sharing/roles.py),
operator (a member's own target operator, as on the target list), until ('YYYY-MM-DD', the last day it works; None = no
end date), hash, session, added}.

From atlas-agent-v2/ (the password is asked for, never typed on the command line):
    PYTHONPATH=. py -m backend.app.users add jane@example.com "Jane Doe" --org "Chirality Research" --role admin --until 2027-06-30
    PYTHONPATH=. py -m backend.app.users list
    PYTHONPATH=. py -m backend.app.users extend jane@example.com 2027-12-31
    PYTHONPATH=. py -m backend.app.users password jane@example.com
    PYTHONPATH=. py -m backend.app.users revoke jane@example.com
"""
import argparse
import datetime
import getpass
import hashlib
import hmac
import json
import os
import secrets

from ..core.config import DATA_DIR

# ATLAS_USERS_FILE points elsewhere (a check on a copy, a server keeping it outside data/)
USERS_FILE = os.getenv("ATLAS_USERS_FILE") or os.path.join(DATA_DIR, "users.json")
ROLES = ("admin", "intermediary", "reviewer", "member")
MIN_PASSWORD = 12
# scrypt's cost: 16 MB of memory and about 0.05 s a check, slow enough to make guessing a stolen file expensive
N, R, P = 2 ** 14, 8, 1


def hash_password(password):
    """'scrypt$N$R$P$salt$hash' (hex) for this password, with a new random salt."""
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=N, r=R, p=P)
    return f"scrypt${N}${R}${P}${salt.hex()}${digest.hex()}"


def password_matches(password, stored):
    """True when the password gives the stored hash (compared in constant time)."""
    try:
        kind, n, r, p, salt, digest = stored.split("$")
    except (AttributeError, ValueError):
        return False
    if kind != "scrypt":
        return False
    given = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p))
    return hmac.compare_digest(given.hex(), digest)


# checked against when the email is unknown, so a wrong email takes as long as a wrong password
_NOBODY = hash_password(secrets.token_hex(16))


def _read():
    if not os.path.isfile(USERS_FILE):
        return []
    with open(USERS_FILE, encoding="utf-8") as fh:
        return json.load(fh)


def _write(entries):
    os.makedirs(os.path.dirname(USERS_FILE), exist_ok=True)
    temp = USERS_FILE + ".tmp"
    with open(temp, "w", encoding="utf-8") as fh:
        json.dump(entries, fh, indent=2)
    os.replace(temp, USERS_FILE)


def _key(email):
    return (email or "").strip().lower()


def find(email):
    """The entry for this email (any case), else None."""
    wanted = _key(email)
    for entry in _read():
        if entry["email"] == wanted:
            return entry
    return None


def _check_date(text):
    """'YYYY-MM-DD' as given (None stays None), or ValueError."""
    if text is None:
        return None
    datetime.date.fromisoformat(text)
    return text


def expired(entry, today=None):
    """True after the entry's last day (`until` is the last day it works)."""
    if not entry.get("until"):
        return False
    today = today or datetime.date.today().isoformat()
    return today > entry["until"]


def account_of(entry):
    """The account the app works with (routes/auth.py), keyed by email."""
    return {"id": entry["email"], "name": entry.get("name"), "email": entry["email"], "role": entry["role"],
            "organization": entry.get("organization"), "operator": entry.get("operator"), "demo": False}


def check(email, password, today=None):
    """(entry, None) for a right password still in date; (None, "wrong") or (entry, "expired") otherwise."""
    entry = find(email)
    if entry is None:
        password_matches(password, _NOBODY)
        return None, "wrong"
    if not password_matches(password, entry.get("hash")):
        return None, "wrong"
    if expired(entry, today):
        return entry, "expired"
    return entry, None


def add(email, name, password, role="member", organization=None, operator=None, until=None):
    """A new person (the email unique). ValueError for a short password, an unknown role or a bad date."""
    email = _key(email)
    if "@" not in email:
        raise ValueError(f"Not an email address: {email!r}")
    if role not in ROLES:
        raise ValueError(f"Role is one of {', '.join(ROLES)}")
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"Use at least {MIN_PASSWORD} characters")
    entries = _read()
    if any(e["email"] == email for e in entries):
        raise ValueError(f"{email} is already on the list")
    entries.append({"email": email, "name": name, "organization": organization, "role": role, "operator": operator,
                    "until": _check_date(until), "hash": hash_password(password), "session": 1,
                    "added": datetime.date.today().isoformat()})
    _write(entries)


def _change(email, change):
    """Apply change(entry) to this person's entry and save; False when there is no such person."""
    entries = _read()
    wanted = _key(email)
    for entry in entries:
        if entry["email"] == wanted:
            change(entry)
            _write(entries)
            return True
    return False


def extend(email, until):
    """A new last day (None = no end date)."""
    until = _check_date(until)

    def change(entry):
        entry["until"] = until
    return _change(email, change)


def set_password(email, password):
    """A new password; every browser signed in as this person is signed out."""
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"Use at least {MIN_PASSWORD} characters")

    def change(entry):
        entry["hash"] = hash_password(password)
        entry["session"] = entry.get("session", 1) + 1
    return _change(email, change)


def revoke(email):
    """Remove this person (their browsers are signed out at once: the cookie's email is no longer on the list)."""
    entries = _read()
    kept = [e for e in entries if e["email"] != _key(email)]
    if len(kept) == len(entries):
        return False
    _write(kept)
    return True


def listing():
    """Every person without the password hash."""
    return [{k: v for k, v in e.items() if k != "hash"} for e in _read()]


def _ask_password():
    first = getpass.getpass("Password: ")
    again = getpass.getpass("Again: ")
    if first != again:
        raise SystemExit("The two passwords differ.")
    return first


def main(argv=None):
    parser = argparse.ArgumentParser(prog="users", description="Who may sign in to Atlas")
    commands = parser.add_subparsers(dest="command", required=True)
    made = commands.add_parser("add", help="add a person (the password is asked for)")
    made.add_argument("email")
    made.add_argument("name")
    made.add_argument("--org", default=None)
    made.add_argument("--role", default="member", choices=ROLES)
    made.add_argument("--operator", default=None, help="a member's own operator, as on the target list")
    made.add_argument("--until", default=None, help="the last day it works, YYYY-MM-DD")
    commands.add_parser("list", help="everyone (no passwords)")
    longer = commands.add_parser("extend", help="a new last day")
    longer.add_argument("email")
    longer.add_argument("until", help="YYYY-MM-DD, or none")
    reset = commands.add_parser("password", help="a new password (signs that person out everywhere)")
    reset.add_argument("email")
    gone = commands.add_parser("revoke", help="remove a person")
    gone.add_argument("email")
    args = parser.parse_args(argv)

    try:
        if args.command == "add":
            add(args.email, args.name, _ask_password(), args.role, args.org, args.operator, args.until)
            print(f"Added {args.email}.")
        elif args.command == "list":
            for e in listing():
                ends = e.get("until") or "no end date"
                print(f"{e['email']:<36} {e['role']:<12} {e.get('organization') or '':<28} until {ends}")
        elif args.command == "extend":
            until = args.until
            if until.lower() == "none":
                until = None
            print({True: f"{args.email} now works until {until or 'no end date'}.",
                   False: f"No such person: {args.email}"}[extend(args.email, until)])
        elif args.command == "password":
            done = set_password(args.email, _ask_password())
            print({True: "Password changed; signed out everywhere.", False: f"No such person: {args.email}"}[done])
        elif args.command == "revoke":
            print({True: f"Removed {args.email}.", False: f"No such person: {args.email}"}[revoke(args.email)])
    except ValueError as e:
        raise SystemExit(str(e))


if __name__ == "__main__":
    main()
