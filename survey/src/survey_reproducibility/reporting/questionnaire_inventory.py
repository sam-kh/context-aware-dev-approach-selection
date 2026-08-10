"""Generate and validate the reader-facing questionnaire inventory."""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from ..config import load_config

_COMMON_TITLES = {
    "COMMON_QUESTION.frequency": "Use or observation frequency",
    "COMMON_QUESTION.duration": "Use or observation duration",
    "COMMON_QUESTION.maturity": "Most advanced observed use",
    "COMMON_QUESTION.contexts": "Project contexts",
    "COMMON_QUESTION.phases": "Software lifecycle phases",
    "COMMON_QUESTION.motivations": "Motivations for use",
    "COMMON_QUESTION.technicalRating": "Technical evaluation ratings",
    "COMMON_QUESTION.organisationalRating": "Organizational and human evaluation ratings",
    "COMMON_QUESTION.governance": "Governance or supervision burden",
    "COMMON_QUESTION.validationFrequency": "Validation frequency",
    "COMMON_QUESTION.validationPractices": "Validation practices",
    "COMMON_QUESTION.futureIntention": "Future-use intention",
    "HYBRID_QUESTION.futureIntention": "Future-use intention for hybrid development",
}


INVENTORY_COLUMNS = (
    "question_id",
    "section_id",
    "section_title",
    "question_type",
    "title",
    "n_options",
    "n_rows",
    "n_columns",
    "analytical_scope",
    "public_reporting_status",
)


def _question_number(qid: str) -> int:
    return int(str(qid).removeprefix("Q"))


def _brace_block(text: str, start: int) -> str:
    depth = 0
    in_string = False
    escaped = False
    for index, char in enumerate(text[start:], start):
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char in {'"', "'"}:
                in_string = False
            continue
        if char in {'"', "'"}:
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
    raise ValueError("Unbalanced questionnaire object")


def _string_items(expression: str) -> list[str]:
    return [
        bytes(value, "utf-8").decode("unicode_escape").replace("\\'", "'")
        for value in re.findall(r'["\']((?:\\.|[^"\'])*)["\']', expression)
    ]


def _constant_arrays(text: str) -> dict[str, list[str]]:
    arrays: dict[str, list[str]] = {}
    for match in re.finditer(r"const\s+([A-Z][A-Z0-9_]*)\s*=\s*\[(.*?)\];", text, re.S):
        arrays[match.group(1)] = _string_items(match.group(2))
    return arrays


def _field_expression(block: str, key: str) -> str:
    match = re.search(
        rf'"{re.escape(key)}"\s*:\s*(.+?)(?:,\n\s*"(?:options|rows|columns|required|help|validation)"|\n\s*}})',
        block,
        re.S,
    )
    return re.sub(r"\s+", " ", match.group(1).strip()) if match else ""


def _list_length(expression: str, arrays: dict[str, list[str]]) -> int:
    if not expression:
        return 0
    if expression.startswith("["):
        return len(_string_items(expression))
    attention = re.match(r"withAttentionCheck_\(\s*([A-Z][A-Z0-9_]*)", expression)
    if attention:
        return len(arrays.get(attention.group(1), [])) + 1
    sliced = re.match(r"([A-Z][A-Z0-9_]*)\.slice\(\s*0\s*,\s*(\d+)", expression)
    if sliced:
        return min(len(arrays.get(sliced.group(1), [])), int(sliced.group(2)))
    identifier = re.match(r"([A-Z][A-Z0-9_]*)", expression)
    return len(arrays.get(identifier.group(1), [])) if identifier else 0


def _clean_title(expression: str) -> str:
    if expression in _COMMON_TITLES:
        return _COMMON_TITLES[expression]
    title = expression
    for code, label in {
        "A1": "A1 Traditional",
        "A2": "A2 LCNC",
        "A3": "A3 GenAI-assisted",
        "A4": "A4 Hybrid",
    }.items():
        title = title.replace(f'" + APPROACH.{code} + "', label)
    if title.startswith('"') and title.endswith('"'):
        title = title[1:-1]
    return title.replace(r'\"', '"')


def build_questionnaire_inventory(questionnaire_path: Path) -> pd.DataFrame:
    """Return the deterministic inventory derived from the Apps Script source."""

    instrument = load_config("instrument")
    analytical_range = instrument["analytical_question_range"]
    first = _question_number(analytical_range["first"])
    last = _question_number(analytical_range["last"])
    text = Path(questionnaire_path).read_text(encoding="utf-8")
    arrays = _constant_arrays(text)
    section_matches = list(
        re.finditer(r'\{\s*"key"\s*:\s*"(S\d+)"\s*,\s*"title"\s*:\s*"([^"]+)"', text)
    )
    rows: list[dict[str, object]] = []
    for id_match in re.finditer(r'"id"\s*:\s*"(Q\d+)"', text):
        qid = id_match.group(1)
        number = _question_number(qid)
        block = _brace_block(text, text.rfind("{", 0, id_match.start()))
        qtype_match = re.search(r'"type"\s*:\s*"([^"]+)"', block)
        section_id = ""
        section_title = ""
        for index, section in enumerate(section_matches):
            section_end = section_matches[index + 1].start() if index + 1 < len(section_matches) else len(text)
            if section.start() <= id_match.start() < section_end:
                section_id, section_title = section.group(1), section.group(2)
                break
        included = first <= number <= last
        if included:
            analytical_scope = f"included_{analytical_range['first'].lower()}_{analytical_range['last'].lower()}"
            reporting_status = "aggregate_reporting_only"
        elif qtype_match and qtype_match.group(1) == "paragraph":
            analytical_scope = "excluded_from_analysis"
            reporting_status = "not_exported_open_text"
        else:
            analytical_scope = "excluded_from_analysis"
            reporting_status = "not_exported_consent_metadata"
        rows.append(
            {
                "question_id": qid,
                "section_id": section_id,
                "section_title": section_title,
                "question_type": qtype_match.group(1) if qtype_match else "",
                "title": _clean_title(_field_expression(block, "title")),
                "n_options": _list_length(_field_expression(block, "options"), arrays),
                "n_rows": _list_length(_field_expression(block, "rows"), arrays),
                "n_columns": _list_length(_field_expression(block, "columns"), arrays),
                "analytical_scope": analytical_scope,
                "public_reporting_status": reporting_status,
            }
        )
    return pd.DataFrame(rows, columns=INVENTORY_COLUMNS)


def write_questionnaire_inventory(questionnaire_path: Path, inventory_path: Path) -> Path:
    """Regenerate the checked-in reader-facing CSV from its source."""

    inventory_path = Path(inventory_path)
    inventory_path.parent.mkdir(parents=True, exist_ok=True)
    build_questionnaire_inventory(questionnaire_path).to_csv(
        inventory_path,
        index=False,
        encoding="utf-8-sig",
        lineterminator="\n",
    )
    return inventory_path


def questionnaire_inventory_matches(questionnaire_path: Path, inventory_path: Path) -> tuple[bool, str]:
    """Compare the checked-in inventory with a fresh deterministic build."""

    inventory_path = Path(inventory_path)
    if not inventory_path.is_file():
        return False, f"Missing inventory: {inventory_path}"
    expected = build_questionnaire_inventory(questionnaire_path)
    actual = pd.read_csv(inventory_path, encoding="utf-8-sig", keep_default_na=False)
    if list(actual.columns) != list(INVENTORY_COLUMNS):
        return False, "Inventory columns differ from the documented schema."
    expected = expected.fillna("").astype(str)
    actual = actual.fillna("").astype(str)
    if expected.shape != actual.shape:
        return False, f"Inventory shape differs: expected {expected.shape}, found {actual.shape}."
    differences = expected.ne(actual)
    if differences.any().any():
        row_indices = differences.any(axis=1)
        qids = expected.loc[row_indices, "question_id"].head(10).tolist()
        return False, "Inventory differs for: " + ", ".join(qids)
    return True, f"Inventory matches {len(expected)} questionnaire items."


__all__ = [
    "INVENTORY_COLUMNS",
    "build_questionnaire_inventory",
    "questionnaire_inventory_matches",
    "write_questionnaire_inventory",
]
