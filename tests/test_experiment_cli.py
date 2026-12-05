from __future__ import annotations

import json

from mmm_decision_lab.cli import build_parser, main


def test_experiment_commands_are_available() -> None:
    parser = build_parser()
    assert parser.parse_args(["experiment-design"]).command == "experiment-design"
    assert parser.parse_args(
        ["experiment-power", "--design-manifest", "design.json"]
    ).command == "experiment-power"
    assert parser.parse_args(["experiment-analyze"]).command == "experiment-analyze"
    assert parser.parse_args(["experiment-calibrate"]).command == "experiment-calibrate"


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
