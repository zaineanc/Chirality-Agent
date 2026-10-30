from langchain_core.documents import Document


class Source:
    """A document source for the vector DB (register it in documents/registry.py).

    fetch_documents() must return LangChain Documents — usually one per PDF page or
    web page — with this metadata on each:
        title         human-readable document name, e.g. "Petrinex — Facility IDs"
        url           where the document came from (cited back to the user)
        page          1-based page number, or None
        columns       optional: column names, for tabular documents
        retrieved_at  date the document was downloaded (YYYY-MM-DD)
    Any other metadata (e.g. an operator's BA code) is kept with each chunk, so retrieval can filter on it.

    split_documents() turns those into chunks (same metadata). The default is v2's text
    splitter; tabular sources can override it (see pipeline/step1_sources/petrinex_reference.py). The update
    (pipeline/run_update.py) handles embedding and saving.
    """

    key = ""          # short id: used for DB file names and the vector DB file names
    embed = True      # False: the documents only feed database tables (save_tables) and aren't put in the vector DB
    name = ""         # display name
    description = ""  # told to the LLM so it knows what this source can and cannot answer
    chunk_size = 800
    chunk_overlap = 50

    def fetch_documents(self) -> list[Document]:
        raise NotImplementedError

    def split_documents(self, documents: list[Document]) -> list[Document]:
        # Imported here: the package's import loads sentence-transformers (~7 s), which only splitting needs
        from langchain_text_splitters import RecursiveCharacterTextSplitter
        splitter = RecursiveCharacterTextSplitter(chunk_size=self.chunk_size, chunk_overlap=self.chunk_overlap)
        return splitter.split_documents(documents)
