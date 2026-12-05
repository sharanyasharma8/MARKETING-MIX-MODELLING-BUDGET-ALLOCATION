# Experiment evidence intake and Meridian ROI-prior calibration

## Purpose and current evidence status

This module provides a controlled intake path for genuine incrementality experiments and a wrapper around the pinned Google Meridian 2.2.2 `CalibrationBuilder` API.

**There are currently no genuine geo-lift, conversion-lift or randomized experiment results in this repository.** Calling the intake functions without an experiment file or DataFrame returns `NO_EXPERIMENTS_AVAILABLE`. This module does not create sample observations, add evidence to the project data directory, or claim that the existing reference MMM has been calibrated.

The implementation is intentionally separate from model fitting. It returns Meridian's calibrated prior objects to the caller; it does not modify `meridian_model.py`, the reference model, a model specification or a fitted model.

## Input contract

Accepted inputs are a Pandas DataFrame or a CSV path. The CSV/DataFrame must contain these columns:

| Column | Type | Meaning |
|---|---|---|
| `experiment_id` | String | Unique, traceable experiment identifier |
| `channel_name` | String | Exact paid-media channel name in Meridian `InputData.media_channel` |
| `point_estimate` | Finite number | Experiment ROI estimate for revenue KPI, or incremental KPI-per-cost (IKPC) estimate for non-revenue KPI |
| `standard_error` | Positive finite number | Standard error for the point estimate |
| `kpi_type` | `revenue` or `non-revenue` | KPI basis of the experiment |
| `total_experiment_spend` | Positive finite number | Typical total spend for the same channel and experiment duration |
| `experiment_start_date` | Date | Inclusive experiment start |
| `experiment_end_date` | Date | Inclusive experiment end |
| `counterfactual_definition` | Text | Plain-language description of the comparison condition |
| `experiment_source` | Text | Traceable source, report identifier or evidence location |
| `design_metadata` | JSON object | Structured relevance metadata described below |

Dates should use ISO `YYYY-MM-DD`. The input is an evidence register, not the raw geo-by-time experiment dataset. Preserve the original experiment report and its provenance separately.

### Required design metadata

The `design_metadata` JSON object should contain:

| Key | Allowed values / form | Purpose |
|---|---|---|
| `counterfactual_type` | `zero_spend`, `non_zero_spend`, `unknown` | Identifies whether the experiment measures average lift against zero spend |
| `channel_isolated` | Boolean | Confirms whether the named channel was isolated from concurrent media changes |
| `media_granularity` | `channel`, `tactic`, `campaign`, `multi_channel`, `unknown` | Describes experiment media scope relative to the modeled channel |
| `experiment_geos` | List of geography IDs | Geography coverage to compare with Meridian's modeled geo set |
| `population_comparability` | `comparable`, `partially_comparable`, `not_comparable`, `unknown` | Describes representativeness of the experimental population |

When experiment geography IDs are unavailable, `geographic_comparability` may be supplied explicitly as `same_model_geographies`, `subset_of_model_geographies`, `different_geographies` or `unknown`. Supplying actual IDs is preferred because the adapter compares them against the Meridian geo coordinates.

The design metadata may contain additional documented fields from the original experiment record. Unknown or missing relevance fields are not silently inferred from the experiment name or source string.

## Validation and readiness states

Use:

```python
from mmm_decision_lab.experiments import assess_experiment_evidence

readiness = assess_experiment_evidence(
    "path/to/experiment_register.csv",
    meridian_input_data,
    max_lag=8,
)
print(readiness.to_dict())
```

The readiness states are:

- `NO_EXPERIMENTS_AVAILABLE`: no DataFrame rows or no source supplied. The Meridian builder is not imported or called.
- `INVALID_EXPERIMENTS`: invalid core data such as an unknown channel, non-finite estimate, non-positive standard error/spend, invalid KPI type, invalid dates, duplicate experiment ID, or statistically significant negative lift.
- `BLOCKED`: the experiment is not compatible with the channel/model or the required counterfactual, channel isolation, geography, population, source or relevance information is missing or incompatible.
- `REVIEW_REQUIRED`: the available evidence has a known relevance concern that can only be resolved through documented independent review (for example campaign-level rather than channel-level media, a subset of model geographies, a partially comparable population, short duration or an experiment older than the 52-week recency half-life).
- `READY_FOR_CALIBRATION`: all records pass core validation and the relevance contract without a review flag.

The audit records the MMM start/end dates, time interval, experiment recency in days/weeks, duration in days and model periods, whether duration spans the configured max-lag window, channel isolation, media granularity, experiment geo coverage, population comparability and the issue/review codes.

A short experiment is not automatically discarded: Meridian applies its own duration adjustment using the supplied adstock settings. The duration screen is a review signal, not a replacement for Meridian's duration adjustment. Similarly, the 52-week recency half-life is documented by Meridian; the adapter reports experiment age and flags older evidence for review.

### Counterfactual safeguard

Meridian's calibration is designed for average incrementality against a **zero-spend counterfactual**. An experiment estimating marginal lift against reduced but non-zero spend measures a different estimand from the MMM's zero-spend counterfactual. Such an experiment is blocked and is never registered with `CalibrationBuilder`. Do not relabel a non-zero control as zero spend to bypass the check.

Missing counterfactual type or definition, channel-isolation information, geography, population comparability, source or design metadata appears in `review_requirements` and blocks calibration until corrected. Known relevance concerns may be cleared only through an explicit `reviewed_experiment_ids` argument. That argument cannot override blocking issues or a non-zero-spend counterfactual.

## Constructing Meridian calibrated priors

Calibration is explicit. After resolving all blocking issues and independently reviewing any flagged experiment, call:

```python
from mmm_decision_lab.experiments import build_calibrated_priors

calibration = build_calibrated_priors(
    "path/to/experiment_register.csv",
    meridian_input_data,
    reviewed_experiment_ids={"<reviewed experiment identifier>"},
    adstock_decay_spec="geometric",
    alpha=0.5,
    max_lag=8,
)

calibrated_priors = calibration.calibrated_priors
# calibrated_priors is Meridian's CalibratedPriors object.
# It is not applied to a model by this function.
```

The adapter uses the exact API in Google Meridian **v2.2.2**:

```python
from meridian.model.calibration.prior_builder import CalibrationBuilder

builder = CalibrationBuilder(
    data=input_data,
    adstock_decay_spec="geometric",
    alpha=0.5,
    max_lag=8,
)

builder.with_incrementality_experiment_result(
    channel_name=channel_name,
    point_estimates=[...],
    standard_errors=[...],
    experiment_kpi_types=[...],
    experiment_total_spends=[...],
    experiment_start_dates=[...],
    experiment_end_dates=[...],
)

calibrated_priors = builder.build()
```

The argument names and ordering are verified against the pinned `v2.2.2` source. The adapter groups records by channel and passes aligned sequences for each experiment. It does not manually transform experiment estimates into LogNormal/Gamma parameters.

Meridian accepts `revenue` and `non_revenue` KPI types. The adapter accepts the user-facing `non-revenue` spelling and normalizes it to Meridian's exact `non_revenue` constant. For revenue-scale ROI priors, Meridian requires `revenue_per_kpi` on `InputData` when a non-revenue incrementality result must be translated. If it is absent, calibration is blocked before calling the builder.

The `CalibrationBuilder` also checks channel membership, spend, date order, KPI compatibility and experiment result validity. Its defaults and the supplied `adstock_decay_spec`, `alpha` and `max_lag` must be consistent with the intended model specification. No calibrated prior is applied automatically to the existing reference model.

## Audit files

Use the readiness result to write machine-readable evidence:

```python
from mmm_decision_lab.experiments import write_calibration_audit

readiness_json, experiment_csv = write_calibration_audit(
    calibration,
    "artifacts/experiment-calibration",
)
```

This produces:

- `calibration_readiness.json`: overall state, counts, model context and per-experiment issue/review records.
- `experiment_audit.csv`: one row per experiment, including flattened relevance fields and issue codes.

No prior distribution object or model is serialized by the audit writer. Preserve the original experiment report, source references and human review decisions with the audit files.

## Tests and evidence controls

The tests use synthetic rows only as test fixtures, explicitly labelled as fixtures. They cover valid and invalid inputs, channel mismatch, KPI conversion prerequisites, non-zero-spend counterfactuals, missing relevance metadata, recency/duration/scope review, CSV intake, audit output and no-experiment behavior. An optional integration test invokes the real `CalibrationBuilder` installed from `google-meridian[schema]==2.2.2`; it remains clearly marked as a synthetic test fixture and is not project evidence.

Install and test:

```bash
python -m pip install -e ".[mmm,dev]"
ruff check src/mmm_decision_lab/experiments.py tests/test_experiments.py
pytest -q
```

The experiment-calibration workflow runs Ruff and the full test suite on Python 3.11 and 3.12 with the pinned Meridian extra installed.

## Limitations

- No genuine experiment results are currently present in this repository; readiness is `NO_EXPERIMENTS_AVAILABLE` until the user supplies them.
- The adapter validates the experiment register and records scope/relevance evidence. It cannot independently prove randomization, absence of contamination, experiment power, compliance, data integrity or causal identification; these require the original experiment design and results to be independently reviewed.
- A campaign-level result may not represent the full modeled channel. A subset-geo or partially comparable population may not transport to the full MMM panel.
- Non-zero-spend marginal-lift estimands are incompatible with the MMM zero-spend counterfactual and are not calibrated by this adapter.
- Prior calibration does not validate the MMM, establish causal validity, guarantee convergence or approve the model for decisions.
