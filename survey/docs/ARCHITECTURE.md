# Survey Pipeline Architecture

The package exposes one production command:

```bash
survey-pipeline reproduce-all --responses data/responses_final.xlsx
```

It executes the following deterministic sequence:

```text
configuration
    -> ingestion
    -> quality control and documented adjudication
    -> canonical analyses
    -> tables, figures, and workbooks
    -> SMS–survey terminology normalization
    -> statistical alignment checks
    -> privacy and release validation
    -> provenance manifest
```

## Source Layout

```text
src/survey_reproducibility/
|-- config/       instrument, scoring, QC, and reporting rules
|-- ingestion/    input reading, schema discovery, and normalization
|-- quality/      eligibility, attention, consistency, duplicates, adjudication
|-- analysis/     descriptives, scoring, repeated measures, associations, sensitivity
|-- reporting/    tables, figures, workbooks, and article-facing outputs
|-- privacy/      release suppression, audits, and manifests
|-- validation/   invariants, alignment, and output checks
|-- models.py     shared data contracts
|-- pipeline.py   single workflow orchestrator
|-- cli.py        command-line interface
`-- __main__.py   module entry point
```

Each subpackage has one responsibility. Calculations, reporting, quality
control, privacy, and validation are coordinated through the single production
command rather than independent production workflows.

## Configuration and Registries

The `config/*.yaml` files use the JSON-compatible subset of YAML. They define:

- the instrument and analytical question range;
- QC rules and matching thresholds;
- dimensions, weights, and coverage thresholds;
- normalized terminology;
- the 68 public tables and their required schemas;
- the 16 figures, their source tables, and output formats;
- internal tables prohibited from public release.

`output_registry.py` loads these declarations and blocks missing required or
unregistered outputs. The run manifest records input and configuration hashes,
parameters, dependency information, and randomization settings.

## Release Boundary

All analytical calculations occur before release controls. Privacy processing
therefore does not alter scores or statistical tests.

```text
survey-results/
|-- tables/          public aggregate CSV tables
|-- figures/         PDF, SVG, and PNG figures
|-- normalization/   normalization tables, notes, and figures
|-- quality_audit/   public aggregate QC summaries
|-- reports/         alignment, privacy, registries, and provenance
|-- logs/            technical logs excluded from Git
|-- private/         respondent-level diagnostics excluded from Git
`-- *.xlsx           aggregate workbooks
```

The release validator inspects the complete shareable tree. It fails when a
respondent identifier, e-mail address, or sensitive column appears outside
`private/`. It also checks table invariants, figure inputs and assets, the
artifact registry, and synchronization between the Apps Script questionnaire
and `docs/questionnaire_inventory.csv`.

## Main Reports

A complete reproduction writes, among others:

- `survey-results/reports/pipeline_alignment.json`;
- `survey-results/reports/privacy_audit.csv`;
- `survey-results/reports/privacy_manifest.csv`;
- `survey-results/reports/output_registry.csv`;
- `survey-results/reports/output_registry.md`;
- `survey-results/reports/run_manifest.json`.

The `audit`, `validate`, and `validate-alignment` commands run focused checks
without defining alternative analysis workflows.
