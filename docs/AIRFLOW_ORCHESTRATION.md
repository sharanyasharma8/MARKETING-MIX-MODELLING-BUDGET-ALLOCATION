# Airflow and Astronomer orchestration

## Scope

The Airflow workflow coordinates the existing, independently tested PySpark ETL path. It does not replace the existing CLI, Polars path, Spark transformations, DuckDB validation, or model implementation.

The DAG is defined in dags/mmm_spark_pipeline.py and runs four dependent tasks:

1. Verify the immutable source download against the Git blob SHA-1 already pinned by the project.
2. Run the existing PySpark ETL. Spark writes staged Parquet, DuckDB validates the data contract, and the Spark output is compared with the Polars preparation path before promotion.
3. Read the validated Parquet with DuckDB, re-check the modelling contract, and run the existing chronological OLS benchmark.
4. Write a run manifest that links the source identity, Spark report, quality checks, and baseline metrics.

Only small dictionaries and artifact paths pass between Airflow tasks through XCom. DataFrames and the Parquet dataset are not serialized into XCom.

The Bayesian Meridian fit, sensitivity matrix, and budget optimisation are intentionally not part of this routine DAG. Those are explicit, resource-intensive analytical workflows and retain their existing run controls and evidence requirements.

## Runtime

The Astro project uses:

- Astronomer Runtime 3.2 patch 1, pinned as `astrocrpublic.azurecr.io/runtime:3.2-1-python-3.12`.
- Apache Airflow 3.2 with Python 3.12. The Python variant is explicit because the Runtime 3.2 default is Python 3.13, while this project's package requires Python below 3.13.
- PySpark from the existing optional spark extra.
- Java 21 for the local Spark runtime.
- The Astro CLI for local development and execution.

The Dockerfile pins the Runtime patch and Python version. The Astro Runtime build consumes `packages.txt` and `requirements.txt`: the former installs Java 21, and the latter installs the project's runtime dependencies using the same version bounds declared in `pyproject.toml`. The Dockerfile copies the `mmm_decision_lab` source package into the DAG directory after the Runtime dependency-install step and adds that directory to `PYTHONPATH`. This avoids an editable install before the project source is present in the image and makes the package import path explicit for DAG parsing and task execution. The orchestration CI builds the actual Astro image and imports the package, DuckDB, Polars and PySpark as a smoke test. See the [Astro Runtime image reference](https://www.astronomer.io/docs/runtime/runtime-image-architecture) for image-tag conventions and supported Python variants.

## Run locally

Install Docker and the Astro CLI using the official Astronomer instructions. From the repository root:

    astro dev start

Open the local Airflow UI, find mmm_spark_pipeline, and trigger it manually. The DAG is intentionally manual by default because the source panel is pinned to an immutable revision; repeatedly processing the same snapshot on a timer would not make the data fresher.

To enable a recurring schedule, set the MMM_AIRFLOW_SCHEDULE environment variable before starting Astro. For example, in a POSIX shell:

    export MMM_AIRFLOW_SCHEDULE="@weekly"
    astro dev start

The setting is read when Airflow parses the DAG. Restart the local Astro environment after changing it. A recurring schedule reruns the same pinned snapshot unless the source revision is deliberately updated in the project.

Stop the local environment with:

    astro dev stop

## Outputs

For each DAG run, the project writes:

- Spark Parquet output under data/processed/airflow_spark/<run-id>/.
- Spark validation evidence, OLS metrics, predictions, coefficients, and the consolidated run manifest under artifacts/airflow/<run-id>/.

The run ID is sanitized before it is used in a local filesystem path. Manifest writes use a temporary file followed by an atomic rename. The source acquisition verifies the immutable blob before reuse, and the Spark ETL promotes its staging output only after its independent checks pass. Airflow retries a failed task twice with exponential backoff.

## Storage and execution boundary

The included Astro project is a reproducible local-development setup using Astro's LocalExecutor. Its task stages pass small metadata values through XCom and share the checked-out project workspace for the source CSV and Parquet artifacts.

A multi-worker Astronomer deployment must provide a durable shared filesystem for these paths or adapt the source and output locations to object storage. This repository does not provision cloud storage, Spark clusters, credentials, or remote compute. The existing Spark implementation uses a single-machine local master and the source contains 6,240 simulated geo-week rows; this demonstrates a real Spark ETL and orchestration workflow, not large-scale distributed execution or production campaign processing.
