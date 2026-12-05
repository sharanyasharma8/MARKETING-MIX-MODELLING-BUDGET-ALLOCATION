"""Causal falsification and negative-control diagnostics for the MMM panel.

These tests are deliberately independent of Meridian sampling and the model
specification sensitivity runner. They are diagnostics for reverse targeting,
anticipatory demand and spurious temporal association; they do not establish
causal validity.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import chi2

from mmm_decision_lab.config import (
    CONTROL_COLUMNS,
    DEFAULT_HOLDOUT_WEEKS,
    DEFAULT_MAX_LAG_WEEKS,
    GEO_COLUMN,
    KPI_COLUMN,
    MEDIA_COLUMNS,
    NON_MEDIA_TREATMENTS,
    POPULATION_COLUMN,
    SPEND_COLUMNS,
    TIME_COLUMN,
)
from mmm_decision_lab.provenance import (
    build_primary_model_comparison,
    canonical_panel_provenance,
)

DEFAULT_LEAD_HORIZONS = (1, 4, 8)
DEFAULT_PLACEBO_REPLICATIONS = 500
DEFAULT_SEED = 2026
DEFAULT_ALPHA = 0.05
CONFIDENCE_LEVEL = 0.95
MIN_GEOGRAPHIES_FOR_CLUSTERED_INFERENCE = 10
MIN_RESIDUAL_DEGREES_OF_FREEDOM = 5

_LEAD_CORE_COLUMNS = (
    GEO_COLUMN,
    TIME_COLUMN,
    KPI_COLUMN,
    POPULATION_COLUMN,
    *CONTROL_COLUMNS,
    *NON_MEDIA_TREATMENTS,
    *SPEND_COLUMNS,
)
_PLACEBO_MEDIA_COLUMNS = (*SPEND_COLUMNS, *MEDIA_COLUMNS)


def _empty_lead_results() -> pd.DataFrame:
    return pd.DataFrame(
        columns=[
            "channel", "horizon_weeks", "term", "coefficient", "standard_error",
            "ci_lower_95", "ci_upper_95", "p_value", "channel_joint_wald_chi2",
            "channel_joint_df", "channel_joint_p_value", "channel_joint_q_value",
            "potential_placebo_relationship", "n_observations", "n_geographies",
            "analysis_start", "analysis_end", "training_start", "training_end",
            "holdout_start", "holdout_end",
        ]
    )


def _not_assessable(reason: str, **details: Any) -> dict[str, Any]:
    return {"status": "not_assessable", "reason": reason, **details}


def _prepare_training_panel(
    frame: pd.DataFrame, holdout_weeks: int
) -> tuple[pd.DataFrame | None, dict[str, Any], str | None]:
    """Validate the balanced weekly panel and return training rows only."""
    metadata: dict[str, Any] = {
        "holdout_weeks": holdout_weeks,
        "holdout_excluded_from_diagnostics": True,
    }
    missing_columns = sorted(set(_LEAD_CORE_COLUMNS) - set(frame.columns))
    if missing_columns:
        return None, metadata, f"Missing required columns: {missing_columns}"
    if frame.empty:
        return None, metadata, "The input panel is empty."

    data = frame.copy()
    data[TIME_COLUMN] = pd.to_datetime(data[TIME_COLUMN], errors="coerce")
    if data[[GEO_COLUMN, TIME_COLUMN]].isna().any().any():
        return None, metadata, "Geography and weekly time keys must be present and parseable."
    if data.duplicated([GEO_COLUMN, TIME_COLUMN]).any():
        return None, metadata, "Duplicate geography-week observations are not assessable."

    dates = pd.DatetimeIndex(sorted(data[TIME_COLUMN].unique()))
    if len(dates) < 2 or not np.all(
        np.diff(dates.values).astype("timedelta64[D]") == np.timedelta64(7, "D")
    ):
        return None, metadata, "A consecutive weekly time index is required for temporal placebos."

    geographies = sorted(data[GEO_COLUMN].astype(str).unique().tolist())
    expected_dates = set(dates)
    for geography in geographies:
        observed_dates = set(data.loc[data[GEO_COLUMN].astype(str) == geography, TIME_COLUMN])
        if observed_dates != expected_dates:
            return (
                None,
                metadata,
                f"The panel is unbalanced: geography {geography!r} does not cover every week.",
            )

    if holdout_weeks < 1:
        return None, metadata, "holdout_weeks must be at least 1."
    if len(dates) <= holdout_weeks:
        return None, metadata, (
            f"holdout_weeks={holdout_weeks} must be shorter than the {len(dates)} observed weeks."
        )

    training_dates = dates[:-holdout_weeks]
    holdout_dates = dates[-holdout_weeks:]
    training = (
        data.loc[data[TIME_COLUMN].isin(training_dates)]
        .sort_values([GEO_COLUMN, TIME_COLUMN])
        .reset_index(drop=True)
    )

    metadata.update(
        {
            "rows_in_training_panel": int(len(training)),
            "geographies": geographies,
            "n_geographies": len(geographies),
            "weeks_in_full_panel": len(dates),
            "training_start": training_dates[0].date().isoformat(),
            "training_end": training_dates[-1].date().isoformat(),
            "holdout_start": holdout_dates[0].date().isoformat(),
            "holdout_end": holdout_dates[-1].date().isoformat(),
            "full_panel_start": dates[0].date().isoformat(),
            "full_panel_end": dates[-1].date().isoformat(),
        }
    )

    # Numeric coercion is explicit. Missing/non-finite training data are not imputed.
    numeric_columns = [
        KPI_COLUMN, POPULATION_COLUMN, *CONTROL_COLUMNS, *NON_MEDIA_TREATMENTS, *SPEND_COLUMNS
    ]
    for column in numeric_columns:
        training[column] = pd.to_numeric(training[column], errors="coerce")
    invalid = ~np.isfinite(training[numeric_columns].to_numpy(dtype=float))
    missing_rows = int(np.any(invalid, axis=1).sum())
    metadata["training_rows_with_missing_or_non_finite_core_values"] = missing_rows
    metadata["training_missing_core_cells"] = int(invalid.sum())
    if missing_rows:
        return None, metadata, (
            "Training observations contain missing or non-finite KPI, population, control, "
            "treatment or paid-media spend values. No imputation is performed."
        )
    if (training[POPULATION_COLUMN] <= 0).any():
        return None, metadata, "Population must be strictly positive in the training period."
    if (training[KPI_COLUMN] < 0).any() or (training[list(SPEND_COLUMNS)] < 0).any().any():
        return None, metadata, "KPI and paid-media spend must be non-negative."

    return training, metadata, None


def _outcome(frame: pd.DataFrame) -> np.ndarray:
    """Use log conversions per 1,000 residents as the response scale."""
    per_capita = (
        frame[KPI_COLUMN].to_numpy(dtype=float)
        / frame[POPULATION_COLUMN].to_numpy(dtype=float)
        * 1000.0
    )
    return np.log1p(per_capita)


def _build_nuisance_design(frame: pd.DataFrame) -> pd.DataFrame:
    """Construct controls plus geography and calendar-week fixed effects."""
    design = pd.DataFrame(index=frame.index)
    design["intercept"] = 1.0
    for column in (*CONTROL_COLUMNS, *NON_MEDIA_TREATMENTS):
        values = frame[column].to_numpy(dtype=float)
        if np.nanmax(values) - np.nanmin(values) > 1e-12:
            design[column] = values

    geographies = pd.get_dummies(
        frame[GEO_COLUMN].astype(str), prefix="geo", drop_first=True, dtype=float
    )
    dates = pd.get_dummies(
        pd.to_datetime(frame[TIME_COLUMN]).dt.strftime("%Y-%m-%d"),
        prefix="week",
        drop_first=True,
        dtype=float,
    )
    geographies.index = frame.index
    dates.index = frame.index
    return pd.concat([design, geographies, dates], axis=1)


def _design_is_assessable(design: pd.DataFrame) -> str | None:
    matrix = design.to_numpy(dtype=float)
    if not np.isfinite(matrix).all():
        return "The regression design contains missing or non-finite values."
    if len(matrix) <= matrix.shape[1] + MIN_RESIDUAL_DEGREES_OF_FREEDOM:
        return (
            "Insufficient residual degrees of freedom after controls, geography effects "
            "and week fixed effects."
        )
    if np.linalg.matrix_rank(matrix) < matrix.shape[1]:
        return "The regression design is rank deficient; the requested terms are not separately identified."
    return None


def construct_future_media_leads(
    training_frame: pd.DataFrame,
    horizons: Sequence[int] = DEFAULT_LEAD_HORIZONS,
    spend_columns: Sequence[str] = SPEND_COLUMNS,
) -> pd.DataFrame:
    """Add future paid-spend leads without crossing geography or calendar gaps.

    Each lead is log(1 + future spend per 1,000 future residents). The function
    receives the training frame only; it never has access to holdout observations.
    """
    if not horizons or any(int(horizon) < 1 for horizon in horizons):
        raise ValueError("Lead horizons must be positive integers.")
    missing = sorted(
        {GEO_COLUMN, TIME_COLUMN, POPULATION_COLUMN, *spend_columns}
        - set(training_frame.columns)
    )
    if missing:
        raise ValueError(f"Cannot construct media leads; missing columns: {missing}")

    result = (
        training_frame.sort_values([GEO_COLUMN, TIME_COLUMN]).reset_index(drop=True).copy()
    )
    grouped = result.groupby(GEO_COLUMN, sort=False)
    current_time = pd.to_datetime(result[TIME_COLUMN])
    for horizon in sorted({int(value) for value in horizons}):
        future_time = grouped[TIME_COLUMN].shift(-horizon)
        future_population = grouped[POPULATION_COLUMN].shift(-horizon)
        valid_week = pd.to_datetime(future_time).eq(
            current_time + pd.Timedelta(weeks=horizon)
        )
        for spend_column in spend_columns:
            future_spend = grouped[spend_column].shift(-horizon)
            per_capita = (
                pd.to_numeric(future_spend, errors="coerce")
                / pd.to_numeric(future_population, errors="coerce")
                * 1000.0
            )
            channel = spend_column.removesuffix("_spend")
            name = f"lead__{channel}__{horizon}w"
            result[name] = np.log1p(per_capita).where(valid_week)
    return result


def _wald_test(fitted: Any, parameter_names: Sequence[str]) -> dict[str, Any]:
    """Calculate a robust covariance Wald chi-square test for selected coefficients."""
    names = list(fitted.params.index)
    indices = [names.index(name) for name in parameter_names if name in names]
    if not indices:
        return {"statistic_name": "Wald chi-square", "statistic": None, "df": 0, "p_value": None}

    coefficients = np.asarray(fitted.params, dtype=float)[indices]
    covariance = np.asarray(fitted.cov_params(), dtype=float)[np.ix_(indices, indices)]
    degrees = int(np.linalg.matrix_rank(covariance))
    if degrees < 1:
        return {"statistic_name": "Wald chi-square", "statistic": None, "df": 0, "p_value": None}
    statistic = float(coefficients.T @ np.linalg.pinv(covariance) @ coefficients)
    return {
        "statistic_name": "Wald chi-square",
        "statistic": statistic,
        "df": degrees,
        "p_value": float(chi2.sf(statistic, degrees)),
    }


def _benjamini_hochberg(p_values: Sequence[float]) -> np.ndarray:
    """Return Benjamini-Hochberg adjusted q-values in original order."""
    values = np.asarray(p_values, dtype=float)
    adjusted = np.full(values.shape, np.nan, dtype=float)
    finite_positions = np.flatnonzero(np.isfinite(values))
    if not len(finite_positions):
        return adjusted
    finite_values = values[finite_positions]
    order = np.argsort(finite_values)
    ranked = finite_values[order]
    m = len(ranked)
    q_sorted = np.minimum.accumulate((ranked * m / np.arange(1, m + 1))[::-1])[::-1]
    restored = np.empty(m, dtype=float)
    restored[order] = np.clip(q_sorted, 0.0, 1.0)
    adjusted[finite_positions] = restored
    return adjusted


def run_future_media_lead_test(
    training_frame: pd.DataFrame,
    training_metadata: dict[str, Any],
    horizons: Sequence[int] = DEFAULT_LEAD_HORIZONS,
    alpha: float = DEFAULT_ALPHA,
) -> tuple[dict[str, Any], pd.DataFrame]:
    """Regress current KPI on future spend leads and joint-test all lead coefficients."""
    empty = _empty_lead_results()
    if training_frame.empty:
        return _not_assessable("The training panel is empty."), empty
    geographies = training_frame[GEO_COLUMN].nunique()
    if geographies < MIN_GEOGRAPHIES_FOR_CLUSTERED_INFERENCE:
        return (
            _not_assessable(
                f"Clustered lead inference requires at least "
                f"{MIN_GEOGRAPHIES_FOR_CLUSTERED_INFERENCE} geographies; observed {geographies}.",
                n_geographies=int(geographies),
            ),
            empty,
        )
    if training_frame[TIME_COLUMN].nunique() <= max(horizons) + 1:
        return (
            _not_assessable(
                "Insufficient training history to construct all requested future-media leads.",
                training_weeks=int(training_frame[TIME_COLUMN].nunique()),
                maximum_lead_weeks=int(max(horizons)),
            ),
            empty,
        )

    lead_frame = construct_future_media_leads(training_frame, horizons=horizons)
    lead_columns = [
        f"lead__{channel}__{int(horizon)}w"
        for channel in (column.removesuffix("_spend") for column in SPEND_COLUMNS)
        for horizon in sorted({int(value) for value in horizons})
    ]
    valid = lead_frame[lead_columns].notna().all(axis=1)
    analysis = lead_frame.loc[valid].copy().reset_index(drop=True)
    if analysis.empty:
        return _not_assessable("No rows remain after constructing complete within-training leads."), empty

    nuisance = _build_nuisance_design(analysis)
    design = pd.concat([nuisance, analysis[lead_columns].reset_index(drop=True)], axis=1)
    design_error = _design_is_assessable(design)
    if design_error:
        return (
            _not_assessable(
                design_error,
                n_observations=int(len(analysis)),
                n_geographies=int(analysis[GEO_COLUMN].nunique()),
                analysis_start=pd.Timestamp(analysis[TIME_COLUMN].min()).date().isoformat(),
                analysis_end=pd.Timestamp(analysis[TIME_COLUMN].max()).date().isoformat(),
            ),
            empty,
        )

    try:
        fitted = sm.OLS(_outcome(analysis), design).fit(
            cov_type="cluster",
            cov_kwds={"groups": analysis[GEO_COLUMN].astype(str), "use_correction": True},
            use_t=True,
        )
    except (ValueError, np.linalg.LinAlgError) as exc:
        return _not_assessable(
            f"Cluster-robust lead regression failed: {type(exc).__name__}: {exc}"
        ), empty

    overall_joint = _wald_test(fitted, lead_columns)
    if overall_joint["p_value"] is None:
        return _not_assessable(
            "The joint robust covariance matrix for future-media leads is not estimable.",
            n_observations=int(fitted.nobs),
            overall_joint_test=overall_joint,
        ), empty

    lower = np.asarray(fitted.conf_int(alpha=1.0 - CONFIDENCE_LEVEL), dtype=float)
    params = fitted.params
    standard_errors = fitted.bse
    p_values = fitted.pvalues
    rows: list[dict[str, Any]] = []
    channel_tests: dict[str, dict[str, Any]] = {}
    for spend_column in SPEND_COLUMNS:
        channel = spend_column.removesuffix("_spend")
        channel_terms = [f"lead__{channel}__{int(horizon)}w" for horizon in sorted(set(horizons))]
        joint = _wald_test(fitted, channel_terms)
        channel_tests[channel] = joint
        for horizon in sorted({int(value) for value in horizons}):
            term = f"lead__{channel}__{horizon}w"
            parameter_index = list(params.index).index(term)
            rows.append(
                {
                    "channel": channel,
                    "horizon_weeks": horizon,
                    "term": term,
                    "coefficient": float(params[term]),
                    "standard_error": float(standard_errors[term]),
                    "ci_lower_95": float(lower[parameter_index, 0]),
                    "ci_upper_95": float(lower[parameter_index, 1]),
                    "p_value": float(p_values[term]),
                    "channel_joint_wald_chi2": joint["statistic"],
                    "channel_joint_df": joint["df"],
                    "channel_joint_p_value": joint["p_value"],
                    "n_observations": int(fitted.nobs),
                    "n_geographies": int(geographies),
                    "residual_degrees_of_freedom": float(fitted.df_resid),
                    "model_parameters": int(len(fitted.params)),
                    "cluster_count": int(geographies),
                    "analysis_start": pd.Timestamp(analysis[TIME_COLUMN].min()).date().isoformat(),
                    "analysis_end": pd.Timestamp(analysis[TIME_COLUMN].max()).date().isoformat(),
                    "training_start": training_metadata["training_start"],
                    "training_end": training_metadata["training_end"],
                    "holdout_start": training_metadata["holdout_start"],
                    "holdout_end": training_metadata["holdout_end"],
                }
            )

    result = pd.DataFrame(rows)
    channel_order = list(channel_tests)
    adjusted = _benjamini_hochberg([channel_tests[channel]["p_value"] for channel in channel_order])
    q_values = dict(zip(channel_order, adjusted, strict=True))
    result["channel_joint_q_value"] = result["channel"].map(q_values)
    result["potential_placebo_relationship"] = result["channel_joint_q_value"] < alpha

    flagged_channels = [
        channel for channel in channel_order
        if np.isfinite(q_values[channel]) and q_values[channel] < alpha
    ]
    return (
        {
            "status": (
                "potential_falsification_warning"
                if overall_joint["p_value"] < alpha
                else "no_detectable_placebo_relationship"
            ),
            "method": (
                "OLS of log conversions per 1,000 residents on future log paid spend per "
                "1,000 residents, supplied controls, geography fixed effects and calendar-week "
                "fixed effects; geography-clustered standard errors."
            ),
            "lead_horizons_weeks": sorted({int(value) for value in horizons}),
            "confidence_level": CONFIDENCE_LEVEL,
            "alpha": alpha,
            "joint_test_all_leads": overall_joint,
            "channel_joint_tests": channel_tests,
            "channels_with_potential_placebo_relationship": flagged_channels,
            "multiple_testing_adjustment": "Benjamini-Hochberg across five channel-level joint tests.",
            "n_observations": int(fitted.nobs),
            "n_geographies": int(geographies),
            "residual_degrees_of_freedom": float(fitted.df_resid),
            "model_parameters": int(len(fitted.params)),
            "cluster_count": int(geographies),
            "analysis_start": pd.Timestamp(analysis[TIME_COLUMN].min()).date().isoformat(),
            "analysis_end": pd.Timestamp(analysis[TIME_COLUMN].max()).date().isoformat(),
            "training_start": training_metadata["training_start"],
            "training_end": training_metadata["training_end"],
            "holdout_start": training_metadata["holdout_start"],
            "holdout_end": training_metadata["holdout_end"],
            "holdout_rows_used": 0,
            "lead_rows_excluded_at_training_boundary": int(len(lead_frame) - len(analysis)),
            "standard_errors": "Cluster-robust by geography; confidence intervals are 95%.",
            "interpretation": (
                "Significant future-media leads warn that future allocation is associated "
                "with current KPI after the stated controls and fixed effects. Possible "
                "explanations include reverse targeting, demand anticipation or omitted "
                "temporal confounding; this is not proof of model invalidity."
            ),
        },
        result,
    )


def circular_shift_media_panel(
    training_frame: pd.DataFrame,
    geo_offsets: dict[str, int],
) -> pd.DataFrame:
    """Circularly shift all paid spends and impressions together within each geography."""
    missing = sorted(
        {GEO_COLUMN, TIME_COLUMN, *_PLACEBO_MEDIA_COLUMNS} - set(training_frame.columns)
    )
    if missing:
        raise ValueError(f"Cannot circular-shift media; missing columns: {missing}")

    result = training_frame.sort_values([GEO_COLUMN, TIME_COLUMN]).copy()
    geographies = result[GEO_COLUMN].astype(str).unique().tolist()
    if set(geographies) != set(geo_offsets):
        raise ValueError("Exactly one circular-shift offset must be supplied for each geography.")

    for geography in geographies:
        rows = result.index[result[GEO_COLUMN].astype(str).eq(geography)]
        offset = int(geo_offsets[geography])
        count = len(rows)
        if not 0 <= offset < count:
            raise ValueError(f"Circular-shift offset {offset} is invalid for {geography!r}.")
        for column in _PLACEBO_MEDIA_COLUMNS:
            result.loc[rows, column] = np.roll(
                result.loc[rows, column].to_numpy(copy=True), offset
            )
    return result


def empirical_upper_tail_probability(
    observed_statistic: float,
    placebo_statistics: Sequence[float],
) -> float:
    """Compute the predeclared add-one empirical upper-tail placebo probability."""
    observed = float(observed_statistic)
    values = np.asarray(placebo_statistics, dtype=float)
    if not np.isfinite(observed):
        raise ValueError("The observed statistic must be finite.")
    if values.size == 0 or not np.isfinite(values).all():
        raise ValueError("At least one finite placebo statistic is required.")
    return float((1 + np.count_nonzero(values >= observed)) / (1 + len(values)))


def _partial_r_squared(
    residual_outcome: np.ndarray,
    residual_media: np.ndarray,
) -> tuple[float, int]:
    """Measure incremental in-sample fit from paid spend after nuisance residualisation."""
    baseline_sse = float(residual_outcome @ residual_outcome)
    if baseline_sse <= np.finfo(float).eps:
        raise ValueError("Residual outcome has no variation after controls and fixed effects.")
    coefficients, _, rank, _ = np.linalg.lstsq(residual_media, residual_outcome, rcond=None)
    if rank < 1:
        raise ValueError("Paid-media spend has no residual variation after controls and fixed effects.")
    remaining = residual_outcome - residual_media @ coefficients
    statistic = 1.0 - float(remaining @ remaining) / baseline_sse
    return float(np.clip(statistic, 0.0, 1.0)), int(rank)


def run_temporal_circular_shift_placebo(
    training_frame: pd.DataFrame,
    training_metadata: dict[str, Any],
    carryover_weeks: int = DEFAULT_MAX_LAG_WEEKS,
    replications: int = DEFAULT_PLACEBO_REPLICATIONS,
    seed: int = DEFAULT_SEED,
    alpha: float = DEFAULT_ALPHA,
) -> tuple[dict[str, Any], pd.DataFrame]:
    """Compare observed paid-spend partial R-squared with within-geo circular shifts.

    The statistic is predeclared as the incremental in-sample partial R-squared from
    the five paid-media spend predictors after residualising KPI and spend on the same
    controls, geography fixed effects and calendar-week fixed effects.
    """
    empty = pd.DataFrame(
        columns=[
            "replication", "partial_r_squared", "media_rank", "geo_offsets_json",
            "minimum_offset_weeks", "maximum_offset_weeks", "n_observations",
        ]
    )
    if carryover_weeks < 0:
        return _not_assessable("carryover_weeks must be non-negative."), empty
    if replications < 1:
        return _not_assessable("At least one placebo replication is required."), empty
    missing_media = sorted(set(MEDIA_COLUMNS) - set(training_frame.columns))
    if missing_media:
        return (
            _not_assessable(
                f"Missing paid-media impression columns needed for paired shifts: {missing_media}",
                missing_fields=missing_media,
            ),
            empty,
        )
    if len(training_frame[TIME_COLUMN].unique()) <= 2 * carryover_weeks + 1:
        return (
            _not_assessable(
                "Insufficient training weeks for circular offsets whose circular distance "
                "is strictly greater than the configured carryover window.",
                training_weeks=int(training_frame[TIME_COLUMN].nunique()),
                carryover_weeks=carryover_weeks,
            ),
            empty,
        )

    ordered = training_frame.sort_values([GEO_COLUMN, TIME_COLUMN]).reset_index(drop=True).copy()
    media_numeric = ordered[list(MEDIA_COLUMNS)].apply(pd.to_numeric, errors="coerce")
    media_invalid = ~np.isfinite(media_numeric.to_numpy(dtype=float))
    if media_invalid.any():
        invalid_cells = int(media_invalid.sum())
        return (
            _not_assessable(
                "Missing or non-finite training impressions prevent a like-for-like paired "
                "circular shift; no imputation or replication-specific row deletion is performed.",
                missing_or_non_finite_impression_cells=invalid_cells,
            ),
            empty,
        )

    ordered.loc[:, list(MEDIA_COLUMNS)] = media_numeric.to_numpy(dtype=float)
    weeks = int(ordered[TIME_COLUMN].nunique())
    allowed_offsets = [
        offset for offset in range(1, weeks)
        if min(offset, weeks - offset) > carryover_weeks
    ]
    if not allowed_offsets:
        return _not_assessable(
            "No admissible circular offset exceeds the carryover window.",
            training_weeks=weeks,
            carryover_weeks=carryover_weeks,
        ), empty

    nuisance = _build_nuisance_design(ordered)
    nuisance_error = _design_is_assessable(nuisance)
    if nuisance_error:
        return _not_assessable(nuisance_error), empty

    nuisance_matrix = nuisance.to_numpy(dtype=float)
    left, singular, _ = np.linalg.svd(nuisance_matrix, full_matrices=False)
    tolerance = max(nuisance_matrix.shape) * np.finfo(float).eps * singular.max()
    basis = left[:, singular > tolerance]
    outcome_residual = _outcome(ordered)
    outcome_residual = outcome_residual - basis @ (basis.T @ outcome_residual)

    def media_residuals(source: pd.DataFrame) -> np.ndarray:
        media = np.column_stack(
            [
                np.log1p(
                    source[column].to_numpy(dtype=float)
                    / ordered[POPULATION_COLUMN].to_numpy(dtype=float)
                    * 1000.0
                )
                for column in SPEND_COLUMNS
            ]
        )
        return media - basis @ (basis.T @ media)

    observed_media = media_residuals(ordered)
    try:
        observed_statistic, media_rank = _partial_r_squared(outcome_residual, observed_media)
    except ValueError as exc:
        return _not_assessable(str(exc)), empty

    rng = np.random.default_rng(seed)
    geographies = ordered[GEO_COLUMN].astype(str).unique().tolist()
    records: list[dict[str, Any]] = []
    try:
        for replication in range(1, replications + 1):
            offsets = {
                geography: int(rng.choice(allowed_offsets))
                for geography in geographies
            }
            shifted = circular_shift_media_panel(ordered, offsets)
            shifted_residuals = media_residuals(shifted)
            statistic, rank = _partial_r_squared(outcome_residual, shifted_residuals)
            if rank < 1:
                raise ValueError("A placebo replication has no residual media variation.")
            records.append(
                {
                    "replication": replication,
                    "partial_r_squared": statistic,
                    "media_rank": rank,
                    "geo_offsets_json": json.dumps(offsets, sort_keys=True),
                    "minimum_offset_weeks": min(offsets.values()),
                    "maximum_offset_weeks": max(offsets.values()),
                    "n_observations": int(len(ordered)),
                }
            )
    except (ValueError, np.linalg.LinAlgError) as exc:
        return _not_assessable(
            f"Circular-shift placebo generation failed: {type(exc).__name__}: {exc}",
            requested_replications=replications,
            completed_replications=len(records),
        ), empty

    distribution = pd.DataFrame.from_records(records)
    placebo_values = distribution["partial_r_squared"].to_numpy(dtype=float)
    exceedances = int(np.count_nonzero(placebo_values >= observed_statistic))
    empirical_p = empirical_upper_tail_probability(observed_statistic, placebo_values)
    return (
        {
            "status": (
                "potential_falsification_warning"
                if empirical_p < alpha
                else "no_detectable_placebo_relationship"
            ),
            "method": (
                "Within-geography circular shifts of paid-media spend and impressions, "
                "using one common offset for all five channel pairs within each geography. "
                "KPI, controls, population and calendar dates remain unchanged."
            ),
            "test_statistic": (
                "Incremental in-sample partial R-squared from the five log paid-spend-per-1,000 "
                "residents predictors, after residualising outcome and media on supplied "
                "controls, geography fixed effects and calendar-week fixed effects."
            ),
            "test_statistic_predeclared": True,
            "observed_partial_r_squared": observed_statistic,
            "placebo_mean": float(placebo_values.mean()),
            "placebo_median": float(np.median(placebo_values)),
            "placebo_95th_percentile": float(np.quantile(placebo_values, 0.95)),
            "empirical_upper_tail_probability": empirical_p,
            "placebo_statistics_greater_than_or_equal_to_observed": exceedances,
            "replications_requested": replications,
            "replications_completed": int(len(distribution)),
            "seed": seed,
            "carryover_window_weeks": carryover_weeks,
            "admissible_offsets_weeks": allowed_offsets,
            "minimum_circular_distance_weeks": min(
                min(offset, weeks - offset) for offset in allowed_offsets
            ),
            "maximum_circular_distance_weeks": max(
                min(offset, weeks - offset) for offset in allowed_offsets
            ),
            "media_predictor_rank": media_rank,
            "n_observations": int(len(ordered)),
            "n_geographies": int(len(geographies)),
            "training_start": training_metadata["training_start"],
            "training_end": training_metadata["training_end"],
            "holdout_start": training_metadata["holdout_start"],
            "holdout_end": training_metadata["holdout_end"],
            "holdout_rows_used": 0,
            "alpha": alpha,
            "interpretation": (
                "An observed association unusually large relative to shifted panels is a "
                "falsification warning. The procedure is a diagnostic comparison, not a "
                "randomized experiment or proof of a causal effect."
            ),
        },
        distribution,
    )


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(
        json.dumps(payload, indent=2, default=str, allow_nan=False),
        encoding="utf-8",
    )


def _write_markdown_report(output_dir: Path, results: dict[str, Any]) -> None:
    leads = results["future_media_lead_test"]
    placebo = results["temporal_circular_shift_placebo"]
    panel = results["panel"]
    lines = [
        "# Causal falsification and negative-control summary",
        "",
        f"- Overall assessment: **{results['overall_status']}**",
        f"- Training dates: **{panel.get('training_start', 'not available')} to "
        f"{panel.get('training_end', 'not available')}**",
        f"- Excluded final holdout: **{panel.get('holdout_start', 'not available')} to "
        f"{panel.get('holdout_end', 'not available')}**",
        f"- Geographies: **{panel.get('n_geographies', 'not available')}**",
        f"- Lineage comparison: **{results.get('lineage_status', 'not available')}**",
        f"- Lineage note: {results.get('primary_model_comparison', {}).get('message', 'not available')}",
        f"- Canonical panel SHA-256: **{(results.get('panel_provenance') or {}).get('canonical_panel_sha256', 'not available')}**",
        f"- Source commit / Git blob: **{(results.get('panel_provenance') or {}).get('source_commit', 'not available')} / {(results.get('panel_provenance') or {}).get('source_git_blob_sha1', 'not available')}**",
        f"- Placebo configuration: **{results.get('placebo_replication_count_requested')} requested replications, seed {results.get('random_seed')}, carryover {results.get('carryover_horizon_weeks')} weeks**",
        "",
        "## Test 1  -  Future-media lead placebo",
        "",
        "Current log conversions per 1,000 residents are regressed on future paid-media "
        "spend leads at weeks 1, 4 and 8, alongside supplied controls, geography fixed "
        "effects and calendar-week fixed effects. Standard errors are clustered by "
        "geography; intervals are 95%. A robust Wald test jointly tests all lead terms. "
        "Channel-level joint tests receive Benjamini-Hochberg adjustment across channels.",
        "",
        f"- Status: **{leads.get('status', 'not_assessable')}**",
    ]
    if leads.get("status") == "not_assessable":
        lines.append(f"- Reason: {leads.get('reason', 'not available')}")
    else:
        joint = leads["joint_test_all_leads"]
        lines.extend(
            [
                f"- Joint Wald chi-square: **{joint['statistic']:.4g}** "
                f"(df={joint['df']}, p={joint['p_value']:.4g})",
                f"- Observations: **{leads['n_observations']}** across "
                f"**{leads['n_geographies']} geographies**",
                f"- Analysis dates: **{leads['analysis_start']} to {leads['analysis_end']}**",
                "- Channels with potential placebo relationships: "
                f"**{', '.join(leads['channels_with_potential_placebo_relationship']) or 'None detected'}**",
            ]
        )
    lines.extend(
        [
            "",
            "Coefficient-level estimates and 95% confidence intervals are in "
            "falsification_lead_tests.csv.",
            "",
            "## Test 2  -  Within-geography temporal circular-shift placebo",
            "",
            "A predeclared statistic is used: incremental in-sample partial R-squared from "
            "the five paid-spend predictors after residualising KPI and media on the same "
            "supplied controls, geography fixed effects and calendar-week fixed effects. "
            "For each replication, spend and impression series for all five channels are "
            "circularly shifted together within each geography. KPI, controls, population "
            "and dates remain fixed. Every offset has circular distance strictly greater "
            "than the configured carryover window.",
            "",
            f"- Status: **{placebo.get('status', 'not_assessable')}**",
        ]
    )
    if placebo.get("status") == "not_assessable":
        lines.append(f"- Reason: {placebo.get('reason', 'not available')}")
    else:
        lines.extend(
            [
                f"- Observed partial R-squared: **{placebo['observed_partial_r_squared']:.6g}**",
                f"- Empirical upper-tail probability: **{placebo['empirical_upper_tail_probability']:.4g}**",
                f"- Placebo replications: **{placebo['replications_completed']}** "
                f"(seed={placebo['seed']})",
                f"- Carryover window: **{placebo['carryover_window_weeks']} weeks**",
                f"- Admissible circular offsets: **{placebo['admissible_offsets_weeks']}**",
            ]
        )
    lines.extend(
        [
            "",
            "Placebo statistics and the exact per-geography offsets are in "
            "falsification_placebo_distribution.csv.",
            "",
            "## Interpretation limitations",
            "",
            "- A significant future-media lead is a warning compatible with reverse targeting, "
            "demand anticipation or omitted temporal confounding; it is not automatic proof "
            "that the MMM is invalid.",
            "- Failure to detect a placebo relationship does not establish conditional "
            "exchangeability, correct functional form, absence of confounding or causal validity.",
            "- Circular shifts are temporal negative controls, not randomized treatment assignment. "
            "The panel is simulated and the result is conditional on the supplied controls and "
            "the predeclared statistic.",
            "- Holdout observations are excluded before lead construction and before every "
            "placebo regression. The final holdout is not used in either diagnostic.",
            "",
        ]
    )
    (output_dir / "falsification_report.md").write_text("\n".join(lines), encoding="utf-8")


def run_falsification_checks(
    frame: pd.DataFrame,
    output_dir: str | Path,
    holdout_weeks: int = DEFAULT_HOLDOUT_WEEKS,
    lead_horizons: Sequence[int] = DEFAULT_LEAD_HORIZONS,
    carryover_weeks: int = DEFAULT_MAX_LAG_WEEKS,
    placebo_replications: int = DEFAULT_PLACEBO_REPLICATIONS,
    seed: int = DEFAULT_SEED,
    alpha: float = DEFAULT_ALPHA,
) -> dict[str, Any]:
    """Run both econometric falsification diagnostics and export reproducible artifacts."""
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be between 0 and 1.")
    if not lead_horizons or any(int(value) < 1 for value in lead_horizons):
        raise ValueError("lead_horizons must contain positive integers.")
    if len(set(int(value) for value in lead_horizons)) != len(lead_horizons):
        raise ValueError("lead_horizons must not contain duplicates.")
    if carryover_weeks < 0:
        raise ValueError("carryover_weeks must be non-negative.")
    if placebo_replications < 1:
        raise ValueError("placebo_replications must be at least 1.")

    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    training, panel_metadata, panel_error = _prepare_training_panel(frame, holdout_weeks)

    if panel_error:
        lead_result = _not_assessable(panel_error)
        lead_table = _empty_lead_results()
        placebo_result = _not_assessable(panel_error)
        placebo_table = pd.DataFrame(
            columns=[
                "replication", "partial_r_squared", "media_rank", "geo_offsets_json",
                "minimum_offset_weeks", "maximum_offset_weeks", "n_observations",
            ]
        )
    else:
        assert training is not None
        lead_result, lead_table = run_future_media_lead_test(
            training, panel_metadata, horizons=lead_horizons, alpha=alpha
        )
        placebo_result, placebo_table = run_temporal_circular_shift_placebo(
            training,
            panel_metadata,
            carryover_weeks=carryover_weeks,
            replications=placebo_replications,
            seed=seed,
            alpha=alpha,
        )

    statuses = [lead_result["status"], placebo_result["status"]]
    if "potential_falsification_warning" in statuses:
        diagnostic_status = "potential_falsification_warning"
    elif all(status == "no_detectable_placebo_relationship" for status in statuses):
        diagnostic_status = "no_detectable_placebo_relationship"
    else:
        diagnostic_status = "not_assessable"

    try:
        panel_provenance = canonical_panel_provenance(frame)
        primary_comparison = build_primary_model_comparison(
            panel_provenance,
            holdout_weeks=holdout_weeks,
            training_end=panel_metadata.get("training_end"),
            holdout_start=panel_metadata.get("holdout_start"),
            holdout_end=panel_metadata.get("holdout_end"),
            seed=seed,
            profile_name=None,
        )
    except (TypeError, ValueError) as exc:
        panel_provenance = None
        primary_comparison = {
            "status": "not_assessable",
            "message": f"Canonical panel provenance failed: {type(exc).__name__}: {exc}",
            "checks": [],
            "mismatches": [],
        }

    lineage_status = primary_comparison["status"]
    overall_status = (
        "blocked_lineage_mismatch"
        if lineage_status == "blocked_mismatch"
        else diagnostic_status
    )
    results: dict[str, Any] = {
        "overall_status": overall_status,
        "diagnostic_status": diagnostic_status,
        "analysis": "causal_falsification_and_negative_controls",
        "alpha": alpha,
        "confidence_level": CONFIDENCE_LEVEL,
        "random_seed": seed,
        "placebo_replication_count_requested": placebo_replications,
        "carryover_horizon_weeks": carryover_weeks,
        "lead_horizons_weeks": [int(value) for value in lead_horizons],
        "panel": panel_metadata,
        "panel_provenance": panel_provenance,
        "primary_model_comparison": primary_comparison,
        "lineage_status": lineage_status,
        "future_media_lead_test": lead_result,
        "temporal_circular_shift_placebo": placebo_result,
        "causal_validity_claimed": False,
    }
    lead_table.to_csv(output / "falsification_lead_tests.csv", index=False)
    placebo_table.to_csv(output / "falsification_placebo_distribution.csv", index=False)
    _write_json(output / "falsification_results.json", results)
    _write_markdown_report(output, results)
    return {
        "results": results,
        "lead_tests": lead_table,
        "placebo_distribution": placebo_table,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/raw/geo_all_channels.csv"))
    parser.add_argument(
        "--parquet-cache",
        type=Path,
        default=Path("data/processed/meridian_panel.parquet"),
    )
    parser.add_argument("--output", type=Path, default=Path("artifacts/falsification"))
    parser.add_argument("--holdout-weeks", type=int, default=DEFAULT_HOLDOUT_WEEKS)
    parser.add_argument("--carryover-weeks", type=int, default=DEFAULT_MAX_LAG_WEEKS)
    parser.add_argument("--replications", type=int, default=DEFAULT_PLACEBO_REPLICATIONS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--alpha", type=float, default=DEFAULT_ALPHA)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the falsification diagnostics on the repository's pinned dataset."""
    args = build_parser().parse_args(argv)
    from mmm_decision_lab.data import download_dataset, load_dataset
    from mmm_decision_lab.quality import validate_panel

    if not args.data.exists():
        download_dataset(args.data)
    panel = load_dataset(args.data, parquet_cache=args.parquet_cache)
    validate_panel(panel)
    result = run_falsification_checks(
        panel,
        args.output,
        holdout_weeks=args.holdout_weeks,
        carryover_weeks=args.carryover_weeks,
        placebo_replications=args.replications,
        seed=args.seed,
        alpha=args.alpha,
    )
    print(json.dumps(result["results"], indent=2, default=str))
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised as a module entry point
    raise SystemExit(main())
