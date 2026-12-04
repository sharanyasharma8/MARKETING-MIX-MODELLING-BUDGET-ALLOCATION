# Account 1 — Integration Completion Report

**Repository:** [sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION)  
**Date:** 4 December 2026  
**Verified integration main SHA:** `8eeed5268984827c7129942d57c68008f05861da`

## 1. Integration outcome

All requested independent engineering contributions are integrated into `main`. The conflicting reporting implementations were reconciled rather than merged over one another, the renamed sensitivity workflow and its review handoff remain aligned, and the Account 3 recovery behavior is present on the authoritative workflow.

The final integrated code passed the repository's main-branch CI matrix on Python 3.11 and 3.12. The installed package and CLI entry points were explicitly smoke-tested. No new sensitivity matrix was manually dispatched as part of this integration.

**Engineering status:** ready for Account 3's final standard evidence execution.  
**Analytical status:** still pending; the seven-scenario run has not completed.  
**Campaign-use status:** `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`.

The SHA above is the verified code-integration commit. This report is committed as a subsequent documentation-only change on top of it.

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

**Workflow run:** [#47373696669](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47373696669)  
**Commit:** `8eeed5268984827c7129942d57c68008f05861da`  
**Conclusion:** success

| Check | Python 3.11 | Python 3.12 |
|---|---|---|
| Install application and development dependencies | PASS | PASS |
| CLI smoke checks | PASS | PASS |
| Ruff | PASS — all checks passed | PASS — all checks passed |
| Full pytest suite | 196 passed, 1 skipped | 196 passed, 1 skipped |
| Pinned panel validation (Polars/DuckDB) | PASS | PASS |
| Chronological OLS benchmark | PASS | PASS |
| Training-only channel identifiability | PASS | PASS |
| Baseline evidence artifact upload | PASS | PASS |

The CLI smoke step explicitly invokes `mmm-lab --help`, `mmm-review --help`, and `python -m mmm_decision_lab.reporting --help`. The workflow also exercises the installed `mmm-lab validate` and `mmm-lab run --baseline-only` commands, and the identifiability module entry point.

The single skipped test is the optional real Meridian builder integration test, which uses `pytest.importorskip("meridian.data.data_frame_input_data_builder")`; the normal CI dependency install is `.[dev]`, not the optional Meridian extra. It is therefore skipped when that optional package is not installed, rather than reported as a test failure.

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

## 6. Account 3 analytical execution — remaining dependency

The code integration is complete, but no new seven-scenario result is claimed.

- Current main workflow run: [#47372528953](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47372528953), head `32bf7c58b96f94dc4b586059fa9b993fb990d328`. It is **pending** and has no jobs yet.
- Legacy run: [#47353511700](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47353511700), head `76f773fdd73397fcfb6df2c234831bfbe2772fd2`. It remains queued at workflow level with older scenario jobs failed, queued or in progress. It uses the shared concurrency group and is preventing the latest run from acquiring the execution lane.
- Earlier workflow attempts #47362654412 and #47370995516 are cancelled; they are not final analytical evidence.

The current main pending run is the push-triggered run created by the recovery script update; it has not started any scenario jobs. No manual matrix dispatch was performed during this integration. Account 3 must resolve the older run occupying the shared lane, then inspect/continue the current-main run. Only uploaded terminal artifacts and the aggregator's final eligibility results can establish scenario completion. The seven scenarios must not be marked complete, statistically stable or decision-evidence eligible based on engineering CI.

The allocation review remains `review_required`, and campaign-use status remains `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`.

## 7. Completion statement

**Account 1 integration is complete.** PR #30, #27, #28, #34, #36 and #39 are merged. The useful work from PR #26 and #29 is incorporated through #34; PR #31 is closed as superseded by #36. The renamed evidence workflow, review handoff, artifact paths, governance controls, stakeholder renderer, process-interruption provenance, tests, package installation and CLI entry points are integrated and verified on main.

**Remaining dependency:** Account 3 must clear the legacy workflow concurrency occupant and complete the final standard evidence execution on the integrated main code. That analytical execution is separate from, and not implied by, this engineering completion.
