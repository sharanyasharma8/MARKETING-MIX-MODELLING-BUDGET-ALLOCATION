# Independent Bayesian model and predictive adequacy review

**Current review disposition: `BLOCKED`.** The standard AKS model fit completes technically but fails the strict posterior convergence gate. This is not a model certification, causal validation or campaign-use approval.

## Current evidence and provenance

- Primary standard AKS workflow: [#47525444481](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47525444481).
- Artifact: [#15935818860](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47525444481/artifacts/15935818860); SHA-256 digest `7ae0c2a8ded05d488bc3661bab68a485dea2e84b7e790d2a40d19abc52791316`.
- Model workflow used Google Meridian 2.2.2, standard profile, four chains, 1,000 adaptation steps, 500 burn-in steps, 1,000 retained draws per chain, 500 prior draws and seed 2026.
- Training-only automatic A-spline knot selection used dates through 2023-10-16 and selected 62 knots. Holdout KPI was not used in likelihood or knot selection.
- Training window: 2021-01-25 through 2023-10-16 (143 weeks). Holdout: 2023-10-23 through 2024-01-15 (13 weeks).
- Geometric adstock (maximum lag eight weeks), Hill saturation and ROI media prior.
- Pinned panel: 6,240 rows, 40 simulated geographies, 156 weekly periods; source commit `4229a279581b11ee09ad6f616324f90778480a25`, Git blob SHA-1 `855e25fe5f76cc895d458f456f7a1d45ba5d87b8`, canonical panel SHA-256 `88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7`.

The artifact ZIP includes `run_manifest.json`, `predictive_accuracy.csv`, `posterior_diagnostics.json`, `rhat_by_parameter.csv`, `model_health.json`, the serialized model and model-dependent output tables. No new model fit or posterior resampling was performed during this review.

## Temporal predictive results

| Evaluation unit | R² | wMAPE | Interpretation |
|---|---:|---:|---|
| Geo-week holdout (520 cells) | **0.7392** | **21.19%** | Cell-level temporal predictions |
| National holdout (13 weekly totals) | **-0.0295** | **3.59%** | National totals summed by week |

Training R² is approximately 0.7760 geo-week and 0.7734 national. The national holdout R² remains negative; the model's predictive results should not be described as uniformly strong. The national and geo-week scores evaluate different aggregation units and have different variance denominators. The negative national score must not be concealed by the positive geo-week score or lower national wMAPE.

The separately exported OLS benchmark has geo-week holdout R² 0.6829, MAE 2,527,237, RMSE 3,521,542, MAPE 31.11% and wMAPE 22.89%. It is a predictive baseline and is not a causal estimator.

## Posterior diagnostic reconciliation

The original standard artifact was produced before the post-sampling diagnostic correction in [PR #56](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/56). The corrected logic determines deterministic-prior classification from the configured Meridian model prior; it does not infer determinism from constant sampled values. The correction is post-sampling and does not change the fitted posterior.

| Classification | Count |
|---|---:|
| Total scalar parameter rows | 662 |
| Deterministic-prior rows, not applicable | 6 |
| Stochastic scalar parameters | 656 |
| Stochastic parameters with defined R-hat | 655 |
| Stochastic parameters with undefined/unassessed R-hat | 1 |

The six not-applicable rows are `slope_m[Channel0]` through `slope_m[Channel4]` and `slope_om[Organic_channel0]`. These fixed `Deterministic(1.0)` priors are excluded from the stochastic denominator. The remaining undefined parameter is `tau_g[Geo10]`; it has a stochastic prior and must remain unassessed, not be relabelled deterministic because its saved draws are constant.

Among the 655 assessed stochastic parameters:

- 252 exceed rank-normalized R-hat 1.01; 182 exceed 1.05.
- Maximum R-hat: **1.0715**; median: 1.0037.
- Bulk ESS minimum / median (656 stochastic parameters): **57.95 / 1,668.65**; tail ESS minimum / median: **93.34 / 1,918.24**.
- Mean MCSE maximum / median: **0.04110 / 0.00742**; MCSE/SD maximum / median across 655 defined ratios: **0.12964 / 0.02412**.
- Direct ArviZ / summary mismatches: **0**.
- Divergences: **94 of 4,000 retained draws (2.35%)**, by chain: 28, 22, 18 and 26.
- Direct ArviZ diagnostics and the saved summary cross-check match; the strict convergence gate nevertheless reports **FAIL**.

The gate fails because one stochastic R-hat is undefined, multiple stochastic R-hat values exceed 1.01, and divergent transitions are non-zero. Meridian native model health reports `Status.PASS`; this native health summary is not equivalent to the stricter independent convergence criterion.

## Model estimates and allocation

The artifact contains contribution, ROI/mROI, response curves, adstock decay, Hill saturation and constrained allocation outputs. These are conditional on the fitted model and data. Given the failed convergence gate, they should not be used as decision-grade channel rankings, causal returns or a real campaign allocation recommendation. Do not select a champion or tune to the final holdout.

## Related independent challenge evidence

- **Sensitivity:** [workflow #47414190377](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377), artifact #15894617255; 7/7 scenarios completed execution, 0/7 decision-evidence eligible. Ranking stability is withheld.
- **Geography:** [workflow #47529071237](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47529071237), artifact #15936536943; all eight held-out geographies have negative individual R²; pooled geo-week R² 0.5508; national R² -2.6615.
- **Causal falsification:** future-media lead Wald χ² 35.83 (15 df), p≈0.00187; no individual channel survives BH; circular-shift placebo p≈0.6088 over 500 repetitions. The lead is a warning, not proof of reverse causality; the placebo does not prove causal validity.
- **Experimental evidence:** `NO_EXPERIMENTS_AVAILABLE`; no genuine geo-lift, conversion-lift or randomized incrementality records are supplied.

## Disposition

The current standard AKS model is **not converged** under the strict independent gate. The separate campaign-use disposition remains `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`. The project portfolio/software status is `COMPLETE` (release candidate; not yet tagged); this is not a statistical approval.

This review replaces the previous current-primary narrative that cited workflow #47153434057, national holdout R² -4.8752 and 62 divergences. That older analysis may remain archived for historical comparison but must not be copied as current AKS evidence.
