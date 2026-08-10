#!/usr/bin/env python3
"""
Build the complete Survey Results reporting package.

This script is the single entry point for reproducing the survey-result
artifacts used in the article. It reads the original merged Google Forms Excel
export, applies the existing quality-control and article-result pipelines,
adds reporting-specific summaries, generates figure PDFs/PNGs, and writes a
question-by-question reporting audit.

Default input:
    data/reponses.xlsx

Default output:
    survey-results/

The script intentionally keeps raw responses unchanged. All exclusions,
normalization, and article-facing transformations are applied only to derived
outputs.
"""

from __future__ import annotations

import argparse
import logging
import math
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Mapping, Sequence

import pandas as pd

from ..common import configure_package_tempdir, safe_share
from ..ingestion.reader import find_default_responses as canonical_find_default_responses
from .figure_components import (
    draw_grouped_horizontal_bars,
    draw_heatmap_matrix,
    draw_horizontal_distribution,
    draw_horizontal_share_bars,
    draw_stacked_percentage_bars,
)
from .figure_style import (
    APPROACH_COLORS,
    EXPOSURE_COLORS,
    FUTURE_TREND_COLORS,
    LIKERT_COLORS,
    PALETTE,
    QC_COLORS,
    clean_axes,
    configure_matplotlib,
    figure_size,
    figure_spec,
    legend_below,
    pct_axis,
    save_mpl_figure,
    wrap_label,
)
from .models import QuestionMeta
from .figure_registry import FIGURE_SLUG_ORDER
from ..trace_logging import configure_file_logger, log_event, log_exception, setup_file_logger
from ..provenance import write_run_manifest
from ..settings import (
    DEFAULT_MIN_QC_MATCH_RATE,
    DEFAULT_Q90_MIN_SCORE_COVERAGE,
    DEFAULT_Q90_MIN_WEIGHT_N,
    DEFAULT_SMALL_CELL_THRESHOLD,
    get_project_root,
    validate_runtime_defaults,
)
from ..privacy import (
    RESTRICTED_PUBLIC_TABLES,
    build_privacy_manifest,
    clean_public_csv_directory,
    sanitize_public_table,
    sanitize_public_tables,
    configure_public_small_cell_threshold,
)
from ..output_registry import load_output_registry
from .artifact_index import write_output_registry_index


PACKAGE_ROOT = get_project_root()
WORKSPACE = PACKAGE_ROOT.parent
DATA_DIR = PACKAGE_ROOT / "data"
INSTRUMENT_DIR = PACKAGE_ROOT / "instrument"
DEFAULT_OUTPUT_DIR = PACKAGE_ROOT / "survey-results"
DEFAULT_QUESTIONNAIRE = INSTRUMENT_DIR / "Code_Google_Form_Questionnaire.gs"
PACKAGE_TEMP_DIR = configure_package_tempdir(PACKAGE_ROOT)
LOGGER = setup_file_logger("survey_reproducibility.reporting.build_results", PACKAGE_ROOT, __file__)

from ..analysis import pipeline as base
from . import article_pipeline as article
from . import extensions
from .. import validation
from . import tables as canonical_reporting_tables


APPROACH_ORDER = ["A1", "A2", "A3", "A4"]
APPROACH_LABELS = {
    "A1": "A1 Traditional",
    "A2": "A2 LCNC",
    "A3": "A3 GenAI-assisted",
    "A4": "A4 Hybrid",
}

Q91_EVIDENCE_OPTIONS = [
    "Measured project outcomes",
    "Delivery-time or cost records",
    "Defect, test, or quality data",
    "Security or compliance review",
    "Maintenance experience after deployment",
    "Team or stakeholder feedback",
    "Personal judgement without formal measurement",
    "Other",
]

QUESTION_SUMMARY_TARGETS = {
    "Q23": "A1 challenges",
    "Q39": "A2 benefits",
    "Q40": "A2 limitations or risks",
    "Q41": "A2 production readiness conditions",
    "Q55": "A3 supported activities",
    "Q58": "A3 risks or challenges",
    "Q75": "Hybrid combination modes",
    "Q76": "Hybrid switch points",
    "Q78": "Hybrid-specific challenges",
    "Q91": "Direct-comparison evidence basis",
    "Q93": "Controls before automated artifacts are deployed",
    "Q94": "Sensitive-information safeguards",
    "Q97": "Adoption conditions for LCNC, GenAI, or hybrid development",
}

COMMON_TITLE_MAP = {
    "COMMON_QUESTION.frequency": "Use or observation frequency",
    "COMMON_QUESTION.duration": "Use or observation duration",
    "COMMON_QUESTION.maturity": "Most advanced observed use",
    "COMMON_QUESTION.contexts": "Project contexts",
    "COMMON_QUESTION.phases": "Software lifecycle phases",
    "COMMON_QUESTION.motivations": "Motivations for use",
    "COMMON_QUESTION.technicalRating": "Technical evaluation ratings",
    "COMMON_QUESTION.organisationalRating": "Organizational and human evaluation ratings",
    "COMMON_QUESTION.governance": "Governance or supervision burden",
    "COMMON_QUESTION.validationFrequency": "Validation frequency",
    "COMMON_QUESTION.validationPractices": "Validation practices",
    "COMMON_QUESTION.futureIntention": "Future-use intention",
    "HYBRID_QUESTION.futureIntention": "Future-use intention for hybrid development",
}

SDLC_SHORT = {
    "Requirements engineering": "Requirements",
    "Design and architecture": "Design",
    "Implementation or coding": "Implementation",
    "Testing or debugging": "Testing",
    "Deployment or DevOps": "DevOps",
    "Maintenance or evolution": "Maintenance",
    "Documentation": "Docs",
    "Project management or governance": "Governance",
    "End-to-end lifecycle": "End-to-end",
}

CONTEXT_SHORT = {
    "Prototype, MVP, or proof of concept": "Prototype/MVP",
    "Internal business application or workflow": "Internal workflow",
    "Enterprise system": "Enterprise",
    "Critical or safety-sensitive system": "Safety-critical",
    "Security-sensitive or regulated system": "Regulated/security",
    "Web or mobile application": "Web/mobile",
    "Data-driven or AI-based application": "Data/AI",
    "Educational or training context": "Education",
    "Workflow automation or dashboard": "Workflow/dashboard",
    "Legacy-system modernisation": "Legacy modernization",
    "Open-source or collaborative development": "Open source",
    "General software engineering without a specific context": "General SE",
}

def find_default_responses() -> Path:
    """Locate the default response workbook through the shared input reader."""

    return canonical_find_default_responses()


def display_path(path: Path, base: Path = PACKAGE_ROOT) -> str:
    """Return a portable relative path when possible, otherwise an absolute path."""

    resolved = Path(path).resolve()
    try:
        return resolved.relative_to(base.resolve()).as_posix()
    except ValueError:
        return resolved.as_posix()


def clean_pipe_values(value: Any) -> list[str]:
    text = base.normalise_text(value)
    if not text:
        return []
    return [part.strip() for part in text.split("|") if part.strip()]




def exportable_table_names(tables: Mapping[str, pd.DataFrame]) -> set[str]:
    """Return names that should exist in the public CSV/table directories."""
    public_tables = sanitize_public_tables(tables)
    registry = load_output_registry()
    registry.assert_registered_tables(public_tables, allow_restricted=False)
    for name, table in public_tables.items():
        registry.validate_table(name, table)
    return set(public_tables)


def clean_public_outputs(output_dir: Path, expected_table_names: set[str]) -> list[dict[str, str]]:
    """Remove stale or restricted CSVs from public result directories."""

    removed: list[dict[str, str]] = []
    for subdir in ("tables",):
        removed.extend(
            {
                "directory": subdir,
                **entry,
            }
            for entry in clean_public_csv_directory(output_dir / subdir, expected_table_names)
        )
    if removed:
        failures = [entry for entry in removed if entry.get("status") == "failed"]
        log_event(
            LOGGER,
            logging.WARNING if failures else logging.INFO,
            "Public CSV cleanup completed",
            output_dir=str(output_dir),
            removed_count=len(removed),
            failed_count=len(failures),
            removed=removed,
        )
    return removed


def write_privacy_reports(
    output_dir: Path,
    tables: Mapping[str, pd.DataFrame],
) -> tuple[Path, Path]:
    """Write the public-sharing manifest and validate public CSV outputs."""

    reports_dir = output_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    tables_dir = output_dir / "tables"
    manifest = build_privacy_manifest(tables, csv_dir=tables_dir)
    manifest_path = reports_dir / "privacy_manifest.csv"
    manifest.to_csv(manifest_path, index=False, encoding="utf-8-sig")

    audit = validation.audit_public_directory(tables_dir)
    audit_path = reports_dir / "privacy_audit.csv"
    audit.to_csv(audit_path, index=False, encoding="utf-8-sig", lineterminator="\n")
    unsafe = audit.loc[~audit["safe"].fillna(False)]
    if not unsafe.empty:
        log_event(
            LOGGER,
            logging.ERROR,
            "Public-output privacy validation failed",
            unsafe_files=unsafe["file"].astype(str).tolist(),
            audit=str(audit_path),
        )
        raise RuntimeError(
            "Public-output privacy validation failed; inspect "
            f"{audit_path}"
        )
    log_event(
        LOGGER,
        logging.INFO,
        "Public-output privacy validation passed",
        manifest=str(manifest_path),
        audit=str(audit_path),
        public_file_count=int(audit.shape[0]),
    )
    return manifest_path, audit_path


def brace_block(text: str, start: int) -> str:
    depth = 0
    for index, char in enumerate(text[start:], start):
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
    return text[start:]


def literal_list(block: str, key: str) -> list[str]:
    match = re.search(rf'"{re.escape(key)}"\s*:\s*\[(.*?)\]', block, re.S)
    if not match:
        return []
    return [item.replace(r"\"", '"') for item in re.findall(r'"((?:\\.|[^"])*)"', match.group(1))]


def clean_title_expression(expr: str) -> str:
    title = re.sub(r"\s+", " ", expr.strip().rstrip(","))
    if title in COMMON_TITLE_MAP:
        return COMMON_TITLE_MAP[title]
    title = title.replace('" + APPROACH.A1 + "', "A1 Traditional")
    title = title.replace('" + APPROACH.A2 + "', "A2 LCNC")
    title = title.replace('" + APPROACH.A3 + "', "A3 GenAI-assisted")
    title = title.replace('" + APPROACH.A4 + "', "A4 Hybrid")
    if title.startswith('"') and title.endswith('"'):
        title = title[1:-1]
    return title


def extract_questionnaire_metadata(questionnaire_path: Path) -> list[QuestionMeta]:
    text = questionnaire_path.read_text(encoding="utf-8")
    section_matches = list(
        re.finditer(r'\{\s*"key"\s*:\s*"(S\d+)"\s*,\s*"title"\s*:\s*"([^"]+)"', text)
    )
    section_for_pos: list[tuple[int, int, str, str]] = []
    for index, match in enumerate(section_matches):
        start = match.start()
        end = section_matches[index + 1].start() if index + 1 < len(section_matches) else len(text)
        section_for_pos.append((start, end, match.group(1), match.group(2)))

    questions: list[QuestionMeta] = []
    for id_match in re.finditer(r'"id"\s*:\s*"(Q\d+)"', text):
        qid = id_match.group(1)
        block_start = text.rfind("{", 0, id_match.start())
        block = brace_block(text, block_start)
        type_match = re.search(r'"type"\s*:\s*"([^"]+)"', block)
        title_match = re.search(
            r'"title"\s*:\s*(.+?)(?:,\n\s*"(?:options|rows|columns|required|help|validation)"|\n\s*})',
            block,
            re.S,
        )
        section_key = ""
        section_title = ""
        for start, end, skey, stitle in section_for_pos:
            if start <= id_match.start() < end:
                section_key = skey
                section_title = stitle
                break
        questions.append(
            QuestionMeta(
                qid=qid,
                section_key=section_key,
                section_title=section_title,
                qtype=type_match.group(1) if type_match else "",
                title=clean_title_expression(title_match.group(1)) if title_match else "",
                options=literal_list(block, "options"),
                rows=literal_list(block, "rows"),
                columns=literal_list(block, "columns"),
            )
        )
    return sorted(questions, key=lambda item: int(item.qid[1:]))


def question_options(metadata: Sequence[QuestionMeta], qid: str) -> list[str]:
    by_id = {item.qid: item for item in metadata}
    if qid in {"Q12", "Q28", "Q46"}:
        return ["Daily", "Weekly", "Monthly", "A few times per year", "Only once or twice", "Observation only"]
    if qid in {"Q13", "Q29", "Q47"}:
        return ["Less than 3 months", "3 to 11 months", "1 to 2 years", "3 to 5 years", "More than 5 years", "Unable to determine"]
    if qid in {"Q25", "Q43", "Q61", "Q83"}:
        return ["I expect to use it", "I may use it", "I do not expect to use it", "I do not know"]
    if qid == "Q91":
        return Q91_EVIDENCE_OPTIONS
    if qid == "Q93":
        return base.CONTROL_OPTIONS
    if qid == "Q94":
        return base.SENSITIVE_INFO_OPTIONS
    if qid in by_id and by_id[qid].options:
        return by_id[qid].options
    return []


def reporting_decision(q: QuestionMeta) -> Mapping[str, str]:
    qid = q.qid
    n = int(qid[1:])
    if qid in {"Q01", "Q02", "Q85"}:
        return {
            "article_reporting": "Methods or appendix only",
            "normalization": "No; use for routing, QC, or consent only.",
            "presentation": "Text/table in methodology or appendix",
            "figure_type": "None",
            "placement": "Survey Methodology / Appendix",
            "justification": "Procedural item; it defines consent, eligibility, comparison eligibility, confidence, or quote permission rather than a substantive result.",
        }
    if 3 <= n <= 9:
        return {
            "article_reporting": "Report briefly",
            "normalization": "Yes; group sparse categories for readable profile reporting.",
            "presentation": "Compact profile table; detailed distribution in appendix",
            "figure_type": "Small-multiple profile bars only if space allows",
            "placement": "Survey Results: respondent profile and analytical coverage",
            "justification": "Needed to interpret the non-probability practitioner sample, but not central enough for many separate figures.",
        }
    if qid in {"Q10", "Q26", "Q44", "Q62"}:
        return {
            "article_reporting": "Main article",
            "normalization": "Yes; map gateway answers to exposure states: recent use, past use, observed, theoretical, none.",
            "presentation": "Figure plus short text",
            "figure_type": "Grouped/stacked bar chart by A1-A4",
            "placement": "Survey Results: exposure and analytical coverage (RQ3)",
            "justification": "Defines practitioner exposure and denominators for detailed evaluation across the four SMS approach families.",
        }
    if qid in {"Q14", "Q30", "Q48", "Q65"}:
        return {
            "article_reporting": "Main article or compact table",
            "normalization": "Yes; harmonize maturity states across base and hybrid approaches.",
            "presentation": "Table with top maturity states; optional compact bar figure",
            "figure_type": "Grouped bar chart or small heatmap",
            "placement": "Survey Results: exposure and use maturity (RQ3)",
            "justification": "Shows whether reported use is experimental, pilot-level, or production-level, which qualifies adoption claims.",
        }
    if qid in {"Q15", "Q31", "Q49", "Q66"}:
        return {
            "article_reporting": "Main article",
            "normalization": "Yes; map project contexts to SMS project-context taxonomy.",
            "presentation": "Heatmap plus concise interpretation",
            "figure_type": "Approach-by-context heatmap",
            "placement": "Survey Results: lifecycle and project-context coverage (RQ3)",
            "justification": "Directly links the survey to the SMS context taxonomy and shows where practitioner use is concentrated.",
        }
    if qid in {"Q16", "Q32", "Q50", "Q67"}:
        return {
            "article_reporting": "Main article",
            "normalization": "Yes; map answers to SMS SDLC phases.",
            "presentation": "Heatmap plus concise interpretation",
            "figure_type": "Approach-by-SDLC heatmap",
            "placement": "Survey Results: lifecycle and project-context coverage (RQ3)",
            "justification": "Shows how practice-side use spans SDLC phases and permits comparison with the SMS lifecycle profile.",
        }
    if qid in {"Q18", "Q19", "Q20", "Q21", "Q22", "Q34", "Q35", "Q36", "Q37", "Q38", "Q52", "Q53", "Q54", "Q56", "Q57", "Q70", "Q71", "Q72", "Q73", "Q74"}:
        return {
            "article_reporting": "Main article",
            "normalization": "Yes; map Likert/grid answers to numeric scores and harmonized dimensions.",
            "presentation": "Score-profile figure and criterion tables in appendix",
            "figure_type": "Multi-panel score profile / compact table",
            "placement": "Survey Results: approach-level evaluation profiles (RQ4)",
            "justification": "Core evidence for practitioner evaluation of technical, organizational, governance, and validation dimensions.",
        }
    if qid in {"Q23", "Q39", "Q40", "Q41", "Q55", "Q58", "Q78"}:
        return {
            "article_reporting": "Selective main-text synthesis",
            "normalization": "Yes; use controlled multi-label parsing and map to benefits, limitations, risks, or readiness conditions.",
            "presentation": "Compact top-category table; detailed frequencies in appendix",
            "figure_type": "Horizontal bar chart only for the most important subset",
            "placement": "Survey Results: perceived benefits, limitations, risks, and validation needs (RQ4)",
            "justification": "Useful for connecting practitioner perceptions to SMS benefits, limitations, risks, and evidence gaps without listing every option.",
        }
    if qid in {"Q24", "Q25", "Q42", "Q43", "Q60", "Q61", "Q82", "Q83", "Q84"}:
        return {
            "article_reporting": "Appendix or supplementary only",
            "normalization": "Yes if reported; harmonize non-use barriers and future-intention labels.",
            "presentation": "Supplementary table",
            "figure_type": "None in main article",
            "placement": "Appendix: non-use and future-intention details",
            "justification": "Explains non-use but is secondary to observed use, direct comparison, governance, and overall future-use trends.",
        }
    if qid in {"Q11", "Q27", "Q45"}:
        return {
            "article_reporting": "Supplementary only",
            "normalization": "Yes if used; group tools into tool/platform categories.",
            "presentation": "Supplementary table",
            "figure_type": "None",
            "placement": "Supplementary material: instrument and descriptive distributions",
            "justification": "Tool-type detail helps audit the instrument but is too granular for the main argument.",
        }
    if qid in {"Q12", "Q13", "Q28", "Q29", "Q46", "Q47", "Q63", "Q64"}:
        return {
            "article_reporting": "Appendix or supporting table",
            "normalization": "Yes; harmonize frequency and duration scales.",
            "presentation": "Compact descriptive table",
            "figure_type": "None unless used for maturity narrative",
            "placement": "Appendix: exposure depth and maturity details",
            "justification": "Supports maturity interpretation but is less central than exposure state and production maturity.",
        }
    if qid in {"Q17", "Q33", "Q51", "Q68"}:
        return {
            "article_reporting": "Selective synthesis only",
            "normalization": "Yes; map motivations to decision criteria.",
            "presentation": "Text synthesis or appendix table",
            "figure_type": "Horizontal bar chart if needed",
            "placement": "Survey Results: decision criteria and adoption rationales (RQ3/RQ4)",
            "justification": "Useful for explaining why approaches are selected, but should not dominate the results section.",
        }
    if qid in {"Q75", "Q76", "Q77", "Q79", "Q80", "Q81"}:
        return {
            "article_reporting": "Main article, except Q79 as denominator/context",
            "normalization": "Yes; map hybrid combinations and reference choices to H1-H4 taxonomy.",
            "presentation": "Hybrid usage/effect figures plus concise text",
            "figure_type": "Hybrid-effect bar chart, responsibility clarity bar chart, or compact table",
            "placement": "Survey Results: hybrid development patterns and trade-offs (RQ3/RQ4)",
            "justification": "These items distinguish hybrid development from a generic A4 category and provide the survey's strongest practice-specific contribution.",
        }
    if qid in {"Q86", "Q87", "Q88", "Q89", "Q90", "Q91"}:
        return {
            "article_reporting": "Main article",
            "normalization": "Yes; map approaches to A1-A3 and strategies to A1-A4/H1-H4 labels.",
            "presentation": "Direct-comparison figures and concise evidence-basis table",
            "figure_type": "Winner table/heatmap, context heatmap, importance table",
            "placement": "Survey Results: direct comparison and context-specific recommendations (RQ4)",
            "justification": "Provides cross-approach comparative evidence unavailable in most SMS studies, subject to eligibility denominators.",
        }
    if qid in {"Q92", "Q93", "Q94", "Q95", "Q96", "Q97", "Q98"}:
        return {
            "article_reporting": "Main article",
            "normalization": "Yes; harmonize governance, agreement, trend, and recommendation labels.",
            "presentation": "Figure/table plus short text",
            "figure_type": "Stacked bars, horizontal bars, or compact recommendation figure",
            "placement": "Survey Results: governance, supervision, future use, and synthesis recommendations (RQ4/RQ5 bridge)",
            "justification": "Captures practice-side governance and adoption conditions that complement SMS evidence gaps.",
        }
    if qid == "Q99":
        return {
            "article_reporting": "Appendix or data-quality results",
            "normalization": "Yes; exclude only the attention-check row from the confidence distribution.",
            "presentation": "Confidence distribution and exposure-stratified table",
            "figure_type": "Optional compact bar chart",
            "placement": "Survey Results: response confidence and sensitivity analysis",
            "justification": "The substantive confidence row qualifies interpretation of the survey evidence; the attention row remains QC-only.",
        }
    return {
        "article_reporting": "Supplementary only",
        "normalization": "If reported, use questionnaire-controlled labels.",
        "presentation": "Supplementary table",
        "figure_type": "None",
        "placement": "Supplementary material",
        "justification": "Secondary item not required for the main Survey Results narrative.",
    }


def write_questionnaire_reporting_audit(metadata: Sequence[QuestionMeta], output_dir: Path) -> Path:
    reports = output_dir / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    path = reports / "questionnaire_reporting_audit.md"
    lines = [
        "# Questionnaire-to-Article Reporting Audit",
        "",
        "This audit maps every questionnaire item to its recommended article-reporting role. It is intended to prevent a question-by-question descriptive results section and to keep the Survey Results aligned with the SMS taxonomy and the article research questions.",
        "",
        "| ID | Section | Item | Type | Report in article? | Normalize? | Presentation | Figure type | Placement | Justification |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for q in metadata:
        if int(q.qid[1:]) > 99:
            continue
        d = reporting_decision(q)
        row = [
            q.qid,
            f"{q.section_key} {q.section_title}".strip(),
            q.title,
            q.qtype,
            d["article_reporting"],
            d["normalization"],
            d["presentation"],
            d["figure_type"],
            d["placement"],
            d["justification"],
        ]
        safe = [str(cell).replace("\n", " ").replace("|", "\\|") for cell in row]
        lines.append("| " + " | ".join(safe) + " |")
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def write_survey_results_plan(output_dir: Path) -> Path:
    reports = output_dir / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    path = reports / "survey_results_section_plan.md"
    lines = [
        "# Current Survey Results Reporting Map",
        "",
        "This map records the current article-facing organization of the survey results. It follows RQ3 and RQ4 rather than questionnaire order and prepares the literature-practice integration in RQ5.",
        "",
        "## 1. Opening framing and denominators",
        "",
        "- State that the primary survey results use S0, with denominators varying by routing.",
        "- Mention that percentages use the number of respondents who reached the relevant module and provided a substantive answer.",
        "- Avoid repeating the full QC procedure from methodology.",
        "",
        "## 2. Respondent profile and analytical coverage (RQ3)",
        "",
        "Purpose: establish who the practice-side evidence represents.",
        "",
        "Recommended artifacts:",
        "- Main text: one compact paragraph with role, experience, programming background, organisation size, and geography.",
        "- Optional main table: profile summary if the journal allows space.",
        "- Main figure: `survey_02_profile_distributions`.",
        "",
        "## 3. Approach exposure and use maturity (RQ3)",
        "",
        "Purpose: show which approaches practitioners have used, observed, or only know theoretically, and qualify adoption maturity.",
        "",
        "Recommended artifacts:",
        "- Main figure: `survey_03_exposure_by_approach`.",
        "- Main or appendix table: `12_Approach_Maturity_Summary` and `12_Hybrid_Maturity_Summary`.",
        "- Text should distinguish personal use, close observation, theoretical familiarity, and maturity.",
        "",
        "## 4. Lifecycle and project-context coverage (RQ3)",
        "",
        "Purpose: connect practice-side use to the SMS SDLC and project-context dimensions.",
        "",
        "Recommended artifacts:",
        "- Main figure: `survey_04_approach_lifecycle_heatmap`.",
        "- Main figure: `survey_05_approach_context_heatmap`.",
        "- Optional appendix tables: `12_Approach_Lifecycle_Summary`, `12_Approach_Context_Summary`, and hybrid equivalents.",
        "",
        "## 5. Approach-level evaluation profiles (RQ4)",
        "",
        "Purpose: synthesize practitioner ratings without claiming universal superiority.",
        "",
        "Recommended artifacts:",
        "- Main table: compact technical, organizational, governance-burden, validation, and overall-score profiles with denominators.",
        "- Supplementary figure: `survey_06_score_profile`, retained as an optional visual summary.",
        "- Appendix table: `03_Criterion_Summary` for criterion-level detail.",
        "",
        "## 6. Selection criteria and direct comparison (RQ4)",
        "",
        "Purpose: exploit the strongest cross-approach evidence from respondents eligible for direct comparison.",
        "",
        "Recommended artifacts:",
        "- Main figure: `survey_07_direct_winner_top`.",
        "- Main figure: `survey_08_direct_context_heatmap`.",
        "- Main table/text: `12_Direct_Importance_Summary` and fixed `11_Direct_Evidence_Basis`.",
        "- Report clearly that these results use direct-comparison denominators, not the full primary sample.",
        "",
        "## 7. Benefits, limitations, risks, validation, and governance (RQ4)",
        "",
        "Purpose: connect practitioner perceptions to SMS benefits/limitations/risks and to practice-side governance gaps.",
        "",
        "Recommended artifacts:",
        "- Main or appendix table: `13_Selected_Checkbox_Summary` for A2 benefits, A2 limitations/risks, A3 activities, A3 risks, and hybrid challenges.",
        "- Main text: prioritize categories that complement or qualify SMS findings.",
        "- Main/appendix figure: `survey_09_governance_controls_top`.",
        "- Main or appendix table: `11_Governance_Policy_Summary`, `12_Sensitive_Info_Summary`, `12_Adoption_Conditions_Summary`.",
        "",
        "## 8. Hybrid development patterns and trade-offs (RQ3/RQ4)",
        "",
        "Purpose: treat A4 as combinations H1-H4 rather than as a single undifferentiated category.",
        "",
        "Recommended artifacts:",
        "- Main figure: `survey_10_hybrid_usage`.",
        "- Main figure: `survey_11_hybrid_effects`.",
        "- Main figure: `survey_12_hybrid_responsibility`.",
        "- Supporting table: `05_Hybrid_Contribution` or selected top rows only if the denominators are sufficient.",
        "",
        "## 9. Future use and overall recommendation (RQ4/RQ5 bridge)",
        "",
        "Purpose: close the survey section by showing practitioner expectations and decision posture.",
        "",
        "Recommended artifacts:",
        "- Main figure: `survey_14_future_use_trend`.",
        "- Main figure: `survey_15_overall_recommendation`.",
        "- Main text: emphasize context-dependent selection and avoid interpreting recommendations as population prevalence.",
        "",
        "## 10. Inference and robustness",
        "",
        "Purpose: separate secondary repeated-measures inference from QC, coverage, weighting, and confidence sensitivity analyses.",
        "",
        "Recommended artifacts:",
        "- Main text/table: primary Friedman result and compact complete-case post-hoc contrasts from `06_Exploratory_Statistics`.",
        "- Main sensitivity table: fixed-sample dimension weighting from `06_Index_Weighting_Sensitivity` and `06_Index_Posthoc_Stability`.",
        "- Main text: coverage sensitivity and one concise QC-inclusion robustness statement using `10_Sensitivity_Conclusion`.",
        "- Supplementary figure: `survey_16_sensitivity_overall_scores`.",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def load_primary_dataframe(args: argparse.Namespace) -> tuple[pd.DataFrame, base.ColumnIndex]:
    responses_path = Path(args.responses) if args.responses else find_default_responses()
    responses_raw = base.read_table(responses_path, args.responses_sheet)
    qc_raw = base.read_optional_qc(Path(args.qc) if args.qc else None, args.qc_sheet, responses_path)
    responses_qc, _qc_summary = base.integrate_quality_control(
        responses_raw,
        qc_raw,
        args.valid_verdict_prefix,
        allow_no_qc=bool(getattr(args, "allow_no_qc", False)),
        min_match_rate=float(getattr(args, "min_qc_match_rate", DEFAULT_MIN_QC_MATCH_RATE)),
        allow_order_fallback=bool(getattr(args, "allow_order_fallback", False)),
    )
    primary = responses_qc.loc[responses_qc["qc_included_primary"].fillna(False).astype(bool)].copy()
    return primary, base.build_column_index(primary)


def summarize_pipe_multilabel(
    df: pd.DataFrame,
    group_cols: Sequence[str],
    value_col: str,
    allowed_values: Sequence[str],
    denominator_filter: pd.Series | None = None,
) -> pd.DataFrame:
    data = df.copy()
    if denominator_filter is not None:
        data = data.loc[denominator_filter].copy()
    rows: list[dict[str, Any]] = []
    for keys, group in data.groupby(list(group_cols), dropna=False):
        if not isinstance(keys, tuple):
            keys = (keys,)
        total = int(len(group))
        counts = {label: 0 for label in allowed_values}
        for value in group[value_col]:
            for label in clean_pipe_values(value):
                if label in counts:
                    counts[label] += 1
        for label, count in counts.items():
            row = {col: key for col, key in zip(group_cols, keys)}
            row.update({
                "category": label,
                "n": int(count),
                "denominator": total,
                "share": safe_share(count, total),
            })
            rows.append(row)
    return pd.DataFrame(rows)


def summarize_single_choice(
    df: pd.DataFrame,
    group_cols: Sequence[str],
    value_col: str,
    denominator_filter: pd.Series | None = None,
) -> pd.DataFrame:
    data = df.copy()
    if denominator_filter is not None:
        data = data.loc[denominator_filter].copy()
    rows: list[dict[str, Any]] = []
    for keys, group in data.groupby(list(group_cols), dropna=False):
        if not isinstance(keys, tuple):
            keys = (keys,)
        total = int(len(group))
        values = group[value_col].map(base.normalise_text)
        for answer, count in values[values.ne("")].value_counts().items():
            row = {col: key for col, key in zip(group_cols, keys)}
            row.update({
                "category": answer,
                "n": int(count),
                "denominator": total,
                "share": safe_share(count, total),
            })
            rows.append(row)
    return pd.DataFrame(rows)


def summarize_checkbox_question(
    df: pd.DataFrame,
    idx: base.ColumnIndex,
    qid: str,
    label: str,
    options: Sequence[str],
) -> pd.DataFrame:
    col = idx.scalar.get(qid)
    if not col:
        return pd.DataFrame()
    values = df[col].map(base.normalise_text)
    answered = values[values.ne("")]
    total = int(len(answered))
    counts = {option: 0 for option in options}
    unknown_counts: dict[str, int] = {}
    for value in answered:
        parsed = base.parse_checkbox(value, options)
        for option in parsed:
            if option in counts:
                counts[option] += 1
            else:
                unknown_counts[option] = unknown_counts.get(option, 0) + 1
    rows = [
        {
            "source_question": qid,
            "question_label": label,
            "option": option,
            "n": count,
            "respondents_answering": total,
            "share_of_answering": safe_share(count, total),
        }
        for option, count in counts.items()
    ]
    for option, count in sorted(unknown_counts.items()):
        rows.append({
            "source_question": qid,
            "question_label": label,
            "option": option,
            "n": count,
            "respondents_answering": total,
            "share_of_answering": safe_share(count, total),
        })
    return pd.DataFrame(rows).sort_values(["source_question", "n"], ascending=[True, False])


def summarize_direct_importance(direct_importance: pd.DataFrame) -> pd.DataFrame:
    if direct_importance.empty:
        return pd.DataFrame()
    rows: list[dict[str, Any]] = []
    for criterion, group in direct_importance.groupby("criterion", dropna=False):
        scores = pd.to_numeric(group["importance_score"], errors="coerce")
        scored = scores.dropna()
        rows.append({
            "criterion": criterion,
            "n_scored": int(scored.shape[0]),
            "mean_0_to_4": scored.mean(),
            "mean_1_to_5_for_reporting": (scored + 1).mean(),
            "median_0_to_4": scored.median(),
            "important_or_very_important_n": int((scored >= 3).sum()),
            "important_or_very_important_share": safe_share(int((scored >= 3).sum()), int(scored.shape[0])),
        })
    return pd.DataFrame(rows).sort_values("mean_0_to_4", ascending=False)




def as_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        result = float(value)
        return default if math.isnan(result) else result
    except Exception:
        return default


PROFILE_CATEGORY_LABELS = {
    "developer": "Developer",
    "business_or_citizen": "Business / citizen developer",
    "architect_or_lead": "Architect / lead",
    "qa_devops_security": "QA / DevOps / security",
    "educator_researcher": "Educator / researcher",
    "data_ai_engineer": "Data / AI engineer",
    "consultant_governance_manager": "Consultant / governance",
    "No professional experience, but practical academic/project experience": "Academic/project only",
    "Strong programming background": "Strong programming",
    "Moderate programming background": "Moderate programming",
    "Basic programming knowledge": "Basic programming",
    "Mainly LCNC, no-code, or business-user background": "LCNC/business-user",
    "Mainly management, research, education, or governance background": "Mgmt/research/governance",
    "Technology, software, or telecommunications": "Tech/software/telecom",
    "Professional services or consulting": "Professional services",
    "Banking, finance, or insurance": "Finance/insurance",
    "Healthcare or pharmaceutical": "Healthcare/pharma",
    "Manufacturing, automotive, or aerospace": "Manufacturing/aerospace",
    "Public sector or administration": "Public sector",
    "Transport, logistics, energy, or utilities": "Transport/energy/utilities",
    "Retail, or e-commerce": "Retail/e-commerce",
    "Large: 250 to 4,999": "Large: 250-4,999",
    "Very large: 5,000 or more": "Very large: 5,000+",
    "Independent or micro-organisation: 1 to 9 people": "Independent/micro",
}


PROFILE_VARIABLE_LABELS = {
    "profile_segment": "Profile segment",
    "experience": "Experience",
    "programming_background": "Programming background",
    "sector": "Sector",
    "organisation_size": "Organisation size",
    "region": "Region",
}


PROFILE_PANEL_MAX_CATEGORIES = {
    "profile_segment": 8,
    "experience": 6,
    "programming_background": 5,
    "sector": 6,
    "organisation_size": 5,
    "region": 5,
}


def profile_category_label(value: Any) -> str:
    text = str(value)
    if text in PROFILE_CATEGORY_LABELS:
        return PROFILE_CATEGORY_LABELS[text]
    text = text.replace("_or_", " / ").replace("_", " ")
    return text[:1].upper() + text[1:]






















































def write_assets_index(
    output_dir: Path,
    records: Sequence[tuple[str, list[Path], str]],
    audit_path: Path,
    plan_path: Path,
) -> Path:
    reports = output_dir / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    path = reports / "survey_results_assets_index.md"
    lines = [
        "# Survey Results Artifact Index",
        "",
        f"- Questionnaire reporting audit: `{display_path(audit_path)}`",
        f"- Survey Results section plan: `{display_path(plan_path)}`",
        "- Tables: `survey-results/tables/*.csv`",
        "- Article workbook: `survey-results/article_results.xlsx`",
        "- Figures: article-facing PDF, SVG, and PNG files listed below in `survey-results/figures/`",
        "- Figure generation: direct Matplotlib rendering from the CSV tables produced by this script.",
        "",
        "## Figures",
        "",
        "| Figure | Message | PDF | SVG | PNG |",
        "| --- | --- | --- | --- | --- |",
    ]
    for slug, outputs, message in records:
        by_suffix = {path.suffix: path for path in outputs}
        pdf = by_suffix.get(".pdf")
        svg = by_suffix.get(".svg")
        png = by_suffix.get(".png")
        lines.append(
            "| "
            + " | ".join([
                slug,
                message.replace("|", "\\|"),
                f"`{display_path(pdf)}`" if pdf else "",
                f"`{display_path(svg)}`" if svg else "",
                f"`{display_path(png)}`" if png else "",
            ])
            + " |"
        )
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


write_table = canonical_reporting_tables.write_table
add_reporting_summaries = canonical_reporting_tables.add_reporting_summaries
def build_figures(output_dir: Path, extra_tables: Mapping[str, pd.DataFrame]):
    """Load figure orchestration only when artifact generation is requested."""

    from .figures import build_figures as render_figures

    return render_figures(output_dir, extra_tables)


def run(args: argparse.Namespace) -> int:
    output_dir = Path(args.output_dir).resolve()
    validate_runtime_defaults(
        min_qc_match_rate=float(getattr(args, "min_qc_match_rate", DEFAULT_MIN_QC_MATCH_RATE)),
        q90_min_weight_n=int(getattr(args, "q90_min_weight_n", DEFAULT_Q90_MIN_WEIGHT_N)),
        q90_min_score_coverage=float(getattr(args, "q90_min_score_coverage", DEFAULT_Q90_MIN_SCORE_COVERAGE)),
        small_cell_threshold=int(getattr(args, "small_cell_threshold", DEFAULT_SMALL_CELL_THRESHOLD)),
    )
    configure_public_small_cell_threshold(int(getattr(args, "small_cell_threshold", DEFAULT_SMALL_CELL_THRESHOLD)))
    output_dir.mkdir(parents=True, exist_ok=True)
    configure_file_logger(LOGGER, output_dir / "logs", __file__)
    log_event(
        LOGGER,
        logging.INFO,
        "Survey results build started",
        output_dir=str(output_dir),
        questionnaire=str(args.questionnaire),
        qc_sheet=args.qc_sheet,
        valid_verdict_prefix=args.valid_verdict_prefix,
    )

    try:
        responses_path = Path(args.responses).resolve() if args.responses else find_default_responses()
        log_event(LOGGER, logging.INFO, "Resolved survey response workbook", responses=str(responses_path))

        pipeline_args = SimpleNamespace(
            responses=str(responses_path),
            qc=args.qc,
            responses_sheet=args.responses_sheet,
            qc_sheet=args.qc_sheet,
            valid_verdict_prefix=args.valid_verdict_prefix,
            output_dir=str(output_dir),
            small_cell_threshold=args.small_cell_threshold,
            allow_no_qc=bool(getattr(args, "allow_no_qc", False)),
            min_qc_match_rate=float(getattr(args, "min_qc_match_rate", DEFAULT_MIN_QC_MATCH_RATE)),
            allow_order_fallback=bool(getattr(args, "allow_order_fallback", False)),
            allow_readiness_failures=bool(getattr(args, "allow_readiness_failures", False)),
            q90_min_weight_n=int(getattr(args, "q90_min_weight_n", DEFAULT_Q90_MIN_WEIGHT_N)),
            q90_min_score_coverage=float(getattr(args, "q90_min_score_coverage", DEFAULT_Q90_MIN_SCORE_COVERAGE)),
            return_internal=True,
        )
        sheets = article.run_article_pipeline(pipeline_args)
        log_event(LOGGER, logging.INFO, "Article-result pipeline completed", sheet_count=len(sheets))

        metadata = extract_questionnaire_metadata(Path(args.questionnaire))
        log_event(LOGGER, logging.INFO, "Questionnaire metadata extracted", question_count=len(metadata))

        primary_df, idx = load_primary_dataframe(args)
        log_event(LOGGER, logging.INFO, "Primary dataframe loaded", primary_n=int(primary_df.shape[0]))
        extra_tables = add_reporting_summaries(
            sheets,
            primary_df,
            idx,
            metadata,
            output_dir,
        )
        log_event(LOGGER, logging.INFO, "Reporting-specific summaries added", extra_table_count=len(extra_tables))
        expected_table_names = exportable_table_names(sheets) | exportable_table_names(extra_tables)
        registered_table_names = load_output_registry().expected_public_tables("tables")
        if expected_table_names != registered_table_names:
            raise RuntimeError(
                "Output registry mismatch: "
                f"missing={sorted(registered_table_names - expected_table_names)}, "
                f"unregistered={sorted(expected_table_names - registered_table_names)}"
            )
        clean_public_outputs(output_dir, expected_table_names)
        combined_tables = dict(sheets)
        combined_tables.update(extra_tables)
        manifest_path, privacy_audit_path = write_privacy_reports(output_dir, combined_tables)
        log_event(
            LOGGER,
            logging.INFO,
            "Privacy manifest and audit reports written",
            manifest=str(manifest_path),
            privacy_audit=str(privacy_audit_path),
        )

        records = build_figures(output_dir, extra_tables)
        registry_csv, registry_markdown = write_output_registry_index(output_dir)
        log_event(LOGGER, logging.INFO, "Figure and artifact registries generated", figure_count=len(records), registry_csv=str(registry_csv), registry_markdown=str(registry_markdown))

        print(f"Survey Results package written to: {output_dir}")
        print(f"Figures generated: {len(records)}")
        manifest_path = write_run_manifest(
            output_dir,
            project_root=PACKAGE_ROOT,
            command="build",
            inputs={
                "responses": responses_path,
                "qc": Path(args.qc) if args.qc else None,
                "questionnaire": Path(args.questionnaire),
            },
            configuration={
                "responses_sheet": args.responses_sheet,
                "qc_sheet": args.qc_sheet,
                "valid_verdict_prefix": args.valid_verdict_prefix,
                "small_cell_threshold": args.small_cell_threshold,
                "min_qc_match_rate": float(getattr(args, "min_qc_match_rate", DEFAULT_MIN_QC_MATCH_RATE)),
                "allow_no_qc": bool(getattr(args, "allow_no_qc", False)),
                "allow_order_fallback": bool(getattr(args, "allow_order_fallback", False)),
                "allow_readiness_failures": bool(getattr(args, "allow_readiness_failures", False)),
            },
            randomization={"bootstrap_iterations": article.BOOTSTRAP_ITERATIONS, "bootstrap_seed": article.BOOTSTRAP_SEED},
        )
        log_event(LOGGER, logging.INFO, "Run provenance manifest written", manifest=str(manifest_path))
        log_event(LOGGER, logging.INFO, "Survey results build completed", output_dir=str(output_dir), figure_count=len(records))
        return 0
    except Exception as exc:
        log_exception(LOGGER, "Survey results build failed", output_dir=str(output_dir), error=repr(exc))
        raise


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate the complete Survey Results reporting package from the original merged survey workbook."
    )
    parser.add_argument("--responses", default=None, help="Merged survey response workbook. Defaults to the SMS-informed workbook in the package data directory.")
    parser.add_argument("--qc", default=None, help="Optional separate quality-control workbook or CSV. By default, the QC sheet inside the response workbook is used.")
    parser.add_argument("--responses-sheet", default=None, help="Worksheet containing Google Forms responses.")
    parser.add_argument("--qc-sheet", default="Quality Control", help="Worksheet containing quality-control rows.")
    parser.add_argument("--valid-verdict-prefix", default="Retain", help="QC verdict prefix retained in the primary analysis.")
    parser.add_argument("--allow-no-qc", action="store_true", help="Explicitly permit an exploratory run without QC.")
    parser.add_argument("--min-qc-match-rate", type=float, default=DEFAULT_MIN_QC_MATCH_RATE, help="Minimum accepted QC-to-response match rate.")
    parser.add_argument("--allow-order-fallback", action="store_true", help="Permit explicit row-order QC matching as a last resort.")
    parser.add_argument("--allow-readiness-failures", action="store_true", help="Write article outputs despite failed readiness checks.")
    parser.add_argument("--questionnaire", default=str(DEFAULT_QUESTIONNAIRE), help="Google Apps Script questionnaire source.")
    parser.add_argument(
        "--small-cell-threshold",
        type=int,
        default=DEFAULT_SMALL_CELL_THRESHOLD,
        help="Optional minimum subgroup n for public display; 1 disables small-cell suppression (default).",
    )
    parser.add_argument("--q90-min-weight-n", type=int, default=DEFAULT_Q90_MIN_WEIGHT_N, help="Minimum Q90 respondents required before a criterion receives an empirical weight.")
    parser.add_argument("--q90-min-score-coverage", type=float, default=DEFAULT_Q90_MIN_SCORE_COVERAGE, help="Minimum mapped Q90 weight coverage required to emit a Q90-weighted score.")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR), help="Output directory for all generated survey-result artifacts.")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    return run(parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
