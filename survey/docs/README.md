# Documentation

This directory contains only the information needed to understand, execute,
inspect, and reuse the survey package.

- `ARCHITECTURE.md` describes the source layout, configuration, execution flow,
  outputs, and privacy boundaries.
- `workflow.md` describes the instrument, QC, scoring, analyses, sensitivity
  checks, and release rules.
- `questionnaire_inventory.csv` is the reader-facing inventory generated from
  the authoritative Apps Script definition. It records each item’s analytical
  scope and public-reporting status.
- `figure_style_guide.md` documents the scientific figure conventions.
- `article_supplementary_crosswalk.md` links article references to the survey
  tables and figures provided as supplementary material.

Installation and execution instructions are in the package-level
[`README.md`](../README.md).

Regenerate the questionnaire inventory with:

```bash
python scripts/generate_questionnaire_inventory.py
```

Release validation compares the checked-in CSV with a fresh build and fails if
the questionnaire definition and inventory diverge.
