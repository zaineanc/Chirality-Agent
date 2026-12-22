"""BCER well detail and AER frac water (backend/db/tables_well_detail.py, pipeline/step1_sources/bcer_well_detail.py,
aer_frac_water.py): the regulators' files kept as filed, one row per filed row. Made-up rows in each file's own layout."""
import backend.db as db
from backend.db.tables_well_detail import FILED, snake


def test_snake_names_bcer_headers():
    assert snake("COMPLTN TOP DEPTH (m)") == "compltn_top_depth_m"
    assert snake("Gas_rate (e3m3/d)") == "gas_rate_e3m3_d"
    assert snake("Salnty (mg/l)") == "salnty_mg_l"
    assert snake("Tvd_formtn_top_depth ") == "tvd_formtn_top_depth"


def test_every_filed_table_has_its_key_and_columns():
    for name, spec in FILED.items():
        table = getattr(db, name)
        key = [c.name for c in table.primary_key.columns]
        if name == "aer_frac_water_sources":
            assert key == ["uwi", "seq"]
        else:
            assert key == ["wa_num", "seq"]
        for header in spec["headers"]:
            if header in spec["skip"] or header in spec.get("as", {}):
                continue
            assert snake(header) in table.c, (name, header)


# ── BCER well detail source ────────────────────────────────────────────────────────────────────────────────────
import io
import pandas as pd
import zipfile
import pytest
from backend.pipeline.common.quality import QualityError
from backend.pipeline.step1_sources.bcer_well_detail import filed_rows, BCERWellDetailSource


def _csv(headers, rows, title=None):
    """A BCER CSV: quoted cells, a title line first in drill_csv.zip's members."""
    lines = []
    if title:
        lines.append(f'"{title}"')
    for row in [headers] + rows:
        lines.append(",".join(f'"{cell}"' for cell in row))
    return "\n".join(lines) + "\n"


def _zip(members):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name, content in members.items():
            z.writestr(name, content.encode("cp1252"))
    return buffer.getvalue()


def _row(name, values):
    """A row for table `name` with every header blank except `values` ({header: value})."""
    return [values.get(h, "") for h in FILED[name]["headers"]]


def _member(name, rows):
    spec = FILED[name]
    title = None
    if spec["zip"] == "drill_csv.zip":
        title = spec["member"].upper().replace(".CSV", " FILE")
    return _csv(spec["headers"], [_row(name, r) for r in rows], title)


def test_completion_events_keep_every_sub_activity():
    rows = [{"Wa_num": "8157", "Compltn_date": "19781209", "Compltn_sub_act": "ACID", "Stimltn_type": "ASQZ",
             "Stimltn_vol (m3)": "3.8", "Compltn_summry": "SWAB FLOW WELL"},
            {"Wa_num": "8157", "Compltn_date": "20190301", "Compltn_sub_act": "CSQ"},
            {"Wa_num": "8157", "Compltn_date": "20190302", "Compltn_sub_act": "BP"},
            {"Wa_num": "42708", "Compltn_date": "20200101", "Compltn_sub_act": "FRAC"}]
    content = _zip({"compl_wo.csv": _member("bc_completion_events", rows)})
    out = filed_rows(content, "bc_completion_events")
    assert list(out.compltn_sub_act) == ["ACID", "CSQ", "BP", "FRAC"]
    first = out.iloc[0]
    assert (first.wa_num, first.seq, first.compltn_date, first.stimltn_vol_m3) == ("08157", 1, "1978-12-09", 3.8)
    assert list(out.seq) == [1, 2, 3, 1], "seq counts each well's rows in file order"


def test_frac_treatments_read_acid_and_pressures():
    rows = [{"WA NUM": "01811", "COMPLTN DATE": "14-MAR-14", "FRAC STAGE NUM": "1", "ACID SPEARHEAD AMOUNT (m3)": "1",
             "ACID TYPE": "15% HCl", "INST SHUT IN PRESSURE (MPa)": "15", "WELL NAME": "STRATHCONA WEASEL",
             "PROPPANT TYPE1": "20/40 uncoated sand", "PROPPANT TYPE1 PUMPED (t)": "10"}]
    content = _zip({"hydraulic_fracture.csv": _member("bc_frac_treatments", rows)})
    one = filed_rows(content, "bc_frac_treatments").iloc[0]
    assert (one.compltn_date, one.acid_spearhead_amount_m3, one.acid_type, one.inst_shut_in_pressure_mpa) == \
        ("2014-03-14", 1.0, "15% HCl", 15.0)
    assert one.proppant_type1_pumped_t == 10.0 and "well_name" not in one.index


def test_a_row_without_a_well_is_a_dead_letter():
    source = BCERWellDetailSource()
    source.dead = []
    rows = [{"Wa Num": "", "Mode Code": "ABAN"}, {"Wa Num": "1", "Mode Code": "ACT", "Status Eff Date": "19481211"}]
    content = _zip({"w_status.csv": _member("bc_well_status_history", rows)})
    out = filed_rows(content, "bc_well_status_history", source)
    assert list(out.wa_num) == ["00001"] and out.iloc[0].status_eff_date == "1948-12-11"
    assert len(source.dead) == 1


def test_a_missing_member_fails_with_its_name():
    drill = {FILED[n]["member"]: _member(n, []) for n in FILED if FILED[n]["zip"] == "drill_csv.zip"}
    drill.pop("pay_zone.csv")
    frac = {FILED[n]["member"]: _member(n, []) for n in FILED if FILED[n]["zip"] == "hydraulic_fracture_csv.zip"}
    raw = {"drill_csv.zip": _zip(drill), "hydraulic_fracture_csv.zip": _zip(frac)}
    with pytest.raises(QualityError, match="pay_zone.csv"):
        BCERWellDetailSource().to_silver(raw)


# ── AER frac water sources ─────────────────────────────────────────────────────────────────────────────────────
from backend.pipeline.step1_sources.aer_frac_water import water_sources

WATER_HEAD = ["\ufeffAER||Hydraulic Fracturing Water Source Data|||,,,,,", "Disclaimer|||,,,,,", '"a|||",,,,,', '"b|||",,,,,',
              '"c|||",,,,,', "d|||,,,,,", "|||,,,,,"]


def _water_row(uwi, volume, supplier="NULL"):
    values = {"Submitter_Licencee_BA_Id": "0026", "Submission_Date_Time": "2013-02-27 10:32:08.653",
              "Submitted_UWI": uwi, "Water_Source_Type": "Surface Water - River", "Water_Source_Latitude": "54.51622",
              "Water_Source_Longitude": "-118.95697", "Water_Source_Supplier": supplier, "Total_Water_Volume": volume}
    return "|".join(values.get(h, "NULL") for h in FILED["aer_frac_water_sources"]["headers"]) + ",,,,,"


def test_water_sources_read_the_pipe_file_and_take_licences_by_uwi():
    lines = WATER_HEAD + ["|".join(FILED["aer_frac_water_sources"]["headers"]) + ",,,,,",
                          _water_row("00/04-12-062-07W6/0", "1500.5"),
                          _water_row("00/04-12-062-07W6/0", "20", supplier="Acme Water"),
                          _water_row("00/09-09-009-09W5/0", "7")]
    content = ("\n".join(lines) + "\n").encode("utf-8")
    licences = pd.DataFrame({"uwi": ["00/04-12-062-07W6/0"], "licence_number": ["0123456"]})
    out = water_sources(content, licences)
    first, second, other = out.iloc[0], out.iloc[1], out.iloc[2]
    assert (first.licence, first.seq, first.total_water_volume, first.submission_date_time) == \
        ("0123456", 1, 1500.5, "2013-02-27")
    assert pd.isna(first.water_source_supplier) and second.water_source_supplier == "Acme Water" and second.seq == 2
    assert pd.isna(other.licence), "a UWI with no AER frac disclosure: no licence, never guessed"
    assert first.water_source_latitude == 54.51622


def test_stage_labels_stay_as_filed():
    rows = [{"WA NUM": "01811", "FRAC STAGE NUM": "DFIT"}, {"WA NUM": "01811", "FRAC STAGE NUM": "7a"},
            {"WA NUM": "01811", "FRAC STAGE NUM": "3"}]
    content = _zip({"hydraulic_fracture.csv": _member("bc_frac_treatments", rows)})
    assert list(filed_rows(content, "bc_frac_treatments").frac_stage_num) == ["DFIT", "7a", "3"]
    perfs = _zip({"perf.csv": _member("bc_perforations", [{"WA NUM": "01811", "PERF STAGE NUM": "1Toe"}])})
    assert list(filed_rows(perfs, "bc_perforations").perf_stage_num) == ["1Toe"]


def test_impossible_years_are_not_dates_and_are_reported():
    source = BCERWellDetailSource()
    source.dead = []
    rows = [{"Wa_num": "8157", "Compltn_date": "02001129"}, {"Wa_num": "8157", "Compltn_date": "20190301"}]
    content = _zip({"compl_wo.csv": _member("bc_completion_events", rows)})
    out = filed_rows(content, "bc_completion_events", source)
    assert pd.isna(out.iloc[0].compltn_date) and out.iloc[1].compltn_date == "2019-03-01"
    assert len(source.dead) == 1


def test_two_digit_years_are_never_in_the_future():
    rows = [{"WA NUM": "01811", "COMPLTN DATE": "14-MAR-68"}]
    content = _zip({"perf.csv": _member("bc_perforations", rows)})
    assert filed_rows(content, "bc_perforations").iloc[0].compltn_date == "1968-03-14"
