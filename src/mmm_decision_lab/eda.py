"""Exploratory panel summaries and channel collinearity checks."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from mmm_decision_lab.config import (
    CHANNELS,
    KPI_COLUMN,
    MEDIA_COLUMNS,
    POPULATION_COLUMN,
    SPEND_COLUMNS,
    TIME_COLUMN,
)


def profile_panel(frame: pd.DataFrame, output_dir: str | Path) -> dict[str, Any]:
    """Write reproducible data and channel profiles before modelling.

    Correlations are descriptive diagnostics, not causal evidence. The 0.80
    threshold is an investigation flag only; it is not an automatic channel-drop rule.
    """
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    data = frame.copy()
    data[TIME_COLUMN] = pd.to_datetime(data[TIME_COLUMN])

    total_spend_by_channel = data[list(SPEND_COLUMNS)].sum()
    all_paid_spend = float(total_spend_by_channel.sum())
    channel_rows: list[dict[str, float | int | str]] = []

    for channel, spend_column, media_column in zip(
        CHANNELS, SPEND_COLUMNS, MEDIA_COLUMNS, strict=True
    ):
        spend = pd.to_numeric(data[spend_column], errors="coerce")
        impressions = pd.to_numeric(data[media_column], errors="coerce")
        weekly_spend = data.groupby(TIME_COLUMN)[spend_column].sum()
        mean_weekly = float(weekly_spend.mean())
        weekly_cv = (
            float(weekly_spend.std(ddof=0) / mean_weekly) if mean_weekly > 0 else 0.0
        )
        channel_rows.append(
            {
                "channel": channel,
                "total_spend": float(spend.sum()),
                "spend_share_pct": (
                    float(spend.sum() / all_paid_spend * 100.0) if all_paid_spend else 0.0
                ),
                "total_impressions": float(impressions.sum()),
                "mean_spend_per_geo_week": float(spend.mean()),
                "zero_spend_observations": int((spend == 0).sum()),
                "zero_spend_observation_pct": float((spend == 0).mean() * 100.0),
                "mean_weekly_total_spend": mean_weekly,
                "weekly_spend_coefficient_of_variation": weekly_cv,
                "unique_spend_values": int(spend.nunique()),
                "unique_impression_values": int(impressions.nunique()),
            }
        )

    channel_profile = pd.DataFrame(channel_rows)
    channel_profile.to_csv(output / "channel_data_profile.csv", index=False)

    spend_correlations = data[list(SPEND_COLUMNS)].corr(method="pearson")
    spend_correlations.index = list(CHANNELS)
    spend_correlations.columns = list(CHANNELS)
    spend_correlations.to_csv(output / "spend_correlation_matrix.csv")

    media_correlations = data[[*MEDIA_COLUMNS, KPI_COLUMN]].corr(method="pearson")
    media_correlations.to_csv(output / "impressions_kpi_correlation_matrix.csv")

    geo_profile = (
        data.groupby("geo", as_index=False)
        .agg(
            observations=(TIME_COLUMN, "nunique"),
            total_conversions=(KPI_COLUMN, "sum"),
            total_paid_spend=(list(SPEND_COLUMNS)[0], "sum"),
            population=(POPULATION_COLUMN, "first"),
        )
    )
    geo_profile["total_paid_spend"] = data.groupby("geo")[list(SPEND_COLUMNS)].sum().sum(axis=1).to_numpy()
    geo_profile.to_csv(output / "geo_profile.csv", index=False)

    high_correlation_pairs: list[dict[str, float | str]] = []
    for i, left in enumerate(CHANNELS):
        for right in CHANNELS[i + 1 :]:
            value = float(spend_correlations.loc[left, right])
            if abs(value) >= 0.80:
                high_correlation_pairs.append(
                    {"channel_a": left, "channel_b": right, "pearson_correlation": value}
                )

    population = data[POPULATION_COLUMN].astype(float)
    conversions = data[KPI_COLUMN].astype(float)
    profile = {
        "rows": int(len(data)),
        "geographies": int(data["geo"].nunique()),
        "weeks": int(data[TIME_COLUMN].nunique()),
        "start_date": data[TIME_COLUMN].min().date().isoformat(),
        "end_date": data[TIME_COLUMN].max().date().isoformat(),
        "total_conversions": float(conversions.sum()),
        "mean_conversions_per_1000_residents": float((conversions / population * 1000).mean()),
        "total_paid_spend": all_paid_spend,
        "paid_channels": channel_rows,
        "high_spend_correlation_pairs_abs_ge_0_80": high_correlation_pairs,
        "correlation_caveat": (
            "Pearson correlations are descriptive. They do not identify causal effects or "
            "automatically justify removing a channel."
        ),
        "outputs": [
            "channel_data_profile.csv",
            "spend_correlation_matrix.csv",
            "impressions_kpi_correlation_matrix.csv",
            "geo_profile.csv",
        ],
    }
    (output / "data_profile.json").write_text(
        json.dumps(profile, indent=2, default=str), encoding="utf-8"
    )
    return profile
