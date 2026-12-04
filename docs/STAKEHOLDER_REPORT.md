# Stakeholder reporting

## Purpose and boundaries

The reporting module generates a self-contained HTML document from one coherent set of saved
model and review artifacts. It is intended for marketing, analytics, model-risk and technical
reviewers who need to distinguish observed data, predictive results, model-dependent estimates,
uncertainty, missing evidence and governance disposition.

The report is a renderer, not an additional model fit, statistical test, causal analysis or
approval workflow. It does not download data, rerun Meridian, rerun the sensitivity matrix,
recalculate posterior diagnostics, alter governance findings or optimise the budget.

The project uses Google's simulated geo-level marketing panel. It is not real advertiser data
or a real advertiser dataset. No report status authorises the use of results for real campaign
decisions. The governance assessment is expected to retain
NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS.

## Evidence freshness and presentation status — 5 December 2026

The stakeholder HTML is a renderer of saved evidence, not a source of new diagnostics. The last
completed pre-fix sensitivity attempt, [workflow run #47385751179](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47385751179),
recorded all seven scenarios as PARTIAL because scalar ArviZ R-hat export raised a zero-dimensional
xarray conversion error. That run has been superseded by PR #50's merged scalar-safe diagnostic
implementation; its missing R-hat values and empty ranking-stability output must not be presented as
current evidence.

The corrected replacement matrix is running as
[workflow run #47408638621](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47408638621).
The pinned-panel falsification job succeeded. The first reference scenario completed and produced
[artifact #15880504526](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47408638621/artifacts/15880504526),
but is not decision-evidence eligible: max R-hat 1.09012, 330 parameters above 1.01, 97 divergences,
minimum bulk ESS 31.45, seven zero-variance R-hat values undefined, and Meridian native health
`Status.FAIL`. Its peak process `VmHWM` was 3.35 GiB; host `MemAvailable` remained at least
11.37 GiB, while cgroup limits were not exposed. The binomial lag-8 scenario is currently running
and five remain queued. This is one completed but failed-gate scenario, not a completed sensitivity
matrix; ranking stability remains withheld.

The latest available integrated review,
[run #47372542100](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47372542100),
predates the corrected run and is historical only.

No authoritative stakeholder HTML has yet been verified from the corrected run. Regenerate the
integrated review and HTML only after the corrected matrix reaches terminal states, all scenario
manifests and diagnostics have been inspected, and the exact-run lineage checks pass. Verify that
the HTML's scenario counts, convergence table, falsification findings, lineage warnings, missing
evidence and intended-use restrictions agree with the machine-readable manifest and Markdown
assessment. A successful report-generation workflow is not analytical acceptance or campaign-use
approval.

## Generate the report

From the repository root, install the package and development dependencies:

    python -m pip install -e ".[dev]"

Generate the report from one directory containing the saved model artifacts and, where
available, the staged integrated-review evidence:

    python -m mmm_decision_lab.reporting --artifacts artifacts/final_review/evidence_view

The default output is:

    artifacts/final_review/evidence_view/stakeholder_report.html

A custom output path can be supplied:

    python -m mmm_decision_lab.reporting \
      --artifacts artifacts/final_review/evidence_view \
      --output reports/stakeholder_report.html

The Python API is:

    from mmm_decision_lab.reporting import generate_stakeholder_report

    report_path = generate_stakeholder_report(
        "artifacts/final_review/evidence_view",
        "reports/stakeholder_report.html",
    )

For the integrated, saved-artifact review, run the review pipeline first. It stages the
model and optional workstream evidence, writes the governance assessment and review pipeline
register, and then calls the same report generator:

    mmm-review \
      --artifacts artifacts/model_run \
      --output artifacts/final_review \
      --historical-panel data/raw/geo_all_channels.csv \
      --sensitivity-dir artifacts/sensitivity \
      --falsification-dir artifacts/falsification \
      --geo-validation-dir artifacts/geo_validation \
      --identifiability-dir artifacts/identifiability \
      --diagnostics-dir artifacts/model_diagnostics \
      --calibration-dir artifacts/calibration

Omit an optional analysis directory only when that evidence is genuinely unavailable. A
missing or unavailable workstream stays NOT_ASSESSED, WARNING or BLOCKED according to the
review pipeline and governance contracts; it is not a pass.

## Report structure

The HTML report has sixteen sections:

1. **Executive summary** — integrated disposition, governance readiness, decision-use status
   and recorded stage counts.
2. **Dataset and provenance** — observation count, geography/week dimensions, date window,
   dataset URL, source commit, Git blob SHA-1 and canonical panel fingerprint when recorded.
3. **Data quality** — recorded missingness, duplicate and gap counts, individual quality checks
   and source warnings.
4. **OLS benchmark** — chronological train/holdout metrics, split dimensions and a reminder
   that the OLS model is a predictive benchmark rather than a causal estimator.
5. **Bayesian modelling methodology** — Meridian version, sampling profile, chain/draw
   settings, seed, adstock and saturation specification, holdout boundary and optimizer dates.
6. **Model health and convergence** — native model-health status and checks, R-hat summaries,
   bulk sampler diagnostics when available, divergence counts and per-parameter evidence.
7. **Temporal predictive validation** — saved Meridian predictive-accuracy exports and OLS
   holdout prediction samples.
8. **Geographic validation** — held-out geography count, geographic predictive metrics,
   convergence/health status and documented scope limitations.
9. **Channel identifiability** — assessment status, channel support classifications, warnings,
   errors and the recorded training-period scope.
10. **Sensitivity results** — all available scenario statuses, eligibility, health, maximum
    R-hat, minimum bulk ESS, divergences, run IDs, reasons, cross-scenario lineage and exported
    ROI/mROI, allocation, predictive and ranking-stability tables.
11. **Causal falsification** — recorded diagnostic status, future-media lead tests, channel
    p-values, circular-shift placebo values, alpha and the source interpretation.
12. **ROI and mROI uncertainty** — channel posterior means and credible intervals from the
    independent diagnostic review, plus source channel summaries and posterior risk register.
13. **Budget allocation assessment** — fixed-budget comparison, historical and optimized
    channel spend/shares, bounds, scenario checks and recorded allocation warnings.
14. **Experiment readiness** — experiment count, calibration readiness and explicit
    NO_EXPERIMENTS_AVAILABLE state when no real lift-test or randomized experiment is supplied.
15. **Governance findings and missing evidence** — governance gates, finding IDs/severities,
    evidence, impact, recommendations and missing/unreadable artifacts.
16. **Final disposition** — integrated stage disposition and an explicit statement that
    technical readiness or report-generation success is not campaign-use approval.

Tables are rendered only from available files or JSON values. The renderer does not construct
plots from incomplete or ambiguous source values. When an artifact is absent, malformed,
empty or unreadable, its section says so rather than filling the gap with a default result.

## How to interpret the evidence

### Observed data

Dataset dimensions, missing-value counts, duplicate counts, source revisions and date
boundaries describe the panel and processing outputs. They are not model estimates. Source
identifiers and hashes establish lineage only when the integrated review reports them as
matched; a recorded hash by itself is not proof that every downstream artifact shares that
lineage.

### Predictive metrics

OLS and Meridian train/holdout metrics, including R-squared, MAE, RMSE, MAPE and wMAPE, are
predictive diagnostics on their stated scale and evaluation set. The temporal and geographic
sections preserve the metric labels, split and granularity. Negative holdout R-squared or weak
generalisation remains visible as a warning; it is not hidden by good in-sample fit.

### Model-dependent estimates

ROI, mROI, contribution, response curves and optimized channel allocations are conditional on
the fitted model, the observed panel, priors, lag/adstock and saturation choices, model
identifiability and optimization constraints. They are not observed incremental returns,
guaranteed outcomes or causal estimates. Posterior means must be interpreted together with
credible intervals and convergence/health diagnostics. Wide intervals, weak channel support
or overlapping response evidence reduce the strength of any channel comparison.

### Sensitivity evidence

A scenario start record is not a completed fit. Each scenario requires a genuine terminal
execution record and explicit eligibility disposition. Ranking-stability output is interpretable
only when the standard scenario matrix is complete, eligible and provenance-compatible.
Partial, failed, not-run or unassessed scenarios remain in the scenario table; missing results
are not zero effects or implicit passes. If any scenario or lineage gate is incomplete, the
report states that stability is withheld.

### Falsification and causal interpretation

A significant future-media lead relationship is a challenge to the identifying assumptions and
may be consistent with reverse targeting, anticipated demand or omitted temporal confounding.
It is not, by itself, proof that the model is invalid or valid. The report preserves the source
diagnostic status, p-values and alpha; it does not change warning thresholds or turn warnings
into passes. Placebo evidence is interpreted as a diagnostic rather than causal proof.

### Allocation and experiment readiness

The allocation review describes the saved fixed-budget and bound checks and records uncertainty
warnings. Passing a mechanical budget constraint does not approve a recommendation. Experiment
readiness is separate: a synthetic test fixture is not a randomized experiment. When there is
no genuine lift-test or experiment evidence, the report states
NO_EXPERIMENTS_AVAILABLE and makes no calibration claim.

### Warnings and final disposition

The integrated review uses explicit stage statuses such as PASS, WARNING, BLOCKED, NOT_RUN,
NOT_ASSESSED and FAILED. Any blocked/failed stage keeps the overall disposition BLOCKED.
Warnings and unassessed stages keep it at WARNING. The report does not infer an all-clear from
the fact that the HTML file was generated. If all recorded analytical stages pass, the
technical disposition may be PASS or ready for independent review; the separate decision-use
status must still remain unapproved for real campaign decisions.

## Output properties and safety

- The document is standalone HTML with embedded CSS and no JavaScript, CDN, tracking,
  frontend server, network request or third-party asset.
- Input values from JSON and CSV are HTML-escaped, including attribute quotes.
- CSV previews are limited to 25 rows and wide tables can scroll on small screens.
- Missing and unreadable evidence is labelled unavailable; the renderer does not infer data.
- Numeric values retain their source unit/scale. The report does not attach a currency label
  where the input does not define one.
- Dataset scope, causal limitations, experiment availability and non-approval language remain
  visible in the generated report.
- The source artifact directory is read as evidence; generated HTML is written to the requested
  output path.

## Validation

Run the targeted reporting tests:

    pytest -q tests/test_reporting.py

Run repository lint and full tests:

    ruff check .
    pytest -q

CI runs Ruff and the test suite on Python 3.11 and 3.12. The reporting tests use temporary
JSON/CSV fixtures and verify complete, partial, missing, warning, blocked and failed evidence,
HTML escaping, the no-experiment state and final disposition. They do not run Meridian or
manufacture model results.
