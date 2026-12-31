"""Hydraulic fracturing disclosures (backend/pipeline/step1_sources/frac_fluids.py): the AER's summary file and BCER's
FracFocus export, one row per well disclosure. Made-up rows in each regulator's own layout."""
import pandas as pd
import pytest
from backend.pipeline.step1_sources.frac_fluids import aer_tables, bcer_tables, purpose_of


def aer_disclosures(content):
    return aer_tables(content)[0]


def bcer_disclosures(content):
    return bcer_tables(content)[0]

AER_HEAD = "\n".join(["﻿AER||Hydraulic Fracturing Summary Chemical and Water Use Data||", "Disclaimer||", "a||", "b||",
                      "c||", "d||", "||"])
AER_COLUMNS = ("Well_Licence_Number|Last_Submission_Date|Licensee|field_centre|UWI|Well_Name|Number_Of_Stages|"
               "Bottom_Hole_Latitude|Bottom_Hole_Longitude|Production_Fluid_Type|Max_True_Vertical_Depth|Total_Water_Volume|"
               "Start_Date|End_Date|Component_Type|Component_Trade_Name|Component_Quantity_UOM|Total_Component_Volume_or_Weight|"
               "Component_Supplier_Name|Additive_Purpose|Ingredient_Name|CAS#_HMIRC#|Concentration_Component|Concentration_HFF")


def aer_row(licence, water, kind, trade, uom, amount, ingredient, start="2025-03-01 00:00:00.000", stages="40",
            purpose="NULL", cas="NULL", hff="50", submitted="2025-04-01", supplier="NULL"):
    return "|".join([licence, submitted, "Northwind AB", "Calgary", "00/01-01-060-20W5/0", "NW 1-1", stages, "54.1",
                     "-116.1", "GAS", "NULL", water, start, "2025-03-10 00:00:00.000", kind, trade, uom, amount, supplier,
                     purpose, ingredient, cas, "100", hff])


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


def bc_row(wa, date, purpose, name, share, water="10000", trade="Fresh Water", cas="", in_additive="100"):
    return ",".join([date, wa, "NIG CREEK", "NORTHWIND", "NW HZ", "57 01", "121 41", "200C", trade, "Operator", purpose,
                     cas, "", name, share, in_additive, water])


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


@pytest.mark.parametrize("filed, purpose", [
    ("Bactericide/Biocide", "Biocide"), ("Myacide GA 25", "Biocide"), ("Friction Reducer", "Friction reducer"),
    ("Non-Emulsifier / Surfactant", "Surfactant"), ("Demulsifier", "Demulsifier"), ("Gel Breaker", "Breaker"),
    ("Gelling Agent", "Gelling agent"), ("Energizing Fluid", "Energizer"), ("Propping Agent", "Proppant"),
    ("Carrier / Base Fluid", "Carrier"), ("Chelating Agent", "Iron control"), ("Corrosion Inhibitor", "Corrosion inhibitor"),
    ("Corrosion Inhibitor; Biocide; Surfactant", "Multiple"), ("Biocide; Bactericide", "Biocide"),
    ("Widget", "Other"), ("", None)])
def test_purpose_of_puts_filed_purposes_in_one_list(filed, purpose):
    """Both regulators' purposes in one list (BC's are free text); a filing naming several purposes for one ingredient
    is Multiple; one that names none is missing."""
    assert purpose_of(filed) == purpose


def test_aer_chemicals_one_row_per_ingredient_with_its_estimated_mass():
    """Every ingredient of the latest submission: carrier and proppant by component type, additives by purpose; a real
    CAS number kept, Trade Secret and HMIRC registry numbers shown as trade secrets, Not Available as none; mass =
    water m3 x its % of the fluid / water's % (the CAS 7732-18-5 rows), in kg."""
    rows = [AER_COLUMNS,
            aer_row("123", "20000.0", "Carrier Fluid", "NULL", "m3", "20000.0", "water", cas="7732-18-5", hff="80"),
            aer_row("123", "0.000", "Proppant", "Sand", "Metric Tonnes", "4000.0", "silica", cas="14808-60-7", hff="19.9"),
            aer_row("123", "0.000", "Additive", "BIO-1", "Litres", "50.0", "glutaraldehyde", purpose="Bactericide/Biocide",
                    cas="111-30-8", hff="0.01", supplier="Trican"),
            aer_row("123", "0.000", "Additive", "FR-1", "Litres", "800.0", "secret polymer", purpose="Friction Reducer",
                    cas="Trade Secret", hff="0.05"),
            aer_row("123", "0.000", "Additive", "FR-1", "Litres", "800.0", "registered", purpose="Friction Reducer",
                    cas="8300", hff="0.03"),
            aer_row("123", "0.000", "Additive", "FR-1", "Litres", "800.0", "other", purpose="Friction Reducer",
                    cas="Not Available", hff="0.01"),
            aer_row("123", "0.000", "Additive", "OLD", "Litres", "1.0", "stale", purpose="Surfactant", submitted="2025-03-15")]
    disclosures, chemicals = aer_tables((AER_HEAD + "\n" + "\n".join(rows) + "\n").encode("utf-8"))
    assert disclosures.iloc[0].water_m3 == 20000.0
    c = chemicals.set_index("ingredient")
    assert "stale" not in c.index, "an earlier submission of the same job is replaced by the latest"
    assert set(chemicals.province) == {"AB"} and set(chemicals.licence) == {"0000123"}
    assert set(chemicals.job_date) == {"2025-03-01"} and chemicals.seq.is_unique
    assert (c.loc["water", "purpose"], c.loc["silica", "purpose"]) == ("Carrier", "Proppant")
    bio = c.loc["glutaraldehyde"]
    assert (bio.purpose, bio.purpose_filed, bio.trade_name, bio.supplier, bio.cas) == (
        "Biocide", "Bactericide/Biocide", "BIO-1", "Trican", "111-30-8")
    assert bio.pct_fluid == 0.01 and bio.mass_kg == pytest.approx(20000 * 0.01 / 80 * 1000, abs=0.1)
    assert (c.loc["secret polymer", "cas"], c.loc["registered", "cas"]) == ("Trade secret", "Trade secret")
    assert pd.isna(c.loc["other", "cas"])


def test_bcer_chemicals_keep_every_ingredient_and_estimate_mass_only_with_enough_water():
    """BC: one row per ingredient, BC's free-text purpose sorted into the list (filed text kept), % in the additive
    kept, mass from the water rows' share; a job whose water rows are under 20 % of the fluid gets no mass."""
    rows = [BC_COLUMNS,
            bc_row("1234", "18-OCT-2026", "Carrier", "water", "79", cas="7732-18-5"),
            bc_row("1234", "18-OCT-2026", "Bactericide/Biocide", "glutaraldehyde", "0.02", trade="Aqucar GA50",
                   cas="111-30-8", in_additive="50"),
            bc_row("555", "01-JAN-2025", "Energizer", "nitrogen", "90", water="100", cas="7727-37-9"),
            bc_row("555", "01-JAN-2025", "Carrier", "water", "10", water="100", cas="7732-18-5"),
            bc_row("666", "01-FEB-2025", "Basefluid", "Fresh Water", "90", water="2000"),
            bc_row("666", "01-FEB-2025", "Spearhead", "hydrochloric acid", "0.5", water="2000", cas="7647-01-0")]
    disclosures, chemicals = bcer_tables(("\n".join(rows) + "\n").encode("cp1252"))
    assert len(disclosures) == 3
    c = chemicals.set_index("ingredient")
    bio = c.loc["glutaraldehyde"]
    assert (bio.province, bio.licence, bio.job_date, bio.purpose, bio.trade_name, bio.pct_additive) == (
        "BC", "01234", "2026-10-18", "Biocide", "Aqucar GA50", 50.0)
    assert bio.mass_kg == pytest.approx(10000 * 0.02 / 79 * 1000, abs=0.1)
    assert pd.isna(c.loc["nitrogen", "mass_kg"]), "water 10 % of the fluid: too little to scale from"
    acid = c.loc["hydrochloric acid"]
    assert acid.purpose == "Acid" and acid.mass_kg == pytest.approx(2000 * 0.5 / 90 * 1000, abs=0.1), \
        "a water row filed without a CAS number still counts as the job's water"


def test_an_additive_filed_at_an_implausible_share_gets_no_mass():
    """A product whose ingredients add up to more than 2 % of the fluid (acid: 25 %) was filed as its share of the
    product, not of the fluid: its share stays as filed, but it gets no mass estimate. A plausible one keeps its mass."""
    rows = [BC_COLUMNS,
            bc_row("1234", "18-OCT-2026", "Carrier", "water", "90", cas="7732-18-5"),
            bc_row("1234", "18-OCT-2026", "Corrosion Inhibitor", "methanol", "4.5", trade="CI-9", cas="67-56-1"),
            bc_row("1234", "18-OCT-2026", "Corrosion Inhibitor", "inert", "1.5", trade="CI-9"),
            bc_row("1234", "18-OCT-2026", "Acid", "hydrochloric acid", "12", trade="15% HCl", cas="7647-01-0"),
            bc_row("1234", "18-OCT-2026", "Bactericide/Biocide", "glutaraldehyde", "0.02", trade="BIO-1",
                   cas="111-30-8")]
    _, chemicals = bcer_tables(("\n".join(rows) + "\n").encode("cp1252"))
    c = chemicals.set_index("ingredient")
    assert c.loc["methanol", "pct_fluid"] == 4.5, "the share as filed"
    assert pd.isna(c.loc["methanol", "mass_kg"]) and pd.isna(c.loc["inert", "mass_kg"]), "CI-9 adds to 6 %"
    assert c.loc["hydrochloric acid", "mass_kg"] == pytest.approx(10000 * 12 / 90 * 1000, abs=1), "acid: up to 25 %"
    assert c.loc["glutaraldehyde", "mass_kg"] == pytest.approx(10000 * 0.02 / 90 * 1000, abs=0.1)


def test_the_cleanings_blanks_become_dead_letters_and_the_tables_stay_the_same():
    """With the update's source, a proppant unit slip (AB) and a proppant share out of range (BC) are kept as field
    letters; a BC job with no proppant isn't one; the tables are the same as without a source."""
    class Source:
        key = "aer_frac"
    source = Source()
    slip_rows = [AER_COLUMNS, aer_row("789", "100.0", "Proppant", "Sand", "Metric Tonnes", "90000.0", "silica", stages="10"),
                 aer_row("790", "100.0", "Proppant", "Sand", "Metric Tonnes", "900.0", "silica", stages="10")]
    content = (AER_HEAD + "\n" + "\n".join(slip_rows) + "\n").encode("utf-8")
    with_letters = aer_tables(content, source)[0]
    pd.testing.assert_frame_equal(with_letters, aer_tables(content)[0])
    slips = [l for l in source.dead if l["check_name"] == "proppant unit slip"]
    assert len(slips) == 1 and slips[0]["column_name"] == "proppant_t" and slips[0]["kind"] == "field"
    assert "789" in slips[0]["row_json"]
    bc = Source()
    bc.key = "bcer_frac"
    rows = [BC_COLUMNS, bc_row("888", "02-FEB-2025", "Carrier", "water", "100", water="3000"),
            bc_row("999", "02-FEB-2025", "Carrier", "water", "10", water="3000"),
            bc_row("999", "02-FEB-2025", "Proppant", "sand", "90", water="3000")]
    bcer_tables(("\n".join(rows) + "\n").encode("cp1252"), bc)
    shares = [l for l in bc.dead if l["check_name"] == "proppant share out of range"]
    assert len(shares) == 1 and "00999" in shares[0]["row_json"], "90% proppant is out of range; no proppant isn't"


def test_a_bc_job_filed_twice_keeps_one_copy_of_each_ingredient():
    """BCER's file has no filing id: a job filed twice on one date repeats every row. One copy is kept (the other
    reported as dead letters), so its shares and masses aren't doubled; a row a single filing repeats is kept."""
    one = [bc_row("1234", "18-OCT-2026", "Carrier", "water", "79", cas="7732-18-5"),
           bc_row("1234", "18-OCT-2026", "Biocide", "glutaraldehyde", "0.02", cas="111-30-8")]
    alone = [bc_row("777", "02-FEB-2025", "Carrier", "water", "80", water="500", cas="7732-18-5"),
             bc_row("777", "02-FEB-2025", "Surfactant", "methanol", "0.1", water="500", cas="67-56-1"),
             bc_row("777", "02-FEB-2025", "Surfactant", "methanol", "0.1", water="500", cas="67-56-1")]
    source = FracSourceStub()
    _, chemicals = bcer_tables(("\n".join([BC_COLUMNS] + one + one + alone) + "\n").encode("cp1252"), source)
    twice = chemicals[chemicals.licence == "01234"]
    assert sorted(twice.ingredient) == ["glutaraldehyde", "water"] and list(twice.seq) == [1, 2]
    assert len(chemicals[chemicals.licence == "00777"]) == 3, "not every row repeated: one filing, kept as filed"
    assert sum(1 for l in source.dead if l["check_name"] == "repeated_filing") == 2


class FracSourceStub:
    key = "bcer_frac"

    def __init__(self):
        self.dead = []
