"""Create SMS-aligned reporting artefacts for the practitioner survey.

The raw Google Forms export and QC outputs are left untouched. This script
creates a reporting layer that maps survey labels to the article taxonomy used
for the SMS: A1/A2/A3/A4 and H1/H2/H3/H4.
"""

from __future__ import annotations

import argparse
import csv
import shutil
from collections import defaultdict
from pathlib import Path
from typing import Iterable, Sequence

import openpyxl

from ..common import find_default_workbook, respondent_join_key, respondent_join_key_series
from ..config import load_config
from .figure_style import (
    APPROACH_COLORS,
    PALETTE,
    clean_axes,
    configure_matplotlib,
    pct_axis,
    save_mpl_figure,
    wrap_label,
)
from ..settings import get_project_root
from ..trace_logging import configure_file_logger, log_event, setup_file_logger


PROJECT_ROOT = get_project_root()
ROOT = PROJECT_ROOT / "survey-results" / "normalization"
ROOT.mkdir(parents=True, exist_ok=True)
TABLES_DIR = PROJECT_ROOT / "survey-results" / "tables"
DATA_DIR = PROJECT_ROOT / "data"
LOGGER = setup_file_logger("survey_reproducibility.reporting.normalize", PROJECT_ROOT, __file__)

_TERMINOLOGY = load_config("terminology")
APPROACHES = dict(_TERMINOLOGY["approaches"])
APPROACH_LABELS = {
    label: (code, APPROACHES[approach_key])
    for label, (code, approach_key) in _TERMINOLOGY["approach_labels"].items()
}
HYBRIDS = {label: tuple(values) for label, values in _TERMINOLOGY["hybrids"].items()}
CONTEXTS = dict(_TERMINOLOGY["contexts"])
STRATEGY_SPECIAL = {
    label: tuple(values)
    for label, values in _TERMINOLOGY["strategy_special"].items()
}

DIMENSIONS = {
    "technical": (
        "ED1",
        "Technical evaluation",
        "Technical Criteria",
        "Maps survey technical ratings to the SMS technical evaluation dimension.",
    ),
    "organisational": (
        "ED2",
        "Organizational and human evaluation",
        "Organizational Criteria; Human Criteria",
        "Maps survey organisational/human ratings to the SMS organizational and human dimensions.",
    ),
    "governance_burden": (
        "ED3",
        "Governance and risk burden",
        "Governance/Risk Criteria",
        "Maps survey burden ratings to SMS governance/risk concerns.",
    ),
    "governance_low_burden_score": (
        "ED3R",
        "Reverse governance-burden diagnostic",
        "Governance/Risk Criteria",
        "Diagnostic only; not included in the descriptive composite.",
    ),
    "validation_frequency": (
        "ED4A",
        "Validation frequency",
        "Governance/Risk Criteria; Technical Criteria",
        "Maps review/testing frequency to validation and testing governance.",
    ),
    "validation_practices": (
        "ED4B",
        "Validation practices",
        "Governance/Risk Criteria; Technical Criteria",
        "Maps validation practices to testing and acceptance governance.",
    ),
    "validation_score": (
        "ED4",
        "Validation score",
        "Governance/Risk Criteria; Technical Criteria",
        "Derived mean of validation frequency and validation practices.",
    ),
    "overall_balanced_score": (
        "EDX",
        "Overall descriptive index",
        "Researcher-defined descriptive index",
        "Within-survey descriptive synthesis using technical, organizational, and validation dimensions; not a validated scale or SMS taxonomy category.",
    ),
}

CRITERION_MAP = {
    "Productivity": [("TC14", "Development productivity")],
    "Development speed": [("TC15", "Development speed / time")],
    "Automation capability": [("TC16", "Automation capability")],
    "Output quality": [("TC13", "Code/output quality")],
    "Correctness": [("TC9", "Correctness")],
    "Reliability": [("TC4", "Reliability")],
    "Maintainability": [("TC5", "Maintainability")],
    "Scalability": [("TC2", "Scalability")],
    "Technical performance": [("TC1", "Performance")],
    "Security": [("TC3", "Security")],
    "Integration with existing systems": [("TC7", "Integration capability")],
    "Flexibility and customisation": [("TC11", "Flexibility/customization")],
    "Cost efficiency": [("OC1", "Cost")],
    "Accessibility for intended users": [("HC9", "Accessibility")],
    "Fit with available team skills": [("OC5", "Skills/training")],
    "Fit with organisational processes": [("OC8", "Process integration")],
    "Long-term ownership and control": [("OC4", "Governance")],
    "Compliance with organisational requirements": [
        ("OC10", "Compliance"),
        ("GC3", "Compliance/legal risk"),
    ],
    "Trust in the produced software artefacts": [("HC5", "Trust")],
    "Support for learning and skill development": [("HC12", "Skill development")],
    "Collaboration between technical and non-technical roles": [
        ("OC9", "Collaboration"),
        ("HC13", "Collaboration / role coordination"),
    ],
    "Developer or user satisfaction": [("HC3", "User satisfaction")],
    "Additional testing and validation": [
        ("TC17", "Testing / validation effort"),
        ("GC15", "Validation/testing governance risk"),
    ],
    "Formal governance and approval": [("GC11", "Governance/control burden")],
    "Human review and supervision": [("HC11", "Human supervision / oversight")],
    "Security and privacy controls": [("GC1", "Security risk"), ("GC2", "Privacy risk")],
    "Specialised training": [("OC5", "Skills/training")],
    "Validation frequency": [
        ("TC17", "Testing / validation effort"),
        ("GC15", "Validation/testing governance risk"),
    ],
    "Validation practices": [
        ("TC17", "Testing / validation effort"),
        ("GC15", "Validation/testing governance risk"),
    ],
}

B_LABELS = {
    "B1": "Faster development",
    "B3": "Improved accessibility for non-programmers",
    "B4": "Increased productivity",
    "B5": "Improved code/output quality",
    "B9": "Easier prototyping",
    "B10": "Better collaboration",
    "B11": "Improved correctness",
    "B12": "Better maintainability / ownership",
    "B13": "Better security / compliance",
    "B18": "Learning support / skill development",
    "B19": "Better governance / auditability",
    "B20": "Better integration / interoperability",
    "B21": "Automation of development tasks",
}

L_LABELS = {
    "L2": "Platform dependency",
    "L3": "Limited scalability",
    "L5": "Poor maintainability",
    "L6": "Low flexibility",
    "L7": "Need for technical expertise",
    "L9": "Integration difficulty",
    "L10": "Immature tooling",
    "L13": "High testing / validation burden",
    "L15": "Limited transparency / explainability",
    "L16": "High cost / resource / energy demand",
}

R_LABELS = {
    "R1": "Security vulnerability",
    "R2": "Privacy leakage",
    "R3": "Incorrect generated output",
    "R4": "Hallucination",
    "R5": "Over-reliance on automation",
    "R6": "Vendor lock-in",
    "R8": "Compliance risk",
    "R9": "Bias/fairness issue",
    "R10": "Loss of human control",
    "R11": "Low code/output quality",
    "R13": "Maintainability debt",
    "R14": "Integration failure",
    "R16": "Intellectual-property risk",
    "R17": "Traceability/accountability gap",
    "R20": "Cost / energy / resource risk",
    "R21": "Skill degradation / deskilling risk",
}

SURVEY_SPECIFIC_LABELS = {
    "S-L1": "Development time burden",
    "S-L2": "Documentation burden",
    "S-L3": "Security/compliance effort",
    "S-L4": "Coordination or team-scaling difficulty",
    "S-L5": "Governance complexity",
    "S-R1": "Prototype-to-production transition risk",
}

ALIGNMENT_STATUS_BY_SCOPE = {
    "exact_sms": "sms_aligned",
    "near_sms": "sms_near_match",
    "survey_specific": "survey_practice_specific",
    "article_reporting_dimension": "article_reporting_only",
    "not_mapped": "not_mapped_or_excluded",
}

REPORTING_TREATMENT_BY_SCOPE = {
    "exact_sms": "Use for SMS-survey convergence/divergence analysis.",
    "near_sms": "Use as qualified near-SMS evidence; interpret the mapping boundary explicitly.",
    "survey_specific": "Retain as a practice-side category and candidate practice-driven gap.",
    "article_reporting_dimension": "Use for descriptive survey reporting; do not treat as an extracted SMS category.",
    "not_mapped": "Exclude from normalized counts; retain only for traceability of survey options.",
}


def alignment_status(mapping_scope: object) -> str:
    """Return the reviewer-facing alignment class for one mapping scope."""

    return ALIGNMENT_STATUS_BY_SCOPE.get(str(mapping_scope), "not_mapped_or_excluded")


def reporting_treatment(mapping_scope: object) -> str:
    """Return how a normalized survey item should be used in the article."""

    return REPORTING_TREATMENT_BY_SCOPE.get(
        str(mapping_scope),
        "Exclude from normalized counts; retain only for traceability of survey options.",
    )


def with_alignment(row: dict[str, object], mapping_scope: object) -> dict[str, object]:
    """Attach mapping scope, alignment status, and reporting treatment."""

    row["mapping_scope"] = str(mapping_scope)
    row["alignment_status"] = alignment_status(mapping_scope)
    row["reporting_treatment"] = reporting_treatment(mapping_scope)
    return row


def blr(code: str, mapping_scope: str = "exact_sms") -> tuple[str, str, str, str]:
    if code.startswith("B"):
        return "Benefit", code, B_LABELS[code], mapping_scope
    if code.startswith("L"):
        return "Limitation", code, L_LABELS[code], mapping_scope
    if code.startswith("R"):
        return "Risk", code, R_LABELS[code], mapping_scope
    return "Survey-specific challenge", code, SURVEY_SPECIFIC_LABELS[code], mapping_scope


BLR_QUESTION_CONFIG = {
    "Q23": {
        "approach": "A1",
        "question_label": "Traditional-development challenges",
        "denominator_approach": "A1",
        "options": {
            "Long development time": [blr("S-L1", "survey_specific")],
            "High development or maintenance cost": [blr("L16", "near_sms")],
            "High technical-skill requirements": [blr("L7")],
            "Maintenance complexity": [blr("L5", "near_sms"), blr("R13", "near_sms")],
            "Integration complexity": [blr("L9", "near_sms")],
            "Limited availability of qualified developers": [blr("L7", "near_sms")],
            "Documentation burden": [blr("S-L2", "survey_specific")],
            "Security or compliance effort": [blr("S-L3", "survey_specific")],
            "Difficulty coordinating or scaling the development team": [blr("S-L4", "survey_specific")],
            "No major challenge observed": [],
            "Other": [],
        },
    },
    "Q39": {
        "approach": "A2",
        "question_label": "LCNC-specific benefits",
        "denominator_approach": "A2",
        "options": {
            "Rapid prototyping through visual or configuration-based development": [blr("B9")],
            "Faster application development and delivery": [blr("B1")],
            "Reduced need for advanced programming skills": [blr("B3")],
            "Greater participation of business users or citizen developers": [blr("B3")],
            "Workflow and business-process automation": [blr("B21")],
            "Better collaboration between IT and business teams": [blr("B10")],
            "Easier standardisation of common application patterns": [blr("B12", "near_sms")],
            "No LCNC-specific benefit observed": [],
            "Other": [],
        },
    },
    "Q40": {
        "approach": "A2",
        "question_label": "LCNC-specific limitations or risks",
        "denominator_approach": "A2",
        "options": {
            "Vendor lock-in": [blr("R6")],
            "Platform or licence cost": [blr("L16"), blr("R20", "near_sms")],
            "Limited customisation": [blr("L6")],
            "Performance or scalability limitations": [blr("L3")],
            "Integration difficulties": [blr("L9"), blr("R14", "near_sms")],
            "Security or compliance concerns": [blr("R1"), blr("R8")],
            "Data privacy concerns": [blr("R2")],
            "Bias or unfair automated decisions": [blr("R9")],
            "Limited control over generated code or platform logic": [blr("R10")],
            "Long-term maintenance difficulty": [blr("R13")],
            "Unclear ownership between IT and business users": [blr("R17")],
            "Difficulty moving prototypes into production": [blr("S-R1", "survey_specific")],
            "No major LCNC-specific limitation observed": [],
            "Other": [],
        },
    },
    "Q58": {
        "approach": "A3",
        "question_label": "GenAI-specific risks or challenges",
        "denominator_approach": "A3",
        "options": {
            "Hallucinated or incorrect outputs": [blr("R3"), blr("R4")],
            "Security vulnerabilities": [blr("R1")],
            "Privacy or confidential-data leakage": [blr("R2")],
            "Bias or unfair outputs": [blr("R9")],
            "Limited transparency or explainability": [blr("L15")],
            "Inconsistent output quality": [blr("R11")],
            "Verification burden": [blr("L13")],
            "Difficulty understanding generated code": [blr("L15", "near_sms")],
            "Copyright, licence, or intellectual-property concerns": [blr("R16")],
            "Overdependence on AI tools": [blr("R5")],
            "Reduced independent problem-solving": [blr("R21", "near_sms")],
            "Technical-skill degradation": [blr("R21")],
            "Maintenance complexity": [blr("R13", "near_sms")],
            "No major GenAI-specific risk observed": [],
            "Other": [],
        },
    },
    "Q78": {
        "approach": "A4",
        "question_label": "Hybrid-specific challenges",
        "denominator_approach": "A4",
        "options": {
            "Integration complexity": [blr("L9"), blr("R14", "near_sms")],
            "Tool interoperability": [blr("L9", "near_sms")],
            "Governance complexity": [blr("S-L5", "survey_specific")],
            "Responsibility ambiguity": [blr("R17")],
            "Quality-assurance difficulty": [blr("L13"), blr("R14", "near_sms")],
            "Security or privacy concerns": [blr("R1"), blr("R2")],
            "Bias inherited from automated or AI components": [blr("R9")],
            "Maintenance difficulty": [blr("R13")],
            "Lack of standards": [blr("L10", "near_sms")],
            "Coordination between technical and non-technical users": [blr("S-L4", "survey_specific")],
            "Difficulty moving prototypes into production": [blr("S-R1", "survey_specific")],
            "No major hybrid-specific challenge observed": [],
            "Other": [],
        },
    },
}

HYBRID_BENEFIT_MAP = {
    "Faster delivery and productivity": [blr("B1"), blr("B4")],
    "Better quality and correctness": [blr("B5"), blr("B11")],
    "Better maintainability": [blr("B12")],
    "Better security or compliance": [blr("B13")],
    "Better integration and flexibility": [blr("B20")],
    "Better accessibility, learning, or collaboration": [blr("B3"), blr("B18"), blr("B10")],
    "Better governance or technical control": [blr("B19")],
}


def truthy(value: object) -> bool:
    return str(value).strip().lower() in {"true", "1", "yes", "y"}


def read_csv(name: str) -> list[dict[str, str]]:
    with (TABLES_DIR / name).open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(name: str, rows: list[dict[str, object]], fields: list[str]) -> None:
    with (ROOT / name).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def relative_artifact_path(path: Path) -> str:
    """Return a stable package-relative path when possible."""

    try:
        return path.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def pct(value: str) -> str:
    return f"{float(value) * 100:.1f}%"


def rounded(value: str, digits: int = 2) -> str:
    return f"{float(value):.{digits}f}"


def find_source_workbook() -> Path:
    return find_default_workbook(
        DATA_DIR,
        exclude_names=("article_results.xlsx", "survey_analysis_results.xlsx"),
    )


def primary_respondent_ids() -> set[str]:
    """Read primary respondent IDs from the workbook QC sheet.

    Identifier convention is detected once for the complete column, preventing
    numeric response-order IDs from being confused with spreadsheet row IDs.
    """

    workbook = openpyxl.load_workbook(find_source_workbook(), read_only=True, data_only=True)
    try:
        qc_sheet = next((ws for ws in workbook.worksheets if "quality" in ws.title.lower()), None)
        if qc_sheet is None:
            raise ValueError("The source workbook must contain a Quality Control sheet for normalization.")
        rows = qc_sheet.iter_rows(values_only=True)
        headers = [str(value).strip() if value is not None else "" for value in next(rows)]
        try:
            respondent_index = headers.index("Respondent ID")
        except ValueError as exc:
            raise ValueError("The Quality Control sheet must contain 'Respondent ID'.") from exc
        primary_index = headers.index("Primary inclusion") if "Primary inclusion" in headers else None
        state_index = headers.index("Analysis state") if "Analysis state" in headers else None
        if primary_index is None and state_index is None:
            raise ValueError("The Quality Control sheet must contain 'Primary inclusion' or 'Analysis state'.")

        records = list(rows)
        identifiers = [values[respondent_index] for values in records]
        keys = respondent_join_key_series(identifiers)
        ids: set[str] = set()
        for values, respondent_key in zip(records, keys.tolist()):
            if not respondent_key:
                continue
            included = (
                truthy(values[primary_index])
                if primary_index is not None
                else str(values[state_index] or "").strip().startswith("Retain")
            )
            if included:
                ids.add(respondent_key)
        return ids
    finally:
        workbook.close()


def source_rows_by_respondent_id() -> dict[str, dict[str, object]]:
    workbook = openpyxl.load_workbook(
        find_source_workbook(), read_only=True, data_only=True
    )
    try:
        worksheet = workbook.worksheets[0]
        headers = [
            str(cell.value).strip() if cell.value is not None else ""
            for cell in next(worksheet.iter_rows(min_row=1, max_row=1))
        ]
        try:
            respondent_id_index = headers.index("Respondent ID")
        except ValueError as exc:
            raise ValueError("The source workbook must contain a 'Respondent ID' column.") from exc

        values_rows = list(worksheet.iter_rows(min_row=2, values_only=True))
        keys = respondent_join_key_series([values[respondent_id_index] for values in values_rows])
        rows: dict[str, dict[str, object]] = {}
        for values, respondent_key in zip(values_rows, keys.tolist()):
            if not respondent_key:
                continue
            rows[respondent_key] = {
                header: values[index] if index < len(values) else None
                for index, header in enumerate(headers)
                if header
            }
        return rows
    finally:
        workbook.close()


def column_for_qid(row: dict[str, object], qid: str) -> str:
    prefix = f"{qid}."
    for header in row:
        if header.startswith(prefix):
            return header
    raise KeyError(f"Could not find a source column for {qid}.")


def columns_for_qid(row: dict[str, object], qid: str) -> list[str]:
    """Return all scalar/grid columns associated with a question ID."""

    prefix = f"{qid}."
    return [header for header in row if header.startswith(prefix)]


def grid_row_label(header: str) -> str:
    """Extract the final bracketed row label from a Google Forms grid header."""

    import re

    match = re.search(r"\[([^\]]+)\]\s*$", header)
    return match.group(1).strip() if match else ""


def parse_known_options(value: object, known_options: Iterable[str]) -> list[str]:
    if value is None:
        return []
    text = str(value).strip()
    if not text:
        return []
    return [option for option in known_options if option and option in text]


def detailed_denominators() -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    try:
        rows = read_csv("02_Primary_Exposure.csv")
    except FileNotFoundError:
        rows = []
    if rows:
        for row in rows:
            if truthy(row.get("detailed_experience", "")):
                counts[row["approach"]] += 1
        return dict(counts)

    detailed_states = {"used_recent", "used_past", "observed"}
    for row in read_csv("02_Exposure_Summary.csv"):
        if row.get("experience_state") in detailed_states:
            counts[row["approach"]] += int(float(row["n"]))
    return dict(counts)


def normalized_strategy(raw: str) -> tuple[str, str, str]:
    if raw in HYBRIDS:
        code, label, parent = HYBRIDS[raw]
        return code, label, parent
    if raw in APPROACH_LABELS:
        code, label = APPROACH_LABELS[raw]
        return code, label, label
    if raw in STRATEGY_SPECIAL:
        code, label = STRATEGY_SPECIAL[raw]
        return code, label, label
    return "", raw, ""


def strategy_mapping_scope(strategy_code: str) -> str:
    """Classify direct-recommendation strategy codes for integration use."""

    if strategy_code in APPROACHES or strategy_code in {item[0] for item in HYBRIDS.values()}:
        return "exact_sms"
    if strategy_code in {"CTX", "EQ"}:
        return "survey_specific"
    return "not_mapped"


def build_crosswalk() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for raw, (code, label) in APPROACH_LABELS.items():
        rows.append(
            with_alignment(
                {
                "source_area": "approach_or_base_strategy",
                "survey_label": raw,
                "normalized_code": code,
                "normalized_label": label,
                "normalized_parent": label,
                "notes": "Mapped to SMS primary approach taxonomy.",
                },
                "exact_sms",
            )
        )
    for raw, (code, label, parent) in HYBRIDS.items():
        rows.append(
            with_alignment(
                {
                "source_area": "hybrid_combination",
                "survey_label": raw,
                "normalized_code": code,
                "normalized_label": label,
                "normalized_parent": parent,
                "notes": "Mapped to SMS hybrid-combination taxonomy.",
                },
                "exact_sms",
            )
        )
    for raw, label in CONTEXTS.items():
        rows.append(
            with_alignment(
                {
                "source_area": "project_context",
                "survey_label": raw,
                "normalized_code": label.split()[0],
                "normalized_label": label,
                "normalized_parent": "Project context",
                "notes": "Mapped to SMS project-context taxonomy.",
                },
                "exact_sms",
            )
        )
    for row in build_dimension_crosswalk():
        rows.append(
            with_alignment(
                {
                "source_area": row["source_area"],
                "survey_label": row["survey_field"],
                "normalized_code": row["normalized_code"],
                "normalized_label": row["normalized_label"],
                "normalized_parent": row["normalized_parent"],
                "notes": row["notes"],
                },
                row["mapping_scope"],
            )
        )
    for row in build_blr_crosswalk():
        rows.append(
            with_alignment(
                {
                "source_area": row["source_area"],
                "survey_label": row["survey_option"],
                "normalized_code": row["normalized_code"],
                "normalized_label": row["normalized_label"],
                "normalized_parent": row["blr_type"],
                "notes": f"{row['qid']} {row['question_label']}; mapping_scope={row['mapping_scope']}.",
                },
                row["mapping_scope"],
            )
        )
    return rows


def build_dimension_crosswalk() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for survey_field, (code, label, parent, notes) in DIMENSIONS.items():
        rows.append(
            with_alignment(
                {
                "source_area": "score_dimension",
                "survey_field": survey_field,
                "normalized_code": code,
                "normalized_label": label,
                "normalized_parent": parent,
                "notes": notes,
                },
                "article_reporting_dimension",
            )
        )

    for criterion, normalized_items in CRITERION_MAP.items():
        for code, label in normalized_items:
            rows.append(
                with_alignment(
                    {
                    "source_area": "evaluation_criterion",
                    "survey_field": criterion,
                    "normalized_code": code,
                    "normalized_label": label,
                    "normalized_parent": "SMS evaluation criterion",
                    "notes": "Maps survey rating criterion to the closest SMS evaluation criterion.",
                    },
                    "near_sms",
                )
            )
    return rows


def build_blr_crosswalk() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for qid, config in BLR_QUESTION_CONFIG.items():
        for survey_option, normalized_items in config["options"].items():
            if not normalized_items:
                rows.append(
                    with_alignment(
                        {
                        "source_area": "closed_blr_item",
                        "qid": qid,
                        "question_label": config["question_label"],
                        "approach": config["approach"],
                        "survey_option": survey_option,
                        "blr_type": "Not mapped",
                        "normalized_code": "",
                        "normalized_label": "",
                        "denominator_basis": f"{config['denominator_approach']} detailed-experience respondents",
                        "notes": "Excluded from normalized B/L/R counts.",
                        },
                        "not_mapped",
                    )
                )
                continue
            for blr_type, code, label, mapping_scope in normalized_items:
                rows.append(
                    with_alignment(
                        {
                        "source_area": "closed_blr_item",
                        "qid": qid,
                        "question_label": config["question_label"],
                        "approach": config["approach"],
                        "survey_option": survey_option,
                        "blr_type": blr_type,
                        "normalized_code": code,
                        "normalized_label": label,
                        "denominator_basis": f"{config['denominator_approach']} detailed-experience respondents",
                        "notes": "Maps a closed survey option to the SMS B/L/R taxonomy or to a survey-specific practice-side challenge.",
                        },
                        mapping_scope,
                    )
                )

    for survey_option, normalized_items in HYBRID_BENEFIT_MAP.items():
        for blr_type, code, label, mapping_scope in normalized_items:
            rows.append(
                with_alignment(
                    {
                    "source_area": "hybrid_benefit_contribution",
                    "qid": "Q81",
                    "question_label": "Hybrid contribution to benefits",
                    "approach": "A4",
                    "survey_option": survey_option,
                    "blr_type": blr_type,
                    "normalized_code": code,
                    "normalized_label": label,
                    "denominator_basis": "A4 detailed-experience respondents",
                    "notes": "Maps hybrid contribution-benefit labels to SMS benefit codes; counts only substantive contributor selections.",
                    },
                    mapping_scope,
                )
            )
    return rows


def build_blr_long() -> list[dict[str, object]]:
    primary_ids = primary_respondent_ids()
    source_rows = source_rows_by_respondent_id()
    denominators = detailed_denominators()
    rows: list[dict[str, object]] = []

    for qid, config in BLR_QUESTION_CONFIG.items():
        sample_row = next(iter(source_rows.values()), {})
        column = column_for_qid(sample_row, qid)
        approach = config["approach"]
        denominator = denominators.get(config["denominator_approach"], 0)
        for respondent_id in sorted(primary_ids, key=lambda value: int(value) if value.isdigit() else value):
            source_row = source_rows.get(respondent_id)
            if not source_row:
                continue
            selected_options = parse_known_options(
                source_row.get(column), config["options"].keys()
            )
            for survey_option in selected_options:
                for blr_type, code, label, mapping_scope in config["options"][survey_option]:
                    rows.append(
                        with_alignment(
                            {
                            "respondent_id": respondent_id,
                            "source_area": "closed_blr_item",
                            "qid": qid,
                            "question_label": config["question_label"],
                            "approach": approach,
                            "normalized_approach_label": APPROACHES[approach],
                            "survey_option": survey_option,
                            "blr_type": blr_type,
                            "normalized_code": code,
                            "normalized_label": label,
                            "denominator_basis": f"{config['denominator_approach']} detailed-experience respondents",
                            "denominator": denominator,
                            "source_file": find_source_workbook().name,
                            },
                            mapping_scope,
                        )
                    )

    hybrid_denominator = denominators.get("A4", 0)
    sample_row = next(iter(source_rows.values()), {})
    contribution_columns = columns_for_qid(sample_row, "Q81")
    for respondent_id in sorted(primary_ids, key=lambda value: int(value) if value.isdigit() else value):
        source_row = source_rows.get(respondent_id)
        if not source_row:
            continue
        for column in contribution_columns:
            contributor = str(source_row.get(column) or "").strip()
            if not contributor or contributor == "Unable to assess":
                continue
            benefit = grid_row_label(column)
            for blr_type, code, label, mapping_scope in HYBRID_BENEFIT_MAP.get(benefit, []):
                rows.append(
                    with_alignment(
                        {
                        "respondent_id": respondent_id,
                        "source_area": "hybrid_benefit_contribution",
                        "qid": "Q81",
                        "question_label": "Hybrid contribution to benefits",
                        "approach": "A4",
                        "normalized_approach_label": APPROACHES["A4"],
                        "survey_option": benefit,
                        "blr_type": blr_type,
                        "normalized_code": code,
                        "normalized_label": label,
                        "denominator_basis": "A4 detailed-experience respondents",
                        "denominator": hybrid_denominator,
                        "source_file": find_source_workbook().name,
                        },
                        mapping_scope,
                    )
                )
    return rows


def build_blr_summary(long_rows: list[dict[str, object]]) -> list[dict[str, object]]:
    groups: dict[tuple[object, ...], dict[str, object]] = {}
    for row in long_rows:
        key = (
            row["source_area"],
            row["qid"],
            row["question_label"],
            row["approach"],
            row["normalized_approach_label"],
            row["survey_option"],
            row["blr_type"],
            row["normalized_code"],
            row["normalized_label"],
            row["mapping_scope"],
            row["denominator"],
        )
        if key not in groups:
            groups[key] = {"respondents": set()}
        groups[key]["respondents"].add(row["respondent_id"])

    rows: list[dict[str, object]] = []
    for key, aggregate in groups.items():
        (
            source_area,
            qid,
            question_label,
            approach,
            approach_label,
            survey_option,
            blr_type,
            code,
            label,
            mapping_scope,
            denominator,
        ) = key
        count = len(aggregate["respondents"])
        share = count / int(denominator) if int(denominator) else 0.0
        rows.append(
            with_alignment(
                {
                "source_area": source_area,
                "qid": qid,
                "question_label": question_label,
                "approach": approach,
                "normalized_approach_label": approach_label,
                "survey_option": survey_option,
                "blr_type": blr_type,
                "normalized_code": code,
                "normalized_label": label,
                "n_respondents": count,
                "denominator": denominator,
                "share": f"{share:.6f}",
                "share_percent": f"{share * 100:.1f}%",
                },
                mapping_scope,
            )
        )
    return sorted(
        rows,
        key=lambda row: (
            row["approach"],
            row["qid"],
            row["blr_type"],
            row["normalized_code"],
            row["survey_option"],
        ),
    )


def build_blr_by_code(long_rows: list[dict[str, object]]) -> list[dict[str, object]]:
    groups: dict[tuple[object, ...], dict[str, object]] = {}
    for row in long_rows:
        key = (
            row["approach"],
            row["normalized_approach_label"],
            row["blr_type"],
            row["normalized_code"],
            row["normalized_label"],
            row["mapping_scope"],
            row["denominator"],
        )
        if key not in groups:
            groups[key] = {"respondents": set(), "questions": set(), "options": set()}
        groups[key]["respondents"].add(row["respondent_id"])
        groups[key]["questions"].add(str(row["qid"]))
        groups[key]["options"].add(str(row["survey_option"]))

    rows: list[dict[str, object]] = []
    for key, aggregate in groups.items():
        (
            approach,
            approach_label,
            blr_type,
            code,
            label,
            mapping_scope,
            denominator,
        ) = key
        count = len(aggregate["respondents"])
        share = count / int(denominator) if int(denominator) else 0.0
        rows.append(
            with_alignment(
                {
                "approach": approach,
                "normalized_approach_label": approach_label,
                "blr_type": blr_type,
                "normalized_code": code,
                "normalized_label": label,
                "n_respondents": count,
                "denominator": denominator,
                "share": f"{share:.6f}",
                "share_percent": f"{share * 100:.1f}%",
                "source_questions": " | ".join(sorted(aggregate["questions"])),
                "source_options": " | ".join(sorted(aggregate["options"])),
                },
                mapping_scope,
            )
        )
    return sorted(
        rows,
        key=lambda row: (
            row["approach"],
            row["blr_type"],
            -int(row["n_respondents"]),
            row["normalized_code"],
        ),
    )


def build_summary(blr_by_code: list[dict[str, object]]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []

    for row in read_csv("02_Exposure_Summary.csv"):
        if row["experience_state"] != "__summary__":
            continue
        code = row["approach"]
        rows.append(
            with_alignment(
                {
                "section": "approach_exposure",
                "normalized_code": code,
                "normalized_label": APPROACHES[code],
                "metric": "personal_use",
                "n": row["n"],
                "denominator": row["total"],
                "value": pct(row["share"]),
                "source_file": "02_Exposure_Summary.csv",
                },
                "exact_sms",
            )
        )

    for row in read_csv("03_Score_Summary.csv"):
        if row["metric"] != "overall_balanced_score":
            continue
        code = row["approach"]
        rows.append(
            with_alignment(
                {
                "section": "approach_score",
                "normalized_code": code,
                "normalized_label": APPROACHES[code],
                "metric": "overall_balanced_score_mean",
                "n": row["n_respondents_with_score"],
                "denominator": row["n_respondents_with_score"],
                "value": rounded(row["mean"]),
                "source_file": "03_Score_Summary.csv",
                },
                "article_reporting_dimension",
            )
        )

    for row in read_csv("03_Score_Summary.csv"):
        if row["metric"] not in {
            "technical",
            "organisational",
            "governance_low_burden_score",
            "validation_score",
        }:
            continue
        code = row["approach"]
        dimension_code, dimension_label, _, _ = DIMENSIONS[row["metric"]]
        rows.append(
            with_alignment(
                {
                "section": "approach_dimension_score",
                "normalized_code": code,
                "normalized_label": APPROACHES[code],
                "metric": f"{dimension_code} {dimension_label}",
                "n": row["n_respondents_with_score"],
                "denominator": row["n_respondents_with_score"],
                "value": rounded(row["mean"]),
                "source_file": "03_Score_Summary.csv",
                },
                "article_reporting_dimension",
            )
        )

    for row in read_csv("05_Hybrid_Usage_Summary.csv"):
        code, label, _ = HYBRIDS[row["combination"]]
        rows.append(
            with_alignment(
                {
                "section": "hybrid_usage",
                "normalized_code": code,
                "normalized_label": label,
                "metric": "used_or_observed",
                "n": row["used_or_observed_n"],
                "denominator": row["n_primary_respondents"],
                "value": pct(row["used_or_observed_share"]),
                "source_file": "05_Hybrid_Usage_Summary.csv",
                },
                "exact_sms",
            )
        )

    for row in read_csv("04_Direct_Context_Share.csv"):
        strategy_code, strategy_label, _ = normalized_strategy(row["recommended_strategy"])
        rows.append(
            with_alignment(
                {
                "section": "context_recommendation",
                "normalized_code": strategy_code,
                "normalized_label": strategy_label,
                "metric": CONTEXTS.get(row["context"], row["context"]),
                "n": row["n"],
                "denominator": row["total"],
                "value": pct(row["share"]),
                "source_file": "04_Direct_Context_Share.csv",
                },
                strategy_mapping_scope(strategy_code),
            )
        )

    for row in blr_by_code:
        rows.append(
            with_alignment(
                {
                "section": "survey_blr",
                "normalized_code": row["normalized_code"],
                "normalized_label": row["normalized_label"],
                "metric": f"{row['approach']} {row['blr_type']} ({row['mapping_scope']})",
                "n": row["n_respondents"],
                "denominator": row["denominator"],
                "value": row["share_percent"],
                "source_file": "survey_blr_normalized_by_code.csv",
                },
                row["mapping_scope"],
            )
        )

    return rows


def build_sms_alignment_inventory(
    crosswalk: list[dict[str, object]],
    summary: list[dict[str, object]],
    blr_by_code: list[dict[str, object]],
) -> list[dict[str, object]]:
    """Build a single traceability table for SMS-survey integration."""

    rows: list[dict[str, object]] = []
    for row in crosswalk:
        rows.append(
            {
                "source_kind": "mapping_definition",
                "source_area": row["source_area"],
                "source_qid": "",
                "survey_label": row["survey_label"],
                "normalized_code": row["normalized_code"],
                "normalized_label": row["normalized_label"],
                "normalized_parent": row["normalized_parent"],
                "mapping_scope": row["mapping_scope"],
                "alignment_status": row["alignment_status"],
                "reporting_treatment": row["reporting_treatment"],
                "n": "",
                "denominator": "",
                "value": "",
                "source_file": "survey_normalized_reporting_crosswalk.csv",
                "notes": row["notes"],
            }
        )

    for row in summary:
        if row["section"] == "survey_blr":
            continue
        rows.append(
            {
                "source_kind": "observed_summary",
                "source_area": row["section"],
                "source_qid": "",
                "survey_label": row["metric"],
                "normalized_code": row["normalized_code"],
                "normalized_label": row["normalized_label"],
                "normalized_parent": row["section"],
                "mapping_scope": row["mapping_scope"],
                "alignment_status": row["alignment_status"],
                "reporting_treatment": row["reporting_treatment"],
                "n": row["n"],
                "denominator": row["denominator"],
                "value": row["value"],
                "source_file": row["source_file"],
                "notes": "Observed article-facing survey result.",
            }
        )

    for row in blr_by_code:
        rows.append(
            {
                "source_kind": "observed_blr_signal",
                "source_area": "survey_blr",
                "source_qid": row["source_questions"],
                "survey_label": row["source_options"],
                "normalized_code": row["normalized_code"],
                "normalized_label": row["normalized_label"],
                "normalized_parent": row["blr_type"],
                "mapping_scope": row["mapping_scope"],
                "alignment_status": row["alignment_status"],
                "reporting_treatment": row["reporting_treatment"],
                "n": row["n_respondents"],
                "denominator": row["denominator"],
                "value": row["share_percent"],
                "source_file": "survey_blr_normalized_by_code.csv",
                "notes": "Observed practitioner-selected B/L/R signal.",
            }
        )
    return rows


def build_practice_side_categories(
    summary: list[dict[str, object]],
    blr_by_code: list[dict[str, object]],
) -> list[dict[str, object]]:
    """Return observed survey-specific items to inspect as practice-driven gaps."""

    rows: list[dict[str, object]] = []
    for row in blr_by_code:
        if row["alignment_status"] != "survey_practice_specific":
            continue
        rows.append(
            {
                "source_area": "survey_blr",
                "source_qid": row["source_questions"],
                "approach": row["approach"],
                "survey_label": row["source_options"],
                "practice_side_category": row["normalized_label"],
                "practice_side_code": row["normalized_code"],
                "blr_type": row["blr_type"],
                "n": row["n_respondents"],
                "denominator": row["denominator"],
                "value": row["share_percent"],
                "reporting_treatment": row["reporting_treatment"],
                "candidate_gap_note": "Candidate practice-driven gap; compare against SMS evidence before claiming divergence.",
            }
        )

    for row in summary:
        if row["section"] == "survey_blr":
            continue
        if row["alignment_status"] != "survey_practice_specific":
            continue
        rows.append(
            {
                "source_area": row["section"],
                "source_qid": "",
                "approach": "",
                "survey_label": row["metric"],
                "practice_side_category": row["normalized_label"],
                "practice_side_code": row["normalized_code"],
                "blr_type": "",
                "n": row["n"],
                "denominator": row["denominator"],
                "value": row["value"],
                "reporting_treatment": row["reporting_treatment"],
                "candidate_gap_note": "Practice-side/contextual survey signal; compare against SMS evidence before claiming divergence.",
            }
        )
    return rows


def build_mapping_scope_summary(
    inventory: list[dict[str, object]],
) -> list[dict[str, object]]:
    """Summarize mapping status counts for reviewer-facing traceability."""

    groups: dict[tuple[str, str, str], dict[str, int]] = defaultdict(
        lambda: {"inventory_rows": 0, "observed_rows": 0}
    )
    for row in inventory:
        key = (
            str(row["mapping_scope"]),
            str(row["alignment_status"]),
            str(row["reporting_treatment"]),
        )
        groups[key]["inventory_rows"] += 1
        if str(row["source_kind"]).startswith("observed"):
            groups[key]["observed_rows"] += 1
    return [
        {
            "mapping_scope": mapping_scope,
            "alignment_status": status,
            "reporting_treatment": treatment,
            "inventory_rows": counts["inventory_rows"],
            "observed_rows": counts["observed_rows"],
        }
        for (mapping_scope, status, treatment), counts in sorted(groups.items())
    ]


NORMALIZATION_FIGURE_SLUGS = [
    "survey_norm_01_alignment_status",
    "survey_norm_02_practice_side_categories",
]

ALIGNMENT_ORDER = [
    "sms_aligned",
    "sms_near_match",
    "survey_practice_specific",
    "article_reporting_only",
    "not_mapped_or_excluded",
]

ALIGNMENT_LABELS = {
    "sms_aligned": "SMS-aligned",
    "sms_near_match": "Near-SMS",
    "survey_practice_specific": "Practice-side",
    "article_reporting_only": "Article-only",
    "not_mapped_or_excluded": "Not mapped",
}

ALIGNMENT_COLORS = {
    "sms_aligned": PALETTE["blue"],
    "sms_near_match": PALETTE["teal"],
    "survey_practice_specific": PALETTE["gold"],
    "article_reporting_only": PALETTE["purple"],
    "not_mapped_or_excluded": PALETTE["gray"],
}


def parse_percent(value: object) -> float:
    """Parse a percent string such as ``48.2%`` as a unit fraction."""

    text = str(value).strip().replace("%", "")
    if not text:
        return 0.0
    return float(text) / 100.0


def clean_normalization_figure_output() -> None:
    """Remove stale normalization figure outputs only."""

    figure_dir = ROOT / "figures"
    figure_dir.mkdir(parents=True, exist_ok=True)
    expected = set(NORMALIZATION_FIGURE_SLUGS)
    for pattern in ["survey_norm_*.pdf", "survey_norm_*.svg", "survey_norm_*.png"]:
        for path in figure_dir.glob(pattern):
            if path.stem in expected:
                continue
            try:
                path.unlink()
            except OSError:
                pass


def figure_alignment_status(
    plt: object,
    mapping_scope_summary: list[dict[str, object]],
) -> tuple[str, list[Path], str]:
    """Render observed normalized rows by alignment status."""

    by_status = {str(row["alignment_status"]): row for row in mapping_scope_summary}
    rows = [
        (
            status,
            int(by_status.get(status, {}).get("observed_rows", 0)),
            int(by_status.get(status, {}).get("inventory_rows", 0)),
        )
        for status in ALIGNMENT_ORDER
        if status in by_status
    ]
    rows = list(reversed(rows))
    slug = "survey_norm_01_alignment_status"
    fig, ax = plt.subplots(figsize=(7.10, 2.45), layout="constrained")
    y_positions = list(range(len(rows)))
    values = [observed for _status, observed, _inventory in rows]
    colors = [ALIGNMENT_COLORS[status] for status, _observed, _inventory in rows]
    ax.barh(y_positions, values, color=colors, edgecolor="none", height=0.58)
    ax.set_yticks(y_positions)
    ax.set_yticklabels([ALIGNMENT_LABELS[status] for status, _observed, _inventory in rows])
    ax.set_xlabel("Observed normalized survey-result rows")
    x_max = max(values or [1]) * 1.22
    ax.set_xlim(0, max(5, x_max))
    clean_axes(ax, keep_left=False, grid_axis="x")
    for y, (_status, observed, inventory) in enumerate(rows):
        ax.text(
            observed + max(x_max, 1) * 0.015,
            y,
            f"{observed} observed / {inventory} inventory",
            va="center",
            ha="left",
            fontsize=7.0,
            color=PALETTE["ink"],
            clip_on=False,
        )
    outputs = save_mpl_figure(plt, fig, ROOT, slug)
    return slug, outputs, "Observed normalized rows separated by SMS alignment, near match, practice-specific, article-only, and unmapped status."


def figure_practice_side_categories(
    plt: object,
    practice_side: list[dict[str, object]],
) -> tuple[str, list[Path], str]:
    """Render the most visible practice-side B/L/R categories."""

    candidates = [
        row
        for row in practice_side
        if row["source_area"] == "survey_blr"
    ]
    candidates = sorted(
        candidates,
        key=lambda row: (
            parse_percent(row["value"]),
            int(row["n"]),
            str(row["practice_side_category"]),
        ),
        reverse=True,
    )[:8]
    candidates = list(reversed(candidates))
    slug = "survey_norm_02_practice_side_categories"
    fig, ax = plt.subplots(figsize=(7.10, max(2.85, 0.40 * len(candidates) + 0.90)), layout="constrained")
    if not candidates:
        ax.set_visible(False)
        outputs = save_mpl_figure(plt, fig, ROOT, slug)
        return slug, outputs, "No practice-specific benefit, limitation, or risk category was observed in the normalized outputs."

    values = [parse_percent(row["value"]) for row in candidates]
    y_positions = list(range(len(candidates)))
    colors = [APPROACH_COLORS.get(str(row["approach"]), PALETTE["gold"]) for row in candidates]
    labels = [
        wrap_label(f"{row['practice_side_category']} ({row['approach']})", 38)
        for row in candidates
    ]
    ax.barh(y_positions, values, color=colors, edgecolor="none", height=0.58)
    ax.set_yticks(y_positions)
    ax.set_yticklabels(labels)
    ax.set_xlabel("Share of relevant detailed-experience respondents")
    x_max = min(1.0, max(values) + 0.14)
    ax.set_xlim(0, max(0.35, x_max))
    pct_axis(ax)
    clean_axes(ax, keep_left=False, grid_axis="x")
    for y, row in enumerate(candidates):
        value = values[y]
        ax.text(
            value + max(x_max, 0.35) * 0.015,
            y,
            f"{row['n']}/{row['denominator']} ({row['value']})",
            va="center",
            ha="left",
            fontsize=6.8,
            color=PALETTE["ink"],
            clip_on=False,
        )
    outputs = save_mpl_figure(plt, fig, ROOT, slug)
    return slug, outputs, "Most visible practice-specific categories retained as candidate gaps rather than forced into SMS codes."


def write_normalization_figure_index(
    records: list[tuple[str, list[Path], str]],
) -> Path:
    """Write a compact index for normalization-layer figures."""

    path = ROOT / "survey_normalized_figures_index.md"
    lines = [
        "# Normalized survey figures",
        "",
        "Generated by `survey-pipeline normalize` from the normalized survey–SMS alignment layer.",
        "",
        "| Figure | Main message | PDF | SVG | PNG |",
        "| --- | --- | --- | --- | --- |",
    ]
    for slug, outputs, message in records:
        by_suffix = {item.suffix: item for item in outputs}
        lines.append(
            "| "
            + " | ".join(
                [
                    slug,
                    str(message).replace("|", "\\|"),
                    f"`{relative_artifact_path(by_suffix.get('.pdf'))}`" if by_suffix.get(".pdf") else "",
                    f"`{relative_artifact_path(by_suffix.get('.svg'))}`" if by_suffix.get(".svg") else "",
                    f"`{relative_artifact_path(by_suffix.get('.png'))}`" if by_suffix.get(".png") else "",
                ]
            )
            + " |"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def build_normalization_figures(
    mapping_scope_summary: list[dict[str, object]],
    practice_side: list[dict[str, object]],
) -> list[tuple[str, list[Path], str]]:
    """Generate normalization-layer figures for SMS–survey integration."""

    clean_normalization_figure_output()
    plt, _linear_segmented_colormap, mpl_config = configure_matplotlib(ROOT)
    try:
        records = [
            figure_alignment_status(plt, mapping_scope_summary),
            figure_practice_side_categories(plt, practice_side),
        ]
    finally:
        plt.close("all")
        shutil.rmtree(mpl_config, ignore_errors=True)
    write_normalization_figure_index(records)
    return records


def write_notes(
    summary: list[dict[str, object]],
    blr_by_code: list[dict[str, object]],
    practice_side: list[dict[str, object]],
) -> None:
    top_exposure = [r for r in summary if r["section"] == "approach_exposure"]
    top_scores = [r for r in summary if r["section"] == "approach_score"]
    top_hybrid = [r for r in summary if r["section"] == "hybrid_usage"]
    lines = [
        "# Normalized survey reporting notes",
        "",
        "This layer maps survey labels to the SMS taxonomy without modifying the raw Google Forms export, the QC sheet, or the questionnaire script.",
        "",
        "It covers A1–A4, H1–H4, C0–C11, score dimensions, evaluation criteria, and closed-item benefit, limitation, and risk signals. Mapping scope is recorded as `exact_sms`, `near_sms`, `survey_specific`, `article_reporting_dimension`, or `not_mapped`.",
        "",
        "The inventory distinguishes `sms_aligned`, `sms_near_match`, `survey_practice_specific`, `article_reporting_only`, and `not_mapped_or_excluded`. Survey-specific categories remain explicit rather than being forced into the SMS taxonomy.",
        "",
        "## Approach exposure",
    ]
    for row in top_exposure:
        lines.append(
            f"- {row['normalized_code']} {row['normalized_label']}: {row['n']}/{row['denominator']} ({row['value']}) personal use."
        )
    lines.extend(["", "## Descriptive indices"])
    for row in top_scores:
        lines.append(
            f"- {row['normalized_code']} {row['normalized_label']}: mean {row['value']} (n={row['n']})."
        )
    lines.extend(["", "## Hybrid usage"])
    for row in top_hybrid:
        lines.append(
            f"- {row['normalized_code']} {row['normalized_label']}: {row['n']}/{row['denominator']} ({row['value']}) used or observed."
        )
    lines.extend(["", "## Strongest normalized benefit, limitation, and risk signals"])
    for row in sorted(
        blr_by_code,
        key=lambda item: (
            item["approach"],
            -int(item["n_respondents"]),
            item["normalized_code"],
        ),
    )[:16]:
        lines.append(
            f"- {row['approach']} {row['blr_type']} {row['normalized_code']} {row['normalized_label']}: {row['n_respondents']}/{row['denominator']} ({row['share_percent']}), scope={row['mapping_scope']}."
        )
    lines.extend(["", "## Practice-specific categories without direct SMS mapping"])
    for row in practice_side[:12]:
        lines.append(
            f"- {row['practice_side_code']} {row['practice_side_category']}: {row['n']}/{row['denominator']} ({row['value']}), source={row['source_area']}."
        )
    lines.extend(
        [
            "",
            "Interpretation: the survey and SMS share a reporting vocabulary, but the survey remains a practice and perception dataset. Normalized signals come from practitioner selections in closed items, not claims extracted from primary studies.",
            "",
        ]
    )
    (ROOT / "survey_normalized_reporting_notes.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="survey-pipeline normalize",
        description="Create SMS-aligned normalization artifacts for the practitioner survey."
    )
    parser.add_argument(
        "--tables-dir",
        type=Path,
        default=PROJECT_ROOT / "survey-results" / "tables",
        help="Directory containing the CSV tables produced by the pipeline.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "survey-results" / "normalization",
        help="Output directory for normalized crosswalks, summaries, and figures.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=PROJECT_ROOT / "data",
        help="Directory containing the source workbook used for internal identifier checks.",
    )
    parser.add_argument(
        "--log-dir",
        type=Path,
        default=PROJECT_ROOT / "survey-results" / "logs",
        help="Log directory when the command is run separately.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    global ROOT, TABLES_DIR, DATA_DIR

    args = parse_args(argv)
    ROOT = args.output_dir.resolve()
    TABLES_DIR = args.tables_dir.resolve()
    DATA_DIR = args.data_dir.resolve()
    ROOT.mkdir(parents=True, exist_ok=True)

    configure_file_logger(LOGGER, args.log_dir.resolve(), __file__)
    log_event(LOGGER, "INFO", "Survey normalization started", output_dir=str(ROOT), tables_dir=str(TABLES_DIR))
    crosswalk = build_crosswalk()
    write_csv(
        "survey_normalized_reporting_crosswalk.csv",
        crosswalk,
        [
            "source_area",
            "survey_label",
            "normalized_code",
            "normalized_label",
            "normalized_parent",
            "mapping_scope",
            "alignment_status",
            "reporting_treatment",
            "notes",
        ],
    )

    dimension_crosswalk = build_dimension_crosswalk()
    write_csv(
        "survey_dimension_crosswalk.csv",
        dimension_crosswalk,
        [
            "source_area",
            "survey_field",
            "normalized_code",
            "normalized_label",
            "normalized_parent",
            "mapping_scope",
            "alignment_status",
            "reporting_treatment",
            "notes",
        ],
    )

    blr_crosswalk = build_blr_crosswalk()
    write_csv(
        "survey_blr_crosswalk.csv",
        blr_crosswalk,
        [
            "source_area",
            "qid",
            "question_label",
            "approach",
            "survey_option",
            "blr_type",
            "normalized_code",
            "normalized_label",
            "mapping_scope",
            "alignment_status",
            "reporting_treatment",
            "denominator_basis",
            "notes",
        ],
    )

    blr_long = build_blr_long()
    public_blr_long = [
        {key: value for key, value in row.items() if key != "respondent_id"}
        for row in blr_long
    ]
    write_csv(
        "survey_blr_normalized_long.csv",
        public_blr_long,
        [
            "source_area",
            "qid",
            "question_label",
            "approach",
            "normalized_approach_label",
            "survey_option",
            "blr_type",
            "normalized_code",
            "normalized_label",
            "mapping_scope",
            "alignment_status",
            "reporting_treatment",
            "denominator_basis",
            "denominator",
            "source_file",
        ],
    )

    blr_summary = build_blr_summary(blr_long)
    write_csv(
        "survey_blr_normalized_summary.csv",
        blr_summary,
        [
            "source_area",
            "qid",
            "question_label",
            "approach",
            "normalized_approach_label",
            "survey_option",
            "blr_type",
            "normalized_code",
            "normalized_label",
            "mapping_scope",
            "alignment_status",
            "reporting_treatment",
            "n_respondents",
            "denominator",
            "share",
            "share_percent",
        ],
    )

    blr_by_code = build_blr_by_code(blr_long)
    write_csv(
        "survey_blr_normalized_by_code.csv",
        blr_by_code,
        [
            "approach",
            "normalized_approach_label",
            "blr_type",
            "normalized_code",
            "normalized_label",
            "mapping_scope",
            "alignment_status",
            "reporting_treatment",
            "n_respondents",
            "denominator",
            "share",
            "share_percent",
            "source_questions",
            "source_options",
        ],
    )

    summary = build_summary(blr_by_code)
    write_csv(
        "survey_normalized_reporting_summary.csv",
        summary,
        [
            "section",
            "normalized_code",
            "normalized_label",
            "metric",
            "n",
            "denominator",
            "value",
            "source_file",
            "mapping_scope",
            "alignment_status",
            "reporting_treatment",
        ],
    )

    alignment_inventory = build_sms_alignment_inventory(crosswalk, summary, blr_by_code)
    write_csv(
        "survey_sms_alignment_inventory.csv",
        alignment_inventory,
        [
            "source_kind",
            "source_area",
            "source_qid",
            "survey_label",
            "normalized_code",
            "normalized_label",
            "normalized_parent",
            "mapping_scope",
            "alignment_status",
            "reporting_treatment",
            "n",
            "denominator",
            "value",
            "source_file",
            "notes",
        ],
    )

    practice_side = build_practice_side_categories(summary, blr_by_code)
    write_csv(
        "survey_practice_side_categories.csv",
        practice_side,
        [
            "source_area",
            "source_qid",
            "approach",
            "survey_label",
            "practice_side_category",
            "practice_side_code",
            "blr_type",
            "n",
            "denominator",
            "value",
            "reporting_treatment",
            "candidate_gap_note",
        ],
    )

    mapping_scope_summary = build_mapping_scope_summary(alignment_inventory)
    write_csv(
        "survey_mapping_scope_summary.csv",
        mapping_scope_summary,
        [
            "mapping_scope",
            "alignment_status",
            "reporting_treatment",
            "inventory_rows",
            "observed_rows",
        ],
    )

    figure_records = build_normalization_figures(mapping_scope_summary, practice_side)
    write_notes(summary, blr_by_code, practice_side)
    log_event(
        LOGGER,
        "INFO",
        "Survey normalization completed",
        output_dir=str(ROOT),
        summary_rows=len(summary),
        alignment_inventory_rows=len(alignment_inventory),
        practice_side_rows=len(practice_side),
        normalization_figure_count=len(figure_records),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
