/**
 * Quality-control script for the practitioner-survey instrument.
 *
 * Keep this file in the same Apps Script project as the survey builder so that
 * SURVEY_CONFIG and the survey constants are available.
 * The script evaluates attention, consistency, routing, and response-pattern
 * indicators and writes derived QC fields to a separate sheet.
 */

const QC_SHEET_NAME = 'Quality Control';

const QC_HEADERS = [
  'Respondent ID',
  'Timestamp',
  'Respondent email (if collected)',

  'Attention checks displayed',
  'Attention checks passed',
  'Attention checks failed',
  'Attention pass rate',
  'Failed-check detail',

  'Exclusive-option contradictions',
  'Comparison eligibility violations',
  'Direct-comparison content violations',
  'Hybrid-combination consistency violations',
  'Hybrid reference/contribution scope violations',
  'Validation frequency/practices contradictions',

  'Recommendation scope warnings',
  'Hybrid base-approach scope warnings',
  'Duration/maturity plausibility warnings',
  'Governance/policy plausibility warnings',
  'Profile/involvement plausibility warnings',
  'Excessive unable-to-assess warnings',

  'Suspicious response-pattern flags',

  'Hard flag families',
  'Soft/scope flag families',
  'Pattern flag families',
  'Total flag families',
  'Total flag messages',

  'Analysis state',
  'Primary inclusion',
  'Recommended analytical handling',
  'QC processing note'
];

const QC_HYBRID_NOT_USED_LABEL = 'Not used or not observed';
const QC_HYBRID_SINGLE_SELECT_GRID_QUESTIONS = ['Q63', 'Q64', 'Q65'];
const QC_HYBRID_CHECKBOX_GRID_QUESTIONS = ['Q66', 'Q67', 'Q68'];
const QC_HYBRID_UNKNOWN_LABELS = [
  '',
  'Unable to assess',
  'Unable to determine'
];

function installQualityControlTrigger() {
  const form = FormApp.getActiveForm();
  if (!form) {
    throw new Error('Run this from the Apps Script project bound to the Google Form.');
  }

  ScriptApp.getProjectTriggers().forEach(trigger => {
    if (trigger.getHandlerFunction() === 'onFormSubmit_qc') {
      ScriptApp.deleteTrigger(trigger);
    }
  });

  ScriptApp.newTrigger('onFormSubmit_qc')
    .forForm(form)
    .onFormSubmit()
    .create();

  Logger.log('Quality-control trigger installed on: ' + form.getTitle());
}

function onFormSubmit_qc(e) {
  if (!e || !e.response) {
    throw new Error('The form-submit event does not contain a FormResponse.');
  }
  writeQualityRow_(evaluateResponse_(e.response, getFormResponseRowNumber_(e.response)));
}

/**
 * Re-evaluates every stored response. Existing rows are updated in place when
 * Respondent ID/timestamp/email match. Respondent answers are never modified.
 */
function auditAllExistingResponses() {
  const form = FormApp.getActiveForm();
  if (!form) {
    throw new Error('Run this from the Apps Script project bound to the Google Form.');
  }

  const responses = form.getResponses();
  const sheet = getOrCreateQualityControlSheet_();
  ensureQualityHeaders_(sheet);

  responses.forEach((response, index) => {
    writeQualityRow_(evaluateResponse_(response, index + 2), sheet);
  });

  Logger.log('Audited ' + responses.length + ' response(s) into ' + sheet.getName() + '.');

  return {
    auditedResponses: responses.length,
    qualityControlSheet: sheet.getName(),
    completedAt: new Date()
  };
}

function evaluateResponse_(formResponse, rowNumberOpt) {
  const byQuestionId = buildResponseIndexByQuestionId_(formResponse);

  const eligibilityRoutingDecision = getEligibilityRoutingDecision_(byQuestionId);
  if (eligibilityRoutingDecision) {
    return buildEarlyQualityResult_(formResponse, rowNumberOpt, eligibilityRoutingDecision);
  }

  const attention = getAttentionCheckResults_(byQuestionId);

  const hard = {
    exclusiveOptionContradictions: getExclusivityViolations_(byQuestionId),
    comparisonEligibilityViolations: getComparisonEligibilityViolations_(byQuestionId),
    directComparisonContentViolations: getDirectComparisonContentViolations_(byQuestionId),
    hybridCombinationConsistencyViolations: getHybridCombinationConsistencyViolations_(byQuestionId),
    hybridReferenceContributionScopeViolations: getHybridReferenceContributionViolations_(byQuestionId),
    validationPracticeContradictions: getValidationPracticeContradictions_(byQuestionId)
  };

  const soft = {
    recommendationScopeWarnings: getRecommendationScopeWarnings_(byQuestionId),
    hybridBaseApproachScopeWarnings: getHybridBaseApproachWarnings_(byQuestionId),
    durationMaturityPlausibilityWarnings: getDurationMaturityWarnings_(byQuestionId),
    governancePolicyPlausibilityWarnings: getGovernancePolicyWarnings_(byQuestionId),
    profileInvolvementPlausibilityWarnings: getProfileInvolvementWarnings_(byQuestionId),
    excessiveUnableToAssessWarnings: getExcessiveUnableToAssessWarnings_(byQuestionId)
  };

  const pattern = {
    suspiciousResponsePatternFlags: getSuspiciousResponsePatternFlags_(byQuestionId)
  };

  const hardFamilyCount = countNonEmptyFamilies_(hard);
  const softFamilyCount = countNonEmptyFamilies_(soft);
  const patternFamilyCount = countNonEmptyFamilies_(pattern);
  const totalMessageCount =
    attention.failedChecks.length +
    countFlagMessages_(hard) +
    countFlagMessages_(soft) +
    countFlagMessages_(pattern);

  const decision = determineQualityState_({
    checksDisplayed: attention.checksDisplayed,
    checksFailed: attention.failedChecks.length,
    hardFamilyCount: hardFamilyCount,
    softFamilyCount: softFamilyCount,
    patternFamilyCount: patternFamilyCount,
    patternMessageCount: pattern.suspiciousResponsePatternFlags.length
  });

  return {
    rowNumber: rowNumberOpt || getFormResponseRowNumber_(formResponse),
    timestamp: formResponse.getTimestamp(),
    respondentEmail: safeGetEmail_(formResponse),

    attentionChecksDisplayed: attention.checksDisplayed,
    attentionChecksPassed: Math.max(0, attention.checksDisplayed - attention.failedChecks.length),
    attentionChecksFailed: attention.failedChecks.length,
    attentionPassRate: attention.checksDisplayed > 0
      ? (Math.max(0, attention.checksDisplayed - attention.failedChecks.length) / attention.checksDisplayed)
      : '',
    failedDetail: attention.failedChecks.join(' | '),

    exclusiveOptionContradictions: hard.exclusiveOptionContradictions.join(' | '),
    comparisonEligibilityViolations: hard.comparisonEligibilityViolations.join(' | '),
    directComparisonContentViolations: hard.directComparisonContentViolations.join(' | '),
    hybridCombinationConsistencyViolations: hard.hybridCombinationConsistencyViolations.join(' | '),
    hybridReferenceContributionScopeViolations: hard.hybridReferenceContributionScopeViolations.join(' | '),
    validationPracticeContradictions: hard.validationPracticeContradictions.join(' | '),

    recommendationScopeWarnings: soft.recommendationScopeWarnings.join(' | '),
    hybridBaseApproachScopeWarnings: soft.hybridBaseApproachScopeWarnings.join(' | '),
    durationMaturityPlausibilityWarnings: soft.durationMaturityPlausibilityWarnings.join(' | '),
    governancePolicyPlausibilityWarnings: soft.governancePolicyPlausibilityWarnings.join(' | '),
    profileInvolvementPlausibilityWarnings: soft.profileInvolvementPlausibilityWarnings.join(' | '),
    excessiveUnableToAssessWarnings: soft.excessiveUnableToAssessWarnings.join(' | '),

    suspiciousResponsePatternFlags: pattern.suspiciousResponsePatternFlags.join(' | '),

    hardFlagFamilies: hardFamilyCount,
    softFlagFamilies: softFamilyCount,
    patternFlagFamilies: patternFamilyCount,
    totalFlagFamilies: hardFamilyCount + softFamilyCount + patternFamilyCount,
    totalFlagMessages: totalMessageCount,

    analysisState: decision.analysisState,
    primaryInclusion: decision.primaryInclusion,
    recommendedHandling: decision.recommendedHandling,
    processingNote: 'Derived quality-control indicators written to a separate sheet.'
  };
}

function getEligibilityRoutingDecision_(byQuestionId) {
  const eligibility = getResponseValueByQuestionId_(byQuestionId, 'Q02');

  if (eligibility === 'No') {
    return {
      analysisState: 'Ineligible - routed to Section 19',
      primaryInclusion: 'No',
      recommendedHandling: 'Exclude from eligible-response analysis; report only as an eligibility-screening count.',
      processingNote: 'Q02=No routed the respondent to Section 19; no post-eligibility survey modules were displayed.'
    };
  }

  return null;
}

function buildEarlyQualityResult_(formResponse, rowNumberOpt, decision) {
  return {
    rowNumber: rowNumberOpt || getFormResponseRowNumber_(formResponse),
    timestamp: formResponse.getTimestamp(),
    respondentEmail: safeGetEmail_(formResponse),

    attentionChecksDisplayed: 0,
    attentionChecksPassed: 0,
    attentionChecksFailed: 0,
    attentionPassRate: '',
    failedDetail: '',

    exclusiveOptionContradictions: '',
    comparisonEligibilityViolations: '',
    directComparisonContentViolations: '',
    hybridCombinationConsistencyViolations: '',
    hybridReferenceContributionScopeViolations: '',
    validationPracticeContradictions: '',

    recommendationScopeWarnings: '',
    hybridBaseApproachScopeWarnings: '',
    durationMaturityPlausibilityWarnings: '',
    governancePolicyPlausibilityWarnings: '',
    profileInvolvementPlausibilityWarnings: '',
    excessiveUnableToAssessWarnings: '',

    suspiciousResponsePatternFlags: '',

    hardFlagFamilies: 0,
    softFlagFamilies: 0,
    patternFlagFamilies: 0,
    totalFlagFamilies: 0,
    totalFlagMessages: 0,

    analysisState: decision.analysisState,
    primaryInclusion: decision.primaryInclusion,
    recommendedHandling: decision.recommendedHandling,
    processingNote: decision.processingNote
  };
}

/**
 * Lighter decision policy:
 * - Hard consistency families can remove a response from the primary dataset.
 * - Soft/scope and pattern-only flags remain retainable and are handled through
 *   sensitivity analysis rather than automatic exclusion.
 * - Recommendations that exceed declared experience are warnings only.
 */
function determineQualityState_(input) {
  const checksDisplayed = input.checksDisplayed || 0;
  const checksFailed = input.checksFailed || 0;
  const hardFamilyCount = input.hardFamilyCount || 0;
  const softFamilyCount = input.softFamilyCount || 0;
  const patternFamilyCount = input.patternFamilyCount || 0;
  const patternMessageCount = input.patternMessageCount || 0;

  if (checksFailed === 0 && hardFamilyCount === 0 && softFamilyCount === 0 && patternFamilyCount === 0) {
    return {
      analysisState: 'Retain',
      primaryInclusion: 'Yes',
      recommendedHandling: 'Use in primary analysis.'
    };
  }

  if (checksDisplayed > 0 && checksFailed >= 2) {
    return {
      analysisState: 'Exclusion candidate - repeated attention-check failures',
      primaryInclusion: 'No',
      recommendedHandling: 'Exclude from primary analysis; include only in full stress-test sensitivity scenario if reported.'
    };
  }

  if (hardFamilyCount >= 3) {
    return {
      analysisState: 'Exclusion candidate - multiple high-severity consistency families',
      primaryInclusion: 'No',
      recommendedHandling: 'Exclude from primary analysis; include only in full stress-test sensitivity scenario if reported.'
    };
  }

  if (checksFailed === 1 && hardFamilyCount > 0) {
    return {
      analysisState: 'QC-flagged non-primary - attention failure plus high-severity consistency flag',
      primaryInclusion: 'No',
      recommendedHandling: 'Do not use in primary analysis; reintroduce only in predefined sensitivity scenarios.'
    };
  }

  if (hardFamilyCount > 0) {
    return {
      analysisState: 'QC-flagged non-primary - high-severity consistency/scope flag',
      primaryInclusion: 'No',
      recommendedHandling: 'Do not use in primary analysis; reintroduce only in predefined sensitivity scenarios.'
    };
  }

  if (checksFailed === 1) {
    return {
      analysisState: 'Retain - flag for sensitivity analysis',
      primaryInclusion: 'Yes',
      recommendedHandling: 'Use in primary analysis; report exact-retain-only sensitivity scenario.'
    };
  }

  if (patternMessageCount >= 3) {
    return {
      analysisState: 'Retain - pattern flag for sensitivity analysis',
      primaryInclusion: 'Yes',
      recommendedHandling: 'Use in primary analysis, but test robustness with pattern-flagged responses removed.'
    };
  }

  if (softFamilyCount > 0 || patternFamilyCount > 0) {
    return {
      analysisState: 'Retain - soft QC flag for sensitivity analysis',
      primaryInclusion: 'Yes',
      recommendedHandling: 'Use in primary analysis; use module-level or item-level exclusions where the flagged cell is directly involved.'
    };
  }

  return {
    analysisState: 'Retain - flag for sensitivity analysis',
    primaryInclusion: 'Yes',
    recommendedHandling: 'Use in primary analysis; verify robustness through sensitivity analysis.'
  };
}

function buildResponseIndexByQuestionId_(formResponse) {
  const byQuestionId = {};

  formResponse.getItemResponses().forEach(itemResponse => {
    const questionId = extractQuestionIdFromTitle_(itemResponse.getItem().getTitle());
    if (!questionId) return;

    byQuestionId[questionId] = itemResponse;
  });

  return byQuestionId;
}

function getAttentionCheckResults_(byQuestionId) {
  const failedChecks = [];
  let checksDisplayed = 0;

  getAttentionChecks_().forEach(check => {
    const itemResponse = byQuestionId[check.questionId];
    if (!itemResponse) return;

    checksDisplayed++;
    const rowValues = getResponseValue_(itemResponse);
    const actual = ((rowValues && rowValues[check.rowIndex]) || '').toString().trim();

    if (normaliseQcText_(actual) !== normaliseQcText_(check.expectedAnswer)) {
      failedChecks.push(
        formatQuestionReference_(check.questionId) +
        ' expected "' + check.expectedAnswer + '", got "' + (actual || '-') + '"'
      );
    }
  });

  return {
    checksDisplayed: checksDisplayed,
    failedChecks: failedChecks
  };
}

function getExclusivityViolations_(byQuestionId) {
  const violations = [];

  getExclusivityRules_().forEach(rule => {
    const itemResponse = byQuestionId[rule.questionId];
    if (!itemResponse) return;

    const selectedRaw = getResponseValue_(itemResponse);
    const selected = Array.isArray(selectedRaw) ? selectedRaw.filter(Boolean) : [];
    if (selected.length <= 1) return;

    const selectedExclusive = selected.filter(value =>
      rule.exclusiveOptions.some(option => normaliseQcText_(option) === normaliseQcText_(value))
    );

    if (selectedExclusive.length > 0) {
      violations.push(
        formatQuestionReference_(rule.questionId) +
        ' combines exclusive option(s) [' + selectedExclusive.join(', ') + '] with other option(s): ' +
        selected.join(' + ')
      );
    }
  });

  return violations;
}

function getComparisonEligibilityViolations_(byQuestionId) {
  const violations = [];
  const comparisonGateway = getResponseValueByQuestionId_(byQuestionId, 'Q85');
  const selectedRaw = getResponseValueByQuestionId_(byQuestionId, 'Q86');
  const selected = Array.isArray(selectedRaw) ? selectedRaw : [];
  const directlyUsedApproaches = getDirectlyUsedBaseApproaches_(byQuestionId);

  if (comparisonGateway === 'Yes' && directlyUsedApproaches.length < 2) {
    violations.push('Q85 = Yes, but fewer than two base approaches have personal-use evidence.');
  }

  if (comparisonGateway === 'Yes' && selected.length < 2) {
    violations.push('Q85 = Yes, but Q86 contains fewer than two selected base approaches.');
  }

  if (comparisonGateway === 'Yes') {
    selected.forEach(approach => {
      if (directlyUsedApproaches.indexOf(approach) === -1) {
        violations.push('Q86 includes ' + approach + ' without personal-use evidence.');
      }
    });
  }

  if (comparisonGateway && comparisonGateway !== 'Yes' && selected.length > 0) {
    violations.push('Q86 was answered even though Q85 was not Yes.');
  }

  return violations;
}

function getDirectComparisonContentViolations_(byQuestionId) {
  const violations = [];
  const comparisonGateway = getResponseValueByQuestionId_(byQuestionId, 'Q85');
  const selectedRaw = getResponseValueByQuestionId_(byQuestionId, 'Q86');
  const selected = Array.isArray(selectedRaw) ? selectedRaw : [];

  const detailedQuestions = ['Q87', 'Q88', 'Q89', 'Q90', 'Q91'];
  if (comparisonGateway && comparisonGateway !== 'Yes') {
    detailedQuestions.forEach(questionId => {
      if (hasSubstantiveResponse_(getResponseValueByQuestionId_(byQuestionId, questionId))) {
        violations.push(formatQuestionReference_(questionId) + ' was answered even though Q85 was not Yes.');
      }
    });
    return violations;
  }

  if (comparisonGateway !== 'Yes') return violations;

  const selectedColumns = selected.map(label => {
    if (label === 'A1 Traditional') return 'A1 Traditional';
    if (label === 'A2 LCNC') return 'A2 LCNC';
    if (label === 'A3 GenAI-assisted') return 'A3 GenAI';
    return null;
  }).filter(Boolean);

  const allowedColumns = selectedColumns.concat([
    'No meaningful difference',
    'Context-dependent',
    'Cannot compare'
  ]);

  ['Q87', 'Q88'].forEach(questionId => {
    const values = getResponseValueByQuestionId_(byQuestionId, questionId);
    if (!Array.isArray(values)) return;

    values.forEach((value, index) => {
      if (!value || allowedColumns.indexOf(value) !== -1) return;
      violations.push(
        formatQuestionReference_(questionId) + ' row ' + (index + 1) +
        ' selects "' + value + '" although it is not among the approaches selected in Q86.'
      );
    });
  });

  return violations;
}

function getRecommendationScopeWarnings_(byQuestionId) {
  const warnings = [];
  const comparisonGateway = getResponseValueByQuestionId_(byQuestionId, 'Q85');
  const selectedRaw = getResponseValueByQuestionId_(byQuestionId, 'Q86');
  const selectedDirectComparison = Array.isArray(selectedRaw) ? selectedRaw : [];
  const observedBaseComponents = getObservedOrUsedBaseComponents_(byQuestionId);

  const contextStrategyValues = getResponseValueByQuestionId_(byQuestionId, 'Q89');
  if (comparisonGateway === 'Yes' && Array.isArray(contextStrategyValues)) {
    contextStrategyValues.forEach((strategy, index) => {
      const required = getRequiredComponentsForStrategy_(strategy);
      if (!required.length) return;

      const missingFromDirectComparison = required.filter(component =>
        selectedDirectComparison.indexOf(componentToBaseLabel_(component)) === -1
      );
      if (missingFromDirectComparison.length > 0) {
        warnings.push(
          'Q89 row ' + (index + 1) + ' recommends "' + strategy +
          '" beyond the respondent\'s Q86 direct-comparison scope: ' +
          missingFromDirectComparison.join(', ') +
          '. Treat this cell as contextual/scope-limited rather than direct comparative evidence.'
        );
      }
    });
  }

  const finalRecommendation = getResponseValueByQuestionId_(byQuestionId, 'Q98');
  const requiredFinal = getRequiredComponentsForStrategy_(finalRecommendation);
  if (requiredFinal.length > 0) {
    const missingEvidence = requiredFinal.filter(component =>
      observedBaseComponents.indexOf(component) === -1 &&
      !hasHybridEvidenceSupportingStrategy_(byQuestionId, finalRecommendation)
    );
    if (missingEvidence.length > 0) {
      warnings.push(
        'Q98 recommends "' + finalRecommendation +
        '" although declared use/observation evidence does not cover component(s): ' +
        missingEvidence.join(', ') +
        '. Keep as respondent opinion, but do not use as direct experience-supported recommendation.'
      );
    }
  }

  return warnings;
}

function getHybridCombinationConsistencyViolations_(byQuestionId) {
  const violations = [];
  const evidence = buildHybridCombinationEvidence_(byQuestionId, violations);
  const selectedCombination = getResponseValueByQuestionId_(byQuestionId, 'Q69');

  getHybridCombinations_().forEach(combination => {
    const item = evidence[combination];
    if (!item) return;

    if (item.used.length > 0 && item.notUsed.length > 0) {
      violations.push(
        'Hybrid grid inconsistency for "' + combination + '": used/observed in ' +
        item.used.join(', ') + ', but marked as not used/not observed in ' + item.notUsed.join(', ') + '.'
      );
    }
  });

  if (getHybridCombinations_().indexOf(selectedCombination) !== -1) {
    const selectedEvidence = evidence[selectedCombination];
    if (!selectedEvidence || selectedEvidence.used.length === 0) {
      violations.push(
        'Q69 selects "' + selectedCombination +
        '" for detailed evaluation, but Q63-Q68 do not report that combination as used or observed.'
      );
    }
  }

  const hybridGateway = getResponseValueByQuestionId_(byQuestionId, 'Q62');
  const directOrObservedAnswers = getExperienceOptions_().slice(0, 3);
  const anyHybridReported = getHybridCombinations_().some(combination =>
    evidence[combination] && evidence[combination].used.length > 0
  );

  if (directOrObservedAnswers.indexOf(hybridGateway) !== -1 && !anyHybridReported) {
    violations.push(
      'Q62 reports direct use or close observation of a hybrid strategy, but Q63-Q68 do not report any H1-H4 combination as used or observed.'
    );
  }

  return deduplicateStrings_(violations);
}

function buildHybridCombinationEvidence_(byQuestionId, violations) {
  const evidence = {};
  getHybridCombinations_().forEach(combination => {
    evidence[combination] = {used: [], notUsed: [], unknown: []};
  });

  QC_HYBRID_SINGLE_SELECT_GRID_QUESTIONS.forEach(questionId => {
    const rowValues = getResponseValueByQuestionId_(byQuestionId, questionId);
    if (!Array.isArray(rowValues)) return;

    getHybridCombinations_().forEach((combination, rowIndex) => {
      const rowAnswer = String(rowValues[rowIndex] || '').trim();
      if (rowAnswer === QC_HYBRID_NOT_USED_LABEL) {
        evidence[combination].notUsed.push(formatQuestionReference_(questionId));
      } else if (QC_HYBRID_UNKNOWN_LABELS.indexOf(rowAnswer) !== -1) {
        evidence[combination].unknown.push(formatQuestionReference_(questionId));
      } else {
        evidence[combination].used.push(formatQuestionReference_(questionId));
      }
    });
  });

  QC_HYBRID_CHECKBOX_GRID_QUESTIONS.forEach(questionId => {
    const rowValues = getResponseValueByQuestionId_(byQuestionId, questionId);
    if (!Array.isArray(rowValues)) return;

    getHybridCombinations_().forEach((combination, rowIndex) => {
      const rowSelections = Array.isArray(rowValues[rowIndex])
        ? rowValues[rowIndex].filter(Boolean)
        : [];
      const hasNotUsed = rowSelections.indexOf(QC_HYBRID_NOT_USED_LABEL) !== -1;
      const substantiveSelections = rowSelections.filter(value => value !== QC_HYBRID_NOT_USED_LABEL);

      if (hasNotUsed && substantiveSelections.length > 0) {
        violations.push(
          formatQuestionReference_(questionId) + ' selects "' + QC_HYBRID_NOT_USED_LABEL +
          '" together with substantive options for "' + combination + '".'
        );
      }

      if (hasNotUsed && substantiveSelections.length === 0) {
        evidence[combination].notUsed.push(formatQuestionReference_(questionId));
      } else if (substantiveSelections.length > 0) {
        evidence[combination].used.push(formatQuestionReference_(questionId));
      } else {
        evidence[combination].unknown.push(formatQuestionReference_(questionId));
      }
    });
  });

  return evidence;
}

function getHybridReferenceContributionViolations_(byQuestionId) {
  const violations = [];
  const selectedCombination = getResponseValueByQuestionId_(byQuestionId, 'Q69');
  const reference = getResponseValueByQuestionId_(byQuestionId, 'Q79');
  const effects = getResponseValueByQuestionId_(byQuestionId, 'Q80');
  const contributions = getResponseValueByQuestionId_(byQuestionId, 'Q81');

  const noReferenceOptions = [
    'No single approach is an appropriate reference',
    'Unable to identify a reference'
  ];
  const noReferenceSelected = noReferenceOptions.indexOf(reference) !== -1;

  if (noReferenceSelected && hasSubstantiveGridValues_(effects, ['Unable to assess'])) {
    violations.push('Q80 contains substantive effects although Q79 identifies no usable single-approach reference.');
  }

  if (selectedCombination === 'Unable to determine' && reference && noReferenceOptions.indexOf(reference) === -1) {
    violations.push('Q69 is unable to determine a focal hybrid combination, but Q79 selects a concrete single-approach reference.');
  }

  if (getHybridCombinations_().indexOf(selectedCombination) === -1) {
    return deduplicateStrings_(violations);
  }

  const components = getHybridComponentsByCombination_()[selectedCombination] || [];
  const allowedReferences = components.map(componentToHybridReference_).concat(noReferenceOptions);

  if (reference && allowedReferences.indexOf(reference) === -1) {
    violations.push(
      'Q79 selects "' + reference + '"; this is not a valid single-approach reference for ' + selectedCombination + '.'
    );
  }

  const allowedContributions = components.map(componentToContributionLabel_).concat([
    'Mainly the combination itself',
    'Unable to assess'
  ]);

  const contributionValues = Array.isArray(contributions) ? contributions : [];
  contributionValues.forEach((value, index) => {
    if (!value || allowedContributions.indexOf(value) !== -1) return;
    violations.push(
      'Q81 row ' + (index + 1) + ' attributes contribution to "' + value +
      '", which is not part of ' + selectedCombination + '.'
    );
  });

  return deduplicateStrings_(violations);
}

function getHybridBaseApproachWarnings_(byQuestionId) {
  const warnings = [];
  const hybridGateway = getResponseValueByQuestionId_(byQuestionId, 'Q62');
  const selectedCombination = getResponseValueByQuestionId_(byQuestionId, 'Q69');
  const personalUseAnswers = getExperienceOptions_().slice(0, 2);
  const directOrObservedAnswers = getExperienceOptions_().slice(0, 3);
  const baseGateways = getBaseGatewayValues_(byQuestionId);

  const personallyUsedBaseComponents = Object.keys(baseGateways).filter(component =>
    personalUseAnswers.indexOf(baseGateways[component]) !== -1
  );

  if (personalUseAnswers.indexOf(hybridGateway) !== -1 && personallyUsedBaseComponents.length < 2) {
    warnings.push(
      'Q62 reports personal use of a hybrid strategy, but fewer than two base approaches have personal-use evidence. Treat hybrid detail as hybrid-level evidence unless component-level claims are separately supported.'
    );
  }

  if (getHybridCombinations_().indexOf(selectedCombination) !== -1) {
    const components = getHybridComponentsByCombination_()[selectedCombination] || [];
    const missing = components.filter(component =>
      directOrObservedAnswers.indexOf(baseGateways[component]) === -1
    );
    if (missing.length > 0) {
      warnings.push(
        'Q69 selects ' + selectedCombination +
        ', but the base gateway(s) do not independently report direct use or close observation for: ' +
        missing.join(', ') +
        '. Avoid using this response for component-level base-approach claims without sensitivity checks.'
      );
    }
  }

  return warnings;
}

function getDurationMaturityWarnings_(byQuestionId) {
  const warnings = [];
  const experience = getResponseValueByQuestionId_(byQuestionId, 'Q04');
  const maxDuration = getMaxDurationIndexForExperience_(experience);
  const maxMaturity = getMaxMaturityIndexForExperience_(experience);

  [
    {label: 'A1', duration: 'Q13', maturity: 'Q14'},
    {label: 'A2', duration: 'Q29', maturity: 'Q30'},
    {label: 'A3', duration: 'Q47', maturity: 'Q48'}
  ].forEach(item => {
    checkDurationValue_(
      warnings,
      item.label,
      item.duration,
      getResponseValueByQuestionId_(byQuestionId, item.duration),
      maxDuration,
      experience
    );
    checkMaturityValue_(
      warnings,
      item.label,
      item.maturity,
      getResponseValueByQuestionId_(byQuestionId, item.maturity),
      maxMaturity,
      experience
    );
  });

  const hybridDurations = getResponseValueByQuestionId_(byQuestionId, 'Q64');
  if (Array.isArray(hybridDurations)) {
    hybridDurations.forEach((value, index) => {
      checkDurationValue_(
        warnings,
        'A4 ' + (getHybridCombinations_()[index] || 'row ' + (index + 1)),
        'Q64',
        value,
        maxDuration,
        experience
      );
    });
  }

  const hybridMaturities = getResponseValueByQuestionId_(byQuestionId, 'Q65');
  if (Array.isArray(hybridMaturities)) {
    hybridMaturities.forEach((value, index) => {
      checkMaturityValue_(
        warnings,
        'A4 ' + (getHybridCombinations_()[index] || 'row ' + (index + 1)),
        'Q65',
        value,
        maxMaturity,
        experience
      );
    });
  }

  return warnings;
}

function getValidationPracticeContradictions_(byQuestionId) {
  const violations = [];

  [
    {label: 'A1', maturity: 'Q14', frequency: 'Q21', practices: 'Q22'},
    {label: 'A2', maturity: 'Q30', frequency: 'Q37', practices: 'Q38'},
    {label: 'A3', maturity: 'Q48', frequency: 'Q56', practices: 'Q57'},
    {label: 'A4', maturity: null, frequency: 'Q73', practices: 'Q74'}
  ].forEach(check => {
    const frequency = getResponseValueByQuestionId_(byQuestionId, check.frequency);
    const practicesRaw = getResponseValueByQuestionId_(byQuestionId, check.practices);
    const practices = Array.isArray(practicesRaw) ? practicesRaw.filter(Boolean) : practicesRaw ? [practicesRaw] : [];

    if (!frequency && practices.length === 0) return;

    if (frequency === 'Never' && practices.length > 0 && !(practices.length === 1 && practices[0] === 'No formal validation')) {
      violations.push(check.label + ' validation frequency is Never, but validation practices are substantive: ' + practices.join(' + ') + '.');
    }

    // Knowing which practices are used does not imply knowing how frequently
    // they are applied. This combination is therefore compatible and must not
    // be treated as a high-severity contradiction.
    //if (frequency === 'I do not know' && practices.length > 0 && !(practices.length === 1 && practices[0] === 'I do not know')) {
    //  violations.push(check.label + ' validation frequency is I do not know, but practices are specified: ' + practices.join(' + ') + '.');
    //}

    if (practices.indexOf('No formal validation') !== -1 && practices.length > 1) {
      violations.push(check.label + ' combines "No formal validation" with other validation practices.');
    }

    if (practices.indexOf('I do not know') !== -1 && practices.length > 1) {
      violations.push(check.label + ' combines "I do not know" with other validation practices.');
    }

    if (frequency === 'The artefacts are not accepted or deployed' && check.maturity) {
      const maturity = getResponseValueByQuestionId_(byQuestionId, check.maturity);
      if (maturity === 'Regular use in production' || maturity === 'Production use for more than one year') {
        violations.push(
          check.label + ' says artefacts are not accepted/deployed, but maturity is "' + maturity + '".'
        );
      }
    }
  });

  return violations;
}

function getGovernancePolicyWarnings_(byQuestionId) {
  const warnings = [];
  const guidanceRaw = getResponseValueByQuestionId_(byQuestionId, 'Q92');
  const controlsRaw = getResponseValueByQuestionId_(byQuestionId, 'Q93');
  const sensitiveRaw = getResponseValueByQuestionId_(byQuestionId, 'Q94');

  const guidance = Array.isArray(guidanceRaw) ? guidanceRaw : [];
  const controls = Array.isArray(controlsRaw) ? controlsRaw : controlsRaw ? [controlsRaw] : [];
  const sensitive = Array.isArray(sensitiveRaw) ? sensitiveRaw : sensitiveRaw ? [sensitiveRaw] : [];

  const a2Guidance = guidance[1] || '';
  const a3Guidance = guidance[2] || '';
  const a4Guidance = guidance[3] || '';

  const noFormalControl = controls.indexOf('No formal control') !== -1;
  const noSensitiveRule = sensitive.indexOf('No formal rule exists') !== -1;
  const strictSensitive =
    sensitive.indexOf('Such data is prohibited in external tools') !== -1 ||
    sensitive.indexOf('Only approved enterprise tools may be used') !== -1 ||
    sensitive.indexOf('Locally hosted or private models/platforms are used') !== -1;

  if ((a2Guidance === 'Clear formal policies' || a3Guidance === 'Clear formal policies' || a4Guidance === 'Clear formal policies') && noFormalControl) {
    warnings.push('Q92 reports clear formal policies, but Q93 reports no formal control.');
  }

  if ((a3Guidance === 'Clear formal policies' || a4Guidance === 'Clear formal policies') && noSensitiveRule) {
    warnings.push('Q92 reports clear formal policies for GenAI/hybrid, but Q94 reports no formal rule for sensitive data.');
  }

  if (strictSensitive && noFormalControl) {
    warnings.push('Q94 reports strict sensitive-data restrictions, but Q93 reports no formal control.');
  }

  return warnings;
}

function getProfileInvolvementWarnings_(byQuestionId) {
  const warnings = [];
  const role = getResponseValueByQuestionId_(byQuestionId, 'Q03');
  const experience = getResponseValueByQuestionId_(byQuestionId, 'Q04');
  const programming = getResponseValueByQuestionId_(byQuestionId, 'Q05');
  const involvementRaw = getResponseValueByQuestionId_(byQuestionId, 'Q06');
  const involvement = Array.isArray(involvementRaw) ? involvementRaw : involvementRaw ? [involvementRaw] : [];

  if (role === 'Student with practical software-project experience' && ['6 to 10 years', 'More than 10 years'].indexOf(experience) !== -1) {
    warnings.push('Student profile reports unusually high software-development experience: ' + experience + '.');
  }

  if (role === 'Citizen developer' && programming === 'Strong programming background') {
    warnings.push('Citizen-developer profile reports a strong programming background; treat role classification cautiously.');
  }

  const exclusiveInvolvement = ['I am not involved in these decisions or uses', 'Prefer not to say'];
  const hasExclusiveInvolvement = involvement.some(value => exclusiveInvolvement.indexOf(value) !== -1);
  if (hasExclusiveInvolvement && involvement.length > 1) {
    warnings.push('Q06 combines non-involvement/prefer-not-to-say with other involvement roles.');
  }

  const notInvolved = involvement.some(value => /not involved/i.test(String(value || '')));
  if (notInvolved) {
    const personalUseAnswers = getExperienceOptions_().slice(0, 2);
    [
      {label: 'A1', qid: 'Q10'},
      {label: 'A2', qid: 'Q26'},
      {label: 'A3', qid: 'Q44'},
      {label: 'A4', qid: 'Q62'}
    ].forEach(item => {
      const value = getResponseValueByQuestionId_(byQuestionId, item.qid);
      if (personalUseAnswers.indexOf(value) !== -1) {
        warnings.push('Q06 says the respondent is not involved, but ' + item.label + ' reports personal use.');
      }
    });

    if (getResponseValueByQuestionId_(byQuestionId, 'Q85') === 'Yes') {
      warnings.push('Q06 says the respondent is not involved, but Q85 reports direct comparison capability.');
    }
  }

  return warnings;
}

function getExcessiveUnableToAssessWarnings_(byQuestionId) {
  const warnings = [];
  const personalUseAnswers = getExperienceOptions_().slice(0, 2);

  [
    {label: 'A1', gateway: 'Q10', grids: ['Q18', 'Q19', 'Q20']},
    {label: 'A2', gateway: 'Q26', grids: ['Q34', 'Q35', 'Q36']},
    {label: 'A3', gateway: 'Q44', grids: ['Q52', 'Q53', 'Q54']},
    {label: 'A4', gateway: 'Q62', grids: ['Q70', 'Q71', 'Q72', 'Q77', 'Q80', 'Q81']}
  ].forEach(check => {
    const gateway = getResponseValueByQuestionId_(byQuestionId, check.gateway);
    if (personalUseAnswers.indexOf(gateway) === -1) return;

    let total = 0;
    let unable = 0;

    check.grids.forEach(qid => {
      const values = getResponseValueByQuestionId_(byQuestionId, qid);
      if (!Array.isArray(values)) return;
      values.forEach(value => {
        if (Array.isArray(value)) return;
        const text = String(value || '').trim();
        if (!text) return;
        total++;
        if (text === 'Unable to assess') unable++;
      });
    });

    if (total >= 8 && unable / total >= 0.80) {
      warnings.push(
        check.label + ' reports personal use but has a high share of "Unable to assess" answers: ' +
        unable + '/' + total + '.'
      );
    }
  });

  return warnings;
}

function getSuspiciousResponsePatternFlags_(byQuestionId) {
  const flags = [];

  Object.keys(byQuestionId).forEach(questionId => {
    const itemResponse = byQuestionId[questionId];
    const response = getResponseValue_(itemResponse);
    if (!Array.isArray(response)) return;
    if (response.length < 6) return;
    if (Array.isArray(response[0])) return; // checkbox grid; not suitable for straight-lining test.

    const rows = getGridRowsSafely_(itemResponse);
    const values = response
      .map((value, index) => ({value: String(value || '').trim(), index: index}))
      .filter(item => item.value)
      .filter(item => !rows[item.index] || !/Attention check/i.test(rows[item.index]));

    if (values.length < 6) return;

    const counts = {};
    values.forEach(item => {
      counts[item.value] = (counts[item.value] || 0) + 1;
    });

    const keys = Object.keys(counts);
    if (keys.length === 0) return;

    const dominant = keys.reduce((best, key) => counts[key] > counts[best] ? key : best, keys[0]);
    const ratio = counts[dominant] / values.length;

    if (ratio === 1) {
      flags.push(
        formatQuestionReference_(questionId) +
        ' has straight-lining: all substantive grid rows = "' + dominant + '".'
      );
    } else if (values.length >= 10 && ratio >= 0.90) {
      flags.push(
        formatQuestionReference_(questionId) +
        ' has near-straight-lining: ' + Math.round(ratio * 100) +
        '% of substantive grid rows = "' + dominant + '".'
      );
    }
  });

  return flags;
}

function getDirectlyUsedBaseApproaches_(byQuestionId) {
  const personalUseAnswers = getExperienceOptions_().slice(0, 2);
  const gateways = {
    'A1 Traditional': getResponseValueByQuestionId_(byQuestionId, 'Q10'),
    'A2 LCNC': getResponseValueByQuestionId_(byQuestionId, 'Q26'),
    'A3 GenAI-assisted': getResponseValueByQuestionId_(byQuestionId, 'Q44')
  };

  return Object.keys(gateways).filter(label => personalUseAnswers.indexOf(gateways[label]) !== -1);
}

function getObservedOrUsedBaseComponents_(byQuestionId) {
  const directOrObservedAnswers = getExperienceOptions_().slice(0, 3);
  const gateways = getBaseGatewayValues_(byQuestionId);
  return Object.keys(gateways).filter(component => directOrObservedAnswers.indexOf(gateways[component]) !== -1);
}

function getBaseGatewayValues_(byQuestionId) {
  return {
    A1: getResponseValueByQuestionId_(byQuestionId, 'Q10'),
    A2: getResponseValueByQuestionId_(byQuestionId, 'Q26'),
    A3: getResponseValueByQuestionId_(byQuestionId, 'Q44')
  };
}

function getRequiredComponentsForStrategy_(strategy) {
  const map = {
    'Primarily A1 Traditional': ['A1'],
    'Primarily A1 Traditional development': ['A1'],
    'Primarily A2 LCNC': ['A2'],
    'Primarily A3 GenAI-assisted': ['A3'],
    'Primarily A3 GenAI-assisted development': ['A3'],
    'H1: Traditional development + GenAI': ['A1', 'A3'],
    'H2: Traditional development + LCNC': ['A1', 'A2'],
    'H3: LCNC + GenAI': ['A2', 'A3'],
    'H4: Traditional development + LCNC + GenAI': ['A1', 'A2', 'A3']
  };
  return map[strategy] || [];
}

function hasHybridEvidenceSupportingStrategy_(byQuestionId, strategy) {
  if (getHybridCombinations_().indexOf(strategy) === -1) return false;
  const evidence = buildHybridCombinationEvidence_(byQuestionId, []);
  return evidence[strategy] && evidence[strategy].used.length > 0;
}

function componentToBaseLabel_(component) {
  if (component === 'A1') return 'A1 Traditional';
  if (component === 'A2') return 'A2 LCNC';
  if (component === 'A3') return 'A3 GenAI-assisted';
  return component;
}

function componentToHybridReference_(component) {
  if (component === 'A1') return 'A1 Traditional development alone';
  if (component === 'A2') return 'A2 LCNC alone';
  if (component === 'A3') return 'A3 GenAI-assisted development alone';
  return '';
}

function componentToContributionLabel_(component) {
  if (component === 'A1') return 'Mainly traditional development';
  if (component === 'A2') return 'Mainly LCNC';
  if (component === 'A3') return 'Mainly GenAI';
  return '';
}

function getHybridComponentsByCombination_() {
  const map = {};
  map['H1: Traditional development + GenAI'] = ['A1', 'A3'];
  map['H2: Traditional development + LCNC'] = ['A1', 'A2'];
  map['H3: LCNC + GenAI'] = ['A2', 'A3'];
  map['H4: Traditional development + LCNC + GenAI'] = ['A1', 'A2', 'A3'];
  return map;
}

function getMaxDurationIndexForExperience_(experience) {
  if (experience === 'Less than 1 year') return 1;
  if (experience === '1 to 2 years') return 2;
  if (experience === '3 to 5 years') return 3;
  if (experience === '6 to 10 years') return 4;
  if (experience === 'More than 10 years') return 4;
  if (experience === 'No professional experience, but practical academic/project experience') return 2;
  return 4;
}

function getMaxMaturityIndexForExperience_(experience) {
  if (experience === 'Less than 1 year') return 2;
  if (experience === '1 to 2 years') return 4;
  if (experience === '3 to 5 years') return 5;
  if (experience === '6 to 10 years') return 5;
  if (experience === 'More than 10 years') return 5;
  if (experience === 'No professional experience, but practical academic/project experience') return 2;
  return 5;
}

function checkDurationValue_(warnings, label, questionId, value, maxDuration, experience) {
  const durationOptions = [
    'Less than 3 months',
    '3 to 11 months',
    '1 to 2 years',
    '3 to 5 years',
    'More than 5 years'
  ];
  const index = durationOptions.indexOf(value);
  if (index !== -1 && index > maxDuration) {
    warnings.push(
      formatQuestionReference_(questionId) + ' ' + label +
      ' duration "' + value + '" exceeds reported overall experience "' + experience + '".'
    );
  }
}

function checkMaturityValue_(warnings, label, questionId, value, maxMaturity, experience) {
  const maturityOptions = [
    'Learning or demonstration only',
    'Prototype or proof of concept',
    'Pilot with a limited group',
    'Limited use in production',
    'Regular use in production',
    'Production use for more than one year'
  ];
  const index = maturityOptions.indexOf(value);
  if (index !== -1 && index > maxMaturity) {
    warnings.push(
      formatQuestionReference_(questionId) + ' ' + label +
      ' maturity "' + value + '" exceeds reported overall experience "' + experience + '".'
    );
  }
}

function hasSubstantiveGridValues_(values, nonSubstantiveValues) {
  if (!Array.isArray(values)) return false;
  const nonSubstantive = nonSubstantiveValues || [];
  return values.some(value => {
    if (!value) return false;
    return nonSubstantive.indexOf(value) === -1;
  });
}

function hasSubstantiveResponse_(value) {
  if (value === null || value === undefined || value === '') return false;
  if (Array.isArray(value)) return value.some(item => hasSubstantiveResponse_(item));
  return String(value || '').trim() !== '';
}

function getResponseValueByQuestionId_(byQuestionId, questionId) {
  return getResponseValue_(byQuestionId[questionId]);
}

function getResponseValue_(itemResponse) {
  return itemResponse ? itemResponse.getResponse() : null;
}

function getGridRowsSafely_(itemResponse) {
  try {
    const item = itemResponse.getItem();
    if (item && item.asGridItem) return item.asGridItem().getRows() || [];
  } catch (err) {
    // Not a regular grid item.
  }

  try {
    const item = itemResponse.getItem();
    if (item && item.asCheckboxGridItem) return item.asCheckboxGridItem().getRows() || [];
  } catch (err2) {
    // Not a checkbox grid item.
  }

  return [];
}

function countNonEmptyFamilies_(families) {
  return Object.keys(families).filter(key => Array.isArray(families[key]) && families[key].length > 0).length;
}

function countFlagMessages_(families) {
  return Object.keys(families).reduce((total, key) => {
    return total + (Array.isArray(families[key]) ? families[key].length : 0);
  }, 0);
}

function deduplicateStrings_(items) {
  const seen = {};
  const result = [];
  items.forEach(item => {
    const key = String(item || '').trim();
    if (!key || seen[key]) return;
    seen[key] = true;
    result.push(item);
  });
  return result;
}

function getExperienceOptions_() {
  if (typeof EXPERIENCE_OPTIONS !== 'undefined') return EXPERIENCE_OPTIONS;
  return [
    'I have personally used it during the last 12 months',
    'I have personally used it, but not during the last 12 months',
    'I have closely observed its use in my team or organisation',
    'I only have theoretical or general familiarity with it',
    'I have no familiarity or experience with it'
  ];
}

function getHybridCombinations_() {
  if (typeof HYBRID_COMBINATIONS !== 'undefined') return HYBRID_COMBINATIONS;
  return [
    'H1: Traditional development + GenAI',
    'H2: Traditional development + LCNC',
    'H3: LCNC + GenAI',
    'H4: Traditional development + LCNC + GenAI'
  ];
}

function extractQuestionIdFromTitle_(title) {
  const match = /^(Q\d+)\.\s/.exec(title || '');
  return match ? match[1] : null;
}

function formatQuestionReference_(questionId) {
  return questionId;
}

function normaliseQcText_(value) {
  return String(value || '').trim().toLowerCase();
}

function getAttentionChecks_() {
  const checks = [];
  if (typeof SURVEY_CONFIG === 'undefined' || !SURVEY_CONFIG.sections) return checks;

  SURVEY_CONFIG.sections.forEach(section => {
    section.questions.forEach(question => {
      if (question.type !== 'grid' || !question.rows) return;

      question.rows.forEach((row, rowIndex) => {
        if (!/Attention check/i.test(row)) return;
        const match = /"([^"]+)"/.exec(row);
        if (!match) return;

        checks.push({
          questionId: question.id,
          rowIndex: rowIndex,
          expectedAnswer: match[1]
        });
      });
    });
  });

  return checks;
}

function getExclusivityRules_() {
  const rules = [];
  if (typeof SURVEY_CONFIG === 'undefined' || !SURVEY_CONFIG.sections) return rules;

  SURVEY_CONFIG.sections.forEach(section => {
    section.questions.forEach(question => {
      if (question.type !== 'checkbox' || !question.help) return;
      if (!/do not select (another|any other) option/i.test(question.help)) return;

      const exclusiveOptions = [];
      const quotedText = /"([^"]+)"/g;
      let match;
      while ((match = quotedText.exec(question.help)) !== null) {
        exclusiveOptions.push(match[1]);
      }

      if (exclusiveOptions.length > 0) {
        rules.push({questionId: question.id, exclusiveOptions: exclusiveOptions});
      }
    });
  });

  return rules;
}

function getOrCreateQualityControlSheet_() {
  const form = FormApp.getActiveForm();
  const spreadsheetId = form.getDestinationId();
  if (!spreadsheetId) {
    throw new Error('Link the form to a response spreadsheet before running quality control.');
  }

  const spreadsheet = SpreadsheetApp.openById(spreadsheetId);
  let sheet = spreadsheet.getSheetByName(QC_SHEET_NAME);
  if (!sheet) sheet = spreadsheet.insertSheet(QC_SHEET_NAME);

  ensureQualityHeaders_(sheet);
  return sheet;
}

function ensureQualityHeaders_(sheet) {
  const headers = getQualityHeaders_(sheet);
  QC_HEADERS.forEach(header => {
    if (headers.indexOf(header) !== -1) return;
    headers.push(header);
    sheet.getRange(1, headers.length).setValue(header);
  });
  sheet.setFrozenRows(1);
  return buildHeaderMap_(headers);
}

function getQualityHeaders_(sheet) {
  const lastColumn = sheet.getLastColumn();
  if (lastColumn < 1) return [];
  return sheet.getRange(1, 1, 1, lastColumn).getValues()[0];
}

function buildHeaderMap_(headers) {
  const map = {};
  headers.forEach((header, index) => {
    if (header) map[header] = index + 1;
  });
  return map;
}

function getQualityRespondentId_(result) {
  const numericRow = Number(result && result.rowNumber);
  if (!isNaN(numericRow) && numericRow >= 2) {
    return 'R_' + (numericRow - 1);
  }
  return result && result.rowNumber ? String(result.rowNumber) : '';
}

function getQualityRespondentIdCandidates_(result) {
  const candidates = [];
  const currentId = getQualityRespondentId_(result);
  if (currentId) candidates.push(currentId);

  // Also match identifiers represented by their linked-sheet row number.
  if (result && result.rowNumber) {
    candidates.push(String(result.rowNumber));
  }

  return candidates.filter((value, index, array) => value && array.indexOf(value) === index);
}

function writeQualityRow_(result, sheetOpt) {
  const lock = LockService.getScriptLock();
  lock.waitLock(30000);

  try {
    const sheet = sheetOpt || getOrCreateQualityControlSheet_();
    const headerMap = ensureQualityHeaders_(sheet);
    const existingRow = findQualityRow_(sheet, headerMap, result);
    const targetRow = existingRow || Math.max(2, sheet.getLastRow() + 1);

    const values = {
      'Respondent ID': getQualityRespondentId_(result),
      'Timestamp': result.timestamp,
      'Respondent email (if collected)': result.respondentEmail,

      'Attention checks displayed': result.attentionChecksDisplayed,
      'Attention checks passed': result.attentionChecksPassed,
      'Attention checks failed': result.attentionChecksFailed,
      'Attention pass rate': result.attentionPassRate,
      'Failed-check detail': result.failedDetail,

      'Exclusive-option contradictions': result.exclusiveOptionContradictions,
      'Comparison eligibility violations': result.comparisonEligibilityViolations,
      'Direct-comparison content violations': result.directComparisonContentViolations,
      'Hybrid-combination consistency violations': result.hybridCombinationConsistencyViolations,
      'Hybrid reference/contribution scope violations': result.hybridReferenceContributionScopeViolations,
      'Validation frequency/practices contradictions': result.validationPracticeContradictions,

      'Recommendation scope warnings': result.recommendationScopeWarnings,
      'Hybrid base-approach scope warnings': result.hybridBaseApproachScopeWarnings,
      'Duration/maturity plausibility warnings': result.durationMaturityPlausibilityWarnings,
      'Governance/policy plausibility warnings': result.governancePolicyPlausibilityWarnings,
      'Profile/involvement plausibility warnings': result.profileInvolvementPlausibilityWarnings,
      'Excessive unable-to-assess warnings': result.excessiveUnableToAssessWarnings,

      'Suspicious response-pattern flags': result.suspiciousResponsePatternFlags,

      'Hard flag families': result.hardFlagFamilies,
      'Soft/scope flag families': result.softFlagFamilies,
      'Pattern flag families': result.patternFlagFamilies,
      'Total flag families': result.totalFlagFamilies,
      'Total flag messages': result.totalFlagMessages,

      'Analysis state': result.analysisState,
      'Primary inclusion': result.primaryInclusion,
      'Recommended analytical handling': result.recommendedHandling,
      'QC processing note': result.processingNote
    };

    Object.keys(values).forEach(header => {
      if (!headerMap[header]) return;
      sheet.getRange(targetRow, headerMap[header]).setValue(values[header]);
    });
  } finally {
    lock.releaseLock();
  }
}

function findQualityRow_(sheet, headerMap, result) {
  const lastRow = sheet.getLastRow();
  if (lastRow < 2) return null;

  const rowNumberColumn = headerMap['Respondent ID'];
  if (rowNumberColumn && result.rowNumber) {
    const expectedIds = getQualityRespondentIdCandidates_(result);
    const rowNumbers = sheet.getRange(2, rowNumberColumn, lastRow - 1, 1).getValues().flat();
    const index = rowNumbers.findIndex(value => expectedIds.indexOf(String(value)) !== -1);
    if (index !== -1) return index + 2;
  }

  const timestampColumn = headerMap['Timestamp'];
  const emailColumn = headerMap['Respondent email (if collected)'];
  if (!timestampColumn) return null;

  const timestamps = sheet.getRange(2, timestampColumn, lastRow - 1, 1).getValues().flat();
  const emails = emailColumn ? sheet.getRange(2, emailColumn, lastRow - 1, 1).getValues().flat() : [];
  const expectedTime = toTimeValue_(result.timestamp);

  for (let index = 0; index < timestamps.length; index++) {
    const sameTime = toTimeValue_(timestamps[index]) === expectedTime;
    const sameEmail = !emailColumn || String(emails[index] || '') === String(result.respondentEmail || '');
    if (sameTime && sameEmail) return index + 2;
  }

  return null;
}

function getFormResponseRowNumber_(formResponse) {
  try {
    const form = FormApp.getActiveForm();
    if (!form) return '';

    const targetId = safeGetResponseId_(formResponse);
    const targetTime = toTimeValue_(formResponse.getTimestamp());
    const targetEmail = safeGetEmail_(formResponse);
    const responses = form.getResponses();

    for (let index = 0; index < responses.length; index++) {
      const current = responses[index];
      const currentId = safeGetResponseId_(current);
      if (targetId && currentId && targetId === currentId) return index + 2;

      const sameTime = toTimeValue_(current.getTimestamp()) === targetTime;
      const sameEmail = String(safeGetEmail_(current) || '') === String(targetEmail || '');
      if (sameTime && sameEmail) return index + 2;
    }

    return responses.length + 1;
  } catch (err) {
    return '';
  }
}

function safeGetResponseId_(formResponse) {
  try {
    const id = formResponse.getId();
    if (id) return id;
  } catch (err) {
    // Fall through to a deterministic response key.
  }

  const timestamp = formResponse.getTimestamp();
  const timestampValue = timestamp instanceof Date ? timestamp.toISOString() : String(timestamp || '');
  return 'response:' + timestampValue + ':' + safeGetEmail_(formResponse);
}

function safeGetEmail_(formResponse) {
  try {
    return formResponse.getRespondentEmail() || '';
  } catch (err) {
    return '';
  }
}

function toTimeValue_(value) {
  if (value instanceof Date) return value.getTime();
  const parsed = new Date(value);
  return isNaN(parsed.getTime()) ? String(value || '') : parsed.getTime();
}

/**
 * ---------------------------------------------------------------------------
 * Batch audit helpers
 * ---------------------------------------------------------------------------
 * Use these functions when auditAllExistingResponses() times out.
 * They process existing form responses in chunks and store progress in
 * PropertiesService, so each execution resumes from the stored progress index.
 */
const QC_BATCH_PROGRESS_KEY = 'QC_AUDIT_EXISTING_RESPONSES_NEXT_INDEX';
const QC_BATCH_LAST_RUN_KEY = 'QC_AUDIT_EXISTING_RESPONSES_LAST_RUN';
const QC_BATCH_DEFAULT_SIZE = 100;

function getQualityControlBatchNextIndex_() {
  const raw = PropertiesService.getScriptProperties().getProperty(QC_BATCH_PROGRESS_KEY);
  const value = Number(raw || 0);
  return isNaN(value) || value < 0 ? 0 : Math.floor(value);
}

function setQualityControlBatchNextIndex_(nextIndex) {
  PropertiesService.getScriptProperties().setProperty(QC_BATCH_PROGRESS_KEY, String(Math.max(0, Math.floor(nextIndex))));
}

function writeQualityRowsBatch_(results, sheetOpt) {
  if (!results || results.length === 0) {
    return {writtenRows: 0, targetRows: []};
  }

  const sheet = sheetOpt || getOrCreateQualityControlSheet_();
  const headerMap = ensureQualityHeaders_(sheet);
  const existingByRespondentId = buildExistingQualityRowMapByRespondentId_(sheet, headerMap);
  const contiguousInfo = getContiguousQcHeaderWriteInfo_(headerMap);

  if (!contiguousInfo.contiguous) {
    // Fallback for unusual QC sheets where the expected QC columns are not contiguous.
    // This is still batched at the response level, but writes cells sparsely.
    return writeQualityRowsBatchSparse_(results, sheet, headerMap, existingByRespondentId);
  }

  const payloads = [];
  const usedTargetRows = {};
  let appendCursor = Math.max(2, sheet.getLastRow() + 1);

  results.forEach(result => {
    const targetRow = determineQualityTargetRow_(result, existingByRespondentId, usedTargetRows, appendCursor);
    if (targetRow >= appendCursor) appendCursor = targetRow + 1;
    usedTargetRows[targetRow] = true;

    const valuesObject = buildQualityRowValuesObject_(result);
    const rowValues = QC_HEADERS.map(header => Object.prototype.hasOwnProperty.call(valuesObject, header)
      ? valuesObject[header]
      : '');

    payloads.push({targetRow: targetRow, rowValues: rowValues});
  });

  payloads.sort((a, b) => a.targetRow - b.targetRow);
  ensureSheetHasRows_(sheet, payloads[payloads.length - 1].targetRow);

  let groupsWritten = 0;
  let rowsWritten = 0;
  let groupStart = payloads[0].targetRow;
  let groupValues = [payloads[0].rowValues];
  let precedingRow = payloads[0].targetRow;

  for (let index = 1; index < payloads.length; index++) {
    const payload = payloads[index];
    if (payload.targetRow === precedingRow + 1) {
      groupValues.push(payload.rowValues);
    } else {
      sheet.getRange(groupStart, contiguousInfo.startColumn, groupValues.length, QC_HEADERS.length).setValues(groupValues);
      groupsWritten++;
      rowsWritten += groupValues.length;
      groupStart = payload.targetRow;
      groupValues = [payload.rowValues];
    }
    precedingRow = payload.targetRow;
  }

  sheet.getRange(groupStart, contiguousInfo.startColumn, groupValues.length, QC_HEADERS.length).setValues(groupValues);
  groupsWritten++;
  rowsWritten += groupValues.length;

  return {
    writtenRows: rowsWritten,
    writeGroups: groupsWritten,
    targetRows: payloads.map(payload => payload.targetRow)
  };
}

function writeQualityRowsBatchSparse_(results, sheet, headerMap, existingByRespondentId) {
  const usedTargetRows = {};
  let appendCursor = Math.max(2, sheet.getLastRow() + 1);
  const targetRows = [];

  results.forEach(result => {
    const targetRow = determineQualityTargetRow_(result, existingByRespondentId, usedTargetRows, appendCursor);
    if (targetRow >= appendCursor) appendCursor = targetRow + 1;
    usedTargetRows[targetRow] = true;
    targetRows.push(targetRow);

    const valuesObject = buildQualityRowValuesObject_(result);
    Object.keys(valuesObject).forEach(header => {
      if (!headerMap[header]) return;
      sheet.getRange(targetRow, headerMap[header]).setValue(valuesObject[header]);
    });
  });

  return {
    writtenRows: results.length,
    writeGroups: results.length,
    targetRows: targetRows,
    note: 'Sparse fallback used because QC headers were not contiguous.'
  };
}

function determineQualityTargetRow_(result, existingByRespondentId, usedTargetRows, appendCursor) {
  const respondentId = getQualityRespondentId_(result);

  if (respondentId && existingByRespondentId[respondentId] && !usedTargetRows[existingByRespondentId[respondentId]]) {
    return existingByRespondentId[respondentId];
  }

  const rowNumberRespondentId = result && result.rowNumber ? String(result.rowNumber) : '';
  if (rowNumberRespondentId && existingByRespondentId[rowNumberRespondentId] && !usedTargetRows[existingByRespondentId[rowNumberRespondentId]]) {
    return existingByRespondentId[rowNumberRespondentId];
  }

  const numericRow = Number(result && result.rowNumber);
  if (!isNaN(numericRow) && numericRow >= 2 && !usedTargetRows[numericRow]) {
    return numericRow;
  }

  while (usedTargetRows[appendCursor]) appendCursor++;
  return appendCursor;
}

function buildExistingQualityRowMapByRespondentId_(sheet, headerMap) {
  const map = {};
  const lastRow = sheet.getLastRow();
  const respondentIdColumn = headerMap['Respondent ID'];

  if (!respondentIdColumn || lastRow < 2) return map;

  const values = sheet.getRange(2, respondentIdColumn, lastRow - 1, 1).getValues();
  values.forEach((row, index) => {
    const value = row[0];
    if (value !== '' && value !== null && typeof value !== 'undefined') {
      map[String(value)] = index + 2;
    }
  });

  return map;
}

function getContiguousQcHeaderWriteInfo_(headerMap) {
  const columns = QC_HEADERS.map(header => headerMap[header]);
  const missing = columns.some(column => !column);
  if (missing) return {contiguous: false, startColumn: null};

  const startColumn = columns[0];
  const contiguous = columns.every((column, index) => column === startColumn + index);

  return {
    contiguous: contiguous,
    startColumn: startColumn
  };
}

function ensureSheetHasRows_(sheet, requiredLastRow) {
  const maxRows = sheet.getMaxRows();
  if (requiredLastRow <= maxRows) return;
  sheet.insertRowsAfter(maxRows, requiredLastRow - maxRows);
}

function buildQualityRowValuesObject_(result) {
  return {
    'Respondent ID': getQualityRespondentId_(result),
    'Timestamp': result.timestamp,
    'Respondent email (if collected)': result.respondentEmail,

    'Attention checks displayed': result.attentionChecksDisplayed,
    'Attention checks passed': result.attentionChecksPassed,
    'Attention checks failed': result.attentionChecksFailed,
    'Attention pass rate': result.attentionPassRate,
    'Failed-check detail': result.failedDetail,

    'Exclusive-option contradictions': result.exclusiveOptionContradictions,
    'Comparison eligibility violations': result.comparisonEligibilityViolations,
    'Direct-comparison content violations': result.directComparisonContentViolations,
    'Hybrid-combination consistency violations': result.hybridCombinationConsistencyViolations,
    'Hybrid reference/contribution scope violations': result.hybridReferenceContributionScopeViolations,
    'Validation frequency/practices contradictions': result.validationPracticeContradictions,

    'Recommendation scope warnings': result.recommendationScopeWarnings,
    'Hybrid base-approach scope warnings': result.hybridBaseApproachScopeWarnings,
    'Duration/maturity plausibility warnings': result.durationMaturityPlausibilityWarnings,
    'Governance/policy plausibility warnings': result.governancePolicyPlausibilityWarnings,
    'Profile/involvement plausibility warnings': result.profileInvolvementPlausibilityWarnings,
    'Excessive unable-to-assess warnings': result.excessiveUnableToAssessWarnings,

    'Suspicious response-pattern flags': result.suspiciousResponsePatternFlags,

    'Hard flag families': result.hardFlagFamilies,
    'Soft/scope flag families': result.softFlagFamilies,
    'Pattern flag families': result.patternFlagFamilies,
    'Total flag families': result.totalFlagFamilies,
    'Total flag messages': result.totalFlagMessages,

    'Analysis state': result.analysisState,
    'Primary inclusion': result.primaryInclusion,
    'Recommended analytical handling': result.recommendedHandling,
    'QC processing note': result.processingNote
  };
}

/**
 * ---------------------------------------------------------------------------
 * Sheet-backed batch audit overrides
 * ---------------------------------------------------------------------------
 * These definitions intentionally override the FormResponse-backed batch
 * functions above. They read respondent answers directly from the linked
 * Google Sheets response tab, then reuse the same QC rule functions.
 *
 * Why: form.getResponses() + FormResponse.getItemResponses() can timeout on
 * large forms. Reading 100 rows from Sheets in one batch is much faster.
 */

function resetQualityControlBatchProgress() {
  const properties = PropertiesService.getScriptProperties();
  properties.deleteProperty(QC_BATCH_PROGRESS_KEY);
  properties.deleteProperty(QC_BATCH_LAST_RUN_KEY);

  const source = qcGetResponseSheetSource_();
  const result = {
    reset: true,
    source: 'linked_response_sheet',
    responseSheet: source.sheet.getName(),
    nextIndex: 0,
    nextResponseSheetRow: 2,
    batchSize: QC_BATCH_DEFAULT_SIZE,
    message: 'QC batch progress reset. The next batch will read from the first data row in the linked Google Sheets response tab.'
  };

  Logger.log(JSON.stringify(result, null, 2));
  return result;
}

function getQualityControlBatchProgress() {
  const source = qcGetResponseSheetSource_();
  const total = source.totalRows;
  const nextIndex = Math.min(getQualityControlBatchNextIndex_(), total);
  const lastRunRaw = PropertiesService.getScriptProperties().getProperty(QC_BATCH_LAST_RUN_KEY);

  const result = {
    source: 'linked_response_sheet',
    responseSheet: source.sheet.getName(),
    processed: nextIndex,
    total: total,
    remaining: Math.max(0, total - nextIndex),
    nextIndex: nextIndex,
    nextResponseSheetRow: nextIndex + 2,
    done: nextIndex >= total,
    lastRun: lastRunRaw ? JSON.parse(lastRunRaw) : null
  };

  Logger.log(JSON.stringify(result, null, 2));
  return result;
}

function auditExistingResponsesNextBatch100() {
  return auditExistingResponsesFromSheetNextBatch_(100);
}

function auditExistingResponsesNextBatch() {
  return auditExistingResponsesFromSheetNextBatch_(QC_BATCH_DEFAULT_SIZE);
}

function auditExistingResponsesNextBatch25() {
  return auditExistingResponsesFromSheetNextBatch_(25);
}

function auditExistingResponsesFromSheetNextBatch_(batchSizeOpt) {
  const batchSize = Math.max(1, Number(batchSizeOpt || QC_BATCH_DEFAULT_SIZE));
  const lock = LockService.getScriptLock();
  lock.waitLock(30000);

  try {
    const source = qcGetResponseSheetSource_();
    const total = source.totalRows;
    const startIndex = Math.min(getQualityControlBatchNextIndex_(), total);

    if (startIndex >= total) {
      const alreadyDone = {
        source: 'linked_response_sheet',
        responseSheet: source.sheet.getName(),
        processedThisBatch: 0,
        processed: total,
        total: total,
        remaining: 0,
        done: true,
        message: 'All response-sheet rows have already been audited.'
      };
      Logger.log(JSON.stringify(alreadyDone, null, 2));
      return alreadyDone;
    }

    const endIndexExclusive = Math.min(startIndex + batchSize, total);
    const firstSheetRow = startIndex + 2;
    const rowCount = endIndexExclusive - startIndex;
    const rowValues = source.sheet.getRange(firstSheetRow, 1, rowCount, source.lastColumn).getValues();
    const questionMap = qcBuildSurveyQuestionMap_();
    const headerDescriptors = qcBuildResponseSheetHeaderDescriptors_(source.headers, questionMap);

    const results = [];
    for (let offset = 0; offset < rowValues.length; offset++) {
      const sheetRowNumber = firstSheetRow + offset;
      results.push(evaluateResponseSheetRow_(source.headers, rowValues[offset], headerDescriptors, questionMap, sheetRowNumber));
    }

    const qcSheet = getOrCreateQualityControlSheet_();
    const writeSummary = writeQualityRowsBatch_(results, qcSheet);

    setQualityControlBatchNextIndex_(endIndexExclusive);

    const result = {
      source: 'linked_response_sheet',
      responseSheet: source.sheet.getName(),
      processedThisBatch: rowCount,
      processed: endIndexExclusive,
      total: total,
      remaining: Math.max(0, total - endIndexExclusive),
      done: endIndexExclusive >= total,
      batchSize: batchSize,
      startIndex: startIndex,
      endIndexExclusive: endIndexExclusive,
      responseSheetRows: {
        first: firstSheetRow,
        last: firstSheetRow + rowCount - 1
      },
      qualityControlSheet: qcSheet.getName(),
      writeSummary: writeSummary,
      completedAt: new Date()
    };

    PropertiesService.getScriptProperties().setProperty(QC_BATCH_LAST_RUN_KEY, JSON.stringify(result));
    Logger.log(JSON.stringify(result, null, 2));
    return result;
  } finally {
    lock.releaseLock();
  }
}

function diagnoseResponseSheetQcBatchSource() {
  const source = qcGetResponseSheetSource_();
  const questionMap = qcBuildSurveyQuestionMap_();
  const headerDescriptors = qcBuildResponseSheetHeaderDescriptors_(source.headers, questionMap);
  const qidCounts = {};
  headerDescriptors.forEach(function(descriptor) {
    if (!descriptor.questionId) return;
    qidCounts[descriptor.questionId] = (qidCounts[descriptor.questionId] || 0) + 1;
  });

  const missingCore = ['Q01', 'Q02'].filter(function(qid) { return !qidCounts[qid]; });
  const result = {
    source: 'linked_response_sheet',
    spreadsheetId: source.spreadsheet.getId(),
    responseSheet: source.sheet.getName(),
    totalRows: source.totalRows,
    lastColumn: source.lastColumn,
    timestampColumn: source.timestampColumnIndex >= 0 ? source.timestampColumnIndex + 1 : null,
    emailColumn: source.emailColumnIndex >= 0 ? source.emailColumnIndex + 1 : null,
    detectedQuestionIds: Object.keys(qidCounts).sort(),
    detectedQuestionIdCount: Object.keys(qidCounts).length,
    missingCoreQuestionIds: missingCore,
    ok: missingCore.length === 0
  };

  Logger.log(JSON.stringify(result, null, 2));
  return result;
}

function qcGetResponseSheetSource_() {
  const form = FormApp.getActiveForm();
  if (!form) {
    throw new Error('Run this from the Apps Script project bound to the Google Form.');
  }

  const spreadsheetId = form.getDestinationId();
  if (!spreadsheetId) {
    throw new Error('Link the form to a response spreadsheet before running quality control.');
  }

  const spreadsheet = SpreadsheetApp.openById(spreadsheetId);
  const sheet = qcFindBestResponseSheet_(spreadsheet);
  const lastRow = sheet.getLastRow();
  const lastColumn = sheet.getLastColumn();
  if (lastRow < 1 || lastColumn < 1) {
    throw new Error('The linked response sheet is empty.');
  }

  const headers = sheet.getRange(1, 1, 1, lastColumn).getValues()[0];
  const timestampColumnIndex = qcFindHeaderIndex_(headers, ['timestamp', 'horodateur', 'marque temporelle']);
  const emailColumnIndex = qcFindHeaderIndex_(headers, [
    'email address',
    'adresse e-mail',
    'adresse email',
    'e-mail',
    'email',
    'respondent email'
  ]);

  return {
    spreadsheet: spreadsheet,
    sheet: sheet,
    headers: headers,
    lastRow: lastRow,
    lastColumn: lastColumn,
    totalRows: Math.max(0, lastRow - 1),
    timestampColumnIndex: timestampColumnIndex,
    emailColumnIndex: emailColumnIndex
  };
}

function qcFindBestResponseSheet_(spreadsheet) {
  const sheets = spreadsheet.getSheets();
  let best = null;
  let bestScore = -1;

  sheets.forEach(function(sheet) {
    if (sheet.getName() === QC_SHEET_NAME) return;
    const lastColumn = sheet.getLastColumn();
    if (lastColumn < 1) return;

    const headers = sheet.getRange(1, 1, 1, lastColumn).getValues()[0];
    let score = 0;
    headers.forEach(function(header) {
      if (extractQuestionIdFromTitle_(String(header || ''))) score++;
    });

    // Prefer sheets with a timestamp-like first column when scores tie.
    if (qcFindHeaderIndex_(headers, ['timestamp', 'horodateur', 'marque temporelle']) !== -1) score += 0.5;

    if (score > bestScore) {
      best = sheet;
      bestScore = score;
    }
  });

  if (!best || bestScore <= 0) {
    throw new Error('Could not identify the Google Forms response sheet. Expected header cells such as "Timestamp" and "Q01. ...".');
  }

  return best;
}

function qcBuildSurveyQuestionMap_() {
  const map = {};
  if (typeof SURVEY_CONFIG === 'undefined' || !SURVEY_CONFIG.sections) {
    throw new Error('SURVEY_CONFIG is not available. Keep this QC file in the same Apps Script project as the survey builder.');
  }

  SURVEY_CONFIG.sections.forEach(function(section) {
    (section.questions || []).forEach(function(question) {
      map[question.id] = question;
    });
  });

  return map;
}

function qcBuildResponseSheetHeaderDescriptors_(headers, questionMap) {
  return headers.map(function(header, index) {
    const headerText = String(header || '').trim();
    const questionId = extractQuestionIdFromTitle_(headerText);
    const question = questionId ? questionMap[questionId] : null;
    return {
      columnIndex: index,
      header: headerText,
      questionId: questionId,
      question: question,
      gridRowLabel: question ? qcExtractGridRowLabelFromHeader_(headerText, question) : null
    };
  });
}

function evaluateResponseSheetRow_(headers, rowValues, headerDescriptors, questionMap, sheetRowNumber) {
  const timestampColumnIndex = qcFindHeaderIndex_(headers, ['timestamp', 'horodateur', 'marque temporelle']);
  const emailColumnIndex = qcFindHeaderIndex_(headers, [
    'email address',
    'adresse e-mail',
    'adresse email',
    'e-mail',
    'email',
    'respondent email'
  ]);

  const timestamp = timestampColumnIndex >= 0 ? rowValues[timestampColumnIndex] : '';
  const respondentEmail = emailColumnIndex >= 0 ? rowValues[emailColumnIndex] : '';
  const byQuestionId = buildResponseIndexByQuestionIdFromSheetRow_(rowValues, headerDescriptors, questionMap);

  return evaluateIndexedResponse_(byQuestionId, sheetRowNumber, timestamp, respondentEmail, 'Derived quality-control indicators from the linked response sheet.');
}

function evaluateIndexedResponse_(byQuestionId, rowNumber, timestamp, respondentEmail, processingNoteOpt) {
  const eligibilityRoutingDecision = getEligibilityRoutingDecision_(byQuestionId);
  if (eligibilityRoutingDecision) {
    return buildEarlyQualityResultFromIndexedResponse_(rowNumber, timestamp, respondentEmail, eligibilityRoutingDecision);
  }

  const attention = getAttentionCheckResults_(byQuestionId);

  const hard = {
    exclusiveOptionContradictions: getExclusivityViolations_(byQuestionId),
    comparisonEligibilityViolations: getComparisonEligibilityViolations_(byQuestionId),
    directComparisonContentViolations: getDirectComparisonContentViolations_(byQuestionId),
    hybridCombinationConsistencyViolations: getHybridCombinationConsistencyViolations_(byQuestionId),
    hybridReferenceContributionScopeViolations: getHybridReferenceContributionViolations_(byQuestionId),
    validationPracticeContradictions: getValidationPracticeContradictions_(byQuestionId)
  };

  const soft = {
    recommendationScopeWarnings: getRecommendationScopeWarnings_(byQuestionId),
    hybridBaseApproachScopeWarnings: getHybridBaseApproachWarnings_(byQuestionId),
    durationMaturityPlausibilityWarnings: getDurationMaturityWarnings_(byQuestionId),
    governancePolicyPlausibilityWarnings: getGovernancePolicyWarnings_(byQuestionId),
    profileInvolvementPlausibilityWarnings: getProfileInvolvementWarnings_(byQuestionId),
    excessiveUnableToAssessWarnings: getExcessiveUnableToAssessWarnings_(byQuestionId)
  };

  const pattern = {
    suspiciousResponsePatternFlags: getSuspiciousResponsePatternFlags_(byQuestionId)
  };

  const hardFamilyCount = countNonEmptyFamilies_(hard);
  const softFamilyCount = countNonEmptyFamilies_(soft);
  const patternFamilyCount = countNonEmptyFamilies_(pattern);
  const totalMessageCount =
    attention.failedChecks.length +
    countFlagMessages_(hard) +
    countFlagMessages_(soft) +
    countFlagMessages_(pattern);

  const decision = determineQualityState_({
    checksDisplayed: attention.checksDisplayed,
    checksFailed: attention.failedChecks.length,
    hardFamilyCount: hardFamilyCount,
    softFamilyCount: softFamilyCount,
    patternFamilyCount: patternFamilyCount,
    patternMessageCount: pattern.suspiciousResponsePatternFlags.length
  });

  return {
    rowNumber: rowNumber,
    timestamp: timestamp,
    respondentEmail: respondentEmail,

    attentionChecksDisplayed: attention.checksDisplayed,
    attentionChecksPassed: Math.max(0, attention.checksDisplayed - attention.failedChecks.length),
    attentionChecksFailed: attention.failedChecks.length,
    attentionPassRate: attention.checksDisplayed > 0
      ? (Math.max(0, attention.checksDisplayed - attention.failedChecks.length) / attention.checksDisplayed)
      : '',
    failedDetail: attention.failedChecks.join(' | '),

    exclusiveOptionContradictions: hard.exclusiveOptionContradictions.join(' | '),
    comparisonEligibilityViolations: hard.comparisonEligibilityViolations.join(' | '),
    directComparisonContentViolations: hard.directComparisonContentViolations.join(' | '),
    hybridCombinationConsistencyViolations: hard.hybridCombinationConsistencyViolations.join(' | '),
    hybridReferenceContributionScopeViolations: hard.hybridReferenceContributionScopeViolations.join(' | '),
    validationPracticeContradictions: hard.validationPracticeContradictions.join(' | '),

    recommendationScopeWarnings: soft.recommendationScopeWarnings.join(' | '),
    hybridBaseApproachScopeWarnings: soft.hybridBaseApproachScopeWarnings.join(' | '),
    durationMaturityPlausibilityWarnings: soft.durationMaturityPlausibilityWarnings.join(' | '),
    governancePolicyPlausibilityWarnings: soft.governancePolicyPlausibilityWarnings.join(' | '),
    profileInvolvementPlausibilityWarnings: soft.profileInvolvementPlausibilityWarnings.join(' | '),
    excessiveUnableToAssessWarnings: soft.excessiveUnableToAssessWarnings.join(' | '),

    suspiciousResponsePatternFlags: pattern.suspiciousResponsePatternFlags.join(' | '),

    hardFlagFamilies: hardFamilyCount,
    softFlagFamilies: softFamilyCount,
    patternFlagFamilies: patternFamilyCount,
    totalFlagFamilies: hardFamilyCount + softFamilyCount + patternFamilyCount,
    totalFlagMessages: totalMessageCount,

    analysisState: decision.analysisState,
    primaryInclusion: decision.primaryInclusion,
    recommendedHandling: decision.recommendedHandling,
    processingNote: processingNoteOpt || 'Derived quality-control indicators written to a separate sheet.'
  };
}

function buildEarlyQualityResultFromIndexedResponse_(rowNumber, timestamp, respondentEmail, decision) {
  return {
    rowNumber: rowNumber,
    timestamp: timestamp,
    respondentEmail: respondentEmail,

    attentionChecksDisplayed: 0,
    attentionChecksPassed: 0,
    attentionChecksFailed: 0,
    attentionPassRate: '',
    failedDetail: '',

    exclusiveOptionContradictions: '',
    comparisonEligibilityViolations: '',
    directComparisonContentViolations: '',
    hybridCombinationConsistencyViolations: '',
    hybridReferenceContributionScopeViolations: '',
    validationPracticeContradictions: '',

    recommendationScopeWarnings: '',
    hybridBaseApproachScopeWarnings: '',
    durationMaturityPlausibilityWarnings: '',
    governancePolicyPlausibilityWarnings: '',
    profileInvolvementPlausibilityWarnings: '',
    excessiveUnableToAssessWarnings: '',

    suspiciousResponsePatternFlags: '',

    hardFlagFamilies: 0,
    softFlagFamilies: 0,
    patternFlagFamilies: 0,
    totalFlagFamilies: 0,
    totalFlagMessages: 0,

    analysisState: decision.analysisState,
    primaryInclusion: decision.primaryInclusion,
    recommendedHandling: decision.recommendedHandling,
    processingNote: decision.processingNote
  };
}

function buildResponseIndexByQuestionIdFromSheetRow_(rowValues, headerDescriptors, questionMap) {
  const grouped = {};

  headerDescriptors.forEach(function(descriptor) {
    if (!descriptor.questionId || !descriptor.question) return;
    if (!grouped[descriptor.questionId]) grouped[descriptor.questionId] = [];
    grouped[descriptor.questionId].push({
      descriptor: descriptor,
      value: rowValues[descriptor.columnIndex]
    });
  });

  const byQuestionId = {};
  Object.keys(grouped).forEach(function(questionId) {
    const question = questionMap[questionId];
    const cells = grouped[questionId];
    const value = qcBuildQuestionResponseValueFromSheetCells_(question, cells);
    if (!hasSubstantiveResponse_(value)) return;
    byQuestionId[questionId] = qcCreateSheetItemResponse_(questionId, question, value);
  });

  return byQuestionId;
}

function qcBuildQuestionResponseValueFromSheetCells_(question, cells) {
  if (question.type === 'checkbox') {
    return qcParseMultiSelectCell_(cells[0] ? cells[0].value : '', question.options || []);
  }

  if (question.type === 'checkboxGrid') {
    const rows = question.rows || [];
    return rows.map(function(rowLabel, rowIndex) {
      const cell = qcFindGridCellForRow_(cells, rowLabel, rowIndex);
      return qcParseMultiSelectCell_(cell ? cell.value : '', question.columns || []);
    });
  }

  if (question.type === 'grid') {
    const rows = question.rows || [];
    return rows.map(function(rowLabel, rowIndex) {
      const cell = qcFindGridCellForRow_(cells, rowLabel, rowIndex);
      return qcCellToString_(cell ? cell.value : '');
    });
  }

  return qcCellToString_(cells[0] ? cells[0].value : '');
}

function qcFindGridCellForRow_(cells, rowLabel, rowIndex) {
  const rowText = qcPlainText_(rowLabel);
  for (let index = 0; index < cells.length; index++) {
    const descriptor = cells[index].descriptor;
    if (descriptor.gridRowLabel && qcPlainText_(descriptor.gridRowLabel) === rowText) {
      return cells[index];
    }
  }

  // Fallback: Google Sheets normally stores grid row columns in row order.
  return cells[rowIndex] || null;
}

function qcExtractGridRowLabelFromHeader_(headerText, question) {
  if (!question || (question.type !== 'grid' && question.type !== 'checkboxGrid')) return null;

  const rows = question.rows || [];
  const header = qcPlainText_(headerText);

  for (let index = 0; index < rows.length; index++) {
    const row = qcPlainText_(rows[index]);
    if (!row) continue;
    if (header.slice(-1 * ('[' + row + ']').length) === '[' + row + ']') return rows[index];
    if (header.indexOf('[' + row + ']') !== -1) return rows[index];
  }

  // Fallback for localized or altered Sheets headers: choose the longest row
  // label that is contained in the header.
  const matchingRows = rows.filter(function(rowLabel) {
    const row = qcPlainText_(rowLabel);
    return row && header.indexOf(row) !== -1;
  }).sort(function(a, b) {
    return qcPlainText_(b).length - qcPlainText_(a).length;
  });

  return matchingRows.length > 0 ? matchingRows[0] : null;
}

function qcCreateSheetItemResponse_(questionId, question, value) {
  return {
    getResponse: function() {
      return value;
    },
    getItem: function() {
      return qcCreateSheetItem_(questionId, question);
    }
  };
}

function qcCreateSheetItem_(questionId, question) {
  const title = questionId + '. ' + qcPlainText_(question.title || '');
  const rows = (question.rows || []).map(function(row) { return qcPlainText_(row); });

  return {
    getTitle: function() {
      return title;
    },
    asGridItem: function() {
      if (question.type !== 'grid') throw new Error('Not a grid item.');
      return {getRows: function() { return rows; }};
    },
    asCheckboxGridItem: function() {
      if (question.type !== 'checkboxGrid') throw new Error('Not a checkbox grid item.');
      return {getRows: function() { return rows; }};
    }
  };
}

function qcParseMultiSelectCell_(value, allowedOptions) {
  if (value === null || value === undefined || value === '') return [];
  if (Array.isArray(value)) return value.filter(function(item) { return item !== null && item !== undefined && item !== ''; });

  const text = qcCellToString_(value);
  if (!text) return [];

  const options = (allowedOptions || []).map(function(option) { return qcPlainText_(option); });
  const selected = [];

  options.forEach(function(option) {
    if (!option) return;
    if (text === option || qcTextContainsOption_(text, option)) selected.push(option);
  });

  if (selected.length > 0) return selected;

  // Fallback for free-text / Other values. This is intentionally conservative.
  return text.split(/,\s*/).map(function(part) { return part.trim(); }).filter(Boolean);
}

function qcTextContainsOption_(text, option) {
  const start = text.indexOf(option);
  if (start === -1) return false;

  const before = start === 0 ? '' : text.charAt(start - 1);
  const afterIndex = start + option.length;
  const after = afterIndex >= text.length ? '' : text.charAt(afterIndex);

  // Google Sheets normally joins checkbox values with comma+space. This also
  // tolerates options containing internal commas.
  const beforeOk = before === '' || before === ',' || before === ' ';
  const afterOk = after === '' || after === ',';
  return beforeOk && afterOk;
}

function qcCellToString_(value) {
  if (value === null || value === undefined) return '';
  if (value instanceof Date) return value;
  return String(value).trim();
}

function qcPlainText_(value) {
  return String(value == null ? '' : value).replace(/`([^`]*)`/g, '$1').trim();
}

function qcFindHeaderIndex_(headers, candidates) {
  const normalizedCandidates = candidates.map(function(candidate) { return normaliseQcText_(candidate); });
  for (let index = 0; index < headers.length; index++) {
    const header = normaliseQcText_(headers[index]);
    if (normalizedCandidates.indexOf(header) !== -1) return index;
  }
  return -1;
}
