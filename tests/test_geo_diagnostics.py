from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from mmm_decision_lab.geo_diagnostics import (
    EXPECTED_ALL_GEOS,
    EXPECTED_END_DATE,
    EXPECTED_HELDOUT_GEOS,
    EXPECTED_PANEL_COLUMNS,
    EXPECTED_START_DATE,
    _cluster_bootstrap,
    _naive_population_rate_baseline,
    calculate_error_metrics,
    compare_geographic_support,
    run_geographic_diagnostics,
)


@pytest.fixture()
def synthetic_inputs():
    geo_ids = [f"Geo{i}" for i in range(40)]
    held_ids = EXPECTED_HELDOUT_GEOS.copy()
    train_ids = [geo for geo in EXPECTED_ALL_GEOS if geo not in held_ids]
    weeks = pd.date_range(EXPECTED_START_DATE, EXPECTED_END_DATE, freq="7D")
    records = []
    prediction_records = []
    for geo_index, geo in enumerate(sorted(geo_ids)):
        scale = 1000.0 + 100.0 * geo_index
        population = 10000.0 + geo_index * 500.0
        for week_index, week in enumerate(weeks):
            seasonal = 1.0 + 0.12 * np.sin(2 * np.pi * week_index / 52)
            actual = scale * seasonal * (1 + .03 * np.cos(week_index / 9))
            row = {
                "geo": geo, "time": week, "conversions": actual,
                "revenue_per_conversion": 1.0, "population": population,
                "Organic_channel0_impression": 500 + geo_index * 5 + week_index,
                "competitor_sales_control": .2 + .001 * geo_index,
                "sentiment_score_control": -.1 + .005 * geo_index,
                "Promo": float(week_index % 13 == 0),
            }
            for channel in range(5):
                row[f"Channel{channel}_impression"] = 1000 + 20 * channel + geo_index * 3 + week_index
                row[f"Channel{channel}_spend"] = 100 + 5 * channel + geo_index + week_index * .1
            records.append(row)
            if geo in held_ids:
                prediction_records.append({
                    "geo": geo, "time": week, "metric": "mean", "evaluation_set": "Test",
                    "expected": actual * 1.12, "baseline": actual * 1.04, "actual": actual,
                })
            else:
                prediction_records.append({
                    "geo": geo, "time": week, "metric": "mean", "evaluation_set": "Train",
                    "expected": actual * 1.01, "baseline": actual * 1.0, "actual": actual,
                })
    panel = pd.DataFrame(records)[EXPECTED_PANEL_COLUMNS]
    predictions = pd.DataFrame(prediction_records)
    manifest = {
        "geographic_split": {
            "seed": 2026, "training_geo_ids": train_ids,
            "heldout_geo_ids": held_ids, "overlap_count": 0,
        },
        "dataset_source": {"source_blob_sha1": "synthetic"},
        "input_panel": {
            "start_date": EXPECTED_START_DATE, "end_date": EXPECTED_END_DATE,
            "row_count": 6240, "geo_count": 40, "week_count": 156,
            "panel_fingerprint": {},
        },
    }
    return panel, predictions, manifest, train_ids, held_ids


def test_metrics_cover_r2_mae_rmse_mape_wmape_bias_and_baseline():
    result = calculate_error_metrics([10, 20, 30], [12, 18, 33], baseline=[11, 19, 30])
    assert result["n_observations"] == 3
    assert result["mae"] == pytest.approx(7 / 3)
    assert result["rmse"] == pytest.approx(np.sqrt(17 / 3))
    assert result["mape"] == pytest.approx((.2 + .1 + .1) / 3)
    assert result["wmape"] == pytest.approx(7 / 60)
    assert result["mean_prediction_bias"] == pytest.approx(1.0)
    assert result["percentage_bias"] == pytest.approx(5.0)
    assert result["bias_direction"] == "overprediction"
    assert result["baseline"]["mae_skill"] < 0


def test_metrics_handle_missing_values_zero_actual_and_zero_total():
    result = calculate_error_metrics([0, 10, np.nan], [2, 12, 100])
    assert result["n_observations"] == 2
    assert result["n_excluded_nonfinite"] == 1
    assert result["mape_n"] == 1
    assert result["mape"] == pytest.approx(.2)
    zero_total = calculate_error_metrics([1, -1], [2, -2])
    assert zero_total["wmape"] is None
    assert zero_total["percentage_bias"] is None
    empty = calculate_error_metrics([np.nan], [1])
    assert empty["n_observations"] == 0
    assert empty["r_squared"] is None


def test_naive_baseline_uses_training_geographies_only(synthetic_inputs):
    panel, predictions, _manifest, train_ids, held_ids = synthetic_inputs
    held_rows = predictions[predictions.geo.isin(held_ids)].copy().reset_index(drop=True)
    baseline_before = _naive_population_rate_baseline(panel, train_ids, held_rows)
    changed = panel.copy()
    changed.loc[changed.geo.isin(held_ids), "conversions"] *= 100.0
    baseline_after = _naive_population_rate_baseline(changed, train_ids, held_rows)
    np.testing.assert_allclose(baseline_before.to_numpy(), baseline_after.to_numpy())


def test_cluster_bootstrap_is_geography_level_and_deterministic():
    dates = pd.date_range("2021-01-04", periods=13, freq="W-MON")
    by_geo = {}
    for i in range(8):
        actual = np.arange(1, 14, dtype=float) * (i + 1)
        by_geo[f"Geo{i}"] = pd.DataFrame({
            "geo": f"Geo{i}", "time": dates, "actual": actual,
            "expected": actual * (1 + .05 * (i + 1)),
        })
    left = _cluster_bootstrap(by_geo, replicates=200, seed=91)
    right = _cluster_bootstrap(by_geo, replicates=200, seed=91)
    pd.testing.assert_frame_equal(left, right)
    assert left.cluster_count.eq(8).all()
    assert left.replications_valid.eq(200).all()
    assert "whole geographies" in left.method.iloc[0]


def test_full_diagnostics_reconcile_and_retain_holdout_boundary(synthetic_inputs):
    panel, predictions, manifest, train_ids, held_ids = synthetic_inputs
    provisional = run_geographic_diagnostics(
        predictions, panel, manifest, bootstrap_replicates=200, bootstrap_seed=2026
    )
    reconciliation = provisional["outputs"]["reconciliation"]
    # Feed the independently recomputed metrics back as a stand-in for Meridian's native export.
    native_records = []
    for row in reconciliation.to_dict("records"):
        native_name = {"r_squared": "R_Squared", "mape": "MAPE", "wmape": "wMAPE"}[row["metric"]]
        native_records.append({
            "metric": native_name, "geo_granularity": row["granularity"],
            "evaluation_set": row["cohort"], "value": row["recomputed_value"],
        })
    full = run_geographic_diagnostics(
        predictions, panel, manifest, native_metrics=pd.DataFrame(native_records),
        bootstrap_replicates=200, bootstrap_seed=2026,
    )
    findings = full["findings"]
    assert findings["reconciliation"]["all_native_metrics_reconcile_within_1e-8"]
    assert findings["holdout_integrity"]["seed"] == 2026
    assert findings["holdout_integrity"]["training_geo_ids"] == train_ids
    assert findings["holdout_integrity"]["heldout_geo_ids"] == held_ids
    assert len(full["outputs"]["per_geography"]) == 8
    assert full["outputs"]["per_geography"].r_squared.lt(0).all()
    assert len(full["outputs"]["temporal"]) == 8 * 156
    assert full["outputs"]["geography_covariates"].shape[0] == 40
    assert "within_geo_temporal_correlation" in full["outputs"]["temporal_summary"]
    assert len(full["outputs"]["error_covariate_associations"]) > 0
    assert full["outputs"]["error_covariate_associations"].evidence_class.eq(
        "hypothesis_only_not_causal_or_confirmatory"
    ).all()


def test_manifest_split_mismatch_is_rejected(synthetic_inputs):
    panel, predictions, manifest, *_ = synthetic_inputs
    bad = {**manifest, "geographic_split": {**manifest["geographic_split"], "seed": 17}}
    with pytest.raises(ValueError, match="exact retained seed-2026 32/8 split"):
        run_geographic_diagnostics(predictions, panel, bad, bootstrap_replicates=100)


def test_duplicate_prediction_geo_week_is_rejected(synthetic_inputs):
    panel, predictions, manifest, *_ = synthetic_inputs
    duplicated = pd.concat([predictions, predictions.iloc[[0]]], ignore_index=True)
    with pytest.raises(ValueError, match="duplicate geo-week"):
        run_geographic_diagnostics(duplicated, panel, manifest, bootstrap_replicates=100)


def test_support_comparison_is_geography_level():
    summary = pd.DataFrame({
        "geo": [f"G{i}" for i in range(40)],
        "kpi_mean": [float(i) for i in range(40)],
    })
    train, held = [f"G{i}" for i in range(32)], [f"G{i}" for i in range(32, 40)]
    result = compare_geographic_support(summary, train, held)
    assert result.loc[0, "training_geographies"] == 32
    assert result.loc[0, "heldout_geographies"] == 8
    assert result.loc[0, "descriptive_support_gap_flag"]


def test_output_writer_emits_json_csv_and_independent_report(synthetic_inputs, tmp_path):
    import json

    from mmm_decision_lab.geo_diagnostics import write_diagnostic_outputs

    panel, predictions, manifest, *_ = synthetic_inputs
    result = run_geographic_diagnostics(
        predictions, panel, manifest, bootstrap_replicates=100, bootstrap_seed=2026
    )
    output = write_diagnostic_outputs(result, tmp_path / "review")
    required = {
        "geo_error_attribution.csv", "geo_temporal_residuals.csv", "geo_temporal_summary.csv",
        "geo_covariate_summary.csv", "geo_covariate_support_comparison.csv",
        "geo_error_covariate_associations.csv", "geo_metric_reconciliation.csv",
        "geo_cluster_bootstrap_intervals.csv",
        "geo_diagnostic_findings.json", "GEO_TRANSPORTABILITY_REVIEW.md",
    }
    assert required.issubset({item.name for item in output.iterdir()})
    findings = json.loads((output / "geo_diagnostic_findings.json").read_text())
    assert findings["decision_boundary"]["project_status"] == "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS"
    assert findings["uncertainty"]["cluster_count"] == 8
    intervals = findings["uncertainty"]["metric_intervals"]
    assert len(intervals) == 6
    assert all(row["estimate_from_original_eight_geographies"] is not None for row in intervals)
    assert "| geo_r_squared |" in (output / "GEO_TRANSPORTABILITY_REVIEW.md").read_text()
    per_geo_csv = pd.read_csv(output / "geo_error_attribution.csv")
    assert "naive_baseline_mae" in per_geo_csv
    assert "meridian_baseline_wmape" in per_geo_csv
    assert not any(
        per_geo_csv[column].astype(str).str.startswith("{").any()
        for column in per_geo_csv.columns
    )
    assert "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS" in (
        output / "GEO_TRANSPORTABILITY_REVIEW.md"
    ).read_text()
