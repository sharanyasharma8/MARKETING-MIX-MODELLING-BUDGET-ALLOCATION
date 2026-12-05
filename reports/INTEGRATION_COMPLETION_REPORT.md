# Project Integration Completion Report

**Repository:** [sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION)  
**Date:** 5 December 2026  
**Earlier engineering integration snapshot:** `121d6fd8eda9d5367bda6722ac9982c825787bf2`

## 1. Integration outcome

All requested independent engineering contributions remain integrated into `main`. The reporting implementations were reconciled, the renamed sensitivity workflow and review handoff are aligned, and the sensitivity workflow's interruption-recovery behavior is present in the authoritative workflow.

The latest main-branch CI run [#47414190187](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190187), on main SHA `121d6fd8eda9d5367bda6722ac9982c825787bf2`, passed on Python 3.11 and 3.12. The latest release-packaging run [#47413450501](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47413450501) also passed on both versions, including wheel/sdist installation and CLI smoke checks.

The authoritative recovery-triggered sensitivity run [#47414190377](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377) is now terminal with workflow conclusion `success`. All seven standard-profile scenario jobs and the aggregation job completed; the manifest records 7 COMPLETE, 0 PARTIAL, 0 FAILED, 0 NOT_RUN. **None of the seven scenarios passed decision-evidence eligibility**, because all failed convergence/R-hat and divergence gates. The matrix is execution-complete but not statistically accepted; ranking stability is correctly withheld.

The exact-run saved-evidence post-fit review [#47434253362](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47434253362) also completed and uploaded artifact [#15895710535](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47434253362/artifacts/15895710535), including the self-contained stakeholder HTML. Its integrated disposition is `BLOCKED`, with governance technical readiness `NOT_READY`; review generation success is not analytical acceptance.

**Engineering status:** integrated; latest main CI and release packaging checks pass.  
**Analytical status:** seven-scenario execution complete; 0/7 eligible; primary-model, predictive, falsification, geographic and allocation warnings remain; integrated review is BLOCKED.  
**Campaign-use status:** `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`.

The latest audited main SHA above is a documentation-only follow-up to the prior engineering integration; it does not change model code, sampling settings or analytical gates.

## 2. Pull-request disposition

| PR | Final disposition | Integration record |
|---|---|---|
| [#30: project neutrality and workflow integration](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/30) | **Merged** | `8b5fdbdd837a9e308f2b368d498cf56b39418967` |
| [#27: allocation robustness review](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/27) | **Merged** | `dad9254876b1e229dc6efb9ddfd9867c502dbdb8` |
| [#28: fail-closed governance](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/28) | **Merged** | `d26249e0f9b3623b16f5952635815d01ca455d0f` |
| [#26: comprehensive stakeholder reporting](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/26) | **Closed, not merged** | Its complete reporting implementation was selected and incorporated through [#34](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/34). |
| [#29: alternative stakeholder reporting](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/29) | **Closed, not merged** | Redundant renderer was not merged. Its unique useful tests were incorporated through #34. |
| [#31: interruption provenance recovery](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/31) | **Closed, not merged** | Superseded by [#36](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/36), which integrated the recovery behavior onto the renamed workflow paths. |
| [#34: reporting reconciliation](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/34) | **Merged** | `5f3db2ae5c2c7770655b2fd3fc7dc326dd7c419a` |
| [#36: recovery on renamed evidence lane](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/36) | **Merged** | `32bf7c58b96f94dc4b586059fa9b993fb990d328` |
| [#39: CLI entry-point CI checks](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/39) | **Merged** | `8eeed5268984827c7129942d57c68008f05861da` |

PR #32 was already merged before this integration and is preserved. PR #31 was not forced into main after a concurrent recovery PR (#36) had merged the same work. Its close comment records the superseding PR and confirms no scenario was marked complete by the code merge.

There are no remaining open duplicates among the requested contribution PRs. The separate draft acceptance-report PR #38 is outside this integration scope.

## 3. Conflict resolution and selected implementation

### Project identity and workflow rename: PR #30

PR #30 was integrated first. The evidence workflow is now `.github/workflows/sensitivity-evidence.yml`, named **MMM sensitivity and falsification evidence**. The post-fit workflow listens for that exact workflow name, validates the renamed file path, and downloads the consolidated sensitivity/falsification artifact using the matching artifact pattern.

The pre-existing single-execution lock was retained:

- Concurrency lock: one workflow run at a time (`cancel-in-progress: false`).
- `cancel-in-progress: false`
- Sensitivity job: `max-parallel: 1`, 360-minute timeout
- Automatic evidence execution remains main-only; manual dispatch rejects non-main refs.

The aggregate workflow continues to discover the sensitivity and falsification outputs under the renamed paths. The aggregator's recursive falsification lookup is retained, so a nested `falsification_results.json` is discoverable without making missing falsification evidence a pass.

### Allocation review: PR #27

The independent allocation report is present at `reports/FINAL_ALLOCATION_ROBUSTNESS_REVIEW.md`. Its disposition remains **`review_required`**, with `not_an_approval = true`.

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

**Latest workflow run:** [#47414190187](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190187)  
**Commit:** `121d6fd8eda9d5367bda6722ac9982c825787bf2`  
**Conclusion:** success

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

**Workflow run:** [#47413450501](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47413450501)  
**Conclusion:** success on Python 3.11 and 3.12.

Both jobs built the wheel and source distribution, installed each distribution into a clean environment, ran `pip check`, and smoke-tested the installed CLI/reporting entry points.

### Contribution PR CI

| PR / run | Result |
|---|---|
| PR #30: [run #47370146076](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47370146076) | Python 3.11 and 3.12 CI passed; optional Meridian fit run #47370146241 also passed. |
| PR #27: run #47358704880 | CI passed. |
| PR #28: run #47359302645 | CI passed. |
| PR #34: [run #47371695731](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47371695731) | Python 3.11 and 3.12: Ruff passed; 193 passed, 1 skipped each. |
| PR #36: [run #47372326029](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47372326029) | Exact PR head; Python 3.11 and 3.12: Ruff passed; 196 passed, 1 skipped each. |
| PR #39: [run #47373465259](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47373465259) | Exact PR head; Python 3.11 and 3.12: CLI smoke checks, Ruff and 196 passed / 1 skipped each passed. |

The final main-branch CI run #47373696669 re-ran the full matrix against the merged main commit, including the new CLI checks.

## 6. Sensitivity analysis execution: final outcome

The recovery-triggered standard sensitivity matrix is [run #47414190377](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377), main SHA `121d6fd8eda9d5367bda6722ac9982c825787bf2`. Its guard, falsification job, all seven standard-profile scenario jobs and the aggregate job completed successfully.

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

The aggregate artifact is [#15894617255](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377/artifacts/15894617255). It records **7 COMPLETE, 0 PARTIAL, 0 FAILED, 0 NOT_RUN; 0/7 decision-evidence eligible**. The empty ranking-stability output is an intentional withholding because no scenario is eligible. Do not treat successful execution, model-health PASS or generated ROI/allocation CSVs as statistical approval.

The exact-run integrated review [#47434253362](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47434253362) completed and uploaded stakeholder review artifact #15895710535. Its pipeline is `BLOCKED`, and governance is `NOT_READY`. It also retains the current falsification warning (future-media lead p=0.00187; circular-shift placebo p=0.6088), the archived-primary hash limitation, geographic holdout weakness, allocation `review_required` with ten warnings, and `NO_EXPERIMENTS_AVAILABLE`.

The remaining dependency is no longer execution of the initial seven scenarios. It is statistical remediation/validation, a full standard-profile AKS candidate review, stronger geographic and allocation evidence, genuine experiment calibration, and a fresh-clone reproducibility exercise.
## 7. Completion statement

**The engineering integration remains complete.** PR #30, #27, #28, #34, #36 and #39 are merged. The useful work from PR #26 and #29 is incorporated through #34; PR #31 is closed as superseded by #36. The renamed evidence workflow, review handoff, artifact paths, governance controls, stakeholder renderer, process-interruption provenance, tests, package installation and CLI entry points are integrated. Latest main CI and release packaging checks are green.

**Remaining project dependency:** remediate and independently validate model convergence; validate the full standard-profile training-only AKS candidate; strengthen geographic/generalization and allocation robustness evidence; obtain genuine experimental calibration data where real-world claims are intended; and complete a fresh-clone end-to-end reproduction before reconsidering release readiness. The seven-scenario execution and post-fit report generation are complete, but their analytical disposition remains BLOCKED.


## Causal falsification independent review: 5 December 2026

The independent analysis is documented in [CAUSAL_FALSIFICATION_REVIEW.md](CAUSAL_FALSIFICATION_REVIEW.md), with machine-readable evidence and supporting CSVs. It audited sensitivity/falsification workflow [#47414190377](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377), artifact #15894617255, and integrated review [#47434253362](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47434253362), artifact #15895710535.

Original lead p=0.00186959 and circular-shift p=0.6087824 are unchanged. The omnibus remains below 0.05 under a conventional finite-cluster F-reference sensitivity (p=0.01476); no channel survives BH. The new evidence narrows plausible explanations but does not distinguish them. No implementation code was changed and no parallel diagnostic framework was added.

**Verdict: The warning remains. The explanation is clearer..** Integrated readiness remains BLOCKED; `NO_EXPERIMENTS_AVAILABLE` and `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS` remain in force.


## Post-integration model and portfolio evidence closeout — 5 December 2026

This section supplements the earlier main-branch engineering integration snapshot. Main is now at `9b7fa5f6dd88c5574d67c16f18e685cf1a2c3f1e` after PR #65 merged (PR #56 is also merged). PR #60 is rebased on this main and exact-head CI #47543495968, packaging #47543495982 and calibration validation #47543496051 all pass; it is ready for integration but not yet merged. PR #61 remains open as the Account 1 clean-clone/report-bundle workstream; its exact-head CI, packaging and clean-clone passed on head `5d3b0025...`, with report corrections still in progress. The HTML in artifact #15942845618 is the latest completed interim report, not final.

- **Current primary model:** [AKS workflow #47525444481](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47525444481), artifact #15935818860. Meridian 2.2.2 standard profile, four chains, 1,000 adaptation, 500 burn-in and 1,000 retained draws/chain; training-only automatic knot selection produced 62 knots. Geo-week temporal holdout R² 0.7392 / wMAPE 21.19%; national temporal holdout R² -0.0295 / wMAPE 3.59%. The strict prior-aware convergence gate fails: 6 deterministic-prior scalars are not applicable, 655/656 stochastic R-hat values are defined, `tau_g[Geo10]` remains unassessed, 252/655 assessed R-hat values exceed 1.01 and 94/4,000 draws diverge.
- **Sensitivity:** [#47414190377](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377), artifact #15894617255, is execution-complete: 7 COMPLETE, 0 PARTIAL, 0 FAILED, 0 NOT_RUN; 0/7 decision-evidence eligible.
- **Geographic review:** [#47529071237](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47529071237), artifact #15936536943, reports pooled geo-week R² 0.5508, all 8 individual geography R² values negative, and national R² -2.6615.
- **Portfolio/software status:** `COMPLETE` (release candidate; not yet tagged), supported by PR #60 checks, PR #61 checks and PR #65 no-refit restoration. Do not label this RELEASED until final integration and a version tag exist. This does not change statistical readiness.
- **Campaign-use status:** `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`; no genuine experiment evidence is supplied and the current primary model fails the strict diagnostic gate.
- **Stakeholder HTML:** the HTML in artifact #15936993978 is generated but stale for the AKS primary fit because it still contains the prior #471534 model metrics. Account 1 must regenerate the existing report from current saved evidence.

PRs #56, #60, #61 and the geographic work in #62 remain separate review/integration records at this closeout; do not describe them as merged based on this older integration snapshot.


## Documentation PR #60 final check result

PR #60 latest head `da071893d789382133bcdf52320266373ff5c49e` is open, non-draft and mergeable. Fresh exact-head checks:

- [CI #47542555754](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47542555754): Python 3.11 and 3.12 passed.
- [Release packaging #47542555678](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47542555678): both Python distributions built and installed successfully.
- [Experiment calibration validation #47542555789](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47542555789): still running at this audit.

These results validate the documentation branch's CI, packaging and calibration checks on the exact PR #60 head. They do not establish model convergence or authorize campaign use. Portfolio/software status is `COMPLETE` (release candidate; not yet tagged); campaign-use status remains `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`.


## Account 1 report-bundle regression identified on PR #61

The latest PR #61 clean-clone/report-bundle attempt [#47542530606](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47542530606) failed after Account 1's identity-wiring change. The saved-evidence review tests raise `KeyError: 'workflow_run_attempt'` at `src/mmm_decision_lab/predictive_diagnostics.py` when legacy/synthetic candidate-source fixtures omit that optional metadata field. Four predictive-diagnostics tests fail on both Python versions; the rest of the captured suite reports 225 passed and 1 optional Meridian-dependent skip. PR #61 release packaging passed, but CI and clean-clone did not. This implementation issue is owned by Account 1 and was reported on PR #61; Account 2 did not modify source code.


## Current main and saved-posterior verification: 5 December 2026

PR #65, [the saved-posterior restoration verification](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/65), is merged as main commit `9b7fa5f6dd88c5574d67c16f18e685cf1a2c3f1e`. Its exact restore verification [run #47542460150](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47542460150), artifact [#15942610117](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47542460150/artifacts/15942610117), archive SHA-256 `2d36a305cc06eef3b355574d876ce5cb86877adb307e10ed997457f813542b24`, restored the retained Meridian 2.2.2 posterior with no MCMC or posterior resampling and reverified the prior-aware diagnostics: 662 scalar rows, 6 deterministic-prior N/A, 656 stochastic parameters, 655/656 R-hat assessed, maximum 1.0715, 252 over 1.01, 94 divergences, strict gate FAIL.

PR #56 and PR #65 are merged. PR #60 and PR #61 are open/unmerged. PR #62 (geographic transportability diagnostics) and PR #63 are closed/unmerged; #62's artifact remains usable as supplementary post-fit evidence. The current project-level status is `COMPLETE` for the software/portfolio (release candidate, not yet tagged) and `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS` for statistical/campaign use.

### Current PR validation evidence

- PR #60 head `3eaa4bee99b84556e9034973e5581e6935b527e4`: [CI #47543495968](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47543495968), [packaging #47543495982](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47543495982), and [calibration validation #47543496051](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47543496051) passed.
- PR #61 head `11435b7ef29bbb105a142357f57fb4be866aafcd`: [CI #47543879228](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47543879228) and [packaging #47543879247](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47543879247) passed. [Clean-clone/report bundle #47543879240](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47543879240) failed at PR #62 artifact download because of a one-character artifact-name mismatch. The earlier report artifact [#15942845618](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47543158145/artifacts/15942845618) is interim, not final.


## Latest exact-head closeout evidence — 5 December 2026

PR #60 current checked head at this audit is `54b1a43ca028f296297b6044a67e215430772469`: [CI #47544416375](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47544416375), [release packaging #47544416426](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47544416426), and [experiment-calibration validation #47544416531](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47544416531) all passed on Python 3.11 and 3.12. PR #60 remains open, mergeable and unmerged.

PR #61 current checked head at this audit is `3da1abec3f80520b174a5bb728cfb89cae366a21`: [CI #47544316012](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47544316012), [release packaging #47544316013](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47544316013), and [clean-clone / saved-evidence review #47544315991](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47544315991) all passed. The final bundle [artifact #15943441132](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47544315991/artifacts/15943441132), SHA-256 `9dfe736ed561e26b0b6083a6d209c9993f23e954a7574b9a9a3e8618a8de6080`, reports reproduction PASS with no errors, matches primary run #47525444481 / artifact #15935818860, ingests sensitivity/falsification evidence and PR #62's post-fit transportability artifact, and generates the integrated report. Integrated review remains BLOCKED / technical readiness NOT_READY / campaign-use NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS.

The generated HTML is current at the evidence-ingestion level but remains interim pending three small presentation changes: correct the false "matrix incomplete" sentence, render the eight individual held-out geography rows, and show portfolio/software COMPLETE plus primary run/artifact provenance and the explicitly unassessed stochastic `tau_g[Geo10]`. No modelling change or MCMC is required.


## Final PR #60 checks and latest saved-evidence HTML audit

PR #60 final documentation head `cc48205c5e5b833fbe59286e0354405e657e8d1a` is open, mergeable and unmerged. All exact-head checks passed:

- [CI #47545120461](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47545120461): Python 3.11 and 3.12, including saved-posterior restore verification.
- [Release packaging #47545120432](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47545120432): Python 3.11 and 3.12.
- [Experiment-calibration validation #47545120457](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47545120457): Python 3.11 and 3.12.

The latest PR #61 saved-evidence bundle is [run #47544315991](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47544315991), artifact [#15943441132](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47544315991/artifacts/15943441132), digest `sha256:9dfe736ed561e26b0b6083a6d209c9993f23e954a7574b9a9a3e8618a8de6080`. The workflow finished successfully; clean-clone Python 3.11/3.12, saved-posterior restore, evidence downloads, aggregation, review generation, provenance check and upload all succeeded. The manifest is `reproduction_status=PASS`, `errors=[]`; the integrated review remains BLOCKED / NOT_READY / NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS.

The HTML is still interim: sensitivity execution is correctly counted as 7/7 but a second warning incorrectly calls the matrix incomplete; the individual eight-geography table is not rendered (although the supplementary PR #62 summary is included); portfolio/software `COMPLETE`, primary AKS run/artifact provenance, and the explicit stochastic `tau_g[Geo10]` unassessed classification are not shown. These are the only remaining stakeholder-renderer content defects identified by Account 2. They are owned by Account 1; no model run or MCMC is required.


## Latest PR #61 report bundle: exact-head validation and remaining provenance issue

PR #61 head `bd64f7dbe4f6d945496ad9d2e941849f8f8efa51` passed [CI #47546733008](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47546733008), [release packaging #47546733075](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47546733075) and [clean-clone / saved-evidence review #47546733064](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47546733064). Its final report bundle is [artifact #15944495943](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47546733064/artifacts/15944495943), archive SHA-256 `506ed03da833eced3b72981249860aac10ea75bcc9680388887fe5e543b164c1`. The reproducibility manifest is `PASS`, `errors=[]`; integrated review remains BLOCKED / NOT_READY.

Inspection of its actual HTML confirms that the sensitivity execution/eligibility distinction, per-geography PR #62 table, portfolio status COMPLETE, campaign non-approval and prior-aware diagnostic classification are now correctly presented. One integration-test gap remains: the HTML prints primary artifact ID and SHA as unavailable although `model_diagnostics_review.json` contains them under its nested `provenance` object. The renderer still reads the root. In addition, the optional `geo_level_metrics.csv` warning is redundant when the supplementary per-geography table is present. Account 2 reported both issues to Account 1; the fix should read nested provenance and align the fixture with the real saved JSON schema, plus clarify the optional-file warning. No new model fit is required.


## Latest exact-head report bundle — 5 December 2026

PR #61 head `c01aea4a1c02c23033a06cbb337921682d218563` passed CI #47547421918, release packaging #47547421920 and clean-clone/saved-evidence review #47547421973. The latest review artifact is [#15944002339](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47547421973/artifacts/15944002339), SHA-256 `0698e82861305b02d3267755591fcd96c5ffadca26769d37aa4d92f9abe1e919`. It has reproduction manifest `PASS` with `errors=[]`; the integrated review remains BLOCKED / NOT_READY.

The actual HTML has now been inspected and contains the primary AKS workflow #47525444481, artifact #15935818860 and exact archive SHA-256; the corrected 7/7 execution / 0/7 eligibility sensitivity summary; all eight supplementary PR #62 geography rows; portfolio/software COMPLETE and campaign-use NOT_APPROVED; and the six deterministic-prior N/A values plus unassessed stochastic `tau_g[Geo10]`. A minor optional-file label remains: the HTML says the separate primary `geo_level_metrics.csv` is missing although the supplementary PR #62 per-geography table is rendered. Account 1 was asked to relabel this optional primary export warning, or suppress it when the supplementary table is present. No model refit or sampling is required.
