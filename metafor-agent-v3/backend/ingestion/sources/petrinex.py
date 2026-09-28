import re
from datetime import date
from .base import Source
from ..loaders import load_pdf
from ..chunking import split_records, chunk_records_to_documents

BASE_URL = "https://www.petrinex.gov.ab.ca/bbreports/"

# Petrinex public reference reports (Alberta). Petrinex regenerates these daily.
# The .htm reports are not ingested yet. The monthly volumetric CSVs are handled separately (ingestion/volumetric.py).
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
