"""Shared helpers for the survey reproducibility package."""

from __future__ import annotations

import math
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Sequence

import pandas as pd


DEFAULT_WORKBOOK_PATTERNS = (
    "responses.xlsx",
    "reponses.xlsx",
    "réponses.xlsx",
    "*.xlsx",
)


def configure_package_tempdir(package_root: Path | None = None) -> Path:
    """Select a temporary directory that supports create/delete operations.

    Some managed workspaces allow file creation without allowing deletion. The
    selected directory is therefore tested before it is exposed through the
    standard Python temporary-directory environment variables.
    """

    original_temp = Path(tempfile.gettempdir())
    root = Path(package_root) if package_root is not None else Path(__file__).resolve().parent
    candidates = [original_temp, root / ".tmp"]
    usable: list[tuple[int, Path]] = []
    min_free_bytes = 100 * 1024 * 1024
    for candidate in candidates:
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryFile(dir=candidate) as probe:
                probe.write(b"ok")
                probe.flush()
            free_bytes = shutil.disk_usage(candidate).free
            usable.append((free_bytes, candidate))
            if free_bytes >= min_free_bytes:
                break
        except OSError:
            continue
    selected = original_temp
    for free_bytes, candidate in usable:
        if free_bytes >= min_free_bytes:
            selected = candidate
            break
    if usable and all(free_bytes < min_free_bytes for free_bytes, _candidate in usable):
        selected = usable[0][1]
    for key in ("TMPDIR", "TEMP", "TMP"):
        os.environ[key] = str(selected)
    tempfile.tempdir = str(selected)
    return selected


def normalise_text(value: Any) -> str:
    """Return a stable stripped string representation for survey cells."""

    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return str(value).strip()


def normalise_identifier(value: Any) -> str:
    """Normalize respondent identifiers used for cross-sheet matching."""

    text = normalise_text(value)
    if not text:
        return ""
    if re.fullmatch(r"\d+\.0", text):
        text = text[:-2]
    return re.sub(r"\s+", "", text).lower()


def detect_identifier_convention(values: Sequence[Any]) -> str:
    """Detect one respondent-ID convention for an entire column.

    Detection is intentionally column-level. Interpreting numeric identifiers
    cell by cell is ambiguous because ``2`` can mean either response number 2
    or spreadsheet row 2 (the first response). The function accepts only
    unambiguous complete sequences and otherwise raises a precise error.

    Returns one of ``response_order``, ``spreadsheet_row``, or ``opaque``.
    """

    cleaned = [normalise_text(value) for value in values]
    cleaned = [text[:-2] if re.fullmatch(r"\d+\.0", text) else text for text in cleaned]
    cleaned = [text for text in cleaned if text]
    if not cleaned:
        return "opaque"

    compact = [re.sub(r"\s+", "", text).lower() for text in cleaned]
    prefixed = [re.fullmatch(r"r[_-]?(\d+)", text) for text in compact]
    if all(match is not None for match in prefixed):
        numbers = [int(match.group(1)) for match in prefixed if match is not None]
        if any(number <= 0 for number in numbers) or len(set(numbers)) != len(numbers):
            raise ValueError("Respondent IDs must be positive and unique.")
        return "response_order"

    if all(re.fullmatch(r"\d+", text) for text in compact):
        numbers = [int(text) for text in compact]
        if any(number <= 0 for number in numbers) or len(set(numbers)) != len(numbers):
            raise ValueError("Numeric respondent IDs must be positive and unique.")
        ordered = sorted(numbers)
        n = len(ordered)
        if ordered == list(range(1, n + 1)):
            return "response_order"
        if ordered == list(range(2, n + 2)):
            return "spreadsheet_row"
        raise ValueError(
            "Ambiguous numeric respondent-ID convention. Expected a complete "
            "1..N response-order sequence or 2..N+1 spreadsheet-row sequence."
        )

    if any(match is not None for match in prefixed) or any(re.fullmatch(r"\d+", text) for text in compact):
        raise ValueError("Mixed respondent-ID conventions are not supported.")
    if len(set(compact)) != len(compact):
        raise ValueError("Opaque respondent IDs must be unique.")
    return "opaque"


def response_index_from_identifier(value: Any, convention: str | None = None) -> int | None:
    """Return the 1-based response index represented by one respondent ID.

    ``convention`` should normally be detected once with
    :func:`detect_identifier_convention`. When it is omitted, prefixed and
    numeric IDs are interpreted as response-order identifiers;
    spreadsheet-row conversion is performed only when explicitly requested.
    This keeps response-order and spreadsheet-row conventions distinct.
    """

    text = normalise_text(value)
    if not text:
        return None
    if re.fullmatch(r"\d+\.0", text):
        text = text[:-2]
    compact = re.sub(r"\s+", "", text).lower()
    prefixed = re.fullmatch(r"r[_-]?(\d+)", compact)
    if prefixed:
        number = int(prefixed.group(1))
        return number if number > 0 else None
    if not re.fullmatch(r"\d+", compact):
        return None
    number = int(compact)
    if number <= 0:
        return None
    if convention == "spreadsheet_row":
        return number - 1 if number >= 2 else None
    if convention in {None, "auto", "response_order"}:
        return number
    if convention == "opaque":
        return None
    raise ValueError(f"Unsupported respondent-ID convention: {convention}")


def respondent_join_key(value: Any, convention: str | None = None) -> str:
    """Return a convention-aware respondent matching key for one value."""

    response_index = response_index_from_identifier(value, convention=convention)
    if response_index is not None:
        return f"response_index:{response_index}"
    identifier = normalise_identifier(value)
    return f"id:{identifier}" if identifier else ""


def respondent_join_key_series(values: Sequence[Any], convention: str | None = None) -> pd.Series:
    """Build collision-free join keys after detecting one column convention."""

    series = values if isinstance(values, pd.Series) else pd.Series(list(values))
    resolved = convention or detect_identifier_convention(series.tolist())
    keys = series.map(lambda value: respondent_join_key(value, convention=resolved))
    nonempty = keys[keys.ne("")]
    if nonempty.duplicated().any():
        duplicates = sorted(nonempty[nonempty.duplicated(keep=False)].unique().tolist())
        raise ValueError(f"Duplicate respondent join keys detected: {duplicates[:10]}")
    return keys


def safe_share(numerator: float, denominator: float) -> float:
    """Return numerator/denominator or NaN for empty denominators."""

    return float(numerator) / float(denominator) if denominator else math.nan


def clean_sheet_name(name: str) -> str:
    """Create an Excel-safe sheet name."""

    name = re.sub(r"[\\/*?:\[\]]", "_", str(name))
    return name[:31]


def find_default_workbook(
    data_dir: Path,
    *,
    exclude_names: Sequence[str] = (),
    patterns: Sequence[str] = DEFAULT_WORKBOOK_PATTERNS,
) -> Path:
    """Find the package-local survey response workbook."""

    directory = Path(data_dir)
    excluded = {str(name).casefold() for name in exclude_names}
    for pattern in patterns:
        matches = sorted(
            path
            for path in directory.glob(pattern)
            if path.is_file() and path.name.casefold() not in excluded
        )
        if not matches:
            continue
        # Exact preferred filenames retain the order declared in ``patterns``.
        if not any(char in pattern for char in "*?["):
            return matches[0]
        if len(matches) == 1:
            return matches[0]
        names = ", ".join(path.name for path in matches)
        raise RuntimeError(
            "Ambiguous survey workbook selection. Supply --responses explicitly; "
            f"candidates matching {pattern!r}: {names}"
        )
    raise FileNotFoundError("No survey response workbook found in the package data directory.")


def markdown_table(df: pd.DataFrame, columns: Sequence[str], max_rows: int = 20) -> str:
    """Render a compact Markdown table for generated reports."""

    if df.empty:
        return "_No rows._"
    table = df.loc[:, [col for col in columns if col in df.columns]].head(max_rows).copy()
    if table.empty:
        return "_No matching columns._"
    headers = list(table.columns)
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for _, row in table.iterrows():
        values = [
            normalise_text(row.get(col)).replace("\n", " ").replace("|", "\\|")
            for col in headers
        ]
        lines.append("| " + " | ".join(values) + " |")
    if len(df) > max_rows:
        lines.append(f"\n_Showing {max_rows} of {len(df)} rows._")
    return "\n".join(lines)
