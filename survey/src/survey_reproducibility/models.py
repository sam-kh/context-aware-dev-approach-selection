"""Shared data contracts for the public survey workflow."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping


@dataclass(frozen=True)
class PipelineContext:
    """Resolved, immutable inputs shared by every workflow stage."""

    responses: Path
    qc: Path | None
    questionnaire: Path
    output_dir: Path
    normalization_dir: Path
    data_dir: Path
    responses_sheet: str | None = None
    qc_sheet: str = "Quality Control"
    valid_verdict_prefix: str = "Retain"
    small_cell_threshold: int = 1
    min_qc_match_rate: float = 0.99
    allow_no_qc: bool = False
    allow_order_fallback: bool = False
    allow_readiness_failures: bool = False
    q90_min_weight_n: int = 30
    q90_min_score_coverage: float = 0.75
    expected_tables_dir: Path | None = None
    configuration_paths: Mapping[str, Path] = field(default_factory=dict)

    @property
    def tables_dir(self) -> Path:
        return self.output_dir / "tables"

    @property
    def report_dir(self) -> Path:
        return self.output_dir / "reports"

    @property
    def private_dir(self) -> Path:
        return self.output_dir / "private"

    @property
    def quality_audit_dir(self) -> Path:
        return self.private_dir / "quality_audit"

    @property
    def log_dir(self) -> Path:
        return self.output_dir / "logs"


@dataclass
class PipelineRunResult:
    command: str
    output_dir: Path
    stages_completed: list[str] = field(default_factory=list)
    artifacts: dict[str, Path] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def record(self, stage: str, **artifacts: Path) -> None:
        self.stages_completed.append(stage)
        self.artifacts.update(artifacts)
