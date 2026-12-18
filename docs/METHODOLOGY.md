# Modelling methodology

## 1. Panel and feature contract

The source is weekly geo-level simulated data. Each observation is a geography-week pair. The five paid channels each include spend and impressions; organic impressions are supplied separately. The KPI is conversions, with a revenue-per-conversion multiplier. The two continuous controls and promotion treatment are passed into the model.

No adstock or saturation is precomputed by the data pipeline. This prevents applying a transformation twice when Meridian handles media effects internally.

## 2. Exploratory analysis

Before modelling, the project writes:
- paid channel total spend, spend share, impressions, average spend per geo-week, zero-spend frequency and temporal spend variation;
- geo coverage, conversions, population and paid spend;
- Pearson correlation matrices for paid channel spend and media impressions versus KPI;
- channel pairs with absolute paid-spend correlation of at least 0.80.

The 0.80 threshold flags collinearity for review; it does not automatically drop channels. Pairwise correlations cannot reveal all multivariate dependencies and are not causal evidence.

## 3. Transparent benchmark

The benchmark models log conversions per 1,000 residents as a function of:
- log1p(channel spend per 1,000 residents) per paid channel;
- observed controls and promotion;
- linear time trend;
- two annual Fourier harmonics;
- geography fixed effects.

Continuous variables are standardized using training-period statistics only. Geography dummy levels are defined on the known geography set. The final 13 weeks form a chronological holdout. The benchmark reports R-squared, MAE, RMSE, MAPE and wMAPE, as well as geography-clustered standard errors.

Population is used as an exposure in the response variable rather than included again as a separate feature. This avoids exact collinearity when the source population is static within geography and the model also includes geography fixed effects.

The benchmark has no adstock or saturation and is not the causal MMM. Log-scale back-transformation uses a training-residual smearing factor. Prediction metrics are descriptive for this simulated series.

## 4. Primary model: Google Meridian

A single Meridian geo-level Bayesian hierarchical model is used.

- Outcome: conversions as a non-revenue KPI, with revenue per conversion supplied for revenue-based return metrics.
- Paid media: five impression series and their corresponding spend fields.
- Organic media: one organic-impression series.
- Controls: competitor-sales and sentiment.
- Non-media treatment: promotion.
- Carryover: geometric adstock with a maximum lag of eight weekly periods.
- Saturation: Hill function after adstock, matching Meridian's default transformation order.
- Media prior type: ROI-based.
- Holdout: final 13 weekly periods, common across geographies.
- Sampling: standard profile, four chains; 1,000 adaptation, 500 burn-in and 1,000 retained draws per chain; 500 prior draws; fixed seed 2026.

Meridian's geometric adstock uses normalized lag weights. The Hill function maps adstocked media to a saturating response, encoding diminishing returns. See the Meridian ModelSpec reference (Link: Link: https://developers.google.com/meridian/reference/api/meridian/model/spec/ModelSpec) and model specification mathematics (Link: Link: https://developers.google.com/meridian/docs/advanced-modeling/model-spec).

### Sampling profiles

- Standard: intended for analysis with four chains and the settings above. It is not automatically accepted; chain convergence, divergences, posterior predictive fit, prior/posterior checks and review health still need to be assessed.
- Smoke: two chains and short sampling to test wiring only. It is marked as not decision-grade in the manifest and must not underpin channel or budget recommendations.

## 5. Diagnostics and outputs

The implementation uses Meridian's native tools:
- ModelReviewer and the HTML model-health card;
- R-hat plot and prior/posterior ROI distribution;
- model fit and predictive accuracy for train/test/full data;
- posterior contribution, ROI and marginal ROI summaries with credible intervals;
- response curves, adstock decay and Hill saturation diagnostics;
- fixed-total-budget optimization with explicit per-channel constraints.

Meridian's health checks include convergence, baseline, Bayesian posterior predictive assessment, goodness-of-fit, prior-posterior movement and ROI consistency. A model health score is a diagnostic summary, not a substitute for professional review.

## 6. Budget optimization

The optimizer holds the total paid-media budget fixed to historical spend and limits each paid channel to 70%-130% of its historical channel-level spend by default. The optimization is run only through the end of the model's training window; the last 13 weeks are reserved for predictive evaluation and are not used to choose the proposed mix.

Meridian's constrained optimization uses posterior model estimates. The feasible interval is not proof that every spend value in that interval is supported; review channel-level spend distributions, response curves and posterior uncertainty.

The optimum is a model-conditional scenario, not a guaranteed intervention effect. Allocation can be unstable where channels are correlated or weakly identified.

## 7. Research translation

Jin et al. (2017) motivate Bayesian estimation, carryover and diminishing-return shape effects, and show why prior sensitivity and posterior variation in an optimal media mix matter. Sun et al. (2017) motivate geo-level variation and hierarchical pooling. Meridian provides a maintained implementation of these ideas rather than a second hand-built Bayesian model.
