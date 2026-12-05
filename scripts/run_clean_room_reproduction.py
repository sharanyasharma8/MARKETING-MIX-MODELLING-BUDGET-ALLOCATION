"""Run the deterministic MMM reproduction path from a clean checkout.

This command intentionally does not install Meridian or launch Bayesian MCMC. It
rebuilds the pinned source panel, OLS benchmark and training-period identifiability
outputs in fresh temporary/output directories and records exact commands and hashes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from mmm_decision_lab.data import git_blob_sha1, load_dataset
from mmm_decision_lab.provenance import canonical_panel_provenance

EXPECTED_PANEL = {
    "source_commit": "4229a279581b11ee09ad6f616324f90778480a25",
    "source_git_blob_sha1": "855e25fe5f76cc895d458f456f7a1d45ba5d87b8",
    "canonical_panel_sha256": "88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7",
    "row_count": 6240,
    "geography_count": 40,
    "week_count": 156,
    "panel_start": "2021-01-25",
    "panel_end": "2024-01-15",
}
REQUIRED_QUALITY_CHECKS = (
    "required_schema",
    "unique_geo_week",
    "no_required_missingness",
    "finite_numeric_fields",
    "nonnegative_kpi_and_media",
    "positive_population_and_revenue_per_kpi",
    "consecutive_weekly_dates",
    "balanced_panel",
)
REQUIRED_BASELINE_METRICS = ("r_squared", "mae", "rmse", "mape_pct", "wmape_pct")
REQUIRED_IDENTIFIABILITY_FILES = (
    "identifiability_assessment.json",
    "channel_identifiability.csv",
    "channel_correlation_matrix.csv",
    "media_design_diagnostics.csv",
    "identifiability_report.md",
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _versions() -> dict[str, str | None]:
    packages = (
        "mmm-decision-lab",
        "duckdb",
        "numpy",
        "pandas",
        "polars",
        "requests",
        "scikit-learn",
        "scipy",
        "statsmodels",
        "pytest",
        "ruff",
    )
    result: dict[str, str | None] = {}
    for package in packages:
        try:
            result[package] = version(package)
        except PackageNotFoundError:
            result[package] = None
    return result


def _validate_panel_identity(profile: dict[str, Any], provenance: dict[str, Any]) -> None:
    for field in (
        "row_count",
        "geography_count",
        "week_count",
        "panel_start",
        "panel_end",
        "source_commit",
        "source_git_blob_sha1",
        "canonical_panel_sha256",
    ):
        actual_key = {
            "row_count": "row_count",
            "geography_count": "geography_count",
            "week_count": "week_count",
            "panel_start": "panel_start",
            "panel_end": "panel_end",
            "source_commit": "source_commit",
            "source_git_blob_sha1": "source_git_blob_sha1",
            "canonical_panel_sha256": "canonical_panel_sha256",
        }[field]
        actual = profile.get(field) if field in profile else provenance.get(actual_key)
        expected = EXPECTED_PANEL[field]
        if actual != expected:
            raise ValueError(
                f"Panel identity mismatch for {field}: expected {expected!r}, got {actual!r}"
            )


def _run_step(
    name: str,
    command: list[str],
    *,
    root: Path,
    output: Path,
    records: list[dict[str, Any]],
) -> int:
    result = subprocess.run(
        command,
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    log_dir = output / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    stdout_path = log_dir / f"{name}.stdout.txt"
    stderr_path = log_dir / f"{name}.stderr.txt"
    stdout_path.write_text(result.stdout, encoding="utf-8")
    stderr_path.write_text(result.stderr, encoding="utf-8")
    records.append(
        {
            "name": name,
            "command": command,
            "working_directory": ".",
            "exit_code": result.returncode,
            "stdout_log": str(stdout_path.relative_to(output)),
            "stderr_log": str(stderr_path.relative_to(output)),
        }
    )
    return result.returncode


def _check_outputs(
    validation_dir: Path,
    baseline_dir: Path,
    identifiability_dir: Path,
) -> dict[str, Any]:
    for path in (
        validation_dir / "data_quality.json",
        validation_dir / "data_profile.json",
        baseline_dir / "run_manifest.json",
        baseline_dir / "baseline_metrics.json",
        baseline_dir / "baseline_predictions.csv",
        baseline_dir / "baseline_coefficients.csv",
    ):
        if not path.is_file() or path.stat().st_size == 0:
            raise FileNotFoundError(f"Required deterministic output is missing or empty: {path}")

    quality = json.loads((validation_dir / "data_quality.json").read_text(encoding="utf-8"))
    checks = quality.get("checks")
    if not isinstance(checks, dict):
        raise ValueError("data_quality.json does not contain a checks object.")
    failed = [key for key in REQUIRED_QUALITY_CHECKS if checks.get(key) is not True]
    if failed:
        raise ValueError("Pinned panel failed required quality checks: " + ", ".join(failed))

    profile = json.loads((validation_dir / "data_profile.json").read_text(encoding="utf-8"))
    observed_profile = {
        "row_count": profile.get("rows"),
        "geography_count": profile.get("geographies"),
        "week_count": profile.get("weeks"),
        "panel_start": profile.get("start_date"),
        "panel_end": profile.get("end_date"),
    }
    for key, expected in (
        ("row_count", EXPECTED_PANEL["row_count"]),
        ("geography_count", EXPECTED_PANEL["geography_count"]),
        ("week_count", EXPECTED_PANEL["week_count"]),
        ("panel_start", EXPECTED_PANEL["panel_start"]),
        ("panel_end", EXPECTED_PANEL["panel_end"]),
    ):
        if observed_profile[key] != expected:
            raise ValueError(
                f"data_profile.json {key} mismatch: expected {expected!r}, "
                f"got {observed_profile[key]!r}"
            )

    metrics = json.loads((baseline_dir / "baseline_metrics.json").read_text(encoding="utf-8"))
    absent = [key for key in REQUIRED_BASELINE_METRICS if key not in metrics]
    if absent:
        raise ValueError("baseline_metrics.json omits required metrics: " + ", ".join(absent))
    for key in REQUIRED_BASELINE_METRICS:
        value = float(metrics[key])
        if not math.isfinite(value):
            raise ValueError(f"Baseline metric {key} is not finite.")

    prediction_rows = sum(1 for _ in (baseline_dir / "baseline_predictions.csv").open(encoding="utf-8")) - 1
    if prediction_rows <= 0:
        raise ValueError("baseline_predictions.csv contains no prediction rows.")

    missing_identifiability = [
        name for name in REQUIRED_IDENTIFIABILITY_FILES
        if not (identifiability_dir / name).is_file()
        or (identifiability_dir / name).stat().st_size == 0
    ]
    if missing_identifiability:
        raise FileNotFoundError(
            "Identifiability outputs missing or empty: " + ", ".join(missing_identifiability)
        )
    identifiability = json.loads(
        (identifiability_dir / "identifiability_assessment.json").read_text(encoding="utf-8")
    )
    return {
        "data_quality_checks": {key: checks.get(key) for key in REQUIRED_QUALITY_CHECKS},
        "panel_dimensions": observed_profile,
        "baseline_metrics": {key: metrics[key] for key in REQUIRED_BASELINE_METRICS},
        "baseline_prediction_rows": prediction_rows,
        "identifiability_status": identifiability.get("status", "NOT_ASSESSED"),
    }


def _git_value(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return result.stdout.strip()


def run_reproduction(output_path: str | Path) -> int:
    root = Path(__file__).resolve().parents[1]
    output = Path(output_path)
    if not output.is_absolute():
        output = (root / output).resolve()
    if root not in output.parents:
        raise ValueError("Output directory must be inside the checkout and must not be the repository root.")

    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)

    commands: list[dict[str, Any]] = []
    errors: list[str] = []
    panel_identity: dict[str, Any] | None = None
    output_checks: dict[str, Any] | None = None
    clean_before = _git_value(root, "status", "--porcelain", "--untracked-files=all")
    commit = _git_value(root, "rev-parse", "HEAD")
    branch = _git_value(root, "branch", "--show-current")
    commands.extend(
        [
            {
                "name": "git_commit_verification",
                "command": ["git", "rev-parse", "HEAD"],
                "exit_code": 0,
                "stdout": commit,
            },
            {
                "name": "git_status_before_reproduction",
                "command": ["git", "status", "--porcelain", "--untracked-files=all"],
                "exit_code": 0,
                "stdout": clean_before,
            },
            {
                "name": "git_branch_inventory",
                "command": ["git", "branch", "--show-current"],
                "exit_code": 0,
                "stdout": branch,
            },
        ]
    )
    expected_commit = os.environ.get("GITHUB_SHA")
    if expected_commit and expected_commit != commit:
        errors.append(
            f"Checked-out commit {commit} differs from workflow GITHUB_SHA {expected_commit}."
        )
    if clean_before:
        errors.append("Checkout is not clean before reproduction: " + clean_before[:2000])
    if sys.version_info[:2] not in {(3, 11), (3, 12)}:
        errors.append(f"Unsupported Python version for reproduction: {platform.python_version()}")

    try:
        if errors:
            raise RuntimeError("; ".join(errors))
        validation_dir = output / "validation"
        baseline_dir = output / "baseline"
        identifiability_dir = output / "identifiability"

        with tempfile.TemporaryDirectory(prefix="mmm-clean-room-") as temporary:
            workspace = Path(temporary)
            panel_path = workspace / "data" / "raw" / "geo_all_channels.csv"
            parquet_path = workspace / "data" / "processed" / "meridian_panel.parquet"
            panel_path.parent.mkdir(parents=True, exist_ok=True)

            commands_to_run = [
                (
                    "pinned_panel_validation",
                    [
                        "mmm-lab", "validate", "--force-data",
                        "--data", str(panel_path),
                        "--parquet-cache", str(parquet_path),
                        "--output", str(validation_dir),
                    ],
                ),
                (
                    "chronological_ols_benchmark",
                    [
                        "mmm-lab", "run", "--baseline-only",
                        "--data", str(panel_path),
                        "--parquet-cache", str(parquet_path),
                        "--output", str(baseline_dir),
                    ],
                ),
                (
                    "training_period_identifiability",
                    [
                        sys.executable, "-m", "mmm_decision_lab.identifiability",
                        "--data", str(panel_path),
                        "--parquet-cache", str(parquet_path),
                        "--manifest", "reports/identifiability/input/meridian_run_manifest.json",
                        "--response-curves", "reports/identifiability/input/response_curve_spend_range.csv",
                        "--output", str(identifiability_dir),
                    ],
                ),
            ]
            for name, command in commands_to_run:
                code = _run_step(name, command, root=root, output=output, records=commands)
                if code != 0:
                    raise RuntimeError(f"Command {name!r} exited with code {code}.")

            raw_hash = git_blob_sha1(panel_path.read_bytes())
            if raw_hash != EXPECTED_PANEL["source_git_blob_sha1"]:
                raise ValueError(
                    "Pinned source panel Git blob mismatch: "
                    f"expected {EXPECTED_PANEL['source_git_blob_sha1']}, got {raw_hash}"
                )
            frame = load_dataset(panel_path)
            panel_identity = canonical_panel_provenance(frame)
            _validate_panel_identity({}, panel_identity)
            output_checks = _check_outputs(validation_dir, baseline_dir, identifiability_dir)

        pip_check = _run_step(
            "dependency_integrity_check",
            [sys.executable, "-m", "pip", "check"],
            root=root,
            output=output,
            records=commands,
        )
        if pip_check != 0:
            raise RuntimeError(f"pip check exited with code {pip_check}.")

        freeze = subprocess.run(
            [sys.executable, "-m", "pip", "freeze", "--all"],
            cwd=root,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        (output / "dependency-freeze.txt").write_text(freeze.stdout, encoding="utf-8")
        (output / "dependency-freeze.stderr.txt").write_text(freeze.stderr, encoding="utf-8")
        commands.append(
            {
                "name": "dependency_inventory",
                "command": [sys.executable, "-m", "pip", "freeze", "--all"],
                "working_directory": ".",
                "exit_code": freeze.returncode,
                "stdout_log": "dependency-freeze.txt",
                "stderr_log": "dependency-freeze.stderr.txt",
            }
        )
        if freeze.returncode != 0:
            raise RuntimeError(f"pip freeze exited with code {freeze.returncode}.")

    except Exception as exc:
        errors.append(f"{type(exc).__name__}: {exc}")

    clean_after = _git_value(root, "status", "--porcelain", "--untracked-files=all")
    commands.append(
        {
            "name": "git_status_after_reproduction",
            "command": ["git", "status", "--porcelain", "--untracked-files=all"],
            "exit_code": 0,
            "stdout": clean_after,
        }
    )
    inventory = []
    for path in sorted(output.rglob("*")):
        if path.is_file() and path.name != "reproduction_manifest.json":
            inventory.append(
                {
                    "path": str(path.relative_to(output)),
                    "size_bytes": path.stat().st_size,
                    "sha256": _sha256(path),
                }
            )
    manifest = {
        "schema_version": "mmm-clean-room-reproduction.v1",
        "created_at_utc": datetime.now(UTC).isoformat(),
        "status": "PASS" if not errors and not clean_after else "FAILED",
        "execution": {
            "repository": "sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION",
            "commit_sha": commit,
            "expected_workflow_commit_sha": expected_commit,
            "branch": branch or None,
            "ref": os.environ.get("GITHUB_REF"),
            "python": platform.python_version(),
            "clean_checkout_before": not clean_before,
            "clean_checkout_after": not clean_after,
        },
        "dependencies": _versions(),
        "panel_provenance": panel_identity,
        "panel_freshness": "CURRENT" if panel_identity else "MISSING",
        "historical_primary_canonical_hash": "NOT_ASSESSED",
        "commands": commands,
        "output_checks": output_checks,
        "generated_file_inventory": inventory,
        "expensive_meridian_mcmc": {
            "status": "NOT_RUN",
            "reason": "The deterministic reproduction lane does not launch Bayesian sampling.",
        },
        "errors": errors + (
            ["Generated output or workspace changes left the checkout dirty: " + clean_after[:2000]]
            if clean_after else []
        ),
    }
    (output / "reproduction_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(
        {
            "status": manifest["status"],
            "commit_sha": commit,
            "python": platform.python_version(),
            "output": str(output),
            "errors": manifest["errors"],
        },
        indent=2,
    ))
    return 0 if manifest["status"] == "PASS" else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/clean-room-reproduction"),
        help="Output directory; its existing contents are removed before execution.",
    )
    args = parser.parse_args()
    return run_reproduction(args.output)


if __name__ == "__main__":
    raise SystemExit(main())
