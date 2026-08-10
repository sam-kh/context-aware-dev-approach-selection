"""Attention-item definitions and aggregate audit."""

from __future__ import annotations

import re
from typing import Any, List, Mapping, Tuple

import pandas as pd

from ..common import normalise_text
from ..analysis.score_definitions import is_attention_criterion


EXPECTED_ATTENTION_VALUES: tuple[tuple[str, str, str], ...] = (
    ("Q18", "Good", "A1 technical"),
    ("Q35", "Acceptable", "A2 organisational"),
    ("Q59", "Unable to assess", "A3 agreement"),
    ("Q71", "Poor", "A4 organisational"),
    ("Q90", "Moderately important", "selection criteria"),
    ("Q95", "Agree", "final agreement"),
    ("Q99", "Confident", "confidence"),
)


def _bracket_label(header: Any) -> str:
    match = re.search(r"\[(.*)\]\s*$", normalise_text(header))
    return match.group(1) if match else ""


def make_attention_audit(
    responses: pd.DataFrame, qcols: Mapping[str, List[str]]
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for qid, expected_value, label in EXPECTED_ATTENTION_VALUES:
        check_cols = [
            column
            for column in qcols.get(qid, [])
            if "attention check" in _bracket_label(column).lower()
        ]
        if not check_cols:
            continue
        column = check_cols[0]
        displayed = responses[column].map(normalise_text).ne("")
        failed = displayed & responses[column].map(normalise_text).ne(expected_value)
        rows.append({
            "qid": qid,
            "label": label,
            "expected": expected_value,
            "displayed_rows": int(displayed.sum()),
            "failed_rows": int(failed.sum()),
            "failure_share_displayed": round(float(failed.sum() / displayed.sum()), 4)
            if displayed.sum()
            else 0,
            "wrong_values": " | ".join(
                f"{value}={count}"
                for value, count in responses.loc[failed, column]
                .map(normalise_text)
                .value_counts()
                .items()
            ),
        })
    return pd.DataFrame(rows)


__all__ = ["EXPECTED_ATTENTION_VALUES", "is_attention_criterion", "make_attention_audit"]
