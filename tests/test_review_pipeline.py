from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from mmm_decision_lab.review_pipeline import (
    _compare_evidence_provenance,
    _falsification_stage,
    run_review_pipeline,
)


def _write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def _model_artifacts(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    _write_json(
        root / "run_manifest.json",
        {
            "dataset_url": "https://raw.githubusercontent.com/google/meridian/4229a279581b11ee09ad6f616324f90778480a25/meridian/data/simulated_data/csv/geo_all_channels.csv",
            "dataset_source_commit": "4229a279581b11ee09ad6f616324f90778480a25",
            "dataset_git_blob_sha1": "855e25fe5f76cc895d458f456f7a1d45ba5d87b8",
            "dataset_rows": 20,
            "data_profile": {"rows": 20, "geographies": 2, "weeks": 10, "start_date": "2024-01-01", "end_date": "2024-03-04", "geography_ids": ["G0", "G1"]},
            "meridian": {
                "profile": "standard",
                "decision_grade_sampling_profile": True,
                "holdout_kpi_excluded_from_likelihood": True,
                "training_start": "2024-01-01",
                "training_end": "2024-02-26",
                "holdout_start": "2024-03-04",
                "holdout_end": "2024-03-04",
                "optimization_start": "2024-01-01",
                "optimization_end": "2024-02-26",
                "spend_bounds_relative_to_historical_channel_allocation": [0.7, 1.3],
                "artifacts": [
                    "data_quality.json", "data_profile.json", "run_manifest.json",
                    "baseline_metrics.json", "model_health.json", "posterior_diagnostics.json",
                    "analyzer_summary_metrics.csv", "channel_summary.csv",
                    "budget_nonoptimized.csv", "budget_optimized.csv",
                    "meridian_model.binpb", "prior_posterior_roi.html", "model_fit.html",
                    "rhat_by_parameter.csv", "predictive_accuracy.csv",
                ],
            },
        },
    )
    _write_json(
        root / "data_quality.json",
        {"rows": 20, "geographies": 2, "weeks": 10, "start_date": "2024-01-01", "end_date": "2024-03-04", "checks": {
            "required_schema": True, "unique_geo_week": True, "no_required_missingness": True,
            "finite_numeric_fields": True, "nonnegative_kpi_and_media": True,
            "positive_population_and_revenue_per_kpi": True, "consecutive_weekly_dates": True,
            "balanced_panel": True,
        }},
    )
    _write_json(
        root / "data_profile.json",
        {"rows": 20, "geographies": 2, "weeks": 10, "start_date": "2024-01-01", "end_date": "2024-03-04", "geography_ids": ["G0", "G1"]},
    )
    _write_json(root / "baseline_metrics.json", {"r_squared": 0.5, "train_rows": 16, "test_rows": 4})
    _write_json(root / "model_health.json", {"overall_status": "PASS", "health_score": 0.9, "checks_status": {"convergence": "PASS"}})
    _write_json(
        root / "posterior_diagnostics.json",
        {
            "max_r_hat": 1.01,
            "divergence_count": 0,
            "convergence_gate": {
                "status": "PASS",
                "checks": {
                    "all_stochastic_parameter_rhat_defined": True,
                    "maximum_rank_normalized_rhat_at_most_1_01": True,
                    "zero_divergences": True,
                },
            },
        },
    )
    for filename in (
        "analyzer_summary_metrics.csv", "channel_summary.csv", "budget_nonoptimized.csv",
        "budget_optimized.csv", "rhat_by_parameter.csv", "predictive_accuracy.csv",
    ):
        if filename.startswith("budget_"):
            rows = [
                {"channel": f"Channel{i}", "spend": 100.0 * (i + 1), "roi": 1.2, "mroi": 0.9}
                for i in range(5)
            ]
            pd.DataFrame(rows).to_csv(root / filename, index=False)
        else:
            (root / filename).write_text("channel,value\nChannel0,1\n", encoding="utf-8")
    (root / "meridian_model.binpb").write_bytes(b"synthetic model placeholder")
    (root / "prior_posterior_roi.html").write_text("<html></html>", encoding="utf-8")
    (root / "model_fit.html").write_text("<html></html>", encoding="utf-8")
    return root




def _historical_panel() -> pd.DataFrame:
    from mmm_decision_lab.config import GEO_COLUMN, REQUIRED_COLUMNS, TIME_COLUMN

    rows = []
    dates = pd.date_range("2024-01-01", periods=10, freq="W-MON")
    for geo_index in range(2):
        for week_index, timestamp in enumerate(dates):
            row = {}
            for column in REQUIRED_COLUMNS:
                if column == GEO_COLUMN:
                    row[column] = f"G{geo_index}"
                elif column == TIME_COLUMN:
                    row[column] = timestamp
                else:
                    row[column] = float(10 + geo_index + week_index)
            rows.append(row)
    return pd.DataFrame(rows)


def _provenance() -> dict:
    return {
        "source_commit": "4229a279581b11ee09ad6f616324f90778480a25",
        "source_git_blob_sha1": "855e25fe5f76cc895d458f456f7a1d45ba5d87b8",
        "row_count": 20,
        "geography_count": 2,
        "week_count": 10,
        "panel_start": "2024-01-01",
        "panel_end": "2024-03-04",
        "geography_ids": ["G0", "G1"],
    }


def _write_complete_optional_evidence(root: Path) -> dict[str, Path]:
    dirs = {name: root / name for name in ("sensitivity", "falsification", "geo", "ident", "diagnostics", "calibration")}
    for directory in dirs.values():
        directory.mkdir(parents=True, exist_ok=True)
    records = [
        {"scenario_id": f"s{i}", "status": "COMPLETE", "decision_evidence_eligible": True}
        for i in range(7)
    ]
    _write_json(
        dirs["sensitivity"] / "sensitivity_run_manifest.json",
        {
            **_provenance(),
            "scenario_count": 7,
            "scenario_statuses": records,
            "decision_evidence_eligible_scenarios": 7,
            "cross_workstream_lineage": {"status": "matched"},
        },
    )
    (dirs["sensitivity"] / "sensitivity_report.md").write_text("# sensitivity", encoding="utf-8")
    _write_json(
        dirs["falsification"] / "falsification_results.json",
        {**_provenance(), "panel_provenance": _provenance(), "diagnostic_status": "potential_falsification_warning",
         "lineage_status": "warning", "future_media_lead_test": {"p_value": 0.00187},
         "temporal_circular_shift_placebo": {"empirical_p_value": 0.6088}},
    )
    _write_json(
        dirs["geo"] / "geographic_validation_report.json",
        {**_provenance(), "predictive_accuracy": {"status": "available", "metrics": {"R_Squared": {"by_geo_granularity": {"geo": {"heldout": 0.55}, "national": {"heldout": -2.6}}}}}},
    )
    _write_json(dirs["ident"] / "identifiability_assessment.json", {**_provenance(), "status": "review_required", "errors": [], "warnings": ["sparse channel"]})
    _write_json(
        dirs["diagnostics"] / "model_diagnostics_review.json",
        {**_provenance(), "disposition": "BLOCKED_FOR_CAMPAIGN_USE",
         "dispositions": {"national_predictive_adequacy": "FAILED", "campaign_use_approval": "BLOCKED"},
         "predictive_review": {"meridian_national_test": {"r_squared": -4.8}}},
    )
    _write_json(dirs["calibration"] / "calibration_readiness.json", {"status": "NO_EXPERIMENTS_AVAILABLE", "experiment_count": 0, "ready_for_calibration": False})
    return dirs


def test_full_pipeline_consumes_saved_evidence_without_running_models(tmp_path: Path) -> None:
    artifacts = _model_artifacts(tmp_path / "model_run")
    optional = _write_complete_optional_evidence(tmp_path / "evidence")
    result = run_review_pipeline(
        artifacts,
        tmp_path / "review",
        sensitivity_dir=optional["sensitivity"],
        falsification_dir=optional["falsification"],
        geo_validation_dir=optional["geo"],
        identifiability_dir=optional["ident"],
        diagnostics_dir=optional["diagnostics"],
        calibration_dir=optional["calibration"],
    )
    statuses = {item["name"]: item["status"] for item in result["stages"]}
    assert statuses["model_run_integrity"] == "PASS"
    assert statuses["model_health"] == "PASS"
    assert statuses["sensitivity"] == "PASS"
    assert statuses["falsification"] == "WARNING"
    assert statuses["geo_validation"] == "WARNING"
    geo_stage = next(item for item in result["stages"] if item["name"] == "geo_validation")
    assert "national held-out R-squared=-2.6" in geo_stage["summary"]
    assert statuses["diagnostics"] == "WARNING"
    assert statuses["identifiability"] == "WARNING"
    assert statuses["calibration"] == "NOT_ASSESSED"
    assert "allocation_audit" in statuses
    assert statuses["governance"] in {"WARNING", "BLOCKED"}
    assert (tmp_path / "review" / "review_pipeline.json").is_file()
    assert (tmp_path / "review" / "stakeholder_report.html").is_file()
    report = (tmp_path / "review" / "stakeholder_report.html").read_text(encoding="utf-8")
    assert "Integrated review pipeline" in report
    assert "NO_EXPERIMENTS_AVAILABLE" in report


def test_failed_strict_gate_blocks_health_but_preserves_roi_and_budget_outputs(
    tmp_path: Path,
) -> None:
    artifacts = _model_artifacts(tmp_path / "model_run")
    diagnostics_path = artifacts / "posterior_diagnostics.json"
    diagnostics = json.loads(diagnostics_path.read_text(encoding="utf-8"))
    diagnostics["convergence_gate"] = {
        "status": "FAIL",
        "checks": {
            "all_stochastic_parameter_rhat_defined": False,
            "maximum_rank_normalized_rhat_at_most_1_01": False,
            "zero_divergences": False,
        },
        "interpretation": "Strict convergence failure retained for the saved fit.",
    }
    _write_json(diagnostics_path, diagnostics)

    output = tmp_path / "review"
    result = run_review_pipeline(artifacts, output)
    statuses = {item["name"]: item["status"] for item in result["stages"]}
    health_stage = next(
        item for item in result["stages"] if item["name"] == "model_health"
    )

    assert statuses["model_run_integrity"] == "PASS"
    assert statuses["model_health"] == "BLOCKED"
    assert statuses["allocation_audit"] == "WARNING"
    assert statuses["stakeholder_report"] == "PASS"
    assert health_stage["details"]["strict_convergence_gate_status"] == "FAIL"
    assert len(health_stage["details"]["failed_strict_convergence_checks"]) == 3
    assert (output / "allocation_assessment.json").is_file()
    assert (output / "stakeholder_report.html").is_file()

    report = (output / "stakeholder_report.html").read_text(encoding="utf-8")
    assert "Strict sampler convergence gate" in report
    assert "FAILED" in report
    assert "Meridian optimized budget export" in report
    assert "Meridian baseline budget export" in report
    assert "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS" in report
    assert "not approved" in report.lower()


def test_each_missing_optional_directory_remains_not_assessed(tmp_path: Path) -> None:
    artifacts = _model_artifacts(tmp_path / "model_run")
    result = run_review_pipeline(artifacts, tmp_path / "review")
    statuses = {item["name"]: item["status"] for item in result["stages"]}
    for name in ("sensitivity", "falsification", "geo_validation", "diagnostics", "identifiability", "calibration"):
        assert statuses[name] == "NOT_ASSESSED"


def test_supplied_missing_optional_directory_is_blocked(tmp_path: Path) -> None:
    artifacts = _model_artifacts(tmp_path / "model_run")
    result = run_review_pipeline(artifacts, tmp_path / "review", sensitivity_dir=tmp_path / "missing")
    statuses = {item["name"]: item["status"] for item in result["stages"]}
    assert statuses["sensitivity"] == "BLOCKED"


def test_missing_mandatory_model_output_blocks_integrity(tmp_path: Path) -> None:
    artifacts = _model_artifacts(tmp_path / "model_run")
    (artifacts / "meridian_model.binpb").unlink()
    result = run_review_pipeline(artifacts, tmp_path / "review")
    stage = next(item for item in result["stages"] if item["name"] == "model_run_integrity")
    assert stage["status"] == "BLOCKED"
    assert "meridian_model.binpb" in stage["warnings"]


def test_invalid_holdout_overlap_blocks_model_run(tmp_path: Path) -> None:
    artifacts = _model_artifacts(tmp_path / "model_run")
    manifest = json.loads((artifacts / "run_manifest.json").read_text(encoding="utf-8"))
    manifest["meridian"]["holdout_start"] = "2024-02-19"
    _write_json(artifacts / "run_manifest.json", manifest)
    result = run_review_pipeline(artifacts, tmp_path / "review")
    stage = next(item for item in result["stages"] if item["name"] == "model_run_integrity")
    assert stage["status"] == "BLOCKED"
    assert any("overlaps" in error for error in stage["errors"])


def test_sensitivity_provenance_mismatch_never_passes(tmp_path: Path) -> None:
    artifacts = _model_artifacts(tmp_path / "model_run")
    optional = _write_complete_optional_evidence(tmp_path / "evidence")
    bad = json.loads((optional["sensitivity"] / "sensitivity_run_manifest.json").read_text(encoding="utf-8"))
    bad["source_commit"] = "wrong"
    _write_json(optional["sensitivity"] / "sensitivity_run_manifest.json", bad)
    result = run_review_pipeline(artifacts, tmp_path / "review", sensitivity_dir=optional["sensitivity"])
    stage = next(item for item in result["stages"] if item["name"] == "sensitivity")
    assert stage["status"] == "BLOCKED"


def test_incomplete_sensitivity_scenarios_do_not_pass(tmp_path: Path) -> None:
    artifacts = _model_artifacts(tmp_path / "model_run")
    optional = _write_complete_optional_evidence(tmp_path / "evidence")
    bad = json.loads((optional["sensitivity"] / "sensitivity_run_manifest.json").read_text(encoding="utf-8"))
    bad["scenario_statuses"][-1]["status"] = "NOT_RUN"
    bad["decision_evidence_eligible_scenarios"] = 6
    _write_json(optional["sensitivity"] / "sensitivity_run_manifest.json", bad)
    result = run_review_pipeline(artifacts, tmp_path / "review", sensitivity_dir=optional["sensitivity"])
    stage = next(item for item in result["stages"] if item["name"] == "sensitivity")
    assert stage["status"] == "WARNING"


def test_failed_predictive_diagnostics_are_exposed_as_warning(tmp_path: Path) -> None:
    artifacts = _model_artifacts(tmp_path / "model_run")
    optional = _write_complete_optional_evidence(tmp_path / "evidence")
    result = run_review_pipeline(artifacts, tmp_path / "review", diagnostics_dir=optional["diagnostics"])
    stage = next(item for item in result["stages"] if item["name"] == "diagnostics")
    assert stage["status"] == "WARNING"
    assert stage["details"]["dispositions"]["national_predictive_adequacy"] == "FAILED"


def test_governance_findings_are_preserved_in_output(tmp_path: Path) -> None:
    artifacts = _model_artifacts(tmp_path / "model_run")
    run_review_pipeline(artifacts, tmp_path / "review")
    assessment = json.loads((tmp_path / "review" / "evidence_view" / "governance_assessment.json").read_text(encoding="utf-8"))
    assert assessment["decision_use_status"] == "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS"
    assert assessment["findings"]
    assert (tmp_path / "review" / "evidence_view" / "governance_findings.csv").is_file()


def test_repeated_execution_is_idempotent_and_preserves_source(tmp_path: Path) -> None:
    artifacts = _model_artifacts(tmp_path / "model_run")
    source_hash = (artifacts / "run_manifest.json").read_bytes()
    first = run_review_pipeline(artifacts, tmp_path / "review")
    first_json = (tmp_path / "review" / "review_pipeline.json").read_bytes()
    second = run_review_pipeline(artifacts, tmp_path / "review")
    second_json = (tmp_path / "review" / "review_pipeline.json").read_bytes()
    assert first["overall_status"] == second["overall_status"]
    assert first_json == second_json
    assert (artifacts / "run_manifest.json").read_bytes() == source_hash




def test_manifest_and_quality_dimensions_must_match_data_profile(tmp_path: Path) -> None:
    artifacts = _model_artifacts(tmp_path / "model_run")
    manifest = json.loads((artifacts / "run_manifest.json").read_text(encoding="utf-8"))
    manifest["dataset_rows"] = 21
    _write_json(artifacts / "run_manifest.json", manifest)

    result = run_review_pipeline(artifacts, tmp_path / "review")

    stage = next(item for item in result["stages"] if item["name"] == "model_run_integrity")
    assert stage["status"] == "BLOCKED"
    assert any("dataset_rows differs" in error for error in stage["errors"])


def test_current_candidate_panel_fingerprint_is_verified_and_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mmm_decision_lab import review_pipeline
    from mmm_decision_lab.provenance import canonical_panel_provenance

    monkeypatch.setattr(
        review_pipeline,
        "_git_blob_sha1",
        lambda path: "855e25fe5f76cc895d458f456f7a1d45ba5d87b8",
    )
    artifacts = _model_artifacts(tmp_path / "model_run")
    panel = _historical_panel()
    manifest = json.loads((artifacts / "run_manifest.json").read_text(encoding="utf-8"))
    manifest["panel_provenance"] = canonical_panel_provenance(panel)
    _write_json(artifacts / "run_manifest.json", manifest)
    panel_path = tmp_path / "current-candidate-panel.csv"
    panel.to_csv(panel_path, index=False)

    result = run_review_pipeline(
        artifacts,
        tmp_path / "review",
        historical_panel=panel_path,
    )

    stage = next(item for item in result["stages"] if item["name"] == "panel_provenance")
    assert stage["status"] == "PASS"
    assert stage["provenance"]["candidate_manifest_hash_status"] == "MATCHED"
    assert stage["details"]["historical_primary_hash_status"] == "NOT_ASSESSED"
    assert "current model candidate's versioned canonical panel SHA-256" in stage["summary"]


def test_historical_panel_geography_ids_are_verified(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from mmm_decision_lab import review_pipeline

    monkeypatch.setattr(
        review_pipeline,
        "_git_blob_sha1",
        lambda path: "855e25fe5f76cc895d458f456f7a1d45ba5d87b8",
    )
    artifacts = _model_artifacts(tmp_path / "model_run")
    panel_path = tmp_path / "historical.csv"
    _historical_panel().to_csv(panel_path, index=False)

    result = run_review_pipeline(
        artifacts,
        tmp_path / "review",
        historical_panel=panel_path,
    )

    stage = next(item for item in result["stages"] if item["name"] == "panel_provenance")
    assert stage["status"] == "WARNING"
    assert stage["details"]["geography_ids_verified"] is True


def test_historical_panel_git_blob_mismatch_blocks_lineage(tmp_path: Path) -> None:
    artifacts = _model_artifacts(tmp_path / "model_run")
    panel_path = tmp_path / "historical.csv"
    _historical_panel().to_csv(panel_path, index=False)

    result = run_review_pipeline(
        artifacts,
        tmp_path / "review",
        historical_panel=panel_path,
    )

    stage = next(item for item in result["stages"] if item["name"] == "panel_provenance")
    assert stage["status"] == "BLOCKED"
    assert any("raw Git blob SHA-1" in error for error in stage["errors"])


def test_historical_panel_geography_id_mismatch_blocks_lineage(tmp_path: Path) -> None:
    artifacts = _model_artifacts(tmp_path / "model_run")
    profile = json.loads((artifacts / "data_profile.json").read_text(encoding="utf-8"))
    profile["geography_ids"] = ["G0", "G9"]
    _write_json(artifacts / "data_profile.json", profile)
    manifest = json.loads((artifacts / "run_manifest.json").read_text(encoding="utf-8"))
    manifest["data_profile"]["geography_ids"] = ["G0", "G9"]
    _write_json(artifacts / "run_manifest.json", manifest)
    panel_path = tmp_path / "historical.csv"
    _historical_panel().to_csv(panel_path, index=False)

    result = run_review_pipeline(
        artifacts,
        tmp_path / "review",
        historical_panel=panel_path,
    )

    stage = next(item for item in result["stages"] if item["name"] == "panel_provenance")
    assert stage["status"] == "BLOCKED"
    assert any("geography IDs" in error for error in stage["errors"])


def test_missing_source_directory_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(Exception, match="does not exist"):
        run_review_pipeline(tmp_path / "absent", tmp_path / "review")


def test_falsification_provenance_treats_geography_ids_as_list_not_count() -> None:
    expected_ids = ["Geo0", "Geo1"]
    expected = {
        "source_commit": "source-commit",
        "source_git_blob_sha1": "source-blob",
        "row_count": 8,
        "geography_count": 2,
        "geography_ids": expected_ids,
        "week_count": 4,
        "panel_start": "2021-01-04",
        "panel_end": "2021-01-25",
        "canonical_panel_sha256": "a" * 64,
        "fingerprint_version": "mmm-panel-fingerprint-v1",
    }
    evidence = {
        "panel": {"geographies": expected_ids, "n_geographies": 2, "weeks_in_full_panel": 4},
        "panel_provenance": expected,
    }
    status, mismatches, warnings, observed = _compare_evidence_provenance(
        evidence,
        {
            "dataset_source_commit": "source-commit",
            "dataset_git_blob_sha1": "source-blob",
            "dataset_rows": 8,
        },
        {"geographies": 2, "weeks": 4, "start_date": "2021-01-04", "end_date": "2021-01-25"},
        expected,
    )
    assert status == "PASS"
    assert mismatches == []
    assert warnings == []
    assert observed["geography_count"] == 2
    assert observed["geography_ids"] == expected_ids


def test_falsification_summary_reads_nested_lead_and_placebo_p_values(tmp_path: Path) -> None:
    payload = {
        "overall_status": "warning",
        "diagnostic_status": "potential_falsification_warning",
        "lineage_status": "warning_primary_hash_unavailable",
        "panel_provenance": {
            "source_commit": "source-commit",
            "source_git_blob_sha1": "source-blob",
            "row_count": 8,
            "geography_count": 2,
            "geography_ids": ["Geo0", "Geo1"],
            "week_count": 4,
            "panel_start": "2021-01-04",
            "panel_end": "2021-01-25",
        },
        "future_media_lead_test": {"joint_test_all_leads": {"p_value": 0.00187}},
        "temporal_circular_shift_placebo": {"empirical_upper_tail_probability": 0.6088},
    }
    _write_json(tmp_path / "falsification_results.json", payload)
    stage, consumed = _falsification_stage(
        tmp_path,
        {
            "dataset_source_commit": "source-commit",
            "dataset_git_blob_sha1": "source-blob",
            "dataset_rows": 8,
        },
        {"geographies": 2, "weeks": 4, "start_date": "2021-01-04", "end_date": "2021-01-25"},
        None,
    )
    assert consumed["diagnostic_status"] == "potential_falsification_warning"
    assert stage["status"] == "WARNING"
    assert "future-media lead p=0.00187" in stage["summary"]
    assert "placebo empirical p=0.6088" in stage["summary"]
