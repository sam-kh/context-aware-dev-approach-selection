"""Small-cell disclosure controls for public aggregate tables."""

from __future__ import annotations

import re

import pandas as pd

PUBLIC_SMALL_CELL_THRESHOLD = 1
COUNT_COLUMN_PATTERN = re.compile(r"(^|_)(n|count|counts|rows|total|denominator|n_selected|top_n|flagged_rows|scored_cells|answered_cells)($|_)",re.IGNORECASE)
STATISTIC_COLUMN_PATTERN = re.compile(r"(^|_)(share|rate|percent|percentage|mean|median|std|min|max|ci|score|statistic|effect)($|_)",re.IGNORECASE)


def configure_public_small_cell_threshold(threshold: int) -> int:
    global PUBLIC_SMALL_CELL_THRESHOLD
    value = int(threshold)
    if value < 1: raise ValueError("Small-cell threshold must be at least 1.")
    PUBLIC_SMALL_CELL_THRESHOLD = value
    return value


def small_cell_columns(df: pd.DataFrame) -> list[str]:
    return [str(column) for column in df.columns if COUNT_COLUMN_PATTERN.search(str(column)) and pd.api.types.is_numeric_dtype(df[column])]


def small_cell_violations(df: pd.DataFrame, threshold: int | None = None) -> dict[str,list[int]]:
    resolved = PUBLIC_SMALL_CELL_THRESHOLD if threshold is None else int(threshold)
    suppressed = df.get("small_cell_suppressed",pd.Series(False,index=df.index)).fillna(False).astype(bool)
    violations = {}
    for column in small_cell_columns(df):
        numeric = pd.to_numeric(df[column],errors="coerce")
        mask = numeric.gt(0) & numeric.lt(resolved) & ~suppressed
        if mask.any(): violations[column] = df.index[mask].tolist()[:20]
    return violations


def suppress_small_cells(df: pd.DataFrame, *, threshold: int | None = None) -> pd.DataFrame:
    resolved = PUBLIC_SMALL_CELL_THRESHOLD if threshold is None else int(threshold)
    output = df.copy()
    if output.empty or resolved <= 1: return output
    count_columns = small_cell_columns(output)
    if not count_columns: return output
    small = pd.Series(False,index=output.index)
    for column in count_columns:
        numeric = pd.to_numeric(output[column],errors="coerce")
        small |= numeric.gt(0) & numeric.lt(resolved)
    if not small.any(): return output
    protected = [column for column in output.columns if column in count_columns or STATISTIC_COLUMN_PATTERN.search(str(column))]
    for column in protected: output.loc[small,column] = pd.NA
    output["small_cell_suppressed"] = small
    output["small_cell_threshold"] = resolved
    return output


__all__ = ["configure_public_small_cell_threshold","small_cell_columns","small_cell_violations","suppress_small_cells"]
