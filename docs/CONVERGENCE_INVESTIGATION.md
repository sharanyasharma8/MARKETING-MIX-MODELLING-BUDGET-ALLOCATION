# Bayesian convergence and identifiability investigation

## Reference run

The reference evidence is the saved standard Meridian AKS run, not a new fit performed
on this branch.

| Item | Saved setting |
| --- | --- |
| Meridian version | 2.2.2 |
| Workflow run | 47525444481 |
| Artifact | 15935818860 |
| Artifact creation | 2026-12-05 |
| Dataset | Google Meridian simulated geo_all_channels.csv |
| Source commit | 4229a279581b11ee09ad6f616324f90778480a25 |
| Source Git blob | 855e25fe5f76cc895d458f456f7a1d45ba5d87b8 |
| Canonical panel SHA-256 | 88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7 |
| Seed | 2026 |
| Sampling | 4 chains, 1,000 retained draws per chain, 1,000 adaptation draws, 500 burn-in draws, 500 prior draws |
| Training period | 2021-01-25 to 2023-10-16 |
| Temporal holdout | 2023-10-23 to 2024-01-15, 13 weeks |
| Time effects | 62 automatic knots selected using training data only |
| Media response | Geometric adstock, maximum lag 8, Hill saturation |
| Media prior type | ROI |

The saved run is the failed configuration to preserve. Do not replace it with a
successful-looking fit or use the holdout to select priors, lag, saturation or knots.

## Existing convergence evidence

The saved posterior contains 662 scalar parameter rows. The numeric export records
655 assessable rank-normalized R-hat values and seven undefined values. Six of the
undefined values are the deterministic Hill slope parameters. The remaining
constant tau_g[Geo10] value has not been classified as deterministic by the
configured-prior inspection and remains unresolved.

| Diagnostic | Saved result |
| --- | ---: |
| Maximum rank-normalized R-hat | 1.0715 |
| Parameters with R-hat above 1.01 | 252 |
| Parameters with R-hat above 1.05 | 182 |
| Minimum bulk ESS | 57.95 |
| Median bulk ESS | 1,668.65 |
| Minimum tail ESS | 93.34 |
| Maximum mean MCSE | 0.04110 |
| Maximum mean MCSE / posterior SD | 0.12964 |
| Divergent transitions | 94 of 4,000, 2.35% |
| Divergences by chain | 28, 22, 18, 26 |
| Summary-to-direct-ArviZ mismatches | 0 |
| Registered strict convergence gate | FAIL |

The largest R-hat values and smallest bulk ESS values are concentrated in the
time-effect parameters mu_t. This does not establish the cause. The time-effect
basis, media-response parameters and geographic structure need to be investigated
together rather than assuming that a longer run or wider prior will solve the issue.

The Meridian native model-health card reported PASS. That result does not override
the independent numeric convergence gate. The failed gate remains unchanged.

## Posterior dependence

The fit pipeline now writes:

- posterior_parameter_dependence.csv for pairwise Pearson and Spearman correlations
  within each paid-media channel and across geography effects.
- posterior_parameter_variation.csv for the scalar parameters included in the
  dependence screen.
- posterior_dependence_summary.json with the count of high-correlation pairs and
  unassessed constant parameters.

The screen focuses on alpha_m, ec_m, roi_m, beta_m, eta_m, beta_gm and tau_g. A
constant posterior is only excluded as deterministic when the model specification
identifies a deterministic prior. A constant value under a stochastic or unknown
prior remains unresolved. High posterior correlation is a warning about parameter
trade-offs, not proof of non-identifiability.

The retained meridian_model.binpb contains the fitted posterior draws. The
saved-artifact verification script restores this exact model with Meridian's
serializer and recalculates posterior dependence without invoking MCMC. It writes
the three files above alongside the verified convergence exports. The marginal CSV
summary alone would not be sufficient to reconstruct posterior dependence, but the
serialized posterior is.

The same verification pass now recreates national expected-versus-actual results
using the saved posterior and the existing temporal training/holdout IDs. It reports
MAE, RMSE, bias, wMAPE, R-squared where defined, and 90% interval coverage and
width by evaluation population. The intervals describe posterior uncertainty in
expected KPI, not observation-level predictive intervals. They are internal
diagnostics on the simulated panel, not external predictive validation.

## Restored-posterior dependence and predictive review

The saved-artifact verification completed successfully on December 19, 2026. It
restored the exact saved Meridian 2.2.2 model with four chains and 1,000 retained
draws per chain. MCMC sampling was not invoked. The verification manifest records
the same immutable artifact and panel fingerprints as the reference run.

The pairwise dependence screen assessed 20,114 parameter pairs. At the configured
absolute Pearson-correlation threshold of 0.80, it found 7,534 strong-dependence
pairs. All of these were within the temporal-effect and knot-value families:

| Posterior group | Pairwise comparisons | Absolute Pearson correlation at least 0.80 |
| --- | ---: | ---: |
| Weekly time effects (mu_t) | 12,090 | 7,393 |
| Time-knot values | 1,891 | 141 |
| Paid media channel groups | 4,950 | 0 |
| Organic media response group | 946 | 0 |
| Geography effects | 237 | 0 |

The largest absolute correlation was 1.00. This concentration in the time-effect
basis is consistent with substantial posterior co-movement among temporal
parameters. It is not proof of structural non-identifiability. The analysis does
not establish why the time-effect parameters move together, and the failed R-hat
and low ESS results remain independent convergence evidence. No pairwise
correlation in the screened within-channel paid-media groups or within-geography
groups exceeded 0.80. This does not establish that those parameter groups are
individually identified; it only describes the tested pairwise associations.

The screen assessed 647 scalar parameters with posterior variation. Six scalar
slope parameters were excluded because the model specification identifies their
priors as deterministic. tau_g[Geo10] remains the one constant stochastic
parameter with R-hat unassessed. The beta_gn family was not present in the saved
posterior and is recorded as missing rather than inferred or imputed.

### National expected-versus-actual review

The restored posterior also produced national expected-versus-actual summaries on
the existing temporal training and holdout IDs. The point metrics below are
calculated from posterior expected-KPI means. The intervals describe the posterior
uncertainty in expected KPI and are not observation-level predictive intervals.

| Evaluation population | Observations | MAE | RMSE | Mean error | wMAPE | R-squared | 90% interval coverage |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Training | 143 | 11.33m | 13.84m | +0.07m | 2.69% | 0.7735 | 74.1% |
| Temporal holdout | 13 | 15.90m | 21.93m | -8.11m | 3.60% | -0.0226 | 76.9% |

The national holdout R-squared remains negative and the held-out predictions
underpredict by about 8.11 million conversions on average. A 76.9% interval
coverage estimate over only 13 weeks is too small a sample to establish
calibration. The interval coverage is also for expected KPI, not an
observation-level prediction interval. These results do not establish reliable
temporal generalisation and do not repair the sampler convergence failure.

## Prior sensitivity

The existing one-factor matrix has seven scenarios covering adstock family, lag,
saturation form and ROI prior location/scale. Two additional prior-only scenarios
are now registered:

| Scenario | Reference prior | Alternative |
| --- | --- | --- |
| Paid-media adstock | alpha_m ~ Uniform(0, 1) | alpha_m ~ Beta(2, 2) |
| Hill half-saturation | ec_m ~ TruncatedNormal(0.8, 0.8, 0.1, 10) | ec_m ~ TruncatedNormal(1.2, 0.8, 0.1, 10) |

The Beta alternative concentrates decay toward the interior of the allowed range.
The shifted half-saturation prior moves the assumed saturation point from 0.8 to
1.2 times the median non-zero media input on Meridian's scaled axis. These are
transparent sensitivity assumptions, not priors calibrated from campaign evidence.

The two new scenarios are defined in the standard sensitivity matrix and workflow,
but their standard MCMC runs have not been executed on this branch. They must be
compared with the saved reference using the same pinned panel, 13-week holdout,
training-only knot selection, seed and standard sampling profile. Do not relax the
R-hat, ESS, MCSE or divergence gates. A scenario that does not pass the unchanged
gate is not decision evidence even if its posterior means or fit metrics look better.

Review the prior and posterior distributions of roi_m, alpha_m and ec_m.
The run also records the model's expected-versus-actual summaries and temporal
holdout predictive metrics. Posterior intervals and predictive checks must be
reported separately from convergence; neither repairs a failed sampler diagnostic.

## Reproduction command

Using the pinned panel and the saved settings, reproduce the reference fit with:

    python -m mmm_decision_lab run \
      --profile standard \
      --holdout-weeks 13 \
      --seed 2026 \
      --spend-constraint 0.30 \
      --train-only-aks

Preserve the resulting full evidence bundle, including the run manifest, serialized
Meridian model, posterior diagnostics, posterior dependence outputs, prior/posterior
plots, response curves and optimizer exports. Compare the new run with the saved
run by panel fingerprint and complete model/sampling configuration before comparing
diagnostics.

## Decision boundary

This is a research exercise on simulated data. It is not a real campaign model.
Convergence, prior sensitivity, posterior predictive checks and predictive
generalisation are separate evidence dimensions. No result in this document
approves the model, validates causal lift, or authorizes campaign budget decisions.
