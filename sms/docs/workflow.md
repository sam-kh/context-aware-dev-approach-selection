# SMS Analysis Workflow

## Screening and Corpus Formation

The workbook records database retrieval, deduplication, metadata screening,
full-text retrieval, full-text eligibility, and final inclusion. Inclusion and
exclusion decisions remain traceable to the screening sheets. The reporting
pipeline consumes only retained records present in `Normalized extracted data`.

The default build expects 346 retained primary studies. A different expected
count can be supplied explicitly with `--expected-n` when the underlying corpus
changes.

## Structured Extraction

The extracted fields cover:

- bibliographic and traceability information;
- primary approach family A1--A4 and hybrid subtype H1--H4;
- research method, contribution type, and automation level;
- lifecycle phases and project contexts;
- technical, organizational/economic, human, and governance/risk criteria;
- reported benefits, limitations, risks, and evidence gaps;
- quality-appraisal and extraction-confidence information.

Single-choice fields assign one reporting value. Multi-label fields may assign
several values to one study, so their percentages do not sum to 100%.

## Semantic Normalization

The `Normalization Dictionary` sheet defines canonical labels and whether each
taxonomy area is single-choice or multi-label. Normalization harmonizes
semantically equivalent expressions while preserving analytically distinct
constructs and source-level coding.

Benefits, limitations, and risks describe the studied approach, tool,
framework, platform, or workflow. Limitations of the study's evaluation design
are represented as evidence gaps. Ambiguous cases should be resolved against
the extracted source evidence rather than by label similarity alone.

## Aggregate Tables

The pipeline produces 22 CSV files covering:

- corpus size, approach distribution, hybrid subtypes, and publication years;
- approach profiles, research methods, contribution types, and automation;
- lifecycle phases and project contexts;
- evaluation families and detailed criteria;
- benefits, limitations, risks, evidence gaps, and taxonomy coverage.

Counts use the retained corpus or the relevant approach family as denominator,
as indicated in each table. They describe research attention within the mapped
literature and do not measure industrial adoption or causal effectiveness.

## Figures and Reports

Fifteen data-derived figures are exported in PDF, SVG, and 600-dpi PNG. The
generated Markdown index lists every CSV and figure and records the retained
study count. Figure titles and interpretations remain in the article rather
than being embedded in the image files.

## Reproduction Check

A complete build must:

1. load both required workbook sheets;
2. verify dictionary cardinalities and normalized-label integrity;
3. ensure that every coded study has at least one subcategory from its primary
   approach family;
4. retain only recognized A1--A4 records;
5. match the declared retained-study count;
6. generate 22 non-empty CSV tables;
7. generate 15 figures in three formats;
8. produce an English output index with matching asset counts.

Run `python scripts/validate_sms_results.py` after generation to execute these
checks independently.
