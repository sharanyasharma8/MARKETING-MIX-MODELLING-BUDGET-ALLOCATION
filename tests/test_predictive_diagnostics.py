from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mmm_decision_lab.predictive_diagnostics import (
    calculate_metrics,
    classify_parameter,
    run_review,
)


def _artifact(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    dates = pd.date_range("2024-01-01", periods=4, freq="7D")
    actual = [100.0, 110.0, 120.0, 130.0]
    expected = [101.0, 109.0, 121.0, 132.0]
    records = []
    for date, y, yhat in zip(dates, actual, expected, strict=True):
        records.extend([
            {"time": date.strftime("%Y-%m-%d"), "type": "actual", "mean": y, "ci_lo": y, "ci_hi": y},
            {"time": date.strftime("%Y-%m-%d"), "type": "expected", "mean": yhat, "ci_lo": yhat - 10, "ci_hi": yhat + 10},
        ])
    spec = {"datasets": {"review": records}}
    (root / "model_fit.html").write_text(
        "<script>var spec = " + json.dumps(spec) + ";\nvar embedOpt = {};</script>",
        encoding="utf-8",
    )
    (root / "run_manifest.json").write_text(json.dumps({
        "dataset_source_commit": "abc123",
        "dataset_git_blob_sha1": "def456",
        "data_profile": {"geographies": 40},
        "meridian": {
            "framework_version": "2.2.2",
            "chains": 1,
            "kept_draws_per_chain": 100,
            "training_start": "2024-01-01",
            "training_end": "2024-01-08",
            "holdout_start": "2024-01-15",
            "holdout_end": "2024-01-22",
            "training_weeks": 2,
            "holdout_weeks": 2,
            "holdout_kpi_excluded_from_likelihood": True,
        },
    }), encoding="utf-8")
    (root / "model_health.json").write_text(json.dumps({
        "overall_status": "Status.PASS",
        "health_score": 99.0,
        "checks_status": {"GoodnessOfFitCheckResult": "REVIEW"},
    }), encoding="utf-8")
    (root / "posterior_diagnostics.json").write_text(json.dumps({
        "parameter_count": 2,
        "chains": 1,
        "kept_draws_per_chain": 100,
        "divergence_count": 2,
        "divergence_rate": 0.02,
    }), encoding="utf-8")
    posterior = pd.DataFrame([
        ["mu_t[week0]", 1.0, 1.0, 0.02, 90, 85, 1.02],
        ["slope_m[constant]", 0.5, 0.0, 0.0, 100, 100, np.nan],
    ], columns=["parameter", "mean", "sd", "mcse_mean", "ess_bulk", "ess_tail", "r_hat"])
    posterior.to_csv(root / "posterior_summary.csv", index=False)
    posterior[["parameter", "mean", "sd", "mcse_mean", "ess_bulk", "ess_tail", "r_hat"]].to_csv(
        root / "rhat_by_parameter.csv", index=False
    )
    actual_test = np.array(actual[2:])
    expected_test = np.array(expected[2:])
    actual_train = np.array(actual[:2])
    expected_train = np.array(expected[:2])
    actual_all = np.array(actual)
    expected_all = np.array(expected)
    metric_rows = []
    for granularity in ["national", "geo"]:
        for evaluation_set, y, pred in [
            ("Train", actual_train, expected_train),
            ("Test", actual_test, expected_test),
            ("All Data", actual_all, expected_all),
        ]:
            m = calculate_metrics(y, pred)
            for name, value in [
                ("R_Squared", m["r_squared"]),
                ("MAPE", m["mape_pct"] / 100),
                ("wMAPE", m["wmape_pct"] / 100),
            ]:
                # Geo test is an independent aggregate metric in this synthetic contract fixture.
                if granularity == "geo" and evaluation_set == "Test":
                    value = {"R_Squared": 0.69, "MAPE": 0.33, "wMAPE": 0.23}[name]
                metric_rows.append({
                    "metric": name,
                    "geo_granularity": granularity,
                    "evaluation_set": evaluation_set,
                    "value": value,
                })
    pd.DataFrame(metric_rows).to_csv(root / "predictive_accuracy.csv", index=False)
    pd.DataFrame(metric_rows).to_csv(root / "analyzer_predictive_accuracy.csv", index=False)
    pd.DataFrame([{
        "geo": "G0", "time": d.strftime("%Y-%m-%d"),
        "conversions": 100.0, "predicted_conversions": 101.0, "split": "test",
    } for d in dates[2:]]).to_csv(root / "baseline_predictions.csv", index=False)
    channel_rows = []
    for distribution, roi, mroi in [("prior", 1.8, 0.9), ("posterior", 1.2, 0.6)]:
        for metric, mult in [("mean", 1.0), ("ci_lo", 0.5), ("ci_hi", 2.0)]:
            channel_rows.append({
                "channel": "Channel0", "metric": metric, "distribution": distribution,
                "roi": roi * mult, "mroi": mroi * mult,
                "incremental_outcome": 1000 * mult,
                "pct_of_contribution": 2 * mult,
            })
    pd.DataFrame(channel_rows).to_csv(root / "analyzer_summary_metrics.csv", index=False)
    return root


def test_negative_r_squared_is_reported_not_clipped() -> None:
    result = calculate_metrics([1, 2, 3], [4, 4, 4])
    assert result["r_squared"] < 0


def test_r_squared_uses_population_variance() -> None:
    y = np.array([3.0, 5.0, 9.0])
    yhat = np.array([4.0, 4.0, 10.0])
    result = calculate_metrics(y, yhat)
    assert result["r_squared"] == pytest.approx(1 - np.mean((yhat-y)**2) / np.var(y))


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ((1.0, 500, 500, 0.01, 1.0), "PASS"),
        ((1.02, 500, 500, 0.01, 1.0), "WARNING"),
        ((1.05, 500, 500, 0.01, 1.0), "BLOCKED"),
        ((float("nan"), 1000, 1000, 0.0, 0.0), "NOT_ASSESSED"),
        ((float("nan"), 20, 20, 0.0, 1.0), "BLOCKED"),
    ],
)
def test_posterior_severity_classification(values, expected) -> None:
    assert classify_parameter(*values)[0] == expected


def test_missing_metric_export_fails_closed(tmp_path: Path) -> None:
    artifact = _artifact(tmp_path / "artifact")
    (artifact / "analyzer_predictive_accuracy.csv").unlink()
    with pytest.raises(ValueError, match="Missing required metric export"):
        run_review(artifact, tmp_path / "out")


def test_inconsistent_metric_exports_fail_closed(tmp_path: Path) -> None:
    artifact = _artifact(tmp_path / "artifact")
    other = pd.read_csv(artifact / "analyzer_predictive_accuracy.csv")
    other.loc[0, "value"] += 0.1
    other.to_csv(artifact / "analyzer_predictive_accuracy.csv", index=False)
    with pytest.raises(ValueError, match="exports disagree"):
        run_review(artifact, tmp_path / "out")


def test_posterior_export_mismatch_fails_closed(tmp_path: Path) -> None:
    artifact = _artifact(tmp_path / "artifact")
    other = pd.read_csv(artifact / "rhat_by_parameter.csv")
    other.loc[0, "ess_bulk"] += 1
    other.to_csv(artifact / "rhat_by_parameter.csv", index=False)
    with pytest.raises(ValueError, match="disagree on ess_bulk"):
        run_review(artifact, tmp_path / "out")


def test_holdout_provenance_is_required(tmp_path: Path) -> None:
    artifact = _artifact(tmp_path / "artifact")
    manifest_path = artifact / "run_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["meridian"]["holdout_kpi_excluded_from_likelihood"] = False
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="excluded from likelihood"):
        run_review(artifact, tmp_path / "out")


def test_idempotent_outputs_and_channel_warning(tmp_path: Path) -> None:
    artifact = _artifact(tmp_path / "artifact")
    first = run_review(artifact, tmp_path / "out")
    files = [
        "model_diagnostics_review.json",
        "model_diagnostics_review.md",
        "national_holdout_error_analysis.csv",
        "posterior_risk_register.csv",
    ]
    content = {name: (tmp_path / "out" / name).read_bytes() for name in files}
    second = run_review(artifact, tmp_path / "out")
    assert first == second
    assert content == {name: (tmp_path / "out" / name).read_bytes() for name in files}
    assert first["disposition"] == "BLOCKED_FOR_CAMPAIGN_USE"
    assert first["channel_review"]["status"] == "WARNING"
    assert first["posterior_review"]["divergence_rate"] == pytest.approx(0.02)
    risk = pd.read_csv(tmp_path / "out" / "posterior_risk_register.csv")
    assert {"PASS", "WARNING", "NOT_ASSESSED"}.issubset(set(risk.severity))


def test_wrong_holdout_chart_dates_fail_closed(tmp_path: Path) -> None:
    artifact = _artifact(tmp_path / "artifact")
    manifest_path = artifact / "run_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["meridian"]["holdout_end"] = "2024-01-29"
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="train/holdout dates"):
        run_review(artifact, tmp_path / "out")
