# MMM Decision Lab: Marketing Mix Modelling and Budget Allocation

[![Core CI](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/workflows/ci.yml) [![Airflow orchestration](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/workflows/airflow-orchestration.yml/badge.svg?branch=main)](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/workflows/airflow-orchestration.yml)

A reproducible, research-informed geo-level Marketing Mix Modelling (MMM) project built around Google's open-source Meridian framework. It demonstrates the workflow from data acquisition and quality checks to exploratory analysis, a transparent regression benchmark, Bayesian MMM diagnostics, channel contribution and ROI analysis, response curves and constrained budget allocation.

> Independent educational project. This is an independent implementation using Google's public simulated data. It does not use real advertiser data or claim real-world campaign results.


## Current project and decision-use status

Portfolio/software status: `COMPLETE` (v1.0.0 release candidate; publication pending independent review). The verified implementation baseline for this release is `37185c71da6e791ada0999d2d97441a966257b9e` (PR #69 contains release documentation only). Main-commit CI #47557985949 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47557985949) passed on Python 3.11 and 3.12. Exact-head PR #68 CI and saved-posterior verification #47557790733 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47557790733) passed on tree `0a8f4c9ab8a77c9bf02b1db678c9b1f47a0cc294`; the retained AKS artifact was restored without refitting. Distribution packaging passed in PR #67 run #47556926065 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926065) on Python 3.11 and 3.12. The full clean-room and integrated saved-evidence review passed in PR #67 run #47556926108 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926108); its stakeholder bundle is artifact #15948840093 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926108/artifacts/15948840093), SHA-256 `b664e95c5b825c18f17e4c2e43e568f7bb74b59e2b0554d4b2af86b291f92f26`. See v1.0.0 release notes (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/RELEASE_NOTES_v1.0.0.md). The tag and GitHub Release remain unpublished pending independent final review.

Statistical/campaign-use status: `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`. The current standard AKS fit fails its strict convergence gate, national temporal predictive fit remains weak, held-out geography results do not establish transportability, sensitivity has 0/7 decision-evidence-eligible scenarios, and genuine experiment data are unavailable. Successful execution, native model-health summaries, packaging or report generation do not override these limitations.

## Methods and techniques

| Area | Project evidence |
|---|---|
| Data engineering and quality | Pinned source acquisition, selectable Polars/PySpark ETL, Parquet staging, direct DuckDB Parquet validation and cross-engine checks |
| Bayesian modelling | Google Meridian geo-level MMM with geometric adstock, Hill saturation, controls and ROI priors |
| Predictive validation | Chronological holdout, transparent fixed-effects OLS benchmark, national and geographic scoring |
| Statistical diagnostics | Posterior R-hat, effective sample size, Monte Carlo error, divergences, health checks and prior/posterior review |
| Marketing effectiveness | Incremental contribution, ROI/ROAS, marginal ROI and response curves |
| Experiment governance | Structured intake and relevance checks for genuine incrementality-study evidence |
| Budget allocation | Fixed-budget optimizer, spend constraints, historical-support and allocation review |
| Reproducibility and communication | CLI, provenance manifests, evidence artifacts, governance checks, CI and stakeholder reporting |
| Workflow orchestration | Apache Airflow DAG with task dependencies, retries, source checks, Spark quality gates and run manifests; Astronomer Runtime / Astro CLI project setup |

## Workflow orchestration (Apache Airflow and Astronomer)

The repository includes an Airflow DAG that coordinates the existing PySpark ETL rather than duplicating it. The DAG verifies the pinned source, runs Spark transformations and Parquet validation, checks the Polars output for parity, runs the chronological OLS benchmark, and writes a run manifest. Task dependencies, retries, and per-run artifact paths make the workflow repeatable and inspectable.

The project is configured for local development with Astronomer Runtime and the Astro CLI. The DAG is manual by default because the source dataset is pinned to an immutable revision. To try it locally, install Docker and the Astro CLI, run `astro dev start` from the repository root, then trigger `mmm_spark_pipeline` in the Airflow UI. Use `astro dev logs` to inspect the services and `astro dev stop` to shut them down. Full setup, outputs and deployment boundaries are documented in [the Airflow and Astronomer guide](docs/AIRFLOW_ORCHESTRATION.md).

This orchestration runs the existing single-machine local Spark path on the project's compact simulated panel. It does not claim a distributed Spark cluster or production campaign-processing deployment. A multi-worker Astronomer deployment needs shared durable storage or an object-storage adaptation before tasks can safely exchange files across workers. Bayesian Meridian sampling remains a separately invoked workflow.

## What this project demonstrates

The project is more than a model fit. It is an end-to-end analytical workflow with explicit checks at each decision point:

1. Establish trustworthy inputs. Pin the public panel to an immutable source revision, verify the source blob, validate the geo-week structure and retain data-quality evidence.
2. Create a transparent benchmark. Fit a chronological fixed-effects OLS benchmark before the Bayesian model so the more complex model has a clear predictive reference.
3. Estimate the marketing mix. Fit a four-chain Meridian model with documented adstock, saturation, prior and training-window settings. Select time-effect knots from training data only.
4. Test generalisation. Keep the 13-week chronological holdout separate from the independent 32/8 geography holdout. Report national and geo-week metrics separately because they answer different predictive questions.
5. Challenge the estimates. Review posterior convergence, channel identifiability, specification sensitivity, future-media leads, placebo tests and geography-level errors. Distinguish execution completion from evidence eligibility.
6. Control interpretation. Preserve uncertainty, missing experiment evidence and failed diagnostic gates in the governance decision. Show ROI, mROI and allocation outputs as model-conditional evidence, not approved campaign recommendations.

This evidence-first sequence makes the work reproducible and reviewable while keeping the strength of each conclusion proportional to the tests it has passed.

## Architecture

Pinned simulated CSV (immutable commit + Git blob verification)
→ selected ETL engine (Polars default or optional PySpark local DataFrames)
→ typed Parquet preparation
→ DuckDB Parquet validation and Spark-vs-Polars value comparison when Spark is selected
→ Pandas interoperability boundary
→ shared DuckDB panel-quality checks
→ channel spend / exposure / geo profiling and correlation diagnostics
→ chronological OLS benchmark
→ Google Meridian 2.2.2 geo-level Bayesian MMM
→ posterior, predictive and model-health diagnostics
→ contribution, ROI/mROI, response curves and constrained budget optimization
→ independent sensitivity, falsification, geography, identifiability and experiment-evidence reviews
→ governance, reproducible review bundle and stakeholder report

Technologies have distinct responsibilities:
- Polars 2.2.0: default lazy CSV preparation and typed Parquet staging.
- PySpark 4.3.0 (optional): typed local Spark DataFrame ETL and Parquet materialization; Java 17 or later is required. The Astronomer Runtime image uses Java 21.
- DuckDB 2.0.1: SQL checks, including direct reads of Spark Parquet output for duplicates, missingness, finite values, weekly gaps, panel balance and channel variation.
- Google Meridian 2.2.2: the sole primary MMM engine.
- statsmodels: transparent fixed-effects OLS benchmark.
- Pandas: interoperability boundary for Meridian's DataFrame input builder and the OLS benchmark.

The standard Polars path does not require Java. The optional Spark path runs locally with a single-machine Spark master (local[*]). With 6,240 simulated observations, it demonstrates PySpark ETL and data-quality discipline—not cluster execution, large-scale distributed processing or measured performance gains.

## Dataset and provenance

Source: Google Meridian simulated geo-level data (Link: https://github.com/google/meridian/blob/4229a279581b11ee09ad6f616324f90778480a25/meridian/data/simulated_data/csv/geo_all_channels.csv).

- Source repository: google/meridian
- Immutable source commit: 4229a279581b11ee09ad6f616324f90778480a25
- Source commit date: 9 May 2025
- Source Git blob SHA-1: 855e25fe5f76cc895d458f456f7a1d45ba5d87b8
- Source repository licence: Apache-2.0 (licence (Link: https://github.com/google/meridian/blob/4229a279581b11ee09ad6f616324f90778480a25/LICENSE))

The inspected CSV contains 6,240 rows, 40 geographies and 156 consecutive weekly periods from 25 January 2021 to 15 January 2024. It has five paid-media channels (impressions and spend), one organic-media series, conversions, revenue per conversion, population, two continuous controls and promotion. DuckDB re-checks the structure at runtime.

The raw CSV is downloaded at runtime and checksum-verified. Polars creates the default local Parquet cache; the optional Spark engine writes a validated Parquet dataset under data/processed/spark_panel. Raw and processed data are excluded from Git. The dataset is simulated: geographies are not real markets, and monetary-looking values must not be presented as actual currency or advertiser results.

## Installation

Meridian's published installation guidance specifies Python 3.11 or 3.12. Use one of those versions.

    python -m venv .venv
    source .venv/bin/activate
    # Windows PowerShell: .venv\Scripts\Activate.ps1
    python -m pip install --upgrade pip
    python -m pip install -e ".[mmm,dev]"

For the optional PySpark path, install Java 17 or later and add the pinned Spark extra:

    java -version
    python -m pip install -e ".[mmm,spark,dev]"

## Run the pipeline

Download the pinned source, prepare Parquet, run DuckDB checks and produce EDA outputs:

    mmm-lab validate

Run only the transparent OLS benchmark with a chronological holdout:

    mmm-lab run --baseline-only

Run the complete Bayesian MMM and constrained allocation:

    mmm-lab run --profile standard

### Optional PySpark ETL

Install the Spark extra and confirm Java 17 or later is available, then run the existing pipeline with Spark:

    mmm-lab validate --engine spark
    mmm-lab run --engine spark --profile standard

The Spark route reads the same checksum-verified CSV, writes typed Parquet, validates that Parquet directly with DuckDB, compares all prepared values with the established Polars path, and only then converts the 6,240-row panel to Pandas for the unchanged model workflow. The default output is data/processed/spark_panel; override it with --spark-output. Missing values are not imputed, and Meridian still owns adstock and Hill saturation. Polars remains the default engine. See the PySpark ETL runbook (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/PYSPARK_ETL.md).

Standard sampling uses four chains, 1,000 adaptation iterations, 500 burn-in iterations and 1,000 retained draws per chain, plus 500 prior draws. The fixed seed and settings are recorded in the run manifest. Bayesian sampling is compute- and memory-intensive; runtime depends on the machine, backend and available parallelism.

A smoke profile exists only for plumbing checks. Its posterior estimates are marked not decision-grade and must not be used to support channel or budget recommendations.

The default optimizer preserves the historical total paid-media budget and constrains each paid channel to 70%-130% of its historical allocation. The optimization window ends before the final holdout, so the reserved evaluation period is not used to set the recommended mix. This is an explicit extrapolation guardrail, not proof that every feasible spend point is supported by data.

### Bayesian model workflow

The separate Meridian model fit workflow runs a smoke-profile posterior after relevant model-pipeline changes. The current retained standard training-only AKS primary fit is workflow run #47525444481 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47525444481), artifact #15935818860 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47525444481/artifacts/15935818860). Its configuration and limitations are documented below and in docs/MODEL_DIAGNOSTIC_REVIEW.md (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/MODEL_DIAGNOSTIC_REVIEW.md). The earlier run #47153434057 is historical comparison evidence and is not the current primary model. Workflow artifacts contain generated HTML, CSV, JSON and serialized model files.

The Saved standard model health and ROI-budget review workflow can be dispatched against a completed standard AKS run to publish a reproducible health assessment, channel ROI/mROI summary, budget comparison, independent allocation audit and stakeholder HTML report. It consumes the saved artifact only; it does not repeat Bayesian sampling. A failed strict convergence gate remains BLOCKED while the descriptive ROI/budget outputs are retained and clearly labelled as non-approved. See docs/MODEL_HEALTH_ROI_BUDGET_WORKFLOW.md (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/MODEL_HEALTH_ROI_BUDGET_WORKFLOW.md) for operation and output details.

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

Correlation flags are exploratory diagnostics, not automatic channel-removal rules. Model fitting does not hard-code coefficients, ROAS, predictive metrics or optimal allocations. A run writes generated outputs under `artifacts/`; selected, provenance-labelled independent-review snapshots are committed under `reports/` and `evidence/` so they can be inspected without downloading a binary model. CI uploads validation, baseline, training-period identifiability and a separate local Spark ETL validation artifact; it does not execute Meridian MCMC.

## Independent channel identifiability

The dedicated channel-design review checks training-period variation, channel co-movement and multicollinearity independently of Meridian estimation, one-factor sensitivity, falsification and budget allocation. It reports spend separately from impression exposure, pooled and geography/time-residualized correlations, standardized design rank/condition number and VIF only for full-rank matrices. It does not use the reserved holdout or KPI to construct the diagnostics and does not automatically remove channels or certify causal effects.

Reproduce the pinned standard-run assessment after data validation:

    python -m mmm_decision_lab.identifiability \
      --manifest reports/identifiability/input/meridian_run_manifest.json \\
      --response-curves reports/identifiability/input/response_curve_spend_range.csv \\
      --output artifacts/identifiability

The committed identifiability input manifest and response-curve spend-axis projection are retained from the earlier standard model run `47153434057`; they are training-period design diagnostics and are not the current AKS primary fit. See identifiability review methodology and JSON/CSV contract (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/IDENTIFIABILITY_REVIEW.md). The output contract includes `identifiability_assessment.json`, `channel_identifiability.csv`, `channel_correlation_matrix.csv`, `media_design_diagnostics.csv`, and `identifiability_report.md`.

## Independent review of the current standard AKS fit

The current primary candidate is Meridian workflow run #47525444481 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47525444481), artifact #15935818860 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47525444481/artifacts/15935818860) (artifact ZIP SHA-256 `7ae0c2a8ded05d488bc3661bab68a485dea2e84b7e790d2a40d19abc52791316`). It uses Google Meridian 2.2.2 and the full standard profile: four chains, 1,000 adaptation steps, 500 burn-in steps and 1,000 retained draws per chain, plus 500 prior draws (seed 2026). Training-only automatic knot selection selected 62 knots using data through 16 October 2023; the final 13-week holdout KPI was excluded from the model likelihood and knot selection. The fit uses geometric adstock (maximum lag eight weeks) and Hill saturation.

The run manifest pins the 6,240-row, 40-geography, 156-week simulated panel (25 January 2021-15 January 2024), source commit `4229a279581b11ee09ad6f616324f90778480a25`, raw Git blob SHA-1 `855e25fe5f76cc895d458f456f7a1d45ba5d87b8` and canonical panel SHA-256 `88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7`.

### 13-week temporal holdout

| Metric | National training | National holdout (13 weeks) | Geo-week holdout (520 cells) |
|---|---:|---:|---:|
| R² | 0.7734 | -0.0295 | 0.7392 |
| wMAPE | 1.48% | 3.59% | 21.19% |

Geo-week and national metrics use different aggregation levels and are not directly interchangeable. The national holdout R² is negative; the predictive evidence is therefore not uniformly strong. The OLS benchmark is a separate fixed-effects benchmark, not a causal estimator: its exported chronological holdout results are R² 0.6829, MAE 2,527,237, RMSE 3,521,542, MAPE 31.11% and wMAPE 22.89% across 520 geo-week cells.

### Prior-aware posterior diagnostic interpretation

The primary artifact was produced before the diagnostic-export correction in PR #56 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/56). Applying that PR's prior-aware classification to the saved parameter rows (without changing the fitted posterior) separates the six fixed `slope_m`/`slope_om` deterministic-prior scalars from stochastic parameters. Of 662 scalar rows, 6 are `not_applicable_deterministic_prior`; 656 are stochastic, 655 have defined R-hat, and stochastic `tau_g[Geo10]` remains undefined/unassessed. It must not be relabelled deterministic merely because its saved draws are constant.

Among the 655 assessed stochastic parameters, 252 exceed R-hat 1.01 (182 exceed 1.05), maximum R-hat is 1.0715, bulk ESS minimum/median is 57.95/1,668.65, tail ESS minimum/median is 93.34/1,918.24, mean MCSE max/median is 0.04110/0.00742, MCSE/SD max/median is 0.12964/0.02412, the direct-ArviZ/summary mismatch count is 0, and 94/4,000 retained draws diverged (2.35%). The strict convergence gate is FAIL. Meridian's native health result is `Status.PASS`, but that is not an independent convergence pass, statistical approval or campaign-use authorization. Do not describe the model as converged.

ROI, mROI, contribution, response-curve and optimized-allocation outputs remain conditional model summaries. In light of the failed strict gate, they are not decision-grade channel rankings or real campaign recommendations. See the updated diagnostic review (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/MODEL_DIAGNOSTIC_REVIEW.md) and Meridian runtime diagnostic contract (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/MERIDIAN_RUNTIME.md).

## Separate geographic generalisation and allocation review

A separate 32/8 geography holdout used 32 training and 8 held-out geographies over the 156-week panel (seed 2026). The independent post-fit review is workflow #47529071237 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47529071237), artifact #15936536943 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47529071237/artifacts/15936536943), documented in docs/GEO_VALIDATION.md (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/GEO_VALIDATION.md).

- Pooled held-out geo-week R²: 0.5508; wMAPE: 30.43% across 1,248 cells.
- All eight individual held-out geographies have negative within-geography R² and positive mean overprediction bias.
- National weekly aggregation for those same geographies: R² -2.6615; wMAPE 20.46% across 156 weekly totals.

These are different estimands: pooled geo-week R² centres all held-out geo-week cells on one cohort mean; each individual geography R² centres its own weekly sequence; national R² scores the weekly sums. A positive pooled score does not contradict negative individual-geography scores. The result does not establish geographic transportability, especially beyond this simulated split.

The allocation audit remains `review_required`; no proposed mix is approved for a live budget change.

## Independent analytical workstreams

These are distinct diagnostics with different scopes; the presence of a module or report does not itself mean the evidence passed. The current evidence state, open defects and release disposition are summarized in the refreshed project acceptance report (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/reports/FINAL_PROJECT_ACCEPTANCE.md).

The independent primary-model review identified weak mixing in the earlier default time-effect specification. A leakage-safe, opt-in training-only AKS alternative is documented in docs/TIME_EFFECTS_REMEDIATION.md (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/TIME_EFFECTS_REMEDIATION.md). Its full standard candidate is now available as run #47525444481 / artifact #15935818860. It selected knots using training data only and completed execution, but the prior-aware strict convergence gate still fails; the candidate therefore does not remediate the statistical approval blocker. This primary run is distinct from the seven-scenario sensitivity matrix and does not change its 0/7 eligibility result.

The authoritative completed seven-scenario sensitivity and falsification evidence is workflow #47414190377 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377), consolidated artifact #15894617255 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377/artifacts/15894617255). All seven standard-profile scenarios completed: 7 COMPLETE, 0 PARTIAL, 0 FAILED, 0 NOT_RUN. However, 0/7 scenarios meet the decision-evidence eligibility requirements because every scenario has convergence failures and non-zero divergences. The matrix execution is complete; its decision-evidence eligibility is not. Channel-ranking stability and decision-level robustness conclusions are withheld. Do not describe sensitivity execution as incomplete, and do not describe the completed matrix as approved.

The same evidence bundle retains the causal falsification warning: the future-media lead omnibus Wald test is χ²=35.83 (15 df, p=0.00187); no individual channel survives Benjamini-Hochberg correction. The circular-shift placebo empirical p-value is 0.6088 across 500 repetitions. These are diagnostic signals, not proof of reverse causality and not proof of causal validity. See docs/SENSITIVITY_EVIDENCE_EXECUTION.md (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/SENSITIVITY_EVIDENCE_EXECUTION.md) and docs/FALSIFICATION_TESTS.md (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/FALSIFICATION_TESTS.md).

- Channel design / identifiability: methodology (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/IDENTIFIABILITY_REVIEW.md) and committed training-period inputs under `reports/identifiability/input/`.
- Geographic generalisation: geographic holdout methodology (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/GEO_VALIDATION.md), a separate 32/8 geography split that does not replace the primary chronological holdout.
- Specification robustness: one-factor-at-a-time sensitivity review (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/SENSITIVITY_ANALYSIS.md); read scenario completion and eligibility from each run manifest.
- Causal falsification: future-media lead and circular-shift tests (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/FALSIFICATION_TESTS.md); warning signals are not proof of causality or reverse causality.
- Experiment evidence: experiment intake and prior-calibration contract (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/EXPERIMENT_CALIBRATION.md); no genuine randomized experiment results are currently supplied.
- Budget allocation review: allocation audit (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/ALLOCATION_REVIEW.md) and standard-run evidence review (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/ALLOCATION_EVIDENCE_REVIEW.md); findings are not an approved business recommendation.
- Integrated governance and reporting: model governance (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/MODEL_GOVERNANCE.md), stakeholder report (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/STAKEHOLDER_REPORT.md) and reproducible runbook (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/REPRODUCIBLE_RUNBOOK.md).

## Research basis

- Jin, Wang, Sun, Chan and Koehler (2017), Bayesian Methods for Media Mix Modeling with Carryover and Shape Effects (Link: https://research.google/pubs/bayesian-methods-for-media-mix-modeling-with-carryover-and-shape-effects/). Supports Bayesian estimation, adstock/carryover and diminishing-return shape effects; the paper warns that priors can strongly affect posteriors in small samples and that optimized media mixes can have high variance.
- Sun, Wang, Jin, Chan and Koehler (2017), Geo-level Bayesian Hierarchical Media Mix Modeling (Link: https://research.google/pubs/geo-level-bayesian-hierarchical-media-mix-modeling/). Motivates retaining geographic variation and partial pooling instead of collapsing the dataset into a national time series.
- Google Meridian model specification (Link: https://developers.google.com/meridian/docs/advanced-modeling/model-spec), data sufficiency (Link: https://developers.google.com/meridian/docs/pre-modeling/amount-data-needed), diagnostics (Link: https://developers.google.com/meridian/docs/user-guide/model-diagnostics), health checks (Link: https://developers.google.com/meridian/docs/post-modeling/health-checks) and causal methodology (Link: https://developers.google.com/meridian/docs/causal-inference/about-mmm-causal-inference-methodology) guide implementation and interpretation.

PyMC-Marketing and Meta Robyn were reviewed as credible alternatives but are not installed as competing MMM engines. See the research register (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/RESEARCH_REGISTER.md).

## Causal interpretation and limitations

Predictive accuracy, association, model-estimated incremental contribution and causal effect are not interchangeable. A good R-squared or low prediction error does not prove causal validity.

Observational MMM relies on assumptions about conditional exchangeability, unmeasured confounding, media allocation endogeneity, timing, mediators, geographic interference, functional form and sufficient independent media variation. These assumptions cannot be proved from this simulated dataset. No randomized lift-test evidence is supplied, so experimental calibration is not claimed. Collinear or low-spend channels may be weakly identified; posterior intervals, prior/posterior movement and sensitivity must be reviewed before interpreting ROI or budget allocation.

This is an educational implementation, not a production decision system or formal model-validation opinion. See causal assumptions (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/CAUSAL_ASSUMPTIONS.md).

## Clean-clone deterministic reproduction

For a reproducible software/data check without Bayesian sampling, install the declared core and development dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m pip check
ruff check .
pytest -q
make reproduce-clean-room
```

The clean-room command forces retrieval of the immutable Google Meridian CSV into a temporary directory, verifies its Git blob SHA-1 and canonical panel fingerprint, rebuilds the data-quality and profile outputs, regenerates the chronological OLS benchmark and training-period identifiability assessment, and records command exit codes, dependency versions, logs and file SHA-256 hashes under `artifacts/clean-room-reproduction/`. It rejects a dirty checkout, a commit mismatch in CI, an unsupported Python version, missing outputs or panel-provenance mismatch.

GitHub Actions repeats this exercise from fresh checkouts on Python 3.11 and 3.12. It then assembles the retained saved-model and independent-evidence artifacts and regenerates the integrated JSON/HTML review. That saved-evidence stage does not run Meridian MCMC. The separate Bayesian workflow remains an explicit, expensive model-fit operation and is not part of deterministic reproduction.

The `.[dev]` extra is sufficient for the deterministic pipeline and saved-evidence review. Install `.[mmm,dev]` only when deliberately running the optional Google Meridian model runtime. A technically successful reproduction does not imply statistical model acceptance or campaign-use approval; the governance status remains `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`.

See the reproducible runbook (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/REPRODUCIBLE_RUNBOOK.md) for the retained workflow run IDs, artifact digests, evidence freshness handling and complete end-to-end procedure.


## Tests and CI

    ruff check .
    pytest -q

GitHub Actions runs Ruff and the full core pytest suite on Python 3.11 and 3.12, validates the pinned panel with Polars and DuckDB, executes the chronological OLS benchmark and runs the training-period-only channel-identifiability assessment. The separate Airflow orchestration workflow installs Airflow, lints and parses the DAG, builds the Astro Runtime image, and smoke-tests the project and Spark imports inside that image. Core CI installs `.[dev]`, not the optional `[mmm]` extra, so the Meridian API adapter test is skipped when Google Meridian is not installed. To run the optional Meridian adapter tests locally, install `.[mmm,dev]`. Generated evidence is uploaded as a workflow artifact. CI does not run long Meridian MCMC sampling; a passing CI run is not proof that a new Bayesian fit has completed or converged.

## Documentation

### Core technical documentation
- Architecture (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/ARCHITECTURE.md)
- Methodology (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/METHODOLOGY.md)
- Causal assumptions and limitations (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/CAUSAL_ASSUMPTIONS.md)
- Research register (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/RESEARCH_REGISTER.md)
- Model card (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/MODEL_CARD.md)
- Data dictionary (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/DATA_DICTIONARY.md)
- Data provenance (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/DATA_PROVENANCE.md)
- Architecture decisions (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/DECISIONS.md)
- Meridian runtime and sampling (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/MERIDIAN_RUNTIME.md)

### Independent validation and model-risk evidence
- Independent Bayesian predictive and posterior review (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/MODEL_DIAGNOSTIC_REVIEW.md)
- Model governance (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/MODEL_GOVERNANCE.md)
- Statistical evidence review (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/STATISTICAL_EVIDENCE_REVIEW.md)
- Channel identifiability (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/IDENTIFIABILITY_REVIEW.md)
- Geographic holdout validation (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/GEO_VALIDATION.md)
- Sensitivity and robustness (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/SENSITIVITY_ANALYSIS.md)
- Causal falsification and negative controls (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/FALSIFICATION_TESTS.md)
- Experiment evidence intake and calibration (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/EXPERIMENT_CALIBRATION.md)
- Allocation review methodology (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/ALLOCATION_REVIEW.md)
- Standard-run allocation evidence (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/ALLOCATION_EVIDENCE_REVIEW.md)
- Stakeholder reporting (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/STAKEHOLDER_REPORT.md)
- Reproducible post-fit review runbook (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/REPRODUCIBLE_RUNBOOK.md)
- Sensitivity evidence execution notes (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/SENSITIVITY_EVIDENCE_EXECUTION.md)

## Project scope

This project brings together data preparation, statistical modelling, predictive validation, uncertainty analysis, experiment-evidence review and constrained budget allocation. It uses public simulated data and does not rely on private advertiser systems or data.

## Governance and stakeholder report

After a modelling run, generate an evidence-based review and a self-contained HTML report:

    python -m mmm_decision_lab.governance --artifacts artifacts
    python -m mmm_decision_lab.reporting --artifacts artifacts

Governance writes a machine-readable assessment, a severity-based findings register and a Markdown summary. Reporting renders available evidence into a self-contained HTML stakeholder report and explicitly labels unavailable results. The report is a presentation of retained evidence, not a model approval or substitute for independent review. The latest full integrated clean-room and saved-evidence review was PR #67 run #47556926108 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926108), with artifact #15948840093 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926108/artifacts/15948840093) and SHA-256 `b664e95c5b825c18f17e4c2e43e568f7bb74b59e2b0554d4b2af86b291f92f26`. The later PR #68 changes to main are limited to YAML-safe Actions labels and a guard preventing workflow-only edits from launching sensitivity MCMC; reporting code and model evidence were not changed. This report bundle retains primary-model provenance, strict convergence classification, all seven sensitivity execution statuses and their 0/7 eligibility result, the separate eight-geography transportability evidence, ROI/mROI uncertainty and baseline/optimized budget exports. Generated HTML is retained in the workflow artifact, not tracked in Git. No genuine geo-lift, conversion-lift or randomized experiment results are present; experiment readiness remains `NO_EXPERIMENTS_AVAILABLE`. The project is not approved for real campaign decisions because the model fails its strict convergence gate, the data are simulated and external experimental calibration is absent.

## One-command integrated review

Use `mmm-review` to consume saved model and independent-review artifacts, produce a
stage-level JSON decision bundle and generate a single stakeholder HTML report without
fitting Meridian or rerunning MCMC. See the
reproducible review runbook (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/REPRODUCIBLE_RUNBOOK.md) for installation,
GitHub Actions artifact retrieval and the complete command.


## Convergence repair protocol

The latest reference fit remains blocked by the strict posterior convergence gate and has failed national temporal validation. The next model experiment is documented in [the controlled Meridian convergence repair protocol](docs/CONVERGENCE_REPAIR_PROTOCOL.md). The reference model and priors remain unchanged; a repair is not claimed until a new fit passes the existing independent diagnostics and holdout/sensitivity checks.
