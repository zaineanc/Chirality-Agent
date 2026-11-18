import re
from datetime import date
from sqlalchemy import delete, insert
from ...db import get_engine, loads, petrinex_ba, petrinex_facilities
from ...documents.base import Source
from ...documents.loaders import load_pdf
from ...documents.chunking import split_records, chunk_records_to_documents

BASE_URL = "https://www.petrinex.gov.ab.ca/bbreports/"

# Petrinex public reference reports (Alberta). Petrinex regenerates these daily.
# The .htm reports are not ingested yet. The monthly volumetric CSVs are handled separately (petrinex_volumes.py).
#   header        column-header text repeated at the top of every page (stripped)
#   record_start  matches the first line of each table row; wrapped lines follow it
REPORTS = [
    {
        "file": "PRABAIdentifiers.pdf",
        "title": "Petrinex — Business Associate (BA) Identifiers",
        "columns": "BA Code, BA Name, Status, Effective Date, Corporate Telephone Number, WIO Start Date, WIO End Date",
        "header": "BA Code BA Name Status Effective Date\nCorporate\nTelephone Number WIO Start Date WIO End Date",
        "record_start": r"^(?=[A-Z]*\d)[A-Z0-9]{4}\s",  # 4-character BA code containing a digit, e.g. A5BE
    },
    {
        "file": "PRAFacilityIds.pdf",
        "title": "Petrinex — Facility IDs",
        "columns": "Facility Code, Facility Name, Location, Licence #, Operational Status, "
                   "Operational Status Date, NGL Field Facility, Operator ID, Operator Name",
        "header": "Facility Code Facility Name Location Licence # Operational\nStatus\nOperational\nStatus Date\n"
                  "NGL Field\nFacility\nOperator\nID\nOperator Name",
        "record_start": r"^AB[A-Z]{2}\d{7}\b",  # facility code, e.g. ABBT0040015
    },
    {
        "file": "PRAFieldCodes.pdf",
        "title": "Petrinex — Field Codes",
        "columns": "Field Code, Field Name",
        "header": "Field Code Field Name",
        "record_start": r"^\d{4} ",  # field code, e.g. 0003
    },
    {
        "file": "PRAFieldandPoolCodes.pdf",
        "title": "Petrinex — Field and Pool Codes",
        "columns": "Field Name, Pool Name, Field Code, Pool Code",
        "header": "Pool NameField Name Field Code Pool Code",
        "record_start": r" \d{4} \d{7}$",  # every row ends with its field code + pool code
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


class PetrinexSource(Source):
    key = "petrinex"
    embed = False  # structured rows: stored in SQLite (save_tables) and looked up by exact code, never searched
    name = "Petrinex public reference data (Alberta)"
    description = """Daily snapshot of Petrinex public reference reports for Alberta:
  - Business Associate (BA) Identifiers: every company registered with Petrinex — BA code, legal name,
    status (e.g. ACTIVE, AMALGAMATED, STRUCK, DISSOLUTION/DISSOLVED), effective date, phone number.
  - Facility IDs: every reporting facility — facility code, name, DLS location, licence, operational
    status and date, and the operator's BA code (Operator ID) and name.
  - Field Codes and Field & Pool Codes: field and pool names/codes. Pool names usually start with
    the formation (e.g. "MANNVILLE B").
  Facility codes are AB + a 2-letter type + a number. Types: BT battery, GP gas plant,
  GS gas gathering system, CS compressor station, CT custom treating facility, IF injection/disposal
  facility, WS water source, MS metering station, OS oil sands processing plant, PL pipeline,
  RF refinery, TM tank terminal, WP waste plant, GT geothermal facility.
  Useful for: operator identity/status, operated infrastructure, facility types and locations,
  produced-water indicators (IF/WS facilities), fields and formations.
  NOT in these reports: production volumes, well counts, financials, emissions, company announcements.
  Monthly production and water volumes come from Petrinex volumetric data, which is not searchable:
  operator reports get them as yearly totals computed from it (citation IDs VOLUMES-n)."""

    def fetch_documents(self):
        today = date.today().isoformat()
        documents = []

        for report in REPORTS:
            url = BASE_URL + report["file"]
            print(f"  Downloading {report['file']}...")
            pages = load_pdf(url)

            for page in pages:
                page.metadata = {
                    "title": report["title"],
                    "url": url,
                    "page": page.metadata.get("page", 0) + 1,
                    "columns": report["columns"],
                    "retrieved_at": today,
                }
            documents.extend(pages)
            print(f"  {report['file']}: {len(pages)} pages")

        return documents

    def split_documents(self, documents):
        """Chunks of whole table rows, with boundaries that stay put when rows are added or removed
        (see chunking.py). Max 500 characters keeps every chunk inside the embedding model's window."""
        chunks = []
        for title, report in REPORTS_BY_TITLE.items():
            pages = [d for d in documents if d.metadata["title"] == title]
            if not pages:
                continue
            record_start = re.compile(report["record_start"])
            lines = [(line, p.metadata["page"]) for p in pages for line in _table_lines(p.page_content, report["header"])]
            records = split_records(lines, lambda line: bool(record_start.search(line)))
            metadata = {k: v for k, v in pages[0].metadata.items() if k != "page"}
            chunks += chunk_records_to_documents(records, metadata, min_chars=250, max_chars=500)
        return chunks

    def save_tables(self, chunks):
        """Store the BA and Facility ID rows in the database (see save_reference_tables)."""
        save_reference_tables(chunks)


# ── Reference tables ─────────────────────────────────────────────────────────────────────────────────────────
# The report reads BA and facility rows from these tables. They are parsed from the same chunks as the vector
# DB, so both always hold the same rows.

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
