# Silver tables kept as the regulators file them (pipeline/step1_sources/bcer_well_detail.py and aer_frac_water.py):
# one row per filed row, every column the file has (names in snake case, units in the name), numbers as numbers, dates
# as YYYY-MM-DD, nothing worked out (min_rows: ~80 % of the 2026-11 files). Atlas links these on the well key and the team does its own analysis.
#   BCER drill_csv.zip (wells' tests, completion and workover events, status histories, pay zones, cores, plugs, fluid
#   analyses, logs) and hydraulic_fracture_csv.zip (each frac stage's treatment, perforations). Key: the WA number and
#   the row's order among the well's rows in the file (`seq`), since several files have no natural key.
#   AER WaterSourceData.csv: each frac job's water sources. Key: the UWI and the row's order among its rows.
import re
from sqlalchemy import Table, Column, String, Float, Integer, Text
from .metadata import metadata

WA = "wa_num"


def snake(header):
    """A filed header as a column name: lower case, the unit in brackets kept as a suffix ("Gas_rate (e3m3/d)" →
    "gas_rate_e3m3_d"), every other run of non-letters and non-digits one underscore."""
    name = re.sub(r"[^0-9a-z]+", "_", header.strip().lower())
    return name.strip("_")


# One entry per table: the file (member) it comes from, every header in the file's order, which headers hold numbers
# or dates, which are left out (the well's name: linked_wells has it) and which take a fixed name (`as`: the WA number
# header differs from file to file). Headers not listed under numbers or dates are kept as text.
FILED = {
    "bc_frac_treatments": {
        "zip": "hydraulic_fracture_csv.zip", "member": "hydraulic_fracture.csv",
        "headers": ["WA NUM", "DRILLNG EVENT", "COMPLTN EVENT", "UWI", "WELL NAME", "COMPLTN DATE", "FRAC START TIME",
                    "COMPLTN TOP DEPTH (m)", "COMPLTN BASE DEPTH (m)", "COMPLTN TYPE", "COMPLETION WORKOVER KEY",
                    "FRAC SUMMARY KEY", "FRAC STAGE NUM", "BASE FLUID", "VISCOSITY GEL TYPE", "ENERGIZER",
                    "ENERGIZER TYPE", "PLUG BACK TOTAL DEPTH (m)", "ACID SPEARHEAD AMOUNT (m3)", "ACID TYPE",
                    "BREAK DOWN PRESSURE (MPa)", "INST SHUT IN PRESSURE (MPa)", "MAX TREATING PRESSURE (MPa)",
                    "AVG TREATING PRESSURE (MPa)", "AVG RATE (m3/min)", "FRAC GRADIENT (KPa/m)",
                    "SALINE FLUID PUMPED (m3)", "NONSALINE FLUID PUMPED (m3)", "TOTAL FLUID PUMPED (m3)",
                    "TOTAL CO2 PUMPED (m3)", "TOTAL N2 PUMPED (scm)", "TOTAL CH4 PUMPED (e3m3)", "RADIOACTIVE FLAG",
                    "RADIOACTIVE TRACER TYPE", "CHEMICAL TRACER FLAG", "CHEMICAL TRACER TYPE",
                    "PROPPANT TYPE1", "PROPPANT TYPE1 PUMPED (t)", "PROPPANT TYPE1 PLACED (t)",
                    "PROPPANT TYPE2", "PROPPANT TYPE2 PUMPED (t)", "PROPPANT TYPE2 PLACED (t)",
                    "PROPPANT TYPE3", "PROPPANT TYPE3 PUMPED (t)", "PROPPANT TYPE3 PLACED (t)",
                    "PROPPANT TYPE4", "PROPPANT TYPE4 PUMPED (t)", "PROPPANT TYPE4 PLACED (t)"],
        "numbers": ["COMPLTN TOP DEPTH (m)", "COMPLTN BASE DEPTH (m)", "PLUG BACK TOTAL DEPTH (m)",
                    "ACID SPEARHEAD AMOUNT (m3)", "BREAK DOWN PRESSURE (MPa)", "INST SHUT IN PRESSURE (MPa)",
                    "MAX TREATING PRESSURE (MPa)", "AVG TREATING PRESSURE (MPa)", "AVG RATE (m3/min)",
                    "FRAC GRADIENT (KPa/m)", "SALINE FLUID PUMPED (m3)", "NONSALINE FLUID PUMPED (m3)",
                    "TOTAL FLUID PUMPED (m3)", "TOTAL CO2 PUMPED (m3)", "TOTAL N2 PUMPED (scm)",
                    "TOTAL CH4 PUMPED (e3m3)", "PROPPANT TYPE1 PUMPED (t)", "PROPPANT TYPE1 PLACED (t)",
                    "PROPPANT TYPE2 PUMPED (t)", "PROPPANT TYPE2 PLACED (t)", "PROPPANT TYPE3 PUMPED (t)",
                    "PROPPANT TYPE3 PLACED (t)", "PROPPANT TYPE4 PUMPED (t)", "PROPPANT TYPE4 PLACED (t)"],
        "dates": ["COMPLTN DATE"], "skip": ["WELL NAME"], "as": {"WA NUM": WA}, "min_rows": 140_000},
    "bc_perforations": {
        "zip": "hydraulic_fracture_csv.zip", "member": "perf.csv",
        "headers": ["WA NUM", "DRILLNG EVENT", "COMPLTN EVENT", "UWI", "WELL NAME", "COMPLTN DATE",
                    "COMPLTN TOP DEPTH (m)", "COMPLTN BASE DEPTH (m)", "COMPLTN TYPE", "COMPLETION WORKOVER KEY",
                    "FRAC SUMMARY KEY", "PERF STAGE NUM", "CHARGE TYPE", "CHARGE SIZE (g)", "SHOTS PER METER",
                    "DEGREE OF PHASING", "PERF COMMENTS"],
        "numbers": ["COMPLTN TOP DEPTH (m)", "COMPLTN BASE DEPTH (m)", "CHARGE SIZE (g)",
                    "SHOTS PER METER", "DEGREE OF PHASING"],
        "dates": ["COMPLTN DATE"], "skip": ["WELL NAME"], "as": {"WA NUM": WA}, "min_rows": 80_000},
    "bc_completion_events": {
        "zip": "drill_csv.zip", "member": "compl_wo.csv",
        "headers": ["UWI", "Area_code", "Formtn_code", "Pool_seq", "Wa_num", "Compltn_event_seq", "Compltn_date",
                    "Compltn_sub_act", "Compltn_top_depth (m)", "Compltn_base_depth (m)", "Openhole_diam (mm)",
                    "Compltn_type", "Stimltn_type", "Flowng_press (kPa)", "Flow_rate (e3m3/d)", "Flow_rate_date",
                    "Flow_fluid_type", "Stimltn_vol (m3)", "Stimltn_press (kPa)", "Flow_summry", "Compltn_summry",
                    "Project_code", "Compltn_workover_key"],
        "numbers": ["Compltn_top_depth (m)", "Compltn_base_depth (m)", "Openhole_diam (mm)", "Flowng_press (kPa)",
                    "Flow_rate (e3m3/d)", "Stimltn_vol (m3)", "Stimltn_press (kPa)"],
        "dates": ["Compltn_date", "Flow_rate_date"], "skip": [], "as": {"Wa_num": WA}, "min_rows": 330_000},
    "bc_well_status_history": {
        "zip": "drill_csv.zip", "member": "w_status.csv",
        "headers": ["Wa Num", "Mode Code", "Fluid Type", "Ops Type", "Status Eff Date", "Status Term Date"],
        "numbers": [], "dates": ["Status Eff Date", "Status Term Date"], "skip": [], "as": {"Wa Num": WA},
        "min_rows": 150_000},
    "bc_zone_status_history": {
        "zip": "drill_csv.zip", "member": "c_status.csv",
        "headers": ["UWI", "Wa_num", "Compltn_event_seq", "Mode_code", "Fluid_type", "Ops_type", "Structure_code",
                    "Status_eff_date", "Status_term_date"],
        "numbers": [], "dates": ["Status_eff_date", "Status_term_date"], "skip": [], "as": {"Wa_num": WA},
        "min_rows": 75_000},
    "bc_aof_tests": {
        "zip": "drill_csv.zip", "member": "aofp_tst.csv",
        "headers": ["Wa_num", "Compltn_event_seq", "UWI", "Area_code", "Formtn_code", "Pool_seq", "Aofp_date",
                    "Tot_flow_dur (hrs)", "Tot_gas_prodcd (e3m3)", "Tot_water_prodcd (m3)", "Tot_cond_prodcd (m3)",
                    "Stablzd_condtn_flag", "Prod_method_flag", "Aofp_test_comments", "Test_type", "Wh_assmd_flag",
                    "Sf_assmd_flag", "Sand_face_aofp", "Sand_face_n_value", "Wellhd_aofp", "Wellhd_n_value",
                    "Static_bottom_press (kPa)", "Skin", "Project_code"],
        "numbers": ["Tot_flow_dur (hrs)", "Tot_gas_prodcd (e3m3)", "Tot_water_prodcd (m3)", "Tot_cond_prodcd (m3)",
                    "Sand_face_aofp", "Sand_face_n_value", "Wellhd_aofp", "Wellhd_n_value", "Static_bottom_press (kPa)",
                    "Skin"],
        "dates": ["Aofp_date"], "skip": [], "as": {"Wa_num": WA}, "min_rows": 23_000},
    "bc_aof_rates": {
        "zip": "drill_csv.zip", "member": "aofp_dtl.csv",
        "headers": ["Wa_num", "Compltn_event_seq", "Aofp_date", "Aofp_detail_seq", "Time_length_flow (hrs)",
                    "Gas_rate (e3m3/d)", "Water_rate (m3/d)", "Cond_rate (m3/d)", "Tot_gas_rate (e3m3/d)",
                    "Aof_final_flow_press (kPaa)", "Aof_final_shutin_press (kPaa)"],
        "numbers": ["Time_length_flow (hrs)", "Gas_rate (e3m3/d)", "Water_rate (m3/d)", "Cond_rate (m3/d)",
                    "Tot_gas_rate (e3m3/d)", "Aof_final_flow_press (kPaa)", "Aof_final_shutin_press (kPaa)"],
        "dates": ["Aofp_date"], "skip": [], "as": {"Wa_num": WA}, "min_rows": 32_000},
    "bc_pressure_surveys": {
        "zip": "drill_csv.zip", "member": "pst_dtl.csv",
        "headers": ["UWI", "Wa_num", "Compltn_event_seq", "Press_survey_date", "Press_survey_type", "Shutin_time (days)",
                    "Run_depth_temp (C)", "Run_depth (m)", "Run_depth_press (kPa)", "Datum_press (kPa)",
                    "Zone_press_comments", "Formtn_gradnt", "Wellbr_gradnt_at_mpp", "Rp_flag", "Pressure_building_rate"],
        "numbers": ["Shutin_time (days)", "Run_depth_temp (C)", "Run_depth (m)", "Run_depth_press (kPa)",
                    "Datum_press (kPa)", "Formtn_gradnt", "Wellbr_gradnt_at_mpp", "Pressure_building_rate"],
        "dates": ["Press_survey_date"], "skip": [], "as": {"Wa_num": WA}, "min_rows": 42_000},
    "bc_dsts": {
        "zip": "drill_csv.zip", "member": "dst.csv",
        "headers": ["UWI", "Area_code", "Formtn_code", "Pool_seq", "Wa_num", "Drillng_event_seq", "Top_intrvl_depth (m)",
                    "Dst_num", "Dst_Type", "Base_intrvl_depth (m)", "Init_hydro_press", "Init_shutin_press",
                    "Init_shutin_time", "Main_flow_init_press", "Preflw_time", "Preflw_start_press", "Preflw_end_press",
                    "Preflw_gas_to_surf", "Final_hydro_press", "Final_shutin_press", "Final_shutin_time",
                    "Main_flow_final_press", "Main_valve_open_time", "Main_flow_gas_to_surf", "Dst_remarks",
                    "Init_extrpltd_press", "Final_extrpltd_press", "Misrun_flag", "Skin", "Permblty", "Run_temp (c)",
                    "Detail_anlyss_flag", "Flow_recvry_remarks", "Dst_date", "Project_code"],
        "numbers": ["Top_intrvl_depth (m)", "Base_intrvl_depth (m)", "Init_hydro_press", "Init_shutin_press",
                    "Init_shutin_time", "Main_flow_init_press", "Preflw_time", "Preflw_start_press", "Preflw_end_press",
                    "Final_hydro_press", "Final_shutin_press", "Final_shutin_time", "Main_flow_final_press",
                    "Main_valve_open_time", "Init_extrpltd_press", "Final_extrpltd_press", "Skin", "Permblty",
                    "Run_temp (c)"],
        "dates": ["Dst_date"], "skip": [], "as": {"Wa_num": WA}, "min_rows": 17_000},
    "bc_pay_zones": {
        "zip": "drill_csv.zip", "member": "pay_zone.csv",
        "headers": ["Uwi", "Area Code", "Formtn Code", "Pool Seq", "Wa Num", "Drillng Event Seq", "Pay Type",
                    "Trapping Code", "Formtn Temp", "Rw at formtn temp", "Meas gas oil contct depth (m)",
                    "Tvd gas oil contct depth (m)", "Meas top unit depth (m)", "Tvd top unit depth (m)",
                    "Meas top pay depth (m)", "Tvd top pay depth (m)", "Meas base pay depth (m)",
                    "Tvd base pay depth (m)", "Meas net pay size", "Oil porsty", "Gas porsty", "Oil water satrtn",
                    "Gas water satrtn", "Tvd oil net pay size", "Tvd gas net pay size",
                    "Meas oil water contct depth (m)", "Tvd oil water contct depth (m)",
                    "Meas gas water contct depth (m)", "Tvd gas water contct depth (m)", "Lithology",
                    "Meas top oil pay depth (m)", "Tvd top oil pay depth (m)", "Meas base gas pay depth (m)",
                    "Tvd base gas pay depth (m)", "Contact type", "Project Code"],
        "numbers": ["Formtn Temp", "Rw at formtn temp", "Meas gas oil contct depth (m)", "Tvd gas oil contct depth (m)",
                    "Meas top unit depth (m)", "Tvd top unit depth (m)", "Meas top pay depth (m)",
                    "Tvd top pay depth (m)", "Meas base pay depth (m)", "Tvd base pay depth (m)", "Meas net pay size",
                    "Oil porsty", "Gas porsty", "Oil water satrtn", "Gas water satrtn", "Tvd oil net pay size",
                    "Tvd gas net pay size", "Meas oil water contct depth (m)", "Tvd oil water contct depth (m)",
                    "Meas gas water contct depth (m)", "Tvd gas water contct depth (m)", "Meas top oil pay depth (m)",
                    "Tvd top oil pay depth (m)", "Meas base gas pay depth (m)", "Tvd base gas pay depth (m)"],
        "dates": [], "skip": [], "as": {"Wa Num": WA}, "min_rows": 27_000},
    "bc_cores": {
        "zip": "drill_csv.zip", "member": "core_cut.csv",
        "headers": ["UWI", "Area_code", "Formtn_code", "Pool_seq", "Wa_num", "Drillng_event_seq", "Core_date",
                    "Top_Core_Depth (m)", "Base_Core_Depth (m)", "Core_formtn_code", "Cut_metre (m)", "Recvrd_metre (m)",
                    "Core_comments", "Core_type", "Core_Anlyss_Type", "Core_num", "Project_code"],
        "numbers": ["Top_Core_Depth (m)", "Base_Core_Depth (m)", "Cut_metre (m)", "Recvrd_metre (m)"],
        "dates": ["Core_date"], "skip": [], "as": {"Wa_num": WA}, "min_rows": 11_000},
    "bc_abandonment_plugs": {
        "zip": "drill_csv.zip", "member": "aban_dtl.csv",
        "headers": ["Uwi", "Wa Num", "Drillng Event Seq", "Plug Num", "Plug Type", "Top Depth (m)", "Base Depth (m)",
                    "Cement Vol (tonnes)", "Cement Grade", "Bridge Plug Set Depth", "Remarks", "Abandonment Date"],
        "numbers": ["Top Depth (m)", "Base Depth (m)", "Cement Vol (tonnes)", "Bridge Plug Set Depth"],
        "dates": ["Abandonment Date"], "skip": [], "as": {"Wa Num": WA}, "min_rows": 30_000},
    "bc_water_analyses": {
        "zip": "drill_csv.zip", "member": "wtr_anal.csv",
        "headers": ["Uwi", "Area code", "Formtn code", "Pool seq", "Wa num", "Drillng event seq", "Water lab num",
                    "Sample point code", "Test perf base depth (m)", "Test perf top depth (m)", "Sample date",
                    "Reltv densty", "Water anlyss comments", "Test num", "Mud resstvty (mg/l)", "Salnty (mg/l)",
                    "Tot solids disslvd calc (mg/l)", "Restvty (mg/l)", "Na contnt (mg/l)", "K contnt (mg/l)",
                    "Ca contnt (mg/l)", "Mg contnt (mg/l)", "Ba contnt (mg/l)", "Sr contnt (mg/l)", "Fe contnt (mg/l)",
                    "Cl contnt (mg/l)", "Br contnt (mg/l)", "I contnt (mg/l)", "Hco3 contnt (mg/l)",
                    "So4 contnt (mg/l)", "Co3 contnt (mg/l)", "Oh contnt (mg/l)", "H2s contnt (mg/l)",
                    "H2s contnt desc", "Test perf flag", "Project code"],
        "numbers": ["Test perf base depth (m)", "Test perf top depth (m)", "Reltv densty", "Mud resstvty (mg/l)",
                    "Salnty (mg/l)", "Tot solids disslvd calc (mg/l)", "Restvty (mg/l)", "Na contnt (mg/l)",
                    "K contnt (mg/l)", "Ca contnt (mg/l)", "Mg contnt (mg/l)", "Ba contnt (mg/l)", "Sr contnt (mg/l)",
                    "Fe contnt (mg/l)", "Cl contnt (mg/l)", "Br contnt (mg/l)", "I contnt (mg/l)",
                    "Hco3 contnt (mg/l)", "So4 contnt (mg/l)", "Co3 contnt (mg/l)", "Oh contnt (mg/l)",
                    "H2s contnt (mg/l)"],
        "dates": ["Sample date"], "skip": [], "as": {"Wa num": WA}, "min_rows": 16_000},
    "bc_gas_analyses": {
        "zip": "drill_csv.zip", "member": "gas_anal.csv",
        "headers": ["Uwi", "Area Code", "Formtn code", "Pool seq", "Wa num", "Drillng event seq", "Gas lab num",
                    "Sample point code", "Gas anlyss base depth (m)", "Gas anlyss top depth (m)", "Sample date",
                    "Reltv densty calc", "Test num", "Test perf flag", "H2 fractn", "Helium fractn", "Co2 fractn",
                    "H2s fractn", "N2 fractn", "C1 fractn", "C2 fractn", "C3 fractn", "Ic4 fractn", "Nc4 fractn",
                    "Ic5 fractn", "Nc5 fractn", "C6 fractn", "C7 fractn", "C8 fractn", "C9 fractn", "C10 fractn",
                    "Temp recvd (C)", "Press recvd (kPa)", "Ghv meas", "Ghv calc", "Vapour press", "Reltv densty meas",
                    "Pcp ppc (kPa)", "Pcp ptc (K)", "Field lab flag", "Molclr wt of c7", "C5 ml mol",
                    "Molclr wt of gas", "Recmbnd flag", "Project code"],
        "numbers": ["Gas anlyss base depth (m)", "Gas anlyss top depth (m)", "Reltv densty calc", "H2 fractn",
                    "Helium fractn", "Co2 fractn", "H2s fractn", "N2 fractn", "C1 fractn", "C2 fractn", "C3 fractn",
                    "Ic4 fractn", "Nc4 fractn", "Ic5 fractn", "Nc5 fractn", "C6 fractn", "C7 fractn", "C8 fractn",
                    "C9 fractn", "C10 fractn", "Temp recvd (C)", "Press recvd (kPa)", "Ghv meas", "Ghv calc",
                    "Vapour press", "Reltv densty meas", "Pcp ppc (kPa)", "Pcp ptc (K)", "Molclr wt of c7",
                    "C5 ml mol", "Molclr wt of gas"],
        "dates": ["Sample date"], "skip": [], "as": {"Wa num": WA}, "min_rows": 44_000},
    "bc_oil_analyses": {
        "zip": "drill_csv.zip", "member": "oil_anal.csv",
        "headers": ["UWI", "Area_code", "Formtn_code", "Pool_seq", "Wa_num", "Drillng_event_seq", "Oil_lab_num",
                    "Sample_point_code", "Test_Perf_Flag", "Oil_anlyss_base_depth (m)", "Oil_anlyss_top_depth (m)",
                    "Sample_date", "Bsw_total", "Reltv_densty (kg/m3)", "Abslt_oil_densty (kg/m3)", "Api_gravty",
                    "Tot_sulphr_mass_fractn", "Pour_point_usb_m (C)", "Distlltn_crackd (C)", "Naphtha_fractn_200C",
                    "Kersn_fractn_275C", "Light_gas_oil_fractn_350C", "Charctrzed_factor", "Invert_mud_sample",
                    "Oil_anlyss_comments", "Pour_point_astm (C)", "Press_recvd (kPa)", "Temp_recvd (C)",
                    "Distlltn_method_type", "Final_boil_point (C)", "Project_code"],
        "numbers": ["Oil_anlyss_base_depth (m)", "Oil_anlyss_top_depth (m)", "Bsw_total", "Reltv_densty (kg/m3)",
                    "Abslt_oil_densty (kg/m3)", "Api_gravty", "Tot_sulphr_mass_fractn", "Pour_point_usb_m (C)",
                    "Distlltn_crackd (C)", "Naphtha_fractn_200C", "Kersn_fractn_275C", "Light_gas_oil_fractn_350C",
                    "Charctrzed_factor", "Pour_point_astm (C)", "Press_recvd (kPa)", "Temp_recvd (C)",
                    "Final_boil_point (C)"],
        "dates": ["Sample_date"], "skip": [], "as": {"Wa_num": WA}, "min_rows": 4_900},
    "bc_logs_run": {
        "zip": "drill_csv.zip", "member": "logs_run.csv",
        "headers": ["UWI", "Wa_num", "Drillng_event_seq", "Log_run_date", "Log_run_num", "Log_type", "Bottom_hole_temp",
                    "Top_logged_intrvl", "Log_base_intrvl", "Log_run_comments"],
        "numbers": ["Bottom_hole_temp", "Top_logged_intrvl", "Log_base_intrvl"],
        "dates": ["Log_run_date"], "skip": [], "as": {"Wa_num": WA}, "min_rows": 120_000},
    "aer_frac_water_sources": {
        "zip": None, "member": "WaterSourceData.csv",
        "headers": ["Submitter_Licencee_BA_Id", "Submission_Date_Time", "Submitted_UWI", "Water_Source_Type",
                    "Water_Source_Latitude", "Water_Source_Longitude", "Water_Source_Supplier",
                    "Water_Source_Geological_Zone", "Water_Source_Water_Well_Identifier", "Water_Source_Well_UWI_Label",
                    "Water_Source_Facility_Name", "Water_Source_Facility_Licence_Number",
                    "Water_Source_Reporting_Facility_Id", "Water_Diversion_Authorization_Id",
                    "Water_Diversion_Authorization_Type", "Water_Diversion_Start_Date", "Water_Diversion_End_Date",
                    "Water_Diversion_Max_Rate", "Water_Diversion_Max_Rate_UOM", "Water_Diversion_Avg_Daily_Rate",
                    "Total_Water_Volume", "TDS_Content"],
        "numbers": ["Water_Source_Latitude", "Water_Source_Longitude", "Water_Diversion_Max_Rate",
                    "Water_Diversion_Avg_Daily_Rate", "Total_Water_Volume", "TDS_Content"],
        "dates": ["Submission_Date_Time", "Water_Diversion_Start_Date", "Water_Diversion_End_Date"], "skip": [],
        "as": {"Submitted_UWI": "uwi"}, "min_rows": 40_000},
}

LONG_TEXT = ("comment", "summry", "remarks", "desc")  # free text as filed: unbounded


def column_name(spec, header):
    """The column a filed header is stored as."""
    if header in spec["as"]:
        return spec["as"][header]
    return snake(header)


def _column(spec, header):
    name = column_name(spec, header)
    if header in spec["numbers"]:
        return Column(name, Float)
    if header in spec["dates"]:
        return Column(name, String(10))
    if any(word in name for word in LONG_TEXT):
        return Column(name, Text)
    return Column(name, String(120))


def _filed_table(name, spec, key):
    """A table with `key` + `seq` as its primary key and one column per kept header."""
    columns = [Column(key, String(30), primary_key=True), Column("seq", Integer, primary_key=True)]
    if name == "aer_frac_water_sources":
        columns.append(Column("licence", String(10)))   # the AER licence of the UWI, from the frac disclosures
    for header in spec["headers"]:
        if header in spec["skip"] or column_name(spec, header) == key:
            continue
        columns.append(_column(spec, header))
    return Table(name, metadata, *columns)


bc_frac_treatments = _filed_table("bc_frac_treatments", FILED["bc_frac_treatments"], WA)
bc_perforations = _filed_table("bc_perforations", FILED["bc_perforations"], WA)
bc_completion_events = _filed_table("bc_completion_events", FILED["bc_completion_events"], WA)
bc_well_status_history = _filed_table("bc_well_status_history", FILED["bc_well_status_history"], WA)
bc_zone_status_history = _filed_table("bc_zone_status_history", FILED["bc_zone_status_history"], WA)
bc_aof_tests = _filed_table("bc_aof_tests", FILED["bc_aof_tests"], WA)
bc_aof_rates = _filed_table("bc_aof_rates", FILED["bc_aof_rates"], WA)
bc_pressure_surveys = _filed_table("bc_pressure_surveys", FILED["bc_pressure_surveys"], WA)
bc_dsts = _filed_table("bc_dsts", FILED["bc_dsts"], WA)
bc_pay_zones = _filed_table("bc_pay_zones", FILED["bc_pay_zones"], WA)
bc_cores = _filed_table("bc_cores", FILED["bc_cores"], WA)
bc_abandonment_plugs = _filed_table("bc_abandonment_plugs", FILED["bc_abandonment_plugs"], WA)
bc_water_analyses = _filed_table("bc_water_analyses", FILED["bc_water_analyses"], WA)
bc_gas_analyses = _filed_table("bc_gas_analyses", FILED["bc_gas_analyses"], WA)
bc_oil_analyses = _filed_table("bc_oil_analyses", FILED["bc_oil_analyses"], WA)
bc_logs_run = _filed_table("bc_logs_run", FILED["bc_logs_run"], WA)
aer_frac_water_sources = _filed_table("aer_frac_water_sources", FILED["aer_frac_water_sources"], "uwi")

BC_FILED = [name for name in FILED if name.startswith("bc_")]
