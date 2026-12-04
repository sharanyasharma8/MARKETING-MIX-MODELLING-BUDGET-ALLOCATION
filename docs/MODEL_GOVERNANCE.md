# Independent model governance

## Purpose and boundaries

This module evaluates whether a saved MMM run contains sufficient, internally consistent
evidence for independent technical review. It is deliberately fail-closed: missing,
empty, malformed, conflicting or unknown evidence is never interpreted as a pass.

It separates two decisions:

- **Technical readiness** describes evidence completeness and automated consistency.
- **Decision-use status** describes whether the output may be used for real campaign
  decisions. This repository is always marked
  `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`: the selected panel is simulated and no
  genuine experimental calibration is supplied.

A complete evidence bundle cannot create campaign-use approval. Even
`READY_FOR_INDEPENDENT_REVIEW` is not an approval to use the model for real advertiser
decisions.

## Run

After a modelling run has written files into `artifacts/`:

    python -m mmm_decision_lab.governance --artifacts artifacts

The module writes:

- `governance_assessment.json`: machine-readable gates, readiness and findings.
- `governance_findings.csv`: complete findings register.
- `governance_summary.md`: human-readable gate and findings summary.

The API is also available:

    from mmm_decision_lab.governance import assess_run
    result = assess_run("artifacts")

## Technical readiness definitions

| Status | Meaning |
|---|---|
| `NOT_READY` | At least one evidence gate failed. Do not proceed to independent review until the failure is remediated. |
| `REVIEW_REQUIRED` | Evidence is missing, incomplete, warning-level or not independently assessable. A reviewer must resolve the gaps or explicitly document the limitation. |
| `READY_FOR_INDEPENDENT_REVIEW` | Every automated technical evidence gate passed. This only permits independent review; it does not approve campaign use. |

A `FAIL` gate takes precedence over warnings. Otherwise, any `WARNING` or
`NOT_ASSESSED` gate results in `REVIEW_REQUIRED`. The decision-use status remains
blocked independently of technical readiness.

## Integrated review stage statuses

The post-fit workflow uses a separate stage vocabulary:

| Status | Meaning |
|---|---|
| `PASS` | The stage's declared checks completed successfully. This is not campaign-use approval. |
| `WARNING` | Evidence was consumed but has limitations or needs reviewer attention. |
| `NOT_ASSESSED` | The stage could not be assessed or evidence was not supplied; it is not a pass. |
| `NOT_RUN` | The stage was not executed; it is not a pass. |
| `BLOCKED` | Required inputs are missing, contradictory or fail a mandatory prerequisite. |
| `FAILED` | Stage execution or validation raised an error. |

The integrated review's overall status is `BLOCKED` when any stage is `BLOCKED` or
`FAILED`; otherwise it is `WARNING` when any stage is `WARNING` or
`NOT_ASSESSED`; it is `PASS` only when every stage passes. These workflow statuses
do not override the governance decision-use status.

## Evidence gates

| Gate | Required evidence and fail-closed behavior |
|---|---|
| Data quality | Required fatal contract checks from `data_quality.json`; missing checks are not passes and failed checks block readiness. |
| Dataset provenance | Exact pinned dataset URL, immutable Google Meridian source commit and Git blob SHA-1; plausible-looking or different values fail. |
| Primary model artifacts | Non-empty serialized `meridian_model.binpb`, `data_profile.json`, `model_health.html`, `analyzer_summary_metrics.csv` and `channel_summary.csv`. |
| Manifest consistency | Run manifest, data profile, data-quality dimensions and Meridian artifact inventory must agree. |
| Baseline evaluation | Non-empty train/test samples, finite benchmark metrics, predictions and chronological split dates. |
| Evaluation separation | Optimizer end date must precede the reserved holdout start. |
| Meridian sampling | The manifest must contain the full standard profile: 4 chains, 1,000 adaptation draws, 500 burn-in draws, 1,000 kept draws per chain and 500 prior draws. A profile label alone is insufficient. |
| Meridian model health | Recognised native overall and per-check statuses; failed health checks block readiness. |
| Posterior diagnostics | Numeric `posterior_diagnostics.json` and parameter-level R-hat / bulk-ESS table must be present, finite and mutually consistent. R-hat above 1.01 or conflicting summaries fail; divergences remain a warning for analyst review. An HTML plot alone is not numeric convergence evidence. |
| Predictive metrics | A readable predictive-accuracy CSV with at least one data row and finite numeric metrics. |
| Allocation evidence | Both optimized and non-optimized allocation exports must contain data rows and finite numeric values. Presence of empty files is insufficient. |
| Sensitivity evidence | Consume Account 3's aggregator-produced manifest and companion registers. Exactly the seven canonical scenario IDs must appear once each; every scenario must be `COMPLETE` and explicitly decision-evidence eligible; the eligible count must be seven; companion status/failure registers, output tables and matched provenance lineage must agree. Governance does not rerun MCMC or duplicate Account 3's metric aggregation. |
| Experiment calibration | Missing experiment evidence is explicitly `NOT_ASSESSED`; a recorded `NO_EXPERIMENTS_AVAILABLE` remains a warning. No observational or synthetic-data output is described as experimentally calibrated. |

A sensitivity report, summary file or ranking table by itself never implies that the
sensitivity gate passed. Cross-scenario stability is only accepted when the upstream
aggregator says all seven canonical scenarios completed and passed its eligibility and
provenance checks, and the companion evidence is consistent.

Artifact-presence checks do not certify numeric fit quality, model specification,
causal identification or allocation validity. Native health and posterior diagnostics
still require qualified analyst review. The governance layer checks the upstream
sensitivity eligibility contract; it does not recalculate that contract.

## Findings register

Each finding must have a unique identifier, severity, category, explicit description,
evidence reference, impact, recommended remediation and status. Supported severities
are `CRITICAL`, `HIGH`, `MODERATE`, `LOW` and `INFO`. Findings are emitted to JSON
and CSV, and the Markdown summary includes every finding and explicitly counts
unresolved HIGH/CRITICAL items. The writer rejects duplicate IDs or incomplete
finding records rather than silently dropping them.

Findings remain `OPEN` until a reviewer records a resolution in the review process.
Warnings and unresolved HIGH/CRITICAL items are not filtered out of report generation.

## Finding severity

- **CRITICAL:** invalid or conflicting source/model provenance, material manifest
  inconsistency, required data-integrity failure or optimizer/holdout leakage.
- **HIGH:** missing or failed primary model, predictive, posterior, sampling or
  sensitivity evidence; failed native model-health checks.
- **MODERATE:** warning-level diagnostics, experiment-calibration limitations and
  non-blocking supporting evidence gaps.
- **LOW / INFO:** scope, limitations or non-blocking observations.

## Known limitations

The automated assessment does not inspect every Meridian posterior internal from static
HTML plots. It does not calculate new model statistics, infer causal validity, or approve
a channel allocation. It does not replace sensitivity analysis, independent model review
or experiment triangulation.

The run manifest and artifacts must come from the same run directory. Do not mix outputs
from different model runs when preparing a governance assessment.
