# Causal falsification and negative-control tests

## Purpose and boundary

This module challenges whether apparent paid-media effectiveness could be associated
with future allocation, demand anticipation, reverse targeting or spurious temporal
structure. It is an independent econometric diagnostic. It does not rerun or extend the
Meridian specification-sensitivity matrix and does not modify the primary Meridian
model, baseline regression, sensitivity analysis, allocation, governance or reporting
implementations.

The input project panel is simulated. These procedures can reveal warning signals
under the stated regression design; they cannot establish conditional exchangeability,
prove causal validity, or substitute for genuine experiments or credible
quasi-experimental evidence.

## Common data and holdout rules

The runner first validates a balanced, duplicate-free weekly geography panel. It
defines the final holdout_weeks dates as the holdout and slices them away before
creating media leads, building the placebo statistic or generating any circular
shifts. The final holdout is not passed into either diagnostic.

Both tests use the same training period and the following outcome/nuisance structure:

- Outcome: log(1 + conversions per 1,000 residents).
- Paid-media activity: log(1 + spend per 1,000 residents).
- Supplied controls: competitor sales and sentiment score.
- Supplied non-media treatment: promotion.
- Geography fixed effects.
- Calendar-week fixed effects.

There is no imputation. Missing or non-finite training values in the outcome,
population, controls, promotion or spend make the relevant run not assessable.
Missing impression values prevent the paired circular-shift test but do not prevent
the spend-only lead test. Invalid, duplicated, unbalanced or non-weekly panel keys
make both diagnostics not assessable.

## Test 1: Future-media lead placebo

### Specification

For each of the five paid channels, construct spend leads at 1, 4 and 8 weeks. A
future-media lead for geography g and week t is:

    lead_spend[g,t,h] = log(1 + 1,000 * spend[g,t+h] / population[g,t+h])

The future values are obtained with a within-geography shift and checked against the
exact expected calendar date. A lead is missing if its source date is not exactly h
weeks ahead. Because lead construction receives only the training frame, a current KPI
observation is retained only when every requested future media value also lies inside
the training period.

The regression is:

    log(1 + 1,000 * conversions[g,t] / population[g,t])
        = controls[g,t]
        + promotion[g,t]
        + geography fixed effects
        + calendar-week fixed effects
        + all channel x lead-horizon terms
        + error[g,t]

Standard errors are clustered by geography. Coefficient-level output contains the
estimated association, cluster-robust standard error, 95% confidence interval and
p-value. A robust Wald chi-square test jointly tests all future-lead terms. Separate
three-horizon Wald tests are calculated per channel, with Benjamini-Hochberg
adjustment across the five channel-level tests. Channel flags use the adjusted
q-value and the configured alpha.

At least 10 geographies are required for the clustered lead inference. Designs with
insufficient residual degrees of freedom or exact rank deficiency are reported as
not assessable rather than silently simplified.

### Interpretation

A significant future-media lead means future spend is conditionally associated with
the current KPI under the specified controls and fixed effects. That is a warning
compatible with reverse targeting, demand anticipation or omitted temporal
confounding. It does not by itself prove reverse causality or invalidate the primary
MMM. A non-significant test means only that this test did not detect the specified
relationship.

## Test 2: Within-geography temporal circular-shift placebo

### Predeclared statistic

Before generating placebo replications, the observed statistic is fixed as the
incremental in-sample partial R-squared from the five contemporaneous paid-spend
predictors after residualising both outcome and spend on:

- Supplied controls and promotion.
- Geography fixed effects.
- Calendar-week fixed effects.

This measures the additional in-sample association of the paid-spend panel after the
nuisance design. It is not chosen or changed based on the observed result.

### Circular-shift design

For each replication:

1. Sample one circular offset independently for each geography.
2. Within a geography, apply that exact same offset to every channel's spend and
   impression time series. Spend/impression pairing and relative alignment across
   paid channels are therefore preserved.
3. Keep KPI, population, supplied controls, promotion, geography labels and calendar
   dates unchanged.
4. Recompute the predeclared partial R-squared statistic against the shifted spend
   panel.

The configured carryover window defaults to eight weeks. An admissible offset k for
a training series of n weeks must satisfy:

    min(k, n - k) > carryover_weeks

The condition is based on the shortest circular distance, not merely the raw positive
offset, so offsets that wrap around to a short shift are excluded. If no admissible
offset exists, the placebo test is not assessable.

The random seed, requested/completed replication count, admissible offsets and exact
per-geography offsets for every replication are recorded. The empirical upper-tail
probability is:

    (1 + count(placebo_statistic >= observed_statistic))
        / (1 + number_of_placebo_replications)

The default is 500 replications and seed 2026. A small replication count is suitable
only for plumbing checks; the attainable empirical p-value resolution is 1/(B+1).

### Interpretation

An observed statistic in the extreme upper tail relative to shifted panels is a
potential falsification warning: the time alignment of media and KPI may matter more
than would be expected under these circular shifts. The shifts are a diagnostic
negative-control construction, not randomized treatment assignment. Circular
shifts can also alter seasonal alignment and rely on a cyclical boundary assumption;
the output must be interpreted with those limitations in mind.

## Status vocabulary

Each diagnostic independently reports one of:

- no_detectable_placebo_relationship: the test ran and did not cross its predeclared
  warning threshold.
- potential_falsification_warning: the future-lead joint test or empirical
  circular-shift tail probability crossed alpha.
- not_assessable: insufficient history/geographies, missing required fields or
  values, invalid panel structure, no admissible offset, or an unidentifiable
  regression design prevented a valid test.

The combined status is a warning if either diagnostic warns, no-detectable only if
both completed without a warning, and not-assessable otherwise. No status is a
certificate of causal validity.

## Outputs

The command writes these files to the requested output directory:

- falsification_results.json: common panel/holdout metadata, test specifications,
  run status, joint tests, empirical probability and evidence limitations.
- falsification_lead_tests.csv: channel/horizon coefficients, standard errors,
  confidence intervals, term p-values and channel-level adjusted joint tests.
- falsification_placebo_distribution.csv: one row per placebo replication,
  partial R-squared, effective media rank and exact offset mapping.
- falsification_report.md: run-specific methodology, results, status and caveats.

## Run instructions

Install the normal project dependencies (no Meridian/JAX extra is needed):

    python -m pip install -e ".[dev]"

Run the pinned panel with the default 13-week holdout, eight-week carryover window,
500 shifts and seed 2026:

    python -m mmm_decision_lab.falsification

For a quicker deterministic plumbing run:

    python -m mmm_decision_lab.falsification --replications 25 --seed 2026

Override the output directory, holdout, carryover, replication count, seed or alpha
with the corresponding command-line arguments. Keep them fixed when comparing
results.

## Validation

The unit tests use deterministic synthetic panels with known future-media dependence.
They cover within-geo lead construction, training/holdout separation, detection of a
deliberately constructed lead association, common spend/impression shifts,
reproducibility, empirical-tail arithmetic, insufficient history and missing-value
handling. They do not run Meridian MCMC.


## Inference degrees of freedom and lineage

The lead regression is not silently simplified when the design is underidentified.
Before fitting, the full nuisance-plus-lead matrix must be finite, full column rank
and leave more than the predeclared five residual degrees of freedom. The results
record observations, model parameter count, residual degrees of freedom and the
number of geography clusters. Covariance-rank degrees of freedom are also reported
for the joint Wald tests. Standard errors use the geography-clustered covariance
with the finite-sample correction; coefficient intervals use the fitted cluster
covariance. The global all-leads test is one predeclared omnibus test. The five
channel-level three-horizon joint tests are treated as one family and adjusted with
Benjamini-Hochberg; individual coefficient p-values are descriptive and are not
separately used to flag channels.

Each run records the canonical panel SHA-256, exact fingerprint columns and version,
source data commit and source CSV Git blob SHA-1, row count, sorted geography IDs
and count, number of weeks and date range. The fingerprint implementation is shared
with sensitivity analysis. It sorts lexicographically by geography and then by
calendar date, serializes dates as `YYYY-MM-DD`, normalizes numeric fields to
IEEE-754 float64 rendered with `.17g`, and hashes a compact UTF-8 JSON header and
one compact JSON array per row, LF terminated. Only
`mmm_decision_lab.config.REQUIRED_COLUMNS` are fingerprinted, in declared order;
extra columns and input row order do not affect the result.

The primary comparison uses standard Meridian run
#47153434057 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057),
its pinned source commit/blob, panel dimensions/geography IDs, date range, 13-week
holdout and seed 2026. That older primary manifest did not include the canonical
panel SHA-256, so otherwise matching provenance is explicitly a
`warning_primary_hash_unavailable`. A known source, row, geography, date, holdout
or seed mismatch is `blocked_mismatch`; it is not ignored. Sensitivity and
falsification must additionally have identical canonical panel hashes to pass the
cross-workstream comparison.

The standard sensitivity workflow runs the seven scenarios at the standard
four-chain profile (1,000 adaptation, 500 burn-in, 1,000 retained draws per chain,
500 prior draws; seed 2026), plus this falsification suite with leads 1/4/8 weeks,
500 circular-shift replications and an eight-week carryover horizon. Each scenario
runs independently so failure of one does not erase the other six. The aggregation
step preserves complete, partial and failed classifications and blocks integration
when panel fingerprints differ.


## Primary model reference and interpretation

The comparison reference is the inspected standard primary model artifact,
workflow run #47153434057 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057),
from runtime commit `d0ceb44aeeaad9e49af60d52ee183b9c61a8c5fc`. Its archived run
manifest confirms the pinned Google Meridian source commit and raw-file Git blob,
6,240 rows, 40 geographies, 156 weeks, and final 13-week holdout (training through
2023-10-16; holdout 2023-10-23 to 2024-01-15). It used Meridian 2.2.2, the standard
four-chain profile (1,000 adaptation, 500 burn-in, 1,000 retained draws per chain,
500 prior draws), seed 2026, geometric adstock, Hill saturation, ROI prior and
8-week max lag. No canonical panel SHA-256 was recorded in that primary artifact;
matching source and panel metadata is therefore `warning_primary_hash_unavailable`,
not a direct hash-to-hash match.

The primary artifact reported Meridian `Status.PASS` with a goodness-of-fit REVIEW,
max R-hat 1.05 (288/749 defined parameters above 1.01), and 62 divergences (1.55%).
Geo holdout R-squared was 0.690781, while national holdout R-squared was -4.875208.
Those diagnostics and predictive metrics are context, not model approval or causal
evidence. No separate post-fit review-runner branch is used by the
integrated review; this comparison uses the archived primary standard model fit.


## Observed falsification run

Pinned-panel workflow run #47166989024 completed the existing lead and circular-shift
diagnostics. The observed combined diagnostic status was
`potential_falsification_warning`. The lead omnibus test reported Wald chi-square
35.83 on 15 degrees of freedom (p = 0.00187); no individual channel passed the
five-channel Benjamini-Hochberg adjustment. The circular-shift placebo reported an
observed partial R-squared of 0.000678 and empirical p = 0.6088 over 500
replications. The original output files and warning are retained as produced.

A significant future-media lead relationship is compatible with reverse targeting,
anticipatory demand or omitted temporal confounding. It does not independently
prove or disprove causal validity. It is not a license to alter the predeclared
alpha, omit the result or rewrite the p-values.


## Independent causal falsification review (5 December 2026)

The current pinned-panel evidence is run #47414190377 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377), artifact #15894617255 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377/artifacts/15894617255). The independent review and supporting evidence are in CAUSAL_FALSIFICATION_REVIEW.md (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/reports/CAUSAL_FALSIFICATION_REVIEW.md), `falsification_review.json` and the three supporting CSV files.

- Preserve the original future-media lead result: Wald chi-square 35.8312869 on 15 df, p=0.00186959395; 5,400 observations, 40 geography clusters; no individual channel passed BH (Channel3 raw p=0.0222384, BH q=0.111192).
- Preserve the original circular-shift result: observed partial R-squared 0.0006779361; empirical p=0.6087824; 500 replications, seed 2026; admissible offsets 9-134 with minimum circular distance 9 weeks.
- The 13-week holdout remains excluded. The original analysis code and declared diagnostic are not modified.
- A finite-cluster F-reference approximation yields omnibus p=0.0147571; this is a sensitivity-only calculation, not a wild-cluster bootstrap or replacement test. The warning remains.
- Supplemental evidence shows within-geo spend variation dominates, pairwise two-way-demeaned channel spend correlations are 0.133-0.347, and spend is strongly month-patterned. Raw within-geo lead correlations are small and mixed in sign. These summaries do not identify a cause.
- Reverse targeting, demand anticipation, omitted geo-time confounding, cross-channel planning and weekly measurement timing remain plausible but not distinguishable with the supplied simulated panel.

Verdict: The warning remains. The explanation is clearer.. Keep `NO_EXPERIMENTS_AVAILABLE` and `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`.


## Clarification on the finite-cluster reference sensitivity

The `F(q, G-1)` reference calculations reported in `reports/CAUSAL_FALSIFICATION_REVIEW.md` and `reports/cluster_reference_sensitivity.csv` are post-hoc exploratory sensitivities, not predeclared confirmatory tests. They retain the original Wald statistic and are shown only to illustrate reference-distribution sensitivity. They do not replace the predeclared chi-square specification or change its warning status. A future confirmatory wild-cluster-bootstrap diagnostic must have its hypothesis, design, assumptions and decision rule registered before examining its results.
