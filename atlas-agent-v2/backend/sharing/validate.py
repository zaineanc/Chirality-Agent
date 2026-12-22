"""Checking a shared file against its contract (contracts.py).

File checks (unreadable, a required column missing, no valid row) fail the whole file. Row checks (a type, a limit, a
required value, an unknown well, a row for another well, a repeated key) make that row a dead letter; the other rows
are valid. Flags (the well isn't under the operator in Atlas) never reject. The same file and contract version always
give the same result."""
import csv
import os
import re
from datetime import date, datetime

from .contracts import CONTRACTS, PAIRS

MAX_ROWS = 200_000   # rows read from one file (a contract file is a table, not a log)


def normalize(name):
    """A header as a name to match: lower case, anything but letters and digits as one underscore, none at the ends."""
    return re.sub(r"[^a-z0-9]+", "_", str(name or "").strip().lower()).strip("_")


def read_table(path, file_name):
    """(header, rows) of a CSV (lines starting with # skipped) or an Excel workbook's first sheet; rows as lists of
    text. ValueError for any other kind of file."""
    extension = os.path.splitext(file_name)[1].lower()
    rows = []
    if extension in (".csv", ".txt"):
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
            lines = [line for line in f if not line.lstrip().startswith("#")]
        rows = [r for r in csv.reader(lines)]
    elif extension in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook
        book = load_workbook(path, read_only=True, data_only=True)
        try:
            sheet = book[book.sheetnames[0]]
            for row in sheet.iter_rows(values_only=True):
                rows.append([_cell(v) for v in row])
                if len(rows) > MAX_ROWS:
                    break
        finally:
            book.close()
    else:
        raise ValueError("Only CSV and Excel files can be checked against a contract")
    rows = [r for r in rows if any(str(v).strip() for v in r)]
    if not rows:
        return [], []
    return [str(v) for v in rows[0]], rows[1:MAX_ROWS + 1]


def _cell(value):
    """An Excel cell as the CSV reader would give it: an empty cell is blank text."""
    if value is None:
        return ""
    return value


def _columns(contract, header):
    """{field name: column index} for the header's columns the contract knows (by name or alias)."""
    names = {}
    for f in CONTRACTS[contract]["fields"]:
        names[f.name] = f.name
        for alias in f.aliases:
            names[normalize(alias)] = f.name
    found = {}
    for k, column in enumerate(header):
        name = names.get(normalize(column))
        if name and name not in found:
            found[name] = k
    return found


def guess_format(header):
    """The contract whose required columns the header all has (the first that fits), else "document"."""
    for name, c in CONTRACTS.items():
        found = _columns(name, header)
        required = [f.name for f in c["fields"] if f.required]
        if required and all(r in found for r in required):
            return name
    return "document"


def _today_limit(value):
    if value == "today":
        return date.today().isoformat()
    if value == "this month":
        return date.today().isoformat()[:7]
    return value


DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%d-%b-%Y", "%Y-%m-%d %H:%M:%S")
MONTH_FORMATS = ("%Y-%m", "%Y/%m", "%b-%Y", "%Y-%m-%d")


def _as_date(value, formats):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    for fmt in formats:
        try:
            return datetime.strptime(str(value).strip(), fmt).date()
        except ValueError:
            continue
    return None


def parse(f, raw):
    """(value, problem) for one cell: value None when blank; problem a short reason or None."""
    text = str(raw).strip()
    if text == "":
        if f.required:
            return None, f"{f.name} missing"
        return None, None
    if f.kind == "text":
        return text[:200], None
    if f.kind == "choice":
        for choice in f.choices:
            if text.lower() == choice.lower():
                return choice, None
        return None, f"{f.name} not one of {', '.join(f.choices)}"
    if f.kind in ("int", "number"):
        try:
            value = float(text.replace(",", ""))
        except ValueError:
            return None, f"{f.name} not a number"
        if f.kind == "int":
            if value != int(value):
                return None, f"{f.name} not a whole number"
            value = int(value)
        if f.low is not None and value < f.low:
            return None, f"{f.name} below {f.low}"
        if f.high is not None and value > f.high:
            return None, f"{f.name} above {f.high}"
        return value, None
    if f.kind in ("date", "month"):
        formats = DATE_FORMATS
        if f.kind == "month":
            formats = MONTH_FORMATS
        found = _as_date(raw, formats)
        if found is None:
            return None, f"{f.name} not a {f.kind}"
        value = found.isoformat()
        if f.kind == "month":
            value = value[:7]
        low, high = _today_limit(f.low), _today_limit(f.high)
        if low and value < low:
            return None, f"{f.name} before {low}"
        if high and value > high:
            return None, f"{f.name} after {high}"
        return value, None
    return text, None


def check(contract, header, rows, resolve, default_well=None, own=None):
    """A file's rows against a contract.

    resolve(id_text, province) -> the map's well {id, ...} or None; default_well = the well a well's upload is tied to
    (rows may leave their ids empty; a row naming another well is a dead letter); own(well) -> whether the well is
    under the uploading operator in Atlas (False = a flag, never a rejection).

    Returns {status: passed | partial | failed, file_errors, valid: [(row_key, well_id, row)], dead: [{kind, check,
    row, detail, row_number}], flags, rows_total, wells}."""
    c = CONTRACTS[contract]
    found = _columns(contract, header)
    out = {"status": "failed", "file_errors": [], "valid": [], "dead": [], "flags": [], "rows_total": len(rows),
           "wells": []}
    missing = [f.name for f in c["fields"] if f.required and f.name not in found]
    if not default_well and "uwi" not in found and "licence" not in found:
        missing.append("uwi or licence")
    if missing:
        out["file_errors"].append("Missing columns: " + ", ".join(missing))
        return out
    seen_keys = set()
    wells = []
    flagged = set()
    for number, raw in enumerate(rows, start=2):   # line 1 is the header
        cells = {name: "" for name in found}
        for name, k in found.items():
            if k < len(raw):
                cells[name] = raw[k]
        as_filed = {}   # the row as filed, by the file's own headers (a short row's missing cells blank)
        for k in range(len(header)):
            as_filed[header[k]] = ""
            if k < len(raw):
                as_filed[header[k]] = raw[k]
        values, problems = {}, []
        for f in c["fields"]:
            if f.name not in found:
                continue
            value, problem = parse(f, cells[f.name])
            values[f.name] = value
            if problem:
                problems.append(problem)
        for name, larger, smaller, check_name in PAIRS:
            if name == contract and values.get(larger) is not None and values.get(smaller) is not None:
                if values[larger] < values[smaller]:
                    problems.append(check_name)
        if problems:
            out["dead"].append({"kind": "row", "check": problems[0], "row": as_filed,
                                "detail": "; ".join(problems), "row_number": number})
            continue
        # the row's well
        id_text = values.get("uwi") or values.get("licence")
        well = None
        if id_text:
            well = resolve(str(id_text), values.get("province"))
            if well is None:
                out["dead"].append({"kind": "row", "check": "unknown well", "row": as_filed,
                                    "detail": f"no well {id_text} in {values.get('province') or 'any province'}",
                                    "row_number": number})
                continue
            if default_well and str(well["id"]) != str(default_well["id"]):
                out["dead"].append({"kind": "row", "check": "row for another well", "row": as_filed,
                                    "detail": f"{id_text} is not this file's well", "row_number": number})
                continue
        elif default_well:
            well = default_well
        else:
            out["dead"].append({"kind": "row", "check": "no well id", "row": as_filed,
                                "detail": "name the well by uwi or licence", "row_number": number})
            continue
        key = tuple([str(well["id"])] + [str(values.get(k)) for k in c["key"]])
        if key in seen_keys:
            out["dead"].append({"kind": "row", "check": "repeated key", "row": as_filed,
                                "detail": "an earlier row has the same " + " + ".join(("well",) + c["key"]),
                                "row_number": number})
            continue
        seen_keys.add(key)
        if own is not None and not own(well) and well["id"] not in flagged:
            flagged.add(well["id"])
            out["flags"].append(f"Well {id_text or well['id']} isn't under this operator in Atlas: check it was theirs "
                                "for the data's dates")
        if well["id"] not in wells:
            wells.append(well["id"])
        clean = {k: v for k, v in values.items() if k not in ("uwi", "licence", "province")}
        out["valid"].append(("|".join(key), str(well["id"]), clean))
    out["wells"] = wells
    if not out["valid"]:
        out["file_errors"].append("No row passed the contract")
        return out
    out["status"] = "passed"
    if out["dead"]:
        out["status"] = "partial"
    return out
