# Project Integration Completion Report

Repository: sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION)  
Date: 5 December 2026  
Earlier engineering integration snapshot: `121d6fd8eda9d5367bda6722ac9982c825787bf2`

## 1. Integration outcome

All requested independent engineering contributions remain integrated into `main`. The reporting implementations were reconciled, the renamed sensitivity workflow and review handoff are aligned, and the sensitivity workflow's interruption-recovery behavior is present in the authoritative workflow.

The latest main-branch CI run #47414190187 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190187), on main SHA `121d6fd8eda9d5367bda6722ac9982c825787bf2`, passed on Python 3.11 and 3.12. The latest release-packaging run #47413450501 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47413450501) also passed on both versions, including wheel/sdist installation and CLI smoke checks.

The authoritative recovery-triggered sensitivity run #47414190377 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377) is now terminal with workflow conclusion `success`. All seven standard-profile scenario jobs and the aggregation job completed; the manifest records 7 COMPLETE, 0 PARTIAL, 0 FAILED, 0 NOT_RUN. None of the seven scenarios passed decision-evidence eligibility, because all failed convergence/R-hat and divergence gates. The matrix is execution-complete but not statistically accepted; ranking stability is correctly withheld.

The exact-run saved-evidence post-fit review #47434253362 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47434253362) also completed and uploaded artifact #15895710535 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47434253362/artifacts/15895710535), including the self-contained stakeholder HTML. Its integrated disposition is `BLOCKED`, with governance technical readiness `NOT_READY`; review generation success is not analytical acceptance.

Engineering status: integrated; latest main CI and release packaging checks pass.  
Analytical status: seven-scenario execution complete; 0/7 eligible; primary-model, predictive, falsification, geographic and allocation warnings remain; integrated review is BLOCKED.  
Campaign-use status: `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`.

The latest audited main SHA above is a documentation-only follow-up to the prior engineering integration; it does not change model code, sampling settings or analytical gates.

## 2. Pull-request disposition

| PR | Final disposition | Integration record |
|---|---|---|
| #30: project neutrality and workflow integration (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/30) | Merged | `8b5fdbdd837a9e308f2b368d498cf56b39418967` |
| #27: allocation robustness review (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/27) | Merged | `dad9254876b1e229dc6efb9ddfd9867c502dbdb8` |
| #28: fail-closed governance (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/28) | Merged | `d26249e0f9b3623b16f5952635815d01ca455d0f` |
| #26: comprehensive stakeholder reporting (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/26) | Closed, not merged | Its complete reporting implementation was selected and incorporated through #34 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/34). |
| #29: alternative stakeholder reporting (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/29) | Closed, not merged | Redundant renderer was not merged. Its unique useful tests were incorporated through #34. |
| #31: interruption provenance recovery (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/31) | Closed, not merged | Superseded by #36 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/36), which integrated the recovery behavior onto the renamed workflow paths. |
| #34: reporting reconciliation (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/34) | Merged | `5f3db2ae5c2c7770655b2fd3fc7dc326dd7c419a` |
| #36: recovery on renamed evidence lane (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/36) | Merged | `32bf7c58b96f94dc4b586059fa9b993fb990d328` |
| #39: CLI entry-point CI checks (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/39) | Merged | `8eeed5268984827c7129942d57c68008f05861da` |

PR #32 was already merged before this integration and is preserved. PR #31 was not forced into main after a concurrent recovery PR (#36) had merged the same work. Its close comment records the superseding PR and confirms no scenario was marked complete by the code merge.

There are no remaining open duplicates among the requested contribution PRs. The separate draft acceptance-report PR #38 is outside this integration scope.

## 3. Conflict resolution and selected implementation

### Project identity and workflow rename: PR #30

PR #30 was integrated first. The evidence workflow is now `.github/workflows/sensitivity-evidence.yml`, named MMM sensitivity and falsification evidence. The post-fit workflow listens for that exact workflow name, validates the renamed file path, and downloads the consolidated sensitivity/falsification artifact using the matching artifact pattern.

The pre-existing single-execution lock was retained:

- Concurrency lock: one workflow run at a time (`cancel-in-progress: false`).
- `cancel-in-progress: false`
- Sensitivity job: `max-parallel: 1`, 360-minute timeout
- Automatic evidence execution remains main-only; manual dispatch rejects non-main refs.

The aggregate workflow continues to discover the sensitivity and falsification outputs under the renamed paths. The aggregator's recursive falsification lookup is retained, so a nested `falsification_results.json` is discoverable without making missing falsification evidence a pass.

### Allocation review: PR #27

The independent allocation report is present at `reports/FINAL_ALLOCATION_ROBUSTNESS_REVIEW.md`. Its disposition remains `review_required`, with `not_an_approval = true`.

It distinguishes mechanical budget feasibility and historical-spend support from statistical allocation robustness, geographic transferability and campaign-use approval. Incomplete scenario evidence is not recoded as zero effects or as seven completed fits.

### Governance: PR #28

The governance implementation, tests and model-governance documentation are merged. Missing, malformed, contradictory or inconsistent evidence remains fail-closed; it cannot silently become PASS. The decision-use status remains:

`NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`

A technical readiness result or report-generation success is not treated as authorization to use the simulated-data results in a real campaign.

### Stakeholder reporting: PRs #26 and #29

PR #26 was selected because its renderer provides the broader, more complete report: sixteen stakeholder sections, scenario-level status and eligibility, run and panel provenance, model-health/convergence details, predictive and falsification evidence, allocation and experiment readiness, governance findings, and an integrated final disposition. Missing evidence remains unavailable, warning/blocked/failed states remain visible, and ranking stability is withheld unless the seven-scenario evidence is complete, eligible and lineage-compatible.

PR #29's renderer was not merged over this implementation. Its distinct regressions for an upstream `APPROVED` value not overriding report policy, caller-specified output paths, and self-contained offline HTML were added to the selected test suite. The selected reporting fixture was also updated to PR #32's current sampling execution values (batch 10 / batch 5 / parallel 1). The report retains the fixed non-approval policy and embedded-CSS-only output.

### Sensitivity workflow interruption recovery: PRs #31 and #36

The recovery logic was reconciled with the PR #30 rename and landed through PR #36. The final workflow captures the process return code when the runner remains available, writes structured `ProcessExit` failure evidence for a captured non-zero process exit, and preserves execution outcome, exit code and interruption notes in the aggregator's scenario register.

The distinctions are retained:

- Captured non-zero process exit without a model manifest: `FAILED` with `ProcessExit` and exact exit code. The exit code alone does not prove an out-of-memory cause.
- Cancellation or an unknown/no captured return code: `PARTIAL`; no model failure is inferred.
- External runner shutdown before recovery can execute: the started record remains visible, and aggregation reports that the terminal cause is unavailable.

The final workflow and aggregator use the renamed sensitivity paths and preserve PR #32's memory settings and diagnostics. PR #36's exact-head CI passed; PR #31 was closed as a duplicate/superseded branch rather than merged on top.

## 4. PR #32 analytical and sampling controls preserved

The standard sampling profile remains:

| Control | Required value |
|---|---:|
| Chains | 4 |
| Adaptation draws per chain | 1,000 |
| Burn-in draws per chain | 500 |
| Retained posterior draws per chain | 1,000 |
| Prior draws | 500 |
| Seed | 2026 |
| Holdout | 13 weeks |
| Relative spend constraint | 0.30 |

Execution controls remain separate from the sampling counts:

| Execution control | Required value |
|---|---|
| Posterior chain batches | `[1, 1, 1, 1]` |
| Prior sampling batch size | 10 |
| Posterior reconstruction batch size | 5 |
| Sampler `parallel_iterations` | 1 |

The R-hat threshold remains 1.01 and the zero-divergence requirement remains unchanged. An assessed finite positive bulk ESS remains mandatory for evidence eligibility; no universal numerical ESS minimum was invented. Shared ArviZ bulk-ESS diagnostics, eligibility gating, and cgroup/process-RSS memory telemetry remain in place.

No contribution merged in this integration changes the model assumptions, standard sample counts, seed, holdout, spend constraint, convergence thresholds or falsification design.

## 5. Final verification evidence

### Final main-branch CI

Latest workflow run: #47414190187 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190187)  
Commit: `121d6fd8eda9d5367bda6722ac9982c825787bf2`  
Conclusion: success

| Check | Python 3.11 | Python 3.12 |
|---|---|---|
| Install application and development dependencies | PASS | PASS |
| Installed CLI smoke checks | PASS | PASS |
| Ruff | PASS | PASS |
| Full pytest suite | PASS: latest acceptance count: 203 passed, 1 optional Meridian-dependent skip | PASS: latest acceptance count: 203 passed, 1 optional Meridian-dependent skip |
| Pinned panel validation (Polars/DuckDB) | PASS | PASS |
| Chronological OLS benchmark | PASS | PASS |
| Training-only channel identifiability | PASS | PASS |
| Baseline evidence artifact upload | PASS | PASS |

The latest run's job records confirm every listed check passed on both Python versions. The 203-passed / 1-skipped count is recorded by main CI run #47410885317 on the same application code; the newer main commit changes only the sensitivity workflow's one-time recovery trigger.

The CLI smoke step explicitly invokes `mmm-lab --help`, `mmm-review --help`, and `python -m mmm_decision_lab.reporting --help`. The workflow also exercises the installed `mmm-lab validate` and `mmm-lab run --baseline-only` commands, and the identifiability module entry point.

The single skipped test is the optional real Meridian builder integration test, which uses `pytest.importorskip("meridian.data.data_frame_input_data_builder")`; the normal CI dependency install is `.[dev]`, not the optional Meridian extra. It is therefore skipped when that optional package is not installed, rather than reported as a test failure.

### Latest release packaging

Workflow run: #47413450501 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47413450501)  
Conclusion: success on Python 3.11 and 3.12.

Both jobs built the wheel and source distribution, installed each distribution into a clean environment, ran `pip check`, and smoke-tested the installed CLI/reporting entry points.

### Contribution PR CI

| PR / run | Result |
|---|---|
| PR #30: run #47370146076 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47370146076) | Python 3.11 and 3.12 CI passed; optional Meridian fit run #47370146241 also passed. |
| PR #27: run #47358704880 | CI passed. |
| PR #28: run #47359302645 | CI passed. |
| PR #34: run #47371695731 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47371695731) | Python 3.11 and 3.12: Ruff passed; 193 passed, 1 skipped each. |
| PR #36: run #47372326029 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47372326029) | Exact PR head; Python 3.11 and 3.12: Ruff passed; 196 passed, 1 skipped each. |
| PR #39: run #47373465259 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47373465259) | Exact PR head; Python 3.11 and 3.12: CLI smoke checks, Ruff and 196 passed / 1 skipped each passed. |

The final main-branch CI run #47373696669 re-ran the full matrix against the merged main commit, including the new CLI checks.

## 6. Sensitivity analysis execution: final outcome

The recovery-triggered standard sensitivity matrix is run #47414190377 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377), main SHA `121d6fd8eda9d5367bda6722ac9982c825787bf2`. Its guard, falsification job, all seven standard-profile scenario jobs and the aggregate job completed successfully.

| Scenario | Job result | Model result |
|---|---|---|
| Reference geometric lag 8 / Hill / default prior | Success | COMPLETE, health FAIL, max R-hat 1.0901, 97 divergences, ineligible |
| Binomial lag 8 / Hill / default prior | Success | COMPLETE, health FAIL, max R-hat 1.0973, 95 divergences, ineligible |
| Geometric lag 4 / Hill / default prior | Success | COMPLETE, health FAIL, max R-hat 1.1212, 630 divergences, ineligible |
| Geometric lag 12 / Hill / default prior | Success | COMPLETE, health FAIL, max R-hat 1.0788, 154 divergences, ineligible |
| Geometric lag 8 / no saturation / default prior | Success | COMPLETE, health PASS, max R-hat 1.0329, 22 divergences, ineligible |
| Geometric lag 8 / Hill / lower-centre prior | Success | COMPLETE, health PASS, max R-hat 1.0709, 79 divergences, ineligible |
| Geometric lag 8 / Hill / wider prior | Success | COMPLETE, health PASS, max R-hat 1.0935, 117 divergences, ineligible |

All seven use the standard four-chain profile and share panel SHA-256 `88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7`, seed 2026, the final 13-week holdout and analysis commit `121d6fd8eda9d5367bda6722ac9982c825787bf2`. All seven have parameters above R-hat 1.01 and non-zero divergences. Three Meridian native health results are PASS, but those scenarios still fail the independent convergence gate.

The aggregate artifact is #15894617255 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377/artifacts/15894617255). It records 7 COMPLETE, 0 PARTIAL, 0 FAILED, 0 NOT_RUN; 0/7 decision-evidence eligible. The empty ranking-stability output is an intentional withholding because no scenario is eligible. Do not treat successful execution, model-health PASS or generated ROI/allocation CSVs as statistical approval.

The exact-run integrated review #47434253362 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47434253362) completed and uploaded stakeholder review artifact #15895710535. Its pipeline is `BLOCKED`, and governance is `NOT_READY`. It also retains the current falsification warning (future-media lead p=0.00187; circular-shift placebo p=0.6088), the archived-primary hash limitation, geographic holdout weakness, allocation `review_required` with ten warnings, and `NO_EXPERIMENTS_AVAILABLE`.

The remaining dependency is no longer execution of the initial seven scenarios. It is statistical remediation/validation, a full standard-profile AKS candidate review, stronger geographic and allocation evidence, genuine experiment calibration, and a fresh-clone reproducibility exercise.
## 7. Completion statement

The engineering integration remains complete. PR #30, #27, #28, #34, #36 and #39 are merged. The useful work from PR #26 and #29 is incorporated through #34; PR #31 is closed as superseded by #36. The renamed evidence workflow, review handoff, artifact paths, governance controls, stakeholder renderer, process-interruption provenance, tests, package installation and CLI entry points are integrated. Latest main CI and release packaging checks are green.

Remaining project dependency: remediate and independently validate model convergence; validate the full standard-profile training-only AKS candidate; strengthen geographic/generalization and allocation robustness evidence; obtain genuine experimental calibration data where real-world claims are intended; and complete a fresh-clone end-to-end reproduction before reconsidering release readiness. The seven-scenario execution and post-fit report generation are complete, but their analytical disposition remains BLOCKED.


## Causal falsification independent review: 5 December 2026

The independent analysis is documented in CAUSAL_FALSIFICATION_REVIEW.md (Link: CAUSAL_FALSIFICATION_REVIEW.md), with machine-readable evidence and supporting CSVs. It audited sensitivity/falsification workflow #47414190377 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377), artifact #15894617255, and integrated review #47434253362 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47434253362), artifact #15895710535.

Original lead p=0.00186959 and circular-shift p=0.6087824 are unchanged. The omnibus remains below 0.05 under a conventional finite-cluster F-reference sensitivity (p=0.01476); no channel survives BH. The new evidence narrows plausible explanations but does not distinguish them. No implementation code was changed and no parallel diagnostic framework was added.

Verdict: The warning remains; its explanation is clearer. Integrated readiness remains BLOCKED; `NO_EXPERIMENTS_AVAILABLE` and `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS` remain in force.


## Current project and release disposition: 6 December 2026

The verified implementation baseline for this release is `37185c71da6e791ada0999d2d97441a966257b9e`. PR #67 documentation and stakeholder-report integration and PR #68 workflow repair are merged; PR #69 is documentation-only.

Portfolio/software status: `COMPLETE` as a v1.0.0 release candidate. Main-commit CI #47557985949 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47557985949) passed on Python 3.11 and 3.12. Exact-head PR #68 CI and saved-posterior verification #47557790733 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47557790733) passed. PR #67 package verification #47556926065 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926065) and full clean-room/report review #47556926108 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926108) passed. The integrated report bundle is artifact #15948840093 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926108/artifacts/15948840093), SHA-256 `b664e95c5b825c18f17e4c2e43e568f7bb74b59e2b0554d4b2af86b291f92f26`. The tag and GitHub Release remain unpublished pending independent review.

Statistical/campaign-use status: `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`. The primary AKS fit fails the strict convergence gate. Sensitivity execution is complete at 7/7 but no scenario is decision-evidence eligible. The independent geographic holdout does not establish transportability, the national temporal predictive result is weak, and genuine experiment evidence is unavailable. The integrated review remains BLOCKED and technical readiness remains NOT_READY.

## Current primary and independent evidence

- Primary AKS: workflow #47525444481 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47525444481), artifact #15935818860. Meridian 2.2.2, four chains and 62 training-only knots. Geo-week temporal holdout R² 0.7392 / wMAPE 21.19%; national R² -0.0295 / wMAPE 3.59%. Prior-aware strict convergence FAIL: six deterministic-prior scalars N/A, 655/656 stochastic R-hat defined, `tau_g[Geo10]` unassessed, 252/655 above 1.01, maximum 1.071535 and 94/4,000 divergences.
- Sensitivity and falsification: run #47414190377 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377), artifact #15894617255. Seven COMPLETE, zero PARTIAL, zero FAILED and zero NOT_RUN; 0/7 decision-evidence eligible. Ranking stability is withheld. The future-media lead is a warning, not proof of reverse causality; the circular-shift placebo does not prove causal validity.
- Geographic transportability: run #47529071237 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47529071237), artifact #15936536943. Separate 32/8 post-fit split over 156 weeks; eight of eight held-out geographies have negative individual R² and overprediction; pooled geo-week R² 0.5508; national R² -2.6615. It is distinct from the 13-week temporal holdout and does not establish real-market transportability.
- Saved-posterior restoration: run #47542460150 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47542460150), artifact #15942610117. The retained posterior was restored and diagnostics recomputed without MCMC or posterior resampling; strict convergence FAIL is unchanged.
- ROI and budget outputs: The current stakeholder report retains per-channel baseline and optimized ROI/mROI, posterior intervals and both raw Meridian budget exports. These are descriptive, model-conditional outputs, not approved channel rankings or recommendations.

## Current-main verification

- Main-commit CI: run #47557985949 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47557985949), success on `37185c71da6e791ada0999d2d97441a966257b9e` (Python 3.11 and 3.12).
- Release packaging: PR #67 run #47556926065 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926065), wheel and source distribution build/install success on Python 3.11 and 3.12.
- Clean-clone and saved-evidence review: PR #67 run #47556926108 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926108), success; artifact #15948840093 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926108/artifacts/15948840093), SHA-256 `b664e95c5b825c18f17e4c2e43e568f7bb74b59e2b0554d4b2af86b291f92f26`.

## Stakeholder report verification

The exact-main HTML presents current primary provenance, the strict convergence checklist and prior-aware classifications, the difference between sensitivity execution and decision eligibility, the separate spatial and temporal holdouts, all eight held-out geography rows, falsification interpretation, ROI/mROI uncertainty, per-channel baseline and optimized ROI/mROI, both raw budget exports, experiment readiness and the separate software and campaign-use statuses. The supplementary geography rows are present and are not described as missing.

The project is a complete software release candidate, not a statistically approved campaign model. No version tag or GitHub Release is claimed. Preserve `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS` until separate evidence supports a different decision.