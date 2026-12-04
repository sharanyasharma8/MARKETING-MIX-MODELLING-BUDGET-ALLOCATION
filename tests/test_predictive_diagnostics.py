from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from mmm_decision_lab import predictive_diagnostics
from mmm_decision_lab.predictive_diagnostics import (
    DEFAULT_ARTIFACT_ID,
    DEFAULT_ARTIFACT_SHA256,
    DEFAULT_MODEL_COMMIT,
    DEFAULT_RUN_HEAD_SHA,
    DEFAULT_WORKFLOW_RUN_ID,
    PRIMARY_MANIFEST_EXPECTATIONS,
    TASK_BRIEF_WORKFLOW_RUN_ID,
    _load_accuracy_exports,
    _load_model_fit_series,
    _posterior_risk_register,
    _primary_manifest_mismatches,
    _validate_posterior_exports,
    calculate_metrics,
    run_review,
)


def _make_accuracy(path, train_actual, train_predicted, test_actual, test_predicted):
    sets = {
        "Train": (train_actual, train_predicted),
        "Test": (test_actual, test_predicted),
        "All Data": (train_actual + test_actual, train_predicted + test_predicted),
    }
    rows = []
    for evaluation_set, (actual, predicted) in sets.items():
        metrics = calculate_metrics(actual, predicted)
        for metric, value in (
            ("R_Squared", metrics["r_squared"]),
            ("MAPE", metrics["mape_pct"] / 100.0),
            ("wMAPE", metrics["wmape_pct"] / 100.0),
        ):
            for granularity in ("geo", "national"):
                rows.append(
                    {
                        "metric": metric,
                        "geo_granularity": granularity,
                        "evaluation_set": evaluation_set,
                        "value": value,
                    }
                )
    pd.DataFrame(rows).to_csv(path, index=False)


def _make_chart(path, rows):
    spec = {"datasets": {"synthetic": rows}}
    path.write_text(
        "<html><script>var spec = "
        + json.dumps(spec)
        + ";\n      var embedOpt = {}; </script></html>",
        encoding="utf-8",
    )


def _make_artifact(tmp_path):
    artifact = tmp_path / "artifact"
    artifact.mkdir()
    output = tmp_path / "out"
    (artifact / "run_manifest.json").write_text(
        json.dumps(
            {
                "project": "Synthetic MMM",
                "created_at_utc": "2026-01-01T00:00:00Z",
                "dataset_url": "https://example.invalid/data.csv",
                "dataset_source_commit": "a" * 40,
                "dataset_git_blob_sha1": "b" * 40,
                "dataset_rows": 312,
                "data_profile": {"geographies": 2},
                "meridian": {
                    "framework_version": "2.2.2",
                    "profile": "standard",
                    "chains": 2,
                    "kept_draws_per_chain": 10,
                    "seed": 7,
                    "training_start": "2023-12-25",
                    "training_end": "2024-01-01",
                    "holdout_start": "2024-01-08",
                    "holdout_end": "2024-01-15",
                    "holdout_kpi_excluded_from_likelihood": True,
                },
            }
        ),
        encoding="utf-8",
    )
    (artifact / "model_health.json").write_text(
        json.dumps({"overall_status": "Status.PASS", "health_score": 99.0}), encoding="utf-8"
    )
    (artifact / "posterior_diagnostics.json").write_text(
        json.dumps(
            {
                "chains": 2,
                "kept_draws_per_chain": 10,
                "parameter_count": 3,
                "divergence_count": 1,
                "divergence_rate": 0.05,
            }
        ),
        encoding="utf-8",
    )

    # National values are sums of two geographies.
    rows = []
    # Three dates ensure the holdout includes two weekly points.
    records = [
        ("2023-12-25", "actual", 180.0, 180.0, 180.0),
        ("2023-12-25", "expected", 179.0, 160.0, 200.0),
        ("2023-12-25", "baseline", 175.0, 155.0, 195.0),
        ("2024-01-01", "actual", 200.0, 200.0, 200.0),
        ("2024-01-01", "expected", 202.0, 180.0, 220.0),
        ("2024-01-01", "baseline", 195.0, 175.0, 215.0),
        ("2024-01-08", "actual", 220.0, 220.0, 220.0),
        ("2024-01-08", "expected", 216.0, 180.0, 250.0),
        ("2024-01-08", "baseline", 205.0, 170.0, 240.0),
        ("2024-01-15", "actual", 240.0, 240.0, 240.0),
        ("2024-01-15", "expected", 250.0, 180.0, 300.0),
        ("2024-01-15", "baseline", 220.0, 160.0, 280.0),
    ]
    for time, kind, mean, lo, hi in records:
        rows.append({"time": time, "type": kind, "mean": mean, "ci_lo": lo, "ci_hi": hi})
    _make_chart(artifact / "model_fit.html", rows)

    accuracy_path = artifact / "predictive_accuracy.csv"
    _make_accuracy(accuracy_path, [180.0, 200.0], [179.0, 202.0], [220.0, 240.0], [216.0, 250.0])
    (artifact / "analyzer_predictive_accuracy.csv").write_text(
        accuracy_path.read_text(encoding="utf-8"), encoding="utf-8"
    )

    baseline = pd.DataFrame(
        [
            {"geo": geo, "time": date, "conversions": actual_value, "predicted_conversions": pred_value, "split": "test"}
            for geo, date, actual_value, pred_value in [
                ("A", "2024-01-08", 110.0, 108.0),
                ("B", "2024-01-08", 110.0, 108.0),
                ("A", "2024-01-15", 120.0, 125.0),
                ("B", "2024-01-15", 120.0, 125.0),
            ]
        ]
    )
    baseline.to_csv(artifact / "baseline_predictions.csv", index=False)
    posterior = pd.DataFrame(
        [
            {"parameter": "mu_t[1]", "mean": 0.5, "sd": 0.2, "mcse_mean": 0.02, "mcse_sd": 0.01, "ess_bulk": 80, "ess_tail": 70, "r_hat": 1.04},
            {"parameter": "beta_m[A]", "mean": 0.3, "sd": 0.1, "mcse_mean": 0.001, "mcse_sd": 0.001, "ess_bulk": 800, "ess_tail": 700, "r_hat": 1.00},
            {"parameter": "slope_m[A]", "mean": 1.0, "sd": 0.0, "mcse_mean": 0.0, "mcse_sd": 0.0, "ess_bulk": 20, "ess_tail": 20, "r_hat": np.nan},
        ]
    )
    posterior.to_csv(artifact / "posterior_summary.csv", index=False)
    posterior[["parameter", "r_hat", "ess_bulk", "ess_tail"]].to_csv(
        artifact / "rhat_by_parameter.csv", index=False
    )
    channel_rows = []
    for channel, prior_roi, post_roi in [("Channel0", 1.5, 1.0), ("Channel1", 1.7, 1.2)]:
        for distribution, roi, mroi in [("prior", prior_roi, 0.5), ("posterior", post_roi, 0.4)]:
            for metric, value in [("mean", roi), ("ci_lo", 0.2), ("ci_hi", 2.5)]:
                channel_rows.append(
                    {
                        "channel": channel,
                        "metric": metric,
                        "distribution": distribution,
                        "roi": value,
                        "mroi": mroi if metric == "mean" else value / 2,
                        "incremental_outcome": value * 10,
                        "pct_of_contribution": value * 2,
                    }
                )
    pd.DataFrame(channel_rows).to_csv(artifact / "analyzer_summary_metrics.csv", index=False)
    return artifact, output


def test_meridian_r_squared_can_be_negative():
    metrics = calculate_metrics([10.0, 11.0, 9.0], [20.0, 20.0, 20.0])
    assert metrics["r_squared"] < 0


def test_metrics_use_population_variance_and_reconcile():
    metrics = calculate_metrics([10.0, 20.0], [12.0, 18.0])
    expected = 1 - np.mean(np.array([2.0, -2.0]) ** 2) / np.var([10.0, 20.0])
    assert metrics["r_squared"] == pytest.approx(expected)


def test_missing_metric_export_is_rejected(tmp_path):
    pd.DataFrame().to_csv(tmp_path / "predictive_accuracy.csv", index=False)
    with pytest.raises(ValueError, match="missing"):
        _load_accuracy_exports(tmp_path)


def test_inconsistent_metric_export_is_rejected(tmp_path):
    _make_accuracy(tmp_path / "predictive_accuracy.csv", [8.0, 9.0], [8.5, 8.8], [10.0, 20.0], [11.0, 19.0])
    _make_accuracy(tmp_path / "analyzer_predictive_accuracy.csv", [8.0, 9.0], [8.5, 8.8], [10.0, 20.0], [12.0, 18.0])
    with pytest.raises(ValueError, match="values differ"):
        _load_accuracy_exports(tmp_path)


def test_incomplete_geo_metric_grid_is_rejected(tmp_path):
    _make_accuracy(
        tmp_path / "predictive_accuracy.csv",
        [8.0, 9.0],
        [8.5, 8.8],
        [10.0, 20.0],
        [11.0, 19.0],
    )
    frame = pd.read_csv(tmp_path / "predictive_accuracy.csv")
    frame = frame[~((frame.geo_granularity == "geo") & (frame.metric == "R_Squared"))]
    frame.to_csv(tmp_path / "predictive_accuracy.csv", index=False)
    frame.to_csv(tmp_path / "analyzer_predictive_accuracy.csv", index=False)
    with pytest.raises(ValueError, match="incomplete or unexpected metric grid"):
        _load_accuracy_exports(tmp_path)


def test_duplicate_metric_keys_are_rejected(tmp_path):
    _make_accuracy(tmp_path / "predictive_accuracy.csv", [8.0, 9.0], [8.5, 8.8], [10.0, 20.0], [11.0, 19.0])
    frame = pd.read_csv(tmp_path / "predictive_accuracy.csv")
    pd.concat([frame, frame.iloc[[0]]]).to_csv(tmp_path / "analyzer_predictive_accuracy.csv", index=False)
    with pytest.raises(ValueError, match="duplicate"):
        _load_accuracy_exports(tmp_path)


def test_model_fit_series_parses_expected_and_actual(tmp_path):
    path = tmp_path / "model_fit.html"
    _make_chart(
        path,
        [
            {"time": "2024-01-01", "type": "actual", "mean": 100, "ci_lo": 100, "ci_hi": 100},
            {"time": "2024-01-01", "type": "expected", "mean": 110, "ci_lo": 90, "ci_hi": 120},
        ],
    )
    series = _load_model_fit_series(path)
    assert series.loc[0, "mean_actual"] == 100
    assert series.loc[0, "mean_expected"] == 110


def test_posterior_severity_handles_undefined_rhat_and_low_ess():
    posterior = pd.DataFrame(
        [
            {"parameter": "mu_t[1]", "mean": 0.5, "sd": 0.2, "mcse_mean": 0.03, "mcse_sd": 0.01, "ess_bulk": 80, "ess_tail": 70, "r_hat": 1.04},
            {"parameter": "beta_m[1]", "mean": 0.3, "sd": 0.1, "mcse_mean": 0.001, "mcse_sd": 0.001, "ess_bulk": 800, "ess_tail": 700, "r_hat": 1.0},
            {"parameter": "fixed[1]", "mean": 1.0, "sd": 0.0, "mcse_mean": 0.0, "mcse_sd": 0.0, "ess_bulk": 4000, "ess_tail": 4000, "r_hat": np.nan},
            {"parameter": "bad[1]", "mean": 0.3, "sd": 0.1, "mcse_mean": 0.03, "mcse_sd": 0.01, "ess_bulk": 20, "ess_tail": 20, "r_hat": 1.06},
        ]
    )
    diagnostics = {"chains": 4, "kept_draws_per_chain": 1000, "divergence_count": 62}
    manifest = {"meridian": {"chains": 4, "kept_draws_per_chain": 1000}}
    risk, summary = _posterior_risk_register(posterior, diagnostics, manifest)
    severities = dict(zip(risk.parameter, risk.severity, strict=False))
    assert severities["mu_t[1]"] == "WARNING"
    assert severities["beta_m[1]"] == "PASS"
    assert severities["fixed[1]"] == "NOT_ASSESSED"
    assert severities["bad[1]"] == "BLOCKED"
    assert summary["divergence_count"] == 62
    assert summary["divergence_rate"] == pytest.approx(0.0155)


def test_undefined_rhat_with_variable_posterior_is_blocked():
    posterior = pd.DataFrame(
        [{"parameter": "bad[1]", "mean": 0.3, "sd": 0.1, "mcse_mean": 0.01, "mcse_sd": 0.01, "ess_bulk": 100, "ess_tail": 100, "r_hat": np.nan}]
    )
    risk, _ = _posterior_risk_register(
        posterior,
        {"chains": 2, "kept_draws_per_chain": 10, "divergence_count": 0},
        {"meridian": {"chains": 2, "kept_draws_per_chain": 10}},
    )
    assert risk.loc[0, "severity"] == "BLOCKED"


def test_posterior_exports_must_match(tmp_path):
    posterior = pd.DataFrame(
        [{"parameter": "x[1]", "r_hat": 1.0, "ess_bulk": 900, "ess_tail": 800}]
    )
    pd.DataFrame(
        [{"parameter": "x[1]", "r_hat": 1.02, "ess_bulk": 900, "ess_tail": 800}]
    ).to_csv(tmp_path / "rhat_by_parameter.csv", index=False)
    with pytest.raises(ValueError, match="disagree on r_hat"):
        _validate_posterior_exports(
            tmp_path,
            posterior,
            {"parameter_count": 1, "parameters_r_hat_over_1_01": 0, "chains": 2, "kept_draws_per_chain": 10, "divergence_count": 0, "divergence_rate": 0.0},
        )


def test_holdout_boundary_mismatch_is_rejected(tmp_path):
    artifact, output = _make_artifact(tmp_path)
    manifest = json.loads((artifact / "run_manifest.json").read_text())
    manifest["meridian"]["holdout_end"] = "2024-01-22"
    (artifact / "run_manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="holdout boundaries"):
        run_review(artifact, output)


def test_review_outputs_are_idempotent_and_include_ols_comparison(tmp_path):
    artifact, output = _make_artifact(tmp_path)
    panel = pd.DataFrame(
        [
            {"geo": geo, "time": date, "revenue_per_conversion": 1.0}
            for geo in ("A", "B")
            for date in ("2024-01-08", "2024-01-15")
        ]
    )
    panel_path = tmp_path / "rpk.csv"
    panel.to_csv(panel_path, index=False)
    first = run_review(artifact, output, panel_path, workflow_run_id=1, artifact_id=2)
    files_first = {
        name: (output / name).read_bytes()
        for name in [
            "model_diagnostics_review.json",
            "model_diagnostics_review.md",
            "national_holdout_error_analysis.csv",
            "posterior_risk_register.csv",
            "baseline_revenue_holdout.csv",
        ]
    }
    second = run_review(artifact, output, panel_path, workflow_run_id=1, artifact_id=2)
    files_second = {
        name: (output / name).read_bytes() for name in files_first
    }
    assert first["disposition"] == "BLOCKED_FOR_CAMPAIGN_USE"
    assert first["predictive_review"]["ols_comparison"]["status"] == "PASS"
    assert first["predictive_review"]["ols_national_test"] is not None
    assert first["channel_review"]["status"] == "WARNING"
    assert first["channel_review"]["all_paid_roi_intervals_share_common_overlap"] is True
    assert "not optimized-allocation uncertainty" in first["channel_review"]["interpretation"]
    assert files_first == files_second
    assert second["provenance"]["artifact_id"] == 2
    assert second["dispositions"]["provenance"] == "WARNING"
    assert second["provenance"]["artifact_run_association_status"] == "WARNING"
    assert second["dispositions"]["artifact_run_association"] == "WARNING"
    assert second["dispositions"]["task_workflow_reference"] == "WARNING"
    assert first["provenance"]["row_count"] == 312
    assert first["provenance"]["geography_count"] == 2
    assert first["provenance"]["week_count"] is None



def test_default_run_identity_does_not_pass_for_synthetic_manifest(tmp_path):
    artifact, output = _make_artifact(tmp_path)

    review = run_review(artifact, output)

    assert DEFAULT_WORKFLOW_RUN_ID == 47153434057
    assert DEFAULT_ARTIFACT_ID == 15753848694
    assert DEFAULT_MODEL_COMMIT == "d0ceb44aeeaad9e49af60d52ee183b9c61a8c5fc"
    assert DEFAULT_RUN_HEAD_SHA == DEFAULT_MODEL_COMMIT
    assert DEFAULT_ARTIFACT_SHA256 == "f9d116a2a87db0c360ff94c23bfc838f46a67ce20bd7b05400d4f1affd065abf"
    assert TASK_BRIEF_WORKFLOW_RUN_ID == 47153400053
    assert review["provenance"]["workflow_run_id"] == DEFAULT_WORKFLOW_RUN_ID
    assert review["provenance"]["artifact_id"] == DEFAULT_ARTIFACT_ID
    assert review["provenance"]["artifact_run_association_status"] == "WARNING"
    assert review["dispositions"]["provenance"] == "WARNING"
    assert review["dispositions"]["artifact_run_association"] == "WARNING"
    assert "dataset_source_commit" in review["provenance"]["manifest_identity_mismatches"]
    assert review["dispositions"]["task_workflow_reference"] == "WARNING"
    report_text = (output / "model_diagnostics_review.md").read_text()
    assert str(TASK_BRIEF_WORKFLOW_RUN_ID) in report_text
    assert str(DEFAULT_WORKFLOW_RUN_ID) in report_text


def test_canonical_primary_manifest_matches_all_reference_fields():
    manifest = {}
    for path, expected in PRIMARY_MANIFEST_EXPECTATIONS.items():
        current = manifest
        parts = path.split(".")
        for part in parts[:-1]:
            current = current.setdefault(part, {})
        current[parts[-1]] = expected

    assert _primary_manifest_mismatches(manifest) == []
    manifest["dataset_source_commit"] = "wrong-source-commit"
    assert _primary_manifest_mismatches(manifest) == ["dataset_source_commit"]


def test_revenue_panel_missing_holdout_key_is_rejected(tmp_path):
    artifact, output = _make_artifact(tmp_path)
    panel = pd.DataFrame(
        [{"geo": "A", "time": "2024-01-08", "revenue_per_conversion": 1.0}]
    )
    panel_path = tmp_path / "partial_rpk.csv"
    panel.to_csv(panel_path, index=False)
    with pytest.raises(ValueError, match="does not cover"):
        run_review(artifact, output, panel_path)

def test_artifact_run_association_requires_canonical_identity_and_manifest(tmp_path):
    artifact, output = _make_artifact(tmp_path)
    manifest_path = artifact / "run_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    # Model the exact canonical manifest explicitly. The ordinary synthetic fixture
    # must remain WARNING even when the external run/artifact/checksum tuple is right.
    for path, expected in PRIMARY_MANIFEST_EXPECTATIONS.items():
        current = manifest
        parts = path.split(".")
        for part in parts[:-1]:
            current = current.setdefault(part, {})
        current[parts[-1]] = expected
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    result = run_review(artifact, output)
    assert result["provenance"]["artifact_run_association_status"] == "PASS"
    assert result["provenance"]["manifest_identity_mismatches"] == []
    assert result["dispositions"]["task_workflow_reference"] == "WARNING"

    mismatch = run_review(artifact, tmp_path / "out-mismatch", artifact_id=3)
    assert mismatch["provenance"]["artifact_run_association_status"] == "WARNING"
    assert mismatch["dispositions"]["provenance"] == "WARNING"


def test_revenue_panel_with_full_source_schema_reconciles_without_duplicate_columns(tmp_path):
    artifact, output = _make_artifact(tmp_path)
    panel = pd.DataFrame(
        [
            {
                "geo": geo,
                "time": date,
                "conversions": conversions,
                "revenue_per_conversion": 1.0,
                "population": 1000,
                "media_spend": 12.0,
            }
            for geo, date, conversions in [
                ("A", "2024-01-08", 110.0),
                ("B", "2024-01-08", 110.0),
                ("A", "2024-01-15", 120.0),
                ("B", "2024-01-15", 120.0),
            ]
        ]
    )
    panel_path = tmp_path / "full_source_panel.csv"
    panel.to_csv(panel_path, index=False)

    result = run_review(artifact, output, panel_path)

    assert result["predictive_review"]["ols_comparison"]["status"] == "PASS"
    assert result["predictive_review"]["ols_national_test"] is not None
    revenue_output = pd.read_csv(output / "baseline_revenue_holdout.csv")
    assert set(["conversions", "revenue_per_conversion"]).issubset(revenue_output.columns)

