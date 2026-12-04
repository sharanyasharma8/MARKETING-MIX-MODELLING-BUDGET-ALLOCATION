# MMM Decision Lab — Marketing Mix Modelling & Budget Allocation

[![CI](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/workflows/ci.yml/badge.svg)](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/workflows/ci.yml)

A reproducible, research-informed **geo-level Marketing Mix Modelling (MMM)** project built around Google's open-source **Meridian** framework. It demonstrates the workflow from data acquisition and quality checks to exploratory analysis, a transparent regression benchmark, Bayesian MMM diagnostics, channel contribution and ROI analysis, response curves and constrained budget allocation.

> **Educational portfolio project.** This is an independent implementation using Google's public simulated data. It does not use real advertiser data or claim real-world campaign results.

## Skills demonstrated

| Capability | Repository evidence |
|---|---|
| Data engineering and quality | Pinned public source data, Polars lazy ingestion, typed Parquet staging and DuckDB validation |
| Bayesian modelling | Google Meridian geo-level MMM with geometric adstock, Hill saturation, controls and ROI priors |
| Predictive validation | Chronological holdout, transparent fixed-effects OLS benchmark, national and geographic scoring |
| Statistical diagnostics | Posterior R-hat, effective sample size, Monte Carlo error, divergences, health checks and prior/posterior review |
| Marketing effectiveness | Incremental contribution, ROI/ROAS, marginal ROI and response curves |
| Experiment governance | Structured intake and relevance checks for genuine incrementality-study evidence |
| Budget allocation | Fixed-budget optimizer, spend constraints, historical-support and allocation review |
| Reproducibility and communication | CLI, provenance manifests, evidence artifacts, governance checks, CI and stakeholder reporting |

## Architecture

Pinned simulated CSV (immutable commit + Git blob verification)
→ Polars lazy scan, schema normalization and geo-week ordering
→ typed Parquet cache
→ Pandas interoperability boundary
→ DuckDB SQL data-quality checks
→ channel spend / exposure / geo profiling and correlation diagnostics
→ chronological OLS benchmark
→ Google Meridian 2.2.2 geo-level Bayesian MMM
→ posterior, predictive and model-health diagnostics
→ contribution, ROI/mROI, response curves and constrained budget optimization
→ independent sensitivity, falsification, geography, identifiability and experiment-evidence reviews
→ governance, reproducible review bundle and stakeholder report

Technologies have distinct responsibilities:
- **Polars 2.2.0:** lazy, columnar CSV preparation and typed Parquet staging.
- **DuckDB 2.0.1:** in-process SQL checks for duplicates, missingness, finite values, weekly gaps, panel balance and channel variation.
- **Google Meridian 2.2.2:** the sole primary MMM engine.
- **statsmodels:** transparent fixed-effects OLS benchmark.
- **Pandas:** the interoperability boundary for Meridian's DataFrame input builder and the OLS benchmark.

Polars and DuckDB run in-process; they do not add a hosted database or application service.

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

Standard sampling uses four chains, 1,000 adaptation iterations, 500 burn-in iterations and 1,000 retained draws per chain, plus 500 prior draws. The fixed seed and settings are recorded in the run manifest. Bayesian sampling is compute- and memory-intensive; runtime depends on the machine, backend and available parallelism.

A smoke profile exists only for plumbing checks. Its posterior estimates are marked not decision-grade and must not be used to support channel or budget recommendations.

The default optimizer preserves the historical total paid-media budget and constrains each paid channel to 70%–130% of its historical allocation. The optimization window ends before the final holdout, so the reserved evaluation period is not used to set the recommended mix. This is an explicit extrapolation guardrail, not proof that every feasible spend point is supported by data.

### Bayesian model workflow

The separate **Meridian model fit** workflow runs a short smoke-profile posterior after changes to the model pipeline. To run the full four-chain standard profile, open GitHub Actions → Meridian model fit → Run workflow and select `standard`. The retained primary standard fit is [workflow run 47153434057](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057), with artifact `meridian-model-47153434057` (ID `15753848694`). Always review its health, convergence and holdout diagnostics before interpreting ROI or allocation. Workflow artifacts contain generated HTML, CSV, JSON and serialized model files.

## Outputs

A normal local modelling run writes generated files under `artifacts/` (ignored by Git):

- data quality report and run manifest (JSON)
- channel spend/exposure profile, geo coverage and correlation matrices (CSV/JSON)
- OLS metrics, chronological predictions and coefficients (CSV/JSON)
- Meridian model health card, R-hat, prior/posterior and model-fit diagnostics (HTML)
- predictive accuracy and channel summaries (CSV)
- contribution, ROI/mROI, response, adstock and Hill-saturation outputs
- optimizer HTML report and optimized/non-optimized allocation tables
- serialized Meridian model (binary protobuf)

Correlation flags are exploratory diagnostics, not automatic channel-removal rules. Model fitting does not hard-code coefficients, ROAS, predictive metrics or optimal allocations. A run writes generated outputs under `artifacts/`; selected, provenance-labelled independent-review snapshots are committed under `reports/` and `evidence/` so they can be inspected without downloading a binary model. CI uploads validation, baseline and training-period identifiability outputs; it does not execute Meridian MCMC.

## Independent channel identifiability

The dedicated channel-design review checks training-period variation, channel co-movement and multicollinearity independently of Meridian estimation, one-factor sensitivity, falsification and budget allocation. It reports spend separately from impression exposure, pooled and geography/time-residualized correlations, standardized design rank/condition number and VIF only for full-rank matrices. It does not use the reserved holdout or KPI to construct the diagnostics and does not automatically remove channels or certify causal effects.

Reproduce the pinned standard-run assessment after data validation:

    python -m mmm_decision_lab.identifiability \
      --manifest reports/identifiability/input/meridian_run_manifest.json \\
      --response-curves reports/identifiability/input/response_curve_spend_range.csv \\
      --output artifacts/identifiability

The committed run manifest and response-curve spend-axis projection are linked to Meridian workflow run `47153434057` and its retained artifact digest. See [identifiability review methodology and JSON/CSV contract](docs/IDENTIFIABILITY_REVIEW.md). The output contract includes `identifiability_assessment.json`, `channel_identifiability.csv`, `channel_correlation_matrix.csv`, `media_design_diagnostics.csv`, and `identifiability_report.md`.

## Independent review of the primary standard fit

The retained primary fit is [Meridian workflow run 47153434057](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057), model/workflow commit `d0ceb44aeeaad9e49af60d52ee183b9c61a8c5fc`. Its artifact is `meridian-model-47153434057`, ID `15753848694`, SHA-256 `f9d116a2a87db0c360ff94c23bfc838f46a67ce20bd7b05400d4f1affd065abf`. The run-scoped GitHub artifact listing confirms this exact ID and checksum.

The independent predictive and posterior review is documented in [docs/MODEL_DIAGNOSTIC_REVIEW.md](docs/MODEL_DIAGNOSTIC_REVIEW.md), with machine-readable and tabular evidence under [reports/](reports/).

| Metric | National train | National temporal holdout (13 weeks) | Geo-week temporal holdout (520 cells) |
|---|---:|---:|---:|
| R² | 0.931 | **-4.875** | 0.691 |
| MAPE | 1.44% | 11.11% | 33.37% |
| wMAPE | 1.43% | 10.91% | 22.88% |

The model overpredicts 12 of 13 national holdout weeks, with mean bias of **+10.67%**; the bias component accounts for 81.26% of national squared error. National and geo-week R² use different aggregation levels and variance denominators, so they must not be interpreted as the same score at two resolutions. The artifact does not export Meridian's geo-by-week posterior means; attribution of national errors to individual geographies is therefore `NOT_ASSESSED`.

Sampler diagnostics also require caution: 288 of 749 defined scalar R-hat values exceed 1.01, two are at or above 1.05, and 62 of 4,000 retained draws are divergent (1.55%). Seven undefined R-hat values correspond to zero-variance parameters and are not treated as convergence passes. Meridian's native health card reports `PASS`, but goodness-of-fit is `REVIEW`; the native PASS is not proof of excellent convergence or model approval.

All five paid-channel posterior 90% intervals overlap for ROI, mROI and contribution share. Their point-estimate rankings are not meaningfully distinguishable. Baseline posterior intervals do not quantify optimized-allocation uncertainty. The independent review therefore remains **BLOCKED for campaign use**; no allocation recommendation or campaign approval is granted.

## Separate geographic generalisation and allocation review

The project also ran a distinct 32/8 geography holdout with seed 2026 over the full 156-week panel. This is a separate validation experiment; it does not replace the primary model's 13-week temporal holdout. See [docs/GEO_VALIDATION.md](docs/GEO_VALIDATION.md) and [docs/ALLOCATION_EVIDENCE_REVIEW.md](docs/ALLOCATION_EVIDENCE_REVIEW.md).

- Held-out geography performance: geo-level R² **0.551**, MAPE **44.15%**, wMAPE **30.43%**.
- National aggregation for the same held-out geographies: R² **-2.661**, MAPE **22.23%**, wMAPE **20.46%**.
- All 8 held-out geographies have negative R²; per-geography wMAPE ranges from 24.06% to 41.62%.
- The separate model's native health result is `Status.PASS`, while its goodness-of-fit check is `REVIEW`. Numeric diagnostics show max R-hat 1.0354, 323/749 defined parameters above 1.01, 338/756 bulk-ESS values below 400 and 30 divergences in 4,000 retained draws (0.75%). No experimental calibration is claimed.
- The allocation audit remains `review_required` with 10 uncertainty-width warnings. It is not a recommendation or approval for a live budget change.

These results demonstrate that successful execution and a native health PASS do not establish geographic transportability, causal validity or campaign readiness.

## Independent analytical workstreams

These are distinct diagnostics with different scopes; the presence of a module or report does not itself mean the evidence passed. The current evidence state, open defects and release disposition are summarized in the [refreshed project acceptance report](reports/FINAL_PROJECT_ACCEPTANCE.md).

The independent primary-model review also identified weak mixing concentrated in the default time-effect knot parameters. A leakage-safe, opt-in training-only AKS alternative is documented in [docs/TIME_EFFECTS_REMEDIATION.md](docs/TIME_EFFECTS_REMEDIATION.md). The original fit remains the reference until a full standard candidate run passes the same diagnostics; this does not change the sensitivity matrix or campaign-use disposition.

The last completed pre-fix sensitivity attempt was [workflow run #47385751179](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47385751179), with consolidated artifact 15879817211 (SHA-256 `cb10d642a45515343c9e973767f69a8d10431412d4f7631ec54c74a978481956`). It recorded 0 `COMPLETE`, 7 `PARTIAL`, 0 `FAILED`, 0 `NOT_RUN` and 0/7 eligible because all seven R-hat exports hit a zero-dimensional xarray conversion error. This was an implementation defect, not a statistical convergence assessment. PR #50 merged the scalar-safe R-hat export. The corrected matrix is [workflow run #47408638621](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47408638621). Its reference scenario completed at the standard profile but is **not decision-evidence eligible**: max R-hat 1.0901, 330 parameters above 1.01, 97 divergences, minimum bulk ESS 31.45, seven zero-variance R-hat values undefined, and Meridian native health `Status.FAIL`. Its process peak RSS (`VmHWM`) was 3,509,740 kB (3.35 GiB), peak `VmRSS` was 3,442,628 kB, cgroup limits were not exposed, and host `MemAvailable` stayed at least 11.37 GiB in the captured trace. The scenario is computation-complete but its statistical gates fail, so its posterior ROI/mROI and allocation outputs are not decision-grade. The binomial lag-8 scenario is now in progress and five scenarios remain queued. The corrected matrix is therefore not complete and ranking stability remains withheld. Do not report channel-rank stability or sensitivity approval until all seven manifests are complete, lineage-compatible and decision-evidence eligible. See [docs/SENSITIVITY_EVIDENCE_EXECUTION.md](docs/SENSITIVITY_EVIDENCE_EXECUTION.md) for the execution contract and current run status.

- **Channel design / identifiability:** [methodology](docs/IDENTIFIABILITY_REVIEW.md) and committed training-period inputs under `reports/identifiability/input/`.
- **Geographic generalisation:** [geographic holdout methodology](docs/GEO_VALIDATION.md), a separate 32/8 geography split that does not replace the primary chronological holdout.
- **Specification robustness:** [one-factor-at-a-time sensitivity review](docs/SENSITIVITY_ANALYSIS.md); read scenario completion and eligibility from each run manifest.
- **Causal falsification:** [future-media lead and circular-shift tests](docs/FALSIFICATION_TESTS.md); warning signals are not proof of causality or reverse causality.
- **Experiment evidence:** [experiment intake and prior-calibration contract](docs/EXPERIMENT_CALIBRATION.md); no genuine randomized experiment results are currently supplied.
- **Budget allocation review:** [allocation audit](docs/ALLOCATION_REVIEW.md) and [standard-run evidence review](docs/ALLOCATION_EVIDENCE_REVIEW.md); findings are not an approved business recommendation.
- **Integrated governance and reporting:** [model governance](docs/MODEL_GOVERNANCE.md), [stakeholder report](docs/STAKEHOLDER_REPORT.md) and [reproducible runbook](docs/REPRODUCIBLE_RUNBOOK.md).

## Research basis

- Jin, Wang, Sun, Chan and Koehler (2017), [Bayesian Methods for Media Mix Modeling with Carryover and Shape Effects](https://research.google/pubs/bayesian-methods-for-media-mix-modeling-with-carryover-and-shape-effects/). Supports Bayesian estimation, adstock/carryover and diminishing-return shape effects; the paper warns that priors can strongly affect posteriors in small samples and that optimized media mixes can have high variance.
- Sun, Wang, Jin, Chan and Koehler (2017), [Geo-level Bayesian Hierarchical Media Mix Modeling](https://research.google/pubs/geo-level-bayesian-hierarchical-media-mix-modeling/). Motivates retaining geographic variation and partial pooling instead of collapsing the dataset into a national time series.
- Google Meridian [model specification](https://developers.google.com/meridian/docs/advanced-modeling/model-spec), [data sufficiency](https://developers.google.com/meridian/docs/pre-modeling/amount-data-needed), [diagnostics](https://developers.google.com/meridian/docs/user-guide/model-diagnostics), [health checks](https://developers.google.com/meridian/docs/post-modeling/health-checks) and [causal methodology](https://developers.google.com/meridian/docs/causal-inference/about-mmm-causal-inference-methodology) guide implementation and interpretation.

PyMC-Marketing and Meta Robyn were reviewed as credible alternatives but are not installed as competing MMM engines. See the [research register](docs/RESEARCH_REGISTER.md).

## Causal interpretation and limitations

Predictive accuracy, association, model-estimated incremental contribution and causal effect are not interchangeable. A good R-squared or low prediction error does not prove causal validity.

Observational MMM relies on assumptions about conditional exchangeability, unmeasured confounding, media allocation endogeneity, timing, mediators, geographic interference, functional form and sufficient independent media variation. These assumptions cannot be proved from this simulated dataset. No randomized lift-test evidence is supplied, so experimental calibration is not claimed. Collinear or low-spend channels may be weakly identified; posterior intervals, prior/posterior movement and sensitivity must be reviewed before interpreting ROI or budget allocation.

This is an educational implementation, not a production decision system or formal model-validation opinion. See [causal assumptions](docs/CAUSAL_ASSUMPTIONS.md).

## Tests and CI

    ruff check .
    pytest -q

GitHub Actions runs Ruff and the full core pytest suite on Python 3.11 and 3.12, validates the pinned panel with Polars and DuckDB, executes the chronological OLS benchmark and runs the training-period-only channel-identifiability assessment. Core CI installs `.[dev]`, not the optional `[mmm]` extra, so the Meridian API adapter test is skipped when Google Meridian is not installed. To run the optional Meridian adapter tests locally, install `.[mmm,dev]`. Generated evidence is uploaded as a workflow artifact. CI does not run long Meridian MCMC sampling; a passing CI run is not proof that a new Bayesian fit has completed or converged.

## Documentation

### Core technical documentation
- [Architecture](docs/ARCHITECTURE.md)
- [Methodology](docs/METHODOLOGY.md)
- [Causal assumptions and limitations](docs/CAUSAL_ASSUMPTIONS.md)
- [Research register](docs/RESEARCH_REGISTER.md)
- [Model card](docs/MODEL_CARD.md)
- [Data dictionary](docs/DATA_DICTIONARY.md)
- [Data provenance](docs/DATA_PROVENANCE.md)
- [Architecture decisions](docs/DECISIONS.md)
- [Meridian runtime and sampling](docs/MERIDIAN_RUNTIME.md)

### Independent validation and model-risk evidence
- [Independent Bayesian predictive and posterior review](docs/MODEL_DIAGNOSTIC_REVIEW.md)
- [Model governance](docs/MODEL_GOVERNANCE.md)
- [Statistical evidence review](docs/STATISTICAL_EVIDENCE_REVIEW.md)
- [Channel identifiability](docs/IDENTIFIABILITY_REVIEW.md)
- [Geographic holdout validation](docs/GEO_VALIDATION.md)
- [Sensitivity and robustness](docs/SENSITIVITY_ANALYSIS.md)
- [Causal falsification and negative controls](docs/FALSIFICATION_TESTS.md)
- [Experiment evidence intake and calibration](docs/EXPERIMENT_CALIBRATION.md)
- [Allocation review methodology](docs/ALLOCATION_REVIEW.md)
- [Standard-run allocation evidence](docs/ALLOCATION_EVIDENCE_REVIEW.md)
- [Stakeholder reporting](docs/STAKEHOLDER_REPORT.md)
- [Reproducible post-fit review runbook](docs/REPRODUCIBLE_RUNBOOK.md)
- [Sensitivity evidence execution notes](docs/SENSITIVITY_EVIDENCE_EXECUTION.md)

## Portfolio positioning

The project demonstrates transferable skills in marketing measurement, Bayesian modelling, predictive validation, uncertainty analysis, experiment-evidence governance and budget-allocation review. It is an independent educational project using public simulated data; it is not affiliated with, endorsed by or based on any advertiser's internal systems or data.

## Governance and stakeholder report

After a modelling run, generate an evidence-based review and a self-contained HTML report:

    python -m mmm_decision_lab.governance --artifacts artifacts
    python -m mmm_decision_lab.reporting --artifacts artifacts

Governance writes a machine-readable assessment, a severity-based findings register and a Markdown summary. Reporting renders available evidence into a self-contained HTML stakeholder report and explicitly labels missing results. The report renderer is the project's stakeholder-facing presentation output; it is not a model approval and it does not replace an evidence review. As of 5 December 2026, no authoritative stakeholder HTML has been regenerated from the corrected sensitivity run #47408638621. The latest integrated review, [run #47372542100](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47372542100), predates the pre-fix run #47385751179 and the current replacement run, so it is historical only. Regenerate and inspect the integrated review and HTML after the corrected matrix reaches terminal outcomes. The experiment-intake module validates genuine incrementality-study evidence and can prepare Meridian ROI-prior calibration, but **the repository currently contains no genuine geo-lift, conversion-lift or randomized experiment results**; its evidence state is `NO_EXPERIMENTS_AVAILABLE`. A complete technical evidence set may become ready for independent review, but the project remains **not approved for real campaign decisions** because it uses simulated data and has no external experimental calibration.

## One-command integrated review

Use `mmm-review` to consume saved model and independent-review artifacts, produce a
stage-level JSON decision bundle and generate a single stakeholder HTML report without
fitting Meridian or rerunning MCMC. See the
[reproducible review runbook](docs/REPRODUCIBLE_RUNBOOK.md) for installation,
GitHub Actions artifact retrieval and the complete command.
