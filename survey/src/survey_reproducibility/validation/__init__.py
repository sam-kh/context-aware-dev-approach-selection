"""Stable public API for cross-stage invariants and output checks."""

from .output_checks import (
    audit_figure_inputs,
    audit_public_directory,
    compare_csv_directories,
    compare_dataframes,
)
from .invariants import audit_result_invariants
from .runner import main, parse_args

__all__ = [
    "audit_figure_inputs",
    "audit_public_directory",
    "audit_result_invariants",
    "compare_csv_directories",
    "compare_dataframes",
    "main",
    "parse_args",
]
