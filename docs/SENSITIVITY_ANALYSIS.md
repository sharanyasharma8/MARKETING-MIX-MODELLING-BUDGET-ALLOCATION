# Meridian sensitivity and robustness analysis

## Purpose

This workstream challenges the channel-effect estimates from the reference Marketing
Mix Model (MMM) by changing defensible modelling assumptions and comparing the
resulting posterior ROI, marginal ROI (mROI), uncertainty, model health, predictive
accuracy and budget recommendations.

The analysis is implemented with Google Meridian 2.2.2. It is a statistical
robustness exercise, not a model-selection routine and not evidence of causal
identification.

## Reproducible specification matrix

The matrix is **one-factor-at-a-time (OFAT)**. The reference model is geometric
adstock, an eight-week maximum lag, Hill saturation and Meridian's default ROI prior.
Each comparison changes only the named assumption. This keeps comparisons
interpretable and avoids confounding multiple simultaneous changes. It does not
measure interactions between assumptions; a full factorial follow-up may be
justified if OFAT results reveal important instability.

| Scenario | Adstock | Maximum lag | Saturation | Paid-media ROI prior | Change from reference |
|---|---|---:|---|---|---|
| reference_geometric_lag8_hill_default_prior | Geometric | 8 | Hill | LogNormal(0.2, 0.9) | Reference |
| binomial_lag8_hill_default_prior | Binomial | 8 | Hill | LogNormal(0.2, 0.9) | Decay curve only |
| geometric_lag4_hill_default_prior | Geometric | 4 | Hill | LogNormal(0.2, 0.9) | Shorter lag only |
| geometric_lag12_hill_default_prior | Geometric | 12 | Hill | LogNormal(0.2, 0.9) | Longer lag only |
| geometric_lag8_no_saturation_default_prior | Geometric | 8 | None (linear response) | LogNormal(0.2, 0.9) | Saturation only |
| geometric_lag8_hill_lower_centre_prior | Geometric | 8 | Hill | LogNormal(0.0, 0.9) | Lower prior location only |
| geometric_lag8_hill_wider_prior | Geometric | 8 | Hill | LogNormal(0.2, 1.2) | Wider prior only |

The default ROI prior is Meridian's documented LogNormal(0.2, 0.9) prior. The
lower-centre and wider alternatives are transparent sensitivity assumptions, not
business-calibrated beliefs. The first changes the log-scale location while holding
scale constant; the second changes scale while holding location constant. A scalar
roi_m prior is broadcast across paid-media channels. The media prior type remains
ROI for all scenarios.

## Paired-run controls and holdout protection

Every scenario uses:

- The same source frame and sorted geo-week rows. A SHA-256 fingerprint is recorded
  in the run manifest.
- The same geography IDs and date coverage.
- The same chronological final holdout dates and holdout length.
- The same random seed for prior and posterior sampling in every scenario.
- The same sampling profile, chain count, adaptation, burn-in, retained draws and
  number of prior draws.
- The same fixed-budget optimization constraint and historical channel budget base.

Meridian receives the same holdout specification in every run. ROI and mROI
summaries are also explicitly restricted to training dates, and budget optimization
uses only the training period. The final holdout is retained for predictive reporting
only; it is not used to set priors, rank channels for allocation decisions, optimize a
budget or choose a specification. Predictive scores are reported as context, not as
the objective used to select a preferred model.

## Metrics and diagnostics

Each scenario exports channel-level prior and posterior ROI and mROI means and 90%
credible interval bounds. It also reports:

- Posterior-minus-prior movement and percent movement.
- Prior and posterior credible-interval widths and their percent change.
- Posterior ROI and mROI ranks.
- Meridian ModelReviewer overall status, health score and individual check statuses.
- Rank-normalized R-hat summaries, parameters above the 1.01 screening threshold,
  bulk effective sample size (ESS) summaries, and NUTS divergences when exposed by
  ArviZ inference data.
- Meridian predictive-accuracy metrics.
- Training-window optimized channel spend, allocation share and allocation ranks.

A scenario marked complete means its requested metric and diagnostic artifacts
were generated; it does not mean that its health status passed or that its posterior is
suitable for decisions. A low draw-count smoke run may not pass convergence or health
checks. Those outcomes must be shown, not interpreted away.

The combined channel stability file reports ranges in posterior ROI rank, mROI rank,
and optimized allocation share only across scenarios that used standard sampling,
passed Meridian ModelReviewer health, had rank-normalized R-hat at or below 1.01
with zero divergences, had an assessed finite positive bulk ESS, and generated every
requested artifact. Bulk ESS is required to be measured and recorded; this repository
does not invent a universal minimum ESS cutoff. Review the actual ESS values and
Meridian health checks rather than interpreting a positive value by itself as proof
of adequate mixing. Smoke runs and
health/convergence-failing scenarios remain visible in the metric outputs but are
excluded from stability classification. If no scenario clears this evidence gate, the
stability CSV is empty rather than implying robustness. Its descriptive screening flag
is:

- stable: ROI rank range is no more than one place and allocation-share range is no
  more than five percentage points.
- sensitive: either range exceeds its threshold.
- ranking_only_stable: allocation metrics are unavailable but ROI rank movement
  remains within one place.
- insufficient_*: too few comparable results or required metrics are unavailable.

These thresholds are transparent screening conventions, not universal statistical
standards. Review underlying means, intervals, prior/posterior movement, health
checks and predictive results before drawing a channel conclusion. Channel ordering
by posterior ROI is not proof of causal effectiveness.

## Standard-run memory controls

The standard run keeps the same four chains, 1,000 adaptation steps, 500 burn-in
draws, 1,000 retained draws per chain and 500 prior draws. To reduce peak working
memory without changing those requested sample counts, execution is batched as
four sequential one-chain calls, prior transformations use batches of 10,
posterior deterministic reconstruction uses batches of 5, and sampler
`parallel_iterations` is 1. The sensitivity workflow logs cgroup memory and top
process RSS during each fit. These are execution controls, not changes to the model
specification or convergence thresholds.

## Smoke results versus standard posterior evidence

The smoke profile reuses the repository's short sampling profile: two chains, 100
adaptation steps, 100 burn-in draws and 200 retained draws per chain, with 200 prior
draws. It exists to check wiring and produce provisional artifacts. It is explicitly
**not decision-grade**; its numerical ROI, mROI, rankings and allocations must not be
presented as evidence that channel conclusions are robust.

The standard profile reuses the repository's four-chain settings: 1,000 adaptation
steps, 500 burn-in draws and 1,000 retained draws per chain, with 500 prior draws.
Standard sampling is still not automatically accepted. Inspect R-hat and divergence
summaries, Meridian health checks, posterior uncertainty and prior-to-posterior
movement. Failed or partial scenarios remain visible in the run manifest and report.

## Run instructions

Install the repository's optional MMM and development dependencies with Python 3.11
or 3.12:

    python -m pip install -e ".[mmm,dev]"

Run the full matrix with quick plumbing samples:

    python -m mmm_decision_lab.sensitivity --profile smoke

Run the full matrix with standard posterior sampling:

    python -m mmm_decision_lab.sensitivity --profile standard

A smaller smoke subset can be run by scenario ID:

    python -m mmm_decision_lab.sensitivity \
      --profile smoke \
      --scenario-ids reference_geometric_lag8_hill_default_prior binomial_lag8_hill_default_prior

The command uses the repository's pinned dataset download and validation path when
the local CSV is absent. Outputs are written to artifacts/sensitivity/ by default.
Use --output, --data, --holdout-weeks, --seed or --spend-constraint to override
defaults. Keep these controls fixed when comparing scenarios.

## Output inventory

- sensitivity_matrix.csv and sensitivity_matrix.json: full documented specification
  matrix.
- sensitivity_run_manifest.json: panel identity, geography/date coverage, fixed
  holdout, seed, profile, selected scenarios and completion counts.
- sensitivity_roi_mroi.csv: combined prior/posterior ROI and mROI intervals,
  uncertainty changes and prior-to-posterior movement.
- sensitivity_predictive_accuracy.csv: combined Meridian predictive metrics.
- sensitivity_allocations.csv: optimized training-window allocation by scenario.
- sensitivity_ranking_stability.csv: channel rank and allocation-share ranges.
- sensitivity_report.md: run-specific execution status and interpretation guardrails.
- scenarios/<scenario_id>/: model health, convergence, predictive metrics, raw
  optimized/non-optimized budget summaries and per-scenario channel summaries.

## Evidence status and scope

The statement below records the initial implementation snapshot and its mocked CI
tests; it is historical, not a description of all evidence now retained in the
repository. A separate primary standard Meridian fit has since been inspected and is
summarized below, but that one reference fit is not a completed seven-scenario OFAT
comparison. The sensitivity matrix remains incomplete until each of its seven
standard-profile scenarios has a validated final manifest, matching provenance,
health/convergence diagnostics and all requested outputs. Do not infer channel-rank
stability from started records, partial attempts or a successful workflow wrapper.
Only the validated complete scenarios contribute to a stability assessment.

The initial code-authoring snapshot did not run Meridian MCMC; its tests mocked the
optional Meridian/JAX APIs. That historical note does not supersede later repository
run artifacts. No empirical channel-stability conclusion is claimed here unless and
until the seven-scenario completion and eligibility gate is met.

## Interpretation limitations

The input is a simulated Google dataset. Results are conditional on the model,
observational assumptions and prior specification. The OFAT matrix does not test
all interactions, alternative control sets, geographic spillovers, media endogeneity,
experimental calibration or dataset shift. Predictive accuracy does not establish
causal identification; the best holdout score is not, on its own, a reason to prefer a
specification. Suggested allocations are model-conditional scenarios, not guaranteed
intervention effects.

## Meridian API references

- https://developers.google.com/meridian/reference/api/meridian/model/spec/ModelSpec
- https://developers.google.com/meridian/docs/advanced-modeling/set-adstock-decay-spec-parameter
- https://developers.google.com/meridian/docs/advanced-modeling/set-max-lag-parameter
- https://developers.google.com/meridian/docs/user-guide/configure-model
- https://developers.google.com/meridian/reference/api/meridian/analysis/visualizer/MediaSummary
- https://developers.google.com/meridian/reference/api/meridian/analysis/review/reviewer/ModelReviewer


## Canonical panel provenance and primary-run comparison

Every run now emits a shared, versioned canonical panel fingerprint. The SHA-256
payload uses exactly the columns in `mmm_decision_lab.config.REQUIRED_COLUMNS`,
in that declaration order. Extra columns are ignored. Rows are sorted by
lexicographic geography identifier and ascending calendar date. Dates are serialized
as `YYYY-MM-DD`; each remaining value is normalized to IEEE-754 float64 and rendered
with Python's `.17g` numeric format. The header records the version, columns and
serialization rules; each row is a compact UTF-8 JSON array terminated by LF.
The fingerprint is SHA-256 over those header and row bytes. The convention is
implemented in `mmm_decision_lab.provenance.canonical_panel_provenance`.

The manifest also records the immutable Google Meridian source commit and Git blob
SHA-1, row count, sorted geography identifiers/count, week count, and full panel date
range. Sensitivity and falsification outputs use this same helper and fingerprint
version so their data lineage can be compared directly.

The primary comparison reference is the completed standard Meridian workflow run
[#47153434057](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057).
Its archived manifest records the same pinned source blob, 6,240 rows, 40 geography
identifiers, 156 weeks, seed 2026 and final 13-week holdout (training through
2023-10-16; holdout 2023-10-23 to 2024-01-15). The archived primary manifest does
not contain the canonical panel SHA-256. Therefore an otherwise exact match is
explicitly labelled `warning_primary_hash_unavailable`, not an unqualified
fingerprint match. Any mismatch in source identity, panel dimensions/geography IDs,
date range, holdout boundaries or seed is labelled `blocked_mismatch`. The standard
profile is also required for a like-for-like sensitivity comparison.

The verified primary artifact reported Meridian `Status.PASS` with a goodness-of-fit
REVIEW; max rank-normalized R-hat was 1.05, 288 of 749 defined parameters exceeded
1.01, and 62 of 4,000 retained draws were divergent (1.55%). These remain visible
comparison context; the health label alone is not treated as model-use approval or
convergence success.


### Primary reference correction

The comparison reference is the inspected primary standard model artifact,
workflow run [#47153434057](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057),
on primary runtime commit `d0ceb44aeeaad9e49af60d52ee183b9c61a8c5fc`. Its complete archived
`run_manifest.json` confirms the pinned source commit/blob, all 6,240 panel rows,
40 geographies, 156 weeks, and the final 13-week temporal holdout. It used Meridian
2.2.2, standard profile (4 chains, 1,000 adaptation, 500 burn-in, 1,000 retained
draws per chain, 500 prior draws), seed 2026, geometric adstock, Hill saturation,
ROI prior and max lag 8. The archived artifact does not contain a canonical panel
SHA-256; the versioned panel fingerprint is therefore reported as a candidate
with an explicit `warning_primary_hash_unavailable` until the primary runner
publishes the same fingerprint.

The actual primary artifact reported Meridian health `Status.PASS` (score 99.1261)
with a goodness-of-fit REVIEW; max rank-normalized R-hat 1.05 (288/749 defined
parameters above 1.01), and 62 divergences (1.55%). Geo-level holdout R-squared was
0.690781, but national holdout R-squared was -4.875208. These are context only;
neither the Meridian PASS label nor predictive results imply causal validity or
approval for decisions.
