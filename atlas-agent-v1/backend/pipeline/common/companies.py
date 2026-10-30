import re
import pandas as pd
from sqlalchemy import select, func
from ...db import get_engine, volumes, petrinex_ba, company_links
from .silver import match_key

# Links company names as other sources publish them to Petrinex BA codes, by exact rules only (never fuzzy
# matching: a wrong link would put another company's numbers in a report). The seed of the companies table
# (roadmap step 2), which will add parents, predecessors and hand-checked aliases.

_ba_row = re.compile(r"^(\S+) (.*?) (CONTINUED OUT/AMALGAMATED|CONTINUED OUT|NON REGISTERED|\S+) \d{4}-\d{2}-\d{2}")


def ba_code_index():
    """{match key: BA code}, in this order, each step only for names not taken yet (a code that reports volumes
    wins over a BA-list name):
    1. the names operators report Alberta volumes under (a name used by two codes goes to the one that reported most
       recently);
    2. the names operators report Saskatchewan volumes under. A company in both provinces has a code in each; its
       Saskatchewan code joins the Alberta code's company group, so the Alberta code stands for both (before
       2026-10-02 both provinces' names were mixed in one step, and a name both codes reported in the latest month
       was dropped: GHGRP would have lost e.g. CNRL's links);
    3. the names operators report British Columbia volumes under (BC codes join the Alberta code's group the same way;
       after Alberta's so a name both report still maps to the Alberta code);
    4. ACTIVE companies in the (Alberta) BA list.
    A name still shared by two codes is left out rather than guessed."""
    index = {}
    with get_engine().connect() as conn:
        reporters = pd.read_sql(select(volumes.c.operator_ba_id, volumes.c.operator_name, volumes.c.province,
                                       func.max(volumes.c.production_month).label("last_month"))
                                .group_by(volumes.c.operator_ba_id, volumes.c.operator_name, volumes.c.province), conn)
        ba_rows = [row for (row,) in conn.execute(select(petrinex_ba.c.row_text))]
    reporters["key"] = reporters.operator_name.map(match_key)

    def add_reporters(province):
        found = {}
        for key, group in reporters[(reporters.key != "") & (reporters.province == province)].groupby("key"):
            latest = group[group.last_month == group.last_month.max()]
            if key not in index and latest.operator_ba_id.nunique() == 1:
                found[key] = latest.operator_ba_id.iloc[0]
        index.update(found)

    add_reporters("AB")
    add_reporters("SK")
    add_reporters("BC")
    active = {}
    for row in ba_rows:
        m = _ba_row.match(row)
        if m and m.group(3) == "ACTIVE":
            active.setdefault(match_key(m.group(2)), set()).add(m.group(1))
    for key, codes in active.items():
        if key and key not in index and len(codes) == 1:
            index[key] = next(iter(codes))
    return index


def business_number_index(source):
    """{business number: BA code} from the links a source already made (e.g. GHGRP's, which always have a BN)."""
    with get_engine().connect() as conn:
        rows = conn.execute(select(company_links.c.business_number, company_links.c.ba_code)
                            .where((company_links.c.source == source) & company_links.c.ba_code.isnot(None)
                                   & company_links.c.business_number.isnot(None))).all()
    by_bn = {}
    for bn, ba in rows:
        by_bn.setdefault(bn, set()).add(ba)
    return {bn: codes.pop() for bn, codes in by_bn.items() if len(codes) == 1}  # a BN on two codes: left out


def link(companies, index, by_bn=None):
    """companies: DataFrame of published_name (+ business_number). Returns it with ba_code and method:
    exact name match first, then the business number (if `by_bn` is given)."""
    out = companies.drop_duplicates().copy()
    out["ba_code"] = out.published_name.map(match_key).map(index)
    out["method"] = out.ba_code.notna().map({True: "name", False: None})
    if by_bn and "business_number" in out:
        via_bn = out.ba_code.isna() & out.business_number.isin(by_bn.keys())
        out.loc[via_bn, "ba_code"] = out.loc[via_bn, "business_number"].map(by_bn)
        out.loc[via_bn, "method"] = "business number"
    if "business_number" not in out:
        out["business_number"] = None
    return out[["published_name", "business_number", "ba_code", "method"]]


def linked_names(source, ba_codes):
    """The names a source publishes for these BA codes."""
    with get_engine().connect() as conn:
        return sorted({name for (name,) in conn.execute(
            select(company_links.c.published_name).where((company_links.c.source == source)
                                                         & company_links.c.ba_code.in_(list(ba_codes))))})
