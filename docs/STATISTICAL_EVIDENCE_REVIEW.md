# Statistical evidence review

**Review date:** 3 December 2026  
**Scope:** Standard Google Meridian fit and evidence currently available on `account-2/meridian-runtime`.  
**Decision:** **Not yet ready for independent model-evidence review.** The configured standard fit has not completed and has no downloadable artifact. The prior smoke run is a plumbing/evidence reference only and failed Meridian's convergence assessment.

## 1. Standard-fit outcome — pending

The standard-profile pull-request workflow is [run #47153434057](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057), on branch `account-2/meridian-runtime`, commit `d0ceb44aeeaad9e49af60d52ee183b9c61a8c5fc`.

At the latest repository inspection for this review:

- GitHub reported the workflow as `in_progress`.
- The `fit` job had completed checkout, Python setup, installation of the Meridian extra and the framework-version check. The `Run Bayesian MMM` step was still in progress.
- The workflow artifact listing was empty. No model, posterior, health card, predictive output or run manifest from this standard run was available to inspect.

This is an **incomplete execution**, not a measured convergence failure and not evidence of successful convergence. It must not be labelled a timeout, runtime failure, numerical instability or poor identification unless the completed job and its failure output establish that classification. No standard-fit result is reported below because none has been observed.

### Configured standard sampling profile

The run uses the `standard` profile selected for pull-request events by `.github/workflows/meridian-smoke.yml`. The values below are verified from `src/mmm_decision_lab/config.py` and the runtime invocation; they are settings, not observed sampler results.

| Setting | Configured value |
|---|---:|
| Google Meridian | 2.2.2 (pinned in `pyproject.toml`) |
| Python in model workflow | 3.11 |
| Chains | 4 |
| Adaptation draws per chain | 1,000 |
| Burn-in draws per chain | 500 |
| Retained posterior draws per chain | 1,000 |
| Prior draws | 500 |
| Configured decision-grade profile flag | true (configuration only; not an approval) |
| Seed | 2026 |
| Adstock | Geometric |
| Saturation | Hill |
| Media prior type | ROI |
| Maximum lag | 8 weeks |
| Final holdout | 13 weeks |
| Spend constraint | 0.30 (70%–130% of historical channel allocation) |
| Runner | `ubuntu-latest`, no GPU provisioned by this workflow |
| Workflow timeout | 180 minutes |

The source panel used by the prior completed smoke run contains 6,240 rows, 40 geographies and 156 consecutive weekly observations from 25 January 2021 to 15 January 2024. The final 13-week holdout is 23 October 2023 through 15 January 2024; the final training week is 16 October 2023. These dates were confirmed from the smoke run's `run_manifest.json` and are consistent with the runtime's chronological split logic.

### Training and optimization boundary

The runtime creates an inclusive Meridian `HoldoutSpec` for the final 13 weeks. Meridian excludes holdout KPI observations from the model likelihood while retaining holdout media for adstock context. The optimizer is explicitly invoked with:

- `start_date=windows["start_date"]`
- `end_date=windows["training_end"]`

The prior smoke manifest recorded `optimization_start=2021-01-25` and `optimization_end=2023-10-16`. Code inspection confirms that the final 13 holdout weeks are not passed into the optimizer. The standard run's actual manifest and output inventory still need inspection when its artifact becomes available. Its actual wall-clock runtime cannot yet be reported because the workflow has not completed; the current in-progress elapsed time is not a final model runtime.

## 2. Previous smoke run — diagnostic reference, not standard evidence

The earlier [smoke run #47148381279](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47148381279) completed on the initial runtime implementation. Its artifact is `meridian-model-47148381279` (artifact ID `15748727525`). I downloaded and inspected its `run_manifest.json`, `model_health.json`, native `model_health.html`, `rhat_diagnostics.html`, predictive-accuracy CSVs, channel summary and budget CSVs.

It used the smoke profile: 2 chains, 100 adaptation draws, 100 burn-in draws, 200 retained draws per chain, 200 prior draws and seed 2026. The profile is explicitly non-decision-grade.

### Meridian health and convergence

The actual smoke `model_health.json` and native health card reported:

| Check | Result |
|---|---|
| Overall status | `Status.FAIL` |
| Health score | 98.18575537565883 |
| Convergence | **FAIL** |
| Baseline | PASS |
| Bayesian posterior predictive p-value | PASS |
| Goodness of fit | **REVIEW** |
| Prior/posterior shift | PASS |
| Implausible ROI | PASS |
| High variance | PASS |
| Potential bias | PASS |

The native card states that maximum R-hat for `knot_values` was 2.58. I independently parsed the R-hat values embedded in `rhat_diagnostics.html`: 749 scalar values across 23 parameter families; maximum 2.5810564; median 1.0631246; 510 values above 1.01; 389 above 1.05. This is direct evidence of failed convergence in that smoke fit. The high aggregate health score does not override the explicit failed convergence result.

The smoke artifact predates the runtime's numeric ArviZ export. It contains no `posterior_diagnostics.json`, `posterior_summary.csv` or `rhat_by_parameter.csv`; consequently, its sampler divergence count/rate and numerical effective sample size/MCSE summaries are **not available from that artifact**. Do not infer zero divergences from missing files.

### Predictive accuracy and holdout

The smoke run's `predictive_accuracy.csv` and `analyzer_predictive_accuracy.csv` agree:

| Granularity | Evaluation | R-squared | MAPE | wMAPE |
|---|---|---:|---:|---:|
| Geo | Train | 0.778736 | 25.14% | 19.78% |
| Geo | Test | 0.680840 | 33.60% | 23.20% |
| National | Train | 0.931541 | 1.44% | 1.43% |
| National | Test | **-6.083482** | 11.01% | 10.87% |

The negative national test R-squared and the reviewer’s `GoodnessOfFitCheckResult=REVIEW` indicate weak aggregate holdout fit despite the positive geo-level test R-squared. The holdout covers 520 geo-week observations (40 geographies × 13 weeks). The national and geo metrics answer different aggregation questions and should not be collapsed into a single model-quality claim.

For context, the separate chronological OLS baseline artifact reported R-squared 0.682878, MAE 2,527,236.99, RMSE 3,521,542.25 and wMAPE 22.89% on 520 held-out rows. This is a predictive benchmark only, not a causal media-effect estimator.

### Posterior uncertainty from the smoke fit

The smoke `channel_summary.csv` was generated with a 90% confidence level. For example, posterior incremental outcome for Channel0 was $47.60M with a reported interval of $11.40M–$99.45M; Channel3 was $71.96M with an interval of $26.69M–$139.39M. These wide intervals show material uncertainty even before considering the failed convergence. They are reported only to describe the smoke artifact and must not be used to rank channels, infer causal effects or justify spend shifts.

The smoke model's channel-calibration flags were all false, and `experimental_calibration_claimed` was false.

### Smoke manifest and inventory

The smoke artifact's `run_manifest.json` listed 33 output files in `meridian.artifacts`. I compared that list with the downloaded ZIP: all 33 listed files were present and there were no unexpected files among those 33. The ZIP also contained `run_manifest.json` itself, which is not included in its own pre-write artifact list. Thus, the smoke manifest inventory accurately describes the outputs produced before the manifest was written.

This inventory check applies only to artifact ID `15748727525`. The standard run's inventory has not yet been verified.

## 3. Standard posterior diagnostics required when run completes

The runtime is configured to write the following directly from the fitted inference data:

- `posterior_diagnostics.json`: chain and retained-draw counts, maximum/median rank-normalized split R-hat, counts above 1.01 and 1.05, and sampler divergence count/rate.
- `posterior_summary.csv`: posterior means, standard deviations, 90% HDIs, MCSE, bulk/tail ESS and R-hat by parameter.
- `rhat_by_parameter.csv`: compact parameter-level diagnostics.
- `model_health.json` and `model_health.html`: Meridian's machine-readable check results and native health card.
- `predictive_accuracy.csv` and `analyzer_predictive_accuracy.csv`: training and held-out predictive accuracy.
- `meridian_model.binpb`, fit/ROI/response/adstock/saturation outputs, constrained optimization outputs and `run_manifest.json`.

Once run #47153434057 completes, inspect these actual files, including every failed or unavailable-output marker. Check that the manifest's artifact inventory matches the ZIP contents, and distinguish a missing artifact from a metric of zero. If the sampler or any later reporting step fails, preserve and classify its exact failure evidence; do not infer that a posterior exists from the presence of earlier baseline outputs.

## 4. Experiment readiness

There are no genuine incrementality / geo-lift / conversion-lift experiment records in this repository. The existing [experiment-calibration PR #6](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/6) correctly returns `NO_EXPERIMENTS_AVAILABLE` when no evidence source is supplied.

Its pinned Meridian 2.2.2 integration test uses a clearly labelled synthetic test fixture solely to verify that the installed `CalibrationBuilder` API can build a prior object. That test is software compatibility evidence, not experimental evidence, and does not calibrate the reference model. The adapter does not apply priors automatically. No causal validity, real campaign effect or campaign approval is established.

## 5. Limitations and independent-review disposition

The source panel is Google's simulated dataset. All model-derived quantities are methodological outputs for that simulated panel, not advertiser campaign outcomes. A successful workflow exit, high health score, predictive fit metric or calibrated-prior software test cannot on its own establish causal validity or model-use approval.

**Disposition: not ready for independent technical review of the fitted standard model.** The standard run is still in progress and has no artifact to review. In addition, the only completed Meridian fit available for inspection is the earlier smoke run, which failed convergence and had a national holdout R-squared of -6.083482. No standard posterior uncertainty, divergence summary, standard model-health outcome or standard holdout performance is yet evidenced.

The runtime code and CI can be reviewed independently: [CI run #47153434064](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434064) passed the quality matrix on Python 3.11 and 3.12, including lint, tests, pinned-data validation and the chronological OLS benchmark. Passing code CI does not change the model-evidence disposition above.

## Evidence links

- [Standard model workflow #47153434057 — still in progress at review](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057)
- [Runtime/CI workflow #47153434064 — passed on Python 3.11 and 3.12](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434064)
- [Prior smoke workflow #47148381279 — failed Meridian convergence check](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47148381279)
- Prior smoke artifact: `meridian-model-47148381279`, artifact ID `15748727525`
- [Experiment-calibration PR #6](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/6)
