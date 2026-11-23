"""Hydraulic fracturing disclosures (backend/pipeline/step1_sources/frac_fluids.py): the AER's summary file and BCER's
FracFocus export, one row per well disclosure. Made-up rows in each regulator's own layout."""
import pandas as pd
import pytest
from backend.pipeline.step1_sources.frac_fluids import aer_disclosures, bcer_disclosures

AER_HEAD = "\n".join(["﻿AER||Hydraulic Fracturing Summary Chemical and Water Use Data||", "Disclaimer||", "a||", "b||",
                      "c||", "d||", "||"])
AER_COLUMNS = ("Well_Licence_Number|Last_Submission_Date|Licensee|field_centre|UWI|Well_Name|Number_Of_Stages|"
               "Bottom_Hole_Latitude|Bottom_Hole_Longitude|Production_Fluid_Type|Max_True_Vertical_Depth|Total_Water_Volume|"
               "Start_Date|End_Date|Component_Type|Component_Trade_Name|Component_Quantity_UOM|Total_Component_Volume_or_Weight|"
               "Component_Supplier_Name|Additive_Purpose|Ingredient_Name|CAS#_HMIRC#|Concentration_Component|Concentration_HFF")


def aer_row(licence, water, kind, trade, uom, amount, ingredient, start="2025-03-01 00:00:00.000", stages="40"):
    return "|".join([licence, "2025-04-01", "Northwind AB", "Calgary", "00/01-01-060-20W5/0", "NW 1-1", stages, "54.1",
                     "-116.1", "GAS", "NULL", water, start, "2025-03-10 00:00:00.000", kind, trade, uom, amount, "NULL",
                     "NULL", ingredient, "NULL", "100", "50"])


def test_aer_disclosure_sums_water_and_proppant_once_per_component():
    """Water = the carrier's water rows; proppant = the Proppant components in metric tonnes; a component's totals,
    repeated on each of its ingredient rows, count once; licences are padded to 7 digits; NULL is missing."""
    rows = [AER_COLUMNS,
            aer_row("123", "20000.0", "Carrier Fluid", "NULL", "m3", "20000.0", "water"),
            aer_row("123", "0.000", "Carrier Fluid", "NULL", "m3", "900.0", "N2"),
            aer_row("123", "0.000", "Proppant", "Sand 40/70", "Metric Tonnes", "3000.0", "silica crystalline"),
            aer_row("123", "0.000", "Proppant", "Resin sand", "Metric Tonnes", "500.0", "silica crystalline"),
            aer_row("123", "0.000", "Proppant", "Resin sand", "Metric Tonnes", "500.0", "phenolic resin"),
            aer_row("123", "0.000", "Additive", "FR-1", "Litres", "800.0", "distillates"),
            aer_row("456", "NULL", "Additive", "FR-1", "Litres", "10.0", "x", stages="NULL")]
    out = aer_disclosures((AER_HEAD + "\n" + "\n".join(rows) + "\n").encode("utf-8"))
    one = out[out.licence_number == "0000123"].iloc[0]
    assert (one.water_m3, one.proppant_t, one.stages, one.start_date, one.end_date) == (20000.0, 3500.0, 40,
                                                                                       "2025-03-01", "2025-03-10")
    other = out[out.licence_number == "0000456"].iloc[0]
    slip_rows = [AER_COLUMNS, aer_row("789", "100.0", "Proppant", "Sand", "Metric Tonnes", "90000.0", "silica", stages="10")]
    slip = aer_disclosures((AER_HEAD + "\n" + "\n".join(slip_rows) + "\n").encode("utf-8"))
    assert pd.isna(slip.iloc[0].proppant_t), "9,000 t a stage: a unit slip, dropped"
    assert pd.isna(other.water_m3) and pd.isna(other.proppant_t), "none reported: missing, not 0"


BC_COLUMNS = ("Fracture Date,WA Number,Well Area Name,Operator,Well Name,Latitude,Longitude,UWI,Trade Name,Supplier,Purpose,"
              "CAS Number,Ingredient Comments,Ingredient Name,Ingredient Concentration in HF Fluid % by Mass,"
              "Ingredient Percentage in Additive by % Mass,Total Water Volume (m^3)")


def bc_row(wa, date, purpose, name, share, water="10000", trade="Fresh Water"):
    return ",".join([date, wa, "NIG CREEK", "NORTHWIND", "NW HZ", "57 01", "121 41", "200C", trade, "Operator", purpose,
                     "", "", name, share, "100", water])


def test_bcer_disclosure_estimates_proppant_from_its_share_of_the_total():
    """Proppant t = water m3 x proppant % / (total % - proppant %), however the water is labelled (a carrier, a base
    fluid) and when a filing adds up to 200 %; no estimate when proppant is outside 0.1-60 % of the total; Windows-1252
    trade names read."""
    rows = [BC_COLUMNS,
            bc_row("1234", "18-OCT-2026", "Carrier", "water", "79"),
            bc_row("1234", "18-OCT-2026", "Proppant", "silica crystalline", "20", trade="Sand\xae 40/70"),
            bc_row("1234", "18-OCT-2026", "Friction Reducer", "distillates", "1"),
            bc_row("777", "01-JAN-2025", "Base Fluid", "fresh water", "160", water="5000"),
            bc_row("777", "01-JAN-2025", "Propping agent", "sand", "40", water="5000"),
            bc_row("888", "02-FEB-2025", "Carrier", "water", "100", water="3000")]
    out = bcer_disclosures(("\n".join(rows) + "\n").encode("cp1252")).set_index("wa_num")
    assert out.loc["01234", "frac_date"] == "2026-10-18"
    assert out.loc["01234", "proppant_t"] == pytest.approx(10000 * 20 / 80, abs=0.1)
    assert out.loc["00777", "total_pct"] == 200 and out.loc["00777", "proppant_t"] == pytest.approx(5000 * 40 / 160, abs=0.1)
    assert pd.isna(out.loc["00888", "proppant_t"]), "no proppant: no estimate"
