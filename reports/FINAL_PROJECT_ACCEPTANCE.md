# Final Project Acceptance Report — Evidence Refresh

**Audit date:** 2026-12-05  
**Audited main commit:** `06d714dfdafa8e3baa263a1692ae25e2e378c751`  
**Disposition:** **BLOCKED — NOT READY FOR v1.0.0 RELEASE**  
**Decision-use status:** `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`

## 1. Executive summary

The main-branch code-quality and packaging checks pass, and the repository now has improved workflow serialization, memory telemetry and partial-run evidence capture. Those engineering checks do not resolve the analytical blockers.

The latest authoritative seven-scenario sensitivity/falsification run is [workflow run #47385751179](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47385751179), on analysis commit `6a1c4ccf5162934c73fe5111ac791f6d0cec08d6`. Its scenario register records **0 COMPLETE, 7 PARTIAL, 0 FAILED, 0 NOT_RUN and 0/7 decision-evidence-eligible scenarios**. All seven scenarios encounter the same R-hat export exception: `ValueError: no valid index for a 0-dimensional object`. The error occurs when a scalar (zero-dimensional) ArviZ diagnostic dataset is converted to a pandas DataFrame. R-hat summaries and divergence totals are consequently unavailable. These are incomplete diagnostic outputs, not seven demonstrated statistical convergence failures and not seven successful sensitivity results.

The same run completed the separate falsification workstream with a `potential_falsification_warning`. A significant future-media lead relationship requires investigation; the circular-shift placebo did not detect a comparable relationship. The primary-model direct-hash comparison remains warning-only because the archived primary manifest lacks a canonical panel SHA-256. Cross-workstream comparison remains blocked while the sensitivity matrix is incomplete.

The self-contained HTML stakeholder-report renderer exists, but the latest available integrated review [#47372542100](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47372542100) predates the latest sensitivity attempt. It is historical, not a current final review. No authoritative stakeholder HTML has yet been regenerated from the latest sensitivity/falsification evidence.

**Conclusion:** do not publish a release or present sensitivity rankings, a current integrated report, or a campaign allocation recommendation. The required next steps are to correct scalar diagnostic serialization, verify the fix in exact-head CI, rerun the full standard seven-scenario matrix, and regenerate the integrated review and HTML from the exact new run.

## 2. Current main-branch engineering status

The audited main commit is `06d714dfdafa8e3baa263a1692ae25e2e378c751`.

| Check | Latest run | Verified result |
|---|---|---|
| Core CI | [#47387046407](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47387046407) | PASS on Python 3.11 and 3.12; 202 passed and 1 optional Meridian-dependent test skipped on each version; Ruff passed |
| Release packaging | [#47387046678](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47387046678) | PASS on Python 3.11 and 3.12; wheel and source distribution built, metadata validated, and both distributions installed and smoke-tested in clean environments |
| Meridian sensitivity/falsification | [#47385751179](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47385751179) | Workflow conclusion FAILURE; 7 scenario records PARTIAL; 0 eligible |
| Latest integrated post-fit review | [#47372542100](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47372542100) | Historical only; predates the latest sensitivity run |

The recent main-branch integrations include:

- PR #42: cgroup v1/v2 and host-memory telemetry fallback.
- PR #43: one-posterior-variable-at-a-time R-hat and bulk-ESS evaluation to reduce temporary memory use.
- PR #46 and #47: shared versioned compute concurrency group and removal of the duplicate primary smoke trigger.
- PR #48: fit-process VmRSS/VmHWM/VmSize/VmData telemetry.
- PR #49: correct treatment of undefined R-hat for zero-variance parameters in the governance export.

The two Meridian workflows currently share concurrency group `account3-standard-evidence-refs/heads/main-v3` with cancellation disabled. The documentation has been corrected to reflect the actual workflow files.

## 3. Latest sensitivity execution — not accepted

### Run identity and provenance

| Field | Value |
|---|---|
| Workflow | [#47385751179](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47385751179) |
| Analysis commit | `6a1c4ccf5162934c73fe5111ac791f6d0cec08d6` |
| Consolidated artifact | [15879817211](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47385751179/artifacts/15879817211) |
| Artifact SHA-256 | `cb10d642a45515343c9e973767f69a8d10431412d4f7631ec54c74a978481956` |
| Meridian | 2.2.2 |
| Profile | Standard: 4 chains, 1,000 adaptation, 500 burn-in, 1,000 retained draws per chain, 500 prior draws |
| Execution batching | Posterior chain batches [1, 1, 1, 1], prior batch 10, posterior reconstruction batch 5, parallel iterations 1 |
| Seed / holdout | 2026 / 13 weeks |
| Canonical panel SHA-256 | `88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7` |

The pinned panel contains 6,240 rows, 40 geographies and 156 weeks. Training ends 16 October 2023; the final 13-week holdout runs from 23 October 2023 through 15 January 2024.

### Scenario result

| Scenario | Scenario status | Meridian health | Minimum bulk ESS | R-hat / divergences | Eligible |
|---|---|---|---:|---|---|
| Reference geometric, lag 8, Hill, default prior | PARTIAL | FAIL | 31.45 | Not available | No |
| Binomial, lag 8, Hill, default prior | PARTIAL | FAIL | 30.54 | Not available | No |
| Geometric, lag 4, Hill, default prior | PARTIAL | FAIL | 23.67 | Not available | No |
| Geometric, lag 12, Hill, default prior | PARTIAL | FAIL | 34.58 | Not available | No |
| Geometric, lag 8, no saturation, default prior | PARTIAL | PASS | 75.47 | Not available | No |
| Geometric, lag 8, Hill, lower-centre prior | PARTIAL | PASS | 39.26 | Not available | No |
| Geometric, lag 8, Hill, wider prior | PARTIAL | PASS | 31.34 | Not available | No |

The run manifest reports 0 complete, 7 partial, 0 failed and 0 not-run scenarios. All seven Actions scenario jobs terminated with exit code 1 after the same R-hat diagnostic exception. The scenario-level register correctly retains PARTIAL rather than claiming a model-level FAILED outcome. Bulk ESS was assessed, but maximum/median R-hat, R-hat threshold counts and divergence totals are null. Three native Meridian health summaries are PASS and four are FAIL; a health PASS cannot make a scenario eligible when R-hat evidence is missing.

The defect is in the diagnostic-output conversion path: `_frame_from_result()` assumes every xarray dataset can be converted with `to_dataframe()`. A scalar-only diagnostic dataset has no index dimensions, and the conversion raises the recorded ValueError. The analysis function then marks the scenario partial and prevents it from being decision-evidence eligible. A narrow scalar-only fallback and regression test have been added to the review branch for exact-head CI; they are not yet part of audited main and have not yet been validated by a new standard matrix run.

The aggregate artifact preserves each scenario's partial manifest, model-health output, convergence error, execution record and failure register. The aggregate ranking-stability CSV is empty and the report explicitly withholds channel robustness classifications. That empty output is not evidence that channel rankings are stable or unstable.

**Acceptance result:** BLOCKED. Do not use this run to rank channels, select a specification, quantify sensitivity ranges, or approve budget changes.

## 4. Falsification and cross-workstream evidence

The pinned-panel falsification job completed in run #47385751179. Its raw results were preserved in the consolidated artifact.

- **Future-media lead test:** joint Wald (chi^2=35.83), 15 degrees of freedom, (p=0.00187). The overall result is `potential_falsification_warning`. No individual channel-level relationship was flagged after the stated multiple-testing adjustment.
- **Within-geography circular-shift placebo:** observed partial (R^2=0.000677936); empirical upper-tail probability (p=0.6088), based on 500 requested replications and an 8-week carryover exclusion.
- **Interpretation:** a significant future-media lead is compatible with reverse targeting, anticipatory demand or omitted temporal confounding. It does not prove reverse causality or establish causal invalidity. A non-significant placebo does not establish causal validity.
- **Primary-run lineage:** source commit, source blob, row count, geography set, dates, holdout and sampling settings match. Direct canonical-panel hash comparison remains `warning_primary_hash_unavailable` because the older primary run manifest did not record that hash.
- **Cross-workstream lineage:** `blocked_incomplete`. No joint sensitivity/falsification conclusion is claimed.

## 5. Historical primary-model evidence

The retained primary standard fit remains [Meridian run #47153434057](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057), artifact 15753848694, SHA-256 `f9d116a2a87db0c360ff94c23bfc838f46a67ce20bd7b05400d4f1affd065abf`. It is historical baseline evidence, not a substitute for the new sensitivity run.

- Maximum defined R-hat: 1.05; 288 of 749 defined values exceed 1.01 and two are at or above 1.05.
- Divergences: 62 of 4,000 retained draws (1.55%).
- Minimum bulk ESS: 66.
- National temporal holdout: (R^2=-4.875), MAPE 11.11%, wMAPE 10.91%.
- Geo-week temporal holdout: (R^2=0.691), MAPE 33.37%, wMAPE 22.88%.
- The native health card's PASS does not override the independent convergence and predictive concerns. The channel ROI/mROI intervals overlap broadly; no channel ranking is justified.

The separate geography holdout remains a different experiment. Its national holdout (R^2) is -2.661, geo-level (R^2) is 0.551, and all eight held-out geographies have negative individual (R^2). It is not the same split as the primary 13-week temporal holdout.

The opt-in training-only AKS time-effect alternative was smoke-tested in [run #47378289941](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47378289941), artifact 15863251607. That smoke run used 2 chains × 200 draws, selected 62 training-only knots and reported maximum R-hat 1.22 with 13 divergences in 400 draws. It verifies execution only; it is not a full standard-profile candidate and is not accepted as a remediation.

## 6. Stakeholder report and presentation status

The stakeholder presentation deliverable documented by this repository is a self-contained HTML report generated from saved evidence. The reporting module does not fit Meridian, rerun MCMC, rerun sensitivity, recompute diagnostics or grant approval.

The most recent integrated review artifact [#47372542100](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47372542100) predates run #47385751179. It must be labelled historical and must not be linked or described as the current final review. No authoritative stakeholder HTML generated from the latest sensitivity/falsification evidence has been verified. A fresh HTML report remains blocked until the scalar-diagnostic fix is verified and a new standard run is integrated.

When generated, the report should visibly distinguish:
- verified observed data and provenance;
- historical primary-model results;
- incomplete or missing scenario diagnostics;
- the current falsification warning and lineage limitation;
- decision-use restrictions and the absence of experimental calibration.

No HTML renderer output, successful workflow run or presentation page changes the intended-use restriction.

## 7. Governance and intended use

The dataset is Google's public simulated geo-level panel. Results are not real advertiser outcomes. No genuine randomized lift-test, geo-experiment or conversion-lift evidence is supplied; experiment calibration remains `NO_EXPERIMENTS_AVAILABLE`.

The original default model has weak temporal holdout performance and posterior convergence concerns. The separate geography holdout raises generalization concerns. Channel-level ROI/mROI intervals overlap; identifiability and specification robustness remain under review. The latest sensitivity matrix is incomplete and the future-media lead diagnostic is a warning.

The project must retain:

`NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`

No champion specification, channel ranking, optimized budget mix or campaign recommendation is approved by this evidence.

## 8. Acceptance checklist

| Requirement | Status | Evidence / outstanding condition |
|---|---|---|
| Current main commit identified | PASS | `06d714dfdafa8e3baa263a1692ae25e2e378c751` |
| Python 3.11 core CI | PASS | Run #47387046407; 202 passed, 1 optional skip; Ruff passed |
| Python 3.12 core CI | PASS | Run #47387046407; 202 passed, 1 optional skip; Ruff passed |
| Wheel and source distribution build | PASS | Run #47387046678 on both Python versions |
| Clean wheel and source distribution installs | PASS | Run #47387046678 on both Python versions |
| Standard sensitivity matrix | BLOCKED | 0/7 complete; all seven PARTIAL |
| R-hat diagnostics for latest scenarios | NOT_ASSESSED | Scalar diagnostic conversion error; values unavailable |
| Divergence totals for latest scenarios | NOT_ASSESSED | Not written because R-hat diagnostic call failed |
| Sensitivity ranking stability | WITHHELD | No eligible scenario set |
| Falsification review | WARNING | Future-media lead p=0.00187; placebo p=0.6088 |
| Primary-to-sensitivity direct hash parity | WARNING | Historical primary manifest lacks canonical panel SHA-256 |
| Cross-workstream evidence integration | BLOCKED | Sensitivity matrix incomplete |
| Full standard AKS candidate validation | NOT_ASSESSED | Smoke run only; standard run still required |
| Current integrated post-fit review | BLOCKED | Latest review predates run #47385751179 |
| Current authoritative stakeholder HTML | BLOCKED | Must be regenerated from a new exact-run evidence bundle |
| Experimental calibration | NOT_ASSESSED | No genuine experiment evidence supplied |
| Release readiness | BLOCKED | Analytical evidence and integrated report incomplete |
| Real campaign-use approval | BLOCKED / PROHIBITED | Retain `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS` |

## 9. Required next actions

1. Merge only after exact-head CI verifies the scalar ArviZ diagnostic fallback and the regression test. The fallback must preserve scalar parameter names and values; it must not manufacture an R-hat value when ArviZ returns none.
2. Trigger and inspect a new full standard seven-scenario matrix on the corrected main commit. Require seven complete scenario manifests, finite/assessed R-hat and bulk ESS records, divergence accounting, valid model-health results and matching panel/code lineage. Preserve every partial/failure record.
3. Re-run or re-integrate the falsification evidence against the same pinned panel and compatible analysis revision. Resolve the primary-manifest hash gap where possible; otherwise preserve the lineage warning.
4. Regenerate the post-fit review and stakeholder HTML from the exact current run artifacts. Verify that scenario status counts, warnings, tables, lineage, missing evidence and intended-use statements agree across JSON, Markdown and HTML.
5. Complete a fresh-environment end-to-end reproducibility run before considering a technical release.

**Final technical readiness: BLOCKED — not release-complete.**  
**Decision-use status: NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS.**
