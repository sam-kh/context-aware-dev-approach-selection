#!/usr/bin/env python3
"""
Article-ready survey results pipeline.

This module applies the stricter article-reporting specification. It keeps
the raw export untouched, defines a primary analytical dataset from the Quality
Control verdict, excludes attention-check rows from scores, and exports only
primary-retained rows in article-facing tables.
"""

from __future__ import annotations

import argparse
import logging
import math
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from ..settings import (
    DEFAULT_MIN_QC_MATCH_RATE,
    DEFAULT_Q90_MIN_SCORE_COVERAGE,
    DEFAULT_Q90_MIN_WEIGHT_N,
    DEFAULT_SMALL_CELL_THRESHOLD,
    get_project_root,
    validate_runtime_defaults,
)
from ..common import (
    configure_package_tempdir,
    find_default_workbook,
    markdown_table as render_markdown_table,
)
from ..trace_logging import configure_file_logger, log_event, log_exception, setup_file_logger
from ..provenance import write_run_manifest
from ..privacy import (
    build_privacy_manifest,
    clean_public_csv_directory,
    public_csv_name,
    sanitize_public_table,
    sanitize_public_tables,
    configure_public_small_cell_threshold,
)

from ..analysis import pipeline as base
from . import extensions
from ..analysis import empirical_weighting
from ..analysis import score_definitions as scoring
from ..analysis import statistical_testing
from ..analysis import associations
from ..validation import readiness
from ..analysis import weighting_sensitivity
from ..analysis import sensitivity as canonical_sensitivity
from . import sensitivity_outputs
from . import article_outputs as canonical_article_outputs


PACKAGE_ROOT = get_project_root()
DATA_DIR = PACKAGE_ROOT / "data"
DEFAULT_OUTPUT_DIR = PACKAGE_ROOT / "survey-results"
PACKAGE_TEMP_DIR = configure_package_tempdir(PACKAGE_ROOT)
LOGGER = setup_file_logger("survey_reproducibility.reporting.article_pipeline", PACKAGE_ROOT, __file__)

SCORE_WEIGHTS = dict(base.OVERALL_SCORE_WEIGHTS)
MIN_OVERALL_WEIGHT_COVERAGE = base.MIN_OVERALL_WEIGHT_COVERAGE
MIN_DIMENSION_ITEM_COVERAGE = base.MIN_DIMENSION_ITEM_COVERAGE

REFERENCE_SCORE_WEIGHTS = dict(scoring.REFERENCE_SCORE_WEIGHTS)
COVERAGE_SENSITIVITY_SCENARIOS = {
    name: dict(specification)
    for name, specification in scoring.COVERAGE_SENSITIVITY_SCENARIOS.items()
}

BOOTSTRAP_ITERATIONS = 2000
BOOTSTRAP_SEED = 20260625
LOW_STATISTICAL_N_THRESHOLD = 15

UNCERTAIN_ANSWERS = {
    "Unable to assess",
    "Unable to determine",
    "Unable to identify a reference",
    "I do not know",
    "Cannot assess",
    "Cannot compare",
    "Context-dependent",
}

AGREEMENT_MAP = {
    "Strongly disagree": 1,
    "Disagree": 2,
    "Neither agree nor disagree": 3,
    "Agree": 4,
    "Strongly agree": 5,
    "Unable to assess": np.nan,
}

RESPONSIBILITY_CLARITY_MAP = {
    "Very unclear": 1,
    "Unclear": 2,
    "Moderately clear": 3,
    "Clear": 4,
    "Very clear": 5,
    "Unable to assess": np.nan,
}


def find_default_responses() -> Path:
    return find_default_workbook(DATA_DIR, exclude_names=("article_results.xlsx", "survey_analysis_results.xlsx"))


def normalise(value: Any) -> str:
    return base.normalise_text(value)


def respondent_id_at(df: pd.DataFrame, index: Any) -> str:
    return base.respondent_id_at(df, index)


def is_attention_criterion(criterion: Any) -> bool:
    return scoring.is_attention_criterion(criterion)


def is_uncertain_answer(answer: Any) -> bool:
    return normalise(answer) in UNCERTAIN_ANSWERS


def bootstrap_mean_ci(
    values: pd.Series,
    iterations: int = BOOTSTRAP_ITERATIONS,
    seed: int = BOOTSTRAP_SEED,
) -> Tuple[float, float]:
    numeric = pd.to_numeric(values, errors="coerce").dropna().to_numpy(dtype=float)
    if len(numeric) == 0:
        return np.nan, np.nan
    if len(numeric) == 1:
        return float(numeric[0]), float(numeric[0])
    rng = np.random.default_rng(seed)
    samples = rng.choice(numeric, size=(iterations, len(numeric)), replace=True)
    means = samples.mean(axis=1)
    low, high = np.percentile(means, [2.5, 97.5])
    return float(low), float(high)


def statistical_n_note(n: int) -> str:
    if n < 5:
        return "Not run: fewer than 5 paired/eligible observations."
    if n < LOW_STATISTICAL_N_THRESHOLD:
        return "Low n; interpret cautiously."
    return "Exploratory; interpret with effect size and descriptive pattern."


def is_primary_series(df: pd.DataFrame) -> pd.Series:
    if "qc_included_primary" not in df.columns:
        return pd.Series([True] * len(df), index=df.index)
    return df["qc_included_primary"].fillna(False).astype(bool)


def detailed_mask_for_approach(df: pd.DataFrame, idx: base.ColumnIndex, approach: str) -> pd.Series:
    if approach in base.BASE_APPROACH_CONFIG:
        qid = base.BASE_APPROACH_CONFIG[approach]["gateway"]
    elif approach == "A4":
        qid = base.A4_CONFIG["gateway"]
    else:
        return pd.Series([False] * len(df), index=df.index)
    gateway = base.scalar_series(df, idx, qid)
    state = gateway.map(lambda value: base.EXPERIENCE_STATE_MAP.get(normalise(value), "missing"))
    return state.map(base.is_detailed_state).fillna(False)


def add_score_rows_for_grid(
    rows: List[Dict[str, Any]],
    df: pd.DataFrame,
    idx: base.ColumnIndex,
    qid: str,
    mapping: Mapping[str, Any],
    approach: str,
    dimension: str,
    eligible: pd.Series,
) -> None:
    for criterion, col in base.grid_columns(idx, qid).items():
        if is_attention_criterion(criterion):
            continue
        for i, answer in df.loc[eligible, col].items():
            answer_text = normalise(answer)
            rows.append({
                "respondent_id": respondent_id_at(df, i),
                "approach": approach,
                "approach_label": base.APPROACH_LABELS.get(approach, approach),
                "dimension": dimension,
                "criterion": criterion,
                "answer": answer,
                "answered": bool(answer_text),
                "uncertain_or_unable": is_uncertain_answer(answer),
                "score": base.map_score(answer, mapping),
            })


def reference_validation_score_from_practices(value: Any) -> float:
    """Apply the reference checkbox-count validation-score definition."""

    opts = base.parse_checkbox(value, base.VALIDATION_PRACTICE_OPTIONS)
    if not opts or "I do not know" in opts:
        return np.nan
    if "No formal validation" in opts:
        return 1.0
    formal = [option for option in opts if option != "Other"]
    return float(min(5, 1 + len(formal)))


def build_primary_score_tables(
    df: pd.DataFrame,
    idx: base.ColumnIndex,
    *,
    minimum_dimension_coverage: float = MIN_DIMENSION_ITEM_COVERAGE,
    minimum_overall_coverage: float = MIN_OVERALL_WEIGHT_COVERAGE,
    score_weights: Mapping[str, float] | None = None,
    validation_definition: str = "primary",
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    if not 0 <= float(minimum_dimension_coverage) <= 1:
        raise ValueError("minimum_dimension_coverage must be between 0 and 1")
    if not 0 <= float(minimum_overall_coverage) <= 1:
        raise ValueError("minimum_overall_coverage must be between 0 and 1")
    if validation_definition not in {"primary", "reference"}:
        raise ValueError("validation_definition must be 'primary' or 'reference'")
    resolved_weights = dict(score_weights or SCORE_WEIGHTS)
    validation_scorer = (
        reference_validation_score_from_practices
        if validation_definition == "reference"
        else base.validation_score_from_practices
    )
    rows: List[Dict[str, Any]] = []

    for approach, cfg in base.BASE_APPROACH_CONFIG.items():
        eligible = detailed_mask_for_approach(df, idx, approach)
        add_score_rows_for_grid(rows, df, idx, cfg["technical"], base.RATING_MAP, approach, "technical", eligible)
        add_score_rows_for_grid(rows, df, idx, cfg["organisational"], base.RATING_MAP, approach, "organisational", eligible)
        add_score_rows_for_grid(rows, df, idx, cfg["governance"], base.REQUIREMENT_MAP, approach, "governance_burden", eligible)
        vf = base.scalar_series(df, idx, cfg["validation_frequency"])
        vp = base.scalar_series(df, idx, cfg["validation_practices"])
        for i in df.loc[eligible].index:
            rows.append({
                "respondent_id": respondent_id_at(df, i),
                "approach": approach,
                "approach_label": base.APPROACH_LABELS[approach],
                "dimension": "validation_frequency",
                "criterion": "Validation frequency",
                "answer": vf.loc[i],
                "answered": bool(normalise(vf.loc[i])),
                "uncertain_or_unable": is_uncertain_answer(vf.loc[i]),
                "score": base.map_score(vf.loc[i], base.VALIDATION_FREQUENCY_MAP),
            })
            rows.append({
                "respondent_id": respondent_id_at(df, i),
                "approach": approach,
                "approach_label": base.APPROACH_LABELS[approach],
                "dimension": "validation_practices",
                "criterion": "Validation practices",
                "answer": vp.loc[i],
                "answered": bool(normalise(vp.loc[i])),
                "uncertain_or_unable": is_uncertain_answer(vp.loc[i]),
                "score": validation_scorer(vp.loc[i]),
            })

    eligible_a4 = detailed_mask_for_approach(df, idx, "A4")
    add_score_rows_for_grid(rows, df, idx, base.A4_CONFIG["technical"], base.RATING_MAP, "A4", "technical", eligible_a4)
    add_score_rows_for_grid(rows, df, idx, base.A4_CONFIG["organisational"], base.RATING_MAP, "A4", "organisational", eligible_a4)
    add_score_rows_for_grid(rows, df, idx, base.A4_CONFIG["governance"], base.REQUIREMENT_MAP, "A4", "governance_burden", eligible_a4)
    vf = base.scalar_series(df, idx, base.A4_CONFIG["validation_frequency"])
    vp = base.scalar_series(df, idx, base.A4_CONFIG["validation_practices"])
    for i in df.loc[eligible_a4].index:
        rows.append({
            "respondent_id": respondent_id_at(df, i),
            "approach": "A4",
            "approach_label": base.APPROACH_LABELS["A4"],
            "dimension": "validation_frequency",
            "criterion": "Validation frequency",
            "answer": vf.loc[i],
            "answered": bool(normalise(vf.loc[i])),
            "uncertain_or_unable": is_uncertain_answer(vf.loc[i]),
            "score": base.map_score(vf.loc[i], base.VALIDATION_FREQUENCY_MAP),
        })
        rows.append({
            "respondent_id": respondent_id_at(df, i),
            "approach": "A4",
            "approach_label": base.APPROACH_LABELS["A4"],
            "dimension": "validation_practices",
            "criterion": "Validation practices",
            "answer": vp.loc[i],
            "answered": bool(normalise(vp.loc[i])),
            "uncertain_or_unable": is_uncertain_answer(vp.loc[i]),
            "score": validation_scorer(vp.loc[i]),
        })

    long = pd.DataFrame(rows)
    score_wide, by_dim = aggregate_primary_score_rows(
        long,
        minimum_dimension_coverage=minimum_dimension_coverage,
        minimum_overall_coverage=minimum_overall_coverage,
        score_weights=resolved_weights,
        validation_definition=validation_definition,
    )
    return long, score_wide, by_dim


def aggregate_primary_score_rows(
    long: pd.DataFrame,
    *,
    minimum_dimension_coverage: float,
    minimum_overall_coverage: float,
    score_weights: Mapping[str, float],
    validation_definition: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Aggregate prebuilt item rows under one scoring/coverage scenario."""

    score_definition = (
        "Reference researcher-defined index including reverse-coded governance burden"
        if validation_definition == "reference"
        else "Researcher-defined descriptive index; governance burden reported separately"
    )
    return scoring.aggregate_score_rows(
        long,
        id_column="respondent_id",
        minimum_dimension_coverage=minimum_dimension_coverage,
        minimum_overall_coverage=minimum_overall_coverage,
        score_weights=score_weights,
        score_definition=score_definition,
        validation_definition=validation_definition,
        reference_validation_scorer=reference_validation_score_from_practices,
        normalise_answer=normalise,
    )


def summarize_scores_article(score_long: pd.DataFrame, score_wide: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    if score_long.empty or score_wide.empty:
        return pd.DataFrame(), pd.DataFrame()

    metrics = [
        "technical",
        "organisational",
        "governance_burden",
        "governance_low_burden_score",
        "validation_score",
        "overall_balanced_score",
    ]
    rows: List[Dict[str, Any]] = []
    bootstrap_seed_offset = 0
    for (approach, label), group in score_wide.groupby(["approach", "approach_label"], dropna=False):
        for metric in metrics:
            values = pd.to_numeric(group[metric], errors="coerce")
            ci_low, ci_high = bootstrap_mean_ci(values, seed=BOOTSTRAP_SEED + bootstrap_seed_offset)
            bootstrap_seed_offset += 1
            rows.append({
                "approach": approach,
                "approach_label": label,
                "metric": metric,
                "metric_interpretation": (
                    "Contextual burden; higher is not universally better or worse"
                    if metric == "governance_burden"
                    else "Reverse governance-burden diagnostic; excluded from the composite"
                    if metric == "governance_low_burden_score"
                    else "Researcher-defined descriptive index; not a validated scale"
                    if metric == "overall_balanced_score"
                    else "Descriptive dimension score"
                ),
                "n_respondents_with_score": int(values.notna().sum()),
                "mean": values.mean(),
                "mean_ci95_low_bootstrap": ci_low,
                "mean_ci95_high_bootstrap": ci_high,
                "median": values.median(),
                "std": values.std(),
                "min": values.min(),
                "max": values.max(),
                "mean_weight_coverage": group["overall_weight_coverage"].mean() if metric == "overall_balanced_score" else np.nan,
            })
    score_summary = pd.DataFrame(rows)

    criterion_rows: List[Dict[str, Any]] = []
    for (approach, label, dimension, criterion), group in score_long.groupby(
        ["approach", "approach_label", "dimension", "criterion"],
        dropna=False,
    ):
        scores = pd.to_numeric(group["score"], errors="coerce")
        criterion_rows.append({
            "approach": approach,
            "approach_label": label,
            "dimension": dimension,
            "criterion": criterion,
            "answered_cells": int(group["answered"].sum()),
            "scored_cells": int(scores.notna().sum()),
            "uncertain_or_unable_cells": int(group["uncertain_or_unable"].sum()),
            "mean": scores.mean(),
            "median": scores.median(),
            "std": scores.std(),
        })
    criterion_summary = pd.DataFrame(criterion_rows)
    return score_summary, criterion_summary


def summarize_exposure_primary(exposure: pd.DataFrame) -> pd.DataFrame:
    if exposure.empty:
        return pd.DataFrame()
    counts = exposure.groupby(["approach", "approach_label", "experience_state"], dropna=False).size().reset_index(name="n")
    totals = exposure.groupby(["approach", "approach_label"], dropna=False).size().reset_index(name="total")
    out = counts.merge(totals, on=["approach", "approach_label"], how="left")
    out["share"] = out["n"] / out["total"]

    summary = exposure.groupby(["approach", "approach_label"], dropna=False).agg(
        total=("respondent_id", "count"),
        personal_use_n=("personal_use", "sum"),
        detailed_n=("detailed_experience", "sum"),
    ).reset_index()
    summary["personal_use_share"] = summary["personal_use_n"] / summary["total"]
    summary["detailed_share"] = summary["detailed_n"] / summary["total"]
    summary.insert(2, "experience_state", "__summary__")
    summary = summary.rename(columns={"personal_use_n": "n"})
    summary["share"] = summary["personal_use_share"]
    return pd.concat([out, summary[out.columns]], ignore_index=True)


def summarize_direct_context(context: pd.DataFrame) -> pd.DataFrame:
    if context.empty:
        return pd.DataFrame()
    counts = context.groupby(["context", "recommended_strategy"], dropna=False).size().reset_index(name="n")
    totals = context.groupby("context", dropna=False).size().reset_index(name="total")
    out = counts.merge(totals, on="context", how="left")
    out["share"] = out["n"] / out["total"]
    return out.sort_values(["context", "share"], ascending=[True, False])


def build_candidate_context_rules(context: pd.DataFrame, score_summary: pd.DataFrame) -> pd.DataFrame:
    if context.empty:
        return pd.DataFrame()
    score_pivot = pd.DataFrame()
    if not score_summary.empty:
        score_pivot = score_summary.pivot_table(index="approach_label", columns="metric", values="mean", aggfunc="mean")

    rows: List[Dict[str, Any]] = []
    for context_label, group in context.groupby("context", dropna=False):
        counts = group["recommended_strategy"].value_counts(dropna=False)
        total = int(counts.sum())
        top_strategy = str(counts.index[0])
        top_n = int(counts.iloc[0])
        top_share = top_n / total if total else np.nan
        unable_share = float(counts[[idx for idx in counts.index if str(idx).lower() in {"cannot assess", "cannot compare"}]].sum() / total) if total else np.nan
        evidence_level = base.infer_evidence_level(total, top_share, unable_share)
        mapped_scores = {
            "Primarily A1 Traditional": "A1 Traditional",
            "Primarily A2 LCNC": "A2 LCNC",
            "Primarily A3 GenAI-assisted": "A3 GenAI-assisted",
        }
        mapped = mapped_scores.get(top_strategy)
        top_score = np.nan
        if mapped and mapped in score_pivot.index and "overall_balanced_score" in score_pivot.columns:
            top_score = score_pivot.loc[mapped, "overall_balanced_score"]
        rows.append({
            "context": context_label,
            "candidate_strategy": top_strategy,
            "candidate_strategy_n": top_n,
            "n_direct_comparisons": total,
            "candidate_strategy_share": top_share,
            "unable_or_cannot_assess_share": unable_share,
            "evidence_level": evidence_level,
            "support_interpretation": "Descriptive concentration label; not a validated evidence grade",
            "mapped_overall_score_if_base": top_score,
            "article_use_note": "Descriptive candidate rule only; triangulate with SMS evidence and qualitative analysis.",
        })
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    order = {"concentrated": 0, "mixed": 1, "diffuse": 2, "limited_n": 3, "insufficient_n": 4}
    out["_support_order"] = out["evidence_level"].map(order).fillna(9)
    return out.sort_values(["_support_order", "candidate_strategy_share"], ascending=[True, False]).drop(columns="_support_order")


def summarize_hybrid_usage(usage: pd.DataFrame) -> pd.DataFrame:
    if usage.empty:
        return pd.DataFrame()
    rows: List[Dict[str, Any]] = []
    for combo, group in usage.groupby("combination", dropna=False):
        frequency = group["frequency"].map(normalise)
        used_or_observed = frequency.ne("") & frequency.ne("Not used or not observed")
        rows.append({
            "combination": combo,
            "n_primary_respondents": int(group["respondent_id"].nunique()),
            "used_or_observed_n": int(used_or_observed.sum()),
            "used_or_observed_share": float(used_or_observed.mean()) if len(group) else np.nan,
            "selected_for_detailed_evaluation_n": int(group["selected_for_detailed_evaluation"].fillna(False).astype(bool).sum()),
            "most_common_frequency": frequency[frequency.ne("")].mode().iloc[0] if frequency.ne("").any() else "",
        })
    return pd.DataFrame(rows)


def summarize_hybrid_effects(effects: pd.DataFrame) -> pd.DataFrame:
    if effects.empty:
        return pd.DataFrame()
    rows: List[Dict[str, Any]] = []
    for (combo, outcome), group in effects.groupby(["selected_combination", "outcome"], dropna=False):
        score = pd.to_numeric(group["effect_score"], errors="coerce")
        scored = score.dropna()
        better_n = int((scored > 0).sum())
        no_difference_n = int((scored == 0).sum())
        worse_n = int((scored < 0).sum())
        n_scored = int(scored.shape[0])
        rows.append({
            "selected_combination": combo,
            "outcome": outcome,
            "n_answered": int(group["effect_answer"].map(normalise).ne("").sum()),
            "n_scored": n_scored,
            "mean_effect_score": score.mean(),
            "median_effect_score": score.median(),
            "better_n": better_n,
            "no_meaningful_difference_n": no_difference_n,
            "worse_n": worse_n,
            "better_share_scored": better_n / n_scored if n_scored else np.nan,
            "no_meaningful_difference_share_scored": no_difference_n / n_scored if n_scored else np.nan,
            "worse_share_scored": worse_n / n_scored if n_scored else np.nan,
            "unable_to_assess_n": int(group["effect_answer"].map(normalise).eq("Unable to assess").sum()),
        })
    return pd.DataFrame(rows)
















def summarize_agreement_item(
    source_question: str,
    scope_label: str,
    statement: str,
    answers: pd.Series,
) -> Dict[str, Any]:
    values = answers.map(normalise)
    values = values[values.ne("")]
    scores = values.map(lambda value: AGREEMENT_MAP.get(value, np.nan))
    n_answered = int(values.shape[0])
    n_scored = int(pd.to_numeric(scores, errors="coerce").notna().sum())
    agree_n = int(values.isin(["Agree", "Strongly agree"]).sum())
    strongly_agree_n = int(values.eq("Strongly agree").sum())
    neutral_n = int(values.eq("Neither agree nor disagree").sum())
    disagree_n = int(values.isin(["Disagree", "Strongly disagree"]).sum())
    unable_n = int(values.eq("Unable to assess").sum())
    substantive_n = n_answered - unable_n
    return {
        "source_question": source_question,
        "scope_label": scope_label,
        "statement": statement,
        "n_answered": n_answered,
        "n_scored": n_scored,
        "mean_agreement_score": pd.to_numeric(scores, errors="coerce").mean(),
        "strongly_agree_n": strongly_agree_n,
        "agree_or_strongly_agree_n": agree_n,
        "agree_or_strongly_agree_share_answered": agree_n / n_answered if n_answered else np.nan,
        "agree_or_strongly_agree_share_substantive": agree_n / substantive_n if substantive_n else np.nan,
        "neutral_n": neutral_n,
        "disagree_or_strongly_disagree_n": disagree_n,
        "disagree_or_strongly_disagree_share_answered": disagree_n / n_answered if n_answered else np.nan,
        "unable_to_assess_n": unable_n,
        "substantive_n": substantive_n,
    }


def build_attitude_agreement_summary(df: pd.DataFrame, idx: base.ColumnIndex) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    specs = [
        ("Q59", "GenAI-experience respondents"),
        ("Q95", "Post-eligibility primary sample"),
    ]
    for qid, scope_label in specs:
        for statement, col in base.grid_columns(idx, qid).items():
            if is_attention_criterion(statement):
                continue
            rows.append(summarize_agreement_item(qid, scope_label, statement, df[col]))
    return pd.DataFrame(rows)


def build_hybrid_responsibility_summary(df: pd.DataFrame, idx: base.ColumnIndex) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for area, col in base.grid_columns(idx, base.A4_CONFIG["responsibility"]).items():
        values = df[col].map(normalise)
        values = values[values.ne("")]
        scores = values.map(lambda value: RESPONSIBILITY_CLARITY_MAP.get(value, np.nan))
        n_answered = int(values.shape[0])
        n_scored = int(pd.to_numeric(scores, errors="coerce").notna().sum())
        clear_n = int(values.isin(["Clear", "Very clear"]).sum())
        moderate_n = int(values.eq("Moderately clear").sum())
        unclear_n = int(values.isin(["Unclear", "Very unclear"]).sum())
        unable_n = int(values.eq("Unable to assess").sum())
        substantive_n = n_answered - unable_n
        rows.append({
            "source_question": "Q77",
            "responsibility_area": area,
            "n_answered": n_answered,
            "n_scored": n_scored,
            "mean_clarity_score": pd.to_numeric(scores, errors="coerce").mean(),
            "clear_or_very_clear_n": clear_n,
            "clear_or_very_clear_share_answered": clear_n / n_answered if n_answered else np.nan,
            "clear_or_very_clear_share_substantive": clear_n / substantive_n if substantive_n else np.nan,
            "moderately_clear_n": moderate_n,
            "unclear_or_very_unclear_n": unclear_n,
            "unclear_or_very_unclear_share_answered": unclear_n / n_answered if n_answered else np.nan,
            "unable_to_assess_n": unable_n,
            "substantive_n": substantive_n,
        })
    return pd.DataFrame(rows)


def build_overall_recommendation_summary(df: pd.DataFrame, idx: base.ColumnIndex) -> pd.DataFrame:
    col = idx.scalar.get(base.FINAL_CONFIG["recommendation"])
    if not col:
        return pd.DataFrame()
    values = df[col].map(normalise)
    values = values[values.ne("")]
    counts = values.value_counts(dropna=False).reset_index()
    counts.columns = ["recommendation", "n"]
    total = int(values.shape[0])
    counts["total_answered"] = total
    counts["share"] = counts["n"] / total if total else np.nan
    return counts


def build_direct_evidence_basis_summary(df: pd.DataFrame, idx: base.ColumnIndex) -> pd.DataFrame:
    col = idx.scalar.get(base.DIRECT_CONFIG["evidence"])
    if not col:
        return pd.DataFrame()
    values = df[col].map(normalise)
    respondent_total = int(values.ne("").sum())
    option_counts: Dict[str, int] = {}
    for value in values[values.ne("")]:
        for option in base.parse_checkbox(value):
            option_counts[option] = option_counts.get(option, 0) + 1
    rows = [
        {
            "source_question": "Q91",
            "evidence_basis": option,
            "n": count,
            "respondents_answering_q91": respondent_total,
            "share_of_q91_respondents": count / respondent_total if respondent_total else np.nan,
        }
        for option, count in sorted(option_counts.items(), key=lambda item: item[1], reverse=True)
    ]
    return pd.DataFrame(rows)


def build_governance_policy_summary(df: pd.DataFrame, idx: base.ColumnIndex) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for approach_label, col in base.grid_columns(idx, base.FINAL_CONFIG["guidance"]).items():
        values = df[col].map(normalise)
        values = values[values.ne("")]
        total = int(values.shape[0])
        for answer, n in values.value_counts(dropna=False).items():
            rows.append({
                "source_question": "Q92",
                "approach_or_strategy": approach_label,
                "policy_state": answer,
                "n": int(n),
                "total_answered": total,
                "share": int(n) / total if total else np.nan,
            })
    return pd.DataFrame(rows)


def build_future_change_summary(df: pd.DataFrame, idx: base.ColumnIndex) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for approach_label, col in base.grid_columns(idx, base.FINAL_CONFIG["future_change"]).items():
        values = df[col].map(normalise)
        values = values[values.ne("")]
        total = int(values.shape[0])
        for answer, n in values.value_counts(dropna=False).items():
            rows.append({
                "source_question": "Q96",
                "approach": approach_label,
                "expected_change": answer,
                "n": int(n),
                "total_answered": total,
                "share": int(n) / total if total else np.nan,
            })
    return pd.DataFrame(rows)


def build_direct_winner_top(direct_winner_share: pd.DataFrame) -> pd.DataFrame:
    if direct_winner_share.empty:
        return pd.DataFrame()
    rows: List[Dict[str, Any]] = []
    for (dimension, criterion), group in direct_winner_share.groupby(["dimension", "criterion"], dropna=False):
        ranked = group.sort_values("share", ascending=False).reset_index(drop=True)
        top = ranked.iloc[0]
        second = ranked.iloc[1] if len(ranked) > 1 else None
        rows.append({
            "dimension": dimension,
            "criterion": criterion,
            "top_winner": top["winner"],
            "top_n": int(top["n"]),
            "total": int(top["total"]),
            "top_share": float(top["share"]),
            "second_winner": second["winner"] if second is not None else "",
            "second_share": float(second["share"]) if second is not None else np.nan,
            "top_margin": float(top["share"] - second["share"]) if second is not None else np.nan,
        })
    return pd.DataFrame(rows).sort_values(["dimension", "criterion"])


def verdict_distribution(profile: pd.DataFrame) -> pd.DataFrame:
    counts = profile["qc_verdict"].fillna("").astype(str).value_counts(dropna=False).reset_index()
    counts.columns = ["qc_verdict", "n"]
    counts["share"] = counts["n"] / len(profile) if len(profile) else np.nan
    return counts


def qc_flag_summary(profile: pd.DataFrame) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for col in base.detect_qc_flag_columns(profile):
        if col not in profile.columns:
            continue
        numeric = pd.to_numeric(profile[col], errors="coerce")
        if numeric.notna().any():
            flagged = int((numeric.fillna(0) > 0).sum())
            total = float(numeric.fillna(0).sum())
        else:
            texts = profile[col].fillna("").astype(str).str.strip()
            flagged = int(texts.ne("").sum())
            total = float(flagged)
        rows.append({
            "qc_flag_column": col,
            "flagged_rows": flagged,
            "flagged_share": flagged / len(profile) if len(profile) else np.nan,
            "flag_total_or_nonempty": total,
        })
    return pd.DataFrame(rows).sort_values("flagged_rows", ascending=False) if rows else pd.DataFrame()


def build_methods_flow(profile: pd.DataFrame, qc_summary: pd.DataFrame, args: argparse.Namespace) -> pd.DataFrame:
    total = len(profile)
    retained = int(profile["included_primary"].sum())
    verdict = profile["qc_verdict"].fillna("").astype(str)
    exact_retain = int(verdict.eq("Retain").sum())
    retained_flagged = int((profile["included_primary"].astype(bool) & ~verdict.eq("Retain")).sum())
    ineligible = int(verdict.str.startswith("Ineligible").sum())
    qc_flagged_non_primary = int(verdict.str.startswith("QC-flagged non-primary").sum())
    exclusion = int(verdict.str.startswith("Exclusion candidate").sum())
    rows = [
        {"stage": "Collected responses", "n": total, "share_of_collected": 1.0, "note": "Raw Google Forms export; not physically modified."},
        {"stage": "Exact Retain responses", "n": exact_retain, "share_of_collected": exact_retain / total if total else np.nan, "note": "Rows with no QC flag after the light QC policy."},
        {"stage": "Retained with sensitivity flag", "n": retained_flagged, "share_of_collected": retained_flagged / total if total else np.nan, "note": "Rows retained in primary analysis but flagged for sensitivity checks."},
        {"stage": "Retained primary analytical dataset", "n": retained, "share_of_collected": retained / total if total else np.nan, "note": "Rows where the QC sheet marks Primary inclusion = Yes."},
        {"stage": "Ineligible routed to S19", "n": ineligible, "share_of_collected": ineligible / total if total else np.nan, "note": "Respondents routed to the terminal ineligibility page; not part of the analytical dataset."},
        {"stage": "QC-flagged non-primary not included in primary", "n": qc_flagged_non_primary, "share_of_collected": qc_flagged_non_primary / total if total else np.nan, "note": "High-severity consistency/scope flags; used only in sensitivity scenarios."},
        {"stage": "Exclusion candidates not included in primary", "n": exclusion, "share_of_collected": exclusion / total if total else np.nan, "note": "Repeated attention-check or multiple high-severity consistency families."},
        {"stage": "Non-primary total", "n": total - retained, "share_of_collected": (total - retained) / total if total else np.nan, "note": "Reported in methods/QC table, not in primary results."},
    ]
    for _, row in qc_summary.iterrows():
        if row.get("metric") in {"QC match method", "QC match rate", "QC diagnostic columns detected"}:
            rows.append({
                "stage": str(row.get("metric")),
                "n": row.get("value"),
                "share_of_collected": np.nan,
                "note": "Quality-control integration diagnostic.",
            })
    return pd.DataFrame(rows)




def run_repeated_measure_tests(score_wide: pd.DataFrame) -> pd.DataFrame:
    """Run the shared repeated-measures procedure."""

    return statistical_testing.run_repeated_measure_tests(
        score_wide,
        id_column="respondent_id",
        approaches=base.APPROACHES,
        stats=base.scipy_stats,
        statistical_n_note=statistical_n_note,
    )






def apply_fdr_by_family(tests: pd.DataFrame) -> pd.DataFrame:
    """Apply the shared family-wise Benjamini–Hochberg procedure."""

    return statistical_testing.apply_fdr_by_family(tests)


def readiness_checks(
    profile: pd.DataFrame,
    primary_tables: Mapping[str, pd.DataFrame],
    score_long: pd.DataFrame,
    methods_flow: pd.DataFrame,
) -> pd.DataFrame:
    """Run the shared cross-table readiness checks."""

    return readiness.build_readiness_checks(
        profile,
        primary_tables,
        score_long,
        methods_flow,
        is_attention_criterion=is_attention_criterion,
    )


def markdown_table(df: pd.DataFrame, columns: Sequence[str], max_rows: int = 20) -> str:
    return render_markdown_table(df, columns, max_rows=max_rows)


def build_markdown_report(
    output_dir: Path,
    methods_flow: pd.DataFrame,
    qc_verdicts: pd.DataFrame,
    score_summary: pd.DataFrame,
    exposure_summary: pd.DataFrame,
    context_rules: pd.DataFrame,
    attitude_summary: pd.DataFrame,
    responsibility_summary: pd.DataFrame,
    recommendation_summary: pd.DataFrame,
    direct_winner_top: pd.DataFrame,
    hybrid_effects_summary: pd.DataFrame,
    sensitivity_conclusion: pd.DataFrame,
    readiness: pd.DataFrame,
    q90_weights: pd.DataFrame | None = None,
    q90_sensitivity: pd.DataFrame | None = None,
    coverage_sensitivity: pd.DataFrame | None = None,
    coverage_attrition: pd.DataFrame | None = None,
    coverage_transition: pd.DataFrame | None = None,
    coverage_transition_tests: pd.DataFrame | None = None,
    index_weighting_summary: pd.DataFrame | None = None,
    index_posthoc_stability: pd.DataFrame | None = None,
) -> str:
    collected = methods_flow.loc[methods_flow["stage"].eq("Collected responses"), "n"].iloc[0]
    retained = methods_flow.loc[methods_flow["stage"].eq("Retained primary analytical dataset"), "n"].iloc[0]
    excluded = methods_flow.loc[methods_flow["stage"].eq("Non-primary total"), "n"].iloc[0]
    score_top = (
        score_summary[score_summary["metric"].eq("overall_balanced_score")].sort_values("mean", ascending=False)
        if {"metric", "mean"}.issubset(score_summary.columns)
        else pd.DataFrame()
    )
    exposure_focus = (
        exposure_summary[exposure_summary["experience_state"].eq("__summary__")]
        if "experience_state" in exposure_summary.columns
        else pd.DataFrame()
    )
    failed_checks = (
        readiness[readiness["status"].ne("PASS")]
        if "status" in readiness.columns
        else pd.DataFrame()
    )

    lines = [
        "# Article-ready survey results report",
        "",
        "## Analytical dataset",
        "",
        f"- Collected responses: **{collected}**.",
        f"- Primary retained responses: **{retained}**.",
        f"- Non-primary responses not used in primary quantitative results: **{excluded}**.",
        "- Raw rows are preserved; filtering is applied only in the generated analytical tables.",
        "",
        "## Quality-control verdicts",
        "",
        markdown_table(qc_verdicts, ["qc_verdict", "n", "share"], 10),
        "",
        "## Primary exposure summary",
        "",
        markdown_table(exposure_focus, ["approach", "approach_label", "total", "n", "share"], 10),
        "",
        "## Descriptive score-index summary",
        "",
        "Attention-check rows are excluded from all score calculations. The overall score is a weighted descriptive index, not a causal estimate.",
        "",
        markdown_table(score_top, ["approach", "approach_label", "n_respondents_with_score", "mean", "median", "std", "mean_weight_coverage"], 10),
        "",
        "## Q90-informed weighting",
        "",
        "Q90 weights are normalized mean importance ratings among primary respondents eligible for direct comparison. The Q90 criterion index is reported separately because Q90 does not measure validation importance and two criteria lack an unambiguous matching approach-performance item.",
        "",
        markdown_table(
            q90_weights if q90_weights is not None else pd.DataFrame(),
            ["criterion", "n_scored", "mean_importance_0_to_4", "included_in_q90_index", "index_weight", "exclusion_reason"],
            15,
        ),
        "",
        markdown_table(
            q90_sensitivity if q90_sensitivity is not None else pd.DataFrame(),
            ["analysis_scope", "weighting_scenario", "approach", "n_with_score", "mean", "rank", "rank_difference_vs_q90"],
            30,
        ),
        "",
        "## Dimension-weighting sensitivity",
        "",
        "Four prespecified dimension-weight scenarios are evaluated on one fixed complete-case sample. The primary index remains the main analysis; alternative weights are exploratory robustness checks.",
        "",
        markdown_table(
            index_weighting_summary if index_weighting_summary is not None else pd.DataFrame(),
            ["scenario", "technical_weight", "organisational_weight", "validation_weight", "n_complete_four_approaches", "approach", "mean", "rank", "friedman_p_value", "friedman_p_value_fdr_across_weighting_scenarios"],
            20,
        ),
        "",
        markdown_table(
            index_posthoc_stability if index_posthoc_stability is not None else pd.DataFrame(),
            ["scenario", "grouping", "favoured_approach", "mean_paired_difference_left_minus_right", "p_value_fdr_bh_within_family", "significant_fdr_0_05", "direction_stable_across_weightings", "significance_stable_across_weightings"],
            24,
        ),
        "",
        "## Score-completeness sensitivity",
        "",
        "The reference score specification and three coverage-threshold specifications are reported separately. The reference scenario changes both the score definition and completeness rule; the remaining scenarios isolate the effect of completeness thresholds under the primary definition.",
        "",
        markdown_table(
            coverage_sensitivity if coverage_sensitivity is not None else pd.DataFrame(),
            ["scenario", "score_definition", "minimum_dimension_coverage", "minimum_overall_coverage", "n_complete_four_approaches", "friedman_statistic", "friedman_p_value", "kendalls_w", "ranking"],
            10,
        ),
        "",
        markdown_table(
            coverage_attrition if coverage_attrition is not None else pd.DataFrame(),
            ["scenario", "approach", "respondents_routed", "respondents_with_any_scored_item", "respondents_meeting_both_dimension_thresholds", "respondents_with_overall_score", "respondents_complete_four_approaches"],
            20,
        ),
        "",
        "The transition from the reference complete-case set to the primary coverage specification is summarized below. Profile rows for cases excluded by the primary coverage rule are available in the corresponding CSV.",
        "",
        markdown_table(
            (
                coverage_transition.loc[
                    coverage_transition["profile_variable"].eq("__overall__")
                ]
                if coverage_transition is not None and not coverage_transition.empty
                else pd.DataFrame()
            ),
            ["transition_status", "n"],
            10,
        ),
        "",
        markdown_table(
            coverage_transition_tests if coverage_transition_tests is not None else pd.DataFrame(),
            ["profile_variable", "n_reference_complete", "chi_square", "p_value", "p_value_fdr_bh", "cramers_v", "minimum_expected_frequency", "chi_square_assumptions_met"],
            10,
        ),
        "",
        "## Candidate context rules",
        "",
        "These rules are generated from retained direct-comparison responses only and should be interpreted with SMS evidence and discussion.",
        "",
        markdown_table(context_rules, ["context", "candidate_strategy", "n_direct_comparisons", "candidate_strategy_share", "evidence_level"], 15),
        "",
        "## Attitudes toward supervision and automation",
        "",
        "Agreement batteries are reported separately for GenAI-experience respondents and the full post-eligibility primary sample. Attention-check rows are excluded.",
        "",
        markdown_table(
            attitude_summary,
            [
                "source_question",
                "statement",
                "n_answered",
                "agree_or_strongly_agree_n",
                "agree_or_strongly_agree_share_answered",
                "disagree_or_strongly_disagree_n",
            ],
            20,
        ),
        "",
        "## Hybrid responsibility clarity",
        "",
        markdown_table(
            responsibility_summary,
            [
                "responsibility_area",
                "n_answered",
                "clear_or_very_clear_n",
                "clear_or_very_clear_share_answered",
                "unclear_or_very_unclear_n",
                "unclear_or_very_unclear_share_answered",
            ],
            10,
        ),
        "",
        "## Head-to-head and overall recommendation",
        "",
        markdown_table(direct_winner_top, ["dimension", "criterion", "top_winner", "top_n", "total", "top_share", "second_winner", "top_margin"], 18),
        "",
        markdown_table(recommendation_summary, ["recommendation", "n", "total_answered", "share"], 12),
        "",
        "## Hybrid-vs-single-approach effects",
        "",
        markdown_table(
            hybrid_effects_summary,
            [
                "selected_combination",
                "outcome",
                "n_scored",
                "mean_effect_score",
                "better_n",
                "better_share_scored",
                "worse_n",
                "worse_share_scored",
            ],
            20,
        ),
        "",
        "## Sensitivity analysis",
        "",
        "Sensitivity scenarios test whether the main conclusions depend on the strict QC inclusion rule. `S4_all_responses_stress_test` is a stress test only and should not replace the primary analysis.",
        "",
        markdown_table(
            sensitivity_conclusion,
            [
                "scenario_id",
                "scenario_n_responses",
                "overall_rank_order_same_as_primary",
                "max_abs_overall_mean_delta_vs_primary",
                "max_abs_hybrid_usage_share_delta_vs_primary",
                "direct_case_count_delta_vs_primary",
                "top_context_strategy_changes_vs_primary",
                "sensitivity_interpretation",
            ],
            10,
        ),
        "",
        "## Readiness checks",
        "",
        markdown_table(readiness, ["check", "status", "detail"], 30),
        "",
    ]
    if not failed_checks.empty:
        lines.extend([
            "## Action required",
            "",
            "At least one readiness check failed. Do not use the generated tables for article extraction until the issue is resolved.",
            "",
        ])
    lines.extend([
        "## Generated files",
        "",
        f"- Workbook: `{(output_dir / 'article_results.xlsx').name}`",
        "- Canonical tables (CSV format): `tables/*.csv`",
        "- This report: `article_results_report.md`",
        "",
    ])
    return "\n".join(lines)




def public_article_table(
    table: pd.DataFrame,
    *,
    table_name: str | None = None,
) -> pd.DataFrame:
    """Return a publication-safe table without identifiers or raw free text."""

    return sanitize_public_table(table, table_name=table_name)


# Canonical sensitivity helpers; the remaining high-level orchestration is
# Reporting-only sensitivity tables are assembled below this boundary.
build_sensitivity_scenarios = canonical_sensitivity.build_sensitivity_scenarios
add_scenario_columns = canonical_sensitivity.add_scenario_columns
top_context_by_scenario = canonical_sensitivity.top_context_by_scenario
summarize_direct_sensitivity = canonical_sensitivity.summarize_direct_sensitivity
build_score_sensitivity_delta = canonical_sensitivity.build_score_sensitivity_delta
build_sensitivity_conclusion = canonical_sensitivity.build_sensitivity_conclusion
build_sensitivity_outputs = sensitivity_outputs.build_sensitivity_outputs
build_score_coverage_sensitivity = sensitivity_outputs.build_score_coverage_sensitivity
test_coverage_transition_profiles = canonical_sensitivity.test_coverage_transition_profiles
write_outputs = canonical_article_outputs.write_outputs


def run_article_pipeline(args: argparse.Namespace) -> Dict[str, pd.DataFrame]:
    responses_path = Path(args.responses) if args.responses else find_default_responses()
    output_dir = Path(args.output_dir) if args.output_dir else DEFAULT_OUTPUT_DIR
    validate_runtime_defaults(
        min_qc_match_rate=float(getattr(args, "min_qc_match_rate", DEFAULT_MIN_QC_MATCH_RATE)),
        q90_min_weight_n=int(getattr(args, "q90_min_weight_n", DEFAULT_Q90_MIN_WEIGHT_N)),
        q90_min_score_coverage=float(getattr(args, "q90_min_score_coverage", DEFAULT_Q90_MIN_SCORE_COVERAGE)),
        small_cell_threshold=int(getattr(args, "small_cell_threshold", DEFAULT_SMALL_CELL_THRESHOLD)),
    )
    configure_public_small_cell_threshold(int(getattr(args, "small_cell_threshold", DEFAULT_SMALL_CELL_THRESHOLD)))
    configure_file_logger(LOGGER, output_dir / "logs", __file__)
    qc_path = Path(args.qc) if args.qc else None
    log_event(
        LOGGER,
        logging.INFO,
        "Article results pipeline started",
        responses=str(responses_path),
        qc=str(qc_path) if qc_path else None,
        output_dir=str(output_dir),
        qc_sheet=args.qc_sheet,
        valid_verdict_prefix=args.valid_verdict_prefix,
    )

    try:
        responses_raw = base.read_table(responses_path, args.responses_sheet)
        log_event(LOGGER, logging.INFO, "Responses loaded", row_count=int(responses_raw.shape[0]), column_count=int(responses_raw.shape[1]))
        qc_raw = base.read_optional_qc(qc_path, args.qc_sheet, responses_path)
        log_event(
            LOGGER,
            logging.INFO,
            "Quality-control table loaded",
            qc_rows=int(qc_raw.shape[0]) if qc_raw is not None else 0,
            qc_columns=int(qc_raw.shape[1]) if qc_raw is not None else 0,
            qc_present=qc_raw is not None,
        )
        responses_qc, qc_summary = base.integrate_quality_control(
            responses_raw,
            qc_raw,
            args.valid_verdict_prefix,
            allow_no_qc=bool(getattr(args, "allow_no_qc", False)),
            min_match_rate=float(getattr(args, "min_qc_match_rate", DEFAULT_MIN_QC_MATCH_RATE)),
            allow_order_fallback=bool(getattr(args, "allow_order_fallback", False)),
        )
        idx_all = base.build_column_index(responses_qc)

        profile_all = base.build_profile_table(responses_qc, idx_all)
        primary_mask = is_primary_series(responses_qc)
        primary_df = responses_qc.loc[primary_mask].copy()
        idx_primary = base.build_column_index(primary_df)
        profile_primary = base.build_profile_table(primary_df, idx_primary)
        log_event(
            LOGGER,
            logging.INFO,
            "Primary analytical dataset selected",
            collected_n=int(responses_qc.shape[0]),
            primary_n=int(primary_df.shape[0]),
            excluded_n=int(responses_qc.shape[0] - primary_df.shape[0]),
        )

        exposure_primary = base.build_exposure_table(primary_df, idx_primary)
        exposure_summary = summarize_exposure_primary(exposure_primary)
        score_long, score_wide, score_by_dimension = build_primary_score_tables(primary_df, idx_primary)
        score_summary, criterion_summary = summarize_scores_article(score_long, score_wide)
        index_weighting_summary, index_posthoc_stability = (
            weighting_sensitivity.build_dimension_weighting_sensitivity(
                score_wide,
                respondent_column="respondent_id",
                approaches=base.APPROACHES,
                stats=base.scipy_stats,
                statistical_n_note=statistical_n_note,
            )
        )
        (
            coverage_sensitivity,
            coverage_attrition,
            coverage_excluded_profile,
            coverage_transition,
        ) = build_score_coverage_sensitivity(score_long, profile_primary)
        coverage_transition_tests = test_coverage_transition_profiles(coverage_transition)
    
        direct_cases, direct_winners, direct_context, direct_importance = base.build_direct_comparison_tables(primary_df, idx_primary)
        q90_weights = empirical_weighting.build_q90_empirical_weights(
            direct_importance,
            minimum_n=int(getattr(args, "q90_min_weight_n", DEFAULT_Q90_MIN_WEIGHT_N)),
        )
        q90_criterion_long, q90_score_wide = empirical_weighting.build_q90_weighted_scores(
            score_long,
            q90_weights,
            direct_importance=direct_importance,
            minimum_weight_coverage=float(getattr(args, "q90_min_score_coverage", DEFAULT_Q90_MIN_SCORE_COVERAGE)),
        )
        q90_score_summary = empirical_weighting.summarize_q90_weighted_scores(q90_score_wide)
        score_wide_q90_reference = score_wide.copy()
        if not q90_score_wide.empty:
            id_col = "respondent_id" if "respondent_id" in score_wide.columns else "row_number"
            flag_cols = [id_col, "approach", "q90_direct_comparison_eligible"]
            score_wide_q90_reference = score_wide.merge(
                q90_score_wide[flag_cols].drop_duplicates(),
                on=[id_col, "approach"],
                how="left",
            )
        q90_sensitivity = empirical_weighting.build_q90_weighting_sensitivity(
            q90_score_summary, score_wide_q90_reference
        )
        direct_winner_share = base.aggregate_winner_shares(direct_winners)
        direct_winner_top = build_direct_winner_top(direct_winner_share)
        direct_context_share = summarize_direct_context(direct_context)
        candidate_context_rules = build_candidate_context_rules(direct_context, score_summary)
    
        hybrid_usage, hybrid_effects, hybrid_contribution = base.build_hybrid_tables(primary_df, idx_primary)
        hybrid_usage_summary = summarize_hybrid_usage(hybrid_usage)
        hybrid_effects_summary = summarize_hybrid_effects(hybrid_effects)
    
        attitude_summary = build_attitude_agreement_summary(primary_df, idx_primary)
        hybrid_responsibility_summary = build_hybrid_responsibility_summary(primary_df, idx_primary)
        overall_recommendation_summary = build_overall_recommendation_summary(primary_df, idx_primary)
        direct_evidence_basis_summary = build_direct_evidence_basis_summary(primary_df, idx_primary)
        governance_policy_summary = build_governance_policy_summary(primary_df, idx_primary)
        future_change_summary = build_future_change_summary(primary_df, idx_primary)
    
        # Additional descriptive reporting layers. These functions preserve all
        # existing QC, exclusion, scoring, and inferential choices.
        item_response_audit = extensions.build_item_response_audit(primary_df, idx_primary)
        hybrid_reference_summary = extensions.build_hybrid_reference_summary(primary_df, idx_primary)
        hybrid_effects_by_reference = extensions.build_hybrid_effects_by_reference(
            hybrid_effects, primary_df, idx_primary
        )
        hybrid_contribution_summary = extensions.build_hybrid_contribution_summary(primary_df, idx_primary)
        confidence_summary, confidence_by_exposure = extensions.build_confidence_summary(primary_df, idx_primary)
        confidence_score_sensitivity = extensions.build_confidence_score_sensitivity(
            primary_df, idx_primary, score_wide
        )
        exploratory_heterogeneity = extensions.build_exploratory_heterogeneity(
            profile_primary, score_wide,
            minimum_cell_n=int(getattr(args, "small_cell_threshold", 1)),
        )
        tests = pd.concat([
            associations.run_profile_chi_square(profile_primary, exposure_primary),
            run_repeated_measure_tests(score_wide),
        ], ignore_index=True)
        tests = apply_fdr_by_family(tests)
    
        sensitivity = build_sensitivity_outputs(responses_qc)
        qc_verdicts = verdict_distribution(profile_all)
        qc_flags = qc_flag_summary(profile_all)
        methods_flow = build_methods_flow(profile_all, qc_summary, args)
    
        primary_tables = {
            "profile_primary": profile_primary,
            "exposure_primary": exposure_primary,
            "score_long": score_long,
            "score_wide": score_wide,
            "q90_weights": q90_weights,
            "q90_criterion_long": q90_criterion_long,
            "q90_score_wide": q90_score_wide,
            "q90_score_summary": q90_score_summary,
            "direct_cases": direct_cases,
            "direct_winners": direct_winners,
            "direct_context": direct_context,
            "direct_importance": direct_importance,
            "hybrid_usage": hybrid_usage,
            "hybrid_effects": hybrid_effects,
            "hybrid_contribution": hybrid_contribution,
        }
        readiness = readiness_checks(profile_all, primary_tables, score_long, methods_flow)
        failed_readiness = readiness[readiness["status"].ne("PASS")] if "status" in readiness.columns else pd.DataFrame()
        if not failed_readiness.empty and not bool(getattr(args, "allow_readiness_failures", False)):
            raise RuntimeError(
                "Article readiness checks failed closed:\n"
                + failed_readiness.to_string(index=False)
            )
    
        excluded_profile = profile_all[~profile_all["included_primary"]].copy()
    
        sheets: Dict[str, pd.DataFrame] = {
            "00_Methods_Flow": methods_flow,
            "00_Readiness_Checks": readiness,
            "00_QC_Verdicts": qc_verdicts,
            "00_QC_Flag_Summary": qc_flags,
            "00_Excluded_NotPrimary": excluded_profile,
            "01_Primary_Profile": profile_primary,
            "01_Profile_Summary": base.summarize_profiles(profile_primary.assign(included_primary=True)),
            "02_Primary_Exposure": exposure_primary,
            "02_Exposure_Summary": exposure_summary,
            "03_Primary_Score_Long": score_long,
            "03_Primary_Score_Dimension": score_by_dimension,
            "03_Primary_Score_Wide": score_wide,
            "03_Score_Summary": score_summary,
            "03_Criterion_Summary": criterion_summary,
            "03_Q90_Criterion_Score_Long": q90_criterion_long,
            "03_Q90_Weighted_Score_Wide": q90_score_wide,
            "03_Q90_Weighted_Score_Summary": q90_score_summary,
            "04_Q90_Empirical_Weights": q90_weights,
            "04_Direct_Cases": direct_cases,
            "04_Direct_Winners": direct_winners,
            "04_Direct_Winner_Share": direct_winner_share,
            "04_Direct_Winner_Top": direct_winner_top,
            "04_Direct_Context": direct_context,
            "04_Direct_Context_Share": direct_context_share,
            "04_Direct_Importance": direct_importance,
            "05_Hybrid_Usage": hybrid_usage,
            "05_Hybrid_Usage_Summary": hybrid_usage_summary,
            "05_Hybrid_Effects": hybrid_effects,
            "05_Hybrid_Effects_Summary": hybrid_effects_summary,
            "05_Hybrid_Reference_Summary": hybrid_reference_summary,
            "05_Hybrid_Effects_By_Reference": hybrid_effects_by_reference,
            "05_Hybrid_Contribution": hybrid_contribution,
            "05_Hybrid_Contribution_Summary": hybrid_contribution_summary,
            "06_Exploratory_Statistics": tests,
            "06_Score_Coverage_Sensitivity": coverage_sensitivity,
            "06_Score_Coverage_Attrition": coverage_attrition,
            "06_Score_Coverage_Excluded_Profile": coverage_excluded_profile,
            "06_Score_Coverage_Transition": coverage_transition,
            "06_Score_Coverage_Transition_Tests": coverage_transition_tests,
            "06_Index_Weighting_Sensitivity": index_weighting_summary,
            "06_Index_Posthoc_Stability": index_posthoc_stability,
            "08_Candidate_Context_Rules": candidate_context_rules,
            "10_Sensitivity_Inclusion_Flow": sensitivity["inclusion_flow"],
            "10_Sensitivity_Score_Summary": sensitivity["score_summary"],
            "10_Sensitivity_Score_Delta": sensitivity["score_delta"],
            "10_Sensitivity_Hybrid_Usage": sensitivity["hybrid_usage"],
            "10_Sensitivity_Direct_Comparison": sensitivity["direct_comparison"],
            "10_Sensitivity_Direct_Context": sensitivity["direct_context"],
            "10_Sensitivity_Conclusion": sensitivity["conclusion"],
            "10_Q90_Weighting_Sensitivity": q90_sensitivity,
            "11_Attitude_Agreement_Summary": attitude_summary,
            "11_Hybrid_Responsibility_Clarity": hybrid_responsibility_summary,
            "11_Overall_Recommendation": overall_recommendation_summary,
            "11_Direct_Evidence_Basis": direct_evidence_basis_summary,
            "11_Governance_Policy_Summary": governance_policy_summary,
            "11_Future_Use_Trend": future_change_summary,
            "11_Confidence_Summary": confidence_summary,
            "11_Confidence_By_Exposure": confidence_by_exposure,
            "11_Confidence_Score_Sensitivity": confidence_score_sensitivity,
            "12_Item_Response_Audit": item_response_audit,
            "12_Exploratory_Heterogeneity": exploratory_heterogeneity,
        }
        log_event(
            LOGGER,
            logging.INFO,
            "Article output tables constructed",
            table_count=len(sheets),
            score_rows=int(score_long.shape[0]),
            exposure_rows=int(exposure_primary.shape[0]),
            direct_case_rows=int(direct_cases.shape[0]),
            hybrid_usage_rows=int(hybrid_usage.shape[0]),
        )
    
        public_sheets = sanitize_public_tables(sheets)
        write_outputs(
            output_dir,
            public_sheets,
            remove_unexpected=not bool(getattr(args, "return_internal", False)),
        )
        manifest_path = write_run_manifest(
            output_dir,
            project_root=PACKAGE_ROOT,
            command="article",
            inputs={"responses": responses_path, "qc": qc_path},
            configuration={
                "responses_sheet": args.responses_sheet,
                "qc_sheet": args.qc_sheet,
                "valid_verdict_prefix": args.valid_verdict_prefix,
                "min_qc_match_rate": float(getattr(args, "min_qc_match_rate", DEFAULT_MIN_QC_MATCH_RATE)),
                "allow_no_qc": bool(getattr(args, "allow_no_qc", False)),
                "allow_order_fallback": bool(getattr(args, "allow_order_fallback", False)),
                "allow_readiness_failures": bool(getattr(args, "allow_readiness_failures", False)),
                "small_cell_threshold": int(getattr(args, "small_cell_threshold", 1)),
                "score_weights": SCORE_WEIGHTS,
                "minimum_weight_coverage": MIN_OVERALL_WEIGHT_COVERAGE,
                "minimum_dimension_item_coverage": MIN_DIMENSION_ITEM_COVERAGE,
                "q90_min_weight_n": int(getattr(args, "q90_min_weight_n", DEFAULT_Q90_MIN_WEIGHT_N)),
                "q90_min_score_coverage": float(getattr(args, "q90_min_score_coverage", DEFAULT_Q90_MIN_SCORE_COVERAGE)),
                "dimension_weighting_sensitivity_scenarios": weighting_sensitivity.DIMENSION_WEIGHTING_SCENARIOS,
            },
            randomization={"bootstrap_iterations": BOOTSTRAP_ITERATIONS, "bootstrap_seed": BOOTSTRAP_SEED},
        )
        log_event(LOGGER, logging.INFO, "Run provenance manifest written", manifest=str(manifest_path))
        log_event(LOGGER, logging.INFO, "Article results pipeline completed", output_dir=str(output_dir), table_count=len(public_sheets))
        # The build orchestrator may request internal in-memory tables to derive
        # aggregate summaries. These internal tables are never written publicly.
        return sheets if bool(getattr(args, "return_internal", False)) else public_sheets
    except Exception as exc:
        log_exception(LOGGER, "Article results pipeline failed", responses=str(responses_path), output_dir=str(output_dir), error=repr(exc))
        raise


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate article-ready survey result tables from the cleaned primary dataset.")
    parser.add_argument("--responses", default=None, help="Survey responses workbook. Defaults to the SMS-informed response workbook in the package data directory.")
    parser.add_argument("--qc", default=None, help="Optional separate Quality Control workbook or CSV.")
    parser.add_argument("--responses-sheet", default=None, help="Worksheet containing Google Forms responses.")
    parser.add_argument("--qc-sheet", default="Quality Control", help="Worksheet containing quality-control rows.")
    parser.add_argument("--valid-verdict-prefix", default="Retain", help="QC verdict prefix retained in the primary analysis.")
    parser.add_argument("--allow-no-qc", action="store_true", help="Explicitly permit an exploratory run without QC.")
    parser.add_argument("--min-qc-match-rate", type=float, default=DEFAULT_MIN_QC_MATCH_RATE, help="Minimum accepted QC-to-response match rate.")
    parser.add_argument("--allow-order-fallback", action="store_true", help="Permit explicit row-order QC matching as a last resort.")
    parser.add_argument("--allow-readiness-failures", action="store_true", help="Write outputs despite failed readiness checks.")
    parser.add_argument("--output-dir", default=None, help="Directory where article-ready outputs are written.")
    parser.add_argument(
        "--small-cell-threshold",
        type=int,
        default=DEFAULT_SMALL_CELL_THRESHOLD,
        help="Optional public small-cell threshold; 1 disables suppression (default).",
    )
    parser.add_argument("--q90-min-weight-n", type=int, default=DEFAULT_Q90_MIN_WEIGHT_N, help="Minimum Q90 respondents required before a criterion receives an empirical weight.")
    parser.add_argument("--q90-min-score-coverage", type=float, default=DEFAULT_Q90_MIN_SCORE_COVERAGE, help="Minimum mapped Q90 weight coverage required to emit a Q90-weighted score.")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    try:
        sheets = run_article_pipeline(args)
    except Exception as exc:
        log_exception(LOGGER, "Article results pipeline failed in CLI entry point", error=repr(exc))
        print(f"ERROR: {exc}")
        return 1
    methods = sheets.get("00_Methods_Flow", pd.DataFrame())
    print(f"Article-ready results written to: {Path(args.output_dir) if args.output_dir else DEFAULT_OUTPUT_DIR}")
    if not methods.empty:
        print(methods.head(5).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
