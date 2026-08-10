"""Authoritative score-construction API."""

from .score_definitions import (
    MIN_DIMENSION_ITEM_COVERAGE,
    MIN_OVERALL_WEIGHT_COVERAGE,
    OVERALL_SCORE_WEIGHTS,
    aggregate_score_rows,
    is_attention_criterion,
    weighted_available_mean,
)
def build_score_tables(*args, **kwargs):
    """Build score tables through the shared numerical definitions."""
    from .pipeline import build_score_tables as implementation
    return implementation(*args, **kwargs)

__all__ = [
    "MIN_DIMENSION_ITEM_COVERAGE",
    "MIN_OVERALL_WEIGHT_COVERAGE",
    "OVERALL_SCORE_WEIGHTS",
    "aggregate_score_rows",
    "build_score_tables",
    "is_attention_criterion",
    "weighted_available_mean",
]
