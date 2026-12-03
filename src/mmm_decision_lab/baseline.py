"""Transparent per-capita fixed-effects OLS benchmark with a temporal holdout."""

from __future__ import annotations

from dataclasses import dataclass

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
    frame: pd.DataFrame, geo_levels: list[str], origin_date: pd.Timestamp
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

    geo = pd.Categorical(frame["geo"], categories=geo_levels)
    geo_dummies = pd.get_dummies(geo, prefix="geo", drop_first=True, dtype=float)
    geo_dummies.index = frame.index
    return pd.concat([features, geo_dummies], axis=1)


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
