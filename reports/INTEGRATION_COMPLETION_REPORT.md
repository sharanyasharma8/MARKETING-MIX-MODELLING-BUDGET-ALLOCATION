# Account 1 — Integration Completion Report

**Repository:** [sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION)  
**Date:** 5 December 2026  
**Latest audited main SHA:** `121d6fd8eda9d5367bda6722ac9982c825787bf2`

## 1. Integration outcome

All requested independent engineering contributions remain integrated into `main`. The reporting implementations were reconciled, the renamed sensitivity workflow and review handoff are aligned, and Account 3's interruption-recovery behavior is present in the authoritative workflow.

The latest main-branch CI run [#47414190187](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190187), on main SHA `121d6fd8eda9d5367bda6722ac9982c825787bf2`, passed on Python 3.11 and 3.12. The latest release-packaging run [#47413450501](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47413450501) also passed on both versions, including wheel/sdist installation and CLI smoke checks.

The latest recovery-triggered sensitivity run is [#47414190377](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377). Its workflow-level state is still shown as `queued`, while child jobs show the main guard and falsification complete, the reference scenario running, and six scenarios queued. No corrected scenario in this recovery run had a terminal model result at the latest check. The preceding attempt #47408638621 produced a reference fit that failed convergence/health eligibility; that is prior-run evidence, not a terminal result for the current recovery run.

The saved-evidence post-fit review workflow [#47414333974](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414333974) completed and uploaded artifact #15882179920. Review-workflow success confirms report assembly only; inspect its recorded input run IDs and stage results before treating its outputs as the authoritative review of the active recovery run.

**Engineering status:** integrated and passing current main CI and packaging checks.  
**Analytical status:** blocked pending the corrected sensitivity matrix, model diagnostics and integrated post-fit review.  
**Campaign-use status:** `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`.

The latest audited main SHA above is a documentation-only follow-up to the prior engineering integration; it does not change model code, sampling settings or analytical gates.

## 2. Pull-request disposition

| PR | Final disposition | Integration record |
|---|---|---|
| [#30 — project neutrality and workflow integration](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/30) | **Merged** | `8b5fdbdd837a9e308f2b368d498cf56b39418967` |
| [#27 — allocation robustness review](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/27) | **Merged** | `dad9254876b1e229dc6efb9ddfd9867c502dbdb8` |
| [#28 — fail-closed governance](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/28) | **Merged** | `d26249e0f9b3623b16f5952635815d01ca455d0f` |
| [#26 — comprehensive stakeholder reporting](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/26) | **Closed, not merged** | Its complete reporting implementation was selected and incorporated through [#34](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/34). |
| [#29 — alternative stakeholder reporting](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/29) | **Closed, not merged** | Redundant renderer was not merged. Its unique useful tests were incorporated through #34. |
| [#31 — interruption provenance recovery](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/31) | **Closed, not merged** | Superseded by [#36](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/36), which integrated the recovery behavior onto the renamed workflow paths. |
| [#34 — Account 1 reporting reconciliation](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/34) | **Merged** | `5f3db2ae5c2c7770655b2fd3fc7dc326dd7c419a` |
| [#36 — recovery on renamed evidence lane](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/36) | **Merged** | `32bf7c58b96f94dc4b586059fa9b993fb990d328` |
| [#39 — CLI entry-point CI checks](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/39) | **Merged** | `8eeed5268984827c7129942d57c68008f05861da` |

PR #32 was already merged before this integration and is preserved. PR #31 was not forced into main after a concurrent recovery PR (#36) had merged the same work. Its close comment records the superseding PR and confirms no scenario was marked complete by the code merge.

There are no remaining open duplicates among the requested contribution PRs. The separate draft acceptance-report PR #38 is outside this integration scope.

## 3. Conflict resolution and selected implementation

### Project identity and workflow rename — PR #30

PR #30 was integrated first. The evidence workflow is now `.github/workflows/sensitivity-evidence.yml`, named **MMM sensitivity and falsification evidence**. The post-fit workflow listens for that exact workflow name, validates the renamed file path, and downloads the consolidated sensitivity/falsification artifact using the matching artifact pattern.

The pre-existing single-execution lock was retained:

- Concurrency group: `account3-standard-evidence-refs/heads/main`
- `cancel-in-progress: false`
- Sensitivity job: `max-parallel: 1`, 360-minute timeout
- Automatic evidence execution remains main-only; manual dispatch rejects non-main refs.

The aggregate workflow continues to discover the sensitivity and falsification outputs under the renamed paths. The aggregator's recursive falsification lookup is retained, so a nested `falsification_results.json` is discoverable without making missing falsification evidence a pass.

### Allocation review — PR #27

The independent allocation report is present at `reports/FINAL_ALLOCATION_ROBUSTNESS_REVIEW.md`. Its disposition remains **`review_required`**, with `not_an_approval = true`.

It distinguishes mechanical budget feasibility and historical-spend support from statistical allocation robustness, geographic transferability and campaign-use approval. Incomplete scenario evidence is not recoded as zero effects or as seven completed fits.

### Governance — PR #28

The governance implementation, tests and model-governance documentation are merged. Missing, malformed, contradictory or inconsistent evidence remains fail-closed; it cannot silently become PASS. The decision-use status remains:

`NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`

A technical readiness result or report-generation success is not treated as authorization to use the simulated-data results in a real campaign.

### Stakeholder reporting — PRs #26 and #29

PR #26 was selected because its renderer provides the broader, more complete report: sixteen stakeholder sections, scenario-level status and eligibility, run and panel provenance, model-health/convergence details, predictive and falsification evidence, allocation and experiment readiness, governance findings, and an integrated final disposition. Missing evidence remains unavailable, warning/blocked/failed states remain visible, and ranking stability is withheld unless the seven-scenario evidence is complete, eligible and lineage-compatible.

PR #29's renderer was not merged over this implementation. Its distinct regressions for an upstream `APPROVED` value not overriding report policy, caller-specified output paths, and self-contained offline HTML were added to the selected test suite. The selected reporting fixture was also updated to PR #32's current sampling execution values (batch 10 / batch 5 / parallel 1). The report retains the fixed non-approval policy and embedded-CSS-only output.

### Account 3 interruption recovery — PRs #31 and #36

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

No contribution merged in this integration changes Account 3's model assumptions, standard sample counts, seed, holdout, spend constraint, convergence thresholds or falsification design.

## 5. Final verification evidence

### Final main-branch CI

**Latest workflow run:** [#47414190187](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190187)  
**Commit:** `121d6fd8eda9d5367bda6722ac9982c825787bf2`  
**Conclusion:** success

| Check | Python 3.11 | Python 3.12 |
|---|---|---|
| Install application and development dependencies | PASS | PASS |
| Installed CLI smoke checks | PASS | PASS |
| Ruff | PASS | PASS |
| Full pytest suite | PASS — latest acceptance count: 203 passed, 1 optional Meridian-dependent skip | PASS — latest acceptance count: 203 passed, 1 optional Meridian-dependent skip |
| Pinned panel validation (Polars/DuckDB) | PASS | PASS |
| Chronological OLS benchmark | PASS | PASS |
| Training-only channel identifiability | PASS | PASS |
| Baseline evidence artifact upload | PASS | PASS |

The latest run's job records confirm every listed check passed on both Python versions. The 203-passed / 1-skipped count is recorded by main CI run #47410885317 on the same application code; the newer main commit changes only the sensitivity workflow's one-time recovery trigger.

The CLI smoke step explicitly invokes `mmm-lab --help`, `mmm-review --help`, and `python -m mmm_decision_lab.reporting --help`. The workflow also exercises the installed `mmm-lab validate` and `mmm-lab run --baseline-only` commands, and the identifiability module entry point.

The single skipped test is the optional real Meridian builder integration test, which uses `pytest.importorskip("meridian.data.data_frame_input_data_builder")`; the normal CI dependency install is `.[dev]`, not the optional Meridian extra. It is therefore skipped when that optional package is not installed, rather than reported as a test failure.

### Latest release packaging

**Workflow run:** [#47413450501](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47413450501)  
**Conclusion:** success on Python 3.11 and 3.12.

Both jobs built the wheel and source distribution, installed each distribution into a clean environment, ran `pip check`, and smoke-tested the installed CLI/reporting entry points.

### Contribution PR CI

| PR / run | Result |
|---|---|
| PR #30 — [run #47370146076](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47370146076) | Python 3.11 and 3.12 CI passed; optional Meridian fit run #47370146241 also passed. |
| PR #27 — run #47358704880 | CI passed. |
| PR #28 — run #47359302645 | CI passed. |
| PR #34 — [run #47371695731](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47371695731) | Python 3.11 and 3.12: Ruff passed; 193 passed, 1 skipped each. |
| PR #36 — [run #47372326029](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47372326029) | Exact PR head; Python 3.11 and 3.12: Ruff passed; 196 passed, 1 skipped each. |
| PR #39 — [run #47373465259](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47373465259) | Exact PR head; Python 3.11 and 3.12: CLI smoke checks, Ruff and 196 passed / 1 skipped each passed. |

The final main-branch CI run #47373696669 re-ran the full matrix against the merged main commit, including the new CLI checks.

## 6. Account 3 analytical execution — current remaining dependency

The current recovery-triggered standard sensitivity run is [#47414190377](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377), launched from main SHA `121d6fd8eda9d5367bda6722ac9982c825787bf2`. Its workflow-level API status remains `queued`, but the child-job state is more informative:

| Job | Latest observed state | Interpretation |
|---|---|---|
| Authoritative-main guard | Complete / success | Correct main-branch guard passed |
| Pinned-panel falsification | Complete / success | Execution passed; inspect this run's artifact for numerical results |
| Reference geometric lag-8 scenario | In progress | Standard-profile fit is running again |
| Other six scenarios | Queued | No terminal model results yet |

At this observation point, the current recovery matrix has **0/7 execution-complete**, **1/7 running**, and **6/7 queued**. The fact that earlier run #47408638621 had one completed reference fit does not make that scenario terminal in the current recovery run.

The earlier reference fit from run #47408638621 is retained as useful prior diagnostic evidence, but it was not decision-evidence eligible: max R-hat 1.09012, 330 assessed parameters above 1.01, 97 divergent transitions, minimum bulk ESS 31.45, and Meridian native health `FAIL`. The current run must produce its own terminal artifact and diagnostics; do not carry forward the old values as if they were the current attempt's results. The scalar-safe R-hat exporter correction in PR #50 remains merged, and the current rerun is intended to recover the stalled matrix lane without changing the sampling profile or statistical thresholds.

The saved-evidence post-fit review [#47414333974](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414333974) completed and uploaded artifact #15882179920. Before treating it as the current matrix review, verify that its input sensitivity run ID and scenario manifests correspond to #47414190377 rather than the earlier #47408638621 attempt. A successful assembly workflow does not imply that sensitivity or model-health gates pass.

The seven-scenario aggregate and cross-scenario ranking stability remain unestablished for the current recovery run. Once all seven jobs are terminal, inspect scenario manifests, model-health/convergence diagnostics and panel/code lineage, run the aggregator, and regenerate the integrated review and stakeholder HTML from that exact evidence. The allocation review remains `review_required`, and campaign-use status remains `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`.

## 7. Completion statement

**The Account 1 engineering integration remains complete.** PR #30, #27, #28, #34, #36 and #39 are merged. The useful work from PR #26 and #29 is incorporated through #34; PR #31 is closed as superseded by #36. The renamed evidence workflow, review handoff, artifact paths, governance controls, stakeholder renderer, process-interruption provenance, tests, package installation and CLI entry points are integrated. Latest main CI and release packaging checks are green.

**Remaining project dependency:** complete and assess the current recovery-triggered seven-scenario standard matrix, establish whether the primary model and candidate satisfy their statistical gates, complete allocation robustness review, and verify that the saved-evidence review and stakeholder HTML consume that exact run. Engineering CI success does not resolve these analytical acceptance requirements.
