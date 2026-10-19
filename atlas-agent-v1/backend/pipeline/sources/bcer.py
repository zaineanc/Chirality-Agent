import io
import zipfile
import pandas as pd
from ...db import business_associates, well_infrastructure
from .. import quality
from ..base import PipelineSource
from ..bronze import fetch
from ..silver import text

# BC Energy Regulator (BCER) public downloads, https://www.bcogc.ca/data-centre/ : three files, all answer
# Last-Modified. Every CSV member has ONE title line before the header ("WELLS FILE"; facindex.csv: "Print Date": ...),
# is cp1252 (UTF-8 fails on byte 0x96), and has stray spaces in some column names ("Prod_days "). BC has no operator in
# its production file: volumes are credited to each well's current operator (wells.csv), pro forma. Licence: the user
# decided (2026-10-19) to use it as an internal tool; sharing BC data outside the company needs BCER's permission.
# Loaded so far: BC operators (clients.csv) into business_associates and wells into well_infrastructure; production
# and facility history are added to this source next.
# Wells: one row per well x drilling event (a well with no event gets event 00). A well's CURRENT status (the w_status row
# with no termination date) sits on its LATEST event's row only, so counts are per well, like Alberta's wellbores.

BASE = "https://iris.bcogc.ca/download/"
FILES = {name: BASE + name for name in ("prod_csv.zip", "drill_csv.zip", "facindex.csv")}
MIN_OPERATORS = 500  # clients.csv has 749
MIN_WELLS = 30_000   # wells.csv has 39,907

PROD_COLUMNS = ["Wa_num", "Compltn_event_seq", "Prod_period", "UWI", "Area_code", "Formtn_code", "Pool_seq",
                "Gas_prod_vol (e3m3)", "Oil_prod_vol (m3)", "Water_prod_vol (m3)", "Cond_prod_vol (m3)", "Prod_days",
                "Gas_prod_cum (e3m3)", "Oil_prod_cum (m3)", "Water_prod_cum (m3)", "Cond_prod_cum (m3)", "Project_code"]
# (file, member) -> the columns the later steps read; a missing one means BCER changed the layout
MEMBERS = {
    ("prod_csv.zip", "zone_prd_2016_to_2024.csv"): PROD_COLUMNS,
    ("prod_csv.zip", "zone_prd_2025_to_present.csv"): PROD_COLUMNS,
    ("drill_csv.zip", "clients.csv"): ["Client Id", "Client Name", "Client Abbrev", "Client Eff Period"],
    ("drill_csv.zip", "wells.csv"): ["Well Name", "WA Num", "Surf Nad83 Lat", "Surf Nad83 Long", "Directional Flag",
                                    "Oper Id", "Well Area Name"],
    ("drill_csv.zip", "w_status.csv"): ["Wa Num", "Mode Code", "Fluid Type", "Ops Type", "Status Eff Date", "Status Term Date"],
    ("drill_csv.zip", "drill_ev.csv"): ["UWI", "WA NUM", "Drilling Event", "Spud Date"],
    ("drill_csv.zip", "f_operator.csv"): ["Fac Id Code", "Oper Id", "Fac Oper Eff Period", "Fac Oper Term Period"],
    ("drill_csv.zip", "facilities.csv"): ["Fac Id Code", "Fac Name", "Fac Class Code"],
    ("drill_csv.zip", "area.csv"): ["Area Code", "Area Desc"],
    ("drill_csv.zip", "compl_ev.csv"): ["Area_code", "Wa_num", "Drillng_event_seq", "Compltn_event_seq"],
    ("facindex.csv", None): ["Facility Code", "Facility Name", "Facility Type", "Operator Code", "Operator Name", "Location",
                             "Date Status", "Operations Termination Date", "Operations Effective Date"],
}


def bc_code(client_id):
    """Atlas's code for a BC operator: "BC" + the 5-digit Client Id (Saskatchewan's Ovintiv is 00026, BC's BC00010)."""
    return "BC" + str(client_id).strip().zfill(5)


def read_member(content, name=None, nrows=None):
    """A BCER CSV as text columns: `content` is the zip's bytes and `name` a member (name None = `content` is the CSV
    itself). Skips the title line, reads cp1252 and strips the column names."""
    if name is None:
        source = io.BytesIO(content)
    else:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            source = io.BytesIO(z.read(name))
    df = pd.read_csv(source, skiprows=1, encoding="cp1252", dtype=str, keep_default_na=False, nrows=nrows)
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


class BCERSource(PipelineSource):
    key = "bcer"
    name = "BC Energy Regulator"
    provinces = ("BC",)
    rules_version = 2  # 2: wells added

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
        return {business_associates: ba, well_infrastructure: _wells(raw["drill_csv.zip"])}, no_links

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
        ]
