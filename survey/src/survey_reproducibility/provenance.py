"""Execution provenance manifest for reproducible survey analyses."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
import sys
from importlib import metadata
from pathlib import Path
from typing import Any, Mapping, Sequence


DEPENDENCIES = ("pandas", "numpy", "scipy", "openpyxl", "matplotlib")


def sha256_file(path: Path | str | None) -> str | None:
    """Return the SHA-256 digest of one file, or ``None`` when unavailable."""

    if path is None:
        return None
    resolved = Path(path)
    if not resolved.is_file():
        return None
    digest = hashlib.sha256()
    with resolved.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _run_git(root: Path, *args: str) -> str | None:
    """Run one read-only Git query without failing outside a repository."""

    try:
        result = subprocess.run(
            ["git", "-C", str(root), *args],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip()


def git_commit(root: Path) -> str | None:
    """Return the current Git commit without failing outside a repository."""

    return _run_git(root, "rev-parse", "HEAD") or None


def git_worktree_dirty(root: Path) -> bool | None:
    """Report whether tracked or untracked files differ from ``HEAD``."""

    status = _run_git(root, "status", "--porcelain", "--untracked-files=normal")
    return None if status is None else bool(status)


def publication_safe_path(value: Path | str | None, project_root: Path) -> str | None:
    """Return a portable path without exposing directories outside the package."""

    if value is None:
        return None
    resolved = Path(value).resolve()
    root = Path(project_root).resolve()
    try:
        return resolved.relative_to(root).as_posix()
    except ValueError:
        # External input locations may contain user names or sensitive folder
        # names. The content hash below preserves identity without disclosing
        # the host directory structure.
        return resolved.name


def dependency_versions(names: Sequence[str] = DEPENDENCIES) -> dict[str, str | None]:
    versions: dict[str, str | None] = {}
    for name in names:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def write_run_manifest(
    output_dir: Path,
    *,
    project_root: Path,
    command: str,
    inputs: Mapping[str, Path | str | None],
    configuration: Mapping[str, Any],
    randomization: Mapping[str, Any] | None = None,
) -> Path:
    """Write a stable JSON manifest describing inputs and runtime settings."""

    reports = Path(output_dir) / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    resolved_inputs = {
        name: {
            "path": publication_safe_path(value, project_root),
            "sha256": sha256_file(value),
        }
        for name, value in inputs.items()
    }
    payload = {
        "command": command,
        "project_root": ".",
        "git_commit": git_commit(Path(project_root)),
        "git_worktree_dirty": git_worktree_dirty(Path(project_root)),
        "python": {
            "version": sys.version,
            "implementation": platform.python_implementation(),
            "platform": platform.platform(),
        },
        "dependencies": dependency_versions(),
        "inputs": resolved_inputs,
        "configuration": dict(configuration),
        "randomization": dict(randomization or {}),
        "environment": {
            "SURVEY_PROJECT_ROOT": os.environ.get("SURVEY_PROJECT_ROOT"),
        },
    }
    path = reports / "run_manifest.json"
    with path.open("w", encoding="utf-8", newline="\n") as manifest_file:
        manifest_file.write(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, default=str)
            + "\n"
        )
    return path
