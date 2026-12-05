from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


def _load_script(module_name: str):
    script_path = Path(__file__).resolve().parents[1] / "scripts" / f"{module_name}.py"
    spec = importlib.util.spec_from_file_location(module_name, script_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load script module at {script_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


manifest = _load_script("finalize_reproducibility_manifest")
_classify_freshness = manifest._classify_freshness
_check_html_consistency = manifest._check_html_consistency


@pytest.mark.parametrize(
    ("evidence_sha", "current_sha", "expired", "digest", "expected"),
    [
        ("abc", "abc", False, "sha256:123", "CURRENT"),
        ("older", "current", False, "sha256:123", "HISTORICAL"),
        ("abc", "abc", True, "sha256:123", "EXPIRED"),
        ("abc", "abc", False, None, "NOT_ASSESSED"),
        (None, "abc", False, "sha256:123", "MISSING"),
    ],
)
def test_evidence_freshness_classification(
    evidence_sha: str | None,
    current_sha: str,
    expired: bool,
    digest: str | None,
    expected: str,
) -> None:
    assert _classify_freshness(
        evidence_sha=evidence_sha,
        current_sha=current_sha,
        expired=expired,
        digest=digest,
    ) == expected


def test_stakeholder_html_must_match_machine_readable_statuses() -> None:
    html = (
        "<html><body><p>Integrated review: BLOCKED</p>"
        "<p>Decision-use status: NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS</p>"
        "</body></html>"
    )
    _check_html_consistency(
        html,
        "BLOCKED",
        "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS",
    )


def test_stakeholder_html_status_mismatch_fails_closed() -> None:
    with pytest.raises(ValueError, match="does not display machine-readable overall status"):
        _check_html_consistency(
            "<html><body>Integrated review: WARNING</body></html>",
            "BLOCKED",
            "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS",
        )


def test_stakeholder_html_must_include_each_analytical_stage_summary() -> None:
    stages = [
        {"name": "sensitivity", "summary": "7 complete, 0 eligible."},
        {"name": "governance", "summary": "Technical readiness NOT_READY."},
        {"name": "stakeholder_report", "summary": "HTML generated."},
    ]
    html = (
        "<html><body>BLOCKED NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS "
        "7 complete, 0 eligible. Technical readiness NOT_READY.</body></html>"
    )
    _check_html_consistency(
        html,
        "BLOCKED",
        "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS",
        stages,
    )


def test_stakeholder_html_missing_analytical_metric_summary_fails_closed() -> None:
    stages = [
        {"name": "geo_validation", "summary": "National holdout R-squared -2.66."}
    ]
    html = "<html><body>BLOCKED NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS</body></html>"
    with pytest.raises(ValueError, match="omits the machine-readable summary"):
        _check_html_consistency(
            html,
            "BLOCKED",
            "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS",
            stages,
        )
