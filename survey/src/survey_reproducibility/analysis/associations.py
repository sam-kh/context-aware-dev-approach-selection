"""Exploratory profile-association analyses."""

from __future__ import annotations

import math
from typing import Any, Dict, List

import numpy as np
import pandas as pd

from . import pipeline as base


def statistical_n_note(n: int) -> str:
    if n < 5:
        return "Not run: fewer than 5 paired/eligible observations."
    if n < 15:
        return "Low n; interpret cautiously."
    return "Exploratory; interpret with effect size and descriptive pattern."


def run_profile_chi_square(profile: pd.DataFrame, exposure: pd.DataFrame) -> pd.DataFrame:
    stats = base.scipy_stats
    rows: List[Dict[str, Any]] = []
    if stats is None:
        return pd.DataFrame([{
            "test_family": "profile_association",
            "test": "not_run",
            "target": "scipy",
            "grouping": "",
            "n": np.nan,
            "statistic": np.nan,
            "p_value": np.nan,
            "effect_size": np.nan,
            "effect_size_name": "Install scipy to enable tests",
            "article_use_note": "Exploratory only.",
        }])
    if profile.empty or exposure.empty:
        return pd.DataFrame()
    merged = exposure.merge(
        profile[["respondent_id", "profile_segment", "technical_profile", "business_or_citizen_profile", "ai_governance_constraint"]],
        on="respondent_id",
        how="left",
    )
    for approach in base.APPROACHES:
        sub = merged[merged["approach"] == approach]
        for variable in ["profile_segment", "technical_profile", "business_or_citizen_profile", "ai_governance_constraint"]:
            table = pd.crosstab(sub[variable], sub["personal_use"])
            if table.shape[0] < 2 or table.shape[1] < 2:
                continue
            n = table.to_numpy().sum()
            chi2, chi_p, _dof, expected = stats.chi2_contingency(table, correction=False)
            min_expected = float(np.min(expected)) if expected.size else np.nan
            is_small_2x2 = table.shape == (2, 2) and pd.notna(min_expected) and min_expected < 5

            if is_small_2x2:
                odds_ratio, p = stats.fisher_exact(table.to_numpy())
                test_name = "fisher_exact"
                statistic = odds_ratio
                effect_size = odds_ratio
                effect_size_name = "Odds ratio"
                note = "Fisher exact used because a 2x2 table had expected counts below 5."
            else:
                test_name = "chi_square"
                statistic = chi2
                p = chi_p
                effect_size = math.sqrt(chi2 / (n * (min(table.shape) - 1))) if n and min(table.shape) > 1 else np.nan
                effect_size_name = "Cramers V"
                note = statistical_n_note(int(n))
                if pd.notna(min_expected) and min_expected < 5:
                    note += " Some expected counts are below 5; interpret chi-square cautiously."

            rows.append({
                "test_family": "profile_association",
                "test": test_name,
                "target": f"{approach} personal_use",
                "grouping": variable,
                "n": int(n),
                "statistic": statistic,
                "p_value": p,
                "effect_size": effect_size,
                "effect_size_name": effect_size_name,
                "min_expected_count": min_expected,
                "statistical_note": note,
                "article_use_note": "Exploratory association; not causal.",
            })
    return pd.DataFrame(rows)


__all__ = ["run_profile_chi_square"]
