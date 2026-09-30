import re
from datetime import datetime
import pandas as pd
from sqlalchemy import select, delete, insert
from ...db import get_engine, loads, facility_operator_history, facility_transfers, companies, petrinex_ba

# Facilities moving from one operator to another, per month, from Petrinex Facility Operator History. Many facilities
# moving from one operator to another in the same month is a deal. Each move is labelled:
#   internal        both operators are in the same confirmed company group (reference/company_review.csv), and the
#                   seller isn't a confirmed successor: a reorganisation, not a deal
#   merger          the seller is a confirmed successor of the buyer's group, or its BA code was amalgamated within
#                   MERGER_MONTHS of the move (the company was bought)
#   asset transfer  anything else (an asset sale; the seller carries on)

SOURCE = "facility_transfers"  # its key in the `loads` table
MERGER_MONTHS = 6
DEAL_FACILITIES = 10           # a move of at least this many facilities in one month counts as a deal
# A BA-list row whose status is AMALGAMATED: code, then the status date's month
_amalgamated = re.compile(r"^(\S+) .*? (?:CONTINUED OUT/AMALGAMATED|AMALGAMATED) (\d{4}-\d{2})-\d{2}")


def _months_apart(a, b):
    return abs((int(a[:4]) * 12 + int(a[5:7])) - (int(b[:4]) * 12 + int(b[5:7])))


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
    def kind(r):
        same_group = groups.get(r.from_ba) and groups.get(r.from_ba) == groups.get(r.to_ba)
        if same_group and r.from_ba in successors:
            return "merger"  # bought: that's why it is in the buyer's group
        if same_group:
            return "internal"
        when = merged_on.get(r.from_ba)
        return "merger" if when and _months_apart(when, r.month) <= MERGER_MONTHS else "asset transfer"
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
    records = [{k: (None if pd.isna(v) else (v.item() if hasattr(v, "item") else v)) for k, v in r.items()}
               for r in df.to_dict("records")]
    with get_engine().begin() as conn:
        conn.execute(delete(facility_transfers))
        if records:
            conn.execute(insert(facility_transfers), records)
        conn.execute(delete(loads).where(loads.c.source == SOURCE))
        conn.execute(insert(loads).values(source=SOURCE, unit="table", rows=len(records), fingerprint=None,
                                          loaded_at=datetime.now().isoformat(timespec="seconds")))
    deals = df[(df.kind != "internal") & (df.facilities >= DEAL_FACILITIES)]
    print(f"[transfers] {len(df):,} operator moves, {len(deals):,} deals of {DEAL_FACILITIES}+ facilities")
    return len(df)
