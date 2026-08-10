"""Typed, configuration-backed registry for every publication artifact."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Iterable, Mapping

import pandas as pd

from .config import load_config


@dataclass(frozen=True)
class ArtifactSpec:
    name: str
    kind: str
    public_status: str
    destinations: tuple[str, ...]
    required_columns: tuple[str, ...]
    required: bool


@dataclass(frozen=True)
class FigureArtifactSpec:
    slug: str
    source_tables: tuple[str, ...]
    formats: tuple[str, ...]
    required: bool


class OutputRegistry:
    """Validated source of truth for tables, figures, and release policies."""

    def __init__(
        self,
        artifacts: Mapping[str, ArtifactSpec],
        figures: Mapping[str, FigureArtifactSpec],
        restricted_policies: Mapping[str, Mapping[str, str]],
    ) -> None:
        self.artifacts = dict(artifacts)
        self.figures = dict(figures)
        self.restricted_policies = {
            str(name): dict(policy) for name, policy in restricted_policies.items()
        }
        self._validate_configuration()

    def _validate_configuration(self) -> None:
        missing_sources = {
            source
            for figure in self.figures.values()
            for source in figure.source_tables
            if source not in self.artifacts
        }
        if missing_sources:
            raise ValueError(f"Figure sources absent from artifact registry: {sorted(missing_sources)}")
        overlap = set(self.artifacts).intersection(self.restricted_policies)
        if overlap:
            raise ValueError(f"Artifacts cannot be both public and restricted: {sorted(overlap)}")

    def table(self, name: str) -> ArtifactSpec:
        try:
            return self.artifacts[name]
        except KeyError as exc:
            raise KeyError(f"Unregistered public table artifact: {name}") from exc

    def figure(self, slug: str) -> FigureArtifactSpec:
        try:
            return self.figures[slug]
        except KeyError as exc:
            raise KeyError(f"Unregistered figure artifact: {slug}") from exc

    def expected_public_tables(self, destination: str | None = None) -> set[str]:
        return {
            name
            for name, spec in self.artifacts.items()
            if spec.required and (destination is None or destination in spec.destinations)
        }

    def expected_figure_files(self) -> set[str]:
        return {
            f"{spec.slug}.{extension}"
            for spec in self.figures.values()
            if spec.required
            for extension in spec.formats
        }

    def assert_registered_tables(self, names: Iterable[str], *, allow_restricted: bool = True) -> None:
        produced = set(map(str, names))
        known = set(self.artifacts)
        if allow_restricted:
            known.update(self.restricted_policies)
        unknown = produced - known
        if unknown:
            raise ValueError(f"Produced tables absent from output registry: {sorted(unknown)}")

    def validate_table(self, name: str, table: pd.DataFrame) -> None:
        spec = self.table(name)
        missing = set(spec.required_columns) - set(map(str, table.columns))
        if missing:
            raise ValueError(f"Artifact {name} is missing required columns: {sorted(missing)}")


def _merged(defaults: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    payload = dict(defaults)
    payload.update(override)
    return payload


@lru_cache(maxsize=1)
def load_output_registry() -> OutputRegistry:
    artifact_config = load_config("artifacts")
    figure_config = load_config("figures")
    privacy_config = load_config("privacy")
    artifact_defaults = artifact_config.get("defaults", {})
    figure_defaults = figure_config.get("defaults", {})
    artifacts = {}
    for name, override in artifact_config["artifacts"].items():
        values = _merged(artifact_defaults, override or {})
        artifacts[name] = ArtifactSpec(
            name=name,
            kind=str(values["kind"]),
            public_status=str(values["public_status"]),
            destinations=tuple(values.get("destinations", ())),
            required_columns=tuple(values.get("required_columns", ())),
            required=bool(values.get("required", True)),
        )
    figures = {}
    for slug, override in figure_config["figures"].items():
        values = _merged(figure_defaults, override or {})
        figures[slug] = FigureArtifactSpec(
            slug=slug,
            source_tables=tuple(values.get("source_tables", ())),
            formats=tuple(values.get("formats", ())),
            required=bool(values.get("required", True)),
        )
    return OutputRegistry(
        artifacts,
        figures,
        privacy_config.get("restricted_tables", {}),
    )


__all__ = [
    "ArtifactSpec",
    "FigureArtifactSpec",
    "OutputRegistry",
    "load_output_registry",
]
