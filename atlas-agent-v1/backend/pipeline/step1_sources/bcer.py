import io
import zipfile
from datetime import date
import pandas as pd
from ...db import (business_associates, well_infrastructure, bc_well_production, volumes, facility_operator_history,
                   bc_well_injection, bc_codes, bc_completions, bc_well_locations, bc_facilities,
                   facility_volumes, volume_facilities)
from ...core.metrics import BC_NOT_BUILT
from ...core import geo
from ..common import quality
from ..common.base import PipelineSource
from ..common.bronze import fetch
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

BASE = "https://iris.bcogc.ca/download/"
FILES = {name: BASE + name for name in ("prod_csv.zip", "drill_csv.zip", "facindex.csv")}
MIN_OPERATORS = 500  # clients.csv has 749
MIN_WELLS = 30_000   # wells.csv has 39,907
MIN_FACILITY_PERIODS = 40_000  # f_operator.csv has 46,367
MIN_PROD_ROWS = 400_000  # 505,579 completion-event months from 2022-01 (2026-10)
MIN_PLACED_SHARE = 0.99  # wells.csv: 39,817 of 39,907 wells have NAD83 coordinates (2026-10)
FIRST_PERIOD = "202201"  # Atlas holds volumes from 2022-01
NO_OPERATOR = "BC00000"  # BCER's own "No Operator or Non-Active Operator" client
PRODUCTS = (("GAS", "gas_e3m3"), ("OIL", "oil_m3"), ("COND", "cond_m3"), ("WATER", "water_m3"))  # ids metrics.VOLUMES reads

PROD_COLUMNS = ["Wa_num", "Compltn_event_seq", "Prod_period", "UWI", "Area_code", "Formtn_code", "Pool_seq",
                "Gas_prod_vol (e3m3)", "Oil_prod_vol (m3)", "Water_prod_vol (m3)", "Cond_prod_vol (m3)", "Prod_days",
                "Gas_prod_cum (e3m3)", "Oil_prod_cum (m3)", "Water_prod_cum (m3)", "Cond_prod_cum (m3)", "Project_code"]
# (file, member) -> the columns the later steps read; a missing one means BCER changed the layout
MEMBERS = {
    ("prod_csv.zip", "zone_prd_2016_to_2024.csv"): PROD_COLUMNS,
    ("prod_csv.zip", "zone_prd_2025_to_present.csv"): PROD_COLUMNS,
    ("drill_csv.zip", "clients.csv"): ["Client Id", "Client Name", "Client Abbrev", "Client Eff Period"],
    ("drill_csv.zip", "wells.csv"): ["Well Surf Loc", "Well Name", "WA Num", "Surf Nad83 Lat", "Surf Nad83 Long",
                                    "Directional Flag", "Oper Id", "Well Area Name"],
    ("drill_csv.zip", "w_status.csv"): ["Wa Num", "Mode Code", "Fluid Type", "Ops Type", "Status Eff Date", "Status Term Date"],
    ("drill_csv.zip", "drill_ev.csv"): ["UWI", "WA NUM", "Drilling Event", "Spud Date"],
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
                                        "Compltn_workover_key"],
    ("drill_csv.zip", "compl_ev.csv"): ["Area_code", "Wa_num", "Drillng_event_seq", "Compltn_event_seq"],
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
    keep = (lambda c: c.strip() in usecols) if usecols else None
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


def _production(prod, drill):
    """bc_well_production: the two current production members from 2022-01 (month YYYY-MM), each well's current operator
    from wells.csv (BC00000 when it has none). One row per completion event x month, as published."""
    wanted = [c.strip() for c in PROD_COLUMNS if "_cum" not in c and c != "Project_code"]
    parts = []
    for member in ("zone_prd_2016_to_2024.csv", "zone_prd_2025_to_present.csv"):
        df = read_member(prod, member, usecols=wanted)
        parts.append(df[df.Prod_period >= FIRST_PERIOD])
    df = pd.concat(parts, ignore_index=True)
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
        "township": parts.map(lambda p: str(p[2]) if p else None).values,
        "range_number": parts.map(lambda p: str(p[3]) if p else None).values,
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


def _completions(drill):
    """bc_completions rows: completion and workover records (compl_wo.csv) dated from 2022-01-01, one per record, with
    the well's current operator."""
    wells = read_member(drill, "wells.csv", usecols=["WA Num", "Oper Id"]).drop_duplicates("WA Num")
    operator = pd.Series(wells["Oper Id"].map(bc_code).values, index=wells["WA Num"].str.strip().str.zfill(5))
    df = read_member(drill, "compl_wo.csv", usecols=["Formtn_code", "Wa_num", "Compltn_event_seq", "Compltn_date",
                                                     "Compltn_sub_act", "Compltn_workover_key"])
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
    index_operator = code.map(index["Operator Code"]).map(lambda c: bc_code(c) if isinstance(c, str) and c.strip() else None)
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
    rules_version = 12  # 2: wells; 3: production; 4: facility history; 5: names from facindex; 6: flaring; 7: injection;
    # 8: completions; 9: flaring and injection capped at production's latest month; 10: well coordinates; 11: facility list;
    # 12: production per facility

    def fetch(self, previous):
        return {name: (url, fetch(url, since=previous[name]["fetched_at"] if name in previous else None, timeout=600))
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
        production = _production(raw["prod_csv.zip"], raw["drill_csv.zip"])
        # the drilling zip is weekly, production monthly: months after production's latest wait for it, so BC never
        # shows a month with flaring or injection but no production
        last = production.month.max() if len(production) else None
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
                bc_completions: _completions(raw["drill_csv.zip"]), bc_well_locations: locations,
                bc_facilities: facilities, facility_volumes: by_facility,
                volume_facilities: _volume_facilities(by_facility, facilities),
                volumes: pd.concat([_production_volumes(production, ba), flaring,
                                    _injection_volumes(injection, ba)], ignore_index=True),
                facility_operator_history: _facility_history(raw["drill_csv.zip"], raw["facindex.csv"])}, no_links

    def production_checks(self, tables, today=None):
        """Checks on the production tables; `today` is injectable so tests don't depend on the date."""
        p, v = tables[bc_well_production], tables[volumes]
        today = today or date.today()
        last = p.month.max() if len(p) else None
        age = (today.year - int(last[:4])) * 12 + today.month - int(last[5:]) if last else None
        produced = v[(v.activity_id == "PROD") & (v.product_id == "GAS")]  # flared and vented gas are GAS too
        gas_file, gas_volumes = float(p.gas_e3m3.sum()), float(produced.volume.sum())
        orphans = int((p.operator_ba == NO_OPERATOR).sum())
        return [
            quality.min_rows(p, MIN_PROD_ROWS, "BC production rows"),
            quality.unique(p, ["wa_num", "event", "month"], "BC production unique well event month"),
            quality.Check("BC production current", "pass" if age is not None and age <= 3 else "fail", last,
                          "last month within 3 months of today"),
            quality.Check("BC production gas equals volumes",
                          "pass" if abs(gas_file - gas_volumes) <= 1e-4 * max(gas_file, 1) else "fail",
                          f"{gas_volumes:,.1f} vs {gas_file:,.1f}", "gas in volumes must equal gas in bc_well_production (0.01%)"),
            quality.Check("BC production without an operator", "pass" if not orphans else "warn", f"{orphans:,} rows",
                          "wells missing from wells.csv are credited to BC00000"),
        ]

    def flaring_checks(self, tables):
        v = tables[volumes]
        lost = float(v[v.activity_id.isin(["FLARE", "VENT"]) & (v.operator_ba_id == NO_OPERATOR)].volume.sum())
        fuel = int((v.activity_id == "FUEL").sum())
        return [
            quality.Check("BC flaring without an operator", "pass" if not lost else "warn", f"{lost:,.1f} 10³m³",
                          "facility months no operator period covers are credited to BC00000"),
            quality.Check("BC fuel gas not loaded", "pass" if not fuel else "fail", f"{fuel} rows",
                          "BCER's lease fuel is unreliable and must not reach volumes"),
        ]

    def facility_history_checks(self, tables):
        h = tables[facility_operator_history]
        current = h[h.end_month.isna()].groupby("facility_id").size()
        extra = int((current > 1).sum())
        unnamed = int(h.operator_name.isna().sum())
        return [
            quality.Check("BC facility periods without an operator name", "pass" if not unnamed else "warn", f"{unnamed:,} periods",
                          "operator in neither clients.csv nor facindex.csv"),
            quality.min_rows(h, MIN_FACILITY_PERIODS, "BC facility operator periods"),
            quality.Check("BC facility one current operator", "pass" if not extra else "fail", f"{extra:,} facilities",
                          "a facility has at most one period with no end"),
        ]

    def location_checks(self, tables):
        w = tables[bc_well_locations]
        placed = w.dropna(subset=["latitude", "longitude"])
        filled = len(placed) / len(w) if len(w) else 0.0
        inside = placed.latitude.between(48.2, 60.1) & placed.longitude.between(-139.1, -114.0)
        share = float(inside.mean()) if len(placed) else 1.0
        return [
            quality.min_rows(w, MIN_WELLS, "BC well locations"),
            quality.unique(w, ["wa_num"], "BC well locations unique well"),
            quality.Check("BC wells with coordinates", "pass" if filled >= MIN_PLACED_SHARE else "fail",
                          f"{filled:.2%} of {len(w):,}", f"at least {MIN_PLACED_SHARE:.0%} expected"),
            quality.Check("BC well coordinates inside BC", "pass" if share >= 0.99 else "fail", f"{share:.2%} of {len(placed):,}",
                          "48.2-60.1 N, 114.0-139.1 W"),
        ] + (self.facility_checks(tables) if bc_facilities in tables else [])

    def facility_checks(self, tables):
        f = tables[bc_facilities]
        built = f[f.status != BC_NOT_BUILT]
        placed = float(built.latitude.notna().mean()) if len(built) else 1.0
        return [
            quality.unique(f, ["facility_id"], "BC facilities unique"),
            quality.Check("BC facilities placed", "pass" if placed >= 0.95 else "warn", f"{placed:.2%} of {len(built):,}",
                          "facilities (cancelled permits left out) with coordinates"),
        ]

    def checks(self, tables, links):
        b, w = tables[business_associates], tables[well_infrastructure]
        other = sum(int((df.province != "BC").sum()) for df in tables.values() if "province" in df.columns)
        return [
            quality.min_rows(b, MIN_OPERATORS, "BC operators"),
            quality.unique(b, ["ba_code"]),
            quality.min_rows(w, MIN_WELLS, "BC well events"),
            quality.unique(w, ["well_id"]),
            quality.share_filled(w, "licensee_ba", 1.0, fail=True),
            quality.Check("only BC rows in shared tables", "pass" if not other else "fail", f"{other} not BC",
                          "a scoped source must never write another province's rows"),
        ] + (self.production_checks(tables) + self.flaring_checks(tables) if bc_well_production in tables else []) \
            + (self.facility_history_checks(tables) if facility_operator_history in tables else []) \
            + (self.location_checks(tables) if bc_well_locations in tables else [])
