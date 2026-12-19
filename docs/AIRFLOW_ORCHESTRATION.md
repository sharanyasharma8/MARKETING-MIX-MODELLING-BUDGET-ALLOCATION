# Airflow and Astronomer orchestration

## Overview

The Airflow DAG coordinates the repository's existing PySpark ETL and chronological OLS benchmark. It reuses the project modules instead of introducing a second data-preparation implementation.

The DAG, `mmm_spark_pipeline`, contains four tasks:

```mermaid
flowchart TD
    A["verify_source"] --> B["run_spark_etl"]
    B --> C["run_chronological_baseline"]
    A --> D["write_run_manifest"]
    B --> D
    C --> D
```

| Task | Responsibility |
|---|---|
| `verify_source` | Download the pinned source CSV and verify its Git blob SHA-1. |
| `run_spark_etl` | Run the existing PySpark transformations, write staged Parquet, validate it with DuckDB, compare it with the Polars output, and promote it only after the checks pass. |
| `run_chronological_baseline` | Read the validated Parquet with DuckDB, re-check the modelling contract, and run the existing 13-week chronological OLS benchmark. |
| `write_run_manifest` | Write a run-level record of source identity, ETL checks, quality results and benchmark metrics. |

Only small metadata dictionaries and file paths pass between tasks through XCom. DataFrames and Parquet data are kept on the filesystem.

Bayesian Meridian sampling, sensitivity analysis and budget optimisation remain separate, explicitly invoked workflows. The routine DAG does not refit the Bayesian model.

## Runtime

The Astro project uses:

- Astronomer Runtime `3.2-1` with the Python 3.12 image variant.
- Airflow 3.x. The DAG validation workflow tests against Apache Airflow 3.2.2.
- PySpark 4.3.0.
- Java 21 in the Astro container.
- The Astro CLI for local development.

The explicit Python 3.12 image matches the package's `requires-python = ">=3.11,<3.13"` constraint. The Astro build installs OS packages from `packages.txt` and Python dependencies from `requirements.txt`. Those Python requirements mirror the core dependencies and Spark extra in `pyproject.toml`; keep the two declarations aligned when changing runtime dependencies.

The Dockerfile copies `src/mmm_decision_lab` into the project root, outside the Airflow DAG-discovery directory, and adds the project root to `PYTHONPATH`. This happens after the Runtime image's dependency-install hook, avoiding an editable install before the project source is present and preventing Airflow from treating package modules as DAG files. CI builds the image, checks the project package and Spark imports, and parses the DAG using the Airflow version bundled in the image.

## Run locally

Install Docker and the [Astro CLI](https://www.astronomer.io/docs/astro/cli/install-cli), then run these commands from the repository root:

```bash
astro dev start
```

Open the local Airflow UI at `http://localhost:8080`, find `mmm_spark_pipeline`, and trigger it manually. The DAG has no recurring schedule by default: the source dataset is pinned to an immutable revision, so repeatedly processing it on a timer does not provide fresher data.

Useful local commands:

```bash
astro dev logs
astro dev stop
```

A recurring schedule can be configured with the `MMM_AIRFLOW_SCHEDULE` environment variable. The setting is read when Airflow parses the DAG, so restart the local Astro environment after changing it. A recurring schedule still processes the same pinned source snapshot until the project's source revision is deliberately updated.

## Outputs

Each run uses its sanitized Airflow run ID to create its own output directory:

- Parquet data: `data/processed/airflow_spark/<run-id>/`
- ETL report, baseline metrics, predictions, coefficients and manifest: `artifacts/airflow/<run-id>/`

The manifest is written through a temporary file and atomic rename. Airflow retries a failed task twice with exponential backoff. The Spark ETL keeps its own staging and validation checks; failed validation prevents promotion of the staged dataset.

## Execution and storage boundaries

The included Astro project is intended for local development with Astro's LocalExecutor. The tasks share the local project workspace for the source CSV, Parquet files and run artifacts.

A multi-worker Astronomer deployment needs durable shared storage for those paths or an object-storage implementation. This repository does not provision cloud storage, credentials, remote workers or a Spark cluster. Spark runs with a single-machine `local[*]` master over the 6,240-row simulated panel. This demonstrates a working Spark ETL and Airflow orchestration path, not distributed cluster processing or production campaign operations.

The CI workflow validates the Docker image, imports, DAG parsing, task dependencies and retry configuration. It does not start a local Astro deployment or deploy to an Astronomer account; those deployment steps have not been represented as completed.
