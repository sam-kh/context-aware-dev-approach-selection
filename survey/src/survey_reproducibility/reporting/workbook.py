"""Canonical OpenXML workbook orchestration."""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Mapping

import pandas as pd


def write_workbook(
    output_path: Path,
    sheets: Mapping[str, pd.DataFrame],
    *,
    sanitize: bool = True,
) -> None:
    """Write a deterministic publication workbook without worksheet temp files."""
    from ..analysis import pipeline as xml

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    used_names: set[str] = set()
    workbook_sheets = [
        (
            xml.make_unique_sheet_name(name, used_names),
            xml.public_export_table(table, table_name=name) if sanitize else table.copy(),
        )
        for name, table in sheets.items()
    ]
    sheet_names = [name for name, _table in workbook_sheets]
    with zipfile.ZipFile(output_path, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", xml.content_types_xml(len(workbook_sheets)))
        archive.writestr("_rels/.rels", xml.root_relationships_xml())
        archive.writestr("docProps/core.xml", xml.docprops_core_xml())
        archive.writestr("docProps/app.xml", xml.docprops_app_xml(sheet_names))
        archive.writestr("xl/workbook.xml", xml.workbook_xml(sheet_names))
        archive.writestr("xl/_rels/workbook.xml.rels", xml.workbook_relationships_xml(len(workbook_sheets)))
        archive.writestr("xl/styles.xml", xml.workbook_styles_xml())
        for index, (_name, table) in enumerate(workbook_sheets, start=1):
            archive.writestr(f"xl/worksheets/sheet{index}.xml", xml.worksheet_xml(table))


__all__ = ["write_workbook"]
