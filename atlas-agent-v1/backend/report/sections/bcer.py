# The report's British Columbia-only evidence (BC Energy Regulator files Alberta's data has no match for): production by
# formation and injection/disposal with their schemes. Cited [BCER-n], the same source the volume section adds for a
# group with a BC code. Also completions: wells fractured per year.
import pandas as pd
from sqlalchemy import func, select
from ...db import bc_codes, bc_completions, bc_facilities, bc_well_injection, bc_well_production, get_engine
from ...core.metrics import BC_NOT_BUILT, BC_WATER_TYPES
from ...core.provinces import code_province
from .common import BBL_PER_M3, BOE_PER_10E3M3_GAS, _fmt, _month_offset_str, _silver_loaded, _span
from .petrinex import BCER_PRODUCTION_SOURCE, BCER_SITE

FORMATIONS = 5  # formations listed, by share of boe


def _names(conn, table_id):
    """A bc_codes list as {code: description}."""
    rows = conn.execute(select(bc_codes.c.code, bc_codes.c.description).where(bc_codes.c.table_id == table_id))
    return dict(rows.all())


def _facility_line(conn, codes, source_id):
    """The group's BC facilities (cancelled permits left out) by status, active ones by type, and water handling."""
    f = bc_facilities.c
    df = pd.read_sql(select(f.facility_type, f.status).where(f.operator_ba.in_(codes)), conn)
    if df.empty:
        return ""
    cancelled = int((df.status == BC_NOT_BUILT).sum())
    built = df[df.status != BC_NOT_BUILT].fillna("unknown")
    if built.empty:
        return ""

    def counts(series):  # largest first, ties A–Z
        return ", ".join(f"{k} {v:,}" for k, v in sorted(series.value_counts().items(), key=lambda kv: (-kv[1], kv[0]))) or "none"

    active = built[built.status == "Active"]
    water = built[built.facility_type.isin(BC_WATER_TYPES)]
    return (f"British Columbia facilities [{source_id}] (BCER facility list, {cancelled:,} cancelled permits left out): "
            f"{len(built):,} facilities; by status: {counts(built.status)}; active by type: {counts(active.facility_type)}; "
            f"water handling (disposal stations, water hubs) by status: {counts(water.status)}.")


def _formation_name(names, code):
    """A formation's name from BCER's code list, in title case; the code itself when the list lacks it."""
    if code in names:
        return names[code].title()
    return code


def _formation_line(conn, codes, since, window, source_id):
    p = bc_well_production.c
    df = pd.read_sql(select(p.formation_code, p.gas_e3m3, p.oil_m3, p.cond_m3)
                     .where(p.operator_ba.in_(codes) & (p.month > since)), conn)
    if df.empty:
        return ""
    df["boe"] = (df.oil_m3.fillna(0) + df.cond_m3.fillna(0)) * BBL_PER_M3 + df.gas_e3m3.fillna(0) * BOE_PER_10E3M3_GAS
    by_formation = df.groupby(df.formation_code.fillna("unknown")).boe.sum().sort_values(ascending=False)
    if not by_formation.sum():
        return ""
    names = _names(conn, "FORT")
    shares = ", ".join(f"{_formation_name(names, f)} {b / by_formation.sum():.1%}"
                       for f, b in by_formation.head(FORMATIONS).items())
    return (f"British Columbia production by formation [{source_id}], last 12 months ({_span(window)}), share of boe: "
            f"{shares}.")


def _injection_line(conn, codes, since, latest, source_id):
    i = bc_well_injection.c
    df = pd.read_sql(select(i.wa_num, i.kind, i.volume, i.project_type).where(i.operator_ba.in_(codes) & (i.month > since) & (i.month <= latest)), conn)
    if df.empty:
        return ""
    schemes = _names(conn, "PROJ")
    parts = []
    for kind, label, unit in (("water_injection", "water injected", "m³"), ("water_disposal", "water disposed", "m³"),
                              ("gas_injection", "gas injected", "10³m³"), ("gas_disposal", "gas disposed", "10³m³")):
        rows = df[df.kind == kind]
        if rows.volume.sum():
            detail = f"{rows.wa_num.nunique():,} wells"
            by_scheme = rows.dropna(subset=["project_type"]).groupby("project_type").wa_num.nunique()
            if len(by_scheme) and kind.startswith("water"):
                detail += "; schemes: " + ", ".join(f"{schemes.get(t, t).lower()} {n:,} wells" for t, n in by_scheme.items())
            part = f"{label} {_fmt(rows.volume.sum())} {unit}"
            if kind.startswith("water"):  # well and scheme counts for water only
                part += f" ({detail})"
            parts.append(part)
    if not parts:
        return ""
    return f"British Columbia injection and disposal [{source_id}], last 12 months: " + ", ".join(parts) + "."


def _completion_line(conn, codes, since, latest, today, source_id):
    c = bc_completions.c
    fracs = pd.read_sql(select(c.wa_num, c.date, c.formation_code)
                        .where(c.operator_ba.in_(codes) & (c.activity == "FRAC")), conn)
    if fracs.empty:
        return ""
    years = [str(y) for y in range(today.year - 3, today.year + 1)]
    wells = fracs.groupby(fracs.date.str[:4]).wa_num.nunique()
    recent = fracs[(fracs.date.str[:7] > since) & (fracs.date.str[:7] <= latest)]  # the weekly file runs ahead
    names = _names(conn, "FORT")
    by_formation = recent.formation_code.fillna("unknown").value_counts().head(FORMATIONS)
    formations = ", ".join(f"{_formation_name(names, f)} {n:,}" for f, n in by_formation.items())
    formations_part = ""
    if formations:
        formations_part = f", by formation: {formations}"
    return (f"British Columbia completions [{source_id}] (completion and workover records): wells fractured "
            + ", ".join(f"{y} {int(wells.get(y, 0)):,}" for y in years) + f" ({today.year} to date); fracture operations "
            f"in the last 12 months {len(recent):,}" + formations_part + ".")


def bc_evidence(ba_codes, number, today):
    """BC lines for a group with BC codes and BC data: production by formation and injection/disposal, over the 12
    calendar months ending at the latest BC production month, and wells fractured per calendar year up to `today`.
    ("", {}) otherwise."""
    codes = sorted(c for c in ba_codes if code_province(c) == "BC")
    loaded = _silver_loaded("bcer")
    if not codes or not loaded:
        return "", {}
    source_id = f"BCER-{number}"
    with get_engine().connect() as conn:
        latest = conn.execute(select(func.max(bc_well_production.c.month))).scalar()
        if not latest:
            return "", {}
        since = _month_offset_str(latest, 12)
        months = [m for (m,) in conn.execute(select(bc_well_production.c.month).distinct()
                                              .where(bc_well_production.c.month > since).order_by(bc_well_production.c.month))]
        facilities = _facility_line(conn, codes, source_id)
        lines = [line for line in (facilities, _formation_line(conn, codes, since, months, source_id),
                                   _injection_line(conn, codes, since, latest, source_id),
                                   _completion_line(conn, codes, since, latest, today, source_id)) if line]
    if not lines:
        return "", {}
    source = BCER_PRODUCTION_SOURCE
    if facilities:
        source += ", facility list (facindex)"
    return "\n".join(lines), {source_id: {"source": source, "url": BCER_SITE, "retrieved_at": loaded["loaded_at"][:10]}}
