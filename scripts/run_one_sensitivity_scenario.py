"""Run exactly one standard-profile Meridian sensitivity scenario."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from mmm_decision_lab.config import DEFAULT_HOLDOUT_WEEKS, PROFILES
from mmm_decision_lab.data import download_dataset, load_dataset
from mmm_decision_lab.provenance import canonical_panel_provenance
from mmm_decision_lab.quality import validate_panel
from mmm_decision_lab.sensitivity import build_sensitivity_matrix, run_sensitivity_analysis


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario-id", required=True)
    parser.add_argument("--data", type=Path, default=Path("data/raw/geo_all_channels.csv"))
    parser.add_argument("--parquet-cache", type=Path, default=Path("data/processed/meridian_panel.parquet"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--holdout-weeks", type=int, default=DEFAULT_HOLDOUT_WEEKS)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()

    known = {scenario.scenario_id for scenario in build_sensitivity_matrix()}
    if args.scenario_id not in known:
        parser.error(f"Unknown scenario ID: {args.scenario_id}")

    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    failure_path = output / "scenarios" / args.scenario_id / "scenario_failure.json"
    try:
        if not args.data.exists():
            download_dataset(args.data)
        panel = load_dataset(args.data, parquet_cache=args.parquet_cache)
        validate_panel(panel)
        provenance = canonical_panel_provenance(panel)
        result = run_sensitivity_analysis(
            panel,
            output_dir=output,
            profile_name="standard",
            holdout_weeks=args.holdout_weeks,
            seed=args.seed,
            scenario_ids=[args.scenario_id],
        )
        manifest = result["manifest"]
        scenario_status = next(
            (
                item["manifest"]
                for item in result["scenario_results"]
                if item["manifest"]["scenario_id"] == args.scenario_id
            ),
            None,
        )
        execution = {
            "scenario_id": args.scenario_id,
            "status": scenario_status["status"] if scenario_status else "failed",
            "profile": "standard",
            "sampling_profile": {
                "chains": PROFILES["standard"].chains,
                "adapt": PROFILES["standard"].adapt,
                "burnin": PROFILES["standard"].burnin,
                "draws": PROFILES["standard"].draws,
                "prior_draws": PROFILES["standard"].prior_draws,
            },
            "seed": args.seed,
            "holdout_weeks": args.holdout_weeks,
            "panel_provenance": provenance,
            "run_manifest": manifest,
        }
        _write_json(output / "scenario_execution.json", execution)
        return 0 if scenario_status and scenario_status["status"] == "complete" else 1
    except Exception as exc:  # Preserve an exact failure instead of losing a matrix leg.
        _write_json(
            failure_path,
            {
                "scenario_id": args.scenario_id,
                "status": "failed",
                "profile": "standard",
                "seed": args.seed,
                "holdout_weeks": args.holdout_weeks,
                "error_type": type(exc).__name__,
                "error": str(exc),
                "cause_type": type(exc.__cause__).__name__ if exc.__cause__ else None,
                "cause": str(exc.__cause__) if exc.__cause__ else None,
            },
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
