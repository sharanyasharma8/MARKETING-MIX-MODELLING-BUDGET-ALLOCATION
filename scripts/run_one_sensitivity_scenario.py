"""Run one standard-profile Meridian scenario with resumable provenance records."""

from __future__ import annotations

import argparse
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mmm_decision_lab.config import DEFAULT_HOLDOUT_WEEKS, PROFILES
from mmm_decision_lab.data import download_dataset, load_dataset
from mmm_decision_lab.provenance import canonical_panel_provenance
from mmm_decision_lab.quality import validate_panel
from mmm_decision_lab.sensitivity import (
    POSTERIOR_RECONSTRUCTION_BATCH_SIZE,
    PRIOR_SAMPLE_BATCH_SIZE,
    build_sensitivity_matrix,
    posterior_chain_batches,
    run_sensitivity_analysis,
)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")


def _sampling_settings() -> dict[str, int]:
    profile = PROFILES["standard"]
    return {
        "chains": profile.chains,
        "adapt": profile.adapt,
        "burnin": profile.burnin,
        "draws": profile.draws,
        "prior_draws": profile.prior_draws,
    }


def _sampling_execution_settings() -> dict[str, Any]:
    return {
        "posterior_chain_batches": posterior_chain_batches(PROFILES["standard"].chains),
        "prior_sampling_batch_size": PRIOR_SAMPLE_BATCH_SIZE,
        "posterior_reconstruction_batch_size": POSTERIOR_RECONSTRUCTION_BATCH_SIZE,
    }


def _workflow_identity() -> dict[str, Any]:
    return {
        "run_id": os.environ.get("GITHUB_RUN_ID"),
        "run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
        "commit": os.environ.get("GITHUB_SHA", "local"),
        "job": os.environ.get("GITHUB_JOB"),
    }


def _load_and_validate(args: argparse.Namespace) -> tuple[Any, dict[str, Any]]:
    if not args.data.exists():
        download_dataset(args.data)
    panel = load_dataset(args.data, parquet_cache=args.parquet_cache)
    validate_panel(panel)
    return panel, canonical_panel_provenance(panel)


def _execution_record(
    scenario_id: str,
    status: str,
    args: argparse.Namespace,
    provenance: dict[str, Any] | None,
    *,
    error: dict[str, Any] | None = None,
) -> dict[str, Any]:
    identity = _workflow_identity()
    record: dict[str, Any] = {
        "schema_version": 1,
        "scenario_id": scenario_id,
        "status": status,
        "profile": "standard",
        "sampling_profile": _sampling_settings(),
        "sampling_execution": _sampling_execution_settings(),
        "seed": args.seed,
        "holdout_weeks": args.holdout_weeks,
        "panel_provenance": provenance,
        "panel_sha256": (provenance or {}).get("canonical_panel_sha256"),
        "run_id": identity["run_id"],
        "run_attempt": identity["run_attempt"],
        "commit": identity["commit"],
        "job": identity["job"],
        "started_at": args.started_at or _now(),
        "updated_at": _now(),
    }
    if error:
        record["error_type"] = error.get("error_type")
        record["error"] = error.get("error")
    return record


def _install_bulk_ess_diagnostics() -> None:
    """Add ArviZ bulk-ESS summaries without changing existing pass thresholds."""
    from mmm_decision_lab import sensitivity as sensitivity_module

    original = sensitivity_module._rhat_diagnostics

    def with_bulk_ess(inference_data: Any, arviz: Any) -> dict[str, Any]:
        result = original(inference_data, arviz)
        result["bulk_ess_status"] = "not_assessed"
        result["bulk_ess_min"] = None
        result["bulk_ess_median"] = None
        if inference_data is None or arviz is None:
            result["bulk_ess_reason"] = "Inference data or ArviZ was unavailable."
            return result
        try:
            dataset = arviz.ess(inference_data, method="bulk")
            values: list[float] = []
            for name in getattr(dataset, "data_vars", {}):
                values.extend(
                    __import__("numpy").asarray(dataset[name], dtype=float).ravel().tolist()
                )
            finite = [value for value in values if __import__("math").isfinite(value)]
            if finite:
                result["bulk_ess_status"] = "assessed"
                result["bulk_ess_min"] = float(min(finite))
                result["bulk_ess_median"] = float(__import__("numpy").median(finite))
            else:
                result["bulk_ess_reason"] = "ArviZ returned no finite bulk-ESS values."
        except Exception as exc:  # keep ESS failures visible; do not relabel R-hat or health
            result["bulk_ess_status"] = "error"
            result["bulk_ess_reason"] = f"{type(exc).__name__}: {exc}"
        return result

    sensitivity_module._rhat_diagnostics = with_bulk_ess


def _persist_failure(
    output: Path,
    scenario_id: str,
    args: argparse.Namespace,
    exc: BaseException,
    provenance: dict[str, Any] | None,
) -> None:
    failure = {
        "scenario_id": scenario_id,
        "status": "failed",
        "error_type": type(exc).__name__,
        "error": str(exc),
        "cause_type": type(exc.__cause__).__name__ if exc.__cause__ else None,
        "cause": str(exc.__cause__) if exc.__cause__ else None,
        "seed": args.seed,
        "profile": "standard",
        "holdout_weeks": args.holdout_weeks,
        "panel_provenance": provenance,
        **_workflow_identity(),
    }
    failure_path = output / "scenarios" / scenario_id / "scenario_failure.json"
    _write_json(failure_path, failure)
    _write_json(
        output / "scenario_execution.json",
        _execution_record(scenario_id, "FAILED", args, provenance, error=failure),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario-id", required=True)
    parser.add_argument("--data", type=Path, default=Path("data/raw/geo_all_channels.csv"))
    parser.add_argument("--parquet-cache", type=Path, default=Path("data/processed/meridian_panel.parquet"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--holdout-weeks", type=int, default=DEFAULT_HOLDOUT_WEEKS)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()

    known = {scenario.scenario_id for scenario in build_sensitivity_matrix()}
    if args.scenario_id not in known:
        parser.error(f"Unknown scenario ID: {args.scenario_id}")

    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    args.started_at = _now()
    provenance = None
    try:
        panel, provenance = _load_and_validate(args)
        _write_json(
            output / "scenario_execution.json",
            _execution_record(args.scenario_id, "RUNNING", args, provenance),
        )
        if args.prepare_only:
            print(
                json.dumps(
                    {
                        "scenario_id": args.scenario_id,
                        "status": "RUNNING",
                        "run_id": _workflow_identity()["run_id"],
                        "commit": _workflow_identity()["commit"],
                        "panel_sha256": provenance["canonical_panel_sha256"],
                    },
                    indent=2,
                )
            )
            return 0

        _install_bulk_ess_diagnostics()
        result = run_sensitivity_analysis(
            panel,
            output_dir=output,
            profile_name="standard",
            holdout_weeks=args.holdout_weeks,
            seed=args.seed,
            scenario_ids=[args.scenario_id],
        )
        identity = _workflow_identity()
        sampling = _sampling_settings()
        run_manifest = dict(result["manifest"])
        run_manifest.update(
            {
                "analysis_code_commit": identity["commit"],
                "workflow_run_id": identity["run_id"],
                "workflow_run_attempt": identity["run_attempt"],
                "sampling_settings": sampling,
                "sampling_execution": _sampling_execution_settings(),
                "profile": "standard",
                "seed": args.seed,
                "holdout_weeks": args.holdout_weeks,
            }
        )
        _write_json(output / "sensitivity_run_manifest.json", run_manifest)

        scenario_result = next(
            (
                item
                for item in result["scenario_results"]
                if item["manifest"].get("scenario_id") == args.scenario_id
            ),
            None,
        )
        scenario_dir = output / "scenarios" / args.scenario_id
        if scenario_result is None:
            failures = run_manifest.get("failed_scenarios", [])
            detail = next(
                (item for item in failures if item.get("scenario_id") == args.scenario_id),
                {"scenario_id": args.scenario_id, "error": "Scenario returned no result manifest."},
            )
            failure = {
                **detail,
                "scenario_id": args.scenario_id,
                "status": "failed",
                "profile": "standard",
                "seed": args.seed,
                "holdout_weeks": args.holdout_weeks,
                "panel_provenance": provenance,
                **identity,
            }
            _write_json(scenario_dir / "scenario_failure.json", failure)
            _write_json(
                output / "scenario_execution.json",
                _execution_record(args.scenario_id, "FAILED", args, provenance, error=failure),
            )
            return 1

        scenario_manifest = dict(scenario_result["manifest"])
        scenario_manifest.update(
            {
                "profile": "standard",
                "sampling_settings": sampling,
                "sampling_execution": _sampling_execution_settings(),
                "holdout_weeks": args.holdout_weeks,
                "panel_provenance": provenance,
                "panel_sha256": provenance["canonical_panel_sha256"],
                "analysis_code_commit": identity["commit"],
                "workflow_run_id": identity["run_id"],
                "workflow_run_attempt": identity["run_attempt"],
                "run_id": identity["run_id"],
                "commit": identity["commit"],
            }
        )
        _write_json(scenario_dir / "scenario_manifest.json", scenario_manifest)

        status = str(scenario_manifest.get("status", "partial")).casefold()
        execution_status = "COMPLETE" if status == "complete" else "PARTIAL"
        _write_json(
            output / "scenario_execution.json",
            _execution_record(args.scenario_id, execution_status, args, provenance),
        )
        return 0 if execution_status == "COMPLETE" else 1
    except Exception as exc:  # preserve explicit exceptions; hard runner termination uses the start artifact
        _persist_failure(output, args.scenario_id, args, exc, provenance)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
