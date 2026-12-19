# Model remediation findings

## Purpose

This note consolidates the evidence that motivates the separate time-effect remediation experiment. It records what the existing analyses establish, what they do not establish, and the checks that must be applied to any new fit.

The data are Google's simulated Meridian panel, not real advertiser campaign data. The model remains research-only. A successful workflow, a native Meridian health-card pass, or a posterior convergence pass does not by itself approve a budget recommendation.

## Reference model and convergence

The reference standard fit uses Meridian 2.2.2, four chains, 1,000 adaptation steps, 500 burn-in draws, 1,000 retained draws per chain, 500 prior draws, and seed 2026. The final 13 weeks, 2023-10-23 through 2024-01-15, are excluded from the model likelihood. Training ends on 2023-10-16.

The independently computed posterior diagnostics fail the project's strict convergence gate:

| Diagnostic | Reference result |
|---|---:|
| Stochastic scalar parameters | 656 |
| Rank-normalized R-hat assessed / unassessed | 655 / 1 |
| Maximum rank-normalized R-hat | 1.071535 |
| Assessed R-hat values above 1.01 | 252 |
| Bulk ESS minimum | 57.95 |
| Tail ESS minimum | 93.34 |
| Divergent transitions | 94 of 4,000 (2.35%) |
| Maximum MCSE / posterior SD | 0.12964 |

The six deterministic-prior scalar entries are not part of the stochastic convergence denominator. The one unassessed stochastic R-hat remains a failure of the gate; it is not treated as a pass.

Weak mixing is concentrated in time-effect parameters. The minimum bulk ESS is 57.9 for `mu_t` and 61.6 for `knot_values`. This supports testing a less flexible time-effect specification. It does not prove that the knot count alone caused every divergence or poor posterior geometry.

The native Meridian health card reports PASS, but its convergence diagnostic uses a more permissive R-hat criterion. Its goodness-of-fit check remains REVIEW. The independent R-hat <= 1.01 and zero-divergence gate remains authoritative for this project.

## Temporal predictive performance

The reference model has materially different training and national holdout performance:

| Metric | Training | Final 13-week holdout |
|---|---:|---:|
| National R-squared | 0.773 | -0.030 |
| National MAPE | 2.69% | 3.45% |
| National wMAPE | 2.69% | 3.59% |

On the same outcome scale and dates, the OLS national holdout benchmark has R-squared -0.284, MAE 362,302, RMSE 488,587, MAPE 3.98%, and wMAPE 4.10%. Meridian is better than this benchmark on those metrics, but its negative national holdout R-squared and deterioration from training still warrant review.

Meridian's national holdout mean bias is -161,953, or -1.83% of mean actual revenue, under the report's expected-minus-actual error convention. It overpredicts in 7 of 13 weeks. The two largest weekly squared-error contributions account for 68.26% of holdout squared error. There are only 13 national holdout points, so this result should not be interpreted as a high-powered forecasting benchmark. It must nevertheless remain visible and unchanged.

The reference artifact does not contain the geo-by-week posterior-mean prediction matrix needed to attribute its national holdout error to individual geographies. That attribution is not assessed for the reference fit. OLS geo predictions are not a substitute for Meridian geo predictions.

## Geographic generalisation

A separate standard-profile geographic holdout fit trained on 32 geographies and held out 8. It is a different validation split from the reference model's final temporal holdout and must not be mixed with the temporal metrics above.

| Metric | Training geographies | 8 held-out geographies |
|---|---:|---:|
| Geo-level R-squared across geo-week cells | 0.769 | 0.551 |
| Geo-level MAPE | 24.83% | 44.15% |
| Geo-level wMAPE | 19.49% | 30.43% |
| National R-squared | 0.941 | -2.661 |
| National MAPE | 1.48% | 22.23% |
| National wMAPE | 1.47% | 20.46% |

Each of the 8 held-out geographies has negative individual R-squared. The positive pooled geo-level R-squared does not contradict that result: pooled geo-week R-squared includes between-geography level variation, while each individual geography's R-squared is calculated within that geography. The national and per-geography results expose weaker transfer to unseen geographies.

Only one deterministic 20% geographic split was run. It is not repeated geographic cross-validation, and the held-out IDs are simulated geographies rather than real markets. The geographic holdout model also did not pass the strict convergence gate in its separate diagnostics.

## Channel support and identifiability

The identifiability review finds that Channel2 has limited independent support, mainly because exposure is intermittent rather than because the channels are strongly collinear.

| Training-panel measure | Channel2 |
|---|---:|
| Geo-week observations | 5,720 |
| Zero-spend observations | 3,737 (65.33%) |
| Non-zero-spend observations | 34.67% |
| Distinct spend values | 1,979 |
| Spend coefficient of variation | 2.183 |
| Within-geography temporal variance share | 94.8% |
| Two-way fixed-effect residual SD ratio | 0.886 |

The largest adjusted impression-pair correlation after geography demeaning is 0.267; the reported two-way fixed-effect VIF for Channel2 is 1.09. These values do not support describing severe channel collinearity as the primary issue. The main caution is sparse exposure and limited support for learning a stable response curve from the observed variation.

All five paid-channel posterior 90% intervals overlap for ROI, marginal ROI and contribution share. For example, posterior ROI intervals range from 0.37 to 2.89 for Channel0, 0.26 to 2.05 for Channel1, 0.44 to 2.41 for Channel2, 0.30 to 1.67 for Channel3, and 0.60 to 3.55 for Channel4. Point estimates therefore do not establish a statistically distinguishable channel ranking. These are conditional model intervals, not experimental calibration or optimizer-allocation uncertainty intervals.

No channel should be removed or merged solely to force a cleaner ranking. Any future grouping or stronger prior should have a documented substantive rationale and be evaluated as a separate specification.

## Sensitivity analysis

Seven standard one-factor-at-a-time scenarios completed with matched provenance, panel, seed, holdout and code commit. None passed the combined model-health and strict convergence eligibility gate.

| Scenario family | Maximum R-hat range across the seven fits | Divergences range |
|---|---:|---:|
| All seven standard scenarios | 1.0329 to 1.1212 | 22 to 630 |

The no-saturation scenario had the smallest maximum R-hat (1.0329) and 22 divergences, but it still failed the strict R-hat <= 1.01 / zero-divergence eligibility gate. No channel-stability classification is emitted from ineligible scenarios. The sensitivity matrix changes one factor at a time and does not estimate interactions between lag, adstock, saturation and priors.

This result argues against choosing a specification based on one convenient sensitivity run or a native health-card status. It does not rule out every possible alternative specification.

## Falsification and negative controls

The future-media lead test jointly regresses current log conversions per 1,000 residents on future paid-spend leads at weeks 1, 4 and 8, while controlling for the supplied controls, geography fixed effects and calendar-week fixed effects. Standard errors are clustered by geography.

- Joint Wald statistic: 35.83 on 15 degrees of freedom.
- Joint p-value: 0.00187.
- Observations: 5,400 across 40 geographies.
- No channel-specific lead test remained flagged after Benjamini-Hochberg adjustment.

This is a potential falsification warning. It is compatible with reverse targeting, demand anticipation or omitted temporal confounding; it is not proof that the model is invalid.

A separate within-geography circular-shift placebo produced observed partial R-squared 0.000678 and empirical upper-tail probability 0.6088 over 500 replications. It found no detectable placebo relationship under that particular statistic and shift design. This does not negate the lead-test warning: the tests use different negative controls and answer different questions. Neither establishes conditional exchangeability or causal validity.

The falsification panel matches the pinned source and panel metadata, but the older archived primary manifest has no canonical panel SHA-256 for a direct hash comparison. This lineage warning remains documented rather than being silently converted to a match.

## What the capped-AKS experiment can answer

The current separate remediation experiment tests training-only automatic knot selection with maximum internal-knot caps of 8, 10 and 16. It uses a standard four-chain profile, seed 2026, the unchanged 13-week holdout and a predeclared penalty grid. The selection inputs exclude holdout KPI values.

The experiment can test whether a less flexible time-effect basis improves posterior geometry. It cannot, by itself:

- repair poor temporal or geographic predictive performance;
- create more non-zero Channel2 exposure or independent media variation;
- resolve the future-media lead association;
- demonstrate stable channel rankings or reliable budget allocation;
- provide randomized lift-test or real-campaign calibration evidence.

A candidate is eligible for further substantive review only if the independent convergence gate passes: all stochastic R-hat values defined, maximum R-hat <= 1.01, zero divergent transitions, finite positive bulk/tail ESS, and diagnostic exports internally consistent. Passing this gate is necessary, not sufficient. Predictive, channel-support, sensitivity and falsification evidence must still be reviewed without choosing on the final holdout.

If all three candidates fail, record the failure and stop this predeclared grid. Any new hypothesis, such as a different trend prior or a simpler time-effect family, should be separately specified and versioned before fitting. Do not loosen diagnostics, tune on the final holdout, or select the lowest holdout error as a substitute for model adequacy.

## Real-campaign limitation

The repository records zero genuine randomized experiments or lift tests. Its calibration integration test uses a synthetic fixture and is not experimental evidence. The dataset is simulated. Model convergence and improved simulated-data diagnostics cannot establish real-world incremental causal impact.

The project therefore remains `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`. This is a research-use restriction, not a software test failure.
