# Optional PySpark ETL

## Purpose and boundaries

The optional Spark path adds a genuine DataFrame ETL implementation to the existing MMM workflow. It is not a separate notebook or a rewrite of the Meridian model. The default Polars path remains available and remains the default CLI engine.

This project uses the pinned Google Meridian simulated panel: 6,240 rows, 40 geographies, 156 weekly periods, five paid-media channels, one organic-media input, two controls, one promotion field and the conversions outcome. That is a compact panel suitable for testing a working local Spark ETL pipeline; it is not evidence of large-scale distributed processing.

## Runtime

- Python 3.11 or later, subject to the project's Python version constraint.
- PySpark 4.3.0, pinned as the optional spark extra in pyproject.toml.
- Java 17 or later, available on PATH or through JAVA_HOME.
- DuckDB and Polars are existing project dependencies.

Install the Spark extra with:

    python -m pip install -e ".[spark,dev]"

For the full Meridian workflow as well:

    python -m pip install -e ".[mmm,spark,dev]"

Check Java before running:

    java -version

## Run it

Prepare and validate the panel with Spark:

    mmm-lab validate --engine spark

Run the existing OLS and Meridian workflow with Spark-prepared input:

    mmm-lab run --engine spark --profile standard

The output directory can be changed with the spark-output option. The default is data/processed/spark_panel. Generated raw and processed data remain ignored by Git.

## Processing contract

1. The existing acquisition code downloads the same immutable Google Meridian CSV and verifies its Git blob SHA-1 before ETL begins.
2. Spark reads the CSV as strings, drops only the leading export row-index column, requires all configured MMM fields, parses time as a timestamp and casts model metrics to double.
3. The ETL sorts by geo and time and fails on missing/unparseable keys or duplicate geo-week keys. It does not fill missing values with zero, silently remove observations, or rewrite KPI/media values.
4. Spark writes a Snappy-compressed Parquet dataset to a staging directory. The compact panel is coalesced to one output file to keep the local artifact simple.
5. DuckDB reads the written Parquet directly and checks the exact schema, 6,240 rows, 40 geographies, 156 weeks, completeness, finite numeric fields, nonnegative KPI/media inputs, positive population/revenue-per-KPI, duplicate keys, weekly continuity, balance and channel variation.
6. The Spark Parquet values are compared with the existing Polars preparation output before the staging dataset is promoted. Any failed SQL check or cross-engine comparison prevents promotion.
7. The validated Parquet is read with Spark and collected once to Pandas. Meridian's existing DataFrameInputDataBuilder receives the same configured source columns. The existing model, holdouts, adstock, Hill saturation, diagnostics, ROI/mROI analysis and optimization remain unchanged.

## Execution claims

Spark runs with a local master (local[*]) on one machine. The project does not claim cluster execution, distributed performance gains, or production-scale capacity. Geometric adstock and Hill saturation remain in Meridian rather than being duplicated in ETL.
