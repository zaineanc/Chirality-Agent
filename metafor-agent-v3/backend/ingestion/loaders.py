from langchain_community.document_loaders import PyPDFLoader


def load_pdf(url_or_path):
    """Load a PDF (URL or local path) into one Document per page — same method as v2."""
    return PyPDFLoader(url_or_path).load()
