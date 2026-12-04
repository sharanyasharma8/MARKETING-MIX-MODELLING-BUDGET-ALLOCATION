# Independent Bayesian model and predictive adequacy review

**Disposition: BLOCKED_FOR_CAMPAIGN_USE** — no campaign-use approval is granted.

## Evidence and scope

- Verified workflow run: `47153434057`; artifact ID: `15753848694` (`meridian-model-47153434057`).
- Downloaded archive SHA-256: `f9d116a2a87db0c360ff94c23bfc838f46a67ce20bd7b05400d4f1affd065abf`.
- Run-scoped artifact listing confirms ID `15753848694` and SHA-256 `f9d116a2a87db0c360ff94c23bfc838f46a67ce20bd7b05400d4f1affd065abf` under run `47153434057`; the artifact-to-run association is verified.
- Original model commit and workflow head: `d0ceb44aeeaad9e49af60d52ee183b9c61a8c5fc` (branch `account-2/meridian-runtime`).
- The task brief referenced workflow run `47153400053`; its run-scoped listing contains a different artifact, ID `15751398903` (SHA-256 `4b6d233cb4ce3decd8c6e28f6373d5a4a7781041ddbafd2e56dcd144a3005b08`). This is a task-reference discrepancy, not an artifact-provenance failure.
- Meridian: 2.2.2, standard profile, 4 chains × 1000 kept draws.
- Training: 2021-01-25 through 2023-10-16; holdout: 2023-10-23 through 2024-01-15.
- No model refit, posterior resampling, holdout modification or estimator change was performed.

## National versus geographic predictive performance

Meridian computes national accuracy after summing actual and expected outcomes across geographies, then scoring the resulting weekly series. The national test therefore has 13 weekly points; the geographic test has 520 geo-week cells. Their R² denominators differ because the cross-geography level variation present in the geo panel is removed by national aggregation. The two R² values are not directly comparable as measures of the same variance decomposition.

- Meridian national holdout: R² **-4.875**, MAE **963,101**, RMSE **1,045,029**, MAPE **11.11%**, wMAPE **10.91%**, mean bias **942,011** (**10.67%** of actual mean).
- Meridian geographic holdout (native export): R² **0.691**, MAPE **33.37%**, wMAPE **22.88%** over 520 geo-week cells.
- Meridian national training: R² **0.931**, MAPE **1.44%**, wMAPE **1.43%**. The sharp train-to-test deterioration is not consistent with stable predictive adequacy.
- OLS national holdout, transformed to the same revenue scale using the source panel's observed `revenue_per_conversion`: R² **-0.284**, MAE **362,302**, RMSE **488,587**, MAPE **3.98%**, wMAPE **4.10%**, bias **-147,544** (**-1.67%**).
- OLS geographic holdout: R² **0.683**, MAPE **31.11%**, wMAPE **22.89%**.

The national actual series has a coefficient of variation of 4.88% in the holdout. Meridian overpredicts in 12/13 weeks. The mean bias component accounts for 81.26% of national squared error, so the failure is primarily a persistent level bias rather than one isolated outlier.

### Weekly national holdout series

| Week | Actual revenue | Meridian expected | Error | Error share | OLS expected revenue |
|---|---:|---:|---:|---:|---:|
| 2023-10-23 | 9,275,986 | 9,758,706 | 482,720 | 1.64% | 8,225,105 |
| 2023-10-30 | 9,745,516 | 9,969,641 | 224,126 | 0.35% | 8,950,411 |
| 2023-11-06 | 9,084,364 | 10,079,752 | 995,387 | 6.98% | 8,983,382 |
| 2023-11-13 | 8,511,463 | 9,681,450 | 1,169,987 | 9.64% | 8,925,481 |
| 2023-11-20 | 8,757,785 | 9,855,808 | 1,098,023 | 8.49% | 8,601,847 |
| 2023-11-27 | 8,700,430 | 9,625,507 | 925,077 | 6.03% | 8,481,886 |
| 2023-12-04 | 8,671,334 | 10,105,574 | 1,434,240 | 14.49% | 8,713,793 |
| 2023-12-11 | 8,984,025 | 10,270,777 | 1,286,753 | 11.66% | 9,595,030 |
| 2023-12-18 | 8,450,200 | 9,619,709 | 1,169,509 | 9.63% | 8,551,606 |
| 2023-12-25 | 9,464,248 | 9,327,163 | -137,085 | 0.13% | 8,662,363 |
| 2024-01-01 | 8,306,583 | 9,430,626 | 1,124,043 | 8.90% | 8,124,818 |
| 2024-01-08 | 8,413,358 | 9,838,747 | 1,425,388 | 14.31% | 8,640,397 |
| 2024-01-15 | 8,444,955 | 9,492,927 | 1,047,972 | 7.74% | 8,436,055 |

The largest single weekly SSE contribution is 14.49% (2023-12-04); the two largest weeks contribute 28.80%. No single week explains the holdout failure. The actual values fall inside Meridian's exported 90% intervals for 13/13 weeks, but mean interval width is 45,490,364, or 5.15× mean actual revenue. This coverage is not persuasive calibration evidence with only 13 weeks and such broad intervals.

**Geography attribution: NOT_ASSESSED.** The export contains geographic aggregate metrics but does not export Meridian's geo-by-week posterior-mean predictive series. The national chart stores only the sum across geographies. Attributing Meridian's national error to specific geographies from the OLS predictions would be invalid, so no such attribution is made.

## Posterior and sampler diagnostics

The native Meridian health card reports `Status.PASS` with health score 99.13; its convergence explanation explicitly uses R-hat < 1.2. This permissive native criterion is not equivalent to a stricter R-hat target of 1.01.
- 288/749 defined scalar R-hat values exceed 1.01; 2 are at or above 1.05; maximum 1.05.
- 7 R-hat values are undefined. They have zero posterior SD and full effective draw counts; treat them as mathematically undefined for constant parameters, not as convergence passes.
- Bulk ESS: 284 parameters below 100 and 312 below 400; minimum 66. Tail ESS minimum 201.
- MCSE(mean)/posterior SD maximum: 0.125.
- Divergent transitions: 62/4000 (1.55%).

The R-hat and ESS weakness is concentrated in `knot_values` and `mu_t`: both have 143/156 values above R-hat 1.01, median bulk ESS 74 and minimum 66. This implicates time-trend/changepoint structure more than the channel/media coefficient families, whose bulk ESS values are substantially higher. `gamma_c` and `tau_g` also have some bulk ESS below 400. The 62 divergences are an independent sampler-risk signal. Native PASS does not erase these stricter concerns.

## Channel uncertainty and interpretation

All five paid-channel posterior 90% intervals overlap for ROI, mROI and contribution share. Interval widths are large relative to posterior means; posterior point-estimate rankings are not meaningfully distinguishable. Prior/posterior movement is visible for several channels, but the overlap does not establish prior independence or channel identifiability. Baseline posterior intervals are not optimized-allocation uncertainty intervals.

| Paid channel | ROI mean (90% interval) | mROI mean (90% interval) | Incremental outcome mean (90% interval) | Contribution share mean (90% interval) | ROI prior-to-posterior mean change |
|---|---:|---:|---:|---:|---:|
| Channel0 | 1.29 [0.35, 2.69] | 0.62 [0.14, 1.37] | 52,199,872 [14,114,965, 109,067,026] | 3.92% [1.06%, 8.19%] | -27.7% |
| Channel1 | 0.98 [0.26, 2.15] | 0.48 [0.11, 1.09] | 30,737,084 [8,254,706, 67,394,147] | 2.31% [0.62%, 5.06%] | -43.1% |
| Channel2 | 1.51 [0.59, 2.73] | 0.85 [0.30, 1.58] | 18,266,561 [7,068,728, 33,012,432] | 1.37% [0.53%, 2.48%] | -21.9% |
| Channel3 | 0.90 [0.32, 1.70] | 0.45 [0.14, 0.86] | 79,505,056 [28,216,324, 148,949,390] | 5.97% [2.12%, 11.19%] | -52.3% |
| Channel4 | 1.81 [0.52, 3.48] | 0.88 [0.22, 1.65] | 86,505,864 [24,746,920, 166,230,128] | 6.50% [1.86%, 12.49%] | -2.6% |

ROI, mROI and contribution shares are baseline posterior summaries conditional on the model, not experimental calibration. They do not quantify uncertainty in the optimizer's reallocation scenario. No channel ranking or budget recommendation is endorsed.

## Statistical disposition

| Review area | Disposition | Rationale |
|---|---|---|
| Artifact identity and workflow-run association | PASS | Exact artifact ID, name, SHA-256 and workflow head reconcile to the run-scoped listing for run 47153434057. |
| Task workflow-run reference | WARNING | The run ID in the brief (47153400053) points to a different run and a different artifact ID. |
| Holdout boundary and KPI exclusion | PASS | The 13-week manifest boundary reconciles to the national series; holdout KPI is excluded from the likelihood per manifest. |
| Native predictive metric reconciliation | PASS | National holdout metrics recomputed from embedded actual/expected series. |
| Meridian national predictive adequacy | FAILED | Material positive bias and negative national holdout R². |
| Geographic per-unit predictive adequacy | WARNING | Native aggregate metrics available; per-geo time series unavailable. |
| Geographic metric recomputation | NOT_ASSESSED | The artifact does not export the geo-by-week Meridian prediction matrix needed for independent recomputation. |
| OLS revenue-scale benchmark | PASS | Same dates/scale; OLS outcome transformed with observed revenue-per-conversion. |
| Posterior convergence and Monte Carlo precision | WARNING | Trend parameter mixing weak, 62 divergences and some low ESS. |
| Channel posterior uncertainty | WARNING | Broad overlapping intervals; no distinguishable channel ranking. |
| Optimized allocation uncertainty | NOT_ASSESSED | Baseline channel intervals are not allocation posterior intervals. |
| Campaign-use approval | BLOCKED | This review is not an approval process; no campaign-use approval is granted. |

## Remediation and limitations

No model change or MCMC refit is justified by this independent review alone. The evidence points to a persistent national holdout-level bias plus weak mixing in time-trend/changepoint parameters. Do not tune to the holdout, alter R², shorten the holdout, or loosen diagnostic thresholds. Follow-up work should first inspect time-trend specification and posterior geometry using a separately versioned, pre-registered alternative only if a documented methodological hypothesis and computation budget exist. Sensitivity execution, geographic-holdout execution and identifiability analysis remain outside this review's ownership.

This is a simulated observational panel. It does not establish causal effects, real-world advertiser outcomes or campaign-use fitness. The review does not assert optimization uncertainty, channel identifiability, or experimental calibration.