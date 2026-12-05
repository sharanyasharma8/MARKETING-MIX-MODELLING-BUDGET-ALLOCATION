# Independent Bayesian model and predictive adequacy review

**Current model-review disposition: `BLOCKED`.** The current standard AKS fit fails the strict posterior convergence gate. This review is not a campaign-use approval, model certification or causal validation.

## Evidence provenance and boundary

| Item | Current evidence |
|---|---|
| Primary workflow | [#47525444481](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47525444481) |
| Artifact | [#15935818860](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47525444481/artifacts/15935818860) |
| Artifact ZIP digest | `sha256:7ae0c2a8ded05d488bc3661bab68a485dea2e84b7e790d2a40d19abc52791316` |
| Model framework | Google Meridian 2.2.2 |
| Sampling | Standard: 4 chains × 1,000 retained draws; 1,000 adaptation; 500 burn-in; 500 prior draws; seed 2026 |
| Knot selection | Training-only automatic A-spline selection; 62 selected knots; cutoff 2023-10-16 |
| Training / holdout | Training through 2023-10-16; 13-week holdout 2023-10-23 through 2024-01-15 |
| Holdout KPI use | Excluded from model likelihood and knot selection |
| Pinned data | Google Meridian simulated panel; 6,240 rows, 40 geographies, 156 weeks |

The run manifest records raw source Git blob SHA-1 `855e25fe5f76cc895d458f456f7a1d45ba5d87b8` and canonical panel SHA-256 `88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7`. No new Meridian fit or posterior sampling was performed as part of this review.

## Model configuration

The saved fit uses geometric adstock with maximum lag eight weeks, Hill saturation and ROI media priors. The optimizer is configured for the fixed historical paid-media budget with per-channel bounds of 70%-130% of historical allocation and the training window only. Those constraints do not establish empirical support or make the resulting allocation a recommendation.

## Predictive results

| Metric | National training | National temporal holdout (13 weeks) | Geo-week temporal holdout (520 cells) |
|---|---:|---:|---:|
| R² | 0.7734 | **-0.0295** | **0.7392** |
| wMAPE | 1.48% | **3.59%** | **21.19%** |

National R² remains negative. This means that the national weekly holdout forecast does not explain variation better than the national holdout mean under the R² definition, even though its wMAPE is modest. The geo-week holdout consists of 520 separate geography-week cells and has a different variance denominator. A positive geo-week score must not be used to conceal the negative national score.

The separate OLS benchmark reports geo-week holdout R² 0.6829, MAE 2,527,237, RMSE 3,521,542, MAPE 31.11% and wMAPE 22.89%. It is a transparent predictive benchmark; it does not establish causal validity or justify model selection using the reserved holdout.

## Prior-aware posterior and sampler diagnostics

The original standard artifact's diagnostic CSV predates the correction in [PR #56](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/56). The corrected exporter inspects the configured prior rather than inferring deterministic quantities from constant sampled values. Applying this classification to the existing saved rows changes only the interpretation of deterministic-prior diagnostics; it does not alter the model fit or any posterior draw.

| Classification | Count | Interpretation |
|---|---:|---|
| All scalar parameter rows | 662 | Rows retained in the artifact |
| Deterministic-prior scalars | 6 | `slope_m[Channel0..4]` and `slope_om[Organic_channel0]`; R-hat/ESS/MCSE not applicable |
| Stochastic scalars | 656 | Subject to stochastic diagnostic review |
| Stochastic R-hat assessed | 655 | Defined values |
| Stochastic R-hat unassessed | 1 | `tau_g[Geo10]`; undefined and must remain a strict-gate failure |

Among the **655 assessed stochastic** parameters, 252 have R-hat above 1.01 and 182 above 1.05; maximum R-hat is 1.0715. Bulk ESS minimum / median across 656 stochastic parameters is 57.95 / 1,668.65; tail ESS minimum / median is 93.34 / 1,918.24. Mean MCSE maximum / median is 0.04110 / 0.00742; MCSE/SD maximum / median across 655 defined ratios is 0.12964 / 0.02412. Direct-ArviZ/summary mismatches are 0. The sampler recorded 94 divergent transitions over 4,000 retained draws (2.35%), distributed across chains as 28, 22, 18 and 26.

The strict gate **FAILS** because one stochastic parameter remains unassessed, R-hat exceeds 1.01 for many stochastic parameters, and divergences are non-zero. The six deterministic-prior rows must not be counted as stochastic failures; conversely, `tau_g[Geo10]` must not be reclassified as deterministic merely because its draws are constant. The Meridian native model-health card's `Status.PASS` is a separate health summary and does not override this result.

## Interpretation and limitations

- The standard profile completed technically, but completion is not convergence.
- National predictive performance is weak (negative R²); geo-week metrics are more favorable but do not erase the national finding.
- The sensitivity matrix has 7/7 completed executions but 0/7 decision-evidence-eligible scenarios. No sensitivity-based channel-ranking stability conclusion is supported.
- The separate geography holdout has pooled held-out geo-week R² 0.5508; all eight individual held-out geography R² values are negative; national aggregation R² is -2.6615. Geographic transportability is not established.
- The future-media lead test is a warning signal; it does not prove reverse causality. The circular-shift placebo does not prove causal validity.
- No genuine advertiser experiment or lift-test was supplied; `NO_EXPERIMENTS_AVAILABLE` remains.

## Disposition

The current standard AKS fit is **not converged under the strict diagnostic gate** and is **not approved for real campaign decisions**. Do not use posterior ROI/mROI point estimates, response curves or optimizer output as approved channel rankings or a campaign budget recommendation.

The project portfolio/software status is `COMPLETE` (release candidate; not yet tagged); the statistical/campaign-use status remains `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`. A release tag has not been created. The previous primary review of run #47153434057 is superseded for current-primary reporting and its older metrics must not be copied into this report.


> **Supporting-file currency:** The narrative above is based on AKS run #47525444481 / artifact #15935818860. The existing `reports/model_diagnostics_review.json` and companion CSV exports from the prior review are archived evidence for the older #471534 model, not the machine-readable export of this AKS run. Use `posterior_diagnostics.json` and `rhat_by_parameter.csv` inside artifact #15935818860 together with PR #56's prior-aware classification for the current candidate.
