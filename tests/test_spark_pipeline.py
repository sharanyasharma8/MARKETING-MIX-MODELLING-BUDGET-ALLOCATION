from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from mmm_decision_lab.quality import DataQualityError
from mmm_decision_lab.spark_etl import run_spark_etl


@pytest.fixture(scope="module")
def spark_session():
    pytest.importorskip("pyspark")
    from pyspark.sql import SparkSession

    session = (
        SparkSession.builder.master("local[2]")
        .appName("MMM-Spark-ETL-Tests")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "2")
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )
    session.sparkContext.setLogLevel("ERROR")
    yield session
    session.stop()


def _write_source(frame: pd.DataFrame, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=True)
    return path


def test_spark_etl_writes_validated_parquet_and_matches_polars(
    panel: pd.DataFrame, tmp_path: Path, spark_session
) -> None:
    source = _write_source(panel, tmp_path / "raw" / "panel.csv")
    output = tmp_path / "processed" / "spark_panel"
    result = run_spark_etl(
        source,
        output,
        spark=spark_session,
        expected_rows=len(panel),
        expected_geographies=panel["geo"].nunique(),
        expected_weeks=panel["time"].nunique(),
    )

    assert output.is_dir()
    assert list(output.glob("*.parquet"))
    assert result.frame.shape == panel.shape
    assert result.report["duckdb_validation"]["checks"]["unique_geo_week"] is True
    assert result.report["duckdb_validation"]["checks"]["no_required_missingness"] is True
    assert result.report["polars_comparison"]["matches_polars"] is True
    assert result.report["execution_scope"].startswith("single-machine local")


def test_spark_etl_does_not_impute_missing_spend(
    panel: pd.DataFrame, tmp_path: Path, spark_session
) -> None:
    invalid = panel.copy()
    invalid.loc[invalid.index[0], "Channel0_spend"] = float("nan")
    source = _write_source(invalid, tmp_path / "raw" / "missing-spend.csv")
    output = tmp_path / "processed" / "invalid_panel"

    with pytest.raises(DataQualityError, match="no_required_missingness"):
        run_spark_etl(
            source,
            output,
            spark=spark_session,
            expected_rows=len(invalid),
            expected_geographies=invalid["geo"].nunique(),
            expected_weeks=invalid["time"].nunique(),
        )

    assert not output.exists()
    assert not output.with_name(f"{output.name}.staging").exists()
