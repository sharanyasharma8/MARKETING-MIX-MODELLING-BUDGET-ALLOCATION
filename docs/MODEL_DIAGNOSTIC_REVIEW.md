# Independent Bayesian model and predictive adequacy review

**Review disposition: `BLOCKED` for campaign use.** This is an independent statistical assessment of an existing model artifact. It is not a campaign-use approval, model certification, or causal validation.

The full generated review is in [`reports/model_diagnostics_review.md`](../reports/model_diagnostics_review.md). Machine-readable findings are in [`reports/model_diagnostics_review.json`](../reports/model_diagnostics_review.json); the weekly national series and its error decomposition are in [`reports/national_holdout_error_analysis.csv`](../reports/national_holdout_error_analysis.csv); parameter-level risk classifications are in [`reports/posterior_risk_register.csv`](../reports/posterior_risk_register.csv). Supporting comparison inputs are [`reports/revenue_per_conversion_holdout.csv`](../reports/revenue_per_conversion_holdout.csv) and [`reports/baseline_revenue_holdout.csv`](../reports/baseline_revenue_holdout.csv).

## Evidence provenance and boundary

| Item | Value |
|---|---|
| Verified workflow run | [47153434057](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057) |
| Artifact name / ID used | `meridian-model-47153434057` / `15753848694` |
| Original model commit reference supplied for review | `d0ceb44aeeaad9e49af60d52ee183b9c61a8c5fc` |
| Workflow head SHA | `d0ceb44aeeaad9e49af60d52ee183b9c61a8c5fc` |
| Meridian | 2.2.2, standard profile |
| Sampling | 4 chains × 1,000 retained draws, seed 2026 |
| Training period | 2021-01-25 through 2023-10-16 (143 weeks) |
| Holdout period | 2023-10-23 through 2024-01-15 (13 weeks; 520 geo-week rows) |
| Holdout KPI excluded from likelihood | `true` in run manifest |
| Pinned input panel | Google Meridian source commit `4229a279581b11ee09ad6f616324f90778480a25`; Git blob SHA `855e25fe5f76cc895d458f456f7a1d45ba5d87b8` |

The artifact ID `15753848694` was downloaded and its SHA-256 is `f9d116a2a87db0c360ff94c23bfc838f46a67ce20bd7b05400d4f1affd065abf`. GitHub's run-scoped artifact listing confirms that this exact artifact name, ID and digest belong to workflow run `47153434057`, whose head commit is the original model commit `d0ceb44aeeaad9e49af60d52ee183b9c61a8c5fc`. The artifact-to-run provenance is verified against GitHub's run-scoped artifact listing. The selected artifact is the one inspected for all findings in this report.

No Meridian estimator was duplicated or refitted. No new MCMC sampling was performed. The original model artifact and holdout boundary remain unchanged. The OLS baseline is the existing exported model; for a like-for-like revenue comparison, its existing conversion predictions were multiplied by the pinned source panel's observed holdout `revenue_per_conversion` values. The exact 520-row conversion factor panel is retained at [`reports/revenue_per_conversion_holdout.csv`](../reports/revenue_per_conversion_holdout.csv), and the scaled row-level benchmark is retained at [`reports/baseline_revenue_holdout.csv`](../reports/baseline_revenue_holdout.csv). This is an ex-post outcome-scale conversion, not a separately trained revenue forecaster.

## Key predictive finding: national holdout failure

The negative national score is not an aggregation-code defect. Meridian's v2.2.2 `Analyzer.predictive_accuracy` computes geographic metrics on geo-week observations, while national metrics first sum actual and expected outcomes over geographies and then score the weekly series. Consequently, the national score has 13 observations and a different variance denominator from the 520-cell geographic score. Cross-geography level variation that helps explain geo-cell R² disappears when geographies are summed. See the [Meridian v2.2.2 analyzer implementation](https://github.com/google/meridian/blob/v2.2.2/meridian/analysis/analyzer.py) and [visualizer implementation](https://github.com/google/meridian/blob/v2.2.2/meridian/analysis/visualizer.py).

| Metric | Meridian Train | Meridian Test | OLS Test (revenue-scale) |
|---|---:|---:|---:|
| National R² | 0.931 | -4.875 | -0.284 |
| National MAPE | 1.44% | 11.11% | 3.98% |
| National wMAPE | 1.43% | 10.91% | 4.10% |
| National MAE | 120,474 | 963,101 | 362,302 |
| National RMSE | 152,864 | 1,045,029 | 488,587 |

The OLS geographic holdout has R² 0.6829, MAPE 31.11% and wMAPE 22.89%; Meridian's native geographic results are R² 0.6908, MAPE 33.37% and wMAPE 22.88%. These are similar at the geo-cell level, while the two national aggregations show a materially worse Meridian holdout level forecast. OLS national R² is also negative, so even the stronger national benchmark does not establish reliable national week-to-week explanatory accuracy.

Meridian's national actual holdout series has a coefficient of variation of 4.88%. Meridian overpredicts 12 of 13 weeks, with mean error +942,011, or +10.67% of actual mean. The constant-bias component accounts for 81.26% of national SSE. The largest weekly SSE share is 14.49% (2023-12-04); the two largest weeks together account for 28.80%. This is a persistent level bias, not a single outlier week. Meridian's exported 90% intervals contain all 13 actuals, but average interval width is 45.49 million, 5.15 times mean actual revenue; broad coverage over 13 weeks is not persuasive predictive calibration evidence.

**Geography-level error attribution is `NOT_ASSESSED`.** The exported `model_fit.html` series is already summed nationally. The artifact includes native geo-level aggregate metrics but not the Meridian geo-by-week posterior-mean predictions needed to attribute the national error to particular geographies. The OLS rows are not substituted for missing Meridian predictions.

## Posterior and sampler review

The native Meridian health card shows `Status.PASS` and health score 99.13, while its goodness-of-fit status is `REVIEW`. Its embedded convergence explanation says all parameters have R-hat below 1.2. That permissive criterion is not equivalent to the stricter R-hat target of 1.01 used in this independent review.

- 288 of 749 defined R-hat values exceed 1.01; two time-trend values are at or above 1.05. Maximum defined R-hat is 1.05.
- Seven R-hat values are undefined. All seven have zero posterior standard deviation and full 4,000 effective draws. They are treated as `NOT_ASSESSED` for R-hat, not as convergence passes and not as proof of poor mixing.
- 284 parameters have bulk ESS below 100; 312 are below 400; the minimum is 66. Tail ESS minimum is 201, with 281 parameters below 400.
- Maximum MCSE(mean) / posterior SD is 0.125.
- 62 divergent transitions among 4,000 retained draws gives a 1.55% divergence rate.

The weak mixing is concentrated in `knot_values` and `mu_t`: each family has 143/156 R-hat values above 1.01, median bulk ESS 74 and minimum 66. These are the time-trend/changepoint components. Channel-media coefficient families generally have materially higher bulk ESS. `gamma_c` has two parameters below bulk ESS 400; `tau_g` has 24. The 62 divergences are a separate sampler-risk signal. The native `PASS` result must not be interpreted as excellent convergence or sufficient Monte Carlo precision for all posterior quantities.

## Channel posterior uncertainty

All five paid-channel 90% intervals share a common intersection for ROI (0.585–1.695), mROI (0.299–0.855) and contribution share (2.12%–2.48%). The channel-specific intervals are broad relative to their posterior means. Mean ROI shifts from prior to posterior range from -2.6% (Channel4) to -52.3% (Channel3), showing posterior updating for several channels; these shifts do not eliminate wide overlap or demonstrate prior independence. Point-estimate ranks are not meaningfully distinguishable on the available intervals.

The report JSON contains all five channels' posterior means, 90% interval bounds, relative interval widths and prior-to-posterior changes for ROI, mROI, incremental outcome and contribution share. These are baseline posterior summaries. They are not experimental calibration and must not be presented as uncertainty intervals for the optimizer's reallocation scenario. Optimized-allocation uncertainty is `NOT_ASSESSED` here.

## Statistical disposition

| Review area | Status | Basis |
|---|---|---|
| Artifact identity and workflow-run association | `PASS` | The run-scoped listing confirms the exact artifact ID and SHA-256 under run 47153434057. |
| Task workflow-run reference | `WARNING` | The brief named 47153400053, which points to a different run and artifact ID. |
| Holdout boundary and KPI exclusion | `PASS` | The 13-week boundary reconciles to the national series; holdout KPI exclusion is recorded in the manifest. |
| National metric reconciliation | `PASS` | Recomputed national R², MAPE and wMAPE reconcile to Meridian exports for Train, Test and All Data. |
| Geographic metric recomputation | `NOT_ASSESSED` | Geo-by-week Meridian posterior-mean forecast matrix is not exported. |
| Meridian national holdout predictive adequacy | `FAILED` | R² -4.875, persistent +10.67% bias and marked train/test deterioration. |
| OLS like-for-like revenue benchmark | `PASS` | Same 13 weeks, geo keys and revenue outcome scale; exact actual series reconciliation. |
| Posterior convergence / Monte Carlo precision | `WARNING` | Time-trend R-hat and ESS weakness plus 1.55% divergences. |
| Channel posterior uncertainty | `WARNING` | Wide overlapping intervals; no distinguishable paid-channel ranking. |
| Optimized allocation uncertainty | `NOT_ASSESSED` | Baseline channel intervals do not quantify optimizer reallocation uncertainty. |
| Campaign-use approval | `BLOCKED` | No campaign-use approval is granted by this statistical review. |

## Remediation and non-goals

The available evidence does not justify silently replacing or relabelling the original fit. A separately versioned, opt-in candidate is documented in [TIME_EFFECTS_REMEDIATION.md](TIME_EFFECTS_REMEDIATION.md): test Meridian 2.2.2 Automatic Knot Selection using only pre-holdout training KPI data, then fit the full panel with the same final 13-week holdout. The original archived model remains the reference and both outputs must be inspected side by side. This experiment is not yet evidence of remediation: a full standard profile must complete, and its R-hat, bulk/tail ESS, divergences, MCSE, ModelReviewer status, predictive accuracy and channel posterior changes must be reviewed under the existing gates. Do not tune to the holdout, redefine R², shorten the holdout, or relax convergence criteria to manufacture a pass.

This review does not implement the sensitivity executions, geographic-holdout analysis or channel-identifiability work assigned to other modules. It makes no claim of causal validity, experimental calibration, or campaign-use readiness.

## Reproduction

Unzip the exact workflow artifact and run the independent reader. This is a local export-analysis step only; it does not fit a model or sample a posterior:

```bash
python -m mmm_decision_lab.predictive_diagnostics \
  --artifact-dir /path/to/unzipped/meridian-standard \
  --output-dir reports \
  --revenue-panel reports/revenue_per_conversion_holdout.csv
```

The module validates the metric export pair, the posterior/R-hat export pair, manifest holdout dates, model-fit chart dates, and OLS revenue-factor key coverage. It writes deterministic JSON/CSV/Markdown outputs and fails closed on missing or inconsistent evidence. The tests use synthetic fixtures only; they do not invoke Meridian or MCMC.