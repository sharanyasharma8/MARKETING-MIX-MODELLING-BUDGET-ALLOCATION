"""Optional PySpark ETL path for the pinned Meridian geo-week panel."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
from pandas.testing import assert_frame_equal

from mmm_decision_lab.config import (
    EXPECTED_GEOS,
    EXPECTED_ROWS,
    EXPECTED_WEEKS,
    GEO_COLUMN,
    REQUIRED_COLUMNS,
    TIME_COLUMN,
)
from mmm_decision_lab.data import load_dataset
from mmm_decision_lab.spark_validation import validate_spark_parquet


@dataclass(frozen=True)
class SparkETLResult:
    """Model-ready Pandas frame and auditable metadata from one Spark ETL run."""

    frame: pd.DataFrame
    report: dict[str, Any]


def _spark_api():
    """Import PySpark lazily so the default Polars workflow stays lightweight."""
    try:
        from pyspark.sql import SparkSession
        from pyspark.sql import functions as F
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "PySpark is optional. Install it with python -m pip install -e '.[spark]' "
            "and make Java 17 or later available on PATH/JAVA_HOME."
        ) from exc
    return SparkSession, F


def _clean_source(spark: Any, input_path: str | Path):
    """Read CSV strings, remove only the upstream row index, and enforce typed fields."""
    _, functions = _spark_api()
    raw = (
        spark.read.option("header", "true")
        .option("inferSchema", "false")
        .option("mode", "FAILFAST")
        .option("encoding", "UTF-8")
        .csv(str(input_path))
    )
    columns = raw.columns
    if len(columns) != len(set(columns)):
        raise ValueError("Source CSV contains duplicate column names.")

    missing_columns = sorted(set(REQUIRED_COLUMNS) - set(columns))
    extra_columns = [column for column in columns if column not in REQUIRED_COLUMNS]
    if missing_columns:
        raise ValueError(f"Pinned source CSV is missing required columns: {missing_columns}")
    if extra_columns:
        if len(extra_columns) != 1 or columns[0] != extra_columns[0]:
            raise ValueError(
                "Source CSV contains unexpected columns beyond the leading export index: "
                f"{extra_columns}"
            )
        raw = raw.drop(extra_columns[0])

    expressions = [
        functions.trim(functions.col(GEO_COLUMN)).cast("string").alias(GEO_COLUMN),
        functions.try_to_timestamp(
            functions.trim(functions.col(TIME_COLUMN)), functions.lit("yyyy-MM-dd")
        ).alias(TIME_COLUMN),
    ]
    for column in REQUIRED_COLUMNS:
        if column in {GEO_COLUMN, TIME_COLUMN}:
            continue
        expressions.append(
            functions.expr(f"try_cast(trim({column}) AS DOUBLE)").alias(column)
        )
    return raw.select(*expressions).orderBy(GEO_COLUMN, TIME_COLUMN)


def _compare_with_polars(
    input_path: str | Path, parquet_path: str | Path
) -> dict[str, Any]:
    """Compare every prepared value against the established Polars path."""
    import duckdb

    candidate = Path(parquet_path)
    parquet_glob = candidate / "*.parquet" if candidate.is_dir() else candidate
    escaped = str(parquet_glob).replace("'", "''")
    connection = duckdb.connect(database=":memory:")
    try:
        spark_frame = connection.execute(
            f"SELECT * FROM read_parquet('{escaped}') ORDER BY geo, time"
        ).fetchdf()
    finally:
        connection.close()

    polars_frame = load_dataset(input_path)
    polars_frame = polars_frame.sort_values(
        [GEO_COLUMN, TIME_COLUMN]
    ).reset_index(drop=True)
    spark_frame = spark_frame.loc[:, list(REQUIRED_COLUMNS)].reset_index(drop=True)
    polars_frame = polars_frame.loc[:, list(REQUIRED_COLUMNS)].reset_index(drop=True)
    polars_frame[TIME_COLUMN] = pd.to_datetime(polars_frame[TIME_COLUMN], errors="raise")
    spark_frame[TIME_COLUMN] = pd.to_datetime(spark_frame[TIME_COLUMN], errors="raise")

    try:
        assert_frame_equal(
            polars_frame,
            spark_frame,
            check_dtype=False,
            check_exact=False,
            rtol=1e-9,
            atol=1e-9,
        )
    except AssertionError as exc:
        raise ValueError(
            "Spark Parquet values differ from the existing Polars preparation path. "
            "The Spark output has not been promoted to the final output directory."
        ) from exc

    return {
        "matches_polars": True,
        "rows_compared": len(spark_frame),
        "columns_compared": len(REQUIRED_COLUMNS),
        "comparison": "Pandas frame equality; numeric tolerance rtol=1e-9, atol=1e-9",
    }


def run_spark_etl(
    input_path: str | Path,
    output_path: str | Path,
    *,
    spark: Any | None = None,
    master: str = "local[*]",
    overwrite: bool = True,
    expected_rows: int | None = EXPECTED_ROWS,
    expected_geographies: int | None = EXPECTED_GEOS,
    expected_weeks: int | None = EXPECTED_WEEKS,
) -> SparkETLResult:
    """Run typed Spark ETL, SQL validation, equivalence checks and bounded Pandas export."""
    SparkSession, _ = _spark_api()
    owns_session = spark is None
    if owns_session:
        spark = (
            SparkSession.builder.appName("MMM-Decision-Lab-PySpark-ETL")
            .master(master)
            .config("spark.sql.session.timeZone", "UTC")
            .config("spark.sql.shuffle.partitions", "8")
            .config("spark.ui.enabled", "false")
            .getOrCreate()
        )
        spark.sparkContext.setLogLevel("WARN")

    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and not overwrite:
        if owns_session:
            spark.stop()
        raise FileExistsError(f"Spark output already exists: {target}")

    staging = target.with_name(f"{target.name}.staging")
    if staging.exists():
        if staging.is_dir():
            shutil.rmtree(staging)
        else:
            staging.unlink()

    try:
        cleaned = _clean_source(spark, input_path)
        invalid_keys = cleaned.filter(
            cleaned[GEO_COLUMN].isNull()
            | (cleaned[GEO_COLUMN] == "")
            | cleaned[TIME_COLUMN].isNull()
        )
        if invalid_keys.limit(1).count():
            raise ValueError("Spark ETL found a missing or unparseable geo-week key.")

        duplicate_keys = (
            cleaned.groupBy(GEO_COLUMN, TIME_COLUMN)
            .count()
            .where("count > 1")
        )
        if duplicate_keys.limit(1).count():
            raise ValueError("Spark ETL found duplicate geo-week observations.")

        row_count = cleaned.count()
        (
            cleaned.coalesce(1)
            .write.mode("error")
            .option("compression", "snappy")
            .parquet(str(staging))
        )

        duckdb_report = validate_spark_parquet(
            staging,
            expected_rows=expected_rows,
            expected_geographies=expected_geographies,
            expected_weeks=expected_weeks,
        )
        polars_comparison = _compare_with_polars(input_path, staging)

        # Promote only after independent SQL and cross-engine checks pass.
        if target.exists():
            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink()
        staging.replace(target)

        model_frame = (
            spark.read.parquet(str(target))
            .orderBy(GEO_COLUMN, TIME_COLUMN)
            .toPandas()
        )
        model_frame[TIME_COLUMN] = pd.to_datetime(model_frame[TIME_COLUMN], errors="raise")
        report = {
            "engine": "PySpark",
            "spark_version": spark.version,
            "master": master if owns_session else "caller-managed SparkSession",
            "execution_scope": "single-machine local Spark session; no cluster execution claimed",
            "input_path": str(input_path),
            "output_path": str(target),
            "rows_written": row_count,
            "columns_written": list(REQUIRED_COLUMNS),
            "parquet_compression": "snappy",
            "duckdb_validation": duckdb_report,
            "polars_comparison": polars_comparison,
            "pandas_model_input_shape": list(model_frame.shape),
        }
        return SparkETLResult(frame=model_frame, report=report)
    except Exception:
        if staging.exists():
            if staging.is_dir():
                shutil.rmtree(staging)
            else:
                staging.unlink()
        raise
    finally:
        if owns_session:
            spark.stop()
