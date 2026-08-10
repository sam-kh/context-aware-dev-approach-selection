# Survey analysis workflow

## 1. Instrument

The questionnaire contains 99 items across sections S00–S18. Q01–Q99 form
the analytical scope reproduced by the pipeline.

The Apps Script file is the authoritative executable definition. The generated
`questionnaire_inventory.csv` provides its automatically checked reader-facing
inventory.

| Block | Questions | Purpose |
| --- | ---: | --- |
| Consent and eligibility | Q01–Q02 | voluntary consent and eligibility routing |
| Respondent profile | Q03–Q09 | role, experience, programming, sector, organization, region |
| A1 Traditional | Q10–Q25 | exposure, detailed use, evaluation, or non-use barriers |
| A2 LCNC | Q26–Q43 | exposure, detailed use, evaluation, or non-use barriers |
| A3 GenAI-assisted | Q44–Q61 | exposure, detailed use, evaluation, risks, and attitudes |
| A4 Hybrid | Q62–Q84 | H1–H4 exposure, effects, contribution, and responsibility |
| Direct comparison | Q85–Q91 | comparable approaches, criterion winners, contextual choices |
| Governance and outlook | Q92–Q98 | policies, controls, sensitive data, future use, recommendation |
| Confidence | Q99 | confidence |

For A1–A4, gateway items distinguish recent personal use, earlier personal use,
close observation, theoretical familiarity, and no familiarity. The first three
states route respondents to detailed modules; the last two route them to
non-use and future-intention items. Q85 opens direct comparison only after an
affirmative eligibility response.

## 2. Quality control

The Apps Script QC process writes derived indicators to the `Quality Control`
sheet without modifying response cells.

Hard checks cover mutually exclusive options, direct-comparison eligibility,
out-of-scope matrix selections, hybrid-combination coherence, hybrid reference
and contribution coherence, and validation-frequency/practice contradictions.

Soft or scope warnings cover recommendations beyond declared experience,
hybrid claims with limited component evidence, duration or maturity warnings,
governance and profile plausibility, and unusually high uncertainty despite
personal use. Response-pattern checks detect straight-lining or near
straight-lining in sufficiently long matrices after excluding attention rows.

QC decisions are:

- `Retain`: no flag;
- exclusion candidate: repeated attention failures or several hard-flag
  families;
- QC-flagged non-primary: a hard family, or an attention failure combined with
  a hard family;
- retained with sensitivity flag: one attention failure, pattern flags, or
  soft warnings only;
- ineligible: negative Q02 response and terminal routing.

The primary dataset is defined by `Primary inclusion = Yes`. Other eligible
responses remain available for predefined sensitivity scenarios.

## 3. Ingestion and linkage

1. Read the response CSV/XLSX and QC sheet.
2. Detect the response and QC schemas.
3. Normalize identifiers, timestamps, and e-mail addresses only for internal
   linkage.
4. Match by `Respondent ID`, then e-mail plus timestamp, then timestamp; an
   order-based fallback is available only when explicitly enabled.
5. Index QID-prefixed columns and grid-row labels.
6. Build profiles, exposure states, and respondent-level analytical tables in
   memory.
7. Apply the QC primary-inclusion decision without changing raw cells.

## 4. Scoring

Ordinal mappings are:

- evaluation: `Very poor` = 1 through `Excellent` = 5;
- governance burden: `Very low` = 1 through `Very high` = 5;
- validation frequency: `Never` = 1 through `Always` = 5, with non-deployed
  artifacts coded 0 and unknown responses missing;
- importance: 0–4;
- hybrid effect: −2 to +2;
- agreement: 1–5.

Validation-practice scoring assigns 1 to `No formal validation`; otherwise it
uses `1 + number of formal practices`, capped at 5. Validation frequency and
practice scores are averaged into `validation_score`.

The primary descriptive index uses:

- technical: 45%;
- organizational/human: 35%;
- validation: 20%.

A dimension requires 70% item coverage and the overall index requires 75%
weighted coverage. Available weights are renormalized only within these rules.
The index is neither a causal estimate nor a validated psychometric scale.

The four-component 40/30/15/15 reference specification separates low
governance burden (`6 - burden`) and is used only as a sensitivity
specification.

Uncertain responses remain available as descriptive categories but do not
contribute numeric scores.

## 5. Analyses

### Primary descriptive analyses

- respondent profile and exposure distributions;
- contexts, lifecycle phases, maturity, motivations, and non-use barriers;
- means, medians, standard deviations, ranges, and coverage;
- 95% bootstrap confidence intervals for means with 2,000 iterations and a
  fixed seed;
- direct criterion winners and contextual recommendations;
- hybrid usage, effects, reference approaches, and responsibility;
- governance, attitudes, confidence, and future-use summaries.

### Secondary inference

- Friedman repeated-measures tests on complete matched cases;
- Kendall’s W effect size;
- paired Wilcoxon signed-rank contrasts;
- rank-biserial effect size;
- Benjamini–Hochberg correction across the four omnibus tests and within each
  six-contrast post-hoc family.

Post-hoc contrasts are interpreted only when the parent omnibus condition is
satisfied. Non-significant contrasts are not treated as evidence of
equivalence.

### Robustness and sensitivity

- primary 45/35/20 weights;
- equal dimension weights;
- technical/organizational balance;
- validation emphasis;
- the four-component reference specification;
- 60/60, primary 70/75, and 80/80 coverage thresholds;
- predefined QC inclusion scenarios;
- confidence and complete-case profile checks.

Profile associations, subgroup heterogeneity, and candidate contextual rules
are exploratory and are labeled accordingly.

## 6. Reporting

`reporting/figures.py` orchestrates figures declared in the registry, and
`reporting/figure_builders.py` renders them. Public tables are written to
`survey-results/tables/`; figures are exported as PDF, SVG, and PNG. The two
aggregate workbooks and all figures consume the same canonical tables.

`reporting/normalize.py` maps survey terminology to A1–A4, H1–H4, C0–C11,
evaluation dimensions, and benefit/limitation/risk codes. This vocabulary
alignment does not turn practitioner perceptions into literature-extraction
evidence.

## 7. Privacy

Identifiers exist only in memory for linkage and paired tests. Public tables,
workbooks, and figures are aggregate. Aggregate QC summaries are written to
`survey-results/quality_audit/`; respondent-level diagnostics are confined to
`survey-results/private/quality_audit/`. Logs are written to
`survey-results/logs/`. Both private outputs and logs are excluded from Git.

Release validation fails if a respondent identifier, e-mail address, sensitive
column, or restricted table appears outside the private boundary.
