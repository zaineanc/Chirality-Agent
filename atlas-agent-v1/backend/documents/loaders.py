def load_pdf(url_or_path):
    """Load a PDF (URL or local path) into one Document per page — same method as v2."""
    # Imported here: langchain_community's loaders import langchain_text_splitters, which loads sentence-transformers
    # and transformers (~7 s); only parsing the Petrinex PDFs (an update) needs it
    from langchain_community.document_loaders import PyPDFLoader
    return PyPDFLoader(url_or_path).load()
