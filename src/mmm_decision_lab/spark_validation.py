"""Independent DuckDB SQL validation for PySpark-written Parquet datasets."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import duckdb

from mmm_decision_lab.config import (
    CONTROL_COLUMNS,
    EXPECTED_GEOS,
    EXPECTED_ROWS,
    EXPECTED_WEEKS,
    KPI_COLUMN,
    MEDIA_COLUMNS,
    NON_MEDIA_TREATMENTS,
    ORGANIC_MEDIA_COLUMNS,
    POPULATION_COLUMN,
    REQUIRED_COLUMNS,
    REVENUE_PER_KPI_COLUMN,
    SPEND_COLUMNS,
    TIME_COLUMN,
)
from mmm_decision_lab.quality import DataQualityError


def _quote_identifier(name: str) -> str:
    """Quote a project-schema identifier for DuckDB SQL."""
    return '"' + name.replace('"', '""') + '"'


def _parquet_source(path: str | Path) -> str:
    """Return a safely quoted Parquet file or directory glob for DuckDB."""
    candidate = Path(path)
    if candidate.is_dir():
        parquet_path = candidate / "*.parquet"
    elif candidate.suffix.lower() == ".parquet":
        parquet_path = candidate
    else:
        parquet_path = candidate / "*.parquet"
    escaped = str(parquet_path).replace("'", "''")
    return f"read_parquet('{escaped}')"


def validate_spark_parquet(
    path: str | Path,
    *,
    expected_rows: int | None = EXPECTED_ROWS,
    expected_geographies: int | None = EXPECTED_GEOS,
    expected_weeks: int | None = EXPECTED_WEEKS,
) -> dict[str, Any]:
    """Validate Spark Parquet directly with DuckDB SQL, without repairing source data."""
    source = _parquet_source(path)
    connection = duckdb.connect(database=":memory:")
    try:
        actual_columns = connection.execute(
            f"DESCRIBE SELECT * FROM {source}"
        ).fetchdf()["column_name"].tolist()
        missing_columns = sorted(set(REQUIRED_COLUMNS) - set(actual_columns))
        unexpected_columns = sorted(set(actual_columns) - set(REQUIRED_COLUMNS))
        if missing_columns or unexpected_columns:
            raise DataQualityError(
                "Spark Parquet schema does not match the MMM data contract: "
                f"missing={missing_columns}, unexpected={unexpected_columns}."
            )

        numeric_columns = [
            KPI_COLUMN,
            REVENUE_PER_KPI_COLUMN,
            POPULATION_COLUMN,
            *MEDIA_COLUMNS,
            *SPEND_COLUMNS,
            *ORGANIC_MEDIA_COLUMNS,
            *CONTROL_COLUMNS,
            *NON_MEDIA_TREATMENTS,
        ]
        missing_cells_sql = " + ".join(
            f"CASE WHEN {_quote_identifier(column)} IS NULL THEN 1 ELSE 0 END"
            for column in REQUIRED_COLUMNS
        )
        non_finite_sql = " OR ".join(
            (
                f"TRY_CAST({_quote_identifier(column)} AS DOUBLE) IS NULL OR "
                f"NOT isfinite(TRY_CAST({_quote_identifier(column)} AS DOUBLE))"
            )
            for column in numeric_columns
        )
        nonnegative_columns = [
            KPI_COLUMN, *MEDIA_COLUMNS, *SPEND_COLUMNS, *ORGANIC_MEDIA_COLUMNS
        ]
        negative_sql = " OR ".join(
            f"TRY_CAST({_quote_identifier(column)} AS DOUBLE) < 0"
            for column in nonnegative_columns
        )
        positive_sql = (
            f"TRY_CAST({_quote_identifier(POPULATION_COLUMN)} AS DOUBLE) <= 0 OR "
            f"TRY_CAST({_quote_identifier(REVENUE_PER_KPI_COLUMN)} AS DOUBLE) <= 0"
        )

        scalar = connection.execute(
            f"""
            SELECT
                COUNT(*) AS rows,
                COUNT(DISTINCT {_quote_identifier('geo')}) AS geographies,
                COUNT(DISTINCT CAST({_quote_identifier(TIME_COLUMN)} AS DATE)) AS weeks,
                MIN(CAST({_quote_identifier(TIME_COLUMN)} AS DATE)) AS start_date,
                MAX(CAST({_quote_identifier(TIME_COLUMN)} AS DATE)) AS end_date,
                COALESCE(SUM({missing_cells_sql}), 0) AS missing_values,
                COUNT(*) FILTER (WHERE {non_finite_sql}) AS invalid_numeric_rows,
                COUNT(*) FILTER (WHERE {negative_sql}) AS negative_media_or_kpi_rows,
                COUNT(*) FILTER (WHERE {positive_sql}) AS invalid_positive_domain_rows
            FROM {source}
            """
        ).fetchone()

        duplicate_geo_weeks = connection.execute(
            f"""
            SELECT COUNT(*)
            FROM (
                SELECT geo, {_quote_identifier(TIME_COLUMN)}
                FROM {source}
                GROUP BY geo, {_quote_identifier(TIME_COLUMN)}
                HAVING COUNT(*) > 1
            )
            """
        ).fetchone()[0]

        non_weekly_gaps = connection.execute(
            f"""
            WITH distinct_weeks AS (
                SELECT DISTINCT CAST({_quote_identifier(TIME_COLUMN)} AS DATE) AS week_start
                FROM {source}
            ),
            gaps AS (
                SELECT
                    date_diff(
                        'day',
                        LAG(week_start) OVER (ORDER BY week_start),
                        week_start
                    ) AS day_gap
                FROM distinct_weeks
            )
            SELECT COUNT(*) FILTER (WHERE day_gap <> 7)
            FROM gaps
            """
        ).fetchone()[0] or 0

        unbalanced_geographies = connection.execute(
            f"""
            SELECT COUNT(*)
            FROM (
                SELECT geo
                FROM {source}
                GROUP BY geo
                HAVING COUNT(DISTINCT {_quote_identifier(TIME_COLUMN)}) <>
                    (SELECT COUNT(DISTINCT {_quote_identifier(TIME_COLUMN)}) FROM {source})
            )
            """
        ).fetchone()[0]

        variation_columns = [*MEDIA_COLUMNS, *SPEND_COLUMNS]
        variation_sql = ", ".join(
            f"COUNT(DISTINCT {_quote_identifier(column)}) > 1 AS {_quote_identifier(column)}"
            for column in variation_columns
        )
        variation_row = connection.execute(
            f"SELECT {variation_sql} FROM {source}"
        ).fetchone()
        channel_variation = {
            column: bool(value)
            for column, value in zip(variation_columns, variation_row, strict=True)
        }
    finally:
        connection.close()

    rows = int(scalar[0])
    geographies = int(scalar[1])
    weeks = int(scalar[2])
    expected_shape = (
        (expected_rows is None or rows == expected_rows)
        and (expected_geographies is None or geographies == expected_geographies)
        and (expected_weeks is None or weeks == expected_weeks)
    )
    checks = {
        "required_schema": actual_columns == list(REQUIRED_COLUMNS),
        "expected_panel_shape": expected_shape,
        "unique_geo_week": duplicate_geo_weeks == 0,
        "no_required_missingness": int(scalar[5]) == 0,
        "finite_numeric_fields": int(scalar[6]) == 0,
        "nonnegative_kpi_and_media": int(scalar[7]) == 0,
        "positive_population_and_revenue_per_kpi": int(scalar[8]) == 0,
        "consecutive_weekly_dates": int(non_weekly_gaps) == 0,
        "balanced_panel": int(unbalanced_geographies) == 0,
        "paid_media_variation": all(channel_variation.values()),
    }
    fatal_checks = {
        name: passed for name, passed in checks.items() if name != "paid_media_variation"
    }
    failed = [name for name, passed in fatal_checks.items() if not passed]
    if failed:
        raise DataQualityError(
            "Spark Parquet failed DuckDB SQL quality checks: "
            f"{failed}; checks={checks}; rows={rows}; "
            f"geographies={geographies}; weeks={weeks}"
        )

    constant_channels = [
        name for name, varies in channel_variation.items() if not varies
    ]
    warnings = (
        [f"No within-sample variation in channels: {constant_channels}"]
        if constant_channels
        else []
    )
    return {
        "rows": rows,
        "geographies": geographies,
        "weeks": weeks,
        "start_date": str(scalar[3]),
        "end_date": str(scalar[4]),
        "missing_values": int(scalar[5]),
        "invalid_numeric_rows": int(scalar[6]),
        "negative_media_or_kpi_rows": int(scalar[7]),
        "invalid_positive_domain_rows": int(scalar[8]),
        "duplicate_geo_weeks": int(duplicate_geo_weeks),
        "non_weekly_gaps": int(non_weekly_gaps),
        "unbalanced_geographies": int(unbalanced_geographies),
        "channel_variation": channel_variation,
        "checks": checks,
        "warnings": warnings,
        "sql_engine": f"DuckDB {duckdb.__version__}",
    }
