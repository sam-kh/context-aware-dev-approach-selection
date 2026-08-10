"""Potential-duplicate detection and review guidance."""

from __future__ import annotations

import hashlib
from typing import Any, Dict, List, Optional, Sequence, Tuple

import pandas as pd

from ..common import normalise_text


RESPONDENT_ID_COLUMN = "Respondent ID"


def duplicate_group_guidance(
    verdicts: Sequence[str], primary_count: int, duplicate_count: int
) -> Tuple[str, str]:
    normalized = [normalise_text(value).lower() for value in verdicts]
    ineligible_count = sum(value.startswith("ineligible") for value in normalized)
    non_primary_count = duplicate_count - primary_count

    if ineligible_count == duplicate_count:
        return (
            "structural_ineligible_duplicate",
            "Expected for respondents routed to S19; keep out of eligible-response analyses and do not treat as a substantive duplicate.",
        )
    if primary_count == duplicate_count:
        return (
            "primary_duplicate_candidate",
            "Inspect manually before public reporting; keep retained unless there is independent evidence of duplicate submission.",
        )
    if primary_count > 0 and non_primary_count > 0:
        return (
            "mixed_primary_nonprimary_duplicate",
            "Inspect manually; primary rows remain usable only if the duplicate signature is explainable and not a resubmission.",
        )
    return (
        "nonprimary_duplicate_candidate",
        "Keep out of the primary dataset according to QC status; inspect only if recovery is needed.",
    )


def make_duplicate_candidates(
    responses: pd.DataFrame, qc: Optional[pd.DataFrame] = None
) -> pd.DataFrame:
    ignored = {
        "Horodateur", "Adresse e-mail", "Timestamp", "Email Address",
        RESPONDENT_ID_COLUMN, "_respondent_id_norm",
    }
    analytic_cols = [column for column in responses.columns if column not in ignored]
    signatures: Dict[str, List[str]] = {}
    for _, row in responses.iterrows():
        payload = "\x1f".join(normalise_text(row.get(column)) for column in analytic_cols)
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        signatures.setdefault(digest, []).append(normalise_text(row.get(RESPONDENT_ID_COLUMN)))

    qc_by_id: Dict[str, Dict[str, Any]] = {}
    if qc is not None and "_respondent_id_norm" in qc.columns:
        for _, row in qc.iterrows():
            key = normalise_text(row.get(RESPONDENT_ID_COLUMN)) or normalise_text(row.get("_respondent_id_norm"))
            if key:
                qc_by_id[key] = {
                    "verdict": normalise_text(row.get("Verdict")),
                    "primary": bool(row.get("_included_primary", False)),
                }

    rows: List[Dict[str, Any]] = []
    for digest, respondent_ids in signatures.items():
        if len(respondent_ids) <= 1:
            continue
        verdicts = [qc_by_id.get(str(rid), {}).get("verdict", "") for rid in respondent_ids]
        primary_count = sum(
            qc_by_id.get(str(rid), {}).get("primary", False) for rid in respondent_ids
        )
        category, guidance = duplicate_group_guidance(verdicts, primary_count, len(respondent_ids))
        rows.append({
            "duplicate_hash": digest,
            "duplicate_count": len(respondent_ids),
            "respondent_ids": ", ".join(str(value) for value in respondent_ids),
            "primary_inclusion_count": primary_count,
            "non_primary_count": len(respondent_ids) - primary_count,
            "qc_verdicts": " | ".join(dict.fromkeys(value for value in verdicts if value)),
            "duplicate_category": category,
            "recommended_duplicate_handling": guidance,
        })
    columns = [
        "duplicate_hash", "duplicate_count", "respondent_ids",
        "primary_inclusion_count", "non_primary_count", "qc_verdicts",
        "duplicate_category", "recommended_duplicate_handling",
    ]
    if not rows:
        return pd.DataFrame(columns=columns)
    return pd.DataFrame(rows).sort_values(
        ["duplicate_count", "respondent_ids"], ascending=[False, True]
    )


__all__ = ["duplicate_group_guidance", "make_duplicate_candidates"]
