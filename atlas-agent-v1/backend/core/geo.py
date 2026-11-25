import math
import re

# Locations for the map: survey location text and coordinates. No heavy imports.


def dms(value, west):
    """BCER's packed degrees-minutes-seconds as decimal degrees: latitude DDMMSSss (8 digits, "49085314" =
    49°08'53.14"), longitude DDDMMSSss (9 digits); `west` makes it negative. None when empty or not that shape."""
    digits = str(value or "").strip()
    expected_length = 8
    if west:
        expected_length = 9
    if not digits.isdigit() or len(digits) != expected_length:
        return None
    degrees, minutes, seconds = int(digits[:-6]), int(digits[-6:-4]), int(digits[-4:]) / 100
    result = degrees + minutes / 60 + seconds / 3600
    if west:
        return -result
    return result


# BC's NTS grid location "Q-UUU-B/MMM-L-SS" (quarter unit, unit, block / map series, letter, sheet), normalized; the
# unit may carry a letter (D-A087-D/094-A-13), the series a leading 0 or O
NTS = re.compile(r"([A-D])-[A-Z]{0,2}(\d{2,3})-([A-L])/[0O]?(\d{2,3})-?([A-P])-?(\d{2})")
DLS = re.compile(r"(\d{1,2})-(\d{1,2})-(\d{2,3})-(\d{1,2})")  # LSD-section-township-range (W6 in BC)


def _from_east(index, per_row, alternate):
    """(row from the south, column from the east) of the index-th cell of a grid numbered from its south-east corner;
    `alternate` = rows run west, then east, then west again."""
    row, k = divmod(index, per_row)
    column = k
    if alternate and row % 2:
        column = per_row - 1 - k  # an odd row of an alternating grid runs the other way
    return row, column


UNIT_HEIGHT, UNIT_WIDTH = 0.5 / 60, 0.75 / 60  # a BC NTS grid unit: 30" of latitude by 45" of longitude


def _unit_corner(series, letter, sheet, block, unit):
    """(latitude of the south edge, degrees west of the east edge) of a BC NTS grid unit, or None when out of range."""
    if not (1 <= unit <= 100 and 1 <= sheet <= 16) or letter not in "ABCDEFGHIJKLMNOP" or block not in "ABCDEFGHIJKL":
        return None
    lat, west = 48 + 4 * (series % 10 - 2), 112 + 8 * (series // 10 - 8)
    for index, per_row, alternate, height, width in (("ABCDEFGHIJKLMNOP".index(letter), 4, True, 1, 2),
                                                     (sheet - 1, 4, True, 0.25, 0.5),
                                                     ("ABCDEFGHIJKL".index(block), 4, True, 5 / 60, 7.5 / 60),
                                                     (unit - 1, 10, False, UNIT_HEIGHT, UNIT_WIDTH)):
        row, column = _from_east(index, per_row, alternate)
        lat, west = lat + row * height, west + column * width
    return lat, west


def nts_point(location):
    """(latitude, longitude) of the centre of a normalized BC NTS location's quarter unit, or None. Map areas (1° x 2°),
    sheets (15' x 30') and blocks (5' x 7.5') are numbered from the south-east corner with alternating rows; units
    (30" x 45") from the south-east with every row running west; quarter units A south-east, B south-west, C north-west,
    D north-east. Checked against 26,379 BCER wells with surveyed coordinates (2026-10-20): median 0.17 km, 99% within
    0.35 km."""
    if not isinstance(location, str):
        return None
    m = NTS.fullmatch(location)
    if not m:
        return None
    quarter, unit, block, series, letter, sheet = m.groups()
    corner = _unit_corner(int(series), letter, int(sheet), block, int(unit))
    if not corner:
        return None
    lat, west = corner
    north, westward = {"A": (0, 0), "B": (0, 1), "C": (1, 1), "D": (1, 0)}[quarter]
    return lat + (north + 0.5) * 0.25 / 60, -(west + (westward + 0.5) * 0.375 / 60)


def dls_parts(location):
    """(lsd, section, township, range) of a normalized DLS location as numbers, or None."""
    if not isinstance(location, str):
        return None
    m = DLS.fullmatch(location)
    if not m:
        return None
    return tuple(int(x) for x in m.groups())


def area_key(location):
    """The grid cell around a normalized location, for "the wells near this facility": an NTS block ("H/094-B-16", 5' x
    7.5') or a DLS section ("12-84-14"); None for anything else."""
    if isinstance(location, str):
        m = NTS.fullmatch(location)
        if m:
            _, _, block, series, letter, sheet = m.groups()
            return f"{block}/{int(series):03d}-{letter}-{sheet}"
    p = dls_parts(location)
    if not p:
        return None
    return f"{p[1]}-{p[2]}-{p[3]}"


def normalize_location(text):
    """A survey location as one comparable string: upper case, no whitespace, no leading NTS / DLS
    ("NTS B- 038-J/094-H-02" -> "B-038-J/094-H-02", "DLS  16-12-084-14" -> "16-12-084-14")."""
    if not isinstance(text, str):
        return ""
    s = re.sub(r"\s+", "", text).upper()
    return re.sub(r"^(NTS|DLS)", "", s)


# BC Albers (EPSG:3005, NAD83): the projection BC's land files come in, in metres. Its inverse (Snyder, "Map Projections:
# A Working Manual", 1987, Albers equal-area conic on the ellipsoid, eqs. 14-15 to 14-21 and 3-16) turns its x, y back into
# longitude and latitude. NAD83 and WGS84 differ by about a metre here, which a map doesn't show.
GRS80_A = 6378137.0
GRS80_F = 1 / 298.257222101
BC_ALBERS = {"lat0": 45.0, "lon0": -126.0, "lat1": 50.0, "lat2": 58.5, "x0": 1_000_000.0, "y0": 0.0}
_E2 = 2 * GRS80_F - GRS80_F ** 2
_E = math.sqrt(_E2)


def _albers_q(phi):
    s = math.sin(phi)
    return (1 - _E2) * (s / (1 - _E2 * s * s) - (1 / (2 * _E)) * math.log((1 - _E * s) / (1 + _E * s)))


def _albers_m(phi):
    s = math.sin(phi)
    return math.cos(phi) / math.sqrt(1 - _E2 * s * s)


def _albers_constants(p=BC_ALBERS):
    phi0, phi1, phi2 = (math.radians(p[k]) for k in ("lat0", "lat1", "lat2"))
    m1, m2 = _albers_m(phi1), _albers_m(phi2)
    q0, q1, q2 = _albers_q(phi0), _albers_q(phi1), _albers_q(phi2)
    n = (m1 * m1 - m2 * m2) / (q2 - q1)
    c = m1 * m1 + n * q1
    rho0 = GRS80_A * math.sqrt(c - n * q0) / n
    return n, c, rho0


_BC_N, _BC_C, _BC_RHO0 = _albers_constants()


def bc_albers_to_lonlat(x, y):
    """(lon, lat) in degrees of a BC Albers point (metres)."""
    p = BC_ALBERS
    dx, dy = x - p["x0"], _BC_RHO0 - (y - p["y0"])
    rho = math.hypot(dx, dy)
    theta = math.atan2(dx, dy)
    q = (_BC_C - (rho * _BC_N / GRS80_A) ** 2) / _BC_N
    phi = math.asin(max(-1.0, min(1.0, q / 2)))
    for _ in range(8):  # converges to well under a millimetre in two or three steps
        s = math.sin(phi)
        step = ((1 - _E2 * s * s) ** 2 / (2 * math.cos(phi))) * (
            q / (1 - _E2) - s / (1 - _E2 * s * s) + (1 / (2 * _E)) * math.log((1 - _E * s) / (1 + _E * s)))
        phi += step
        if abs(step) < 1e-12:
            break
    return p["lon0"] + math.degrees(theta / _BC_N), math.degrees(phi)
