# Stakeholder reporting

## Purpose and safety boundary

The reporting module renders a self-contained HTML report from one coherent directory
of saved MMM run or integrated-review evidence. It is intended for marketing,
analytics, engineering and model-risk readers. It does not fit Meridian, re-run
diagnostics, infer missing results, certify causal effects, or approve a real campaign.

The generator uses only the Python standard library. CSS is embedded in the HTML.
The report requires no frontend server, JavaScript bundle, CDN, tracking pixel,
remote font, hosted data service or network access when opened.

The portfolio uses Google's simulated geo-level marketing dataset. Model estimates,
ROI/mROI summaries and optimized allocations are conditional on the model and must
not be presented as actual advertiser performance, a real-world currency amount,
causal ROI or an approved budget recommendation.

## Generate a report

For one coherent model-run artifact directory:

    python -m mmm_decision_lab.governance --artifacts artifacts
    python -m mmm_decision_lab.reporting --artifacts artifacts

The default output is artifacts/stakeholder_report.html. A custom output path is
available:

    python -m mmm_decision_lab.reporting \
        --artifacts artifacts \
        --output reports/stakeholder_report.html

Python API:

    from mmm_decision_lab.reporting import generate_stakeholder_report
    report_path = generate_stakeholder_report("artifacts")

For an integrated saved-evidence review, point the generator at the staged
evidence_view directory created by the review pipeline. It contains the primary
model evidence plus any supplied sensitivity, falsification, geographic,
identifiability, diagnostics, allocation, experiment and governance artifacts.
The report does not combine run directories or re-run model fitting.

## Report sections

All sixteen sections are rendered on every run. Missing files and values remain
Unavailable and appear in the evidence-availability list. The report never
converts missing data to zero or an implicit pass.

1. **Executive summary** — recorded integrated status, technical readiness,
   sensitivity completion count, calibration status and warning/blocked-stage count.
2. **Dataset and provenance** — panel dimensions, dates, immutable source commit,
   source Git blob SHA-1, canonical panel SHA-256 when present and paid-channel profile.
3. **Data quality** — recorded schema, panel, missingness, duplicate and temporal
   checks. These values are displayed; the report does not rerun or repair checks.
4. **OLS benchmark** — chronological predictive metrics and train/holdout split.
   R-squared, MAE, RMSE, MAPE and wMAPE measure predictive fit, not causal effect.
   Error values remain in source outcome units; no currency is inferred.
5. **Bayesian modelling methodology** — Meridian version, sampling profile,
   chains, adaptation, burn-in, retained draws, prior draws, seed, adstock,
   saturation, training/holdout boundaries and optimizer window. Settings describe
   the model but do not prove adequate convergence or identification.
6. **Model health and convergence** — native ModelReviewer status and checks,
   numeric R-hat, bulk ESS, divergence counts and independent posterior review.
   A native health PASS is not a convergence or campaign-use approval.
7. **Temporal predictive validation** — national and geo-week training/holdout
   scores, weekly bias diagnostics and OLS comparison where recorded. National and
   geo-week metrics use different aggregation levels and should not be conflated.
8. **Geographic validation** — separate training/held-out geography metrics,
   geographic sampler diagnostics and interpretation boundary. This is within-panel
   predictive generalisation, not proof of unseen-market transportability or causality.
9. **Channel identifiability** — training-only design scope, support classifications,
   warnings and channel-level diagnostics. Correlation, VIF and residualisation
   indicate design co-movement; they do not settle causal confounding.
10. **Sensitivity results** — scenario IDs, run IDs, attempts, terminal statuses,
    native health, R-hat, bulk ESS, divergences, explicit eligibility and lineage.
    Partial, failed, cancelled, not-run or missing scenarios remain visible.
    Stability conclusions are not independently invented by the report renderer.
11. **Causal falsification** — future-media lead tests and temporal circular-shift
    placebo findings, including p-values and replication counts. A lead warning is
    a potential falsification signal; a non-significant placebo does not prove
    causal validity and neither test replaces randomized experiments.
12. **ROI and mROI uncertainty** — recorded posterior means, 90% interval bounds,
    interval-width ratios, interval intersections and distinguishability statement.
    These are model-dependent estimates. Overlapping or wide intervals limit channel
    ranking; baseline intervals are not optimized-allocation uncertainty.
13. **Budget allocation assessment** — historical and optimized spend in source
    units, total-budget check, channel-level model metrics, support flags and warnings.
    The optimized mix is a conditional scenario, not a campaign recommendation.
14. **Experiment readiness** — experiment count and readiness/calibration fields.
    NO_EXPERIMENTS_AVAILABLE remains an explicit absence of experimental evidence.
    Synthetic tests are not lift-test results.
15. **Governance findings** — technical readiness, severity counts, evidence gates,
    and the findings register with evidence, impact and recommendation.
16. **Final disposition** — saved integrated status, independent model disposition,
    governance status, stage-level warnings/errors, missing artifacts and limitations.
    The report's own campaign-use field is fail-closed and always
    NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS, regardless of source status fields.

## How to interpret evidence

### Predictive metrics

OLS and Meridian R-squared, MAE, RMSE, MAPE and wMAPE are predictive metrics scoped
to their recorded training/holdout windows and aggregation levels. They do not
establish incremental contribution or causal effectiveness. National and geo-week
metrics use different aggregation levels. Geographic holdout results measure the
declared split and do not establish external-market transportability.

### Model-dependent estimates

Posterior contribution, ROI, mROI, response curves, adstock/saturation behaviour,
channel rankings and optimized allocation depend on the observed panel, model
structure, priors, sampling quality, identifiability and support. Point estimates
must be read with their uncertainty and sensitivity. An optimized allocation is
not a guaranteed intervention result.

### Warnings, blocked stages and missing evidence

- Recorded PASS, WARNING, BLOCKED, FAILED, NOT_RUN and NOT_ASSESSED values are
  rendered as recorded; no status is promoted.
- An absent numeric value appears as Unavailable, not as zero.
- A missing sensitivity manifest is not sensitivity evidence. Partial scenarios
  are not completed fits; failed runs remain failures.
- A successful report build proves only that HTML was generated.
- Governance technical readiness is an evidence-completeness disposition, not
  authorization to change a live campaign.
- The source governance decision-use field is retained for audit, but this report
  always withholds approval for real campaign decisions.

### ROI/mROI and allocation

ROI/mROI are model-dependent posterior summaries, not observed experimental
effects. Interval overlap and large interval-width-to-mean ratios can make channel
rankings weakly distinguished. Historical versus optimized spend and budget-total
checks show what the recorded optimizer produced, not whether the scenario is
causally effective or safe to deploy. Spend values remain in source units; no
currency is assigned by this report.

### Experiment readiness

Calibration requires genuine and documented randomized or lift-test evidence.
An empty intake is recorded as NO_EXPERIMENTS_AVAILABLE; no calibration result
is inferred. Synthetic fixtures used for software tests do not count as experiment
evidence.

## Reproducibility and artifact consistency

Use the run_manifest.json, data_profile.json, data_quality.json, baseline
files, Meridian exports and governance assessment from one run. For an integrated
review, use the immutable evidence_view directory produced by one completed
mmm-review workflow artifact. Do not mix run IDs or analysis revisions without
an explicit provenance check.

Reproduce the report:

    python -m pip install -e ".[dev]"
    python -m mmm_decision_lab.reporting --artifacts artifacts

Focused checks:

    ruff check src/mmm_decision_lab/reporting.py tests/test_reporting.py
    pytest -q tests/test_reporting.py

Full project checks:

    ruff check .
    pytest -q

CSV tables are bounded to the first 25 rows for report readability. Inspect JSON
and CSV source artifacts for full machine-readable evidence. Output HTML escapes
untrusted values and stores all styling locally.
