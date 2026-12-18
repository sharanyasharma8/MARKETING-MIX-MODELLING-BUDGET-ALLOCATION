# Model card

## Identity and purpose

- Name: MMM Decision Lab: geo-level marketing mix model.
- Purpose: educational assessment of marketing-effectiveness and budget-allocation methodology.
- Framework: Google Meridian 2.2.2.
- Data: Google's public simulated geo-level panel; it is not advertiser-provided campaign data.
- Target: weekly conversions, with revenue-per-conversion inputs used for revenue-based contribution and return summaries.
- Intended audience: readers interested in marketing analytics, Bayesian modelling, predictive validation, model-risk challenge and constrained budget optimisation.

## Intended use

Demonstrate an end-to-end analytical workflow: data preparation and validation, a transparent OLS benchmark, geo-level Bayesian MMM, geometric media carryover (adstock), Hill saturation, posterior diagnostics, predictive validation, contribution/ROI/mROI, response curves, constrained allocation, sensitivity and falsification reviews, geographic holdout diagnostics and governance.

## Unsupported use

- Do not represent results as real-advertiser analysis, real-market effects or observed campaign outcomes.
- Do not use the proposed allocation to set a real advertiser's budget.
- Do not interpret model-estimated ROI/mROI as experimental lift or guaranteed causal return.
- Do not treat a successful model process, native Meridian health `Status.PASS`, CI pass or report-generation pass as proof of convergence or approval.
- Do not claim experimental calibration, validated causal effects or geographic transportability.

## Inputs and provenance

40 simulated geographies × 156 weekly observations (6,240 geo-week rows), 2021-01-25 through 2024-01-15. Five paid-media channels have spend and impression series; the model also uses one organic-media impression series, conversions, revenue per conversion, population, two continuous controls and promotion.

Pinned source commit: `4229a279581b11ee09ad6f616324f90778480a25`; source Git blob SHA-1: `855e25fe5f76cc895d458f456f7a1d45ba5d87b8`. The current standard AKS run records canonical panel SHA-256 `88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7`.

## Model specification and sampling

The current primary candidate is the training-only automatic knot-selection fit in workflow #47525444481 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47525444481), artifact #15935818860 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47525444481/artifacts/15935818860).

- Meridian 2.2.2, standard profile, seed 2026.
- Four chains; 1,000 adaptation steps, 500 burn-in steps and 1,000 retained draws per chain; 500 prior draws.
- Automatic A-spline knot selection was performed using training data only and selected 62 knots; cutoff 2023-10-16.
- Final 13-week holdout KPI (2023-10-23 to 2024-01-15) was excluded from the likelihood and not used for knot selection. Holdout media was retained for adstock context.
- Geometric adstock, maximum lag eight weeks; Hill saturation; ROI media prior.
- Fixed-budget optimizer operates within the training window and constrains each paid channel to 70%-130% of its historical allocation.

## Observed predictive results

| Evaluation | R² | wMAPE |
|---|---:|---:|
| Geo-week temporal holdout (520 cells) | 0.7392 | 21.19% |
| National temporal holdout (13 weekly totals) | -0.0295 | 3.59% |

A negative national holdout R² remains a material limitation. National and geo-week scores have different aggregation units and variance denominators; they are not interchangeable. A separate OLS benchmark has geo-week test R² 0.6829 and wMAPE 22.89%; this is a predictive benchmark, not a causal control.

## Posterior diagnostics and review status

Applying the corrected prior-aware classification from PR #56 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/56) to the saved primary parameter rows:

- 662 scalar rows total; 6 fixed deterministic-prior scalars (`slope_m[Channel0..4]` and `slope_om[Organic_channel0]`) are not applicable to stochastic convergence diagnostics.
- Of 656 stochastic parameters, 655 have defined R-hat; stochastic `tau_g[Geo10]` remains undefined/unassessed.
- 252/655 assessed stochastic R-hat values exceed 1.01; 182 exceed 1.05; maximum R-hat is 1.0715.
- Bulk ESS minimum / median is 57.95 / 1,668.65 across 656 stochastic parameters; tail ESS minimum / median is 93.34 / 1,918.24. Mean MCSE maximum / median is 0.04110 / 0.00742; MCSE/SD maximum / median across 655 defined ratios is 0.12964 / 0.02412. Direct-ArviZ/summary mismatches are 0.
- 94 of 4,000 retained draws diverged (2.35%).

The strict convergence gate FAILS. Do not describe the model as converged or statistically approved. Meridian's native `Status.PASS` does not override the independent diagnostic failure. Channel rankings and optimizer outputs are not decision-grade.

## Additional validation and limitations

The separate 32/8 geographic review reports pooled held-out geo-week R² 0.5508 and wMAPE 30.43%; all eight individual held-out geographies have negative within-geography R² and positive overprediction bias. National aggregation for those geographies has R² -2.6615 and wMAPE 20.46%. This does not establish transportability. See docs/GEO_VALIDATION.md (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/GEO_VALIDATION.md).

The completed sensitivity matrix records seven completed scenarios but zero of seven decision-evidence eligible; ranking stability is withheld. The future-media lead joint test is χ²=35.83 (15 df, p≈0.00187); no individual channel survives Benjamini-Hochberg adjustment. The circular-shift placebo p≈0.6088 across 500 repetitions. These are diagnostic signals, not proof of reverse causality or causal validity.

The source panel is simulated. No genuine geo-lift, conversion-lift or randomized experiment records were supplied; experimental calibration remains `NO_EXPERIMENTS_AVAILABLE`.

## Status

- Portfolio/software: `COMPLETE` as a release candidate, not yet tagged. The documentation, reproducibility and model-health reporting integrations are merged. Current `main` is `a62985b9939949d98b4582acf6d054735d73b406`. Exact-main CI #47555677686, packaging #47555677656 and clean-clone/report review #47555677698 passed. The current stakeholder report is artifact #15948210803 with archive SHA-256 `207dac1e1f6e7b90edf1829ad0bcba99e6775f74c62657dc5ae05d6f0ce101d7`. The `v1.0.0` tag and GitHub Release have not yet been published.
- Statistical/campaign use: `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`.

This model card describes the evidence, not an approval decision.
