from __future__ import annotations

import pandas as pd
import pytest

from mmm_decision_lab.quality import DataQualityError, validate_panel


def test_valid_panel_passes_duckdb_quality_gate(panel: pd.DataFrame) -> None:
    report = validate_panel(panel)
    assert report.rows == len(panel)
    assert report.geographies == 5
    assert report.weeks == 32
    assert report.missing_values == 0
    assert report.duplicate_geo_weeks == 0
    assert all(value for key, value in report.checks.items() if key != "paid_media_variation")
    assert report.sql_engine.startswith("DuckDB ")


def test_duplicate_geo_week_is_rejected(panel: pd.DataFrame) -> None:
    duplicated = pd.concat([panel, panel.iloc[[0]]], ignore_index=True)
    with pytest.raises(DataQualityError, match="unique_geo_week"):
        validate_panel(duplicated)


def test_missing_required_column_is_rejected(panel: pd.DataFrame) -> None:
    with pytest.raises(DataQualityError, match="Missing required columns"):
        validate_panel(panel.drop(columns=["Channel0_spend"]))


def test_non_weekly_gap_is_rejected(panel: pd.DataFrame) -> None:
    gap_date = panel["time"].sort_values().unique()[8]
    incomplete = panel[panel["time"] != gap_date]
    with pytest.raises(DataQualityError, match="consecutive_weekly_dates"):
        validate_panel(incomplete)


def test_unbalanced_geo_panel_is_rejected(panel: pd.DataFrame) -> None:
    incomplete = panel.drop(index=panel.index[-1])
    with pytest.raises(DataQualityError, match="balanced_panel"):
        validate_panel(incomplete)


def test_negative_media_spend_is_rejected(panel: pd.DataFrame) -> None:
    invalid = panel.copy()
    invalid.loc[0, "Channel0_spend"] = -1.0
    with pytest.raises(DataQualityError, match="nonnegative_kpi_and_media"):
        validate_panel(invalid)


def test_non_finite_control_is_rejected(panel: pd.DataFrame) -> None:
    invalid = panel.copy()
    invalid.loc[0, "sentiment_score_control"] = float("inf")
    with pytest.raises(DataQualityError, match="finite_numeric_fields"):
        validate_panel(invalid)


def test_zero_population_is_rejected(panel: pd.DataFrame) -> None:
    invalid = panel.copy()
    invalid.loc[0, "population"] = 0.0
    with pytest.raises(DataQualityError, match="positive_population"):
        validate_panel(invalid)


def test_constant_channel_is_reported_as_warning(panel: pd.DataFrame) -> None:
    invalid = panel.copy()
    invalid["Channel0_impression"] = 0.0
    invalid["Channel0_spend"] = 0.0
    report = validate_panel(invalid)
    assert report.checks["paid_media_variation"] is False
    assert any("Channel0" in warning for warning in report.warnings)
