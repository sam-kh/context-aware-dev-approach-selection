"""Validate canonical score and repeated-measures alignment."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ..analysis import pipeline as general
from ..reporting import article_pipeline as article
from ..settings import DEFAULT_MIN_QC_MATCH_RATE, get_project_root


SCORE_COLUMNS = (
    "technical",
    "organisational",
    "governance_burden",
    "validation_score",
    "overall_balanced_score",
    "overall_weight_coverage",
)
STATISTIC_COLUMNS = (
    "statistic",
    "p_value",
    "effect_size",
    "p_value_fdr_bh_within_family",
    "parent_omnibus_p_value",
    "parent_omnibus_p_value_fdr_bh",
)


def _assert_numeric_equal(
    left: pd.DataFrame, right: pd.DataFrame, columns: tuple[str, ...]
) -> None:
    for column in columns:
        left_values = pd.to_numeric(left[column], errors="coerce")
        right_values = pd.to_numeric(right[column], errors="coerce")
        if not left_values.isna().equals(right_values.isna()):
            raise AssertionError(f"Null-value mismatch in {column}")
        if not np.allclose(left_values, right_values, equal_nan=True, rtol=0, atol=1e-12):
            raise AssertionError(f"Numeric mismatch in {column}")


def validate_alignment(args: argparse.Namespace) -> dict[str, int]:
    responses_path = Path(args.responses).resolve()
    qc_path = Path(args.qc).resolve() if args.qc else None
    raw = general.read_table(responses_path, args.responses_sheet)
    qc = general.read_optional_qc(qc_path, args.qc_sheet, responses_path)
    merged, _ = general.integrate_quality_control(
        raw,
        qc,
        args.valid_verdict_prefix,
        min_match_rate=args.min_qc_match_rate,
        allow_no_qc=args.allow_no_qc,
        allow_order_fallback=args.allow_order_fallback,
    )
    primary = merged.loc[merged["qc_included_primary"].fillna(False)].copy()
    index = general.build_column_index(primary)
    profile = general.build_profile_table(primary, index).assign(included_primary=True)
    exposure = general.build_exposure_table(primary, index)

    general_long, general_wide = general.build_score_tables(primary, index)
    article_long, article_wide, _ = article.build_primary_score_tables(primary, index)
    if general_long["criterion"].map(general.scoring.is_attention_criterion).any():
        raise AssertionError("Canonical analysis retained an attention-check score row")
    if article_long["criterion"].map(article.is_attention_criterion).any():
        raise AssertionError("Article reporting retained an attention-check score row")

    respondent_by_row = {
        int(primary.loc[row_index, "_row_id"]): article.respondent_id_at(primary, row_index)
        for row_index in primary.index
    }
    general_wide["respondent_id"] = general_wide["row_number"].map(respondent_by_row)
    keys = ["respondent_id", "approach"]
    score_comparison = general_wide[keys + list(SCORE_COLUMNS)].merge(
        article_wide[keys + list(SCORE_COLUMNS)],
        on=keys,
        how="outer",
        suffixes=("_canonical", "_article"),
        indicator=True,
    )
    if not score_comparison["_merge"].eq("both").all():
        raise AssertionError("Respondent-approach coverage differs between outputs")
    _assert_numeric_equal(
        score_comparison.rename(
            columns={f"{column}_canonical": column for column in SCORE_COLUMNS}
        ),
        score_comparison.rename(
            columns={f"{column}_article": column for column in SCORE_COLUMNS}
        ),
        SCORE_COLUMNS,
    )

    general_tests = general.apply_bh_fdr(
        general.run_statistical_tests(profile, exposure, general_wide)
    )
    article_tests = article.apply_fdr_by_family(
        article.run_repeated_measure_tests(article_wide)
    )
    identity = ["test", "target", "grouping", "n"]
    general_repeated = general_tests.loc[
        general_tests["test_family"].eq("repeated_measure_scores"),
        identity + list(STATISTIC_COLUMNS),
    ].sort_values(identity[:3]).reset_index(drop=True)
    article_repeated = article_tests.loc[
        article_tests["test_family"].eq("repeated_measure_scores"),
        identity + list(STATISTIC_COLUMNS),
    ].sort_values(identity[:3]).reset_index(drop=True)
    if not general_repeated[identity].fillna("").astype(str).equals(
        article_repeated[identity].fillna("").astype(str)
    ):
        raise AssertionError("Repeated-test identities or sample sizes differ")
    _assert_numeric_equal(general_repeated, article_repeated, STATISTIC_COLUMNS)

    return {
        "primary_respondents": int(len(primary)),
        "respondent_approach_scores": int(len(score_comparison)),
        "friedman_tests": int(general_repeated["test"].eq("friedman").sum()),
        "posthoc_tests": int(
            general_repeated["test"].eq("wilcoxon_signed_rank").sum()
        ),
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    root = get_project_root()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--responses", default=str(root / "data" / "responses.xlsx"))
    parser.add_argument("--qc", default=None)
    parser.add_argument("--responses-sheet", default=None)
    parser.add_argument("--qc-sheet", default="Quality Control")
    parser.add_argument("--valid-verdict-prefix", default="Retain")
    parser.add_argument("--min-qc-match-rate", type=float, default=DEFAULT_MIN_QC_MATCH_RATE)
    parser.add_argument("--allow-no-qc", action="store_true")
    parser.add_argument("--allow-order-fallback", action="store_true")
    parser.add_argument(
        "--report",
        type=Path,
        default=root / "survey-results" / "reports" / "pipeline_alignment.json",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    result = validate_alignment(args)
    payload = {
        "pipeline_alignment": "PASS",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        **result,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open("w", encoding="utf-8", newline="\n") as report_file:
        report_file.write(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        )
    print("pipeline_alignment=PASS")
    for key, value in result.items():
        print(f"{key}={value}")
    print(f"report={args.report}")
    return 0
