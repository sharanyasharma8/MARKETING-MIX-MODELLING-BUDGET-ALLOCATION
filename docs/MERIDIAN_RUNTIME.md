# Meridian runtime and sampling guide

## Runtime contract

The Bayesian pipeline uses Google Meridian 2.2.2 on Python 3.11 or 3.12. Install the optional modelling and development dependencies with:

```bash
python -m pip install -e ".[mmm,dev]"
```

The package pins `google-meridian[schema]==2.2.2`. Meridian's JAX backend is used for prior and posterior sampling. The GitHub Actions Meridian workflow currently runs on `ubuntu-latest`; it does not provision a GPU. CPU execution can take substantially longer than published GPU examples, and sampling memory depends on the model's number of geographies, channels, parameters, chains and retained draws.

## Sampling profiles

The exact values are defined in `src/mmm_decision_lab/config.py`. Adaptation, burn-in and retained draws are per chain.

| Setting | Smoke | Standard |
|---|---:|---:|
| Chains | 2 | 4 |
| Adapt draws per chain | 100 | 1,000 |
| Burn-in draws per chain | 100 | 500 |
| Retained posterior draws per chain | 200 | 1,000 |
| Prior draws | 200 | 500 |
| Decision-grade profile flag | false | true |

Smoke is only a plumbing check. Its low draw count is not evidence of convergence, stable ROI or decision-grade budget recommendations. Standard is the full configured profile, not an automatic approval gate. Its current GitHub Actions job timeout is 360 minutes. A timeout, out-of-memory termination or sampling exception must be reported as a failed/incomplete run rather than as a model result.

Run locally with:

```bash
mmm-lab run --profile smoke
mmm-lab run --profile standard
```

The separate GitHub Actions workflow is named **Meridian model fit**. It accepts a `smoke` or `standard` profile through `workflow_dispatch`. Pull-request and push events run the smoke profile to validate the code path; a full standard fit must be deliberately dispatched after the serialized seven-scenario sensitivity workflow has finished.

## Training, holdout and optimization boundary

The source panel has 156 weekly observations for each of 40 simulated geographies. The runtime resolves the final `holdout_weeks` (13 by default) from the sorted, consecutive weekly timeline and records exact dates in the run manifest.

Meridian's deterministic `HoldoutSpec(DateRange)` uses inclusive date bounds and excludes the holdout KPI observations from the model likelihood. The media series in the holdout remains available because it contributes to the adstock context; that is a Meridian requirement, not use of the holdout KPI for fitting. The generated predictive-accuracy table distinguishes the training and held-out evaluation sets.

Budget optimization is a separate step and uses only the dates from the first training week through the final training week. The held-out final 13 weeks are not included in the optimizer's `start_date` / `end_date` window. The run manifest records both boundaries, the holdout size, and the fact that holdout KPI values are excluded from the likelihood.

The optimizer uses a fixed total budget. A `spend_constraint` of 0.30 means each paid-media channel is constrained to 70%–130% of its historical allocation within the chosen training window. This is a configured scenario constraint, not evidence that all points inside the feasible range are empirically supported.

## Outputs to inspect

A completed run writes files beneath the selected output directory. Important evidence includes:

| Artifact | What it contains |
|---|---|
| `meridian_model.binpb` | Serialized input data, model specification and fitted inference data |
| `model_health.html`, `model_health.json` | Meridian reviewer report, overall status, health score, individual checks and channel calibration flags |
| `posterior_summary.csv` | Numeric parameter means, uncertainty intervals, Monte Carlo errors, effective sample sizes and R-hat |
| `rhat_by_parameter.csv`, `posterior_diagnostics.json` | Direct ArviZ rank-normalized R-hat, bulk/tail ESS and mean MCSE for every scalar parameter; explicit undefined counts/statuses; divergences and per-chain counts; strict independent gate |
| `run_manifest.json` | Full Meridian specification and sampling settings, AKS knot indices/count/dates and training cutoff, plus versioned canonical panel SHA-256 provenance |
| `rhat_diagnostics.html` | Meridian's R-hat plot, when the framework can generate it |
| `predictive_accuracy.csv`, `analyzer_predictive_accuracy.csv` | Predictive accuracy metrics, including train/test evaluation sets when present |
| `prior_posterior_roi.html` | Prior and posterior ROI distributions |
| `response_curves.html`, `response_curves.csv` | Posterior response curves and associated ROI data |
| `adstock_decay.html`, `adstock_decay.csv` | Geometric adstock decay summaries |
| `hill_saturation_*.html`, `hill_curves.csv` | Hill saturation curves and tabular summaries |
| `channel_summary.csv`, `roi_by_channel.html`, `roi_vs_mroi.html` | Contribution, ROI and marginal ROI summaries |
| `budget_optimization.html`, `budget_optimized.csv`, `budget_nonoptimized.csv` | Constrained training-window allocation and baseline scenario |

The numeric posterior summaries are produced from the actual inference data. R-hat values above 1.01 or 1.05 are exposed as counts for review, not converted into an approval flag. If Meridian refuses to create its R-hat plot because sampling did not converge, the runtime records the exception in `rhat_plot_unavailable.json` and retains the numeric posterior diagnostics; unrelated plotting exceptions still fail the run.

## Independent posterior-diagnostic contract

The runtime exports direct calls to ArviZ rank-normalized R-hat, bulk/tail ESS and mean MCSE, one posterior variable at a time. Results are cross-checked against ArviZ summary output. The parameter CSV retains one row for every scalar parameter.

Meridian 2.2.2's default slope_m and slope_om priors are Deterministic(1.0); ArviZ therefore returns undefined R-hat for these fixed quantities, and Meridian's own R-hat visualizer drops deterministic-prior parameters for this reason. The runtime detects deterministic prior families from the actual ModelSpec prior, keeps their rows in the CSV, and labels R-hat, ESS and MCSE as not_applicable_deterministic_prior. They are excluded from stochastic diagnostic denominators. See the pinned [Meridian 2.2.2 prior definitions](https://github.com/google/meridian/blob/v2.2.2/meridian/model/prior_distribution.py) and [R-hat visualizer handling](https://github.com/google/meridian/blob/v2.2.2/meridian/analysis/visualizer.py).

The runtime does not infer a deterministic prior from a zero empirical standard deviation. Any undefined R-hat for a stochastic or unknown parameter remains undefined and fails the convergence gate. For example, the smoke artifact's constant tau_g[Geo10] remains unassessed because its prior is stochastic; it is not reclassified as deterministic merely because all recorded draws are zero.

posterior_diagnostics.json reports assessed, unassessed and not-applicable counts separately, finite-positive ESS coverage and minima for stochastic parameters, MCSE summaries (including MCSE/SD where defined), diagnostic-summary mismatches, total and per-chain divergent transitions, and the individual checks behind convergence_gate. The gate cannot pass with an undefined stochastic-parameter diagnostic, non-positive or non-finite stochastic ESS, missing divergence evidence, any divergence, a summary/direct-statistic mismatch, or a non-standard profile. It uses the unchanged R-hat limit of 1.01 and does not impose an additional numerical ESS threshold.

The primary `run_manifest.json` also includes the versioned `panel_provenance.canonical_panel_sha256`, source identity and panel dimensions. For the training-only AKS path, `meridian.time_effects` records the selected knot indices, explicit knot count, corresponding full-timeline dates, and training selection cutoff. The complete profile settings and fixed model specification remain alongside these fields. The original historical artifact predates canonical SHA-256 recording; its missing hash remains an explicit historical limitation, not a value to backfill by assertion.

## Review and interpretation

1. Confirm the sampling profile, seed, chain count, adaptation/burn-in/kept draws and exact holdout/optimization dates in `run_manifest.json`.
2. Read the complete `model_health.json` status and check map, then compare it with Meridian's HTML health card. A health score is a diagnostic summary, not a model-use approval.
3. Review maximum and per-parameter R-hat, effective sample sizes, Monte Carlo errors and divergent transitions. A successful process exit does not establish convergence.
4. Inspect training and held-out predictive accuracy separately. Predictive accuracy is not causal validation.
5. Inspect prior/posterior movement and uncertainty for ROI, response curves, Hill saturation and adstock. Do not infer robust channel ranking from posterior means alone.
6. Inspect optimizer ranges and the distance between proposed spend and historically observed support. Treat the allocation as a scenario conditional on model assumptions.
7. Preserve the generated model file and full Actions artifact for traceability. Never replace missing run output with hand-entered metrics.

No experimental lift-test calibration is supplied. The source data are simulated, so the resulting contribution, ROI, mROI and budget allocation are methodological outputs for the simulated panel only. They are not real advertiser outcomes, causal proof, production recommendations or evidence of model approval.


## Recorded initial smoke execution

The existing baseline smoke workflow completed on 3 December 2026 at commit `e532502c2520ac8feb86cfd51e570c51888e059d`: [workflow run #47148381279](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47148381279). It used the smoke settings in the table above and produced the model, health report, predictive-accuracy outputs, response/adstock/Hill exports, ROI/mROI summaries and constrained optimization tables. The uploaded artifact is `meridian-model-47148381279` (artifact ID `15748727525`).

This run is an execution proof, not a successful model review:

- Meridian's reviewer returned `Status.FAIL` with health score `98.18575537565883`.
- `ConvergenceCheckResult` was `FAIL`; the health card reported maximum R-hat `2.58` for `knot_values`. The R-hat chart contained 749 scalar values across 23 parameter families; 510 were above 1.01 and 389 were above 1.05. The median was approximately 1.063.
- `GoodnessOfFitCheckResult` was `REVIEW`. National held-out R-squared was `-6.083482` (national training R-squared `0.931541`); geo held-out R-squared was `0.680840`.
- Baseline, Bayesian posterior predictive p-value, prior/posterior shift, implausible ROI, high variance and potential bias checks passed in that run.
- No experimental calibration evidence was supplied. The reviewer did not establish model-use approval.

The smoke artifact predates the explicit numeric posterior-diagnostic exports added to this runtime branch; its R-hat counts above were calculated from the data embedded in Meridian's saved R-hat HTML chart. The updated runtime writes parameter-level posterior summaries, R-hat and sampler-divergence metrics directly. Treat the generated channel ROI, mROI and allocation outputs from this smoke run as uninterpretable for decision use while convergence fails. The standard-profile pull-request run must be reviewed independently; increasing iterations does not guarantee convergence.


## Sensitivity runner memory telemetry

Each standard sensitivity scenario writes a `memory_telemetry.log` beside its other scenario artifacts and emits matching GitHub Actions notices every 30 seconds. The trace records cgroup v1/v2 memory usage and limit when exposed by the runner, host total and available memory, swap totals/free, and the Python fit process's `VmRSS`, peak resident high-water mark (`VmHWM`), `VmSize` and `VmData` from `/proc/<pid>/status`. The trace is diagnostic only; it does not change Meridian, sampling counts, model assumptions or eligibility criteria.

A runner shutdown may prevent the final artifact-upload step from running. In that case, the Actions log remains the primary telemetry evidence and a started-only scenario must stay PARTIAL; no complete model result or convergence pass may be inferred.

## Runtime progress and failure capture

Both prior and posterior sampling use Meridian's supported `TqdmProgressBar` callback. GitHub Actions logs therefore expose the current prior stage, posterior chain batch, adaptation/burn-in/kept-draw progress, reconstruction progress and cumulative divergent-transition count. The first JAX chain batch can remain at zero while compilation runs; that is sampler compilation, not proof of a dead process.

If sampling raises an exception, the runtime writes `sampling_failure.json` with the exact exception type/message, profile, seed, sampling settings and train/holdout boundaries, then re-raises the exception so the workflow remains failed. An uploaded failure artifact is evidence of an incomplete run, not a fitted model. Meridian documents `MCMCOOMError` for memory exhaustion and `MCMCSamplingError` for sampler failure; neither is converted into success.
