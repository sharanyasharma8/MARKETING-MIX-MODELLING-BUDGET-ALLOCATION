from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mmm_decision_lab.sensitivity import build_sensitivity_matrix
from scripts.aggregate_account3_evidence import _scenario_artifact, main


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
            "aggregate_account3_evidence.py",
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
    assert len(statuses) == 7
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
