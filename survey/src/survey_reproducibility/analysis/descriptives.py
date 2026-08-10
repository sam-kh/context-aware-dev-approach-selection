"""Authoritative descriptive summaries shared by all reports."""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
import pandas as pd

from ..common import safe_share

from . import descriptive_support as support

# Local alias used to keep the builder code compact.
instrument = support


def build_direct_comparison_tables(df: pd.DataFrame, idx: Any):
    cases: List[Dict[str, Any]] = []; winners: List[Dict[str, Any]] = []
    contexts: List[Dict[str, Any]] = []; importance: List[Dict[str, Any]] = []
    eligible = instrument.scalar_series(df, idx, instrument.DIRECT_CONFIG["eligible"])
    comparable = instrument.scalar_series(df, idx, instrument.DIRECT_CONFIG["comparable_approaches"])
    evidence = instrument.scalar_series(df, idx, instrument.DIRECT_CONFIG["evidence"])
    for index in df.index:
        if instrument.normalise_text(eligible.loc[index]) != "Yes": continue
        selected = instrument.parse_checkbox(comparable.loc[index], ["A1 Traditional", "A2 LCNC", "A3 GenAI-assisted"])
        cases.append({"respondent_id":instrument.respondent_id_at(df,index),"row_number":int(df.loc[index,"_row_id"]),"selected_approaches":instrument.join_unique(selected),"evidence":instrument.join_unique(instrument.parse_checkbox(evidence.loc[index])),"n_selected":len(selected)})
    for qid, dimension in [(instrument.DIRECT_CONFIG["technical_best"],"technical_best"),(instrument.DIRECT_CONFIG["cross_cutting_best"],"cross_cutting_best")]:
        for criterion, column in instrument.grid_columns(idx, qid).items():
            for index, value in df[column].items():
                if instrument.normalise_text(eligible.loc[index]) == "Yes" and instrument.normalise_text(value):
                    winners.append({"respondent_id":instrument.respondent_id_at(df,index),"row_number":int(df.loc[index,"_row_id"]),"dimension":dimension,"criterion":criterion,"winner":value})
    for context, column in instrument.grid_columns(idx, instrument.DIRECT_CONFIG["strategy_by_context"]).items():
        for index, value in df[column].items():
            if instrument.normalise_text(eligible.loc[index]) == "Yes" and instrument.normalise_text(value):
                contexts.append({"respondent_id":instrument.respondent_id_at(df,index),"row_number":int(df.loc[index,"_row_id"]),"context":context,"recommended_strategy":value})
    for criterion, column in instrument.grid_columns(idx, instrument.DIRECT_CONFIG["importance"]).items():
        if "Attention check" in criterion: continue
        for index, value in df[column].items():
            if instrument.normalise_text(eligible.loc[index]) == "Yes" and instrument.normalise_text(value):
                importance.append({"respondent_id":instrument.respondent_id_at(df,index),"row_number":int(df.loc[index,"_row_id"]),"criterion":criterion,"answer":value,"importance_score":instrument.map_score(value,instrument.IMPORTANCE_MAP)})
    return pd.DataFrame(cases), pd.DataFrame(winners), pd.DataFrame(contexts), pd.DataFrame(importance)


def build_hybrid_tables(df: pd.DataFrame, idx: Any):
    usage: List[Dict[str, Any]]=[]; effects: List[Dict[str, Any]]=[]; contribution: List[Dict[str, Any]]=[]
    fields=["combo_frequency","combo_duration","combo_maturity","combo_contexts","combo_phases","combo_motivations"]
    grids={field:instrument.grid_columns(idx,instrument.A4_CONFIG[field]) for field in fields}
    selected=instrument.scalar_series(df,idx,instrument.A4_CONFIG["selected_combination"])
    for combo in instrument.HYBRID_COMBINATIONS:
        for index in df.index:
            get=lambda field: df.loc[index,grids[field][combo]] if combo in grids[field] else np.nan
            usage.append({"respondent_id":instrument.respondent_id_at(df,index),"row_number":int(df.loc[index,"_row_id"]),"combination":combo,"frequency":get("combo_frequency"),"duration":get("combo_duration"),"maturity":get("combo_maturity"),"contexts":instrument.join_unique(instrument.parse_checkbox(get("combo_contexts"),instrument.PROJECT_CONTEXTS+["Not used or not observed","Other"])),"phases":instrument.join_unique(instrument.parse_checkbox(get("combo_phases"),instrument.SDLC_PHASES+["Not used or not observed"])),"motivations":instrument.join_unique(instrument.parse_checkbox(get("combo_motivations"),instrument.HYBRID_MOTIVATIONS)),"selected_for_detailed_evaluation":instrument.normalise_text(selected.loc[index])==combo})
    reference=instrument.scalar_series(df,idx,instrument.A4_CONFIG["reference"])
    for outcome,column in instrument.grid_columns(idx,instrument.A4_CONFIG["effects"]).items():
        for index,value in df[column].items():
            if instrument.normalise_text(value): effects.append({"respondent_id":instrument.respondent_id_at(df,index),"row_number":int(df.loc[index,"_row_id"]),"selected_combination":selected.loc[index],"reference":reference.loc[index],"outcome":outcome,"effect_answer":value,"effect_score":instrument.map_score(value,instrument.EFFECT_MAP)})
    for benefit,column in instrument.grid_columns(idx,instrument.A4_CONFIG["contribution"]).items():
        for index,value in df[column].items():
            if instrument.normalise_text(value): contribution.append({"respondent_id":instrument.respondent_id_at(df,index),"row_number":int(df.loc[index,"_row_id"]),"selected_combination":selected.loc[index],"benefit":benefit,"dominant_contributor":value})
    return pd.DataFrame(usage),pd.DataFrame(effects),pd.DataFrame(contribution)


def build_profile_table(df: pd.DataFrame, idx: Any) -> pd.DataFrame:
    respondent_id_col = instrument.find_respondent_id_col(df)
    respondent_id = (
        df[respondent_id_col].map(instrument.normalise_text)
        if respondent_id_col else pd.Series([""] * len(df), index=df.index)
    )
    out = pd.DataFrame({
        "row_number": df["_row_id"],
        "response_index": df.get("_response_index", pd.Series(np.arange(1, len(df) + 1), index=df.index)),
        "respondent_id": respondent_id,
        "timestamp": df.get("_timestamp_norm", ""), "email": df.get("_email_norm", ""),
        "qc_verdict": df.get("qc_verdict", ""),
        "qc_total_quality_flags": df.get("qc_total_quality_flags", 0),
        "included_primary": df.get("qc_included_primary", True),
        "role": instrument.scalar_series(df, idx, "Q03"),
        "experience": instrument.scalar_series(df, idx, "Q04"),
        "programming_background": instrument.scalar_series(df, idx, "Q05"),
        "involvement": instrument.scalar_series(df, idx, "Q06"),
        "sector": instrument.scalar_series(df, idx, "Q07"),
        "organisation_size": instrument.scalar_series(df, idx, "Q08"),
        "region": instrument.scalar_series(df, idx, "Q09"),
    })
    out["profile_segment"] = out["role"].apply(instrument.classify_role)
    out["technical_profile"] = out["profile_segment"].isin(["developer", "architect_or_lead", "qa_devops_security", "data_ai_engineer"])
    out["business_or_citizen_profile"] = out["profile_segment"].eq("business_or_citizen")
    out["student_or_educator"] = out["profile_segment"].isin(["student", "educator_researcher"])
    out["experience_rank"] = out["experience"].map(instrument.EXPERIENCE_RANK_MAP)
    out["programming_depth"] = out["programming_background"].map(instrument.PROGRAMMING_DEPTH_MAP)
    out["decision_authority"] = out["involvement"].astype(str).str.contains("make the decision|approve the decision|evaluate alternatives", case=False, regex=True, na=False)
    out["regulated_context"] = out["sector"].isin(instrument.REGULATED_SECTORS)
    out["large_organisation"] = out["organisation_size"].isin(instrument.LARGE_ORG_LABELS)
    sensitive = instrument.scalar_series(df, idx, instrument.FINAL_CONFIG["sensitive_info"])
    constrained = {"Such data is prohibited in external tools", "Only approved enterprise tools may be used", "Locally hosted or private models/platforms are used"}
    out["ai_data_constraint"] = sensitive.apply(lambda value: bool(constrained.intersection(instrument.parse_checkbox(value, instrument.SENSITIVE_INFO_OPTIONS))))
    guidance_cols = instrument.grid_columns(idx, instrument.FINAL_CONFIG["guidance"])
    ai_cols = [column for row, column in guidance_cols.items() if "GenAI" in row or "Hybrid" in row]
    if ai_cols:
        guidance = df[ai_cols].fillna("").astype(str).agg(lambda row: " | ".join(row), axis=1)
        out["ai_policy_constraint"] = guidance.str.contains("Clear formal policies|Partial or informal guidance", case=False, regex=True, na=False)
    else:
        out["ai_policy_constraint"] = False
    out["ai_governance_constraint"] = out["ai_data_constraint"] | out["ai_policy_constraint"] | (out["regulated_context"] & out["large_organisation"])
    for column in instrument.detect_qc_flag_columns(df):
        if column in df.columns and column not in out.columns:
            out[str(column)] = df[column].values
    return out


def build_exposure_table(df: pd.DataFrame, idx: Any) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for approach, config in instrument.BASE_APPROACH_CONFIG.items():
        gateway = instrument.scalar_series(df, idx, config["gateway"])
        for index, value in gateway.items():
            text = instrument.normalise_text(value)
            state = instrument.EXPERIENCE_STATE_MAP.get(text, "missing") if text else "missing"
            scalar = lambda field: instrument.scalar_series(df, idx, config[field]).loc[index]
            rows.append({
                "respondent_id": instrument.respondent_id_at(df, index),
                "row_number": int(df.loc[index, "_row_id"]),
                "approach": approach,
                "approach_label": instrument.APPROACH_LABELS[approach],
                "experience_answer": value,
                "experience_state": state,
                "personal_use": instrument.is_personal_use_state(state),
                "detailed_experience": instrument.is_detailed_state(state),
                "frequency": scalar("frequency"), "duration": scalar("duration"),
                "maturity": scalar("maturity"),
                "contexts": instrument.join_unique(instrument.parse_checkbox(scalar("contexts"), instrument.PROJECT_CONTEXTS)),
                "phases": instrument.join_unique(instrument.parse_checkbox(scalar("phases"), instrument.SDLC_PHASES)),
                "motivations": instrument.join_unique(instrument.parse_checkbox(scalar("motivations"), instrument.MOTIVATIONS)),
                "validation_frequency": scalar("validation_frequency"),
                "validation_practices": instrument.join_unique(instrument.parse_checkbox(scalar("validation_practices"), instrument.VALIDATION_PRACTICE_OPTIONS)),
                "future_intention": scalar("future_intention"),
            })

    gateway = instrument.scalar_series(df, idx, instrument.A4_CONFIG["gateway"])
    selected = instrument.scalar_series(df, idx, instrument.A4_CONFIG["selected_combination"])
    grids = {
        field: instrument.grid_columns(idx, instrument.A4_CONFIG[field])
        for field in ["combo_frequency", "combo_duration", "combo_maturity", "combo_contexts", "combo_phases", "combo_motivations"]
    }

    def selected_value(field: str, combination: str, index: Any) -> Any:
        column = grids[field].get(combination)
        return df.loc[index, column] if column else np.nan

    for index, value in gateway.items():
        text = instrument.normalise_text(value)
        state = instrument.EXPERIENCE_STATE_MAP.get(text, "missing") if text else "missing"
        combination = instrument.normalise_text(selected.loc[index])
        rows.append({
            "respondent_id": instrument.respondent_id_at(df, index),
            "row_number": int(df.loc[index, "_row_id"]),
            "approach": "A4", "approach_label": "A4 Hybrid (selected combination)",
            "selected_hybrid_combination": combination,
            "experience_answer": value, "experience_state": state,
            "personal_use": instrument.is_personal_use_state(state),
            "detailed_experience": instrument.is_detailed_state(state),
            "frequency": selected_value("combo_frequency", combination, index),
            "duration": selected_value("combo_duration", combination, index),
            "maturity": selected_value("combo_maturity", combination, index),
            "contexts": instrument.join_unique(instrument.parse_checkbox(selected_value("combo_contexts", combination, index), instrument.PROJECT_CONTEXTS + ["Not used or not observed", "Other"])),
            "phases": instrument.join_unique(instrument.parse_checkbox(selected_value("combo_phases", combination, index), instrument.SDLC_PHASES + ["Not used or not observed"])),
            "motivations": instrument.join_unique(instrument.parse_checkbox(selected_value("combo_motivations", combination, index), instrument.HYBRID_MOTIVATIONS)),
            "validation_frequency": instrument.scalar_series(df, idx, instrument.A4_CONFIG["validation_frequency"]).loc[index],
            "validation_practices": instrument.join_unique(instrument.parse_checkbox(instrument.scalar_series(df, idx, instrument.A4_CONFIG["validation_practices"]).loc[index], instrument.VALIDATION_PRACTICE_OPTIONS)),
            "future_intention": instrument.scalar_series(df, idx, instrument.A4_CONFIG["future_intention"]).loc[index],
        })
    return pd.DataFrame(rows)


def summarize_profiles(profile: pd.DataFrame) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    valid = profile[profile["included_primary"]].copy()
    categorical = [
        "profile_segment", "role", "experience", "programming_background",
        "sector", "organisation_size", "region",
    ]
    for column in categorical:
        counts = valid[column].value_counts(dropna=False).reset_index()
        counts.columns = ["category", "n"]
        counts["share"] = counts["n"] / len(valid) if len(valid) else np.nan
        counts.insert(0, "variable", column)
        rows.extend(counts.to_dict("records"))
    indicators = [
        "technical_profile", "business_or_citizen_profile", "student_or_educator",
        "regulated_context", "large_organisation", "ai_governance_constraint",
    ]
    for column in indicators:
        count = int(valid[column].sum())
        rows.append({
            "variable": column, "category": True, "n": count,
            "share": safe_share(count, len(valid)),
        })
    return pd.DataFrame(rows)


def summarize_exposure(exposure: pd.DataFrame, profile: pd.DataFrame) -> pd.DataFrame:
    valid_ids = set(profile.loc[profile["included_primary"], "row_number"])
    ex = (
        exposure[exposure["row_number"].isin(valid_ids)].copy()
        if not exposure.empty and "row_number" in exposure.columns
        else pd.DataFrame()
    )
    if ex.empty:
        return pd.DataFrame()
    keys = ["approach", "approach_label"]
    counts = ex.groupby(keys + ["experience_state"], dropna=False).size().reset_index(name="n")
    totals = ex.groupby(keys).size().reset_index(name="total")
    out = counts.merge(totals, on=keys, how="left")
    out["share"] = out["n"] / out["total"]
    personal = ex.groupby(keys, dropna=False).agg(
        n=("row_number", "count"),
        personal_use_n=("personal_use", "sum"),
        detailed_n=("detailed_experience", "sum"),
    ).reset_index()
    personal["personal_use_share"] = personal["personal_use_n"] / personal["n"]
    personal["detailed_share"] = personal["detailed_n"] / personal["n"]
    personal.insert(2, "experience_state", "__summary__")
    personal = personal.rename(columns={"personal_use_n": "n", "n": "total"})
    personal["share"] = personal["personal_use_share"]
    return pd.concat([out, personal[out.columns]], ignore_index=True)


def summarize_scores(score_wide: pd.DataFrame, profile: pd.DataFrame) -> pd.DataFrame:
    if score_wide.empty:
        return pd.DataFrame()
    valid_ids = set(profile.loc[profile["included_primary"], "row_number"])
    scores = score_wide[score_wide["row_number"].isin(valid_ids)].copy()
    metrics = [
        "technical", "organisational", "governance_burden",
        "governance_low_burden_score", "validation_score", "overall_balanced_score",
    ]
    rows: List[Dict[str, Any]] = []
    for (approach, label), group in scores.groupby(["approach", "approach_label"]):
        for metric in metrics:
            interpretation = "Descriptive dimension score"
            if metric == "governance_burden":
                interpretation = "Contextual burden; higher is not universally better or worse"
            elif metric == "governance_low_burden_score":
                interpretation = "Reverse governance-burden diagnostic; excluded from the composite"
            elif metric == "overall_balanced_score":
                interpretation = "Researcher-defined descriptive index; not a validated scale"
            rows.append({
                "approach": approach, "approach_label": label, "metric": metric,
                "metric_interpretation": interpretation,
                "n": int(group[metric].notna().sum()), "mean": group[metric].mean(),
                "median": group[metric].median(), "std": group[metric].std(),
            })
    return pd.DataFrame(rows)

__all__ = [
    "build_direct_comparison_tables",
    "build_exposure_table",
    "build_hybrid_tables",
    "build_profile_table",
    "summarize_exposure",
    "summarize_profiles",
    "summarize_scores",
]
