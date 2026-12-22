import pandas as pd
from . import map_data, map_well_facts

# The Operators page's Activity view, Spuds: the wells an operator holds today (the map's licensee, through the company
# group's codes, as everywhere else in Atlas) that were spudded since FIRST_SPUD, each with its spud date and, for BC
# wells, the rig release date, drill days and measured depth from BCER's drilling records (bc_well_metrics; Alberta and
# Saskatchewan publish no rig release date). Every value comes from the map's cached data. Read-only.

FIRST_SPUD = "2022-01-01"  # the Operators page's months start in 2022-01
FIELDS = ["id", "name", "province", "licence", "status", "formation", "direction", "spud", "month", "rig_release",
          "drill_days", "td_m"]


def operator_drilling(codes):
    """{"wells": {fields, rows}}: the wells `codes` hold that were spudded on or after FIRST_SPUD, oldest spud first."""
    d = map_data._data()
    wells = d["wells"]
    held = wells[wells.operator.isin(list(codes))]
    extra = map_well_facts._well_extra(d)    # {(province, licence): (first spud date, direction)}
    facts = map_well_facts._bc_facts(d)      # {WA number: {fact: value}} for BC wells

    rows = []
    for w in held.itertuples(index=False):
        spud, direction = extra.get((w.province, w.licence_number), (None, None))
        # no spud date (missing values can come through as NaN, not None), or one before the page's months
        if not isinstance(spud, str) or spud < FIRST_SPUD:
            continue
        rig_release = None
        drill_days = None
        td_m = None
        if w.province == "BC":
            fact = facts.get(w.licence_number) or {}
            rig_release = fact.get("rig_release_date")
            drill_days = fact.get("drill_days")
            td_m = fact.get("td_m")
        # a well's name, else the map's label (many Alberta wells have no name on the map)
        name = w.well_name
        if not isinstance(name, str) or not name:
            name = w.label
        rows.append([w.id, name, w.province, w.licence_number, w.status, w.formation, direction, spud, spud[:7],
                     rig_release, drill_days, td_m])

    frame = pd.DataFrame(rows, columns=FIELDS).sort_values(["spud", "province", "licence"])
    frame = frame.astype(object).where(frame.notna(), None)
    return {"wells": {"fields": FIELDS, "rows": frame.values.tolist()}}
