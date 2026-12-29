"""Step 1 of Update data: download and clean every source, one module per source. The pipeline sources below follow
the bronze → silver contract (common/base.py); Petrinex volumes and reference lists and the AER snapshots load their
own way (run_update.py runs them first, and the AER snapshots at the start of the Alberta step)."""
from .bcer import BCERSource
from .bcer_registers import BCERRegistersSource
from .aer_spatial import AERSpatialSource
from .sk_energy import SKEnergySource
from .ghgrp import GHGRPSource
from .grants import FederalGrantsSource
from .petrinex_operator_history import FacilityOperatorHistorySource
from .petrinex_business_associates import BusinessAssociatesSource
from .petrinex_well_infrastructure import WellInfrastructureSource
from .frac_fluids import AERFracSource, BCERFracSource
from .bcer_well_detail import BCERWellDetailSource
from .aer_frac_water import AERFracWaterSource
from .water_sources import AERDisposalWellsSource, BCWaterPermitsSource
from .roads_and_water import RoadsSource, WaterBodiesSource
from .land_sales import ABLandSaleSource, SKLandSaleSource, BCLandSaleSource
from .mineral_rights import ABRightsSource, SKRightsSource, BCRightsSource

ALBERTA = "Alberta (AER)"  # the step that also runs the AER snapshots (aer.py) before its pipeline sources

# The update's source steps after the Petrinex lists and volumes, in order: (step label, its pipeline sources). The
# order follows the data: Petrinex's own lists first, then each province's regulator (Alberta, Saskatchewan, British
# Columbia), then the federal sources and land. What has to come before what:
#   - BCER before every source that links names through companies.ba_code_index (BC registers, GHGRP, grants, mineral
#     rights): the index includes BC volume names, which BCER writes;
#   - GHGRP before grants (grants queries the names GHGRP links);
#   - AER frac before AER frac water (its licences come from the disclosures);
#   - BCER before BC mineral rights (drawn on the grid fitted to BCER's well locations).
# To add a source: a module here with a PipelineSource subclass, its silver tables in backend/db/, a line below, and a
# line in update_log.SOURCES (same place in the order).
SOURCE_STEPS = [
    ("Petrinex lists", [
        BusinessAssociatesSource(),       # every business associate and its amalgamations (AB, SK)
        FacilityOperatorHistorySource(),  # who operated each facility, month by month (AB, SK)
        WellInfrastructureSource(),       # each well's licence, status and facility links (AB, SK)
    ]),
    (ALBERTA, [
        AERSpatialSource(),       # Alberta's map: well, facility, release and pipeline locations
        AERFracSource(),          # each well's frac water, proppant and chemicals, as reported
        AERFracWaterSource(),     # each frac job's water sources
        AERDisposalWellsSource(), # active disposal wells: where produced water can go
    ]),
    ("Saskatchewan", [
        SKEnergySource(),         # Saskatchewan's map: wells, incidents, pipelines
    ]),
    ("British Columbia (BCER)", [
        BCERSource(),             # BC operators, wells, volumes, drilling, completions, facilities, pipelines
        BCERRegistersSource(),    # incidents, dormant wells, pipeline incidents
        BCERFracSource(),         # frac disclosures (proppant tonnes estimated from mass shares)
        BCERWellDetailSource(),   # completion / workover events, frac treatments, tests, analyses, as filed
        BCWaterPermitsSource(),   # short-term water use permits: who may take how much water, where (internal)
    ]),
    ("Federal (GHGRP, grants)", [
        GHGRPSource(),
        FederalGrantsSource(),
    ]),
    ("Land (sales, mineral rights)", [
        ABLandSaleSource(),       # Crown P&NG land sales: parcels, bonus, buyer, outlines
        SKLandSaleSource(),
        BCLandSaleSource(),       # internal use
        ABRightsSource(),         # Crown mineral rights held today: agreements, holders, zones, expiry
        SKRightsSource(),         # no expiry dates
        BCRightsSource(),         # the tenure registry, drawn on the NTS / DLS grid
    ]),
    ("Roads and water bodies", [
        RoadsSource(),            # the National Road Network as a graph, for haul routes (downloaded once a year)
        WaterBodiesSource(),      # CanVec permanent lakes and rivers (once a year)
    ]),
]
SOURCES = [source for _, sources in SOURCE_STEPS for source in sources]
