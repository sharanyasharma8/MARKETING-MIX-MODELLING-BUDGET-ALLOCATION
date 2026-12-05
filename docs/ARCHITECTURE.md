# Architecture

## Design goals

1. Reproducibility: immutable dataset revision, Git blob verification, pinned framework versions, fixed random seed and run manifest.
2. Statistical defensibility: retain geo-time structure, fit one primary Bayesian MMM, compare with a transparent predictive benchmark and record uncertainty/diagnostics.
3. Understandability: each component has one clear purpose; avoid services, databases or dashboards not required by this analytical workflow.
4. Boundary clarity: preprocessing is shared; EDA, OLS and Meridian consume the same quality-checked panel.

## Data flow

1. The acquisition module downloads from an immutable Google Meridian commit and validates its Git blob SHA-1 before accepting the raw file.
2. Polars scans the CSV lazily, drops the upstream export-index field, parses time, orders geography-week rows and writes an optional Zstandard-compressed Parquet cache.
3. The typed Polars result is converted once to Pandas. This is the deliberate interoperability boundary required by Meridian's DataFrameInputDataBuilder and statsmodels.
4. DuckDB registers the shared panel and executes SQL checks for missingness, non-finite values, negative KPI/media, invalid population/revenue-per-KPI, duplicate geo-week keys, weekly continuity, panel balance and channel variation.
5. The EDA module produces paid-channel spend/exposure summaries, zero-spend percentages, geography coverage, Pearson correlation matrices and high-correlation investigation flags. These are descriptive, not causal or automatic feature-selection rules.
6. The OLS benchmark fits a per-capita fixed-effects regression with a chronological holdout.
7. Meridian builds the geo-level Bayesian model with the shared media, controls, population and promotion fields. Meridian performs adstock, saturation, posterior sampling, diagnostics, response analysis and optimization.
8. HTML, CSV, JSON and serialized-model artifacts are written under artifacts/.
9. The independent identifiability module consumes the validated panel and a pinned model-run manifest, restricts calculations to training weeks, and emits channel variation, co-movement and design-matrix diagnostics without refitting Meridian.

## Shared data contract

- Grain: one row per geo × time.
- Frequency: weekly; dates are consecutive with seven-day increments.
- KPI: conversions (non-revenue KPI).
- Revenue scaling: revenue per conversion.
- Population: positive and geography-specific.
- Paid media: five impression and corresponding spend fields.
- Organic media: one organic impression series.
- Controls: competitor-sales and sentiment.
- Non-media treatment: promotion.

## Technology decisions

| Technology | Responsibility | Rationale |
|---|---|---|
| Polars 2.2.0 | Lazy CSV ingestion, time typing, sorting and Parquet cache | Columnar analytical ETL not otherwise present in the inspected repository manifests |
| DuckDB 2.0.1 | In-process SQL data-quality gates | Demonstrates SQL analytics without provisioning a database service |
| Pandas | Interoperability boundary | Required by Meridian DataFrame builder and used by statsmodels |
| statsmodels | OLS benchmark | Transparent coefficients and geography-clustered covariance |
| Google Meridian 2.2.2 | Sole primary MMM | Geo-level Bayesian MMM, adstock, saturation, diagnostics and budget optimization |
| pytest / Ruff / GitHub Actions | Quality gates | Fast, repeatable repository checks |

No API server, frontend, Redis queue, external database, Spark cluster or model registry is required for this single-user analytical project.

## Execution boundary

Fast CI runs lint, data-contract tests and baseline smoke tests. It also runs the real source data validation, EDA profiles and OLS baseline. It does not sample a large Bayesian posterior. The full model is a separately invoked CLI operation whose settings, seed, package versions and holdout dates are recorded in the run manifest.


## Governance and stakeholder communication

The post-fit governance module evaluates artifact completeness, data quality, immutable provenance, holdout/optimizer separation, sampling profile, model health, diagnostics, allocation exports and sensitivity evidence. It writes severity-based findings; incomplete or missing evidence is not silently promoted to a pass. The stakeholder reporting module renders the recorded results as self-contained HTML and labels unavailable analyses explicitly. These automated checks do not approve real campaign decisions.
