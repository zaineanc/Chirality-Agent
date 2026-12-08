"""Who may see and review what (mock roles from demo_accounts.json; real sign-in replaces the accounts, not these rules).

- admin: the non-profit's staff: everything.
- intermediary: neutral, under confidentiality: every submission, private included, and its dead letters.
- reviewer: an operator's representative: public submissions of OTHER operators and the pipeline's dead letters
  (public data); never private files (competitors may not see raw data: the brief's Competition Act rule) nor its own
  operator's submissions (a conflict of interest).
- member: an operator's user: approved public files, and everything of its own organization."""

REVIEW_ROLES = ("admin", "intermediary", "reviewer")


def role(account):
    return account.get("role") or "member"


def reviews(account):
    """Whether the account reviews at all (sees the Review tab)."""
    return role(account) in REVIEW_ROLES


def can_review(account, record):
    """Whether the account may review (approve, reject, read the dead letters of) this submission."""
    kind = role(account)
    if kind in ("admin", "intermediary"):
        return True
    if kind == "reviewer":
        return record.get("access") == "public" and record.get("organization") != account.get("organization")
    return False


def sees(account, record):
    """Whether the account may see (list, open, download) this submission."""
    if record.get("status") == "approved" and record.get("access") == "public":
        return True
    if record.get("organization") == account.get("organization"):
        return True
    return can_review(account, record)


def sees_letter(account, letter, records):
    """Whether the account may see a dead letter. `records` = {record id: record} for submissions' letters."""
    if letter["origin"] == "pipeline":
        return reviews(account)
    record = records.get(letter["origin_key"])
    if record is None:   # its record is gone: only the admin tidies those
        return role(account) == "admin"
    return record.get("organization") == account.get("organization") or can_review(account, record)


def decides_letter(account, letter, records):
    """Whether the account may dismiss or send back a dead letter (members see their own, never decide)."""
    if letter["origin"] == "pipeline":
        return reviews(account)
    record = records.get(letter["origin_key"])
    if record is None:
        return role(account) == "admin"
    return can_review(account, record)
