"""DuckDB SQL-based quality checks for the geo-week modelling contract."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import duckdb
import pandas as pd

from mmm_decision_lab.config import (
    CONTROL_COLUMNS,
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


class DataQualityError(ValueError):
    """Raised when a dataset violates the agreed modelling data contract."""


@dataclass(frozen=True)
class DataQualityReport:
    rows: int
    geographies: int
    weeks: int
    start_date: str
    end_date: str
    missing_values: int
    duplicate_geo_weeks: int
    non_weekly_gaps: int
    sql_engine: str
    checks: dict[str, bool]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _quote_identifier(name: str) -> str:
    """Quote a known project-schema identifier for DuckDB SQL."""
    return '"' + name.replace('"', '""') + '"'


def _sql_audit(frame: pd.DataFrame) -> dict[str, Any]:
    """Run data-integrity and variation checks using DuckDB SQL."""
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
    nonnegative_columns = [KPI_COLUMN, *MEDIA_COLUMNS, *SPEND_COLUMNS, *ORGANIC_MEDIA_COLUMNS]
    negative_sql = " OR ".join(
        f"TRY_CAST({_quote_identifier(column)} AS DOUBLE) < 0"
        for column in nonnegative_columns
    )
    positive_sql = (
        f"TRY_CAST({_quote_identifier(POPULATION_COLUMN)} AS DOUBLE) <= 0 OR "
        f"TRY_CAST({_quote_identifier(REVENUE_PER_KPI_COLUMN)} AS DOUBLE) <= 0"
    )

    connection = duckdb.connect(database=":memory:")
    try:
        connection.register("panel_input", frame)
        scalar = connection.execute(
            f"""
            SELECT
                COUNT(*) AS rows,
                COUNT(DISTINCT {_quote_identifier('geo')}) AS geographies,
                COUNT(DISTINCT CAST({_quote_identifier(TIME_COLUMN)} AS DATE)) AS weeks,
                COALESCE(SUM({missing_cells_sql}), 0) AS missing_values,
                COUNT(*) FILTER (WHERE {non_finite_sql}) AS invalid_numeric_rows,
                COUNT(*) FILTER (WHERE {negative_sql}) AS negative_media_or_kpi_rows,
                COUNT(*) FILTER (WHERE {positive_sql}) AS invalid_positive_domain_rows
            FROM panel_input
            """
        ).fetchone()

        duplicate_geo_weeks = connection.execute(
            """
            SELECT COUNT(*)
            FROM (
                SELECT geo, time
                FROM panel_input
                GROUP BY geo, time
                HAVING COUNT(*) > 1
            )
            """
        ).fetchone()[0]

        non_weekly_gaps = connection.execute(
            """
            WITH distinct_weeks AS (
                SELECT DISTINCT CAST(time AS DATE) AS week_start
                FROM panel_input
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
            """
            SELECT COUNT(*)
            FROM (
                SELECT geo
                FROM panel_input
                GROUP BY geo
                HAVING COUNT(DISTINCT time) <> (
                    SELECT COUNT(DISTINCT time) FROM panel_input
                )
            )
            """
        ).fetchone()[0]

        columns = [*MEDIA_COLUMNS, *SPEND_COLUMNS]
        variation_sql = ", ".join(
            f"COUNT(DISTINCT {_quote_identifier(column)}) > 1 AS {_quote_identifier(column)}"
            for column in columns
        )
        variation_row = connection.execute(
            f"SELECT {variation_sql} FROM panel_input"
        ).fetchone()
        variation = {
            column: bool(value)
            for column, value in zip(columns, variation_row, strict=True)
        }
    finally:
        connection.close()

    return {
        "rows": int(scalar[0]),
        "geographies": int(scalar[1]),
        "weeks": int(scalar[2]),
        "missing_values": int(scalar[3]),
        "invalid_numeric_rows": int(scalar[4]),
        "negative_media_or_kpi_rows": int(scalar[5]),
        "invalid_positive_domain_rows": int(scalar[6]),
        "duplicate_geo_weeks": int(duplicate_geo_weeks),
        "non_weekly_gaps": int(non_weekly_gaps),
        "unbalanced_geographies": int(unbalanced_geographies),
        "channel_variation": variation,
    }


def validate_panel(frame: pd.DataFrame) -> DataQualityReport:
    """Validate schema and panel structure without silently imputing or repairing data."""
    missing_columns = sorted(set(REQUIRED_COLUMNS) - set(frame.columns))
    if missing_columns:
        raise DataQualityError(f"Missing required columns: {missing_columns}")
    if frame.empty:
        raise DataQualityError("Dataset is empty.")

    data = frame.copy()
    data[TIME_COLUMN] = pd.to_datetime(data[TIME_COLUMN], errors="coerce")
    if data[["geo", TIME_COLUMN]].isna().any().any():
        raise DataQualityError("Geo and time keys must be present and parseable.")

    audit = _sql_audit(data)
    checks = {
        "required_schema": True,
        "unique_geo_week": audit["duplicate_geo_weeks"] == 0,
        "no_required_missingness": audit["missing_values"] == 0,
        "finite_numeric_fields": audit["invalid_numeric_rows"] == 0,
        "nonnegative_kpi_and_media": audit["negative_media_or_kpi_rows"] == 0,
        "positive_population_and_revenue_per_kpi": audit["invalid_positive_domain_rows"] == 0,
        "consecutive_weekly_dates": audit["non_weekly_gaps"] == 0,
        "balanced_panel": audit["unbalanced_geographies"] == 0,
        "paid_media_variation": all(audit["channel_variation"].values()),
    }

    warnings: list[str] = []
    constant_channels = [
        column for column, varies in audit["channel_variation"].items() if not varies
    ]
    if constant_channels:
        warnings.append(f"No within-sample variation in channels: {constant_channels}")

    fatal_checks = {name: passed for name, passed in checks.items() if name != "paid_media_variation"}
    failed = [name for name, passed in fatal_checks.items() if not passed]
    if failed:
        raise DataQualityError(f"Panel failed DuckDB SQL quality checks: {failed}; audit={audit}")

    dates = pd.to_datetime(data[TIME_COLUMN])
    return DataQualityReport(
        rows=audit["rows"],
        geographies=audit["geographies"],
        weeks=audit["weeks"],
        start_date=dates.min().date().isoformat(),
        end_date=dates.max().date().isoformat(),
        missing_values=audit["missing_values"],
        duplicate_geo_weeks=audit["duplicate_geo_weeks"],
        non_weekly_gaps=audit["non_weekly_gaps"],
        sql_engine=f"DuckDB {duckdb.__version__}",
        checks=checks,
        warnings=tuple(warnings),
    )
