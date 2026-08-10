"""Shared repeated-measures tests and multiplicity-control rules."""

from __future__ import annotations

from typing import Any, Callable, Sequence

import numpy as np
import pandas as pd


REPEATED_MEASURE_METRICS = (
    "technical",
    "organisational",
    "validation_score",
    "overall_balanced_score",
)


def _rank_biserial(stats: Any, left: pd.Series, right: pd.Series) -> float:
    difference = pd.to_numeric(left, errors="coerce") - pd.to_numeric(right, errors="coerce")
    nonzero = difference.dropna()
    nonzero = nonzero[~np.isclose(nonzero, 0.0)]
    if nonzero.empty:
        return 0.0
    ranks = stats.rankdata(np.abs(nonzero.to_numpy(dtype=float)))
    positive = float(ranks[nonzero.to_numpy(dtype=float) > 0].sum())
    negative = float(ranks[nonzero.to_numpy(dtype=float) < 0].sum())
    total = positive + negative
    return (positive - negative) / total if total else 0.0


def run_repeated_measure_tests(
    score_wide: pd.DataFrame,
    *,
    id_column: str,
    approaches: Sequence[str],
    stats: Any,
    statistical_n_note: Callable[[int], str],
    metrics: Sequence[str] = REPEATED_MEASURE_METRICS,
) -> pd.DataFrame:
    """Run Friedman tests and paired post-hoc tests on one complete-case set."""

    if stats is None:
        return pd.DataFrame([{
            "test_family": "repeated_measure_scores",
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
    if score_wide.empty:
        return pd.DataFrame()

    rows: list[dict[str, Any]] = []
    approach_order = list(approaches)
    for metric in metrics:
        pivot = score_wide.pivot_table(
            index=id_column,
            columns="approach",
            values=metric,
            aggfunc="mean",
        )
        missing = [approach for approach in approach_order if approach not in pivot.columns]
        if missing:
            rows.append({
                "test_family": "repeated_measure_scores",
                "test": "not_run_missing_approach",
                "target": metric,
                "grouping": "approach",
                "n": 0,
                "statistic": np.nan,
                "p_value": np.nan,
                "effect_size": np.nan,
                "effect_size_name": "Kendalls W",
                "min_expected_count": np.nan,
                "statistical_note": f"Not run: missing approach score columns {', '.join(missing)}.",
                "article_use_note": "Repeated-measures tests require all four approach columns.",
            })
            continue

        complete = pivot[approach_order].dropna()
        n_complete = int(len(complete))
        if n_complete >= 5:
            statistic, p_value = stats.friedmanchisquare(
                *[complete[approach].to_numpy(dtype=float) for approach in approach_order]
            )
            kendalls_w = float(statistic / (n_complete * (len(approach_order) - 1)))
            rows.append({
                "test_family": "repeated_measure_scores",
                "test": "friedman",
                "target": metric,
                "grouping": "approach",
                "n": n_complete,
                "statistic": float(statistic),
                "p_value": float(p_value),
                "effect_size": kendalls_w,
                "effect_size_name": "Kendalls W",
                "min_expected_count": np.nan,
                "statistical_note": statistical_n_note(n_complete),
                "article_use_note": "Exploratory repeated-measures comparison among respondents scoring all approaches.",
            })
        else:
            rows.append({
                "test_family": "repeated_measure_scores",
                "test": "not_run_low_n",
                "target": metric,
                "grouping": "approach",
                "n": n_complete,
                "statistic": np.nan,
                "p_value": np.nan,
                "effect_size": np.nan,
                "effect_size_name": "Kendalls W",
                "min_expected_count": np.nan,
                "statistical_note": statistical_n_note(n_complete),
                "article_use_note": "Too few complete repeated-measures cases for Friedman test.",
            })
            continue

        for left_index, left in enumerate(approach_order):
            for right in approach_order[left_index + 1:]:
                paired = complete[[left, right]]
                difference = paired[left] - paired[right]
                if np.allclose(difference, 0, equal_nan=True):
                    statistic, p_value, effect_size = 0.0, 1.0, 0.0
                else:
                    statistic, p_value = stats.wilcoxon(
                        paired[left], paired[right], zero_method="wilcox", alternative="two-sided"
                    )
                    effect_size = _rank_biserial(stats, paired[left], paired[right])
                rows.append({
                    "test_family": "repeated_measure_scores",
                    "test": "wilcoxon_signed_rank",
                    "target": metric,
                    "grouping": f"{left} vs {right}",
                    "n": n_complete,
                    "statistic": float(statistic),
                    "p_value": float(p_value),
                    "effect_size": float(effect_size),
                    "effect_size_name": "Rank-biserial correlation",
                    "min_expected_count": np.nan,
                    "statistical_note": statistical_n_note(n_complete) + f" Positive values favor {left}; negative values favor {right}.",
                    "article_use_note": "Exploratory post-hoc comparison on the complete-case subset used for the corresponding Friedman test; use with FDR-adjusted p-values.",
                })
    return pd.DataFrame(rows)


def apply_fdr_by_family(tests: pd.DataFrame) -> pd.DataFrame:
    """Apply BH correction to declared families and attach omnibus gate flags."""

    if tests.empty or "p_value" not in tests.columns:
        return tests
    out = tests.copy()
    if "test_family" not in out.columns:
        out["test_family"] = "other_exploratory_tests"
    out["p_value_fdr_bh_within_family"] = np.nan
    out["significant_raw_0_05"] = pd.to_numeric(out["p_value"], errors="coerce").le(0.05)
    out["significant_fdr_0_05"] = False
    repeated_friedman = out["test_family"].eq("repeated_measure_scores") & out["test"].eq("friedman")
    repeated_posthoc = out["test_family"].eq("repeated_measure_scores") & out["test"].eq("wilcoxon_signed_rank")
    out["fdr_adjustment_scope"] = out["test_family"].astype(str)
    out.loc[repeated_friedman, "fdr_adjustment_scope"] = "repeated_measure_scores:four_omnibus_friedman_tests"
    out.loc[repeated_posthoc, "fdr_adjustment_scope"] = (
        "repeated_measure_scores:"
        + out.loc[repeated_posthoc, "target"].astype(str)
        + ":six_posthoc_contrasts"
    )
    for _, group in out.groupby("fdr_adjustment_scope", dropna=False):
        p_values = pd.to_numeric(group["p_value"], errors="coerce").dropna().sort_values()
        if p_values.empty:
            continue
        ranks = np.arange(1, len(p_values) + 1)
        adjusted = np.minimum.accumulate(
            (p_values.to_numpy() * len(p_values) / ranks)[::-1]
        )[::-1]
        adjusted = np.clip(adjusted, 0, 1)
        out.loc[p_values.index, "p_value_fdr_bh_within_family"] = adjusted
        out.loc[p_values.index, "significant_fdr_0_05"] = adjusted <= 0.05

    raw_omnibus = out.loc[repeated_friedman].set_index("target")["p_value"]
    adjusted_omnibus = out.loc[repeated_friedman].set_index("target")["p_value_fdr_bh_within_family"]
    out["parent_omnibus_p_value"] = np.nan
    out["parent_omnibus_p_value_fdr_bh"] = np.nan
    out.loc[repeated_posthoc, "parent_omnibus_p_value"] = out.loc[repeated_posthoc, "target"].map(raw_omnibus)
    out.loc[repeated_posthoc, "parent_omnibus_p_value_fdr_bh"] = out.loc[repeated_posthoc, "target"].map(adjusted_omnibus)
    out["posthoc_parent_omnibus_raw_pass"] = pd.Series(pd.NA, index=out.index, dtype="boolean")
    out["posthoc_parent_omnibus_fdr_pass"] = pd.Series(pd.NA, index=out.index, dtype="boolean")
    out.loc[repeated_posthoc, "posthoc_parent_omnibus_raw_pass"] = out.loc[repeated_posthoc, "parent_omnibus_p_value"].le(0.05)
    out.loc[repeated_posthoc, "posthoc_parent_omnibus_fdr_pass"] = out.loc[repeated_posthoc, "parent_omnibus_p_value_fdr_bh"].le(0.05)
    # Public alias used by the general analysis entry point.
    out["p_value_fdr_bh"] = out["p_value_fdr_bh_within_family"]
    return out
