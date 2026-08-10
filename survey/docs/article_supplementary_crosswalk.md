# Article–supplementary material crosswalk for the practitioner survey

This document links each survey-related supplementary-material statement in the manuscript to the corresponding reproducibility-package artifacts. It is organized according to the article section and subsection structure. Paths are relative to the survey package root.

## Practitioner Survey Methodology

### Survey objective and constructs

Article statement: the routed modules, analytical eligibility, and
construct-to-SMS mapping are reported in the survey supplementary material.

| Evidence need | Package artifact | Role |
| --- | --- | --- |
| Complete construct and item inventory | `docs/questionnaire_inventory.csv` | Lists Q01–Q99, section, type, dimensions, analytical scope, and release status. |
| Analytical question routing | `src/survey_reproducibility/config/instrument.yaml` | Declares Q01–Q99 and the A1–A4, direct-comparison, and final-section mappings. |
| End-to-end methodological description | `docs/workflow.md` | Describes routing, QC, scoring, inference, sensitivity, and privacy. |
| Survey-to-SMS terminology mapping | `survey-results/normalization/survey_normalized_reporting_crosswalk.csv` | Connects survey labels to normalized reporting codes. |
| Mapping-scope inventory | `survey-results/normalization/survey_sms_alignment_inventory.csv` | Distinguishes exact, near, survey-specific, article-only, and unmapped items. |

### Instrument design

Article statement: the complete English-language instrument is supplied as
supplementary material.

| Evidence need | Package artifact | Role |
| --- | --- | --- |
| Executable questionnaire | `instrument/Code_Google_Form_Questionnaire.gs` | Authoritative Google Forms definition, including sections, items, options, grids, and routing. |
| Reader-facing inventory | `docs/questionnaire_inventory.csv` | Compact tabular representation generated from the executable definition. |
| Inventory generator | `scripts/generate_questionnaire_inventory.py` | Rebuilds the CSV inventory deterministically. |

### Quality-control procedure

Article statement: the complete post-export QC script is supplied as
supplementary material.

| Evidence need | Package artifact | Role |
| --- | --- | --- |
| QC implementation | `instrument/QualityControl.gs` | Produces the QC sheet and adjudication indicators without modifying responses. |
| Aggregate inclusion flow | `survey-results/tables/00_Methods_Flow.csv` | Reports collected, retained, non-primary, ineligible, and excluded counts. |
| Aggregate QC verdicts | `survey-results/tables/00_QC_Verdicts.csv` | Reports verdict counts and shares. |
| Aggregate QC flags | `survey-results/tables/00_QC_Flag_Summary.csv` | Reports counts by QC flag family. |
| Public QC summaries | `survey-results/quality_audit/` | Contains attention, routing, homogeneity, profile, flag, and verdict summaries. |
| QC flow figure | `survey-results/figures/survey_01_qc_flow.pdf` | Article-ready graphical response flow. |

Respondent-level QC diagnostics are intentionally restricted to `survey-results/private/quality_audit/` and are not part of the public archive.

### Survey analysis

| Evidence need | Package artifact | Role |
| --- | --- | --- |
| Scoring and coverage rules | `src/survey_reproducibility/config/scoring.yaml` | Declares primary weights, coverage thresholds, FDR families, and sensitivity specifications. |
| Aggregate analysis workbook | `survey-results/survey_analysis_results.xlsx` | Collects the core descriptive and inferential outputs. |
| Article-facing workbook | `survey-results/article_results.xlsx` | Collects all publication-facing survey tables. |
| Item denominators | `survey-results/tables/12_Item_Response_Audit.csv` | Reports routed eligibility, answered, missing, substantive, uncertain, and scored counts. |

## Practitioner Survey Results

### Analytical sample and respondent profile (RQ3)

| Article evidence | Table | Figure |
| --- | --- | --- |
| Sample flow and retained analytical population | `00_Methods_Flow.csv`, `00_QC_Verdicts.csv` | `survey_01_qc_flow.pdf` |
| Role, experience, programming background, organization, and region | `01_Profile_Summary.csv` | `survey_02_profile_distributions.pdf` |

### Approach exposure, use stage, lifecycle, and context (RQ3)

| Article evidence | Table | Figure |
| --- | --- | --- |
| A1–A4 exposure states and personal-use shares | `02_Exposure_Summary.csv` | `survey_03_exposure_by_approach.pdf` |
| Lifecycle coverage | `12_Approach_Lifecycle_Summary.csv` | `survey_04_approach_lifecycle_heatmap.pdf` |
| Project-context coverage | `12_Approach_Context_Summary.csv` | `survey_05_approach_context_heatmap.pdf` |
| Frequency, duration, maturity, and motivation details | `12_Approach_Frequency_Summary.csv`, `12_Approach_Duration_Summary.csv`, `12_Approach_Maturity_Summary.csv`, `12_Approach_Motivation_Summary.csv` | — |

### Approach-level evaluation and direct comparison (RQ4)

Article captions state that component denominators and full post-hoc statistics are supplementary.

| Article evidence | Supplementary table | Figure |
| --- | --- | --- |
| Dimension and overall-index summaries | `03_Score_Summary.csv` | `survey_06_score_profile.pdf` |
| Criterion-level scores and denominators | `03_Criterion_Summary.csv`, `12_Item_Response_Audit.csv` | — |
| Friedman and paired Wilcoxon statistics | `06_Exploratory_Statistics.csv` | — |
| Post-hoc stability across weighting scenarios | `06_Index_Posthoc_Stability.csv` | — |
| Direct criterion winners | `04_Direct_Winner_Share.csv`, `04_Direct_Winner_Top.csv` | `survey_07_direct_winner_top.pdf` |
| Context-specific direct recommendations | `04_Direct_Context_Share.csv` | `survey_08_direct_context_heatmap.pdf` |
| Importance ratings and evidence basis | `12_Direct_Importance_Summary.csv`, `11_Direct_Evidence_Basis.csv` | — |

### Benefits, limitations, risks, and readiness conditions (RQ4)

Article caption: full frequencies and routed denominators are supplementary.

| Evidence need | Package artifact |
| --- | --- |
| Closed-item frequencies across benefits, limitations, risks, and readiness | `survey-results/tables/13_Selected_Checkbox_Summary.csv` |
| Non-use barriers | `survey-results/tables/12_NonUse_Barriers_Summary.csv` |
| Adoption conditions | `survey-results/tables/12_Adoption_Conditions_Summary.csv` |
| Validation practices | `survey-results/tables/12_Approach_Validation_Practices_Summary.csv` |
| Normalized B/L/R codes | `survey-results/normalization/survey_blr_normalized_summary.csv`, `survey-results/normalization/survey_blr_normalized_by_code.csv` |

### Hybrid development patterns and responsibility (RQ3–RQ4)

| Article evidence | Table | Figure |
| --- | --- | --- |
| H1–H4 use or observation | `05_Hybrid_Usage_Summary.csv` | `survey_10_hybrid_usage.pdf` |
| Effects by outcome | `05_Hybrid_Effects_Summary.csv` | `survey_11_hybrid_effects.pdf` |
| Effects by selected combination and reference | `05_Hybrid_Effects_By_Reference.csv`, `05_Hybrid_Reference_Summary.csv` | — |
| Dominant component contribution | `05_Hybrid_Contribution_Summary.csv` | — |
| Responsibility clarity | `11_Hybrid_Responsibility_Clarity.csv` | `survey_12_hybrid_responsibility.pdf` |
| Hybrid context, lifecycle, maturity, duration, and motivation | `12_Hybrid_Context_Summary.csv`, `12_Hybrid_Lifecycle_Summary.csv`, `12_Hybrid_Maturity_Summary.csv`, `12_Hybrid_Duration_Summary.csv`, `12_Hybrid_Motivation_Summary.csv` | — |

### Governance, supervision, and future-use expectations (RQ4)

| Article evidence | Table | Figure |
| --- | --- | --- |
| Governance policy state | `11_Governance_Policy_Summary.csv` | — |
| Selected deployment controls | `12_Governance_Controls_Summary.csv` | `survey_09_governance_controls_top.pdf` |
| Sensitive-information safeguards | `12_Sensitive_Info_Summary.csv` | — |
| Human-supervision attitudes | `11_Attitude_Agreement_Summary.csv` | `survey_13_attitude_agreement.pdf` |
| Expected future use | `11_Future_Use_Trend.csv` | `survey_14_future_use_trend.pdf` |
| Overall recommendation | `11_Overall_Recommendation.csv` | `survey_15_overall_recommendation.pdf` |
| Response confidence | `11_Confidence_Summary.csv`, `11_Confidence_By_Exposure.csv` | — |

### Sensitivity checks and survey evidence carried into integration (RQ5)

| Robustness question | Package artifact |
| --- | --- |
| Score coverage and complete-case attrition | `06_Score_Coverage_Sensitivity.csv`, `06_Score_Coverage_Attrition.csv` |
| Complete-case profile transitions | `06_Score_Coverage_Excluded_Profile.csv`, `06_Score_Coverage_Transition.csv`, `06_Score_Coverage_Transition_Tests.csv` |
| Weighting sensitivity | `06_Index_Weighting_Sensitivity.csv`, `06_Index_Posthoc_Stability.csv` |
| QC inclusion scenarios | `10_Sensitivity_Inclusion_Flow.csv`, `10_Sensitivity_Conclusion.csv` |
| Score, direct-comparison, context, and hybrid sensitivity | `10_Sensitivity_Score_Summary.csv`, `10_Sensitivity_Score_Delta.csv`, `10_Sensitivity_Direct_Comparison.csv`, `10_Sensitivity_Direct_Context.csv`, `10_Sensitivity_Hybrid_Usage.csv` |
| Q90 empirical weighting | `04_Q90_Empirical_Weights.csv`, `03_Q90_Weighted_Score_Summary.csv`, `10_Q90_Weighting_Sensitivity.csv` |
| Visual summary | `survey-results/figures/survey_16_sensitivity_overall_scores.pdf` |

## Literature–Practice Integration and Discussion

The manuscript states that detailed integration boundaries and evidence records are supplied separately. Survey-side inputs to that integration are traceable through:

- `survey-results/normalization/survey_sms_alignment_inventory.csv`;
- `survey-results/normalization/survey_normalized_reporting_crosswalk.csv`;
- `survey-results/normalization/survey_practice_side_categories.csv`;
- the aggregate tables listed above.

The reviewed cross-source interpretation matrix and researcher-review record belong to `../../integration/`; they are not generated by the survey pipeline.

## Threats to Validity

The privacy and reproducibility claims in the manuscript are supported by:

- `survey-results/reports/privacy_audit.csv`;
- `survey-results/reports/privacy_manifest.csv`;
- `survey-results/reports/pipeline_alignment.json`;
- `survey-results/reports/run_manifest.json`;
- `survey-results/reports/output_registry.csv` and `.md`.

## Replication Materials

The manuscript’s survey-package description corresponds to:

- instrument: `instrument/Code_Google_Form_Questionnaire.gs` and
  `instrument/QualityControl.gs`;
- analysis and reporting code: `src/survey_reproducibility/`;
- aggregate outputs: `survey-results/tables/`, `figures/`, `normalization/`,
  `quality_audit/`, and aggregate workbooks;
- validation and provenance: `survey-results/reports/`;
- reader documentation: `README.md` and `docs/`.

Raw responses, timestamps, e-mail addresses, and respondent-level QC records are outside the public release boundary.
