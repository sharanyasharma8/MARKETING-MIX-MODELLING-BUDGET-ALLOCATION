"""Summarize predeclared time-effect AKS candidate runs without choosing on holdout fit."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _candidate_summary(candidate_dir: Path) -> dict[str, Any]:
    manifest = _read_json(candidate_dir / "run_manifest.json")
    failure = _read_json(candidate_dir / "sampling_failure.json")
    aks_failure = _read_json(candidate_dir / "aks_selection_failure.json")
    if manifest is None:
        if aks_failure is not None:
            fit_status = "AKS_SELECTION_FAILED"
            failure_detail = aks_failure
        elif failure is not None:
            fit_status = "SAMPLING_FAILED"
            failure_detail = failure
        else:
            fit_status = "NOT_COMPLETED"
            failure_detail = None
        return {
            "candidate": candidate_dir.name,
            "fit_status": fit_status,
            "failure": failure_detail,
            "convergence_status": "NOT_ASSESSED",
            "max_r_hat": None,
            "rhat_parameters_over_1_01": None,
            "rhat_parameters_unassessed": None,
            "divergence_count": None,
            "selected_knot_count": None,
            "selected_knots": None,
            "model_health_status": None,
            "holdout_start": None,
            "holdout_end": None,
            "decision_use_approved": False,
        }

    meridian = manifest.get("meridian") or {}
    diagnostics = meridian.get("posterior_diagnostics") or {}
    time_effects = meridian.get("time_effects") or {}
    convergence = diagnostics.get("convergence_gate") or {}
    return {
        "candidate": candidate_dir.name,
        "fit_status": "COMPLETED" if meridian else "BASELINE_ONLY",
        "convergence_status": convergence.get("status", "NOT_ASSESSED"),
        "max_r_hat": diagnostics.get("max_r_hat"),
        "rhat_parameters_over_1_01": diagnostics.get("parameters_r_hat_over_1_01"),
        "rhat_parameters_unassessed": diagnostics.get("rhat_parameters_unassessed"),
        "divergence_count": diagnostics.get("divergence_count"),
        "selected_knot_count": time_effects.get("selected_knot_count"),
        "selected_knots": time_effects.get("selected_knot_locations"),
        "aks_tuning": time_effects.get("aks_tuning"),
        "model_health_status": meridian.get("health_status"),
        "model_health_score": meridian.get("health_score"),
        "holdout_start": meridian.get("holdout_start"),
        "holdout_end": meridian.get("holdout_end"),
        "holdout_kpi_excluded_from_likelihood": meridian.get(
            "holdout_kpi_excluded_from_likelihood"
        ),
        "decision_use_approved": False,
    }


def summarize(root: Path) -> dict[str, Any]:
    candidates = sorted(
        path for path in root.iterdir() if path.is_dir() and path.name.startswith("aks-cap-")
    )
    rows = [_candidate_summary(path) for path in candidates]
    completed = sum(row["fit_status"] == "COMPLETED" for row in rows)
    passed = [
        row["candidate"]
        for row in rows
        if row["fit_status"] == "COMPLETED" and row["convergence_status"] == "PASS"
    ]
    return {
        "schema_version": 1,
        "candidate_count": len(rows),
        "completed_fit_count": completed,
        "convergence_pass_candidates": passed,
        "candidates": rows,
        "candidate_selection": "NOT_SELECTED",
        "selection_rule": (
            "No candidate is selected from the final holdout. Posterior convergence is "
            "reported separately; predictive and substantive review remains required."
        ),
        "real_campaign_decision_use": "NOT_APPROVED",
        "interpretation": (
            "A completed workflow is not a convergence pass. A convergence pass is not "
            "model approval or causal validation. All candidates use simulated data."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()

    args.root.mkdir(parents=True, exist_ok=True)
    report = summarize(args.root)
    (args.root / "candidate_comparison.json").write_text(
        json.dumps(report, indent=2, sort_keys=True, default=str) + chr(10),
        encoding="utf-8",
    )
    columns = [
        "candidate",
        "fit_status",
        "convergence_status",
        "max_r_hat",
        "rhat_parameters_over_1_01",
        "rhat_parameters_unassessed",
        "divergence_count",
        "selected_knot_count",
        "selected_knots",
        "model_health_status",
        "model_health_score",
        "holdout_start",
        "holdout_end",
        "decision_use_approved",
    ]
    with (args.root / "candidate_comparison.csv").open(
        "w", encoding="utf-8", newline=""
    ) as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in report["candidates"]:
            writer.writerow(
                {
                    **row,
                    "selected_knots": json.dumps(row.get("selected_knots")),
                }
            )
    print(json.dumps(report, indent=2, sort_keys=True, default=str))
    return (
        0
        if report["candidate_count"] > 0
        and report["completed_fit_count"] == report["candidate_count"]
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
