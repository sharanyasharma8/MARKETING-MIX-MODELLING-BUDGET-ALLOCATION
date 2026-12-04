# Final Project Acceptance Report

**Repository:** `sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION`  
**Audit date:** 2026-12-04  
**Audited main commit:** `19eb475947f3bcc6bda6737cf72d82e70ed72f1e`  
**Disposition:** `BLOCKED — NOT READY FOR v1.0.0 RELEASE`  
**Decision-use status:** `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`

## 1. Executive summary

This is the refreshed independent acceptance-gate assessment of main at commit `19eb475947f3bcc6bda6737cf72d82e70ed72f1e`. It is not a release approval. Engineering integration and packaging controls have advanced, but authoritative sensitivity evidence, a full standard AKS candidate and the final post-fit review remain outstanding.

The archived primary Meridian 2.2.2 standard artifact was independently downloaded and inspected. It is computationally complete but fails the stricter posterior convergence gate (maximum R-hat 1.05; 288/749 defined values above 1.01; 62 divergences in 4,000 retained draws; minimum bulk ESS 66). It also has weak geographic generalization, broad overlapping ROI/mROI intervals, and no experimental calibration. Meridian's native `Status.PASS` does not override the independent posterior gate.

The seven-scenario sensitivity matrix is **still incomplete**. The only available Account 3 matrix run is `47372528953`, launched from earlier main commit `32bf7c58b96f94dc4b586059fa9b993fb990d328`, not current main `19eb475947f3bcc6bda6737cf72d82e70ed72f1e`. Its run-level status remains `queued`. The two started MCMC attempts (reference geometric lag-8 and binomial lag-8) have cancelled fit steps with no final manifests or recovery records; the remaining five scenarios are queued. Only two immutable started markers and the falsification artifact exist. There are no completed scenario results, no final diagnostics and no ranking-stability evidence; eligibility remains 0/7.

The new, opt-in training-only AKS alternative was merged as PR #41. A smoke-profile fit completed and selected 62 knots over the 143-week training period without using holdout KPI. However, that smoke fit used only 2 chains × 200 draws and had max R-hat 1.22 and 13 divergences / 400 draws. It verifies code execution only; it is not a standard-profile convergence result. A full standard AKS run is still required.

Release engineering is materially improved. Current-main CI on Python 3.11/3.12 passed 199 tests with one existing optional-Meridian skip per version and Ruff passed. Wheel/source distribution, metadata, clean-environment installation and CLI checks passed on both versions in the latest full packaging workflow (run `47379798810`, on the immediately preceding main commit before the telemetry-only PR #42). The full end-to-end reproducibility runbook and final evidence review remain outstanding.

**Conclusion:** do not create or publish `v1.0.0`. Technical release acceptance remains BLOCKED and decision-use remains `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`.

## 2. Main branch and integration status

- Current audited main: [`19eb475947f3bcc6bda6737cf72d82e70ed72f1e`](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/commit/19eb475947f3bcc6bda6737cf72d82e70ed72f1e).
- Integrated PRs include #27 (allocation robustness review), #28 (fail-closed governance), #30 (project neutrality/workflow integration), #32 (sampling memory/ESS hardening), #34 (stakeholder report integration), #36 (scenario failure/interruption recovery), #39 (CLI checks), #40 (release packaging verification), #41 (opt-in training-only AKS time-knot experiment), and #42 (cgroup v1/v2 plus host memory/swap telemetry fallback).
- PR #42 is now merged as commit [`19eb475947f3bcc6bda6737cf72d82e70ed72f1e`](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/commit/19eb475947f3bcc6bda6737cf72d82e70ed72f1e). Its exact-head CI run `47378821686` passed on Python 3.11 and 3.12. It adds cgroup v1/v2 fallback and host MemAvailable/swap telemetry without changing sampling. The active/stale matrix run `47372528953` predates this merge, so the new telemetry has not yet been validated on a fresh MCMC attempt.
- PR #38 (the prior interim acceptance snapshot) was merged in commit `82632845294cf6ea367d326294cc88055262207c`. This refresh updates that report for the later PR #41/#42 integrations and latest `main`. PRs #31, #35 and #37 are superseded/closed; they are not outstanding release dependencies.
- Current main CI: [run #47381235214](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47381235214), on commit `19eb475947f3bcc6bda6737cf72d82e70ed72f1e`, passed on Python 3.11 and 3.12 (199 passed, 1 skipped each; Ruff, pinned-data validation, OLS benchmark, identifiability, CLI smoke and evidence upload passed).
- Latest full main-branch packaging verification: [run #47379798810](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47379798810), passed on Python 3.11 and 3.12 on the immediately preceding main commit `1498ceab32b69aa3b9123ad72064cae763869780`; PR #42 changed only sensitivity telemetry/workflow code.
- Main-branch Meridian smoke run [#47379798383](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47379798383) remains pending on earlier main commit `1498ceab32b69aa3b9123ad72064cae763869780` behind the shared compute concurrency lane. It is configured for the smoke profile with the merged training-only AKS option; it is not a full standard candidate.
- No `v1.0.0` tag or GitHub release has been created.

The seven-scenario standard matrix is still the main analytical execution dependency. The current run uses sensitivity code including PR #36 interruption recovery; PR #41 changes the optional primary model path, not the sensitivity scenario specifications.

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

### Opt-in primary-model time-effect remediation experiment

The default primary model remains unchanged. PR #41 adds the optional `--train-only-aks` path using Meridian 2.2.2 Automatic Knot Selection (AKS) on an InputData object built only from the 143 pre-holdout weeks. The full model then uses the selected knot indices on the same KPI time coordinate; manifest metadata records the selected knot dates, training cutoff and `holdout_kpi_used_for_selection=false`.

Smoke workflow [#47378289941](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47378289941), artifact `15863251607`, completed successfully. It selected 62 knots between 2021-01-25 and 2023-10-16; the last knot is at the training cutoff and no knot is selected in the final 13-week holdout. However, this was only a smoke profile (2 chains × 200 retained draws), with maximum R-hat 1.22, 399/662 R-hat values above 1.01, and 13 divergences in 400 draws (3.25%). Meridian native health was PASS but goodness-of-fit was REVIEW.

This proves that the opt-in code path executes and preserves the holdout boundary. It does **not** establish convergence remediation. A full standard-profile candidate run must be performed separately, with 4 chains, 1,000 adaptation, 500 burn-in, 1,000 retained draws per chain, 500 prior draws, seed 2026 and the same final 13-week holdout. Review its full R-hat, bulk/tail ESS, divergences, MCSE, health, predictive and posterior channel outputs against the unchanged governance gates. The original saved fit remains the baseline.

### Temporal predictive performance

The saved predictive CSVs agree:

| Granularity | Split | R-squared | MAPE | wMAPE |
|---|---|---:|---:|---:|
| Geo-week | Train | 0.778706 | 25.15% | 19.78% |
| Geo-week | Test | 0.690781 | 33.37% | 22.88% |
| National | Train | 0.930974 | 1.44% | 1.43% |
| National | Test | **-4.875208** | 11.11% | 10.91% |

The strongly negative national temporal holdout R-squared is preserved as a material failure/warning. It is not averaged away by positive geo-week R-squared. The OLS benchmark on the same 520 geo-week holdout rows records R-squared 0.682878, MAE 2,527,236.99, RMSE 3,521,542.25 and wMAPE 22.8867%. This is a predictive benchmark, not a causal estimator.


**Interpretation boundary:** Meridian's official guidance cautions against using a large contiguous time holdout to assess KPI forecasting; the framework is not designed as a general contiguous-time forecast model. The observed -4.875 R-squared is retained as a serious limitation for that temporal forecast stress test, but it is not itself a test of causal-effect validity or a reason to hide/redefine the metric. See [Meridian holdout guidance](https://developers.google.com/meridian/docs/advanced-modeling/holdout). A balanced geo-time holdout would be a complementary interpolation check, not a replacement for the saved temporal or geographic generalization results.

### Geographic validation

The separate 32/8 geography holdout is distinct from the primary chronological holdout. Its saved review records geo-level held-out R-squared 0.550751, MAPE 44.15% and wMAPE 30.43%; national aggregation for those held-out geographies has R-squared **-2.661479** and wMAPE 20.46%. All eight held-out geographies have negative R-squared. This is a material generalization warning.

### Identifiability and ROI/mROI uncertainty

The channel-identifiability assessment is `review_required` with five warnings. Channel2 has weak independent exposure/spend support; the primary data profile records zero spend in 64.26% of its geo-weeks.

The primary posterior reports total paid-channel incremental outcome mean about 315.05M, with a 90% interval about 230.82M–415.64M. All five paid-channel ROI intervals share a common intersection (approximately 0.585–1.695); all five mROI intervals share a common intersection (approximately 0.299–0.855). The channel estimates are broad and overlapping; point-estimate rankings are not a reliable selection basis. These model-conditional outputs are not actual advertiser returns.

## 5. Seven-scenario sensitivity evidence

### Current authoritative run

The latest available Account 3 matrix is [run #47372528953](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47372528953), launched from pre-PR-41/PR-42 main commit `32bf7c58b96f94dc4b586059fa9b993fb990d328`. It is not a run on current main `19eb475947f3bcc6bda6737cf72d82e70ed72f1e`.

At the latest inspection:
- Pinned-panel validation completed successfully.
- The falsification job completed and uploaded artifact `15862207741`.
- `reference_geometric_lag8_hill_default_prior` and `binomial_lag8_hill_default_prior` both have cancelled MCMC fit steps and only immutable started markers; no final manifest or recovery record was uploaded. Treat both as **PARTIAL / terminal cause unknown**, not model-level statistical failures and not COMPLETE.
- The remaining five scenario jobs are queued. The workflow-level status remains `queued`; the run is stale relative to current main and predates PR #42 telemetry.

The previous legacy run #18 (`47353511700`) has been manually cancelled and no longer holds the concurrency lane. Do not count its attempts as current final evidence.

### Current evidence state

| Outcome | Scenarios with final evidence |
|---|---:|
| COMPLETE | 0 |
| PARTIAL / interrupted or cancelled before terminal record | 2 |
| FAILED with a terminal model/process record | 0 |
| Queued / not started | 5 |
| Decision-evidence eligible | 0 / 7 |

The run has only two started markers (reference and binomial) plus the completed falsification artifact. The fit steps for both started scenarios were cancelled without uploaded final manifests/recovery records. There are no final R-hat, bulk ESS, divergence, model-health, ROI/mROI, predictive or allocation outputs.

No scenario-conditioned ROI/mROI range, allocation movement, cross-scenario comparison or channel-ranking stability is supportable. The aggregator must preserve the interrupted scenario as PARTIAL and the evidence gate must remain BLOCKED until all seven outcomes are terminal and individually inspected.

## 6. Causal falsification

The current main-derived Account 3 run #21 produced falsification artifact `15862207741`; its result JSON and report were independently downloaded and inspected. The falsification task completed successfully, but the overall diagnostic status is `potential_falsification_warning`, not causal approval.

The evidence records:
- 40 geographies and 5,720 training geo-week rows; final 13-week holdout KPI is excluded from all diagnostics.
- Source commit `4229a279581b11ee09ad6f616324f90778480a25`, raw Git blob SHA-1 `855e25fe5f76cc895d458f456f7a1d45ba5d87b8`, canonical training-panel SHA-256 `88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7`.
- Future-media lead joint Wald chi-square 35.83 (15 df), p = 0.0018696, flagged as `potential_falsification_warning`.
- After multiple-testing correction, no individual channel-level lead relationship is flagged.
- 500 seeded circular-shift placebo replications: observed partial R-squared 0.000677936, empirical upper-tail p = 0.6088; `no_detectable_placebo_relationship`.

The future-media lead association is compatible with reverse targeting, anticipatory demand or omitted temporal confounding; it is not proof of causal invalidity. The placebo result does not prove causal identification. Primary-run lineage remains `warning_primary_hash_unavailable` because the archived primary manifest has no canonical panel SHA-256 for direct hash equality, although source commit, Git blob, row/geography/date/holdout metadata match exactly. No causal-validity claim is made.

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

The latest available post-fit review is [run #47372542100](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47372542100), artifact `15860212631`, created on main commit `32bf7c58b96f94dc4b586059fa9b993fb990d328`. The workflow itself completed successfully, but the integrated assessment is **BLOCKED**. It consumed earlier sensitivity run `47370995516`, which contained no scenario execution records or final manifests; the report therefore recorded 0 complete, 0 partial, 0 failed, 7 not run and 0/7 eligible. It also found falsification results unavailable in that older input. This review predates current Account 3 run #21 and must not be represented as the final review.

The current #21 falsification artifact is now available, but its seven MCMC scenarios are not terminal. The review must be rerun automatically/explicitly against the exact completed Account 3 run after all seven scenarios and their manifests are uploaded. The resulting pipeline disposition, governance assessment, findings register and stakeholder HTML must be inspected; workflow success or report-build PASS is not itself analytical acceptance.

The stakeholder renderer integrated by PR #34 and governed by PR #28 is in main. It can generate a self-contained HTML document, but no current authoritative final HTML report exists yet.

## 9. Governance and intended use

PR #28 is now merged. Its fail-closed governance implementation requires exact pinned dataset provenance, internally consistent manifests, numeric posterior diagnostics, valid predictive/allocation exports and exactly seven complete, eligible, lineage-matched sensitivity scenarios. It preserves missing experiment calibration as NOT_ASSESSED and permanently fixes decision-use status to `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`.

The inspected primary posterior would fail the new R-hat gate. The sensitivity gate cannot pass without seven final eligible scenario records. No genuine randomized experiment calibration exists; synthetic test fixtures are not experiment evidence. No campaign-use approval, allocation approval, champion selection or real-world causal claim is made.

## 10. CI, tests and packaging

Latest main-branch CI [run `47381235214`](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47381235214) on commit `19eb475947f3bcc6bda6737cf72d82e70ed72f1e` completed successfully:

| Check | Python 3.11 | Python 3.12 |
|---|---|---|
| `ruff check .` | PASS | PASS |
| `pytest -q` | 199 passed, 1 skipped | 199 passed, 1 skipped |
| Pinned dataset validation | PASS | PASS |
| Chronological OLS benchmark | PASS | PASS |
| Training-period identifiability | PASS | PASS |
| Evidence artifact upload | PASS | PASS |

The one skipped test is the existing optional Meridian integration test in standard CI; Meridian itself is exercised in the dedicated Meridian smoke workflow.

Main-branch release packaging [run `47379798810`](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47379798810) passed on Python 3.11 and 3.12 on the immediately preceding main commit `1498ceab32b69aa3b9123ad72064cae763869780`. PR #42 modifies only sensitivity-runner telemetry/workflow code and does not change package metadata, dependencies or CLI; the packaging checks remain applicable to this telemetry-only merge. Both versions built the wheel and source distribution, passed `twine check`, installed the wheel and sdist in separate fresh virtual environments, passed `pip check`, imported the installed package and smoke-tested `mmm-lab --help`, `mmm-review --help` and the reporting module CLI. Verified distributions were uploaded as workflow artifacts.

Still not verified:
- end-to-end execution of the complete reproducibility runbook in a fresh environment using the final integrated model/sensitivity/review artifacts;
- full documentation link and artifact-reference audit;
- the full standard AKS model fit and its convergence/predictive review;
- final integrated post-fit review and stakeholder HTML from authoritative seven-scenario evidence.

Packaging, wheel/sdist installs and CLI smoke checks are now PASS; the end-to-end analytical reproduction gate remains NOT_ASSESSED/BLOCKED.

## 11. Artifact inventory

| Evidence | Run | Artifact / status |
|---|---|---|
| Primary standard Meridian baseline | [47153434057](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057) | Artifact 15753848694; ZIP SHA-256 `f9d116a2a87db0c360ff94c23bfc838f46a67ce20bd7b05400d4f1affd065abf` |
| Current Account 3 sensitivity/falsification | [47372528953](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47372528953) | Falsification artifact 15862207741; two scenario-start artifacts; no final scenario manifests yet |
| Current post-fit review available | [47372542100](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47372542100) | Artifact 15860212631; overall BLOCKED; based on older no-scenario input |
| AKS smoke candidate | [47378289941](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47378289941) | Artifact 15863251607; 2 chains × 200 draws; 62 training-only knots; max R-hat 1.22; 13 divergences |
| Main CI | [47381235214](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47381235214) | PASS; 199 passed / 1 skipped on Python 3.11 and 3.12 |
| Main packaging verification | [47379798810](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47379798810) | PASS; wheel/sdist, twine, clean venv install, pip check and CLI smoke on both Python versions |

Generated model/review outputs are workflow artifacts, not committed model binaries. The historical primary model artifact does not contain a canonical panel SHA-256 in its original manifest; current falsification carries a canonical fingerprint but direct primary-hash equality is unavailable.

## 12. Known limitations and blockers

1. **Sensitivity matrix incomplete:** Account 3 run #47372528953 (pre-PR-42 commit) has two cancelled/started-only attempts and five queued scenarios. No final scenario manifests/diagnostics are available; 0/7 can be called complete or evidence-eligible. No new seven-scenario run on current main `19eb4759...` is available.
2. **Runner-resource risk:** the reference and binomial lag-8 attempts in run #21 were cancelled after runner shutdown/interruption; the earlier log showed process RSS near 15.2 GB, while cgroup memory counters were unavailable. This does not establish a definite OOM cause. PR #42 is now merged and adds cgroup v1/v2 plus host MemAvailable/swap fallback telemetry. The interrupted run predates that change, so a fresh current-main MCMC attempt is needed to test the enhanced diagnostics.
3. **Primary posterior convergence:** archived standard default fit has max R-hat 1.05; 288/749 defined parameters exceed 1.01; 62 divergences (1.55%); minimum bulk ESS 66. It fails the current convergence gate.
4. **AKS candidate not yet accepted:** merged opt-in training-only AKS path passed a smoke fit, but the smoke posterior has max R-hat 1.22 and 13 divergences. A full standard 4-chain candidate run and independent diagnostics are still required.
5. **Temporal holdout interpretation:** national R-squared -4.875 is preserved as a result of the original large contiguous 13-week forecast stress test. Meridian's official guidance cautions that Meridian is not designed for forecasting KPI over large contiguous temporal holdouts; this number should not be treated as a causal-effect test or hidden/redefined.
6. **Geographic generalization:** separate 8-geography holdout has national R-squared -2.661 and all eight held-out geographies have negative individual R-squared. This remains a material unseen-geography generalization warning.
7. **Channel support and uncertainty:** Channel2 has sparse exposure (64.26% zero-spend geo-weeks in the inspected source profile), identifiability remains review_required, and ROI/mROI intervals overlap broadly. No reliable ranking or Channel2 decision is justified.
8. **Causal falsification:** current future-media lead joint p = 0.00187 remains a potential falsification warning; circular-shift placebo p = 0.6088 does not establish causal validity.
9. **No experimental calibration:** no genuine randomized lift-test/experiment data have been supplied; calibration remains `NO_EXPERIMENTS_AVAILABLE`.
10. **Final integrated review:** latest available review is BLOCKED and predates the current Account 3 run. Final review and stakeholder HTML must be regenerated from the exact terminal sensitivity/falsification run.
11. **Reproducibility completion:** distribution packaging and CLI smoke checks have passed, but the full fresh-environment end-to-end runbook and full docs/link audit remain outstanding.
12. **Decision-use restriction:** simulated data, weak generalization, convergence risk, broad channel uncertainty and missing experiment calibration continue to prohibit real campaign-use approval.

## 13. Final completion checklist

| Requirement | Status | Evidence / reason |
|---|---|---|
| Latest main inspected | PASS | `19eb475947f3bcc6bda6737cf72d82e70ed72f1e` |
| Governance and stakeholder-report integration | PASS | PRs #28 and #34 merged |
| Sensitivity process failure/interruption recovery | PASS | PR #36 merged; current interrupted job remains PARTIAL |
| Opt-in training-only AKS implementation | PASS (code path only) | PR #41 merged; smoke fit artifact inspected; full standard run pending |
| Sensitivity memory telemetry fallback | PASS (implementation/CI) | PR #42 merged; exact-head CI `47378821686` passed; operational MCMC verification awaits a fresh run |
| Primary default model convergence | BLOCKED | Max R-hat 1.05; 288 values >1.01; 62 divergences |
| AKS standard-profile convergence | NOT_ASSESSED | Smoke only; max R-hat 1.22 and 13 divergences in smoke profile |
| Seven scenarios terminal | BLOCKED | 2 cancelled/partial without terminal record; 5 queued; old run-level status queued |
| Seven scenarios complete and eligible | BLOCKED | 0 final manifests / 0 eligible at current inspection |
| Current falsification artifact | WARNING | Run #21 future-media lead p=0.00187; placebo p=0.6088; primary hash unavailable |
| Final integrated review on current sensitivity evidence | BLOCKED | Latest available review #47372542100 is BLOCKED and predates current run #21 |
| Final stakeholder HTML from authoritative evidence | BLOCKED | No current authoritative review artifact |
| Geographic generalization | WARNING / BLOCKED FOR DEPLOYMENT | 8/8 held-out geographies have negative R-squared |
| Channel identifiability / ROI-mROI uncertainty | WARNING | Channel2 sparse support; five identifiability warnings; broad overlapping intervals |
| Experiment calibration | NOT_ASSESSED | `NO_EXPERIMENTS_AVAILABLE` |
| Python 3.11 CI | PASS | 199 passed, 1 skipped; Ruff and ancillary checks passed |
| Python 3.12 CI | PASS | 199 passed, 1 skipped; Ruff and ancillary checks passed |
| Wheel and sdist builds | PASS | Main packaging run #47379798810 |
| Clean wheel/sdist installs and pip check | PASS | Separate fresh virtual environments on both versions |
| CLI smoke checks | PASS | `mmm-lab`, `mmm-review`, reporting module |
| Fresh-environment full reproducibility runbook | NOT_ASSESSED | Not yet executed end to end |
| Full documentation link/artifact audit | NOT_ASSESSED | Not yet completed |
| `v1.0.0` release | BLOCKED | Sensitivity, standard AKS diagnostics and final review incomplete |
| Real campaign-use approval | BLOCKED / PROHIBITED | Must remain `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS` |

## 14. Release decision

**Do not tag, publish or announce `v1.0.0`.**

Reconsider release only after the current authoritative main-branch matrix has seven genuine terminal scenario outcomes; manifests, diagnostics, numerical outputs and lineage are independently reconciled; sensitivity eligibility is validated; falsification evidence is current; the integrated post-fit review and self-contained HTML are regenerated from those exact artifacts; both Python CI jobs pass on the final release commit; wheel/sdist, wheel installation and CLI checks pass; and the full fresh-environment reproducibility runbook is executed successfully.

Analytical warnings may remain in a technical release if fully documented. They do not authorize campaign decisions. The intended-use restriction remains:

`NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`

**Final technical readiness: BLOCKED — not release-complete.**
