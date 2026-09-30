from ..operator_summary import build_operator_summary

# Gold: tables built from silver for reports and exports, rebuilt whole at the end of every update.
# Today that is operator_summary (backend/operator_summary.py; it moves here in the cleaning phase, and the
# report's evidence will read from gold instead of the source tables).


def build_gold():
    """Rebuild every gold table. Returns the number of operators in the summary."""
    return build_operator_summary()
