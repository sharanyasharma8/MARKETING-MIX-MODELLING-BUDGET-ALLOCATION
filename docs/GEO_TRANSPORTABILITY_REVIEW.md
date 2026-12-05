# Independent geographic transportability and error-attribution review

## Review disposition

The retained 32/8 geographic holdout does **not** establish reliable geographic generalisation. The project status remains `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`. This review is a post-fit diagnostic of the existing retained evidence; it does not refit Meridian, alter the original geographic split, change the primary chronological 13-week holdout, or tune any model setting using held-out KPI outcomes.

## Retained evidence and fixed design

The analysis consumes the saved expected-versus-actual output from [predictive workflow #47321619817](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47321619817), artifact `15834061297`, and the associated seed-2026 manifest. The sampler and diagnostics evidence is in [workflow #47320126129](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47320126129), artifacts `15834175163` (health) and `15833467237` (numeric diagnostics).

The original experiment contains 40 simulated geographies and 156 weekly observations from 2021-01-25 through 2024-01-15. It retains the existing 32 training and eight held-out geography IDs selected with seed 2026. The extension verifies the source Git blob SHA-1, canonical panel SHA-256, prediction-to-panel KPI equality, exact geography IDs and date window before calculating results.

## Existing predictive results

| Granularity / metric | Train | Held out |
|---|---:|---:|
| Pooled geo-week R-squared | 0.769278 | 0.550751 |
| Pooled geo-week wMAPE | 19.49% | 30.43% |
| National weekly R-squared | 0.940711 | -2.661479 |
| National weekly wMAPE | 1.47% | 20.46% |

All eight individually held-out geography R-squared values are negative. Their wMAPE ranges from 24.06% to 41.62%. These metrics score different aggregation units and are not interchangeable.

A positive pooled geo-week R-squared can coexist with eight negative per-geography R-squared values because the pooled score centers all 1,248 held-out geo-week cells on one cohort-wide mean. Each per-geography score instead centers that geography's own 156-week trajectory. Between-geography level variation contributes to the pooled total sum of squares but not to the within-geography denominator. National R-squared is a third calculation, scored on the 156 weekly sums; it is not an average of the geography scores.

The retained expected-versus-actual records show positive mean prediction error in every held-out geography. The new analysis measures this level bias separately from temporal fidelity, compares model errors with a training-only naïve benchmark, and reports geography-specific contributions to held-out squared and absolute error.

## Methods added by this review

- Per-geography KPI-scale R-squared, MAE, RMSE, MAPE, wMAPE, mean and percentage bias, bias direction, actual/predicted means, standard deviations and ranges, plus contribution to total held-out SSE and SAE.
- Weekly residual outputs and per-geography temporal summaries: residual trend, lag-1 autocorrelation, over/underprediction share, longest same-direction run, first-versus-last 13-week residual change, rolling 13-week residual levels and the largest-error week. Within-geography actual/predicted correlation and temporal standard-deviation ratios are included to distinguish level offsets from variation/trend mismatch.
- A naïve same-week population-rate benchmark computed from training-geography KPI and population only, then scaled by held-out population. It is a contemporaneous cross-sectional benchmark, not a prior-week forecast. Meridian's own baseline export is retained as a separate comparison.
- Geography-level covariate comparisons using one summary per geography: KPI levels, variation, trend and seasonal variation; paid-channel spend and impressions, per-capita media intensity and channel mix; organic impressions; competitor sales and sentiment controls; promotion rates and population. Comparisons include standardized mean differences, quantiles, Wasserstein distance, descriptive KS distance and range-overlap flags.
- Exploratory Spearman associations between held-out geography error measures and covariates. These use only eight geography units and are explicitly hypothesis-generating; no p-values, causal attribution or feature-selection claims are produced.
- A deterministic percentile bootstrap that resamples whole held-out geographies, retaining each sampled geography's full 156-week trajectory. It records the seed, replications, cluster count, assumptions and 95% percentile intervals. With eight clusters, the intervals are unstable sensitivity summaries rather than precise coverage guarantees.

No posterior predictive intervals are manufactured. The retained InferenceData has posterior, sample_stats, prior and trace groups, but no saved posterior-predictive group or per-geography posterior-predictive draws.

## Reproducibility

The CLI is `mmm-geo-review`. It is independently executable from retained evidence and the pinned public source panel; it does not install or invoke Meridian sampling. The dedicated [geographic transportability diagnostic workflow](../.github/workflows/geo-transportability-review.yml) retrieves the exact retained artifact, verifies data lineage, runs the 2,000-replicate geography-cluster bootstrap with seed 2026, and uploads the JSON, CSV and generated Markdown evidence.

## Measured error-attribution summary

The retained export reproduced these held-out aggregate values: geo-week pooled R-squared **0.550751**, wMAPE **30.43%**, MAE **2,475,752**, RMSE **3,410,663**, and mean bias **+1,634,675 (+20.09%)**. National-weekly R-squared is **-2.661479**, wMAPE **20.46%**, MAE **13,317,259**, RMSE **15,814,785**, and mean bias **+13,077,399 (+20.09%)**.

All eight held-out geographies are overpredicted and have negative within-geography R-squared. The top two geographies account for 46.6% of held-out squared error. The descriptive level-offset component is 23.0% of pooled mean squared error. Temporal tracking is weak: median within-geography actual/predicted temporal correlation is 0.219 and median predicted/actual temporal standard-deviation ratio is 0.378. Median geography-level KPI standard deviation is similar in held-out and training groups (ratio 0.96), so the evidence does not indicate a broad median KPI-volatility shift.

The training-only population-rate comparator is stronger than Meridian on the held-out aggregates (MAE 2,261,559 and wMAPE 27.80%, versus 2,475,752 and 30.43%). This is a same-week cross-sectional benchmark, not a prior-week forecast. Its comparison is descriptive and is not a model-selection step.

| Bootstrap metric | Original estimate | 2.5th percentile | 97.5th percentile |
|---|---:|---:|---:|
| Geo pooled R-squared | 0.5508 | 0.0306 | 0.7296 |
| Geo wMAPE | 30.43% | 26.92% | 35.22% |
| National weekly R-squared | -2.6615 | -2.6938 | -0.5876 |
| National weekly wMAPE | 20.46% | 18.52% | 28.33% |
| Geo MAE | 2,475,752 | 1,575,460 | 3,283,102 |
| Geo RMSE | 3,410,663 | 2,370,412 | 4,157,767 |

These percentile intervals resample the eight complete geography trajectories 2,000 times (seed 2026). They are descriptive cluster-sensitivity intervals only; with eight clusters they are unstable and do not provide posterior predictive uncertainty or general-market coverage guarantees.

The JSON, all diagnostic CSVs, and generated Markdown report are retained in the [geographic transportability workflow run](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47529021862) as its `geo-transportability-review` artifact. The workflow is re-run on each PR update and validates exact input lineage before emitting the artifact.

## Interpretation boundary

The holdout is one deterministic within-panel experiment on Google's simulated geographies. Eight held-out clusters are insufficient for strong population-level inference. Covariate gaps and rank associations do not demonstrate why errors occur. Results cannot establish transportability to real markets, causal validity, experimental calibration or campaign readiness. The separate primary chronological holdout and all existing governance warnings remain unchanged.
