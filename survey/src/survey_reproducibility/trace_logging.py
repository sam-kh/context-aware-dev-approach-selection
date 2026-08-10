"""Trace logging helpers for the survey reproducibility package."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any


LOG_FORMAT = "%(asctime)s [level : %(trace_level)s] : [%(filename)s] [%(funcName)s] %(message)s [extras=%(trace_extras_json)s]"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

_ACTIVE_RUN_ID: str | None = None
_ACTIVE_RUN_COMMAND: str | None = None
_ACTIVE_RUN_LOG_PATH: Path | None = None


class TraceFormatter(logging.Formatter):
    """Formatter that serializes structured extras as stable JSON."""

    def format(self, record: logging.LogRecord) -> str:
        extras = getattr(record, "trace_extras", {})
        if extras is None:
            extras = {}
        if isinstance(extras, str):
            extras_json = extras
        else:
            extras_json = json.dumps(extras, ensure_ascii=False, sort_keys=True, default=str)
        record.trace_extras_json = extras_json
        record.trace_level = record.levelname.lower()
        return super().format(record)


def setup_file_logger(
    name: str,
    package_root: Path,
    script_path: str | Path,
    *,
    level: int = logging.INFO,
) -> logging.Logger:
    """Return a package logger without binding it to a file yet.

    The final log location is known only after the command resolves its output
    directory. Entry points call :func:`configure_file_logger` at runtime so all
    modules participating in one command can share the same execution log.
    """

    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.propagate = False
    if not logger.handlers:
        logger.addHandler(logging.NullHandler())
    return logger


def begin_execution_log(command: str | None = None) -> str:
    """Start a shared logging context for one CLI execution."""

    global _ACTIVE_RUN_ID, _ACTIVE_RUN_COMMAND, _ACTIVE_RUN_LOG_PATH
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_command = "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in (command or "run"))
    _ACTIVE_RUN_ID = f"{timestamp}_{safe_command}"
    _ACTIVE_RUN_COMMAND = command or "run"
    _ACTIVE_RUN_LOG_PATH = None
    return _ACTIVE_RUN_ID


def end_execution_log() -> None:
    """Clear the shared logging context after one CLI execution."""

    global _ACTIVE_RUN_ID, _ACTIVE_RUN_COMMAND, _ACTIVE_RUN_LOG_PATH
    _ACTIVE_RUN_ID = None
    _ACTIVE_RUN_COMMAND = None
    _ACTIVE_RUN_LOG_PATH = None


def active_execution_log_path() -> Path | None:
    """Return the current shared execution log path, if already resolved."""

    return _ACTIVE_RUN_LOG_PATH


def configure_file_logger(
    logger: logging.Logger,
    log_dir: Path,
    script_path: str | Path,
    *,
    level: int = logging.INFO,
    mode: str = "w",
) -> logging.Logger:
    """Attach one active file handler to a logger.

    Scripts can be imported before their final output directory is known. This
    helper lets each entry point rebind its logger at runtime so logs are
    written next to the artefacts produced by that run.
    """

    global _ACTIVE_RUN_LOG_PATH

    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    if _ACTIVE_RUN_ID:
        if _ACTIVE_RUN_LOG_PATH is None:
            _ACTIVE_RUN_LOG_PATH = log_dir / f"run_{_ACTIVE_RUN_ID}.log"
            _ACTIVE_RUN_LOG_PATH.write_text("", encoding="utf-8")
        log_path = _ACTIVE_RUN_LOG_PATH
        file_mode = "a"
    else:
        log_path = log_dir / f"{Path(script_path).stem}.log"
        file_mode = mode

    logger.setLevel(level)
    logger.propagate = False

    for handler in list(logger.handlers):
        if isinstance(handler, (logging.FileHandler, logging.NullHandler)):
            logger.removeHandler(handler)
            handler.close()

    handler = logging.FileHandler(log_path, mode=file_mode, encoding="utf-8")
    handler.setLevel(level)
    handler.setFormatter(TraceFormatter(LOG_FORMAT, datefmt=DATE_FORMAT))
    logger.addHandler(handler)

    logger.log_path = log_path  # type: ignore[attr-defined]
    return logger


def log_event(logger: logging.Logger, level: int | str, message: str, **extras: Any) -> None:
    """Log one structured event using the package trace format."""

    if isinstance(level, str):
        level = getattr(logging, level.upper())
    logger.log(level, message, extra={"trace_extras": extras}, stacklevel=2)


def log_exception(logger: logging.Logger, message: str, **extras: Any) -> None:
    """Log an exception with traceback and structured extras."""

    logger.error(message, exc_info=True, extra={"trace_extras": extras}, stacklevel=2)
