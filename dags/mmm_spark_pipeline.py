"""Orchestrate the pinned MMM panel through Spark ETL and baseline validation."""

from __future__ import annotations

import json
import logging
import os
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from airflow.sdk import dag, get_current_context, task

LOGGER = logging.getLogger(__name__)


def _project_root() -> Path:
    """Resolve the checked-out project root inside the Airflow task container."""
    configured_root = os.getenv("MMM_PROJECT_ROOT")
    if configured_root:
        return Path(configured_root).expanduser().resolve()
    return Path(__file__).resolve().parents[1]


def _safe_run_id(run_id: str) -> str:
    """Keep Airflow run IDs safe for use in local artifact paths."""
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", run_id).strip("._")
    return safe or "manual"


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write JSON atomically so retries never leave a partial manifest."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


@dag(
    dag_id="mmm_spark_pipeline",
    description=(
        "Verify the pinned Meridian panel, prepare it with PySpark, enforce data-quality "
        "checks, and run the chronological OLS benchmark."
    ),
    schedule=os.getenv("MMM_AIRFLOW_SCHEDULE") or None,
    start_date=datetime(2026, 12, 1, tzinfo=UTC),
    catchup=False,
    max_active_runs=1,
    dagrun_timeout=timedelta(hours=2),
    default_args={
        "owner": "mmm-decision-lab",
        "retries": 2,
        "retry_delay": timedelta(minutes=5),
        "retry_exponential_backoff": True,
        "max_retry_delay": timedelta(minutes=30),
    },
    tags=["mmm", "pyspark", "data-quality", "analytics"],
)
def mmm_spark_pipeline():
    """Build a small, auditable ETL workflow around the existing project modules."""

    @task(task_id="verify_source")
    def verify_source() -> dict[str, str]:
        """Download the immutable source and verify its Git blob identity."""
        from mmm_decision_lab.config import SOURCE_GIT_BLOB_SHA1, SOURCE_COMMIT
        from mmm_decision_lab.data import download_dataset, git_blob_sha1

        source_path = _project_root() / "data" / "raw" / "geo_all_channels.csv"
        download_dataset(source_path)
        actual_sha = git_blob_sha1(source_path.read_bytes())
        if actual_sha != SOURCE_GIT_BLOB_SHA1:
            raise ValueError(
                "The downloaded panel does not match the configured immutable source blob."
            )

        LOGGER.info(
            "Verified source commit %s with Git blob SHA-1 %s",
            SOURCE_COMMIT,
            actual_sha,
        )
        return {
            "source_path": str(source_path),
            "source_commit": SOURCE_COMMIT,
            "source_git_blob_sha1": actual_sha,
        }

    @task(task_id="run_spark_etl")
    def run_spark_etl_task(source: dict[str, str]) -> dict[str, Any]:
        """Run typed Spark ETL, DuckDB validation, and Polars parity checks."""
        from mmm_decision_lab.quality import validate_panel
        from mmm_decision_lab.spark_etl import run_spark_etl

        context = get_current_context()
        run_id = _safe_run_id(str(context["run_id"]))
        root = _project_root()
        output_path = root / "data" / "processed" / "airflow_spark" / run_id

        result = run_spark_etl(source["source_path"], output_path)
        panel_quality = validate_panel(result.frame).to_dict()

        summary: dict[str, Any] = {
            "run_id": str(context["run_id"]),
            "engine": result.report["engine"],
            "spark_version": result.report["spark_version"],
            "execution_scope": result.report["execution_scope"],
            "output_path": str(output_path),
            "rows_written": result.report["rows_written"],
            "columns_written": result.report["columns_written"],
            "duckdb_validation": result.report["duckdb_validation"],
            "polars_comparison": result.report["polars_comparison"],
            "model_panel_quality": panel_quality,
        }

        report_path = root / "artifacts" / "airflow" / run_id / "spark_etl_report.json"
        _write_json(report_path, summary)
        summary["spark_report_path"] = str(report_path)
        LOGGER.info(
            "Spark ETL completed: %s rows, Spark %s, output %s",
            summary["rows_written"],
            summary["spark_version"],
            output_path,
        )
        return summary

    @task(task_id="run_chronological_baseline")
    def run_chronological_baseline(spark_summary: dict[str, Any]) -> dict[str, Any]:
        """Read the validated Parquet panel and run the existing OLS benchmark."""
        import duckdb

        from mmm_decision_lab.baseline import fit_baseline
        from mmm_decision_lab.quality import validate_panel

        parquet_glob = Path(spark_summary["output_path"]) / "*.parquet"
        escaped_glob = str(parquet_glob).replace("'", "''")
        connection = duckdb.connect(database=":memory:")
        try:
            frame = connection.execute(
                f"SELECT * FROM read_parquet('{escaped_glob}') ORDER BY geo, time"
            ).fetchdf()
        finally:
            connection.close()

        quality = validate_panel(frame).to_dict()
        baseline = fit_baseline(frame, holdout_weeks=13)

        context = get_current_context()
        run_id = _safe_run_id(str(context["run_id"]))
        output_dir = _project_root() / "artifacts" / "airflow" / run_id
        output_dir.mkdir(parents=True, exist_ok=True)

        metrics = {
            **baseline.metrics,
            "train_end": baseline.train_end,
            "test_start": baseline.test_start,
            "holdout_weeks": 13,
            "interpretation": (
                "Predictive benchmark only; not a causal media-effect estimator."
            ),
        }
        _write_json(output_dir / "baseline_metrics.json", metrics)
        baseline.predictions.to_csv(output_dir / "baseline_predictions.csv", index=False)
        baseline.coefficients.to_csv(output_dir / "baseline_coefficients.csv", index=False)

        LOGGER.info(
            "Chronological OLS benchmark completed: train end %s, test start %s",
            baseline.train_end,
            baseline.test_start,
        )
        return {
            "metrics": metrics,
            "quality_checks": quality["checks"],
            "artifact_dir": str(output_dir),
        }

    @task(task_id="write_run_manifest")
    def write_run_manifest(
        source: dict[str, str],
        spark_summary: dict[str, Any],
        baseline_summary: dict[str, Any],
    ) -> str:
        """Record source, processing, quality, and baseline evidence for this run."""
        context = get_current_context()
        run_id = str(context["run_id"])
        safe_run_id = _safe_run_id(run_id)
        manifest = {
            "project": "MMM Decision Lab",
            "status": "completed",
            "run_id": run_id,
            "logical_date": str(context.get("logical_date")),
            "source": source,
            "spark_etl": spark_summary,
            "chronological_baseline": baseline_summary,
            "model_scope": (
                "The DAG stops after the OLS benchmark. Bayesian Meridian sampling and "
                "budget optimisation remain separate, explicitly invoked workflows."
            ),
        }
        manifest_path = (
            _project_root() / "artifacts" / "airflow" / safe_run_id / "run_manifest.json"
        )
        _write_json(manifest_path, manifest)
        LOGGER.info("Wrote Airflow run manifest to %s", manifest_path)
        return str(manifest_path)

    source = verify_source()
    spark_summary = run_spark_etl_task(source)
    baseline_summary = run_chronological_baseline(spark_summary)
    write_run_manifest(source, spark_summary, baseline_summary)


mmm_spark_pipeline()
