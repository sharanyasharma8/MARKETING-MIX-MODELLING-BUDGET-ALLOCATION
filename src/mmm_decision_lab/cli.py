"""Command-line entry point for data validation and end-to-end MMM execution."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import polars as pl

from mmm_decision_lab import __version__
from mmm_decision_lab.baseline import fit_baseline
from mmm_decision_lab.config import (
    DATASET_URL,
    PROFILES,
    SOURCE_COMMIT,
    SOURCE_GIT_BLOB_SHA1,
)
from mmm_decision_lab.data import download_dataset, load_dataset
from mmm_decision_lab.eda import profile_panel
from mmm_decision_lab.meridian_model import run_meridian
from mmm_decision_lab.provenance import canonical_panel_provenance
from mmm_decision_lab.quality import validate_panel


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mmm-lab", description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate = subparsers.add_parser("validate", help="Download and validate the pinned panel.")
    validate.add_argument("--data", type=Path, default=Path("data/raw/geo_all_channels.csv"))
    validate.add_argument(
        "--parquet-cache",
        type=Path,
        default=Path("data/processed/meridian_panel.parquet"),
    )
    validate.add_argument("--force-data", action="store_true")
    validate.add_argument("--output", type=Path, default=Path("artifacts"))

    run = subparsers.add_parser("run", help="Run the data, benchmark, Bayesian MMM and allocation.")
    run.add_argument("--data", type=Path, default=Path("data/raw/geo_all_channels.csv"))
    run.add_argument(
        "--parquet-cache",
        type=Path,
        default=Path("data/processed/meridian_panel.parquet"),
    )
    run.add_argument("--output", type=Path, default=Path("artifacts"))
    run.add_argument("--force-data", action="store_true")
    run.add_argument("--baseline-only", action="store_true", help="Skip the optional Meridian fit.")
    run.add_argument("--profile", choices=sorted(PROFILES), default="standard")
    run.add_argument("--holdout-weeks", type=int, default=13)
    run.add_argument("--seed", type=int, default=2026)
    run.add_argument("--spend-constraint", type=float, default=0.30)
    run.add_argument(
        "--train-only-aks",
        action="store_true",
        help=(
            "Select Meridian time-effect knots using only pre-holdout training KPI data; "
            "the default model specification remains unchanged when omitted."
        ),
    )

    design = subparsers.add_parser(
        "experiment-design",
        help="Create a design-only randomized geography assignment plan.",
    )
    design.add_argument("--data", type=Path, default=Path("data/raw/geo_all_channels.csv"))
    design.add_argument("--output", type=Path, default=Path("artifacts/experiment-design"))
    design.add_argument("--method", choices=["simple_random", "matched_pair", "blocked"], default="blocked")
    design.add_argument("--seed", type=int, default=2026)
    design.add_argument("--baseline-weeks", type=int, default=8)
    design.add_argument("--treatment-weeks", type=int, default=8)
    design.add_argument("--min-geos-per-arm", type=int, default=8)
    design.add_argument("--channel-group", default="unspecified channel group")

    power = subparsers.add_parser(
        "experiment-power",
        help="Estimate design-only geo-cluster MDE and power from historical panel variation.",
    )
    power.add_argument("--data", type=Path, default=Path("data/raw/geo_all_channels.csv"))
    power.add_argument("--design-manifest", type=Path, required=True)
    power.add_argument("--output", type=Path, default=Path("artifacts/experiment-power"))
    power.add_argument("--effect-grid", type=float, nargs="+")
    power.add_argument("--simulations", type=int, default=500)
    power.add_argument("--randomization-permutations", type=int, default=199)
    power.add_argument("--seed", type=int, default=2026)

    analysis = subparsers.add_parser(
        "experiment-analyze",
        help="Validate and analyse genuine geo-randomized experiment observations.",
    )
    analysis.add_argument("--manifest", type=Path)
    analysis.add_argument("--observations", type=Path)
    analysis.add_argument("--output", type=Path, default=Path("artifacts/experiment-analysis"))
    analysis.add_argument("--permutations", type=int, default=4999)
    analysis.add_argument("--seed", type=int, default=2026)

    calibration = subparsers.add_parser(
        "experiment-calibrate",
        help="Compare an experiment with posterior draws for the same experimental estimand.",
    )
    calibration.add_argument("--experiment-result", type=Path)
    calibration.add_argument("--experiment-manifest", type=Path)
    calibration.add_argument("--mmm-posterior-draws", type=Path)
    calibration.add_argument("--mmm-metadata", type=Path)
    calibration.add_argument("--registry", type=Path)
    calibration.add_argument("--output", type=Path, default=Path("artifacts/experiment-calibration-review"))

    register = subparsers.add_parser(
        "experiment-register",
        help="Register a genuine experiment only after explicit independent review.",
    )
    register.add_argument("--manifest", type=Path, required=True)
    register.add_argument("--analysis", type=Path, required=True)
    register.add_argument(
        "--observations",
        type=Path,
        help="Original checksum-verified geo-week observation CSV used to create the analysis.",
    )
    register.add_argument("--registry", type=Path, default=Path("evidence/experiment_registry.json"))
    register.add_argument("--reviewed-by", required=True)
    register.add_argument("--review-reference", required=True)
    register.add_argument("--reviewed-at", required=True)

    budget_evidence = subparsers.add_parser(
        "experiment-budget-evidence",
        help="Summarize independently reviewed experiment coverage for budget review.",
    )
    budget_evidence.add_argument("--registry", type=Path)
    budget_evidence.add_argument("--analysis", type=Path, nargs="*")
    budget_evidence.add_argument("--calibration", type=Path, nargs="*")
    budget_evidence.add_argument("--model-channels", nargs="*", default=[])
    budget_evidence.add_argument("--output", type=Path, default=Path("artifacts/experiment-budget-evidence"))

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if getattr(args, "output", None) is not None:
        args.output.mkdir(parents=True, exist_ok=True)

    if args.command in {"experiment-design", "experiment-power"}:
        if not args.data.exists():
            download_dataset(args.data)
        planning_panel = load_dataset(args.data)
        if args.command == "experiment-design":
            from mmm_decision_lab.experiment_design import plan_geo_experiment

            result = plan_geo_experiment(
                planning_panel,
                output_dir=args.output,
                method=args.method,
                seed=args.seed,
                baseline_weeks=args.baseline_weeks,
                treatment_weeks=args.treatment_weeks,
                min_geos_per_arm=args.min_geos_per_arm,
                channel_group=args.channel_group,
                source_provenance={
                    "source_repository": "google/meridian",
                    "dataset_url": DATASET_URL,
                    "source_commit": SOURCE_COMMIT,
                    "source_git_blob_sha1": SOURCE_GIT_BLOB_SHA1,
                },
            )
            print(json.dumps({"status": result["status"], "manifest": result["manifest"]}, indent=2))
            return 0

        from mmm_decision_lab.experiment_design import (
            simulate_geo_power,
            write_power_outputs,
        )

        design_manifest = json.loads(args.design_manifest.read_text(encoding="utf-8"))
        power_result = simulate_geo_power(
            planning_panel,
            design_manifest,
            effect_grid=args.effect_grid,
            simulations=args.simulations,
            randomization_permutations=args.randomization_permutations,
            seed=args.seed,
        )
        write_power_outputs(power_result, args.output)
        print(json.dumps(power_result, indent=2, default=str))
        return 0

    if args.command == "experiment-analyze":
        from mmm_decision_lab.experiment_analysis import (
            analyze_randomized_experiment,
            write_experiment_analysis_outputs,
            write_experiment_readiness_report,
        )

        result = analyze_randomized_experiment(
            args.manifest,
            args.observations,
            n_permutations=args.permutations,
            seed=args.seed,
        )
        if result.get("analysis_complete"):
            write_experiment_analysis_outputs(result, args.output)
            result = {key: value for key, value in result.items() if not key.startswith("_")}
        else:
            write_experiment_readiness_report(result, args.output)
        print(json.dumps(result, indent=2, default=str))
        return 2 if result.get("status") == "DATA_INVALID" else 0

    if args.command == "experiment-calibrate":
        from mmm_decision_lab.experiment_calibration import (
            compare_experiment_with_mmm_posterior,
            write_calibration_comparison,
        )

        experiment_result = (
            json.loads(args.experiment_result.read_text(encoding="utf-8"))
            if args.experiment_result
            else None
        )
        result = compare_experiment_with_mmm_posterior(
            experiment_result,
            args.experiment_manifest,
            args.mmm_posterior_draws,
            args.mmm_metadata,
            args.registry,
        )
        write_calibration_comparison(result, args.output)
        print(json.dumps(result, indent=2, default=str))
        return 2 if result.get("status") == "DATA_INVALID" else 0

    if args.command == "experiment-register":
        from mmm_decision_lab.experiment_analysis import register_experiment_evidence

        analysis_result = json.loads(args.analysis.read_text(encoding="utf-8"))
        registry_path = register_experiment_evidence(
            analysis_result,
            args.manifest,
            args.registry,
            observations_source=args.observations,
            reviewed_by=args.reviewed_by,
            review_reference=args.review_reference,
            reviewed_at=args.reviewed_at,
        )
        _write_json(args.analysis, analysis_result)
        print(
            json.dumps(
                {
                    "status": analysis_result["review_status"],
                    "experiment_id": analysis_result["experiment_id"],
                    "registry": str(registry_path),
                    "review": analysis_result["independent_review"],
                },
                indent=2,
            )
        )
        return 0

    if args.command == "experiment-budget-evidence":
        from mmm_decision_lab.experiment_budget import (
            summarize_experiment_budget_evidence,
            write_experiment_budget_evidence,
        )

        result = summarize_experiment_budget_evidence(
            args.registry,
            args.analysis,
            calibration_sources=args.calibration,
            model_channels=args.model_channels,
        )
        write_experiment_budget_evidence(result, args.output)
        print(json.dumps(result, indent=2, default=str))
        return 0

    if not args.data.exists() or args.force_data:
        download_dataset(args.data, force=args.force_data)

    frame = load_dataset(args.data, parquet_cache=args.parquet_cache)
    quality = validate_panel(frame)
    _write_json(args.output / "data_quality.json", quality.to_dict())
    data_profile = profile_panel(frame, args.output)

    if args.command == "validate":
        print(json.dumps({"data_quality": quality.to_dict(), "data_profile": data_profile}, indent=2))
        return 0

    baseline = fit_baseline(frame, holdout_weeks=args.holdout_weeks)
    _write_json(
        args.output / "baseline_metrics.json",
        {
            **baseline.metrics,
            "train_end": baseline.train_end,
            "test_start": baseline.test_start,
            "interpretation": "Predictive benchmark only; not a causal media-effect estimator.",
        },
    )
    baseline.predictions.to_csv(args.output / "baseline_predictions.csv", index=False)
    baseline.coefficients.to_csv(args.output / "baseline_coefficients.csv", index=False)

    model_manifest = None
    if not args.baseline_only:
        model_manifest = run_meridian(
            frame,
            args.output,
            profile_name=args.profile,
            holdout_weeks=args.holdout_weeks,
            seed=args.seed,
            spend_constraint=args.spend_constraint,
            train_only_aks=args.train_only_aks,
        )

    manifest = {
        "project": "MMM Decision Lab",
        "package_version": __version__,
        "created_at_utc": datetime.now(UTC).isoformat(),
        "dataset_url": DATASET_URL,
        "dataset_source_commit": SOURCE_COMMIT,
        "dataset_git_blob_sha1": SOURCE_GIT_BLOB_SHA1,
        "dataset_rows": len(frame),
        "panel_provenance": canonical_panel_provenance(frame),
        "runtime": {
            "polars": pl.__version__,
            "duckdb": duckdb.__version__,
        },
        "parquet_cache": str(args.parquet_cache),
        "data_profile": data_profile,
        "baseline": {
            "train_end": baseline.train_end,
            "test_start": baseline.test_start,
            "metrics": baseline.metrics,
        },
        "meridian": model_manifest,
        "causal_interpretation": (
            "Observational simulated data do not establish causal effects. Interpret media "
            "contribution/ROI conditionally on documented assumptions and model diagnostics."
        ),
    }
    _write_json(args.output / "run_manifest.json", manifest)
    print(json.dumps(manifest, indent=2, default=str))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
