/**
 * Google Apps Script - dynamic Google Forms builder.
 * Paste this whole file into Code.gs, then run createSoftwareApproachesSurvey().
 * It rebuilds the active Google Form. If the script is standalone, it creates a new form.
 */

const APPROACH = {
  A1: 'traditional code-centric development',
  A2: 'Low-Code/No-Code development',
  A3: 'GenAI-assisted development',
  A4: 'a hybrid development strategy'
};

const EXPERIENCE_OPTIONS = [
  'I have personally used it during the last 12 months',
  'I have personally used it, but not during the last 12 months',
  'I have closely observed its use in my team or organisation',
  'I only have theoretical or general familiarity with it',
  'I have no familiarity or experience with it'
];

const FREQUENCY_OPTIONS = [
  'Daily',
  'Weekly',
  'Monthly',
  'A few times per year',
  'Only once or twice',
  'Observation only'
];

const DURATION_OPTIONS = [
  'Less than 3 months',
  '3 to 11 months',
  '1 to 2 years',
  '3 to 5 years',
  'More than 5 years',
  'Unable to determine'
];

const MATURITY_OPTIONS = [
  'Learning or demonstration only',
  'Prototype or proof of concept',
  'Pilot with a limited group',
  'Limited use in production',
  'Regular use in production',
  'Production use for more than one year',
  'Unable to determine'
];

const PROJECT_CONTEXTS = [
  "Prototype, MVP, or proof of concept",
  "Internal business application or workflow",
  "Enterprise system",
  "Critical or safety-sensitive system",
  "Security-sensitive or regulated system",
  "Web or mobile application",
  "Data-driven or AI-based application",
  "Educational or training context",
  "Workflow automation or dashboard",
  "Legacy-system modernisation",
  "Open-source or collaborative development",
  "General software engineering without a specific context",
  "Other"
];

const SDLC_PHASES = [
  'Requirements engineering',
  'Design and architecture',
  'Implementation or coding',
  'Testing or debugging',
  'Deployment or DevOps',
  'Maintenance or evolution',
  'Documentation',
  'Project management or governance',
  'End-to-end lifecycle'
];

const MOTIVATION_OPTIONS = [
  "Faster delivery",
  "Improved productivity",
  "Better quality or correctness",
  "Lower development or maintenance cost",
  "Available team skills",
  "Easier learning or accessibility",
  "Greater flexibility or customisation",
  "Better integration with existing systems",
  "Performance or scalability requirements",
  "Security or compliance requirements",
  "Maximum technical control",
  "Long-term maintainability and ownership",
  "Organisational strategy or innovation",
  "Client or user requirements",
  "Prototyping before production",
  "The approach was imposed by the organisation or project",
  "Other"
          ];

const TECHNICAL_CRITERIA = [
  'Productivity',
  'Development speed',
  'Automation capability',
  'Output quality',
  'Correctness',
  'Reliability',
  'Maintainability',
  'Scalability',
  'Technical performance',
  'Security',
  'Integration with existing systems',
  'Flexibility and customisation'
];

const CORE_TECHNICAL_COMPARISON_CRITERIA = TECHNICAL_CRITERIA.slice(0, 10);

const ORGANISATIONAL_HUMAN_CRITERIA = [
  'Cost efficiency',
  'Accessibility for intended users',
  'Fit with available team skills',
  'Fit with organisational processes',
  'Long-term ownership and control',
  'Compliance with organisational requirements',
  'Trust in the produced software artefacts',
  'Support for learning and skill development',
  'Collaboration between technical and non-technical roles',
  'Developer or user satisfaction'
];

const RATING_SCALE = [
  'Very poor',
  'Poor',
  'Acceptable',
  'Good',
  'Excellent',
  'Unable to assess'
];

const GOVERNANCE_REQUIREMENTS = [
  'Human review and supervision',
  'Formal governance and approval',
  'Security and privacy controls',
  'Specialised training',
  'Additional testing and validation'
];

const REQUIREMENT_SCALE = [
  'Very low',
  'Low',
  'Moderate',
  'High',
  'Very high',
  'Unable to assess'
];

const VALIDATION_FREQUENCY_OPTIONS = [
  'Always',
  'Often',
  'Sometimes',
  'Rarely',
  'Never',
  'The artefacts are not accepted or deployed',
  'I do not know'
];

const VALIDATION_PRACTICES = [
  "Manual code or configuration review",
  "Peer review",
  "Automated testing",
  "Static analysis",
  "Security testing",
  "Performance testing",
  "Comparison with official documentation or specifications",
  "Expert validation",
  "User acceptance testing",
  "No formal validation",
  "I do not know",
  "Other"
];

const FUTURE_INTENTION_OPTIONS = [
  'I expect to use it',
  'I may use it',
  'I do not expect to use it',
  'I do not know'
];

const COMMON_QUESTION = {
  frequency: 'How often have you used or observed this approach?',
  duration: 'For how long have you used or observed this approach?',
  maturity: 'What is the most advanced use you have seen for this approach?',
  contexts: 'In which project contexts have you used or observed it?',
  phases: 'In which software-lifecycle phases have you used or observed it?',
  motivations: 'What mainly motivated the use of this approach?',
  technicalRating: 'Based on your experience or close observation, how would you rate this approach on these technical criteria?',
  organisationalRating: 'Based on your experience or close observation, how would you rate its organisational and human impact?',
  governance: 'Based on your experience or close observation, how much governance or supervision does this approach require?',
  validationFrequency: 'How often are its software artefacts reviewed or tested before deployment?',
  validationPractices: 'How are its software artefacts validated?',
  futureIntention: 'Do you plan to use this approach within the next two years?'
};

const HYBRID_QUESTION = {
  frequency: 'How often have you used or observed this hybrid strategy?',
  duration: 'For how long have you used or observed this hybrid strategy?',
  maturity: 'What is the most advanced use you have seen for this hybrid strategy?',
  contexts: 'In which project contexts have you used or observed this hybrid strategy?',
  phases: 'In which software-lifecycle phases have you used or observed this hybrid strategy?',
  motivations: 'What mainly motivated the use of this hybrid strategy?',
  technicalRating: 'Based on your experience or close observation, how would you rate this hybrid strategy on these technical criteria?',
  organisationalRating: 'Based on your experience or close observation, how would you rate its organisational and human impact?',
  governance: 'Based on your experience or close observation, how much governance or supervision does this hybrid strategy require?',
  validationFrequency: 'How often are artefacts produced through this hybrid strategy reviewed or tested before deployment?',
  validationPractices: 'How are artefacts produced through this hybrid strategy validated?',
  futureIntention: 'Do you plan to use a hybrid development strategy within the next two years?'
};

const VALIDATION_HELP =
  'If you select "No formal validation" or "I do not know", do not select another option.';

const BASE_APPROACH_OPTIONS = [
  'A1 Traditional',
  'A2 LCNC',
  'A3 GenAI-assisted'
];

const BASE_COMPARISON_COLUMNS = [
  'A1 Traditional',
  'A2 LCNC',
  'A3 GenAI',
  'No meaningful difference',
  'Context-dependent',
  'Cannot compare'
];

const STRATEGY_SELECTION_COLUMNS = [
  'Primarily A1 Traditional',
  'Primarily A2 LCNC',
  'Primarily A3 GenAI-assisted',
  'H1: Traditional development + GenAI',
  'H2: Traditional development + LCNC',
  'H3: LCNC + GenAI',
  'H4: Traditional development + LCNC + GenAI',
  'Context-dependent',
  'Cannot assess'
];

const HYBRID_REFERENCE_OPTIONS = [
  'A1 Traditional development alone',
  'A2 LCNC alone',
  'A3 GenAI-assisted development alone',
  'No single approach is an appropriate reference',
  'Unable to identify a reference'
];

const HYBRID_EFFECT_CRITERIA = [
  'Delivery speed',
  'Productivity',
  'Output quality and correctness',
  'Maintainability',
  'Performance and scalability',
  'Security and compliance',
  'Integration capability',
  'Flexibility and customisation',
  'Cost efficiency',
  'Learning and collaboration',
  'Governance and control'
];

const HYBRID_EFFECT_SCALE = [
  'Much worse',
  'Slightly worse',
  'No meaningful difference',
  'Slightly better',
  'Much better',
  'Unable to assess'
];

const HYBRID_CONTRIBUTION_COLUMNS = [
  'Mainly traditional development',
  'Mainly LCNC',
  'Mainly GenAI',
  'Mainly the combination itself',
  'Unable to assess'
];

const SELECTION_CRITERIA = [
  'Delivery speed and productivity',
  'Development and maintenance cost',
  'Output quality and correctness',
  'Maintainability and long-term ownership',
  'Performance and scalability',
  'Security and data protection',
  'Compliance and governance',
  'Flexibility and customisation',
  'Integration with existing systems',
  'Available skills and learning effort',
  'Required human supervision',
  'Vendor or platform independence'
];

const HYBRID_COMBINATIONS = [
  'H1: Traditional development + GenAI',
  'H2: Traditional development + LCNC',
  'H3: LCNC + GenAI',
  'H4: Traditional development + LCNC + GenAI'
];

const HYBRID_FREQUENCY_COLUMNS = [
  'Daily',
  'Weekly',
  'Monthly',
  'A few times per year',
  'Only once or twice',
  'Observation only',
  'Not used or not observed',
  'Unable to assess'
];

const HYBRID_DURATION_COLUMNS = [
  'Less than 3 months',
  '3 to 11 months',
  '1 to 2 years',
  '3 to 5 years',
  'More than 5 years',
  'Not used or not observed',
  'Unable to determine'
];

const HYBRID_MATURITY_COLUMNS = [
  'Learning or demonstration only',
  'Prototype or proof of concept',
  'Pilot with a limited group',
  'Limited use in production',
  'Regular use in production',
  'Production use for more than one year',
  'Not used or not observed',
  'Unable to determine'
];

const HYBRID_PROJECT_CONTEXT_COLUMNS = [
  "Prototype, MVP, or proof of concept",
  "Internal business application or workflow",
  "Enterprise system",
  "Critical or safety-sensitive system",
  "Security-sensitive or regulated system",
  "Web or mobile application",
  "Data-driven or AI-based application",
  "Educational or training context",
  "Workflow automation or dashboard",
  "Legacy-system modernisation",
  "Open-source or collaborative development",
  "General software engineering without a specific context",
  "Not used or not observed",
  "Other"
];

const HYBRID_SDLC_COLUMNS = [
  'Requirements engineering',
  'Design and architecture',
  'Implementation or coding',
  'Testing or debugging',
  'Deployment or DevOps',
  'Maintenance or evolution',
  'Documentation',
  'Project management or governance',
  'End-to-end lifecycle',
  'Not used or not observed'
];

const HYBRID_MOTIVATION_COLUMNS = [
  "Faster delivery",
  "Improved productivity",
  "Prototyping before production",
  "Need for technical control",
  "Available team skills",
  "Better integration with existing systems",
  "Security or compliance requirements",
  "Lower development or maintenance cost",
  "Business-user participation",
  "Organisational strategy or innovation",
  "Not used or not observed",
  "Other"
];

const IMPORTANCE_SCALE = [
  'Not important',
  'Slightly important',
  'Moderately important',
  'Important',
  'Very important',
  'Unable to assess'
];

const AGREEMENT_SCALE = [
  'Strongly disagree',
  'Disagree',
  'Neither agree nor disagree',
  'Agree',
  'Strongly agree',
  'Unable to assess'
];

const DETAILED_SECTION_DESCRIPTION =
  'Answer from direct use or close observation. Select "Unable to assess" or "Unable to determine" when needed.';

const NON_USE_SECTION_DESCRIPTION =
  'You indicated no direct use or close observation. These questions ask only about barriers and future intention.';

const BASE_GATEWAY_HELP =
  'Count deliberate use of this approach within a hybrid strategy as personal use. Incidental or one-off exposure does not count.';

function withAttentionCheck_(rows, expectedAnswer) {
  return rows.concat(
    'Attention check: for data-quality purposes, select "' +
      expectedAnswer +
      '" for this row.'
  );
}

const SURVEY_CONFIG = {
  "formTitle": "Comparative Evaluation of Software Development Approaches and Hybrid Strategies",
  "collectEmail": true,
  "sections": [
    {
      "key": "S00",
      "title": "Comparative Evaluation of Software Development Approaches and Hybrid Strategies",
      "description": "Objective of the study\n\nThis study analyzes and compares three base software-development approaches: traditional code-centric development, Low-Code/No-Code (LCNC), and Generative-AI-assisted development (GenAI). It also examines hybrid development strategies that deliberately combine two or more of these approaches. The goal is to identify good practices and relevant use cases that help professionals, students, and organisations choose an appropriate approach or combination for their context.\n\nYour participation\n\nPseudonymised and confidential: your email address is collected only to prevent duplicate participation between the English and French versions. It is separated from the analytical responses and deleted before analysis. The analysed dataset does not contain email addresses.\nVoluntary: you may stop at any time before submitting by closing this page. After the email-linking data has been deleted, an individual response can no longer be identified for withdrawal.\nDuration: approximately 10 to 20 minutes, depending on how many approaches you have used or closely observed.\nTarget audience: professionals, researchers, and students in software engineering, data science, or related fields.\n\nLanguage preference\nPrefer French? The French version of this survey is available at: https://forms.gle/dwL5HKPeUWNgLNB96\n\nUse of data\nData is used only for scientific and academic purposes. No commercial use will be made of your responses.\n\nContact\nFor any question related to this study: samira.khalfaoui@etu.uae.ac.ma",
      "questions": [
        {
          "id": "Q01",
          "type": "mc",
          "title": "I have read the information above and voluntarily agree to participate in this study.",
          "options": [
            "Yes, I agree to participate",
            "No, I do not agree"
          ],
          "required": true
        }
      ]
    },
    {
      "key": "S01",
      "title": "S01. Eligibility",
      "description": "This section determines whether you belong to the target population for this study. It contains only the eligibility question so that ineligible respondents can be routed directly to the end of the survey.",
      "questions": [
        {
          "id": "Q02",
          "type": "mc",
          "title": "Are you involved in software development or in related technology decisions, research, or education?",
          "options": [
            "Yes",
            "No"
          ],
          "required": true
        }
      ]
    },
    {
      "key": "S02",
      "title": "S02. Respondent Profile",
      "description": "These questions describe the professional and organisational context needed to interpret the results. They are not used to identify you individually.",
      "questions": [
        {
          "id": "Q03",
          "type": "mc",
          "title": "Which option best describes your primary role?",
          "options": [
            "Software developer or software engineer",
            "Software architect",
            "QA or test engineer",
            "DevOps, platform, cloud, or site-reliability engineer",
            "Security engineer",
            "Data, AI, or machine-learning engineer",
            "Business analyst",
            "Product owner or product manager",
            "Project manager or Scrum Master",
            "Technical lead, engineering manager, or IT manager",
            "Consultant",
            "Researcher or educator",
            "Student with practical software-project experience",
            "Citizen developer",
            "Other",
            "Prefer not to say"
          ],
          "required": true
        },
        {
          "id": "Q04",
          "type": "mc",
          "title": "How much practical software-development experience do you have?",
          "options": [
            "Less than 1 year",
            "1 to 2 years",
            "3 to 5 years",
            "6 to 10 years",
            "More than 10 years",
            "No professional experience, but practical academic/project experience",
            "Prefer not to say"
          ],
          "required": true
        },
        {
          "id": "Q05",
          "type": "mc",
          "title": "How would you describe your programming background?",
          "options": [
            "Strong programming background",
            "Moderate programming background",
            "Basic programming knowledge",
            "Mainly LCNC, no-code, or business-user background",
            "Mainly management, research, education, or governance background",
            "Prefer not to say"
          ],
          "required": true
        },
        {
          "id": "Q06",
          "type": "checkbox",
          "title": "How are you involved with software-development approaches or tools?",
          "options": [
            "I make the decision",
            "I approve the decision",
            "I recommend alternatives",
            "I evaluate alternatives",
            "I use selected approaches or tools",
            "I observe or study these decisions",
            "I am not involved in these decisions or uses",
            "Prefer not to say",
            "Other"
          ],
          "required": true,
          "help": "Select all that apply. If you select \"I am not involved in these decisions or uses\" or \"Prefer not to say\", do not select any other option."
        },
        {
          "id": "Q07",
          "type": "mc",
          "title": "In which sector do you mainly work or study?",
          "options": [
            "Technology, software, or telecommunications",
            "Banking, finance, or insurance",
            "Healthcare or pharmaceutical",
            "Education or research",
            "Manufacturing, automotive, or aerospace",
            "Public sector or administration",
            "Transport, logistics, energy, or utilities",
            "Professional services or consulting",
            "Retail, or e-commerce",
            "Other",
            "Prefer not to say"
          ],
          "required": true
        },
        {
          "id": "Q08",
          "type": "mc",
          "title": "What is the approximate size of your main organisation?",
          "options": [
            "Independent or micro-organisation: 1 to 9 people",
            "Small: 10 to 49",
            "Medium: 50 to 249",
            "Large: 250 to 4,999",
            "Very large: 5,000 or more",
            "Not applicable",
            "Prefer not to say"
          ],
          "required": true
        },
        {
          "id": "Q09",
          "type": "mc",
          "title": "What is your geographic region?",
          "options": [
            "Africa",
            "Asia",
            "Europe",
            "North America",
            "Latin America and the Caribbean",
            "Oceania",
            "Prefer not to say"
          ],
          "required": true
        }
      ]
    },
    {
      "key": "S03",
      "title": "S03. A1 Traditional Code-Centric Development",
      "description": "Traditional code-centric development relies primarily on manually written source code, programming languages, development frameworks, and conventional software-engineering tools and processes.",
      "questions": [
        {
          "id": "Q10",
          "type": "mc",
          "title": "What is your experience with " + APPROACH.A1 + "?",
          "options": EXPERIENCE_OPTIONS,
          "required": true,
          "help": BASE_GATEWAY_HELP
        }
      ]
    },
    {
      "key": "S04",
      "title": "S04. A1 Detailed Experience with traditional code-centric development",
      "description": DETAILED_SECTION_DESCRIPTION,
      "questions": [
        {
          "id": "Q11",
          "type": "checkbox",
          "title": "Which traditional-development tools, environments, or internal solutions have you used, observed, or built?",
          "options": [
            "Standard IDE or code editor",
            "Programming frameworks and libraries",
            "Command-line development tools",
            "Version control and collaboration tools",
            "CI/CD or DevOps automation scripts",
            "Testing or debugging tools",
            "Static analysis or code-quality tools",
            "Template-based code generation",
            "Rule-based or classical code generation",
            "DSL-based development",
            "Model-driven development or model-driven engineering",
            "Self-developed scripts or command-line tools to automate development tasks",
            "Self-developed internal framework, library, or reusable component system",
            "Self-developed template engine or code generator",
            "Self-developed DSL, modelling tool, or transformation pipeline",
            "Internal development platform built by my team or organisation",
            "I do not know",
            "Other"
          ],
          "required": false,
          "help": "If you select \"I do not know\", do not select another option."
        },
        {
          "id": "Q12",
          "type": "mc",
          "title": COMMON_QUESTION.frequency,
          "options": FREQUENCY_OPTIONS,
          "required": true
        },
        {
          "id": "Q13",
          "type": "mc",
          "title": COMMON_QUESTION.duration,
          "options": DURATION_OPTIONS,
          "required": true
        },
        {
          "id": "Q14",
          "type": "mc",
          "title": COMMON_QUESTION.maturity,
          "options": MATURITY_OPTIONS,
          "required": true
        },
        {
          "id": "Q15",
          "type": "checkbox",
          "title": COMMON_QUESTION.contexts,
          "options": PROJECT_CONTEXTS,
          "required": true
        },
        {
          "id": "Q16",
          "type": "checkbox",
          "title": COMMON_QUESTION.phases,
          "options": SDLC_PHASES,
          "required": true
        },
        {
          "id": "Q17",
          "type": "checkbox",
          "title": COMMON_QUESTION.motivations,
          "options": MOTIVATION_OPTIONS,
          "required": true
        },
        {
          "id": "Q18",
          "type": "grid",
          "title": COMMON_QUESTION.technicalRating,
          "rows": withAttentionCheck_(TECHNICAL_CRITERIA, 'Good'),
          "columns": RATING_SCALE,
          "required": true
        },
        {
          "id": "Q19",
          "type": "grid",
          "title": COMMON_QUESTION.organisationalRating,
          "rows": ORGANISATIONAL_HUMAN_CRITERIA,
          "columns": RATING_SCALE,
          "required": true
        },
        {
          "id": "Q20",
          "type": "grid",
          "title": COMMON_QUESTION.governance,
          "rows": GOVERNANCE_REQUIREMENTS,
          "columns": REQUIREMENT_SCALE,
          "required": true
        },
        {
          "id": "Q21",
          "type": "mc",
          "title": COMMON_QUESTION.validationFrequency,
          "options": VALIDATION_FREQUENCY_OPTIONS,
          "required": true
        },
        {
          "id": "Q22",
          "type": "checkbox",
          "title": COMMON_QUESTION.validationPractices,
          "options": VALIDATION_PRACTICES,
          "required": false,
          "help": VALIDATION_HELP
        },
        {
          "id": "Q23",
          "type": "checkbox",
          "title": "Which main challenges have you encountered or observed?",
          "options": [
            "Long development time",
            "High development or maintenance cost",
            "High technical-skill requirements",
            "Maintenance complexity",
            "Integration complexity",
            "Limited availability of qualified developers",
            "Documentation burden",
            "Security or compliance effort",
            "Difficulty coordinating or scaling the development team",
            "No major challenge observed",
            "Other"
          ],
          "required": false,
          "help": "Select all that apply. If you select \"No major challenge observed\", do not select any other option."
        }
      ]
    },
    {
      "key": "S05",
      "title": "S05. A1 Non-Use or Limited Familiarity with traditional code-centric development",
      "description": NON_USE_SECTION_DESCRIPTION,
      "questions": [
        {
          "id": "Q24",
          "type": "checkbox",
          "title": "What has limited your use of this approach?",
          "options": [
            "My role does not require programming",
            "No relevant opportunity or project need",
            "Insufficient skills or high learning effort",
            "Development time is perceived as too long",
            "Cost, or staffing requirements are too high",
            "Maintenance or integration is perceived as complex",
            "Security, compliance, or governance constraints",
            "LCNC is more suitable for my work",
            "GenAI-assisted development is more suitable for my work",
            "My organisation favours other approaches",
            "I am not sufficiently familiar with this approach",
            "Other"
          ],
          "required": false
        },
        {
          "id": "Q25",
          "type": "mc",
          "title": COMMON_QUESTION.futureIntention,
          "options": FUTURE_INTENTION_OPTIONS,
          "required": true
        }
      ]
    },
    {
      "key": "S06",
      "title": "S06. A2 Low-Code/No-Code",
      "description": "Low-Code/No-Code development uses visual, configuration-driven, model-driven, or platform-based mechanisms to build software with reduced manual coding.",
      "questions": [
        {
          "id": "Q26",
          "type": "mc",
          "title": "What is your experience with " + APPROACH.A2 + "?",
          "options": EXPERIENCE_OPTIONS,
          "required": true,
          "help": BASE_GATEWAY_HELP
        }
      ]
    },
    {
      "key": "S07",
      "title": "S07. A2 Detailed Experience with Low-Code/No-Code",
      "description": DETAILED_SECTION_DESCRIPTION,
      "questions": [
        {
          "id": "Q27",
          "type": "checkbox",
          "title": "Which type of LCNC environment have you used, observed, or built internally?",
          "options": [
            "Visual app builder",
            "Workflow automation platform",
            "Dashboard or reporting builder",
            "Business-process automation platform",
            "Model-driven low-code platform",
            "CMS or website builder",
            "Enterprise platform with low-code extensions",
            "Self-developed or in-house low-code/no-code platform",
            "Self-developed visual or configuration-based application builder",
            "Internal workflow/app builder developed by my team or organisation",
            "Custom templates, components, or extensions built on top of an LCNC platform",
            "I do not know",
            "Other"
          ],
          "required": false,
          "help": "If you select \"I do not know\", do not select another option."
        },
        {
          "id": "Q28",
          "type": "mc",
          "title": COMMON_QUESTION.frequency,
          "options": FREQUENCY_OPTIONS,
          "required": true
        },
        {
          "id": "Q29",
          "type": "mc",
          "title": COMMON_QUESTION.duration,
          "options": DURATION_OPTIONS,
          "required": true
        },
        {
          "id": "Q30",
          "type": "mc",
          "title": COMMON_QUESTION.maturity,
          "options": MATURITY_OPTIONS,
          "required": true
        },
        {
          "id": "Q31",
          "type": "checkbox",
          "title": COMMON_QUESTION.contexts,
          "options": PROJECT_CONTEXTS,
          "required": true
        },
        {
          "id": "Q32",
          "type": "checkbox",
          "title": COMMON_QUESTION.phases,
          "options": SDLC_PHASES,
          "required": true
        },
        {
          "id": "Q33",
          "type": "checkbox",
          "title": COMMON_QUESTION.motivations,
          "options": MOTIVATION_OPTIONS,
          "required": true
        },
        {
          "id": "Q34",
          "type": "grid",
          "title": COMMON_QUESTION.technicalRating,
          "rows": TECHNICAL_CRITERIA,
          "columns": RATING_SCALE,
          "required": true
        },
        {
          "id": "Q35",
          "type": "grid",
          "title": COMMON_QUESTION.organisationalRating,
          "rows": withAttentionCheck_(ORGANISATIONAL_HUMAN_CRITERIA, 'Acceptable'),
          "columns": RATING_SCALE,
          "required": true
        },
        {
          "id": "Q36",
          "type": "grid",
          "title": COMMON_QUESTION.governance,
          "rows": GOVERNANCE_REQUIREMENTS,
          "columns": REQUIREMENT_SCALE,
          "required": true
        },
        {
          "id": "Q37",
          "type": "mc",
          "title": COMMON_QUESTION.validationFrequency,
          "options": VALIDATION_FREQUENCY_OPTIONS,
          "required": true
        },
        {
          "id": "Q38",
          "type": "checkbox",
          "title": COMMON_QUESTION.validationPractices,
          "options": VALIDATION_PRACTICES,
          "required": false,
          "help": VALIDATION_HELP
        },
        {
          "id": "Q39",
          "type": "checkbox",
          "title": "Which LCNC-specific benefits have you observed?",
          "options": [
            "Rapid prototyping through visual or configuration-based development",
            "Faster application development and delivery",
            "Reduced need for advanced programming skills",
            "Greater participation of business users or citizen developers",
            "Workflow and business-process automation",
            "Better collaboration between IT and business teams",
            "Easier standardisation of common application patterns",
            "No LCNC-specific benefit observed",
            "Other"
          ],
          "required": false,
          "help": "If you select \"No LCNC-specific benefit observed\", do not select another option."
        },
        {
          "id": "Q40",
          "type": "checkbox",
          "title": "Which LCNC-specific limitations or risks have you observed?",
          "options": [
            "Vendor lock-in",
            "Platform or licence cost",
            "Limited customisation",
            "Performance or scalability limitations",
            "Integration difficulties",
            "Security or compliance concerns",
            "Data privacy concerns",
            "Bias or unfair automated decisions",
            "Limited control over generated code or platform logic",
            "Long-term maintenance difficulty",
            "Unclear ownership between IT and business users",
            "Difficulty moving prototypes into production",
            "No major LCNC-specific limitation observed",
            "Other"
          ],
          "required": false,
          "help": "If you select \"No major LCNC-specific limitation observed\", do not select another option."
        },
        {
          "id": "Q41",
          "type": "checkbox",
          "title": "What is needed before an LCNC application enters production?",
          "options": [
            "IT and architecture approval",
            "Security, privacy, and compliance review",
            "Integration, performance, and quality testing",
            "Clear ownership and accountability",
            "Exit or migration plan",
            "Documentation",
            "Citizen-developer training",
            "No additional condition",
            "Other"
          ],
          "required": false,
          "help": "If you select \"No additional condition\", do not select another option."
        }
      ]
    },
    {
      "key": "S08",
      "title": "S08. A2 Non-Use or Limited Familiarity",
      "description": NON_USE_SECTION_DESCRIPTION,
      "questions": [
        {
          "id": "Q42",
          "type": "checkbox",
          "title": "What has limited your use of LCNC development?",
          "options": [
            "Lack of awareness",
            "No suitable use case",
            "Lack of organisational support",
            "Lack of training or skills",
            "Vendor lock-in concerns",
            "Limited customisation",
            "Integration complexity",
            "Security, privacy, or compliance concerns",
            "Performance or scalability concerns",
            "Platform or licence cost",
            "Preference for traditional development",
            "Preference for GenAI-assisted development",
            "Other"
          ],
          "required": false
        },
        {
          "id": "Q43",
          "type": "mc",
          "title": COMMON_QUESTION.futureIntention,
          "options": FUTURE_INTENTION_OPTIONS,
          "required": true
        }
      ]
    },
    {
      "key": "S09",
      "title": "S09. A3 GenAI-Assisted Development",
      "description": "GenAI-assisted development uses generative models or AI coding assistants to support software activities such as requirements, design, coding, testing, debugging, review, documentation, and maintenance.",
      "questions": [
        {
          "id": "Q44",
          "type": "mc",
          "title": "What is your experience with " + APPROACH.A3 + "?",
          "options": EXPERIENCE_OPTIONS,
          "required": true,
          "help": BASE_GATEWAY_HELP
        }
      ]
    },
    {
      "key": "S10",
      "title": "S10. A3 Detailed Experience with GenAI-Assisted Development",
      "description": DETAILED_SECTION_DESCRIPTION + " Answer in general terms; do not name a product, vendor, or tool.",
      "questions": [
        {
          "id": "Q45",
          "type": "checkbox",
          "title": "Which type of GenAI development tool have you used, observed, or built internally?",
          "options": [
            "General-purpose conversational assistant",
            "AI coding assistant integrated into an IDE",
            "AI-assisted code completion tool",
            "AI-based testing or debugging assistant",
            "AI documentation or explanation tool",
            "Locally hosted or private LLM",
            "Enterprise-approved GenAI tool",
            "Self-developed or in-house GenAI assistant for software development",
            "Self-developed codebase-aware assistant using internal documentation or repositories",
            "Custom prompt library, agent workflow, or automation pipeline built by my team",
            "Internal GenAI tool integrated with IDE, CI/CD, testing, or documentation workflows",
            "I do not know",
            "Other"
          ],
          "required": false,
          "help": "If you select \"I do not know\", do not select another option."
        },
        {
          "id": "Q46",
          "type": "mc",
          "title": COMMON_QUESTION.frequency,
          "options": FREQUENCY_OPTIONS,
          "required": true
        },
        {
          "id": "Q47",
          "type": "mc",
          "title": COMMON_QUESTION.duration,
          "options": DURATION_OPTIONS,
          "required": true
        },
        {
          "id": "Q48",
          "type": "mc",
          "title": COMMON_QUESTION.maturity,
          "options": MATURITY_OPTIONS,
          "required": true
        },
        {
          "id": "Q49",
          "type": "checkbox",
          "title": COMMON_QUESTION.contexts,
          "options": PROJECT_CONTEXTS,
          "required": true
        },
        {
          "id": "Q50",
          "type": "checkbox",
          "title": COMMON_QUESTION.phases,
          "options": SDLC_PHASES,
          "required": true
        },
        {
          "id": "Q51",
          "type": "checkbox",
          "title": COMMON_QUESTION.motivations,
          "options": MOTIVATION_OPTIONS,
          "required": true
        },
        {
          "id": "Q52",
          "type": "grid",
          "title": COMMON_QUESTION.technicalRating,
          "rows": TECHNICAL_CRITERIA,
          "columns": RATING_SCALE,
          "required": true
        },
        {
          "id": "Q53",
          "type": "grid",
          "title": COMMON_QUESTION.organisationalRating,
          "rows": ORGANISATIONAL_HUMAN_CRITERIA,
          "columns": RATING_SCALE,
          "required": true
        },
        {
          "id": "Q54",
          "type": "grid",
          "title": COMMON_QUESTION.governance,
          "rows": GOVERNANCE_REQUIREMENTS,
          "columns": REQUIREMENT_SCALE,
          "required": true
        },
        {
          "id": "Q55",
          "type": "checkbox",
          "title": "Which activities have you used or observed GenAI supporting?",
          "options": [
            "Requirements clarification",
            "Design or architecture suggestions",
            "Code generation",
            "Code completion",
            "Debugging",
            "Refactoring",
            "Test generation",
            "Code review",
            "Documentation",
            "Deployment scripts or configuration",
            "Maintenance or code understanding",
            "Learning or technical explanation",
            "Other"
          ],
          "required": true
        },
        {
          "id": "Q56",
          "type": "mc",
          "title": COMMON_QUESTION.validationFrequency,
          "options": VALIDATION_FREQUENCY_OPTIONS,
          "required": true
        },
        {
          "id": "Q57",
          "type": "checkbox",
          "title": COMMON_QUESTION.validationPractices,
          "options": VALIDATION_PRACTICES,
          "required": false,
          "help": VALIDATION_HELP
        },
        {
          "id": "Q58",
          "type": "checkbox",
          "title": "Which GenAI-specific risks or challenges have you observed?",
          "options": [
            "Hallucinated or incorrect outputs",
            "Security vulnerabilities",
            "Privacy or confidential-data leakage",
            "Bias or unfair outputs",
            "Limited transparency or explainability",
            "Inconsistent output quality",
            "Verification burden",
            "Difficulty understanding generated code",
            "Copyright, licence, or intellectual-property concerns",
            "Overdependence on AI tools",
            "Reduced independent problem-solving",
            "Technical-skill degradation",
            "Maintenance complexity",
            "No major GenAI-specific risk observed",
            "Other"
          ],
          "required": false,
          "help": "If you select \"No major GenAI-specific risk observed\", do not select another option."
        },
        {
          "id": "Q59",
          "type": "grid",
          "title": "How much do you agree with these statements about GenAI?",
          "rows": [
            "GenAI improves developer productivity.",
            "GenAI increases the need for verification.",
            "GenAI outputs require human supervision.",
            "GenAI can support learning and skill development.",
            "Frequent GenAI use may reduce independent problem-solving.",
            "GenAI is more useful as an assistant than as a full developer replacement.",
            "GenAI can replace software developers in most professional software-development tasks.",
            "Attention check: for data-quality purposes, select \"Unable to assess\" for this row."
          ],
          "columns": AGREEMENT_SCALE,
          "required": true
        }
      ]
    },
    {
      "key": "S11",
      "title": "S11. A3 Non-Use or Limited Familiarity",
      "description": NON_USE_SECTION_DESCRIPTION,
      "questions": [
        {
          "id": "Q60",
          "type": "checkbox",
          "title": "What has limited your use of GenAI-assisted development?",
          "options": [
            "Lack of awareness or training",
            "No suitable use case",
            "Organisational policy prohibits or limits use",
            "Security or privacy concerns",
            "Incorrect-output or hallucination concerns",
            "Intellectual-property, copyright, or licence concerns",
            "Lack of trust",
            "Integration difficulty",
            "Cost",
            "Fear of overdependence or skill degradation",
            "Preference for existing approaches or tools",
            "Other"
          ],
          "required": false
        },
        {
          "id": "Q61",
          "type": "mc",
          "title": COMMON_QUESTION.futureIntention,
          "options": FUTURE_INTENTION_OPTIONS,
          "required": true
        }
      ]
    },
    {
      "key": "S12",
      "title": "S12. A4 Hybrid Development Strategy",
      "description": "Hybrid development deliberately combines two or more of the following in the same project or workflow: traditional code-centric development, LCNC, and GenAI-assisted development.\n\nIncidental, one-off use of an AI search tool does not by itself constitute a hybrid development strategy.",
      "questions": [
        {
          "id": "Q62",
          "type": "mc",
          "title": "What is your experience with " + APPROACH.A4 + "?",
          "options": EXPERIENCE_OPTIONS,
          "required": true
        }
      ]
    },
    {
      "key": "S13",
      "title": "S13. A4 Detailed Experience with a Hybrid Strategy",
      "description": DETAILED_SECTION_DESCRIPTION + " When several hybrid combinations apply, later detailed ratings should refer to the selected main combination or to your overall hybrid experience.",
      "questions": [
        {
          "id": "Q63",
          "type": "grid",
          "title": "For each hybrid combination, how often have you used or observed it?",
          "rows": HYBRID_COMBINATIONS,
          "columns": HYBRID_FREQUENCY_COLUMNS,
          "required": true
        },
        {
          "id": "Q64",
          "type": "grid",
          "title": "For how long have you used or observed each hybrid combination?",
          "rows": HYBRID_COMBINATIONS,
          "columns": HYBRID_DURATION_COLUMNS,
          "required": true
        },
        {
          "id": "Q65",
          "type": "grid",
          "title": "What is the most advanced use you have seen for each hybrid combination?",
          "rows": HYBRID_COMBINATIONS,
          "columns": HYBRID_MATURITY_COLUMNS,
          "required": true
        },
        {
          "id": "Q66",
          "type": "checkboxGrid",
          "title": "In which project contexts have you used or observed each hybrid combination?",
          "rows": HYBRID_COMBINATIONS,
          "columns": HYBRID_PROJECT_CONTEXT_COLUMNS,
          "required": true,
          "help": "Select all that apply for each hybrid combination. If a combination was not used or observed, select only \"Not used or not observed\"."
        },
        {
          "id": "Q67",
          "type": "checkboxGrid",
          "title": "In which software-lifecycle phases have you used or observed each hybrid combination?",
          "rows": HYBRID_COMBINATIONS,
          "columns": HYBRID_SDLC_COLUMNS,
          "required": true,
          "help": "Select all that apply for each hybrid combination. If a combination was not used or observed, select only \"Not used or not observed\"."
        },
        {
          "id": "Q68",
          "type": "checkboxGrid",
          "title": "What mainly motivated the use of each hybrid combination?",
          "rows": HYBRID_COMBINATIONS,
          "columns": HYBRID_MOTIVATION_COLUMNS,
          "required": true,
          "help": "Select the main motivations for each hybrid combination, preferably up to five per row. If a combination was not used or observed, select only \"Not used or not observed\"."
        },
        {
          "id": "Q69",
          "type": "mc",
          "title": "Which hybrid combination should your following detailed evaluation mainly refer to?",
          "options": [
            "H1: Traditional development + GenAI",
            "H2: Traditional development + LCNC",
            "H3: LCNC + GenAI",
            "H4: Traditional development + LCNC + GenAI",
            "I will answer based on my overall hybrid experience",
            "Unable to determine"
          ],
          "required": true,
          "help": "If you used several hybrid combinations, choose the one you know best or used most substantially. If none can be isolated, select overall hybrid experience."
        },
        {
          "id": "Q70",
          "type": "grid",
          "title": "Based on the hybrid combination selected above, or on your overall hybrid experience if selected, how would you rate the hybrid strategy on these technical criteria?",
          "rows": TECHNICAL_CRITERIA,
          "columns": RATING_SCALE,
          "required": true
        },
        {
          "id": "Q71",
          "type": "grid",
          "title": "Based on the hybrid combination selected above, or on your overall hybrid experience if selected, how would you rate its organisational and human impact?",
          "rows": withAttentionCheck_(ORGANISATIONAL_HUMAN_CRITERIA, 'Poor'),
          "columns": RATING_SCALE,
          "required": true
        },
        {
          "id": "Q72",
          "type": "grid",
          "title": "Based on the hybrid combination selected above, or on your overall hybrid experience if selected, how much governance or supervision does this hybrid strategy require?",
          "rows": GOVERNANCE_REQUIREMENTS,
          "columns": REQUIREMENT_SCALE,
          "required": true
        },
        {
          "id": "Q73",
          "type": "mc",
          "title": "Based on the hybrid combination selected above, how often are artefacts produced through this hybrid strategy reviewed or tested before deployment?",
          "options": VALIDATION_FREQUENCY_OPTIONS,
          "required": true
        },
        {
          "id": "Q74",
          "type": "checkbox",
          "title": "Based on the hybrid combination selected above, how are artefacts produced through this hybrid strategy validated?",
          "options": VALIDATION_PRACTICES,
          "required": false,
          "help": VALIDATION_HELP
        },
        {
          "id": "Q75",
          "type": "checkbox",
          "title": "For the hybrid combinations you used or observed, how were the approaches combined?",
          "options": [
            "Layer-based: different approaches for frontend, backend, data, or integration",
            "Function-based: different approaches for different features",
            "Phase-based: different approaches at different lifecycle phases",
            "Role-based: different professional roles use different approaches",
            "Assistant-based: GenAI supports traditional or LCNC work",
            "Prototype-to-production: one approach is used for prototyping and another for production",
            "Governance-based: approach choice depends on risk or compliance constraints",
            "Other"
          ],
          "required": true
        },
        {
          "id": "Q76",
          "type": "checkbox",
          "title": "Where did teams switch between or combine approaches?",
          "options": [
            "Requirements to design",
            "Design to implementation",
            "Prototype to production implementation",
            "Generated artefact to manual refinement",
            "Implementation to testing",
            "Development to security or compliance review",
            "Deployment to maintenance",
            "Business-user work to professional-developer work",
            "Other"
          ],
          "required": false
        },
        {
          "id": "Q77",
          "type": "grid",
          "title": "In hybrid projects, how clear is responsibility for each of the following?",
          "rows": [
            "Quality of the final software",
            "Security of the final software",
            "Long-term maintenance of the final software"
          ],
          "columns": [
            "Very unclear",
            "Unclear",
            "Moderately clear",
            "Clear",
            "Very clear",
            "Unable to assess"
          ],
          "required": true
        },
        {
          "id": "Q78",
          "type": "checkbox",
          "title": "Which hybrid-specific challenges have you observed?",
          "options": [
            "Integration complexity",
            "Tool interoperability",
            "Governance complexity",
            "Responsibility ambiguity",
            "Quality-assurance difficulty",
            "Security or privacy concerns",
            "Bias inherited from automated or AI components",
            "Maintenance difficulty",
            "Lack of standards",
            "Coordination between technical and non-technical users",
            "Difficulty moving prototypes into production",
            "No major hybrid-specific challenge observed",
            "Other"
          ],
          "required": false,
          "help": "If you select \"No major hybrid-specific challenge observed\", do not select another option."
        },
        {
          "id": "Q79",
          "type": "mc",
          "title": "For the hybrid combination selected above, which single-approach alternative is the most appropriate reference?",
          "options": HYBRID_REFERENCE_OPTIONS,
          "required": true,
          "help": "Choose the approach that could most plausibly have been used alone for the same work. If no meaningful reference exists, select the corresponding no-reference option."
        },
        {
          "id": "Q80",
          "type": "grid",
          "title": "Compared with the selected single-approach reference, how did the selected hybrid combination affect these outcomes?",
          "rows": HYBRID_EFFECT_CRITERIA,
          "columns": HYBRID_EFFECT_SCALE,
          "required": true,
          "help": "If no meaningful single-approach reference exists, select \"Unable to assess\"."
        },
        {
          "id": "Q81",
          "type": "grid",
          "title": "For the selected hybrid combination, which component appeared to contribute most to each observed benefit?",
          "rows": [
            "Faster delivery and productivity",
            "Better quality and correctness",
            "Better maintainability",
            "Better security or compliance",
            "Better integration and flexibility",
            "Better accessibility, learning, or collaboration",
            "Better governance or technical control"
          ],
          "columns": HYBRID_CONTRIBUTION_COLUMNS,
          "required": false,
          "help": "Optional. Select only components that were part of the selected hybrid combination. If you selected overall hybrid experience, answer only when you can identify the contributing component."
        }
      ]
    },
    {
      "key": "S14",
      "title": "S14. A4 Non-Use or Limited Familiarity with Hybrid Strategies",
      "description": NON_USE_SECTION_DESCRIPTION,
      "questions": [
        {
          "id": "Q82",
          "type": "checkbox",
          "title": "What has limited your use of hybrid development?",
          "options": [
            "No identified need",
            "Lack of experience with one or more approaches",
            "Integration complexity",
            "Governance complexity",
            "Security or compliance concerns",
            "Unclear responsibility",
            "Tool incompatibility",
            "Maintenance concerns",
            "Cost",
            "Organisational resistance",
            "Other"
          ],
          "required": false
        },
        {
          "id": "Q83",
          "type": "mc",
          "title": HYBRID_QUESTION.futureIntention,
          "options": FUTURE_INTENTION_OPTIONS,
          "required": true
        },
        {
          "id": "Q84",
          "type": "mc",
          "title": "Which future hybrid combination seems most plausible?",
          "options": [
            "H1: Traditional development + GenAI",
            "H2: Traditional development + LCNC",
            "H3: LCNC + GenAI",
            "H4: Traditional development + LCNC + GenAI",
            "Other",
            "I do not expect to use a hybrid strategy",
            "I do not know"
          ],
          "required": true
        }
      ]
    },
    {
      "key": "S15",
      "title": "S15. Base-Approach Comparison Eligibility",
      "description": "Direct comparison is meaningful only when the respondent has personally used at least two base approaches: A1 traditional development, A2 LCNC, or A3 GenAI-assisted development. Hybrid experience can support comparison only when the contribution of at least two base components can be assessed separately.",
      "questions": [
        {
          "id": "Q85",
          "type": "mc",
          "title": "Have you personally used at least two base approaches in the same project or in comparable project contexts?",
          "options": [
            "Yes",
            "No",
            "Unsure"
          ],
          "required": true,
          "help": "A hybrid project counts only if you can assess at least two base components separately."
        }
      ]
    },
    {
      "key": "S16",
      "title": "S16. Direct Comparison of Base Approaches",
      "description": "Compare only A1 traditional development, A2 LCNC, and A3 GenAI-assisted development based on your own direct use. Hybrid experience may be used only when you can distinguish the contribution of its base components.",
      "questions": [
        {
          "id": "Q86",
          "type": "checkbox",
          "title": "Which base approaches can you compare from your own direct use?",
          "options": BASE_APPROACH_OPTIONS,
          "required": true,
          "validation": {
            "min": 2
          }
        },
        {
          "id": "Q87",
          "type": "grid",
          "title": "Which base approach performed best on each technical criterion?",
          "rows": CORE_TECHNICAL_COMPARISON_CRITERIA,
          "columns": BASE_COMPARISON_COLUMNS,
          "required": true,
          "help": "Select an approach only if it was selected in Q86."
        },
        {
          "id": "Q88",
          "type": "grid",
          "title": "Which base approach performed best on each cross-cutting criterion?",
          "rows": [
            "Integration with existing systems",
            "Cost efficiency",
            "Flexibility and customisation",
            "Long-term ownership and control"
          ],
          "columns": BASE_COMPARISON_COLUMNS,
          "required": true,
          "help": "Select an approach only if it was selected in Q86."
        },
        {
          "id": "Q89",
          "type": "grid",
          "title": "Which development strategy is most suitable for each project context?",
          "rows": PROJECT_CONTEXTS.slice(0, -1),
          "columns": STRATEGY_SELECTION_COLUMNS,
          "required": true
        },
        {
          "id": "Q90",
          "type": "grid",
          "title": "How important are these criteria when selecting an approach or strategy?",
          "rows": withAttentionCheck_(SELECTION_CRITERIA, 'Moderately important'),
          "columns": IMPORTANCE_SCALE,
          "required": true
        },
        {
          "id": "Q91",
          "type": "checkbox",
          "title": "What evidence supports your comparison or strategy selection?",
          "options": [
            "Measured project outcomes",
            "Delivery-time or cost records",
            "Defect, test, or quality data",
            "Security or compliance review",
            "Maintenance experience after deployment",
            "Team or stakeholder feedback",
            "Personal judgement without formal measurement",
            "Other"
          ],
          "required": true
        }
      ]
    },
    {
      "key": "S17",
      "title": "S17. Governance, Human Factors, and Future Use",
      "description": "This section asks about organisational practice and future expectations. Use \"I do not know\", \"Not applicable\", or \"Unable to assess\" where appropriate.",
      "questions": [
        {
          "id": "Q92",
          "type": "grid",
          "title": "What guidance does your organisation have for each approach or strategy?",
          "rows": [
            "Traditional code-centric development",
            "LCNC platforms",
            "GenAI development tools",
            "Hybrid development models"
          ],
          "columns": [
            "Clear formal policies",
            "Partial or informal guidance",
            "No policy",
            "I do not know",
            "Not applicable"
          ],
          "required": true
        },
        {
          "id": "Q93",
          "type": "checkbox",
          "title": "Which controls are used before automated artefacts are deployed?",
          "options": [
            "Approved tools and access control",
            "Architecture and human review",
            "Automated testing or static analysis",
            "Security, privacy, or confidentiality review",
            "Performance or reliability testing",
            "Audit logs, traceability, or documentation",
            "Compliance approval and named accountability",
            "No formal control",
            "I do not know",
            "Not applicable",
            "Other"
          ],
          "required": false,
          "help": "Select the controls you know are applied. If you select \"No formal control\", \"I do not know\", or \"Not applicable\", do not select another option."
        },
        {
          "id": "Q94",
          "type": "checkbox",
          "title": "How is sensitive information protected when using LCNC or GenAI?",
          "options": [
            "Such data is prohibited in external tools",
            "Only approved enterprise tools may be used",
            "Data is anonymised or minimised before use",
            "Access controls and contractual safeguards are applied",
            "Locally hosted or private models/platforms are used",
            "Use is evaluated case by case",
            "No formal rule exists",
            "I do not know",
            "Not applicable",
            "Other"
          ],
          "required": false,
          "help": "Select all known safeguards. If you select \"No formal rule exists\", \"I do not know\", or \"Not applicable\", do not select another option."
        },
        {
          "id": "Q95",
          "type": "grid",
          "title": "How much do you agree with these statements?",
          "rows": [
            "Automation can improve software-development productivity.",
            "Automation can support learning and knowledge access.",
            "Automation can improve collaboration between technical and non-technical users.",
            "Frequent automation may reduce independent problem-solving.",
            "Frequent automation may create overdependence on tools.",
            "Human supervision remains essential for software quality and safety.",
            "Hybrid models can balance delivery speed with technical control.",
            "Hybrid models can increase coordination and governance complexity.",
            "Attention check: for data-quality purposes, select \"Agree\" for this row."
          ],
          "columns": AGREEMENT_SCALE,
          "required": true
        },
        {
          "id": "Q96",
          "type": "grid",
          "title": "How will your use of each approach or strategy change over two years?",
          "rows": [
            "A1 Traditional code-centric development",
            "A2 Low-Code/No-Code",
            "A3 GenAI-assisted development",
            "A4 Hybrid development strategy"
          ],
          "columns": [
            "Strongly decrease",
            "Slightly decrease",
            "Remain stable",
            "Slightly increase",
            "Strongly increase",
            "I do not use it and do not expect to",
            "Unable to predict"
          ],
          "required": true
        },
        {
          "id": "Q97",
          "type": "checkbox",
          "title": "What would most increase adoption of LCNC, GenAI, or hybrid development?",
          "options": [
            "Stronger evidence of productivity or quality benefits",
            "Better integration with existing systems",
            "Better security, privacy, or compliance guarantees",
            "Clear governance and accountability",
            "Better testing and validation methods",
            "Lower cost",
            "Reduced vendor lock-in",
            "Better training and documentation",
            "Availability of skilled staff",
            "Successful long-term production examples",
            "No additional condition would increase adoption",
            "Other"
          ],
          "required": false,
          "help": "Select no more than three options. If you select \"No additional condition would increase adoption\", do not select another option.",
          "validation": {
            "max": 3
          }
        },
        {
          "id": "Q98",
          "type": "mc",
          "title": "Which recommendation best reflects your current view?",
          "options": [
            "Primarily A1 Traditional development",
            "Primarily A2 LCNC",
            "Primarily A3 GenAI-assisted development",
            "H1: Traditional development + GenAI",
            "H2: Traditional development + LCNC",
            "H3: LCNC + GenAI",
            "H4: Traditional development + LCNC + GenAI",
            "The appropriate strategy depends entirely on the project context",
            "I cannot make a recommendation"
          ],
          "required": true
        }
      ]
    },
    {
      "key": "S18",
      "title": "S18. Final Confidence and Open Feedback",
      "description": "This is the last section. Thank you for the time you have already given to this study.",
      "questions": [
        {
          "id": "Q99",
          "type": "grid",
          "title": "Please answer both rows.",
          "rows": [
            "Overall, how confident are you in the answers you provided?",
            "Attention check: for data-quality purposes, select \"Confident\" for this row."
          ],
          "columns": [
            "Very confident",
            "Confident",
            "Moderately confident",
            "Slightly confident",
            "Not confident"
          ],
          "required": true
        },
      ]
    },
    {
      "key": "S19",
      "title": "Not eligible for this study",
      "description": "Thank you. Based on your answer to the eligibility question, this questionnaire is not intended for your profile. You can submit now.",
      "questions": []
    }
  ]
};

function createSoftwareApproachesSurvey() {
  const form = FormApp.getActiveForm() || FormApp.create(SURVEY_CONFIG.formTitle);
  resetForm_(form);

  form.setTitle(toGoogleFormsText_(SURVEY_CONFIG.formTitle))
      .setDescription(toGoogleFormsText_(SURVEY_CONFIG.sections[0].description))
      .setProgressBar(true)
      .setAllowResponseEdits(false)
      .setShowLinkToRespondAgain(false)
      .setConfirmationMessage('Thank you for your participation!\nYour response has been recorded.\nYour contributions will help advance research on modern software development practices.\n\nFor any questions concerning the study or to receive a summary of its results, please feel free to contact us at:\n📧 samira.khalfaoui@etu.uae.ac.ma');


  // Optional: set to true in SURVEY_CONFIG if you need built-in email collection for deduplication.
  try { form.setCollectEmail(!!SURVEY_CONFIG.collectEmail); } catch (e) { Logger.log('setCollectEmail not available in this context: ' + e); }
  try { form.setShuffleQuestions(false); } catch (e) { Logger.log('setShuffleQuestions not available in this context: ' + e); }
  try { form.setLimitOneResponsePerUser(false); } catch (e) { Logger.log('setLimitOneResponsePerUser not available in this context: ' + e); }

  const pages = {};
  const items = {};

  SURVEY_CONFIG.sections.forEach((section, index) => {
    if (index > 0) {
      pages[section.key] = form.addPageBreakItem()
        .setTitle(toGoogleFormsText_(section.title))
        .setHelpText(toGoogleFormsText_(section.description || ''));
    }
    section.questions.forEach(q => {
      items[q.id] = addQuestion_(form, q);
    });
  });

  applyRouting_(pages, items);

  Logger.log('Edit URL: ' + form.getEditUrl());
  Logger.log('Published URL: ' + form.getPublishedUrl());
  return form.getEditUrl();
}

function resetForm_(form) {
  const items = form.getItems();

  // Existing branching can prevent deletion of referenced page breaks.
  // Convert routed choices to ordinary choices and reset section navigation
  // before removing any item.
  items.forEach(item => {
    const type = item.getType();

    if (type === FormApp.ItemType.MULTIPLE_CHOICE) {
      clearChoiceNavigation_(item.asMultipleChoiceItem());
    } else if (type === FormApp.ItemType.LIST) {
      clearChoiceNavigation_(item.asListItem());
    } else if (type === FormApp.ItemType.PAGE_BREAK) {
      item.asPageBreakItem().setGoToPage(FormApp.PageNavigationType.CONTINUE);
    }
  });

  for (let i = items.length - 1; i >= 0; i--) {
    form.deleteItem(i);
  }
}

function clearChoiceNavigation_(item) {
  const labels = item.getChoices().map(choice => choice.getValue());
  if (labels.length > 0) {
    item.setChoiceValues(labels);
  }
}

function addQuestion_(form, q) {
  let item;

  if (q.type === 'mc') {
    item = form.addMultipleChoiceItem();
    setChoicesMaybeOther_(item, q.options);
  } else if (q.type === 'checkbox') {
    item = form.addCheckboxItem();
    setChoicesMaybeOther_(item, q.options);
    if (q.validation) {
      let builder = FormApp.createCheckboxValidation();
      if (q.validation.min !== undefined) builder = builder.requireSelectAtLeast(q.validation.min);
      if (q.validation.max !== undefined) builder = builder.requireSelectAtMost(q.validation.max);
      item.setValidation(builder.build());
    }
  } else if (q.type === 'grid') {
    item = form.addGridItem()
      .setRows(toGoogleFormsTextList_(q.rows))
      .setColumns(toGoogleFormsTextList_(q.columns));
  } else if (q.type === 'checkboxGrid') {
    item = form.addCheckboxGridItem()
      .setRows(toGoogleFormsTextList_(q.rows))
      .setColumns(toGoogleFormsTextList_(q.columns));
  } else if (q.type === 'paragraph') {
    item = form.addParagraphTextItem();
  } else {
    throw new Error('Unsupported question type: ' + q.type + ' for ' + q.id);
  }

  setQuestionTitle_(item, q);
  if (q.help) item.setHelpText(toGoogleFormsText_(q.help));
  item.setRequired(!!q.required);
  return item;
}

/**
 * Google Forms renders question titles in its native bold question style.
 * Apps Script accepts only plain-text titles, so HTML or Markdown cannot
 * apply additional rich-text styling.
 */
function setQuestionTitle_(item, q) {
  item.setTitle(toGoogleFormsText_(q.id + '. ' + q.title));
  return item;
}

function toGoogleFormsText_(value) {
  return String(value == null ? '' : value).replace(/`([^`]*)`/g, '$1');
}

function toGoogleFormsTextList_(values) {
  return values.map(value => toGoogleFormsText_(value));
}

function setChoicesMaybeOther_(item, options) {
  const plainOptions = toGoogleFormsTextList_(options);
  const hasOther = plainOptions.indexOf('Other') !== -1;
  const normalOptions = plainOptions.filter(o => o !== 'Other');
  item.setChoiceValues(normalOptions);
  if (hasOther && typeof item.showOtherOption === 'function') {
    item.showOtherOption(true);
  }
}

function applyRouting_(pages, items) {
  const SUBMIT = FormApp.PageNavigationType.SUBMIT;

  // Consent and eligibility.
  setRoutedChoices_(items.Q01, [
    ['Yes, I agree to participate', pages.S01],
    ['No, I do not agree', SUBMIT]
  ]);
  setRoutedChoices_(items.Q02, [
    ['Yes', pages.S02],
    ['No', pages.S19]
  ]);

  // After-section routes that do not depend on a question.
  pages.S02.setGoToPage(pages.S03);
  pages.S04.setGoToPage(pages.S06);
  pages.S05.setGoToPage(pages.S06);
  pages.S07.setGoToPage(pages.S09);
  pages.S08.setGoToPage(pages.S09);
  pages.S10.setGoToPage(pages.S12);
  pages.S11.setGoToPage(pages.S12);
  pages.S13.setGoToPage(pages.S15);
  pages.S14.setGoToPage(pages.S15);
  pages.S16.setGoToPage(pages.S17);
  pages.S17.setGoToPage(pages.S18);
  pages.S18.setGoToPage(SUBMIT);
  pages.S19.setGoToPage(SUBMIT);

  // A1 gateway.
  setRoutedChoices_(items.Q10, [
    ['I have personally used it during the last 12 months', pages.S04],
    ['I have personally used it, but not during the last 12 months', pages.S04],
    ['I have closely observed its use in my team or organisation', pages.S04],
    ['I only have theoretical or general familiarity with it', pages.S05],
    ['I have no familiarity or experience with it', pages.S05]
  ]);

  // A2 gateway.
  setRoutedChoices_(items.Q26, [
    ['I have personally used it during the last 12 months', pages.S07],
    ['I have personally used it, but not during the last 12 months', pages.S07],
    ['I have closely observed its use in my team or organisation', pages.S07],
    ['I only have theoretical or general familiarity with it', pages.S08],
    ['I have no familiarity or experience with it', pages.S08]
  ]);

  // A3 gateway.
  setRoutedChoices_(items.Q44, [
    ['I have personally used it during the last 12 months', pages.S10],
    ['I have personally used it, but not during the last 12 months', pages.S10],
    ['I have closely observed its use in my team or organisation', pages.S10],
    ['I only have theoretical or general familiarity with it', pages.S11],
    ['I have no familiarity or experience with it', pages.S11]
  ]);

  // A4 gateway.
  setRoutedChoices_(items.Q62, [
    ['I have personally used it during the last 12 months', pages.S13],
    ['I have personally used it, but not during the last 12 months', pages.S13],
    ['I have closely observed its use in my team or organisation', pages.S13],
    ['I only have theoretical or general familiarity with it', pages.S14],
    ['I have no familiarity or experience with it', pages.S14]
  ]);

  // Direct-comparison eligibility.
  setRoutedChoices_(items.Q85, [
    ['Yes', pages.S16],
    ['No', pages.S17],
    ['Unsure', pages.S17]
  ]);
}

function setRoutedChoices_(item, pairs) {
  item.setChoices(pairs.map(pair => item.createChoice(toGoogleFormsText_(pair[0]), pair[1])));
}
