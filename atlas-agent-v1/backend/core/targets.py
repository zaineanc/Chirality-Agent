import os
import re
import pandas as pd
from .config import BUSINESS_CONTEXT_DIR

# The target list (business_context/target_operators.csv or .xlsx) and how its names are searched. Kept out of
# backend/report so the gold tables and exports can read it without loading the embedding model.

TARGET_LIST_FILES = ("target_operators.csv", "target_operators.xlsx")
_legal_suffix = re.compile(r"\s+(INC|LTD|CORP|CORPORATION|LIMITED|ULC|LP)\.?$")


def load_target_operators():
    """Every row of the target list, in file order: [{"name", "ba_code", "notes"}]; [] without one. Other columns
    (e.g. an old `priority`) are ignored."""
    for file in TARGET_LIST_FILES:
        path = os.path.join(BUSINESS_CONTEXT_DIR, file)
        if os.path.isfile(path):
            if file.endswith(".csv"):
                df = pd.read_csv(path, dtype=str)
            else:
                df = pd.read_excel(path, dtype=str)
            break
    else:
        return []

    df = df.fillna("")
    return [{"name": row["operator_name"].strip(), "ba_code": row.get("ba_code", "").strip(),
             "notes": row.get("notes", "").strip()}
            for _, row in df.iterrows()]


def normalize(text):
    """Wrapped table rows joined onto one line, upper-cased (the same rule as the Petrinex reference lists)."""
    return " ".join(text.split()).upper()


def search_term(operator_name):
    """"Ovintiv Inc. (Canadian operations)" → "OVINTIV": Petrinex writes legal suffixes inconsistently."""
    name = normalize(re.sub(r"\(.*?\)", "", operator_name))
    return _legal_suffix.sub("", name).strip(" .,")
