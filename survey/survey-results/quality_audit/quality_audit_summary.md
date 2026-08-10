# Survey data quality audit

Source workbook: `responses_final.xlsx`

## Executive summary

- Total responses: **398**.
- Retained for primary analysis by QC state: **352** (88.4%).
- Exact `Retain` rows: **289** (72.6%).
- Retained rows carrying sensitivity flags: **63** (15.8%).
- QC-flagged non-primary rows: **23** (5.8%).
- Exclusion-candidate rows: **3** (0.8%).
- Attention-check failures: **16** respondents; all other respondents passed every displayed attention check.
- Exact duplicate response signatures: **1** duplicate group(s), including **1** structural ineligible group(s) and **0** group(s) containing at least one primary-inclusion row.
- Identity fields: timestamp **0/398 blank**; email **0/398 blank**; respondent ID **0/398 blank**.

Recommended primary dataset: use responses marked `Primary inclusion = Yes` in the QC sheet (352 responses in this export). Keep QC-flagged non-primary and exclusion-candidate responses out of the primary analysis and use them only in predefined sensitivity checks.

## Main quality signals

- Recommendation-scope warnings occur in **1** rows; these are interpreted as scope-limited opinions rather than direct comparative evidence.
- Hybrid/base-approach scope warnings occur in **7** rows.
- Suspicious response-pattern flags occur in **25** rows, mostly straight-lining or all-uncertain answers in grids.

| flag_column | flagged_rows | flagged_share |
| --- | --- | --- |
| Soft/scope flag families | 38 | 0.0955 |
| Duration/maturity plausibility warnings | 30 | 0.0754 |
| Suspicious response-pattern flags | 25 | 0.0628 |
| Pattern flag families | 25 | 0.0628 |
| Hard flag families | 24 | 0.0603 |
| Validation frequency/practices contradictions | 17 | 0.0427 |
| Failed-check detail | 16 | 0.0402 |
| Attention checks failed | 16 | 0.0402 |
| Hybrid base-approach scope warnings | 7 | 0.0176 |
| Exclusive-option contradictions | 7 | 0.0176 |
| Governance/policy plausibility warnings | 5 | 0.0126 |
| Direct-comparison content violations | 3 | 0.0075 |
| Comparison eligibility violations | 1 | 0.0025 |
| Recommendation scope warnings | 1 | 0.0025 |
| Profile/involvement plausibility warnings | 1 | 0.0025 |

## Routing and structural correctness

The Google Forms routing is structurally coherent: detailed sections and non-use sections line up with gateway answers. The `not_reached_or_ineligible_rows` column separates submissions that did not reach the post-eligibility modules. The `missing_cells_in_expected_detail` column counts blank cells inside expected detailed sections; values of 0 indicate complete required matrix/section answers for routed respondents.

| section | expected_detail_rows | detail_answered_rows | fallback_answered_rows | missing_detail_section_rows | unexpected_detail_section_rows | missing_fallback_section_rows | unexpected_fallback_section_rows | not_reached_or_ineligible_rows | missing_cells_in_expected_detail |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A1 Traditional | 325 | 325 | 53 | 0 | 0 | 0 | 0 | 20 | 0 |
| A2 LCNC | 229 | 229 | 149 | 0 | 0 | 0 | 0 | 20 | 0 |
| A3 GenAI-assisted | 298 | 298 | 80 | 0 | 0 | 0 | 0 | 20 | 0 |
| A4 Hybrid | 328 | 328 | 50 | 0 | 0 | 0 | 0 | 20 | 0 |
| Direct comparison | 205 | 205 | 0 | 0 | 0 |  |  | 20 | 0 |

## Attention checks

| qid | label | displayed_rows | failed_rows | wrong_values |
| --- | --- | --- | --- | --- |
| Q18 | A1 technical | 325 | 4 | Poor=2 \| Acceptable=1 \| Unable to assess=1 |
| Q35 | A2 organisational | 229 | 1 | Poor=1 |
| Q59 | A3 agreement | 298 | 5 | Agree=2 \| Disagree=1 \| Strongly disagree=1 \| Neither agree nor disagree=1 |
| Q71 | A4 organisational | 328 | 4 | Good=2 \| Unable to assess=1 \| Excellent=1 |
| Q90 | selection criteria | 205 | 0 |  |
| Q95 | final agreement | 378 | 4 | Strongly disagree=2 \| Disagree=1 \| Strongly agree=1 |
| Q99 | confidence | 378 | 0 |  |

## Duplicate-screening summary

The audit detected **1** exact-signature group(s). Respondent identifiers and group-level review details are restricted to the private audit outputs.

## Homogeneity and response patterns

The table below shows the grids with the strongest straight-lining or uncertainty concentration. These are not automatic exclusions, but they are useful for QC interpretation and sensitivity analysis.

| qid | answered_rows | dominant_value | dominant_share | uncertain_or_cannot_share | straightline_rows | near_straightline_rows | high_uncertain_rows |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Q80 | 328 | Slightly better | 0.3451 | 0.184 | 19 | 0 | 19 |
| Q18 | 325 | Good | 0.3846 | 0.0759 | 5 | 0 | 0 |
| Q19 | 325 | Good | 0.3452 | 0.0738 | 5 | 0 | 0 |
| Q95 | 378 | Agree | 0.4352 | 0.0466 | 5 | 0 | 0 |
| Q81 | 328 | Mainly the combination itself | 0.2557 | 0.0688 | 2 | 0 | 0 |

## Sample composition

| field | value | rows | share_all | retained_rows |
| --- | --- | --- | --- | --- |
| A1 Traditional_gateway | I have personally used it during the last 12 months | 238 | 0.598 | 220 |
| A1 Traditional_gateway | I have closely observed its use in my team or organisation | 51 | 0.1281 | 51 |
| A1 Traditional_gateway | I only have theoretical or general familiarity with it | 41 | 0.103 | 38 |
| A1 Traditional_gateway | I have personally used it, but not during the last 12 months | 36 | 0.0905 | 33 |
| A1 Traditional_gateway | (blank) | 20 | 0.0503 | 0 |
| A1 Traditional_gateway | I have no familiarity or experience with it | 12 | 0.0302 | 10 |
| A2 LCNC_gateway | I only have theoretical or general familiarity with it | 120 | 0.3015 | 112 |
| A2 LCNC_gateway | I have closely observed its use in my team or organisation | 100 | 0.2513 | 96 |
| A2 LCNC_gateway | I have personally used it during the last 12 months | 88 | 0.2211 | 80 |
| A2 LCNC_gateway | I have personally used it, but not during the last 12 months | 41 | 0.103 | 38 |
| A2 LCNC_gateway | I have no familiarity or experience with it | 29 | 0.0729 | 26 |
| A2 LCNC_gateway | (blank) | 20 | 0.0503 | 0 |
| A3 GenAI-assisted_gateway | I have personally used it during the last 12 months | 191 | 0.4799 | 174 |
| A3 GenAI-assisted_gateway | I have closely observed its use in my team or organisation | 85 | 0.2136 | 80 |
| A3 GenAI-assisted_gateway | I only have theoretical or general familiarity with it | 61 | 0.1533 | 59 |
| A3 GenAI-assisted_gateway | I have personally used it, but not during the last 12 months | 22 | 0.0553 | 20 |
| A3 GenAI-assisted_gateway | (blank) | 20 | 0.0503 | 0 |
| A3 GenAI-assisted_gateway | I have no familiarity or experience with it | 19 | 0.0477 | 19 |
| A4 Hybrid_gateway | I have personally used it during the last 12 months | 162 | 0.407 | 147 |
| A4 Hybrid_gateway | I have closely observed its use in my team or organisation | 137 | 0.3442 | 129 |
| A4 Hybrid_gateway | I have personally used it, but not during the last 12 months | 29 | 0.0729 | 29 |
| A4 Hybrid_gateway | I only have theoretical or general familiarity with it | 26 | 0.0653 | 24 |
| A4 Hybrid_gateway | I have no familiarity or experience with it | 24 | 0.0603 | 23 |
| A4 Hybrid_gateway | (blank) | 20 | 0.0503 | 0 |
| Direct comparison_gateway | Yes | 205 | 0.5151 | 186 |
| Direct comparison_gateway | No | 116 | 0.2915 | 112 |
| Direct comparison_gateway | Unsure | 57 | 0.1432 | 54 |
| Direct comparison_gateway | (blank) | 20 | 0.0503 | 0 |
| experience | 6 to 10 years | 101 | 0.2538 | 96 |
| experience | 3 to 5 years | 91 | 0.2286 | 88 |
| experience | More than 10 years | 75 | 0.1884 | 70 |
| experience | 1 to 2 years | 68 | 0.1709 | 62 |
| experience | Less than 1 year | 33 | 0.0829 | 28 |
| experience | (blank) | 20 | 0.0503 | 0 |
| experience | No professional experience, but practical academic/project experience | 10 | 0.0251 | 8 |

_Showing 35 of 62 rows._

## Files produced

- `quality_audit_summary.md`: this report.
- `qc_flag_summary.csv`: flag counts by QC category.
- `verdict_distribution.csv`: QC verdict counts.
- `routing_completeness.csv`: route-level completeness and unexpected answer checks.
- `matrix_homogeneity.csv`: grid-level straight-lining and uncertainty concentration.
- `attention_check_audit.csv`: attention-check results by question.
- `profile_distribution.csv`: profile/gateway distributions and retained-row shares.
- Detailed respondent-level QC files are stored under `private/quality_audit/` and are not publication outputs.
