"""Canonical survey-column schema discovery."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, Optional

import pandas as pd


@dataclass
class ColumnIndex:
    columns: list[str]
    scalar: Dict[str, str]
    grid: Dict[str, Dict[str, str]]


def extract_qid(column: str) -> Optional[str]:
    match = re.match(r"^(Q\d+[A-Z]?)\.", str(column).strip())
    return match.group(1) if match else None


def extract_grid_row_label(column: str) -> Optional[str]:
    match = re.search(r"\[([^\]]+)\]\s*$", str(column))
    return match.group(1).strip() if match else None


def build_column_index(df: pd.DataFrame) -> ColumnIndex:
    scalar: Dict[str, str] = {}
    grid: Dict[str, Dict[str, str]] = {}
    for column in df.columns:
        qid = extract_qid(str(column))
        if not qid:
            continue
        row_label = extract_grid_row_label(str(column))
        if row_label:
            grid.setdefault(qid, {})[row_label] = column
        else:
            scalar.setdefault(qid, column)
    return ColumnIndex(columns=list(df.columns), scalar=scalar, grid=grid)


__all__ = [
    "ColumnIndex",
    "build_column_index",
    "extract_grid_row_label",
    "extract_qid",
]
