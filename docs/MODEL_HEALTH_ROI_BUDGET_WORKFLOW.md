# Saved standard model-health and ROI/budget review

## Purpose

This workflow turns an already completed standard training-only AKS model artifact into an inspectable model-health and allocation-evidence bundle. It does **not** retrain the model, repeat MCMC sampling, change the strict convergence criteria, rerun Meridian's optimizer, select a champion, or approve campaign use.

The model-health result and output availability are deliberately separate:

- The independent strict posterior convergence gate is reported exactly as saved. A failed gate produces a `BLOCKED` model-health stage.
- Native Meridian ModelReviewer health remains a separate signal. A native `Status.PASS` never overrides a failed strict sampler gate.
- ROI, mROI, response and budget optimizer outputs remain available for descriptive review and portfolio demonstration. They are not elevated to validated channel rankings or campaign recommendations when the model-health gate is blocked.

## Run the workflow

1. Open the repository's **Actions** tab.
2. Select **Saved standard model health and ROI-budget review**.
3. Choose **Run workflow** on the default branch.
4. Supply the source Priority 1 standard AKS workflow run ID and its exact attempt.

The default source is standard AKS workflow run **47525444481**, attempt **1**. The workflow verifies that the source run is completed successfully on `main`, is the Priority 1 standard AKS workflow, and contains the retained named artifact. It then verifies that the saved manifest records the standard profile, a 13-week holdout excluded from likelihood, and training-only automatic A-spline selection.

A strict convergence status of either PASS or FAIL is accepted as evidence. FAIL is not changed to PASS, and does not prevent the diagnostic export from being created.

## Outputs

The uploaded artifact is named:

`model-health-roi-budget-review-<run-id>-attempt-<attempt>`

It contains:

- `review_pipeline.json`: stage-by-stage disposition, including the explicit `model_health` stage and the independent strict convergence result.
- `stakeholder_report.html`: self-contained portfolio report with native versus strict model-health status, sampler criteria, temporal predictive outputs, channel ROI/mROI and uncertainty, budget allocation comparison, warnings and governance status.
- `allocation_assessment.json`: channel spend changes and shares, total-budget reconciliation, Meridian optimizer-bound checks, observed historical spend support, posterior ROI/mROI uncertainty and directional-return warnings.
- `evidence_view/`: copied model-run artifacts and governance findings used to produce the report.
- `geo_all_channels.csv`: the pinned historical panel used by the allocation support audit, after its Git blob SHA-1 is verified.

The report includes native Meridian baseline and optimized budget exports, baseline/optimized ROI and mROI point estimates, and posterior ROI/mROI means with their available credible intervals. The allocation audit checks that total spend is preserved within its stated tolerance, compares channel spend with Meridian's rounded constraints, and flags proposed weekly spend outside historical training-window support. It does not rerun the optimizer or manufacture expected returns for alternative allocation scenarios.

## Interpretation and limitations

A generated report is a successful evidence-export operation, not a successful model fit. The overall review can correctly remain BLOCKED while the workflow completes and uploads useful ROI/budget and diagnostic outputs.

The standard model-health review is limited to the saved primary model artifact and the pinned panel used for the allocation audit. External sensitivity, falsification, geographic transportability, identifiability and experimental-calibration evidence are marked NOT_ASSESSED when not supplied to this workflow. Use the full reproducible post-fit review workflow in `.github/workflows/mmm-review-bundle.yml` when the complete cross-workstream evidence set is required.

The source panel is Google's simulated Meridian dataset. No output from this workflow is approval for real advertiser decisions, causal return claims, channel investment rankings or live budget deployment.
