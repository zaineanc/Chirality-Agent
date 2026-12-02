import io
import re
from datetime import date
from sqlalchemy import delete, insert
from ...db import get_engine, loads, petrinex_ba, petrinex_facilities
from ..common.bronze import fetch

BASE_URL = "https://www.petrinex.gov.ab.ca/bbreports/"
NAME = "Petrinex public reference data (Alberta)"

# Petrinex public reference reports (Alberta), regenerated daily: the Business Associate list (every company: BA code,
# legal name, status) and the Facility ID list (every reporting facility with its operator's BA code). Both are PDFs
# whose table rows are read into petrinex_ba and petrinex_facilities (update()). The monthly volumetric CSVs are
# handled separately (petrinex_volumes.py).
#   header        column-header text repeated at the top of every page (stripped)
#   record_start  matches the first line of each table row; wrapped lines follow it
REPORTS = [
    {
        "file": "PRABAIdentifiers.pdf",
        "title": "Petrinex — Business Associate (BA) Identifiers",
        "header": "BA Code BA Name Status Effective Date\nCorporate\nTelephone Number WIO Start Date WIO End Date",
        "record_start": r"^(?=[A-Z]*\d)[A-Z0-9]{4}\s",  # 4-character BA code containing a digit, e.g. A5BE
    },
    {
        "file": "PRAFacilityIds.pdf",
        "title": "Petrinex — Facility IDs",
        "header": "Facility Code Facility Name Location Licence # Operational\nStatus\nOperational\nStatus Date\n"
                  "NGL Field\nFacility\nOperator\nID\nOperator Name",
        "record_start": r"^AB[A-Z]{2}\d{7}\b",  # facility code, e.g. ABBT0040015
    },
]
REPORTS_BY_TITLE = {report["title"]: report for report in REPORTS}


def _table_lines(page_text, header):
    """The page's table rows, without the repeated column header and the "PETRINEX ... Page x of y" footer."""
    if page_text.startswith(header):
        page_text = page_text[len(header):]
    lines = page_text.split("\n")
    if "PETRINEX" in lines:
        lines = lines[:lines.index("PETRINEX")]
    return lines


def split_records(lines, is_record_start):
    """[(line, page)] for a whole document → [(record_text, page)].
    A record is a record-start line plus the wrapped lines after it, including lines carried over
    onto the next page. Nothing is dropped: lines before the very first record start join that record."""
    records, leading = [], []
    for line, page in lines:
        if not line.strip():
            continue
        if is_record_start(line):
            records.append(["\n".join(leading + [line]), page])
            leading = []
        elif records:
            records[-1][0] += "\n" + line
        else:
            leading.append(line)
    if leading:
        records.append(["\n".join(leading), lines[0][1]])
    return [tuple(r) for r in records]


def _pdf_pages(url):
    """The text of each page of the PDF at `url` (pypdf's plain text extraction)."""
    from pypdf import PdfReader  # imported here: only an update reads the PDFs
    return [page.extract_text() or "" for page in PdfReader(io.BytesIO(fetch(url))).pages]


def update():
    """Download both reports and store their rows (save_reference_tables): menu 3's first step."""
    today = date.today().isoformat()
    chunks = []
    for report in REPORTS:
        url = BASE_URL + report["file"]
        print(f"  Downloading {report['file']}...")
        pages = _pdf_pages(url)
        print(f"  {report['file']}: {len(pages)} pages")
        record_start = re.compile(report["record_start"])
        lines = [(line, n + 1) for n, text in enumerate(pages) for line in _table_lines(text, report["header"])]
        for text, page in split_records(lines, lambda line: bool(record_start.search(line))):
            chunks.append({"title": report["title"], "text": text, "page": page, "url": url, "retrieved_at": today})
    save_reference_tables(chunks)


# ── Reference tables ─────────────────────────────────────────────────────────────────────────────────────────
# BA and facility rows, parsed from the reports' table rows ("chunks": {title, text, page, retrieved_at}).

BA_TITLE = "Petrinex — Business Associate (BA) Identifiers"
FACILITY_TITLE = "Petrinex — Facility IDs"
TABLES_SOURCE = "petrinex_reference"  # this source's key in the `loads` table
# The status is followed by its date. The narrow column wraps "RECCERTIFIED" into "RECCERTIFI ED".
_status = re.compile(r"\b([A-Z/]+(?: ED)?) \d{4}-\d{2}-\d{2}\b")
# The Operator ID is a BA code: 4 letters/digits with at least one digit. Most facility rows end with it, but the
# PDF text doesn't always keep the column order: the name can be printed on both sides of the code
# ("CANADIAN NATURAL RESOURCES LIMITED 0HE9 CANADIAN NATURAL ..."), the code can be glued to the name
# ("CENOVUS ENERGY INC.A5D4", "WHITECAP PARTNERSHIPA5D1"), and the next facility's name can run into the row. So
# a code only counts if it is a real BA code from the BA list.
_code = r"(?=[A-Z]*\d)[A-Z0-9]{4}"
_trailing_code = re.compile(f"({_code})$")
_standalone_code = re.compile(f"(?<![A-Z0-9])({_code})(?![A-Z0-9])")  # alone, or after "INC." with no space
_glued_code = re.compile(f"({_code})(?=\\s|$)")                      # glued to the end of a word
_ba_name = re.compile(r"^\S+ (.*?) (?:CONTINUED OUT/AMALGAMATED|CONTINUED OUT|NON REGISTERED|\S+) \d{4}-\d{2}-\d{2}")


def normalize(text):
    """Wrapped table rows joined onto one line, upper-cased ("CANADIAN NATURAL\nRESOURCES LIMITED")."""
    return " ".join(text.split()).upper()


def report_url(title):
    return BASE_URL + REPORTS_BY_TITLE[title]["file"]


def _rows(chunk, title):
    """The chunk's table rows, normalized."""
    start = REPORTS_BY_TITLE[title]["record_start"]
    split, match = re.compile(f"(?m)(?={start})"), re.compile(start)
    return [row for row in map(normalize, split.split(chunk["text"])) if match.match(row)]


def _operator_code(row, status_end, ba_names):
    """The facility row's Operator ID, or None. `status_end` is where the status date ends (the operator
    columns follow it); `ba_names` is {BA code: legal name} from the BA list."""
    trailing = _trailing_code.search(row)
    if trailing and (not ba_names or trailing.group(1) in ba_names):
        return trailing.group(1)
    if status_end is None or not ba_names:
        return None
    tail = row[status_end:]
    for match in _standalone_code.finditer(tail):
        if match.group(1) in ba_names:
            return match.group(1)
    # Glued with no separator ("PARTNERSHIPA5D1"): only if the text before it is that code's own name
    for match in _glued_code.finditer(tail):
        code = match.group(1)
        if code in ba_names and ba_names[code] and tail[:match.start()].rstrip().endswith(ba_names[code]):
            return code
    return None


def reference_rows(chunks):
    """(BA rows, facility rows) as table records, from chunks of the two reports."""
    ba, facilities, status_ends = [], {}, {}
    for chunk in chunks:
        if chunk["title"] == BA_TITLE:
            ba += [{"position": len(ba) + n, "ba_code": row.split()[0], "row_text": row, "page": chunk.get("page")}
                   for n, row in enumerate(_rows(chunk, BA_TITLE))]
        elif chunk["title"] == FACILITY_TITLE:
            for row in _rows(chunk, FACILITY_TITLE):
                status = _status.search(row)
                state, status_end = "UNKNOWN", None  # a row with no status found
                if status:
                    state, status_end = status.group(1).replace(" ", ""), status.end()
                # Rows carried over a page break repeat; keyed by facility code, the last copy is kept
                facilities[row[:11]] = {
                    "position": facilities.get(row[:11], {}).get("position", len(facilities)),
                    "facility_code": row[:11], "facility_type": row[2:4],
                    "status": state,
                    "operator_ba": None,  # set below, once the whole BA list is read
                    "row_text": row, "page": chunk.get("page")}
                status_ends[row[:11]] = status_end

    ba_names = {}
    for row in ba:
        name = _ba_name.match(row["row_text"])
        legal_name = ""
        if name:
            legal_name = name.group(1)
        ba_names.setdefault(row["ba_code"], legal_name)
    for code, facility in facilities.items():
        facility["operator_ba"] = _operator_code(facility["row_text"], status_ends[code], ba_names)
    return ba, list(facilities.values())


def save_reference_tables(chunks, retrieved_at=None):
    """Replace both tables and their `loads` record in one transaction. `retrieved_at` defaults to the chunks'
    download date."""
    ba, facilities = reference_rows(chunks)
    if not ba or not facilities:
        raise ValueError(f"expected BA and facility rows, got {len(ba)} and {len(facilities)}")
    retrieved_at = retrieved_at or max(c.get("retrieved_at") or "" for c in chunks) or date.today().isoformat()
    with get_engine().begin() as conn:
        conn.execute(delete(petrinex_ba))
        conn.execute(insert(petrinex_ba), ba)
        conn.execute(delete(petrinex_facilities))
        conn.execute(insert(petrinex_facilities), facilities)
        conn.execute(delete(loads).where(loads.c.source == TABLES_SOURCE))
        conn.execute(insert(loads).values(source=TABLES_SOURCE, unit="snapshot", rows=len(ba) + len(facilities),
                                          loaded_at=f"{retrieved_at}T00:00:00"[:19], fingerprint=None))
    print(f"[petrinex] Saved {len(ba):,} BA rows and {len(facilities):,} facility rows to the database")
