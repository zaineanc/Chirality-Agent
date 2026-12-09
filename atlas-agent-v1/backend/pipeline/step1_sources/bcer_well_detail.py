import io
import zipfile
import pandas as pd
from ...db import tables_well_detail as T
from ...db.tables_well_detail import FILED, BC_FILED, column_name
from ..common import quality, dead
from ..common.base import PipelineSource
from ..common.bronze import fetch, last_fetched
from ..common.companies import link
from ..common.silver import text, number
from .bcer import FILES as BCER_FILES

# BCER well detail (added 2026-12-09, the linked completions dataset): the BC Energy Regulator's files Atlas did not
# read yet, kept as filed so the team can link and analyse them (no inference here):
#   drill_csv.zip (the same weekly file the bcer source reads; this source keeps its own bronze copy so the two load
#   independently): completion and workover events of every kind (frac, perf, acid, cement squeezes, bridge plugs,
#   remedial work...), well and completion-event status histories, open flow tests, pressure surveys, DSTs, pay zones,
#   cores, abandonment plugs, water / gas / oil analyses and logs run.
#   hydraulic_fracture_csv.zip (IRIS): each frac stage's treatment (fluid, gel, energizer, acid spearhead and type,
#   pressures, rate, frac gradient, fluids pumped, proppant types and amounts) and perforations.
# Every table is one row per filed row (FILED in db/tables_well_detail.py), keyed by the WA number and the row's place
# among the well's rows. A row with no WA number can't be linked and goes to the dead-letter queue.
# Licence: BCER data, internal use, credited (the user's decision 2026-10-19).

HF_FILE = "hydraulic_fracture_csv.zip"
HF_URL = "https://iris.bcogc.ca/download/hydraulic_fracture_csv.zip"
DRILL_FILE = "drill_csv.zip"
FILES = {DRILL_FILE: BCER_FILES[DRILL_FILE], HF_FILE: HF_URL}
NO_LINKS = link(pd.DataFrame({"published_name": pd.Series([], dtype="string")}), {})


def _dates(series):
    """Filed dates as YYYY-MM-DD: drill_csv's 19781209, IRIS's 14-MAR-14 and the AER's 2013-02-27 10:32:08 all read;
    anything else None. A two-digit year past this year is the previous century (68 = 1968); a year before 1800 is a
    typo (02001129), not a date."""
    s = series.astype("string").str.strip()
    parsed = pd.to_datetime(s, format="%Y%m%d", errors="coerce")
    short = pd.to_datetime(s, format="%d-%b-%y", errors="coerce")
    future = short.dt.year > pd.Timestamp.now().year
    short = short.where(~future, short - pd.DateOffset(years=100))
    parsed = parsed.fillna(short)
    parsed = parsed.fillna(pd.to_datetime(s.str[:10], format="%Y-%m-%d", errors="coerce"))
    parsed = parsed.where(parsed.dt.year >= 1800)
    return parsed.dt.strftime("%Y-%m-%d").where(parsed.notna(), None)


def _read(content, spec):
    """One member of a zip as text columns (drill_csv.zip's members start with a title line, IRIS's don't)."""
    skip = 0
    if spec["zip"] == DRILL_FILE:
        skip = 1
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        if spec["member"] not in z.namelist():
            raise quality.QualityError(f"{spec['member']}: not in {spec['zip']} (BCER renamed or dropped it?)")
        with z.open(spec["member"]) as member:
            df = pd.read_csv(member, skiprows=skip, dtype=str, keep_default_na=False, encoding="cp1252",
                             encoding_errors="replace")
    df.columns = [c.strip() for c in df.columns]
    missing = [h.strip() for h in spec["headers"] if h.strip() not in df.columns]
    if missing:
        raise quality.QualityError(f"{spec['member']}: missing columns {missing} (layout changed?)")
    return df


def as_filed(df, spec, key, source=None, table=""):
    """The filed rows `df` as the table's columns: numbers as numbers, dates as YYYY-MM-DD, text trimmed; skipped
    headers left out. `key` is the table's key column (it stays text). A filed number or date that doesn't read is
    left empty and reported to the dead-letter queue (`source` given)."""
    out = pd.DataFrame(index=df.index)
    for header in spec["headers"]:
        if header in spec["skip"]:
            continue
        values = df[header.strip()]
        name = column_name(spec, header)
        if header in spec["numbers"]:
            out[name] = number(values)
        elif header in spec["dates"]:
            out[name] = _dates(values)
        else:
            out[name] = text(values)
            continue
        filed = values.astype("string").str.strip().fillna("") != ""
        dead.note(source, df, filed & out[name].isna(), name, "unreadable", table,
                  f"{header.strip()} as filed is not a {_KIND[header in spec['numbers']]}: left empty")
    return out


_KIND = {True: "number", False: "date"}


def filed_rows(content, name, source=None):
    """Table `name`'s silver rows from its zip's bytes: WA numbers padded to 5 digits, `seq` = the row's place among
    the well's rows in the file (1, 2, ...). Rows with no WA number go to the dead-letter queue (`source` given)."""
    spec = FILED[name]
    out = as_filed(_read(content, spec), spec, T.WA, source, name)
    no_well = out[T.WA].isna() | (out[T.WA].fillna("").str.strip("0") == "")
    if source is not None:
        out = dead.drop(source, out, no_well, "no_well", name, "no WA number: the row can't be linked to a well")
    else:
        out = out[~no_well]
    out[T.WA] = out[T.WA].str.zfill(5)
    out.insert(1, "seq", out.groupby(T.WA).cumcount() + 1)
    columns = [T.WA, "seq"] + [c for c in out.columns if c not in (T.WA, "seq")]
    return out[columns].reset_index(drop=True)


class BCERWellDetailSource(PipelineSource):
    key = "bcer_well_detail"
    name = "BCER well tests, completion detail and analyses"
    rules_version = 2

    def fetch(self, previous):
        return {name: (url, fetch(url, since=last_fetched(previous, name), timeout=600)) for name, url in FILES.items()}

    def to_silver(self, raw):
        tables = {}
        for name in BC_FILED:
            spec = FILED[name]
            tables[getattr(T, name)] = filed_rows(raw[spec["zip"]], name, self)
        return tables, NO_LINKS

    def checks(self, tables, links):
        checks = []
        for name in BC_FILED:
            df = tables[getattr(T, name)]
            checks.append(quality.min_rows(df, FILED[name]["min_rows"], f"{name} rows"))
            checks.append(quality.unique(df, [T.WA, "seq"], f"unique {name} wa_num+seq"))
        return checks
