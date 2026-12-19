from __future__ import annotations

import pandas as pd
import pytest

from mmm_decision_lab.predictive_validation import summarize_predictive_validation


def _write_fit_export(path, keys, outcomes, expected, lower, upper) -> None:
    rows = []
    for key, actual, prediction, ci_lo, ci_hi in zip(
        keys, outcomes, expected, lower, upper, strict=True
    ):
        for metric, expected_value in (
            ("mean", prediction),
            ("ci_lo", ci_lo),
            ("ci_hi", ci_hi),
        ):
            row = {
                "time": key[-1],
                "metric": metric,
                "expected": expected_value,
                "baseline": 0.0,
                "actual": actual,
            }
            if len(key) == 2:
                row["geo"] = key[0]
            rows.append(row)
    pd.DataFrame(rows).to_csv(path, index=False)


def test_predictive_validation_reports_geo_pooled_and_national_metrics(tmp_path) -> None:
    dates = pd.date_range("2024-01-01", periods=4, freq="7D").strftime("%Y-%m-%d")
    geo_keys = [(geo, date) for geo in ("G1", "G2") for date in dates]
    geo_actual = [100, 110, 120, 130, 200, 220, 240, 260]
    geo_expected = [101, 108, 122, 129, 198, 223, 239, 258]
    geo_lower = [value - 15 for value in geo_expected]
    geo_upper = [value + 15 for value in geo_expected]

    national_keys = [(date,) for date in dates]
    national_actual = [a + b for a, b in zip(geo_actual[:4], geo_actual[4:], strict=True)]
    national_expected = [
        a + b for a, b in zip(geo_expected[:4], geo_expected[4:], strict=True)
    ]
    national_lower = [value - 20 for value in national_expected]
    national_upper = [value + 20 for value in national_expected]

    geo_path = tmp_path / "geo_week_model_fit.csv"
    national_path = tmp_path / "national_model_fit.csv"
    _write_fit_export(
        geo_path,
        geo_keys,
        geo_actual,
        geo_expected,
        geo_lower,
        geo_upper,
    )
    _write_fit_export(
        national_path,
        national_keys,
        national_actual,
        national_expected,
        national_lower,
        national_upper,
    )

    report = summarize_predictive_validation(
        geo_path,
        national_path,
        tmp_path / "summary",
        training_end=dates[1],
    )

    metrics = pd.read_csv(tmp_path / "summary" / "predictive_validation_metrics.csv")
    geo_test = metrics.loc[
        (metrics["scope"] == "geo")
        & (metrics["geo"] == "G1")
        & (metrics["evaluation_set"] == "Test")
    ].iloc[0]
    pooled_test = metrics.loc[
        (metrics["scope"] == "pooled_geo")
        & (metrics["evaluation_set"] == "Test")
    ].iloc[0]
    national_test = metrics.loc[
        (metrics["scope"] == "national")
        & (metrics["evaluation_set"] == "Test")
    ].iloc[0]

    assert geo_test["observation_count"] == 2
    assert pooled_test["observation_count"] == 4
    assert national_test["observation_count"] == 2
    assert report["geo_count"] == 2
    assert report["holdout_start"] == dates[2]
    assert report["holdout_end"] == dates[3]
    assert report["all_heldout_geographies_have_negative_r_squared"] is False
    assert (tmp_path / "summary" / "predictive_validation_summary.json").is_file()


def test_predictive_validation_rejects_inconsistent_actual_rows(tmp_path) -> None:
    geo_path = tmp_path / "geo_week_model_fit.csv"
    national_path = tmp_path / "national_model_fit.csv"
    _write_fit_export(
        geo_path,
        [("G1", "2024-01-01"), ("G1", "2024-01-08")],
        [100, 110],
        [101, 109],
        [90, 100],
        [110, 120],
    )
    _write_fit_export(
        national_path,
        [("2024-01-01",), ("2024-01-08",)],
        [100, 110],
        [101, 109],
        [90, 100],
        [110, 120],
    )

    frame = pd.read_csv(geo_path)
    frame.loc[frame["metric"] == "ci_hi", "actual"] += 1
    frame.to_csv(geo_path, index=False)

    with pytest.raises(ValueError, match="inconsistent actual values"):
        summarize_predictive_validation(
            geo_path,
            national_path,
            tmp_path / "summary",
            training_end="2024-01-01",
        )


def test_predictive_validation_rejects_missing_holdout_period(tmp_path) -> None:
    geo_path = tmp_path / "geo_week_model_fit.csv"
    national_path = tmp_path / "national_model_fit.csv"
    keys = [("G1", "2024-01-01"), ("G1", "2024-01-08")]
    _write_fit_export(geo_path, keys, [100, 110], [101, 109], [90, 100], [110, 120])
    _write_fit_export(
        national_path,
        [("2024-01-01",), ("2024-01-08",)],
        [100, 110],
        [101, 109],
        [90, 100],
        [110, 120],
    )

    with pytest.raises(ValueError, match="do not contain any holdout dates"):
        summarize_predictive_validation(
            geo_path,
            national_path,
            tmp_path / "summary",
            training_end="2024-01-08",
        )
