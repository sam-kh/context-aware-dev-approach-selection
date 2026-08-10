"""Canonical workbook and CSV readers."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import pandas as pd

from ..common import find_default_workbook
from ..settings import get_project_root


def find_default_responses() -> Path:
    """Locate a response workbook only when one is not supplied explicitly."""

    return find_default_workbook(
        get_project_root() / "data",
        exclude_names=("article_results.xlsx", "survey_analysis_results.xlsx"),
    )


def read_table(path: Path, sheet: Optional[str] = None) -> pd.DataFrame:
    """Read the response table, preferring non-administrative worksheets."""

    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in {".xlsx", ".xlsm", ".xls"}:
        if sheet:
            return pd.read_excel(path, sheet_name=sheet)
        workbook = pd.ExcelFile(path)
        candidates = [
            name
            for name in workbook.sheet_names
            if "quality" not in name.lower() and "qc" not in name.lower()
        ]
        chosen = candidates[0] if candidates else workbook.sheet_names[0]
        return pd.read_excel(path, sheet_name=chosen)
    if suffix == ".csv":
        return pd.read_csv(path)
    raise ValueError(f"Unsupported input extension: {suffix}")


def read_optional_qc(
    path: Optional[Path], sheet: Optional[str], responses_path: Path
) -> Optional[pd.DataFrame]:
    """Read a separate or embedded QC table without guessing row order."""

    qc_path = Path(path) if path is not None else Path(responses_path)
    if not qc_path.exists():
        return None
    suffix = qc_path.suffix.lower()
    if suffix in {".xlsx", ".xlsm", ".xls"}:
        workbook = pd.ExcelFile(qc_path)
        if sheet and sheet in workbook.sheet_names:
            return pd.read_excel(qc_path, sheet_name=sheet)
        matches = [
            name
            for name in workbook.sheet_names
            if "quality" in name.lower()
            or name.lower().strip() in {"qc", "quality control"}
        ]
        return pd.read_excel(qc_path, sheet_name=matches[0]) if matches else None
    if suffix == ".csv" and path is not None:
        return pd.read_csv(qc_path)
    return None

__all__ = ["find_default_responses", "read_optional_qc", "read_table"]
