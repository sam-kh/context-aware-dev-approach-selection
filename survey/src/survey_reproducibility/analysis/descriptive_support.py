"""Shared, side-effect-free helpers for descriptive table construction."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

import numpy as np
import pandas as pd

from ..common import normalise_text
from ..config import load_config
from ..ingestion.schema import ColumnIndex
from ..quality.eligibility import detect_qc_flag_columns

INSTRUMENT = load_config("instrument")
OPTIONS = load_config("instrument_options")
APPROACH_LABELS = dict(INSTRUMENT["approach_labels"])
BASE_APPROACH_CONFIG = dict(INSTRUMENT["base_approaches"])
A4_CONFIG = dict(INSTRUMENT["hybrid_approach"])
FINAL_CONFIG = dict(INSTRUMENT["final_section"])
DIRECT_CONFIG = dict(INSTRUMENT["direct_comparison"])
PROJECT_CONTEXTS = list(OPTIONS["project_contexts"])
SDLC_PHASES = list(OPTIONS["sdlc_phases"])
MOTIVATIONS = list(OPTIONS["motivations"])
HYBRID_MOTIVATIONS = list(OPTIONS["hybrid_motivations"])
EXPERIENCE_STATE_MAP = dict(OPTIONS["experience_states"])
EXPERIENCE_RANK_MAP = {key: np.nan if value is None else value for key, value in OPTIONS["experience_rank"].items()}
PROGRAMMING_DEPTH_MAP = {key: np.nan if value is None else value for key, value in OPTIONS["programming_depth"].items()}
SENSITIVE_INFO_OPTIONS = list(OPTIONS["sensitive_information_options"])
VALIDATION_PRACTICE_OPTIONS = list(OPTIONS["validation_practice_options"])
REGULATED_SECTORS = set(OPTIONS["regulated_sectors"])
LARGE_ORG_LABELS = set(OPTIONS["large_organisation_labels"])
HYBRID_COMBINATIONS = list(OPTIONS["hybrid_combinations"])
IMPORTANCE_MAP = {key: np.nan if value is None else value for key, value in OPTIONS["importance_scores"].items()}
EFFECT_MAP = {key: np.nan if value is None else value for key, value in OPTIONS["effect_scores"].items()}


def scalar_series(df: pd.DataFrame, index: ColumnIndex, qid: str) -> pd.Series:
    column = index.scalar.get(qid)
    return df[column] if column is not None else pd.Series([np.nan] * len(df), index=df.index, dtype="object")


def grid_columns(index: ColumnIndex, qid: str) -> Dict[str, str]:
    return index.grid.get(qid, {})


def respondent_id_at(df: pd.DataFrame, index: Any) -> str:
    if "Respondent ID" in df.columns:
        return normalise_text(df.loc[index, "Respondent ID"])
    if "_respondent_id_norm" in df.columns:
        return normalise_text(df.loc[index, "_respondent_id_norm"])
    return str(index + 1)


def find_respondent_id_col(df: pd.DataFrame) -> Optional[str]:
    return "Respondent ID" if "Respondent ID" in df.columns else None


def parse_checkbox(value: Any, known_options: Optional[Sequence[str]] = None) -> List[str]:
    text = normalise_text(value)
    if not text:
        return []
    if isinstance(value, (list, tuple, set)):
        return [normalise_text(item) for item in value if normalise_text(item)]
    if known_options:
        found = {option for option in known_options if option and option.lower() in text.lower()}
        ordered = [option for option in known_options if option in found]
        if ordered:
            return ordered
    return [part.strip() for part in text.split(",") if part.strip()]


def join_unique(values: Iterable[Any], separator: str = " | ") -> str:
    output: List[str] = []
    for value in values:
        text = normalise_text(value)
        if text and text not in output:
            output.append(text)
    return separator.join(output)


def classify_role(value: Any) -> str:
    role = normalise_text(value).lower()
    if "student" in role: return "student"
    if "researcher" in role or "educator" in role: return "educator_researcher"
    if any(token in role for token in ["business analyst", "product", "citizen", "scrum", "project manager"]): return "business_or_citizen"
    if any(token in role for token in ["architect", "technical lead", "engineering manager", "it manager"]): return "architect_or_lead"
    if any(token in role for token in ["qa", "test", "devops", "platform", "cloud", "security"]): return "qa_devops_security"
    if any(token in role for token in ["data", "machine", "ai"]): return "data_ai_engineer"
    if "consultant" in role: return "consultant_governance_manager"
    if "developer" in role or "software engineer" in role: return "developer"
    return "other"


def is_personal_use_state(state: Any) -> bool:
    return state in {"used_recent", "used_past"}


def is_detailed_state(state: Any) -> bool:
    return state in {"used_recent", "used_past", "observed"}


def map_score(value: Any, mapping: Mapping[str, Any]) -> float:
    text = normalise_text(value)
    return mapping.get(text, np.nan) if text else np.nan


__all__ = [name for name in globals() if not name.startswith("_")]
