import os
from datetime import datetime
import pandas as pd
from sqlalchemy import select, func, delete, insert
from ...core.config import PROJECT_ROOT
from ...db import (get_engine, loads, volumes, petrinex_ba, company_links, companies, company_identifiers, unique_rows,
                  business_associates, facility_operator_history)
from ..common import quality
from ..common.companies import _ba_row
from ..common.silver import records, match_key
from ..step_log import say

# Our own company IDs. Every BA code in the data is a company ("CO-" + the code); a company collects its BA
# codes, published names and Business Numbers, and can have a parent: a subsidiary's parent, or the buyer of a
# merged company. Parents come only from reference/company_review.csv rows a person marked "confirmed" (the data
# suggests candidates, see company_candidates.py; nothing is linked by guessing). Rebuilt whole on every update.

REVIEW_FILE = os.path.join(PROJECT_ROOT, "reference", "company_review.csv")
REVIEW_COLUMNS = ["kind", "child_ba_code", "child_name", "parent_ba_code", "parent_name", "since", "evidence",
                  "strength", "status", "note"]
# subsidiary: child_ba_code belongs to parent_ba_code's company group
# successor:  child_ba_code was merged into parent_ba_code's company (since = the merger date, if known)
# alias:      child_name (a name another source publishes, with no BA code of its own) is parent_ba_code's company
KINDS = ("subsidiary", "successor", "alias")
SOURCE = "companies"  # key in loads and quality_checks
PLACEHOLDER_BNS = {"123456789", "000000000", "111111111", "999999999"}  # seen in GHGRP: not a real BN
# Provinces whose official amalgamations (Petrinex Business Associate lists) become successor links automatically:
# Saskatchewan (user's decision, 2026-10-05). Alberta's are stored in business_associates but not applied.
AMALGAMATION_PROVINCES = ("SK",)


def load_review(path=REVIEW_FILE):
    """The review file as a DataFrame (empty if there is none yet)."""
    if not os.path.isfile(path):
        return pd.DataFrame(columns=REVIEW_COLUMNS)
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [c for c in REVIEW_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{path} is missing columns: {', '.join(missing)}")
    return df[REVIEW_COLUMNS].apply(lambda col: col.str.strip())


def _petrinex_names(conn):
    """({BA code: latest name it reported volumes under}, {BA code: (BA-list name, status)})."""
    v = volumes.c
    reported = pd.read_sql(select(v.operator_ba_id, v.operator_name, func.max(v.production_month).label("month"))
                           .group_by(v.operator_ba_id, v.operator_name), conn)
    latest = reported.sort_values("month").drop_duplicates("operator_ba_id", keep="last")
    listed = {}
    for (row,) in conn.execute(select(petrinex_ba.c.row_text).order_by(petrinex_ba.c.position)):
        m = _ba_row.match(row)
        if m:
            listed.setdefault(m.group(1), (m.group(2), m.group(3)))
    return dict(zip(latest.operator_ba_id, latest.operator_name)), listed


def _provinces(conn):
    """{BA code: province} for every code in the volumetric data."""
    return dict(conn.execute(select(volumes.c.operator_ba_id, volumes.c.province).distinct()).all())


def same_company_links(reported, provinces, listed=None):
    """{Saskatchewan or BC code: Alberta code} where the code's name, cleaned (match_key), equals exactly one Alberta
    code's: the same company registered in several provinces (each regulator gives a province its own codes). A BC
    code with no Alberta reporter of that name falls back to the one ACTIVE code of that name in the Alberta BA list
    (`listed`, {code: (name, status)}), as `companies.ba_code_index` does: PETRONAS and Pacific Canbriam report
    volumes in BC only. Saskatchewan's links use Alberta reporters only (unchanged)."""
    ab = {}
    for code, name in reported.items():
        if provinces.get(code, "AB") == "AB":
            ab.setdefault(match_key(name), []).append(code)
    unique = {key: codes[0] for key, codes in ab.items() if key and len(codes) == 1}
    active = {}
    for code, (name, status) in (listed or {}).items():
        if status == "ACTIVE":
            active.setdefault(match_key(name), []).append(code)
    bc_twin = {key: codes[0] for key, codes in active.items() if key and len(codes) == 1 and key not in ab}
    bc_twin.update(unique)
    links = {}
    for code, name in reported.items():
        key = match_key(name)
        if provinces.get(code) == "SK" and key in unique:
            links[code] = unique[key]
        elif provinces.get(code) == "BC" and key in bc_twin:
            links[code] = bc_twin[key]
    return links


def _amalgamations(conn):
    """({child code: (parent code, merger date, parent name)} for AMALGAMATION_PROVINCES, {code: legal name},
    the codes that have operated a facility in those provinces)."""
    b = business_associates.c
    rows = pd.read_sql(select(b.ba_code, b.legal_name, b.amalgamated_into, b.amalgamated_into_name, b.status_date)
                       .where(b.province.in_(AMALGAMATION_PROVINCES)), conn)
    h = facility_operator_history.c
    operators = {code for (code,) in conn.execute(select(h.operator_ba).where(h.province.in_(AMALGAMATION_PROVINCES))
                                                  .distinct())}
    merged = rows[rows.amalgamated_into.notna() & (rows.amalgamated_into != rows.ba_code)]
    links = {r.ba_code: (r.amalgamated_into, r.status_date, r.amalgamated_into_name) for r in merged.itertuples()}
    return links, dict(zip(rows.ba_code, rows.legal_name)), operators


def _top(table, company_id):
    """The top of a company's parent chain as the table stands (stops on a cycle)."""
    seen = {company_id}
    while (parent := table[company_id[3:]]["parent_company_id"]) and parent not in seen:
        seen.add(parent)
        company_id = parent
    return company_id


def apply_amalgamations(table, ids, links, names, operators):
    """Make each amalgamated company that matters to our data (it has a company row, or has operated a facility) a
    successor of the company it was amalgamated into, adding that company (and the next one up, for a chain) when
    it isn't in the table yet. A child that already has a parent (a confirmed review row) keeps it; a link that
    would close a loop is skipped. Returns (applied, kept review links, skipped loops)."""
    applied, kept, loops = 0, 0, []
    todo = sorted(child for child in links if child in table or child in operators)
    done = set()
    while todo:
        child = todo.pop(0)
        if child in done:
            continue
        done.add(child)
        parent, since, parent_name = links[child]
        for code, name in ((child, names.get(child)), (parent, parent_name or names.get(parent))):
            if code not in table:
                table[code] = {"company_id": f"CO-{code}", "name": name or code, "main_ba_code": code,
                               "parent_company_id": None, "relation": None, "since": None}
                ids.append((f"CO-{code}", "ba_code", code, "petrinex", "self"))
                if name:
                    ids.append((f"CO-{code}", "name", name, "petrinex", "self"))
        if table[child]["parent_company_id"]:
            kept += 1
            continue
        if _top(table, f"CO-{parent}") == f"CO-{child}":
            loops.append(f"{child} → {parent}")
            continue
        table[child].update(parent_company_id=f"CO-{parent}", relation="successor", since=since)
        applied += 1
        if parent in links:
            todo.append(parent)
    return applied, kept, loops


def _groups(parents):
    """{company: top of its parent chain} and the companies caught in a cycle (a → b → a)."""
    groups, cycles = {}, set()
    for company in parents:
        seen, current = [company], company
        while parents.get(current):
            current = parents[current]
            if current in seen:
                cycles.update(seen)
                break
            seen.append(current)
        groups[company] = current
    return groups, cycles


def compute_companies(review_path=REVIEW_FILE):
    """(companies DataFrame, identifiers DataFrame, quality checks), without saving."""
    with get_engine().connect() as conn:
        reported, listed = _petrinex_names(conn)
        provinces = _provinces(conn)
        links = pd.read_sql(select(company_links), conn)
        amalgamations, ba_names, operators = _amalgamations(conn)
    review = load_review(review_path)
    confirmed = review[review.status.str.lower() == "confirmed"]

    codes = set(reported) | set(links.ba_code.dropna())
    codes |= {c for c in pd.concat([confirmed.child_ba_code, confirmed.parent_ba_code]) if c in listed}
    same_company = same_company_links(reported, provinces, listed)
    codes |= set(same_company.values())  # a BC company's Alberta twin may report no volumes of its own
    table = {code: {"company_id": f"CO-{code}", "name": reported.get(code) or listed.get(code, (code,))[0],
                    "main_ba_code": code, "parent_company_id": None, "relation": None, "since": None}
             for code in sorted(codes)}

    ids = []
    for code, company in table.items():
        ids.append((company["company_id"], "ba_code", code, "petrinex", "self"))
        for name in {reported.get(code), listed.get(code, (None,))[0]} - {None}:
            ids.append((company["company_id"], "name", name, "petrinex", "self"))
    for link in links[links.ba_code.isin(codes)].itertuples():
        ids.append((f"CO-{link.ba_code}", "name", link.published_name, link.source, link.method))
        if isinstance(link.business_number, str) and link.business_number:  # missing ones arrive as NaN
            ids.append((f"CO-{link.ba_code}", "business_number", link.business_number, link.source, link.method))

    unusable = []
    # A child confirmed under two different parents is a contradiction: neither is applied until one is rejected
    links_by_child = confirmed[confirmed.kind.str.lower().isin(["subsidiary", "successor"])].groupby("child_ba_code")
    conflicting = {child for child, rows in links_by_child if rows.parent_ba_code.nunique() > 1}
    for child in sorted(conflicting):
        parents = ", ".join(sorted(links_by_child.get_group(child).parent_ba_code.unique()))
        unusable.append(f"{child} is confirmed under different parents ({parents}): none applied")
    for row in confirmed.itertuples():
        if row.child_ba_code in conflicting:
            continue
        kind, parent = row.kind.lower(), row.parent_ba_code
        if kind not in KINDS or parent not in table:
            unusable.append(f"{row.kind} {row.child_ba_code or row.child_name} → {parent}: unknown kind or parent code")
        elif kind == "alias":
            if row.child_name:
                ids.append((f"CO-{parent}", "name", row.child_name, "review", "confirmed"))
            else:
                unusable.append(f"alias → {parent}: no child_name")
        elif row.child_ba_code not in table or row.child_ba_code == parent:
            unusable.append(f"{kind} {row.child_ba_code} → {parent}: unknown or same child code")
        else:
            table[row.child_ba_code].update(parent_company_id=f"CO-{parent}", relation=kind, since=row.since or None)

    # Official amalgamations next (a confirmed review row for the same child, applied above, wins)
    amal_applied, amal_kept, amal_loops = apply_amalgamations(table, ids, amalgamations, ba_names, operators)

    # A Saskatchewan or BC code joins the group of the Alberta company with the same name (exact rule only; a
    # confirmed review row or an amalgamation for it is applied above and wins)
    linked = {"SK": 0, "BC": 0}
    for code, ab_code in same_company.items():
        if table[code]["parent_company_id"] is None:
            table[code].update(parent_company_id=f"CO-{ab_code}", relation="same company")
            linked[provinces[code]] += 1
    reporters = {province: sum(1 for p in provinces.values() if p == province) for province in linked}

    parents = {c["company_id"]: c["parent_company_id"] for c in table.values()}
    groups, cycles = _groups(parents)
    df = pd.DataFrame(table.values())
    df["group_company_id"] = df.company_id.map(groups)
    identifiers = pd.DataFrame(ids, columns=["company_id", "id_type", "value", "source", "method"]).drop_duplicates()

    bns = identifiers[identifiers.id_type == "business_number"].assign(group=lambda d: d.company_id.map(groups))
    bn_groups = bns.groupby("value").group.nunique()
    loops_skipped = ""
    if amal_loops:
        loops_skipped = f"; loops skipped: {', '.join(amal_loops)}"[:250]
    checks = [
        quality.Check("companies", "pass", f"{len(df):,}", f"{(df.parent_company_id.notna()).sum()} with a parent (confirmed, amalgamated or same company)"),
        quality.Check("every Petrinex reporter has a company", quality.pass_or(set(reported) <= set(df.main_ba_code)),
                      f"{len(set(reported) - set(df.main_ba_code))} missing", ""),
        quality.Check("no cycles in parent links", quality.pass_or(not cycles), f"{len(cycles)} companies",
                      ", ".join(sorted(cycles))[:300]),
        quality.Check("review rows applied", quality.pass_or(not unusable, "warn"),
                      f"{len(confirmed) - len(unusable)} of {len(confirmed)} confirmed", "; ".join(unusable)[:300]),
        quality.Check("Saskatchewan codes linked to an Alberta company", "pass", f"{linked['SK']} of {reporters['SK']}",
                      "same cleaned name as exactly one Alberta code"),
        quality.Check("British Columbia codes linked to an Alberta company", "pass", f"{linked['BC']} of {reporters['BC']}",
                      "same cleaned name as exactly one Alberta code"),
        quality.Check("official amalgamations applied", quality.pass_or(not amal_loops, "warn"),
                      f"{amal_applied} ({', '.join(AMALGAMATION_PROVINCES)})",
                      f"{amal_kept} kept a confirmed review link{loops_skipped}"),
        quality.Check("business number in one group only", quality.pass_or(not (bn_groups > 1).any(), "warn"),
                      f"{int((bn_groups > 1).sum())} shared", ", ".join(bn_groups[bn_groups > 1].index)[:300]),
        quality.Check("placeholder business numbers",
                      quality.pass_or(not bns.value.isin(PLACEHOLDER_BNS).any(), "warn"),
                      str(int(bns.value.isin(PLACEHOLDER_BNS).sum())), "e.g. 123456789: not a real BN"),
    ]
    return df, identifiers, checks


def build_companies(review_path=REVIEW_FILE):
    """Rebuild the companies tables and their `loads` record in one transaction (a failed check keeps the previous
    ones). Returns the number of companies."""
    df, identifiers, checks = compute_companies(review_path)
    quality.record(SOURCE, checks)
    with get_engine().begin() as conn:
        conn.execute(delete(companies))
        conn.execute(insert(companies), records(df[[c.name for c in companies.columns]]))
        conn.execute(delete(company_identifiers))
        conn.execute(insert(company_identifiers), records(unique_rows(company_identifiers, identifiers)))
        conn.execute(delete(loads).where(loads.c.source == SOURCE))
        conn.execute(insert(loads).values(source=SOURCE, unit="table", rows=len(df), fingerprint=None,
                                          loaded_at=datetime.now().isoformat(timespec="seconds")))
    say("companies", f"built, {len(df):,} companies ({(df.parent_company_id.notna()).sum()} with a parent), "
                     f"{len(identifiers):,} identifiers")
    return len(df)
