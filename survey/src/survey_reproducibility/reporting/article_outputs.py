"""Canonical article-facing output writers."""

from __future__ import annotations

from pathlib import Path
from typing import Mapping

import pandas as pd

from ..privacy import (
    build_privacy_manifest,
    clean_public_csv_directory,
    public_csv_name,
)
from .workbook import write_workbook
from ..output_registry import load_output_registry


def write_outputs(
    output_dir: Path,
    sheets: Mapping[str, pd.DataFrame],
    *,
    remove_unexpected: bool = True,
) -> None:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    tables_dir = output_dir / "tables"
    tables_dir.mkdir(parents=True, exist_ok=True)
    registry = load_output_registry()
    registry.assert_registered_tables(sheets)
    public_sheet_names = set(sheets).intersection(registry.artifacts)
    expected_workbook_sheets = registry.expected_public_tables("article_workbook")
    if public_sheet_names != expected_workbook_sheets:
        raise ValueError(
            "Article-workbook registry mismatch: "
            f"missing={sorted(expected_workbook_sheets - public_sheet_names)}, "
            f"unexpected={sorted(public_sheet_names - expected_workbook_sheets)}"
        )
    for name, table in sheets.items():
        if name in registry.artifacts:
            registry.validate_table(name, table)
    write_workbook(output_dir / "article_results.xlsx", sheets)
    clean_public_csv_directory(tables_dir, set(map(str, sheets)), remove_unexpected=remove_unexpected)
    for name, table in sheets.items():
        table.to_csv(tables_dir / public_csv_name(name), index=False, encoding="utf-8-sig")
    reports_dir = output_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    build_privacy_manifest(sheets, csv_dir=tables_dir).to_csv(
        reports_dir / "privacy_manifest.csv", index=False, encoding="utf-8-sig"
    )


__all__ = ["write_outputs"]
