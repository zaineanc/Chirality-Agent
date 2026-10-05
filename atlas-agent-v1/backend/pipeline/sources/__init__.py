from .ghgrp import GHGRPSource
from .grants import FederalGrantsSource
from .petrinex_operator_history import FacilityOperatorHistorySource
from .petrinex_business_associates import BusinessAssociatesSource
from .petrinex_well_infrastructure import WellInfrastructureSource

# Pipeline sources, run in this order (grants queries the names GHGRP links, so GHGRP comes first).
# To add a source: a module here with a PipelineSource subclass, its silver tables in backend/db.py, a line below.
SOURCES = [
    GHGRPSource(),
    FederalGrantsSource(),
    FacilityOperatorHistorySource(),
    BusinessAssociatesSource(),
    WellInfrastructureSource(),
]
SOURCES_BY_KEY = {source.key: source for source in SOURCES}
