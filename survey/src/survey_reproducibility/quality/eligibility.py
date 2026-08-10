"""Canonical QC matching and primary-inclusion rules."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from ..common import (
    detect_identifier_convention as common_detect_identifier_convention,
    normalise_identifier,
    response_index_from_identifier,
)


RESPONDENT_ID_COLUMN = "Respondent ID"


def find_first_col(df: pd.DataFrame, candidates: Sequence[str]) -> Optional[str]:
    """Find an exact normalized column name before trying a contains match."""

    lower_map = {str(column).strip().lower(): column for column in df.columns}
    for candidate in candidates:
        if candidate.strip().lower() in lower_map:
            return lower_map[candidate.strip().lower()]
    for column in df.columns:
        lowered = str(column).strip().lower()
        if any(candidate.strip().lower() in lowered for candidate in candidates):
            return column
    return None


def find_respondent_id_col(df: pd.DataFrame) -> Optional[str]:
    return RESPONDENT_ID_COLUMN if RESPONDENT_ID_COLUMN in df.columns else None


QC_DIAGNOSTIC_COLUMNS = (
    "Attention checks failed",
    "Failed-check detail",
    "Exclusive-option contradictions",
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
    # Explicitly supported QC header variants.
    "Exclusivity violations",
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
)


def detect_qc_flag_columns(qc: pd.DataFrame) -> List[str]:
    """Return only explicitly supported QualityControl diagnostic columns.

    Exact normalized-name matching prevents substantive profile fields such as
    ``governance`` or ``involvement`` from being classified as QC flags.
    """

    by_name = {str(column).strip().casefold(): column for column in qc.columns}
    return [
        by_name[name.casefold()]
        for name in QC_DIAGNOSTIC_COLUMNS
        if name.casefold() in by_name
    ]


def attach_row_metadata(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    # Google Forms response sheets normally have a header in row 1; first response row is 2.
    # _row_id is kept as the internal join key, but represents the spreadsheet row number.
    df.insert(0, "_row_id", np.arange(2, len(df) + 2))
    df.insert(1, "_response_index", np.arange(1, len(df) + 1))
    respondent_id_col = find_respondent_id_col(df)
    timestamp_col = find_first_col(df, ["Timestamp", "Horodateur"])
    email_col = find_first_col(df, ["Email Address", "Adresse e-mail", "Respondent email"])
    df["_respondent_id_norm"] = df[respondent_id_col].map(normalise_identifier) if respondent_id_col else ""
    if respondent_id_col:
        try:
            convention = common_detect_identifier_convention(df[respondent_id_col].tolist())
            convention_error = ""
        except ValueError as exc:
            # An unusable numeric convention must disable only the index-based
            # candidate. Exact IDs or email/timestamp may still be valid and
            # are independently checked for uniqueness below.
            convention = "ambiguous"
            convention_error = str(exc)
        df["_respondent_id_convention"] = convention
        df["_respondent_id_convention_error"] = convention_error
        if convention in {"response_order", "spreadsheet_row"}:
            df["_response_index_from_id"] = df[respondent_id_col].map(
                lambda value: response_index_from_identifier(value, convention=convention)
            )
        else:
            df["_response_index_from_id"] = np.nan
    else:
        df["_respondent_id_convention"] = "missing"
        df["_respondent_id_convention_error"] = ""
        df["_response_index_from_id"] = np.nan
    df["_timestamp_norm"] = pd.to_datetime(df[timestamp_col], errors="coerce").dt.strftime("%Y-%m-%d %H:%M:%S") if timestamp_col else ""
    df["_email_norm"] = df[email_col].astype(str).str.strip().str.lower() if email_col else ""
    df["response_key"] = df["_email_norm"].fillna("") + "|" + df["_timestamp_norm"].fillna("")
    return df


def qc_primary_inclusion_series(qc: pd.DataFrame, primary_col: Optional[str]) -> pd.Series:
    if primary_col is None:
        return pd.Series([np.nan] * len(qc), index=qc.index)
    text = qc[primary_col].fillna("").astype(str).str.strip().str.lower()
    return text.isin({"yes", "true", "1", "included", "include", "primary", "retain"})


def integrate_quality_control(
    responses: pd.DataFrame,
    qc: Optional[pd.DataFrame],
    valid_verdict_prefix: str = "Retain",
    *,
    allow_no_qc: bool = False,
    min_match_rate: float = 0.99,
    allow_order_fallback: bool = False,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Attach QC decisions using collision-free, auditable matching.

    The function fails closed by default. Missing QC, duplicate keys, ambiguous
    identifier conventions, or an insufficient match rate stop article-facing
    analysis. Permissive behavior is available only through explicit flags.
    """

    responses = attach_row_metadata(responses)
    if qc is None or qc.empty:
        if not allow_no_qc:
            raise ValueError(
                "A Quality Control table is required. Use --allow-no-qc only for "
                "explicit exploratory runs."
            )
        responses["qc_verdict"] = "Retain - no QC sheet supplied (explicit override)"
        responses["qc_total_quality_flags"] = 0
        responses["qc_included_primary"] = True
        qc_summary = pd.DataFrame([
            {"metric": "QC sheet supplied", "value": "No"},
            {"metric": "QC override", "value": "allow_no_qc"},
            {"metric": "Included responses", "value": len(responses)},
            {"metric": "Excluded responses", "value": 0},
        ])
        return responses, qc_summary

    if not 0 <= float(min_match_rate) <= 1:
        raise ValueError("min_match_rate must be between 0 and 1.")

    qc = qc.copy()
    qct = find_first_col(qc, ["Timestamp"])
    qce = find_first_col(qc, ["Respondent email (if collected)", "Respondent email", "Email Address", "Adresse e-mail"])
    qcid = find_respondent_id_col(qc)
    verdict_col = find_first_col(qc, ["Analysis state", "Verdict"])
    primary_inclusion_col = find_first_col(qc, ["Primary inclusion"])
    total_flags_col = find_first_col(qc, ["Total flag messages", "Total flag families", "Total quality flags"])

    qc["_respondent_id_norm"] = qc[qcid].map(normalise_identifier) if qcid else ""
    if qcid:
        try:
            qc_convention = common_detect_identifier_convention(qc[qcid].tolist())
            qc_convention_error = ""
        except ValueError as exc:
            qc_convention = "ambiguous"
            qc_convention_error = str(exc)
        qc["_respondent_id_convention"] = qc_convention
        if qc_convention in {"response_order", "spreadsheet_row"}:
            qc["_response_index_from_id"] = qc[qcid].map(
                lambda value: response_index_from_identifier(value, convention=qc_convention)
            )
        else:
            qc["_response_index_from_id"] = np.nan
    else:
        qc_convention = "missing"
        qc_convention_error = ""
        qc["_respondent_id_convention"] = qc_convention
        qc["_response_index_from_id"] = np.nan
    qc["_timestamp_norm"] = pd.to_datetime(qc[qct], errors="coerce").dt.strftime("%Y-%m-%d %H:%M:%S") if qct else ""
    qc["_email_norm"] = qc[qce].astype(str).str.strip().str.lower() if qce else ""
    qc["response_key"] = qc["_email_norm"].fillna("") + "|" + qc["_timestamp_norm"].fillna("")
    qc["_qc_order"] = np.arange(1, len(qc) + 1)
    qc["qc_verdict"] = qc[verdict_col] if verdict_col else "Retain - QC supplied without verdict/analysis-state column"
    qc["qc_primary_inclusion"] = qc_primary_inclusion_series(qc, primary_inclusion_col)
    qc["qc_total_quality_flags"] = pd.to_numeric(qc[total_flags_col], errors="coerce").fillna(0).astype(int) if total_flags_col else 0

    row_number_col = find_first_col(qc, ["row_number", "Row number", "Response row number", "Spreadsheet row", "Sheet row"])
    violation_cols = detect_qc_flag_columns(qc)
    base_qc_cols = ["qc_verdict", "qc_primary_inclusion", "qc_total_quality_flags"]

    def candidate_merge(key: str, left: pd.DataFrame, right: pd.DataFrame, method: str) -> tuple[pd.DataFrame, float, str]:
        left_work = left.copy()
        right_work = right.copy()
        left_nonempty = left_work[key].notna() & left_work[key].astype(str).ne("")
        right_nonempty = right_work[key].notna() & right_work[key].astype(str).ne("")
        if not left_nonempty.any() or not right_nonempty.any():
            raise ValueError(f"No usable values for QC matching by {method}.")
        if left_work.loc[left_nonempty, key].duplicated().any():
            raise ValueError(f"Duplicate response keys detected for QC matching by {method}.")
        if right_work.loc[right_nonempty, key].duplicated().any():
            raise ValueError(f"Duplicate QC keys detected for QC matching by {method}.")
        # Missing values are made unique on the response side so pandas'
        # one-to-one validation does not treat repeated blanks as join keys.
        left_work[key] = left_work[key].astype("object")
        right_work[key] = right_work[key].astype("object")
        for position in left_work.index[~left_nonempty]:
            left_work.at[position, key] = f"__unmatched_left_{method}_{position}"
        keep = [key] + base_qc_cols + [c for c in violation_cols if c in right_work.columns]
        merged_candidate = left_work.merge(
            right_work.loc[right_nonempty, keep],
            on=key,
            how="left",
            validate="one_to_one",
        )
        rate = float(merged_candidate["qc_verdict"].notna().mean()) if len(merged_candidate) else 0.0
        return merged_candidate, rate, method

    candidates: list[tuple[pd.DataFrame, float, str]] = []
    if qcid and responses["_respondent_id_norm"].astype(str).ne("").any():
        try:
            candidates.append(candidate_merge("_respondent_id_norm", responses, qc, "respondent_id_exact"))
        except ValueError:
            # Exact strings may legitimately differ between R_n and sheet-row IDs;
            # the convention-aware response-index candidate below remains valid.
            pass
    if qcid and responses["_response_index_from_id"].notna().any() and qc["_response_index_from_id"].notna().any():
        left = responses.copy()
        right = qc.copy()
        left["_response_index_match"] = pd.to_numeric(left["_response_index_from_id"], errors="coerce").astype("Int64")
        right["_response_index_match"] = pd.to_numeric(right["_response_index_from_id"], errors="coerce").astype("Int64")
        candidates.append(candidate_merge("_response_index_match", left, right, "respondent_id_response_index"))
    if row_number_col is not None:
        right = qc.copy()
        right["_row_id_match"] = pd.to_numeric(right[row_number_col], errors="coerce").astype("Int64")
        left = responses.copy()
        left["_row_id_match"] = pd.to_numeric(left["_row_id"], errors="coerce").astype("Int64")
        candidates.append(candidate_merge("_row_id_match", left, right, "row_number"))
    if qct or qce:
        valid_response_key = responses["response_key"].str.strip("|").ne("")
        valid_qc_key = qc["response_key"].str.strip("|").ne("")
        if valid_response_key.any() and valid_qc_key.any():
            candidates.append(candidate_merge("response_key", responses, qc, "email_timestamp"))
    if allow_order_fallback and len(qc) == len(responses):
        right = qc.copy()
        right["_row_order_match"] = right["_qc_order"]
        left = responses.copy()
        left["_row_order_match"] = left["_response_index"]
        candidates.append(candidate_merge("_row_order_match", left, right, "explicit_row_order_fallback"))

    if not candidates:
        raise ValueError("No valid, unique QC matching key could be constructed.")
    merged, match_rate, match_method = max(candidates, key=lambda item: item[1])
    if match_rate < float(min_match_rate):
        raise ValueError(
            f"QC matching failed closed: best method {match_method!r} matched "
            f"{match_rate:.1%}, below the required {float(min_match_rate):.1%}."
        )

    unmatched = merged["qc_verdict"].isna()
    merged.loc[unmatched, "qc_verdict"] = "Unmatched QC row"
    if "qc_primary_inclusion" not in merged.columns:
        merged["qc_primary_inclusion"] = np.nan
    merged["qc_total_quality_flags"] = pd.to_numeric(merged["qc_total_quality_flags"], errors="coerce").fillna(0).astype(int)
    primary_from_qc = merged["qc_primary_inclusion"]
    if primary_from_qc.notna().any():
        merged["qc_included_primary"] = primary_from_qc.fillna(False).astype(bool)
    else:
        merged["qc_included_primary"] = merged["qc_verdict"].astype(str).str.startswith(valid_verdict_prefix)
    merged.loc[unmatched, "qc_included_primary"] = False

    qc_summary = pd.DataFrame([
        {"metric": "QC sheet supplied", "value": "Yes"},
        {"metric": "QC match method", "value": match_method},
        {"metric": "QC match rate", "value": round(float(match_rate), 6)},
        {"metric": "QC minimum required match rate", "value": float(min_match_rate)},
        {"metric": "Response ID convention", "value": responses["_respondent_id_convention"].iloc[0] if len(responses) else ""},
        {"metric": "QC ID convention", "value": qc_convention},
        {"metric": "Response ID convention warning", "value": responses["_respondent_id_convention_error"].iloc[0] if len(responses) else ""},
        {"metric": "QC ID convention warning", "value": qc_convention_error},
        {"metric": "QC verdict/analysis-state column", "value": str(verdict_col) if verdict_col else ""},
        {"metric": "QC primary inclusion column", "value": str(primary_inclusion_col) if primary_inclusion_col else ""},
        {"metric": "QC total flag column", "value": str(total_flags_col) if total_flags_col else ""},
        {"metric": "Responses total", "value": len(merged)},
        {"metric": "Included primary", "value": int(merged["qc_included_primary"].sum())},
        {"metric": "Non-primary responses", "value": int((~merged["qc_included_primary"]).sum())},
        {"metric": "Unmatched responses", "value": int(unmatched.sum())},
        {"metric": "QC diagnostic columns detected", "value": len(violation_cols)},
    ])

    verdict_counts = merged["qc_verdict"].value_counts(dropna=False).reset_index()
    verdict_counts.columns = ["metric", "value"]
    verdict_counts["metric"] = "Verdict: " + verdict_counts["metric"].astype(str)

    flag_summaries: List[Dict[str, Any]] = []
    for col in violation_cols:
        if col not in merged.columns:
            continue
        numeric = pd.to_numeric(merged[col], errors="coerce")
        if numeric.notna().any():
            flagged_rows = int((numeric.fillna(0) > 0).sum())
            total_flags = float(numeric.fillna(0).sum())
        else:
            text = merged[col].fillna("").astype(str).str.strip()
            flagged_rows = int(text.ne("").sum())
            total_flags = flagged_rows
        flag_summaries.append({"metric": f"QC flag rows: {col}", "value": flagged_rows})
        flag_summaries.append({"metric": f"QC flag total: {col}", "value": total_flags})

    return merged, pd.concat([qc_summary, verdict_counts, pd.DataFrame(flag_summaries)], ignore_index=True)


__all__ = [
    "QC_DIAGNOSTIC_COLUMNS",
    "attach_row_metadata",
    "detect_qc_flag_columns",
    "integrate_quality_control",
    "qc_primary_inclusion_series",
]
