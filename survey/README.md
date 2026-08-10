# Practitioner Survey Reproducibility Package

This directory contains the instrument, quality-control logic, analysis code, aggregate outputs, and validation material for the practitioner survey reported in **“Context-Aware Selection of Software Development Approaches: A Systematic Mapping Study and Practitioner Survey.”**

A single configurable pipeline connects ingestion, quality control, analysis, reporting, SMS–survey terminology normalization, privacy checks, and provenance reporting.

## Release boundary

The shareable package contains aggregate tables, figures, workbooks, audit reports, and the complete analysis code. The respondent-level source workbook is **not included** in the release package.

Public outputs exclude direct identifiers, e-mail addresses, timestamps, and respondent-level diagnostics. See [`data/README.md`](data/README.md).

## Full local reproduction

A complete rerun requires an authorized local copy of the response workbook at `data/responses_final.xlsx`.

Python 3.10 or later is required. From `survey/`:

```bash
python -m venv .venv
source .venv/bin/activate       # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e .
survey-pipeline reproduce-all --responses data/responses_final.xlsx
```

The production command executes:

```text
configuration
  -> ingestion and linkage
  -> quality control and primary-sample selection
  -> canonical analyses
  -> article tables, workbooks, and figures
  -> SMS–survey normalization
  -> alignment checks
  -> privacy and output-integrity validation
  -> provenance manifest
```

Diagnostic options such as `--skip-alignment`, `--skip-validate`, and `--skip-audit` should not be used for a release build.

## Validate the included aggregate release

The included public result tree can be checked without the respondent-level workbook:

```bash
python scripts/run_pipeline.py validate --actual-tables-dir survey-results/tables
```

The questionnaire inventory can be regenerated from the authoritative Apps Script definition with:

```bash
python scripts/generate_questionnaire_inventory.py
```

Release validation checks that the regenerated inventory matches `docs/questionnaire_inventory.csv`.

## Instrument and quality control

- `instrument/Code_Google_Form_Questionnaire.gs` is the executable survey definition.
- `instrument/QualityControl.gs` implements the questionnaire-side quality-control logic.
- `docs/questionnaire_inventory.csv` is the generated reader-facing inventory of Q01–Q99.
- `src/survey_reproducibility/config/` contains scoring, QC, terminology, privacy, artifact, and figure registries.

The primary dataset is defined by the `Primary inclusion` decision in the Quality Control sheet. Other eligible responses are retained only for predefined sensitivity analyses.

## Output structure

```text
survey-results/
|-- tables/          canonical aggregate CSV tables
|-- figures/         PDF, SVG, and PNG figures
|-- normalization/   SMS–survey mappings and normalized summaries
|-- quality_audit/   shareable aggregate QC summaries
|-- reports/         alignment, privacy, registry, and provenance reports
|-- private/         respondent-level audits; excluded from release
|-- article_results.xlsx
`-- survey_analysis_results.xlsx
```

The two workbooks and all figures consume the same canonical aggregate tables.

## Privacy and release controls

Respondent-level QC files are confined to `survey-results/private/`, which is excluded from release. The validator scans the shareable result tree for restricted identifiers or columns, unregistered artifacts, missing figure inputs, table-invariant violations, and questionnaire-inventory drift.

The configured small-cell threshold for the checked-in analytical release is documented in `src/survey_reproducibility/config/reporting.yaml`. Any stricter public-release suppression policy should be applied through the pipeline and then reconciled with the manuscript tables and figures rather than by editing outputs manually.

## Interpretation boundary

Survey results are descriptive and self-reported. The sample is non-probabilistic and the aggregate results do not imply statistical representativeness of the global software-engineering population. Cross-source interpretation is maintained separately in [`../integration/`](../integration/).

Reader-facing documentation is indexed in [`docs/README.md`](docs/README.md).
