from __future__ import annotations

import json

import pytest

from mmm_decision_lab.cli import build_parser, main


def test_experiment_commands_are_available() -> None:
    parser = build_parser()
    assert parser.parse_args(["experiment-design"]).command == "experiment-design"
    assert parser.parse_args(
        ["experiment-power", "--design-manifest", "design.json"]
    ).command == "experiment-power"
    assert parser.parse_args(["experiment-analyze"]).command == "experiment-analyze"
    assert parser.parse_args(["experiment-calibrate"]).command == "experiment-calibrate"


def test_review_and_budget_evidence_commands_are_available() -> None:
    parser = build_parser()
    assert parser.parse_args(
        [
            "experiment-register",
            "--manifest",
            "manifest.json",
            "--analysis",
            "analysis.json",
            "--reviewed-by",
            "independent reviewer",
            "--review-reference",
            "review.md",
            "--reviewed-at",
            "2026-12-05",
        ]
    ).command == "experiment-register"
    assert parser.parse_args(["experiment-budget-evidence"]).command == "experiment-budget-evidence"


def test_budget_evidence_without_registry_is_not_assessed(tmp_path) -> None:
    output = tmp_path / "budget-evidence"
    code = main(["experiment-budget-evidence", "--output", str(output)])
    assert code == 0
    payload = json.loads((output / "experiment_budget_evidence.json").read_text())
    assert payload["status"] == "NOT_ASSESSED"
    assert payload["optimizer_modified"] is False
    assert "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS" in (
        output / "experiment_budget_evidence.md"
    ).read_text()


def test_register_command_rejects_synthetic_design_evidence(tmp_path) -> None:
    manifest = tmp_path / "manifest.json"
    analysis = tmp_path / "analysis.json"
    manifest.write_text(
        json.dumps(
            {
                "experiment_id": "TEST-ONLY",
                "version": 1,
                "synthetic": True,
                "design_only": False,
            }
        )
    )
    analysis.write_text(
        json.dumps(
            {
                "experiment_id": "TEST-ONLY",
                "status": "DESIGN_ONLY",
                "synthetic": True,
                "evidence_eligible": False,
            }
        )
    )
    with pytest.raises(ValueError, match="Synthetic or design-only"):
        main(
            [
                "experiment-register",
                "--manifest",
                str(manifest),
                "--analysis",
                str(analysis),
                "--reviewed-by",
                "test reviewer",
                "--review-reference",
                "test review",
                "--reviewed-at",
                "2026-12-05",
            ]
        )
    assert not (tmp_path / "evidence").exists()


def test_experiment_analyze_without_input_writes_not_assessed_report(tmp_path) -> None:
    output = tmp_path / "experiment-analysis"
    return_code = main(["experiment-analyze", "--output", str(output)])

    assert return_code == 0
    payload = json.loads((output / "experiment_readiness.json").read_text())
    assert payload["status"] == "NOT_ASSESSED"
    report = (output / "experiment_readiness.md").read_text()
    assert "NOT_ASSESSED" in report
    assert "No genuine randomized experiment" in report
    assert "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS" in report


def test_experiment_calibrate_without_input_writes_not_assessed_comparison(tmp_path) -> None:
    output = tmp_path / "calibration-review"
    return_code = main(["experiment-calibrate", "--output", str(output)])

    assert return_code == 0
    payload = json.loads((output / "mmm_experiment_comparison.json").read_text())
    assert payload["status"] == "NOT_ASSESSED"
    assert payload["calibration_claimed"] is False
