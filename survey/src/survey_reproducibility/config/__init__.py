"""Dependency-free configuration loader.

The ``*.yaml`` files intentionally use the JSON-compatible subset of YAML so
the public package does not require a YAML parser at runtime.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any


CONFIG_DIR = Path(__file__).resolve().parent


@lru_cache(maxsize=None)
def load_config(name: str) -> dict[str, Any]:
    """Load and cache one configuration document."""

    path = CONFIG_DIR / f"{name}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Unknown survey configuration: {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Configuration root must be an object: {path}")
    return payload


def configuration_paths() -> dict[str, Path]:
    """Return the public configuration documents included in provenance."""

    return {path.stem: path for path in sorted(CONFIG_DIR.glob("*.yaml"))}
