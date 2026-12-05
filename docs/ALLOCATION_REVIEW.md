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
| `budget_optimized.csv` | Proposed spend and optimized ROI/mROI point estimates | Same channel set and spend contract as baseline |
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
relative difference is **0.5%**:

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

Supply the **same pre-holdout optimization window** used by Meridian. The audit sums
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

Important limitation: the currently exported optimizer budget tables contain point
metrics, not draw-level credible intervals for the **optimized** allocation. The audit
therefore uses the available analyzer posterior intervals as baseline channel
uncertainty evidence and clearly states that they are not optimized-scenario intervals.
For a decision-grade stability analysis, export and compare posterior distributions
under each reoptimized scenario rather than treating baseline intervals as such.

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
- Baseline ROI/mROI intervals are not intervals for an optimized allocation.
- Equal-weight and custom-share scenarios do not include predicted returns.
- The review does not automate a business recommendation or approve a budget.
