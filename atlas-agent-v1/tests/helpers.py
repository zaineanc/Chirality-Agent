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
                if name.startswith("atlas.lock") or name.endswith(("-wal", "-shm")):  # SQLite's WAL files: runtime state
                    continue
                path = os.path.join(root, name)
                with open(path, "rb") as f:
                    digest[os.path.relpath(path, PROJECT)] = hashlib.sha256(f.read()).hexdigest()
    return digest


def put_rows(target, table, rows):
    """Store rows (a DataFrame or a list of dicts) of well_production or facility_volumes the way Atlas does
    (backend/db/volume_store.py: Parquet files or the database), one province × month at a time; other months and
    provinces stay. `target` = an engine, or a connection whose transaction the rows join."""
    import pandas as pd
    from sqlalchemy.engine import Connection
    from backend.db import volume_store as VS
    df = rows
    if not isinstance(rows, pd.DataFrame):
        df = pd.DataFrame(rows)
    month = VS.LAKE_TABLES[table.name]

    def put(conn):
        for (province, m), part in df.groupby(["province", month]):
            existing = VS.read(conn, table, filters={"province": province, month: m})
            VS.replace_month(conn, table, province, m, pd.concat([existing, part], ignore_index=True))
    if isinstance(target, Connection):
        put(target)
    else:
        with target.begin() as conn:
            put(conn)


def stored(engine, table, **filters):
    """The stored rows of well_production or facility_volumes (through the volume store), filtered by column=value."""
    from backend.db import volume_store as VS
    with engine.connect() as conn:
        return VS.read(conn, table, filters=filters)


def pd_isna(value):
    import pandas as pd
    return pd.isna(value)


def _review(path, rows):
    import csv
    from backend.pipeline.step2_companies.company_ids import REVIEW_COLUMNS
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


def _bcer_csv(title, header, rows):
    """A BCER member: a title line, the header and rows, as cp1252 bytes (the real files are not UTF-8)."""
    lines = []
    if title:
        lines.append(title)
    lines += [",".join(f'"{v}"' for v in row) for row in [header] + list(rows)]
    return ("\n".join(lines) + "\n").encode("cp1252")


def _at(row, index, default):
    """row[index], or `default` when the made-up row is shorter (trailing columns left out)."""
    if len(row) > index:
        return row[index]
    return default


def _padded_well(row):
    """A wells row as given when it has its UTM columns; a short one padded to 10 columns plus UTM zone "10"."""
    if len(row) > 10:
        return row
    return tuple(row) + ("",) * (10 - len(row)) + ("10",)


BCER_CLIENTS = [("00000", "No Operator or Non-Active Operator", "NO-OPERATOR", "199304"),
                ("00010", "Northwind Resources Ltd.", "NORTHWIND", "200101"),
                ("00011", "Prairie – Peace Energy Inc.", "", "")]  # the en dash is byte 0x96 in cp1252


BCER_RECEIPT_HEADER = ["Fac Id Code", "Gas Prod Vol", "Lease Fuel", "Flared Gas", "Vented Gas", "Metrng Diffrnc Water",
                       "Metrng Diffrnc Gas", "Oil Prod Vol", "Water Prod Vol", "Open Oil Invntry", "Close Oil Invntry",
                       "Open Water Invntry", "Close Water Invntry", "Tot Oil Recpts Vol", "Tot Oil Delvrs Vol",
                       "Tot Gas Recpts Vol", "Tot Gas Delvrs Vol", "Tot Water Recpts Vol", "Tot Water Delvrs Vol",
                       "Recpt Date", "Prod Period"]


def _bcer_drill_zip(clients=BCER_CLIENTS, clients_title='"CLIENTS FILE"', wells=(), w_status=(), drill_ev=(), compl_ev=(),
                    area=(), f_operator=(), facilities=(), f_receipt=(), wtr_inj=(), gas_inj=(), disposal=(), projects=(),
                    codes=(), compl_wo=(), form_top=(), casings=()):
    """BCER's drill_csv.zip with the members Atlas reads: real titles and headers, rows only where given.
    `f_receipt` = (facility code, period YYYYMM, flared, vented, lease fuel[, gas, oil, water produced]) rows (gas 100,
    oil and water 0 when left out); the other columns are made up.
    `wtr_inj` / `gas_inj` = (wa, event, period, area, formation, pool, volume, project); `disposal` = (wa, event, year, month,
    water m³, gas 10³m³); `projects` = (area, formation, pool, project, name, type); `codes` = (table, code, description);
    `compl_wo` = (wa, event, date YYYYMMDD, sub-activity, formation, workover key[, top m, base m, summary]);
    `drill_ev` = (uwi, wa, event, spud[, rig release, TD m, contractor, TD UTM north, TD UTM east, directional flag]);
    `wells` = (location, name, wa, lat, long, directional, operator, area[, surface UTM north, east, zone (10)]); `form_top` =
    (wa, drilling event, formation, measured top m, TVD top m); `casings` = (wa, event, type, size mm, grade, shoe m,
    liner top m, cement class, cement t, date YYYYMMDD). Short rows are padded with empty values."""
    pad = lambda rows, n: [tuple(r) + ("",) * (n - len(r)) for r in rows]
    import zipfile
    members = {
        "clients.csv": _bcer_csv(clients_title, ["Client Id", "Client Name", "Client Abbrev", "Client Eff Period"], clients),
        "wells.csv": _bcer_csv('"WELLS FILE"', ["Well Surf Loc", "Well Name", "WA Num", "Surf Nad83 Lat", "Surf Nad83 Long",
                                                "Directional Flag", "Oper Id", "Well Area Name", "Surf UTM83 Northng",
                                                "Surf UTM83 Eastng", "Surf UTM Zone Num"],
                               [_padded_well(r) for r in wells]),
        "w_status.csv": _bcer_csv('"W_STATUS FILE"', ["Wa Num", "Mode Code", "Fluid Type", "Ops Type", "Status Eff Date",
                                                      "Status Term Date"], w_status),
        "drill_ev.csv": _bcer_csv('"DRILL_EV FILE"', ["UWI", "WA NUM", "Drilling Event", "Spud Date", "Rig Rels Date",
                                                      "Td Depth (m)", "Contrctr", "Td utm83 northng (m)",
                                                      "Td utm83 eastng (m)", "Dirctnl flag"], pad(drill_ev, 10)),
        "form_top.csv": _bcer_csv('"FORM_TOP FILE"', ["UWI", "Wa_num", "Drillng_event_seq", "Oper_minstry_flag", "Formtn_code",
                                                      "Meas_formtn_top_depth", "Tvd_formtn_top_depth "],
                                  [("100", wa, ev, "O", form, md, tvd) for wa, ev, form, md, tvd in form_top]),
        "casings.csv": _bcer_csv('"CASINGS FILE"', ["Uwi", "Wa Num", "Drillng Event Seq", "Casing Shoe Depth (m)",
                                                    "Casing Grade Code", "Casing Size (mm)", "Cement Class Code",
                                                    "Casing Liner Top Depth (m)", "Casing Type", "Casing Joint Qty",
                                                    "Cement Vol (tonnes)", "Casing Weight (Kg/m)", "Casing Date"],
                                 [("100", wa, ev, shoe, grade, size, cls, top, kind, "10", tonnes, "22.5", day)
                                  for wa, ev, kind, size, grade, shoe, top, cls, tonnes, day in pad(casings, 10)]),
        "compl_ev.csv": _bcer_csv('"COMPL_EV FILE"', ["UWI", "Area_code", "Formtn_code", "Pool_seq", "Wa_num",
                                                      "Drillng_event_seq", "Compltn_event_seq"], compl_ev),
        "f_operator.csv": _bcer_csv('"F_OPERATOR FILE"', ["Fac Id Code", "Oper Id", "Fac Oper Eff Period",
                                                          "Fac Oper Term Period"], f_operator),
        "facilities.csv": _bcer_csv('"FACILITIES FILE"', ["Fac Id Code", "Fac Name", "Fac Class Code"], facilities),
        "area.csv": _bcer_csv('"AREA FILE"', ["Area Code", "Area Desc"], area),
        "f_receipt.csv": _bcer_csv('"F_RECEIPT FILE"', BCER_RECEIPT_HEADER,
                                   [(r[0], _at(r, 5, "100"), r[4], r[2], r[3], "0", "0",
                                     _at(r, 6, "0"), _at(r, 7, "0")) + ("0",) * 10
                                    + ("20220215", r[1]) for r in f_receipt]),
        "wtr_inj.csv": _bcer_csv('"WTR_INJ FILE"', ["Wa num", "Compltn event seq", "Serv period", "Uwi", "Area code",
                                                    "Formtn code", "Pool seq", "Water inj vol", "Water inj days",
                                                    "Wellhd Press (kPa)", "Water inj cum", "Project Code"],
                                 [(wa, ev, per, "100", area, form, pool, vol, "31", "0", "0", proj)
                                  for wa, ev, per, area, form, pool, vol, proj in wtr_inj]),
        "gas_inj.csv": _bcer_csv('"GAS_INJ FILE"', ["Wa num", "Compltn event seq", "Serv period", "Uwi", "Area code",
                                                    "Formtn code", "Pool seq", "Gas inj vol", "Gas inj days",
                                                    "Wellhd Press (kPa)", "Gas inj cum", "Project Code"],
                                 [(wa, ev, per, "100", area, form, pool, vol, "31", "0", "0", proj)
                                  for wa, ev, per, area, form, pool, vol, proj in gas_inj]),
        "water_gas_disposal.csv": _bcer_csv('"WATER_GAS_DISPOSAL FILE"', [
            "Wa Num", "CE", "Serv Year", "Serv Month", "Water Dispsl Vol (m3)", "Wellhd Press (kPa)", "Water Dispsl Hours",
            "Gas Dispsl Vol (e3m3)", "Gas Dispsl Hours", "Wellhd Temp"],
            [(wa, ev, year, month, water, "0", "", gas, "", "") for wa, ev, year, month, water, gas in disposal]),
        "projects.csv": _bcer_csv('"PROJECTS FILE"', ["Area Code", "Formtn Code", "Pool Seq", "Project Code", "Project Name",
                                                      "Project Type", "Proj Revns Num", "Proj Doa", "Proj Dga",
                                                      "Proj Eff Date", "Proj Apprvl Date", "Proj Term Date", "Proj Area",
                                                      "PE Num"],
                                  [row + ("", "", "", "20000101", "20000101", "", "", "") for row in projects]),
        "codes.csv": _bcer_csv('"CODES FILE"', ["Table ID", "Code", "Description"], codes),
        "compl_wo.csv": _bcer_csv('"COMPL_WO FILE"', [
            "UWI", "Area_code", "Formtn_code", "Pool_seq", "Wa_num", "Compltn_event_seq", "Compltn_date", "Compltn_sub_act",
            "Compltn_top_depth (m)", "Compltn_base_depth (m)", "Openhole_diam (mm)", "Compltn_type", "Stimltn_type",
            "Flowng_press (kPa)", "Flow_rate (e3m3/d)", "Flow_rate_date", "Flow_fluid_type", "Stimltn_vol (m3)",
            "Stimltn_press (kPa)", "Flow_summry", "Compltn_summry", "Project_code", "Compltn_workover_key"],
            [("100", "2000", r[4], "A", r[0], r[1], r[2], r[3], *(tuple(r[6:8]) + ("", ""))[:2]) + ("",) * 10
             + (_at(r, 8, ""), "", r[5]) for r in compl_wo]),
    }
    out = io_bytes()
    with zipfile.ZipFile(out, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
    return out.getvalue()


def _bcer_prod_zip(old=(), new=(), older=()):
    """BCER's prod_csv.zip with the three production members Atlas reads (real header with the stray space); `older` /
    `old` / `new` = rows (wa, event, period, gas, oil, water, cond, days) for the 2007-2015 / 2016-2024 / 2025-on members."""
    import zipfile
    from backend.pipeline.step1_sources.bcer import PROD_COLUMNS
    header = []
    for c in PROD_COLUMNS:
        if c == "Prod_days":
            c += " "  # the real files' header has a trailing space here
        header.append(c)
    out = io_bytes()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("zone_prd_2007_to_2015.csv", _bcer_csv('"ZONE_PRD_2007_TO_2015 FILE"', header, _prod_rows(older)))
        z.writestr("zone_prd_2016_to_2024.csv", _bcer_csv('"ZONE_PRD_2016_TO_2024 FILE"', header, _prod_rows(old)))
        z.writestr("zone_prd_2025_to_present.csv", _bcer_csv('"ZONE_PRD_2025_TO_present FILE"', header, _prod_rows(new)))
    return out.getvalue()


def _prod_rows(rows):
    """Production rows in the file's 17 columns (UWI/area/formation/pool and the cumulative columns made up)."""
    return [(wa, event, period, "100010101", "2000", "4535", "A", gas, oil, water, cond, days, "0", "0", "0", "0", "03")
            for wa, event, period, gas, oil, water, cond, days in rows]


def _bcer_facindex(rows=(), full=()):
    """BCER's facindex.csv: a "Print Date" line, the real header; `rows` = (code, name, type) of each facility, `full` =
    complete rows in the header's order."""
    header = ["Facility Code", "Facility Name", "Facility Type", "Operator Code", "Operator Name", "Location", "Class Code",
              "Compressor Power", "Date Status", "Operations Termination Date", "Operations Effective Date"]
    return _bcer_csv('"Print Date": 2026-OCT-18 02:10', header,
                     [(code, name, kind, "", "", "", "B", "0", "Active", "", "01-APR-89") for code, name, kind in rows]
                     + list(full))
