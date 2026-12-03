# MMM Decision Lab — Marketing Mix Modelling & Budget Allocation

[![CI](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/workflows/ci.yml/badge.svg)](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/workflows/ci.yml)

A reproducible, research-informed **geo-level Marketing Mix Modelling (MMM)** project built around Google's open-source **Meridian** framework. It demonstrates the workflow from panel-data acquisition and validation to a transparent regression benchmark, Bayesian MMM diagnostics, marketing contribution and ROI analysis, response curves and constrained budget allocation.

> **Educational portfolio project.** This repository is independent of American Express. It uses Google's simulated data, not American Express data, spend, customers, experiments or internal systems. Results are demonstrations of methodology, not business findings or recommendations for AmEx.

## Why this maps to the target role

| Analyst, MMM Decision Sciences responsibility | Evidence in this repository |
|---|---|
| Data preparation and feature engineering | Pinned source acquisition, geo-week data contract, quality gates and Meridian input mapping |
| Model development | Bayesian geo-level MMM, geometric adstock, Hill saturation, controls and organic media |
| Validation and diagnostics | Chronological holdout, transparent benchmark, convergence and health checks, prior/posterior review |
| Marketing effectiveness | Channel contribution, incremental KPI/revenue, ROI/ROAS, marginal ROI and response curves |
| Budget allocation | Fixed-budget optimization constrained around historical channel allocations |
| Automation and governance | CLI, controlled dependencies, run manifest, model card, causal assumptions, research register and CI |
| Communication | HTML reports, machine-readable outputs and decision-focused documentation |

## Implemented workflow

1. **Pinned data layer:** downloads Google's Meridian simulated geo-level CSV from an immutable source commit and verifies the Git blob SHA-1 before accepting it.
2. **Data gate:** checks schema, missingness, finite values, unique geo-week keys, weekly continuity, panel balance, non-negative KPI/media and positive population/revenue per KPI.
3. **Transparent OLS benchmark:** log conversions against log spend per 1,000 residents, controls, promotion, log population, geo fixed effects, trend and annual Fourier terms. The final 13 weeks are held out chronologically. This is predictive, not causal.
4. **Bayesian MMM:** uses Meridian's geo-level hierarchical model; media carryover and diminishing returns are handled inside Meridian, not duplicated in preprocessing.
5. **Post-model analysis:** exports health, R-hat, prior/posterior, model-fit and contribution diagnostics; response curves, adstock and Hill plots; channel summaries; predictive accuracy; serialized model; and constrained allocation report.

No coefficients, ROAS, predictive metrics or optimal allocations are hard-coded. They are generated from the pinned source and saved as run artifacts.

## Dataset and provenance

Source: [Google Meridian simulated geo-level data](https://github.com/google/meridian/blob/4229a279581b11ee09ad6f616324f90778480a25/meridian/data/simulated_data/csv/geo_all_channels.csv).

- Source repository: google/meridian
- Immutable source commit: 4229a279581b11ee09ad6f616324f90778480a25
- Source commit date: 9 May 2025
- Git blob SHA-1: 855e25fe5f76cc895d458f456f7a1d45ba5d87b8
- Source repository licence: Apache-2.0 ([licence file](https://github.com/google/meridian/blob/4229a279581b11ee09ad6f616324f90778480a25/LICENSE))

The inspected source contains **6,240 rows, 40 geographies and 156 consecutive weekly periods**, 25 January 2021–15 January 2024. It has five paid channels (impressions and spend), organic impressions, conversions, revenue per conversion, population, two continuous controls and promotion. The inspected file has no missing cells or duplicate geo-week keys. The quality gate re-checks these facts at runtime.

The raw CSV is downloaded at runtime and is not committed. The dataset is simulated: geographies are not real markets and monetary values must not be presented as actual currency or advertiser outcomes. See the data dictionary and provenance record.

## Installation and execution

Use a clean Python 3.11 or 3.12 environment (the supported Meridian installation versions):

    python -m venv .venv
    source .venv/bin/activate
    python -m pip install --upgrade pip
    python -m pip install -e ".[mmm,dev]"

Windows PowerShell activation: .venv\Scripts\Activate.ps1

Validate the pinned source and run the data gate:

    mmm-lab validate

Run the lightweight OLS benchmark with a chronological holdout:

    mmm-lab run --baseline-only

Run the complete Bayesian MMM and constrained allocation:

    mmm-lab run --profile standard

A small smoke profile exists only to verify plumbing; its posterior estimates are **not decision-grade** and must not be used for portfolio conclusions or allocation decisions. Standard sampling uses four chains, 1,000 adaptation iterations, 500 burn-in iterations and 1,000 retained draws per chain. Bayesian sampling may take substantial compute and memory; Google's public getting-started example reports about 25 minutes on a T4 GPU for its example sampling settings. CPU execution can take longer.

The default optimizer uses a fixed total budget with each paid channel constrained to 70%–130% of its historical allocation. This is an explicit extrapolation guardrail, not a statistical guarantee that all spend in that range is supported. Change the constraint only with a documented rationale.

## Main outputs

Generated artifacts are saved under artifacts/ (ignored by Git):
- data quality report and run manifest (JSON)
- chronological OLS metrics, predictions and coefficients (CSV/JSON)
- Meridian model health card, convergence and prior/posterior diagnostics (HTML)
- model fit and channel contribution summary
- response curves and adstock/Hill saturation plots
- channel summary and predictive accuracy
- constrained budget optimization report
- serialized Meridian model

## Research basis and framework decision

The methodology is grounded in:
- Jin, Wang, Sun, Chan and Koehler (2017), [Bayesian Methods for Media Mix Modeling with Carryover and Shape Effects](https://research.google/pubs/bayesian-methods-for-media-mix-modeling-with-carryover-and-shape-effects/). Supports Bayesian estimation, carryover/adstock and Hill-style shape effects; highlights prior sensitivity and uncertainty in optimal allocations.
- Sun, Wang, Jin, Chan and Koehler (2017), [Geo-level Bayesian Hierarchical Media Mix Modeling](https://research.google/pubs/geo-level-bayesian-hierarchical-media-mix-modeling/). Motivates using geographic variation and partial pooling; geo data quality and missing media still matter.
- [Google Meridian model specification](https://developers.google.com/meridian/docs/advanced-modeling/model-spec), [data sufficiency](https://developers.google.com/meridian/docs/pre-modeling/amount-data-needed), [diagnostics](https://developers.google.com/meridian/docs/user-guide/model-diagnostics), [health checks](https://developers.google.com/meridian/docs/post-modeling/health-checks), and [causal methodology](https://developers.google.com/meridian/docs/causal-inference/about-mmm-causal-inference-methodology).

Google Meridian 2.2.2 is the single primary MMM engine. PyMC-Marketing and Meta Robyn were evaluated as credible alternatives, but are not installed as competing production models. See the research register for source contributions, limitations and design choices.

## Causal interpretation and limitations

- Predictive accuracy, statistical association, incremental contribution and causal effect are different concepts.
- A good R-squared or low forecast error does not establish causal validity.
- Observational MMM relies on assumptions about confounding, media allocation, interference, timing and model specification. These assumptions cannot be proven from this simulated dataset alone.
- No randomized lift-test evidence is present; experimental calibration is not claimed.
- Correlated channels, sparse spend and weak variation can make attribution poorly identified. Review posterior intervals, prior-to-posterior movement and sensitivity before relying on channel estimates.
- Optimizer recommendations inherit model uncertainty and may be fragile outside observed response-curve support.

This is a portfolio-quality educational implementation, not a production marketing decision system, formal validation approval or AmEx model.

## Quality gates

    ruff check .
    pytest -q

GitHub Actions runs lint and fast automated tests on pushes and pull requests. CI does not run long Bayesian sampling, and a passing CI badge must not be interpreted as evidence that the full MCMC run has completed.

## Documentation

- Architecture and data flow: docs/ARCHITECTURE.md
- Modelling choices and equations: docs/METHODOLOGY.md
- Causal assumptions and limitations: docs/CAUSAL_ASSUMPTIONS.md
- Research and framework register: docs/RESEARCH_REGISTER.md
- Model card: docs/MODEL_CARD.md
- Data dictionary and source audit: docs/DATA_DICTIONARY.md, docs/DATA_PROVENANCE.md
- Architecture decisions: docs/DECISIONS.md

## Target role

Built to demonstrate skills relevant to American Express — Analyst, MMM Decision Sciences, Job Identification 26016954, Gurugram. The job description is the public target context; there is no affiliation, endorsement or access to AmEx internal data or systems.
