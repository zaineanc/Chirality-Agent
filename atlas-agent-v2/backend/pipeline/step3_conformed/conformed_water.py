# The conformed frac_water table (design docs/superpowers/specs/2026-12-29-water-design.md): every province's frac water
# by source in one vocabulary of kinds, so the Water page, the exports and later analysis never branch by province.
# Alberta: one row per water source filed with a job (aer_frac_water_sources), with the straight-line haul from the
# filed source point to the well. BC: per well and completion date, the saline and the fresh water pumped
# (bc_frac_treatments: the filed m³ split where given, 2024 on; else each stage's base fluid, so a stage of propane or
# oil isn't water). Saskatchewan files no frac water publicly. The source tables keep every row as filed.
import numpy as np
import pandas as pd
from sqlalchemy import select

from ...core.provinces import licence_key
from ...db import aer_frac_water_sources, bc_frac_treatments, bc_well_metrics, frac_water

FAR_KM = 300  # a source point farther than this from its well is a misplaced coordinate, not a haul
EARTH_KM = 6371.0

# (words in the filed source type, kind): the first match wins, so the specific ones come first
KINDS = [
    ("recycled", "reused"), ("produced water", "reused"), ("waste water - oilfield", "reused"),
    ("waste water", "wastewater"),
    ("municipal", "municipal"),
    ("central water", "central"),
    ("non-saline", "fresh_ground"), ("nonsaline", "fresh_ground"),
    ("saline", "saline"),
    ("surface water", "fresh_surface"),
    ("fresh", "fresh"),
]


NONE = pd.DataFrame(columns=[c.name for c in frac_water.columns])  # a province with nothing filed


def kind_of(source_type):
    """The kind of a filed water source or base fluid (see KINDS), None when it isn't water (propane, oil, acid)."""
    if not isinstance(source_type, str):
        return None
    text = source_type.lower()
    if text.startswith("surface water"):  # "Surface Water - Runoff - Alternative nonsaline" is still surface water
        return "fresh_surface"
    for words, kind in KINDS:
        if words in text:
            return kind
    if "water" in text:
        return "other"
    return None


def haul_km(src_lat, src_lon, well_lat, well_lon):
    """Straight-line km from each source point to its well (pandas Series); blank without both points or over FAR_KM."""
    lat1, lon1, lat2, lon2 = (np.radians(pd.to_numeric(s, errors="coerce").to_numpy(dtype=float))
                              for s in (src_lat, src_lon, well_lat, well_lon))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    km = pd.Series(2 * EARTH_KM * np.arcsin(np.sqrt(a)), index=src_lat.index).round(1)
    return km.where(km <= FAR_KM)


def ab_rows(conn, wells):
    """Alberta's filed water sources; `wells` = the conformed well locations (province, licence_number, lat, lon)."""
    s = aer_frac_water_sources.c
    df = pd.read_sql(select(s.uwi, s.seq, s.licence, s.submitter_licencee_ba_id, s.submission_date_time,
                            s.water_source_type, s.water_source_latitude, s.water_source_longitude,
                            s.water_source_supplier, s.water_diversion_authorization_id,
                            s.water_diversion_authorization_type, s.total_water_volume), conn)
    if df.empty:
        return NONE.copy()
    licence = licence_key(df.licence, "AB")
    ab = wells[wells.province == "AB"]
    places = pd.DataFrame({"licence": licence_key(ab.licence_number, "AB"), "lat": ab.latitude.values,
                           "lon": ab.longitude.values}).drop_duplicates("licence").set_index("licence")
    well_lat = licence.map(places.lat)
    well_lon = licence.map(places.lon)
    return pd.DataFrame({
        "province": "AB", "source_id": df.uwi + "|" + df.seq.astype(str), "licence": licence, "uwi": df.uwi,
        "date": df.submission_date_time, "operator_ba": df.submitter_licencee_ba_id,
        "kind": df.water_source_type.map(kind_of).fillna("other"), "source_type": df.water_source_type,
        "water_m3": df.total_water_volume, "latitude": df.water_source_latitude,
        "longitude": df.water_source_longitude,
        "haul_km": haul_km(df.water_source_latitude, df.water_source_longitude, well_lat, well_lon),
        "supplier": df.water_source_supplier, "permit_id": df.water_diversion_authorization_id,
        "permit_type": df.water_diversion_authorization_type})


def bc_rows(conn):
    """BC's saline and fresh frac water per well and completion date. A stage with the m³ split filed counts as filed;
    any other stage counts whole under its base fluid's kind (only saline and fresh: other base fluids aren't water)."""
    t = bc_frac_treatments.c
    df = pd.read_sql(select(t.wa_num, t.compltn_date, t.base_fluid, t.saline_fluid_pumped_m3,
                            t.nonsaline_fluid_pumped_m3, t.total_fluid_pumped_m3), conn)
    operators = pd.read_sql(select(bc_well_metrics.c.wa_num, bc_well_metrics.c.operator_ba), conn)
    saline = df.saline_fluid_pumped_m3.fillna(0)
    fresh = df.nonsaline_fluid_pumped_m3.fillna(0)
    split = (saline + fresh) > 0
    by_label = df.base_fluid.map(kind_of)
    whole = df.total_fluid_pumped_m3.fillna(0)
    parts = [
        pd.DataFrame({"wa_num": df.wa_num, "date": df.compltn_date, "kind": "saline", "how": "filed split",
                      "m3": saline})[split],
        pd.DataFrame({"wa_num": df.wa_num, "date": df.compltn_date, "kind": "fresh", "how": "filed split",
                      "m3": fresh})[split],
        pd.DataFrame({"wa_num": df.wa_num, "date": df.compltn_date, "kind": by_label, "how": "base fluid",
                      "m3": whole})[~split & by_label.isin(["saline", "fresh"])],
    ]
    rows = pd.concat(parts, ignore_index=True)
    rows = rows[rows.m3 > 0]
    if rows.empty:
        return NONE.copy()
    # one row per well, date and kind; its source_type says how it was known ("filed split", "base fluid" or both)
    grouped = rows.groupby(["wa_num", "date", "kind"], as_index=False).agg(
        water_m3=("m3", "sum"), source_type=("how", lambda v: " + ".join(sorted(set(v)))))
    licence = licence_key(grouped.wa_num, "BC")
    operator = licence.map(pd.Series(operators.operator_ba.values,
                                     index=licence_key(operators.wa_num, "BC")).groupby(level=0).first())
    return pd.DataFrame({
        "province": "BC", "source_id": grouped.wa_num + "|" + grouped.date.fillna("") + "|" + grouped.kind,
        "licence": licence, "uwi": None, "date": grouped.date, "operator_ba": operator, "kind": grouped.kind,
        "source_type": grouped.source_type, "water_m3": grouped.water_m3.round(1), "latitude": None,
        "longitude": None, "haul_km": None, "supplier": None, "permit_id": None, "permit_type": None})


def frac_water_rows(conn, wells):
    """Every province's rows of frac_water."""
    parts = [part for part in (ab_rows(conn, wells), bc_rows(conn)) if len(part)]
    if not parts:
        return NONE.copy()
    return pd.concat(parts, ignore_index=True)
