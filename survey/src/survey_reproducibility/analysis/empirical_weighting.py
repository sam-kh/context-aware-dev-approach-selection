"""Q90-informed criterion weighting for descriptive survey synthesis.

Q90 elicits the importance of decision criteria from respondents who report
sufficient direct experience to compare at least two base approaches. The
functions in this module convert those responses into transparent sample-level
weights and apply them to matching approach-rating criteria.

The resulting index is *empirically informed*, not a validated latent measure.
It is deliberately kept separate from the researcher-defined dimensional index
because Q90 does not cover validation and two Q90 criteria do not have an
unambiguous matching approach-performance item.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
import pandas as pd


# Each Q90 criterion is mapped to the approach-rating cells that operationalize
# the same decision consideration. Multiple components are averaged before the
# Q90 weight is applied.
Q90_CRITERION_COMPONENTS: dict[str, tuple[tuple[str, str], ...]] = {
    "Delivery speed and productivity": (
        ("technical", "Productivity"),
        ("technical", "Development speed"),
    ),
    "Development and maintenance cost": (
        ("organisational", "Cost efficiency"),
    ),
    "Output quality and correctness": (
        ("technical", "Output quality"),
        ("technical", "Correctness"),
    ),
    "Maintainability and long-term ownership": (
        ("technical", "Maintainability"),
        ("organisational", "Long-term ownership and control"),
    ),
    "Performance and scalability": (
        ("technical", "Technical performance"),
        ("technical", "Scalability"),
    ),
    "Security and data protection": (
        ("technical", "Security"),
    ),
    "Compliance and governance": (
        ("organisational", "Compliance with organisational requirements"),
    ),
    "Flexibility and customisation": (
        ("technical", "Flexibility and customisation"),
    ),
    "Integration with existing systems": (
        ("technical", "Integration with existing systems"),
    ),
    "Available skills and learning effort": (
        ("organisational", "Fit with available team skills"),
        ("organisational", "Support for learning and skill development"),
    ),
}

Q90_EXCLUDED_CRITERIA: dict[str, str] = {
    "Required human supervision": (
        "Excluded from the criterion index because the corresponding survey "
        "item measures required supervision burden, whose desirable direction "
        "is context-dependent."
    ),
    "Vendor or platform independence": (
        "Excluded from the criterion index because no directly matching "
        "approach-rating item is available."
    ),
}

Q90_EXPECTED_CRITERIA: tuple[str, ...] = tuple(
    list(Q90_CRITERION_COMPONENTS) + list(Q90_EXCLUDED_CRITERIA)
)


def _mapping_description(criterion: str) -> str:
    components = Q90_CRITERION_COMPONENTS.get(criterion, ())
    if not components:
        return ""
    return " | ".join(f"{dimension}:{item}" for dimension, item in components)


def build_q90_empirical_weights(
    direct_importance: pd.DataFrame,
    *,
    minimum_n: int = 30,
) -> pd.DataFrame:
    """Estimate normalized Q90 weights from direct-comparison respondents.

    Weights are the criterion mean importance scores (0--4) normalized to sum
    to one. ``weight_all_q90`` covers all Q90 criteria. ``index_weight`` is
    renormalized over criteria that have a defensible matching approach-rating
    measure and meet the minimum respondent count.
    """

    required = {"criterion", "importance_score"}
    if direct_importance is None or direct_importance.empty:
        grouped: Mapping[str, pd.Series] = {}
    else:
        missing = required - set(direct_importance.columns)
        if missing:
            raise KeyError(f"Q90 importance table is missing columns: {sorted(missing)}")
        grouped = {
            str(criterion): pd.to_numeric(group["importance_score"], errors="coerce").dropna()
            for criterion, group in direct_importance.groupby("criterion", dropna=False)
        }

    rows: list[dict[str, Any]] = []
    for criterion in Q90_EXPECTED_CRITERIA:
        scores = grouped.get(criterion, pd.Series(dtype=float))
        n = int(scores.shape[0])
        mean = float(scores.mean()) if n else np.nan
        mapped = criterion in Q90_CRITERION_COMPONENTS
        minimum_n_met = n >= int(minimum_n)
        included = mapped and minimum_n_met and np.isfinite(mean) and mean > 0
        rows.append(
            {
                "criterion": criterion,
                "n_scored": n,
                "mean_importance_0_to_4": mean,
                "median_importance_0_to_4": float(scores.median()) if n else np.nan,
                "std_importance_0_to_4": float(scores.std()) if n > 1 else np.nan,
                "mapped_to_approach_score": mapped,
                "minimum_sample_met": minimum_n_met,
                "included_in_q90_index": included,
                "mapped_components": _mapping_description(criterion),
                "exclusion_reason": Q90_EXCLUDED_CRITERIA.get(criterion, ""),
                "weight_source": "Normalized mean Q90 importance among direct-comparison-eligible primary respondents",
                "interpretation": "Empirically informed sample preference weight; not a validated measurement-model parameter",
            }
        )

    weights = pd.DataFrame(rows)
    all_total = weights["mean_importance_0_to_4"].where(
        weights["mean_importance_0_to_4"].gt(0)
    ).sum(min_count=1)
    weights["weight_all_q90"] = weights["mean_importance_0_to_4"] / all_total

    included_total = weights.loc[
        weights["included_in_q90_index"], "mean_importance_0_to_4"
    ].sum(min_count=1)
    weights["index_weight"] = np.where(
        weights["included_in_q90_index"],
        weights["mean_importance_0_to_4"] / included_total,
        np.nan,
    )
    weights["minimum_required_n"] = int(minimum_n)
    weights["mapped_weight_share_of_all_q90"] = weights.loc[
        weights["included_in_q90_index"], "weight_all_q90"
    ].sum(min_count=1)
    return weights.sort_values(
        ["included_in_q90_index", "index_weight", "mean_importance_0_to_4"],
        ascending=[False, False, False],
        na_position="last",
    ).reset_index(drop=True)


def build_q90_weighted_scores(
    score_long: pd.DataFrame,
    weights: pd.DataFrame,
    *,
    direct_importance: pd.DataFrame | None = None,
    minimum_weight_coverage: float = 0.75,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Apply sample-level Q90 weights to respondent-by-approach ratings.

    Returns a criterion-level respondent table and a respondent-by-approach
    score table. The Q90-weighted score is emitted only when the available
    mapped weight reaches ``minimum_weight_coverage``.
    """

    if score_long is None or score_long.empty or weights is None or weights.empty:
        return pd.DataFrame(), pd.DataFrame()

    required = {"approach", "approach_label", "dimension", "criterion", "score"}
    missing = required - set(score_long.columns)
    if missing:
        raise KeyError(f"Score-long table is missing columns: {sorted(missing)}")

    id_col = "respondent_id" if "respondent_id" in score_long.columns else "row_number"
    base_cols = [id_col, "approach", "approach_label"]
    eligible_weights = weights.loc[
        weights["included_in_q90_index"].fillna(False),
        ["criterion", "index_weight"],
    ].dropna(subset=["index_weight"])
    if eligible_weights.empty:
        return pd.DataFrame(), pd.DataFrame()

    weight_by_criterion = dict(
        zip(eligible_weights["criterion"].astype(str), eligible_weights["index_weight"].astype(float))
    )

    component_tables: list[pd.DataFrame] = []
    numeric_scores = score_long.copy()
    numeric_scores["score"] = pd.to_numeric(numeric_scores["score"], errors="coerce")
    for q90_criterion, component_pairs in Q90_CRITERION_COMPONENTS.items():
        if q90_criterion not in weight_by_criterion:
            continue
        mask = pd.Series(False, index=numeric_scores.index)
        for dimension, criterion in component_pairs:
            mask |= numeric_scores["dimension"].eq(dimension) & numeric_scores["criterion"].eq(criterion)
        subset = numeric_scores.loc[mask & numeric_scores["score"].notna(), base_cols + ["score"]]
        if subset.empty:
            continue
        component = subset.groupby(base_cols, dropna=False, as_index=False).agg(
            criterion_score=("score", "mean"),
            component_scores_available=("score", "count"),
        )
        component["q90_criterion"] = q90_criterion
        component["q90_weight"] = weight_by_criterion[q90_criterion]
        component["mapped_components_expected"] = len(component_pairs)
        component_tables.append(component)

    if not component_tables:
        return pd.DataFrame(), pd.DataFrame()
    criterion_long = pd.concat(component_tables, ignore_index=True)

    all_ids = score_long[base_cols].drop_duplicates().reset_index(drop=True)
    criterion_pivot = criterion_long.pivot_table(
        index=base_cols,
        columns="q90_criterion",
        values="criterion_score",
        aggfunc="mean",
    ).reset_index()
    wide = all_ids.merge(criterion_pivot, on=base_cols, how="left")

    weighted_total = pd.Series(0.0, index=wide.index)
    available_weight = pd.Series(0.0, index=wide.index)
    available_count = pd.Series(0, index=wide.index, dtype=int)
    mapped_criteria = list(weight_by_criterion)
    for criterion in mapped_criteria:
        if criterion not in wide.columns:
            wide[criterion] = np.nan
        present = pd.to_numeric(wide[criterion], errors="coerce").notna()
        available_weight += present.astype(float) * float(weight_by_criterion[criterion])
        weighted_total += pd.to_numeric(wide[criterion], errors="coerce").fillna(0.0) * float(weight_by_criterion[criterion])
        available_count += present.astype(int)

    wide["q90_weight_coverage"] = available_weight
    wide["q90_mapped_criterion_coverage"] = available_count / max(1, len(mapped_criteria))
    wide["q90_weighted_score"] = weighted_total / available_weight.replace({0: np.nan})
    wide.loc[
        wide["q90_weight_coverage"].lt(float(minimum_weight_coverage)),
        "q90_weighted_score",
    ] = np.nan
    wide["q90_equal_mapped_score"] = wide[mapped_criteria].mean(axis=1, skipna=True)
    wide.loc[
        wide["q90_mapped_criterion_coverage"].lt(float(minimum_weight_coverage)),
        "q90_equal_mapped_score",
    ] = np.nan

    direct_ids: set[Any] = set()
    if direct_importance is not None and not direct_importance.empty and id_col in direct_importance.columns:
        direct_ids = set(direct_importance[id_col].dropna().tolist())
    wide["q90_direct_comparison_eligible"] = wide[id_col].isin(direct_ids)
    wide["q90_minimum_weight_coverage"] = float(minimum_weight_coverage)
    wide["q90_score_definition"] = (
        "Q90 mean-importance-weighted index over mapped approach-rating criteria; "
        "validation, supervision burden, and vendor independence are not included"
    )
    return criterion_long, wide


def summarize_q90_weighted_scores(weighted_wide: pd.DataFrame) -> pd.DataFrame:
    """Summarize Q90-weighted and equal-mapped criterion indices by approach."""

    if weighted_wide is None or weighted_wide.empty:
        return pd.DataFrame()

    rows: list[dict[str, Any]] = []
    scopes = {
        "all_primary_with_approach_scores": pd.Series(True, index=weighted_wide.index),
        "q90_direct_comparison_eligible_only": weighted_wide["q90_direct_comparison_eligible"].fillna(False).astype(bool),
    }
    metrics = {
        "q90_empirical": "q90_weighted_score",
        "equal_mapped_criteria": "q90_equal_mapped_score",
    }
    for scope, mask in scopes.items():
        scoped = weighted_wide.loc[mask].copy()
        for scenario, metric in metrics.items():
            scenario_rows: list[dict[str, Any]] = []
            for (approach, label), group in scoped.groupby(["approach", "approach_label"], dropna=False):
                values = pd.to_numeric(group[metric], errors="coerce").dropna()
                scenario_rows.append(
                    {
                        "analysis_scope": scope,
                        "weighting_scenario": scenario,
                        "metric": metric,
                        "approach": approach,
                        "approach_label": label,
                        "n_with_score": int(values.shape[0]),
                        "mean": values.mean(),
                        "median": values.median(),
                        "std": values.std(),
                        "mean_weight_coverage": pd.to_numeric(group["q90_weight_coverage"], errors="coerce").mean(),
                        "interpretation": (
                            "Empirically informed Q90 criterion weighting"
                            if scenario == "q90_empirical"
                            else "Equal weighting over the same mapped criteria"
                        ),
                    }
                )
            if scenario_rows:
                frame = pd.DataFrame(scenario_rows)
                frame["rank"] = frame["mean"].rank(method="min", ascending=False)
                rows.extend(frame.to_dict("records"))
    return pd.DataFrame(rows)


def build_q90_weighting_sensitivity(
    q90_summary: pd.DataFrame,
    score_wide: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Combine Q90/equal criterion rankings with the primary dimensional index.

    The dimensional index is included only as a reference scenario because it
    includes validation and therefore does not operationalize exactly the same
    construct as the Q90 criterion index.
    """

    if q90_summary is None or q90_summary.empty:
        return pd.DataFrame()
    rows = q90_summary.copy()
    rows["comparison_note"] = (
        "Q90 and equal scenarios use the same mapped criteria and are directly comparable."
    )

    reference_rows: list[dict[str, Any]] = []
    if score_wide is not None and not score_wide.empty and "overall_balanced_score" in score_wide.columns:
        id_col = "respondent_id" if "respondent_id" in score_wide.columns else "row_number"
        scopes: dict[str, pd.Series] = {
            "all_primary_with_approach_scores": pd.Series(True, index=score_wide.index),
        }
        # If direct-comparison eligibility was merged into the score table, also
        # emit a matched reference. Otherwise the all-primary reference remains.
        if "q90_direct_comparison_eligible" in score_wide.columns:
            scopes["q90_direct_comparison_eligible_only"] = score_wide[
                "q90_direct_comparison_eligible"
            ].fillna(False).astype(bool)
        for scope, mask in scopes.items():
            scoped = score_wide.loc[mask]
            temp: list[dict[str, Any]] = []
            for (approach, label), group in scoped.groupby(["approach", "approach_label"], dropna=False):
                values = pd.to_numeric(group["overall_balanced_score"], errors="coerce").dropna()
                temp.append(
                    {
                        "analysis_scope": scope,
                        "weighting_scenario": "researcher_defined_dimension_index_reference",
                        "metric": "overall_balanced_score",
                        "approach": approach,
                        "approach_label": label,
                        "n_with_score": int(values.shape[0]),
                        "mean": values.mean(),
                        "median": values.median(),
                        "std": values.std(),
                        "mean_weight_coverage": pd.to_numeric(group.get("overall_weight_coverage"), errors="coerce").mean(),
                        "interpretation": "Reference dimensional index using researcher-defined weights",
                        "comparison_note": (
                            "Reference only: this index includes validation and is not directly commensurate "
                            "with the Q90 mapped-criterion indices."
                        ),
                    }
                )
            if temp:
                frame = pd.DataFrame(temp)
                frame["rank"] = frame["mean"].rank(method="min", ascending=False)
                reference_rows.extend(frame.to_dict("records"))

    combined = pd.concat([rows, pd.DataFrame(reference_rows)], ignore_index=True, sort=False)
    q90_ranks = combined.loc[
        combined["weighting_scenario"].eq("q90_empirical"),
        ["analysis_scope", "approach", "rank"],
    ].rename(columns={"rank": "q90_empirical_rank"})
    combined = combined.merge(q90_ranks, on=["analysis_scope", "approach"], how="left")
    combined["rank_difference_vs_q90"] = combined["rank"] - combined["q90_empirical_rank"]
    return combined.sort_values(
        ["analysis_scope", "weighting_scenario", "rank", "approach"],
        na_position="last",
    ).reset_index(drop=True)
