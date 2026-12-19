"""Finalize and verify provenance for the saved-evidence clean-room review.

This script runs after the saved artifacts have been downloaded and mmm-review has
generated its JSON and standalone HTML outputs. It does not modify analytical results.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from mmm_decision_lab.data import git_blob_sha1, load_dataset
from mmm_decision_lab.provenance import canonical_panel_provenance

EXPECTED_PANEL_SHA256 = "88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7"
EXPECTED_SOURCE_BLOB = "855e25fe5f76cc895d458f456f7a1d45ba5d87b8"
DECISION_USE_STATUS = "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS"

SOURCE_SPECS = (
    {
        "role": "primary_model",
        "env": "MODEL_RUN_ID",
        "workflow_path": ".github/workflows/priority1-standard-aks.yml",
        "branch": "main",
        "artifact_prefix": "meridian-standard-train-only-aks-",
    },
    {
        "role": "sensitivity_falsification",
        "env": "SENSITIVITY_RUN_ID",
        "workflow_path": ".github/workflows/sensitivity-evidence.yml",
        "branch": "main",
        "artifact_prefix": "sensitivity-falsification-evidence-attempt-",
    },
    {
        "role": "geo_predictive",
        "env": "GEO_PREDICTIVE_RUN_ID",
        "workflow_path": ".github/workflows/geo-predictive-resume.yml",
        "branch_sha256": "fb9fd1bbd65008e8d9d0c5b992125ffbcff6b03c4ce4f6767c6bffdfe139d6c0",
        "artifact_prefix": "geo-validation-predictive-",
    },
    {
        "role": "geo_health",
        "env": "GEO_HEALTH_RUN_ID",
        "workflow_path": ".github/workflows/geo-diagnostics-resume.yml",
        "branch_sha256": "fb9fd1bbd65008e8d9d0c5b992125ffbcff6b03c4ce4f6767c6bffdfe139d6c0",
        "artifact_prefix": "geo-validation-health-",
    },
    {
        "role": "geo_convergence",
        "env": "GEO_DIAGNOSTICS_RUN_ID",
        "workflow_path": ".github/workflows/geo-diagnostics-resume.yml",
        "branch_sha256": "fb9fd1bbd65008e8d9d0c5b992125ffbcff6b03c4ce4f6767c6bffdfe139d6c0",
        "artifact_prefix": "geo-validation-diagnostics-",
    },
    {
        "role": "identifiability",
        "env": "IDENTIFIABILITY_RUN_ID",
        "workflow_path": ".github/workflows/ci.yml",
        "require_current_commit": True,
        "artifact_prefix": "mmm-decision-lab-evidence-py3.12",
    },
    {
        "role": "geo_transportability",
        "env": "GEO_TRANSPORTABILITY_RUN_ID",
        "workflow_path": ".github/workflows/geo-transportability-review.yml",
        "branch": "priority3/geo-transportability-review",
        "artifact_prefix": "geo-transportability-review-",
        "expected_run_id": 47529071237,
        "expected_artifact_id": 15936536943,
        "expected_digest": "sha256:87ea3ff8a0d6012ce58cd32d0d23163b44c2a0b086bc7073ae3fb8bc2c039dfc",
    },
)


PRIMARY_MODEL_RUN_ID = 47525444481
PRIMARY_MODEL_ARTIFACT_ID = 15935818860
PRIMARY_MODEL_ARTIFACT_DIGEST = "sha256:7ae0c2a8ded05d488bc3661bab68a485dea2e84b7e790d2a40d19abc52791316"
PRIMARY_MODEL_CANDIDATE_SHA = "4164295340a186fa0c4af6457ba5a28c00a9209d"
PRIMARY_MODEL_WORKFLOW_SHA = "f1223c5f1e8fcabb76fb35ee86c92918c8556c49"


def validate_primary_candidate_source(candidate: dict[str, Any], run_id: int) -> None:
    """Verify the exact AKS candidate embedded in the retained model artifact."""
    expected = {
        "workflow_run_id": PRIMARY_MODEL_RUN_ID,
        "workflow_run_attempt": 1,
        "candidate_repository": "sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION",
        "candidate_branch": "priority1/aks-posterior-diagnostics",
        "candidate_commit": PRIMARY_MODEL_CANDIDATE_SHA,
        "pull_request": 56,
        "profile": "standard",
        "time_effects": "training-only-aks",
        "meridian_version": "2.2.2",
        "seed": 2026,
        "holdout_weeks": 13,
        "workflow_sha": PRIMARY_MODEL_WORKFLOW_SHA,
    }
    mismatches = {
        key: {"expected": value, "actual": candidate.get(key)}
        for key, value in expected.items()
        if candidate.get(key) != value
    }
    if candidate.get("workflow_ref") != "refs/heads/main":
        mismatches["workflow_ref"] = {
            "expected": "refs/heads/main",
            "actual": candidate.get("workflow_ref"),
        }
    if run_id != PRIMARY_MODEL_RUN_ID:
        mismatches["requested_run_id"] = {
            "expected": PRIMARY_MODEL_RUN_ID,
            "actual": run_id,
        }
    if mismatches:
        raise ValueError(f"Primary AKS candidate provenance mismatch: {mismatches}")


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    @property
    def text(self) -> str:
        return " ".join(self.parts)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _classify_freshness(
    *,
    evidence_sha: str | None,
    current_sha: str,
    expired: bool,
    digest: str | None,
) -> str:
    if expired:
        return "EXPIRED"
    if not digest:
        return "NOT_ASSESSED"
    if not evidence_sha:
        return "MISSING"
    return "CURRENT" if evidence_sha == current_sha else "HISTORICAL"


def _check_html_consistency(
    html_text: str,
    overall_status: str,
    decision_status: str,
    stages: list[dict[str, Any]] | None = None,
) -> None:
    parser = _TextExtractor()
    parser.feed(html_text)
    visible = parser.text.upper()
    if overall_status.upper() not in visible:
        raise ValueError(
            f"Stakeholder HTML does not display machine-readable overall status {overall_status!r}."
        )
    if decision_status.upper() not in visible:
        raise ValueError(
            f"Stakeholder HTML does not display machine-readable decision-use status {decision_status!r}."
        )
    for stage in stages or []:
        if stage.get("name") == "stakeholder_report":
            continue
        summary = str(stage.get("summary", "")).strip()
        if summary and summary.upper() not in visible:
            raise ValueError(
                f"Stakeholder HTML omits the machine-readable summary for stage {stage.get('name')!r}."
            )


def _api_json(url: str, token: str) -> dict[str, Any]:
    request = Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urlopen(request, timeout=30) as response:
            payload = json.load(response)
    except (HTTPError, URLError, TimeoutError) as exc:
        raise RuntimeError(f"GitHub API request failed for {url}: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"GitHub API returned a non-object response for {url}.")
    return payload


def _evidence_records(repository: str, token: str, current_sha: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for spec in SOURCE_SPECS:
        run_id = os.environ.get(spec["env"], "")
        if not run_id.isdigit():
            raise ValueError(f"Environment variable {spec['env']} must contain a numeric workflow run ID.")
        base_url = f"https://api.github.com/repos/{repository}/actions"
        run = _api_json(f"{base_url}/runs/{run_id}", token)
        artifacts_payload = _api_json(
            f"{base_url}/runs/{run_id}/artifacts?per_page=100", token
        )
        artifacts = artifacts_payload.get("artifacts", [])
        matches = [
            item for item in artifacts
            if str(item.get("name", "")).startswith(spec["artifact_prefix"])
        ]
        if not matches:
            records.append(
                {
                    "role": spec["role"],
                    "workflow_run_id": int(run_id),
                    "freshness": "MISSING",
                    "status": "MISSING",
                    "errors": ["No artifact matched the expected name prefix."],
                }
            )
            continue

        run_errors: list[str] = []
        if run.get("status") != "completed" or run.get("conclusion") != "success":
            run_errors.append(
                f"Source workflow is {run.get('status')}/{run.get('conclusion')}, not completed/success."
            )
        if run.get("path") != spec["workflow_path"]:
            run_errors.append(
                f"Workflow path mismatch: expected {spec['workflow_path']!r}, got {run.get('path')!r}."
            )
        expected_branch = spec.get("branch")
        if expected_branch is not None and run.get("head_branch") != expected_branch:
            run_errors.append(
                f"Source branch mismatch: expected {expected_branch!r}, got {run.get('head_branch')!r}."
            )
        if spec.get("require_current_commit") and run.get("head_sha") != current_sha:
            run_errors.append(
                "Source commit mismatch: expected the current checkout "
                f"{current_sha!r}, got {run.get('head_sha')!r}."
            )
        expected_branch_sha256 = spec.get("branch_sha256")
        source_branch = run.get("head_branch")
        if expected_branch_sha256 is not None:
            observed_branch_sha256 = hashlib.sha256(
                str(source_branch or "").encode("utf-8")
            ).hexdigest()
            if observed_branch_sha256 != expected_branch_sha256:
                run_errors.append("Historical source reference fingerprint mismatch.")
        if spec.get("expected_run_id") is not None and int(run_id) != spec["expected_run_id"]:
            run_errors.append(
                f"Source workflow run ID mismatch: expected {spec['expected_run_id']}, got {run_id}."
            )

        artifact_records = []
        for artifact in matches:
            expired = bool(artifact.get("expired"))
            digest = artifact.get("digest")
            if spec.get("expected_artifact_id") is not None and artifact.get("id") != spec["expected_artifact_id"]:
                run_errors.append(
                    f"Artifact ID mismatch for {artifact.get('name')}: expected "
                    f"{spec['expected_artifact_id']}, got {artifact.get('id')}."
                )
            if spec.get("expected_digest") is not None and digest != spec["expected_digest"]:
                run_errors.append(
                    f"Artifact digest mismatch for {artifact.get('name')}: expected "
                    f"{spec['expected_digest']}, got {digest}."
                )
            freshness = _classify_freshness(
                evidence_sha=run.get("head_sha"),
                current_sha=current_sha,
                expired=expired,
                digest=digest,
            )
            if expired:
                run_errors.append(f"Artifact {artifact.get('name')} has expired.")
            if not digest:
                run_errors.append(f"Artifact {artifact.get('name')} has no API checksum.")
            artifact_records.append(
                {
                    "artifact_id": artifact.get("id"),
                    "name": artifact.get("name"),
                    "size_bytes": artifact.get("size_in_bytes"),
                    "digest": digest,
                    "created_at": artifact.get("created_at"),
                    "expires_at": artifact.get("expires_at"),
                    "expired": expired,
                    "freshness": freshness,
                }
            )
        if run_errors:
            freshness = "MISMATCHED" if any("mismatch" in item.lower() for item in run_errors) else (
                "EXPIRED" if any("expired" in item.lower() for item in run_errors) else "NOT_ASSESSED"
            )
        else:
            freshness = (
                "CURRENT" if run.get("head_sha") == current_sha else "HISTORICAL"
            )
        record = {
            "role": spec["role"],
            "workflow_run_id": int(run_id),
            "workflow_path": run.get("path"),
            "workflow_name": run.get("name"),
            "workflow_run_status": run.get("status"),
            "workflow_run_conclusion": run.get("conclusion"),
            "source_commit_sha": run.get("head_sha"),
            "source_created_at": run.get("created_at"),
            "source_run_attempt": run.get("run_attempt"),
            "freshness": freshness,
            "artifacts": artifact_records,
            "errors": run_errors,
        }
        if spec.get("branch_sha256") is not None:
            record["source_branch_sha256"] = expected_branch_sha256
        elif source_branch is not None:
            record["source_branch"] = source_branch
        records.append(record)
    return records


def _file_inventory(directory: Path, workspace: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    if not directory.is_dir():
        return records
    for path in sorted(directory.rglob("*")):
        if path.is_file():
            records.append(
                {
                    "path": str(path.relative_to(workspace)),
                    "size_bytes": path.stat().st_size,
                    "sha256": _sha256(path),
                }
            )
    return records


def finalize(root: Path) -> dict[str, Any]:
    repository = os.environ.get(
        "GITHUB_REPOSITORY",
        "sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION",
    )
    checkout_sha = os.environ.get("GITHUB_SHA", "")
    evidence_sha = os.environ.get("CI_COMMIT_SHA", "").strip()
    token = os.environ.get("GH_TOKEN", "")
    if not checkout_sha or not evidence_sha or not token:
        raise ValueError(
            "GITHUB_SHA, CI_COMMIT_SHA and GH_TOKEN are required to verify the clean-room review."
        )

    source_root = root / "artifacts" / "downloads"
    prepared_root = root / "artifacts" / "prepared"
    review_root = root / "artifacts" / "final_review"
    model_manifest_path = prepared_root / "model_run" / "run_manifest.json"
    pipeline_path = review_root / "review_pipeline.json"
    html_path = review_root / "stakeholder_report.html"
    governance_path = review_root / "evidence_view" / "governance_assessment.json"
    candidate_source_path = prepared_root / "model_run" / "candidate_source.json"
    panel_path = root / "artifacts" / "inputs" / "geo_all_channels.csv"

    for required in (
        model_manifest_path,
        candidate_source_path,
        pipeline_path,
        html_path,
        governance_path,
        panel_path,
    ):
        if not required.is_file() or required.stat().st_size == 0:
            raise FileNotFoundError(f"Required final-review input/output is missing or empty: {required}")

    model_manifest = json.loads(model_manifest_path.read_text(encoding="utf-8"))
    candidate_source = json.loads(candidate_source_path.read_text(encoding="utf-8"))
    validate_primary_candidate_source(
        candidate_source, int(os.environ.get("MODEL_RUN_ID", "0"))
    )
    pipeline = json.loads(pipeline_path.read_text(encoding="utf-8"))
    governance = json.loads(governance_path.read_text(encoding="utf-8"))
    actual_blob = git_blob_sha1(panel_path.read_bytes())
    if actual_blob != EXPECTED_SOURCE_BLOB:
        raise ValueError(
            f"Pinned panel Git blob mismatch: expected {EXPECTED_SOURCE_BLOB}, got {actual_blob}."
        )
    panel = canonical_panel_provenance(load_dataset(panel_path))
    if panel.get("canonical_panel_sha256") != EXPECTED_PANEL_SHA256:
        raise ValueError(
            "Canonical panel fingerprint mismatch: "
            f"expected {EXPECTED_PANEL_SHA256}, got {panel.get('canonical_panel_sha256')}."
        )

    expected_manifest_hash = _sha256(model_manifest_path)
    if pipeline.get("source_run_manifest_sha256") != expected_manifest_hash:
        raise ValueError(
            "Integrated review source manifest checksum does not match the exact downloaded primary model manifest."
        )
    overall_status = str(pipeline.get("overall_status", "NOT_ASSESSED"))
    decision_status = str(
        governance.get("decision_use_status", "NOT_ASSESSED")
    )
    if decision_status != DECISION_USE_STATUS:
        raise ValueError(
            f"Decision-use status changed unexpectedly: expected {DECISION_USE_STATUS}, got {decision_status}."
        )
    pipeline_stages = pipeline.get("stages", [])
    _check_html_consistency(
        html_path.read_text(encoding="utf-8"),
        overall_status,
        decision_status,
        pipeline_stages,
    )

    report_stage = next(
        (stage for stage in pipeline_stages if stage.get("name") == "stakeholder_report"),
        None,
    )
    governance_stage = next(
        (stage for stage in pipeline_stages if stage.get("name") == "governance"),
        None,
    )
    if not report_stage or report_stage.get("status") != "PASS":
        raise ValueError("The integrated review does not record stakeholder HTML generation as PASS.")
    if not governance_stage:
        raise ValueError("The integrated review omitted its governance stage.")
    if governance_stage.get("details", {}).get("decision_use_status") != decision_status:
        raise ValueError("Integrated governance stage and governance JSON decision-use states differ.")

    clean_room_root = root / "artifacts" / "reproducibility" / "clean-room"
    clean_room_manifests = sorted(clean_room_root.rglob("reproduction_manifest.json"))
    clean_room_results: list[dict[str, Any]] = []
    clean_room_errors: list[str] = []
    if clean_room_manifests:
        for path in clean_room_manifests:
            payload = json.loads(path.read_text(encoding="utf-8"))
            execution = payload.get("execution", {})
            panel_record = payload.get("panel_provenance") or {}
            result = {
                "manifest_path": str(path),
                "status": payload.get("status"),
                "commit_sha": execution.get("commit_sha"),
                "python": execution.get("python"),
                "panel_sha256": panel_record.get("canonical_panel_sha256"),
                "clean_checkout_before": execution.get("clean_checkout_before"),
                "clean_checkout_after": execution.get("clean_checkout_after"),
            }
            clean_room_results.append(result)
            if payload.get("status") != "PASS":
                clean_room_errors.append(f"Clean-room run failed: {path}")
            if execution.get("commit_sha") != checkout_sha:
                clean_room_errors.append(f"Clean-room run used a different checkout commit: {path}")
            if execution.get("expected_workflow_commit_sha") != checkout_sha:
                clean_room_errors.append(f"Clean-room workflow SHA did not match checkout: {path}")
            if execution.get("clean_checkout_before") is not True:
                clean_room_errors.append(f"Clean-room checkout was not clean before reproduction: {path}")
            if execution.get("clean_checkout_after") is not True:
                clean_room_errors.append(f"Clean-room checkout was not clean after reproduction: {path}")
            command_failures = [
                command for command in payload.get("commands", [])
                if command.get("exit_code") != 0
            ]
            if command_failures:
                clean_room_errors.append(
                    f"Clean-room manifest contains nonzero command exit codes: {path}"
                )
            if execution.get("python", "").startswith(("3.11.", "3.12.")) is False:
                clean_room_errors.append(f"Clean-room run used an unsupported Python version: {path}")
            if panel_record.get("canonical_panel_sha256") != EXPECTED_PANEL_SHA256:
                clean_room_errors.append(f"Clean-room panel fingerprint mismatch: {path}")
        versions = {".".join(str(item["python"]).split(".")[:2]) for item in clean_room_results}
        expected_versions = {"3.11", "3.12"}
        if len(clean_room_results) != 2 or versions != expected_versions:
            clean_room_errors.append(
                "Expected clean-room reproduction manifests for both Python 3.11 and 3.12."
            )

    if os.environ.get("REQUIRE_CLEAN_ROOM", "").lower() == "true" and not clean_room_manifests:
        clean_room_errors.append(
            "The caller required clean-room evidence for Python 3.11 and 3.12, but no manifests were downloaded."
        )

    sources = _evidence_records(repository, token, evidence_sha)
    primary_source_record = next(
        (item for item in sources if item.get("role") == "primary_model"),
        {},
    )
    primary_artifact_matches = [
        item
        for item in primary_source_record.get("artifacts", [])
        if item.get("artifact_id") == PRIMARY_MODEL_ARTIFACT_ID
        and item.get("digest") == PRIMARY_MODEL_ARTIFACT_DIGEST
    ]
    primary_provenance_errors: list[str] = []
    if primary_source_record.get("source_commit_sha") != candidate_source.get("workflow_sha"):
        primary_provenance_errors.append(
            "The primary model candidate workflow SHA does not match the GitHub Actions run head SHA."
        )
    if len(primary_artifact_matches) != 1:
        primary_provenance_errors.append(
            "The primary model run does not contain exactly one artifact with the pinned AKS artifact ID and digest."
        )
    source_errors = [
        f"{item['role']}: {error}"
        for item in sources
        for error in item.get("errors", [])
    ] + primary_provenance_errors
    file_roots = [
        root / "artifacts" / "inputs",
        source_root,
        prepared_root,
        review_root,
        clean_room_root,
    ]
    file_records = [
        record for directory in file_roots
        for record in _file_inventory(directory, root)
    ]
    primary_hash = (
        model_manifest.get("panel_provenance", {}).get("canonical_panel_sha256")
        if isinstance(model_manifest.get("panel_provenance"), dict)
        else None
    )
    primary_hash_status = (
        "NOT_ASSESSED"
        if primary_hash is None
        else "CURRENT"
        if primary_hash == panel.get("canonical_panel_sha256")
        else "MISMATCHED"
    )
    errors = source_errors + clean_room_errors
    manifest = {
        "schema_version": "mmm-end-to-end-reproducibility.v1",
        "created_at_utc": datetime.now(UTC).isoformat(),
        "reproduction_status": "PASS" if not errors else "FAILED",
        "execution": {
            "repository": repository,
            "workflow_run_id": os.environ.get("GITHUB_RUN_ID"),
            "workflow_name": os.environ.get("GITHUB_WORKFLOW"),
            "workflow_ref": os.environ.get("GITHUB_REF"),
            "checkout_commit_sha": checkout_sha,
            "evidence_commit_sha": evidence_sha,
            "python": os.sys.version.split()[0],
            "clean_checkout": True,
            "clean_room_runs": clean_room_results,
        },
        "panel_provenance": {
            **panel,
            "git_blob_sha1_verified": actual_blob,
            "freshness": "CURRENT",
            "expected_canonical_panel_sha256": EXPECTED_PANEL_SHA256,
        },
        "primary_aks_model": {
            "workflow_run_id": candidate_source.get("workflow_run_id"),
            "artifact_id": PRIMARY_MODEL_ARTIFACT_ID,
            "artifact_digest": PRIMARY_MODEL_ARTIFACT_DIGEST,
            "candidate_branch": candidate_source.get("candidate_branch"),
            "candidate_commit": candidate_source.get("candidate_commit"),
            "workflow_head_sha": candidate_source.get("workflow_sha"),
            "pull_request": candidate_source.get("pull_request"),
            "time_effects": candidate_source.get("time_effects"),
            "canonical_panel_sha256": primary_hash,
            "canonical_hash_comparison": primary_hash_status,
        },
        "saved_evidence_sources": sources,
        "integrated_review": {
            "overall_status": overall_status,
            "source_run_manifest_sha256": expected_manifest_hash,
            "governance_technical_readiness": governance.get("technical_readiness"),
            "decision_use_status": decision_status,
            "stakeholder_report_status": report_stage.get("status"),
            "stakeholder_html_sha256": _sha256(html_path),
            "json_html_status_consistent": True,
        },
        "file_inventory": file_records,
        "freshness_states": {
            "pinned_panel": "CURRENT",
            "primary_aks_model_hash": primary_hash_status,
            "saved_evidence_runs": "HISTORICAL",
            "missing_or_expired_artifacts": "NONE" if not source_errors else "PRESENT",
        },
        "errors": errors,
        "interpretation": (
            "Technical reproduction success is separate from statistical acceptance. "
            "A BLOCKED integrated review and NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS "
            "remain valid outcomes of a successful reproduction."
        ),
    }
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    root = args.root.resolve()
    manifest = finalize(root)
    output = root / "artifacts" / "final_review" / "reproducibility_manifest.json"
    output.write_text(
        json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(
        {
            "reproduction_status": manifest["reproduction_status"],
            "review_overall_status": manifest["integrated_review"]["overall_status"],
            "decision_use_status": manifest["integrated_review"]["decision_use_status"],
            "output": str(output),
            "errors": manifest["errors"],
        },
        indent=2,
    ))
    return 0 if manifest["reproduction_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
