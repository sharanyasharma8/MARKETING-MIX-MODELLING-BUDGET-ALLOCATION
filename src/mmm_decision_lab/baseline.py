"""Transparent per-capita fixed-effects OLS benchmark with a temporal holdout."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from mmm_decision_lab.config import (
    CHANNELS,
    CONTROL_COLUMNS,
    KPI_COLUMN,
    NON_MEDIA_TREATMENTS,
    POPULATION_COLUMN,
    SPEND_COLUMNS,
    TIME_COLUMN,
)


@dataclass
class BaselineResult:
    metrics: dict[str, float | int | str]
    predictions: pd.DataFrame
    coefficients: pd.DataFrame
    train_end: str
    test_start: str


def _design_matrix(
    frame: pd.DataFrame,
    geo_levels: list[str],
    origin_date: pd.Timestamp,
    *,
    include_geo_effects: bool = True,
) -> pd.DataFrame:
    dates = pd.to_datetime(frame[TIME_COLUMN])
    week_index = ((dates - origin_date).dt.days / 7.0).astype(float)
    features = pd.DataFrame(index=frame.index)

    for channel, spend_col in zip(CHANNELS, SPEND_COLUMNS, strict=True):
        per_1k_population = frame[spend_col].astype(float) / frame[POPULATION_COLUMN] * 1000.0
        features[f"log_spend_per_1k_{channel}"] = np.log1p(per_1k_population)

    for column in [*CONTROL_COLUMNS, *NON_MEDIA_TREATMENTS]:
        features[column] = frame[column].astype(float)

    features["trend_years"] = week_index / 52.1775
    iso_week = dates.dt.isocalendar().week.astype(float).to_numpy()
    for harmonic in (1, 2):
        angle = 2.0 * np.pi * harmonic * (iso_week - 1.0) / 52.1775
        features[f"annual_sin_{harmonic}"] = np.sin(angle)
        features[f"annual_cos_{harmonic}"] = np.cos(angle)

    if include_geo_effects and geo_levels:
        geo = pd.Categorical(frame["geo"], categories=geo_levels)
        geo_dummies = pd.get_dummies(geo, prefix="geo", drop_first=True, dtype=float)
        geo_dummies.index = frame.index
        return pd.concat([features, geo_dummies], axis=1)
    return features


def _metrics(actual: np.ndarray, predicted: np.ndarray) -> dict[str, float]:
    denominator = float(np.abs(actual).sum())
    w_mape = (
        float(np.abs(actual - predicted).sum() / denominator * 100.0)
        if denominator
        else float("nan")
    )
    mape = float(np.mean(np.abs(actual - predicted) / np.maximum(np.abs(actual), 1e-9)) * 100.0)
    return {
        "r_squared": float(r2_score(actual, predicted)),
        "mae": float(mean_absolute_error(actual, predicted)),
        "rmse": float(np.sqrt(mean_squared_error(actual, predicted))),
        "mape_pct": mape,
        "wmape_pct": w_mape,
    }


def fit_baseline(frame: pd.DataFrame, holdout_weeks: int = 13) -> BaselineResult:
    """Fit on the past and evaluate the final weeks without random splitting.

    The benchmark models log conversions per 1,000 residents against log spend per
    1,000 residents, controls, promotion, trend, annual Fourier terms and geo fixed
    effects. Population is used as an exposure rather than entered again as a feature,
    avoiding exact collinearity with geo fixed effects when population is static.
    """
    if holdout_weeks < 1:
        raise ValueError("holdout_weeks must be at least 1")
    data = frame.copy().sort_values(["geo", TIME_COLUMN]).reset_index(drop=True)
    all_dates = sorted(pd.to_datetime(data[TIME_COLUMN]).unique())
    if len(all_dates) <= holdout_weeks + 10:
        raise ValueError("Not enough weekly observations for the requested holdout.")

    test_dates = all_dates[-holdout_weeks:]
    test_start = pd.Timestamp(test_dates[0])
    train = data[pd.to_datetime(data[TIME_COLUMN]) < test_start].copy()
    test = data[pd.to_datetime(data[TIME_COLUMN]).isin(test_dates)].copy()
    if train.empty or test.empty:
        raise ValueError("Chronological split produced an empty train or test set.")

    geo_levels = sorted(data["geo"].astype(str).unique().tolist())
    origin_date = pd.Timestamp(all_dates[0])
    x_train = _design_matrix(train, geo_levels, origin_date)
    x_test = _design_matrix(test, geo_levels, origin_date).reindex(
        columns=x_train.columns, fill_value=0.0
    )

    continuous = [column for column in x_train.columns if not column.startswith("geo_")]
    means = x_train[continuous].mean()
    scales = x_train[continuous].std(ddof=0).replace(0.0, 1.0)
    x_train.loc[:, continuous] = (x_train[continuous] - means) / scales
    x_test.loc[:, continuous] = (x_test[continuous] - means) / scales
    x_train = sm.add_constant(x_train, has_constant="add")
    x_test = sm.add_constant(x_test, has_constant="add").reindex(
        columns=x_train.columns, fill_value=0.0
    )

    train_per_1k = train[KPI_COLUMN].astype(float) / train[POPULATION_COLUMN].astype(float) * 1000.0
    y_train = np.log(train_per_1k.to_numpy())
    model = sm.OLS(y_train, x_train).fit(
        cov_type="cluster",
        cov_kwds={"groups": train["geo"].astype(str).to_numpy()},
    )

    log_prediction = model.predict(x_test)
    smearing_factor = float(np.mean(np.exp(model.resid)))
    test_population = test[POPULATION_COLUMN].astype(float).to_numpy()
    prediction = (
        np.exp(np.clip(log_prediction, -40, 40))
        * smearing_factor
        * test_population
        / 1000.0
    )
    actual = test[KPI_COLUMN].astype(float).to_numpy()

    prediction_frame = test[["geo", TIME_COLUMN, KPI_COLUMN]].copy()
    prediction_frame["predicted_conversions"] = prediction
    prediction_frame["split"] = "test"
    train_frame = train[["geo", TIME_COLUMN, KPI_COLUMN]].copy()
    train_frame["predicted_conversions"] = (
        np.exp(np.clip(model.predict(x_train), -40, 40))
        * smearing_factor
        * train[POPULATION_COLUMN].astype(float).to_numpy()
        / 1000.0
    )
    train_frame["split"] = "train"

    coefficient_frame = pd.DataFrame(
        {
            "feature": model.params.index,
            "coefficient_log_per_capita_scale": model.params.to_numpy(),
            "cluster_robust_se": model.bse.to_numpy(),
            "p_value": model.pvalues.to_numpy(),
        }
    )
    metrics = _metrics(actual, prediction)
    metrics.update(
        {
            "train_rows": int(len(train)),
            "test_rows": int(len(test)),
            "holdout_weeks": int(holdout_weeks),
            "smearing_factor": smearing_factor,
        }
    )
    return BaselineResult(
        metrics=metrics,
        predictions=pd.concat([train_frame, prediction_frame], ignore_index=True),
        coefficients=coefficient_frame,
        train_end=pd.Timestamp(train[TIME_COLUMN].max()).date().isoformat(),
        test_start=test_start.date().isoformat(),
    )


@dataclass
class GeographicBaselineResult:
    """OLS comparison for geographies excluded from the fitting sample."""

    metrics: dict[str, float | int | str | None]
    per_geo_metrics: pd.DataFrame
    predictions: pd.DataFrame
    coefficients: pd.DataFrame
    training_geos: tuple[str, ...]
    heldout_geos: tuple[str, ...]


def fit_geographic_baseline(
    frame: pd.DataFrame,
    training_geos: list[str] | tuple[str, ...],
    heldout_geos: list[str] | tuple[str, ...],
    confidence_level: float = 0.90,
) -> GeographicBaselineResult:
    """Fit a transparent OLS benchmark on training geographies only.

    The model uses the same log-per-capita spend, controls, promotion, trend and
    annual Fourier features as the temporal benchmark, but deliberately omits
    geography fixed effects. Those effects cannot be estimated for unseen
    geographies. All KPI observations from held-out geographies are excluded from
    fitting, while their available media/control inputs are used for prediction.

    OLS observation prediction intervals are reported separately from Meridian's
    posterior intervals. They are not Bayesian credible intervals.
    """
    if not 0.0 < confidence_level < 1.0:
        raise ValueError("confidence_level must be in (0, 1).")
    data = frame.copy()
    if "geo" not in data.columns:
        raise ValueError("Geographic benchmark requires a geo column.")
    data["geo"] = data["geo"].astype(str)
    all_geos = set(data["geo"].unique())
    training = tuple(sorted({str(value) for value in training_geos}))
    heldout = tuple(sorted({str(value) for value in heldout_geos}))
    if not training or not heldout:
        raise ValueError("Training and held-out geography groups must both be non-empty.")
    if set(training) & set(heldout):
        raise ValueError("Training and held-out geographies must be disjoint.")
    if set(training) | set(heldout) != all_geos:
        raise ValueError("Training and held-out geographies must partition the input panel.")

    data = data.sort_values(["geo", TIME_COLUMN]).reset_index(drop=True)
    dates = pd.to_datetime(data[TIME_COLUMN], errors="coerce")
    if dates.isna().any():
        raise ValueError("Geographic benchmark contains invalid weekly dates.")
    origin_date = pd.Timestamp(dates.min())
    train = data[data["geo"].isin(training)].copy()
    test = data[data["geo"].isin(heldout)].copy()
    if train.empty or test.empty:
        raise ValueError("Geographic split produced an empty training or held-out panel.")

    # No geography indicators are created: an unseen market has no estimable
    # fixed-effect coefficient. Feature scaling is fitted on training geographies.
    x_train = _design_matrix(train, [], origin_date, include_geo_effects=False)
    x_test = _design_matrix(test, [], origin_date, include_geo_effects=False).reindex(
        columns=x_train.columns, fill_value=0.0
    )
    means = x_train.mean()
    scales = x_train.std(ddof=0).replace(0.0, 1.0)
    x_train = (x_train - means) / scales
    x_test = (x_test - means) / scales
    x_train = sm.add_constant(x_train, has_constant="add")
    x_test = sm.add_constant(x_test, has_constant="add").reindex(
        columns=x_train.columns, fill_value=0.0
    )

    train_per_1k = (
        train[KPI_COLUMN].astype(float) / train[POPULATION_COLUMN].astype(float) * 1000.0
    )
    if (train_per_1k <= 0).any():
        raise ValueError("Training conversions per 1,000 residents must be positive.")
    y_train = np.log(train_per_1k.to_numpy())
    model = sm.OLS(y_train, x_train).fit(
        cov_type="cluster",
        cov_kwds={"groups": train["geo"].astype(str).to_numpy()},
    )

    log_prediction = np.asarray(model.predict(x_test), dtype=float)
    smearing_factor = float(np.mean(np.exp(model.resid)))
    test_population = test[POPULATION_COLUMN].astype(float).to_numpy()
    prediction = (
        np.exp(np.clip(log_prediction, -40, 40))
        * smearing_factor
        * test_population
        / 1000.0
    )
    actual = test[KPI_COLUMN].astype(float).to_numpy()

    lower = np.full(len(test), np.nan, dtype=float)
    upper = np.full(len(test), np.nan, dtype=float)
    interval_status = "unavailable"
    try:
        prediction_summary = model.get_prediction(x_test).summary_frame(
            alpha=1.0 - confidence_level
        )
        if {"obs_ci_lower", "obs_ci_upper"}.issubset(prediction_summary.columns):
            lower = (
                np.exp(np.clip(prediction_summary["obs_ci_lower"].to_numpy(), -40, 40))
                * smearing_factor
                * test_population
                / 1000.0
            )
            upper = (
                np.exp(np.clip(prediction_summary["obs_ci_upper"].to_numpy(), -40, 40))
                * smearing_factor
                * test_population
                / 1000.0
            )
            interval_status = "available"
    except (AttributeError, KeyError, TypeError, ValueError, np.linalg.LinAlgError):
        # Point predictions remain usable when statsmodels cannot return intervals.
        pass

    predictions = test[["geo", TIME_COLUMN, KPI_COLUMN]].copy()
    predictions = predictions.rename(columns={KPI_COLUMN: "actual_conversions"})
    predictions["predicted_conversions"] = prediction
    predictions["prediction_interval_lower"] = lower
    predictions["prediction_interval_upper"] = upper
    predictions["prediction_interval_confidence"] = confidence_level
    predictions["prediction_interval_status"] = interval_status

    pooled = _metrics(actual, prediction)
    finite_interval = np.isfinite(lower) & np.isfinite(upper)
    interval_coverage = (
        float(np.mean((actual[finite_interval] >= lower[finite_interval]) &
                      (actual[finite_interval] <= upper[finite_interval])))
        if finite_interval.any() else None
    )
    metrics: dict[str, float | int | str | None] = {
        **pooled,
        "training_rows": int(len(train)),
        "heldout_rows": int(len(test)),
        "training_geographies": int(len(training)),
        "heldout_geographies": int(len(heldout)),
        "training_kpi_observations_excluded_for_heldout_geos": int(len(test)),
        "smearing_factor": smearing_factor,
        "prediction_interval_confidence": confidence_level,
        "prediction_interval_status": interval_status,
        "prediction_interval_observations": int(finite_interval.sum()),
        "prediction_interval_coverage": interval_coverage,
        "interpretation": (
            "OLS prediction benchmark trained only on training geographies, without "
            "geography fixed effects. Prediction intervals are frequentist observation "
            "intervals on the transformed log-per-capita model, not Bayesian credible intervals."
        ),
    }

    per_geo_records: list[dict[str, Any]] = []
    for geo, rows in predictions.groupby("geo", sort=True):
        geo_actual = rows["actual_conversions"].to_numpy(dtype=float)
        geo_predicted = rows["predicted_conversions"].to_numpy(dtype=float)
        values: dict[str, Any] = {
            "geo": str(geo),
            "cohort": "heldout",
            "n_observations": int(len(rows)),
            **_metrics(geo_actual, geo_predicted),
        }
        geo_lower = rows["prediction_interval_lower"].to_numpy(dtype=float)
        geo_upper = rows["prediction_interval_upper"].to_numpy(dtype=float)
        valid = np.isfinite(geo_lower) & np.isfinite(geo_upper)
        values["prediction_interval_observations"] = int(valid.sum())
        values["prediction_interval_coverage"] = (
            float(np.mean((geo_actual[valid] >= geo_lower[valid]) &
                          (geo_actual[valid] <= geo_upper[valid])))
            if valid.any() else None
        )
        per_geo_records.append(values)

    coefficients = pd.DataFrame({
        "feature": model.params.index,
        "coefficient_log_per_capita_scale": model.params.to_numpy(),
        "cluster_robust_se": model.bse.to_numpy(),
        "p_value": model.pvalues.to_numpy(),
    })
    return GeographicBaselineResult(
        metrics=metrics,
        per_geo_metrics=pd.DataFrame(per_geo_records),
        predictions=predictions,
        coefficients=coefficients,
        training_geos=training,
        heldout_geos=heldout,
    )
