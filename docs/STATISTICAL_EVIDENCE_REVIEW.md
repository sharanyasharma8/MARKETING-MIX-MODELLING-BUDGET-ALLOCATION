# Statistical evidence review: standard Google Meridian fit

Review date: 3 December 2026  
Repository: sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION  
Standard workflow: Run #47153434057 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057)  
Artifact: meridian-model-47153434057, artifact ID 15753848694 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057/artifacts/15753848694)

## Executive conclusion

The configured standard Meridian fit completed successfully. Meridian ModelReviewer returned Status.PASS with review items, and its convergence check passed under the framework's R-hat criterion. The fit is suitable for independent technical review, but it is not decision-grade and is not approved for budget or campaign decisions.

Material concerns remain: national chronological holdout R-squared is -4.875208 and Meridian marks goodness-of-fit REVIEW; 62 divergent transitions were recorded; and 288 of 749 parameters with defined R-hat exceed 1.01, concentrated in time-trend parameter families. These results require independent challenge; they do not justify changing priors or model specifications merely to improve diagnostics.

The source panel is Google's simulated data. The fit does not establish causal validity, real campaign effects, or campaign approval. No genuine incrementality experiment results are available; readiness remains NO_EXPERIMENTS_AVAILABLE.

## 1. Execution provenance and standard sampling configuration

The standard workflow ran on commit d0ceb44aeeaad9e49af60d52ee183b9c61a8c5fc and completed successfully.

| Evidence | Observed value |
|---|---|
| Workflow start / completion | 2026-12-03 16:40:45-17:21:44 UTC |
| Total workflow duration | 40m 59s |
| Bayesian fit step | 16:42:05-17:21:36 UTC (39m 31s) |
| Fit job duration | 40m 55s |
| Framework / Python | Google Meridian 2.2.2 / Python 3.11 |
| Profile | standard |
| Chains | 4 |
| Adaptation / burn-in / retained draws per chain | 1,000 / 500 / 1,000 |
| Prior draws | 500 |
| Seed | 2026 |
| Adstock / saturation / media prior | Geometric / Hill / ROI |
| Maximum lag | 8 weeks |
| Holdout | Final 13 weeks |
| Nominal fixed-budget channel bounds | 70%-130% of historical channel allocation |

The manifest's decision_grade_sampling_profile flag is true because the configured profile is standard. It is a profile label, not an approval result.

## 2. Training and holdout boundary

The run_manifest.json records 6,240 rows, 40 geographies and 156 consecutive weekly observations from 2021-01-25 through 2024-01-15. Training covers 2021-01-25 through 2023-10-16. The final 13-week holdout is 2023-10-23 through 2024-01-15.

The manifest confirms:
- holdout_kpi_excluded_from_likelihood: true
- holdout_media_retained_for_adstock_context: true
- optimization_start: 2021-01-25
- optimization_end: 2023-10-16

Code inspection and the actual manifest agree: Meridian's HoldoutSpec excludes held-out KPI observations from the likelihood while retaining media for adstock context, and BudgetOptimizer.optimize receives only training dates. The final 13 weeks were not passed to the optimizer.

## 3. Meridian model-health results

The actual model_health.json reports overall_status Status.PASS, health_score 99.12612629541411 and summary "Passed with reviews: Review is needed." The native model_health.html card reports the same qualified status.

| Meridian check | Result |
|---|---|
| Convergence | PASS |
| Baseline | PASS |
| Bayesian posterior predictive p-value | PASS |
| Goodness of fit | REVIEW |
| Prior/posterior shift | PASS |
| Implausible ROI | PASS |
| High variance | PASS |
| Potential bias | PASS |

The native card reports a Bayesian posterior predictive p-value of 0.81 and says convergence passes because all assessed R-hat values are below 1.2. Prior/posterior shift passes for 5/5 paid channels. The card's calibration score is 93.8/100 and 0/5 channels are recommended for experimental calibration. This is not experiment calibration: all five channel_calibration_status flags are false and experimental_calibration_claimed is false.

The negative national held-out R-squared drives GoodnessOfFitCheckResult=REVIEW. The aggregate health score does not override this review flag.

## 4. Posterior diagnostics and divergence evidence

Actual files: posterior_diagnostics.json, rhat_by_parameter.csv, posterior_summary.csv and rhat_diagnostics.html.

| Diagnostic | Observed value |
|---|---:|
| Chains / retained draws per chain | 4 / 1,000 |
| Total retained draws | 4,000 |
| Posterior parameters | 756 |
| Parameters with defined R-hat | 749 |
| Maximum / median R-hat | 1.05 / 1.00 |
| Parameters with R-hat > 1.01 | 288 |
| Parameters with R-hat > 1.05 | 0 |
| Divergences / rate | 62 / 1.55% |
| Bulk ESS median / minimum | 1,231.5 / 66 |
| Tail ESS median / minimum | 1,836.5 / 201 |
| MCSE(mean) median / maximum | 0.011 / 0.083 |

Seven parameters have undefined R-hat because their posterior standard deviation is zero: the five slope_m channel elements, slope_om, and one tau_g element. Undefined R-hat is not a zero value.

The 288 defined R-hat values above 1.01 are concentrated in time-trend parameter families:

| Parameter family | Elements | R-hat > 1.01 | Maximum R-hat | Median bulk ESS | Minimum bulk ESS |
|---|---:|---:|---:|---:|---:|
| knot_values | 156 | 143 | 1.05 | 74 | 66 |
| mu_t | 156 | 143 | 1.05 | 74 | 66 |
| roi_m | 5 | 1 | 1.02 | 739 | 601 |
| tau_g | 40 (39 defined) | 1 | 1.02 | 360.5 | 234 |

ArviZ's R-hat values are exported to two decimal places. The model did not fail Meridian's convergence assessment: ModelReviewer uses the comparatively permissive R-hat <1.2 criterion, and the exported maximum is 1.05. However, 288 values above 1.01, particularly the low bulk ESS for knot_values and mu_t, indicate slow mixing / limited exploration of time-trend posterior components. The 62 divergences also warrant review of sampler geometry. They do not, alone, identify the root cause.

There is insufficient evidence to label this poor identification or to attribute the diagnostics to a specific numerical cause. No priors, constraints or model specifications were changed to force a pass. An independent reviewer should inspect the trend posterior, divergences and parameter-level ESS before relying on channel estimates.

## 5. Predictive accuracy and chronological holdout

predictive_accuracy.csv and analyzer_predictive_accuracy.csv agree.

| Granularity | Evaluation set | R-squared | MAPE | wMAPE |
|---|---|---:|---:|---:|
| Geo | Train | 0.778706 | 25.15% | 19.78% |
| Geo | Test | 0.690781 | 33.37% | 22.88% |
| National | Train | 0.930974 | 1.44% | 1.43% |
| National | Test | -4.875208 | 11.11% | 10.91% |

The holdout contains 520 geo-week observations (40 geographies × 13 weeks). Geo-level held-out R-squared is positive, but national held-out R-squared is strongly negative. The model must not be described as predictively strong at the national aggregation level. This result is the reason Meridian marks goodness-of-fit REVIEW.

For comparison, the chronological OLS benchmark on the same holdout reports R-squared 0.682878, MAE 2,527,236.99, RMSE 3,521,542.25 and wMAPE 22.89%. This is a predictive benchmark only, not a causal media-effect estimator.

## 6. Posterior uncertainty

channel_summary.csv reports 90% posterior intervals:

| Channel | Posterior incremental outcome | 90% interval | Contribution |
|---|---:|---:|---:|
| Channel0 | $52.20M | $14.11M-$109.07M | 3.9% (1.1%-8.2%) |
| Channel1 | $30.74M | $8.25M-$67.39M | 2.3% (0.6%-5.1%) |
| Channel2 | $18.27M | $7.07M-$33.01M | 1.4% (0.5%-2.5%) |
| Channel3 | $79.51M | $28.22M-$148.95M | 6.0% (2.1%-11.2%) |
| Channel4 | $86.51M | $24.75M-$166.23M | 6.5% (1.9%-12.5%) |
| All channels | $315.05M | $230.82M-$415.64M | 23.7% (17.3%-31.2%) |

These are model-conditional posterior summaries from simulated data. Broad, overlapping channel intervals do not support stable channel ranking from posterior means alone. They are not actual advertiser returns or causal effects.

## 7. Optimizer evidence and precision caveat

The manifest confirms a fixed total budget and nominal 70%-130% per-channel constraints, with training-only dates. The mean spends in budget_nonoptimized.csv and budget_optimized.csv both sum to $198.7M.

| Channel | Historical mean spend | Optimized mean spend | Ratio to historical |
|---|---:|---:|---:|
| Channel0 | $36.7M | $41.7M | 113.62% |
| Channel1 | $28.1M | $24.3M | 86.48% |
| Channel2 | $10.6M | $13.8M | 130.19% |
| Channel3 | $79.9M | $62.5M | 78.22% |
| Channel4 | $43.4M | $56.4M | 129.95% |

Channel2 is 0.19 percentage points above the nominal 130% cap when recomputed from the rounded CSV values; the total fixed budget is preserved. Treat this as an optimization-grid/export-precision caveat, not exact decimal bound compliance. The optimization remains an illustrative scenario, not an approved budget recommendation.

## 8. Manifest and output inventory reconciliation

The artifact ZIP is 27,478,979 bytes and contains 37 entries. run_manifest.json lists 36 generated model/data/diagnostic/reporting/optimization outputs. All 36 were present; no listed output was missing and no additional model output was found. The remaining ZIP entry is run_manifest.json itself, which is written after its output list is assembled.

| Object | SHA-256 |
|---|---|
| Artifact ZIP | f9d116a2a87db0c360ff94c23bfc838f46a67ce20bd7b05400d4f1affd065abf |
| run_manifest.json | b95963cd03c96b754008572e9951197e380863695c9316d2da0b041aac567025 |
| meridian_model.binpb | c0fc9ba25c0b016079c8b32a4c6a2cb85d5646e458fb57567c1e483d326e2aab |

Key outputs include meridian_model.binpb, model_health.json/html, posterior_diagnostics.json, posterior_summary.csv, rhat_by_parameter.csv, rhat_diagnostics.html, predictive_accuracy.csv, analyzer_predictive_accuracy.csv, channel_summary.csv, budget_optimized.csv, budget_nonoptimized.csv and run_manifest.json.

## 9. Experiment readiness and limitations

The repository contains no genuine geo-lift, conversion-lift or randomized incrementality experiment records. The intake implementation returns NO_EXPERIMENTS_AVAILABLE when no source/DataFrame is supplied.

The pinned Meridian 2.2.2 CalibrationBuilder integration test uses a clearly labelled synthetic-only fixture solely to test API compatibility. It is not experiment evidence and does not calibrate the fitted reference model. No calibrated prior is automatically applied. Non-zero-spend marginal-lift counterfactuals are blocked because they do not match the model's zero-spend estimand.

## 10. Independent-review disposition

Ready for independent technical review; not decision-grade and not approved for campaign use.

The standard fit completed without runtime exception, passed Meridian's convergence check and has a complete, reconciled artifact set. An independent reviewer can now challenge the actual fit and evidence. The negative national holdout R-squared / goodness-of-fit review, trend-parameter mixing and ESS, 62 divergences, broad posterior uncertainty and small optimizer-bound precision caveat must be addressed before decision use.

The source is simulated observational data. Predictive checks do not establish causal identification. No actual lift-test evidence is supplied, and no real campaign approval or budget allocation is supported by this run.

## Evidence links

- Standard Meridian run #47153434057 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057)
- Artifact download: ID 15753848694 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057/artifacts/15753848694)
- Runtime CI #47160192321 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47160192321)
- Earlier smoke run #47148381279 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47148381279): convergence failed; not decision evidence
- Experiment-calibration PR #6 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/6)
- Runtime PR #1 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/1)
