"""Thin command-line interface for the configurable survey pipeline."""

from __future__ import annotations

import argparse
import logging
from collections.abc import Callable, Sequence

from . import validation
from .quality import audit as quality_audit
from .pipeline import PACKAGE_ROOT, reproduce_all
from .trace_logging import (
    active_execution_log_path,
    begin_execution_log,
    configure_file_logger,
    end_execution_log,
    log_event,
    log_exception,
    setup_file_logger,
)
from .validation import alignment


LOGGER = setup_file_logger("survey_reproducibility.cli", PACKAGE_ROOT, __file__)

# The public interface exposes one production workflow plus read-only audit
# commands. Stage implementations are internal and are not parallel entry
# points anymore.
COMMANDS: dict[str, Callable[[Sequence[str] | None], int | None]] = {
    "audit": quality_audit.main,
    "reproduce-all": reproduce_all,
    "validate": validation.main,
    "validate-alignment": alignment.main,
}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="survey-pipeline",
        description="Reproducible pipeline for the SMS-informed practitioner survey.",
    )
    parser.add_argument("command", choices=sorted(COMMANDS))
    parser.add_argument("args", nargs=argparse.REMAINDER)
    parsed = parser.parse_args(argv)
    run_id = begin_execution_log(parsed.command)
    try:
        exit_code = int(COMMANDS[parsed.command](parsed.args) or 0)
        log_path = active_execution_log_path()
        log_dir = log_path.parent if log_path else PACKAGE_ROOT / "survey-results" / "logs"
        configure_file_logger(LOGGER, log_dir, __file__)
        log_event(
            LOGGER,
            logging.INFO,
            "CLI command completed",
            command=parsed.command,
            exit_code=exit_code,
            run_id=run_id,
        )
        return exit_code
    except Exception as exc:
        log_path = active_execution_log_path()
        log_dir = log_path.parent if log_path else PACKAGE_ROOT / "survey-results" / "logs"
        configure_file_logger(LOGGER, log_dir, __file__)
        log_exception(
            LOGGER,
            "CLI command failed",
            command=parsed.command,
            run_id=run_id,
            error=repr(exc),
        )
        raise
    finally:
        end_execution_log()


if __name__ == "__main__":
    raise SystemExit(main())
