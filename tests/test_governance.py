from __future__ import annotations

import csv
import json

from mmm_decision_lab.config import DATASET_URL, SOURCE_COMMIT, SOURCE_GIT_BLOB_SHA1
from mmm_decision_lab.governance import assess_run
from mmm_decision_lab.sensitivity import build_sensitivity_matrix


def _write_json(path, value) -> None:
    path.write_text(json.dumps(value), encoding="utf-8")


def _write_csv(path, contents: str) -> None:
    path.write_text(contents, encoding="utf-8")


def _complete_artifact_set(root) -> None:
    profile = {
        "rows": 6240,
        "geographies": 40,
        "weeks": 156,
        "start_date": "2021-01-25",
        "end_date": "2024-01-15",
        "geography_ids": [f"Geo{index}" for index in range(40)],
    }
    quality = {
        **profile,
        "checks": {
            "required_schema": True,
            "unique_geo_week": True,
            "no_required_missingness": True,
            "finite_numeric_fields": True,
            "nonnegative_kpi_and_media": True,
            "positive_population_and_revenue_per_kpi": True,
            "consecutive_weekly_dates": True,
            "balanced_panel": True,
            "paid_media_variation": True,
        },
    }
    _write_json(root / "data_quality.json", quality)
    _write_json(root / "data_profile.json", profile)

    inventory = [
        "meridian_model.binpb",
        "model_health.html",
        "analyzer_summary_metrics.csv",
        "channel_summary.csv",
    ]
    meridian = {
        "framework": "Google Meridian",
        "framework_version": "2.2.2",
        "profile": "standard",
        "decision_grade_sampling_profile": True,
        "chains": 4,
        "adapt_draws_per_chain": 1000,
        "burnin_draws_per_chain": 500,
        "kept_draws_per_chain": 1000,
        "prior_draws": 500,
        "training_start": "2021-01-25",
        "training_end": "2023-10-16",
        "holdout_start": "2023-10-23",
        "holdout_end": "2024-01-15",
        "holdout_weeks": 13,
        "holdout_kpi_excluded_from_likelihood": True,
        "optimization_start": "2021-01-25",
        "optimization_end": "2023-10-16",
        "artifacts": inventory,
    }
    _write_json(
        root / "run_manifest.json",
        {
            "dataset_url": DATASET_URL,
            "dataset_source_commit": SOURCE_COMMIT,
            "dataset_git_blob_sha1": SOURCE_GIT_BLOB_SHA1,
            "dataset_rows": profile["rows"],
            "data_profile": profile,
            "meridian": meridian,
        },
    )
    _write_json(
        root / "baseline_metrics.json",
        {
            "train_rows": 100,
            "test_rows": 20,
            "r_squared": 0.6,
            "mae": 10.0,
            "rmse": 12.0,
            "train_end": "2023-10-16",
            "test_start": "2023-10-23",
        },
    )
    _write_json(
        root / "model_health.json",
        {
            "overall_status": "PASS",
            "health_score": 0.9,
            "checks_status": {"convergence": "PASS", "model_fit": "PASS"},
        },
    )
    _write_json(
        root / "posterior_diagnostics.json",
        {
            "max_r_hat": 1.003,
            "parameters_r_hat_over_1_01": 0,
            "parameters_r_hat_over_1_05": 0,
            "divergence_count": 0,
            "divergence_rate": 0.0,
        },
    )
    _write_json(
        root / "calibration_readiness.json",
        {"status": "NO_EXPERIMENTS_AVAILABLE", "experiment_count": 0},
    )

    (root / "baseline_predictions.csv").write_text(
        "geo,time,actual,predicted\nGeo0,2023-10-23,10,11\n",
        encoding="utf-8",
    )
    (root / "meridian_model.binpb").write_bytes(b"serialized-meridian-model")
    _write_csv(root / "model_health.html", "<html>health</html>")
    _write_csv(root / "analyzer_summary_metrics.csv", "metric,value\nrevenue,100.0\n")
    _write_csv(root / "channel_summary.csv", "channel,roi\nChannel0,1.2\n")
    _write_csv(root / "rhat_diagnostics.html", "<html>rhat</html>")
    _write_csv(root / "prior_posterior_roi.html", "<html>prior posterior</html>")
    _write_csv(root / "model_fit.html", "<html>fit</html>")
    _write_csv(root / "rhat_by_parameter.csv", "parameter,r_hat,ess_bulk,ess_tail\nchannel0,1.003,500,600\nchannel1,1.002,450,550\n")
    _write_csv(root / "predictive_accuracy.csv", "geo,r_squared,mae,rmse\nGeo0,0.6,10.0,12.0\n")
    _write_csv(root / "budget_optimized.csv", "channel,spend\nChannel0,100.0\n")
    _write_csv(root / "budget_nonoptimized.csv", "channel,spend\nChannel0,100.0\n")

    scenario_records = [
        {
            "scenario_id": scenario.scenario_id,
            "status": "COMPLETE",
            "decision_evidence_eligible": True,
        }
        for scenario in build_sensitivity_matrix()
    ]
    _write_json(
        root / "sensitivity_run_manifest.json",
        {
            "scenario_count": len(scenario_records),
            "scenario_statuses": scenario_records,
            "decision_evidence_eligible_scenarios": len(scenario_records),
            "cross_workstream_lineage": {"status": "matched"},
            "evidence_integration_status": "ready_for_review",
        },
    )
    _write_json(root / "scenario_statuses.json", scenario_records)
    _write_json(root / "scenario_failure_register.json", [])
    _write_csv(root / "sensitivity_roi_mroi.csv", "scenario_id,channel,roi\nreference,Channel0,1.2\n")
    _write_csv(root / "sensitivity_allocations.csv", "scenario_id,channel,spend\nreference,Channel0,100.0\n")
    _write_csv(root / "sensitivity_predictive_accuracy.csv", "scenario_id,r_squared\nreference,0.6\n")
    _write_csv(root / "sensitivity_ranking_stability.csv", "channel,classification\nChannel0,stable\n")


def _gate(result, name: str) -> dict:
    return next(item for item in result["gates"] if item["name"] == name)


def _finding(result, finding_id: str) -> dict:
    return next(item for item in result["findings"] if item["id"] == finding_id)


def test_absent_artifacts_are_not_treated_as_passes(tmp_path) -> None:
    result = assess_run(tmp_path, write_outputs=False)

    statuses = {gate["name"]: gate["status"] for gate in result["gates"]}
    assert result["technical_readiness"] == "REVIEW_REQUIRED"
    assert result["decision_use_status"] == "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS"
    assert statuses["data_quality"] == "NOT_ASSESSED"
    assert statuses["meridian_model_health"] == "NOT_ASSESSED"
    assert statuses["primary_model_artifacts"] == "NOT_ASSESSED"
    assert statuses["posterior_diagnostics"] == "NOT_ASSESSED"
    assert statuses["predictive_metrics"] == "NOT_ASSESSED"


def test_complete_technical_evidence_does_not_approve_campaign_use(tmp_path) -> None:
    _complete_artifact_set(tmp_path)

    result = assess_run(tmp_path, write_outputs=False)

    assert result["technical_readiness"] == "REVIEW_REQUIRED"
    assert result["decision_use_status"] == "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS"
    assert _gate(result, "dataset_provenance")["status"] == "PASS"
    assert _gate(result, "primary_model_artifacts")["status"] == "PASS"
    assert _gate(result, "manifest_consistency")["status"] == "PASS"
    assert _gate(result, "posterior_diagnostics")["status"] == "PASS"
    assert _gate(result, "predictive_metrics")["status"] == "PASS"
    assert _gate(result, "sensitivity_evidence")["status"] == "PASS"
    assert _gate(result, "experiment_calibration")["status"] == "WARNING"
    assert any(item["id"] == "SCOPE-001" for item in result["findings"])
    assert any(item["id"] == "SCOPE-002" for item in result["findings"])


def test_legacy_sensitivity_summary_alone_is_not_a_pass(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    (tmp_path / "sensitivity_run_manifest.json").unlink()

    result = assess_run(tmp_path, write_outputs=False)

    assert _gate(result, "sensitivity_evidence")["status"] == "WARNING"
    assert _finding(result, "GOV-008")["severity"] == "HIGH"


def test_incomplete_standard_sensitivity_manifest_is_not_a_pass(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    manifest = json.loads((tmp_path / "sensitivity_run_manifest.json").read_text(encoding="utf-8"))
    manifest["scenario_statuses"][-1]["status"] = "NOT_RUN"
    manifest["scenario_statuses"][-1]["decision_evidence_eligible"] = False
    manifest["decision_evidence_eligible_scenarios"] = len(manifest["scenario_statuses"]) - 1
    _write_json(tmp_path / "sensitivity_run_manifest.json", manifest)
    _write_json(tmp_path / "scenario_statuses.json", manifest["scenario_statuses"])

    result = assess_run(tmp_path, write_outputs=False)

    assert _gate(result, "sensitivity_evidence")["status"] == "WARNING"
    assert _finding(result, "GOV-008")["severity"] == "HIGH"


def test_partial_or_malformed_scenario_manifest_is_not_a_pass(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    manifest = json.loads((tmp_path / "sensitivity_run_manifest.json").read_text(encoding="utf-8"))
    manifest["scenario_statuses"].pop()
    manifest["scenario_count"] = len(manifest["scenario_statuses"])
    manifest["decision_evidence_eligible_scenarios"] = len(manifest["scenario_statuses"])
    _write_json(tmp_path / "sensitivity_run_manifest.json", manifest)
    _write_json(tmp_path / "scenario_statuses.json", manifest["scenario_statuses"])

    result = assess_run(tmp_path, write_outputs=False)

    assert _gate(result, "sensitivity_evidence")["status"] != "PASS"


def test_duplicate_or_unexpected_scenario_ids_fail_closed(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    manifest = json.loads((tmp_path / "sensitivity_run_manifest.json").read_text(encoding="utf-8"))
    manifest["scenario_statuses"][-1]["scenario_id"] = manifest["scenario_statuses"][0]["scenario_id"]
    _write_json(tmp_path / "sensitivity_run_manifest.json", manifest)
    _write_json(tmp_path / "scenario_statuses.json", manifest["scenario_statuses"])

    result = assess_run(tmp_path, write_outputs=False)

    assert _gate(result, "sensitivity_evidence")["status"] == "FAIL"
    assert "duplicate" in _gate(result, "sensitivity_evidence")["summary"]


def test_missing_primary_model_artifact_blocks_readiness(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    (tmp_path / "meridian_model.binpb").unlink()

    result = assess_run(tmp_path, write_outputs=False)

    assert _gate(result, "primary_model_artifacts")["status"] == "NOT_ASSESSED"
    assert _finding(result, "GOV-016")["severity"] == "HIGH"


def test_invalid_dataset_provenance_is_a_critical_failure(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    manifest = json.loads((tmp_path / "run_manifest.json").read_text(encoding="utf-8"))
    manifest["dataset_source_commit"] = "not-a-commit"
    _write_json(tmp_path / "run_manifest.json", manifest)

    result = assess_run(tmp_path, write_outputs=False)

    assert _gate(result, "dataset_provenance")["status"] == "FAIL"
    assert result["technical_readiness"] == "NOT_READY"
    assert _finding(result, "GOV-010")["severity"] == "CRITICAL"


def test_missing_predictive_metrics_cannot_pass(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    (tmp_path / "predictive_accuracy.csv").unlink()

    result = assess_run(tmp_path, write_outputs=False)

    assert _gate(result, "predictive_metrics")["status"] == "NOT_ASSESSED"
    assert _finding(result, "GOV-013")["severity"] == "HIGH"


def test_empty_or_nonfinite_predictive_metrics_fail_closed(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    _write_csv(tmp_path / "predictive_accuracy.csv", "geo,r_squared,mae\nGeo0,nan,10.0\n")

    result = assess_run(tmp_path, write_outputs=False)

    assert _gate(result, "predictive_metrics")["status"] == "FAIL"
    assert _finding(result, "GOV-013")["severity"] == "HIGH"


def test_missing_numeric_posterior_diagnostics_cannot_pass_on_plot_presence(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    (tmp_path / "posterior_diagnostics.json").unlink()
    (tmp_path / "rhat_by_parameter.csv").unlink()

    result = assess_run(tmp_path, write_outputs=False)

    assert _gate(result, "posterior_diagnostics")["status"] == "NOT_ASSESSED"
    assert _finding(result, "GOV-014")["severity"] == "HIGH"


def test_failed_numeric_convergence_blocks_readiness(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    diagnostics = json.loads((tmp_path / "posterior_diagnostics.json").read_text(encoding="utf-8"))
    diagnostics["max_r_hat"] = 1.025
    diagnostics["parameters_r_hat_over_1_01"] = 1
    _write_json(tmp_path / "posterior_diagnostics.json", diagnostics)
    _write_csv(
        tmp_path / "rhat_by_parameter.csv",
        "parameter,r_hat,ess_bulk,ess_tail\nchannel0,1.025,500,600\nchannel1,1.002,450,550\n",
    )

    result = assess_run(tmp_path, write_outputs=False)

    assert _gate(result, "posterior_diagnostics")["status"] == "FAIL"
    assert result["technical_readiness"] == "NOT_READY"
    assert _finding(result, "GOV-012")["severity"] == "HIGH"


def test_zero_variance_blank_rhat_is_explicitly_unassessed(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    diagnostics = json.loads((tmp_path / "posterior_diagnostics.json").read_text(encoding="utf-8"))
    diagnostics.update({"chains": 4, "kept_draws_per_chain": 1000, "parameter_count": 3})
    _write_json(tmp_path / "posterior_diagnostics.json", diagnostics)
    _write_csv(
        tmp_path / "rhat_by_parameter.csv",
        "parameter,mean,sd,ess_bulk,ess_tail,r_hat\n"
        "channel0,1.2,0.1,500,600,1.003\n"
        "channel1,1.1,0.2,450,550,1.002\n"
        "slope_m[Channel0],1.0,0.0,4000,4000,\n",
    )

    result = assess_run(tmp_path, write_outputs=False)
    gate = _gate(result, "posterior_diagnostics")

    assert gate["status"] == "WARNING"
    assert "1 zero-variance parameters" in gate["summary"]
    assert _finding(result, "GOV-012")["severity"] == "MODERATE"


def test_blank_rhat_without_zero_variance_and_full_ess_is_not_assessed(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    diagnostics = json.loads((tmp_path / "posterior_diagnostics.json").read_text(encoding="utf-8"))
    diagnostics.update({"chains": 4, "kept_draws_per_chain": 1000, "parameter_count": 2})
    _write_json(tmp_path / "posterior_diagnostics.json", diagnostics)
    _write_csv(
        tmp_path / "rhat_by_parameter.csv",
        "parameter,mean,sd,ess_bulk,ess_tail,r_hat\n"
        "channel0,1.2,0.1,500,600,1.003\n"
        "slope_m[Channel0],1.0,0.1,3999,4000,\n",
    )

    result = assess_run(tmp_path, write_outputs=False)

    assert _gate(result, "posterior_diagnostics")["status"] == "NOT_ASSESSED"
    assert "non-constant or incompletely sampled" in _gate(
        result, "posterior_diagnostics"
    )["summary"]


def test_divergences_are_preserved_as_a_warning(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    diagnostics = json.loads((tmp_path / "posterior_diagnostics.json").read_text(encoding="utf-8"))
    diagnostics["divergence_count"] = 2
    diagnostics["divergence_rate"] = 0.002
    _write_json(tmp_path / "posterior_diagnostics.json", diagnostics)

    result = assess_run(tmp_path, write_outputs=False)

    assert _gate(result, "posterior_diagnostics")["status"] == "WARNING"
    assert _finding(result, "GOV-012")["severity"] == "MODERATE"


def test_failed_native_model_health_blocks_readiness(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    health = json.loads((tmp_path / "model_health.json").read_text(encoding="utf-8"))
    health["overall_status"] = "FAIL"
    health["checks_status"]["convergence"] = "FAIL"
    _write_json(tmp_path / "model_health.json", health)

    result = assess_run(tmp_path, write_outputs=False)

    assert _gate(result, "meridian_model_health")["status"] == "FAIL"
    assert _finding(result, "GOV-006")["severity"] == "HIGH"


def test_missing_experiment_calibration_remains_explicitly_unassessed(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    (tmp_path / "calibration_readiness.json").unlink()

    result = assess_run(tmp_path, write_outputs=False)

    assert _gate(result, "experiment_calibration")["status"] == "NOT_ASSESSED"
    assert result["decision_use_status"] == "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS"
    assert _finding(result, "SCOPE-002")["severity"] == "MODERATE"


def test_missing_allocation_evidence_cannot_pass(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    (tmp_path / "budget_optimized.csv").unlink()

    result = assess_run(tmp_path, write_outputs=False)

    assert _gate(result, "allocation_evidence")["status"] == "NOT_ASSESSED"
    assert _finding(result, "GOV-007")["severity"] == "HIGH"


def test_conflicting_model_manifests_are_a_critical_failure(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    manifest = json.loads((tmp_path / "run_manifest.json").read_text(encoding="utf-8"))
    manifest["dataset_rows"] = 6241
    _write_json(tmp_path / "run_manifest.json", manifest)

    result = assess_run(tmp_path, write_outputs=False)

    assert _gate(result, "manifest_consistency")["status"] == "FAIL"
    assert result["technical_readiness"] == "NOT_READY"
    assert _finding(result, "GOV-018")["severity"] == "CRITICAL"


def test_inconsistent_meridian_artifact_inventory_is_a_critical_failure(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    manifest = json.loads((tmp_path / "run_manifest.json").read_text(encoding="utf-8"))
    manifest["meridian"]["artifacts"].remove("channel_summary.csv")
    _write_json(tmp_path / "run_manifest.json", manifest)

    result = assess_run(tmp_path, write_outputs=False)

    assert _gate(result, "manifest_consistency")["status"] == "FAIL"
    assert _finding(result, "GOV-018")["severity"] == "CRITICAL"


def test_standard_profile_label_with_conflicting_sampling_controls_fails(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    manifest = json.loads((tmp_path / "run_manifest.json").read_text(encoding="utf-8"))
    manifest["meridian"]["kept_draws_per_chain"] = 200
    _write_json(tmp_path / "run_manifest.json", manifest)

    result = assess_run(tmp_path, write_outputs=False)

    assert _gate(result, "meridian_sampling")["status"] == "FAIL"


def test_numeric_rhat_fallback_is_accepted_without_html_plot(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    (tmp_path / "rhat_diagnostics.html").unlink()

    result = assess_run(tmp_path, write_outputs=False)

    assert _gate(result, "posterior_diagnostics")["status"] == "PASS"
    assert _gate(result, "diagnostic_artifacts")["status"] == "PASS"


def test_governance_findings_register_preserves_all_fields_and_unresolved_items(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    (tmp_path / "predictive_accuracy.csv").unlink()

    result = assess_run(tmp_path, write_outputs=True)
    expected_columns = {
        "id", "severity", "category", "title", "description", "evidence",
        "impact", "recommendation", "status",
    }
    with (tmp_path / "governance_findings.csv").open(
        "r", newline="", encoding="utf-8"
    ) as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        assert set(reader.fieldnames or []) == expected_columns

    assert len({row["id"] for row in rows}) == len(rows)
    assert all(all(row.get(key, "").strip() for key in expected_columns) for row in rows)
    summary = (tmp_path / "governance_summary.md").read_text(encoding="utf-8")
    assert "unresolved HIGH/CRITICAL findings" in summary
    assert _finding(result, "GOV-013")["id"] in summary
    assert "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS" in summary


def test_governance_outputs_are_written(tmp_path) -> None:
    result = assess_run(tmp_path)

    assert (tmp_path / "governance_assessment.json").is_file()
    assert (tmp_path / "governance_findings.csv").is_file()
    assert (tmp_path / "governance_summary.md").is_file()
    assert result["decision_use_status"] == "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS"
