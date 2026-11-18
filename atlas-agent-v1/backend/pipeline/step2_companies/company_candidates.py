import os
import re
import pandas as pd
from sqlalchemy import select
from ...core.config import DATA_DIR
from ...db import (get_engine, operator_summary, petrinex_facilities, ghgrp_emissions, company_links, companies,
                  company_identifiers)
from .company_ids import REVIEW_FILE, REVIEW_COLUMNS, PLACEHOLDER_BNS, load_review, _petrinex_names
from ..common.silver import match_key

# Suggests company links for a person to check in reference/company_review.csv; none is applied until it is
# marked "confirmed". Three kinds, each with its evidence and a strength:
#   subsidiary  Petrinex operators sharing a distinctive brand word (e.g. two KEYERA codes)
#   alias       GHGRP oil & gas reporters no rule linked (e.g. a subsidiary partnership), with a brand-matched parent
#   successor   merged (AMALGAMATED) codes, and the operator that now runs most facilities still named after them
#   (plus, for either kind: two BA codes sharing one CRA Business Number, strong evidence)
# The first run writes the review file; later updates write only new candidates to data/company_candidates.csv.

CANDIDATES_FILE = os.path.join(DATA_DIR, "company_candidates.csv")
# Words too common to tie two companies together
GENERIC = set("""ENERGY RESOURCES RESOURCE OIL OILS GAS PETROLEUM PETROLEUMS EXPLORATION EXPLORATIONS CANADA CANADIAN
OPERATING OPERATIONS PARTNERSHIP HOLDINGS PRODUCTION PRODUCTIONS MIDSTREAM NGL INFRASTRUCTURE SERVICES ALBERTA NEW
WEST WESTERN NORTH NORTHERN SOUTH SOUTHERN EAST EASTERN PACIFIC PRAIRIE PRAIRIES GROUP INTERNATIONAL NATURAL AND OF
THE AMERICA AMERICAN CORPORATION TRUST FUND INVESTMENTS VENTURES DEVELOPMENT CAPITAL SANDS OILSANDS CITY""".split())
OIL_AND_GAS_NAICS = ("211", "486")
STRONG_SHARE, STRONG_FACILITIES = 0.5, 5


def brand(name):
    """The first distinctive word of a company name ("KEYERA ENERGY LTD." → "KEYERA"), or ""."""
    return next((w for w in match_key(name).split() if w not in GENERIC and len(w) > 2 and not w.isdigit()), "")


def _operators(conn):
    ops = pd.read_sql(select(operator_summary.c.ba_code, operator_summary.c.operator_name, operator_summary.c.ba_status,
                             operator_summary.c.ba_status_date, operator_summary.c.last_month,
                             operator_summary.c.boe_per_day, operator_summary.c.facilities_active), conn)
    ops["brand"] = ops.operator_name.map(brand)
    return ops.fillna({"boe_per_day": 0, "facilities_active": 0})


def _leaders(ops):
    """{brand: (BA code, name)} of the ACTIVE operator with the most production (then facilities) per brand."""
    active = ops[(ops.ba_status == "ACTIVE") & (ops.brand != "")]
    active = active.sort_values(["boe_per_day", "facilities_active"], ascending=False).drop_duplicates("brand")
    return {r.brand: (r.ba_code, r.operator_name) for r in active.itertuples()}


def _row(kind, child_code, child_name, parent, evidence, strength, since=""):
    parent_code, parent_name = parent or ("", "")
    note = ""
    if not parent:
        note = "fill in parent_ba_code if you know it"
    return {"kind": kind, "child_ba_code": child_code, "child_name": child_name, "parent_ba_code": parent_code,
            "parent_name": parent_name, "since": since, "evidence": evidence, "strength": strength,
            "status": "candidate", "note": note}


def suggest():
    """Every candidate link the data suggests, as review-file rows (status "candidate")."""
    with get_engine().connect() as conn:
        ops = _operators(conn)
        facilities = pd.read_sql(select(petrinex_facilities.c.operator_ba, petrinex_facilities.c.row_text), conn)
        ghgrp = pd.read_sql(select(ghgrp_emissions.c.company_legal_name, ghgrp_emissions.c.business_number,
                                   ghgrp_emissions.c.year, ghgrp_emissions.c.naics_code, ghgrp_emissions.c.total_co2e_t), conn)
        linked = {n for (n,) in conn.execute(select(company_links.c.published_name).where(
            (company_links.c.source == "ghgrp") & company_links.c.ba_code.isnot(None)))}
    leaders, rows = _leaders(ops), []

    # Families: codes sharing a brand word, under the brand's leading ACTIVE operator
    for word, group in ops[ops.brand != ""].groupby("brand"):
        if len(group) < 2 or word not in leaders:
            continue
        for r in group[group.ba_code != leaders[word][0]].itertuples():
            rows.append(_row("subsidiary", r.ba_code, r.operator_name, leaders[word],
                             f"both named {word}; {r.ba_status} {r.ba_status_date or ''}, last reported {r.last_month}",
                             "check"))

    # Aliases: GHGRP oil & gas reporters no rule linked, largest emitters first
    if len(ghgrp):
        latest = ghgrp.year.max()
        og = ghgrp[(ghgrp.year == latest) & ghgrp.naics_code.str.startswith(OIL_AND_GAS_NAICS, na=False)
                   & ~ghgrp.company_legal_name.isin(linked)]
        by_name = og.groupby(["company_legal_name"]).agg(t=("total_co2e_t", "sum"), bn=("business_number", "first"))
        for name, r in by_name.sort_values("t", ascending=False).iterrows():
            rows.append(_row("alias", "", name, leaders.get(brand(name)),
                             f"GHGRP {latest}: {r.t:,.0f} t CO2e, BN {r.bn}; no exact name match", "check"))

    # Successors: the operator now running most facilities still named after a merged code
    facilities["name"] = facilities.row_text.str.slice(12, 60)  # after the 11-character facility code
    for r in ops[ops.ba_status.str.contains("AMALGAMATED", na=False) & (ops.brand != "")].itertuples():
        named = facilities[facilities.name.str.contains(rf"\b{re.escape(r.brand)}\b", regex=True)
                           & facilities.operator_ba.notna() & (facilities.operator_ba != r.ba_code)]
        if len(named) < 2:
            continue
        counts = named.operator_ba.value_counts()
        top, share = counts.index[0], counts.iloc[0] / len(named)
        top_name = ops.set_index("ba_code").operator_name.get(top, "")
        strength = "weak"
        if share >= STRONG_SHARE and counts.iloc[0] >= STRONG_FACILITIES:
            strength = "strong"
        rows.append(_row("successor", r.ba_code, r.operator_name, (top, top_name),
                         f"{counts.iloc[0]} of {len(named)} facilities named {r.brand} now under {top}; "
                         f"{r.ba_status} {r.ba_status_date or ''}, last reported {r.last_month}",
                         strength, since=r.ba_status_date or ""))

    # Shared Business Numbers: two BA codes linked (through GHGRP or grants names) to the same CRA BN are usually one
    # legal entity or its successor. Strong, but still checked: a facility that changed hands can carry a BN across.
    with get_engine().connect() as conn:
        bns = pd.read_sql(select(company_identifiers.c.value, companies.c.main_ba_code, companies.c.name)
                          .join(companies, companies.c.company_id == company_identifiers.c.company_id)
                          .where(company_identifiers.c.id_type == "business_number").distinct(), conn)
        _, listed = _petrinex_names(conn)  # every BA code's status, including codes that report no volumes
    info = ops.set_index("ba_code")

    def status(code):
        """A BA code's status: from the operators with volumes, else from Petrinex's full list ("" if unlisted)."""
        if code in info.index:
            return info.ba_status[code]
        return listed.get(code, ("", ""))[1]

    for bn, group in bns[~bns.value.isin(PLACEHOLDER_BNS)].groupby("value"):
        names = dict(zip(group.main_ba_code, group.name))
        if len(names) < 2:
            continue
        ranked = sorted(names, key=lambda c: (status(c) != "ACTIVE", -(info.boe_per_day.get(c, 0) or 0),
                                              -(info.facilities_active.get(c, 0) or 0)))
        parent = (ranked[0], names[ranked[0]])
        for child in ranked[1:]:
            # an amalgamated child was taken over by the parent, dated by its status change
            kind, since = "subsidiary", ""
            if "AMALGAMATED" in str(status(child)):
                kind, since = "successor", info.ba_status_date.get(child) or ""
            rows.append(_row(kind, child, names[child], parent,
                             f"same CRA Business Number {bn} (GHGRP/grants): related, but check which is the parent",
                             "strong", since=since))
    return _merge(pd.DataFrame(rows, columns=REVIEW_COLUMNS))


def _merge(df):
    """One row per child and parent: evidence joined, the strongest strength kept, successor over subsidiary."""
    order = {"strong": 0, "weak": 1, "check": 2}
    coded = df[df.child_ba_code != ""]
    merged = []
    for _, group in coded.groupby(["child_ba_code", "parent_ba_code"], sort=False):
        row = group.iloc[0].to_dict()
        row["evidence"] = "; ".join(dict.fromkeys(group.evidence))
        row["strength"] = min(group.strength, key=order.get)
        if (group.kind == "successor").any():
            row["kind"] = "successor"
        row["since"] = next((s for s in group.since if s), "")
        merged.append(row)
    return pd.concat([pd.DataFrame(merged, columns=REVIEW_COLUMNS), df[df.child_ba_code == ""]], ignore_index=True)


def _key(df):
    return df.kind + "|" + df.child_ba_code + "|" + df.child_name.str.upper()


def write_candidates(review_path=REVIEW_FILE, candidates_path=CANDIDATES_FILE):
    """Write the review file if there is none yet; otherwise write the candidates it doesn't have yet to
    data/company_candidates.csv. Returns (path written, number of rows)."""
    found = suggest()
    if not os.path.isfile(review_path):
        os.makedirs(os.path.dirname(review_path), exist_ok=True)
        found.to_csv(review_path, index=False, encoding="utf-8", lineterminator="\n")
        return review_path, len(found)
    new = found[~_key(found).isin(set(_key(load_review(review_path))))]
    new.to_csv(candidates_path, index=False, encoding="utf-8", lineterminator="\n")
    return candidates_path, len(new)
