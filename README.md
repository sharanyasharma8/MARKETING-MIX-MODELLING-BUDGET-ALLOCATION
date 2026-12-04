# MMM Decision Lab — Marketing Mix Modelling & Budget Allocation

[![CI](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/workflows/ci.yml/badge.svg)](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/workflows/ci.yml)

A reproducible, research-informed **geo-level Marketing Mix Modelling (MMM)** project built around Google's open-source **Meridian** framework. It demonstrates the workflow from data acquisition and quality checks to exploratory analysis, a transparent regression benchmark, Bayesian MMM diagnostics, channel contribution and ROI analysis, response curves and constrained budget allocation.

> **Educational portfolio project.** This repository is independent of American Express. It uses Google's simulated data, not AmEx data, marketing spend, customers, experiments or internal systems. Results are methodological demonstrations, not findings about AmEx or any real advertiser.

## Role alignment

| Analyst, MMM Decision Sciences responsibility | Project evidence |
|---|---|
| Data preparation / feature engineering | Pinned source, Polars lazy ingestion, typed Parquet staging, DuckDB SQL data-quality gates |
| Model development | Bayesian geo-level MMM, geometric adstock, Hill saturation, ROI prior type, controls and organic media |
| Validation / diagnostics | Chronological holdout, transparent OLS benchmark, convergence and health checks, prior/posterior analysis |
| Marketing effectiveness | Contribution, incremental KPI/revenue, ROI/ROAS, marginal ROI and response curves |
| Budget allocation | Fixed-budget optimization constrained around historical channel allocations |
| Automation / governance | CLI, run manifest, reproducible artifacts, model card, causal assumptions and CI |
| Communication | HTML diagnostics, channel-level CSVs, JSON run evidence and decision-focused documentation |

## Architecture

Pinned simulated CSV (immutable commit + Git blob verification)
→ Polars lazy scan, schema normalization and geo-week ordering
→ typed Parquet cache
→ Pandas interoperability boundary
→ DuckDB SQL data-quality checks
→ channel spend / exposure / geo profiling and correlation diagnostics
→ chronological OLS benchmark
→ Google Meridian 2.2.2 geo-level Bayesian MMM
→ convergence, model health and predictive diagnostics
→ channel contribution, ROI/mROI, response curves and constrained budget optimization
→ HTML, CSV, JSON and serialized-model artifacts

Technologies have distinct responsibilities:
- **Polars 2.2.0:** lazy, columnar CSV preparation and typed Parquet staging.
- **DuckDB 2.0.1:** in-process SQL checks for duplicates, missingness, finite values, weekly gaps, panel balance and channel variation.
- **Google Meridian 2.2.2:** the sole primary MMM engine.
- **statsmodels:** transparent fixed-effects OLS benchmark.
- **Pandas:** one explicit interoperability boundary because Meridian's DataFrame input builder and the benchmark use Pandas.

The new Polars and DuckDB components add analytical ETL and SQL capability not present in the package manifests inspected in the other portfolio repositories. They do not add another application server or deployed database service.

## Dataset and provenance

Source: [Google Meridian simulated geo-level data](https://github.com/google/meridian/blob/4229a279581b11ee09ad6f616324f90778480a25/meridian/data/simulated_data/csv/geo_all_channels.csv).

- Source repository: google/meridian
- Immutable source commit: 4229a279581b11ee09ad6f616324f90778480a25
- Source commit date: 9 May 2025
- Source Git blob SHA-1: 855e25fe5f76cc895d458f456f7a1d45ba5d87b8
- Source repository licence: Apache-2.0 ([licence](https://github.com/google/meridian/blob/4229a279581b11ee09ad6f616324f90778480a25/LICENSE))

The inspected CSV contains **6,240 rows, 40 geographies and 156 consecutive weekly periods** from 25 January 2021 to 15 January 2024. It has five paid-media channels (impressions and spend), one organic-media series, conversions, revenue per conversion, population, two continuous controls and promotion. DuckDB re-checks the structure at runtime.

The raw CSV is downloaded at runtime and checksum-verified. Polars creates a local Parquet cache. Both are excluded from Git. The dataset is simulated: geographies are not real markets, and monetary-looking values must not be presented as actual currency or advertiser results.

## Installation

Meridian's published installation guidance specifies Python 3.11 or 3.12. Use one of those versions.

    python -m venv .venv
    source .venv/bin/activate
    # Windows PowerShell: .venv\Scripts\Activate.ps1
    python -m pip install --upgrade pip
    python -m pip install -e ".[mmm,dev]"

## Run the pipeline

Download the pinned source, prepare Parquet, run DuckDB checks and produce EDA outputs:

    mmm-lab validate

Run only the transparent OLS benchmark with a chronological holdout:

    mmm-lab run --baseline-only

Run the complete Bayesian MMM and constrained allocation:

    mmm-lab run --profile standard

Standard sampling uses four chains, 1,000 adaptation iterations, 500 burn-in iterations and 1,000 retained draws per chain, plus 500 prior draws. The fixed seed and settings are recorded in the run manifest. Bayesian sampling may require substantial compute and memory. Google's public getting-started example reports roughly 25 minutes on a T4 GPU for its 10-chain example; CPU execution may take longer.

A smoke profile exists only for plumbing checks. Its posterior estimates are marked not decision-grade and must not be used to support channel or budget recommendations.

The default optimizer preserves the historical total paid-media budget and constrains each paid channel to 70%–130% of its historical allocation. The optimization window ends before the final holdout, so the reserved evaluation period is not used to set the recommended mix. This is an explicit extrapolation guardrail, not proof that every feasible spend point is supported by data.


### Bayesian model workflow

The separate **Meridian model fit** workflow runs a short smoke-profile posterior after changes to the model pipeline. To run the full four-chain standard profile, open GitHub Actions → Meridian model fit → Run workflow and select `standard`. The full run is compute-intensive and its health/convergence outputs must be reviewed before interpreting ROI or allocation. Workflow artifacts contain the generated HTML, CSV, JSON and serialized model files.

## Outputs

Files are written under artifacts/ (ignored by Git):

- data quality report and run manifest (JSON)
- channel spend/exposure profile, geo coverage and correlation matrices (CSV/JSON)
- OLS metrics, chronological predictions and coefficients (CSV/JSON)
- Meridian model health card, R-hat, prior/posterior and model-fit diagnostics (HTML)
- predictive accuracy and channel summaries (CSV)
- contribution, ROI/mROI, response, adstock and Hill-saturation outputs
- optimizer HTML report and optimized/non-optimized allocation tables
- serialized Meridian model (binary protobuf)

Correlation flags are exploratory diagnostics, not automatic channel-removal rules. No coefficients, ROAS, predictive metrics or optimal allocations are hard-coded. They are generated by the pipeline and saved as run artifacts. The CI workflow uploads fast validation and benchmark evidence as a downloadable workflow artifact; it does not execute MCMC.

## Independent channel identifiability

The dedicated channel-design review checks training-period variation, channel co-movement and multicollinearity independently of Meridian estimation, one-factor sensitivity, falsification and budget allocation. It reports spend separately from impression exposure, pooled and geography/time-residualized correlations, standardized design rank/condition number and VIF only for full-rank matrices. It does not use the reserved holdout or KPI to construct the diagnostics and does not automatically remove channels or certify causal effects.

Reproduce the pinned standard-run assessment after data validation:

    python -m mmm_decision_lab.identifiability \\
      --manifest reports/identifiability/input/meridian_run_manifest.json \\
      --response-curves reports/identifiability/input/response_curve_spend_range.csv \\
      --output artifacts/identifiability

The committed run manifest and response-curve spend-axis projection are linked to Meridian workflow run `47153434057` and its retained artifact digest. See [identifiability review methodology and JSON/CSV contract](docs/IDENTIFIABILITY_REVIEW.md). The output contract includes `identifiability_assessment.json`, `channel_identifiability.csv`, `channel_correlation_matrix.csv`, `media_design_diagnostics.csv`, and `identifiability_report.md`.

## Research basis

- Jin, Wang, Sun, Chan and Koehler (2017), [Bayesian Methods for Media Mix Modeling with Carryover and Shape Effects](https://research.google/pubs/bayesian-methods-for-media-mix-modeling-with-carryover-and-shape-effects/). Supports Bayesian estimation, adstock/carryover and diminishing-return shape effects; the paper warns that priors can strongly affect posteriors in small samples and that optimized media mixes can have high variance.
- Sun, Wang, Jin, Chan and Koehler (2017), [Geo-level Bayesian Hierarchical Media Mix Modeling](https://research.google/pubs/geo-level-bayesian-hierarchical-media-mix-modeling/). Motivates retaining geographic variation and partial pooling instead of collapsing the dataset into a national time series.
- Google Meridian [model specification](https://developers.google.com/meridian/docs/advanced-modeling/model-spec), [data sufficiency](https://developers.google.com/meridian/docs/pre-modeling/amount-data-needed), [diagnostics](https://developers.google.com/meridian/docs/user-guide/model-diagnostics), [health checks](https://developers.google.com/meridian/docs/post-modeling/health-checks) and [causal methodology](https://developers.google.com/meridian/docs/causal-inference/about-mmm-causal-inference-methodology) guide implementation and interpretation.

PyMC-Marketing and Meta Robyn were reviewed as credible alternatives but are not installed as competing MMM engines. See the [research register](docs/RESEARCH_REGISTER.md).

## Causal interpretation and limitations

Predictive accuracy, association, model-estimated incremental contribution and causal effect are not interchangeable. A good R-squared or low prediction error does not prove causal validity.

Observational MMM relies on assumptions about conditional exchangeability, unmeasured confounding, media allocation endogeneity, timing, mediators, geographic interference, functional form and sufficient independent media variation. These assumptions cannot be proved from this simulated dataset. No randomized lift-test evidence is supplied, so experimental calibration is not claimed. Collinear or low-spend channels may be weakly identified; posterior intervals, prior/posterior movement and sensitivity must be reviewed before interpreting ROI or budget allocation.

This is an educational implementation, not a production decision system, formal model-validation opinion or an AmEx model. See [causal assumptions](docs/CAUSAL_ASSUMPTIONS.md).

## Tests and CI

    ruff check .
    pytest -q

GitHub Actions runs lint and automated tests on Python 3.11 and 3.12, then checks the pinned panel with Polars and DuckDB and executes the real chronological OLS benchmark. The artifacts are uploaded for inspection. CI does not run long Meridian MCMC sampling; a passing CI run is not proof that the full Bayesian model has completed or converged.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Methodology](docs/METHODOLOGY.md)
- [Causal assumptions and limitations](docs/CAUSAL_ASSUMPTIONS.md)
- [Research register](docs/RESEARCH_REGISTER.md)
- [Model card](docs/MODEL_CARD.md)
- [Data dictionary](docs/DATA_DICTIONARY.md)
- [Data provenance](docs/DATA_PROVENANCE.md)
- [Architecture decisions](docs/DECISIONS.md)

## Target role

Built to demonstrate skills relevant to American Express — Analyst, MMM Decision Sciences, Job ID 26016954, Gurugram. The job description is public target context only; there is no affiliation, endorsement or access to AmEx internal data or systems.

## Governance and stakeholder report

After a modelling run, generate an evidence-based review and a self-contained HTML report:

    python -m mmm_decision_lab.governance --artifacts artifacts
    python -m mmm_decision_lab.reporting --artifacts artifacts

Governance writes a machine-readable assessment, a severity-based findings register and a Markdown summary. Reporting renders available evidence into HTML and explicitly labels missing results. A complete technical evidence set can become ready for independent review, but the project remains **not approved for real campaign decisions** because it uses simulated data and has no experiment-calibration evidence.

## One-command integrated review

Use `mmm-review` to consume saved model and independent-review artifacts, produce a
stage-level JSON decision bundle and generate a single stakeholder HTML report without
fitting Meridian or rerunning MCMC. See the
[reproducible review runbook](docs/REPRODUCIBLE_RUNBOOK.md) for installation,
GitHub Actions artifact retrieval and the complete command.
