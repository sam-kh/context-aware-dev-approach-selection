"""Stable public API for survey scoring and repeated-measures analysis."""

from __future__ import annotations

from typing import Any

__all__ = ["build_score_tables", "run_repeated_measure_tests"]


def __getattr__(name: str) -> Any:
    if name == "build_score_tables":
        from .scoring import build_score_tables
        return build_score_tables
    if name == "run_repeated_measure_tests":
        from .repeated_measures import run_repeated_measure_tests
        return run_repeated_measure_tests
    raise AttributeError(name)
