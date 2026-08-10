# SMS Package Architecture

## Source of Record

`data/SMS_screening_extraction_results.xlsx` is the consolidated source of record. It preserves structured extractions, quality-appraisal fields, source-level evidence, the normalization dictionary, and the normalized reporting dataset.

The production script reads the workbook without modifying it.

## Processing Flow

```text
consolidated workbook
    -> reporting-sheet and taxonomy validation
    -> retained-corpus validation
    -> aggregate table construction
    -> publication-figure rendering
    -> output-index generation
```

`scripts/build_sms_results.py` coordinates this flow. Figure construction is separated into reusable components and a centralized style specification:

```text
scripts/
|-- build_sms_results.py
|-- figure_components.py
|-- figure_style.py
`-- validate_sms_results.py
```

### Figure conventions

The centralized style preserves stable A1--A4 and H1--H4 colors and ordering across comparable figures. Figures use journal-oriented single-, intermediate-, or double-column dimensions; consistent typography for legends, annotations, and axes; and wrapped taxonomy labels that retain their analytical meaning.
Heatmap cells report counts, while color encodes within-family shares. Titles are omitted from generated images because article captions provide the title and interpretation. Each data-derived figure is exported as PDF, SVG, and 600-dpi PNG.

## Output Boundary

```text
sms-results/
|-- csv/       aggregate corpus and approach-level summaries
|-- figures/   PDF, SVG, and PNG figures derived from the workbook
|-- reports/   generated output index
`-- logs/      execution diagnostics excluded from Git
```

The build clears and recreates only these generated directories inside the SMS package. Path validation prevents cleanup outside the package root.

`validate_sms_results.py` checks dictionary cardinalities, normalized-label and subcategory-family integrity, the table and figure registries, non-empty outputs, proportion ranges, A1--A4 coverage, retained-study count, and crosswalk targets.

## Analytical Boundary

The SMS package reports literature-side evidence only. Survey-only outputs are maintained in the survey reproducibility package, and cross-source interpretation is maintained in `../../integration/`.
