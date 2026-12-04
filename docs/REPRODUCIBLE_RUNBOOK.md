# Reproducible post-fit review runbook

## Purpose and boundary

`mmm-review` integrates an existing Meridian model run with the independent allocation,
sensitivity, falsification, geographic, predictive, identifiability and experiment-readiness
assessments. It is a post-fit evidence consumer. It never downloads data, fits Meridian,
runs MCMC, re-optimizes the budget or changes the saved model artifacts.

This repository uses Google's simulated geo-level marketing panel. It is not a real advertiser dataset. An automated report is not causal proof,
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

## Optional primary-model time-effect remediation experiment

The archived primary fit showed weak mixing concentrated in Meridian's time-effect knot parameters. The original default estimator remains the reference. A separately versioned, opt-in candidate selects time-effect knots from training KPI only:

    mmm-lab run --profile standard --holdout-weeks 13 --seed 2026 --train-only-aks --output artifacts/meridian-standard-train-only-aks

This option builds the AKS input from dates through the original `training_end` only; it does not expose final-holdout KPI to knot selection. The full fit retains the original panel and final 13-week holdout. Sampling counts, seed, spend bound and governance thresholds are unchanged. Keep candidate artifacts separate from the archived default fit and compare both runs side by side.

The implementation and interpretation boundary are described in [TIME_EFFECTS_REMEDIATION.md](TIME_EFFECTS_REMEDIATION.md). A smoke fit only tests the code path; the candidate is not accepted unless a full standard fit completes and its R-hat, ESS, divergences, model health and predictive diagnostics are independently reviewed. The original negative national holdout result, weak geographic generalization and no-experiment status must remain visible.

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

For a new sensitivity run, use **Actions → MMM sensitivity and falsification evidence → Run workflow** only when a deliberate new standard matrix is required. On pushes to `main`, the same workflow also starts when the sensitivity implementation, falsification implementation or scenario runner changes. When that run completes, **Reproducible MMM post-fit decision review** starts automatically for the exact completed run; it downloads the consolidated sensitivity/falsification bundle, the pinned historical panel, the independent geographic predictive/health/convergence artifacts and identifiability evidence. It then runs the null-safe sensitivity aggregator, creates the independent model-diagnostic review from the saved Meridian exports, and invokes `mmm-review`.

For manual post-fit review dispatch, supply the same completed sensitivity evidence workflow run ID in both the sensitivity and falsification inputs. The primary model and geographic/identifiability run IDs default to their retained evidence runs; update them only when those evidence artifacts are intentionally replaced. All artifact download steps use the repository's Actions read permission; no personal access token is required.

The workflow validates the downloaded panel's raw Git blob SHA-1 against the pinned Google Meridian source before calling the review pipeline. The review command itself remains a saved-artifact consumer and does not download data or run MCMC. It uploads an artifact named `mmm-final-review-<run-id>` containing `review_pipeline.json`, the stakeholder HTML report, allocation assessment and staged evidence.

The integrated review reads the per-scenario evidence in the consolidated workflow artifact. A scenario is decision-evidence eligible only when its final manifest, run manifest, execution identity, health and convergence evidence, predictive output and allocation output all validate. Started-only, interrupted, partial or failed scenarios remain explicitly classified and do not contribute to ranking stability. A successful MCMC workflow or evidence-assembly job is not itself a sensitivity pass.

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
