import os
import pandas as pd
from ..core.config import BUSINESS_CONTEXT_DIR

SUPPORTED_EXTENSIONS = (".md", ".txt", ".csv", ".xlsx")
MAX_CHARS = 40_000  # keeps the system prompt a reasonable size


def _read_file(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".md", ".txt"):
        with open(path, encoding="utf-8") as f:
            return f.read()
    if ext == ".csv":
        return pd.read_csv(path).to_csv(index=False)
    if ext == ".xlsx":
        sheets = pd.read_excel(path, sheet_name=None)
        return "\n".join(f"Sheet: {name}\n{df.to_csv(index=False)}" for name, df in sheets.items())


def load_business_context(folder=BUSINESS_CONTEXT_DIR, skip=()):
    """Concatenate every supported file in business_context/ into one block of text.
    Files starting with "_" or "." and README.md are skipped, as are the file names in `skip`.
    Read on every request, so edits take effect without restarting the server."""
    if not os.path.isdir(folder):
        return "(No business context provided.)"

    sections = []
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if (name.startswith(("_", ".")) or name.lower() == "readme.md" or name in skip
                or not name.lower().endswith(SUPPORTED_EXTENSIONS) or not os.path.isfile(path)):
            continue
        try:
            sections.append(f"#### {name}\n{_read_file(path).strip()}")
        except Exception as e:
            print(f"Could not read business context file {name}: {e}")

    context = "\n\n".join(sections)
    if len(context) > MAX_CHARS:
        print(f"Business context is {len(context)} characters; truncating to {MAX_CHARS}.")
        context = context[:MAX_CHARS] + "\n[...truncated]"

    return context or "(No business context provided.)"
