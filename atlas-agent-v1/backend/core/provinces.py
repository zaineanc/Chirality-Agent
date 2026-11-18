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


def province_name(code):
    """The province's name for a BA code."""
    return PROVINCES[code_province(code)]
