from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter


class Source:
    """A public data source. Subclass this (one file per source) to add a new scraper.

    fetch_documents() must return LangChain Documents — usually one per PDF page or
    web page — with this metadata on each:
        title         human-readable document name, e.g. "Petrinex — Facility IDs"
        url           where the document came from (cited back to the user)
        page          1-based page number, or None
        columns       optional: column names, for tabular documents
        retrieved_at  date the document was downloaded (YYYY-MM-DD)

    split_documents() turns those into chunks (same metadata). The default is v2's text
    splitter; tabular sources can override it (see petrinex.py). The ingestion pipeline
    handles embedding and saving.
    """

    key = ""          # short id: used for DB file names and citation IDs (e.g. PETRINEX-123)
    name = ""         # display name
    description = ""  # told to the LLM so it knows what this source can and cannot answer
    chunk_size = 800
    chunk_overlap = 50

    def fetch_documents(self) -> list[Document]:
        raise NotImplementedError

    def split_documents(self, documents: list[Document]) -> list[Document]:
        splitter = RecursiveCharacterTextSplitter(chunk_size=self.chunk_size, chunk_overlap=self.chunk_overlap)
        return splitter.split_documents(documents)
