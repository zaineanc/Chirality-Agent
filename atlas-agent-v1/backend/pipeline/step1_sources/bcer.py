import io
import zipfile
from datetime import date
import pandas as pd
import numpy as np
from ...db import (business_associates, well_infrastructure, bc_well_production, volumes, facility_operator_history,
                   bc_well_injection, bc_codes, bc_completions, bc_frac_stages, bc_well_metrics, bc_casings, bc_well_locations,
                   bc_facilities, facility_volumes, volume_facilities)
from ...core.metrics import BC_NOT_BUILT
from ...core import geo
from ..common import quality
from ..common.base import PipelineSource
from ..common.bronze import fetch, last_fetched
from ..common.silver import text, number

# BC Energy Regulator (BCER) public downloads, https://www.bcogc.ca/data-centre/ : three files, all answer
# Last-Modified. Every CSV member has ONE title line before the header ("WELLS FILE"; facindex.csv: "Print Date": ...),
# is cp1252 (UTF-8 fails on byte 0x96), and has stray spaces in some column names ("Prod_days "). BC has no operator in
# its production file: volumes are credited to each well's current operator (wells.csv), pro forma. Licence: the user
# decided (2026-10-19) to use it as an internal tool; sharing BC data outside the company needs BCER's permission.
# Loaded so far: BC operators (clients.csv) into business_associates, wells into well_infrastructure and production
# (from 2022-01) into bc_well_production and, summed per month x operator x product, into volumes, and facility operator
# periods (f_operator.csv) into facility_operator_history, where step4_summaries/transfers.py finds BC operator changes.
# Flaring and venting (f_receipt.csv, facility receipts: mostly gas plants and compressor stations) go into volumes as
# FLARE / VENT gas under the facility's operator of that month. Its lease fuel is NOT loaded: some facilities report their
# whole throughput as fuel (one gas plant 4.5 million 10³m³ in 2025), so the figure can't be trusted.
# Injection and disposal (wtr_inj, gas_inj, water_gas_disposal) per well go into bc_well_injection with the scheme type of
# the injection's project (projects.csv); water injected + disposed also into volumes as INJ WATER (Alberta's
# water_injected_m3 includes disposal too). codes.csv (formation names, scheme types...) is kept whole in bc_codes.
# Wells: one row per well x drilling event (a well with no event gets event 00). A well's CURRENT status (the w_status row
# with no termination date) sits on its LATEST event's row only, so counts are per well, like Alberta's wellbores.
# Drilling and completions benchmark (2026-11-13): every frac stage (compl_wo.csv FRAC rows, all years) into
# bc_frac_stages, and one row per well into bc_well_metrics (drill_ev.csv, form_top.csv, the stages, and each well's
# first 6 / 12 producing months from the production history since 2007: zone_prd_2007_to_2015.csv is read for those only,
# bc_well_production still starts in 2022). BCER publishes no proppant or fluid volumes (Stimltn_vol is empty).

BASE = "https://iris.bcogc.ca/download/"
FILES = {name: BASE + name for name in ("prod_csv.zip", "drill_csv.zip", "facindex.csv")}
MIN_OPERATORS = 500  # clients.csv has 749
MIN_WELLS = 30_000   # wells.csv has 39,907
MIN_FACILITY_PERIODS = 40_000  # f_operator.csv has 46,367
MIN_PROD_ROWS = 400_000  # 505,579 completion-event months from 2022-01 (2026-10)
MIN_PLACED_SHARE = 0.99  # wells.csv: 39,817 of 39,907 wells have NAD83 coordinates (2026-10)
FIRST_PERIOD = "202201"  # Atlas holds volumes from 2022-01
EARLY_FROM = "200701"    # the production history read for wells' first months (a well producing then: start unknown)
PROD_MEMBERS = ("zone_prd_2007_to_2015.csv", "zone_prd_2016_to_2024.csv", "zone_prd_2025_to_present.csv")
MIN_METRIC_WELLS = 30_000  # one bc_well_metrics row per wells.csv well (39,907)
PAD_M = 60                # wells whose surface points are this close (chained) share a pad
CAMPAIGN_GAP_DAYS = 120   # spuds on a pad further apart than this start a new drilling campaign
NO_OPERATOR = "BC00000"  # BCER's own "No Operator or Non-Active Operator" client
PRODUCTS = (("GAS", "gas_e3m3"), ("OIL", "oil_m3"), ("COND", "cond_m3"), ("WATER", "water_m3"))  # ids metrics.VOLUMES reads

PROD_COLUMNS = ["Wa_num", "Compltn_event_seq", "Prod_period", "UWI", "Area_code", "Formtn_code", "Pool_seq",
                "Gas_prod_vol (e3m3)", "Oil_prod_vol (m3)", "Water_prod_vol (m3)", "Cond_prod_vol (m3)", "Prod_days",
                "Gas_prod_cum (e3m3)", "Oil_prod_cum (m3)", "Water_prod_cum (m3)", "Cond_prod_cum (m3)", "Project_code"]
# (file, member) -> the columns the later steps read; a missing one means BCER changed the layout
MEMBERS = {
    ("prod_csv.zip", "zone_prd_2007_to_2015.csv"): PROD_COLUMNS,
    ("prod_csv.zip", "zone_prd_2016_to_2024.csv"): PROD_COLUMNS,
    ("prod_csv.zip", "zone_prd_2025_to_present.csv"): PROD_COLUMNS,
    ("drill_csv.zip", "clients.csv"): ["Client Id", "Client Name", "Client Abbrev", "Client Eff Period"],
    ("drill_csv.zip", "wells.csv"): ["Well Surf Loc", "Well Name", "WA Num", "Surf Nad83 Lat", "Surf Nad83 Long",
                                    "Directional Flag", "Oper Id", "Well Area Name", "Surf UTM83 Northng", "Surf UTM83 Eastng",
                                    "Surf UTM Zone Num"],
    ("drill_csv.zip", "w_status.csv"): ["Wa Num", "Mode Code", "Fluid Type", "Ops Type", "Status Eff Date", "Status Term Date"],
    ("drill_csv.zip", "drill_ev.csv"): ["UWI", "WA NUM", "Drilling Event", "Spud Date", "Rig Rels Date", "Td Depth (m)",
                                       "Contrctr", "Td utm83 northng (m)", "Td utm83 eastng (m)"],
    ("drill_csv.zip", "form_top.csv"): ["Wa_num", "Drillng_event_seq", "Formtn_code", "Meas_formtn_top_depth",
                                       "Tvd_formtn_top_depth"],
    ("drill_csv.zip", "f_operator.csv"): ["Fac Id Code", "Oper Id", "Fac Oper Eff Period", "Fac Oper Term Period"],
    ("drill_csv.zip", "facilities.csv"): ["Fac Id Code", "Fac Name", "Fac Class Code"],
    ("drill_csv.zip", "area.csv"): ["Area Code", "Area Desc"],
    ("drill_csv.zip", "f_receipt.csv"): ["Fac Id Code", "Gas Prod Vol", "Oil Prod Vol", "Water Prod Vol", "Flared Gas",
                                        "Vented Gas", "Prod Period"],
    ("drill_csv.zip", "wtr_inj.csv"): ["Wa num", "Compltn event seq", "Serv period", "Area code", "Formtn code", "Pool seq",
                                       "Water inj vol", "Project Code"],
    ("drill_csv.zip", "gas_inj.csv"): ["Wa num", "Compltn event seq", "Serv period", "Area code", "Formtn code", "Pool seq",
                                       "Gas inj vol", "Project Code"],
    ("drill_csv.zip", "water_gas_disposal.csv"): ["Wa Num", "CE", "Serv Year", "Serv Month", "Water Dispsl Vol (m3)",
                                                  "Gas Dispsl Vol (e3m3)"],
    ("drill_csv.zip", "projects.csv"): ["Area Code", "Formtn Code", "Pool Seq", "Project Code", "Project Type"],
    ("drill_csv.zip", "codes.csv"): ["Table ID", "Code", "Description"],
    ("drill_csv.zip", "compl_wo.csv"): ["Formtn_code", "Wa_num", "Compltn_event_seq", "Compltn_date", "Compltn_sub_act",
                                        "Compltn_top_depth (m)", "Compltn_base_depth (m)", "Compltn_summry",
                                        "Compltn_workover_key"],
    ("drill_csv.zip", "casings.csv"): ["Wa Num", "Drillng Event Seq", "Casing Type", "Casing Size (mm)", "Casing Grade Code",
                                       "Casing Shoe Depth (m)", "Casing Liner Top Depth (m)", "Cement Class Code"],
    ("drill_csv.zip", "compl_ev.csv"): ["Area_code", "Formtn_code", "Wa_num", "Drillng_event_seq", "Compltn_event_seq"],
    ("facindex.csv", None): ["Facility Code", "Facility Name", "Facility Type", "Operator Code", "Operator Name", "Location",
                             "Class Code", "Compressor Power", "Date Status", "Operations Termination Date",
                             "Operations Effective Date"],
}


def bc_code(client_id):
    """Atlas's code for a BC operator: "BC" + the 5-digit Client Id (Saskatchewan's Ovintiv is 00026, BC's BC00010)."""
    return "BC" + str(client_id).strip().zfill(5)


def read_member(content, name=None, nrows=None, usecols=None):
    """A BCER CSV as text columns: `content` is the zip's bytes and `name` a member (name None = `content` is the CSV
    itself). Skips the title line, reads cp1252 and strips the column names; `usecols` = the (stripped) names to keep.
    A zip member is streamed, so `nrows` reads only its first lines (the production members are ~110 MB)."""
    keep = None  # every column
    if usecols:
        def keep(column):
            return column.strip() in usecols
    # compl_wo.csv holds bytes cp1252 doesn't define (0x9d, in free-text summaries): replaced rather than failing the load
    kwargs = dict(skiprows=1, encoding="cp1252", encoding_errors="replace", dtype=str, keep_default_na=False, nrows=nrows,
                  usecols=keep)
    if name is None:
        df = pd.read_csv(io.BytesIO(content), **kwargs)
    else:
        with zipfile.ZipFile(io.BytesIO(content)) as z, z.open(name) as member:
            df = pd.read_csv(member, **kwargs)
    df.columns = [c.strip() for c in df.columns]
    return df


MIN_CASINGS = 50_000  # casing strings expected (66,417 in the 2026-11 file)
CASING_COLUMNS = ["Wa Num", "Drillng Event Seq", "Casing Type", "Casing Size (mm)", "Casing Grade Code",
                  "Casing Shoe Depth (m)", "Casing Liner Top Depth (m)", "Casing Joint Qty", "Casing Weight (Kg/m)",
                  "Casing Date", "Cement Class Code", "Cement Vol (tonnes)"]
CASING_STRING = ["Wa Num", "Drillng Event Seq", "Casing Type", "Casing Size (mm)", "Casing Grade Code",
                 "Casing Shoe Depth (m)", "Casing Liner Top Depth (m)", "Casing Joint Qty", "Casing Date"]


def _cement_entry(cls, tonnes):
    """One cement entry as filed: "G 33 t", "UNC", "" without a class."""
    cls, tonnes = cls.strip(), tonnes.strip()
    if not cls:
        return ""
    if not tonnes:
        return cls
    return f"{cls} {tonnes} t"


def _casings(drill):
    """bc_casings: casings.csv's strings, one row per string (its rows per cement entry collapsed, the entries kept as
    "C 50 t; UNC"), numbered shallowest shoe first within each well's drilling event."""
    c = read_member(drill, "casings.csv", usecols=CASING_COLUMNS)
    c["entry"] = [_cement_entry(a, b) for a, b in zip(c["Cement Class Code"], c["Cement Vol (tonnes)"])]
    strings = c.groupby(CASING_STRING, sort=False).entry.agg(lambda e: "; ".join(x for x in dict.fromkeys(e) if x))
    s = strings.reset_index()
    out = pd.DataFrame({
        "wa_num": s["Wa Num"].str.strip().str.zfill(5), "event": s["Drillng Event Seq"].str.strip().str.zfill(2),
        "casing_type": text(s["Casing Type"]), "size_mm": number(s["Casing Size (mm)"]),
        "grade": text(s["Casing Grade Code"]).str[:30], "shoe_md": number(s["Casing Shoe Depth (m)"]),
        "liner_top_md": number(s["Casing Liner Top Depth (m)"]),
        "joints": number(s["Casing Joint Qty"]).round().astype("Int64"),
        "weight_kg_m": None, "set_date": _iso(s["Casing Date"]), "cement": text(s.entry).str[:120]})
    weights = c.drop_duplicates(CASING_STRING).set_index(CASING_STRING)["Casing Weight (Kg/m)"]
    out["weight_kg_m"] = number(pd.Series(weights.values))
    out = out[out.wa_num.str.strip("0") != ""].sort_values(["wa_num", "event", "shoe_md"], na_position="last")
    out["seq"] = out.groupby(["wa_num", "event"]).cumcount() + 1
    return out.reset_index(drop=True)


def _iso(dates):
    """BCER's YYYYMMDD as YYYY-MM-DD (None where empty or not a date)."""
    return pd.to_datetime(dates.str.strip(), format="%Y%m%d", errors="coerce").dt.strftime("%Y-%m-%d").replace({float("nan"): None})


def _wells(drill):
    """well_infrastructure rows for BC (see the note at the top); `drill` is drill_csv.zip's bytes."""
    wells = read_member(drill, "wells.csv")[["WA Num", "Well Name", "Oper Id"]].drop_duplicates("WA Num")
    status = read_member(drill, "w_status.csv")
    status = status[status["Status Term Date"].str.strip() == ""].drop_duplicates("Wa Num", keep="last")
    events = read_member(drill, "drill_ev.csv")[["WA NUM", "Drilling Event", "Spud Date"]]
    events = events.drop_duplicates(["WA NUM", "Drilling Event"])
    compl = read_member(drill, "compl_ev.csv")[["Wa_num", "Drillng_event_seq", "Compltn_event_seq", "Area_code"]]
    # the area of an event = the area of its first completion event
    compl = compl.sort_values("Compltn_event_seq").drop_duplicates(["Wa_num", "Drillng_event_seq"])
    area = read_member(drill, "area.csv").drop_duplicates("Area Code", keep="last").set_index("Area Code")["Area Desc"]
    compl["area"] = compl.Area_code.map(area)

    df = wells.merge(events, how="left", left_on="WA Num", right_on="WA NUM")
    df["event"] = df["Drilling Event"].fillna("00").str.strip().str.zfill(2)
    df = df.merge(compl[["Wa_num", "Drillng_event_seq", "area"]], how="left", left_on=["WA Num", "Drilling Event"],
                  right_on=["Wa_num", "Drillng_event_seq"])
    latest = df.groupby("WA Num").event.transform("max") == df.event
    df = df.merge(status[["Wa Num", "Mode Code", "Fluid Type", "Ops Type", "Status Eff Date"]], how="left",
                  left_on="WA Num", right_on="Wa Num")
    df["wa"] = df["WA Num"].str.strip().str.zfill(5)
    out = pd.DataFrame({
        "well_id": "BCWI" + df.wa + df.event + "0", "province": "BC", "licence_number": df.wa,
        "licensee_ba": df["Oper Id"].map(bc_code), "field_name": text(df.area),
        "status_fluid": text(df["Fluid Type"].where(latest)), "status_mode": text(df["Mode Code"].where(latest)),
        "status_type": text(df["Ops Type"].where(latest)), "status_date": _iso(df["Status Eff Date"].where(latest, "")),
        "spud_date": _iso(df["Spud Date"].fillna("")),
        # BC has no horizontal flag: a well named with the token HZ is horizontal
        "drill_direction": pd.Series("HORIZONTAL", index=df.index).where(
            df["Well Name"].str.upper().str.contains(r"(?:^|[^A-Z0-9])HZ(?:[^A-Z0-9]|$)"), None),
    })
    for column in ("field_code", "linked_facility_id", "facility_operator_ba", "area_name", "pool_code", "pool_name",
                   "status_structure", "licence_status", "orphan"):
        out[column] = None
    return out


def _well_locations(drill):
    """bc_well_locations: each well's NAD83 surface coordinates in degrees (west negative) and its normalized surface
    location text (the key facilities are matched on)."""
    wells = read_member(drill, "wells.csv").drop_duplicates("WA Num")
    return pd.DataFrame({
        "wa_num": wells["WA Num"].str.strip().str.zfill(5), "well_name": text(wells["Well Name"]).str[:100],
        "surface_location": wells["Well Surf Loc"].map(geo.normalize_location).replace("", None).str[:40],
        "latitude": wells["Surf Nad83 Lat"].map(lambda v: geo.dms(v, west=False)).astype(float),
        "longitude": wells["Surf Nad83 Long"].map(lambda v: geo.dms(v, west=True)).astype(float)})


def _dmy(dates):
    """facindex.csv's DD-MON-YY as YYYY-MM-DD (None where empty). Two-digit years: a year after this one is in the 1900s
    ("15-JUN-58" = 1958)."""
    parsed = pd.to_datetime(dates.str.strip().str.title(), format="%d-%b-%y", errors="coerce")
    parsed = parsed.where(parsed.dt.year <= date.today().year, parsed - pd.DateOffset(years=100))
    return parsed.dt.strftime("%Y-%m-%d").replace({float("nan"): None})


def _facility_points(facindex, wells):
    """Coordinates of each facility (facindex.csv rows) from `wells` (bc_well_locations rows): a well at the same surface
    location (mean if several), else the NTS unit's centre, else the mean of wells in the same DLS section, else township.
    Columns facility_id, latitude, longitude, location_precision (None when none applies)."""
    placed = wells.dropna(subset=["latitude", "longitude"])
    at_site = placed.groupby("surface_location")[["latitude", "longitude"]].mean()
    parts = placed.surface_location.map(geo.dls_parts)
    dls = placed[parts.notna()].assign(section=parts.dropna().map(lambda p: p[1:]), township=parts.dropna().map(lambda p: p[2:]))
    by_section = dls.groupby("section")[["latitude", "longitude"]].mean()
    by_township = dls.groupby("township")[["latitude", "longitude"]].mean()

    def point(text):
        location = geo.normalize_location(text)
        if location in at_site.index:
            return (*at_site.loc[location], "well site")
        nts = geo.nts_point(location)
        if nts:
            return (*nts, "NTS unit")
        p = geo.dls_parts(location)
        for key, means, precision in ((p and p[1:], by_section, "section"), (p and p[2:], by_township, "township")):
            if key and key in means.index:
                return (*means.loc[[key]].iloc[0], precision)
        return (None, None, None)

    rows = [point(t) for t in facindex["Location"]]
    return pd.DataFrame({"facility_id": "BC" + facindex["Facility Code"].str.strip().str.zfill(8),
                         "latitude": [r[0] for r in rows], "longitude": [r[1] for r in rows],
                         "location_precision": [r[2] for r in rows]})


def _facilities(facindex, wells):
    """bc_facilities: facindex.csv, one row per facility (the last copy of a repeated code), with coordinates."""
    index = read_member(facindex)
    index = index.assign(code=index["Facility Code"].str.strip().str.zfill(8)).drop_duplicates("code", keep="last")
    operator = index["Operator Code"].str.strip()
    out = pd.DataFrame({
        "facility_id": "BC" + index.code, "facility_name": text(index["Facility Name"]).str[:150],
        "facility_type": text(index["Facility Type"]).str[:60], "class_code": text(index["Class Code"]).str[:4],
        "operator_ba": operator.map(bc_code).where(operator != "", None), "status": text(index["Date Status"]).str[:30],
        "location": index["Location"].map(geo.normalize_location).replace("", None).str[:40],
        "ops_effective": _dmy(index["Operations Effective Date"]), "ops_terminated": _dmy(index["Operations Termination Date"]),
        "compressor_kw": number(index["Compressor Power"])})
    return out.merge(_facility_points(index, wells), on="facility_id", how="left")


def _read_production(prod):
    """The production members since 2007, read once: (the rows from 2022-01, as published, for bc_well_production;
    each well's monthly totals since 2007 over its completion events: wa, period YYYYMM, gas, liquids (oil + condensate),
    water, days)."""
    wanted = [c.strip() for c in PROD_COLUMNS if "_cum" not in c and c != "Project_code"]
    recent, monthly = [], []
    for member in PROD_MEMBERS:
        df = read_member(prod, member, usecols=wanted)
        df = df[df.Prod_period.str.strip() >= EARLY_FROM]
        recent.append(df[df.Prod_period >= FIRST_PERIOD])
        m = pd.DataFrame({"wa": df.Wa_num.str.strip().str.zfill(5), "period": df.Prod_period.str.strip().str[:6],
                          "gas": number(df["Gas_prod_vol (e3m3)"]).fillna(0),
                          "liquids": number(df["Oil_prod_vol (m3)"]).fillna(0) + number(df["Cond_prod_vol (m3)"]).fillna(0),
                          "water": number(df["Water_prod_vol (m3)"]).fillna(0), "days": number(df.Prod_days).fillna(0)})
        monthly.append(m.groupby(["wa", "period"], as_index=False).sum())
    monthly = pd.concat(monthly, ignore_index=True).groupby(["wa", "period"], as_index=False).sum()
    return pd.concat(recent, ignore_index=True), monthly


def _early_production(monthly):
    """Each well's first 6 and 12 producing months (a month with any volume or producing days) from `monthly`
    (_read_production): totals, None for a well with fewer; first month None when it was producing at EARLY_FROM (its
    start is before the history read)."""
    m = monthly[(monthly[["gas", "liquids", "water", "days"]] > 0).any(axis=1)].sort_values(["wa", "period"])
    m = m.assign(n=m.groupby("wa").cumcount() + 1)
    first = m.groupby("wa").period.min()
    out = pd.DataFrame({"first_prod_month": (first.str[:4] + "-" + first.str[4:6]).where(first != EARLY_FROM, None),
                        "prod_months": m.groupby("wa").size()})
    for n in (6, 12):
        sums = m[m.n <= n].groupby("wa")[["gas", "liquids", "water", "days"]].sum()
        sums = sums.where(out.prod_months.reindex(sums.index) >= n).where(out.first_prod_month.reindex(sums.index).notna())
        for column in ("gas", "liquids", "water"):
            out[f"{column}_{n}"] = sums[column]
        if n == 12:
            out["prod_days_12"] = sums["days"]
    return out


def _production(df, drill):
    """bc_well_production: the production rows from 2022-01 (_read_production; month YYYY-MM), each well's current
    operator from wells.csv (BC00000 when it has none). One row per completion event x month, as published."""
    wells = read_member(drill, "wells.csv", usecols=["WA Num", "Oper Id"]).drop_duplicates("WA Num")
    operator = pd.Series(wells["Oper Id"].map(bc_code).values, index=wells["WA Num"].str.strip().str.zfill(5))
    wa = df.Wa_num.str.strip().str.zfill(5)
    return pd.DataFrame({
        "wa_num": wa, "event": df.Compltn_event_seq.str.strip(),
        "month": df.Prod_period.str[:4] + "-" + df.Prod_period.str[4:6],
        "uwi": text(df.UWI), "area_code": text(df.Area_code), "formation_code": text(df.Formtn_code),
        "pool_seq": text(df.Pool_seq),
        "gas_e3m3": number(df["Gas_prod_vol (e3m3)"]), "oil_m3": number(df["Oil_prod_vol (m3)"]),
        "cond_m3": number(df["Cond_prod_vol (m3)"]), "water_m3": number(df["Water_prod_vol (m3)"]),
        "days": number(df.Prod_days),
        "operator_ba": wa.map(operator).fillna(NO_OPERATOR).values,
    })


def _production_volumes(production, operators):
    """volumes rows (BC): month x operator x product, summed over wells, with the client's name."""
    names = operators.drop_duplicates("ba_code").set_index("ba_code").legal_name
    frames = []
    for product, column in PRODUCTS:
        sums = production.groupby(["month", "operator_ba"], as_index=False)[column].sum(min_count=1).dropna()
        frames.append(sums.rename(columns={column: "volume"}).assign(product_id=product))
    v = pd.concat(frames, ignore_index=True)
    v = v[v.volume != 0]
    return pd.DataFrame({
        "production_month": v.month, "operator_ba_id": v.operator_ba,
        "operator_name": v.operator_ba.map(names).fillna("No Operator or Non-Active Operator"),
        "activity_id": "PROD", "product_id": v.product_id, "volume": v.volume, "province": "BC"})


# f_receipt.csv columns -> (activity, product) in facility_volumes (lease fuel is unreliable and left out, see the top)
RECEIPT_VOLUMES = {"Gas Prod Vol": ("PROD", "GAS"), "Oil Prod Vol": ("PROD", "OIL"), "Water Prod Vol": ("PROD", "WATER"),
                   "Flared Gas": ("FLARE", "GAS"), "Vented Gas": ("VENT", "GAS")}


def _receipts(drill):
    """f_receipt.csv from 2022-01: one row per receipt with `facility` (8 digits), `period` (YYYYMM), `operator` and
    a number per RECEIPT_VOLUMES column. A month belongs to the facility's operator period with start <= month < end
    (BCER's end month is the next operator's first month); a month no period covers goes to NO_OPERATOR."""
    receipts = read_member(drill, "f_receipt.csv", usecols=["Fac Id Code", "Prod Period", *RECEIPT_VOLUMES])
    receipts = receipts[receipts["Prod Period"].str.strip() >= FIRST_PERIOD]
    periods = read_member(drill, "f_operator.csv")
    code = lambda s: s.str.strip().str.zfill(8)
    r = pd.DataFrame({"facility": code(receipts["Fac Id Code"]), "period": receipts["Prod Period"].str.strip(),
                      **{column: number(receipts[column]) for column in RECEIPT_VOLUMES}}).reset_index(drop=True)
    p = pd.DataFrame({"facility": code(periods["Fac Id Code"]), "operator": periods["Oper Id"].map(bc_code),
                      "start": periods["Fac Oper Eff Period"].str.strip(),
                      "end": periods["Fac Oper Term Period"].str.strip().replace("", "999999")})
    matched = r.reset_index().merge(p, on="facility")
    matched = matched[(matched.start <= matched.period) & (matched.period < matched.end)].drop_duplicates("index")
    r["operator"] = pd.Series(matched.operator.values, index=matched["index"].values).reindex(r.index).fillna(NO_OPERATOR)
    return r


def _facility_volumes(receipts):
    """facility_volumes rows (BC): month x facility x operator x activity x product, zeros left out."""
    long = receipts.melt(id_vars=["period", "facility", "operator"], value_vars=list(RECEIPT_VOLUMES),
                         var_name="column", value_name="volume")
    sums = long.groupby(["period", "facility", "operator", "column"], as_index=False).volume.sum(min_count=1).dropna()
    sums = sums[sums.volume != 0]
    kind = sums.column.map(RECEIPT_VOLUMES)
    return pd.DataFrame({"production_month": sums.period.str[:4] + "-" + sums.period.str[4:6],
                         "facility_id": "BC" + sums.facility, "operator_ba_id": sums.operator,
                         "activity_id": kind.str[0], "product_id": kind.str[1], "volume": sums.volume, "province": "BC"})


def _part_text(parts, index):
    """Item `index` of each geo.dls_parts tuple in `parts`, as text (None where the location isn't DLS)."""
    def pick(part):
        if part:
            return str(part[index])
        return None
    return parts.map(pick)


def _volume_facilities(facility_volumes, facilities):
    """volume_facilities rows (BC) for the facilities in `facility_volumes`, from bc_facilities rows: BCER's type text as
    subtype_desc (no Petrinex type), the location (DLS with W6 added) and, for a DLS location, township, range and
    meridian as Petrinex writes them ("84", "14", "6")."""
    last = facility_volumes.groupby("facility_id").production_month.max()
    f = facilities.set_index("facility_id").reindex(last.index)
    parts = f.location.map(geo.dls_parts)
    dls = parts.notna()
    return pd.DataFrame({
        "facility_id": last.index, "province": "BC", "facility_type": None, "subtype": None,
        "subtype_desc": f.facility_type.str[:80].values, "facility_name": f.facility_name.str[:150].values,
        "location": f.location.where(~dls, f.location + "W6").str[:30].values,
        "township": _part_text(parts, 2).values,
        "range_number": _part_text(parts, 3).values,
        "meridian": dls.map({True: "6", False: None}).values, "last_month": last.values})


def _flaring(receipts, operators):
    """volumes rows (BC): flared and vented gas (10³m³) per month x operator x activity, from `_receipts` rows."""
    r = receipts.rename(columns={"Flared Gas": "FLARE", "Vented Gas": "VENT"})
    long = r.melt(id_vars=["period", "operator"], value_vars=["FLARE", "VENT"], var_name="activity", value_name="volume")
    sums = long.groupby(["period", "operator", "activity"], as_index=False).volume.sum(min_count=1).dropna()
    sums = sums[sums.volume != 0]
    names = operators.drop_duplicates("ba_code").set_index("ba_code").legal_name
    return pd.DataFrame({
        "production_month": sums.period.str[:4] + "-" + sums.period.str[4:6], "operator_ba_id": sums.operator,
        "operator_name": sums.operator.map(names).fillna("No Operator or Non-Active Operator"),
        "activity_id": sums.activity, "product_id": "GAS", "volume": sums.volume, "province": "BC"})


def _injection(drill):
    """bc_well_injection rows from 2022-01 (see the note at the top); empty and zero volumes left out."""
    wells = read_member(drill, "wells.csv", usecols=["WA Num", "Oper Id"]).drop_duplicates("WA Num")
    operator = pd.Series(wells["Oper Id"].map(bc_code).values, index=wells["WA Num"].str.strip().str.zfill(5))
    key = ["area", "formation", "pool", "project"]
    projects = read_member(drill, "projects.csv")
    projects = pd.DataFrame({"area": projects["Area Code"].str.strip(), "formation": projects["Formtn Code"].str.strip(),
                             "pool": projects["Pool Seq"].str.strip(), "project": projects["Project Code"].str.strip(),
                             "project_type": projects["Project Type"].str.strip()}).drop_duplicates(key, keep="last")
    parts = []
    for member, volume, kind in (("wtr_inj.csv", "Water inj vol", "water_injection"), ("gas_inj.csv", "Gas inj vol", "gas_injection")):
        df = read_member(drill, member)
        df = pd.DataFrame({"wa": df["Wa num"], "event": df["Compltn event seq"], "period": df["Serv period"].str.strip(),
                           "kind": kind, "volume": number(df[volume]), "area": df["Area code"].str.strip(),
                           "formation": df["Formtn code"].str.strip(), "pool": df["Pool seq"].str.strip(),
                           "project": df["Project Code"].str.strip()}).merge(projects, how="left", on=key)
        parts.append(df.assign(formation_code=text(df.formation), project_code=text(df.project),
                               project_type=text(df.project_type.fillna(""))).drop(columns=key))
    d = read_member(drill, "water_gas_disposal.csv")
    period = d["Serv Year"].str.strip() + d["Serv Month"].str.strip().str.zfill(2)
    for volume, kind in (("Water Dispsl Vol (m3)", "water_disposal"), ("Gas Dispsl Vol (e3m3)", "gas_disposal")):
        parts.append(pd.DataFrame({"wa": d["Wa Num"], "event": d["CE"], "period": period, "kind": kind,
                                   "volume": number(d[volume]), "formation_code": None, "project_code": None, "project_type": None}))
    df = pd.concat(parts, ignore_index=True)
    df = df[(df.period >= FIRST_PERIOD) & df.volume.notna() & (df.volume != 0)]
    wa = df.wa.str.strip().str.zfill(5)
    return pd.DataFrame({
        "wa_num": wa, "event": df.event.str.strip(), "month": df.period.str[:4] + "-" + df.period.str[4:6], "kind": df.kind,
        "volume": df.volume, "formation_code": df.formation_code, "project_code": df.project_code,
        "project_type": df.project_type, "operator_ba": wa.map(operator).fillna(NO_OPERATOR).values})


def _injection_volumes(injection, operators):
    """volumes rows (BC): water injected + disposed per month x operator, as INJ WATER."""
    water = injection[injection.kind.isin(["water_injection", "water_disposal"])]
    sums = water.groupby(["month", "operator_ba"], as_index=False).volume.sum()
    names = operators.drop_duplicates("ba_code").set_index("ba_code").legal_name
    return pd.DataFrame({
        "production_month": sums.month, "operator_ba_id": sums.operator_ba,
        "operator_name": sums.operator_ba.map(names).fillna("No Operator or Non-Active Operator"),
        "activity_id": "INJ", "product_id": "WATER", "volume": sums.volume, "province": "BC"})


def _read_completions(drill):
    """compl_wo.csv's columns the completions and frac stages use, read once (74 MB)."""
    return read_member(drill, "compl_wo.csv", usecols=["Formtn_code", "Wa_num", "Compltn_event_seq", "Compltn_date",
                                                        "Compltn_sub_act", "Compltn_top_depth (m)", "Compltn_base_depth (m)",
                                                        "Compltn_summry", "Compltn_workover_key"])


def _frac_stages(compl):
    """bc_frac_stages: compl_wo.csv's FRAC records (every year), less those whose summary says the stage wasn't fracked
    ("No frac on stage 40.")."""
    df = compl[(compl.Compltn_sub_act.str.strip() == "FRAC")
               & ~compl.Compltn_summry.str.contains(r"\bno frac", case=False, regex=True)]
    df = df.drop_duplicates("Compltn_workover_key", keep="last")
    return pd.DataFrame({
        "work_key": df.Compltn_workover_key.str.strip(), "wa_num": df.Wa_num.str.strip().str.zfill(5),
        "event": df.Compltn_event_seq.str.strip(), "date": _iso(df.Compltn_date), "formation_code": text(df.Formtn_code),
        "top_m": number(df["Compltn_top_depth (m)"]), "base_m": number(df["Compltn_base_depth (m)"])})


def _pads(east, north, zone):
    """A pad number per well (positional): wells whose surface points (UTM metres, `zone` keeping zones apart) are within
    PAD_M of each other, chained; a well without coordinates is its own pad. Points are bucketed in PAD_M cells, so
    only the 9 neighbouring cells are compared, then pairs are joined with union-find."""
    n = len(east)
    parent = np.arange(n)

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    x, y = np.asarray(east, dtype=float), np.asarray(north, dtype=float) + np.nan_to_num(np.asarray(zone, dtype=float)) * 1e7
    ok = ~(np.isnan(x) | np.isnan(y))
    pts = pd.DataFrame({"i": np.flatnonzero(ok), "x": x[ok], "y": y[ok]})
    pts["cx"], pts["cy"] = np.floor(pts.x / PAD_M).astype(np.int64), np.floor(pts.y / PAD_M).astype(np.int64)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            other = pts.assign(cx=pts.cx + dx, cy=pts.cy + dy)
            pairs = pts.merge(other, on=["cx", "cy"], suffixes=("", "_o"))
            pairs = pairs[(pairs.i < pairs.i_o) & (np.hypot(pairs.x - pairs.x_o, pairs.y - pairs.y_o) <= PAD_M)]
            for a, b in zip(pairs.i.values, pairs.i_o.values):
                ra, rb = root(a), root(b)
                if ra != rb:
                    parent[max(ra, rb)] = min(ra, rb)
    return np.array([root(i) for i in range(n)])


def _campaigns(pad, spud, released):
    """(wells, days per well) of each well's drilling campaign: wells of a pad in spud order, a new campaign where the
    next spud is more than CAMPAIGN_GAP_DAYS after the previous; days = last rig release - first spud. Wells without a
    spud date get None."""
    df = pd.DataFrame({"pad": pad, "spud": spud.values, "released": released.values}).reset_index(drop=True)
    has = df.spud.notna()
    d = df[has].sort_values(["pad", "spud"])
    gap = d.groupby("pad").spud.diff().dt.days
    d["campaign"] = (gap.isna() | (gap > CAMPAIGN_GAP_DAYS)).cumsum()
    c = d.groupby("campaign").agg(wells=("pad", "size"), first=("spud", "min"), last=("released", "max"))
    c["per_well"] = ((c["last"] - c["first"]).dt.days / c.wells).where(lambda v: v >= 0)
    wells = pd.Series(np.nan, index=df.index)
    per_well = pd.Series(np.nan, index=df.index)
    wells[d.index] = d.campaign.map(c.wells).values
    per_well[d.index] = d.campaign.map(c.per_well).values
    return wells, per_well


def _well_metrics(drill, stages, early):
    """bc_well_metrics (see backend/db): one row per wells.csv well, from its drilling events, `stages`
    (_frac_stages), its target formation's top and `early` (_early_production)."""
    wa = lambda s: s.str.strip().str.zfill(5)
    wells = read_member(drill, "wells.csv", usecols=["WA Num", "Well Name", "Oper Id", "Surf UTM83 Northng",
                                                      "Surf UTM83 Eastng", "Surf UTM Zone Num",
                                                      "Directional Flag"]).drop_duplicates("WA Num")
    wells.index = wa(wells["WA Num"])
    ev = read_member(drill, "drill_ev.csv", usecols=["WA NUM", "Drilling Event", "Spud Date", "Rig Rels Date", "Td Depth (m)",
                                                      "Contrctr", "Td utm83 northng (m)", "Td utm83 eastng (m)"])
    ev = ev.assign(wa=wa(ev["WA NUM"]), event=ev["Drilling Event"].str.strip().str.zfill(2)).sort_values(["wa", "event"])
    events = ev.groupby("wa").size()
    first = ev.drop_duplicates("wa").set_index("wa").reindex(wells.index)
    spud = pd.to_datetime(first["Spud Date"].str.strip(), format="%Y%m%d", errors="coerce")
    released = pd.to_datetime(first["Rig Rels Date"].str.strip(), format="%Y%m%d", errors="coerce")
    days = (released - spud).dt.days
    reach = np.hypot(number(first["Td utm83 northng (m)"]) - number(wells["Surf UTM83 Northng"]),
                     number(first["Td utm83 eastng (m)"]) - number(wells["Surf UTM83 Eastng"]))
    has_bottom = (number(first["Td utm83 northng (m)"]) > 0) & (number(wells["Surf UTM83 Northng"]) > 0)
    rig = text(first.Contrctr).str[:40]
    # the target: the formation most stages were in, else the first completion's; the field: the first completion's area
    compl = read_member(drill, "compl_ev.csv", usecols=["Wa_num", "Area_code", "Formtn_code", "Compltn_event_seq"])
    compl = compl.assign(wa=wa(compl.Wa_num)).sort_values(["wa", "Compltn_event_seq"]).drop_duplicates("wa").set_index("wa")
    area = read_member(drill, "area.csv").drop_duplicates("Area Code", keep="last").set_index("Area Code")["Area Desc"]
    placed = stages[stages.top_m > 0]
    by_well = stages.groupby("wa_num").agg(frac_stages=("work_key", "size"), frac_first=("date", "min"),
                                           frac_last=("date", "max"))
    by_well["treated_m"] = placed.groupby("wa_num").base_m.max() - placed.groupby("wa_num").top_m.min()
    by_well["target"] = stages.dropna(subset=["formation_code"]).groupby("wa_num").formation_code.agg(
        lambda f: f.value_counts().index[0])
    s = by_well.reindex(wells.index)
    target = s.target.fillna(text(compl.Formtn_code).reindex(wells.index))
    tops = read_member(drill, "form_top.csv", usecols=["Wa_num", "Drillng_event_seq", "Formtn_code", "Meas_formtn_top_depth",
                                                        "Tvd_formtn_top_depth"])
    tops = pd.DataFrame({"wa": wa(tops.Wa_num), "formation": tops.Formtn_code.str.strip(),
                         "md": number(tops.Meas_formtn_top_depth), "tvd": number(tops.Tvd_formtn_top_depth)})
    tops = tops[tops.md > 0].sort_values("md").drop_duplicates(["wa", "formation"]).set_index(["wa", "formation"])
    keys = pd.MultiIndex.from_arrays([wells.index, target.fillna("")])
    e = early.reindex(wells.index)
    out = pd.DataFrame({
        "wa_num": wells.index, "operator_ba": wells["Oper Id"].map(bc_code).values,
        "field_name": text(compl.Area_code.reindex(wells.index).str.strip().map(area)).str[:60].values,
        "spud_date": spud.dt.strftime("%Y-%m-%d").values, "rig_release_date": released.dt.strftime("%Y-%m-%d").values,
        "drill_days": days.where(days >= 0).values, "td_m": number(first["Td Depth (m)"]).where(lambda v: v > 0).values,
        "reach_m": reach.where(has_bottom).round(0).values, "rig": rig.values,
        "contractor": rig.str.replace(r"\s+(?:NO\.?\s*)?#?\d+[A-Z]?$", "", regex=True).str[:40].values,
        "drilling_events": events.reindex(wells.index).fillna(0).astype(int).values,
        "target_formation": target.values,
        "target_top_md": tops.md.reindex(keys).values, "target_top_tvd": tops.tvd.reindex(keys).values,
        "frac_stages": s.frac_stages.fillna(0).astype(int).values, "frac_first": s.frac_first.values,
        "frac_last": s.frac_last.values, "treated_m": s.treated_m.values,
        **{c: e[c].values for c in ("first_prod_month", "prod_months", "gas_6", "liquids_6", "water_6", "gas_12",
                                    "liquids_12", "water_12", "prod_days_12")}})
    hz = wells["Well Name"].str.upper().str.contains(r"(?:^|[^A-Z0-9])HZ(?:[^A-Z0-9]|$)").values
    pad = _pads(number(wells["Surf UTM83 Eastng"]).where(lambda v: v > 0).values,
                number(wells["Surf UTM83 Northng"]).where(lambda v: v > 0).values, number(wells["Surf UTM Zone Num"]).values)
    lowest = pd.Series(wells.index.values).groupby(pad).transform("min").values  # the pad's lowest WA number names it
    campaign_wells, per_well = _campaigns(pad, spud.reset_index(drop=True), released.reset_index(drop=True))
    out["pad_id"] = lowest
    out["campaign_wells"] = campaign_wells.values
    out["campaign_days_per_well"] = per_well.round(1).values
    long = lambda c, at: pd.to_numeric(out[c], errors="coerce").fillna(0).values >= at
    # 300+ m fracked counts only on a directional well: a vertical one fracked in zones 300 m apart isn't horizontal
    directional = (wells["Directional Flag"].str.strip() == "Y").values
    out["horizontal"] = (hz | long("reach_m", 500) | (directional & long("treated_m", 300))).astype(int)
    out = out.replace({np.nan: None})
    out["prod_months"] = out.prod_months.fillna(0).astype(int)
    return out


def _completions(df, drill):
    """bc_completions rows: completion and workover records (compl_wo.csv, read by _read_completions) dated from
    2022-01-01, one per record, with the well's current operator."""
    wells = read_member(drill, "wells.csv", usecols=["WA Num", "Oper Id"]).drop_duplicates("WA Num")
    operator = pd.Series(wells["Oper Id"].map(bc_code).values, index=wells["WA Num"].str.strip().str.zfill(5))
    df = df[df.Compltn_date.str.strip() >= FIRST_PERIOD + "01"].drop_duplicates("Compltn_workover_key", keep="last")
    wa = df.Wa_num.str.strip().str.zfill(5)
    return pd.DataFrame({
        "work_key": df.Compltn_workover_key.str.strip(), "wa_num": wa, "event": df.Compltn_event_seq.str.strip(),
        "date": _iso(df.Compltn_date), "activity": text(df.Compltn_sub_act), "formation_code": text(df.Formtn_code),
        "operator_ba": wa.map(operator).fillna(NO_OPERATOR).values})


def _period(periods):
    """BCER's YYYYMM as YYYY-MM (None where empty: still the operator)."""
    p = periods.str.strip()
    return (p.str[:4] + "-" + p.str[4:6]).where(p != "", None)


def _client_code(client_id):
    """bc_code of a filled client id; None for a blank or missing one."""
    if isinstance(client_id, str) and client_id.strip():
        return bc_code(client_id)
    return None


def _facility_history(drill, facindex):
    """facility_operator_history rows for BC: one per facility x operator period. Name and type text come from
    facindex.csv (Petrinex's two-letter facility_type stays empty: BC's text is not mapped to it), else the name from
    facilities.csv."""
    periods = read_member(drill, "f_operator.csv")
    clients = read_member(drill, "clients.csv").drop_duplicates("Client Id", keep="last")
    names = pd.Series(clients["Client Name"].values, index=clients["Client Id"].map(bc_code))
    index = read_member(facindex).drop_duplicates("Facility Code", keep="last")
    index["code"] = index["Facility Code"].str.strip().str.zfill(8)
    index = index.set_index("code")
    fallback = read_member(drill, "facilities.csv", usecols=["Fac Id Code", "Fac Name"]).drop_duplicates("Fac Id Code", keep="last")
    fallback = fallback.set_index(fallback["Fac Id Code"].str.strip().str.zfill(8))["Fac Name"]
    code = periods["Fac Id Code"].str.strip().str.zfill(8)
    operator = periods["Oper Id"].map(bc_code)
    # clients.csv lacks some operators (18% of periods): facindex.csv also names a facility's operator, used when its
    # code is this period's operator
    index_operator = code.map(index["Operator Code"]).map(_client_code)
    operator_name = operator.map(names).astype("string")
    operator_name = operator_name.where(
        operator_name.notna(), code.map(index["Operator Name"]).where(index_operator == operator).astype("string"))
    name = code.map(index["Facility Name"]).astype("string")
    name = name.where(name.fillna("").str.strip() != "", code.map(fallback).astype("string"))
    return pd.DataFrame({
        "facility_id": "BC" + code, "province": "BC", "facility_type": None, "facility_subtype": None,
        "facility_subtype_desc": text(code.map(index["Facility Type"]).astype("string")).str[:60],
        "facility_name": text(name.astype("string")).str[:60],
        "operator_ba": operator, "operator_name": text(operator_name),
        "start_month": _period(periods["Fac Oper Eff Period"]), "end_month": _period(periods["Fac Oper Term Period"]),
    })


class BCERSource(PipelineSource):
    key = "bcer"
    name = "BC Energy Regulator"
    provinces = ("BC",)
    rules_version = 14  # 2: wells; 3: production; 4: facility history; 5: names from facindex; 6: flaring; 7: injection;
    # 8: completions; 9: flaring and injection capped at production's latest month; 10: well coordinates; 11: facility list;
    # 12: production per facility; 13: frac stages and well metrics (drilling and completions benchmark); 14: casings

    def fetch(self, previous):
        return {name: (url, fetch(url, since=last_fetched(previous, name), timeout=600))
                for name, url in FILES.items()}

    def _check_headers(self, raw):
        for (file, member), expected in MEMBERS.items():
            header = read_member(raw[file], member, nrows=0)
            missing = [c for c in expected if c not in header.columns]
            if missing:
                raise quality.QualityError(f"{member or file}: missing columns {missing} (title line or layout changed?)")

    def to_silver(self, raw):
        self._check_headers(raw)
        clients = read_member(raw["drill_csv.zip"], "clients.csv")
        ba = pd.DataFrame({"ba_code": clients["Client Id"].map(bc_code), "province": "BC",
                           "legal_name": text(clients["Client Name"])})
        for column in ("corporate_status", "status_date", "amalgamated_into", "amalgamated_into_name", "amalgamation_recorded"):
            ba[column] = None
        no_links = pd.DataFrame(columns=["published_name", "business_number", "ba_code", "method"])
        recent, monthly = _read_production(raw["prod_csv.zip"])
        production = _production(recent, raw["drill_csv.zip"])
        compl = _read_completions(raw["drill_csv.zip"])
        stages = _frac_stages(compl)
        metrics = _well_metrics(raw["drill_csv.zip"], stages, _early_production(monthly))
        # the drilling zip is weekly, production monthly: months after production's latest wait for it, so BC never
        # shows a month with flaring or injection but no production
        last = None
        if len(production):
            last = production.month.max()
        injection = _injection(raw["drill_csv.zip"])
        receipts = _receipts(raw["drill_csv.zip"])
        if last:
            injection, receipts = injection[injection.month <= last], receipts[receipts.period <= last.replace("-", "")]
        flaring = _flaring(receipts, ba)
        locations = _well_locations(raw["drill_csv.zip"])
        facilities = _facilities(raw["facindex.csv"], locations)
        by_facility = _facility_volumes(receipts)
        codes = read_member(raw["drill_csv.zip"], "codes.csv")
        codes = pd.DataFrame({"table_id": codes["Table ID"].str.strip(), "code": codes["Code"].str.strip(),
                              "description": text(codes["Description"]).str[:80]})
        codes = codes[codes.table_id != ""].drop_duplicates(["table_id", "code"], keep="last")
        return {business_associates: ba, well_infrastructure: _wells(raw["drill_csv.zip"]),
                bc_well_production: production, bc_well_injection: injection, bc_codes: codes,
                bc_completions: _completions(compl, raw["drill_csv.zip"]), bc_frac_stages: stages,
                bc_well_metrics: metrics, bc_casings: _casings(raw["drill_csv.zip"]), bc_well_locations: locations,
                bc_facilities: facilities, facility_volumes: by_facility,
                volume_facilities: _volume_facilities(by_facility, facilities),
                volumes: pd.concat([_production_volumes(production, ba), flaring,
                                    _injection_volumes(injection, ba)], ignore_index=True),
                facility_operator_history: _facility_history(raw["drill_csv.zip"], raw["facindex.csv"])}, no_links

    def production_checks(self, tables, today=None):
        """Checks on the production tables; `today` is injectable so tests don't depend on the date."""
        p, v = tables[bc_well_production], tables[volumes]
        today = today or date.today()
        last, age = None, None  # the latest month and its age in months
        if len(p):
            last = p.month.max()
        if last:
            age = (today.year - int(last[:4])) * 12 + today.month - int(last[5:])
        produced = v[(v.activity_id == "PROD") & (v.product_id == "GAS")]  # flared and vented gas are GAS too
        gas_file, gas_volumes = float(p.gas_e3m3.sum()), float(produced.volume.sum())
        orphans = int((p.operator_ba == NO_OPERATOR).sum())
        return [
            quality.min_rows(p, MIN_PROD_ROWS, "BC production rows"),
            quality.unique(p, ["wa_num", "event", "month"], "BC production unique well event month"),
            quality.Check("BC production current", quality.pass_or(age is not None and age <= 3), last,
                          "last month within 3 months of today"),
            quality.Check("BC production gas equals volumes",
                          quality.pass_or(abs(gas_file - gas_volumes) <= 1e-4 * max(gas_file, 1)),
                          f"{gas_volumes:,.1f} vs {gas_file:,.1f}", "gas in volumes must equal gas in bc_well_production (0.01%)"),
            quality.Check("BC production without an operator", quality.pass_or(not orphans, "warn"),
                          f"{orphans:,} rows",
                          "wells missing from wells.csv are credited to BC00000"),
        ]

    def flaring_checks(self, tables):
        v = tables[volumes]
        lost = float(v[v.activity_id.isin(["FLARE", "VENT"]) & (v.operator_ba_id == NO_OPERATOR)].volume.sum())
        fuel = int((v.activity_id == "FUEL").sum())
        return [
            quality.Check("BC flaring without an operator", quality.pass_or(not lost, "warn"), f"{lost:,.1f} 10³m³",
                          "facility months no operator period covers are credited to BC00000"),
            quality.Check("BC fuel gas not loaded", quality.pass_or(not fuel), f"{fuel} rows",
                          "BCER's lease fuel is unreliable and must not reach volumes"),
        ]

    def facility_history_checks(self, tables):
        h = tables[facility_operator_history]
        current = h[h.end_month.isna()].groupby("facility_id").size()
        extra = int((current > 1).sum())
        unnamed = int(h.operator_name.isna().sum())
        return [
            quality.Check("BC facility periods without an operator name", quality.pass_or(not unnamed, "warn"),
                          f"{unnamed:,} periods",
                          "operator in neither clients.csv nor facindex.csv"),
            quality.min_rows(h, MIN_FACILITY_PERIODS, "BC facility operator periods"),
            quality.Check("BC facility one current operator", quality.pass_or(not extra), f"{extra:,} facilities",
                          "a facility has at most one period with no end"),
        ]

    def location_checks(self, tables):
        w = tables[bc_well_locations]
        placed = w.dropna(subset=["latitude", "longitude"])
        filled = 0.0
        if len(w):
            filled = len(placed) / len(w)
        inside = placed.latitude.between(48.2, 60.1) & placed.longitude.between(-139.1, -114.0)
        share = quality.share(inside)
        checks = [
            quality.min_rows(w, MIN_WELLS, "BC well locations"),
            quality.unique(w, ["wa_num"], "BC well locations unique well"),
            quality.Check("BC wells with coordinates", quality.pass_or(filled >= MIN_PLACED_SHARE),
                          f"{filled:.2%} of {len(w):,}", f"at least {MIN_PLACED_SHARE:.0%} expected"),
            quality.Check("BC well coordinates inside BC", quality.pass_or(share >= 0.99),
                          f"{share:.2%} of {len(placed):,}",
                          "48.2-60.1 N, 114.0-139.1 W"),
        ]
        if bc_facilities in tables:
            checks += self.facility_checks(tables)
        return checks

    def facility_checks(self, tables):
        f = tables[bc_facilities]
        built = f[f.status != BC_NOT_BUILT]
        placed = quality.share(built.latitude.notna())
        return [
            quality.unique(f, ["facility_id"], "BC facilities unique"),
            quality.Check("BC facilities placed", quality.pass_or(placed >= 0.95, "warn"),
                          f"{placed:.2%} of {len(built):,}",
                          "facilities (cancelled permits left out) with coordinates"),
        ]

    def metric_checks(self, tables):
        m, s = tables[bc_well_metrics], tables[bc_frac_stages]
        recent = m[(m.spud_date.fillna("") >= "2015") & (m.horizontal == 1)]
        fracked = quality.share(recent.frac_stages > 0)
        return [
            quality.min_rows(m, MIN_METRIC_WELLS, "BC well metrics"),
            quality.unique(m, ["wa_num"], "BC well metrics unique well"),
            quality.unique(s, ["work_key"], "BC frac stages unique"),
            quality.Check("BC horizontal wells since 2015 with frac stages", quality.pass_or(fracked >= 0.8, "warn"),
                          f"{fracked:.1%} of {len(recent):,}", "most horizontal wells are fracked"),
        ]

    def checks(self, tables, links):
        b, w = tables[business_associates], tables[well_infrastructure]
        other = sum(int((df.province != "BC").sum()) for df in tables.values() if "province" in df.columns)
        checks = [
            quality.min_rows(b, MIN_OPERATORS, "BC operators"),
            quality.unique(b, ["ba_code"]),
            quality.min_rows(w, MIN_WELLS, "BC well events"),
            quality.unique(w, ["well_id"]),
            quality.share_filled(w, "licensee_ba", 1.0, fail=True),
            quality.Check("only BC rows in shared tables", quality.pass_or(not other), f"{other} not BC",
                          "a scoped source must never write another province's rows"),
        ]
        if bc_casings in tables:
            k = tables[bc_casings]
            checks += [quality.min_rows(k, MIN_CASINGS, "casing strings"), quality.unique(k, ["wa_num", "event", "seq"]),
                       quality.share_filled(k, "size_mm", 0.95)]
        # each group of checks runs only when its tables are present
        if bc_well_production in tables:
            checks += self.production_checks(tables) + self.flaring_checks(tables)
        if facility_operator_history in tables:
            checks += self.facility_history_checks(tables)
        if bc_well_locations in tables:
            checks += self.location_checks(tables)
        if bc_well_metrics in tables:
            checks += self.metric_checks(tables)
        return checks
