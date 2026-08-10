#!/usr/bin/env python3
"""Regenerate the reader-facing questionnaire inventory from its source."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from survey_reproducibility.reporting.questionnaire_inventory import (  # noqa: E402
    write_questionnaire_inventory,
)


if __name__ == "__main__":
    path = write_questionnaire_inventory(
        ROOT / "instrument" / "Code_Google_Form_Questionnaire.gs",
        ROOT / "docs" / "questionnaire_inventory.csv",
    )
    print(f"Questionnaire inventory written to: {path}")
