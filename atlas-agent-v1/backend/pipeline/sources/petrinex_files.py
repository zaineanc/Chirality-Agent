import io
import zipfile
from urllib.parse import quote
import pandas as pd

# Petrinex Alberta public-data downloads (petrinex.ca/public-data/apd/; each has a "Learning Aid" PDF with its layout).
# Every download is a zip holding a zipped UTF-8 CSV. The API sends no Last-Modified, so an unchanged file is only
# recognised by its fingerprint (bronze.save). Government of Alberta Crown copyright: non-commercial use with
# acknowledgement; commercial use needs consent first (petrinex.ca/terms).

API = "https://www.petrinex.gov.ab.ca/publicdata/API/Files/{province}/"
SITE = "https://www.petrinex.ca/public-data/apd/"
# Petrinex runs Saskatchewan's registry too: the same downloads, in the same layout, under SK
PROVINCES = ("AB", "SK")


def code_province(ba_code):
    """"SK" for a Saskatchewan BA code (5 digits), else "AB" (4 characters); the two never overlap."""
    return "SK" if ba_code and len(ba_code) == 5 and ba_code.isdigit() else "AB"


def infra_url(name, province="AB"):
    """The CSV download of an "Infra" file, e.g. "Facility Operator History", for "AB" or "SK"."""
    return f"{API.format(province=province)}Infra/{quote(name)}/CSV"


def read_zipped_csv(content, **kwargs):
    """The CSV inside a Petrinex download (unzipping as many layers as there are), as text columns."""
    data = content
    while data[:2] == b"PK":
        archive = zipfile.ZipFile(io.BytesIO(data))
        data = archive.read(archive.namelist()[0])
    return pd.read_csv(io.BytesIO(data), dtype=str, encoding="utf-8-sig", keep_default_na=False, na_values=[""],
                       low_memory=False, **kwargs)
