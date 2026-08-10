"""Shared score construction and aggregation rules for survey pipelines."""

from __future__ import annotations

from typing import Any, Callable, Mapping

import numpy as np
import pandas as pd

from ..config import load_config


_SCORING_CONFIG = load_config("scoring")
OVERALL_SCORE_WEIGHTS = dict(_SCORING_CONFIG["primary_dimension_weights"])
REFERENCE_SCORE_WEIGHTS = dict(_SCORING_CONFIG["reference_dimension_weights"])
COVERAGE_SENSITIVITY_SCENARIOS = {
    name: dict(specification)
    for name, specification in _SCORING_CONFIG["coverage_sensitivity_scenarios"].items()
}
MIN_OVERALL_WEIGHT_COVERAGE = float(_SCORING_CONFIG["minimum_overall_weight_coverage"])
MIN_DIMENSION_ITEM_COVERAGE = float(_SCORING_CONFIG["minimum_dimension_item_coverage"])


def is_attention_criterion(value: Any) -> bool:
    """Return whether a grid row is an embedded attention check."""

    return "attention check" in str(value).strip().lower()


def weighted_available_mean(
    row: pd.Series,
    weights: Mapping[str, float],
) -> tuple[float, float]:
    """Return the renormalised weighted mean and available-weight coverage."""

    total_weight = float(sum(weights.values()))
    if total_weight <= 0:
        raise ValueError("Score weights must have a positive sum")
    available = 0.0
    weighted = 0.0
    for column, weight in weights.items():
        value = row.get(column, np.nan)
        if pd.notna(value):
            weighted += float(value) * float(weight)
            available += float(weight)
    if available == 0:
        return np.nan, 0.0
    return weighted / available, available / total_weight


def aggregate_score_rows(
    long: pd.DataFrame,
    *,
    id_column: str,
    minimum_dimension_coverage: float = MIN_DIMENSION_ITEM_COVERAGE,
    minimum_overall_coverage: float = MIN_OVERALL_WEIGHT_COVERAGE,
    score_weights: Mapping[str, float] = OVERALL_SCORE_WEIGHTS,
    score_definition: str = "Researcher-defined descriptive index; governance burden reported separately",
    validation_definition: str = "primary",
    reference_validation_scorer: Callable[[Any], float] | None = None,
    normalise_answer: Callable[[Any], str] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Aggregate item-level score rows using one shared coverage specification."""

    if long.empty:
        return pd.DataFrame(), pd.DataFrame()
    if not 0 <= float(minimum_dimension_coverage) <= 1:
        raise ValueError("minimum_dimension_coverage must be between 0 and 1")
    if not 0 <= float(minimum_overall_coverage) <= 1:
        raise ValueError("minimum_overall_coverage must be between 0 and 1")

    working = long.copy()
    if "answered" not in working.columns:
        working["answered"] = working["answer"].map(
            lambda value: bool(str(value).strip()) if pd.notna(value) else False
        )
    if "uncertain_or_unable" not in working.columns:
        working["uncertain_or_unable"] = False

    if validation_definition == "reference":
        if reference_validation_scorer is None or normalise_answer is None:
            raise ValueError("Reference scoring requires a validation scorer and answer normaliser")
        validation_mask = working["dimension"].eq("validation_practices")
        working.loc[validation_mask, "score"] = working.loc[
            validation_mask, "answer"
        ].map(reference_validation_scorer)
        frequency_mask = working["dimension"].eq("validation_frequency")
        not_deployed = working["answer"].map(normalise_answer).eq(
            "The artefacts are not accepted or deployed"
        )
        working.loc[frequency_mask & not_deployed, "score"] = 0.0

    group_columns = [id_column, "approach", "approach_label", "dimension"]
    by_dimension = working.groupby(group_columns, dropna=False).agg(
        score=("score", "mean"),
        answered_cells=("answered", "sum"),
        total_cells=("score", "size"),
        scored_cells=("score", lambda values: int(pd.to_numeric(values, errors="coerce").notna().sum())),
        uncertain_or_unable_cells=("uncertain_or_unable", "sum"),
    ).reset_index()
    by_dimension["item_coverage"] = (
        by_dimension["scored_cells"] / by_dimension["total_cells"].replace({0: np.nan})
    )
    low_coverage = by_dimension["dimension"].isin({"technical", "organisational"}) & by_dimension[
        "item_coverage"
    ].lt(float(minimum_dimension_coverage))
    by_dimension.loc[low_coverage, "score"] = np.nan

    wide = by_dimension.pivot_table(
        index=[id_column, "approach", "approach_label"],
        columns="dimension",
        values="score",
        aggfunc="mean",
    ).reset_index()
    for column in [
        "technical",
        "organisational",
        "governance_burden",
        "validation_frequency",
        "validation_practices",
    ]:
        if column not in wide.columns:
            wide[column] = np.nan
    wide["validation_score"] = wide[["validation_frequency", "validation_practices"]].mean(axis=1)
    wide["governance_low_burden_score"] = 6 - wide["governance_burden"]

    weighted = wide.apply(lambda row: weighted_available_mean(row, score_weights), axis=1)
    wide["overall_balanced_score"] = [result[0] for result in weighted]
    wide["overall_weight_coverage"] = [result[1] for result in weighted]
    wide.loc[
        wide["overall_weight_coverage"].lt(float(minimum_overall_coverage)),
        "overall_balanced_score",
    ] = np.nan
    wide["overall_descriptive_index"] = wide["overall_balanced_score"]
    wide["overall_score_definition"] = score_definition
    wide["minimum_dimension_item_coverage"] = float(minimum_dimension_coverage)
    wide["minimum_overall_weight_coverage"] = float(minimum_overall_coverage)
    wide["validation_definition"] = validation_definition

    coverage = by_dimension.groupby(
        [id_column, "approach", "approach_label"], dropna=False
    ).agg(
        answered_cells=("answered_cells", "sum"),
        scored_cells=("scored_cells", "sum"),
        uncertain_or_unable_cells=("uncertain_or_unable_cells", "sum"),
    ).reset_index()
    wide = wide.merge(coverage, on=[id_column, "approach", "approach_label"], how="left")
    wide["scored_cell_share"] = wide["scored_cells"] / wide["answered_cells"].replace({0: np.nan})
    wide["uncertain_or_unable_share"] = (
        wide["uncertain_or_unable_cells"] / wide["answered_cells"].replace({0: np.nan})
    )
    return wide, by_dimension
