# Reproducible post-fit review runbook

## Purpose and boundary

`mmm-review` integrates an existing Meridian model run with the independent allocation,
sensitivity, falsification, geographic, predictive, identifiability and experiment-readiness
assessments. It is a post-fit evidence consumer. It never downloads data, fits Meridian,
runs MCMC, re-optimizes the budget or changes the saved model artifacts.

This repository uses Google's simulated geo-level marketing panel. It is not American
Express data or a real advertiser dataset. An automated report is not causal proof,
investment advice, model approval or permission to use the allocation in a real campaign.

## Environment

Use Python 3.11 or 3.12. From a fresh clone:

    git clone https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION.git
    cd MARKETING-MIX-MODELLING-BUDGET-ALLOCATION
    python -m venv .venv
    # Activate the virtual environment for your shell.
    python -m pip install --upgrade pip
    python -m pip install -e ".[mmm,dev]"

The core review pipeline uses the dependencies already declared by the project. It does
not require credentials, a hosted service or a database.

## Obtain the saved evidence

The original model run and independent analyses are retained as GitHub Actions artifacts.
They are not stored in the Git repository. To obtain them:

1. Open the repository's **Actions** page and select the completed workflow run for the
   required analysis.
2. Download the named artifact ZIP from that run.
3. Extract the model artifact to a local directory such as `artifacts/model_run`.
4. Extract each independent evidence artifact to its own directory:
   `artifacts/sensitivity`, `artifacts/falsification`,
   `artifacts/geo_validation`, `artifacts/identifiability`,
   `artifacts/model_diagnostics` and `artifacts/calibration`.
5. Obtain the pinned historical panel from the documented Google Meridian simulated-data
   source or use the exact CSV already retained locally. Its source commit and Git blob
   SHA-1 must match the model run. Do not substitute another dataset and claim a match.

The archived primary model artifact was produced by standard Meridian run
[47153434057](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057).
The standard geographic validation posterior and its analysis artifacts are described
in [PR #7](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/7).
Other analysis artifacts must be obtained from their own workflow runs; do not assume
that a previous Actions artifact ID remains available indefinitely.

## Run the integrated review

Supply the saved run and evidence directories. No fit is launched:

    mmm-review \
      --artifacts artifacts/model_run \
      --output artifacts/final_review \
      --historical-panel data/raw/geo_all_channels.csv \
      --sensitivity-dir artifacts/sensitivity \
      --falsification-dir artifacts/falsification \
      --geo-validation-dir artifacts/geo_validation \
      --identifiability-dir artifacts/identifiability \
      --diagnostics-dir artifacts/model_diagnostics \
      --calibration-dir artifacts/calibration

Optional analysis directories may be omitted when genuinely unavailable. An omitted
directory is marked `NOT_ASSESSED`; a supplied path that does not exist is `BLOCKED`.
No missing experiment data are synthesized. The experiment stage preserves
`NO_EXPERIMENTS_AVAILABLE`.

## Assemble the current saved-artifact review in GitHub Actions

For the repository's current evidence snapshot, use **Actions → Reproducible MMM post-fit decision review → Run workflow**. The workflow downloads the standard primary model, the pinned historical panel, the independent geo predictive/health/diagnostic artifacts, identifiability evidence, and Account 3's saved scenario-start and falsification artifacts. It runs the null-safe Account 3 aggregator, creates the independent model-diagnostic review from the saved Meridian exports, and invokes `mmm-review`.

The default run IDs in the workflow refer to the evidence snapshot current at the time this workflow was added. When replacing an artifact, pass the new workflow run ID in the corresponding manual-dispatch input. All artifact download steps use the repository's Actions read permission; no personal access token is required.

The workflow validates the downloaded panel's raw Git blob SHA-1 against the pinned Google Meridian source before calling the review pipeline. The review command itself remains a saved-artifact consumer and does not download data or run MCMC. It uploads an artifact named `mmm-final-review-<run-id>` containing `review_pipeline.json`, the stakeholder HTML report, allocation assessment and staged evidence.

The current Account 3 snapshot contains seven standard-sampling scenario-start records but no validated final scenario manifests. The workflow must therefore report sensitivity as incomplete; it does not infer completion from a started record or from a successful aggregation/test job. Re-run the seven-scenario standard matrix separately and provide its new run ID when completed.

## Review bundle

The command creates deterministic paths beneath `artifacts/final_review`:

- `review_pipeline.json`: stage-level status, summary, provenance, inputs, outputs,
  warnings and errors.
- `allocation_assessment.json`: post-optimizer budget, bounds and historical-support
  review using the saved allocation exports.
- `stakeholder_report.html`: self-contained report with the integrated stage table,
  predictive diagnostics, allocation findings, sensitivity completion, falsification,
  geography, identifiability, experiment readiness and governance findings.
- `evidence_view/`: clean staged copy of the model and consumed evidence, plus the
  governance assessment, severity-based findings register, Markdown summary and the
  review pipeline manifest.

Allowed statuses are `PASS`, `WARNING`, `BLOCKED`, `NOT_RUN`,
`NOT_ASSESSED` and `FAILED`. A provenance mismatch blocks the affected stage.
A missing optional analysis is not a pass. A sensitivity assessment only passes when
all seven standard scenarios are complete, eligible and lineage-matched; incomplete
matrices do not publish ranking stability. The geographic holdout and model-diagnostic
warnings are retained even when the workflow itself executes successfully.

The command returns exit code 2 only when the mandatory saved model-run directory or its primary manifest cannot be opened. Analytical warnings and blocked evidence remain recorded in the review bundle; they are not hidden by a nonzero exit code.

## Validation commands

    ruff check .
    pytest -q

CI exercises both Python 3.11 and 3.12. The integration tests use synthetic files and
temporary directories; they do not execute Meridian or require a posterior artifact.
