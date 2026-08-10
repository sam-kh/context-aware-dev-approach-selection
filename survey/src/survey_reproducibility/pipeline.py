"""Single configurable orchestrator for the complete survey workflow."""

from __future__ import annotations

import argparse
import logging
from collections.abc import Sequence
from pathlib import Path

from .reporting import normalize as reporting_normalizer
from . import validation
from .analysis import pipeline as analysis_pipeline
from .reporting import article_pipeline
from .reporting import build_results
from .quality import audit as quality_audit
from .config import configuration_paths, load_config
from .ingestion.reader import find_default_responses
from .models import PipelineContext, PipelineRunResult
from .provenance import publication_safe_path, write_run_manifest
from .settings import (
    DEFAULT_MIN_QC_MATCH_RATE,
    DEFAULT_Q90_MIN_SCORE_COVERAGE,
    DEFAULT_Q90_MIN_WEIGHT_N,
    DEFAULT_SMALL_CELL_THRESHOLD,
    get_project_root,
    validate_runtime_defaults,
)
from .trace_logging import configure_file_logger, log_event, setup_file_logger
from .validation import alignment


PACKAGE_ROOT = get_project_root()
LOGGER = setup_file_logger("survey_reproducibility.pipeline", PACKAGE_ROOT, __file__)


def _append_option(argv: list[str], name: str, value: object | None) -> None:
    if value is not None:
        argv.extend([name, str(value)])


def _run_stage(name: str, runner, argv: list[str], result: PipelineRunResult) -> None:
    log_event(LOGGER, logging.INFO, "Pipeline stage started", stage=name)
    exit_code = int(runner(argv) or 0)
    if exit_code:
        log_event(LOGGER, logging.ERROR, "Pipeline stage failed", stage=name, exit_code=exit_code)
        raise RuntimeError(f"Pipeline stage {name!r} failed with exit code {exit_code}")
    result.record(name)
    log_event(LOGGER, logging.INFO, "Pipeline stage completed", stage=name)


def build_reproduce_parser() -> argparse.ArgumentParser:
    instrument = load_config("instrument")
    qc_rules = load_config("qc_rules")
    reporting = load_config("reporting")
    parser = argparse.ArgumentParser(
        prog="survey-pipeline reproduce-all",
        description=(
            "Run the canonical analysis, article reporting, QC audit, "
            "normalization, alignment, and release validation workflow."
        ),
    )
    parser.add_argument("--responses", default=None, help="Merged survey response workbook.")
    parser.add_argument("--qc", default=None, help="Optional separate QC workbook or CSV.")
    parser.add_argument("--responses-sheet", default=None)
    parser.add_argument("--qc-sheet", default=instrument["quality_control_sheet"])
    parser.add_argument("--valid-verdict-prefix", default=qc_rules["valid_verdict_prefix"])
    parser.add_argument(
        "--questionnaire",
        default=str(PACKAGE_ROOT / instrument["questionnaire_source"]),
    )
    parser.add_argument("--small-cell-threshold", type=int, default=DEFAULT_SMALL_CELL_THRESHOLD)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PACKAGE_ROOT / reporting["output_directory"],
    )
    parser.add_argument(
        "--normalization-dir",
        type=Path,
        default=PACKAGE_ROOT / reporting["normalization_directory"],
    )
    parser.add_argument("--data-dir", type=Path, default=PACKAGE_ROOT / "data")
    parser.add_argument("--expected-tables-dir", type=Path, default=None)
    parser.add_argument("--skip-validate", action="store_true")
    parser.add_argument("--skip-alignment", action="store_true")
    parser.add_argument("--skip-audit", action="store_true")
    parser.add_argument("--allow-no-qc", action="store_true")
    parser.add_argument("--min-qc-match-rate", type=float, default=DEFAULT_MIN_QC_MATCH_RATE)
    parser.add_argument("--allow-order-fallback", action="store_true")
    parser.add_argument("--allow-readiness-failures", action="store_true")
    parser.add_argument("--q90-min-weight-n", type=int, default=DEFAULT_Q90_MIN_WEIGHT_N)
    parser.add_argument(
        "--q90-min-score-coverage",
        type=float,
        default=DEFAULT_Q90_MIN_SCORE_COVERAGE,
    )
    return parser


def reproduce_all(argv: Sequence[str] | None = None) -> int:
    """Run every public stage through one explicit orchestration path."""

    args = build_reproduce_parser().parse_args(argv)
    validate_runtime_defaults(
        min_qc_match_rate=args.min_qc_match_rate,
        q90_min_weight_n=args.q90_min_weight_n,
        q90_min_score_coverage=args.q90_min_score_coverage,
        small_cell_threshold=args.small_cell_threshold,
    )
    responses_path = (
        Path(args.responses).resolve()
        if args.responses
        else find_default_responses().resolve()
    )
    context = PipelineContext(
        responses=responses_path,
        qc=Path(args.qc).resolve() if args.qc else None,
        questionnaire=Path(args.questionnaire).resolve(),
        output_dir=args.output_dir.resolve(),
        normalization_dir=args.normalization_dir.resolve(),
        data_dir=args.data_dir.resolve(),
        responses_sheet=args.responses_sheet,
        qc_sheet=args.qc_sheet,
        valid_verdict_prefix=args.valid_verdict_prefix,
        small_cell_threshold=args.small_cell_threshold,
        min_qc_match_rate=args.min_qc_match_rate,
        allow_no_qc=args.allow_no_qc,
        allow_order_fallback=args.allow_order_fallback,
        allow_readiness_failures=args.allow_readiness_failures,
        q90_min_weight_n=args.q90_min_weight_n,
        q90_min_score_coverage=args.q90_min_score_coverage,
        expected_tables_dir=args.expected_tables_dir.resolve() if args.expected_tables_dir else None,
        configuration_paths=configuration_paths(),
    )
    output_dir = context.output_dir
    normalization_dir = context.normalization_dir
    tables_dir = context.tables_dir
    report_dir = context.report_dir
    configure_file_logger(LOGGER, context.log_dir, __file__)
    result = PipelineRunResult(command="reproduce-all", output_dir=output_dir)

    common = [
        "--qc-sheet", str(args.qc_sheet),
        "--valid-verdict-prefix", str(args.valid_verdict_prefix),
        "--small-cell-threshold", str(args.small_cell_threshold),
        "--q90-min-weight-n", str(args.q90_min_weight_n),
        "--q90-min-score-coverage", str(args.q90_min_score_coverage),
    ]
    _append_option(common, "--responses", responses_path)
    _append_option(common, "--qc", args.qc)
    _append_option(common, "--responses-sheet", args.responses_sheet)
    _append_option(common, "--min-qc-match-rate", args.min_qc_match_rate)
    if args.allow_no_qc:
        common.append("--allow-no-qc")
    if args.allow_order_fallback:
        common.append("--allow-order-fallback")

    analysis_argv = [
        "--output", str(output_dir / "survey_analysis_results.xlsx"),
        *common,
    ]
    _run_stage("analysis", analysis_pipeline.main, analysis_argv, result)

    build_argv = [
        "--questionnaire", str(args.questionnaire),
        "--output-dir", str(output_dir),
        *common,
    ]
    if args.allow_readiness_failures:
        build_argv.append("--allow-readiness-failures")
    _run_stage("build", build_results.main, build_argv, result)

    if not args.skip_audit:
        audit_argv = [
            "--output-dir", str(output_dir / "quality_audit"),
            "--private-output-dir", str(context.quality_audit_dir),
        ]
        _append_option(audit_argv, "--workbook", responses_path)
        _run_stage("quality_audit", quality_audit.main, audit_argv, result)

    normalize_argv = [
        "--tables-dir", str(tables_dir),
        "--output-dir", str(normalization_dir),
        "--data-dir", str(args.data_dir.resolve()),
        "--log-dir", str(context.log_dir),
    ]
    _run_stage("normalize", reporting_normalizer.main, normalize_argv, result)

    if not args.skip_alignment:
        alignment_argv = [
            "--responses", str(responses_path),
            "--qc-sheet", str(args.qc_sheet),
            "--valid-verdict-prefix", str(args.valid_verdict_prefix),
            "--min-qc-match-rate", str(args.min_qc_match_rate),
            "--report", str(report_dir / "pipeline_alignment.json"),
        ]
        _append_option(alignment_argv, "--qc", args.qc)
        _append_option(alignment_argv, "--responses-sheet", args.responses_sheet)
        if args.allow_no_qc:
            alignment_argv.append("--allow-no-qc")
        if args.allow_order_fallback:
            alignment_argv.append("--allow-order-fallback")
        _run_stage("alignment", alignment.main, alignment_argv, result)

    if not args.skip_validate:
        validate_argv = [
            "--actual-tables-dir", str(tables_dir),
            "--release-root", str(output_dir),
            "--questionnaire", str(context.questionnaire),
            "--questionnaire-inventory", str(PACKAGE_ROOT / "docs" / "questionnaire_inventory.csv"),
            "--report", str(report_dir / "privacy_audit.csv"),
        ]
        _append_option(validate_argv, "--expected-tables-dir", args.expected_tables_dir)
        _run_stage("validate", validation.main, validate_argv, result)

    config_paths = configuration_paths()
    manifest_path = write_run_manifest(
        output_dir,
        project_root=PACKAGE_ROOT,
        command="reproduce-all",
        inputs={
            "responses": responses_path,
            "qc": Path(args.qc) if args.qc else None,
            "questionnaire": Path(args.questionnaire),
            **{f"config_{name}": path for name, path in config_paths.items()},
        },
        configuration={
            "configuration_files": {
                name: publication_safe_path(path, PACKAGE_ROOT)
                for name, path in config_paths.items()
            },
            "responses_sheet": args.responses_sheet,
            "qc_sheet": args.qc_sheet,
            "valid_verdict_prefix": args.valid_verdict_prefix,
            "small_cell_threshold": args.small_cell_threshold,
            "small_cell_suppression_active": args.small_cell_threshold > 1,
            "min_qc_match_rate": args.min_qc_match_rate,
            "q90_min_weight_n": args.q90_min_weight_n,
            "q90_min_score_coverage": args.q90_min_score_coverage,
            "stages_completed": result.stages_completed,
        },
        randomization={
            "bootstrap_iterations": article_pipeline.BOOTSTRAP_ITERATIONS,
            "bootstrap_seed": article_pipeline.BOOTSTRAP_SEED,
        },
    )
    result.artifacts["manifest"] = manifest_path
    log_event(
        LOGGER,
        logging.INFO,
        "Reproduce-all completed",
        stages=result.stages_completed,
        manifest=str(manifest_path),
    )
    return 0
