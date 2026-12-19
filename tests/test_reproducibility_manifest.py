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


def test_identifiability_artifact_can_come_from_the_current_pr_commit(monkeypatch) -> None:
    spec = next(item for item in manifest.SOURCE_SPECS if item["role"] == "identifiability")
    monkeypatch.setattr(manifest, "SOURCE_SPECS", (spec,))
    monkeypatch.setenv("IDENTIFIABILITY_RUN_ID", "12345")

    current_sha = "a" * 40
    feature_branch = "feature/airflow-astro-orchestration"

    def fake_api_json(url: str, token: str) -> dict:
        if url.endswith("/actions/runs/12345"):
            return {
                "status": "completed",
                "conclusion": "success",
                "path": ".github/workflows/ci.yml",
                "head_branch": feature_branch,
                "head_sha": current_sha,
            }
        if url.endswith("/actions/runs/12345/artifacts?per_page=100"):
            return {
                "artifacts": [
                    {
                        "id": 987,
                        "name": "mmm-decision-lab-evidence-py3.12",
                        "expired": False,
                        "digest": "sha256:artifact-checksum",
                    }
                ]
            }
        raise AssertionError(f"Unexpected GitHub API URL: {url}")

    monkeypatch.setattr(manifest, "_api_json", fake_api_json)

    record = manifest._evidence_records("owner/repository", "token", current_sha)[0]

    assert record["freshness"] == "CURRENT"
    assert record["source_branch"] == feature_branch
    assert record["errors"] == []


def test_identifiability_artifact_from_a_different_commit_is_rejected(monkeypatch) -> None:
    spec = next(item for item in manifest.SOURCE_SPECS if item["role"] == "identifiability")
    monkeypatch.setattr(manifest, "SOURCE_SPECS", (spec,))
    monkeypatch.setenv("IDENTIFIABILITY_RUN_ID", "12345")

    def fake_api_json(url: str, token: str) -> dict:
        if url.endswith("/actions/runs/12345"):
            return {
                "status": "completed",
                "conclusion": "success",
                "path": ".github/workflows/ci.yml",
                "head_branch": "main",
                "head_sha": "b" * 40,
            }
        if url.endswith("/actions/runs/12345/artifacts?per_page=100"):
            return {
                "artifacts": [
                    {
                        "id": 987,
                        "name": "mmm-decision-lab-evidence-py3.12",
                        "expired": False,
                        "digest": "sha256:artifact-checksum",
                    }
                ]
            }
        raise AssertionError(f"Unexpected GitHub API URL: {url}")

    monkeypatch.setattr(manifest, "_api_json", fake_api_json)

    record = manifest._evidence_records("owner/repository", "token", "a" * 40)[0]

    assert record["freshness"] == "MISMATCHED"
    assert any("Source commit mismatch" in error for error in record["errors"])
