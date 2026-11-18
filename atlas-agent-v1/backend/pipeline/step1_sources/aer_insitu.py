import io
import json
import os
import re
from datetime import date, datetime
import pandas as pd
from langchain_core.documents import Document
from pypdf import PdfReader
from sqlalchemy import delete, insert
from ...core.config import DATA_DIR
from ...db import get_engine, loads, insitu_presentations
from ...documents.base import Source
from ..common.bronze import fetch

# AER in-situ performance presentations: every thermal oil-sands scheme presents its performance to AER once a year
# (Directive 054) and AER posts the slide deck (~130 PDFs since 2021, 11-24 MB each). They are the operators' own
# statements: technology pilots, development plans, water use, compliance history. This is the first source of
# narrative text for the vector DB. Text is extracted page by page into a cache (data/documents/aer_insitu/), so each
# PDF is downloaded once; the charts are images or drawings and aren't read (their numbers are in Petrinex volumes).
# Each deck is linked to an operator through its approval number (in the file name) and AER's Active In-Situ Scheme
# Approval Well List, which names the approval's current holder by BA code.

PAGE_URL = "https://www.aer.ca/data-and-performance-reports/activity-and-data/in-situ-performance-presentations"
APPROVALS_URL = "https://static.aer.ca/prd/documents/data/ActiveInSituSchemeApprovalWellList.xlsx"
SITE = "https://www.aer.ca"
CACHE_DIR = os.path.join(DATA_DIR, "documents", "aer_insitu")
SOURCE = "aer_insitu"  # its key in the `loads` table and the vector DB
# A few schemes are newer than AER's approval list or have a typo in the file name: the presenter in the file
# name then names the holder (public company names only)
FILE_NAME_HOLDERS = {"cnrl": "0HE9", "cenovus": "A5D4", "meg": "0Z9C", "aoc": "A28L", "suncor": "0054",
                     "strathcona": "A8FG", "imperial": "0007", "conocophillips": "A5G3", "greenfire": "A8PA"}
MIN_PAGE_CHARS = 80      # pages with less text are title slides, chart-only slides or copyright lines
_pdf_link = re.compile(r'href="([^"]+\.pdf)"', re.I)
_boilerplate = re.compile(r"^\s*(©|©|�)?\s*20\d\d\s+[A-Z].*(Inc|Ltd|Corp|Corporation|Limited|ULC)\.?\s*$", re.M)


def _file_name(url):
    """'2021%2520Athabasca%2520Cenovus%2520Foster%2520Creek%25208623.pdf' -> '2021-athabasca-cenovus-foster-creek-8623.pdf'"""
    name = url.rsplit("/", 1)[1]
    for encoded in ("%2520", "%20"):
        name = name.replace(encoded, "-")
    return re.sub(r"-+", "-", name.lower())


def parse_name(url):
    """(year, approval number, presenter token) from a presentation's file name."""
    name = _file_name(url)
    year = re.search(r"(20\d\d)", name)
    approval = re.search(r"(\d{3,5})\.pdf$", name)
    rest = re.sub(r"^20\d\d-?((athabasca|coldlake|cold-lake|peace-river|peaceriver)-)?", "", name)
    token = ""
    if rest:
        token = re.split(r"[-.]", rest)[0]
    return _group(year), _group(approval), token


def _group(match):
    """A regex match's first group, or None without a match."""
    if match:
        return match.group(1)
    return None


def scheme_from_name(url, token):
    """'2024-cnrl-kirby-12810.pdf' -> 'Kirby' (for decks whose approval isn't in AER's list)."""
    name = re.sub(r"^20\d\d-?((athabasca|coldlake|cold-lake|peace-river|peaceriver)-)?", "", _file_name(url))
    name = re.sub(r"-?\d{3,5}\.pdf$", "", name)
    words = [w for w in name.split("-") if w and w != token]
    return " ".join(w.capitalize() for w in words) or token.title()


def list_presentations(html):
    """Absolute URLs of every presentation PDF linked from the AER page."""
    urls = []
    for href in _pdf_link.findall(html):
        url = href
        if not href.startswith("http"):  # a link relative to the AER site
            url = SITE + href
        if "insitu-presentations" in url.lower() and url not in urls:
            urls.append(url)
    return urls


def extract_pages(pdf_bytes):
    """The text of each page, with copyright footer lines removed."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    return [_boilerplate.sub("", page.extract_text() or "").strip() for page in reader.pages]


def approval_holders(xlsx_bytes):
    """{approval number: (holder BA code, holder name, scheme name)} from AER's approval well list. Approval numbers
    carry a letter for each amendment ("11889C"): the number alone identifies the scheme."""
    df = pd.read_excel(io.BytesIO(xlsx_bytes), dtype=str, header=2)
    df.columns = [" ".join(str(c).split()) for c in df.columns]
    df["number"] = df["Approval No."].str.extract(r"^(\d+)")[0]
    df = df.dropna(subset=["number", "Current Approval Holder ID"])

    def most(values):
        """The most common value (None when every value is blank)."""
        if not values.notna().any():
            return None
        return values.dropna().mode().iat[0]

    out = df.groupby("number").agg(ba=("Current Approval Holder ID", most), name=("Current Approval Holder Name", most),
                                   scheme=("Scheme Name", most))
    return {n: (r.ba.strip().upper(), r["name"], r.scheme) for n, r in out.iterrows()}


def _cache_path(url):
    return os.path.join(CACHE_DIR, _file_name(url).replace(".pdf", ".json"))


class AerInsituSource(Source):
    key = SOURCE
    name = "AER in-situ performance presentations"
    description = """Annual performance presentations that thermal in-situ oil-sands operators (SAGD, cyclic steam) give
  to the AER, 2021 onwards, one deck per scheme per year. Searched by meaning: reports get a few passages per
  operator on technology, development plans, water, emissions and compliance (citation IDs INSITU-<approval>-<year>-p<page>).
  They are the operator's own statements, not figures Atlas computed. Only thermal oil-sands operators present."""
    chunk_size = 1200
    chunk_overlap = 100

    def __init__(self):
        self.presentations = []

    def fetch_documents(self):
        """Every presentation's pages as Documents: new PDFs are downloaded and their text cached, the rest come from
        the cache. Also reads which BA code holds each scheme."""
        page_html = fetch(PAGE_URL, timeout=120).decode("utf-8", "replace")
        urls = list_presentations(page_html)
        if not urls:
            raise ValueError("no presentation links found on the AER page (its layout may have changed)")
        holders = approval_holders(fetch(APPROVALS_URL, timeout=300))
        os.makedirs(CACHE_DIR, exist_ok=True)
        from ...core.progress import progress
        today, new, documents, self.presentations = date.today().isoformat(), 0, [], []
        with progress("AER in-situ presentations", total=len(urls)) as bar:
            for url in urls:
                bar.item(_file_name(url))
                new += self._read_deck(url, today, holders, documents)
                bar.advance()
        unlinked = sum(1 for p in self.presentations if not p["holder_ba"])
        print(f"  {len(urls)} presentations ({new} new), {len(documents):,} pages with text; "
              f"{len(urls) - unlinked} linked to an operator")
        return documents

    def _read_deck(self, url, today, holders, documents):
        """One presentation: its cached text (downloaded and cached first if it is new), its row in
        self.presentations and its pages in `documents`. Returns 1 if it was downloaded now, else 0."""
        path = _cache_path(url)
        new = 0
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                cached = json.load(f)
        else:
            cached = {"url": url, "retrieved_at": today, "pages": extract_pages(fetch(url, timeout=300))}
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                json.dump(cached, f)
            os.replace(path + ".tmp", path)
            new = 1
        year, approval, token = parse_name(url)
        ba, holder, scheme = holders.get(approval, (None, None, None))
        via = None  # where the holder came from
        if ba:
            via = "AER approval list"
        if not ba and token in FILE_NAME_HOLDERS:
            ba, via = FILE_NAME_HOLDERS[token], "file name"
        scheme = scheme or scheme_from_name(url, token)
        self.presentations.append({"file_name": _file_name(url), "url": url, "year": year, "approval": approval,
                                   "scheme": scheme, "holder_ba": ba, "holder_name": holder, "linked_by": via,
                                   "pages": len(cached["pages"]), "chars": sum(len(p) for p in cached["pages"]),
                                   "retrieved_at": cached["retrieved_at"]})
        title = f"AER in-situ performance presentation: {scheme} (approval {approval}), {year}"
        for number, text in enumerate(cached["pages"], start=1):
            if len(text) >= MIN_PAGE_CHARS:
                documents.append(Document(page_content=text, metadata={
                    "title": title, "url": url, "page": number, "retrieved_at": cached["retrieved_at"],
                    "approval": approval, "year": year, "scheme": scheme, "holder_ba": ba}))
        return new

    def split_documents(self, documents):
        """One chunk per slide; the few dense slides (tables) are split further. Each chunk keeps its page."""
        from langchain_text_splitters import RecursiveCharacterTextSplitter  # slow import (see documents/base.py)
        splitter = RecursiveCharacterTextSplitter(chunk_size=self.chunk_size, chunk_overlap=self.chunk_overlap)
        return splitter.split_documents(documents)

    def save_tables(self, chunks):
        """The presentations and the operator each one is linked to, with its `loads` record, in one transaction."""
        with get_engine().begin() as conn:
            conn.execute(delete(insitu_presentations))
            if self.presentations:
                conn.execute(insert(insitu_presentations), self.presentations)
            conn.execute(delete(loads).where(loads.c.source == SOURCE))
            conn.execute(insert(loads).values(source=SOURCE, unit="snapshot", rows=len(self.presentations),
                                              fingerprint=None, loaded_at=datetime.now().isoformat(timespec="seconds")))
