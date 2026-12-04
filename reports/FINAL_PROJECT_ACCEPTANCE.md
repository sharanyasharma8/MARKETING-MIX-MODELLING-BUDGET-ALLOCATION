# Final Project Acceptance Report

**Repository:** `sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION`  
**Audit date:** 2026-12-04  
**Audited main commit:** `5f3db2ae5c2c7770655b2fd3fc7dc326dd7c419a`  
**Disposition:** `BLOCKED — NOT READY FOR v1.0.0 RELEASE`  
**Decision-use status:** `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`

## 1. Executive summary

This is an independent acceptance-gate report for the latest main commit inspected on 2026-12-04. It is not a release approval.

The primary Meridian artifact was downloaded and inspected directly. Its source identity, data quality, run configuration, sampler diagnostics, predictive metrics, posterior uncertainty and allocation exports were reconciled against the ZIP contents. The primary fit is computationally complete, but has severe negative national temporal holdout performance, weak geographic/national generalization, posterior mixing concerns, weak channel identifiability and no experimental calibration. Meridian's native `Status.PASS` is not model-use approval.

The seven-scenario sensitivity matrix is still not complete. The latest main-branch Account 3 workflow run available in this audit is `47362654412`, associated with prior main commit `451ee54dbdd049c82211835f6a81d983f43b14ee`; it remained pending with no jobs or artifacts at inspection. The prior matrix `47353511700` remained queued/in-progress for some scenarios while others were cancelled/failed. A historical aggregate records **0/7 COMPLETE, 7/7 PARTIAL, 0/7 FAILED, 0/7 decision-evidence eligible**. Its scenarios have started records but no final manifests, health or convergence diagnostics. No sensitivity-conditioned ROI/mROI, allocation range or ranking stability can be claimed.

The only inspected integrated review bundle, run `47353524442` / artifact `15850787990`, was generated on an earlier commit and consumed obsolete scenario-start evidence. Its overall status is `WARNING`, not PASS. It is historical diagnostic evidence, not the final review for this audited main commit or the authoritative Account 3 run.

Main-branch CI on the audited commit passed Ruff and 184 tests with 1 skip on each of Python 3.11 and 3.12. This does not satisfy the unverified wheel/sdist, wheel-installation, CLI, fresh-environment runbook or final integrated-review gates.

**Conclusion:** do not create or publish `v1.0.0`. The project is not technically release-complete. The decision-use status must remain `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`.

## 2. Main branch and integration status

- Audited main: [`5f3db2ae5c2c7770655b2fd3fc7dc326dd7c419a`](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/commit/5f3db2ae5c2c7770655b2fd3fc7dc326dd7c419a), merge commit for PR #34 (Account 1 stakeholder-report integration), following the PR #28 fail-closed governance merge.
- Merged by this audit: PR #27 (allocation robustness review), #28 (governance gates), #30 (project-neutrality/workflow integration), #33 (sensitivity interruption evidence clarification), #32 (sampler memory/diagnostic hardening), and the earlier Account 3 integration and provenance PRs.
- Still open at inspection: PR #31 (preserve Account 3 interruption/failure evidence) and PR #34 (Account 1 stakeholder-report integration). PRs #26 and #29 contain reporting implementations selected/superseded by the Account 1 integration PR #34; they should not be counted as integrated until #34 itself is merged and verified.
- The latest main-commit CI run is [`47371999089`](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47371999089). It is a CI run only; no current-main integrated review artifact was produced.
- No separate Account 1 final integration report file was found in the audited main tree; however, Account 1's stakeholder-report integration PR #34 is merged. The renderer is integrated, but final HTML still requires the authoritative completed evidence.
- No `v1.0.0` tag or GitHub release was created.

The README and reproducibility runbook continue to identify the seven-scenario standard matrix as an execution dependency. The latest Account 3 run inspected is not attached to the audited main commit, and the pending workflow has no uploaded evidence.

## 3. Dataset identity, provenance and data quality

The primary run manifest identifies Google's simulated Meridian geo-level dataset:

- Source repository: `google/meridian`.
- Immutable source commit: `4229a279581b11ee09ad6f616324f90778480a25`.
- Raw source Git blob SHA-1: `855e25fe5f76cc895d458f456f7a1d45ba5d87b8`.
- 6,240 rows, 40 geographies, 156 consecutive weekly periods.
- Date range: 2021-01-25 through 2024-01-15.
- The saved data-quality artifact records zero missing values, zero duplicate geo-weeks, zero non-weekly gaps and all required DuckDB checks passing.

The primary model ZIP SHA-256 was independently recomputed and matched:
`f9d116a2a87db0c360ff94c23bfc838f46a67ce20bd7b05400d4f1affd065abf`.

The artifact belongs to primary Meridian workflow [`47153434057`](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057), artifact ID `15753848694`. All 36 outputs listed in the run manifest were present in the downloaded ZIP.

The archived primary manifest predates the canonical panel fingerprint contract and has no canonical panel SHA-256. Later evidence matches the immutable source commit, raw Git blob, dimensions, geography IDs and dates, but this is metadata parity, not direct historical canonical-hash equality.

## 4. Primary Meridian model evaluation

### Configuration and evaluation split

The saved run manifest records Google Meridian 2.2.2, standard sampling, four chains, 1,000 adaptation steps per chain, 500 burn-in draws, 1,000 retained draws per chain, 500 prior draws and seed 2026. The model uses geometric adstock, Hill saturation, ROI media priors and an eight-week maximum lag.

Training covers 2021-01-25 through 2023-10-16 (143 weeks). The 13-week holdout covers 2023-10-23 through 2024-01-15. Holdout KPI is excluded from the likelihood; holdout media remains for adstock context. Optimization ends before the holdout.

### Model health and sampler diagnostics

The saved `model_health.json` records `Status.PASS` and health score 99.1261, with the summary “Passed with reviews: Review is needed.” Goodness-of-fit is `REVIEW`; no paid channel is experimentally calibrated.

The posterior summary has 756 parameters. Of 749 parameters with defined R-hat, maximum R-hat is 1.05, median 1.00, and 288 exceed 1.01; two are at or above 1.05. Seven R-hat values are undefined for zero-variance parameters. There are 62 divergent transitions among 4,000 retained draws (1.55%). Bulk ESS minimum is 66 and median is 1,231.5; 312 parameter summaries are below 400.

The newly merged governance implementation checks numeric R-hat and bulk-ESS exports against the JSON summary and treats R-hat above 1.01 as a failed posterior convergence gate. Applying that documented gate to the inspected primary artifact would fail: maximum R-hat is 1.05 and 288 values exceed 1.01. The native Meridian PASS therefore cannot override the independent convergence finding.

### Temporal predictive performance

The saved predictive CSVs agree:

| Granularity | Split | R-squared | MAPE | wMAPE |
|---|---|---:|---:|---:|
| Geo-week | Train | 0.778706 | 25.15% | 19.78% |
| Geo-week | Test | 0.690781 | 33.37% | 22.88% |
| National | Train | 0.930974 | 1.44% | 1.43% |
| National | Test | **-4.875208** | 11.11% | 10.91% |

The strongly negative national temporal holdout R-squared is preserved as a material failure/warning. It is not averaged away by positive geo-week R-squared. The OLS benchmark on the same 520 geo-week holdout rows records R-squared 0.682878, MAE 2,527,236.99, RMSE 3,521,542.25 and wMAPE 22.8867%. This is a predictive benchmark, not a causal estimator.

### Geographic validation

The separate 32/8 geography holdout is distinct from the primary chronological holdout. Its saved review records geo-level held-out R-squared 0.550751, MAPE 44.15% and wMAPE 30.43%; national aggregation for those held-out geographies has R-squared **-2.661479** and wMAPE 20.46%. All eight held-out geographies have negative R-squared. This is a material generalization warning.

### Identifiability and ROI/mROI uncertainty

The channel-identifiability assessment is `review_required` with five warnings. Channel2 has weak independent exposure/spend support; the primary data profile records zero spend in 64.26% of its geo-weeks.

The primary posterior reports total paid-channel incremental outcome mean about 315.05M, with a 90% interval about 230.82M–415.64M. All five paid-channel ROI intervals share a common intersection (approximately 0.585–1.695); all five mROI intervals share a common intersection (approximately 0.299–0.855). The channel estimates are broad and overlapping; point-estimate rankings are not a reliable selection basis. These model-conditional outputs are not actual advertiser returns.

## 5. Seven-scenario sensitivity evidence

### Workflow status

- Latest main-branch Account 3 run available: [`47362654412`](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47362654412), launched from prior main commit `451ee54`. It remained pending with no jobs and no artifacts at inspection.
- Earlier matrix: [`47353511700`](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47353511700), on commit `76f773fdd73397fcfb6df2c234831bfbe2772fd2`. Several jobs were cancelled/failed while other scenario jobs remained queued/in progress; it is not a terminal seven-scenario result.
- Historical aggregate: integrated review `47353524442` used older scenario-start records from `47311345580`, not the latest main workflow.

### Independently inspected historical aggregate

The downloaded review artifact `15850787990` contains scenario records and a sensitivity manifest:

| Outcome | Scenarios |
|---|---:|
| COMPLETE | 0 |
| PARTIAL | 7 |
| FAILED | 0 |
| NOT_RUN | 0 |
| Decision-evidence eligible | 0 / 7 |

All seven records lack a final scenario manifest, assessed health, R-hat, bulk ESS and divergence results. The records preserve the requested standard profile (4 chains, 1,000 adapt, 500 burn-in, 1,000 retained draws per chain, 500 prior draws, seed 2026), but do not establish that sampling completed. The canonical panel fingerprint is present for the started evidence; cross-workstream sensitivity lineage is `blocked_incomplete`.

Scenario ROI/mROI, predictive and allocation CSVs are empty. Sensitivity-conditioned ranges, maximum allocation movements and ranking stability are **not estimable**. No scenario is promoted to PASS.

## 6. Causal falsification

The historical falsification artifact from run `47353511700` completed future-media lead and circular-shift tests, but it is not a substitute for current-main final evidence.

It records:
- Future-media lead joint Wald test across all five channels: p = 0.0018696 (alpha 0.05), `potential_falsification_warning`.
- Channel3 lead joint p = 0.0222384; Channel0 = 0.8042362; Channel1 = 0.3315403; Channel2 = 0.0810564; Channel4 = 0.8947629.
- Circular-shift placebo empirical p = 0.6087824.
- No causal-validity claim.

The lead association may reflect reverse targeting, anticipatory demand or omitted temporal confounding; it is not proof of causal invalidity. Its lineage is `warning_primary_hash_unavailable`. The latest Account 3 run has no artifacts, so this historical falsification artifact is not certified as final evidence for audited main.

## 7. Allocation robustness

The merged Account 4 review PR #27 records `review_required`, `not_an_approval=true`. Baseline and proposed totals both equal 198.70M; mechanical spend-bound checks pass after Meridian's 100,000-unit grid rounding. All five proposed average weekly spends were reported within historical 5th–95th percentile support over the 143-week optimization window.

Limitations:
- Channel2 and Channel4 are at their rounded upper default bounds; Channel2's proposed increase is about 30.19%.
- Channel2 has weak independent support / high zero-exposure frequency.
- All five paid-channel baseline posterior ROI and mROI intervals trigger width warnings (10 warnings total).
- These are baseline posterior intervals, not optimized-allocation credible intervals.
- Sensitivity-conditioned allocation robustness is unavailable because the seven-scenario matrix is incomplete.
- Mechanical feasibility is not robustness across specifications/geographies and is not an approved business recommendation.

## 8. Integrated review and stakeholder HTML

Historical integrated review run [`47353524442`](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47353524442) uploaded artifact [`15850787990`](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47353524442/artifacts/15850787990). Its overall pipeline status is `WARNING`, not PASS. It records model-run integrity PASS; panel provenance WARNING; sensitivity WARNING; falsification WARNING; geographic validation WARNING; independent diagnostics WARNING; identifiability WARNING; calibration NOT_ASSESSED; allocation WARNING; and stakeholder HTML build PASS.

The HTML is self-contained, but the artifact is based on an earlier commit and obsolete scenario-start inputs. It is not the final stakeholder report for audited main. A fresh integrated review and report must be generated after the authoritative seven-scenario workflow reaches terminal outcomes and its artifacts are independently checked. The new run must preserve the actual status of every stage.

## 9. Governance and intended use

PR #28 is now merged. Its fail-closed governance implementation requires exact pinned dataset provenance, internally consistent manifests, numeric posterior diagnostics, valid predictive/allocation exports and exactly seven complete, eligible, lineage-matched sensitivity scenarios. It preserves missing experiment calibration as NOT_ASSESSED and permanently fixes decision-use status to `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`.

The inspected primary posterior would fail the new R-hat gate. The sensitivity gate cannot pass without seven final eligible scenario records. No genuine randomized experiment calibration exists; synthetic test fixtures are not experiment evidence. No campaign-use approval, allocation approval, champion selection or real-world causal claim is made.

## 10. CI, tests and packaging

Latest main CI [run `47371999089`](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47371999089) on audited commit `d26249e` completed successfully:

| Check | Python 3.11 | Python 3.12 |
|---|---|---|
| CI dependency installation | PASS | PASS |
| `ruff check .` | PASS | PASS |
| `pytest -q` | 193 passed, 1 skipped | 193 passed, 1 skipped |
| Pinned dataset validation | PASS | PASS |
| Chronological OLS benchmark | PASS | PASS |
| Training-period identifiability | PASS | PASS |
| Evidence artifact upload | PASS | PASS |

The single skipped test on each version is the optional Meridian API integration test; the CI environment does not install the optional Meridian dependency. This is not evidence of a successful live Meridian adapter test.

Not verified in this acceptance audit:
- clean installation of `.[mmm,dev]` in a fresh environment;
- wheel and source-distribution builds;
- wheel installation smoke test;
- `mmm-lab --help` and `mmm-review --help`;
- fresh-environment execution of the reproducibility runbook;
- full documentation-link and artifact-reference audit;
- final integrated review on audited main using the authoritative Account 3 sensitivity/falsification evidence.

Packaging and reproducibility release gates are NOT_ASSESSED, not PASS.

## 11. Artifact inventory

| Evidence | Run | Artifact |
|---|---|---|
| Primary standard Meridian model | [47153434057](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057) | 15753848694; ZIP SHA-256 `f9d116a2a87db0c360ff94c23bfc838f46a67ce20bd7b05400d4f1affd065abf` |
| Historical Account 3 sensitivity/falsification | [47353511700](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47353511700) | Falsification artifact 15850328283; scenario starts only |
| Historical integrated review | [47353524442](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47353524442) | 15850787990; SHA-256 `4bb8096fe54037ecb3c43fb0981299af907c7a3ada120d55fbc15625dfcf591d` |
| Latest main CI | [47371999089](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47371999089) | CI passed on Python 3.11 and 3.12 |
| Latest Account 3 run available | [47362654412](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47362654412) | Pending; no jobs/artifacts at inspection |

Generated model and review outputs are workflow artifacts, not committed model binaries. The historical review artifact includes runner-local absolute paths in JSON inputs, so it does not prove a clean independent reproduction.

## 12. Known limitations and blockers

1. Latest Account 3 run remains pending with no jobs/artifacts; the earlier matrix has no terminal seven-scenario outcome.
2. Historical aggregate is 0/7 complete, 7/7 partial, 0/7 eligible; scenario metric tables are empty.
3. No current-main integrated review or final stakeholder HTML has been generated from authoritative final evidence.
4. PR #36 (Account 3 process-exit/interruption recovery) remains open; PR #31 is its older superseded equivalent. Account 1 stakeholder-report integration PR #34 is merged.
5. The primary model fails the newly merged governance R-hat threshold: max 1.05 and 288 parameters above 1.01; 62 divergences remain.
6. National temporal holdout R-squared is -4.875; separate geographic holdout national R-squared is -2.661 and all eight held-out geographies have negative R-squared.
7. Future-media lead tests show a potential falsification warning; primary canonical hash equality is unavailable.
8. ROI/mROI intervals are broad/overlapping; allocation review has ten uncertainty warnings; sensitivity-conditioned allocation robustness is unavailable.
9. No randomized experiment calibration exists; dataset is simulated.
10. Wheel/sdist, wheel install, CLI, clean runbook and full link checks remain unverified.

## 13. Final completion checklist

| Requirement | Status | Evidence / reason |
|---|---|---|
| Latest main inspected | PASS | `5f3db2ae5c2c7770655b2fd3fc7dc326dd7c419a` |
| Account 1 stakeholder-report integration | PASS | PR #34 merged into audited main; final evidence-based HTML still awaits authoritative inputs |
| Account 3 recovery integration | BLOCKED | PR #36 open; older PR #31 superseded |
| Primary model artifact/provenance inspected | PASS | Run 47153434057, artifact 15753848694 downloaded and reconciled |
| Primary predictive/model-risk gates | WARNING | National temporal R² -4.875; geographic national R² -2.661; sampler/identifiability warnings |
| Primary posterior convergence gate | BLOCKED | New governance rule fails: max R-hat 1.05; 288 values >1.01 |
| Seven scenarios terminal | BLOCKED | Latest run 47362654412 pending; prior matrix not terminal |
| Seven scenarios complete | BLOCKED | Historical aggregate 0/7 complete, 7/7 partial |
| Seven scenarios eligible | BLOCKED | 0/7 eligible; no final scenario diagnostics/manifests |
| Falsification current and lineage-matched | BLOCKED | Only historical warning artifact; current run pending |
| Integrated review on final evidence | BLOCKED | Historical review stale; current-main review absent |
| Self-contained stakeholder HTML | WARNING | Historical HTML built, not from authoritative final evidence |
| Governance implementation integrated | PASS | PR #28 merged; actual primary evidence fails its R-hat gate |
| Allocation robustness | WARNING | Mechanical feasibility only; 10 uncertainty warnings; sensitivity unavailable |
| Python 3.11 CI | PASS | 193 passed, 1 skipped; Ruff and ancillary checks passed |
| Python 3.12 CI | PASS | 193 passed, 1 skipped; Ruff and ancillary checks passed |
| Wheel and sdist builds | NOT_ASSESSED | Not run |
| Wheel installation smoke test | NOT_ASSESSED | Not run |
| CLI help checks | NOT_ASSESSED | Not run |
| Fresh-environment reproducibility runbook | NOT_ASSESSED | Not run |
| Documentation links/artifact references | NOT_ASSESSED | Full audit not run |
| `v1.0.0` release | BLOCKED | Release criteria unmet; no tag created |
| Real campaign-use approval | BLOCKED / PROHIBITED | Must remain `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS` |

## 14. Release decision

**Do not tag, publish or announce `v1.0.0`.**

Reconsider release only after Account 1 integration and Account 3 recovery are merged and verified; the authoritative main-branch matrix has seven genuine terminal scenario outcomes; manifests, diagnostics, numerical outputs and lineage are independently reconciled; sensitivity eligibility is validated; falsification evidence is current; the integrated post-fit review and self-contained HTML are regenerated from those exact artifacts; both Python CI jobs pass on the final release commit; and wheel/sdist, wheel installation, CLI and fresh-environment reproducibility checks pass.

Analytical warnings may remain in a technical release if fully documented. They do not authorize campaign decisions. The intended-use restriction remains:

`NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`

**Final technical readiness: BLOCKED — not release-complete.**
