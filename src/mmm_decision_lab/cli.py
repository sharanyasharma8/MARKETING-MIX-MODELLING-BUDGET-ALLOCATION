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
from mmm_decision_lab.config import DATASET_URL, PROFILES, SOURCE_COMMIT, SOURCE_GIT_BLOB_SHA1
from mmm_decision_lab.data import download_dataset, load_dataset
from mmm_decision_lab.eda import profile_panel
from mmm_decision_lab.meridian_model import run_meridian
from mmm_decision_lab.provenance import canonical_panel_provenance
from mmm_decision_lab.quality import validate_panel


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")


def _add_data_engine_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--engine",
        choices=("polars", "spark"),
        default="polars",
        help="ETL engine; Polars remains the default, while Spark is an optional local path.",
    )
    parser.add_argument(
        "--spark-output",
        type=Path,
        default=Path("data/processed/spark_panel"),
        help="Parquet dataset directory used when --engine spark is selected.",
    )


def _load_model_frame(args: argparse.Namespace):
    """Prepare the shared modelling frame with the selected ETL engine."""
    if args.engine == "polars":
        return load_dataset(args.data, parquet_cache=args.parquet_cache), None

    from mmm_decision_lab.spark_etl import run_spark_etl

    result = run_spark_etl(args.data, args.spark_output)
    return result.frame, result.report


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
    _add_data_engine_options(validate)

    run = subparsers.add_parser("run", help="Run data preparation, OLS, Bayesian MMM and allocation.")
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
    run.add_argument(
        "--aks-min-internal-knots",
        type=int,
        default=None,
        help="Minimum internal knots for tuned training-only AKS. Defaults to 0 when an explicit maximum is supplied.",
    )
    run.add_argument(
        "--aks-max-internal-knots",
        type=int,
        default=None,
        help="Maximum internal knots for tuned training-only AKS. Meridian adds boundary knots separately.",
    )
    run.add_argument(
        "--aks-base-penalty-min",
        type=float,
        default=None,
        help="Lower positive bound for the geometric AKS penalty grid.",
    )
    run.add_argument(
        "--aks-base-penalty-max",
        type=float,
        default=None,
        help="Upper positive bound for the geometric AKS penalty grid.",
    )
    run.add_argument(
        "--aks-penalty-points",
        type=int,
        default=100,
        help="Number of penalty values between the AKS bounds. Minimum 2.",
    )
    _add_data_engine_options(run)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "run":
        aks_options_supplied = any(
            value is not None
            for value in (
                args.aks_min_internal_knots,
                args.aks_max_internal_knots,
                args.aks_base_penalty_min,
                args.aks_base_penalty_max,
            )
        )
        if aks_options_supplied and not args.train_only_aks:
            parser.error("AKS tuning options require --train-only-aks.")
        if args.aks_min_internal_knots is not None and args.aks_min_internal_knots < 0:
            parser.error("--aks-min-internal-knots must be nonnegative.")
        if args.aks_max_internal_knots is not None and args.aks_max_internal_knots < 1:
            parser.error("--aks-max-internal-knots must be positive.")
        if (
            args.aks_min_internal_knots is not None
            and args.aks_max_internal_knots is not None
            and args.aks_min_internal_knots > args.aks_max_internal_knots
        ):
            parser.error("--aks-min-internal-knots cannot exceed --aks-max-internal-knots.")
        if (args.aks_base_penalty_min is None) != (args.aks_base_penalty_max is None):
            parser.error("Both AKS base-penalty bounds must be supplied together.")
        if args.aks_base_penalty_min is not None and (
            args.aks_base_penalty_min <= 0
            or args.aks_base_penalty_max <= args.aks_base_penalty_min
        ):
            parser.error("AKS base-penalty bounds must be positive and increasing.")
        if args.aks_penalty_points < 2:
            parser.error("--aks-penalty-points must be at least 2.")

    args.output.mkdir(parents=True, exist_ok=True)
    if not args.data.exists() or args.force_data:
        download_dataset(args.data, force=args.force_data)

    frame, spark_report = _load_model_frame(args)
    quality = validate_panel(frame)
    quality_payload = quality.to_dict()
    if spark_report is not None:
        quality_payload["data_engineering"] = spark_report
    _write_json(args.output / "data_quality.json", quality_payload)
    data_profile = profile_panel(frame, args.output)

    if args.command == "validate":
        print(
            json.dumps(
                {
                    "data_quality": quality.to_dict(),
                    "data_profile": data_profile,
                    "data_engineering": spark_report,
                },
                indent=2,
            )
        )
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
            aks_min_internal_knots=args.aks_min_internal_knots,
            aks_max_internal_knots=args.aks_max_internal_knots,
            aks_base_penalty_min=args.aks_base_penalty_min,
            aks_base_penalty_max=args.aks_base_penalty_max,
            aks_penalty_points=args.aks_penalty_points,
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
            "pyspark": spark_report["spark_version"] if spark_report else None,
        },
        "data_engineering": {
            "selected_engine": args.engine,
            "parquet_output": str(args.spark_output if spark_report else args.parquet_cache),
            "spark": spark_report,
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
