# Independent budget-allocation review

## Purpose and boundary

`mmm_decision_lab.allocation_review` is an independent post-optimizer audit of
Google Meridian's exported allocation tables. It consumes `budget_nonoptimized.csv`
and `budget_optimized.csv`; it does not fit a model, replace Meridian's optimizer,
modify model inputs, or invent expected returns. It emits a JSON assessment with
channel-level spend/share changes, constraint results, historical-support evidence,
ROI/mROI direction checks, uncertainty flags and explicit limitations.

A feasible allocation is not automatically a sound business recommendation. The
result is an audit aid, not approval, formal model validation, or investment advice.

## Inputs and Meridian export contract

The implementation follows the exports written by `meridian_model.run_meridian`:

| Input | Purpose | Expected contents |
|---|---|---|
| `budget_nonoptimized.csv` | Baseline spend and baseline ROI/mROI point estimates | Meridian xarray dataframe export with `channel`, `spend` and normally `roi`, `mroi` |
| `budget_optimized.csv` | Proposed spend and posterior return summaries at the selected spend vector | Meridian xarray dataframe export with channel, metric, spend, incremental_outcome, roi and mroi; metric labels include mean, median, ci_lo and ci_hi |
| `analyzer_summary_metrics.csv` | Posterior uncertainty | Meridian xarray export with `channel`, `metric`, `distribution`, `roi`, `mroi`; metric labels include `mean`, `median`, `ci_low`, `ci_high` (older `ci_lo`/`ci_hi` aliases are accepted) |
| historical panel (optional, recommended) | Observed spend support | Pre-holdout geo-week data with `time` and `ChannelN_spend` fields, or long `time`, `channel`, `spend` fields |

The analyzer summary is preferred for uncertainty because the model pipeline saves
it as a structured xarray table. The formatted `channel_summary.csv` can be supplied
as a fallback, but formatted cells are parsed best-effort. The two budget CSVs are
expected to have one spend row per paid channel after selecting the posterior mean
when summary dimensions are present.

## Checks and thresholds

### Fixed total budget

The optimized total is compared with the nonoptimized total. The default allowed
relative difference is 0.5%:

`abs(optimized_total - baseline_total) <= 0.005 * baseline_total`

The tolerance is configurable. The JSON includes both totals, the absolute and
relative difference, and the pass/fail result.

### Channel constraints

Meridian's default fixed-budget setting constrains each channel to 70%-130% of its
nonoptimized spend. The module defaults to a 0.30 fractional lower and upper shift,
matching `run_meridian(spend_constraint=0.30)`. For a channel with baseline spend
`b`, lower shift `l` and upper shift `u`, the allowed interval is:

`[b * (1 - l), b * (1 + u)]`

Meridian 2.2.2 rounds these channel bounds to the discrete optimizer grid before
trimming its spend grid. This audit mirrors that behavior using the default
`gtol=0.0001`: it applies Meridian's `get_round_factor(total_budget, gtol)` rule
and rounds each raw bound to the resulting decimal precision. The JSON records the
raw bound, rounded bound, rounding unit and round factor. For example, with a total
budget of 198.7 million, the default grid step is 100,000; a nominal 13.78 million
upper bound is rounded to 13.8 million before feasibility is checked.

The grid precision is configurable through `meridian_grid_gtol` in the Python API
or `--meridian-grid-gtol` in the CLI. Pass the same `gtol` used to create the
Meridian optimization grid if it differs from the 2.2.2 default. Scalar or
channel-specific spend limits are accepted; the audit does not infer different
limits from CSV metadata.

### Spend shares

For each channel, the assessment reports baseline and optimized spend, absolute and
percentage spend change, baseline and optimized spend share, and the share change in
percentage points.

### Historical support and extrapolation

Supply the same pre-holdout optimization window used by Meridian. The audit sums
geo-level spend within each week, then compares `optimized channel total / number of
weeks` with that channel's observed distribution of weekly national spend. It records
minimum, configured lower quantile (default 5th percentile), median, configured upper quantile (default 95th percentile), maximum and mean weekly spend.

A proposed weekly average outside the observed minimum/maximum is flagged as outside
observed support. A proposed value inside the observed range but outside the configured central quantile interval (default 5th-95th percentile) is flagged as outside central support. These are empirical
screening checks, not proof that a spend level is supported by the causal model.

The panel must be filtered to the optimizer's exact start and end dates. The module
accepts `optimization_start` and `optimization_end` to apply inclusive date filters.
If no panel is supplied, coverage is explicitly marked `not_assessed` and a warning
is emitted for each channel. If the supplied panel does not reconcile to the baseline
Meridian spend, a per-channel period/aggregation warning is emitted.

### ROI and marginal ROI direction

The module first compares the baseline marginal ROI of channels receiving more spend
with the baseline marginal ROI of the channels funding those increases. The comparison
is weighted by the absolute amount of each channel's spend change. Receiving channels
should have stronger baseline marginal return than funding channels for the direction
of the shift to have point-estimate support. This is a screening comparison, not a
joint-posterior test or causal conclusion.

The two budget tables' ROI/mROI point estimates are also reported. As a within-channel
check, a proposed spend increase should not normally result in an increase in mROI,
and a proposed cut should not normally result in a decrease in mROI, given diminishing
returns. Counter-direction changes are flagged for response-curve and time-window
review.

### Credible intervals and uncertainty

Posterior ROI and mROI means and interval endpoints are read from
`analyzer_summary_metrics.csv`. An interval crossing zero or an interval width at least
as large as the absolute posterior mean is flagged. Missing mean or interval values
are reported as missing evidence, not silently treated as certainty.

The optimized budget export contains posterior intervals for incremental
outcome, ROI and mROI conditional on the selected spend vector. The audit now reads
these intervals separately from the baseline channel intervals in
analyzer_summary_metrics.csv.

The spend values are fixed across the optimized export's mean and interval rows.
Therefore the export by itself does not provide a posterior distribution over
optimized channel spend or allocation shares. It contains neither draw-by-draw
optimized spend vectors nor their joint dependence. The separate draw-level
routine below reconstructs that analysis from the saved posterior. Return
intervals at a fixed selected spend are not a substitute for uncertainty in the
re-optimized allocation.


## Audit-only alternative scenarios

The assessment includes:

1. `meridian_fixed_budget_default_constraints`: checks the proposal against the
   supplied default constraints and fixed total.
2. `tighter_15_percent_constraints`: checks whether the existing proposal is feasible
   under ±15% channel limits.
3. `wider_50_percent_constraints`: checks whether the existing proposal is feasible
   under ±50% channel limits.
4. `equal_weight_assumption`: allocates the fixed total equally across channels and
   tests feasibility against the supplied default bounds.

Callers may add named allocation assumptions through `allocation_scenarios`, with
channel shares that sum to one. These are feasibility/sensitivity checks only: they
do not rerun Meridian, estimate response, or attach expected returns. To obtain an
optimized solution under tighter/wider limits or a different baseline allocation,
rerun Meridian's native `BudgetOptimizer` with those scenario inputs, export the new
CSV tables, and audit each result. This preserves Meridian as the only optimizer.

## Running the review

After a Meridian run, the following command creates a machine-readable JSON file:

```bash
python -m mmm_decision_lab.allocation_review \
  --nonoptimized artifacts/budget_nonoptimized.csv \
  --optimized artifacts/budget_optimized.csv \
  --historical-panel data/geo_all_channels.csv \
  --summary-metrics artifacts/analyzer_summary_metrics.csv \
  --response-curves artifacts/response_curves.csv \
  --optimization-start 2021-01-25 \
  --optimization-end 2023-10-16 \
  --spend-constraint 0.30 \
  --budget-tolerance 0.005 \
  --meridian-grid-gtol 0.0001 \
  --output artifacts/allocation_assessment.json
```

Adjust the example date range to the exact `optimization_start` and
`optimization_end` recorded in the run manifest for the run being assessed. The
historical input must be the pre-holdout window, not the full source file when it
contains holdout rows. The example file path assumes the pinned source CSV has been
downloaded locally; it is not committed by the repository.

The Python API is also available:

```python
from mmm_decision_lab.allocation_review import audit_allocation

assessment = audit_allocation(
    "artifacts/budget_nonoptimized.csv",
    "artifacts/budget_optimized.csv",
    historical_panel_csv="data/geo_all_channels_train.csv",
    summary_metrics_csv="artifacts/analyzer_summary_metrics.csv",
    response_curves_csv="artifacts/response_curves.csv",
    optimization_start="2021-01-25",
    optimization_end="2023-10-16",
    output_json="artifacts/allocation_assessment.json",
)
```

## Warning schema and interpretation

Every warning includes:

- `channel`: affected channel, or `ALL_PAID_CHANNELS` for a portfolio-level total-budget check;
- `metric`: the check that raised the warning;
- `observed_value`: the measured value or `null` where evidence is absent;
- `reason`: why the observation warrants review;
- `severity`: currently `warning`.

Assessment status is `review_required` when warnings are present. If no automated
flags are raised, status is `no_automated_flags_review_still_required`; it is never
`approved`. Missing historical or uncertainty evidence is surfaced as a warning.

## Limitations

- The source dataset is simulated; observed support is not real advertiser evidence.
- Spend levels outside historical support indicate extrapolation relative to the
  supplied history, not necessarily optimizer infeasibility.
- The review does not validate model health, convergence, causal identification,
  prior sensitivity, or external experimental calibration.
- Draw-level allocation distributions are conditional on the saved posterior and Meridian’s discrete optimization grid. They do not repair failed convergence or prove a global optimum for non-monotonic response draws.
- Equal-weight and custom-share scenarios do not include predicted returns.
- The campaign recommendation gate always declines real campaign allocations for this simulated-data project.


## Optimized posterior returns and allocation uncertainty

The saved budget_optimized.csv is a long-form Meridian export. In the inspected
standard run it contains 20 rows: five paid channels and four statistic rows per
channel (mean, median, ci_lo, ci_hi). The table includes posterior summaries
for incremental outcome, ROI and mROI. The spend value is identical across the
statistic rows for each channel.

This means posterior return intervals are available conditional on one selected
optimizer spend vector. They are not posterior intervals for the spend decision.
The export does not contain the optimized spend vector for every posterior draw,
nor a joint posterior distribution over channel allocation shares. The audit now
extracts the optimized incremental-outcome, ROI and mROI intervals separately from
the baseline analyzer_summary_metrics.csv intervals and verifies that spend is
fixed across their summary rows.

The repository now includes a draw-level routine that runs the same Meridian
2.2.2 discrete optimization search against each aligned joint posterior draw. It
retains the resulting five-channel spend vector and reports channel spend/share
distributions, probabilities of increases or decreases from historical spend,
and joint share correlations. It does not combine independent marginal return
intervals.

## Response-curve support and shape

Pass Meridian's response_curves.csv with --response-curves. The audit interpolates
the expected incremental outcome and 90% interval at each proposed spend, checks
whether the proposed spend lies within the exported response grid, and screens
the curve for decreasing expected response or local increases in marginal response.
It also flags a proposed spend close to the grid boundary, a missing interval, an
interval that crosses zero or an interval width at least as large as the absolute
mean.

These are diagnostics on the exported posterior mean and interval curves. They are
not a new optimizer run and do not establish causal response or posterior allocation
uncertainty. A curve screen without flags is not approval.

## Saved optimizer and response-curve evidence

The saved standard Meridian artifact (workflow run 47525444481) provides a concrete
example of why return uncertainty and allocation uncertainty must remain separate.
Its `budget_optimized.csv` contains posterior return summaries for all
five paid channels at one fixed spend vector. Mean ROI ranges from 1.005 to 1.686,
while the corresponding lower and upper interval bounds range from 0.275 to 0.525
and 1.967 to 2.997 across channels. The intervals are wide relative to their means,
and they come from a fit that failed the registered convergence gate. They are
diagnostic evidence, not decision-grade return estimates.

The saved `response_curves.csv` grid covers each selected channel spend.
The proposed spends are inside every grid and are not within the configured two
percent boundary band. The exported posterior mean curves are increasing over the
grid and do not trigger the finite-difference diminishing-returns shape screen.
However, the interpolated interval width divided by the absolute expected
incremental outcome at the selected spend is:

| Channel | Interval width / absolute expected incremental outcome |
| --- | ---: |
| Channel0 | 1.81 |
| Channel1 | 1.90 |
| Channel2 | 1.53 |
| Channel3 | 1.62 |
| Channel4 | 1.48 |

Every channel therefore exceeds the default width threshold of 1.0. The response
curve review must report `review_required` for all five channels even though
the spend is within-grid and the posterior mean curve has no shape violation. The
wide intervals and the failed convergence gate are material limitations.

## Conditions for declining an allocation

The assessment now includes a fail-closed campaign recommendation gate. For this
simulated-data project the disposition is always DECLINE_REAL_CAMPAIGN_ALLOCATION.
A real campaign recommendation must also be declined if the strict convergence gate
fails or is unavailable, prior sensitivity changes the result materially, held-out
geography prediction is weak or uncertain, response curves are unsupported or
unstable at the proposed spend, draw-level re-optimized allocation uncertainty is
missing, or appropriate experimental calibration is absent.

The gate is intentionally independent of mechanical budget feasibility. Passing the
fixed-total and channel-bound checks cannot override any of these research or
identification limitations.

## Draw-level posterior allocation re-optimization

The fixed-spend `budget_optimized.csv` export cannot supply optimized allocations
for individual posterior draws. The repository now provides a separate, post-fit
routine for the pinned standard AKS artifact. It restores the saved Meridian 2.2.2
protobuf and never samples or refits the model.

Run it from the repository root:

```bash
python scripts/run_draw_level_allocation_robustness.py \
  --artifact-dir artifacts/aks-standard \
  --output-dir artifacts/draw-level-allocation \
  --batch-size 100
```

The routine uses all four chains and all 1,000 retained draws per chain. For each
joint chain/draw it evaluates the channel response grid and calls Meridian’s own
`OptimizationGrid` search with the same training window, fixed total budget,
historical channel-share centre and ±30% channel spend constraints as the saved
standard run. The same chain/draw is retained across all five channels. It does
not multiply independent marginal return intervals.

Before writing evidence, the routine checks that:

- The restored model matches the pinned saved artifact and Meridian version.
- The reconstructed posterior-mean optimizer allocation matches the saved
  `budget_optimized.csv` mean spend vector.
- The mean of the draw-preserving response grids reconciles to Meridian’s
  posterior-mean response grid.
- Every draw contains all paid channels and preserves the rounded fixed budget.
- Every selected spend remains inside its optimizer grid bounds.

The outputs are:

| File | Contents |
|---|---|
| `optimized_allocation_draws.csv` | One row per chain, draw and channel, with spend, share and conditional incremental outcome |
| `allocation_channel_posterior_summary.csv` | Per-channel spend and share means, medians, standard deviations, 90% intervals, and probabilities of spend increases/decreases versus historical spend |
| `allocation_share_correlations.csv` | Joint posterior correlation of optimized channel shares |
| `allocation_scenario_draws.csv` | Draw-level expected incremental outcome at the draw optimizer, posterior-mean allocation and historical allocation, with draw-specific optimizer gains |
| `draw_level_allocation_diagnostics.json` | Grid reconciliation, budget checks, response-shape flags, the probability that the draw optimizer beats the fixed alternatives, and saved convergence status |
| `allocation_assessment.json` | Independent audit with draw-level allocation uncertainty marked assessed |

## Results from the saved posterior

The dedicated draw-level workflow completed successfully in GitHub Actions run
50500409362. Its evidence bundle is artifact 17314737908. The analysis restored
the immutable standard AKS model from run 47525444481 and processed all 4,000
joint chain/draw combinations. The reconstructed posterior-mean allocation
matched the saved optimizer export, and the maximum absolute difference between
the averaged draw-preserving response grid and Meridian's saved posterior-mean
grid was 4.47e-08. The fixed total budget of 198,700,000 spend units was preserved
for every draw. All five channel allocations stayed within their grid bounds.

The table summarizes the optimized spend shares. The 5th and 95th percentiles
are posterior allocation quantiles conditional on this saved fit and the
optimizer assumptions. The increase probability compares draw-level spend with
the historical channel spend used as the optimization baseline.

| Channel | Mean share | Median share | 90% share interval | Probability above historical spend | Probability at upper bound |
|---|---:|---:|---:|---:|---:|
| Channel0 | 19.67% | 21.26% | 12.93%–24.01% | 60.80% | 39.48% |
| Channel1 | 13.55% | 12.53% | 9.91%–18.42% | 41.53% | 22.63% |
| Channel2 | 5.91% | 6.95% | 3.72%–6.95% | 68.05% | 54.75% |
| Channel3 | 34.95% | 33.32% | 28.13%–48.72% | 23.45% | 2.63% |
| Channel4 | 25.91% | 28.38% | 15.30%–28.38% | 82.63% | 65.25% |

Channel-level shares are not independent because they sum to one within every
joint posterior draw. The strongest negative share correlations were Channel4
with Channel3 (-0.60), Channel0 with Channel3 (-0.56), and Channel1 with
Channel3 (-0.38). The correlation matrix is exported separately.

Across aligned draws, the draw-specific optimizer's expected incremental
outcome averaged 257.29 million units, compared with 251.32 million at the
single posterior-mean optimizer allocation and 245.29 million at the historical
allocation. The mean draw-specific optimizer gain was 5.97 million units over
the posterior-mean allocation and 12.00 million units over the historical
allocation. The draw-specific optimizer had a higher conditional objective in
all 4,000 draws than either fixed alternative.

This is an oracle sensitivity comparison: each optimizer is given the
corresponding true parameter draw from the posterior. A real decision-maker
does not know that draw. These figures are therefore not the expected lift
from deploying a policy and must not be used as campaign forecasts or as
evidence that the optimizer will realize the reported gains.

No draw showed a non-monotonic channel response curve over the evaluated spend
grid. This removes one specific warning for Meridian's greedy search; it does
not prove that the search found a global optimum under every draw or validate
the fitted response model.

The saved model still fails the registered convergence gate, with 94 divergent
transitions and maximum rank-normalized R-hat of 1.0715. The allocation
distribution is formally assessed as a calculation, but it remains conditional
on an inadequately converged posterior. The campaign recommendation gate
therefore remains `DECLINE_REAL_CAMPAIGN_ALLOCATION`.

The per-draw optimizer uses Meridian’s grid-based greedy marginal-ROI search.
Meridian warns that this search may not find a global optimum when a channel
response curve is non-monotonic. The routine records how many posterior draws
contain such curves. Those draws need additional review rather than being
presented as certified global optima.

The draw-specific optimizer outcome is an oracle sensitivity comparison: it shows
what the model’s optimizer selects when conditioned on each parameter draw. It
is not an implementable policy because the true parameter draw is unknown when a
budget decision is made. It is also not a posterior predictive distribution of
observed conversions or revenue.

The pinned saved standard fit fails its registered convergence gate and has 94
divergent transitions. Therefore the new allocation distributions are conditional
on a model with unresolved sampling diagnostics. They are useful for research into
allocation sensitivity, but they do not make the model decision-grade. The
real-campaign recommendation gate remains
`DECLINE_REAL_CAMPAIGN_ALLOCATION`.