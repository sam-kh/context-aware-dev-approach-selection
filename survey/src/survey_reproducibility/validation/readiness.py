"""Cross-table readiness checks for article-facing analytical outputs."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

import pandas as pd


def build_readiness_checks(
    profile: pd.DataFrame,
    primary_tables: Mapping[str, pd.DataFrame],
    score_long: pd.DataFrame,
    methods_flow: pd.DataFrame,
    *,
    is_attention_criterion: Callable[[Any], bool],
) -> pd.DataFrame:
    """Check analytical scope, score hygiene, and reported sample flow."""

    primary_ids = set(profile.loc[profile["included_primary"], "respondent_id"].astype(str))
    rows: list[dict[str, Any]] = [{
        "check": "primary_dataset_nonempty",
        "status": "PASS" if primary_ids else "FAIL",
        "detail": f"Primary retained respondents: {len(primary_ids)}",
    }]
    attention_rows = (
        int(score_long["criterion"].map(is_attention_criterion).sum())
        if not score_long.empty
        else 0
    )
    rows.append({
        "check": "attention_checks_excluded_from_scores",
        "status": "PASS" if attention_rows == 0 else "FAIL",
        "detail": f"Attention-check score rows: {attention_rows}",
    })
    for name, table in primary_tables.items():
        if table is None or table.empty or "respondent_id" not in table.columns:
            continue
        table_ids = set(table["respondent_id"].fillna("").astype(str))
        non_primary = table_ids - primary_ids
        rows.append({
            "check": f"{name}_contains_only_primary_respondents",
            "status": "PASS" if not non_primary else "FAIL",
            "detail": f"Non-primary respondent ids in table: {len(non_primary)}",
        })
    retained_row = methods_flow.loc[
        methods_flow["stage"].eq("Retained primary analytical dataset")
    ]
    retained_n = int(retained_row["n"].iloc[0]) if not retained_row.empty else 0
    rows.append({
        "check": "reported_primary_n_matches_profile",
        "status": "PASS" if retained_n == len(primary_ids) else "FAIL",
        "detail": f"Methods flow retained n={retained_n}; profile retained n={len(primary_ids)}",
    })
    return pd.DataFrame(rows)
