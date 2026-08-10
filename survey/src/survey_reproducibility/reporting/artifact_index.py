"""Generate human- and machine-readable indexes from the output registry."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from ..output_registry import load_output_registry


def markdown_cell(value: object) -> str:
    """Escape cell content that would otherwise split a Markdown table."""

    return str(value).replace("|", r"\|").replace("\n", " ")


def write_output_registry_index(output_dir: Path) -> tuple[Path, Path]:
    registry = load_output_registry()
    output_dir = Path(output_dir)
    rows: list[dict[str, object]] = []
    for name, spec in registry.artifacts.items():
        expected_files = [
            output_dir / destination / f"{name}.csv"
            for destination in spec.destinations
            if destination == "tables"
        ]
        if "article_workbook" in spec.destinations:
            expected_files.append(output_dir / "article_results.xlsx")
        rows.append({
            "artifact": name,
            "kind": spec.kind,
            "public_status": spec.public_status,
            "sources": "",
            "destinations_or_formats": " | ".join(spec.destinations),
            "required": spec.required,
            "present": all(path.is_file() for path in expected_files),
            "files": " | ".join(path.relative_to(output_dir).as_posix() for path in expected_files),
        })
    for slug, spec in registry.figures.items():
        expected_files = [output_dir / "figures" / f"{slug}.{extension}" for extension in spec.formats]
        rows.append({
            "artifact": slug,
            "kind": "figure",
            "public_status": "public_aggregate",
            "sources": " | ".join(spec.source_tables),
            "destinations_or_formats": " | ".join(spec.formats),
            "required": spec.required,
            "present": all(path.is_file() for path in expected_files),
            "files": " | ".join(path.relative_to(output_dir).as_posix() for path in expected_files),
        })
    table = pd.DataFrame(rows)
    missing = table.loc[table["required"].astype(bool) & ~table["present"].astype(bool)]
    if not missing.empty:
        raise RuntimeError(
            "Required registered artifacts are missing: "
            + ", ".join(missing["artifact"].astype(str))
        )
    reports = output_dir / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    csv_path = reports / "output_registry.csv"
    markdown_path = reports / "output_registry.md"
    table.to_csv(csv_path, index=False, encoding="utf-8-sig", lineterminator="\n")
    lines = [
        "# Output registry",
        "",
        "Generated from the artifact, figure, and privacy specifications.",
        "",
        "| Artifact | Kind | Status | Sources | Destinations/formats | Present |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        lines.append(
            f"| {markdown_cell(row['artifact'])} | {markdown_cell(row['kind'])} | "
            f"{markdown_cell(row['public_status'])} | {markdown_cell(row['sources'])} | "
            f"{markdown_cell(row['destinations_or_formats'])} | {markdown_cell(row['present'])} |"
        )
    with markdown_path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    return csv_path, markdown_path


__all__ = ["write_output_registry_index"]
