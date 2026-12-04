# Independent model governance

## Purpose and boundaries

This module evaluates whether the generated MMM run artifacts contain the minimum
evidence expected for an independent technical review. It is deliberately conservative:
an absent file, unknown status or incomplete gate is never interpreted as a pass.

It separates two decisions:

- **Technical review status** describes evidence completeness and automated consistency.
- **Decision-use status** describes whether the output may be used for real campaign
  decisions. This repository is always marked not approved for real campaign use because
  the selected panel is simulated and no experiment-calibration evidence is supplied.

A complete artifact set can reach \`READY_FOR_INDEPENDENT_REVIEW\`; it cannot become
approved for real advertiser decisions through this automated assessment.

## Run

After a modelling run has written files into \`artifacts/\`:

    python -m mmm_decision_lab.governance --artifacts artifacts

The module writes:

- \`governance_assessment.json\`: machine-readable gates, readiness and findings.
- \`governance_findings.csv\`: severity-based findings register.
- \`governance_summary.md\`: concise human-readable review summary.

The API is also available:

    from mmm_decision_lab.governance import assess_run
    result = assess_run("artifacts")

## Gates

| Gate | Automated evidence |
|---|---|
| Data quality | Required fatal checks from \`data_quality.json\` |
| Dataset provenance | Source URL, immutable source commit and Git blob hash |
| Baseline evaluation | Non-empty train/test samples and chronological dates |
| Evaluation separation | Optimizer end date strictly before the holdout start |
| Meridian sampling | Standard profile and decision-grade flag |
| Meridian model health | Recognised native overall and per-check statuses |
| Diagnostic artifacts | R-hat plot or numeric posterior diagnostics (including the no-plot fallback), prior/posterior, model-fit and predictive-accuracy artifacts |
| Allocation evidence | Optimized and non-optimized allocation exports |
| Sensitivity evidence | A recognised sensitivity output from a separate analysis |

Artifact-presence checks do not certify numeric convergence, model specification,
causal identification, or allocation validity. Meridian health status and R-hat plots
must still be reviewed by a qualified analyst. The sensitivity gate checks the presence
of a report, not whether its findings support stability.

## Finding severity

- **CRITICAL:** a required data-integrity gate failed or the allocation evaluation period
  overlaps the holdout.
- **HIGH:** standard sampling, model-health or core evidence is missing or inadequate.
- **MODERATE:** material supporting evidence such as sensitivity or experimental
  calibration is unavailable.
- **LOW / INFO:** scope, limitations or non-blocking observations.

Findings are evidence-linked and include impact and a recommended next action. They
remain open until a reviewer records a resolution in the review process.

## Known limitations

The automated assessment cannot inspect all Meridian posterior internals from static
HTML plots. It does not calculate new model statistics, infer causal validity, or
approve a channel allocation. It does not replace sensitivity analysis, independent
model review or experiment triangulation.

The run manifest and artifacts must come from the same run directory. Do not mix outputs
from different model runs when preparing a governance assessment.
