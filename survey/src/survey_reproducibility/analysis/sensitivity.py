"""Coverage, inclusion, and weighting sensitivity analyses.

The numerical weighting implementation is canonical here. The two remaining
article-orchestration bridges are lazy during their staged extraction, which
prevents the analytical package from importing the article pipeline merely by
being inspected.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping
import math

import numpy as np
import pandas as pd

try:
    from scipy import stats as scipy_stats
except Exception:  # pragma: no cover
    scipy_stats = None

from ..common import normalise_text

from .weighting_sensitivity import build_dimension_weighting_sensitivity


def build_sensitivity_scenarios(responses_qc: pd.DataFrame) -> List[Dict[str, Any]]:
    verdict = responses_qc["qc_verdict"].fillna("").astype(str)
    primary = responses_qc["qc_included_primary"].fillna(False).astype(bool)
    definitions = [
        ("S0_primary_strict", "Primary retained by QC", primary, "Primary analysis"),
        ("S1_retain_exact_only", "Retain exact only", verdict.eq("Retain"), "Sensitivity: remove retained-flag cases"),
        ("S2_primary_without_pattern_flags", "Primary without retained pattern flags", primary & ~verdict.str.contains("pattern flag", case=False, na=False), "Sensitivity: remove retained pattern-flag cases"),
        ("S3_primary_plus_qc_flagged_non_primary", "Primary + QC-flagged non-primary", primary | verdict.str.startswith("QC-flagged non-primary"), "Sensitivity: reintroduce high-severity QC-flagged non-primary rows"),
        ("S4_all_responses_stress_test", "All responses stress test", pd.Series(True, index=responses_qc.index), "Stress test only; not recommended for primary inference"),
    ]
    return [{"scenario_id": key, "scenario_label": label, "mask": mask, "article_role": role} for key, label, mask, role in definitions]


def add_scenario_columns(table: pd.DataFrame, scenario: Mapping[str, Any], n_responses: int) -> pd.DataFrame:
    if table is None or table.empty:
        return pd.DataFrame()
    output = table.copy()
    output.insert(0, "scenario_id", scenario["scenario_id"])
    output.insert(1, "scenario_label", scenario["scenario_label"])
    output.insert(2, "scenario_n_responses", n_responses)
    return output


def top_context_by_scenario(context: pd.DataFrame, scenario: Mapping[str, Any], n_responses: int) -> pd.DataFrame:
    columns = ["scenario_id", "scenario_label", "scenario_n_responses", "context", "top_strategy", "top_strategy_n", "context_total", "top_strategy_share"]
    if context.empty:
        return pd.DataFrame(columns=columns)
    rows = []
    for label, group in context.groupby("context", dropna=False):
        counts = group["recommended_strategy"].map(normalise_text).value_counts(dropna=False)
        total = int(counts.sum()); top_n = int(counts.iloc[0]) if total else 0
        rows.append({"scenario_id":scenario["scenario_id"],"scenario_label":scenario["scenario_label"],"scenario_n_responses":n_responses,"context":label,"top_strategy":str(counts.index[0]) if total else "","top_strategy_n":top_n,"context_total":total,"top_strategy_share":top_n/total if total else np.nan})
    return pd.DataFrame(rows)


def summarize_direct_sensitivity(direct_cases: pd.DataFrame, direct_winners: pd.DataFrame, direct_context: pd.DataFrame, scenario: Mapping[str, Any], n_responses: int) -> pd.DataFrame:
    context = direct_context["recommended_strategy"].map(normalise_text) if not direct_context.empty else pd.Series(dtype="object")
    winners = direct_winners["winner"].map(normalise_text) if not direct_winners.empty else pd.Series(dtype="object")
    context_counts = context[context.ne("")].value_counts(); winner_counts = winners[winners.ne("")].value_counts()
    return pd.DataFrame([{"scenario_id":scenario["scenario_id"],"scenario_label":scenario["scenario_label"],"scenario_n_responses":n_responses,"n_direct_cases":int(len(direct_cases)),"direct_case_share_of_scenario":len(direct_cases)/n_responses if n_responses else np.nan,"n_direct_winner_cells":int(len(direct_winners)),"top_direct_winner_overall":str(winner_counts.index[0]) if len(winner_counts) else "","top_direct_winner_share":float(winner_counts.iloc[0]/winner_counts.sum()) if len(winner_counts) else np.nan,"n_context_recommendation_cells":int(len(direct_context)),"top_context_strategy_overall":str(context_counts.index[0]) if len(context_counts) else "","top_context_strategy_share":float(context_counts.iloc[0]/context_counts.sum()) if len(context_counts) else np.nan}])


def build_score_sensitivity_delta(score_sensitivity: pd.DataFrame) -> pd.DataFrame:
    if score_sensitivity.empty:
        return pd.DataFrame()
    output = score_sensitivity.copy()
    output["rank_within_scenario_metric"] = output.groupby(["scenario_id", "metric"])["mean"].rank(ascending=False, method="min")
    primary = output[output["scenario_id"].eq("S0_primary_strict")][["approach","metric","mean","rank_within_scenario_metric","n_respondents_with_score"]].rename(columns={"mean":"primary_mean","rank_within_scenario_metric":"primary_rank","n_respondents_with_score":"primary_n_respondents_with_score"})
    delta = output.merge(primary, on=["approach", "metric"], how="left")
    delta["mean_delta_vs_primary"] = delta["mean"] - delta["primary_mean"]
    delta["abs_mean_delta_vs_primary"] = delta["mean_delta_vs_primary"].abs()
    delta["rank_delta_vs_primary"] = delta["rank_within_scenario_metric"] - delta["primary_rank"]
    delta["n_delta_vs_primary"] = delta["n_respondents_with_score"] - delta["primary_n_respondents_with_score"]
    return delta


def test_coverage_transition_profiles(transition: pd.DataFrame) -> pd.DataFrame:
    """Compare cases retained by both specifications with coverage exclusions."""
    if transition.empty or scipy_stats is None:
        return pd.DataFrame()
    scoped = transition.loc[
        transition["transition_status"].isin({"complete_in_both", "excluded_by_primary_coverage_rule"})
        & transition["profile_variable"].ne("__overall__")
    ].copy()
    rows: List[Dict[str, Any]] = []
    for variable, group in scoped.groupby("profile_variable", dropna=False):
        table = group.pivot_table(index="transition_status", columns="category", values="n", aggfunc="sum", fill_value=0)
        if table.shape[0] != 2 or table.shape[1] < 2:
            continue
        chi2, p_value, dof, expected = scipy_stats.chi2_contingency(table)
        total = float(table.to_numpy().sum())
        cramers_v = math.sqrt(chi2 / (total * (min(table.shape) - 1))) if total else np.nan
        expected_array = np.asarray(expected, dtype=float)
        fraction_below_five = float((expected_array < 5).mean())
        assumptions_met = bool(expected_array.min() >= 1 and fraction_below_five <= 0.20)
        rows.append({
            "profile_variable": variable, "n_reference_complete": int(total),
            "chi_square": float(chi2), "degrees_of_freedom": int(dof),
            "p_value": float(p_value), "cramers_v": float(cramers_v),
            "minimum_expected_frequency": float(expected_array.min()),
            "fraction_expected_below_five": fraction_below_five,
            "chi_square_assumptions_met": assumptions_met,
            "interpretation": "Exploratory comparison of retained versus coverage-excluded reference cases" if assumptions_met else "Descriptive only: sparse expected counts weaken the chi-square approximation",
        })
    result = pd.DataFrame(rows)
    if result.empty:
        return result
    ordered = result["p_value"].sort_values()
    ranks = np.arange(1, len(ordered) + 1)
    adjusted = np.minimum.accumulate((ordered.to_numpy() * len(ordered) / ranks)[::-1])[::-1]
    result["p_value_fdr_bh"] = np.nan
    result.loc[ordered.index, "p_value_fdr_bh"] = np.clip(adjusted, 0, 1)
    result["significant_fdr_0_05"] = result["p_value_fdr_bh"].le(0.05)
    return result.sort_values("p_value_fdr_bh").reset_index(drop=True)


def build_sensitivity_conclusion(
    inclusion_flow: pd.DataFrame,
    score_delta: pd.DataFrame,
    hybrid_sensitivity: pd.DataFrame,
    direct_sensitivity: pd.DataFrame,
    direct_context_sensitivity: pd.DataFrame,
) -> pd.DataFrame:
    if inclusion_flow.empty:
        return pd.DataFrame()
    required = {"scenario_id", "metric", "rank_within_scenario_metric", "approach", "abs_mean_delta_vs_primary"}
    if score_delta.empty or not required.issubset(score_delta.columns):
        score_delta = pd.DataFrame(columns=sorted(required))
    if hybrid_sensitivity.empty or "scenario_id" not in hybrid_sensitivity:
        hybrid_sensitivity = pd.DataFrame(columns=["scenario_id", "combination", "used_or_observed_share"])
    if direct_sensitivity.empty or "scenario_id" not in direct_sensitivity:
        direct_sensitivity = pd.DataFrame(columns=["scenario_id", "n_direct_cases"])
    if direct_context_sensitivity.empty or "scenario_id" not in direct_context_sensitivity:
        direct_context_sensitivity = pd.DataFrame(columns=["scenario_id", "context", "top_strategy"])

    primary_scores = score_delta[score_delta["scenario_id"].eq("S0_primary_strict") & score_delta["metric"].eq("overall_balanced_score")].sort_values("rank_within_scenario_metric")
    primary_order = " > ".join(primary_scores["approach"].astype(str).tolist())
    primary_hybrid = hybrid_sensitivity[hybrid_sensitivity["scenario_id"].eq("S0_primary_strict")]
    primary_context = direct_context_sensitivity[direct_context_sensitivity["scenario_id"].eq("S0_primary_strict")]
    primary_direct = direct_sensitivity[direct_sensitivity["scenario_id"].eq("S0_primary_strict")]
    primary_direct_cases = int(primary_direct["n_direct_cases"].iloc[0]) if not primary_direct.empty else 0
    rows: List[Dict[str, Any]] = []
    for _, scenario in inclusion_flow.iterrows():
        scenario_id = scenario["scenario_id"]
        scores = score_delta[score_delta["scenario_id"].eq(scenario_id) & score_delta["metric"].eq("overall_balanced_score")].sort_values("rank_within_scenario_metric")
        order = " > ".join(scores["approach"].astype(str).tolist())
        max_score_delta = float(scores["abs_mean_delta_vs_primary"].max()) if not scores.empty else np.nan
        same_order = bool(order == primary_order)
        hybrid = hybrid_sensitivity[hybrid_sensitivity["scenario_id"].eq(scenario_id)].merge(
            primary_hybrid[["combination", "used_or_observed_share"]].rename(columns={"used_or_observed_share": "primary_used_or_observed_share"}), on="combination", how="left")
        max_hybrid_delta = float((hybrid["used_or_observed_share"] - hybrid["primary_used_or_observed_share"]).abs().max()) if not hybrid.empty else np.nan
        direct = direct_sensitivity[direct_sensitivity["scenario_id"].eq(scenario_id)]
        direct_cases = int(direct["n_direct_cases"].iloc[0]) if not direct.empty else 0
        context = direct_context_sensitivity[direct_context_sensitivity["scenario_id"].eq(scenario_id)].merge(
            primary_context[["context", "top_strategy"]].rename(columns={"top_strategy": "primary_top_strategy"}), on="context", how="inner")
        context_changes = int((context["top_strategy"] != context["primary_top_strategy"]).sum()) if not context.empty else 0
        comparable = int(len(context))
        stable = scenario_id == "S0_primary_strict" or (same_order and (pd.isna(max_score_delta) or max_score_delta < 0.15) and (pd.isna(max_hybrid_delta) or max_hybrid_delta < 0.10) and context_changes <= max(1, int(0.15 * comparable)))
        rows.append({
            "scenario_id": scenario_id, "scenario_label": scenario["scenario_label"],
            "scenario_n_responses": scenario["n_responses"], "primary_rank_order": primary_order,
            "scenario_rank_order": order, "overall_rank_order_same_as_primary": same_order,
            "max_abs_overall_mean_delta_vs_primary": max_score_delta,
            "max_abs_hybrid_usage_share_delta_vs_primary": max_hybrid_delta,
            "direct_case_count": direct_cases, "direct_case_count_delta_vs_primary": direct_cases-primary_direct_cases,
            "top_context_strategy_changes_vs_primary": context_changes, "comparable_contexts": comparable,
            "sensitivity_interpretation": "Stable against primary" if stable else "Potentially sensitive; inspect details",
        })
    return pd.DataFrame(rows)





__all__ = [
    "add_scenario_columns",
    "build_score_sensitivity_delta",
    "build_sensitivity_scenarios",
    "build_sensitivity_conclusion",
    "build_dimension_weighting_sensitivity",
    "build_score_coverage_sensitivity",
    "build_sensitivity_outputs",
    "summarize_direct_sensitivity",
    "top_context_by_scenario",
    "test_coverage_transition_profiles",
]
