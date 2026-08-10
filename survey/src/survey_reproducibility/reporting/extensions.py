"""Additional article-facing summaries for the survey reporting package.

The functions in this module are deliberately descriptive. They do not alter
quality-control verdicts, exclusion rules, score mappings, score weights, or
inferential-test choices. They add transparent denominators, route-aware
non-response summaries, under-reported questionnaire branches, and templates
for researcher-reviewed qualitative analysis.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd

from ..analysis import pipeline as base
from ..common import safe_share


UNCERTAIN_VALUES = {
    "Unable to assess",
    "Unable to determine",
    "Unable to identify a reference",
    "I do not know",
    "Cannot assess",
    "Cannot compare",
    "Context-dependent",
    "I cannot make a recommendation",
}

NOT_APPLICABLE_VALUES = {
    "Not applicable",
    "Not used or not observed",
    "The artefacts are not accepted or deployed",
}

CONFIDENCE_MAP = {
    "Not confident": 1,
    "Slightly confident": 2,
    "Moderately confident": 3,
    "Confident": 4,
    "Very confident": 5,
}

NON_USE_QUESTIONS = {
    "A1": ("Q24", "A1 Traditional"),
    "A2": ("Q42", "A2 LCNC"),
    "A3": ("Q60", "A3 GenAI-assisted"),
    "A4": ("Q82", "A4 Hybrid"),
}

FUTURE_INTENTION_QUESTIONS = {
    "A1": ("Q25", "A1 Traditional"),
    "A2": ("Q43", "A2 LCNC"),
    "A3": ("Q61", "A3 GenAI-assisted"),
    "A4": ("Q83", "A4 Hybrid"),
}

TOOL_QUESTIONS = {
    "A1": ("Q11", "A1 Traditional"),
    "A2": ("Q27", "A2 LCNC"),
    "A3": ("Q45", "A3 GenAI-assisted"),
}

BASE_DETAIL_RANGES = {
    "A1": ("Q10", range(11, 24), range(24, 26)),
    "A2": ("Q26", range(27, 42), range(42, 44)),
    "A3": ("Q44", range(45, 60), range(60, 62)),
    "A4": ("Q62", range(63, 82), range(82, 85)),
}

RATING_QIDS = {"Q18", "Q19", "Q34", "Q35", "Q52", "Q53", "Q70", "Q71"}
REQUIREMENT_QIDS = {"Q20", "Q36", "Q54", "Q72"}
VALIDATION_FREQUENCY_QIDS = {"Q21", "Q37", "Q56", "Q73"}
VALIDATION_PRACTICE_QIDS = {"Q22", "Q38", "Q57", "Q74"}


def normalise(value: Any) -> str:
    return base.normalise_text(value)


def qid_number(qid: str) -> int:
    match = re.fullmatch(r"Q(\d+)[A-Z]?", qid)
    return int(match.group(1)) if match else 10**9


def _contains_known_value(value: Any, candidates: set[str]) -> bool:
    text = normalise(value)
    if not text:
        return False
    if text in candidates:
        return True
    return any(candidate in text for candidate in candidates if len(candidate) >= 5)


def _answer_status(values: pd.Series) -> pd.DataFrame:
    text = values.map(normalise)
    answered = text.ne("")
    uncertain = values.map(lambda value: _contains_known_value(value, UNCERTAIN_VALUES)) & answered
    not_applicable = values.map(lambda value: _contains_known_value(value, NOT_APPLICABLE_VALUES)) & answered
    substantive = answered & ~uncertain & ~not_applicable
    return pd.DataFrame(
        {
            "answered": answered,
            "uncertain": uncertain,
            "not_applicable": not_applicable,
            "substantive": substantive,
        },
        index=values.index,
    )


def _experience_state(df: pd.DataFrame, idx: base.ColumnIndex, gateway_qid: str) -> pd.Series:
    gateway = base.scalar_series(df, idx, gateway_qid)
    return gateway.map(lambda value: base.EXPERIENCE_STATE_MAP.get(normalise(value), "missing"))


def routing_eligibility_mask(df: pd.DataFrame, idx: base.ColumnIndex, qid: str) -> pd.Series:
    """Return the questionnaire-routing eligibility mask for one question.

    The form export cannot prove that a page was rendered in the respondent's
    browser. Consequently, downstream tables label route eligibility as a
    proxy for reach rather than claiming observed page exposure.
    """

    number = qid_number(qid)
    for _approach, (gateway_qid, detailed_range, fallback_range) in BASE_DETAIL_RANGES.items():
        state = _experience_state(df, idx, gateway_qid)
        if number in detailed_range:
            return state.map(base.is_detailed_state).fillna(False).astype(bool)
        if number in fallback_range:
            return state.isin({"theoretical", "none"})
    if 86 <= number <= 91:
        return base.scalar_series(df, idx, "Q85").map(normalise).eq("Yes")
    return pd.Series(True, index=df.index, dtype=bool)


def overall_exposure_group(df: pd.DataFrame, idx: base.ColumnIndex) -> pd.Series:
    """Classify respondents by their highest exposure across A1--A4."""

    state_columns = []
    for gateway_qid in ("Q10", "Q26", "Q44", "Q62"):
        state_columns.append(_experience_state(df, idx, gateway_qid))
    states = pd.concat(state_columns, axis=1)

    def classify(row: pd.Series) -> str:
        values = set(row.astype(str))
        if values & {"used_recent", "used_past"}:
            return "personal_use_any_approach"
        if "observed" in values:
            return "close_observation_only"
        if "theoretical" in values:
            return "theoretical_familiarity_only"
        if "none" in values:
            return "no_experience_or_familiarity"
        return "missing_exposure"

    return states.apply(classify, axis=1)


def _score_count(values: pd.Series, qid: str, item: str) -> tuple[int | float, str]:
    if "attention check" in item.lower():
        return np.nan, "attention_check_not_scored"
    if qid in RATING_QIDS:
        return int(values.map(lambda value: base.map_score(value, base.RATING_MAP)).notna().sum()), "rating_map"
    if qid in REQUIREMENT_QIDS:
        return int(values.map(lambda value: base.map_score(value, base.REQUIREMENT_MAP)).notna().sum()), "requirement_map"
    if qid in VALIDATION_FREQUENCY_QIDS:
        return int(values.map(lambda value: base.map_score(value, base.VALIDATION_FREQUENCY_MAP)).notna().sum()), "validation_frequency_map"
    if qid in VALIDATION_PRACTICE_QIDS:
        return int(values.map(base.validation_score_from_practices).notna().sum()), "validation_practice_derived_score"
    if qid == "Q77":
        mapping = {
            "Very unclear": 1,
            "Unclear": 2,
            "Moderately clear": 3,
            "Clear": 4,
            "Very clear": 5,
            "Unable to assess": np.nan,
        }
        return int(values.map(lambda value: base.map_score(value, mapping)).notna().sum()), "responsibility_clarity_map"
    if qid == "Q80":
        return int(values.map(lambda value: base.map_score(value, base.EFFECT_MAP)).notna().sum()), "hybrid_effect_map"
    if qid == "Q90":
        return int(values.map(lambda value: base.map_score(value, base.IMPORTANCE_MAP)).notna().sum()), "importance_map"
    if qid == "Q95":
        mapping = {
            "Strongly disagree": 1,
            "Disagree": 2,
            "Neither agree nor disagree": 3,
            "Agree": 4,
            "Strongly agree": 5,
            "Unable to assess": np.nan,
        }
        return int(values.map(lambda value: base.map_score(value, mapping)).notna().sum()), "agreement_map"
    if qid == "Q99":
        return int(values.map(lambda value: base.map_score(value, CONFIDENCE_MAP)).notna().sum()), "confidence_map"
    return np.nan, "not_applicable_to_item_type"


def build_item_response_audit(df: pd.DataFrame, idx: base.ColumnIndex) -> pd.DataFrame:
    """Build a route-aware denominator and item-nonresponse audit."""

    rows: list[dict[str, Any]] = []
    qids = sorted(set(idx.scalar) | set(idx.grid), key=qid_number)
    for qid in qids:
        eligible = routing_eligibility_mask(df, idx, qid)
        items: list[tuple[str, str, pd.Series]] = []
        if qid in idx.scalar:
            items.append(("scalar", "Overall item", df[idx.scalar[qid]]))
        for row_label, column in idx.grid.get(qid, {}).items():
            items.append(("grid_row", row_label, df[column]))
        for item_type, item, values_all in items:
            values = values_all.loc[eligible]
            status = _answer_status(values)
            n_eligible = int(eligible.sum())
            n_answered = int(status["answered"].sum())
            n_uncertain = int(status["uncertain"].sum())
            n_not_applicable = int(status["not_applicable"].sum())
            n_substantive = int(status["substantive"].sum())
            n_scored, scoring_basis = _score_count(values, qid, item)
            rows.append(
                {
                    "question_id": qid,
                    "item_type": item_type,
                    "item": item,
                    "n_eligible": n_eligible,
                    "n_reached_proxy": n_eligible,
                    "reach_basis": "questionnaire_routing_eligibility_proxy",
                    "n_answered": n_answered,
                    "n_missing": n_eligible - n_answered,
                    "n_substantive": n_substantive,
                    "n_uncertain": n_uncertain,
                    "n_not_applicable": n_not_applicable,
                    "n_scored": n_scored,
                    "answer_rate_of_eligible": safe_share(n_answered, n_eligible),
                    "substantive_rate_of_eligible": safe_share(n_substantive, n_eligible),
                    "percentage_denominator": "n_eligible",
                    "scoring_basis": scoring_basis,
                }
            )
    return pd.DataFrame(rows)


def _checkbox_summary(
    df: pd.DataFrame,
    idx: base.ColumnIndex,
    *,
    qid: str,
    approach: str,
    approach_label: str,
    options: Sequence[str],
) -> pd.DataFrame:
    column = idx.scalar.get(qid)
    if not column:
        return pd.DataFrame()
    eligible = routing_eligibility_mask(df, idx, qid)
    values = df.loc[eligible, column]
    status = _answer_status(values)
    n_eligible = int(eligible.sum())
    n_answered = int(status["answered"].sum())
    n_substantive = int(status["substantive"].sum())
    n_uncertain = int(status["uncertain"].sum())
    counts = {option: 0 for option in options}
    unknown: dict[str, int] = {}
    for value in values.loc[status["answered"]]:
        for option in base.parse_checkbox(value, options):
            if option in counts:
                counts[option] += 1
            else:
                unknown[option] = unknown.get(option, 0) + 1
    rows: list[dict[str, Any]] = []
    for option, count in [*counts.items(), *sorted(unknown.items())]:
        rows.append(
            {
                "source_question": qid,
                "approach": approach,
                "approach_label": approach_label,
                "option": option,
                "n_selected": int(count),
                "n_eligible": n_eligible,
                "n_reached_proxy": n_eligible,
                "n_answered": n_answered,
                "n_missing": n_eligible - n_answered,
                "n_substantive": n_substantive,
                "n_uncertain": n_uncertain,
                "share_of_eligible": safe_share(count, n_eligible),
                "share_of_answering": safe_share(count, n_answered),
                "percentage_denominator": "n_answered for share_of_answering; n_eligible for share_of_eligible",
            }
        )
    return pd.DataFrame(rows)


def build_nonuse_barriers_summary(
    df: pd.DataFrame,
    idx: base.ColumnIndex,
    option_lookup: Mapping[str, Sequence[str]],
) -> pd.DataFrame:
    tables = []
    for approach, (qid, label) in NON_USE_QUESTIONS.items():
        table = _checkbox_summary(
            df,
            idx,
            qid=qid,
            approach=approach,
            approach_label=label,
            options=option_lookup.get(qid, ()),
        )
        if not table.empty:
            tables.append(table)
    if not tables:
        return pd.DataFrame()
    return pd.concat(tables, ignore_index=True).sort_values(
        ["approach", "n_selected", "option"], ascending=[True, False, True]
    )


def _single_choice_summary(
    values: pd.Series,
    eligible: pd.Series,
    *,
    categories: Sequence[str] = (),
    base_fields: Mapping[str, Any] | None = None,
) -> pd.DataFrame:
    data = values.loc[eligible]
    status = _answer_status(data)
    n_eligible = int(eligible.sum())
    n_answered = int(status["answered"].sum())
    n_substantive = int(status["substantive"].sum())
    n_uncertain = int(status["uncertain"].sum())
    observed = data.map(normalise)
    ordered = list(dict.fromkeys([*categories, *observed[observed.ne("")].tolist()]))
    rows = []
    for category in ordered:
        count = int(observed.eq(category).sum())
        row = dict(base_fields or {})
        row.update(
            {
                "category": category,
                "n": count,
                "n_eligible": n_eligible,
                "n_reached_proxy": n_eligible,
                "n_answered": n_answered,
                "n_missing": n_eligible - n_answered,
                "n_substantive": n_substantive,
                "n_uncertain": n_uncertain,
                "share_of_eligible": safe_share(count, n_eligible),
                "share_of_answering": safe_share(count, n_answered),
                "percentage_denominator": "n_answered for share_of_answering; n_eligible for share_of_eligible",
            }
        )
        rows.append(row)
    return pd.DataFrame(rows)


def build_future_intention_by_exposure(
    df: pd.DataFrame,
    idx: base.ColumnIndex,
    option_lookup: Mapping[str, Sequence[str]],
) -> pd.DataFrame:
    tables = []
    gateway_by_approach = {"A1": "Q10", "A2": "Q26", "A3": "Q44", "A4": "Q62"}
    for approach, (qid, label) in FUTURE_INTENTION_QUESTIONS.items():
        column = idx.scalar.get(qid)
        if not column:
            continue
        eligible = routing_eligibility_mask(df, idx, qid)
        states = _experience_state(df, idx, gateway_by_approach[approach])
        for state in sorted(states.loc[eligible].dropna().unique()):
            state_mask = eligible & states.eq(state)
            table = _single_choice_summary(
                df[column],
                state_mask,
                categories=option_lookup.get(qid, ()),
                base_fields={
                    "source_question": qid,
                    "approach": approach,
                    "approach_label": label,
                    "experience_state": state,
                },
            )
            if not table.empty:
                tables.append(table)
    if not tables:
        return pd.DataFrame()
    return pd.concat(tables, ignore_index=True)


def build_future_hybrid_combination_summary(
    df: pd.DataFrame,
    idx: base.ColumnIndex,
    option_lookup: Mapping[str, Sequence[str]],
) -> pd.DataFrame:
    column = idx.scalar.get("Q84")
    if not column:
        return pd.DataFrame()
    eligible = routing_eligibility_mask(df, idx, "Q84")
    return _single_choice_summary(
        df[column],
        eligible,
        categories=option_lookup.get("Q84", ()),
        base_fields={"source_question": "Q84", "analysis_population": "A4 non-use or limited-familiarity route"},
    )


def _summary_from_exposure_column(
    exposure: pd.DataFrame,
    value_col: str,
    *,
    multilabel: bool = False,
    allowed_values: Sequence[str] = (),
) -> pd.DataFrame:
    if exposure.empty or value_col not in exposure.columns:
        return pd.DataFrame()
    detailed = exposure["detailed_experience"].fillna(False).astype(bool)
    rows: list[dict[str, Any]] = []
    for (approach, label), group in exposure.loc[detailed].groupby(["approach", "approach_label"], dropna=False):
        values = group[value_col].map(normalise)
        status = _answer_status(group[value_col])
        n_eligible = len(group)
        n_answered = int(status["answered"].sum())
        if multilabel:
            counts = {option: 0 for option in allowed_values}
            unknown: dict[str, int] = {}
            for value in group.loc[status["answered"], value_col]:
                for option in [part.strip() for part in normalise(value).split("|") if part.strip()]:
                    if option in counts:
                        counts[option] += 1
                    else:
                        unknown[option] = unknown.get(option, 0) + 1
            categories = [*counts.items(), *sorted(unknown.items())]
        else:
            ordered = list(dict.fromkeys([*allowed_values, *values[values.ne("")].tolist()]))
            categories = [(category, int(values.eq(category).sum())) for category in ordered]
        for category, count in categories:
            rows.append(
                {
                    "approach": approach,
                    "approach_label": label,
                    "category": category,
                    "n": int(count),
                    "n_eligible": int(n_eligible),
                    "n_answered": n_answered,
                    "n_missing": int(n_eligible - n_answered),
                    "n_substantive": int(status["substantive"].sum()),
                    "n_uncertain": int(status["uncertain"].sum()),
                    "share_of_eligible": safe_share(count, n_eligible),
                    "share_of_answering": safe_share(count, n_answered),
                    "percentage_denominator": "n_answered for share_of_answering; n_eligible for share_of_eligible",
                }
            )
    return pd.DataFrame(rows)


def build_approach_frequency_summary(exposure: pd.DataFrame, options: Sequence[str]) -> pd.DataFrame:
    return _summary_from_exposure_column(exposure, "frequency", allowed_values=options)


def build_approach_duration_summary(exposure: pd.DataFrame, options: Sequence[str]) -> pd.DataFrame:
    return _summary_from_exposure_column(exposure, "duration", allowed_values=options)


def build_approach_motivation_summary(exposure: pd.DataFrame) -> pd.DataFrame:
    return _summary_from_exposure_column(
        exposure,
        "motivations",
        multilabel=True,
        allowed_values=base.MOTIVATIONS,
    )


def _tool_family(option: str, approach: str) -> str:
    text = option.lower()
    if option == "I do not know":
        return "uncertain"
    if option == "Other":
        return "other"
    if "self-developed" in text or "internal" in text or "in-house" in text or "built by my team" in text:
        return "internally_developed_or_custom"
    if approach == "A1":
        if any(token in text for token in ("testing", "debugging", "static analysis", "code-quality")):
            return "quality_assurance"
        if any(token in text for token in ("version control", "ci/cd", "devops")):
            return "collaboration_and_delivery"
        if any(token in text for token in ("generation", "dsl", "model-driven", "template")):
            return "generation_and_model_driven"
        return "coding_environment_and_frameworks"
    if approach == "A2":
        if any(token in text for token in ("workflow", "process automation")):
            return "workflow_and_process_automation"
        if any(token in text for token in ("dashboard", "reporting", "cms", "website")):
            return "reporting_content_and_web"
        if any(token in text for token in ("model-driven", "enterprise")):
            return "model_driven_and_enterprise"
        return "visual_application_building"
    if approach == "A3":
        if any(token in text for token in ("testing", "debugging")):
            return "testing_and_debugging_assistance"
        if any(token in text for token in ("documentation", "explanation")):
            return "documentation_and_explanation"
        if any(token in text for token in ("locally hosted", "private llm", "enterprise-approved")):
            return "controlled_or_private_deployment"
        if any(token in text for token in ("coding assistant", "code completion", "ide")):
            return "ide_and_code_assistance"
        return "general_conversational_assistance"
    return "unclassified"


def build_tool_environment_summary(
    df: pd.DataFrame,
    idx: base.ColumnIndex,
    option_lookup: Mapping[str, Sequence[str]],
) -> pd.DataFrame:
    tables: list[pd.DataFrame] = []
    exact_tables: list[pd.DataFrame] = []
    for approach, (qid, label) in TOOL_QUESTIONS.items():
        exact = _checkbox_summary(
            df,
            idx,
            qid=qid,
            approach=approach,
            approach_label=label,
            options=option_lookup.get(qid, ()),
        )
        if exact.empty:
            continue
        exact = exact.rename(columns={"option": "tool_or_environment"})
        exact["tool_family"] = exact["tool_or_environment"].map(lambda option: _tool_family(str(option), approach))
        exact["aggregation_level"] = "exact_instrument_option"
        exact_tables.append(exact)

        # A family prevalence is a respondent-level union, not the sum of its
        # instrument-option counts. A respondent selecting several IDE or
        # framework options must contribute only once to the corresponding
        # family; otherwise the reported share can exceed 100%.
        column = idx.scalar.get(qid)
        eligible = routing_eligibility_mask(df, idx, qid)
        values = df.loc[eligible, column] if column else pd.Series(dtype=object)
        status = _answer_status(values)
        family_counts = {family_name: 0 for family_name in exact["tool_family"].dropna().unique()}
        for value in values.loc[status["answered"]]:
            selected_families = {
                _tool_family(str(option), approach)
                for option in base.parse_checkbox(value, option_lookup.get(qid, ()))
            }
            for family_name in selected_families:
                family_counts[family_name] = family_counts.get(family_name, 0) + 1

        denominator = exact.iloc[0]
        family_rows = []
        for family_name, count in family_counts.items():
            family_rows.append({
                "source_question": qid,
                "approach": approach,
                "approach_label": label,
                "tool_or_environment": "",
                "n_selected": int(count),
                "n_eligible": int(denominator["n_eligible"]),
                "n_reached_proxy": int(denominator["n_reached_proxy"]),
                "n_answered": int(denominator["n_answered"]),
                "n_missing": int(denominator["n_missing"]),
                "n_substantive": int(denominator["n_substantive"]),
                "n_uncertain": int(denominator["n_uncertain"]),
                "share_of_eligible": safe_share(count, denominator["n_eligible"]),
                "share_of_answering": safe_share(count, denominator["n_answered"]),
                "percentage_denominator": "n_answered for share_of_answering; n_eligible for share_of_eligible",
                "tool_family": family_name,
                "aggregation_level": "derived_tool_family",
            })
        tables.append(pd.DataFrame(family_rows))
    all_tables = [*exact_tables, *tables]
    return pd.concat(all_tables, ignore_index=True, sort=False) if all_tables else pd.DataFrame()


def build_hybrid_reference_summary(df: pd.DataFrame, idx: base.ColumnIndex) -> pd.DataFrame:
    reference_col = idx.scalar.get("Q79")
    selected_col = idx.scalar.get("Q69")
    if not reference_col or not selected_col:
        return pd.DataFrame()
    eligible = routing_eligibility_mask(df, idx, "Q79")
    selected_values = df[selected_col].map(normalise)
    rows = []
    for combination, group_index in selected_values.loc[eligible].groupby(selected_values.loc[eligible]).groups.items():
        group_mask = pd.Series(False, index=df.index)
        group_mask.loc[list(group_index)] = True
        group_mask &= eligible
        table = _single_choice_summary(
            df[reference_col],
            group_mask,
            categories=(
                "A1 Traditional development alone",
                "A2 LCNC alone",
                "A3 GenAI-assisted development alone",
                "No single approach is an appropriate reference",
                "Unable to identify a reference",
            ),
            base_fields={"selected_combination": combination},
        )
        if not table.empty:
            table = table.rename(columns={"category": "reference_approach"})
            rows.append(table)
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def build_hybrid_effects_by_reference(
    effects: pd.DataFrame,
    df: pd.DataFrame | None = None,
    idx: base.ColumnIndex | None = None,
) -> pd.DataFrame:
    """Summarize Q80 by combination and declared single-approach reference.

    When the primary dataframe and column index are supplied, denominators are
    reconstructed from routing and Q69/Q79, so incomplete Q80 cells remain
    visible. The effects-long fallback is retained for standalone reuse.
    """

    rows: list[dict[str, Any]] = []

    def append_row(
        combo: Any,
        reference: Any,
        outcome: Any,
        answers: pd.Series,
        scores: pd.Series,
        n_eligible: int,
    ) -> None:
        answer_text = answers.map(normalise)
        scored = pd.to_numeric(scores, errors="coerce").dropna()
        n_answered = int(answer_text.ne("").sum())
        n_scored = int(scored.shape[0])
        better = int((scored > 0).sum())
        same = int((scored == 0).sum())
        worse = int((scored < 0).sum())
        unable = int(answer_text.eq("Unable to assess").sum())
        rows.append(
            {
                "selected_combination": combo,
                "reference_approach": reference,
                "outcome": outcome,
                "n_eligible": n_eligible,
                "n_answered": n_answered,
                "n_missing": n_eligible - n_answered,
                "n_scored": n_scored,
                "mean_effect": scored.mean(),
                "median_effect": scored.median(),
                "better_n": better,
                "same_n": same,
                "worse_n": worse,
                "unable_n": unable,
                "better_share": safe_share(better, n_scored),
                "same_share": safe_share(same, n_scored),
                "worse_share": safe_share(worse, n_scored),
                "unable_share_of_answered": safe_share(unable, n_answered),
                "percentage_denominator": "n_scored for directional shares; n_answered for unable share",
            }
        )

    if df is not None and idx is not None and base.grid_columns(idx, "Q80"):
        selected = base.scalar_series(df, idx, "Q69").map(normalise)
        reference = base.scalar_series(df, idx, "Q79").map(normalise)
        eligible = routing_eligibility_mask(df, idx, "Q80") & selected.ne("") & reference.ne("")
        pairs = (
            pd.DataFrame({"selected_combination": selected.loc[eligible], "reference": reference.loc[eligible]})
            .drop_duplicates()
            .itertuples(index=False)
        )
        for pair in pairs:
            mask = eligible & selected.eq(pair.selected_combination) & reference.eq(pair.reference)
            for outcome, column in base.grid_columns(idx, "Q80").items():
                answers = df.loc[mask, column]
                scores = answers.map(lambda value: base.map_score(value, base.EFFECT_MAP))
                append_row(
                    pair.selected_combination,
                    pair.reference,
                    outcome,
                    answers,
                    scores,
                    int(mask.sum()),
                )
        return pd.DataFrame(rows)

    if effects.empty:
        return pd.DataFrame()
    group_cols = ["selected_combination", "reference", "outcome"]
    for keys, group in effects.groupby(group_cols, dropna=False):
        combo, reference, outcome = keys
        n_eligible = int(group["respondent_id"].nunique()) if "respondent_id" in group else len(group)
        append_row(
            combo,
            reference,
            outcome,
            group["effect_answer"],
            pd.to_numeric(group["effect_score"], errors="coerce"),
            n_eligible,
        )
    return pd.DataFrame(rows)


def build_hybrid_contribution_summary(df: pd.DataFrame, idx: base.ColumnIndex) -> pd.DataFrame:
    selected = base.scalar_series(df, idx, "Q69").map(normalise)
    eligible = routing_eligibility_mask(df, idx, "Q81") & selected.ne("")
    rows: list[dict[str, Any]] = []
    for benefit, column in base.grid_columns(idx, "Q81").items():
        for combination in sorted(selected.loc[eligible].unique()):
            mask = eligible & selected.eq(combination)
            values = df.loc[mask, column]
            status = _answer_status(values)
            n_eligible = int(mask.sum())
            n_answered = int(status["answered"].sum())
            for contributor, count in values.map(normalise).loc[lambda series: series.ne("")].value_counts().items():
                rows.append(
                    {
                        "selected_combination": combination,
                        "benefit": benefit,
                        "dominant_contributor": contributor,
                        "n": int(count),
                        "n_eligible": n_eligible,
                        "n_answered": n_answered,
                        "n_missing": n_eligible - n_answered,
                        "n_uncertain": int(status["uncertain"].sum()),
                        "share_of_answering": safe_share(count, n_answered),
                        "share_of_eligible": safe_share(count, n_eligible),
                        "percentage_denominator": "n_answered for share_of_answering; n_eligible for share_of_eligible",
                    }
                )
    return pd.DataFrame(rows)


def _confidence_series(df: pd.DataFrame, idx: base.ColumnIndex) -> pd.Series:
    rows = base.grid_columns(idx, "Q99")
    substantive = next(
        (column for label, column in rows.items() if "attention check" not in label.lower()),
        None,
    )
    if substantive is None:
        return pd.Series("", index=df.index, dtype="object")
    return df[substantive].map(normalise)


def build_confidence_summary(df: pd.DataFrame, idx: base.ColumnIndex) -> tuple[pd.DataFrame, pd.DataFrame]:
    confidence = _confidence_series(df, idx)
    eligible = pd.Series(True, index=df.index)
    overall = _single_choice_summary(
        confidence,
        eligible,
        categories=tuple(CONFIDENCE_MAP),
        base_fields={"analysis_population": "primary_analytical_dataset"},
    )
    if not overall.empty:
        overall["confidence_score"] = overall["category"].map(CONFIDENCE_MAP)
        total_answered = int(confidence.ne("").sum())
        high = int(confidence.isin({"Confident", "Very confident"}).sum())
        overall["confident_or_very_confident_n"] = high
        overall["confident_or_very_confident_share"] = safe_share(high, total_answered)

    exposure_group = overall_exposure_group(df, idx)
    by_exposure = []
    for group in sorted(exposure_group.unique()):
        mask = exposure_group.eq(group)
        table = _single_choice_summary(
            confidence,
            mask,
            categories=tuple(CONFIDENCE_MAP),
            base_fields={"exposure_group": group},
        )
        if not table.empty:
            table["confidence_score"] = table["category"].map(CONFIDENCE_MAP)
            by_exposure.append(table)
    return overall, pd.concat(by_exposure, ignore_index=True) if by_exposure else pd.DataFrame()


def build_confidence_score_sensitivity(
    df: pd.DataFrame,
    idx: base.ColumnIndex,
    score_wide: pd.DataFrame,
) -> pd.DataFrame:
    if score_wide.empty or "respondent_id" not in score_wide.columns:
        return pd.DataFrame()
    confidence = _confidence_series(df, idx)
    lookup = pd.DataFrame(
        {
            "respondent_id": [base.respondent_id_at(df, index) for index in df.index],
            "confidence_answer": confidence.values,
        }
    )
    merged = score_wide.merge(lookup, on="respondent_id", how="left")
    scenarios = {
        "primary_all": pd.Series(True, index=merged.index),
        "sensitivity_exclude_not_confident": merged["confidence_answer"].ne("Not confident"),
    }
    rows = []
    baseline: dict[tuple[str, str], float] = {}
    for scenario, mask in scenarios.items():
        for (approach, label), group in merged.loc[mask].groupby(["approach", "approach_label"], dropna=False):
            values = pd.to_numeric(group["overall_balanced_score"], errors="coerce").dropna()
            mean = values.mean()
            key = (str(approach), str(label))
            if scenario == "primary_all":
                baseline[key] = mean
            rows.append(
                {
                    "scenario": scenario,
                    "approach": approach,
                    "approach_label": label,
                    "n_with_score": int(values.shape[0]),
                    "mean_overall_balanced_score": mean,
                    "delta_from_primary_all": mean - baseline.get(key, mean),
                    "interpretation_note": "Post-hoc sensitivity only; not a QC exclusion rule.",
                }
            )
    result = pd.DataFrame(rows)
    if not result.empty:
        result["delta_from_primary_all"] = result.apply(
            lambda row: row["mean_overall_balanced_score"]
            - baseline.get((str(row["approach"]), str(row["approach_label"])), np.nan),
            axis=1,
        )
    return result


def build_exploratory_heterogeneity(
    profile: pd.DataFrame,
    score_wide: pd.DataFrame,
    *,
    minimum_cell_n: int = 5,
) -> pd.DataFrame:
    """Return descriptive subgroup summaries with small-cell suppression."""

    if profile.empty or score_wide.empty or "respondent_id" not in profile or "respondent_id" not in score_wide:
        return pd.DataFrame()
    variables = [
        "experience",
        "programming_background",
        "sector",
        "organisation_size",
        "region",
    ]
    available = [column for column in variables if column in profile.columns]
    merged = score_wide.merge(profile[["respondent_id", *available]], on="respondent_id", how="left")
    rows = []
    for variable in available:
        for (approach, label, subgroup), group in merged.groupby(
            ["approach", "approach_label", variable], dropna=False
        ):
            values = pd.to_numeric(group["overall_balanced_score"], errors="coerce").dropna()
            n = int(values.shape[0])
            suppressed = n < minimum_cell_n
            rows.append(
                {
                    "subgroup_variable": variable,
                    "subgroup": subgroup,
                    "approach": approach,
                    "approach_label": label,
                    "n_with_score": n,
                    "mean_overall_balanced_score": np.nan if suppressed else values.mean(),
                    "median_overall_balanced_score": np.nan if suppressed else values.median(),
                    "small_cell_suppressed": suppressed,
                    "minimum_cell_n": minimum_cell_n,
                    "analysis_status": "exploratory_descriptive_not_pre_specified",
                }
            )
    return pd.DataFrame(rows)


def _summary_from_hybrid_usage(
    hybrid_usage: pd.DataFrame,
    value_col: str,
    *,
    multilabel: bool = False,
    allowed_values: Sequence[str] = (),
) -> pd.DataFrame:
    if hybrid_usage.empty or value_col not in hybrid_usage.columns:
        return pd.DataFrame()
    rows: list[dict[str, Any]] = []
    for combination, group in hybrid_usage.groupby("combination", dropna=False):
        frequency = group["frequency"].map(normalise)
        eligible = frequency.ne("") & frequency.ne("Not used or not observed")
        selected = group.loc[eligible]
        values = selected[value_col].map(normalise)
        status = _answer_status(selected[value_col])
        n_eligible = int(eligible.sum())
        n_answered = int(status["answered"].sum())
        if multilabel:
            counts = {option: 0 for option in allowed_values}
            unknown: dict[str, int] = {}
            for value in selected.loc[status["answered"], value_col]:
                for option in [part.strip() for part in normalise(value).split("|") if part.strip()]:
                    if option in counts:
                        counts[option] += 1
                    else:
                        unknown[option] = unknown.get(option, 0) + 1
            categories = [*counts.items(), *sorted(unknown.items())]
        else:
            ordered = list(dict.fromkeys([*allowed_values, *values[values.ne("")].tolist()]))
            categories = [(category, int(values.eq(category).sum())) for category in ordered]
        for category, count in categories:
            rows.append(
                {
                    "combination": combination,
                    "category": category,
                    "n": int(count),
                    "n_eligible": n_eligible,
                    "n_answered": n_answered,
                    "n_missing": n_eligible - n_answered,
                    "n_substantive": int(status["substantive"].sum()),
                    "n_uncertain": int(status["uncertain"].sum()),
                    "share_of_eligible": safe_share(count, n_eligible),
                    "share_of_answering": safe_share(count, n_answered),
                    "percentage_denominator": "n_answered for share_of_answering; n_eligible for share_of_eligible",
                }
            )
    return pd.DataFrame(rows)


def build_hybrid_frequency_summary(hybrid_usage: pd.DataFrame) -> pd.DataFrame:
    return _summary_from_hybrid_usage(
        hybrid_usage,
        "frequency",
        allowed_values=(
            "Daily",
            "Weekly",
            "Monthly",
            "A few times per year",
            "Only once or twice",
            "Observation only",
        ),
    )


def build_hybrid_duration_summary(hybrid_usage: pd.DataFrame) -> pd.DataFrame:
    return _summary_from_hybrid_usage(
        hybrid_usage,
        "duration",
        allowed_values=(
            "Less than 3 months",
            "3 to 11 months",
            "1 to 2 years",
            "3 to 5 years",
            "More than 5 years",
            "Unable to determine",
        ),
    )


def build_hybrid_motivation_summary(hybrid_usage: pd.DataFrame) -> pd.DataFrame:
    return _summary_from_hybrid_usage(
        hybrid_usage,
        "motivations",
        multilabel=True,
        allowed_values=base.HYBRID_MOTIVATIONS,
    )
