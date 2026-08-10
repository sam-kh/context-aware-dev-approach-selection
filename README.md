# Replication Package

## Context-Aware Selection of Software Development Approaches: A Systematic Mapping Study and Practitioner Survey

This repository is the replication and supplementary-material package for the manuscript **“Context-Aware Selection of Software Development Approaches: A Systematic Mapping Study and Practitioner Survey.”** It separates the evidence pipeline into three auditable components:

1. a **systematic mapping study (SMS)** package;
2. a **practitioner survey** package; and
3. a **literature–practice integration** package.

The package is designed so that literature-side results, survey-side aggregate results, and cross-source interpretations can be inspected independently. It also records the evidence inputs used to motivate the article's context-aware heuristic framework. The final framework itself is an article-level synthesis and should be read together with the integration records rather than treated as an automatically generated model.

## Package structure

```text
replication-package/
|-- README.md
|-- LICENSE
|-- LICENSE-DATA
|-- .gitignore
|-- sms/
|   |-- data/                 consolidated SMS workbook
|   |-- docs/                 SMS workflow and article crosswalk
|   |-- scripts/              analysis, figure, and validation code
|   `-- sms-results/          generated CSV tables, figures, and reports
|-- survey/
|   |-- data/                 local-only survey input boundary
|   |-- docs/                 workflow, architecture, inventory, crosswalk
|   |-- instrument/           questionnaire and quality-control Apps Script
|   |-- scripts/              command-line wrappers
|   |-- src/                  reproducible analysis package
|   `-- survey-results/       aggregate tables, figures, workbooks, audits
`-- integration/
    |-- data/                 integration matrix, evidence ledger, double coding
    |-- docs/                 integration protocol
    |-- scripts/              integration validation
    `-- reports/              validation report
```

## What can be reproduced from the included files?

### Systematic mapping study

The SMS is fully reproducible from the included consolidated workbook:

```text
sms/data/SMS_screening_extraction_results.xlsx
```

The workbook preserves full-text screening, structured extraction, the normalization dictionary, and normalized extracted data. From `sms/`:

```bash
python -m venv .venv
source .venv/bin/activate       # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts/build_sms_results.py
python scripts/validate_sms_results.py
```

### Practitioner survey

The repository includes the survey instrument, quality-control code, full analysis pipeline, configuration, aggregate tables, figures, aggregate workbooks, normalization outputs, and release/privacy audits.

The **respondent-level source workbook is intentionally not included** in this release package. A complete rerun from individual responses therefore requires an authorized local copy of `survey/data/responses_final.xlsx`. With that file available locally, from `survey/`:

```bash
python -m venv .venv
source .venv/bin/activate       # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e .
survey-pipeline reproduce-all --responses data/responses_final.xlsx
```

The already-generated public outputs can be checked without the raw response workbook:

```bash
python scripts/run_pipeline.py validate --actual-tables-dir survey-results/tables
```

See [`survey/data/README.md`](survey/data/README.md) for the release boundary.

### Literature–practice integration

The integration package records six article-level themes, their SMS and survey evidence provenance, independent double coding, and validation rules. From `integration/`:

```bash
python scripts/validate_integration.py
```

The integration is an interpretive synthesis, not a pooled statistical analysis or causal validation. The validator checks source traceability, controlled coding outcomes, denominators used in key claims, and the double-coding release gate.

## Evidence chain to the heuristic framework

The framework is supported by, rather than mechanically generated from, the following evidence layers:

- SMS context, lifecycle, evaluation, benefit, limitation, risk, and evidence-gap summaries under `sms/sms-results/`;
- survey direct-comparison, context, scoring, governance, hybrid, sensitivity, and normalization outputs under `survey/survey-results/`;
- cross-source interpretations and source-level provenance under `integration/data/`.

For article-to-artifact traceability, see:

- [`sms/docs/article_supplementary_crosswalk.md`](sms/docs/article_supplementary_crosswalk.md);
- [`survey/docs/article_supplementary_crosswalk.md`](survey/docs/article_supplementary_crosswalk.md);
- [`integration/data/integration_evidence_ledger.csv`](integration/data/integration_evidence_ledger.csv).

The survey file `survey/survey-results/tables/08_Candidate_Context_Rules.csv` contains **descriptive candidate context rules only**. It should not be interpreted as an independently validated decision model; the final heuristic framework remains bounded by the SMS, survey, integration, and threats-to-validity statements in the manuscript.

## Privacy and release boundary

The shareable survey outputs are aggregate. The release configuration excludes direct identifiers, e-mail addresses, timestamps, raw free text, and respondent-level diagnostics from the public result tree. The public-output validator also checks registered artifacts, figure inputs, table invariants, and questionnaire-inventory synchronization.

The survey instrument itself contains the study contact information shown to participants; this is part of the original instrument and is not respondent data.

## Validation status

Each component contains its own validator:

```bash
# SMS
cd sms
python scripts/validate_sms_results.py

# Survey aggregate release
cd ../survey
python scripts/run_pipeline.py validate --actual-tables-dir survey-results/tables

# Integration
cd ../integration
python scripts/validate_integration.py
```

Validation reports are generated or stored under the corresponding `*-results/reports/` or `integration/reports/` directories.

## Citation and archival release

When using this package, cite the associated manuscript. Repository and archival metadata should identify the public repository URL and, when assigned, its DOI.

## License

Source code and software components are licensed under the Apache License 2.0; see [`LICENSE`](LICENSE).

Author-created documentation, aggregate research outputs, taxonomy annotations, screening decisions, extraction codes, and integration records are licensed under the Creative Commons Attribution 4.0 International License (CC BY 4.0); see [`LICENSE-DATA`](LICENSE-DATA).

Bibliographic metadata originating from IEEE Xplore, Scopus, Web of Science, Crossref, publishers, or other third-party sources is not relicensed by this repository. Titles, author names, venues, publication years, identifiers, and other third-party metadata remain subject to any applicable source terms and rights. The SMS workbook contains no article abstracts or full-text publications. Product names and trademarks remain the property of their respective owners.
