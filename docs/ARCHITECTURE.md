# Architecture

## Design goals

1. Reproducibility: immutable dataset revision, Git blob verification, pinned framework versions, fixed random seed and run manifest.
2. Statistical defensibility: retain geo-time structure, fit one primary Bayesian MMM, compare with a transparent predictive benchmark and record uncertainty/diagnostics.
3. Understandability: each component has one clear purpose; avoid services, databases or dashboards not required for this analytical workflow.
4. Boundary clarity: both ETL engines emit the same typed geo-week contract; EDA, OLS and Meridian consume the same quality-checked panel.

## Data flow

1. The acquisition module downloads from an immutable Google Meridian commit and validates its Git blob SHA-1 before accepting the raw file.
2. The default Polars path scans the CSV lazily, drops the upstream export-index field, parses time, orders geo-week rows and writes an optional Zstandard-compressed Parquet cache.
3. The optional PySpark path reads the same checksum-verified CSV, removes only the leading export-index field, casts the geo key, weekly timestamp and numeric features, checks key validity and duplicate geo-week keys, and writes a typed Parquet dataset through a staging directory. It does not fill missing metrics with zero or silently remove rows.
4. DuckDB independently reads the Spark-written Parquet files and checks schema, expected panel dimensions, missingness, finite numeric values, nonnegative KPI/media inputs, positive population/revenue-per-KPI, duplicate keys, weekly continuity, panel balance and paid-media variation. The Spark output is also compared against the existing Polars preparation path before it is promoted.
5. Either ETL path converts the small, validated 6,240-row panel once to Pandas. This is the deliberate interoperability boundary required by Meridian's DataFrameInputDataBuilder and statsmodels.
6. The existing DuckDB validate_panel contract is then run on the shared Pandas frame, independently of the selected ETL engine.
7. The EDA module produces paid-channel spend/exposure summaries, zero-spend percentages, geography coverage, Pearson correlation matrices and high-correlation investigation flags. These are descriptive, not causal or automatic feature-selection rules.
8. The OLS benchmark fits a per-capita fixed-effects regression with a chronological holdout.
9. Meridian builds the geo-level Bayesian model with the shared media, controls, population and promotion fields. Meridian performs adstock, saturation, posterior sampling, diagnostics, response analysis and optimization.
10. HTML, CSV, JSON and serialized-model artifacts are written under artifacts/.
11. The independent identifiability module consumes the validated panel and a pinned model-run manifest, restricts calculations to training weeks, and emits channel variation, co-movement and design-matrix diagnostics without refitting Meridian.

## Shared data contract

- Grain: one row per geo × time.
- Frequency: weekly; dates are consecutive with seven-day increments.
- KPI: conversions (non-revenue KPI).
- Revenue scaling: revenue per conversion.
- Population: positive and geography-specific.
- Paid media: five impression and corresponding spend fields (Channel0 through Channel4).
- Organic media: one organic impression series.
- Controls: competitor-sales and sentiment.
- Non-media treatment: promotion.
- Source export index: dropped by both ETL paths; never treated as a model feature.

## Technology decisions

| Technology | Responsibility | Rationale |
|---|---|---|
| Polars 2.2.0 | Default lazy CSV ingestion, time typing and Parquet cache | Lightweight columnar path retained for backward-compatible runs |
| PySpark 4.3.0 (optional) | Typed local DataFrame ETL and Parquet materialization | Demonstrates Spark DataFrame transformations and an interchangeable ETL engine without claiming cluster-scale execution |
| DuckDB 2.0.1 | In-process SQL data-quality gates | Independently audits Spark Parquet output without provisioning a database service |
| Pandas | Interoperability boundary | Required by Meridian DataFrame builder and used by statsmodels |
| statsmodels | OLS benchmark | Transparent coefficients and geography-clustered covariance |
| Google Meridian 2.2.2 | Sole primary MMM | Geo-level Bayesian MMM, adstock, saturation, diagnostics and budget optimization |
| pytest / Ruff / GitHub Actions | Quality gates | Fast, repeatable repository checks, including a Java-backed local Spark integration job |

The normal Polars path does not require Java. The optional Spark path requires Java 17 or later and runs with a local Spark master (local[*]) in this project. The source has 6,240 simulated geo-week rows, so this implementation demonstrates PySpark competence and data-contract discipline; it does not claim large-scale distributed processing, a production cluster, or measured performance gains.

## Execution boundary

Fast CI runs lint, data-contract tests and baseline smoke tests. It also runs the real source data validation, EDA profiles and OLS baseline. A separate CI job installs the pinned optional PySpark extra, runs local Spark integration tests and validates the actual pinned panel through the Spark-to-Parquet-to-DuckDB route. Neither CI job samples a large Bayesian posterior. The full model is a separately invoked CLI operation whose settings, seed, package versions and holdout dates are recorded in the run manifest.

## Governance and stakeholder communication

The post-fit governance module evaluates artifact completeness, data quality, immutable provenance, holdout/optimizer separation, sampling profile, model health, diagnostics, allocation exports and sensitivity evidence. It writes severity-based findings; incomplete or missing evidence is not silently promoted to a pass. The stakeholder reporting module renders the recorded results as self-contained HTML and labels unavailable analyses explicitly. These automated checks do not approve real campaign decisions.
