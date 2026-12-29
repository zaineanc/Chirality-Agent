"""The Playbook page: how far the loaded public data goes for each use case of the Montney playbook
(docs/projects/jip/README.md), for any formation and province, and the gaps the data itself shows.

coverage(formation, province) -> {formations, formation, province, cases, gaps}
  formations: [[code, name, wells]], BC target formations, most wells first (as Benchmarks lists them)
  cases: [{key, title, label, figures: [{key, label, value, sub}], view, planned}], one per use case with data:
    production (1), water (2), chemistry (3), change (4); `view` = {page, query} of the page that answers it today,
    `planned` = the view still to build (README: V1-V4)
  gaps: [{key, item, case, count, who}], only those with a count
Alberta wells carry no formation in Atlas, so Alberta figures cover every formation and the missing formation is a gap.
Every figure is a count of loaded rows (Observed)."""
import pandas as pd
from sqlalchemy import select

from ...db import bc_codes, bc_water_analyses, bc_well_metrics, frac_water
from . import map_data

DEFAULT_FORMATION = "5000"   # BC's Montney code: the first selection, nothing more


def coverage(formation=DEFAULT_FORMATION, province=None):
    with map_data.get_engine().connect() as conn:
        m = pd.read_sql(select(bc_well_metrics.c.wa_num, bc_well_metrics.c.target_formation, bc_well_metrics.c.frac_stages,
                               bc_well_metrics.c.treated_m, bc_well_metrics.c.gas_12), conn)
        names = dict(conn.execute(select(bc_codes.c.code, bc_codes.c.description)
                                  .where(bc_codes.c.table_id == "FORT")).all())
        counts = m.target_formation.dropna().value_counts()
        if formation not in counts.index and len(counts):
            formation = counts.index[0]
        wells = m[m.target_formation == formation]
        w = water_analyses(conn, formation)
        fw = pd.read_sql(select(frac_water.c.province, frac_water.c.licence, frac_water.c.kind), conn)
    formations = [[code, (names.get(code) or code).title(), int(n)] for code, n in counts.items()]
    show_bc = province != "AB"
    show_ab = province != "BC"
    bc_water = set(fw[fw.province == "BC"].licence) & set(wells.wa_num)
    ab = fw[fw.province == "AB"]
    sampled = set(w.wa_num)

    cases = []
    if show_bc and len(wells):
        cases.append(_case("production", "Production", [
            _figure("wells", "Wells", len(wells), "target formation"),
            _figure("stages", "Stages", int(wells.frac_stages.notna().sum()), "wells"),
            _figure("treated", "Treated m", int(wells.treated_m.notna().sum()), "wells"),
            _figure("first12", "12-mo", int(wells.gas_12.notna().sum()), "wells producing"),
            _figure("water", "Frac water", len(bc_water), "wells")],
            {"page": "benchmarks", "query": {"formation": formation}}, None))
    water = []
    if show_bc and len(bc_water):
        water.append(_figure("bc_wells", "BC wells", len(bc_water), "frac water, formation"))
    if show_ab and len(ab):
        water.append(_figure("ab_wells", "AB wells", int(ab.licence.nunique()), "frac water, any formation"))
        water.append(_figure("ab_reused", "AB reused", int(ab[ab.kind == "reused"].licence.nunique()), "wells"))
    if water:
        cases.append(_case("water", "Water", water, {"page": "water", "query": {}}, "Balance"))
    if show_bc and len(w):
        cases.append(_case("chemistry", "Chemistry", [
            _figure("samples", "Samples", len(w), "water analyses"),
            _figure("wells", "Wells", len(sampled), "sampled"),
            _figure("first", "First", w.year.min(), "sample year"),
            _figure("last", "Last", w.year.max(), "sample year"),
            _figure("barium", "Ba", int(w.ba.notna().sum()), "samples")], None, "Chemistry"))
        dates = w.dropna(subset=["sample_date"]).groupby("wa_num").sample_date.nunique()
        cases.append(_case("change", "Change", [
            _figure("twice", "2+ dates", int((dates >= 2).sum()), "wells"),
            _figure("thrice", "3+ dates", int((dates >= 3).sum()), "wells")], None, "Chemistry"))

    gaps = []
    if show_ab:
        gaps.append(_gap("ab_formation", "Formation (AB wells)", "1, 2", int(ab.licence.nunique()),
                         "AER ST37 terminating zone (not kept)"))
    if show_bc:
        gaps.append(_gap("bench", "Bench (Upper / Middle / Lower)", "1", len(wells), "Operators, a geologist"))
        gaps.append(_gap("treated", "Treated length", "1", int(wells.treated_m.isna().sum()), "BCER (not filed)"))
        gaps.append(_gap("first12", "12-mo production", "1", int(wells.gas_12.isna().sum()),
                         "Not yet 12 months, or not producing"))
        gaps.append(_gap("analyses", "Water analysis", "3, 4", len(set(wells.wa_num) - sampled),
                         "Operators, new sampling"))
    gaps = [g for g in gaps if g["count"] > 0]
    shown = province
    if province not in ("AB", "BC"):
        shown = None
    return {"formations": formations, "formation": formation, "province": shown, "cases": cases, "gaps": gaps}


def water_analyses(conn, formation):
    """A formation's BC water analyses: wa_num, sample_date, year, ba."""
    c = bc_water_analyses.c
    w = pd.read_sql(select(c.wa_num, c.sample_date, c.ba_contnt_mg_l.label("ba"))
                    .where(c.formtn_code == formation), conn)
    return w.assign(year=w.sample_date.str[:4])


def _case(key, title, figures, view, planned):
    return {"key": key, "title": title, "label": "Observed", "figures": figures, "view": view, "planned": planned}


def _figure(key, label, value, sub):
    return {"key": key, "label": label, "value": value, "sub": sub}


def _gap(key, item, case, count, who):
    return {"key": key, "item": item, "case": case, "count": count, "who": who}

