# Article--SMS Supplementary Material Crosswalk

This document links SMS-related statements, figures, and supplementary-material references in the manuscript to the supporting package artifacts. It follows the article's section and subsection structure. Paths are relative to the SMS package root.

## Research Design

### Overall Study Design and Evidence Roles

| Evidence need | Package artifact | Role |
| --- | --- | --- |
| Literature-side evidence source | `data/SMS_screening_extraction_results.xlsx` | Consolidated screening, extraction, appraisal, and normalization workbook |
| Survey handoff fields | `sms-results/csv/07_Approach_By_SDLC_Phase.csv`; `sms-results/csv/08_Approach_By_Project_Context.csv`; `sms-results/csv/09_Approach_By_Evaluation_Family.csv` | SMS constructs carried into the survey design |

## Systematic Mapping Study Methodology

### Data Sources, Search Strategy, and Eligibility

| Evidence need | Package artifact | Role |
| --- | --- | --- |
| Search and deduplication records | `data/SMS_screening_extraction_results.xlsx` | Database records, identifiers, metadata, and deduplication traceability |
| Eligibility decisions | `data/SMS_screening_extraction_results.xlsx` | Inclusion/exclusion criteria and screening decisions |
| Corpus flow summary | `sms-results/csv/00_Corpus_Overview.csv` | Retained-corpus and taxonomy overview used by reporting checks |

### Faceted-Taxonomy Construction and Mapping Dimensions

| Evidence need | Package artifact | Role |
| --- | --- | --- |
| Taxonomy source | Workbook sheet `Normalization Dictionary` | Canonical codes, labels, areas, and cardinality rules |
| Normalized study-level coding | Workbook sheet `Normalized extracted data` | Final A1--A4, H1--H4, facet, evaluation, and outcome fields |
| Taxonomy coverage | `sms-results/csv/20_Taxonomy_Audit.csv` | Entries and single-choice/multi-label mode by taxonomy area |

### Quality and Extraction-Confidence Assessment

| Evidence need | Package artifact | Role |
| --- | --- | --- |
| QA criteria and scores | `data/SMS_screening_extraction_results.xlsx` | Study-level appraisal and extraction-confidence fields |
| Confidence distribution | `sms-results/csv/04_Approach_Profiles.csv` | Approach-level profile summary including dominant extracted characteristics |

### Screening and Reliability Procedure

The independent-screening subset, reviewer decisions, consensus outcomes, and
final screening record are retained in
`data/SMS_screening_extraction_results.xlsx`. These records support the
agreement statistics reported in the methodology; the result-generation script
does not recompute screening decisions.

### Data Extraction and Keywording

| Evidence need | Package artifact | Role |
| --- | --- | --- |
| Complete extraction fields | `data/SMS_screening_extraction_results.xlsx` | Bibliographic, traceability, approach, context, evaluation, and outcome fields |
| Research-method coding | `sms-results/csv/05_Approach_By_Research_Method.csv` | Method distribution by approach family |
| Contribution coding | `sms-results/csv/06_Approach_By_Contribution_Type.csv` | Dominant contribution type by approach family |
| Automation coding | `sms-results/csv/06a_Approach_By_Automation_Level.csv` | Automation-level distribution by approach family |

### Semantic Normalization and Reporting Dataset

The article states that the normalization dictionary and taxonomy audit are supplementary.

| Evidence need | Package artifact | Role |
| --- | --- | --- |
| Boundary-preserving source fields | `data/SMS_screening_extraction_results.xlsx` | Source-level extractions retained alongside normalized reporting fields |
| Normalization dictionary | Workbook sheet `Normalization Dictionary` | Canonical reporting vocabulary and field cardinality |
| Final reporting dataset | Workbook sheet `Normalized extracted data` | Input used by all generated summaries and figures |
| Normalization coverage audit | `sms-results/csv/20_Taxonomy_Audit.csv` | Taxonomy-area coverage and coding mode |

## Systematic Mapping Study Results

### Corpus Overview and Evidence Base

| Article item | Supporting material |
| --- | --- |
| Figure `fig:sms-studies-by-year` | `sms-results/figures/03_Studies_By_Year_Approach.pdf` |
| Corpus and publication totals | `sms-results/csv/00_Corpus_Overview.csv`; `sms-results/csv/03_Studies_By_Year_Approach.csv` |
| Full normalized corpus | Workbook sheet `Normalized extracted data` |

### RQ1: Approach Representation, Lifecycle Coverage, and Project Context

| Article item | Supporting material |
| --- | --- |
| Figure `fig:sms-approach-distribution` | `sms-results/figures/01_Approach_Distribution.pdf`; `sms-results/figures/02_Hybrid_Subtype_Distribution.pdf` |
| Figure `fig:sms-profile-facets` | `sms-results/figures/05_Approach_By_Research_Method.pdf`; `sms-results/figures/06_Approach_By_Contribution_Type.pdf` |
| Figure `fig:sms-approach-lifecycle-context` | `sms-results/figures/07_Approach_By_SDLC_Phase.pdf`; `sms-results/figures/08_Approach_By_Project_Context.pdf` |
| Primary and hybrid approach distributions | `sms-results/csv/01_Approach_Distribution.csv`; `sms-results/csv/02_Hybrid_Subtype_Distribution.csv` |
| Approach profile details | `sms-results/csv/04_Approach_Profiles.csv` |
| Research method, contribution, and automation | `sms-results/csv/05_Approach_By_Research_Method.csv`; `sms-results/csv/06_Approach_By_Contribution_Type.csv`; `sms-results/csv/06a_Approach_By_Automation_Level.csv` |
| Lifecycle and project context | `sms-results/csv/07_Approach_By_SDLC_Phase.csv`; `sms-results/csv/08_Approach_By_Project_Context.csv` |

### RQ2: Evaluation Dimensions and Reported Outcomes

| Article item | Supporting material |
| --- | --- |
| Figure `fig:sms-approach-eval-family` | `sms-results/figures/09_Approach_By_Evaluation_Family.pdf` |
| Figure `fig:sms-blrg-panels` | `sms-results/figures/15_Approach_By_Benefits.pdf`; `sms-results/figures/16_Approach_By_Limitations.pdf`; `sms-results/figures/17_Approach_By_Risks.pdf`; `sms-results/figures/18_Approach_By_Evidence_Gaps.pdf` |
| Evaluation families and combined criteria | `sms-results/csv/09_Approach_By_Evaluation_Family.csv`; `sms-results/csv/10_Approach_By_Evaluation_Criteria.csv` |
| Detailed evaluation dimensions | `sms-results/csv/11_Approach_By_Technical_Criteria.csv`; `sms-results/csv/12_Approach_By_Organizational_Criteria.csv`; `sms-results/csv/13_Approach_By_Human_Criteria.csv`; `sms-results/csv/14_Approach_By_Governance_Risk_Criteria.csv` |
| Complete outcome distributions | `sms-results/csv/15_Approach_By_Benefits.csv`; `sms-results/csv/16_Approach_By_Limitations.csv`; `sms-results/csv/17_Approach_By_Risks.csv`; `sms-results/csv/18_Approach_By_Evidence_Gaps.csv` |
| Compact approach-level outcome profile | `sms-results/csv/19_BLRG_Top_By_Approach.csv` |

### Cross-Approach Synthesis and Survey Handoff

The SMS package supplies descriptive literature-side inputs. Cross-source interpretation is maintained separately and is not inferred by this pipeline.

| Supporting material | Role |
| --- | --- |
| `sms-results/csv/01_Approach_Distribution.csv` | Approach-family literature profile |
| `sms-results/csv/07_Approach_By_SDLC_Phase.csv` | Lifecycle evidence used to inform survey constructs |
| `sms-results/csv/08_Approach_By_Project_Context.csv` | Context evidence used to inform survey constructs |
| `sms-results/csv/09_Approach_By_Evaluation_Family.csv` | Evaluation dimensions used in the survey comparison frame |
| `sms-results/csv/15_Approach_By_Benefits.csv` through `sms-results/csv/18_Approach_By_Evidence_Gaps.csv` | Literature-side outcome signals carried into integration |
| `../integration/data/integration_evidence_ledger.csv` | Cross-package source ledger |
| `../integration/reports/integration_validation.csv` | Integration validation record |

## Threats to Validity and Replication Materials

| Evidence need | Package artifact | Role |
| --- | --- | --- |
| Complete screening and extraction traceability | `data/SMS_screening_extraction_results.xlsx` | Study-level source and decision record |
| Normalization coverage | `sms-results/csv/20_Taxonomy_Audit.csv` | Coverage and cardinality audit |
| Reproduction command and dependencies | `README.md`; `requirements.txt` | Executable environment and command |
| Independent output validation | `scripts/validate_sms_results.py` | Table, figure, corpus-count, proportion, and crosswalk checks |
| Generated-asset inventory | `sms-results/reports/sms_results_assets_index.md` | Retained count and complete table/figure listing |
| Processing rules | `docs/workflow.md` | Screening, extraction, normalization, aggregation, and interpretation boundaries |

## Package-Wide Discovery

- `README.md` gives installation, execution, outputs, and interpretation rules.
- `docs/README.md` indexes the reader documentation.
- `sms-results/reports/sms_results_assets_index.md` lists every generated CSV
  and figure.
