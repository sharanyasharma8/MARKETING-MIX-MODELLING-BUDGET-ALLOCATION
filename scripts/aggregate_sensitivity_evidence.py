"""Validate, classify and aggregate sensitivity workstream standard sensitivity evidence."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from mmm_decision_lab.config import (
    CHANNELS,
    DEFAULT_HOLDOUT_WEEKS,
    EXPECTED_GEOS,
    EXPECTED_ROWS,
    EXPECTED_WEEKS,
    PROFILES,
    SOURCE_COMMIT,
    SOURCE_GIT_BLOB_SHA1,
)
from mmm_decision_lab.provenance import build_primary_model_comparison
from mmm_decision_lab.sensitivity import (
    _stability_table,
    _write_analysis_report,
    build_sensitivity_matrix,
)

PUBLIC_STATUSES = ("COMPLETE", "PARTIAL", "FAILED", "NOT_RUN")
EXPECTED_SPEND_CONSTRAINT_RELATIVE = 0.30
EXPECTED_GEO_IDS = sorted(f"Geo{index}" for index in range(EXPECTED_GEOS))
EXPECTED_SAMPLING = {
    "chains": 4,
    "adapt": 1000,
    "burnin": 500,
    "draws": 1000,
    "prior_draws": 500,
}
EXPECTED_SAMPLING_EXECUTION = {
    "posterior_chain_batches": [1, 1, 1, 1],
    "prior_sampling_batch_size": 10,
    "posterior_reconstruction_batch_size": 5,
    "posterior_parallel_iterations": 1,
}
ROI_COLUMNS = (
    "prior_roi_mean", "prior_roi_ci_lo", "prior_roi_ci_hi",
    "posterior_roi_mean", "posterior_roi_ci_lo", "posterior_roi_ci_hi",
    "prior_mroi_mean", "prior_mroi_ci_lo", "prior_mroi_ci_hi",
    "posterior_mroi_mean", "posterior_mroi_ci_lo", "posterior_mroi_ci_hi",
    "roi_prior_to_posterior_shift", "mroi_prior_to_posterior_shift",
)
ALLOCATION_COLUMNS = (
    "scenario_id", "channel", "optimized_spend", "allocation_share", "allocation_rank",
)


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")


def _fallback_manifest(scenario_id: str, status: str, reason: str | None = None) -> dict[str, Any]:
    scenario = next(item for item in build_sensitivity_matrix() if item.scenario_id == scenario_id)
    errors = [reason] if reason else []
    return {
        **asdict(scenario),
        "scenario_id": scenario_id,
        "status": status.casefold(),
        "health": {"overall_status": "not_run"},
        "convergence": {
            "status": "not_assessed",
            "max_rhat": None,
            "divergences": None,
            "bulk_ess_status": "not_assessed",
            "bulk_ess_min": None,
            "bulk_ess_median": None,
        },
        "decision_evidence_eligible": False,
        "errors": errors,
        "sampling_profile": "standard",
        "sampling_settings": EXPECTED_SAMPLING,
        "decision_grade_sampling_profile": True,
        "seed": 2026,
        "holdout_weeks": DEFAULT_HOLDOUT_WEEKS,
    }


def _attempt_number(payload: dict[str, Any]) -> int:
    try:
        return int(payload.get("run_attempt") or 0)
    except (TypeError, ValueError):
        return 0


def _scenario_artifact(
    root: Path, scenario_id: str
) -> tuple[dict[str, Any], Path | None, dict[str, Any]]:
    """Select the latest attempt for a scenario; never equate missing with failure."""
    executions: list[tuple[tuple[int, int, str], Path, dict[str, Any]]] = []
    for path in root.rglob("scenario_execution.json") if root.exists() else []:
        execution = _read_json(path)
        if not execution or execution.get("scenario_id") != scenario_id:
            continue
        terminal = str(execution.get("status", "")).upper() in {
            "COMPLETE", "PARTIAL", "FAILED"
        }
        key = (_attempt_number(execution), int(terminal), str(path))
        executions.append((key, path, execution))

    for _, execution_path, execution in sorted(executions, reverse=True):
        artifact_root = execution_path.parent
        manifest_path = None
        manifest = None
        malformed_manifest = False
        for candidate in artifact_root.rglob("scenario_manifest.json"):
            payload = _read_json(candidate)
            if payload and payload.get("scenario_id") == scenario_id:
                manifest_path, manifest = candidate, payload
                break
            if candidate.parent.name == scenario_id:
                malformed_manifest = True

        failure = None
        for candidate in artifact_root.rglob("scenario_failure.json"):
            payload = _read_json(candidate)
            if payload and payload.get("scenario_id") == scenario_id:
                failure = payload
                break

        step_outcome = str(execution.get("step_outcome") or "").casefold()
        exit_code = execution.get("exit_code")
        interruption_note = execution.get("interruption_note")
        details = {
            "execution": execution,
            "artifact_root": artifact_root,
            "execution_path": execution_path,
            "failure": failure,
            "interruption": {
                "step_outcome": execution.get("step_outcome"),
                "exit_code": exit_code,
                "note": interruption_note,
                "recorded_status": execution.get("status"),
            },
        }
        if manifest is not None:
            return manifest, manifest_path.parent, details
        if failure is not None or str(execution.get("status", "")).upper() == "FAILED":
            reason = (failure or execution).get("error") or "Scenario process recorded a failure."
            return _fallback_manifest(scenario_id, "failed", str(reason)), None, details
        if malformed_manifest:
            reason = "A scenario manifest was present but malformed."
        elif step_outcome == "cancelled":
            reason = (
                "Scenario job was cancelled before a final scenario manifest was written. "
                f"{interruption_note or 'The recorded job outcome is cancelled.'}"
            )
        elif step_outcome == "failure" and exit_code is not None:
            reason = (
                f"Scenario process failed with exit code {exit_code} before a final scenario "
                f"manifest was written. {interruption_note or ''}"
            ).strip()
        elif step_outcome:
            reason = (
                f"Scenario ended with step outcome {step_outcome!r} before a final scenario "
                f"manifest was written. {interruption_note or ''}"
            ).strip()
        else:
            reason = (
                "The scenario has only a started record. The runner did not upload a final "
                "execution record, so the terminal cause is unavailable."
            )
        return _fallback_manifest(scenario_id, "partial", reason), None, details

    # Older artifacts may not contain scenario_execution.json; keep them visible,
    # but they cannot be marked complete without the new execution identity.
    for path in root.rglob("scenario_manifest.json") if root.exists() else []:
        manifest = _read_json(path)
        if manifest and manifest.get("scenario_id") == scenario_id:
            artifact_root = next(
                (
                    parent for parent in (path.parent, *path.parents)
                    if (parent / "sensitivity_run_manifest.json").exists()
                ),
                path.parent,
            )
            return manifest, path.parent, {
                "execution": None,
                "artifact_root": artifact_root,
                "execution_path": None,
                "failure": None,
            }

    for path in root.rglob("scenario_failure.json") if root.exists() else []:
        failure = _read_json(path)
        if failure and failure.get("scenario_id") == scenario_id:
            return _fallback_manifest(
                scenario_id, "failed", str(failure.get("error") or failure.get("error_type"))
            ), None, {"execution": None, "artifact_root": path.parent, "failure": failure}

    malformed = [
        path for path in root.rglob("scenario_manifest.json")
        if path.parent.name == scenario_id and _read_json(path) is None
    ] if root.exists() else []
    if malformed:
        return _fallback_manifest(
            scenario_id, "partial", "The scenario manifest was malformed and could not be parsed."
        ), None, {"execution": None, "artifact_root": malformed[0].parent, "failure": None}

    return _fallback_manifest(
        scenario_id, "not_run", "No scenario start record, result manifest or failure record was uploaded."
    ), None, {"execution": None, "artifact_root": None, "failure": None}


def _read_scenario_csv(
    scenario_dir: Path,
    filename: str,
    required_columns: tuple[str, ...],
    scenario_id: str,
) -> tuple[pd.DataFrame | None, list[str]]:
    path = scenario_dir / filename
    errors: list[str] = []
    if not path.exists() or path.stat().st_size == 0:
        return None, [f"Missing or empty {filename}."]
    try:
        frame = pd.read_csv(path)
    except (OSError, UnicodeDecodeError, pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        return None, [f"Could not read {filename}: {type(exc).__name__}: {exc}"]

    missing = [column for column in required_columns if column not in frame.columns]
    if missing:
        errors.append(f"{filename} is missing columns: {missing}.")
    if "scenario_id" not in frame.columns:
        errors.append(f"{filename} has no scenario_id column.")
    elif not frame.empty and set(frame["scenario_id"].astype(str)) != {scenario_id}:
        errors.append(f"{filename} contains scenario IDs other than {scenario_id}.")
    if frame.empty:
        errors.append(f"{filename} contains no rows.")
    return (frame if not errors else None), errors


def _validate_complete_scenario(
    scenario_id: str,
    scenario_manifest: dict[str, Any],
    scenario_dir: Path,
    run_manifest: dict[str, Any] | None,
    execution: dict[str, Any] | None,
    *,
    expected_commit: str,
    seed: int,
    holdout_weeks: int,
) -> tuple[list[str], dict[str, pd.DataFrame]]:
    errors: list[str] = []
    frames: dict[str, pd.DataFrame] = {}
    if str(scenario_manifest.get("status", "")).casefold() != "complete":
        errors.append("Scenario model status is not complete.")
    if run_manifest is None:
        errors.append("The scenario-specific sensitivity_run_manifest.json is missing or malformed.")
    if execution is None:
        errors.append("The provenance-bearing scenario_execution.json is missing.")
    if errors:
        return errors, frames

    assert run_manifest is not None and execution is not None
    if str(execution.get("status", "")).upper() != "COMPLETE":
        errors.append("The execution record is not COMPLETE.")
    if execution.get("profile") != "standard" or run_manifest.get("profile") != "standard":
        errors.append("The run does not use the standard profile.")
    if execution.get("seed") != seed or run_manifest.get("seed") != seed or scenario_manifest.get("seed") != seed:
        errors.append("Scenario seed does not match the requested seed.")
    if (
        execution.get("holdout_weeks") != holdout_weeks
        or run_manifest.get("holdout_weeks") != holdout_weeks
        or scenario_manifest.get("holdout_weeks") != holdout_weeks
    ):
        errors.append("Scenario holdout length does not match the requested holdout.")
    try:
        budget_constraint = float(run_manifest.get("spend_constraint_relative"))
    except (TypeError, ValueError):
        budget_constraint = float("nan")
    if not np.isclose(
        budget_constraint, EXPECTED_SPEND_CONSTRAINT_RELATIVE, rtol=0.0, atol=1e-12
    ):
        errors.append("Scenario run does not use the common 30% spend constraint.")
    if run_manifest.get("selected_scenarios") != [scenario_id]:
        errors.append("The run manifest does not identify exactly this one-factor scenario.")

    settings = execution.get("sampling_profile")
    if settings != EXPECTED_SAMPLING or run_manifest.get("sampling_settings") != EXPECTED_SAMPLING:
        errors.append("The MCMC settings do not match the required standard sampling profile.")
    sampling_execution = execution.get("sampling_execution")
    if (
        sampling_execution != EXPECTED_SAMPLING_EXECUTION
        or run_manifest.get("sampling_execution") != EXPECTED_SAMPLING_EXECUTION
        or scenario_manifest.get("sampling_execution") != EXPECTED_SAMPLING_EXECUTION
    ):
        errors.append("The sampler execution does not match the verified sequential memory-control profile.")
    for key, expected in (
        ("chains", EXPECTED_SAMPLING["chains"]),
        ("adapt_draws_per_chain", EXPECTED_SAMPLING["adapt"]),
        ("burnin_draws_per_chain", EXPECTED_SAMPLING["burnin"]),
        ("kept_draws_per_chain", EXPECTED_SAMPLING["draws"]),
        ("prior_draws", EXPECTED_SAMPLING["prior_draws"]),
    ):
        if scenario_manifest.get(key) != expected:
            errors.append(f"Scenario manifest field {key} does not match the standard profile.")

    run_id = execution.get("run_id")
    commit = execution.get("commit")
    if not run_id:
        errors.append("Execution record has no GitHub run ID.")
    if not commit or not re.fullmatch(r"[0-9a-f]{40}", str(commit)):
        errors.append("Execution record has no valid 40-character commit SHA.")
    if expected_commit != "unknown" and commit != expected_commit:
        errors.append("Execution commit does not match the aggregation workflow commit.")
    if str(run_manifest.get("workflow_run_id")) != str(run_id):
        errors.append("Run manifest and execution record have different workflow run IDs.")
    if str(run_manifest.get("workflow_run_attempt")) != str(execution.get("run_attempt")):
        errors.append("Run manifest and execution record have different workflow attempts.")
    if run_manifest.get("analysis_code_commit") != commit:
        errors.append("Run manifest analysis-code commit does not match the execution record.")
    if scenario_manifest.get("analysis_code_commit") != commit:
        errors.append("Scenario manifest analysis-code commit does not match the execution record.")
    if str(scenario_manifest.get("workflow_run_id")) != str(run_id):
        errors.append("Scenario manifest and execution record have different workflow run IDs.")
    if scenario_manifest.get("run_id") != run_id or scenario_manifest.get("commit") != commit:
        errors.append("Scenario manifest run identity does not match the execution record.")

    primary_comparison = run_manifest.get("primary_model_comparison")
    if not isinstance(primary_comparison, dict) or primary_comparison.get("status") not in {
        "matched", "warning_primary_hash_unavailable"
    }:
        errors.append("Primary standard-run lineage comparison is missing or blocked.")

    provenance = run_manifest.get("panel_provenance")
    execution_provenance = execution.get("panel_provenance")
    scenario_provenance = scenario_manifest.get("panel_provenance")
    if not isinstance(provenance, dict):
        errors.append("Run manifest has no panel provenance object.")
        provenance = {}
    panel_hash = provenance.get("canonical_panel_sha256")
    if not isinstance(panel_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", panel_hash):
        errors.append("Canonical panel SHA-256 is missing or malformed.")
    provenance_fields = (
        "canonical_panel_sha256", "source_commit", "source_git_blob_sha1", "row_count",
        "geography_count", "geography_ids", "week_count", "panel_start", "panel_end",
    )
    for other in (execution_provenance, scenario_provenance):
        if not isinstance(other, dict) or any(
            other.get(field) != provenance.get(field) for field in provenance_fields
        ):
            errors.append("Scenario, execution and run manifests do not share identical panel provenance.")
            break
    if execution.get("panel_sha256") != panel_hash or run_manifest.get("panel_sha256") != panel_hash:
        errors.append("Top-level panel hash does not match canonical panel provenance.")
    if provenance.get("source_commit") != SOURCE_COMMIT:
        errors.append("Panel source commit does not match the pinned Meridian data source.")
    if provenance.get("source_git_blob_sha1") != SOURCE_GIT_BLOB_SHA1:
        errors.append("Panel source Git blob does not match the pinned Meridian data source.")
    if provenance.get("row_count") != EXPECTED_ROWS:
        errors.append("Panel row count does not match the pinned 6,240-row panel.")
    if provenance.get("geography_count") != EXPECTED_GEOS:
        errors.append("Panel geography count does not match the pinned 40-geography panel.")
    if provenance.get("week_count") != EXPECTED_WEEKS:
        errors.append("Panel week count does not match the pinned 156-week panel.")
    if provenance.get("geography_ids") != EXPECTED_GEO_IDS:
        errors.append("Panel geography IDs do not match the pinned 40-geography panel.")
    for key in ("training_end", "holdout_start", "holdout_end"):
        if not run_manifest.get(key) or scenario_manifest.get(key) != run_manifest.get(key):
            errors.append(f"Scenario and run manifest {key} boundaries do not match.")
    if run_manifest.get("holdout_end") != provenance.get("panel_end"):
        errors.append("The holdout end does not coincide with the pinned panel end.")

    health = scenario_manifest.get("health")
    convergence = scenario_manifest.get("convergence")
    if not isinstance(health, dict) or not health.get("overall_status"):
        errors.append("Model-health status is missing.")
    if not isinstance(convergence, dict):
        errors.append("Convergence diagnostics are missing.")
        convergence = {}
    try:
        max_rhat = float(convergence.get("max_rhat"))
        min_bulk_ess = float(convergence.get("bulk_ess_min"))
        divergences = int(convergence.get("divergences"))
        diagnostics_finite = (
            np.isfinite(max_rhat) and np.isfinite(min_bulk_ess)
            and max_rhat > 0 and min_bulk_ess > 0 and divergences >= 0
        )
    except (TypeError, ValueError):
        diagnostics_finite = False
    if not diagnostics_finite:
        errors.append("R-hat, bulk ESS or divergence evidence is missing or invalid.")
    if convergence.get("bulk_ess_status") != "assessed":
        errors.append("ArviZ bulk effective sample size was not assessed.")
    if scenario_manifest.get("errors"):
        errors.extend(str(value) for value in scenario_manifest["errors"])

    roi, roi_errors = _read_scenario_csv(
        scenario_dir,
        "channel_roi_mroi.csv",
        ("scenario_id", "channel", *ROI_COLUMNS),
        scenario_id,
    )
    predictive, predictive_errors = _read_scenario_csv(
        scenario_dir,
        "predictive_accuracy.csv",
        ("scenario_id",),
        scenario_id,
    )
    allocation, allocation_errors = _read_scenario_csv(
        scenario_dir,
        "optimized_budget_by_channel.csv",
        ALLOCATION_COLUMNS,
        scenario_id,
    )
    errors.extend(roi_errors + predictive_errors + allocation_errors)
    if roi is not None:
        if set(roi["channel"].astype(str)) != set(CHANNELS) or roi["channel"].duplicated().any():
            errors.append("ROI/mROI output does not contain exactly one row for each paid channel.")
        else:
            for column in ROI_COLUMNS:
                values = pd.to_numeric(roi[column], errors="coerce").to_numpy(dtype=float)
                if not np.isfinite(values).all():
                    errors.append(f"ROI/mROI output contains non-finite values in {column}.")
                    break
            frames["roi"] = roi
    if predictive is not None:
        numeric = predictive.select_dtypes(include=[np.number]).columns
        if not len(numeric) or not np.isfinite(predictive[numeric].to_numpy(dtype=float)).all():
            errors.append("Predictive comparison has no finite numeric accuracy metrics.")
        else:
            frames["predictive"] = predictive
    if allocation is not None:
        if set(allocation["channel"].astype(str)) != set(CHANNELS) or allocation["channel"].duplicated().any():
            errors.append("Allocation output does not contain exactly one row for each paid channel.")
        elif not np.isfinite(
            allocation[["optimized_spend", "allocation_share", "allocation_rank"]]
            .apply(pd.to_numeric, errors="coerce")
            .to_numpy(dtype=float)
        ).all():
            errors.append("Allocation output contains non-finite spend, share or rank values.")
        else:
            frames["allocation"] = allocation
    return errors, frames


def _concat_frames(frames: list[pd.DataFrame]) -> pd.DataFrame:
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def _append_report(path: Path, text: str) -> None:
    with path.open("a", encoding="utf-8") as stream:
        stream.write(text)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sensitivity-input", type=Path, required=True)
    parser.add_argument("--falsification-input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--analysis-code-commit", default=os.environ.get("GITHUB_SHA", "unknown"))
    parser.add_argument("--holdout-weeks", type=int, default=DEFAULT_HOLDOUT_WEEKS)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()

    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    scenario_ids = [scenario.scenario_id for scenario in build_sensitivity_matrix()]
    scenario_results: list[dict[str, Any]] = []
    status_records: list[dict[str, Any]] = []
    failure_register: list[dict[str, Any]] = []
    run_manifests: list[dict[str, Any]] = []
    scenario_executions: list[dict[str, Any]] = []
    roi_frames: list[pd.DataFrame] = []
    predictive_frames: list[pd.DataFrame] = []
    allocation_frames: list[pd.DataFrame] = []
    eligible_ids: set[str] = set()

    for scenario_id in scenario_ids:
        source_manifest, source_scenario_dir, details = _scenario_artifact(
            args.sensitivity_input, scenario_id
        )
        execution = details.get("execution")
        if isinstance(execution, dict):
            scenario_executions.append(execution)
        artifact_root = details.get("artifact_root")
        run_manifest = (
            _read_json(artifact_root / "sensitivity_run_manifest.json")
            if isinstance(artifact_root, Path)
            else None
        )
        if run_manifest is not None:
            run_manifests.append(run_manifest)

        raw_status = str(source_manifest.get("status", "not_run")).casefold()
        status = "NOT_RUN" if raw_status == "not_run" else raw_status.upper()
        if status not in PUBLIC_STATUSES:
            status = "PARTIAL"
        reasons: list[str] = []
        scenario_output = output / "scenarios" / scenario_id
        if source_scenario_dir is not None:
            shutil.copytree(source_scenario_dir, scenario_output, dirs_exist_ok=True)
        else:
            scenario_output.mkdir(parents=True, exist_ok=True)
        if isinstance(artifact_root, Path):
            for filename in ("sensitivity_run_manifest.json", "scenario_execution.json"):
                source = artifact_root / filename
                if source.exists():
                    shutil.copy2(source, scenario_output / filename)
        failure = details.get("failure")
        if isinstance(failure, dict):
            _write_json(scenario_output / "scenario_failure.json", failure)
        elif status == "NOT_RUN":
            _write_json(
                scenario_output / "scenario_execution.json",
                {
                    "scenario_id": scenario_id,
                    "status": "NOT_RUN",
                    "reason": "No scenario artifact was uploaded.",
                },
            )

        if status == "FAILED":
            reasons.extend(source_manifest.get("errors") or [])
            if failure and failure.get("error"):
                reasons.append(str(failure["error"]))
            if not reasons:
                reasons.append("Scenario execution recorded a failure.")
        elif status == "PARTIAL":
            reasons.extend(source_manifest.get("errors") or [])
            if not reasons:
                reasons.append("Scenario started but did not produce validated complete evidence.")
        elif status == "NOT_RUN":
            reasons.extend(source_manifest.get("errors") or [])
        elif status == "COMPLETE":
            validation_errors, frames = _validate_complete_scenario(
                scenario_id,
                source_manifest,
                scenario_output,
                run_manifest,
                execution,
                expected_commit=args.analysis_code_commit,
                seed=args.seed,
                holdout_weeks=args.holdout_weeks,
            )
            if validation_errors:
                status = "PARTIAL"
                reasons.extend(validation_errors)
            else:
                roi_frames.append(frames["roi"])
                predictive_frames.append(frames["predictive"])
                allocation_frames.append(frames["allocation"])
                if source_manifest.get("decision_evidence_eligible") is True:
                    eligible_ids.add(scenario_id)

        report_manifest = dict(source_manifest)
        report_manifest["status"] = {
            "COMPLETE": "complete",
            "PARTIAL": "partial",
            "FAILED": "failed",
            "NOT_RUN": "not_run",
        }[status]
        if not isinstance(report_manifest.get("health"), dict):
            report_manifest["health"] = {"overall_status": "not_run"}
        if not isinstance(report_manifest.get("convergence"), dict):
            report_manifest["convergence"] = {"status": "not_assessed", "max_rhat": None}
        if not isinstance(report_manifest.get("prior"), dict):
            spec = next(item for item in build_sensitivity_matrix() if item.scenario_id == scenario_id)
            report_manifest["prior"] = asdict(spec.prior)
        if not report_manifest.get("errors"):
            report_manifest["errors"] = reasons
        report_manifest["aggregation_status"] = status
        execution_provenance = execution.get("panel_provenance") if isinstance(execution, dict) else None
        if not isinstance(report_manifest.get("panel_provenance"), dict) and isinstance(execution_provenance, dict):
            report_manifest["panel_provenance"] = execution_provenance
        if report_manifest.get("panel_sha256") is None and isinstance(execution, dict):
            report_manifest["panel_sha256"] = execution.get("panel_sha256")
        if status != "COMPLETE":
            report_manifest["decision_evidence_eligible"] = False
        scenario_manifest_path = scenario_output / "scenario_manifest.json"
        if scenario_manifest_path.exists():
            shutil.copy2(
                scenario_manifest_path,
                scenario_output / "scenario_model_manifest.json",
            )
        _write_json(scenario_manifest_path, report_manifest)
        _write_json(
            scenario_output / "scenario_validation.json",
            {"scenario_id": scenario_id, "status": status, "reasons": reasons},
        )
        scenario_results.append(
            {
                "manifest": report_manifest,
                "roi_metrics": pd.DataFrame(),
                "predictive": pd.DataFrame(),
                "allocation": pd.DataFrame(),
            }
        )

        convergence = source_manifest.get("convergence")
        health = source_manifest.get("health")
        status_record = {
            "scenario_id": scenario_id,
            "status": status,
            "run_id": (execution or {}).get("run_id"),
            "run_attempt": (execution or {}).get("run_attempt"),
            "commit": (execution or {}).get("commit"),
            "seed": (execution or {}).get("seed", source_manifest.get("seed")),
            "profile": (execution or {}).get("profile", source_manifest.get("profile", source_manifest.get("sampling_profile"))),
            "panel_sha256": (execution or {}).get("panel_sha256", source_manifest.get("panel_sha256")),
            "health_status": health.get("overall_status") if isinstance(health, dict) else None,
            "max_rhat": convergence.get("max_rhat") if isinstance(convergence, dict) else None,
            "bulk_ess_min": convergence.get("bulk_ess_min") if isinstance(convergence, dict) else None,
            "bulk_ess_status": convergence.get("bulk_ess_status") if isinstance(convergence, dict) else None,
            "divergences": convergence.get("divergences") if isinstance(convergence, dict) else None,
            "decision_evidence_eligible": bool(source_manifest.get("decision_evidence_eligible", False)),
            "started_at": (execution or {}).get("started_at"),
            "updated_at": (execution or {}).get("updated_at"),
            "step_outcome": (execution or {}).get("step_outcome"),
            "exit_code": (execution or {}).get("exit_code"),
            "interruption_note": (execution or {}).get("interruption_note"),
            "sampling_settings": (execution or {}).get("sampling_profile", source_manifest.get("sampling_settings")),
            "sampling_execution": (execution or {}).get("sampling_execution", source_manifest.get("sampling_execution")),
            "spend_constraint_relative": (
                run_manifest.get("spend_constraint_relative") if isinstance(run_manifest, dict) else None
            ),
            "reason": "; ".join(reasons) if reasons else None,
        }
        status_records.append(status_record)
        if status != "COMPLETE":
            failure_register.append(status_record)

    counts = {status: sum(item["status"] == status for item in status_records) for status in PUBLIC_STATUSES}
    hashes = {
        item.get("panel_provenance", {}).get("canonical_panel_sha256")
        for item in run_manifests
        if isinstance(item.get("panel_provenance"), dict)
        and item["panel_provenance"].get("canonical_panel_sha256")
    }
    commits = {item.get("analysis_code_commit") for item in run_manifests if item.get("analysis_code_commit")}
    control_sets = {
        (
            item.get("profile"),
            item.get("seed"),
            item.get("holdout_weeks"),
            item.get("training_end"),
            item.get("holdout_start"),
            item.get("holdout_end"),
            item.get("spend_constraint_relative"),
            json.dumps(item.get("sampling_settings"), sort_keys=True),
            json.dumps(item.get("sampling_execution"), sort_keys=True),
        )
        for item in run_manifests
    }
    started_hashes = {
        item.get("panel_provenance", {}).get("canonical_panel_sha256")
        for item in scenario_executions
        if isinstance(item.get("panel_provenance"), dict)
        and item["panel_provenance"].get("canonical_panel_sha256")
    }
    started_commits = {item.get("commit") for item in scenario_executions if item.get("commit")}
    started_controls = {
        (
            item.get("profile"),
            item.get("seed"),
            item.get("holdout_weeks"),
            json.dumps(item.get("sampling_profile"), sort_keys=True),
            json.dumps(item.get("sampling_execution"), sort_keys=True),
        )
        for item in scenario_executions
    }
    known_mismatch = (
        len(hashes | started_hashes) > 1
        or len(commits | started_commits) > 1
        or len(control_sets) > 1
        or len(started_controls) > 1
    )
    if known_mismatch:
        cross_sensitivity_status = "blocked_mismatch"
        cross_sensitivity_message = "Scenario runs differ in panel hash, analysis commit or standard execution controls."
    elif counts["COMPLETE"] != len(scenario_ids) or len(run_manifests) != len(scenario_ids):
        cross_sensitivity_status = "incomplete"
        cross_sensitivity_message = "The full seven-scenario standard evidence set is not complete and provenance-verified."
    else:
        cross_sensitivity_status = "matched"
        cross_sensitivity_message = "All seven scenarios share the canonical panel, source, code commit, standard sampling, seed and holdout."

    all_eligible = (
        counts["COMPLETE"] == len(scenario_ids)
        and len(eligible_ids) == len(scenario_ids)
        and cross_sensitivity_status == "matched"
    )
    roi = _concat_frames(roi_frames)
    predictive = _concat_frames(predictive_frames)
    allocations = _concat_frames(allocation_frames)
    roi.to_csv(output / "sensitivity_roi_mroi.csv", index=False)
    predictive.to_csv(output / "sensitivity_predictive_accuracy.csv", index=False)
    predictive.to_csv(output / "sensitivity_predictive_comparison.csv", index=False)
    allocations.to_csv(output / "sensitivity_allocations.csv", index=False)
    if all_eligible:
        stability = _stability_table(roi, allocations)
    else:
        stability = pd.DataFrame()
    stability.to_csv(output / "sensitivity_ranking_stability.csv", index=False)

    base = next(
        (item for item in run_manifests if isinstance(item.get("panel_provenance"), dict)),
        {},
    )
    if not base:
        started = next(
            (
                item for item in scenario_executions
                if isinstance(item.get("panel_provenance"), dict)
            ),
            None,
        )
        if started is not None:
            provenance_from_start = started["panel_provenance"]
            panel_end = pd.to_datetime(provenance_from_start["panel_end"])
            holdout_start = panel_end - pd.Timedelta(weeks=args.holdout_weeks - 1)
            training_end = holdout_start - pd.Timedelta(weeks=1)
            base = {
                "profile": started.get("profile", "standard"),
                "seed": started.get("seed", args.seed),
                "holdout_weeks": started.get("holdout_weeks", args.holdout_weeks),
                "training_end": training_end.date().isoformat(),
                "holdout_start": holdout_start.date().isoformat(),
                "holdout_end": panel_end.date().isoformat(),
                "panel_provenance": provenance_from_start,
                "panel_sha256": started.get("panel_sha256"),
                "source_commit": provenance_from_start.get("source_commit"),
                "source_git_blob_sha1": provenance_from_start.get("source_git_blob_sha1"),
                "row_count": provenance_from_start.get("row_count"),
                "geography_count": provenance_from_start.get("geography_count"),
                "geography_ids": provenance_from_start.get("geography_ids"),
                "week_count": provenance_from_start.get("week_count"),
                "panel_start": provenance_from_start.get("panel_start"),
                "panel_end": provenance_from_start.get("panel_end"),
                "analysis_code_commit": started.get("commit"),
                "workflow_run_id": started.get("run_id"),
            }
    provenance = base.get("panel_provenance") if isinstance(base.get("panel_provenance"), dict) else None
    primary_comparison = base.get("primary_model_comparison")
    if not isinstance(primary_comparison, dict):
        if provenance:
            primary_comparison = build_primary_model_comparison(
                provenance,
                holdout_weeks=int(base.get("holdout_weeks", args.holdout_weeks)),
                training_end=base.get("training_end"),
                holdout_start=base.get("holdout_start"),
                holdout_end=base.get("holdout_end"),
                seed=int(base.get("seed", args.seed)),
                profile_name="standard",
            )
        else:
            primary_comparison = {
                "status": "not_available",
                "message": "No scenario run manifest with panel provenance was available.",
                "checks": [],
                "mismatches": [],
            }
    base = dict(base)
    base["primary_model_comparison"] = primary_comparison

    manifest = {
        **base,
        "framework": "Google Meridian",
        "meridian_version": "google-meridian[schema]==2.2.2",
        "design": "one_factor_at_a_time",
        "profile": "standard",
        "decision_grade_sampling_profile": PROFILES["standard"].decision_grade,
        "sampling_settings": EXPECTED_SAMPLING,
        "analysis_code_commit": args.analysis_code_commit,
        "workflow_run_id": os.environ.get("GITHUB_RUN_ID"),
        "selected_scenarios": scenario_ids,
        "scenario_count": len(scenario_ids),
        "completed_scenarios": counts["COMPLETE"],
        "partial_scenarios": counts["PARTIAL"],
        "failed_scenarios": [
            {"scenario_id": item["scenario_id"], "error": item["reason"] or "Scenario failed."}
            for item in status_records if item["status"] == "FAILED"
        ],
        "not_run_scenarios": [item["scenario_id"] for item in status_records if item["status"] == "NOT_RUN"],
        "decision_evidence_eligible_scenarios": len(eligible_ids),
        "scenario_statuses": status_records,
        "canonical_panel_sha256": (provenance or {}).get("canonical_panel_sha256"),
        "panel_sha256": (provenance or {}).get("canonical_panel_sha256"),
        "geographies": (provenance or {}).get("geography_count"),
        "panel_start": (provenance or {}).get("panel_start"),
        "panel_end": (provenance or {}).get("panel_end"),
        "rows": (provenance or {}).get("row_count"),
        "geography_ids": (provenance or {}).get("geography_ids"),
        "holdout_weeks": args.holdout_weeks,
        "training_end": base.get("training_end"),
        "holdout_start": base.get("holdout_start"),
        "holdout_end": base.get("holdout_end"),
        "panel_provenance": provenance,
        "sensitivity_cross_run_lineage": {
            "status": cross_sensitivity_status,
            "message": cross_sensitivity_message,
            "canonical_panel_hashes": sorted(hashes),
            "analysis_code_commits": sorted(commits),
            "scenario_run_manifests_found": len(run_manifests),
        },
        "seed": args.seed,
    }

    falsification_output = output / "falsification"
    if args.falsification_input.exists():
        shutil.copytree(args.falsification_input, falsification_output, dirs_exist_ok=True)
    falsification_paths = sorted(
        path
        for path in falsification_output.rglob("falsification_results.json")
        if path.is_file()
    )
    if len(falsification_paths) > 1:
        raise ValueError(
            "Expected at most one falsification_results.json in the supplied evidence tree; "
            f"found {len(falsification_paths)}."
        )
    falsification = _read_json(falsification_paths[0]) if falsification_paths else None
    if falsification is None:
        cross_lineage = {
            "status": "not_available",
            "message": "Falsification results artifact is missing or malformed.",
            "mismatches": [],
        }
        diagnostic_status = "not_available"
    else:
        falsification_provenance = falsification.get("panel_provenance")
        if not isinstance(falsification_provenance, dict):
            falsification_provenance = {}
        if not provenance or cross_sensitivity_status != "matched":
            cross_lineage = {
                "status": "blocked_incomplete",
                "message": "The standard sensitivity matrix is incomplete; no cross-workstream comparison is claimed.",
                "mismatches": [],
            }
        else:
            fields = (
                "source_commit", "source_git_blob_sha1", "row_count", "geography_count",
                "geography_ids", "week_count", "panel_start", "panel_end",
                "canonical_panel_sha256",
            )
            mismatches = [
                field for field in fields
                if provenance.get(field) != falsification_provenance.get(field)
            ]
            falsification_panel = falsification.get("panel")
            if not isinstance(falsification_panel, dict):
                falsification_panel = {}
            for field, left, right in (
                ("holdout_weeks", manifest.get("holdout_weeks"), falsification_panel.get("holdout_weeks")),
                ("training_end", manifest.get("training_end"), falsification_panel.get("training_end")),
                ("holdout_start", manifest.get("holdout_start"), falsification_panel.get("holdout_start")),
                ("holdout_end", manifest.get("holdout_end"), falsification_panel.get("holdout_end")),
                ("seed", manifest.get("seed"), falsification.get("random_seed")),
            ):
                if left != right:
                    mismatches.append(field)
            cross_lineage = {
                "status": "blocked_mismatch" if mismatches else "matched",
                "message": (
                    "Sensitivity and falsification outputs share identical pinned panel provenance and execution controls."
                    if not mismatches
                    else "Sensitivity and falsification outputs do not share identical pinned panel provenance or execution controls."
                ),
                "mismatches": mismatches,
                "sensitivity_panel_sha256": provenance.get("canonical_panel_sha256"),
                "falsification_panel_sha256": falsification_provenance.get("canonical_panel_sha256"),
            }
        diagnostic_status = falsification.get("diagnostic_status") or falsification.get("overall_status") or "not_available"

    _write_json(
        output / "falsification_lineage_assessment.json",
        {
            "observed_diagnostic_status": diagnostic_status,
            "raw_overall_status": falsification.get("overall_status") if falsification else None,
            "cross_workstream_lineage": cross_lineage,
            "raw_falsification_file_preserved": bool(falsification),
            "interpretation": (
                "A significant future-media lead relationship is compatible with reverse targeting, "
                "anticipatory demand or omitted temporal confounding. It does not independently prove "
                "or disprove causal validity. The diagnostic result and alpha are preserved unchanged."
            ),
        },
    )

    manifest["cross_workstream_lineage"] = cross_lineage
    manifest["primary_model_comparison"] = primary_comparison
    manifest["evidence_integration_status"] = (
        "ready_for_review"
        if cross_lineage.get("status") == "matched" and cross_sensitivity_status == "matched"
        else "blocked_incomplete_or_mismatched"
    )
    _write_json(output / "sensitivity_run_manifest.json", manifest)
    _write_analysis_report(output, manifest, scenario_results, stability)
    _append_report(
        output / "sensitivity_report.md",
        "\n## Not-run scenarios\n\n"
        + (
            "\n".join(f"- {item['scenario_id']}: {item['reason']}" for item in status_records if item["status"] == "NOT_RUN")
            if counts["NOT_RUN"] else "- None."
        )
        + "\n",
    )
    _write_json(output / "scenario_statuses.json", status_records)
    _write_json(output / "scenario_failure_register.json", failure_register)
    _write_json(output / "scenario_execution_log.json", status_records)

    report_lines = [
        "# sensitivity workstream robustness, sensitivity and falsification evidence",
        "",
        f"- Analysis code commit: {args.analysis_code_commit}",
        f"- Workflow run ID: {os.environ.get('GITHUB_RUN_ID', 'local / unavailable')}",
        f"- Standard scenarios COMPLETE / PARTIAL / FAILED / NOT_RUN: {counts['COMPLETE']} / {counts['PARTIAL']} / {counts['FAILED']} / {counts['NOT_RUN']}",
        f"- Sensitivity provenance: {cross_sensitivity_status}: {cross_sensitivity_message}",
        f"- Cross-workstream lineage: {cross_lineage.get('status')}",
        f"- Model-health and convergence-eligible scenarios: {len(eligible_ids)} of 7; stability gate: {'OPEN' if all_eligible else 'WITHHELD'}",
        f"- Pinned panel SHA-256: {(provenance or {}).get('canonical_panel_sha256', 'not available')}",
        f"- Panel: {(provenance or {}).get('row_count', 'not available')} rows; {(provenance or {}).get('geography_count', 'not available')} geographies; {(provenance or {}).get('week_count', 'not available')} weeks",
        f"- Holdout: {manifest.get('training_end')} training end; {manifest.get('holdout_start')} to {manifest.get('holdout_end')}",
        "",
        "## Scenario execution register",
        "",
        "| Scenario | Status | Run ID | Commit | Health | Max R-hat | Min bulk ESS | Divergences | Eligible | Reason |",
        "|---|---|---|---|---|---:|---:|---:|---|---|",
    ]
    for item in status_records:
        report_lines.append(
            "| {scenario_id} | {status} | {run_id} | {commit} | {health_status} | {max_rhat} | "
            "{bulk_ess_min} | {divergences} | {decision_evidence_eligible} | {reason} |".format(
                **{key: str(value if value is not None else "N/A").replace("|", "/") for key, value in item.items()}
            )
        )
    report_lines.extend(
        [
            "",
            "## Falsification evidence",
            "",
            f"- Observed diagnostic status: {diagnostic_status}",
            f"- Raw overall status: {falsification.get('overall_status') if falsification else 'not available'}",
            "- The original falsification_results.json and falsification_report.md are copied without editing their p-values, alpha or warning status.",
            "- A significant future-media lead relationship can indicate reverse targeting, anticipatory demand or omitted temporal confounding. It does not independently prove or disprove causal validity.",
            "",
            "## Interpretation limits",
            "",
            "- Standard model artifacts are aggregated only after schema and provenance checks.",
            "- ROI/mROI, allocation and predictive CSVs contain only validated COMPLETE scenarios.",
            "- Channel stability classifications are withheld unless all seven standard scenarios are COMPLETE, compatible and decision-evidence eligible.",
            "- Missing or interrupted scenarios are not zero ROI, convergence failures or completed fits.",
            "- See scenario_failure_register.json, scenario_execution_log.json and falsification_lineage_assessment.json for the machine-readable register.",
            "",
        ]
    )
    (output / "sensitivity_evidence_report.md").write_text("\n".join(report_lines), encoding="utf-8")

    return 0 if counts["COMPLETE"] == len(scenario_ids) and cross_sensitivity_status == "matched" else 1


if __name__ == "__main__":
    raise SystemExit(main())
