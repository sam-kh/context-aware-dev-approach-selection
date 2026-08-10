"""Central project-path and runtime configuration.

The project root can be overridden with the ``SURVEY_PROJECT_ROOT`` environment
variable. This avoids assumptions about the current working directory and makes
all command-line entry points relocatable.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .config import load_config


PROJECT_ROOT_ENV = "SURVEY_PROJECT_ROOT"

# Shared analytical and disclosure defaults. Command-line entry points import
# these constants so that one configuration change applies to every stage.
_QC_CONFIG = load_config("qc_rules")
_SCORING_CONFIG = load_config("scoring")
_REPORTING_CONFIG = load_config("reporting")
DEFAULT_MIN_QC_MATCH_RATE = float(_QC_CONFIG["minimum_match_rate"])
DEFAULT_Q90_MIN_WEIGHT_N = int(_SCORING_CONFIG["q90"]["minimum_weight_n"])
DEFAULT_Q90_MIN_SCORE_COVERAGE = float(_SCORING_CONFIG["q90"]["minimum_score_coverage"])
DEFAULT_SMALL_CELL_THRESHOLD = int(_REPORTING_CONFIG["small_cell_threshold"])


def validate_runtime_defaults(
    *,
    min_qc_match_rate: float,
    q90_min_weight_n: int,
    q90_min_score_coverage: float,
    small_cell_threshold: int,
) -> None:
    """Validate shared command-line parameters before analytical work starts."""

    if not 0 <= float(min_qc_match_rate) <= 1:
        raise ValueError("min_qc_match_rate must be between 0 and 1")
    if int(q90_min_weight_n) < 1:
        raise ValueError("q90_min_weight_n must be at least 1")
    if not 0 <= float(q90_min_score_coverage) <= 1:
        raise ValueError("q90_min_score_coverage must be between 0 and 1")
    if int(small_cell_threshold) < 1:
        raise ValueError("small_cell_threshold must be at least 1")


def get_project_root() -> Path:
    """Return the reproducibility-project root as an absolute path."""

    configured = os.environ.get(PROJECT_ROOT_ENV)
    if configured:
        return Path(configured).expanduser().resolve()
    return Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class ProjectPaths:
    """Canonical directories used by all pipeline stages."""

    root: Path
    data: Path
    instrument: Path
    results: Path
    tables: Path
    figures: Path
    reports: Path
    private: Path
    logs: Path

    @classmethod
    def from_root(cls, root: Path | None = None) -> "ProjectPaths":
        project_root = (root or get_project_root()).resolve()
        results = project_root / "survey-results"
        return cls(
            root=project_root,
            data=project_root / "data",
            instrument=project_root / "instrument",
            results=results,
            tables=results / "tables",
            figures=results / "figures",
            reports=results / "reports",
            private=results / "private",
            logs=results / "logs",
        )

    def ensure_output_directories(self) -> None:
        """Create output directories without touching input data."""

        for directory in (self.results, self.tables, self.figures, self.reports, self.private, self.logs):
            directory.mkdir(parents=True, exist_ok=True)


PATHS = ProjectPaths.from_root()
