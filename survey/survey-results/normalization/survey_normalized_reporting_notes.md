# Normalized survey reporting notes

This layer maps survey labels to the SMS taxonomy without modifying the raw Google Forms export, the QC sheet, or the questionnaire script.

It covers A1–A4, H1–H4, C0–C11, score dimensions, evaluation criteria, and closed-item benefit, limitation, and risk signals. Mapping scope is recorded as `exact_sms`, `near_sms`, `survey_specific`, `article_reporting_dimension`, or `not_mapped`.

The inventory distinguishes `sms_aligned`, `sms_near_match`, `survey_practice_specific`, `article_reporting_only`, and `not_mapped_or_excluded`. Survey-specific categories remain explicit rather than being forced into the SMS taxonomy.

## Approach exposure
- A1 A1 Traditional code-centric development: 253/352 (71.9%) personal use.
- A2 A2 LCNC development: 118/352 (33.5%) personal use.
- A3 A3 GenAI-assisted development: 194/352 (55.1%) personal use.
- A4 A4 Hybrid development: 176/352 (50.0%) personal use.

## Descriptive indices
- A1 A1 Traditional code-centric development: mean 3.59 (n=292).
- A2 A2 LCNC development: mean 3.47 (n=187).
- A3 A3 GenAI-assisted development: mean 3.53 (n=258).
- A4 A4 Hybrid development: mean 3.56 (n=270).

## Hybrid usage
- H1 H1 Traditional + GenAI: 234/352 (66.5%) used or observed.
- H2 H2 Traditional + LCNC: 184/352 (52.3%) used or observed.
- H3 H3 LCNC + GenAI: 159/352 (45.2%) used or observed.
- H4 H4 Traditional + LCNC + GenAI: 138/352 (39.2%) used or observed.

## Strongest normalized benefit, limitation, and risk signals
- A1 Survey-specific challenge S-L1 Development time burden: 163/304 (53.6%), scope=survey_specific.
- A1 Limitation L7 Need for technical expertise: 115/304 (37.8%), scope=exact_sms.
- A1 Limitation L16 High cost / resource / energy demand: 110/304 (36.2%), scope=near_sms.
- A1 Survey-specific challenge S-L2 Documentation burden: 96/304 (31.6%), scope=survey_specific.
- A1 Limitation L5 Poor maintainability: 95/304 (31.2%), scope=near_sms.
- A1 Risk R13 Maintainability debt: 95/304 (31.2%), scope=near_sms.
- A1 Limitation L9 Integration difficulty: 74/304 (24.3%), scope=near_sms.
- A1 Survey-specific challenge S-L4 Coordination or team-scaling difficulty: 54/304 (17.8%), scope=survey_specific.
- A1 Survey-specific challenge S-L3 Security/compliance effort: 29/304 (9.5%), scope=survey_specific.
- A1 Limitation L7 Need for technical expertise: 19/304 (6.2%), scope=near_sms.
- A2 Benefit B3 Improved accessibility for non-programmers: 133/214 (62.1%), scope=exact_sms.
- A2 Benefit B1 Faster development: 101/214 (47.2%), scope=exact_sms.
- A2 Risk R6 Vendor lock-in: 87/214 (40.7%), scope=exact_sms.
- A2 Benefit B9 Easier prototyping: 77/214 (36.0%), scope=exact_sms.
- A2 Limitation L6 Low flexibility: 77/214 (36.0%), scope=exact_sms.
- A2 Benefit B21 Automation of development tasks: 76/214 (35.5%), scope=exact_sms.

## Practice-specific categories without direct SMS mapping
- S-L1 Development time burden: 163/304 (53.6%), source=survey_blr.
- S-L2 Documentation burden: 96/304 (31.6%), source=survey_blr.
- S-L4 Coordination or team-scaling difficulty: 54/304 (17.8%), source=survey_blr.
- S-L3 Security/compliance effort: 29/304 (9.5%), source=survey_blr.
- S-R1 Prototype-to-production transition risk: 51/214 (23.8%), source=survey_blr.
- S-L5 Governance complexity: 117/305 (38.4%), source=survey_blr.
- S-L4 Coordination or team-scaling difficulty: 72/305 (23.6%), source=survey_blr.
- S-R1 Prototype-to-production transition risk: 39/305 (12.8%), source=survey_blr.
- CTX Context-dependent recommendation: 35/186 (18.8%), source=context_recommendation.
- CTX Context-dependent recommendation: 19/186 (10.2%), source=context_recommendation.
- CTX Context-dependent recommendation: 33/186 (17.7%), source=context_recommendation.
- CTX Context-dependent recommendation: 37/186 (19.9%), source=context_recommendation.

Interpretation: the survey and SMS share a reporting vocabulary, but the survey remains a practice and perception dataset. Normalized signals come from practitioner selections in closed items, not claims extracted from primary studies.
