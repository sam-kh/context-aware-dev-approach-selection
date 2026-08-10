"""Canonical public-table writers and reporting-summary facade."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Sequence

import pandas as pd

from ..privacy import RESTRICTED_PUBLIC_TABLES, sanitize_public_table
from ..output_registry import load_output_registry


def write_table(df: pd.DataFrame, output_dir: Path, name: str) -> None:
    if name in RESTRICTED_PUBLIC_TABLES:
        return
    registry = load_output_registry()
    spec = registry.table(name)
    registry.validate_table(name, df)
    public = sanitize_public_table(df, table_name=name)
    for subdirectory in spec.destinations:
        if subdirectory not in {"csv", "tables"}:
            continue
        target = Path(output_dir) / subdirectory
        target.mkdir(parents=True, exist_ok=True)
        public.to_csv(target / f"{name}.csv", index=False, encoding="utf-8-sig")


def add_reporting_summaries(
    sheets: Mapping[str, pd.DataFrame],
    primary_df: pd.DataFrame,
    index: Any,
    metadata: Sequence[Any],
    output_dir: Path,
) -> dict[str, pd.DataFrame]:
    """Build the reporting-only summaries without redefining analysis scores."""
    from . import build_results as backend
    from . import extensions
    from ..analysis import descriptive_support as instrument

    extra: dict[str, pd.DataFrame] = {}
    option_lookup = {question.qid: question.options for question in metadata}
    exposure = sheets.get("02_Primary_Exposure", pd.DataFrame()).copy()
    if not exposure.empty:
        selected = exposure["detailed_experience"].astype(str).str.lower().eq("true") | exposure["detailed_experience"].eq(True)
        extra["12_Approach_Lifecycle_Summary"] = backend.summarize_pipe_multilabel(exposure,["approach","approach_label"],"phases",instrument.SDLC_PHASES,selected)
        extra["12_Approach_Context_Summary"] = backend.summarize_pipe_multilabel(exposure,["approach","approach_label"],"contexts",instrument.PROJECT_CONTEXTS,selected)
        extra["12_Approach_Maturity_Summary"] = backend.summarize_single_choice(exposure,["approach","approach_label"],"maturity",selected)
        extra["12_Approach_Validation_Practices_Summary"] = backend.summarize_pipe_multilabel(exposure,["approach","approach_label"],"validation_practices",instrument.VALIDATION_PRACTICE_OPTIONS,selected)
        extra["12_Approach_Frequency_Summary"] = extensions.build_approach_frequency_summary(exposure,backend.question_options(metadata,"Q12"))
        extra["12_Approach_Duration_Summary"] = extensions.build_approach_duration_summary(exposure,backend.question_options(metadata,"Q13"))
        extra["12_Approach_Motivation_Summary"] = extensions.build_approach_motivation_summary(exposure)
    hybrid = sheets.get("05_Hybrid_Usage", pd.DataFrame()).copy()
    if not hybrid.empty:
        selected = hybrid["frequency"].map(instrument.normalise_text).ne("") & hybrid["frequency"].map(instrument.normalise_text).ne("Not used or not observed")
        extra["12_Hybrid_Lifecycle_Summary"] = backend.summarize_pipe_multilabel(hybrid,["combination"],"phases",instrument.SDLC_PHASES,selected)
        extra["12_Hybrid_Context_Summary"] = backend.summarize_pipe_multilabel(hybrid,["combination"],"contexts",instrument.PROJECT_CONTEXTS,selected)
        extra["12_Hybrid_Maturity_Summary"] = backend.summarize_single_choice(hybrid,["combination"],"maturity",selected)
        extra["12_Hybrid_Frequency_Summary"] = extensions.build_hybrid_frequency_summary(hybrid)
        extra["12_Hybrid_Duration_Summary"] = extensions.build_hybrid_duration_summary(hybrid)
        extra["12_Hybrid_Motivation_Summary"] = extensions.build_hybrid_motivation_summary(hybrid)
    extra["12_Direct_Importance_Summary"] = backend.summarize_direct_importance(sheets.get("04_Direct_Importance",pd.DataFrame()))
    selected_tables = []
    for qid, label in backend.QUESTION_SUMMARY_TARGETS.items():
        table = backend.summarize_checkbox_question(primary_df,index,qid,label,backend.question_options(metadata,qid))
        if table.empty: continue
        selected_tables.append(table)
        if qid == "Q91":
            extra["11_Direct_Evidence_Basis"] = table.rename(columns={"option":"evidence_basis","respondents_answering":"respondents_answering_q91","share_of_answering":"share_of_q91_respondents"})[["source_question","evidence_basis","n","respondents_answering_q91","share_of_q91_respondents"]]
        elif qid == "Q93": extra["12_Governance_Controls_Summary"] = table
        elif qid == "Q94": extra["12_Sensitive_Info_Summary"] = table
        elif qid == "Q97": extra["12_Adoption_Conditions_Summary"] = table
    if selected_tables: extra["13_Selected_Checkbox_Summary"] = pd.concat(selected_tables,ignore_index=True)
    extra["12_NonUse_Barriers_Summary"] = extensions.build_nonuse_barriers_summary(primary_df,index,option_lookup)
    extra["12_Future_Intention_By_Exposure"] = extensions.build_future_intention_by_exposure(primary_df,index,option_lookup)
    extra["12_Future_Hybrid_Combination"] = extensions.build_future_hybrid_combination_summary(primary_df,index,option_lookup)
    extra["12_Tool_Environment_Summary"] = extensions.build_tool_environment_summary(primary_df,index,option_lookup)
    for name, table in extra.items(): write_table(table,output_dir,name)
    return extra


__all__ = ["add_reporting_summaries", "write_table"]
