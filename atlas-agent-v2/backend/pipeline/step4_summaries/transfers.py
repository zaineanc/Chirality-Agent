import re
from datetime import datetime
import pandas as pd
from sqlalchemy import select, delete, insert
from ...db import get_engine, loads, facility_operator_history, facility_transfers, companies, petrinex_ba
from ..step_log import say

# Facilities moving from one operator to another, per month, from Petrinex Facility Operator History. Many facilities
# moving from one operator to another in the same month is a deal. Each move is labelled:
#   internal        both operators are in the same confirmed company group (reference/company_review.csv), and the
#                   seller isn't a confirmed successor: a reorganisation, not a deal
#   merger          the seller is a confirmed successor of the buyer's group, or its BA code was amalgamated within
#                   MERGER_MONTHS of the move and this buyer got at least half of the facilities it moved in that
#                   window (the company was bought by this buyer; leftovers scattered to many operators aren't)
#   asset transfer  anything else (an asset sale; the seller carries on)

SOURCE = "facility_transfers"  # its key in the `loads` table
MERGER_MONTHS = 6
DEAL_FACILITIES = 10           # a move of at least this many facilities in one month counts as a deal
# A BA-list row whose status is AMALGAMATED: code, then the status date's month
_amalgamated = re.compile(r"^(\S+) .*? (?:CONTINUED OUT/AMALGAMATED|AMALGAMATED) (\d{4}-\d{2})-\d{2}")


def _months_apart(a, b):
    return abs((int(a[:4]) * 12 + int(a[5:7])) - (int(b[:4]) * 12 + int(b[5:7])))


def _plain(value):
    """numpy/pandas values as plain Python values (None for missing), so any database driver accepts them."""
    if pd.isna(value):
        return None
    if hasattr(value, "item"):  # a numpy scalar
        return value.item()
    return value


def compute_transfers():
    """One row per month × from × to: how many facilities moved (and of which types), and what kind of move."""
    h = facility_operator_history.c
    with get_engine().connect() as conn:
        rows = pd.read_sql(select(h.facility_id, h.facility_type, h.operator_ba, h.operator_name, h.start_month), conn)
        groups = dict(conn.execute(select(companies.c.main_ba_code, companies.c.group_company_id)).all())
        successors = {code for (code,) in conn.execute(select(companies.c.main_ba_code)
                                                       .where(companies.c.relation == "successor"))}
    columns = [c.name for c in facility_transfers.columns]
    if rows.empty:
        return pd.DataFrame(columns=columns)
    rows = rows.sort_values(["facility_id", "start_month"])
    rows["from_ba"] = rows.groupby("facility_id").operator_ba.shift()
    rows["from_name"] = rows.groupby("facility_id").operator_name.shift()
    moves = rows[rows.from_ba.notna() & (rows.from_ba != rows.operator_ba)].rename(
        columns={"start_month": "month", "operator_ba": "to_ba", "operator_name": "to_name"})

    by = moves.groupby(["month", "from_ba", "to_ba"])
    out = by.agg(facilities=("facility_id", "nunique"), from_name=("from_name", "last"), to_name=("to_name", "last"))
    out["facility_types"] = by.facility_type.agg(
        lambda types: "; ".join(f"{t} {n:,}" for t, n in types.value_counts().head(3).items()))
    out = out.reset_index()

    merged_on = _merger_months()
    # An amalgamated company's buyer is the operator that got most of its facilities around the amalgamation; its
    # small sales to others in those months stay asset transfers
    near = out[[bool(merged_on.get(r.from_ba)) and _months_apart(merged_on[r.from_ba], r.month) <= MERGER_MONTHS
                for r in out.itertuples()]]
    main_buyer = {}
    if len(near):
        pairs = near.groupby(["from_ba", "to_ba"]).facilities.sum().reset_index()
        pairs["share"] = pairs.facilities / pairs.groupby("from_ba").facilities.transform("sum")
        # at least half of what the seller moved in the window: scattered leftovers have no buyer
        main_buyer = pairs[pairs.share >= 0.5].set_index("from_ba").to_ba.to_dict()

    def kind(r):
        same_group = groups.get(r.from_ba) and groups.get(r.from_ba) == groups.get(r.to_ba)
        if same_group and r.from_ba in successors:
            return "merger"  # bought: that's why it is in the buyer's group
        if same_group:
            return "internal"
        when = merged_on.get(r.from_ba)
        amalgamated_into = when and _months_apart(when, r.month) <= MERGER_MONTHS and main_buyer.get(r.from_ba) == r.to_ba
        if amalgamated_into:
            return "merger"
        return "asset transfer"
    out["kind"] = [kind(r) for r in out.itertuples()]
    return out[columns]


def _merger_months():
    """{BA code: the month it was amalgamated}, from the BA list (codes whose status is AMALGAMATED)."""
    found = {}
    with get_engine().connect() as conn:
        for (row,) in conn.execute(select(petrinex_ba.c.row_text)):
            m = _amalgamated.match(row)
            if m:
                found.setdefault(m.group(1), m.group(2))
    return found


def build_transfers():
    """Rebuild facility_transfers and its `loads` record in one transaction. Returns the number of rows."""
    df = compute_transfers()
    records = [{k: _plain(v) for k, v in r.items()} for r in df.to_dict("records")]
    with get_engine().begin() as conn:
        conn.execute(delete(facility_transfers))
        if records:
            conn.execute(insert(facility_transfers), records)
        conn.execute(delete(loads).where(loads.c.source == SOURCE))
        conn.execute(insert(loads).values(source=SOURCE, unit="table", rows=len(records), fingerprint=None,
                                          loaded_at=datetime.now().isoformat(timespec="seconds")))
    deals = df[(df.kind != "internal") & (df.facilities >= DEAL_FACILITIES)]
    say("transfers", f"built, {len(df):,} operator moves, {len(deals):,} deals of {DEAL_FACILITIES}+ facilities")
    return len(df)
