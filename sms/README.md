# Systematic Mapping Study Reproducibility Package

This directory reproduces the systematic mapping study (SMS) summaries and data-derived figures reported in the article **“Context-Aware Selection of Software Development Approaches: A Systematic Mapping Study and Practitioner Survey.”**

## Source of record

The consolidated source workbook is:

```text
data/SMS_screening_extraction_results.xlsx
```

It contains full-text screening records, eligibility decisions, structured extraction fields, quality-appraisal data, the normalization dictionary, and the `Normalized extracted data` reporting sheet. The production scripts read this workbook without modifying it.

## Reproduce the SMS outputs

Python 3.10 or later is required. From `sms/`:

```bash
python -m venv .venv
source .venv/bin/activate       # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts/build_sms_results.py
python scripts/validate_sms_results.py
```

`build_sms_results.py` validates the retained-study count, regenerates the registered CSV summaries and figures, and writes the output index. `validate_sms_results.py` independently checks the expected public output set, taxonomy and proportion invariants, retained-study count, and article crosswalk.

## Directory structure

```text
sms/
|-- data/
|   `-- SMS_screening_extraction_results.xlsx
|-- docs/
|   |-- README.md
|   |-- ARCHITECTURE.md
|   |-- workflow.md
|   `-- article_supplementary_crosswalk.md
|-- scripts/
|   |-- build_sms_results.py
|   |-- figure_components.py
|   |-- figure_style.py
|   `-- validate_sms_results.py
|-- sms-results/
|   |-- csv/
|   |-- figures/
|   `-- reports/
`-- requirements.txt
```

## Generated outputs

- `sms-results/csv/` contains 22 aggregate corpus and approach-level tables.
- `sms-results/figures/` contains 15 data-derived figures, each in PDF, SVG, and PNG formats.
- `sms-results/reports/sms_results_assets_index.md` records the retained-study count, source sheet, and generated assets.

The numbered figure filenames correspond to the article-facing CSV sequence. Matrices report A1–A4 and include H1–H4 where hybrid-subtype results are meaningful. Multi-label tables retain both counts and within-family shares.

## Interpretation boundary

Corpus frequencies describe the distribution of the retained literature. They are not estimates of adoption prevalence, effect magnitude, practical importance, or universal approach rankings. Benefits, limitations, risks, and evidence gaps refer to coded claims about the studied approach or workflow; weaknesses of an individual paper's evaluation design belong under evidence gaps.

Cross-source interpretation is maintained separately in [`../integration/`](../integration/). Survey-only analyses are maintained in [`../survey/`](../survey/).

Reader documentation is indexed in [`docs/README.md`](docs/README.md).
