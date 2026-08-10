"""Reporting-level orchestration for sensitivity outputs."""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
import pandas as pd

from ..analysis.sensitivity import (
    add_scenario_columns,
    build_score_sensitivity_delta,
    build_sensitivity_conclusion,
    build_sensitivity_scenarios,
    summarize_direct_sensitivity,
    top_context_by_scenario,
)


def build_score_coverage_sensitivity(
    score_long: pd.DataFrame, profile: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Compare reference/current score definitions and coverage thresholds."""
    from ..analysis import pipeline as base
    from . import article_pipeline as backend
    from ..analysis import score_definitions as scoring

    summaries: List[Dict[str, Any]] = []; attrition: List[Dict[str, Any]] = []
    profiles: List[Dict[str, Any]] = []; complete_by_scenario: Dict[str, set[str]] = {}
    profile_variables = [column for column in ("profile_segment","experience","programming_background","sector","organisation_size","region") if column in profile.columns]
    for scenario, config in scoring.COVERAGE_SENSITIVITY_SCENARIOS.items():
        reference = config["definition"] == "reference"
        wide, by_dimension = backend.aggregate_primary_score_rows(
            score_long.copy(),
            minimum_dimension_coverage=float(config["dimension_coverage"]),
            minimum_overall_coverage=float(config["overall_coverage"]),
            score_weights=scoring.REFERENCE_SCORE_WEIGHTS if reference else scoring.OVERALL_SCORE_WEIGHTS,
            validation_definition=str(config["definition"]),
        )
        pivot = wide.pivot_table(index="respondent_id", columns="approach", values="overall_balanced_score", aggfunc="mean")
        for approach in base.APPROACHES:
            if approach not in pivot.columns: pivot[approach] = np.nan
        complete = pivot[list(base.APPROACHES)].dropna()
        complete_ids = set(complete.index.astype(str)); complete_by_scenario[scenario] = complete_ids
        means = {approach: pd.to_numeric(wide.loc[wide["approach"].eq(approach),"overall_balanced_score"], errors="coerce").mean() for approach in base.APPROACHES}
        ranking = " > ".join(sorted(base.APPROACHES, key=lambda approach: (-means.get(approach, np.nan), approach)))
        if base.scipy_stats is not None and len(complete) >= 5:
            statistic, p_value = base.scipy_stats.friedmanchisquare(*(complete[approach].to_numpy(dtype=float) for approach in base.APPROACHES))
            kendalls_w = float(statistic) / (len(complete) * (len(base.APPROACHES) - 1))
        else: statistic = p_value = kendalls_w = np.nan
        summaries.append({
            "scenario":scenario,"score_definition":config["definition"],
            "minimum_dimension_coverage":float(config["dimension_coverage"]),
            "minimum_overall_coverage":float(config["overall_coverage"]),
            "n_complete_four_approaches":int(len(complete)),"friedman_statistic":statistic,
            "friedman_p_value":p_value,"kendalls_w":kendalls_w,"ranking":ranking,
            **{f"mean_{approach}":means[approach] for approach in base.APPROACHES},
            "interpretation":"Reference score specification" if reference else "Primary score definition with alternative completeness thresholds",
        })
        routed = score_long.groupby("approach")["respondent_id"].nunique()
        any_score = score_long.loc[pd.to_numeric(score_long["score"], errors="coerce").notna()].groupby("approach")["respondent_id"].nunique()
        dimension_pivot = by_dimension.pivot_table(index=["respondent_id","approach"],columns="dimension",values="score",aggfunc="mean").reset_index()
        dimension_ok = dimension_pivot.get("technical",pd.Series(np.nan,index=dimension_pivot.index)).notna() & dimension_pivot.get("organisational",pd.Series(np.nan,index=dimension_pivot.index)).notna()
        dimension_counts = dimension_pivot.loc[dimension_ok].groupby("approach")["respondent_id"].nunique()
        overall_counts = wide.loc[wide["overall_balanced_score"].notna()].groupby("approach")["respondent_id"].nunique()
        for approach in base.APPROACHES:
            attrition.append({"scenario":scenario,"score_definition":config["definition"],"approach":approach,"respondents_routed":int(routed.get(approach,0)),"respondents_with_any_scored_item":int(any_score.get(approach,0)),"respondents_meeting_both_dimension_thresholds":int(dimension_counts.get(approach,0)),"respondents_with_overall_score":int(overall_counts.get(approach,0)),"respondents_complete_four_approaches":int(len(complete))})
        if "respondent_id" in profile.columns:
            scoped = profile.copy(); scoped["coverage_inclusion"] = np.where(scoped["respondent_id"].astype(str).isin(complete_ids),"complete_four_approaches","not_complete_four_approaches")
            for variable in profile_variables:
                for (status, category), group in scoped.groupby(["coverage_inclusion",variable],dropna=False):
                    denominator = int((scoped["coverage_inclusion"] == status).sum())
                    profiles.append({"scenario":scenario,"score_definition":config["definition"],"inclusion_status":status,"profile_variable":variable,"category":category,"n":int(len(group)),"denominator":denominator,"share":base.safe_share(len(group),denominator)})
    transitions: List[Dict[str, Any]] = []
    reference_ids = complete_by_scenario.get("reference_specification",set()); primary_ids = complete_by_scenario.get("primary_coverage_specification",set())
    if "respondent_id" in profile.columns:
        scoped = profile.copy(); keys = scoped["respondent_id"].astype(str)
        scoped["coverage_transition"] = np.select([keys.isin(reference_ids & primary_ids),keys.isin(reference_ids-primary_ids),keys.isin(primary_ids-reference_ids)],["complete_in_both","excluded_by_primary_coverage_rule","newly_complete_in_primary"],default="not_complete_under_reference")
        for status, group in scoped.groupby("coverage_transition",dropna=False):
            denominator = int(len(group)); transitions.append({"transition_status":status,"profile_variable":"__overall__","category":"__all__","n":denominator,"denominator":denominator,"share_within_transition":1.0 if denominator else np.nan})
            for variable in profile_variables:
                for category, category_group in group.groupby(variable,dropna=False):
                    transitions.append({"transition_status":status,"profile_variable":variable,"category":category,"n":int(len(category_group)),"denominator":denominator,"share_within_transition":base.safe_share(len(category_group),denominator)})
    return pd.DataFrame(summaries),pd.DataFrame(attrition),pd.DataFrame(profiles),pd.DataFrame(transitions)

def build_sensitivity_outputs(responses_qc: pd.DataFrame) -> Dict[str, pd.DataFrame]:
    """Build the QC-inclusion sensitivity suite from canonical scenario helpers."""
    from ..analysis import pipeline as base
    from . import article_pipeline as backend

    scenarios = build_sensitivity_scenarios(responses_qc)
    flow_rows: List[Dict[str, Any]] = []; score_rows = []; hybrid_rows = []
    direct_rows = []; context_rows = []; total = len(responses_qc)
    for scenario in scenarios:
        frame = responses_qc.loc[scenario["mask"]].copy(); n_responses = int(len(frame))
        verdicts = frame["qc_verdict"].fillna("").astype(str).value_counts().to_dict() if "qc_verdict" in frame else {}
        flow_rows.append({"scenario_id":scenario["scenario_id"],"scenario_label":scenario["scenario_label"],"article_role":scenario["article_role"],"n_responses":n_responses,"share_of_collected":n_responses/total if total else np.nan,"verdict_breakdown":" | ".join(f"{key}: {value}" for key,value in verdicts.items())})
        if frame.empty: continue
        index = base.build_column_index(frame)
        score_long, score_wide, _ = backend.build_primary_score_tables(frame, index)
        score_summary, _ = backend.summarize_scores_article(score_long, score_wide)
        score_rows.append(add_scenario_columns(score_summary, scenario, n_responses))
        direct_cases, direct_winners, direct_context, _ = base.build_direct_comparison_tables(frame, index)
        direct_rows.append(summarize_direct_sensitivity(direct_cases, direct_winners, direct_context, scenario, n_responses))
        context_rows.append(top_context_by_scenario(direct_context, scenario, n_responses))
        hybrid_usage, _, _ = base.build_hybrid_tables(frame, index)
        hybrid_rows.append(add_scenario_columns(backend.summarize_hybrid_usage(hybrid_usage), scenario, n_responses))
    flow = pd.DataFrame(flow_rows)
    scores = pd.concat(score_rows, ignore_index=True) if score_rows else pd.DataFrame()
    delta = build_score_sensitivity_delta(scores)
    hybrid = pd.concat(hybrid_rows, ignore_index=True) if hybrid_rows else pd.DataFrame()
    direct = pd.concat(direct_rows, ignore_index=True) if direct_rows else pd.DataFrame()
    contexts = pd.concat(context_rows, ignore_index=True) if context_rows else pd.DataFrame()
    conclusion = build_sensitivity_conclusion(flow, delta, hybrid, direct, contexts)
    return {"inclusion_flow":flow,"score_summary":scores,"score_delta":delta,"hybrid_usage":hybrid,"direct_comparison":direct,"direct_context":contexts,"conclusion":conclusion}

# SENSITIVITY_OUTPUTS
