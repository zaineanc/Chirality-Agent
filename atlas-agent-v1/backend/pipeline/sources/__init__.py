from .bcer import BCERSource
from .bcer_registers import BCERRegistersSource
from .bc_tenure import BCTenureSource
from .ghgrp import GHGRPSource
from .grants import FederalGrantsSource
from .petrinex_operator_history import FacilityOperatorHistorySource
from .petrinex_business_associates import BusinessAssociatesSource
from .petrinex_well_infrastructure import WellInfrastructureSource

# Pipeline sources, run in this order (grants queries the names GHGRP links, so GHGRP comes first; BCER comes before
# both because their name linking (companies.ba_code_index) includes BC volume names, which BCER writes).
# To add a source: a module here with a PipelineSource subclass, its silver tables in backend/db.py, a line below.
SOURCES = [
    BCERSource(),
    BCERRegistersSource(),  # links its names through BC volume names too, so after BCER
    BCTenureSource(),       # the same, and its DLS grid is fitted to BCER's well locations
    GHGRPSource(),
    FederalGrantsSource(),
    FacilityOperatorHistorySource(),
    BusinessAssociatesSource(),
    WellInfrastructureSource(),
]
