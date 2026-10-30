# The volume metrics and conversion factors, defined once for the report's evidence (report/evidence.py and
# report/sections/), the operator and company summaries and the monthly series (pipeline/step4_summaries/, step5_monthly/). No heavy imports:
# gold must not load the embedding model.

# (summary column, report label, ActivityID, ProductIDs). PROD is only reported where volumes are first measured
# (batteries), and INJ at injection/disposal facilities, so neither is double counted across facilities.
VOLUMES = [
    ("oil_m3", "Oil m³", "PROD", ["OIL"]),
    ("gas_e3m3", "Gas 10³m³", "PROD", ["GAS"]),
    ("condensate_m3", "Condensate m³", "PROD", ["COND"]),
    ("water_produced_m3", "Water produced m³", "PROD", ["WATER"]),
    ("source_water_m3", "Source water produced m³", "PROD", ["FSHWTR", "BRKWTR"]),
    ("water_injected_m3", "Water injected m³", "INJ", ["WATER"]),
    ("steam_injected_m3", "Steam injected m³", "INJ", ["STEAM"]),
]
# Emissions indicators, in 10³m³: natural gas only (acid gas, and vented N2/CO2 streams, are left out). Each facility
# reports its own flaring, venting and fuel use, so the totals aren't double counted.
EMISSIONS = [
    ("flared_e3m3", "Flared gas 10³m³", "FLARE", ["GAS"]),
    ("vented_e3m3", "Vented gas 10³m³", "VENT", ["GAS"]),
    ("fuel_e3m3", "Fuel gas 10³m³", "FUEL", ["GAS"]),
]

BBL_PER_M3 = 6.2898
MCF_PER_10E3M3 = 35.3147
BOE_PER_10E3M3_GAS = MCF_PER_10E3M3 / 6  # 6 Mcf of gas = 1 barrel of oil equivalent
MIN_VOLUME_FOR_CHANGE = 10_000  # below this, % changes are noise (44 → 2 m³ of condensate reads as -95%)
WATER_TYPES = ("IF", "WS")  # injection/disposal and water source facilities
BC_WATER_TYPES = ("Disposal Station", "Water Hub")  # BCER facility types that handle water
BC_NOT_BUILT = "Cancelled"  # a BCER facility permit never built: counts and the map leave it out


def by_column(metrics):
    """[(summary column, ActivityID, ProductIDs)]: the metrics as the summaries name them."""
    return [(column, activity, products) for column, _, activity, products in metrics]


def by_label(metrics):
    """[(report label, ActivityID, ProductIDs)]: the metrics as the report's evidence names them."""
    return [(label, activity, products) for _, label, activity, products in metrics]
