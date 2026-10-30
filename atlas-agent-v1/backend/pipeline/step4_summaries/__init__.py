"""Step 4 of Update data: facility transfers (acquisitions), then the operator and company summaries (the dataset)."""
from .operator_summary import build_operator_summary
from .transfers import build_transfers

# Gold: tables built from silver for reports and exports, rebuilt whole at the end of every update, in this order:
# facility_transfers (operator moves, from Petrinex Facility Operator History), then operator_summary and
# company_summary (which read facility_transfers). The report's evidence will read from gold later.


def build_gold():
    """Rebuild every gold table. Returns the number of operators in the summary."""
    build_transfers()
    return build_operator_summary()
