import re

# Locations for the map: survey location text and coordinates. No heavy imports.


def dms(value, west):
    """BCER's packed degrees-minutes-seconds as decimal degrees: latitude DDMMSSss (8 digits, "49085314" =
    49°08'53.14"), longitude DDDMMSSss (9 digits); `west` makes it negative. None when empty or not that shape."""
    digits = str(value or "").strip()
    if not digits.isdigit() or len(digits) != (9 if west else 8):
        return None
    degrees, minutes, seconds = int(digits[:-6]), int(digits[-6:-4]), int(digits[-4:]) / 100
    result = degrees + minutes / 60 + seconds / 3600
    return -result if west else result


def normalize_location(text):
    """A survey location as one comparable string: upper case, no whitespace, no leading NTS / DLS
    ("NTS B- 038-J/094-H-02" -> "B-038-J/094-H-02", "DLS  16-12-084-14" -> "16-12-084-14")."""
    s = re.sub(r"\s+", "", str(text or "")).upper()
    return re.sub(r"^(NTS|DLS)", "", s)
