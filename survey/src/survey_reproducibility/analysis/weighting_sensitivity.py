"""Sensitivity analysis for alternative dimension-level index weights."""

from __future__ import annotations

from collections import OrderedDict
from typing import Any, Callable, Mapping, Sequence

import numpy as np
import pandas as pd

from . import statistical_testing


DIMENSION_WEIGHTING_SCENARIOS: Mapping[str, Mapping[str, Any]] = OrderedDict({
    "primary_45_35_20": {
        "label": "Primary 45/35/20",
        "technical": 0.45,
        "organisational": 0.35,
        "validation_score": 0.20,
        "justification": "Primary researcher-defined dimension weights",
    },
    "equal_dimensions": {
        "label": "Equal dimensions",
        "technical": 1 / 3,
        "organisational": 1 / 3,
        "validation_score": 1 / 3,
        "justification": "No priority among the three dimensions",
    },
    "technical_organisational_balance": {
        "label": "Technical-organisational balance 40/40/20",
        "technical": 0.40,
        "organisational": 0.40,
        "validation_score": 0.20,
        "justification": "Equal emphasis on the two principal performance dimensions",
    },
    "validation_emphasis": {
        "label": "Validation emphasis 40/30/30",
        "technical": 0.40,
        "organisational": 0.30,
        "validation_score": 0.30,
        "justification": "Higher validation weight without changing included dimensions",
    },
})

COMPONENTS = ("technical", "organisational", "validation_score")


def _bh_adjust(values: pd.Series) -> pd.Series:
    numeric = pd.to_numeric(values, errors="coerce")
    result = pd.Series(np.nan, index=values.index, dtype=float)
    ordered = numeric.dropna().sort_values()
    if ordered.empty:
        return result
    ranks = np.arange(1, len(ordered) + 1)
    adjusted = np.minimum.accumulate(
        (ordered.to_numpy() * len(ordered) / ranks)[::-1]
    )[::-1]
    result.loc[ordered.index] = np.clip(adjusted, 0, 1)
    return result


def _validate_scenarios(scenarios: Mapping[str, Mapping[str, Any]]) -> None:
    for scenario, config in scenarios.items():
        weights = [float(config[component]) for component in COMPONENTS]
        if any(weight < 0 for weight in weights):
            raise ValueError(f"Negative dimension weight in {scenario}")
        if not np.isclose(sum(weights), 1.0):
            raise ValueError(f"Dimension weights must sum to 1 in {scenario}")


def build_dimension_weighting_sensitivity(
    score_wide: pd.DataFrame,
    *,
    respondent_column: str,
    approaches: Sequence[str],
    stats: Any,
    statistical_n_note: Callable[[int], str],
    scenarios: Mapping[str, Mapping[str, Any]] = DIMENSION_WEIGHTING_SCENARIOS,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compare dimension weights on one fixed complete respondent set."""

    _validate_scenarios(scenarios)
    if score_wide.empty:
        return pd.DataFrame(), pd.DataFrame()
    required = {respondent_column, "approach", *COMPONENTS}
    missing = sorted(required - set(score_wide.columns))
    if missing:
        raise ValueError(f"Missing score columns for weighting sensitivity: {missing}")

    approach_order = list(approaches)
    complete_ids: set[str] | None = None
    for component in COMPONENTS:
        pivot = score_wide.pivot_table(
            index=respondent_column,
            columns="approach",
            values=component,
            aggfunc="mean",
        )
        if not all(approach in pivot.columns for approach in approach_order):
            return pd.DataFrame(), pd.DataFrame()
        component_ids = set(pivot[approach_order].dropna().index.astype(str))
        complete_ids = component_ids if complete_ids is None else complete_ids & component_ids
    fixed_ids = complete_ids or set()
    scoped = score_wide.loc[score_wide[respondent_column].astype(str).isin(fixed_ids)].copy()
    if scoped.empty:
        return pd.DataFrame(), pd.DataFrame()

    summary_rows: list[dict[str, Any]] = []
    posthoc_tables: list[pd.DataFrame] = []
    for scenario, config in scenarios.items():
        weighted = sum(
            scoped[component] * float(config[component]) for component in COMPONENTS
        )
        scenario_scores = scoped[[respondent_column, "approach", "approach_label"]].copy()
        scenario_scores["overall_balanced_score"] = weighted
        tests = statistical_testing.run_repeated_measure_tests(
            scenario_scores,
            id_column=respondent_column,
            approaches=approach_order,
            stats=stats,
            statistical_n_note=statistical_n_note,
            metrics=("overall_balanced_score",),
        )
        tests = statistical_testing.apply_fdr_by_family(tests)
        omnibus = tests.loc[tests["test"].eq("friedman")]
        omnibus_row = omnibus.iloc[0] if not omnibus.empty else pd.Series(dtype=object)

        score_pivot = scenario_scores.pivot_table(
            index=respondent_column,
            columns="approach",
            values="overall_balanced_score",
            aggfunc="mean",
        )[approach_order].dropna()
        means = score_pivot.mean().sort_values(ascending=False)
        ranks = means.rank(ascending=False, method="min")
        for approach in approach_order:
            values = score_pivot[approach]
            summary_rows.append({
                "scenario": scenario,
                "scenario_label": config["label"],
                "justification": config["justification"],
                "technical_weight": float(config["technical"]),
                "organisational_weight": float(config["organisational"]),
                "validation_weight": float(config["validation_score"]),
                "fixed_common_sample": True,
                "n_complete_four_approaches": int(len(score_pivot)),
                "approach": approach,
                "mean": float(values.mean()),
                "median": float(values.median()),
                "std": float(values.std()),
                "rank": float(ranks[approach]),
                "ranking": " > ".join(means.index.astype(str)),
                "friedman_statistic": omnibus_row.get("statistic", np.nan),
                "friedman_p_value": omnibus_row.get("p_value", np.nan),
                "kendalls_w": omnibus_row.get("effect_size", np.nan),
            })

        posthoc = tests.loc[tests["test"].eq("wilcoxon_signed_rank")].copy()
        if not posthoc.empty:
            posthoc.insert(0, "scenario", scenario)
            posthoc.insert(1, "scenario_label", config["label"])
            posthoc["technical_weight"] = float(config["technical"])
            posthoc["organisational_weight"] = float(config["organisational"])
            posthoc["validation_weight"] = float(config["validation_score"])
            paired_means: list[float] = []
            paired_medians: list[float] = []
            directions: list[str] = []
            for comparison in posthoc["grouping"].astype(str):
                left, right = comparison.split(" vs ", maxsplit=1)
                differences = score_pivot[left] - score_pivot[right]
                mean_difference = float(differences.mean())
                paired_means.append(mean_difference)
                paired_medians.append(float(differences.median()))
                directions.append(left if mean_difference > 0 else right if mean_difference < 0 else "tie")
            posthoc["mean_paired_difference_left_minus_right"] = paired_means
            posthoc["median_paired_difference_left_minus_right"] = paired_medians
            posthoc["favoured_approach"] = directions
            posthoc_tables.append(posthoc)

    summary = pd.DataFrame(summary_rows)
    if not summary.empty:
        omnibus_by_scenario = summary.drop_duplicates("scenario").set_index("scenario")["friedman_p_value"]
        omnibus_adjusted = _bh_adjust(omnibus_by_scenario)
        summary["friedman_p_value_fdr_across_weighting_scenarios"] = summary["scenario"].map(omnibus_adjusted)
        summary["friedman_significant_fdr_across_weighting_scenarios"] = summary[
            "friedman_p_value_fdr_across_weighting_scenarios"
        ].le(0.05)

    posthoc = pd.concat(posthoc_tables, ignore_index=True, sort=False) if posthoc_tables else pd.DataFrame()
    if not posthoc.empty:
        stability_rows: list[dict[str, Any]] = []
        for comparison, group in posthoc.groupby("grouping", sort=False):
            directions = group["favoured_approach"].dropna().astype(str)
            significance = group["significant_fdr_0_05"].fillna(False).astype(bool)
            stability_rows.append({
                "grouping": comparison,
                "direction_stable_across_weightings": bool(directions.nunique() == 1),
                "favoured_approach_across_weightings": directions.iloc[0] if directions.nunique() == 1 else "varies",
                "significant_in_all_weightings": bool(significance.all()),
                "significant_in_any_weighting": bool(significance.any()),
                "significance_stable_across_weightings": bool(significance.nunique() == 1),
            })
        posthoc = posthoc.merge(pd.DataFrame(stability_rows), on="grouping", how="left")
        posthoc = posthoc.drop(columns=["min_expected_count"], errors="ignore")
    return summary, posthoc
