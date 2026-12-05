"""One-command post-fit evidence integration for MMM Decision Lab.

This module consumes saved artifacts only. It never fits Meridian, reruns sensitivity
MCMC, downloads data, or mutates the source model-run directory.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

import pandas as pd

from mmm_decision_lab.allocation_review import audit_allocation
from mmm_decision_lab.config import DATASET_URL, SOURCE_COMMIT, SOURCE_GIT_BLOB_SHA1
from mmm_decision_lab.governance import assess_run
from mmm_decision_lab.provenance import PRIMARY_MODEL_REFERENCE, canonical_panel_provenance
from mmm_decision_lab.reporting import generate_stakeholder_report

ALLOWED_STATUSES = {
    "PASS",
    "WARNING",
    "BLOCKED",
    "NOT_RUN",
    "NOT_ASSESSED",
    "FAILED",
}
_FATAL_QUALITY_CHECKS = (
    "required_schema",
    "unique_geo_week",
    "no_required_missingness",
    "finite_numeric_fields",
    "nonnegative_kpi_and_media",
    "positive_population_and_revenue_per_kpi",
    "consecutive_weekly_dates",
    "balanced_panel",
)
_REQUIRED_MODEL_FILES = (
    "data_quality.json",
    "data_profile.json",
    "run_manifest.json",
    "baseline_metrics.json",
    "model_health.json",
    "posterior_diagnostics.json",
    "analyzer_summary_metrics.csv",
    "channel_summary.csv",
    "budget_nonoptimized.csv",
    "budget_optimized.csv",
    "meridian_model.binpb",
    "prior_posterior_roi.html",
    "model_fit.html",
)
_RHAT_ALTERNATIVES = (
    "rhat_by_parameter.csv",
    "rhat_diagnostics.html",
    "rhat_plot_unavailable.json",
)
_PREDICTIVE_ALTERNATIVES = (
    "predictive_accuracy.csv",
    "analyzer_predictive_accuracy.csv",
)
_JSON_COPIES = {
    "falsification": ("falsification_results.json", "falsification_lineage_assessment.json"),
    "geo_validation": ("geographic_validation_report.json", "geo_validation_manifest.json"),
    "identifiability": ("identifiability_assessment.json",),
    "diagnostics": ("model_diagnostics_review.json",),
    "calibration": ("calibration_readiness.json",),
}
_TEXT_COPIES = {
    "sensitivity": (
        "sensitivity_run_manifest.json",
        "sensitivity_report.md",
        "sensitivity_roi_mroi.csv",
        "sensitivity_allocations.csv",
        "sensitivity_predictive_accuracy.csv",
        "sensitivity_ranking_stability.csv",
        "scenario_statuses.json",
        "scenario_failure_register.json",
        "sensitivity_evidence_report.md",
    ),
    "falsification": ("falsification_report.md", "falsification_lead_tests.csv"),
    "geo_validation": ("geo_validation_report.md",),
    "identifiability": (
        "identifiability_report.md",
        "channel_identifiability.csv",
        "media_design_diagnostics.csv",
    ),
    "diagnostics": (
        "model_diagnostics_review.md",
        "national_holdout_error_analysis.csv",
        "posterior_risk_register.csv",
    ),
    "calibration": ("experiment_audit.csv",),
}


class ReviewPipelineError(RuntimeError):
    """Raised when the mandatory model-run input cannot be opened."""


def _read_json(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    if not path.is_file():
        return None, "file is absent"
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"{type(exc).__name__}: {exc}"
    if not isinstance(value, dict):
        return None, "JSON root is not an object"
    return value, None


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True, default=str, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git_blob_sha1(path: Path) -> str:
    """Return Git's blob SHA-1 for the exact raw file bytes."""
    content = path.read_bytes()
    header = f"blob {len(content)}\0".encode("ascii")
    return hashlib.sha1(header + content).hexdigest()


def _stage(
    name: str,
    status: str,
    summary: str,
    *,
    inputs: list[str] | None = None,
    outputs: list[str] | None = None,
    warnings: list[str] | None = None,
    errors: list[str] | None = None,
    provenance: dict[str, Any] | None = None,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    normalized = status.upper()
    if normalized not in ALLOWED_STATUSES:
        raise ValueError(f"Unsupported stage status: {status}")
    return {
        "name": name,
        "status": normalized,
        "summary": summary,
        "inputs": inputs or [],
        "outputs": outputs or [],
        "warnings": warnings or [],
        "errors": errors or [],
        "provenance": provenance or {},
        "details": details or {},
    }


def _date_value(value: Any) -> pd.Timestamp | None:
    if value in (None, ""):
        return None
    parsed = pd.to_datetime(value, errors="coerce")
    if pd.isna(parsed):
        return None
    return pd.Timestamp(parsed).tz_localize(None) if pd.Timestamp(parsed).tzinfo else pd.Timestamp(parsed)


def _validate_model_run(artifact_dir: Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    manifest, error = _read_json(artifact_dir / "run_manifest.json")
    if manifest is None:
        raise ReviewPipelineError(f"Mandatory run_manifest.json is unavailable: {error}")
    meridian = manifest.get("meridian")
    if not isinstance(meridian, dict):
        raise ReviewPipelineError("run_manifest.json has no Meridian model-run object.")
    quality, quality_error = _read_json(artifact_dir / "data_quality.json")
    profile, profile_error = _read_json(artifact_dir / "data_profile.json")
    if quality is None:
        raise ReviewPipelineError(f"Mandatory data_quality.json is unavailable: {quality_error}")
    if profile is None:
        raise ReviewPipelineError(f"Mandatory data_profile.json is unavailable: {profile_error}")
    return manifest, meridian, {"quality": quality, "profile": profile}


def _model_integrity_stage(
    artifact_dir: Path,
    manifest: dict[str, Any],
    meridian: dict[str, Any],
    data: dict[str, Any],
) -> dict[str, Any]:
    missing = [name for name in _REQUIRED_MODEL_FILES if not (artifact_dir / name).is_file()]
    if not any((artifact_dir / name).is_file() for name in _RHAT_ALTERNATIVES):
        missing.append("one of " + ", ".join(_RHAT_ALTERNATIVES))
    if not any((artifact_dir / name).is_file() for name in _PREDICTIVE_ALTERNATIVES):
        missing.append("one of " + ", ".join(_PREDICTIVE_ALTERNATIVES))

    checks: list[str] = []
    failures: list[str] = []
    if str(meridian.get("profile", "")).lower() != "standard":
        failures.append("The saved model is not a standard-profile Meridian fit.")
    if meridian.get("decision_grade_sampling_profile") is not True:
        failures.append("The manifest does not mark the sampling profile as decision-grade.")
    if meridian.get("holdout_kpi_excluded_from_likelihood") is not True:
        failures.append("The manifest does not confirm holdout KPI exclusion from the likelihood.")
    training_end = _date_value(meridian.get("training_end"))
    holdout_start = _date_value(meridian.get("holdout_start"))
    optimization_end = _date_value(meridian.get("optimization_end"))
    if training_end is None or holdout_start is None or optimization_end is None:
        failures.append("Training, holdout or optimization boundaries are absent or invalid.")
    else:
        if training_end >= holdout_start:
            failures.append("Training period overlaps the reserved holdout.")
        if optimization_end > training_end:
            failures.append("Optimization period extends beyond the training period.")
        checks.extend(
            [
                f"training_end={training_end.date().isoformat()}",
                f"holdout_start={holdout_start.date().isoformat()}",
                f"optimization_end={optimization_end.date().isoformat()}",
            ]
        )

    if meridian.get("optimization_start") and meridian.get("training_start"):
        if str(meridian["optimization_start"]) < str(meridian["training_start"]):
            failures.append("Optimization begins before the model training window.")

    source_url = manifest.get("dataset_url")
    source_commit = manifest.get("dataset_source_commit")
    source_blob = manifest.get("dataset_git_blob_sha1")
    if source_url != DATASET_URL:
        failures.append("Dataset URL differs from the pinned Google Meridian source.")
    if source_commit != SOURCE_COMMIT:
        failures.append("Dataset source commit differs from the pinned Google Meridian source.")
    if source_blob != SOURCE_GIT_BLOB_SHA1:
        failures.append("Dataset Git blob SHA-1 differs from the pinned source.")

    profile = data["profile"]
    quality = data["quality"]
    required_profile_fields = ("rows", "geographies", "weeks", "start_date", "end_date")
    absent_profile_fields = [
        key for key in required_profile_fields if profile.get(key) in (None, "")
    ]
    if absent_profile_fields:
        failures.append(
            "data_profile.json omits required dimensions/date fields: "
            + ", ".join(absent_profile_fields)
        )
    if manifest.get("dataset_rows") is not None and profile.get("rows") is not None:
        if int(manifest["dataset_rows"]) != int(profile["rows"]):
            failures.append("run_manifest dataset_rows differs from data_profile rows.")
    nested_profile = manifest.get("data_profile")
    if isinstance(nested_profile, dict):
        for key in required_profile_fields:
            if key in nested_profile and key in profile and nested_profile[key] != profile[key]:
                failures.append(f"run_manifest data_profile {key} differs from data_profile.json.")
    for key in required_profile_fields:
        if key in quality and key in profile and quality[key] != profile[key]:
            failures.append(f"data_quality.json {key} differs from data_profile.json.")
    if meridian.get("training_start") and profile.get("start_date"):
        if str(meridian["training_start"]) != str(profile["start_date"]):
            failures.append("Meridian training_start differs from the data profile start_date.")
    if meridian.get("holdout_end") and profile.get("end_date"):
        if str(meridian["holdout_end"]) != str(profile["end_date"]):
            failures.append("Meridian holdout_end differs from the data profile end_date.")

    quality_checks = data["quality"].get("checks")
    if not isinstance(quality_checks, dict):
        failures.append("data_quality.json does not contain a checks object.")
    else:
        failed_quality = [
            key for key in _FATAL_QUALITY_CHECKS if quality_checks.get(key) is not True
        ]
        if failed_quality:
            failures.append("Required data-quality checks are absent or not true: " + ", ".join(failed_quality))

    listed = meridian.get("artifacts")
    if isinstance(listed, list):
        # run_manifest.json is written by the outer CLI after run_meridian returns,
        # so it cannot appear in the Meridian function's own output inventory.
        inventory_required = [name for name in _REQUIRED_MODEL_FILES if name != "run_manifest.json"]
        absent_from_inventory = [name for name in inventory_required if name not in listed]
        if absent_from_inventory:
            failures.append(
                "The Meridian manifest artifact inventory omits required exports: "
                + ", ".join(absent_from_inventory)
            )

    details = {
        "profile": meridian.get("profile"),
        "decision_grade_sampling_profile": meridian.get("decision_grade_sampling_profile"),
        "training_start": meridian.get("training_start"),
        "training_end": meridian.get("training_end"),
        "holdout_start": meridian.get("holdout_start"),
        "holdout_end": meridian.get("holdout_end"),
        "optimization_start": meridian.get("optimization_start"),
        "optimization_end": meridian.get("optimization_end"),
        "spend_bounds_relative_to_historical_channel_allocation": meridian.get(
            "spend_bounds_relative_to_historical_channel_allocation"
        ),
        "dataset_url": source_url,
        "dataset_rows": manifest.get("dataset_rows"),
        "data_profile": profile,
        "quality_dimensions": {
            key: quality.get(key)
            for key in ("rows", "geographies", "weeks", "start_date", "end_date")
            if key in quality
        },
        "checks": checks,
        "missing_files": missing,
    }
    if failures:
        return _stage(
            "model_run_integrity",
            "BLOCKED",
            "The mandatory model-run evidence is incomplete or fails its manifest/data-quality checks.",
            inputs=["run_manifest.json", "data_quality.json", "data_profile.json"],
            warnings=missing,
            errors=failures,
            provenance={
                "source_commit": source_commit,
                "source_git_blob_sha1": source_blob,
                "manifest_sha256": _sha256(artifact_dir / "run_manifest.json"),
            },
            details=details,
        )
    if missing:
        return _stage(
            "model_run_integrity",
            "BLOCKED",
            "One or more mandatory Meridian outputs are missing.",
            inputs=["run_manifest.json", "data_quality.json", "data_profile.json"],
            warnings=missing,
            provenance={
                "source_commit": source_commit,
                "source_git_blob_sha1": source_blob,
                "manifest_sha256": _sha256(artifact_dir / "run_manifest.json"),
            },
            details=details,
        )
    return _stage(
        "model_run_integrity",
        "PASS",
        "Standard Meridian run, immutable data source, data-quality gates and required output inventory are present.",
        inputs=["run_manifest.json", "data_quality.json", "data_profile.json"],
        outputs=list(_REQUIRED_MODEL_FILES),
        provenance={
            "source_commit": source_commit,
            "source_git_blob_sha1": source_blob,
            "manifest_sha256": _sha256(artifact_dir / "run_manifest.json"),
        },
        details=details,
    )



def _model_health_stage(
    artifact_dir: Path,
    meridian: dict[str, Any],
) -> dict[str, Any]:
    """Report native reviewer health separately from the strict sampler gate.

    A failed convergence gate blocks model-health readiness, but it does not stop
    the remaining saved-evidence review or the ROI/budget audit from being built.
    """
    health, health_error = _read_json(artifact_dir / "model_health.json")
    diagnostics, diagnostics_error = _read_json(
        artifact_dir / "posterior_diagnostics.json"
    )
    inputs = ["model_health.json", "posterior_diagnostics.json"]
    errors: list[str] = []
    if health is None:
        errors.append(f"model_health.json is unavailable: {health_error}")
    if diagnostics is None:
        errors.append(
            f"posterior_diagnostics.json is unavailable: {diagnostics_error}"
        )

    native_status = (
        health.get("overall_status", health.get("status"))
        if isinstance(health, dict)
        else None
    )
    native_score = health.get("health_score") if isinstance(health, dict) else None
    gate = (
        diagnostics.get("convergence_gate")
        if isinstance(diagnostics, dict)
        else None
    )
    gate = gate if isinstance(gate, dict) else {}
    gate_status = str(gate.get("status", "NOT_ASSESSED")).strip().upper()
    checks = gate.get("checks")
    checks = checks if isinstance(checks, dict) else {}
    failed_checks = [
        str(name) for name, passed in checks.items() if passed is not True
    ]

    if str(meridian.get("profile", "")).lower() != "standard":
        errors.append("Strict model-health assessment requires a standard sampling profile.")
    if gate_status not in {"PASS", "FAIL"}:
        errors.append(
            "The saved posterior diagnostics do not contain an explicit PASS/FAIL strict convergence gate."
        )
    elif gate_status == "FAIL":
        errors.append(
            "The strict posterior convergence gate failed; failed checks: "
            + (", ".join(failed_checks) if failed_checks else "not itemized")
            + "."
        )
    elif not checks:
        errors.append(
            "The strict convergence gate is marked PASS but has no individual checks."
        )
    elif failed_checks:
        errors.append(
            "The strict convergence gate is marked PASS while one or more checks are false: "
            + ", ".join(failed_checks)
            + "."
        )

    status = "BLOCKED" if errors else "PASS"
    summary = (
        f"Native ModelReviewer status={native_status or 'NOT_ASSESSED'}; "
        f"strict convergence gate={gate_status}; "
        f"failed checks={len(failed_checks)}. "
        "Native health does not override the strict posterior convergence gate."
    )
    return _stage(
        "model_health",
        status,
        summary,
        inputs=inputs,
        outputs=[
            "model_health.html",
            "model_health.json",
            "posterior_diagnostics.json",
            "rhat_by_parameter.csv",
            "posterior_summary.csv",
        ],
        errors=errors,
        warnings=["Model-health review is not campaign-use approval."],
        details={
            "native_model_reviewer_status": native_status,
            "native_health_score": native_score,
            "strict_convergence_gate_status": gate_status,
            "strict_convergence_gate_checks": checks,
            "failed_strict_convergence_checks": failed_checks,
            "posterior_diagnostics": diagnostics or {},
        },
    )

def _panel_provenance_stage(
    manifest: dict[str, Any],
    meridian: dict[str, Any],
    profile: dict[str, Any],
    panel_path: Path | None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    expected_geo_ids = profile.get("geography_ids")
    if not isinstance(expected_geo_ids, list) or not expected_geo_ids:
        if (
            manifest.get("dataset_source_commit") == PRIMARY_MODEL_REFERENCE.get("source_commit")
            and manifest.get("dataset_git_blob_sha1") == PRIMARY_MODEL_REFERENCE.get("source_git_blob_sha1")
            and int(profile.get("rows") or 0) == int(PRIMARY_MODEL_REFERENCE.get("row_count") or -1)
            and int(profile.get("geographies") or 0) == int(PRIMARY_MODEL_REFERENCE.get("geography_count") or -1)
        ):
            expected_geo_ids = PRIMARY_MODEL_REFERENCE.get("geography_ids")
        else:
            expected_geo_ids = None
    candidate_panel = manifest.get("panel_provenance")
    candidate_panel = candidate_panel if isinstance(candidate_panel, dict) else {}
    expected = {
        "source_commit": manifest.get("dataset_source_commit"),
        "source_git_blob_sha1": manifest.get("dataset_git_blob_sha1"),
        "row_count": manifest.get("dataset_rows", profile.get("rows")),
        "geography_count": profile.get("geographies"),
        "week_count": profile.get("weeks"),
        "geography_ids": expected_geo_ids,
        "panel_start": profile.get("start_date"),
        "panel_end": profile.get("end_date"),
    }
    if panel_path is None:
        return (
            _stage(
                "panel_provenance",
                "WARNING",
                "The primary run's source commit/blob are verified, but no historical panel was supplied for an independent canonical fingerprint and geography-ID comparison.",
                inputs=["run_manifest.json", "data_profile.json"],
                warnings=["historical panel not supplied", "archived primary fit has no canonical panel SHA-256"],
                provenance=expected,
            ),
            None,
        )
    if not panel_path.is_file():
        return (
            _stage(
                "panel_provenance",
                "BLOCKED",
                f"Historical panel path does not exist: {panel_path}",
                inputs=[str(panel_path)],
                errors=["Historical panel is missing."],
                provenance=expected,
            ),
            None,
        )

    try:
        frame = pd.read_csv(panel_path)
        actual = canonical_panel_provenance(frame)
        candidate_fields = (
            "source_repository",
            "source_commit",
            "source_git_blob_sha1",
            "row_count",
            "geography_count",
            "geography_ids",
            "week_count",
            "panel_start",
            "panel_end",
            "fingerprint_version",
            "canonical_panel_sha256",
        )
        candidate_panel_mismatches = [
            f"run_manifest panel_provenance {key} differs from the independently fingerprinted panel"
            for key in candidate_fields
            if key in candidate_panel and candidate_panel.get(key) != actual.get(key)
        ]
    except Exception as exc:
        return (
            _stage(
                "panel_provenance",
                "FAILED",
                "Historical panel could not be fingerprinted.",
                inputs=[str(panel_path)],
                errors=[f"{type(exc).__name__}: {exc}"],
                provenance=expected,
            ),
            None,
        )

    mismatches: list[str] = []
    for key in ("source_commit", "row_count", "geography_count", "week_count"):
        expected_value = expected.get(key)
        actual_value = actual.get(key)
        if expected_value is not None and actual_value is not None and expected_value != actual_value:
            mismatches.append(f"{key}: expected {expected_value!r}, received {actual_value!r}")
    computed_git_blob_sha1 = _git_blob_sha1(panel_path)
    if expected.get("source_git_blob_sha1") != computed_git_blob_sha1:
        mismatches.append(
            "historical panel raw Git blob SHA-1 does not match the pinned source: "
            f"expected {expected.get('source_git_blob_sha1')!r}, "
            f"received {computed_git_blob_sha1!r}"
        )
    if expected.get("panel_start") and expected["panel_start"] != actual.get("panel_start"):
        mismatches.append("panel_start differs from data_profile.json")
    if expected.get("panel_end") and expected["panel_end"] != actual.get("panel_end"):
        mismatches.append("panel_end differs from data_profile.json")
    expected_ids = expected.get("geography_ids")
    actual_ids = actual.get("geography_ids")
    if expected_ids and actual_ids is not None:
        if sorted(str(value) for value in expected_ids) != sorted(str(value) for value in actual_ids):
            mismatches.append("geography IDs differ from the saved data profile or pinned primary reference")
    elif expected_ids and actual_ids is None:
        mismatches.append("historical panel fingerprint did not return geography IDs")
    if meridian.get("training_end") and meridian.get("holdout_start"):
        dates = pd.to_datetime(frame["time"], errors="coerce")
        if dates.isna().any():
            mismatches.append("historical panel contains invalid dates")
        elif dates.max().date().isoformat() != str(meridian.get("holdout_end")):
            mismatches.append("historical panel end date differs from the model holdout end")

    detail = {
        **actual,
        "historical_panel_path": str(panel_path),
        "historical_panel_sha256": _sha256(panel_path),
        "historical_panel_git_blob_sha1": computed_git_blob_sha1,
        "expected_geography_ids": expected_ids,
        "geography_ids_verified": bool(expected_ids and actual_ids and sorted(str(v) for v in expected_ids) == sorted(str(v) for v in actual_ids)),
        "candidate_manifest_canonical_panel_sha256": candidate_panel.get("canonical_panel_sha256"),
        "candidate_manifest_fingerprint_version": candidate_panel.get("fingerprint_version"),
        "candidate_manifest_hash_status": "NOT_ASSESSED",
        "archived_primary_canonical_sha256": None,
        "archived_primary_hash_status": "unavailable_in_original_primary_manifest",
    }
    mismatches.extend(candidate_panel_mismatches)
    candidate_hash = candidate_panel.get("canonical_panel_sha256")
    candidate_fingerprint_version = candidate_panel.get("fingerprint_version")
    candidate_hash_status = "NOT_ASSESSED"
    if candidate_hash and candidate_fingerprint_version:
        candidate_hash_status = (
            "MATCHED"
            if candidate_hash == actual.get("canonical_panel_sha256")
            and candidate_fingerprint_version == actual.get("fingerprint_version")
            else "MISMATCHED"
        )
    detail["candidate_manifest_hash_status"] = candidate_hash_status

    if mismatches:
        return (
            _stage(
                "panel_provenance",
                "BLOCKED",
                "Historical panel metadata does not match the saved primary model run.",
                inputs=[str(panel_path), "run_manifest.json", "data_profile.json"],
                errors=mismatches,
                provenance=detail,
                details={"mismatches": mismatches},
            ),
            actual,
        )
    if candidate_hash_status == "MATCHED":
        return (
            _stage(
                "panel_provenance",
                "PASS",
                "The current model candidate's versioned canonical panel SHA-256, pinned source commit/blob, dimensions, geography IDs and date coverage match the independently fingerprinted panel. The historical baseline's missing canonical hash remains NOT_ASSESSED for direct historical comparison.",
                inputs=[str(panel_path), "run_manifest.json", "data_profile.json"],
                provenance=detail,
                details={
                    "fingerprint_version": actual.get("fingerprint_version"),
                    "candidate_manifest_hash_status": candidate_hash_status,
                    "historical_primary_hash_status": "NOT_ASSESSED",
                    "expected_geography_ids": expected_ids,
                    "actual_geography_ids": actual_ids,
                    "geography_ids_verified": bool(
                        expected_ids
                        and actual_ids
                        and sorted(str(value) for value in expected_ids)
                        == sorted(str(value) for value in actual_ids)
                    ),
                },
            ),
            actual,
        )

    return (
        _stage(
            "panel_provenance",
            "WARNING",
            "The pinned source commit/blob, dimensions, geography IDs and date coverage match. The current model manifest does not provide a comparable versioned canonical panel SHA-256; direct canonical-fingerprint verification is therefore NOT_ASSESSED.",
            inputs=[str(panel_path), "run_manifest.json", "data_profile.json"],
            warnings=["current model manifest has no comparable canonical panel SHA-256"],
            provenance=detail,
            details={
                "fingerprint_version": actual.get("fingerprint_version"),
                "candidate_manifest_hash_status": candidate_hash_status,
                "expected_geography_ids": expected_ids,
                "actual_geography_ids": actual_ids,
                "geography_ids_verified": bool(
                    expected_ids
                    and actual_ids
                    and sorted(str(value) for value in expected_ids)
                    == sorted(str(value) for value in actual_ids)
                ),
            },
        ),
        actual,
    )


def _find_provenance_nodes(value: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(value, dict):
        relevant = {
            "source_commit", "source_git_blob_sha1", "dataset_source_commit",
            "dataset_git_blob_sha1", "row_count", "rows", "geography_count",
            "geographies", "geography_ids", "week_count", "weeks",
            "panel_start", "panel_end", "canonical_panel_sha256",
        }
        if relevant.intersection(value):
            found.append(value)
        for child in value.values():
            found.extend(_find_provenance_nodes(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(_find_provenance_nodes(child))
    return found


def _compare_evidence_provenance(
    evidence: dict[str, Any],
    manifest: dict[str, Any],
    profile: dict[str, Any],
    panel_provenance: dict[str, Any] | None,
    *,
    allow_noncanonical_panel_hash: bool = False,
) -> tuple[str, list[str], list[str], dict[str, Any]]:
    aliases = {
        "source_commit": (("source_commit", "dataset_source_commit"), str),
        "source_git_blob_sha1": (("source_git_blob_sha1", "dataset_git_blob_sha1"), str),
        "row_count": (("row_count", "rows", "dataset_rows"), (int, float)),
        "geography_count": (("geography_count", "geo_count", "n_geographies", "geographies"), (int, float)),
        "week_count": (("week_count", "weeks", "n_weeks"), (int, float)),
        "geography_ids": (("geography_ids", "geographies"), list),
        "panel_start": (("panel_start",), str),
        "panel_end": (("panel_end",), str),
        "canonical_panel_sha256": (("canonical_panel_sha256",), str),
    }
    expected = {
        "source_commit": manifest.get("dataset_source_commit", SOURCE_COMMIT),
        "source_git_blob_sha1": manifest.get("dataset_git_blob_sha1", SOURCE_GIT_BLOB_SHA1),
        "row_count": manifest.get("dataset_rows", profile.get("rows")),
        "geography_count": profile.get("geographies"),
        "week_count": profile.get("weeks"),
        "panel_start": profile.get("start_date"),
        "panel_end": profile.get("end_date"),
    }
    if panel_provenance:
        expected.update(panel_provenance)
    nodes = _find_provenance_nodes(evidence)
    mismatches: list[str] = []
    warnings: list[str] = []
    observed: dict[str, Any] = {}
    for canonical, (candidates, expected_type) in aliases.items():
        actual = None
        for node in nodes:
            for candidate in candidates:
                value = node.get(candidate)
                if value is None:
                    continue
                if canonical in {"row_count", "geography_count", "week_count"}:
                    valid_type = isinstance(value, expected_type) and not isinstance(value, bool)
                else:
                    valid_type = isinstance(value, expected_type)
                if valid_type:
                    actual = value
                    break
            if actual is not None:
                break
        expected_value = expected.get(canonical)
        if actual is None:
            continue
        observed[canonical] = actual
        if expected_value is not None and actual != expected_value:
            if canonical == "canonical_panel_sha256" and allow_noncanonical_panel_hash:
                warnings.append("Panel SHA-256 uses a different documented serialization convention; not compared.")
            else:
                mismatches.append(
                    f"{canonical}: expected {expected_value!r}, received {actual!r}"
                )

    required = ("source_commit", "source_git_blob_sha1", "row_count", "geography_count", "week_count")
    for key in required:
        if key not in observed:
            warnings.append(f"Evidence provenance does not expose {key}.")
    if panel_provenance and "canonical_panel_sha256" in observed:
        # A canonical fingerprint can be compared only when both sides use the same versioned algorithm.
        versions = [
            node.get("fingerprint_version")
            for node in nodes
            if node.get("canonical_panel_sha256") is not None
        ]
        if versions and panel_provenance.get("fingerprint_version") not in versions:
            warnings.append("Canonical panel fingerprint versions differ; hashes were not treated as comparable.")
            mismatches = [
                item for item in mismatches if not item.startswith("canonical_panel_sha256:")
            ]
    if mismatches:
        return "BLOCKED", mismatches, warnings, observed
    if warnings:
        return "WARNING", mismatches, warnings, observed
    return "PASS", mismatches, warnings, observed


def _optional_evidence(
    name: str,
    directory: Path | None,
    filename: str,
    manifest: dict[str, Any],
    profile: dict[str, Any],
    panel_provenance: dict[str, Any] | None,
    *,
    allow_noncanonical_panel_hash: bool = False,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    if directory is None:
        return (
            _stage(
                name,
                "NOT_ASSESSED",
                f"{name.replace('_', ' ').title()} evidence directory was not supplied.",
            ),
            None,
        )
    if not directory.is_dir():
        return (
            _stage(
                name,
                "BLOCKED",
                f"Evidence directory does not exist: {directory}",
                inputs=[str(directory)],
                errors=["The supplied optional evidence directory is unavailable."],
            ),
            None,
        )
    payload, error = _read_json(directory / filename)
    if payload is None:
        missing_or_invalid = "unavailable" if error == "file is absent" else "unreadable"
        return (
            _stage(
                name,
                "BLOCKED" if error == "file is absent" else "FAILED",
                f"{filename} is {missing_or_invalid}: {error}",
                inputs=[str(directory)],
                errors=[error or "Evidence JSON is unavailable."],
            ),
            None,
        )
    status, mismatches, warnings, observed = _compare_evidence_provenance(
        payload,
        manifest,
        profile,
        panel_provenance,
        allow_noncanonical_panel_hash=allow_noncanonical_panel_hash,
    )
    return (
        _stage(
            name,
            status,
            f"{filename} was consumed; provenance status is {status}.",
            inputs=[str(directory / filename)],
            warnings=warnings,
            errors=mismatches,
            provenance=observed,
            details={"evidence": payload},
        ),
        payload,
    )


def _sensitivity_stage(directory: Path | None, manifest: dict[str, Any], profile: dict[str, Any], panel: dict[str, Any] | None) -> tuple[dict[str, Any], dict[str, Any] | None]:
    base, payload = _optional_evidence(
        "sensitivity",
        directory,
        "sensitivity_run_manifest.json",
        manifest,
        profile,
        panel,
    )
    if payload is None:
        return base, payload
    records = payload.get("scenario_statuses")
    if not isinstance(records, list) or not records:
        return (
            _stage(
                "sensitivity",
                "WARNING" if base["status"] != "BLOCKED" else "BLOCKED",
                "Sensitivity manifest is present but has no scenario-level status register; completion cannot be verified.",
                inputs=base["inputs"],
                warnings=base["warnings"] + ["Scenario completion is unverified."],
                errors=base["errors"],
                provenance=base["provenance"],
                details={"manifest": payload},
            ),
            payload,
        )
    statuses = [
        str(item.get("status", "NOT_RUN")).upper()
        for item in records
        if isinstance(item, dict)
    ]
    expected_count = int(payload.get("scenario_count") or len(records))
    eligible = int(payload.get("decision_evidence_eligible_scenarios") or sum(
        bool(item.get("decision_evidence_eligible", False))
        for item in records
        if isinstance(item, dict)
    ))
    lineage = payload.get("cross_workstream_lineage")
    if not isinstance(lineage, dict):
        lineage = payload.get("sensitivity_cross_run_lineage")
    lineage_status = str(lineage.get("status", "not_available")).lower() if isinstance(lineage, dict) else "not_available"
    summary = (
        f"{sum(s == 'COMPLETE' for s in statuses)} complete, "
        f"{sum(s == 'PARTIAL' for s in statuses)} partial, "
        f"{sum(s == 'FAILED' for s in statuses)} failed, "
        f"{sum(s == 'NOT_RUN' for s in statuses)} not run; "
        f"{eligible}/{expected_count} evidence-eligible; lineage={lineage_status}."
    )
    if base["status"] == "BLOCKED" or lineage_status in {"blocked_mismatch", "blocked_lineage_mismatch"}:
        status = "BLOCKED"
    elif (
        expected_count == 7
        and len(statuses) == 7
        and all(value == "COMPLETE" for value in statuses)
        and eligible == 7
        and lineage_status == "matched"
        and base["status"] == "PASS"
    ):
        status = "PASS"
    else:
        status = "WARNING"
    warnings = list(base["warnings"])
    if status != "PASS":
        warnings.append("Sensitivity ranking stability is not approved unless all seven standard scenarios are complete and eligible.")
    return (
        _stage(
            "sensitivity",
            status,
            summary,
            inputs=base["inputs"],
            outputs=[
                "sensitivity_roi_mroi.csv",
                "sensitivity_allocations.csv",
                "sensitivity_ranking_stability.csv",
            ],
            warnings=warnings,
            errors=base["errors"],
            provenance=base["provenance"],
            details={
                "scenario_statuses": records,
                "scenario_count": expected_count,
                "eligible_scenarios": eligible,
                "cross_workstream_lineage": lineage,
                "manifest": payload,
            },
        ),
        payload,
    )


def _falsification_stage(directory: Path | None, manifest: dict[str, Any], profile: dict[str, Any], panel: dict[str, Any] | None) -> tuple[dict[str, Any], dict[str, Any] | None]:
    stage, payload = _optional_evidence(
        "falsification",
        directory,
        "falsification_results.json",
        manifest,
        profile,
        panel,
    )
    if payload is None:
        return stage, payload
    lineage = str(payload.get("lineage_status", "")).lower()
    diagnostic = str(payload.get("diagnostic_status", payload.get("overall_status", "not_available"))).lower()
    lead = payload.get("future_media_lead_test", {})
    placebo = payload.get("temporal_circular_shift_placebo", {})
    if stage["status"] == "BLOCKED" or lineage in {"blocked_mismatch", "blocked_lineage_mismatch"}:
        status = "BLOCKED"
    elif "warning" in diagnostic or diagnostic in {"fail", "failed", "potential_falsification_warning"}:
        status = "WARNING"
    elif diagnostic in {"pass", "passed", "no_falsification_signal"}:
        status = stage["status"] if stage["status"] == "WARNING" else "PASS"
    else:
        status = "NOT_ASSESSED"
    lead_p = lead.get("p_value") if isinstance(lead, dict) else None
    if lead_p is None and isinstance(lead, dict):
        joint_lead = lead.get("joint_test_all_leads")
        if isinstance(joint_lead, dict):
            lead_p = joint_lead.get("p_value")
    placebo_p = placebo.get("empirical_p_value") if isinstance(placebo, dict) else None
    if placebo_p is None and isinstance(placebo, dict):
        placebo_p = placebo.get("empirical_upper_tail_probability")
    summary = (
        f"Falsification diagnostic={diagnostic}; future-media lead p={lead_p}; "
        f"circular-shift placebo empirical p={placebo_p}."
    )
    warnings = list(stage["warnings"])
    if diagnostic == "potential_falsification_warning":
        warnings.append("Future-media lead association requires investigation; this is not proof of causal validity or invalidity.")
    return (
        _stage(
            "falsification",
            status,
            summary,
            inputs=stage["inputs"],
            warnings=warnings,
            errors=stage["errors"],
            provenance=stage["provenance"],
            details={"diagnostic_status": diagnostic, "lineage_status": lineage, "lead_test": lead, "placebo": placebo},
        ),
        payload,
    )


def _geo_stage(directory: Path | None, manifest: dict[str, Any], profile: dict[str, Any], panel: dict[str, Any] | None) -> tuple[dict[str, Any], dict[str, Any] | None]:
    stage, payload = _optional_evidence(
        "geo_validation",
        directory,
        "geographic_validation_report.json",
        manifest,
        profile,
        panel,
        allow_noncanonical_panel_hash=True,
    )
    if payload is None:
        return stage, payload
    accuracy = payload.get("predictive_accuracy", {})
    summary_data = accuracy.get("metrics", {}) if isinstance(accuracy, dict) else {}
    r_squared = next(
        (value for key, value in summary_data.items() if str(key).casefold() == "r_squared"),
        {},
    )
    by_granularity = r_squared.get("by_geo_granularity", {}) if isinstance(r_squared, dict) else {}
    national = by_granularity.get("national", {}) if isinstance(by_granularity, dict) else {}
    geographic = by_granularity.get("geo", {}) if isinstance(by_granularity, dict) else {}
    national_r2 = national.get("heldout") if isinstance(national, dict) else None
    geographic_r2 = geographic.get("heldout") if isinstance(geographic, dict) else None
    if stage["status"] == "BLOCKED":
        status = "BLOCKED"
    elif accuracy.get("status") != "available":
        status = "WARNING"
    elif isinstance(national_r2, (int, float)) and national_r2 < 0:
        status = "WARNING"
    else:
        status = "WARNING" if stage["status"] == "WARNING" else "PASS"
    summary = (
        f"Geographic holdout evidence consumed; predictive status={accuracy.get('status')}; "
        f"geo held-out R-squared={geographic_r2}; national held-out R-squared={national_r2}. "
        "A warning is retained where held-out predictive performance is weak."
    )
    return (
        _stage(
            "geo_validation",
            status,
            summary,
            inputs=stage["inputs"],
            warnings=stage["warnings"],
            errors=stage["errors"],
            provenance=stage["provenance"],
            details={
                "heldout_geographies": payload.get("heldout_geographies"),
                "predictive_accuracy": accuracy,
                "numeric_convergence": payload.get("numeric_convergence"),
                "model_health": payload.get("model_health"),
            },
        ),
        payload,
    )


def _diagnostics_stage(directory: Path | None, manifest: dict[str, Any], profile: dict[str, Any], panel: dict[str, Any] | None) -> tuple[dict[str, Any], dict[str, Any] | None]:
    stage, payload = _optional_evidence(
        "diagnostics",
        directory,
        "model_diagnostics_review.json",
        manifest,
        profile,
        panel,
    )
    if payload is None:
        return stage, payload
    dispositions = payload.get("dispositions", {})
    disposition_values = {
        str(value).upper() for value in dispositions.values()
    } if isinstance(dispositions, dict) else set()
    predictive = payload.get("predictive_review", {})
    national = predictive.get("meridian_national_test", {}) if isinstance(predictive, dict) else {}
    r_squared = national.get("r_squared") if isinstance(national, dict) else None
    if stage["status"] == "BLOCKED":
        status = "BLOCKED"
    elif "FAILED" in disposition_values or "WARNING" in disposition_values or "BLOCKED" in disposition_values:
        status = "WARNING"
    else:
        status = stage["status"]
    summary = f"Independent model review disposition={payload.get('disposition')}; national holdout R-squared={r_squared}; channel-use approval remains {dispositions.get('campaign_use_approval', 'unavailable')}."
    return (
        _stage(
            "diagnostics",
            status,
            summary,
            inputs=stage["inputs"],
            warnings=stage["warnings"],
            errors=stage["errors"],
            provenance=stage["provenance"],
            details={
                "disposition": payload.get("disposition"),
                "dispositions": dispositions,
                "predictive_review": predictive,
                "posterior_review": payload.get("posterior_review"),
                "native_health": payload.get("native_health"),
            },
        ),
        payload,
    )


def _identifiability_stage(directory: Path | None, manifest: dict[str, Any], profile: dict[str, Any], panel: dict[str, Any] | None) -> tuple[dict[str, Any], dict[str, Any] | None]:
    stage, payload = _optional_evidence(
        "identifiability",
        directory,
        "identifiability_assessment.json",
        manifest,
        profile,
        panel,
    )
    if payload is None:
        return stage, payload
    raw_status = str(payload.get("status", "not_available")).lower()
    if stage["status"] == "BLOCKED" or raw_status.startswith("blocked_"):
        status = "BLOCKED"
    elif raw_status in {"pass", "passed", "ready"}:
        status = stage["status"] if stage["status"] == "WARNING" else "PASS"
    elif raw_status in {"review_required", "warning"}:
        status = "WARNING"
    else:
        status = "NOT_ASSESSED"
    summary = f"Channel identifiability status={raw_status}; errors={len(payload.get('errors', []))}; warnings={len(payload.get('warnings', []))}."
    return (
        _stage(
            "identifiability",
            status,
            summary,
            inputs=stage["inputs"],
            warnings=stage["warnings"] + list(payload.get("warnings", [])),
            errors=stage["errors"] + list(payload.get("errors", [])),
            provenance=stage["provenance"],
            details={"status": raw_status, "criteria": payload.get("criteria"), "channel_support_summary": payload.get("channel_support_summary")},
        ),
        payload,
    )


def _calibration_stage(directory: Path | None) -> tuple[dict[str, Any], dict[str, Any] | None]:
    if directory is None:
        return (
            _stage(
                "calibration",
                "NOT_ASSESSED",
                "No calibration evidence directory was supplied; no experiment data are assumed.",
            ),
            None,
        )
    if not directory.is_dir():
        return (
            _stage(
                "calibration",
                "BLOCKED",
                f"Calibration evidence directory does not exist: {directory}",
                errors=["The supplied calibration evidence directory is missing."],
            ),
            None,
        )
    payload, error = _read_json(directory / "calibration_readiness.json")
    if payload is None:
        return (
            _stage(
                "calibration",
                "NOT_ASSESSED",
                f"Calibration readiness is unavailable: {error}",
                warnings=[error or "Calibration readiness is unavailable."],
            ),
            None,
        )
    raw_status = str(payload.get("status", "not_available")).upper()
    count = int(payload.get("experiment_count", 0) or 0)
    if raw_status == "NO_EXPERIMENTS_AVAILABLE" and count == 0:
        status = "NOT_ASSESSED"
        summary = "NO_EXPERIMENTS_AVAILABLE: no real lift-test or experiment data were supplied; no calibration is claimed."
    elif raw_status in {"READY_FOR_CALIBRATION", "CALIBRATION_READY"} and count > 0:
        status = "WARNING"
        summary = f"{count} experiment records are marked ready for calibration; independent design/results review and explicit approval are still required."
    else:
        status = "WARNING"
        summary = f"Experiment readiness status={raw_status}; experiment_count={count}; inspect the experiment audit before calibration."
    return (
        _stage(
            "calibration",
            status,
            summary,
            inputs=[str(directory / "calibration_readiness.json")],
            warnings=[] if status == "NOT_ASSESSED" else ["Calibration readiness is not model calibration or campaign approval."],
            details={"status": raw_status, "experiment_count": count, "ready_for_calibration": payload.get("ready_for_calibration"), "summary": payload.get("summary")},
        ),
        payload,
    )


def _copy_top_level(source: Path, destination: Path) -> list[str]:
    copied: list[str] = []
    for item in sorted(source.iterdir()):
        if item.is_file():
            target = destination / item.name
            shutil.copy2(item, target)
            copied.append(item.name)
    return copied


def _copy_optional(
    directories: dict[str, Path | None],
    evidence_root: Path,
) -> list[str]:
    copied: list[str] = []
    for name, directory in directories.items():
        if directory is None or not directory.is_dir():
            continue
        filenames = set(_JSON_COPIES.get(name, ())) | set(_TEXT_COPIES.get(name, ()))
        for filename in sorted(filenames):
            source = directory / filename
            if source.is_file():
                target = evidence_root / filename
                shutil.copy2(source, target)
                copied.append(str(target.relative_to(evidence_root)))
    return copied


def _allocation_stage(
    artifact_dir: Path,
    output_dir: Path,
    meridian: dict[str, Any],
    historical_panel: Path | None,
) -> dict[str, Any]:
    baseline = artifact_dir / "budget_nonoptimized.csv"
    optimized = artifact_dir / "budget_optimized.csv"
    if not baseline.is_file() or not optimized.is_file():
        return _stage(
            "allocation_audit",
            "BLOCKED",
            "Meridian optimized and non-optimized budget exports are mandatory for the allocation audit.",
            inputs=[str(baseline), str(optimized)],
            errors=["One or both allocation CSV exports are missing."],
        )
    bounds = meridian.get("spend_bounds_relative_to_historical_channel_allocation")
    if not isinstance(bounds, (list, tuple)) or len(bounds) != 2:
        return _stage(
            "allocation_audit",
            "BLOCKED",
            "Spend constraints cannot be derived from the saved Meridian run manifest.",
            inputs=["run_manifest.json"],
            errors=["spend_bounds_relative_to_historical_channel_allocation must contain lower and upper multipliers."],
        )
    lower_multiplier, upper_multiplier = float(bounds[0]), float(bounds[1])
    if lower_multiplier > 1.0 or upper_multiplier < 1.0 or lower_multiplier < 0:
        return _stage(
            "allocation_audit",
            "BLOCKED",
            f"Invalid manifest spend bounds: {bounds!r}",
            inputs=["run_manifest.json"],
            errors=["Manifest spend multipliers must bracket baseline spend."],
        )
    lower = 1.0 - lower_multiplier
    upper = upper_multiplier - 1.0
    target = output_dir / "allocation_assessment.json"
    try:
        assessment = audit_allocation(
            baseline,
            optimized,
            historical_panel_csv=historical_panel,
            summary_metrics_csv=(
                artifact_dir / "analyzer_summary_metrics.csv"
                if (artifact_dir / "analyzer_summary_metrics.csv").is_file()
                else None
            ),
            spend_constraint_lower=lower,
            spend_constraint_upper=upper,
            optimization_start=meridian.get("optimization_start"),
            optimization_end=meridian.get("optimization_end"),
            output_json=target,
        )
    except Exception as exc:
        return _stage(
            "allocation_audit",
            "FAILED",
            "Allocation audit raised an exception; no approval is implied.",
            inputs=[str(baseline), str(optimized)],
            outputs=[str(target)] if target.is_file() else [],
            errors=[f"{type(exc).__name__}: {exc}"],
        )
    raw_status = str(assessment.get("status", "review_required")).lower()
    warnings = assessment.get("warnings", [])
    failures = assessment.get("failures", [])
    if raw_status in {"failed", "fail", "blocked"} or failures:
        status = "FAILED"
    elif raw_status in {"pass", "passed", "approved"} and not warnings:
        status = "PASS"
    else:
        status = "WARNING"
    summary = (
        f"Allocation audit status={raw_status}; warnings={len(warnings) if isinstance(warnings, list) else 'recorded'}; "
        f"failures={len(failures) if isinstance(failures, list) else 'recorded'}. "
        "The audit is not an allocation approval."
    )
    return _stage(
        "allocation_audit",
        status,
        summary,
        inputs=[str(baseline), str(optimized), *([str(historical_panel)] if historical_panel else [])],
        outputs=[str(target)],
        warnings=[str(item) for item in warnings] if isinstance(warnings, list) else [str(warnings)],
        errors=[str(item) for item in failures] if isinstance(failures, list) else [str(failures)],
        details={
            "status": raw_status,
            "spend_constraint_lower_fraction": lower,
            "spend_constraint_upper_fraction": upper,
            "optimization_start": meridian.get("optimization_start"),
            "optimization_end": meridian.get("optimization_end"),
            "historical_panel_supplied": historical_panel is not None,
            "assessment": assessment,
        },
    )


def run_review_pipeline(
    artifacts: str | Path,
    output: str | Path,
    *,
    historical_panel: str | Path | None = None,
    sensitivity_dir: str | Path | None = None,
    falsification_dir: str | Path | None = None,
    geo_validation_dir: str | Path | None = None,
    identifiability_dir: str | Path | None = None,
    diagnostics_dir: str | Path | None = None,
    calibration_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Build a deterministic post-fit review bundle from previously saved evidence."""
    artifact_dir = Path(artifacts).expanduser().resolve()
    output_dir = Path(output).expanduser().resolve()
    if not artifact_dir.is_dir():
        raise ReviewPipelineError(f"Model artifact directory does not exist: {artifact_dir}")
    if artifact_dir == output_dir or artifact_dir in output_dir.parents:
        # The standard command writes to artifacts/final_review. Its source is the
        # parent directory, so only the evidence view inside output is ever staged.
        if artifact_dir == output_dir:
            raise ReviewPipelineError("Output directory cannot be the model artifact directory.")
    output_dir.mkdir(parents=True, exist_ok=True)
    evidence_root = output_dir / "evidence_view"
    if evidence_root.exists():
        shutil.rmtree(evidence_root)
    evidence_root.mkdir(parents=True, exist_ok=True)

    manifest, meridian, model_data = _validate_model_run(artifact_dir)
    profile = model_data["profile"]
    stages: list[dict[str, Any]] = []
    stages.append(_model_integrity_stage(artifact_dir, manifest, meridian, model_data))
    stages.append(_model_health_stage(artifact_dir, meridian))
    panel_path = Path(historical_panel).expanduser().resolve() if historical_panel else None
    panel_stage, panel_provenance = _panel_provenance_stage(manifest, meridian, profile, panel_path)
    stages.append(panel_stage)

    optional_paths = {
        "sensitivity": Path(sensitivity_dir).expanduser().resolve() if sensitivity_dir else None,
        "falsification": Path(falsification_dir).expanduser().resolve() if falsification_dir else None,
        "geo_validation": Path(geo_validation_dir).expanduser().resolve() if geo_validation_dir else None,
        "identifiability": Path(identifiability_dir).expanduser().resolve() if identifiability_dir else None,
        "diagnostics": Path(diagnostics_dir).expanduser().resolve() if diagnostics_dir else None,
        "calibration": Path(calibration_dir).expanduser().resolve() if calibration_dir else None,
    }
    sens_stage, sens_payload = _sensitivity_stage(optional_paths["sensitivity"], manifest, profile, panel_provenance)
    stages.append(sens_stage)
    fals_stage, fals_payload = _falsification_stage(optional_paths["falsification"], manifest, profile, panel_provenance)
    stages.append(fals_stage)
    geo_stage, geo_payload = _geo_stage(optional_paths["geo_validation"], manifest, profile, panel_provenance)
    stages.append(geo_stage)
    diag_stage, diag_payload = _diagnostics_stage(optional_paths["diagnostics"], manifest, profile, panel_provenance)
    stages.append(diag_stage)
    ident_stage, ident_payload = _identifiability_stage(optional_paths["identifiability"], manifest, profile, panel_provenance)
    stages.append(ident_stage)
    calibration_stage, calibration_payload = _calibration_stage(optional_paths["calibration"])
    stages.append(calibration_stage)

    stages.append(_allocation_stage(artifact_dir, output_dir, meridian, panel_path))

    # The evidence view is a disposable, clean staging directory. Source artifacts are
    # only read/copied; all downstream governance/report files are written under output.
    copied = _copy_top_level(artifact_dir, evidence_root)
    copied_optional = _copy_optional(optional_paths, evidence_root)

    # Rebind any optional evidence JSON used by governance under their real contracts.
    if sens_payload is not None:
        _write_json(evidence_root / "sensitivity_run_manifest.json", sens_payload)
    if fals_payload is not None:
        _write_json(evidence_root / "falsification_results.json", fals_payload)
    if geo_payload is not None:
        _write_json(evidence_root / "geographic_validation_report.json", geo_payload)
    if diag_payload is not None:
        _write_json(evidence_root / "model_diagnostics_review.json", diag_payload)
    if ident_payload is not None:
        _write_json(evidence_root / "identifiability_assessment.json", ident_payload)
    if calibration_payload is not None:
        _write_json(evidence_root / "calibration_readiness.json", calibration_payload)

    allocation_path = output_dir / "allocation_assessment.json"
    if allocation_path.is_file():
        shutil.copy2(allocation_path, evidence_root / "allocation_assessment.json")

    governance = assess_run(evidence_root, write_outputs=True)
    gov_stage_status = (
        "PASS"
        if governance.get("technical_readiness") == "READY_FOR_INDEPENDENT_REVIEW"
        else "WARNING"
        if governance.get("technical_readiness") == "REVIEW_REQUIRED"
        else "BLOCKED"
    )
    stages.append(
        _stage(
            "governance",
            gov_stage_status,
            f"Governance technical_readiness={governance.get('technical_readiness')}; "
            f"decision_use_status={governance.get('decision_use_status')}; "
            f"findings={len(governance.get('findings', []))}.",
            inputs=["evidence_view/*"],
            outputs=[
                "evidence_view/governance_assessment.json",
                "evidence_view/governance_findings.csv",
                "evidence_view/governance_summary.md",
            ],
            warnings=list(governance.get("limitations", [])),
            details={
                "technical_readiness": governance.get("technical_readiness"),
                "decision_use_status": governance.get("decision_use_status"),
                "finding_counts": governance.get("finding_counts"),
            },
        )
    )

    # Give the stakeholder renderer the complete stage register. The report-generation
    # stage itself is recorded after rendering and therefore is intentionally omitted
    # from the embedded table rather than being represented as an unverified PASS.
    preliminary = {
        "schema_version": "1.0",
        "overall_status": "WARNING",
        "source_artifacts": str(artifact_dir),
        "source_run_manifest_sha256": _sha256(artifact_dir / "run_manifest.json"),
        "source_commit": manifest.get("dataset_source_commit"),
        "source_git_blob_sha1": manifest.get("dataset_git_blob_sha1"),
        "stages": stages,
        "outputs": {},
        "limitations": [
            "Evidence is from Google's simulated Meridian panel, not a real advertiser dataset.",
            "Automated review is not causal identification or business approval.",
            "Incomplete sensitivity or unavailable experiment/geographic evidence is not promoted to a pass.",
        ],
    }
    _write_json(evidence_root / "review_pipeline.json", preliminary)
    report_path = output_dir / "stakeholder_report.html"
    try:
        generate_stakeholder_report(evidence_root, report_path)
        stages.append(
            _stage(
                "stakeholder_report",
                "PASS",
                "Self-contained stakeholder HTML report generated from the staged evidence view.",
                inputs=["evidence_view/review_pipeline.json", "evidence_view/governance_assessment.json"],
                outputs=[str(report_path)],
            )
        )
    except Exception as exc:
        stages.append(
            _stage(
                "stakeholder_report",
                "FAILED",
                "Stakeholder report generation failed.",
                errors=[f"{type(exc).__name__}: {exc}"],
            )
        )

    blocked = any(item["status"] in {"BLOCKED", "FAILED"} for item in stages)
    warning = any(item["status"] in {"WARNING", "NOT_ASSESSED"} for item in stages)
    overall = "BLOCKED" if blocked else "WARNING" if warning else "PASS"
    output_files = [
        "review_pipeline.json",
        "allocation_assessment.json",
        "stakeholder_report.html",
        "evidence_view/governance_assessment.json",
        "evidence_view/governance_findings.csv",
        "evidence_view/governance_summary.md",
    ]
    final = {
        "schema_version": "1.0",
        "overall_status": overall,
        "source_artifacts": str(artifact_dir),
        "source_run_manifest_sha256": _sha256(artifact_dir / "run_manifest.json"),
        "source_commit": manifest.get("dataset_source_commit"),
        "source_git_blob_sha1": manifest.get("dataset_git_blob_sha1"),
        "stages": stages,
        "outputs": output_files,
        "copied_source_files": copied,
        "copied_optional_evidence": copied_optional,
        "governance": {
            "technical_readiness": governance.get("technical_readiness"),
            "decision_use_status": governance.get("decision_use_status"),
            "finding_counts": governance.get("finding_counts"),
        },
        "limitations": [
            "Evidence is from Google's simulated Meridian panel, not a real advertiser dataset.",
            "Automated review is not causal identification or business approval.",
            "Missing experiment data remains NO_EXPERIMENTS_AVAILABLE / NOT_ASSESSED.",
            "Sensitivity status remains incomplete until all seven standard scenarios are complete, eligible and provenance-matched.",
            "Geographic, predictive, sampler and identifiability warnings are preserved as findings rather than converted into approval.",
        ],
    }
    _write_json(output_dir / "review_pipeline.json", final)
    # Keep the embedded evidence manifest aligned with the final stage dispositions.
    _write_json(evidence_root / "review_pipeline.json", final)
    return final


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mmm-review",
        description="Integrate saved MMM model and validation artifacts without fitting a model.",
    )
    parser.add_argument("--artifacts", type=Path, required=True, help="Saved Meridian model-run artifact directory.")
    parser.add_argument("--output", type=Path, required=True, help="Deterministic review-bundle output directory.")
    parser.add_argument("--historical-panel", type=Path, default=None)
    parser.add_argument("--sensitivity-dir", type=Path, default=None)
    parser.add_argument("--falsification-dir", type=Path, default=None)
    parser.add_argument("--geo-validation-dir", type=Path, default=None)
    parser.add_argument("--identifiability-dir", type=Path, default=None)
    parser.add_argument("--diagnostics-dir", type=Path, default=None)
    parser.add_argument("--calibration-dir", type=Path, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = run_review_pipeline(
            args.artifacts,
            args.output,
            historical_panel=args.historical_panel,
            sensitivity_dir=args.sensitivity_dir,
            falsification_dir=args.falsification_dir,
            geo_validation_dir=args.geo_validation_dir,
            identifiability_dir=args.identifiability_dir,
            diagnostics_dir=args.diagnostics_dir,
            calibration_dir=args.calibration_dir,
        )
    except ReviewPipelineError as exc:
        print(f"mmm-review: {exc}")
        return 2
    print(json.dumps({"overall_status": result["overall_status"], "output": str(args.output)}, indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
