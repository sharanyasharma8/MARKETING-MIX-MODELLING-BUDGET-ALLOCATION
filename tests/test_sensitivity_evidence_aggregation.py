from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mmm_decision_lab.sensitivity import build_sensitivity_matrix
from scripts.aggregate_sensitivity_evidence import _scenario_artifact, main


def test_missing_scenario_is_not_run(tmp_path) -> None:
    scenario_id = build_sensitivity_matrix()[0].scenario_id

    manifest, scenario_dir, details = _scenario_artifact(tmp_path, scenario_id)

    assert manifest["status"] == "not_run"
    assert scenario_dir is None
    assert details["execution"] is None


def test_started_scenario_without_final_manifest_is_partial(tmp_path) -> None:
    scenario_id = build_sensitivity_matrix()[0].scenario_id
    (tmp_path / "attempt-1").mkdir()
    (tmp_path / "attempt-1" / "scenario_execution.json").write_text(
        json.dumps(
            {
                "scenario_id": scenario_id,
                "status": "RUNNING",
                "run_id": "47170000000",
                "run_attempt": "1",
                "commit": "a" * 40,
            }
        ),
        encoding="utf-8",
    )

    manifest, scenario_dir, details = _scenario_artifact(tmp_path, scenario_id)

    assert manifest["status"] == "partial"
    assert scenario_dir is None
    assert details["execution"]["run_id"] == "47170000000"


def test_explicit_failure_record_is_failed(tmp_path) -> None:
    scenario_id = build_sensitivity_matrix()[0].scenario_id
    scenario_dir = tmp_path / "attempt-1" / "scenarios" / scenario_id
    scenario_dir.mkdir(parents=True)
    (scenario_dir / "scenario_failure.json").write_text(
        json.dumps(
            {
                "scenario_id": scenario_id,
                "status": "failed",
                "error_type": "ValueError",
                "error": "Deliberate test failure",
            }
        ),
        encoding="utf-8",
    )
    (scenario_dir.parents[1] / "scenario_execution.json").write_text(
        json.dumps(
            {
                "scenario_id": scenario_id,
                "status": "FAILED",
                "run_id": "47170000000",
                "run_attempt": "1",
            }
        ),
        encoding="utf-8",
    )

    manifest, _, details = _scenario_artifact(tmp_path, scenario_id)

    assert manifest["status"] == "failed"
    assert details["failure"]["error"] == "Deliberate test failure"


def test_null_or_malformed_manifest_does_not_crash_aggregator(tmp_path, monkeypatch) -> None:
    scenario_id = build_sensitivity_matrix()[0].scenario_id
    attempt = tmp_path / "attempt-1"
    bad = attempt / "scenarios" / scenario_id
    bad.mkdir(parents=True)
    (bad / "scenario_manifest.json").write_text("null", encoding="utf-8")
    (attempt / "scenario_execution.json").write_text(
        json.dumps(
            {
                "scenario_id": scenario_id,
                "status": "RUNNING",
                "run_id": "47170000000",
                "run_attempt": "1",
            }
        ),
        encoding="utf-8",
    )

    manifest, _, _ = _scenario_artifact(tmp_path, scenario_id)

    assert manifest["status"] == "partial"


def test_empty_evidence_produces_explicit_not_run_statuses_and_report(
    tmp_path, monkeypatch
) -> None:
    sensitivity_input = tmp_path / "sensitivity-input"
    falsification_input = tmp_path / "falsification-input"
    output = tmp_path / "output"
    sensitivity_input.mkdir()
    falsification_input.mkdir()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "aggregate_sensitivity_evidence.py",
            "--sensitivity-input", str(sensitivity_input),
            "--falsification-input", str(falsification_input),
            "--output", str(output),
            "--holdout-weeks", "13",
            "--seed", "2026",
        ],
    )

    exit_code = main()

    manifest = json.loads((output / "sensitivity_run_manifest.json").read_text())
    statuses = json.loads((output / "scenario_statuses.json").read_text())
    assert exit_code == 1
    assert manifest["completed_scenarios"] == 0
    assert manifest["not_run_scenarios"] == [item.scenario_id for item in build_sensitivity_matrix()]
    assert len(statuses) == len(build_sensitivity_matrix())
    assert {item["status"] for item in statuses} == {"NOT_RUN"}
    assert isinstance(manifest["primary_model_comparison"], dict)
    assert manifest["primary_model_comparison"]["status"] == "not_available"
    report = (output / "sensitivity_report.md").read_text(encoding="utf-8")
    assert "not_run" in report
    assert (output / "scenario_failure_register.json").exists()
    assert (output / "scenario_execution_log.json").exists()
    for scenario in build_sensitivity_matrix():
        scenario_manifest = json.loads(
            (output / "scenarios" / scenario.scenario_id / "scenario_manifest.json").read_text()
        )
        assert scenario_manifest["scenario_id"] == scenario.scenario_id
        assert scenario_manifest["aggregation_status"] == "NOT_RUN"
        assert scenario_manifest["decision_evidence_eligible"] is False


def test_started_scenarios_preserve_shared_panel_provenance_but_remain_incomplete(
    tmp_path, monkeypatch
) -> None:
    sensitivity_input = tmp_path / "sensitivity-input"
    falsification_input = tmp_path / "falsification-input"
    output = tmp_path / "output"
    falsification_input.mkdir()
    panel_provenance = {
        "canonical_panel_sha256": "b" * 64,
        "source_commit": "4229a279581b11ee09ad6f616324f90778480a25",
        "source_git_blob_sha1": "855e25fe5f76cc895d458f456f7a1d45ba5d87b8",
        "row_count": 6240,
        "geography_count": 40,
        "geography_ids": sorted(f"Geo{i}" for i in range(40)),
        "week_count": 156,
        "panel_start": "2021-01-25",
        "panel_end": "2024-01-15",
    }
    nested_falsification = falsification_input / "falsification-evidence"
    nested_falsification.mkdir()
    (nested_falsification / "falsification_results.json").write_text(
        json.dumps(
            {
                "overall_status": "warning",
                "diagnostic_status": "potential_falsification_warning",
                "random_seed": 2026,
                "panel_provenance": panel_provenance,
                "panel": {
                    "holdout_weeks": 13,
                    "training_end": "2023-10-16",
                    "holdout_start": "2023-10-23",
                    "holdout_end": "2024-01-15",
                },
            }
        ),
        encoding="utf-8",
    )
    sampling_profile = {
        "chains": 4, "adapt": 1000, "burnin": 500, "draws": 1000, "prior_draws": 500
    }
    sampling_execution = {
        "posterior_chain_batches": [1, 1, 1, 1],
        "prior_sampling_batch_size": 10,
        "posterior_reconstruction_batch_size": 5,
        "posterior_parallel_iterations": 1,
    }
    for index, scenario in enumerate(build_sensitivity_matrix()):
        attempt = sensitivity_input / f"attempt-{index}"
        attempt.mkdir(parents=True)
        (attempt / "scenario_execution.json").write_text(
            json.dumps(
                {
                    "scenario_id": scenario.scenario_id,
                    "status": "RUNNING",
                    "run_id": str(47311345580 + index),
                    "run_attempt": str(1 + (index % 2)),
                    "commit": "a" * 40,
                    "profile": "standard",
                    "seed": 2026,
                    "holdout_weeks": 13,
                    "sampling_profile": sampling_profile,
                    "sampling_execution": sampling_execution,
                    "panel_provenance": panel_provenance,
                    "panel_sha256": panel_provenance["canonical_panel_sha256"],
                }
            ),
            encoding="utf-8",
        )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "aggregate_sensitivity_evidence.py",
            "--sensitivity-input", str(sensitivity_input),
            "--falsification-input", str(falsification_input),
            "--output", str(output),
            "--holdout-weeks", "13",
            "--seed", "2026",
            "--analysis-code-commit", "a" * 40,
        ],
    )
    exit_code = main()
    manifest = json.loads((output / "sensitivity_run_manifest.json").read_text())
    statuses = json.loads((output / "scenario_statuses.json").read_text())
    assert exit_code == 1
    assert manifest["completed_scenarios"] == 0
    assert manifest["partial_scenarios"] == len(build_sensitivity_matrix())
    assert manifest["decision_evidence_eligible_scenarios"] == 0
    assert manifest["panel_provenance"]["canonical_panel_sha256"] == "b" * 64
    assert manifest["source_commit"] == "4229a279581b11ee09ad6f616324f90778480a25"
    assert manifest["source_git_blob_sha1"] == "855e25fe5f76cc895d458f456f7a1d45ba5d87b8"
    assert manifest["canonical_panel_sha256"] == "b" * 64
    assert manifest["sensitivity_cross_run_lineage"]["status"] == "incomplete"
    assert manifest["cross_workstream_lineage"]["status"] == "blocked_incomplete"
    assert len(statuses) == len(build_sensitivity_matrix())
    assert {item["status"] for item in statuses} == {"PARTIAL"}
    assert (output / "sensitivity_ranking_stability.csv").read_text(encoding="utf-8").strip() == ""


def test_cancelled_scenario_preserves_step_outcome_and_interruption_note(tmp_path) -> None:
    scenario_id = build_sensitivity_matrix()[0].scenario_id
    attempt = tmp_path / "attempt-1"
    attempt.mkdir()
    (attempt / "scenario_execution.json").write_text(
        json.dumps(
            {
                "scenario_id": scenario_id,
                "status": "PARTIAL",
                "run_id": "47170000000",
                "run_attempt": "1",
                "commit": "a" * 40,
                "step_outcome": "cancelled",
                "exit_code": None,
                "interruption_note": "Runner shutdown interrupted the fit before the final manifest.",
            }
        ),
        encoding="utf-8",
    )

    manifest, scenario_dir, details = _scenario_artifact(tmp_path, scenario_id)

    assert manifest["status"] == "partial"
    assert scenario_dir is None
    assert "cancelled" in manifest["errors"][0]
    assert "Runner shutdown interrupted the fit" in manifest["errors"][0]
    assert details["execution"]["step_outcome"] == "cancelled"
    assert details["interruption"]["recorded_status"] == "PARTIAL"


def test_process_exit_failure_is_not_misclassified_as_cancelled_partial(tmp_path) -> None:
    scenario_id = build_sensitivity_matrix()[0].scenario_id
    attempt = tmp_path / "attempt-1"
    scenario_dir = attempt / "scenarios" / scenario_id
    scenario_dir.mkdir(parents=True)
    failure = {
        "scenario_id": scenario_id,
        "status": "failed",
        "error_type": "ProcessExit",
        "error": "Scenario process exited with code 137 before writing a final scenario manifest.",
        "exit_code": 137,
        "step_outcome": "failure",
    }
    (scenario_dir / "scenario_failure.json").write_text(
        json.dumps(failure),
        encoding="utf-8",
    )
    (attempt / "scenario_execution.json").write_text(
        json.dumps(
            {
                "scenario_id": scenario_id,
                "status": "FAILED",
                "run_id": "47170000000",
                "run_attempt": "1",
                "commit": "a" * 40,
                "step_outcome": "failure",
                "exit_code": 137,
                "error_type": "ProcessExit",
                "error": failure["error"],
            }
        ),
        encoding="utf-8",
    )

    manifest, scenario_dir_result, details = _scenario_artifact(tmp_path, scenario_id)

    assert manifest["status"] == "failed"
    assert scenario_dir_result is None
    assert "code 137" in manifest["errors"][0]
    assert details["failure"]["exit_code"] == 137
    assert details["execution"]["status"] == "FAILED"


def test_runner_without_recovery_record_remains_partial_with_unknown_terminal_cause(tmp_path) -> None:
    scenario_id = build_sensitivity_matrix()[0].scenario_id
    attempt = tmp_path / "attempt-1"
    attempt.mkdir()
    (attempt / "scenario_execution.json").write_text(
        json.dumps(
            {
                "scenario_id": scenario_id,
                "status": "RUNNING",
                "run_id": "47170000000",
                "run_attempt": "1",
                "commit": "a" * 40,
            }
        ),
        encoding="utf-8",
    )

    manifest, _, details = _scenario_artifact(tmp_path, scenario_id)

    assert manifest["status"] == "partial"
    assert "terminal cause is unavailable" in manifest["errors"][0]
    assert details["execution"]["status"] == "RUNNING"
