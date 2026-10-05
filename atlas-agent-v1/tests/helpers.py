"""Shared made-up test data and small helpers, imported by the test files."""
import os
import hashlib


PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # atlas-agent-v1/


def _tree_fingerprint(*folders):
    """Hash of every file under the folders, to prove the tests changed nothing. The run lock (data/atlas.lock and
    its .json) is runtime state, not data, and is locked while an action runs, so it is left out."""
    digest = {}
    for folder in folders:
        for root, _, files in os.walk(folder):
            for name in files:
                if name.startswith("atlas.lock"):
                    continue
                path = os.path.join(root, name)
                with open(path, "rb") as f:
                    digest[os.path.relpath(path, PROJECT)] = hashlib.sha256(f.read()).hexdigest()
    return digest


def pd_isna(value):
    import pandas as pd
    return pd.isna(value)


def _review(path, rows):
    import csv
    from backend.pipeline.company_ids import REVIEW_COLUMNS
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=REVIEW_COLUMNS)
        writer.writeheader()
        writer.writerows([dict(dict.fromkeys(REVIEW_COLUMNS, ""), **r) for r in rows])
    return str(path)


def _petrinex_zip(csv_text):
    """A Petrinex-style download: a zip holding a zipped CSV."""
    import zipfile
    inner = io_bytes()
    with zipfile.ZipFile(inner, "w") as z:
        z.writestr("Facility Operator History-AB.CSV", csv_text)
    outer = io_bytes()
    with zipfile.ZipFile(outer, "w") as z:
        z.writestr("Facility Operator History-AB.csv.zip", inner.getvalue())
    return outer.getvalue()


def io_bytes():
    import io
    return io.BytesIO()
