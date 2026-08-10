"""Build reproducible SMS result CSV summaries and figures from the workbook.

The script reads ``data/SMS_screening_extraction_results.xlsx`` and regenerates
CSV summaries, article-ready figures, and a short reproducibility report under
``sms-results/``. It intentionally ignores static manuscript diagrams because
those belong to the article-production workflow, not to the shareable SMS data
reproducibility package.
"""

from __future__ import annotations

import argparse
import logging
import re
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from figure_components import (
    draw_approach_bar,
    draw_count_share_heatmap,
    draw_hybrid_bar,
    draw_stacked_year_approach,
)
from figure_style import (
    APPROACH_LABELS,
    APPROACH_ORDER,
    HYBRID_LABELS,
    HYBRID_ORDER,
    configure_matplotlib,
    save_mpl_figure_variants,
    subplot_kwargs,
)


PACKAGE_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WORKBOOK = PACKAGE_ROOT / "data" / "SMS_screening_extraction_results.xlsx"
DEFAULT_OUTPUT_DIR = PACKAGE_ROOT / "sms-results"
DATASET_SHEET = "Normalized extracted data"
TAXONOMY_SHEET = "Normalization Dictionary"

STUDY_ID_COL = "Final study ID"
APPROACH_COL = "Primary Approach"
APPROACH_CODE_COL = "Primary Approach Code"
HYBRID_CODE_COL = "Hybrid Type Code"
MATRIX_GROUP_ORDER = APPROACH_ORDER + HYBRID_ORDER

SINGLE_FIELDS = {
    "research_method": "Research Method - Primary",
    "dominant_contribution_type": "Dominant Contribution Type",
    "dominant_subcategory": "Dominant Subcategory",
    "automation_level": "Automation Level - Normalized",
    "hybrid_type": "Hybrid Type",
}

MULTI_FIELDS = {
    "sdlc_phase": "SDLC Phases - Normalized",
    "project_context": "Project Contexts - Normalized",
    "contribution_type": "Contribution Type Tags",
    "technical_criteria": "Technical Criteria",
    "organizational_criteria": "Organizational Criteria",
    "human_criteria": "Human Criteria",
    "governance_risk_criteria": "Governance/Risk Criteria",
    "benefits": "Benefits",
    "limitations": "Limitations",
    "risks": "Risks",
    "evidence_gaps": "Evidence Gaps",
}

TAXONOMY_AREAS = {
    "research_method": "Research Method",
    "contribution_type": "Contribution Type",
    "automation_level": "Automation Level",
    "sdlc_phase": "SDLC Phase",
    "project_context": "Project Context",
    "technical_criteria": "Technical Criteria",
    "organizational_criteria": "Organizational Criteria",
    "human_criteria": "Human Criteria",
    "governance_risk_criteria": "Governance/Risk Criteria",
    "benefits": "Benefits",
    "limitations": "Limitations",
    "risks": "Risks",
    "evidence_gaps": "Evidence Gaps",
}

EVALUATION_FAMILIES = [
    ("Technical", "Technical Criteria"),
    ("Organizational/economic", "Organizational Criteria"),
    ("Human", "Human Criteria"),
    ("Governance/risk", "Governance/Risk Criteria"),
]

GENERATED_DIRS = ["csv", "figures", "reports"]


def configure_logging(output_dir: Path) -> Path:
    log_dir = output_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}_sms_build.log"
    logging.basicConfig(
        filename=log_path,
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] : [%(filename)s] [%(funcName)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        force=True,
    )
    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    console.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    logging.getLogger().addHandler(console)
    return log_path


def clean_value(value: Any) -> str:
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def split_labels(value: Any) -> list[str]:
    text = clean_value(value)
    if not text:
        return []
    labels: list[str] = []
    for chunk in re.split(r";|\n|\|", text):
        label = chunk.strip()
        if not label:
            continue
        if label.lower() in {
            "not explicitly evaluated",
            "not clearly reported",
            "not reported",
            "n/a",
            "none",
        }:
            continue
        labels.append(label)
    return list(dict.fromkeys(labels))


def natural_code_key(value: Any) -> tuple[Any, ...]:
    """Sort taxonomy labels by their leading code, e.g. RM1, RM2, ..., RM10."""

    text = clean_value(value)
    match = re.match(r"^([A-Za-z]+)(\d+)(?:-S(\d+))?", text)
    if not match:
        return (text.lower(), 0, 0)
    prefix, number, subnumber = match.groups()
    return (prefix.upper(), int(number), int(subnumber or 0), text.lower())


def require_inside_package(path: Path) -> Path:
    resolved = path.resolve()
    package = PACKAGE_ROOT.resolve()
    if not str(resolved).lower().startswith(str(package).lower()):
        raise ValueError(f"Refusing to modify path outside package: {resolved}")
    return resolved


def prepare_output_dirs(output_dir: Path, *, clean: bool) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    if clean:
        for name in GENERATED_DIRS:
            path = output_dir / name
            if path.exists():
                shutil.rmtree(require_inside_package(path))
    for name in GENERATED_DIRS:
        (output_dir / name).mkdir(parents=True, exist_ok=True)


def load_workbook_tables(workbook: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    if not workbook.exists():
        raise FileNotFoundError(f"Workbook not found: {workbook}")
    data = pd.read_excel(workbook, sheet_name=DATASET_SHEET, engine="openpyxl")
    taxonomy = pd.read_excel(workbook, sheet_name=TAXONOMY_SHEET, engine="openpyxl")
    data = data[data[STUDY_ID_COL].notna()].copy()
    data["Year"] = pd.to_numeric(data["Year"], errors="coerce").astype("Int64")
    data[APPROACH_CODE_COL] = data[APPROACH_CODE_COL].map(clean_value)
    data = data[data[APPROACH_CODE_COL].isin(APPROACH_ORDER)].copy()
    return data, taxonomy


def taxonomy_labels(taxonomy: pd.DataFrame, area: str) -> list[str]:
    subset = taxonomy[taxonomy["Taxonomy area"].map(clean_value) == area]
    labels: list[tuple[tuple[Any, ...], str]] = []
    for _, row in subset.iterrows():
        code = clean_value(row.get("Code", ""))
        canonical = clean_value(row.get("Canonical label", ""))
        if not canonical:
            continue
        label = canonical
        if code and not canonical.startswith(code):
            label = f"{code} {canonical}"
        labels.append((natural_code_key(code or label), label))
    return [label for _, label in sorted(labels, key=lambda item: item[0])]


def write_csv(output_dir: Path, slug: str, frame: pd.DataFrame) -> Path:
    path = output_dir / "csv" / f"{slug}.csv"
    frame.to_csv(path, index=False, encoding="utf-8-sig")
    return path


def approach_distribution(data: pd.DataFrame) -> pd.DataFrame:
    total = len(data)
    rows = []
    for code in APPROACH_ORDER:
        subset = data[data[APPROACH_CODE_COL] == code]
        approach = clean_value(subset[APPROACH_COL].iloc[0]) if not subset.empty else APPROACH_LABELS[code]
        rows.append({
            "approach_code": code,
            "approach": approach,
            "display_label": APPROACH_LABELS[code],
            "n": len(subset),
            "share": round(len(subset) / total, 4) if total else 0,
            "share_pct": round(len(subset) / total * 100, 1) if total else 0,
        })
    return pd.DataFrame(rows)


def hybrid_subtype_distribution(data: pd.DataFrame) -> pd.DataFrame:
    hybrid = data[data[APPROACH_CODE_COL] == "A4"].copy()
    hybrid_total = len(hybrid)
    corpus_total = len(data)
    rows = []
    for code in HYBRID_ORDER:
        subset = hybrid[hybrid[HYBRID_CODE_COL].map(clean_value) == code]
        rows.append({
            "hybrid_code": code,
            "hybrid_type": HYBRID_LABELS[code],
            "n": len(subset),
            "share_within_hybrid": round(len(subset) / hybrid_total, 4) if hybrid_total else 0,
            "share_within_hybrid_pct": round(len(subset) / hybrid_total * 100, 1) if hybrid_total else 0,
            "share_within_corpus": round(len(subset) / corpus_total, 4) if corpus_total else 0,
            "share_within_corpus_pct": round(len(subset) / corpus_total * 100, 1) if corpus_total else 0,
        })
    return pd.DataFrame(rows)


def studies_by_year_approach(data: pd.DataFrame) -> pd.DataFrame:
    years = sorted(int(year) for year in data["Year"].dropna().unique())
    rows = []
    for year in years:
        year_subset = data[data["Year"] == year]
        row: dict[str, Any] = {"Year": year}
        total = 0
        for code in APPROACH_ORDER:
            count = int((year_subset[APPROACH_CODE_COL] == code).sum())
            row[f"{code}_n"] = count
            total += count
        row["total_n"] = total
        rows.append(row)
    return pd.DataFrame(rows)


def counts_for_labels(data: pd.DataFrame, field: str, labels: list[str], *, multi: bool) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for order, label in enumerate(labels):
        if not label:
            continue
        row: dict[str, Any] = {"sort_order": order, "category": label}
        total_n = 0
        for code in MATRIX_GROUP_ORDER:
            if code in APPROACH_ORDER:
                subset = data[data[APPROACH_CODE_COL] == code]
            else:
                subset = data[data[HYBRID_CODE_COL].map(clean_value) == code]
            denom = len(subset)
            if multi:
                count = int(subset[field].map(lambda value: label in split_labels(value)).sum())
            else:
                count = int((subset[field].map(clean_value) == label).sum())
            row[f"{code}_n"] = count
            row[f"{code}_pct"] = round(count / denom * 100, 1) if denom else 0.0
            if code in APPROACH_ORDER:
                total_n += count
        row["total_n"] = total_n
        rows.append(row)
    frame = pd.DataFrame(rows)
    if frame.empty:
        return frame
    share_denom = len(data)
    frame["total_pct"] = (frame["total_n"] / share_denom * 100).round(1) if share_denom else 0
    return frame.sort_values("sort_order").drop(columns=["sort_order"]).reset_index(drop=True)


def observed_labels(data: pd.DataFrame, field: str, *, multi: bool) -> list[str]:
    counter: Counter[str] = Counter()
    for value in data[field]:
        labels = split_labels(value) if multi else [clean_value(value)]
        for label in labels:
            if label:
                counter[label] += 1
    return [label for label, _ in counter.most_common()]


def ordered_labels(data: pd.DataFrame, taxonomy: pd.DataFrame, key: str, field: str, *, multi: bool) -> list[str]:
    labels = taxonomy_labels(taxonomy, TAXONOMY_AREAS[key])
    observed = observed_labels(data, field, multi=multi)
    ordered = list(labels)
    ordered.extend(
        label for label in sorted(observed, key=natural_code_key)
        if label not in ordered
    )
    return ordered


def top_items_for_subset(subset: pd.DataFrame, field: str, *, multi: bool, top: int = 3) -> str:
    counter: Counter[str] = Counter()
    for value in subset[field]:
        labels = split_labels(value) if multi else [clean_value(value)]
        for label in labels:
            if label:
                counter[label] += 1
    denom = len(subset) or 1
    return "; ".join(
        f"{label} ({count}, {count / denom * 100:.1f}%)"
        for label, count in counter.most_common(top)
    )


def approach_profiles(data: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for code in APPROACH_ORDER:
        subset = data[data[APPROACH_CODE_COL] == code]
        rows.append({
            "Approach": APPROACH_LABELS[code],
            "Studies": f"{len(subset)}",
            "Dominant subcategory": top_items_for_subset(
                subset, SINGLE_FIELDS["dominant_subcategory"], multi=False, top=2
            ),
            "Dominant automation level": top_items_for_subset(
                subset, SINGLE_FIELDS["automation_level"], multi=False, top=2
            ),
            "Leading research methods": top_items_for_subset(
                subset, SINGLE_FIELDS["research_method"], multi=False, top=2
            ),
            "Leading contribution types": top_items_for_subset(
                subset, SINGLE_FIELDS["dominant_contribution_type"], multi=False, top=2
            ),
            "Most frequent SDLC phases": top_items_for_subset(
                subset, MULTI_FIELDS["sdlc_phase"], multi=True, top=3
            ),
            "Most frequent project contexts": top_items_for_subset(
                subset, MULTI_FIELDS["project_context"], multi=True, top=3
            ),
            "Hybrid subtype detail": top_items_for_subset(
                subset, SINGLE_FIELDS["hybrid_type"], multi=False, top=4
            ) if code == "A4" else "",
        })
    return pd.DataFrame(rows)


def evaluation_family_matrix(data: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for family, field in EVALUATION_FAMILIES:
        row: dict[str, Any] = {"category": family}
        total_n = 0
        for code in MATRIX_GROUP_ORDER:
            if code in APPROACH_ORDER:
                subset = data[data[APPROACH_CODE_COL] == code]
            else:
                subset = data[data[HYBRID_CODE_COL].map(clean_value) == code]
            denom = len(subset)
            count = int(subset[field].map(lambda value: bool(split_labels(value))).sum())
            row[f"{code}_n"] = count
            row[f"{code}_pct"] = round(count / denom * 100, 1) if denom else 0
            if code in APPROACH_ORDER:
                total_n += count
        row["total_n"] = total_n
        row["total_pct"] = round(total_n / len(data) * 100, 1) if len(data) else 0
        rows.append(row)
    return pd.DataFrame(rows)


def combined_evaluation_criteria_matrix(data: pd.DataFrame, taxonomy: pd.DataFrame) -> pd.DataFrame:
    frames = []
    for key in [
        "technical_criteria",
        "organizational_criteria",
        "human_criteria",
        "governance_risk_criteria",
    ]:
        field = MULTI_FIELDS[key]
        labels = ordered_labels(data, taxonomy, key, field, multi=True)
        frame = counts_for_labels(data, field, labels, multi=True)
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def blrg_top_by_approach(data: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for code in APPROACH_ORDER:
        subset = data[data[APPROACH_CODE_COL] == code]
        rows.append({
            "Approach": APPROACH_LABELS[code],
            "Top benefits": top_items_for_subset(subset, MULTI_FIELDS["benefits"], multi=True, top=3),
            "Top limitations": top_items_for_subset(subset, MULTI_FIELDS["limitations"], multi=True, top=3),
            "Top risks": top_items_for_subset(subset, MULTI_FIELDS["risks"], multi=True, top=3),
            "Top evidence gaps": top_items_for_subset(subset, MULTI_FIELDS["evidence_gaps"], multi=True, top=3),
        })
    return pd.DataFrame(rows)


def corpus_overview(data: pd.DataFrame, taxonomy: pd.DataFrame) -> pd.DataFrame:
    rows = [
        {"metric": "retained_primary_studies", "value": len(data)},
        {"metric": "publication_year_min", "value": int(data["Year"].min())},
        {"metric": "publication_year_max", "value": int(data["Year"].max())},
        {"metric": "approach_families", "value": len(APPROACH_ORDER)},
        {"metric": "taxonomy_entries", "value": len(taxonomy)},
    ]
    entry_counts = data["Entry Type"].map(clean_value).value_counts()
    for label, count in entry_counts.items():
        rows.append({"metric": f"entry_type_{label}", "value": int(count)})
    qa_counts = data["QA Total 0-7"].map(lambda value: "reported" if clean_value(value) else "missing").value_counts()
    for label, count in qa_counts.items():
        rows.append({"metric": f"qa_total_{label}", "value": int(count)})
    return pd.DataFrame(rows)


def taxonomy_audit(taxonomy: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for area, subset in taxonomy.groupby("Taxonomy area", sort=True):
        rows.append({
            "taxonomy_area": clean_value(area),
            "entries": len(subset),
            "mode": "; ".join(sorted(set(subset["Single-choice or multi-label"].map(clean_value)))),
        })
    return pd.DataFrame(rows)


def render_figures(output_dir: Path, tables: dict[str, pd.DataFrame]) -> None:
    plt, cmap, _ = configure_matplotlib(output_dir)

    fig, ax = plt.subplots(**subplot_kwargs("01_Approach_Distribution"))
    draw_approach_bar(ax, tables["approach_distribution"])
    save_mpl_figure_variants(
        plt,
        fig,
        output_dir,
        ["01_Approach_Distribution"],
    )

    fig, ax = plt.subplots(**subplot_kwargs("02_Hybrid_Subtype_Distribution"))
    draw_hybrid_bar(ax, tables["hybrid_subtype_distribution"])
    save_mpl_figure_variants(
        plt,
        fig,
        output_dir,
        ["02_Hybrid_Subtype_Distribution"],
    )

    fig, ax = plt.subplots(**subplot_kwargs("03_Studies_By_Year_Approach"))
    draw_stacked_year_approach(ax, tables["studies_by_year_approach"], slug="03_Studies_By_Year_Approach")
    save_mpl_figure_variants(
        plt,
        fig,
        output_dir,
        ["03_Studies_By_Year_Approach"],
    )

    fig, axes = plt.subplots(
        nrows=1,
        ncols=4,
        gridspec_kw={"width_ratios": [21, 1, 21, 1], "wspace": 1.45},
        **subplot_kwargs("04_Profile_Facets"),
    )
    profile_jobs = [
        ("approach_by_research_method", 7),
        ("approach_by_contribution_type", 7),
    ]
    for panel_index, (table_key, max_rows) in enumerate(profile_jobs):
        heatmap_col = panel_index * 2
        draw_count_share_heatmap(
            axes[heatmap_col],
            axes[heatmap_col + 1],
            tables[table_key],
            slug="04_Profile_Facets",
            cmap=cmap,
            max_rows=max_rows,
        )
    fig.subplots_adjust(left=0.11, right=0.98, top=0.96, bottom=0.13)
    save_mpl_figure_variants(plt, fig, output_dir, ["04_Profile_Facets"])

    heatmap_jobs = [
        ("05_Approach_By_Research_Method", "approach_by_research_method", 10),
        ("06_Approach_By_Contribution_Type", "approach_by_contribution_type", 10),
        ("06a_Approach_By_Automation_Level", "approach_by_automation_level", None),
        ("07_Approach_By_SDLC_Phase", "approach_by_sdlc_phase", 9),
        ("08_Approach_By_Project_Context", "approach_by_project_context", 12),
        ("09_Approach_By_Evaluation_Family", "approach_by_evaluation_family", None),
        ("10_Approach_By_Evaluation_Criteria", "approach_by_evaluation_criteria", 18),
        ("15_Approach_By_Benefits", "approach_by_benefits", 14),
        ("16_Approach_By_Limitations", "approach_by_limitations", 14),
        ("17_Approach_By_Risks", "approach_by_risks", 14),
        ("18_Approach_By_Evidence_Gaps", "approach_by_evidence_gaps", 14),
    ]
    for figure_slug, table_key, max_rows in heatmap_jobs:
        fig, (ax, cax) = plt.subplots(
            ncols=2,
            gridspec_kw={"width_ratios": [24, 1], "wspace": 0.04},
            **subplot_kwargs(figure_slug),
        )
        draw_count_share_heatmap(ax, cax, tables[table_key], slug=figure_slug, cmap=cmap, max_rows=max_rows)
        save_mpl_figure_variants(plt, fig, output_dir, [figure_slug])


def write_reports(output_dir: Path, workbook: Path, tables: dict[str, pd.DataFrame]) -> None:
    csv_files = sorted((output_dir / "csv").glob("*.csv"))
    figure_files = sorted(
        path for path in (output_dir / "figures").glob("*")
        if path.suffix.lower() in {".pdf", ".png", ".svg"}
    )
    try:
        workbook_label = workbook.resolve().relative_to(PACKAGE_ROOT.resolve())
    except ValueError:
        workbook_label = workbook
    report = [
        "# SMS Results Reproducibility Report",
        "",
        f"- Source workbook: `{Path(workbook_label).as_posix()}`",
        f"- Source sheet: `{DATASET_SHEET}`",
        f"- Retained primary studies: {int(tables['approach_distribution']['n'].sum())}",
        f"- Generated CSV files: {len(csv_files)}",
        f"- Generated figure files: {len(figure_files)}",
        "",
        "The script generates data-derived SMS result artifacts. Conceptual manuscript",
        "diagrams belong to the separate article-production workflow.",
        "",
        "CSV matrices report the four primary approach families (A1--A4) and, where applicable, the four hybrid subtypes (H1--H4). Figure files use numbered names aligned with the corresponding CSV artifacts.",
        "",
        "## CSV Outputs",
        "",
    ]
    for path in csv_files:
        report.append(f"- `csv/{path.name}`")
    report.extend(["", "## Figure Outputs", ""])
    for path in figure_files:
        report.append(f"- `figures/{path.name}`")
    (output_dir / "reports" / "sms_results_assets_index.md").write_text("\n".join(report) + "\n", encoding="utf-8")


def build_tables(data: pd.DataFrame, taxonomy: pd.DataFrame) -> dict[str, pd.DataFrame]:
    tables: dict[str, pd.DataFrame] = {
        "corpus_overview": corpus_overview(data, taxonomy),
        "approach_distribution": approach_distribution(data),
        "hybrid_subtype_distribution": hybrid_subtype_distribution(data),
        "studies_by_year_approach": studies_by_year_approach(data),
        "approach_profiles": approach_profiles(data),
        "approach_by_evaluation_family": evaluation_family_matrix(data),
        "approach_by_evaluation_criteria": combined_evaluation_criteria_matrix(data, taxonomy),
        "blrg_top_by_approach": blrg_top_by_approach(data),
        "taxonomy_audit": taxonomy_audit(taxonomy),
    }

    tables["approach_by_research_method"] = counts_for_labels(
        data,
        SINGLE_FIELDS["research_method"],
        ordered_labels(data, taxonomy, "research_method", SINGLE_FIELDS["research_method"], multi=False),
        multi=False,
    )
    tables["approach_by_contribution_type"] = counts_for_labels(
        data,
        SINGLE_FIELDS["dominant_contribution_type"],
        ordered_labels(data, taxonomy, "contribution_type", SINGLE_FIELDS["dominant_contribution_type"], multi=False),
        multi=False,
    )
    tables["approach_by_automation_level"] = counts_for_labels(
        data,
        SINGLE_FIELDS["automation_level"],
        ordered_labels(data, taxonomy, "automation_level", SINGLE_FIELDS["automation_level"], multi=False),
        multi=False,
    )
    tables["approach_by_sdlc_phase"] = counts_for_labels(
        data,
        MULTI_FIELDS["sdlc_phase"],
        ordered_labels(data, taxonomy, "sdlc_phase", MULTI_FIELDS["sdlc_phase"], multi=True),
        multi=True,
    )
    tables["approach_by_project_context"] = counts_for_labels(
        data,
        MULTI_FIELDS["project_context"],
        ordered_labels(data, taxonomy, "project_context", MULTI_FIELDS["project_context"], multi=True),
        multi=True,
    )
    for key in [
        "technical_criteria",
        "organizational_criteria",
        "human_criteria",
        "governance_risk_criteria",
        "benefits",
        "limitations",
        "risks",
        "evidence_gaps",
    ]:
        tables[f"approach_by_{key}"] = counts_for_labels(
            data,
            MULTI_FIELDS[key],
            ordered_labels(data, taxonomy, key, MULTI_FIELDS[key], multi=True),
            multi=True,
        )
    return tables


def write_csv_outputs(output_dir: Path, tables: dict[str, pd.DataFrame]) -> None:
    names = {
        "corpus_overview": "00_Corpus_Overview",
        "approach_distribution": "01_Approach_Distribution",
        "hybrid_subtype_distribution": "02_Hybrid_Subtype_Distribution",
        "studies_by_year_approach": "03_Studies_By_Year_Approach",
        "approach_profiles": "04_Approach_Profiles",
        "approach_by_research_method": "05_Approach_By_Research_Method",
        "approach_by_contribution_type": "06_Approach_By_Contribution_Type",
        "approach_by_automation_level": "06a_Approach_By_Automation_Level",
        "approach_by_sdlc_phase": "07_Approach_By_SDLC_Phase",
        "approach_by_project_context": "08_Approach_By_Project_Context",
        "approach_by_evaluation_family": "09_Approach_By_Evaluation_Family",
        "approach_by_evaluation_criteria": "10_Approach_By_Evaluation_Criteria",
        "approach_by_technical_criteria": "11_Approach_By_Technical_Criteria",
        "approach_by_organizational_criteria": "12_Approach_By_Organizational_Criteria",
        "approach_by_human_criteria": "13_Approach_By_Human_Criteria",
        "approach_by_governance_risk_criteria": "14_Approach_By_Governance_Risk_Criteria",
        "approach_by_benefits": "15_Approach_By_Benefits",
        "approach_by_limitations": "16_Approach_By_Limitations",
        "approach_by_risks": "17_Approach_By_Risks",
        "approach_by_evidence_gaps": "18_Approach_By_Evidence_Gaps",
        "blrg_top_by_approach": "19_BLRG_Top_By_Approach",
        "taxonomy_audit": "20_Taxonomy_Audit",
    }
    for key, frame in tables.items():
        slug = names[key]
        write_csv(output_dir, slug, frame)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Reproduce SMS article result summaries and figures.")
    parser.add_argument("--workbook", type=Path, default=DEFAULT_WORKBOOK, help="Path to the consolidated SMS workbook.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="Output directory for sms-results.")
    parser.add_argument("--expected-n", type=int, default=346, help="Expected number of retained primary studies.")
    parser.add_argument("--no-clean", action="store_true", help="Do not remove current generated csv/figures/reports before rebuilding.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    output_dir = args.output_dir.resolve()
    prepare_output_dirs(output_dir, clean=not args.no_clean)
    log_path = configure_logging(output_dir)
    logging.info("Starting SMS result build")
    logging.info("Workbook: %s", args.workbook)
    logging.info("Output directory: %s", output_dir)

    data, taxonomy = load_workbook_tables(args.workbook)
    if len(data) != args.expected_n:
        raise ValueError(f"Expected {args.expected_n} retained studies, found {len(data)}")
    logging.info("Loaded %s retained studies", len(data))

    tables = build_tables(data, taxonomy)
    write_csv_outputs(output_dir, tables)
    render_figures(output_dir, tables)
    write_reports(output_dir, args.workbook, tables)
    logging.info("Generated %s CSV groups", len(tables))
    logging.info("Log file: %s", log_path)


if __name__ == "__main__":
    main()
