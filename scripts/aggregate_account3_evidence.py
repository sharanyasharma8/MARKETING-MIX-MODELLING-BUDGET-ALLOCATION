"""Aggregate seven standard-profile scenario artifacts and falsification output."""

from __future__ import annotations

import argparse
import json
import os
import shutil
from dataclasses import asdict
from pathlib import Path
from typing import Any

import pandas as pd

from mmm_decision_lab.config import DEFAULT_HOLDOUT_WEEKS, PROFILES
from mmm_decision_lab.provenance import build_primary_model_comparison
from mmm_decision_lab.sensitivity import (
    _stability_table,
    _write_analysis_report,
    build_sensitivity_matrix,
)


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")


def _scenario_artifact(root: Path, scenario_id: str) -> tuple[dict[str, Any], Path | None, dict[str, Any]]:
    scenario_manifest_paths = list(root.rglob("scenario_manifest.json"))
    for manifest_path in scenario_manifest_paths:
        manifest = _read_json(manifest_path)
        if manifest.get("scenario_id") == scenario_id:
            return manifest, manifest_path.parent, {}
    failure_paths = list(root.rglob("scenario_failure.json"))
    for failure_path in failure_paths:
        failure = _read_json(failure_path)
        if failure.get("scenario_id") == scenario_id:
            scenario = next(item for item in build_sensitivity_matrix() if item.scenario_id == scenario_id)
            manifest = {
                **asdict(scenario),
                "status": "failed",
                "health": {"overall_status": "not_run"},
                "convergence": {"status": "not_assessed", "max_rhat": None},
                "decision_evidence_eligible": False,
                "errors": [f"{failure.get('error_type')}: {failure.get('error')}"],
                "sampling_profile": "standard",
                "decision_grade_sampling_profile": True,
                "seed": failure.get("seed", 2026),
                "holdout_weeks": failure.get("holdout_weeks", DEFAULT_HOLDOUT_WEEKS),
            }
            return manifest, None, failure
    scenario = next(item for item in build_sensitivity_matrix() if item.scenario_id == scenario_id)
    return (
        {
            **asdict(scenario),
            "status": "failed",
            "health": {"overall_status": "not_run"},
            "convergence": {"status": "not_assessed", "max_rhat": None},
            "decision_evidence_eligible": False,
            "errors": ["No scenario manifest or failure artifact was uploaded."],
            "sampling_profile": "standard",
            "decision_grade_sampling_profile": True,
            "seed": 2026,
            "holdout_weeks": DEFAULT_HOLDOUT_WEEKS,
        },
        None,
        {"scenario_id": scenario_id, "status": "failed", "error": "Missing scenario artifact."},
    )


def _concat_csv(scenario_dirs: list[Path], filename: str) -> pd.DataFrame:
    frames = []
    for scenario_dir in scenario_dirs:
        path = scenario_dir / filename
        if path.exists() and path.stat().st_size:
            frames.append(pd.read_csv(path))
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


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
    scenario_results = []
    scenario_dirs = []
    failures = []
    run_manifests = []
    scenario_ids = [scenario.scenario_id for scenario in build_sensitivity_matrix()]

    for scenario_id in scenario_ids:
        source_manifest, source_scenario_dir, failure = _scenario_artifact(
            args.sensitivity_input, scenario_id
        )
        run_manifest_paths = list(args.sensitivity_input.rglob("sensitivity_run_manifest.json"))
        matching_run_manifest = None
        for run_manifest_path in run_manifest_paths:
            manifest = _read_json(run_manifest_path)
            if scenario_id in manifest.get("selected_scenarios", []):
                matching_run_manifest = manifest
                run_manifests.append(manifest)
                break
        if source_manifest.get("status") == "failed":
            failures.append({"scenario_id": scenario_id, "error": failure.get("error", "Scenario failed.")})

        scenario_output = output / "scenarios" / scenario_id
        if source_scenario_dir is not None:
            shutil.copytree(source_scenario_dir, scenario_output, dirs_exist_ok=True)
            scenario_dirs.append(scenario_output)
        else:
            scenario_output.mkdir(parents=True, exist_ok=True)
            _write_json(scenario_output / "scenario_failure.json", failure)

        scenario_results.append(
            {
                "manifest": source_manifest,
                "roi_metrics": pd.DataFrame(),
                "predictive": pd.DataFrame(),
                "allocation": pd.DataFrame(),
            }
        )
        if matching_run_manifest is None and source_manifest["status"] != "failed":
            failures.append({"scenario_id": scenario_id, "error": "Scenario run manifest is missing."})

    # Preserve a representative full matrix document from any scenario run.
    matrix_json = next(args.sensitivity_input.rglob("sensitivity_matrix.json"), None)
    matrix_csv = next(args.sensitivity_input.rglob("sensitivity_matrix.csv"), None)
    if matrix_json is not None:
        shutil.copy2(matrix_json, output / "sensitivity_matrix.json")
    if matrix_csv is not None:
        shutil.copy2(matrix_csv, output / "sensitivity_matrix.csv")

    roi = _concat_csv(scenario_dirs, "channel_roi_mroi.csv")
    predictive = _concat_csv(scenario_dirs, "predictive_accuracy.csv")
    allocations = _concat_csv(scenario_dirs, "optimized_budget_by_channel.csv")
    roi.to_csv(output / "sensitivity_roi_mroi.csv", index=False)
    predictive.to_csv(output / "sensitivity_predictive_accuracy.csv", index=False)
    allocations.to_csv(output / "sensitivity_allocations.csv", index=False)

    eligible_ids = {
        item["manifest"]["scenario_id"]
        for item in scenario_results
        if item["manifest"].get("decision_evidence_eligible", False)
    }
    eligible_roi = roi.loc[roi["scenario_id"].isin(eligible_ids)].copy() if not roi.empty else roi
    eligible_allocations = (
        allocations.loc[allocations["scenario_id"].isin(eligible_ids)].copy()
        if not allocations.empty
        else allocations
    )
    stability = _stability_table(eligible_roi, eligible_allocations)
    stability.to_csv(output / "sensitivity_ranking_stability.csv", index=False)

    base = run_manifests[0] if run_manifests else {}
    provenance = base.get("panel_provenance")
    if provenance:
        base = dict(base)
        base["primary_model_comparison"] = build_primary_model_comparison(
            provenance,
            holdout_weeks=int(base.get("holdout_weeks", args.holdout_weeks)),
            training_end=base.get("training_end"),
            holdout_start=base.get("holdout_start"),
            holdout_end=base.get("holdout_end"),
            seed=int(base.get("seed", args.seed)),
            profile_name="standard",
        )
    hashes = {
        item.get("panel_provenance", {}).get("canonical_panel_sha256")
        for item in run_manifests
        if item.get("panel_provenance")
    }
    hash_missing = any(
        not item.get("panel_provenance", {}).get("canonical_panel_sha256")
        for item in run_manifests
    )
    paired_settings = {
        (
            item.get("profile"),
            item.get("seed"),
            item.get("holdout_weeks"),
            item.get("training_end"),
            item.get("holdout_start"),
            item.get("holdout_end"),
        )
        for item in run_manifests
    }
    settings_match = (
        len(paired_settings) == 1
        and all(item.get("profile") == "standard" for item in run_manifests)
        and all(item.get("seed") == args.seed for item in run_manifests)
        and all(item.get("holdout_weeks") == args.holdout_weeks for item in run_manifests)
    )
    cross_sensitivity_status = (
        "matched"
        if len(hashes) == 1
        and not hash_missing
        and len(run_manifests) == len(scenario_ids)
        and settings_match
        else "blocked_mismatch"
    )
    if len(hashes) > 1:
        cross_sensitivity_message = "Scenario artifacts do not share one canonical panel fingerprint."
    elif len(run_manifests) != len(scenario_ids):
        cross_sensitivity_message = "One or more scenario runs did not produce a run manifest."
    elif hash_missing:
        cross_sensitivity_message = "One or more scenario manifests omit the canonical panel fingerprint."
    elif not settings_match:
        cross_sensitivity_message = "Scenario profile, seed or holdout metadata do not match the requested standard run."
    else:
        cross_sensitivity_message = "All seven scenarios used the same canonical panel fingerprint, standard profile, seed and holdout."

    status_counts = {
        status: sum(item["manifest"].get("status") == status for item in scenario_results)
        for status in ("complete", "partial", "failed")
    }
    failed_ids = {
        item["manifest"]["scenario_id"]
        for item in scenario_results
        if item["manifest"].get("status") == "failed"
    }
    for failure in failures:
        if failure["scenario_id"] not in failed_ids:
            failed_ids.add(failure["scenario_id"])
    failed_scenarios = [
        failure for failure in failures if failure["scenario_id"] in failed_ids
    ]
    manifest = {
        **base,
        "framework": "Google Meridian",
        "meridian_version": "google-meridian[schema]==2.2.2",
        "design": "one_factor_at_a_time",
        "profile": "standard",
        "decision_grade_sampling_profile": PROFILES["standard"].decision_grade,
        "analysis_code_commit": args.analysis_code_commit,
        "analysis_workflow": "account3-evidence",
        "selected_scenarios": scenario_ids,
        "scenario_count": len(scenario_ids),
        "completed_scenarios": status_counts["complete"],
        "partial_scenarios": status_counts["partial"],
        "failed_scenarios": failed_scenarios,
        "decision_evidence_eligible_scenarios": len(eligible_ids),
        "scenario_statuses": [
            {
                "scenario_id": item["manifest"]["scenario_id"],
                "status": item["manifest"].get("status"),
                "health": item["manifest"].get("health", {}).get("overall_status"),
                "max_rhat": item["manifest"].get("convergence", {}).get("max_rhat"),
                "divergences": item["manifest"].get("convergence", {}).get("divergences"),
                "decision_evidence_eligible": item["manifest"].get("decision_evidence_eligible", False),
                "errors": item["manifest"].get("errors", []),
            }
            for item in scenario_results
        ],
        "canonical_panel_sha256": (provenance or {}).get("canonical_panel_sha256"),
        "panel_sha256": (provenance or {}).get("canonical_panel_sha256"),
        "geographies": (provenance or {}).get("geography_count"),
        "panel_start": (provenance or {}).get("panel_start"),
        "panel_end": (provenance or {}).get("panel_end"),
        "holdout_weeks": args.holdout_weeks,
        "training_end": base.get("training_end"),
        "holdout_start": base.get("holdout_start"),
        "holdout_end": base.get("holdout_end"),
        "panel_provenance": provenance,
        "sensitivity_cross_run_lineage": {
            "status": cross_sensitivity_status,
            "message": cross_sensitivity_message,
            "canonical_panel_hashes": sorted(value for value in hashes if value),
            "scenario_manifests_found": len(run_manifests),
        },
        "seed": args.seed,
    }

    falsification_output = output / "falsification"
    if args.falsification_input.exists():
        shutil.copytree(args.falsification_input, falsification_output, dirs_exist_ok=True)
    falsification_json = falsification_output / "falsification_results.json"
    falsification = _read_json(falsification_json) if falsification_json.exists() else None
    if falsification is None:
        cross_lineage = {
            "status": "blocked_mismatch",
            "message": "Falsification evidence artifact is missing.",
        }
    else:
        falsification_provenance = falsification.get("panel_provenance") or {}
        if falsification_provenance:
            falsification["primary_model_comparison"] = build_primary_model_comparison(
                falsification_provenance,
                holdout_weeks=int(falsification.get("panel", {}).get("holdout_weeks", args.holdout_weeks)),
                training_end=falsification.get("panel", {}).get("training_end"),
                holdout_start=falsification.get("panel", {}).get("holdout_start"),
                holdout_end=falsification.get("panel", {}).get("holdout_end"),
                seed=int(falsification.get("random_seed", args.seed)),
                profile_name=None,
            )
            falsification["lineage_status"] = falsification["primary_model_comparison"]["status"]
        sensitivity_hash = manifest.get("canonical_panel_sha256")
        falsification_hash = falsification_provenance.get("canonical_panel_sha256")
        fields = [
            "source_commit", "source_git_blob_sha1", "row_count", "geography_count",
            "geography_ids", "week_count", "panel_start", "panel_end",
        ]
        mismatches = [
            field for field in fields
            if (provenance or {}).get(field) != falsification_provenance.get(field)
        ]
        falsification_panel = falsification.get("panel", {})
        run_fields = {
            "holdout_weeks": (manifest.get("holdout_weeks"), falsification_panel.get("holdout_weeks")),
            "training_end": (manifest.get("training_end"), falsification_panel.get("training_end")),
            "holdout_start": (manifest.get("holdout_start"), falsification_panel.get("holdout_start")),
            "holdout_end": (manifest.get("holdout_end"), falsification_panel.get("holdout_end")),
            "seed": (manifest.get("seed"), falsification.get("random_seed")),
        }
        mismatches.extend(
            name for name, (left, right) in run_fields.items() if left != right
        )
        if (
            mismatches
            or not sensitivity_hash
            or sensitivity_hash != falsification_hash
            or not manifest.get("sensitivity_cross_run_lineage", {}).get("status") == "matched"
        ):
            cross_lineage = {
                "status": "blocked_mismatch",
                "message": "Sensitivity and falsification outputs do not share identical pinned panel provenance.",
                "mismatches": mismatches,
                "sensitivity_panel_sha256": sensitivity_hash,
                "falsification_panel_sha256": falsification_hash,
            }
        else:
            cross_lineage = {
                "status": "matched",
                "message": "Sensitivity and falsification outputs share the same canonical panel SHA-256 and panel metadata.",
                "mismatches": [],
                "canonical_panel_sha256": sensitivity_hash,
            }
        falsification["analysis_code_commit"] = args.analysis_code_commit
        falsification["cross_workstream_lineage"] = cross_lineage
        if (
            cross_lineage["status"] == "blocked_mismatch"
            or falsification.get("lineage_status") == "blocked_mismatch"
        ):
            falsification["overall_status"] = "blocked_lineage_mismatch"
        else:
            falsification["overall_status"] = falsification.get(
                "diagnostic_status", falsification.get("overall_status")
            )
        _write_json(falsification_json, falsification)

    manifest["cross_workstream_lineage"] = cross_lineage
    manifest["primary_model_comparison"] = base.get("primary_model_comparison")
    primary_status = (manifest.get("primary_model_comparison") or {}).get("status")
    if cross_lineage["status"] == "blocked_mismatch" or primary_status == "blocked_mismatch":
        manifest["evidence_integration_status"] = "blocked_lineage_mismatch"
    elif primary_status == "warning_primary_hash_unavailable":
        manifest["evidence_integration_status"] = "warning_primary_hash_unavailable"
    else:
        manifest["evidence_integration_status"] = "ready_for_review"

    _write_json(output / "sensitivity_run_manifest.json", manifest)
    _write_analysis_report(output, manifest, scenario_results, stability)

    report = [
        "# Account 3 robustness, sensitivity and falsification evidence",
        "",
        f"- Analysis code commit: `{args.analysis_code_commit}`",
        "- Pinned data source: Google Meridian simulated panel",
        f"- Canonical panel SHA-256: `{manifest.get('canonical_panel_sha256')}`",
        f"- Source commit: `{(provenance or {}).get('source_commit')}`",
        f"- Source Git blob SHA-1: `{(provenance or {}).get('source_git_blob_sha1')}`",
        f"- Cross-workstream lineage: **{cross_lineage['status']}** — {cross_lineage['message']}",
        f"- Primary reference comparison: **{(manifest.get('primary_model_comparison') or {}).get('status', 'not available')}**",
        f"- Sensitivity scenarios: **{status_counts['complete']} complete, {status_counts['partial']} partial, {status_counts['failed']} failed**",
        f"- Decision-evidence-eligible scenarios: **{len(eligible_ids)} of 7**",
        "",
        "## Sensitivity summary",
        "",
        "See `sensitivity_report.md`, `sensitivity_run_manifest.json` and per-scenario outputs under `scenarios/`.",
        "",
        "## Falsification summary",
        "",
    ]
    if falsification is None:
        report.append("Falsification output is missing; integration is blocked.")
    else:
        report.extend([
            f"- Overall status: **{falsification.get('overall_status')}**",
            f"- Future-media lead test: **{falsification.get('future_media_lead_test', {}).get('status')}**",
            f"- Circular-shift placebo: **{falsification.get('temporal_circular_shift_placebo', {}).get('status')}**",
            f"- Placebo reps / seed / carryover: **{falsification.get('placebo_replication_count_requested')} / {falsification.get('random_seed')} / {falsification.get('carryover_horizon_weeks')} weeks**",
            "",
            "See `falsification_report.md` and the lead/placebo CSV files.",
        ])
    report.extend([
        "",
        "## Interpretation",
        "",
        "This diagnostic suite does not establish causal validity. Holdout metrics are context, not a model-selection objective. Model health, convergence, prior-to-posterior learning, uncertainty and allocation stability must be considered together.",
        "",
    ])
    (output / "account3_evidence_report.md").write_text("\n".join(report), encoding="utf-8")
    primary_status = (manifest.get("primary_model_comparison") or {}).get("status")
    sensitivity_status = manifest.get("sensitivity_cross_run_lineage", {}).get("status")
    return (
        0
        if cross_lineage["status"] == "matched"
        and sensitivity_status == "matched"
        and primary_status != "blocked_mismatch"
        and status_counts["failed"] == 0
        and status_counts["partial"] == 0
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
