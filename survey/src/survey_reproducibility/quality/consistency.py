"""Routing and response-matrix consistency diagnostics."""

from __future__ import annotations

import re
from typing import Any, List, Mapping, Optional, Sequence

import pandas as pd

from ..common import normalise_text


EXPERIENCE_DETAIL_STATES = {
    "I have personally used it during the last 12 months",
    "I have personally used it, but not during the last 12 months",
    "I have closely observed its use in my team or organisation",
}
UNCERTAIN_VALUES = {
    "Unable to assess", "Unable to determine", "Unable to identify a reference",
    "I do not know", "Cannot assess", "Cannot compare", "Context-dependent",
}
ROUTING_SECTIONS = [
    {"section": "A1 Traditional", "gateway": "Q10", "detail_start": "Q11", "detail_end": "Q23", "fallback_start": "Q24", "fallback_end": "Q25", "detail_values": EXPERIENCE_DETAIL_STATES},
    {"section": "A2 LCNC", "gateway": "Q26", "detail_start": "Q27", "detail_end": "Q41", "fallback_start": "Q42", "fallback_end": "Q43", "detail_values": EXPERIENCE_DETAIL_STATES},
    {"section": "A3 GenAI-assisted", "gateway": "Q44", "detail_start": "Q45", "detail_end": "Q59", "fallback_start": "Q60", "fallback_end": "Q61", "detail_values": EXPERIENCE_DETAIL_STATES},
    {"section": "A4 Hybrid", "gateway": "Q62", "detail_start": "Q63", "detail_end": "Q81", "fallback_start": "Q82", "fallback_end": "Q84", "detail_values": EXPERIENCE_DETAIL_STATES},
    {"section": "Direct comparison", "gateway": "Q85", "detail_start": "Q86", "detail_end": "Q91", "fallback_start": None, "fallback_end": None, "detail_values": {"Yes"}},
]


def qid_number(qid: str) -> int:
    match = re.match(r"Q(\d+)", qid)
    if not match:
        raise ValueError(f"Invalid qid: {qid}")
    return int(match.group(1))


def bracket_label(header: Any) -> str:
    match = re.search(r"\[(.*)\]\s*$", normalise_text(header))
    return match.group(1) if match else ""


def cols_for_qid_range(qcols: Mapping[str, List[str]], start: Optional[str], end: Optional[str]) -> List[str]:
    if start is None or end is None:
        return []
    low, high = qid_number(start), qid_number(end)
    return [column for qid in sorted(qcols, key=lambda value: (qid_number(value), value)) if low <= qid_number(qid) <= high for column in qcols[qid]]


def analyze_routing(responses: pd.DataFrame, qcols: Mapping[str, List[str]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for spec in ROUTING_SECTIONS:
        gateway_cols = qcols.get(str(spec["gateway"]), [])
        gateway_col = gateway_cols[0] if gateway_cols else None
        detail_cols = cols_for_qid_range(qcols, spec["detail_start"], spec["detail_end"])
        fallback_cols = cols_for_qid_range(qcols, spec["fallback_start"], spec["fallback_end"])
        counters = dict(expected_detail_rows=0, detail_answered_rows=0, fallback_answered_rows=0, missing_detail_section_rows=0, unexpected_detail_section_rows=0, missing_fallback_section_rows=0, unexpected_fallback_section_rows=0, not_reached_or_ineligible_rows=0, missing_cells_in_expected_detail=0)
        for _, row in responses.iterrows():
            gateway = normalise_text(row.get(gateway_col)) if gateway_col else ""
            expects_detail = gateway in set(spec["detail_values"])
            has_detail = any(normalise_text(row.get(column)) for column in detail_cols)
            has_fallback = any(normalise_text(row.get(column)) for column in fallback_cols)
            if not gateway and not has_detail and not has_fallback:
                counters["not_reached_or_ineligible_rows"] += 1
                continue
            if expects_detail:
                counters["expected_detail_rows"] += 1
                counters["missing_cells_in_expected_detail"] += sum(not normalise_text(row.get(column)) for column in detail_cols)
            counters["detail_answered_rows"] += int(has_detail)
            counters["fallback_answered_rows"] += int(has_fallback)
            counters["missing_detail_section_rows"] += int(expects_detail and not has_detail)
            counters["unexpected_detail_section_rows"] += int(not expects_detail and has_detail)
            if fallback_cols:
                counters["unexpected_fallback_section_rows"] += int(expects_detail and has_fallback)
                counters["missing_fallback_section_rows"] += int(not expects_detail and not has_fallback)
        rows.append({"section": spec["section"], "gateway_qid": spec["gateway"], **counters})
        if not fallback_cols:
            rows[-1]["missing_fallback_section_rows"] = ""
            rows[-1]["unexpected_fallback_section_rows"] = ""
    return pd.DataFrame(rows)


def make_matrix_homogeneity(responses: pd.DataFrame, qcols: Mapping[str, List[str]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for qid, cols in sorted(qcols.items(), key=lambda item: (qid_number(item[0]), item[0])):
        matrix_cols = [column for column in cols if bracket_label(column)]
        substantive = [column for column in matrix_cols if "attention check" not in bracket_label(column).lower()]
        if len(matrix_cols) < 3 or len(substantive) < 3:
            continue
        values: list[str] = []
        answered_rows = straight = near = high_uncertain = 0
        for _, row in responses.iterrows():
            row_values = [normalise_text(row.get(column)) for column in substantive if normalise_text(row.get(column))]
            if row_values:
                answered_rows += 1
                values.extend(row_values)
            if len(row_values) >= 6:
                counts = pd.Series(row_values).value_counts()
                ratio = float(counts.iloc[0] / len(row_values))
                straight += int(ratio == 1)
                near += int(0.90 <= ratio < 1)
                high_uncertain += int(sum(value in UNCERTAIN_VALUES for value in row_values) / len(row_values) >= 0.70)
        counts = pd.Series(values).value_counts() if values else pd.Series(dtype="int64")
        dominant_value = str(counts.index[0]) if not counts.empty else ""
        dominant_count = int(counts.iloc[0]) if not counts.empty else 0
        uncertain_cells = sum(value in UNCERTAIN_VALUES for value in values)
        rows.append({
            "qid": qid, "question": re.sub(r"\s*\[.*\]\s*$", "", normalise_text(matrix_cols[0])),
            "substantive_columns": len(substantive), "answered_rows": answered_rows,
            "answered_cells": len(values), "dominant_value": dominant_value,
            "dominant_share": round(dominant_count / len(values), 4) if values else 0,
            "uncertain_or_cannot_share": round(uncertain_cells / len(values), 4) if values else 0,
            "straightline_rows": straight, "near_straightline_rows": near,
            "high_uncertain_rows": high_uncertain,
        })
    return pd.DataFrame(rows).sort_values(["straightline_rows", "near_straightline_rows", "uncertain_or_cannot_share"], ascending=[False, False, False])


__all__ = ["ROUTING_SECTIONS", "analyze_routing", "make_matrix_homogeneity"]
