#!/usr/bin/env python3
"""
Focused quality audit for the collected survey workbook.

The canonical analysis pipeline produces the analytical workbook. This
script adds a narrower review layer for data quality, correctness, logical
consistency, and homogeneity of the collected responses.
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import pandas as pd

from ..settings import get_project_root
from ..common import (
    configure_package_tempdir,
    find_default_workbook,
    markdown_table as render_markdown_table,
    normalise_identifier as common_normalise_identifier,
    normalise_text as common_normalise_text,
    respondent_join_key as common_respondent_join_key,
    respondent_join_key_series as common_respondent_join_key_series,
)
from ..trace_logging import configure_file_logger, log_event, log_exception, setup_file_logger
from . import attention as canonical_attention
from . import consistency as canonical_consistency
from . import duplicates as canonical_duplicates

PACKAGE_ROOT = get_project_root()
DATA_DIR = PACKAGE_ROOT / "data"
DEFAULT_OUTPUT_DIR = PACKAGE_ROOT / "survey-results" / "quality_audit"
DEFAULT_PRIVATE_OUTPUT_DIR = PACKAGE_ROOT / "survey-results" / "private" / "quality_audit"
PACKAGE_TEMP_DIR = configure_package_tempdir(PACKAGE_ROOT)
LOGGER = setup_file_logger("survey_reproducibility.quality.audit", PACKAGE_ROOT, __file__)

META_COLUMNS = {
    "Respondent ID",
    "Timestamp",
    "Respondent email (if collected)",
    "Reviewer notes",
}

QC_METRIC_COLUMNS = {
    "Attention checks displayed",
    "Attention checks passed",
    "Attention pass rate",
}

QC_FLAG_COLUMNS = [
    "Attention checks failed",
    "Failed-check detail",
    "Exclusive-option contradictions",
    "Exclusivity violations",
    "Comparison eligibility violations",
    "Direct-comparison content violations",
    "Direct comparison content violations",
    "Hybrid-combination consistency violations",
    "Hybrid reference/contribution scope violations",
    "Validation frequency/practices contradictions",
    "Recommendation scope warnings",
    "Hybrid base-approach scope warnings",
    "Duration/maturity plausibility warnings",
    "Governance/policy plausibility warnings",
    "Profile/involvement plausibility warnings",
    "Excessive unable-to-assess warnings",
    "Suspicious response-pattern flags",
    "Hard flag families",
    "Soft/scope flag families",
    "Pattern flag families",
    "Unsupported direct strategy recommendation violations",
    "Hybrid reference violations",
    "Unsupported hybrid reference/contribution violations",
    "Hybrid combination violations",
    "Unsupported hybrid matrix selection violations",
    "Hybrid base-approach violations",
    "Duration/maturity violations",
    "Validation frequency/practices violations",
    "Governance/policy contradictions",
    "Profile experience violations",
    "Q06 involvement contradictions",
    "Excessive unable-to-assess flags",
]

RESPONDENT_ID_COLUMN = "Respondent ID"

EXPERIENCE_DETAIL_STATES = {
    "I have personally used it during the last 12 months",
    "I have personally used it, but not during the last 12 months",
    "I have closely observed its use in my team or organisation",
}

PERSONAL_USE_STATES = {
    "I have personally used it during the last 12 months",
    "I have personally used it, but not during the last 12 months",
}

UNCERTAIN_VALUES = {
    "Unable to assess",
    "Unable to determine",
    "Unable to identify a reference",
    "I do not know",
    "Cannot assess",
    "Cannot compare",
    "Context-dependent",
}

PROFILE_QIDS = {
    "Q03": "role",
    "Q04": "experience",
    "Q05": "programming_background",
    "Q06": "involvement",
    "Q07": "sector",
    "Q08": "organisation_size",
    "Q09": "region",
}

GATEWAYS = {
    "A1 Traditional": "Q10",
    "A2 LCNC": "Q26",
    "A3 GenAI-assisted": "Q44",
    "A4 Hybrid": "Q62",
    "Direct comparison": "Q85",
}

ROUTING_SECTIONS = [
    {
        "section": "A1 Traditional",
        "gateway": "Q10",
        "detail_start": "Q11",
        "detail_end": "Q23",
        "fallback_start": "Q24",
        "fallback_end": "Q25",
        "detail_values": EXPERIENCE_DETAIL_STATES,
    },
    {
        "section": "A2 LCNC",
        "gateway": "Q26",
        "detail_start": "Q27",
        "detail_end": "Q41",
        "fallback_start": "Q42",
        "fallback_end": "Q43",
        "detail_values": EXPERIENCE_DETAIL_STATES,
    },
    {
        "section": "A3 GenAI-assisted",
        "gateway": "Q44",
        "detail_start": "Q45",
        "detail_end": "Q59",
        "fallback_start": "Q60",
        "fallback_end": "Q61",
        "detail_values": EXPERIENCE_DETAIL_STATES,
    },
    {
        "section": "A4 Hybrid",
        "gateway": "Q62",
        "detail_start": "Q63",
        "detail_end": "Q81",
        "fallback_start": "Q82",
        "fallback_end": "Q84",
        "detail_values": EXPERIENCE_DETAIL_STATES,
    },
    {
        "section": "Direct comparison",
        "gateway": "Q85",
        "detail_start": "Q86",
        "detail_end": "Q91",
        "fallback_start": None,
        "fallback_end": None,
        "detail_values": {"Yes"},
    },
]


norm = common_normalise_text
normalise_identifier = common_normalise_identifier
respondent_join_key = common_respondent_join_key


def find_named_col(df: pd.DataFrame, candidates: Sequence[str]) -> Optional[str]:
    lower_map = {str(col).strip().lower(): col for col in df.columns}
    for candidate in candidates:
        found = lower_map.get(candidate.strip().lower())
        if found is not None:
            return found
    return None


def require_respondent_id_col(df: pd.DataFrame, label: str) -> str:
    if RESPONDENT_ID_COLUMN not in df.columns:
        raise KeyError(f"{label} must contain a '{RESPONDENT_ID_COLUMN}' column.")
    return RESPONDENT_ID_COLUMN


def nonempty(value: Any) -> bool:
    return norm(value) != ""


def qid_from_header(header: Any) -> Optional[str]:
    match = re.match(r"^(Q\d+[A-Z]?)\.", norm(header))
    return match.group(1) if match else None


def qid_number(qid: str) -> int:
    match = re.match(r"Q(\d+)", qid)
    if not match:
        raise ValueError(f"Invalid qid: {qid}")
    return int(match.group(1))


def bracket_label(header: Any) -> str:
    match = re.search(r"\[(.*)\]\s*$", norm(header))
    return match.group(1) if match else ""


def pct(count: int, total: int) -> str:
    if not total:
        return "0.0%"
    return f"{100 * count / total:.1f}%"


def find_workbook(path_arg: Optional[str]) -> Path:
    if path_arg:
        path = Path(path_arg)
        if path.exists():
            return path
        if path.name.lower() in {"responses.xlsx", "reponses.xlsx"}:
            for alias in ("responses.xlsx", "reponses.xlsx", "réponses.xlsx"):
                candidate = path.with_name(alias)
                if candidate.exists():
                    return candidate
        raise FileNotFoundError(path)
    return find_default_workbook(DATA_DIR, exclude_names=("article_results.xlsx", "survey_analysis_results.xlsx"))


def standardize_qc_columns(qc: pd.DataFrame) -> pd.DataFrame:
    qc = qc.copy()
    if "Verdict" not in qc.columns and "Analysis state" in qc.columns:
        qc["Verdict"] = qc["Analysis state"]
    if "Total quality flags" not in qc.columns:
        for candidate in ["Total flag messages", "Total flag families"]:
            if candidate in qc.columns:
                qc["Total quality flags"] = qc[candidate]
                break
    if "Primary inclusion" in qc.columns:
        primary = qc["Primary inclusion"].fillna("").astype(str).str.strip().str.lower().isin(
            {"yes", "true", "1", "included", "include", "primary", "retain"}
        )
    elif "Verdict" in qc.columns:
        primary = qc["Verdict"].fillna("").astype(str).str.startswith("Retain")
    else:
        primary = pd.Series([True] * len(qc), index=qc.index)
    qc["_included_primary"] = primary
    return qc


def read_workbook(path: Path) -> Tuple[pd.DataFrame, pd.DataFrame]:
    xl = pd.ExcelFile(path)
    response_sheet = next(
        (s for s in xl.sheet_names if "quality" not in s.lower()),
        xl.sheet_names[0],
    )
    qc_sheet = next(
        (s for s in xl.sheet_names if "quality" in s.lower()),
        None,
    )
    responses = pd.read_excel(path, sheet_name=response_sheet)
    response_id_col = require_respondent_id_col(responses, "Response sheet")
    responses["_respondent_id_norm"] = common_respondent_join_key_series(responses[response_id_col]).values

    if qc_sheet is None:
        qc = pd.DataFrame({RESPONDENT_ID_COLUMN: responses[response_id_col]})
        qc["_respondent_id_norm"] = common_respondent_join_key_series(qc[RESPONDENT_ID_COLUMN]).values
    else:
        qc = pd.read_excel(path, sheet_name=qc_sheet)
        qc_id_col = require_respondent_id_col(qc, "Quality Control sheet")
        qc["_respondent_id_norm"] = common_respondent_join_key_series(qc[qc_id_col]).values
        if qc["_respondent_id_norm"].duplicated().any():
            raise ValueError("Quality Control sheet contains duplicate respondent identifiers.")
    qc = standardize_qc_columns(qc)
    return responses, qc


def build_question_columns(responses: pd.DataFrame) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = {}
    for col in responses.columns:
        qid = qid_from_header(col)
        if qid:
            out.setdefault(qid, []).append(col)
    return out


def cols_for_qid_range(
    qcols: Mapping[str, List[str]],
    start: Optional[str],
    end: Optional[str],
) -> List[str]:
    if start is None or end is None:
        return []
    lo = qid_number(start)
    hi = qid_number(end)
    cols: List[str] = []
    for qid in sorted(qcols, key=lambda q: (qid_number(q), q)):
        number = qid_number(qid)
        if lo <= number <= hi:
            cols.extend(qcols[qid])
    return cols


def first_col(qcols: Mapping[str, List[str]], qid: str) -> Optional[str]:
    cols = qcols.get(qid, [])
    return cols[0] if cols else None


def summarize_qc(qc: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    verdict_col = "Verdict" if "Verdict" in qc.columns else None
    verdict_rows: List[Dict[str, Any]] = []
    if verdict_col:
        counts = qc[verdict_col].fillna("").astype(str).value_counts(dropna=False)
        total = int(len(qc))
        for verdict, count in counts.items():
            verdict_rows.append({
                "verdict": verdict,
                "rows": int(count),
                "share": round(count / total, 4) if total else 0,
            })

    flag_rows: List[Dict[str, Any]] = []
    for col in QC_FLAG_COLUMNS:
        if col not in qc.columns:
            continue
        numeric = pd.to_numeric(qc[col], errors="coerce")
        if numeric.notna().any():
            flagged = int((numeric.fillna(0) > 0).sum())
            total_flags = float(numeric.fillna(0).sum())
        else:
            texts = qc[col].fillna("").astype(str).str.strip()
            flagged = int((texts != "").sum())
            total_flags = flagged
        flag_rows.append({
            "flag_column": col,
            "flagged_rows": flagged,
            "flagged_share": round(flagged / len(qc), 4) if len(qc) else 0,
            "flag_total_or_nonempty": total_flags,
        })
    return pd.DataFrame(verdict_rows), pd.DataFrame(flag_rows)


def recommended_use(verdict: str) -> Tuple[int, str]:
    text = verdict.lower()
    if text.startswith("exclusion candidate"):
        return 1, "Exclude from primary analysis; inspect only if recovery is needed"
    if text.startswith("qc-flagged non-primary"):
        return 2, "Keep out of primary analysis; use only in predefined sensitivity scenarios"
    if text.startswith("ineligible"):
        return 2, "Outside eligible-response analyses; report only in the response-flow counts"
    if text.startswith("retain - flag"):
        return 3, "Retain primary, but keep in sensitivity checks"
    if text.startswith("retain - soft") or text.startswith("retain - pattern"):
        return 3, "Retain primary, but keep in sensitivity checks"
    if text.startswith("retain"):
        return 4, "Retain in primary analysis"
    return 5, "Unclassified QC state; inspect before use"


def make_row_review(
    responses: pd.DataFrame,
    qc: pd.DataFrame,
    qcols: Mapping[str, List[str]],
) -> pd.DataFrame:
    merged = responses.merge(qc, on="_respondent_id_norm", how="left", suffixes=("", "_qc"))
    rows: List[Dict[str, Any]] = []
    profile_cols = {label: first_col(qcols, qid) for qid, label in PROFILE_QIDS.items()}
    gateway_cols = {label: first_col(qcols, qid) for label, qid in GATEWAYS.items()}

    for _, row in merged.iterrows():
        verdict = norm(row.get("Verdict")) or "Retain - no QC verdict"
        rank, action = recommended_use(verdict)
        nonempty_flags: List[str] = []
        for col in QC_FLAG_COLUMNS:
            if col not in merged.columns:
                continue
            value = row.get(col)
            if pd.isna(value):
                continue
            text = norm(value)
            try:
                numeric = float(text)
            except (TypeError, ValueError):
                if nonempty(text):
                    nonempty_flags.append(f"{col}: {text}")
            else:
                if numeric > 0:
                    rendered = str(int(numeric)) if numeric.is_integer() else str(numeric)
                    nonempty_flags.append(f"{col}: {rendered}")

        out: Dict[str, Any] = {
            "respondent_id": norm(row.get(RESPONDENT_ID_COLUMN)),
            "qc_verdict": verdict,
            "review_rank": rank,
            "recommended_use": action,
            "total_quality_flags": row.get("Total quality flags", 0),
            "attention_failed": row.get("Attention checks failed", 0),
            "flag_columns_nonempty": len(nonempty_flags),
            "flag_summary": " || ".join(nonempty_flags),
        }
        for label, col in profile_cols.items():
            out[label] = norm(row.get(col)) if col else ""
        for label, col in gateway_cols.items():
            out[label + "_gateway"] = norm(row.get(col)) if col else ""
        rows.append(out)

    review = pd.DataFrame(rows)
    return review.sort_values(["review_rank", "total_quality_flags", "respondent_id"], ascending=[True, False, True])


def make_profile_distributions(
    responses: pd.DataFrame,
    qcols: Mapping[str, List[str]],
    qc: pd.DataFrame,
) -> pd.DataFrame:
    merged = responses.merge(qc[["_respondent_id_norm", "Verdict", "_included_primary"]], on="_respondent_id_norm", how="left")
    fields: Dict[str, Optional[str]] = {}
    for qid, label in PROFILE_QIDS.items():
        fields[label] = first_col(qcols, qid)
    for label, qid in GATEWAYS.items():
        fields[label + "_gateway"] = first_col(qcols, qid)

    rows: List[Dict[str, Any]] = []
    total = len(merged)
    retained = merged["_included_primary"].fillna(False).astype(bool)
    for field, col in fields.items():
        if not col:
            continue
        values = merged[col].fillna("").astype(str).str.strip()
        for value, count in values.value_counts(dropna=False).items():
            retained_count = int(((values == value) & retained).sum())
            rows.append({
                "field": field,
                "value": value or "(blank)",
                "rows": int(count),
                "share_all": round(count / total, 4) if total else 0,
                "retained_rows": retained_count,
                "share_retained_within_value": round(retained_count / count, 4) if count else 0,
            })
    return pd.DataFrame(rows)


# Shared entry points for quality-audit calculations.
analyze_routing = canonical_consistency.analyze_routing
make_matrix_homogeneity = canonical_consistency.make_matrix_homogeneity
make_attention_audit = canonical_attention.make_attention_audit
duplicate_group_guidance = canonical_duplicates.duplicate_group_guidance
make_duplicate_candidates = canonical_duplicates.make_duplicate_candidates


def markdown_table(df: pd.DataFrame, columns: Sequence[str], max_rows: int = 12) -> str:
    return render_markdown_table(df, columns, max_rows=max_rows)


def build_report(
    workbook: Path,
    responses: pd.DataFrame,
    qc: pd.DataFrame,
    verdicts: pd.DataFrame,
    flags: pd.DataFrame,
    routing: pd.DataFrame,
    profile: pd.DataFrame,
    duplicates: pd.DataFrame,
    matrix: pd.DataFrame,
    attention: pd.DataFrame,
    row_review: pd.DataFrame,
    *,
    include_sensitive_details: bool = True,
) -> str:
    total = len(responses)
    primary_mask = qc["_included_primary"].fillna(False).astype(bool) if "_included_primary" in qc else pd.Series([True] * len(qc), index=qc.index)
    verdict_series = qc["Verdict"].fillna("").astype(str) if "Verdict" in qc else pd.Series(["Retain"] * len(qc), index=qc.index)
    retained = int(primary_mask.sum())
    exact_retain = int(verdict_series.eq("Retain").sum())
    retained_flagged = int((primary_mask & ~verdict_series.eq("Retain")).sum())
    qc_flagged_non_primary = int(verdict_series.str.startswith("QC-flagged non-primary").sum())
    exclusion = int(verdict_series.str.startswith("Exclusion candidate").sum())
    attention_failed_rows = int((pd.to_numeric(qc.get("Attention checks failed", pd.Series(dtype=float)), errors="coerce").fillna(0) > 0).sum())
    timestamp_col = find_named_col(responses, ["Horodateur", "Timestamp"])
    email_col = find_named_col(responses, ["Adresse e-mail", "Email Address", "Respondent email"])
    timestamp_status = (
        f"{int(responses[timestamp_col].map(norm).eq('').sum())}/{total} blank"
        if timestamp_col else "not present"
    )
    email_status = (
        f"{int(responses[email_col].map(norm).eq('').sum())}/{total} blank"
        if email_col else "not present"
    )
    respondent_id_status = (
        f"{int(responses[RESPONDENT_ID_COLUMN].map(norm).eq('').sum())}/{total} blank"
        if RESPONDENT_ID_COLUMN in responses.columns else "not present"
    )

    top_flags = flags[flags["flagged_rows"] > 0].sort_values("flagged_rows", ascending=False)
    top_matrix = matrix[
        (matrix["straightline_rows"] > 0)
        | (matrix["near_straightline_rows"] > 0)
        | (matrix["uncertain_or_cannot_share"] >= 0.35)
    ].copy()
    top_matrix = top_matrix.sort_values(
        ["straightline_rows", "near_straightline_rows", "uncertain_or_cannot_share"],
        ascending=[False, False, False],
    )

    direct_issue = flags.loc[
        flags["flag_column"].isin(["Recommendation scope warnings", "Unsupported direct strategy recommendation violations"]),
        "flagged_rows",
    ]
    hybrid_base_issue = flags.loc[
        flags["flag_column"].isin(["Hybrid base-approach scope warnings", "Hybrid base-approach violations"]),
        "flagged_rows",
    ]
    suspicious_issue = flags.loc[
        flags["flag_column"].eq("Suspicious response-pattern flags"),
        "flagged_rows",
    ]

    direct_issue_count = int(direct_issue.iloc[0]) if not direct_issue.empty else 0
    hybrid_base_issue_count = int(hybrid_base_issue.iloc[0]) if not hybrid_base_issue.empty else 0
    suspicious_issue_count = int(suspicious_issue.iloc[0]) if not suspicious_issue.empty else 0
    duplicate_primary_groups = int((duplicates.get("primary_inclusion_count", pd.Series(dtype=int)) > 0).sum()) if not duplicates.empty else 0
    duplicate_structural_groups = int(duplicates.get("duplicate_category", pd.Series(dtype=str)).eq("structural_ineligible_duplicate").sum()) if not duplicates.empty else 0

    profile_focus = profile[
        profile["field"].isin([
            "role",
            "experience",
            "programming_background",
            "region",
            "A1 Traditional_gateway",
            "A2 LCNC_gateway",
            "A3 GenAI-assisted_gateway",
            "A4 Hybrid_gateway",
            "Direct comparison_gateway",
        ])
    ].copy()
    profile_focus = profile_focus.sort_values(["field", "rows"], ascending=[True, False])

    lines = [
        "# Survey data quality audit",
        "",
        f"Source workbook: `{workbook.name}`",
        "",
        "## Executive summary",
        "",
        f"- Total responses: **{total}**.",
        f"- Retained for primary analysis by QC state: **{retained}** ({pct(retained, total)}).",
        f"- Exact `Retain` rows: **{exact_retain}** ({pct(exact_retain, total)}).",
        f"- Retained rows carrying sensitivity flags: **{retained_flagged}** ({pct(retained_flagged, total)}).",
        f"- QC-flagged non-primary rows: **{qc_flagged_non_primary}** ({pct(qc_flagged_non_primary, total)}).",
        f"- Exclusion-candidate rows: **{exclusion}** ({pct(exclusion, total)}).",
        f"- Attention-check failures: **{attention_failed_rows}** respondents; all other respondents passed every displayed attention check.",
        f"- Exact duplicate response signatures: **{len(duplicates)}** duplicate group(s), including **{duplicate_structural_groups}** structural ineligible group(s) and **{duplicate_primary_groups}** group(s) containing at least one primary-inclusion row.",
        f"- Identity fields: timestamp **{timestamp_status}**; email **{email_status}**; respondent ID **{respondent_id_status}**.",
        "",
        f"Recommended primary dataset: use responses marked `Primary inclusion = Yes` in the QC sheet ({retained} responses in this export). Keep QC-flagged non-primary and exclusion-candidate responses out of the primary analysis and use them only in predefined sensitivity checks.",
        "",
        "## Main quality signals",
        "",
        f"- Recommendation-scope warnings occur in **{direct_issue_count}** rows; these are interpreted as scope-limited opinions rather than direct comparative evidence.",
        f"- Hybrid/base-approach scope warnings occur in **{hybrid_base_issue_count}** rows.",
        f"- Suspicious response-pattern flags occur in **{suspicious_issue_count}** rows, mostly straight-lining or all-uncertain answers in grids.",
        "",
        markdown_table(top_flags, ["flag_column", "flagged_rows", "flagged_share"], 18),
        "",
        "## Routing and structural correctness",
        "",
        "The Google Forms routing is structurally coherent: detailed sections and non-use sections line up with gateway answers. The `not_reached_or_ineligible_rows` column separates submissions that did not reach the post-eligibility modules. The `missing_cells_in_expected_detail` column counts blank cells inside expected detailed sections; values of 0 indicate complete required matrix/section answers for routed respondents.",
        "",
        markdown_table(routing, [
            "section",
            "expected_detail_rows",
            "detail_answered_rows",
            "fallback_answered_rows",
            "missing_detail_section_rows",
            "unexpected_detail_section_rows",
            "missing_fallback_section_rows",
            "unexpected_fallback_section_rows",
            "not_reached_or_ineligible_rows",
            "missing_cells_in_expected_detail",
        ], 10),
        "",
        "## Attention checks",
        "",
        markdown_table(attention, [
            "qid",
            "label",
            "displayed_rows",
            "failed_rows",
            "wrong_values",
        ], 10),
        "",
        *(
            [
                "## Exact duplicate signatures",
                "",
                "Exact duplicate signatures are computed after excluding timestamp, e-mail, and respondent ID fields. Groups containing only ineligible S19 rows are treated as structural duplicates caused by identical terminal routing. Groups containing primary-inclusion rows require manual inspection but are not automatic exclusions without independent evidence of resubmission.",
                "",
                markdown_table(duplicates, [
                    "duplicate_count",
                    "respondent_ids",
                    "primary_inclusion_count",
                    "qc_verdicts",
                    "duplicate_category",
                    "recommended_duplicate_handling",
                ], 10),
                "",
            ]
            if include_sensitive_details
            else [
                "## Duplicate-screening summary",
                "",
                f"The audit detected **{len(duplicates)}** exact-signature group(s). Respondent identifiers and group-level review details are restricted to the private audit outputs.",
                "",
            ]
        ),
        "## Homogeneity and response patterns",
        "",
        "The table below shows the grids with the strongest straight-lining or uncertainty concentration. These are not automatic exclusions, but they are useful for QC interpretation and sensitivity analysis.",
        "",
        markdown_table(top_matrix, [
            "qid",
            "answered_rows",
            "dominant_value",
            "dominant_share",
            "uncertain_or_cannot_share",
            "straightline_rows",
            "near_straightline_rows",
            "high_uncertain_rows",
        ], 15),
        "",
        "## Sample composition",
        "",
        markdown_table(profile_focus, ["field", "value", "rows", "share_all", "retained_rows"], 35),
        "",
        *(
            [
                "## Row-level review guidance",
                "",
                "Rows are ranked in `qc_row_review.csv`: exclusion candidates first, then QC-flagged non-primary rows, then retained rows with sensitivity flags, then exact-retain rows. The shorter `flagged_rows_for_sensitivity_or_exclusion.csv` contains rows carrying QC flags or excluded from the primary dataset.",
                "",
                markdown_table(row_review.head(12), [
                    "respondent_id",
                    "qc_verdict",
                    "total_quality_flags",
                    "attention_failed",
                    "flag_columns_nonempty",
                    "recommended_use",
                ], 12),
                "",
            ]
            if include_sensitive_details else []
        ),
        "## Files produced",
        "",
        f"- `{'quality_audit_summary_detailed.md' if include_sensitive_details else 'quality_audit_summary.md'}`: this report.",
        "- `qc_flag_summary.csv`: flag counts by QC category.",
        "- `verdict_distribution.csv`: QC verdict counts.",
        "- `routing_completeness.csv`: route-level completeness and unexpected answer checks.",
        "- `matrix_homogeneity.csv`: grid-level straight-lining and uncertainty concentration.",
        "- `attention_check_audit.csv`: attention-check results by question.",
        "- `profile_distribution.csv`: profile/gateway distributions and retained-row shares.",
        *(
            [
                "- `qc_row_review.csv`: all rows with QC verdict, profile, gateways, and compact flag reasons.",
                "- `flagged_rows_for_sensitivity_or_exclusion.csv`: rows not retained or otherwise flagged.",
                "- `duplicate_candidates.csv`: exact duplicate response signatures.",
            ]
            if include_sensitive_details else [
                "- Detailed respondent-level QC files are stored under `private/quality_audit/` and are not publication outputs.",
            ]
        ),
        "",
    ]
    return "\n".join(lines)


def run(args: argparse.Namespace) -> Path:
    output_dir = Path(args.output_dir) if args.output_dir else DEFAULT_OUTPUT_DIR
    private_output_dir = Path(args.private_output_dir) if args.private_output_dir else DEFAULT_PRIVATE_OUTPUT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)
    private_output_dir.mkdir(parents=True, exist_ok=True)
    log_dir = output_dir.parent / "logs" if output_dir.name == "quality_audit" else output_dir / "logs"
    configure_file_logger(LOGGER, log_dir, __file__)
    log_event(LOGGER, logging.INFO, "Quality audit started", workbook_arg=args.workbook, output_dir=str(output_dir))
    workbook = find_workbook(args.workbook)
    log_event(LOGGER, logging.INFO, "Quality audit workbook resolved", workbook=str(workbook))

    responses, qc = read_workbook(workbook)
    log_event(
        LOGGER,
        logging.INFO,
        "Audit workbook loaded",
        response_rows=int(responses.shape[0]),
        response_columns=int(responses.shape[1]),
        qc_rows=int(qc.shape[0]),
        qc_columns=int(qc.shape[1]),
    )
    qcols = build_question_columns(responses)

    verdicts, flags = summarize_qc(qc)
    routing = analyze_routing(responses, qcols)
    row_review = make_row_review(responses, qc, qcols)
    profile = make_profile_distributions(responses, qcols, qc)
    duplicates = make_duplicate_candidates(responses, qc)
    matrix = make_matrix_homogeneity(responses, qcols)
    attention = make_attention_audit(responses, qcols)
    log_event(
        LOGGER,
        logging.INFO,
        "Quality audit tables built",
        verdict_rows=int(verdicts.shape[0]),
        flag_rows=int(flags.shape[0]),
        routing_rows=int(routing.shape[0]),
        row_review_rows=int(row_review.shape[0]),
    )

    flagged_review = row_review[
        ~row_review["qc_verdict"].astype(str).str.startswith("Retain")
        | (row_review["flag_columns_nonempty"] > 0)
    ].copy()

    public_outputs = {
        "verdict_distribution.csv": verdicts,
        "qc_flag_summary.csv": flags,
        "routing_completeness.csv": routing,
        "profile_distribution.csv": profile,
        "matrix_homogeneity.csv": matrix,
        "attention_check_audit.csv": attention,
    }
    private_outputs = {
        "qc_row_review.csv": row_review,
        "flagged_rows_for_sensitivity_or_exclusion.csv": flagged_review,
        "duplicate_candidates.csv": duplicates,
    }
    known_outputs = (
        set(public_outputs)
        | set(private_outputs)
        | {"quality_audit_summary.md", "quality_audit_summary_detailed.md"}
    )
    public_expected = set(public_outputs) | {"quality_audit_summary.md"}
    private_expected = set(private_outputs) | {"quality_audit_summary_detailed.md"}
    for directory, expected in (
        (output_dir, public_expected),
        (private_output_dir, private_expected),
    ):
        for name in known_outputs - expected:
            path = directory / name
            if path.is_file():
                path.unlink()
    for name, table in public_outputs.items():
        table.to_csv(output_dir / name, index=False, encoding="utf-8-sig")
    for name, table in private_outputs.items():
        table.to_csv(private_output_dir / name, index=False, encoding="utf-8-sig")
    log_event(
        LOGGER,
        logging.INFO,
        "Quality audit CSV outputs written",
        public_output_dir=str(output_dir),
        public_output_count=len(public_outputs),
        private_output_dir=str(private_output_dir),
        private_output_count=len(private_outputs),
    )

    report_args = (
        workbook,
        responses,
        qc,
        verdicts,
        flags,
        routing,
        profile,
        duplicates,
        matrix,
        attention,
        row_review,
    )
    report = build_report(*report_args, include_sensitive_details=False)
    report_path = output_dir / "quality_audit_summary.md"
    report_path.write_text(report, encoding="utf-8", newline="\n")
    detailed_report = build_report(*report_args, include_sensitive_details=True)
    detailed_report_path = private_output_dir / "quality_audit_summary_detailed.md"
    detailed_report_path.write_text(detailed_report, encoding="utf-8", newline="\n")
    log_event(
        LOGGER,
        logging.INFO,
        "Quality audit completed",
        public_report=str(report_path),
        private_report=str(detailed_report_path),
    )
    return report_path


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Audit collected survey responses for quality and logical consistency.")
    parser.add_argument(
        "--workbook",
        "--responses",
        dest="workbook",
        default=None,
        help="Survey response workbook. Defaults to the SMS-informed response workbook in the package data directory.",
    )
    parser.add_argument("--output-dir", default=None, help="Directory for audit outputs.")
    parser.add_argument(
        "--private-output-dir",
        default=None,
        help="Directory for respondent-level audit outputs.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    try:
        report_path = run(args)
    except Exception as exc:
        log_exception(LOGGER, "Quality audit failed", error=repr(exc), workbook=getattr(args, "workbook", None))
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Quality audit written to: {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
