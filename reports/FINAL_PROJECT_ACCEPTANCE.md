# Final project acceptance and evidence closeout

Audit date: 6 December 2026  
Repository scope: verified implementation baseline `37185c71da6e791ada0999d2d97441a966257b9e`; PR #69 contains release documentation only.
Portfolio/software status: `COMPLETE` as a release candidate; not yet tagged  
Statistical/campaign-use status: `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`  
Statistical readiness: `NOT_READY`

## 1. Executive disposition

The project demonstrates a reproducible geo-level marketing-mix modelling workflow from pinned data acquisition to governed interpretation. It includes data-quality validation, a transparent chronological OLS benchmark, a standard four-chain Bayesian Meridian model, training-only time-effect knot selection, posterior and predictive diagnostics, channel identifiability, contribution and ROI/mROI analysis, response curves, constrained budget optimization, sensitivity analysis, causal falsification, a separate geographic holdout, experiment-evidence intake and an integrated governance report.

The software portfolio is complete as a release candidate. The verified implementation baseline is `37185c71da6e791ada0999d2d97441a966257b9e`; main-commit CI #47557985949 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47557985949) passed on Python 3.11 and 3.12. Exact-head PR #68 CI and saved-posterior verification #47557790733 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47557790733) also passed; the immutable standard AKS artifact was restored and diagnostics were regenerated without refitting. Wheel/source-distribution build and installation checks passed on PR #67 in run #47556926065 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926065). The full clean-room and integrated saved-evidence report review passed in run #47556926108 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926108); the resulting stakeholder bundle #15948840093 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926108/artifacts/15948840093) has SHA-256 `b664e95c5b825c18f17e4c2e43e568f7bb74b59e2b0554d4b2af86b291f92f26`. PR #68 repaired YAML-safe workflow labels and prevented workflow-only edits from triggering the sensitivity MCMC matrix. The `v1.0.0` tag and GitHub Release are not yet published; an independent final review remains outstanding.

Software completion is not statistical approval. The current primary fit fails the strict convergence gate; the seven sensitivity executions are complete but zero are decision-evidence eligible; national temporal predictive performance is weak; the spatial holdout does not establish transportability; a future-media lead test raises a falsification warning; and no genuine experiment/lift-test evidence is available. The statistical and campaign-use status therefore remains `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`. No channel ranking, optimized mix, model champion or live campaign recommendation is approved.
## 2. Evidence provenance

The modelling and analysis use Google's public simulated Meridian panel, not advertiser-provided campaign data.

- Source: `google/meridian`, pinned commit [`4229a279581b11ee09ad6f616324f90778480a25`](Link: https://github.com/google/meridian/tree/4229a279581b11ee09ad6f616324f90778480a25).
- Source CSV Git blob SHA-1: `855e25fe5f76cc895d458f456f7a1d45ba5d87b8`.
- Canonical panel SHA-256 recorded by the current AKS and sensitivity evidence: `88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7`.
- Dimensions: 6,240 geo-week rows, 40 simulated geographies, 156 weekly periods from 2021-01-25 through 2024-01-15.
- Primary chronological split: 143 training weeks through 2023-10-16; final 13-week holdout 2023-10-23 through 2024-01-15.

The current AKS manifest records the canonical panel fingerprint and matches the pinned source identity. The sensitivity and falsification evidence also records this canonical fingerprint. The geographic review verifies the raw source blob and its own normalized panel fingerprint; it is a distinct evidence stream and should not be assumed to share the same canonical-fingerprint recipe without comparing the declared schemas.

## 3. Current primary standard AKS model

Source: workflow #47525444481 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47525444481), artifact #15935818860 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47525444481/artifacts/15935818860), artifact digest `sha256:7ae0c2a8ded05d488bc3661bab68a485dea2e84b7e790d2a40d19abc52791316`.

### Configuration and holdout protection

- Google Meridian 2.2.2; standard profile; seed 2026.
- Four chains; 1,000 adaptation steps, 500 burn-in steps and 1,000 retained draws per chain; 500 prior draws.
- Training-only automatic A-spline knot selection selected 62 knots, with selection cutoff 2023-10-16.
- The final 13-week holdout KPI was excluded from the model likelihood and was not used for knot selection. Holdout media remains available for the required adstock context.
- Geometric adstock, maximum lag eight weeks; Hill saturation; ROI media prior.
- Fixed-budget optimization on the training window only, with configured channel bounds of 70%-130% of historical channel allocation.

### Predictive results

| Evaluation scale | R² | wMAPE |
|---|---:|---:|
| Geo-week temporal holdout (520 cells) | 0.7392 | 21.19% |
| National temporal holdout (13 weekly totals) | -0.0295 | 3.59% |

Training-period R² is 0.7760 geo-week and 0.7734 national. The negative national holdout R² remains visible and must not be masked by the positive geo-week score. The two test R² values use different aggregation units and variance denominators. They are not interchangeable measures of the same predictive target.

The separate exported OLS benchmark on the 520 geo-week holdout rows reports R² 0.6829, MAE 2,527,237, RMSE 3,521,542, MAPE 31.11% and wMAPE 22.89%. It is a transparent predictive benchmark, not a causal comparator or a reason to tune the Meridian model against the final test.

### Prior-aware posterior diagnostic reconciliation

The saved standard artifact was produced before the post-sampling diagnostic-classification correction in PR #56 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/56). Applying the corrected prior-aware classification to the saved parameter rows does not refit the model or change any sampled value:

- 662 scalar parameter rows in total.
- Six fixed-prior quantities (`slope_m[Channel0..4]` and `slope_om[Organic_channel0]`) are `not_applicable_deterministic_prior`, not stochastic convergence failures.
- 656 stochastic parameters; 655 have defined R-hat.
- Stochastic `tau_g[Geo10]` remains undefined/unassessed. Its prior is stochastic; constant saved draws do not justify relabelling it deterministic.
- Of the 655 assessed stochastic parameters, 252 exceed R-hat 1.01 and 182 exceed 1.05; maximum R-hat is 1.0715.
- Bulk ESS minimum / median (656 stochastic scalars): 57.95 / 1,668.65; tail ESS minimum / median: 93.34 / 1,918.24.
- Mean MCSE maximum / median: 0.04110 / 0.00742; MCSE/SD maximum / median across 655 defined ratios: 0.12964 / 0.02412; direct-ArviZ/summary mismatches: 0.
- Divergences: 94/4,000 retained draws (2.35%), with per-chain counts 28, 22, 18 and 26.

The strict convergence gate is FAIL: at least one stochastic R-hat is unassessed, the maximum exceeds 1.01, many assessed parameters exceed 1.01, and divergent transitions are non-zero. The Meridian native health card reports `Status.PASS`; it does not override the strict posterior gate. Do not describe this fit as converged or statistically approved.

## 4. Sensitivity analysis: execution complete, evidence eligibility failed

Source: workflow #47414190377 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377), consolidated artifact #15894617255 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377/artifacts/15894617255).

The seven-scenario standard-profile matrix is terminal and complete:

| Execution status | Count |
|---|---:|
| COMPLETE | 7 |
| PARTIAL | 0 |
| FAILED | 0 |
| NOT_RUN | 0 |
| Decision-evidence eligible | 0/7 |

All seven scenarios completed their execution, but all fail the required convergence/eligibility conditions and have non-zero divergent transitions. Maximum R-hat ranges from 1.0329 to 1.1212; minimum bulk ESS ranges from 23.67 to 75.47. Three scenarios show Meridian native `Status.PASS`, but those native health labels do not meet the independent convergence gate. The matrix is not missing or incomplete: execution is complete; decision-evidence eligibility is not. Channel-ranking stability and decision-level robustness conclusions remain withheld.

## 5. Geographic holdout and transportability

Source: geographic review workflow #47529071237 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47529071237), artifact #15936536943 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47529071237/artifacts/15936536943), also documented in PR #62 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/62). This is an independent post-fit diagnostic of the retained seed-2026 split: 32 training geographies and 8 held-out geographies over 156 weeks. No Meridian refit was performed.

| Evaluation unit | R² | wMAPE | Interpretation |
|---|---:|---:|---|
| Pooled held-out geo-week cells (1,248 cells) | 0.5508 | 30.43% | One score over all held-out cells |
| National weekly totals (156 weeks) | -2.6615 | 20.46% | A separate score over weekly sums |

All eight held-out geographies have negative individual within-geography R² and positive overprediction bias. The pooled geo-week R² centres all 1,248 cells on a single held-out-cohort mean; each individual geography R² centres its own 156-week series; the national R² evaluates 156 weekly sums. The pooled score is not the average of the eight individual scores, and a positive pooled result does not negate the negative individual scores.

The held-out geographies show approximately 20.09% positive mean prediction bias. These results do not establish geographic transportability, either to other simulated splits or to real markets. The bootstrap uses only eight geography clusters and produces uncertain sensitivity ranges, not precise population-of-markets coverage.

## 6. Causal falsification and negative controls

Source: falsification output within workflow #47414190377 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377), artifact #15894617255; see docs/FALSIFICATION_TESTS.md (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/FALSIFICATION_TESTS.md) and causal falsification review (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/reports/CAUSAL_FALSIFICATION_REVIEW.md).

- Future-media lead joint Wald test: χ² = 35.83, 15 df, p ≈ 0.00187.
- No individual channel survives Benjamini-Hochberg correction.
- Circular-shift placebo: empirical p ≈ 0.6088 over 500 repetitions (seed 2026).

The future-media lead result is a diagnostic warning compatible with reverse targeting, demand anticipation or omitted temporal confounding; it is not proof of reverse causality. The non-significant circular-shift placebo does not establish causal validity or rule out confounding. Both analyses exclude the final 13-week holdout.

## 7. Data, experiment and allocation limitations

- The model uses Google's public simulated geo-level panel. The geographies are not identified as real markets and the currency-like scale must not be presented as real advertiser spend or revenue.
- No genuine advertiser experiment, geo-lift, conversion-lift or randomized incrementality records were supplied.
- Experiment/calibration evidence remains `NO_EXPERIMENTS_AVAILABLE`. No experimental calibration or real-world campaign result is claimed.
- ROI, mROI, contribution, response curves and budget allocations are conditional on a model that fails strict convergence. They are not validated causal returns or approved recommendations.
- The allocation assessment remains `review_required`; no champion model, channel ranking or live budget change is approved.

## 8. Software, CI and reproducibility evidence

| Check | Evidence | Result |
|---|---|---|
| Current-main CI | run #47557985949 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47557985949) | Success on the verified implementation baseline `37185c71da6e791ada0999d2d97441a966257b9e`; Python 3.11 and 3.12 |
| PR #67 release packaging | run #47556926065 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926065) | Wheel/source distributions built, installed and smoke-tested on Python 3.11 and 3.12; PR #68 did not change package source |
| PR #67 clean-room and integrated saved-evidence review | run #47556926108 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926108), artifact #15948840093 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926108/artifacts/15948840093) | All review stages passed; archive SHA-256 `b664e95c5b825c18f17e4c2e43e568f7bb74b59e2b0554d4b2af86b291f92f26` |
| Model-health and ROI/budget reporting integration | PR #66 head `bca3e621f900ad2af1b66536a79707d461b5285d`; CI #47555365057, packaging #47555365048, clean-clone #47555365110 | All passed before merge; the merged-main checks above passed after integration |
| Saved-posterior restoration | run #47542460150 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47542460150), artifact #15942610117 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47542460150/artifacts/15942610117) | Pass; retained posterior restored without MCMC or posterior resampling; strict convergence gate remains FAIL |

The current clean-clone bundle downloads and verifies the retained primary model, sensitivity/falsification and geographic evidence, recomputes diagnostics from the saved AKS posterior without a refit, rebuilds the integrated JSON/HTML report, reconciles provenance and validates output consistency. This is an engineering and evidence-processing result. It does not rerun Meridian MCMC or prove convergence.

## 9. Stakeholder HTML currency

The latest full integrated saved-evidence bundle was generated by PR #67 review run #47556926108 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926108), artifact #15948840093 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926108/artifacts/15948840093), archive SHA-256 `b664e95c5b825c18f17e4c2e43e568f7bb74b59e2b0554d4b2af86b291f92f26`. The PR #67 report implementation is merged; PR #68 subsequently changed only workflow labels and the sensitivity workflow trigger guard, not the report logic or model evidence.

The final stakeholder HTML presents the primary temporal model and exact provenance; the full strict convergence status and prior-aware parameter counts; completed sensitivity execution separately from decision eligibility; falsification interpretation; the distinct 32/8 spatial and 13-week temporal holdouts; all eight individual held-out geography scores; pooled and national spatial metrics; experiment readiness; and governance disposition. The latest report also retains the model-health checklist, per-channel baseline and optimized ROI/mROI, posterior ROI/mROI intervals and both raw Meridian budget exports.

The native optional `geo_level_metrics.csv` export is not supplied. This is distinguished from the supplementary post-fit geographic table, which contains all eight held-out geographies. The HTML no longer implies that those supplementary rows are unavailable. Earlier report bundles are historical and must not be reused as the current stakeholder output.

The integrated disposition remains BLOCKED, governance readiness remains NOT_READY, and campaign use remains `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`. Report generation and clean-clone reproduction do not alter these outcomes.

## 10. Acceptance checklist

| Requirement | Status | Evidence / limitation |
|---|---|---|
| Data validation and pinned-panel provenance | PASS | Immutable source revision, source blob and current canonical fingerprint are recorded |
| OLS benchmark | PASS | Chronological benchmark is included in the current clean-clone workflow |
| Standard Meridian AKS candidate execution | COMPLETE | Run #47525444481, artifact #15935818860; 62 training-only knots |
| Standard candidate strict convergence | FAIL | One stochastic R-hat unassessed; 252/655 assessed stochastic R-hat values exceed 1.01; maximum 1.0715; 94 divergences |
| Temporal predictive performance | MIXED / WARNING | Geo-week R² 0.7392; national R² -0.0295 |
| Seven-scenario sensitivity execution | COMPLETE | 7 COMPLETE, 0 PARTIAL, 0 FAILED, 0 NOT_RUN |
| Sensitivity decision-evidence eligibility | FAIL | 0/7 eligible; ranking stability withheld |
| Geographic transportability | WARNING / NOT ESTABLISHED | Eight individual geographies have negative R²; national R² -2.6615; positive overprediction bias |
| Causal falsification review | WARNING | Future-media lead p=0.00187; no individual channel survives BH; placebo p=0.6088 |
| Genuine experiment calibration | NOT AVAILABLE | `NO_EXPERIMENTS_AVAILABLE` |
| Saved-posterior restoration | PASS | Run #47542460150 / artifact #15942610117; no MCMC or resampling; strict gate remains FAIL |
| Model-health, ROI and budget reporting | PASS | Strict checklist, posterior intervals, per-channel baseline/optimized summaries and raw budget exports included |
| Current-main CI | PASS | Run #47557985949; Python 3.11 and 3.12 |
| PR #67 release packaging | run #47556926065 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926065) | Wheel/source distributions built, installed and smoke-tested on Python 3.11 and 3.12; PR #68 did not change package source |
| Integrated clean-clone/report bundle | PASS | PR #67 run #47556926108 / artifact #15948840093; SHA-256 `b664e95c5b825c18f17e4c2e43e568f7bb74b59e2b0554d4b2af86b291f92f26` |
| Portfolio/software status | `COMPLETE` | Release candidate; independent final review, version tag and GitHub Release remain outstanding |
| Statistical/campaign-use status | `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS` | Strict convergence failure, predictive and geographic limitations, no sensitivity eligibility and no experiment evidence |

## 11. Remaining release and evidence conditions

1. Preserve the distinction between the six deterministic-prior N/A values and stochastic `tau_g[Geo10]` unassessed. Do not change the sampled posterior or loosen the strict convergence gate.
2. Publish a version tag and GitHub Release only after the independent final review is recorded.
3. Obtain genuine, documented geo-lift, conversion-lift or randomized incrementality evidence before claiming experimental calibration or using this simulated analysis to support real campaign decisions.

No new model fit, MCMC execution, sensitivity run, geographic refit or optimizer change is part of this closeout. Software completion and statistical/campaign-use status are separate and must remain separate in every report. `RELEASED_WITH_DOCUMENTED_LIMITATIONS` is appropriate only after the version tag and GitHub Release have actually been published. Statistical/campaign-use status remains `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS` regardless of software release.