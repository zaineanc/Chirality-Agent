"""Step 1 of Update data: download and clean every source, one module per source. The pipeline sources below follow
the bronze → silver contract (common/base.py); Petrinex volumes and reference lists and the AER snapshots load their
own way (run_update.py runs them first)."""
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
from .land_sales import ABLandSaleSource, SKLandSaleSource, BCLandSaleSource
from .mineral_rights import ABRightsSource, SKRightsSource, BCRightsSource

# Pipeline sources, run in this order (grants queries the names GHGRP links, so GHGRP comes first; BCER comes before
# both because their name linking (companies.ba_code_index) includes BC volume names, which BCER writes).
# To add a source: a module here with a PipelineSource subclass, its silver tables in backend/db/, a line below.
SOURCES = [
    BCERSource(),
    BCERRegistersSource(),  # links its names through BC volume names too, so after BCER
    AERSpatialSource(),     # Alberta's map: well, facility, release and pipeline locations
    SKEnergySource(),       # Saskatchewan's map: wells, incidents, pipelines
    GHGRPSource(),
    FederalGrantsSource(),
    FacilityOperatorHistorySource(),
    BusinessAssociatesSource(),
    WellInfrastructureSource(),
    AERFracSource(),        # each well's frac water and proppant (Alberta, as reported)
    BCERFracSource(),       # the same for BC (proppant tonnes estimated from mass shares)
    BCERWellDetailSource(), # BC completion / workover events, frac treatments, tests, analyses, as filed
    AERFracWaterSource(),   # each Alberta frac job's water sources (licence from the AER disclosures, so after them)
    ABLandSaleSource(),     # Crown P&NG land sales: parcels, bonus, buyer, outlines (Alberta)
    SKLandSaleSource(),     # the same for Saskatchewan
    BCLandSaleSource(),     # and British Columbia (internal use)
    ABRightsSource(),       # Crown mineral rights held today: agreements, holders, zones, expiry (Alberta)
    SKRightsSource(),       # the same for Saskatchewan (no expiry dates)
    BCRightsSource(),       # and BC's tenure registry, drawn on the NTS / DLS grid (needs BCER's well locations)
]
