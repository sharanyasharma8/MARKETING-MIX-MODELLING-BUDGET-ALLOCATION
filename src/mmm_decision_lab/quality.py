"""Data-contract and panel-integrity checks."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
import pandas as pd

from mmm_decision_lab.config import (
    CONTROL_COLUMNS,
    KPI_COLUMN,
    MEDIA_COLUMNS,
    NON_MEDIA_TREATMENTS,
    ORGANIC_MEDIA_COLUMNS,
    POPULATION_COLUMN,
    REQUIRED_COLUMNS,
    REVENUE_PER_KPI_COLUMN,
    SPEND_COLUMNS,
    TIME_COLUMN,
)


class DataQualityError(ValueError):
    """Raised when a dataset violates the agreed modelling data contract."""


@dataclass(frozen=True)
class DataQualityReport:
    rows: int
    geographies: int
    weeks: int
    start_date: str
    end_date: str
    missing_values: int
    duplicate_geo_weeks: int
    non_weekly_gaps: int
    checks: dict[str, bool]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def validate_panel(frame: pd.DataFrame) -> DataQualityReport:
    """Validate a complete, balanced, weekly panel without silently repairing data."""
    missing_columns = sorted(set(REQUIRED_COLUMNS) - set(frame.columns))
    if missing_columns:
        raise DataQualityError(f"Missing required columns: {missing_columns}")
    if frame.empty:
        raise DataQualityError("Dataset is empty.")

    data = frame.copy()
    data[TIME_COLUMN] = pd.to_datetime(data[TIME_COLUMN], errors="coerce")
    if data[["geo", TIME_COLUMN]].isna().any().any():
        raise DataQualityError("Geo and time keys must be present and parseable.")

    duplicate_count = int(data.duplicated(["geo", TIME_COLUMN]).sum())
    if duplicate_count:
        raise DataQualityError(f"Found {duplicate_count} duplicate geo-week keys.")

    numeric_columns = [
        KPI_COLUMN,
        REVENUE_PER_KPI_COLUMN,
        POPULATION_COLUMN,
        *MEDIA_COLUMNS,
        *SPEND_COLUMNS,
        *ORGANIC_MEDIA_COLUMNS,
        *CONTROL_COLUMNS,
        *NON_MEDIA_TREATMENTS,
    ]
    missing_values = int(data[list(REQUIRED_COLUMNS)].isna().sum().sum())
    if missing_values:
        raise DataQualityError(
            f"Found {missing_values} missing values in required modelling fields."
        )

    numeric = data[numeric_columns].apply(pd.to_numeric, errors="coerce")
    if not np.isfinite(numeric.to_numpy(dtype=float)).all():
        raise DataQualityError("Non-finite or non-numeric values found in modelling fields.")

    nonnegative_columns = [KPI_COLUMN, *MEDIA_COLUMNS, *SPEND_COLUMNS, *ORGANIC_MEDIA_COLUMNS]
    negative = [column for column in nonnegative_columns if (numeric[column] < 0).any()]
    if negative:
        raise DataQualityError(f"Negative KPI/media observations found: {negative}")
    if (numeric[POPULATION_COLUMN] <= 0).any():
        raise DataQualityError("Population must be strictly positive.")
    if (numeric[REVENUE_PER_KPI_COLUMN] <= 0).any():
        raise DataQualityError("Revenue per KPI must be strictly positive.")

    dates = sorted(pd.Timestamp(value) for value in data[TIME_COLUMN].unique())
    gaps = [int((right - left).days) for left, right in zip(dates, dates[1:])]
    non_weekly_gaps = sum(gap != 7 for gap in gaps)
    if non_weekly_gaps:
        raise DataQualityError(
            f"Found {non_weekly_gaps} non-weekly date gaps; expected contiguous weekly data."
        )

    geo_period_counts = data.groupby("geo")[TIME_COLUMN].nunique()
    if geo_period_counts.nunique() != 1 or int(geo_period_counts.iloc[0]) != len(dates):
        raise DataQualityError("Panel is unbalanced: geographies do not share all time periods.")

    channel_variation = {
        column: int(data[column].nunique()) > 1
        for column in [*MEDIA_COLUMNS, *SPEND_COLUMNS]
    }
    constant_channels = [name for name, varies in channel_variation.items() if not varies]
    warnings: list[str] = []
    if constant_channels:
        warnings.append(f"No within-sample variation in channels: {constant_channels}")

    checks = {
        "required_schema": True,
        "unique_geo_week": duplicate_count == 0,
        "no_required_missingness": missing_values == 0,
        "finite_numeric_fields": True,
        "nonnegative_kpi_and_media": True,
        "positive_population_and_revenue_per_kpi": True,
        "consecutive_weekly_dates": non_weekly_gaps == 0,
        "balanced_panel": True,
        "paid_media_variation": not constant_channels,
    }
    return DataQualityReport(
        rows=len(data),
        geographies=int(data["geo"].nunique()),
        weeks=len(dates),
        start_date=dates[0].date().isoformat(),
        end_date=dates[-1].date().isoformat(),
        missing_values=missing_values,
        duplicate_geo_weeks=duplicate_count,
        non_weekly_gaps=non_weekly_gaps,
        checks=checks,
        warnings=tuple(warnings),
    )
