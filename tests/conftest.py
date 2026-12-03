from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from mmm_decision_lab.config import (
    CHANNELS,
    CONTROL_COLUMNS,
    KPI_COLUMN,
    MEDIA_COLUMNS,
    NON_MEDIA_TREATMENTS,
    ORGANIC_MEDIA_COLUMNS,
    POPULATION_COLUMN,
    REVENUE_PER_KPI_COLUMN,
    SPEND_COLUMNS,
    TIME_COLUMN,
)


@pytest.fixture
def panel() -> pd.DataFrame:
    rng = np.random.default_rng(17)
    rows = []
    dates = pd.date_range("2023-01-02", periods=32, freq="W-MON")
    for geo_index in range(5):
        geo = f"Geo{geo_index}"
        population = 100_000 + 7_000 * geo_index
        for week_index, date in enumerate(dates):
            row = {
                "geo": geo,
                TIME_COLUMN: date,
                POPULATION_COLUMN: population,
                REVENUE_PER_KPI_COLUMN: 0.02,
                CONTROL_COLUMNS[0]: np.sin(week_index / 3 + geo_index / 4),
                CONTROL_COLUMNS[1]: np.cos(week_index / 5 - geo_index / 3),
                NON_MEDIA_TREATMENTS[0]: float((week_index + geo_index) % 4 == 0),
                ORGANIC_MEDIA_COLUMNS[0]: 800 + 15 * week_index + 10 * geo_index,
            }
            channel_effect = 0.0
            for channel_index, channel in enumerate(CHANNELS):
                spend = (
                    250
                    + 25 * np.sin(week_index / (2.5 + channel_index) + channel_index)
                    + 12 * geo_index
                    + rng.uniform(0, 8)
                )
                row[SPEND_COLUMNS[channel_index]] = spend
                row[MEDIA_COLUMNS[channel_index]] = spend * (
                    90 + 8 * channel_index + rng.uniform(0, 5)
                )
                channel_effect += 0.035 * spend
            row[KPI_COLUMN] = (
                900
                + 0.8 * population / 100
                + channel_effect
                + 25 * row[CONTROL_COLUMNS[0]]
                + 10 * row[NON_MEDIA_TREATMENTS[0]]
                + 5 * week_index
                + rng.normal(0, 12)
            )
            rows.append(row)
    return pd.DataFrame(rows)
