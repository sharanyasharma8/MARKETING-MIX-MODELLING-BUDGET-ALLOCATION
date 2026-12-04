from __future__ import annotations

import json

from mmm_decision_lab.governance import assess_run


def _write_json(path, value) -> None:
    path.write_text(json.dumps(value), encoding="utf-8")


def _complete_artifact_set(root) -> None:
    _write_json(
        root / "data_quality.json",
        {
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
            }
        },
    )
    _write_json(
        root / "run_manifest.json",
        {
            "dataset_url": "https://example.invalid/simulated.csv",
            "dataset_source_commit": "a" * 40,
            "dataset_git_blob_sha1": "b" * 40,
            "meridian": {
                "profile": "standard",
                "decision_grade_sampling_profile": True,
                "holdout_start": "2023-11-01",
                "holdout_end": "2023-11-29",
                "optimization_end": "2023-10-25",
            },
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
            "train_end": "2023-10-25",
            "test_start": "2023-11-01",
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
    (root / "baseline_predictions.csv").write_text(
        "geo,time,actual,predicted\nGeo0,2023-11-01,10,11\n",
        encoding="utf-8",
    )
    for filename in (
        "rhat_diagnostics.html",
        "prior_posterior_roi.html",
        "model_fit.html",
        "predictive_accuracy.csv",
        "budget_optimized.csv",
        "budget_nonoptimized.csv",
        "sensitivity_report.json",
    ):
        (root / filename).write_text("evidence\n", encoding="utf-8")

    # A governance PASS requires the real seven-scenario run contract, not just
    # the presence of a legacy summary/report file.
    _write_json(
        root / "sensitivity_run_manifest.json",
        {
            "scenario_count": 7,
            "scenario_statuses": [
                {
                    "scenario_id": f"scenario-{index}",
                    "status": "COMPLETE",
                    "decision_evidence_eligible": True,
                }
                for index in range(7)
            ],
            "decision_evidence_eligible_scenarios": 7,
            "cross_workstream_lineage": {"status": "matched"},
        },
    )


def test_absent_artifacts_are_not_treated_as_passes(tmp_path) -> None:
    result = assess_run(tmp_path, write_outputs=False)

    statuses = {gate["name"]: gate["status"] for gate in result["gates"]}
    assert result["technical_readiness"] == "REVIEW_REQUIRED"
    assert result["decision_use_status"] == "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS"
    assert statuses["data_quality"] == "NOT_ASSESSED"
    assert statuses["meridian_model_health"] == "NOT_ASSESSED"


def test_complete_evidence_only_reaches_independent_review(tmp_path) -> None:
    _complete_artifact_set(tmp_path)

    result = assess_run(tmp_path, write_outputs=False)

    assert result["technical_readiness"] == "READY_FOR_INDEPENDENT_REVIEW"
    assert result["decision_use_status"] == "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS"
    assert any(item["id"] == "SCOPE-001" for item in result["findings"])
    assert any(item["id"] == "SCOPE-002" for item in result["findings"])


def test_legacy_sensitivity_summary_alone_is_not_a_pass(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    (tmp_path / "sensitivity_run_manifest.json").unlink()

    result = assess_run(tmp_path, write_outputs=False)

    gate = next(item for item in result["gates"] if item["name"] == "sensitivity_evidence")
    assert gate["status"] == "WARNING"


def test_incomplete_standard_sensitivity_manifest_is_not_a_pass(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    manifest = json.loads((tmp_path / "sensitivity_run_manifest.json").read_text(encoding="utf-8"))
    manifest["scenario_statuses"][-1]["status"] = "NOT_RUN"
    manifest["decision_evidence_eligible_scenarios"] = 6
    _write_json(tmp_path / "sensitivity_run_manifest.json", manifest)

    result = assess_run(tmp_path, write_outputs=False)

    gate = next(item for item in result["gates"] if item["name"] == "sensitivity_evidence")
    assert gate["status"] == "WARNING"


def test_failed_data_gate_and_optimizer_holdout_overlap_block_review(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    quality = json.loads((tmp_path / "data_quality.json").read_text(encoding="utf-8"))
    quality["checks"]["unique_geo_week"] = False
    _write_json(tmp_path / "data_quality.json", quality)
    manifest = json.loads((tmp_path / "run_manifest.json").read_text(encoding="utf-8"))
    manifest["meridian"]["optimization_end"] = "2023-11-07"
    _write_json(tmp_path / "run_manifest.json", manifest)

    result = assess_run(tmp_path, write_outputs=False)

    assert result["technical_readiness"] == "NOT_READY"
    statuses = {gate["name"]: gate["status"] for gate in result["gates"]}
    assert statuses["data_quality"] == "FAIL"
    assert statuses["evaluation_separation"] == "FAIL"
    severities = {item["id"]: item["severity"] for item in result["findings"]}
    assert severities["DQ-002"] == "CRITICAL"
    assert severities["GOV-003"] == "CRITICAL"


def test_smoke_profile_is_flagged_as_not_decision_grade(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    manifest = json.loads((tmp_path / "run_manifest.json").read_text(encoding="utf-8"))
    manifest["meridian"]["profile"] = "smoke"
    manifest["meridian"]["decision_grade_sampling_profile"] = False
    _write_json(tmp_path / "run_manifest.json", manifest)

    result = assess_run(tmp_path, write_outputs=False)

    statuses = {gate["name"]: gate["status"] for gate in result["gates"]}
    assert statuses["meridian_sampling"] == "WARNING"
    assert any(item["id"] == "GOV-004" for item in result["findings"])


def test_numeric_rhat_exports_are_accepted_when_plot_is_unavailable(tmp_path) -> None:
    _complete_artifact_set(tmp_path)
    (tmp_path / "rhat_diagnostics.html").unlink()
    (tmp_path / "posterior_diagnostics.json").write_text(
        json.dumps(
            {
                "max_r_hat": 1.003,
                "parameters_r_hat_over_1_01": 0,
                "parameters_r_hat_over_1_05": 0,
                "divergence_count": 0,
                "divergence_rate": 0.0,
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "rhat_by_parameter.csv").write_text(
        "parameter,r_hat\nchannel0,1.003\n",
        encoding="utf-8",
    )

    result = assess_run(tmp_path, write_outputs=False)

    gate = next(item for item in result["gates"] if item["name"] == "diagnostic_artifacts")
    assert gate["status"] == "PASS"
    assert "posterior_diagnostics.json" in gate["evidence"]


def test_governance_outputs_are_written(tmp_path) -> None:
    result = assess_run(tmp_path)

    assert (tmp_path / "governance_assessment.json").is_file()
    assert (tmp_path / "governance_findings.csv").is_file()
    assert (tmp_path / "governance_summary.md").is_file()
    assert result["decision_use_status"] == "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS"
