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

## Historical integrated-review snapshot (superseded)

The saved integrated review run #47434253362 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47434253362), artifact #15895710535 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47434253362/artifacts/15895710535), generated successfully and correctly reported pipeline disposition BLOCKED and governance technical readiness NOT_READY. It consumed the earlier primary-model artifact from run #47153434057 and therefore includes the older national temporal holdout R² -4.8752 and 62 divergent transitions. This is a historical review artifact, not the current AKS primary-model report. Do not present it as the latest stakeholder HTML or copy its old primary metrics into current reporting.

The pre-fix sensitivity execution run #47385751179 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47385751179) also remains historical: it recorded seven PARTIAL scenarios because scalar ArviZ R-hat export raised a zero-dimensional xarray conversion error. PR #50 corrected that exporter; the later completed matrix is #47414190377 and is summarized in the current evidence snapshot below. The current seven-scenario matrix is 7 COMPLETE, 0 PARTIAL, 0 FAILED, 0 NOT_RUN, with 0/7 decision-evidence eligible. Channel-ranking stability remains withheld.

The current primary standard training-only AKS evidence is run #47525444481 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47525444481), artifact #15935818860 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47525444481/artifacts/15935818860). Its national holdout R² is -0.0295, geo-week holdout R² is 0.7392, and its corrected prior-aware strict convergence gate fails: six deterministic-prior scalars are not applicable, 655/656 stochastic R-hat values are defined, `tau_g[Geo10]` remains unassessed, 252/655 exceed 1.01, and 94/4,000 draws diverged. Full metric and diagnostic detail is in the current evidence snapshot later in this document.

The current falsification evidence retains a future-media lead warning (χ²=35.83, 15 df, p≈0.00187; no individual channel survives BH) and circular-shift placebo p≈0.6088 over 500 repetitions. These are diagnostic signals, not proof of reverse causality or proof of causal validity. No genuine advertiser experiment/lift evidence is available; `NO_EXPERIMENTS_AVAILABLE` remains. Keep `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS` visible.

A successful scenario job means a fit and artifacts were produced; successful aggregation means the evidence bundle was assembled; successful report generation means HTML was created. None alone establishes statistical adequacy, causal validity, allocation robustness, technical release readiness or campaign-use approval.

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

1. Executive summary: integrated disposition, governance readiness, decision-use status
   and recorded stage counts.
2. Dataset and provenance: observation count, geography/week dimensions, date window,
   dataset URL, source commit, Git blob SHA-1 and canonical panel fingerprint when recorded.
3. Data quality: recorded missingness, duplicate and gap counts, individual quality checks
   and source warnings.
4. OLS benchmark: chronological train/holdout metrics, split dimensions and a reminder
   that the OLS model is a predictive benchmark rather than a causal estimator.
5. Bayesian modelling methodology: Meridian version, sampling profile, chain/draw
   settings, seed, adstock and saturation specification, holdout boundary and optimizer dates.
6. Model health and convergence: native model-health status and checks, R-hat summaries,
   bulk sampler diagnostics when available, divergence counts and per-parameter evidence.
7. Temporal predictive validation: saved Meridian predictive-accuracy exports and OLS
   holdout prediction samples.
8. Geographic validation: held-out geography count, geographic predictive metrics,
   convergence/health status and documented scope limitations.
9. Channel identifiability: assessment status, channel support classifications, warnings,
   errors and the recorded training-period scope.
10. Sensitivity results: all available scenario statuses, eligibility, health, maximum
    R-hat, minimum bulk ESS, divergences, run IDs, reasons, cross-scenario lineage and exported
    ROI/mROI, allocation, predictive and ranking-stability tables.
11. Causal falsification: recorded diagnostic status, future-media lead tests, channel
    p-values, circular-shift placebo values, alpha and the source interpretation.
12. ROI and mROI uncertainty: channel posterior means and credible intervals from the
    independent diagnostic review, plus source channel summaries and posterior risk register.
13. Budget allocation assessment: fixed-budget comparison, historical and optimized
    channel spend/shares, bounds, scenario checks and recorded allocation warnings.
14. Experiment readiness: experiment count, calibration readiness and explicit
    NO_EXPERIMENTS_AVAILABLE state when no real lift-test or randomized experiment is supplied.
15. Governance findings and missing evidence: governance gates, finding IDs/severities,
    evidence, impact, recommendations and missing/unreadable artifacts.
16. Final disposition: integrated stage disposition and an explicit statement that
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


## Causal falsification update: 5 December 2026

The independent review keeps the original warning visible: future-media lead omnibus Wald chi-square 35.8313 (15 df), p=0.00186959. No individual channel passes BH adjustment. The circular-shift placebo is non-significant (p=0.6087824, 500 seeded shifts), but it only compares a contemporaneous spend/KPI partial-R-squared statistic with phase-shifted panels; it does not prove the absence of reverse targeting or confounding.

Supplemental summaries show strong month-patterns in spend, moderate co-movement among channels and weak/mixed raw within-geo lead correlations. These facts leave several explanations plausible, not verified. The panel is simulated and the model is not cleared for campaign decisions.

See the independent causal falsification review (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/reports/CAUSAL_FALSIFICATION_REVIEW.md). Status remains `NO_EXPERIMENTS_AVAILABLE` and `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`; no channel ranking or budget recommendation is approved.


## Current evidence snapshot and report currency: 6 December 2026

The stakeholder report reflects the reporting implementation merged by PR #67 and the retained analytical evidence listed below; its latest complete saved-evidence build is linked in the verification record, and PR #68 made no changes to report-generation code.

| Evidence area | Source | Result to preserve in the report |
|---|---|---|
| Primary standard AKS model | Run #47525444481 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47525444481), artifact #15935818860 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47525444481/artifacts/15935818860) | Meridian 2.2.2, four chains, 62 training-only knots, 13-week holdout. Geo-week R² 0.7392 / wMAPE 21.19%; national R² -0.0295 / wMAPE 3.59%. |
| Prior-aware posterior diagnostics | Saved primary posterior plus corrected prior classification | 662 scalar rows; 6 deterministic-prior N/A; 656 stochastic; 655 assessed R-hat; `tau_g[Geo10]` unassessed; 252/655 above 1.01; maximum 1.0715; 94/4,000 divergences; strict convergence FAIL. |
| Sensitivity and falsification | Run #47414190377 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377), artifact #15894617255 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377/artifacts/15894617255) | 7 COMPLETE, 0 PARTIAL, 0 FAILED, 0 NOT_RUN; 0/7 decision-evidence eligible; ranking stability withheld. Future-media lead is a falsification warning, not proof of reverse causality. Circular-shift placebo is not proof of causal validity. |
| Geographic transportability supplement | Run #47529071237 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47529071237), artifact #15936536943 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47529071237/artifacts/15936536943) | Separate 32/8 spatial split across 156 weeks; all eight individual geographies negative R²; pooled geo-week R² 0.5508; national R² -2.6615; positive overprediction bias. |
| Experiment readiness | Retained evidence register | `NO_EXPERIMENTS_AVAILABLE`; no experimental calibration is claimed. |
| ROI and budget reporting | Current saved-evidence review bundle | Native per-channel baseline and optimized ROI/mROI, posterior intervals, allocation tables and raw baseline/optimized budget exports are retained as model-conditional evidence. |

### Release status displayed in HTML

Show two separate statuses.

- Portfolio/software: `COMPLETE` as a v1.0.0 release candidate. The verified implementation baseline is `37185c71da6e791ada0999d2d97441a966257b9e`; main-commit CI #47557985949 and PR #68 exact-head CI/saved-posterior verification #47557790733 passed. PR #67 packaging #47556926065 and integrated report review #47556926108 passed. The latest report bundle is artifact #15948840093 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926108/artifacts/15948840093), SHA-256 `b664e95c5b825c18f17e4c2e43e568f7bb74b59e2b0554d4b2af86b291f92f26`. The independent review, tag and GitHub Release remain pending.
- Statistical/campaign use: `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`. The strict convergence gate fails, sensitivity has 0/7 eligible scenarios, national predictive performance is weak, the geographic supplement does not establish transportability, and genuine experiment evidence is absent.

### Current merged-main stakeholder bundle

The latest full integrated clean-room and saved-evidence review is PR #67 run #47556926108 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926108), with stakeholder bundle artifact #15948840093 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926108/artifacts/15948840093), archive SHA-256 `b664e95c5b825c18f17e4c2e43e568f7bb74b59e2b0554d4b2af86b291f92f26`. The report implementation was merged by PR #67; PR #68 changed only workflow labels and the sensitivity workflow trigger guard, not report-generation code.

The current report presents the primary model configuration and provenance, temporal predictive metrics, strict posterior convergence checklist, six deterministic-prior N/A values and stochastic `tau_g[Geo10]` unassessed, all seven sensitivity execution statuses and the separate 0/7 eligibility result, falsification interpretation, all eight supplementary geography rows, ROI/mROI uncertainty, per-channel baseline and optimized ROI/mROI, both budget exports, experiment readiness and governance findings. It explicitly separates software completion from campaign-use approval.

The 32/8 geographic review is supplementary and is not substituted for the primary 13-week temporal holdout. The eight negative individual geography scores, pooled score and national score remain separately labelled because they use different aggregation units. The report retains positive overprediction bias and the uncertainty from using only eight held-out geography clusters.

The optional native `geo_level_metrics.csv` export is distinct from the supplementary geography assessment. The current renderer does not imply that the supplementary geography rows are unavailable. Earlier HTML artifacts used superseded model or report revisions and must not be reused as the current stakeholder output.

The report is generated from saved evidence. It does not fit Meridian, rerun MCMC, change the posterior or grant statistical approval. Campaign-use remains `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`; the integrated disposition remains BLOCKED and technical readiness remains NOT_READY.