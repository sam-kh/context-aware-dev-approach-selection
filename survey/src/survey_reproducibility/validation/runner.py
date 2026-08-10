"""CLI runner for release validation."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

import pandas as pd

from ..reporting.questionnaire_inventory import questionnaire_inventory_matches
from .invariants import audit_result_invariants
from .output_checks import (
    audit_figure_inputs,
    audit_public_directory,
    audit_release_tree,
    compare_csv_directories,
)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compare result tables and audit public-output privacy."
    )
    parser.add_argument("--expected-tables-dir", type=Path, default=None)
    parser.add_argument("--actual-tables-dir", type=Path, required=True)
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--figure-dir", type=Path, default=None)
    parser.add_argument("--release-root", type=Path, default=None)
    parser.add_argument("--questionnaire", type=Path, default=None)
    parser.add_argument("--questionnaire-inventory", type=Path, default=None)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    report_path = args.report or args.actual_tables_dir.parent / "reports" / "privacy_audit.csv"
    sections = []
    if args.expected_tables_dir:
        table = compare_csv_directories(args.expected_tables_dir, args.actual_tables_dir)
        table.insert(0, "check", "non_regression")
        sections.append(table)
    table = audit_public_directory(args.actual_tables_dir)
    table.insert(0, "check", "privacy")
    sections.append(table)
    table = audit_release_tree(args.release_root or args.actual_tables_dir.parent)
    table.insert(0, "check", "release_confinement")
    sections.append(table)
    project_root = args.actual_tables_dir.resolve().parent.parent
    questionnaire = args.questionnaire or project_root / "instrument" / "Code_Google_Form_Questionnaire.gs"
    inventory = args.questionnaire_inventory or project_root / "docs" / "questionnaire_inventory.csv"
    inventory_safe, inventory_details = questionnaire_inventory_matches(questionnaire, inventory)
    sections.append(
        pd.DataFrame(
            [
                {
                    "check": "questionnaire_inventory",
                    "file": inventory.name,
                    "safe": inventory_safe,
                    "details": inventory_details,
                }
            ]
        )
    )
    table = audit_result_invariants(args.actual_tables_dir)
    table.insert(0, "check", "result_invariants")
    sections.append(table)
    table = audit_figure_inputs(
        args.actual_tables_dir,
        args.figure_dir or args.actual_tables_dir.parent / "figures",
    )
    table.insert(0, "check", "figure_integrity")
    sections.append(table)
    report = pd.concat(sections, ignore_index=True, sort=False)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report.to_csv(report_path, index=False, encoding="utf-8-sig", lineterminator="\n")
    failures = (
        report.get("status", pd.Series(dtype=str)).isin(["different", "missing"]).sum()
        + (~report.get("safe", pd.Series(dtype=bool)).fillna(True)).sum()
    )
    print(report.to_string(index=False))
    return 1 if failures else 0


__all__ = ["main", "parse_args"]
