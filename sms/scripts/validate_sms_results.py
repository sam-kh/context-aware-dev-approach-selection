"""Validate the public SMS result package and article crosswalk."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd


PACKAGE_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WORKBOOK = PACKAGE_ROOT / "data" / "SMS_screening_extraction_results.xlsx"

EXPECTED_TABLES = [
    "00_Corpus_Overview",
    "01_Approach_Distribution",
    "02_Hybrid_Subtype_Distribution",
    "03_Studies_By_Year_Approach",
    "04_Approach_Profiles",
    "05_Approach_By_Research_Method",
    "06_Approach_By_Contribution_Type",
    "06a_Approach_By_Automation_Level",
    "07_Approach_By_SDLC_Phase",
    "08_Approach_By_Project_Context",
    "09_Approach_By_Evaluation_Family",
    "10_Approach_By_Evaluation_Criteria",
    "11_Approach_By_Technical_Criteria",
    "12_Approach_By_Organizational_Criteria",
    "13_Approach_By_Human_Criteria",
    "14_Approach_By_Governance_Risk_Criteria",
    "15_Approach_By_Benefits",
    "16_Approach_By_Limitations",
    "17_Approach_By_Risks",
    "18_Approach_By_Evidence_Gaps",
    "19_BLRG_Top_By_Approach",
    "20_Taxonomy_Audit",
]

EXPECTED_FIGURES = [
    "01_Approach_Distribution",
    "02_Hybrid_Subtype_Distribution",
    "03_Studies_By_Year_Approach",
    "04_Profile_Facets",
    "05_Approach_By_Research_Method",
    "06_Approach_By_Contribution_Type",
    "06a_Approach_By_Automation_Level",
    "07_Approach_By_SDLC_Phase",
    "08_Approach_By_Project_Context",
    "09_Approach_By_Evaluation_Family",
    "10_Approach_By_Evaluation_Criteria",
    "15_Approach_By_Benefits",
    "16_Approach_By_Limitations",
    "17_Approach_By_Risks",
    "18_Approach_By_Evidence_Gaps",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate generated SMS tables, figures, and documentation links.")
    parser.add_argument("--results-dir", type=Path, default=PACKAGE_ROOT / "sms-results")
    parser.add_argument("--workbook", type=Path, default=DEFAULT_WORKBOOK)
    parser.add_argument("--expected-n", type=int, default=346)
    return parser.parse_args()


def split_labels(value: object) -> list[str]:
    if value is None or pd.isna(value):
        return []
    return [label.strip() for label in re.split(r";|\n|\|", str(value)) if label.strip()]


def validate_workbook(workbook: Path) -> list[str]:
    """Check dictionary cardinalities and normalized-label integrity."""

    errors: list[str] = []
    data = pd.read_excel(workbook, sheet_name="Normalized extracted data", engine="openpyxl")
    extraction = pd.read_excel(workbook, sheet_name="Data Extraction", engine="openpyxl")
    taxonomy = pd.read_excel(workbook, sheet_name="Normalization Dictionary", engine="openpyxl")
    taxonomy = taxonomy.fillna("")

    expected_modes = {
        "Contribution Type": "multi-label with one dominant label",
        "Research Method": "primary label + optional secondary labels",
    }
    for area, expected in expected_modes.items():
        modes = set(taxonomy.loc[taxonomy["Taxonomy area"] == area, "Single-choice or multi-label"])
        if modes != {expected}:
            errors.append(f"Unexpected cardinality for {area}: {sorted(modes)}")

    canonical: dict[str, set[str]] = {}
    for area, group in taxonomy.groupby("Taxonomy area", sort=False):
        labels: set[str] = set()
        for _, item in group.iterrows():
            code = str(item["Code"]).strip()
            label = str(item["Canonical label"]).strip()
            labels.add(label if label.startswith(code) else f"{code} {label}".strip())
        canonical[area] = labels
    field_areas = {
        "Project Contexts - Normalized": "Project Context",
        "Research Method - Primary": "Research Method",
        "Research Method - Secondary": "Research Method",
        "Contribution Type Tags": "Contribution Type",
        "Dominant Contribution Type": "Contribution Type",
        "Mechanism Tags": "Mechanism Tags",
    }
    for column, area in field_areas.items():
        allowed = canonical.get(area, set())
        for row_number, value in enumerate(data[column], start=2):
            unknown = [label for label in split_labels(value) if label not in allowed]
            if unknown:
                errors.append(f"Unknown {area} label at workbook row {row_number}: {unknown}")

    for row_number, row in data.iterrows():
        approach = str(row.get("Primary Approach Code", "")).strip()
        families = split_labels(row.get("Subcategory Family"))
        tags = split_labels(row.get("Subcategory Tags"))
        dominant = str(row.get("Dominant Subcategory", "")).strip()
        study_id = row.get("Final study ID", f"row {row_number + 2}")
        if approach and families != [approach]:
            errors.append(f"Subcategory family mismatch for {study_id}: {families} versus {approach}")
        foreign = [tag for tag in tags if not tag.startswith(f"{approach}-S")]
        if approach and (not tags or foreign):
            errors.append(f"Invalid {approach} subcategories for {study_id}: {tags}")
        if dominant not in tags:
            errors.append(f"Dominant subcategory is not among the tags for {study_id}: {dominant}")
        allowed_subcategories = canonical.get(f"{approach} Subcategory", set())
        unknown_subcategories = [tag for tag in tags if tag not in allowed_subcategories]
        if unknown_subcategories:
            errors.append(f"Unknown subcategory for {study_id}: {unknown_subcategories}")

    extracted = extraction.set_index("Final study ID", drop=False)
    project_context_rows = taxonomy.loc[taxonomy["Taxonomy area"] == "Project Context"]
    project_context_by_code = {
        str(item["Code"]).strip(): str(item["Canonical label"]).strip()
        for _, item in project_context_rows.iterrows()
    }
    for row_number, value in enumerate(extraction["Project Contexts"], start=2):
        for label in split_labels(value):
            code = label.split(maxsplit=1)[0]
            if code not in project_context_by_code:
                errors.append(f"Unknown project-context code at workbook row {row_number}: {code}")
                continue
            canonical = f"{code} {project_context_by_code[code]}"
            if code == "C0" and label != canonical:
                errors.append(f"Non-canonical project-context label at workbook row {row_number}: {label}")
    for _, row in data.iterrows():
        study_id = row.get("Final study ID")
        if study_id not in extracted.index:
            errors.append(f"Normalized study is absent from Data Extraction: {study_id}")
            continue
        expected = [re.sub(r"^A[1-4]-S\d+\s+", "", tag) for tag in split_labels(row.get("Subcategory Tags"))]
        observed = split_labels(extracted.loc[study_id, "Relevant Subcategory"])
        if observed != expected:
            errors.append(f"Data Extraction subcategories are not synchronized for {study_id}")
    return errors


def validate_tables(results_dir: Path, expected_n: int) -> list[str]:
    errors: list[str] = []
    csv_dir = results_dir / "csv"
    actual = {path.stem for path in csv_dir.glob("*.csv")}
    expected = set(EXPECTED_TABLES)
    if actual != expected:
        errors.append(f"CSV registry mismatch: missing={sorted(expected - actual)}, extra={sorted(actual - expected)}")

    for slug in EXPECTED_TABLES:
        path = csv_dir / f"{slug}.csv"
        if not path.exists():
            continue
        frame = pd.read_csv(path)
        if frame.empty:
            errors.append(f"Empty CSV table: {path.relative_to(PACKAGE_ROOT)}")
        for column in (name for name in frame.columns if name == "share" or name.endswith("_share")):
            values = pd.to_numeric(frame[column], errors="coerce").dropna()
            if ((values < 0) | (values > 1)).any():
                errors.append(f"Invalid proportion in {path.name}:{column}")

    overview = pd.read_csv(csv_dir / "01_Approach_Distribution.csv")
    retained = int(pd.to_numeric(overview["n"], errors="raise").sum())
    if retained != expected_n:
        errors.append(f"Retained-study count is {retained}; expected {expected_n}")
    if set(overview["approach_code"]) != {"A1", "A2", "A3", "A4"}:
        errors.append("Approach distribution does not contain exactly A1--A4")
    return errors


def validate_figures(results_dir: Path) -> list[str]:
    errors: list[str] = []
    figure_dir = results_dir / "figures"
    expected = {f"{slug}.{extension}" for slug in EXPECTED_FIGURES for extension in ("pdf", "svg", "png")}
    actual = {path.name for path in figure_dir.iterdir() if path.is_file()}
    if actual != expected:
        errors.append(f"Figure registry mismatch: missing={sorted(expected - actual)}, extra={sorted(actual - expected)}")
    for name in sorted(expected & actual):
        if (figure_dir / name).stat().st_size == 0:
            errors.append(f"Empty figure file: {name}")
    return errors


def validate_crosswalk() -> list[str]:
    errors: list[str] = []
    path = PACKAGE_ROOT / "docs" / "article_supplementary_crosswalk.md"
    if not path.exists():
        return ["Missing article supplementary crosswalk"]
    content = path.read_text(encoding="utf-8")
    for reference in sorted(set(re.findall(r"`([^`]+)`", content))):
        if reference.startswith(("fig:", "sec:")) or reference in {
            "Normalization Dictionary",
            "Normalized extracted data",
        }:
            continue
        if "/" not in reference or " through " in reference:
            continue
        target = (PACKAGE_ROOT / reference).resolve()
        if not target.exists():
            errors.append(f"Missing crosswalk target: {reference}")
    return errors


def main() -> int:
    args = parse_args()
    results_dir = args.results_dir.resolve()
    errors = validate_workbook(args.workbook.resolve())
    errors.extend(validate_tables(results_dir, args.expected_n))
    errors.extend(validate_figures(results_dir))
    errors.extend(validate_crosswalk())
    if errors:
        print("sms_validation=FAIL")
        for error in errors:
            print(f"- {error}")
        return 1
    print("sms_validation=PASS")
    print(f"retained_studies={args.expected_n}")
    print(f"csv_tables={len(EXPECTED_TABLES)}")
    print(f"figures={len(EXPECTED_FIGURES)}")
    print(f"figure_files={len(EXPECTED_FIGURES) * 3}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
