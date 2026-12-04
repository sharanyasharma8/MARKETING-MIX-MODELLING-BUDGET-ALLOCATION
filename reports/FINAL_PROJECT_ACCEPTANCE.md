# Final Project Acceptance Report

**Repository:** `sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION`  
**Audit date:** 2026-12-04  
**Audited base:** `main` at `451ee54dbdd049c82211835f6a81d983f43b14ee`  
**Acceptance disposition:** `BLOCKED — NOT READY FOR v1.0.0 RELEASE`  
**Permitted intended-use status:** `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`

## 1. Executive summary

This report records an independent acceptance review of the repository state on the audited main commit. It is deliberately a release-gate assessment, not a claim that the project is complete.

The primary Meridian model artifact was downloaded and inspected. Its dataset identity, run configuration, core output inventory, sampler diagnostics, predictive metrics, posterior uncertainty and allocation exports were checked directly against the saved ZIP contents. The primary fit is computationally complete, but it has material predictive, convergence/mixing, identifiability and causal-calibration limitations. Meridian's native health `Status.PASS` is not treated as model-use approval.

The Account 3 seven-scenario sensitivity evidence is **not complete**. The last completed integrated review artifact available during this audit is historical and stale relative to the audited main commit. It records **0/7 COMPLETE, 7/7 PARTIAL, 0/7 FAILED, and 0/7 decision-evidence eligible**. All seven records lack final scenario manifests and assessed convergence/health outputs. The latest main-branch Account 3 workflow run, `47362654412`, was pending with no jobs or artifacts at the time of inspection. The prior main-branch attempt, `47353511700`, still had queued/in-progress jobs alongside cancelled/failed scenario jobs. No sensitivity stability claim is supportable.

A historical integrated review workflow, `47353524442`, completed successfully as a software workflow and uploaded artifact `15850787990`; its pipeline disposition was `WARNING`, not PASS. It consumed obsolete scenario-start evidence and is **not** the final integrated review for the audited main commit or the latest Account 3 run. A successful report-build step does not satisfy analytical acceptance.

Main-branch CI on the audited commit passed Ruff and the core tests on Python 3.11 and 3.12 (170 passed, 1 skipped on each). This does not satisfy the separate release packaging, wheel/sdist, wheel-installation, CLI, fresh-environment runbook, or current integrated-evidence requirements.

**Conclusion:** do not create or publish `v1.0.0`. The project is not technically release-complete. The decision-use status must remain `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`.

## 2. Audited repository and integration state

- Audited `main` commit: [`451ee54dbdd049c82211835f6a81d983f43b14ee`](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/commit/451ee54dbdd049c82211835f6a81d983f43b14ee).
- The commit is the head associated with main-branch CI run [`47362654341`](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47362654341) and Account 3 workflow run [`47362654412`](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47362654412).
- Relevant open PRs at inspection: #27 allocation robustness review, #28 governance evidence gates, #29 stakeholder report, #30 project-neutrality/evidence workflow integration, #31 Account 3 interruption/failure evidence recovery, and #26 stakeholder reporting implementation. These remain unmerged and must not be counted as integrated deliverables. PR #32's memory/diagnostic hardening is represented in the audited main commit.
- The README and `docs/REPRODUCIBLE_RUNBOOK.md` still explicitly describe the seven-scenario standard matrix as an outstanding execution dependency.
- An Account 1 final integration report was not located in the audited main tree during this review. The report cannot infer integration from branch names or PR titles.
- No release tag or GitHub release was created by this audit.

The historical integration review artifact identifies its source commit as `949feb4f6e550f23621a3be275592f82f195a9a7`, not the audited main commit. It is retained only as diagnostic history, not accepted as final release evidence.

## 3. Dataset identity, provenance and data quality

The primary run manifest identifies Google's simulated Meridian geo-level dataset:

- Source repository: `google/meridian`.
- Immutable source commit: `4229a279581b11ee09ad6f616324f90778480a25`.
- Raw source Git blob SHA-1: `855e25fe5f76cc895d458f456f7a1d45ba5d87b8`.
- 6,240 rows, 40 geographies, 156 consecutive weekly periods.
- Date range: 2021-01-25 through 2024-01-15.
- The inspected quality artifact records zero missing values, zero duplicate geo-weeks, zero non-weekly gaps and all required DuckDB checks passing.

The primary model artifact's ZIP SHA-256 was independently recomputed and matched the recorded digest:

`f9d116a2a87db0c360ff94c23bfc838f46a67ce20bd7b05400d4f1affd065abf`

The artifact is associated with primary Meridian workflow run [`47153434057`](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057), artifact ID `15753848694`. The ZIP manifest lists 36 model/data/diagnostic/reporting/optimization outputs; all listed files were present in the downloaded archive.

The archived primary manifest predates the canonical panel fingerprint contract and contains no canonical panel SHA-256. Later independent evidence matches the immutable source commit, raw Git blob, row count, geography IDs and dates, but this is a metadata match, not direct historical canonical-hash equality. That limitation must remain visible.

## 4. Primary Meridian model evaluation

### Configuration and split

The saved run manifest records Google Meridian 2.2.2, standard sampling, four chains, 1,000 adaptation steps per chain, 500 burn-in draws, 1,000 retained draws per chain, 500 prior draws and seed 2026. The model uses geometric adstock, Hill saturation, ROI media priors and an eight-week maximum lag.

Training covers 2021-01-25 through 2023-10-16 (143 weeks). The reserved temporal holdout covers 2023-10-23 through 2024-01-15 (13 weeks). Holdout KPI is excluded from the likelihood; holdout media is retained for adstock context. Optimization ends before the holdout.

### Meridian health and sampler diagnostics

The saved `model_health.json` records `Status.PASS` and health score 99.1261, with the native summary “Passed with reviews: Review is needed.” Goodness-of-fit is explicitly `REVIEW`; the other listed native checks are PASS. No paid channel is marked experimentally calibrated.

The downloaded posterior summary contains 756 parameters. Of 749 parameters with defined R-hat, maximum R-hat is 1.05, median 1.00, and 288 exceed 1.01. Two are at or above 1.05. Seven R-hat values are undefined for zero-variance parameters. There are 62 divergent transitions among 4,000 retained draws (1.55%). Bulk ESS has minimum 66 and median 1,231.5; 312 parameter summaries are below 400. These are meaningful sampler-mixing concerns despite the permissive native convergence card. They are not converted into an overall pass.

### Predictive validation

The two saved predictive-accuracy CSVs agree on the primary temporal holdout:

| Granularity | Split | R-squared | MAPE | wMAPE |
|---|---|---:|---:|---:|
| Geo-week | Train | 0.778706 | 25.15% | 19.78% |
| Geo-week | Test | 0.690781 | 33.37% | 22.88% |
| National | Train | 0.930974 | 1.44% | 1.43% |
| National | Test | **-4.875208** | 11.11% | 10.91% |

The strongly negative national temporal holdout R-squared is preserved as a material failure/warning; it is not averaged away by the positive geo-week R-squared. The OLS benchmark on the same 520 geo-week holdout rows records R-squared 0.682878, MAE 2,527,236.99, RMSE 3,521,542.25 and wMAPE 22.8867%. This is a predictive benchmark, not a causal estimator.

### Geographic generalization

The separate 32/8 geography holdout is distinct from the primary chronological holdout. Its saved review evidence records geo-level held-out R-squared 0.550751, MAPE 44.15% and wMAPE 30.43%; national aggregation for those held-out geographies has R-squared **-2.661479** and wMAPE 20.46%. All eight held-out geographies have negative R-squared. This is a material transportability/generalization warning.

### Identifiability and uncertainty

The channel-identifiability assessment remains `review_required` with five warnings. Channel2 has limited independent exposure/spend support; the primary data profile records zero spend in 64.26% of its geo-weeks.

The primary posterior summary reports total paid-channel incremental outcome mean about 315.05M, with a 90% interval about 230.82M–415.64M. All five paid-channel posterior ROI intervals share a common intersection (approximately 0.585–1.695); all five mROI intervals share a common intersection (approximately 0.299–0.855). The channel estimates are broad and overlapping; point-estimate rankings are not a reliable basis for selection. These model-conditional outputs are not actual advertiser returns.

## 5. Seven-scenario sensitivity assessment

### Authoritative workflow status

- Latest main-branch Account 3 workflow: [run `47362654412`](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47362654412), associated with main commit `451ee54dbdd049c82211835f6a81d983f43b14ee`. At inspection it was pending, with no jobs and no uploaded artifacts. It is not a completed run.
- Earlier main-branch matrix: [run `47353511700`](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47353511700), on commit `76f773fdd73397fcfb6df2c234831bfbe2772fd2`. The run still had queued/in-progress jobs, while multiple scenario jobs were cancelled/failed. It is not a terminal, completed seven-scenario result.
- The historical aggregate in review run `47353524442` selected older scenario-start records from run `47311345580`, not the current authoritative matrix.

### Independently inspected aggregate

The downloaded historical review artifact `15850787990` contains a sensitivity manifest and per-scenario status records. Numerical/status reconciliation shows:

| Outcome | Scenarios |
|---|---:|
| COMPLETE | 0 |
| PARTIAL | 7 |
| FAILED | 0 |
| NOT_RUN | 0 |
| Decision-evidence eligible | 0 / 7 |

Every scenario record has no final manifest, no assessed health, no R-hat, no bulk ESS and no divergence result. The records preserve standard sampling intent (4 chains, 1,000 adapt, 500 burn-in, 1,000 retained draws per chain, 500 prior draws, seed 2026), but do not establish that the sampling completed. The canonical panel fingerprint is recorded for the started evidence, but cross-workstream sensitivity lineage is `blocked_incomplete`.

Scenario ROI/mROI, predictive and allocation result CSVs are empty. Sensitivity-conditioned ranges, maximum allocation movements and ranking stability are therefore **not estimable**. No scenario is promoted to PASS.

## 6. Causal falsification

The historical falsification artifact from run `47353511700` completed its future-media lead and circular-shift tests, but it is not a substitute for the latest-main evidence run.

It records:
- Future-media lead joint Wald test across all five channels: p = 0.0018696 (alpha 0.05), a `potential_falsification_warning`.
- Channel3 lead joint p = 0.0222384; Channel0 = 0.8042362; Channel1 = 0.3315403; Channel2 = 0.0810564; Channel4 = 0.8947629.
- Circular-shift placebo empirical p = 0.6087824.
- No causal-validity claim.

The lead association may reflect reverse targeting, anticipatory demand or omitted temporal confounding; it is not proof of causal invalidity. Its lineage status is `warning_primary_hash_unavailable`. Because the current main-branch Account 3 run is pending, this historical falsification artifact is not certified as the final integrated falsification evidence for the audited commit.

## 7. Allocation robustness

The historical independent allocation assessment is `review_required`, `not_an_approval=true`. Baseline and proposed totals both equal 198.70M and the mechanical spend-bound checks pass after Meridian's 100,000-unit grid rounding. All five average weekly proposed spends were reported within their historical 5th–95th percentile support ranges over the 143-week optimization window.

Important limitations remain:
- Channel2 and Channel4 are at their rounded upper default bounds; Channel2's proposed increase is about 30.19%.
- Channel2 has weak independent support / high zero-exposure frequency.
- All five paid-channel baseline posterior ROI and mROI intervals trigger width warnings (10 warnings total).
- These are baseline posterior intervals, not optimized-allocation credible intervals.
- Sensitivity-conditioned allocation robustness is unavailable because the seven-scenario matrix is incomplete.
- The allocation is mechanically feasible under the reviewed rules; it is not demonstrated robust across specifications/geographies and is not an approved business recommendation.

The Account 4 allocation review PR #27 remains open and unmerged at this audit.

## 8. Integrated review and stakeholder report

Historical integrated review run [`47353524442`](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47353524442) completed and uploaded artifact [`15850787990`](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47353524442/artifacts/15850787990). The run's pipeline reports overall `WARNING`, not PASS. The stage register records:
- model-run integrity: PASS;
- panel provenance: WARNING (archived primary canonical hash unavailable);
- sensitivity: WARNING (0 complete, 7 partial, 0 eligible);
- falsification: WARNING (potential future-media lead warning);
- geographic validation: WARNING;
- independent diagnostics: WARNING / blocked for campaign use;
- identifiability: WARNING;
- calibration: NOT_ASSESSED (`NO_EXPERIMENTS_AVAILABLE`);
- allocation audit: WARNING (`review_required`, 10 warnings);
- stakeholder report build: PASS.

The generated HTML is self-contained, but it is based on a stale historical input snapshot and is not accepted as the final stakeholder report for the audited main commit. A fresh integrated review must run after the authoritative Account 3 matrix reaches terminal outcomes and its final artifacts are inspected. The new review must preserve each stage's actual status and the permanent intended-use restriction.

## 9. Governance and intended use

The inspected historical governance artifact records technical readiness `REVIEW_REQUIRED` and decision-use status `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`. It identifies the simulated dataset, missing randomized experiment/lift-test calibration and incomplete sensitivity evidence. This disposition is appropriate and must remain.

No genuine randomized experiment calibration is available. Synthetic test fixtures do not count as experiment evidence. No campaign-use approval, allocation approval, champion selection or real-world causal claim is made in this report.

## 10. CI, tests and packaging

Main-branch CI [run `47362654341`](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47362654341) on audited commit `451ee54` completed successfully:

| Check | Python 3.11 | Python 3.12 |
|---|---|---|
| Dependency installation in CI | PASS | PASS |
| `ruff check .` | PASS | PASS |
| `pytest -q` | 170 passed, 1 skipped | 170 passed, 1 skipped |
| Pinned dataset validation | PASS | PASS |
| Chronological OLS benchmark | PASS | PASS |
| Training-period identifiability | PASS | PASS |
| Evidence artifact upload | PASS | PASS |

The single skipped test on each version is the optional Meridian API integration test; the CI environment does not install the optional Meridian dependency. This is not evidence of a successful live Meridian adapter test.

Not verified as part of this acceptance audit:
- clean installation of `.[mmm,dev]` in a fresh environment;
- wheel and source-distribution builds;
- installation smoke test from the built wheel;
- `mmm-lab --help` and `mmm-review --help`;
- fresh-environment execution of the complete reproducibility runbook;
- complete documentation-link and artifact-reference audit;
- final integrated review on the current main commit with the authoritative sensitivity/falsification run.

Therefore packaging/reproducibility release gates remain NOT_ASSESSED, not PASS.

## 11. Artifact inventory and provenance references

| Evidence | Workflow/run | Artifact |
|---|---|---|
| Primary standard Meridian model | [47153434057](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057) | 15753848694; ZIP SHA-256 `f9d116a2a87db0c360ff94c23bfc838f46a67ce20bd7b05400d4f1affd065abf` |
| Historical Account 3 sensitivity/falsification | [47353511700](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47353511700) | Falsification artifact 15850328283; scenario starts only |
| Historical integrated review | [47353524442](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47353524442) | 15850787990; SHA-256 `4bb8096fe54037ecb3c43fb0981299af907c7a3ada120d55fbc15625dfcf591d` |
| Current-main CI | [47362654341](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47362654341) | 15855866464 (Python 3.11), 15855491919 (Python 3.12) |
| Current-main Account 3 matrix | [47362654412](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47362654412) | No artifact at inspection; run pending |

Generated model and review outputs are workflow artifacts, not committed model binaries. The historical review artifact contains runner-local absolute paths in its JSON inputs, so it is not itself proof that the reproducibility runbook has been exercised from a clean independent environment.

## 12. Known limitations and residual blockers

1. The authoritative current-main seven-scenario sensitivity/falsification workflow has not reached a terminal result.
2. The prior sensitivity matrix is partial; there are no final scenario manifests, convergence diagnostics or eligible scenario outputs.
3. The historical integrated review artifact is based on obsolete scenario-start records and an earlier code commit; it cannot satisfy the final integrated review gate.
4. Open PRs #26–#31 include material integration, governance, reporting and recovery work; merge state must be checked and all intended changes integrated before release.
5. No Account 1 final integration report was found in the audited main tree.
6. The primary model has severe negative national temporal holdout R-squared, weak geographic/national generalization in the separate geography holdout, trend-parameter mixing concerns and non-zero divergences.
7. The future-media lead test has a potential falsification warning; historical lineage lacks direct canonical hash equality with the primary artifact.
8. ROI/mROI intervals are broad and overlapping; the allocation has ten uncertainty-width warnings and no sensitivity-conditioned robustness evidence.
9. No genuine randomized experiment calibration exists; the dataset is simulated.
10. Wheel/sdist, wheel install, CLI, fresh-environment runbook and full link checks remain unverified.

## 13. Final completion checklist

| Requirement | Status | Evidence / reason |
|---|---|---|
| Latest main inspected | PASS | Audited commit `451ee54dbdd049c82211835f6a81d983f43b14ee` |
| All intended PRs merged | BLOCKED | PRs #26–#31 remain open at inspection |
| Account 1 integration report | NOT_ASSESSED | Not located in audited main tree |
| Primary model artifact/provenance inspected | PASS | Run 47153434057, artifact 15753848694 downloaded and reconciled |
| Primary predictive/model-risk gates | WARNING | National temporal R² -4.875; geography national R² -2.661; sampler and identifiability warnings |
| Seven scenarios terminal | BLOCKED | Latest main run 47362654412 pending; prior matrix not terminal |
| Seven scenarios complete | BLOCKED | Historical inspected aggregate 0/7 complete, 7/7 partial |
| Seven scenarios evidence eligible | BLOCKED | 0/7 eligible; no scenario diagnostics/manifests |
| Falsification evidence current and lineage-matched | BLOCKED | Only historical warning artifact available; current run pending |
| Integrated review on final evidence/current main | BLOCKED | Historical review is stale and reports WARNING |
| Self-contained stakeholder HTML | WARNING | Historical HTML built, but not from authoritative final evidence |
| Governance report/finding register final | BLOCKED | Historical snapshot only; governance PR #28 open |
| Allocation robustness | WARNING | Mechanically feasible; 10 uncertainty warnings; sensitivity robustness unavailable |
| Python 3.11 CI | PASS | 170 passed, 1 skipped; Ruff and ancillary checks passed |
| Python 3.12 CI | PASS | 170 passed, 1 skipped; Ruff and ancillary checks passed |
| Wheel and sdist builds | NOT_ASSESSED | Not run |
| Wheel installation smoke test | NOT_ASSESSED | Not run |
| CLI help checks | NOT_ASSESSED | Not run |
| Fresh-environment reproducibility runbook | NOT_ASSESSED | Not run |
| Documentation links/artifact references | NOT_ASSESSED | Full audit not run |
| Release tag `v1.0.0` | BLOCKED | Release criteria unmet; no tag created |
| Real campaign-use approval | BLOCKED / PROHIBITED | Must remain `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS` |

## 14. Release decision

**Do not tag, publish or announce `v1.0.0`.**

Release may be reconsidered only after Account 1 integration is complete and verified; the current-main Account 3 workflow has seven genuine terminal scenario records; all scenario manifests and numerical outputs are independently reconciled; sensitivity eligibility and provenance are validated; falsification evidence is current; the integrated post-fit review and self-contained HTML are regenerated from those exact artifacts; open required PRs are merged; both Python CI jobs pass on the final release commit; and wheel/sdist, wheel installation, CLI and fresh-environment reproducibility checks pass.

Analytical warnings may remain in a technical release if fully documented. They do not authorize campaign decisions. The intended-use restriction remains:

`NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`

**Final technical readiness: BLOCKED — not release-complete.**
