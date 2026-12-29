# The provinces Atlas covers, in one place: code -> name, in display order. A new province is one line here.
PROVINCES = {"AB": "Alberta", "SK": "Saskatchewan", "BC": "British Columbia"}


def code_province(code):
    """The province a BA code belongs to: "BC" if it starts with BC, "SK" for 5 digits, else "AB" (4 characters);
    the three never overlap."""
    if not isinstance(code, str):
        code = ""
    if code.startswith("BC"):
        return "BC"
    if len(code) == 5 and code.isdigit():
        return "SK"
    return "AB"


# A well licence's width by province (AB: the AER licence, 7 digits; SK 7; BC: the WA number, 5 digits)
WIDTH = {"AB": 7, "SK": 7, "BC": 5}


def licence_key(values, province):
    """Licences (a pandas Series) in one written form: all-digit ones without leading zeros padded to the province's
    width ("123" and "0000123" match); others (AB's "X0000095") as filed, trimmed. The join key across sources."""
    s = values.astype("string").str.strip()
    digits = s.str.fullmatch(r"\d+").fillna(False)
    padded = s.str.lstrip("0").str.zfill(WIDTH[province])
    return s.where(~digits, padded)
