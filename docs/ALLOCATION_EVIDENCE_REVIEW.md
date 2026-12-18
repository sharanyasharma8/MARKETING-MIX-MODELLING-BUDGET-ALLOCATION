# Standard-run allocation evidence review

> Historical evidence boundary: this review is tied to the earlier primary run #47153434057 and its artifact #15753848694. Its ROI/mROI intervals, allocation table and national holdout R² -4.875208 describe that historical model, not the current training-only AKS primary run #47525444481 / artifact #15935818860. Do not copy those values into current primary-model or current campaign-use reporting. The current AKS fit has a separate strict convergence failure and its allocation outputs are not decision-grade.

Disposition: `review_required`. The existing allocation audit ran successfully. This is not model approval or a business recommendation.

## Evidence and provenance

- Standard Meridian workflow run 47153434057 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057), completed successfully.
- Model commit: `d0ceb44aeeaad9e49af60d52ee183b9c61a8c5fc`.
- Artifact `meridian-model-47153434057`, ID `15753848694`; SHA-256 `f9d116a2a87db0c360ff94c23bfc838f46a67ce20bd7b05400d4f1affd065abf`.
- Google Meridian 2.2.2; standard profile: 4 chains, 1,000 adaptation, 500 burn-in and 1,000 retained draws per chain, 500 prior draws, seed 2026.
- Dataset `google/meridian`, commit `4229a279581b11ee09ad6f616324f90778480a25`, source blob SHA-1 `855e25fe5f76cc895d458f456f7a1d45ba5d87b8`; 6,240 rows, 40 geographies, 156 weeks, 2021-01-25-2024-01-15.
- Canonical panel fingerprint (the geo runner's REQUIRED_COLUMNS order, geo/time sort, ISO dates and 17-significant-digit float convention): SHA-256 `371cab56d9dfe88d05a2a30e6ac0ee9b3c3cdefebd083b0f016ef72d370fa2dc`.
- Audit API source: `audit_allocation()` originated in PR #3 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/3), commit `ab12da7f69926f90c832e01c8ddf5b6d5055d982`, file blob `69d3fc6cb5fb198b20515dcc63f3d02a3d991356`. PR #3 is now merged into `main`; this review executed that exact source snapshot without duplicating the module.

## Inputs and constraints

Inputs were `budget_nonoptimized.csv`, `budget_optimized.csv`, `analyzer_summary_metrics.csv`, and the pinned historical panel. The panel slice matches the manifest's inclusive optimization window, 2021-01-25-2023-10-16: 5,720 geo-week records aggregated across 40 geographies into 143 weekly channel-total rows. Weekly spend inputs were rounded to cents before passing to the API; the existing audit computes min/max, q05/q95 and reconciliation from these totals.

The run manifest records fixed-budget optimization and per-channel 70%-130% spend bounds (±30%). The audit call explicitly supplied `meridian_grid_gtol=0.0001`, matching the existing PR #3 audit module's default for Meridian 2.2.2; this parameter is not separately serialized in the primary model run manifest. The audit's calculated grid rounding unit is $100,000.

## Results

- Baseline/nonoptimized total: $198.70M
- Optimized total: $198.70M
- Budget delta: $0 (0.000%); within the 0.5% tolerance.
- All five channels pass the supplied ±30% bound after Meridian optimizer-grid rounding.
- All five optimized average weekly spends remain within the historical q05-q95 support.
- Audit status: `review_required`, with 10 warnings.

| Channel | Nonoptimized | Optimized | Spend change | Share change | Bound | Weekly support |
|---|---:|---:|---:|---:|---|---|
| Channel0 | $36.70M | $41.70M | +13.62% | +2.52 pp | Pass | Within q05-q95 |
| Channel1 | $28.10M | $24.30M | -13.52% | -1.91 pp | Pass | Within q05-q95 |
| Channel2 | $10.60M | $13.80M | +30.19% | +1.61 pp | Pass* | Within q05-q95 |
| Channel3 | $79.90M | $62.50M | -21.78% | -8.76 pp | Pass | Within q05-q95 |
| Channel4 | $43.40M | $56.40M | +29.95% | +6.54 pp | Pass | Within q05-q95 |

*Channel2's export is +30.19%, but Meridian 2.2.2 rounds the raw $13.78M upper bound to $13.80M on its $100,000 optimizer grid. The audit records both raw and rounded bounds; the $13.80M export is within the rounded bound.

The baseline spend-weighted mROI point estimate is 0.8185 for the receiving channels (Channel0/2/4) versus 0.4580 for the funding channels (Channel1/3). This directional screen supports the reallocation only under baseline point estimates; it is not a joint-posterior optimality test.

### Posterior uncertainty

These are baseline posterior ROI/mROI summaries, not optimized-allocation credible intervals:

| Channel | ROI mean [90% interval] | mROI mean [90% interval] |
|---|---:|---:|
| Channel0 | 1.289 [0.349, 2.693] | 0.621 [0.139, 1.366] |
| Channel1 | 0.981 [0.264, 2.152] | 0.485 [0.112, 1.091] |
| Channel2 | 1.512 [0.585, 2.733] | 0.847 [0.299, 1.581] |
| Channel3 | 0.905 [0.321, 1.695] | 0.448 [0.139, 0.855] |
| Channel4 | 1.812 [0.518, 3.483] | 0.877 [0.220, 1.654] |

All ten intervals are positive, but each ROI and mROI interval width is at least as large as its absolute mean. The ten audit warnings are therefore uncertainty-width warnings (one ROI and one mROI per channel). The optimizer exports do not contain draw-level optimized-allocation intervals; none are claimed here.

The audit's feasibility-only scenario checks show the current proposal passes ±30% and ±50% bounds, fails ±15% bounds for Channel2/3/4, and an equal-weight allocation fails for Channel1/2/3. No scenario reruns Meridian or forecasts alternative returns.

## Model and causal limitations

The standard run's ModelReviewer status was `PASS` with reviews required; its goodness-of-fit check was `REVIEW`, national temporal Test R² was -4.875208, and it recorded 62 divergent transitions (1.55% of 4,000 retained draws). The panel is simulated. Predictive fit and this allocation review do not identify causal media effects or justify a live budget decision. No-flag results are not approval.

## Geographic holdout execution status

The deterministic split is 32/8 with seed 2026. Held-out geographies: `Geo0, Geo11, Geo14, Geo20, Geo21, Geo24, Geo3, Geo34`. Training geographies: `Geo1, Geo10, Geo12, Geo13, Geo15, Geo16, Geo17, Geo18, Geo19, Geo2, Geo22, Geo23, Geo25, Geo26, Geo27, Geo28, Geo29, Geo30, Geo31, Geo32, Geo33, Geo35, Geo36, Geo37, Geo38, Geo39, Geo4, Geo5, Geo6, Geo7, Geo8, Geo9`.

The exact Meridian 2.2.2 source at tag `v2.2.2` was checked: `GeoHoldoutSpec` accepts `geos` plus `date_ranges`; `HoldoutSpec` accepts a sequence of `GeoHoldoutSpec` or a sequence of global `DateRange`, and those sequence forms are mutually exclusive. The implementation uses one `HoldoutSpec(spec=[GeoHoldoutSpec(...)])` over the full 2021-01-25-2024-01-15 window. This is separate from the primary model's global 13-week temporal holdout and in-sample fit.

The standard geographic MCMC was subsequently completed. The pinned Python 3.11.18 / Meridian 2.2.2 fit used the standard four-chain profile (1,000 adaptation, 500 burn-in, 1,000 retained draws per chain, 500 prior draws), seed 2026. The saved posterior is verified in sampler artifact `15831890320` from workflow 47314525104 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47314525104). The exact source/panel fingerprints, sampler counts and NetCDF hash are recorded in `evidence/allocation_assessment_47153434057.json`.

Native Meridian geographic predictive analysis succeeded in workflow 47321619817 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47321619817), artifact `15834061297`. On the KPI scale, geo-level R-squared is 0.7693 Train versus 0.5508 Test; geo wMAPE is 19.49% versus 30.43%; national R-squared is 0.9407 versus -2.6615; national wMAPE is 1.47% versus 20.46%. Each of the eight held-out geography R-squared values is negative, and held-out per-geo wMAPE ranges from 24.06% to 41.62%. Detailed per-geo metrics and expected-versus-actual rows are retained in the predictive artifact.

The native Meridian health review succeeded from the saved posterior in workflow 47320126129 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47320126129), artifact `15834175163`. It reports `Status.PASS` with score 98.7479, but its `GoodnessOfFitCheckResult` is `REVIEW`; the summary explicitly says review is needed. The other native health checks pass. The five channel-calibration flags are false, and no experimental calibration is claimed.

Independent parameter-level convergence diagnostics also completed successfully in the same workflow, artifact `15833467237`, using ArviZ 0.19.0 on the exact NetCDF posterior (no model refit). The 756 scalar parameter coordinates include 749 defined rank-normalized R-hat values and 7 undefined values (constant-valued coordinates). R-hat median is 1.0052, p95 1.0299 and maximum 1.0354; 323/749 exceed 1.01, none exceed 1.05. Bulk ESS median is 861.04 and minimum is 66.37; 338/756 values are below 400. Mean MCSE median is 0.0120, p95 0.0242 and maximum 0.0829. There were 30 divergences in 4,000 retained draws (0.75%). These numeric findings warrant convergence caution despite the native ModelReviewer ConvergenceCheckResult PASS.

The geographic predictive evidence demonstrates a material generalisation gap on simulated geographies and is not proof of transportability to real markets.

The allocation evidence status remains `review_required`, with ten uncertainty-width warnings. The geographic holdout does not convert the allocation audit into an approval or live-budget recommendation.

## Integration status (updated 2026-12-04)

The earlier dependency note above described the repository before the final integrations. The current state is:

- Primary Meridian runtime implementation PR #1 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/1) is merged into `main` at `91032384dd64c6eb25a09fbcd36bb369edbe3132`.
- The independent allocation-audit PR #3 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/3) is merged into `main` at `492d2fa6c222a802ad2e1624e6cd394387373660`.
- Geographic validation PR #7 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/7) is merged into `main` at `d4b9aa8783aba94a6e178736749620a94611ba7f`.
- At main head `0ef27d1342c1298444936d5fd5f8991db6604d15`, CI run #47348970014 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47348970014) passed on Python 3.11 and 3.12. Both jobs passed Ruff, reported 165 passed / 1 skipped / 1 warning, validated the pinned panel, ran the chronological OLS benchmark and completed the training-period identifiability assessment.
- The integrated saved-evidence review #47348969905 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47348969905) completed and uploaded artifact `15849691470`. It downloaded and consumed the saved geographic predictive, native-health and numeric-convergence artifacts; it did not refit the geographic model. Its overall status is `WARNING`: the geographic stage retained a warning for held-out performance (geo R-squared 0.550751; national R-squared -2.661479), the allocation audit remains `review_required` with 10 warnings, and governance reports `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`.

A successful CI or review workflow run means the checks and evidence assembly completed; it does not mean the model or allocation is approved for campaign use. The original geographic holdout remains one deterministic split on simulated geographies, and the separate allocation-audit disposition remains `review_required`.
