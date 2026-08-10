# Literature–Practice Integration Package

This directory records the article-level interpretation that connects the systematic mapping study (SMS) and practitioner survey. It is deliberately separate from both source pipelines: the SMS package produces literature-side evidence, the survey package produces practice-side aggregate evidence, and this package records the researchers' cross-source thematic judgement.

The integration is **not** a statistical merge, meta-analysis, causal validation, or automatic classification. Its unit is an article-level theme.

## Included artifacts

- `data/article_integration_matrix.csv`: six article-level integrated interpretations;
- `data/integration_evidence_ledger.csv`: source-level provenance linking every theme to SMS and survey artifacts;
- `data/integration_double_coding.csv`: independent coding, agreement, and adjudication record;
- `docs/integration_protocol.md`: interpretation categories and release rules;
- `scripts/validate_integration.py`: structural, provenance, denominator, and release-gate checks;
- `reports/integration_validation.csv`: generated validation report.

All paths stored in the evidence ledger are relative to the replication-package root.

## Validate the integration

From `integration/`:

```bash
python scripts/validate_integration.py
```

The validator confirms that each theme has both evidence streams, referenced source files exist, key SMS and survey denominators match the checked-in outputs, coding outcomes use the controlled vocabulary, and the double-coding release gate is satisfied.

## Relationship to the heuristic framework

The integration records provide the cross-source evidence layer used to motivate the article's context-aware heuristic framework. The survey-side file [`../survey/survey-results/tables/08_Candidate_Context_Rules.csv`](../survey/survey-results/tables/08_Candidate_Context_Rules.csv) contains descriptive candidate context rules, while the integration matrix and evidence ledger define the cross-source interpretive boundary.

These files should not be read as an automatically learned or statistically validated decision model. The final framework remains an article-level heuristic synthesis whose scope is bounded by the SMS evidence, survey design and sampling limitations, sensitivity analyses, and the integration protocol.
