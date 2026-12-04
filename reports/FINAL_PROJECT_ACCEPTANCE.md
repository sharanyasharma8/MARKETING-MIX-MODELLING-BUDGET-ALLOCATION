# Final Project Acceptance Report — Documentation and Evidence Refresh

**Audit date:** 2026-12-05  
**Audited main commit:** `aabb1cf28c234d85c8a2b8386630eaa894f43822`  
**Disposition:** **BLOCKED — NOT READY FOR v1.0.0 RELEASE**  
**Decision-use status:** `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`

## 1. Executive summary

The main-branch scalar-safe R-hat correction is now merged (PR #50). The previous completed seven-scenario matrix, run #47385751179, exposed a zero-dimensional xarray conversion defect and produced seven PARTIAL scenario records. It is a superseded pre-fix attempt, not a valid statistical-convergence assessment. A corrected standard-profile replacement matrix, run #47408638621, is now executing on the updated main commit.

As of the latest inspection of run #47408638621, the authoritative-main guard and pinned-panel falsification job had passed. The reference scenario has completed its standard-profile fit and uploaded result artifact #15880504526, but it is not decision-evidence eligible: max R-hat 1.09012, 330 parameters above 1.01, 97 divergences, minimum bulk ESS 31.45 and Meridian native health FAIL. The binomial lag-8 scenario is currently running; five scenarios remain queued. The cross-scenario aggregate and ranking-stability evidence are not yet available, so specification robustness and matrix-wide sensitivity eligibility remain blocked.

Engineering checks on the current audited main commit `aabb1cf28c234d85c8a2b8386630eaa894f43822` passed after the documentation refresh merge. Core CI run #47410885317 on Python 3.11 and 3.12 reported 203 passed and one optional Meridian-dependent test skipped on each version; Ruff passed. Packaging run #47410885501 passed wheel and source-distribution builds, metadata validation, clean-environment installs and CLI/package smoke checks on both Python versions. These checks do not substitute for the outstanding Bayesian evidence.

The latest integrated review available at this audit, run #47372542100, predates both the pre-fix sensitivity run and the corrected replacement run. It is historical only. No authoritative stakeholder HTML generated from the corrected run has been verified.

**Conclusion:** release readiness remains BLOCKED. Do not announce a final technical release, present channel rankings as robust, or recommend a real campaign allocation. Complete the corrected sensitivity run, inspect its diagnostic outputs and lineage, and regenerate the post-fit review and stakeholder HTML from the exact terminal evidence.

## 2. Audited revision and engineering verification

Audited main: `aabb1cf28c234d85c8a2b8386630eaa894f43822` (post-merge docs refresh).

| Check | Run | Verified result |
|---|---|---|
| Core CI | [#47410885317](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47410885317) | Python 3.11: 203 passed, 1 optional skip; Python 3.12: 203 passed, 1 optional skip; Ruff passed on both |
| Release packaging | [#47410885501](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47410885501) | Wheel and source distribution built, metadata checked, clean installs and CLI/package smoke checks passed on Python 3.11 and 3.12 |
| Corrected sensitivity/falsification | [#47408638621](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47408638621) | Reference scenario COMPLETE but ineligible; binomial lag-8 active; five scenario jobs queued; falsification execution passed |
| Latest integrated post-fit review | [#47372542100](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47372542100) | Historical; predates the latest sensitivity attempts |

The standard CI job intentionally installs the core development extra, not the optional Meridian extra. The one skipped test imports a Meridian integration dependency that is not present in that environment. A dedicated Meridian workflow exercises the heavy dependency path; a green core CI run does not assert that MCMC sampling has completed.

### Recent relevant integrations

- PR #42 added cgroup v1/v2 and host-memory telemetry fallback.
- PR #43 changed R-hat and bulk-ESS evaluation to process posterior variables one at a time.
- PRs #46 and #47 aligned the primary and sensitivity workflows on the recovered shared concurrency group and prevented workflow-only edits from launching an unnecessary primary smoke fit.
- PR #48 added persistent per-scenario process memory telemetry (`VmRSS`, `VmHWM`, `VmSize`, `VmData`).
- PR #49 corrected governance handling of undefined R-hat values for zero-variance parameters.
- PR #50 fixed scalar ArviZ R-hat serialization and launched the corrected sensitivity replacement run.

The primary model-fit and sensitivity workflows share `account3-standard-evidence-refs/heads/main-v3`. The primary workflow uses `cancel-in-progress: false`; the sensitivity workflow has a narrow one-time recovery condition for a main push carrying `[reclaim-obsolete-rhat-run]`. Ordinary pushes and manual dispatches remain serialized without cancelling an active run. PR #51 proposed lower prior/reconstruction processing batch sizes but was closed as superseded while the corrected matrix was active. No batch-size change was merged; the current replacement run uses prior batch size 10 and posterior reconstruction batch size 5, with per-process VmRSS/VmHWM telemetry to guide any later tuning decision.

## 3. Dataset, provenance and evaluation design

The project uses Google's public simulated geo-level Meridian panel, not real advertiser data.

- Source repository: `google/meridian`.
- Pinned source commit: `4229a279581b11ee09ad6f616324f90778480a25`.
- Raw source Git blob SHA-1: `855e25fe5f76cc895d458f456f7a1d45ba5d87b8`.
- Dimensions: 6,240 geo-week rows, 40 geographies and 156 consecutive weekly periods.
- Date range: 25 January 2021 to 15 January 2024.
- Primary chronological split: 143 training weeks through 16 October 2023; final 13-week holdout from 23 October 2023 through 15 January 2024.
- The archived primary manifest predates the canonical panel fingerprint contract. It has no canonical panel SHA-256; later evidence can be matched on source identity and panel metadata, but direct historical hash equality remains unavailable.

The standard fit uses Google Meridian 2.2.2, four chains, 1,000 adaptation steps, 500 burn-in draws, 1,000 retained draws per chain, 500 prior draws and seed 2026. Holdout KPI is excluded from model fitting and training-only knot selection.

## 4. Historical primary-model evidence

The retained primary standard fit is [Meridian run #47153434057](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057), artifact 15753848694, artifact ZIP SHA-256 `f9d116a2a87db0c360ff94c23bfc838f46a67ce20bd7b05400d4f1affd065abf`. It remains the historical reference fit; it is not replaced by the sensitivity matrix.

### Posterior diagnostics

- Maximum defined R-hat: 1.05.
- 288 of 749 defined R-hat values exceed 1.01; two are at or above 1.05.
- Divergences: 62 of 4,000 retained draws (1.55%).
- Minimum bulk ESS: 66.
- Seven undefined R-hat values relate to zero-variance parameters and are unassessed, not convergence passes.
- Meridian's native health result was PASS, while goodness-of-fit was REVIEW. Native PASS does not override the independent posterior convergence assessment.

### Temporal predictive results

| Granularity | Split | R-squared | MAPE | wMAPE |
|---|---|---:|---:|---:|
| Geo-week | Temporal holdout | 0.690781 | 33.37% | 22.88% |
| National | Train | 0.930974 | 1.44% | 1.43% |
| National | Temporal holdout | **-4.875208** | 11.11% | 10.91% |

The national holdout R-squared is materially negative and must remain visible. Meridian guidance cautions that the framework is not designed as a general large contiguous-time KPI forecast model; this metric is retained as a predictive stress-test limitation, not reinterpreted as a causal-effect test.

The separate 32/8 geography holdout records geo-level R-squared 0.550751 and national aggregation R-squared -2.661479; all eight held-out geographies have negative R-squared. It is a separate generalization experiment, not a replacement for the primary temporal holdout.

All five channel ROI and mROI posterior intervals overlap broadly. The model does not justify reliable ranking from posterior point estimates alone. Channel2 is particularly weakly supported, with a high share of zero-spend geo-weeks in the simulated panel. No causal effect or actual advertiser return is claimed.

### Opt-in time-effect alternative

The training-only AKS option was smoke-tested in [run #47378289941](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47378289941), artifact 15863251607. That run selected 62 knots using the 143-week training period, but it used only two chains and 200 retained draws per chain and reported maximum R-hat 1.22 and 13 divergences in 400 draws. It verifies execution and holdout separation only; it is not a full standard-profile convergence result or an accepted remediation.

## 5. Pre-fix sensitivity attempt — historical, superseded

The last completed pre-fix sensitivity attempt is [run #47385751179](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47385751179), analysis commit `6a1c4ccf5162934c73fe5111ac791f6d0cec08d6`. Consolidated artifact [15879817211](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47385751179/artifacts/15879817211), SHA-256 `cb10d642a45515343c9e973767f69a8d10431412d4f7631ec54c74a978481956`.

It recorded **0 COMPLETE, 7 PARTIAL, 0 FAILED, 0 NOT_RUN and 0/7 eligible**. All seven scenarios encountered `ValueError: no valid index for a 0-dimensional object` while serializing scalar ArviZ R-hat outputs. Bulk ESS and native model-health outputs were recorded, but maximum/median R-hat, threshold counts and divergence totals were null. Three native health summaries were PASS and four FAIL; none could be accepted without the required R-hat output.

The Actions jobs exited with code 1, but the scenario evidence correctly retained PARTIAL status. This is a diagnostic export/serialization failure, not proof that the seven fitted models each failed statistical convergence. Archived scenario bundles do not include posterior draws, so missing diagnostics cannot be reconstructed after the fact. No channel ranking-stability conclusion is available from this run.

## 6. Scalar-safe diagnostic correction and current replacement run

PR #50, [Fix scalar R-hat export in sensitivity scenarios](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/50), was merged in main at commit `a089eb996bff122c7e25a1d90a65fc8ae8d31004`. The implementation now reads each ArviZ diagnostic variable's array values and dimension coordinates directly, rather than using DataFrame conversion for scalar-only xarray datasets. Undefined R-hat values remain explicitly null/unassessed; assessed and unassessed parameter counts are recorded; sampler-native divergence totals are exported. Eligibility still requires complete R-hat assessment, max R-hat ≤ 1.01, zero values above threshold, and zero divergences. No threshold was relaxed.

The corrected replacement matrix is [workflow run #47408638621](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47408638621), launched from audited main.

At the latest inspection:
- Authoritative-main guard: PASS.
- Pinned-panel falsification job: completed successfully.
- Reference geometric / lag-8 / Hill / default-prior scenario: COMPLETE as an execution record, but not decision-evidence eligible.
- Binomial lag-8 scenario: in progress; the other five standard scenarios are queued.
- Final seven-scenario aggregate and ranking-stability output: not yet available.

The first corrected scenario's diagnostics are available and fail the specified model gates; see the first-scenario evidence below. The other six scenario diagnostics and matrix-wide eligibility remain IN_PROGRESS / NOT_ASSESSED. Do not reuse the pre-fix matrix's missing R-hat values or health states as if they described the corrected run. Refresh this section from the terminal run manifests and exact run artifact when the matrix completes.

### First corrected scenario diagnostics and memory evidence

The reference scenario result is [artifact #15880504526](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47408638621/artifacts/15880504526). Its execution record is COMPLETE with exit code 0 and a standard-profile manifest. It reproduces the full sampling configuration and the pinned panel fingerprint `88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7`; source commit/blob, 6,240 rows, 40 geographies, 156 weeks, holdout dates, seed and sampling controls all match.

The R-hat export now succeeds and explicitly records seven undefined zero-variance parameter values rather than aborting. Numeric diagnostics for the 749 assessable values are poor: maximum R-hat **1.09012**, median 1.00546 and **330** above 1.01. There are **97** divergent transitions in 4,000 retained draws. Bulk ESS was assessed for 756 parameters, with minimum **31.45** and median **884.34**. Meridian native health is `Status.FAIL`, with its convergence check FAIL and goodness-of-fit REVIEW. The scenario is COMPLETE as an execution record but has `decision_evidence_eligible=false`; its ROI/mROI and allocation outputs must not be interpreted as decision-grade.

The same artifact includes `memory_telemetry.log`. The fit process peak resident high-water mark was **3,509,740 kB (3.35 GiB)** and peak `VmRSS` 3,442,628 kB (3.28 GiB). Host `MemAvailable` remained at least **11.37 GiB** during the recorded window. The runner did not expose cgroup v1/v2 usage or limits, so container-level limits remain unknown. This is substantially lower than the earlier reported process RSS readings near 12.6–15.2 GB, but it is one scenario/runner observation and not proof that every scenario has identical memory use.

The current main execution settings remain posterior chain batches `[1,1,1,1]`, prior sampling batch size 10, posterior reconstruction batch size 5 and `parallel_iterations=1`, with four chains, 1,000 adaptation, 500 burn-in, 1,000 retained draws per chain, 500 prior draws, seed 2026 and the final 13-week holdout. The separate proposal to reduce prior/reconstruction batch sizes was closed as superseded; those reduced values are not current main behavior. Inspect the replacement run's per-process VmRSS/VmHWM trace before deciding whether further memory tuning is warranted.

## 7. Falsification and lineage

The pre-fix run #47385751179 completed its falsification task with `potential_falsification_warning`: future-media lead joint Wald p=0.00187; circular-shift placebo empirical p=0.6088. A future-media lead association can be compatible with reverse targeting, anticipatory demand or omitted temporal confounding. It is not proof of reverse causality or causal invalidity; a non-significant placebo does not prove causal validity.

The falsification job in corrected run #47408638621 completed its execution step, but its own numerical result artifact must be inspected before copying any statistics into a new final report. Do not carry forward old p-values as current-run results.

The archived primary manifest lacks canonical panel SHA-256. Consequently the old primary-to-independent-analysis comparison is `warning_primary_hash_unavailable` even though recorded source commit, raw blob, dimensions, geography IDs, date range, holdout and settings match. The corrected run must report provenance parity based on its actual manifests, preserving this limitation until exact hash comparison is possible.

## 8. Stakeholder presentation and HTML report status

The repository's stakeholder-facing presentation output is a self-contained HTML report generated from saved model and review artifacts. The reporting module is a renderer: it does not fit a model, rerun MCMC, execute sensitivity analysis, calculate new diagnostics, or grant approval.

The latest available integrated review [run #47372542100](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47372542100) predates the pre-fix sensitivity run and current replacement run. It is historical only. No authoritative stakeholder HTML generated from corrected run #47408638621 has been verified.

Once the corrected matrix is terminal, regenerate the post-fit review against its exact artifacts and verify that:
- scenario counts and per-scenario status match every final manifest;
- R-hat, bulk ESS, divergence, health, predictive, ROI/mROI and allocation tables agree with their source evidence;
- provenance, falsification warnings, missing evidence and limitations are clearly labelled;
- the HTML and Markdown disposition match the machine-readable governance assessment;
- no channel-ranking, allocation-approval, causal-validity or campaign-use claim exceeds the evidence.

A successful report-rendering job is not analytical acceptance. Do not present the historical HTML/review as a current completed assessment.

## 9. Governance, experimental calibration and intended use

The underlying dataset is public simulated data. No genuine geo-lift, conversion-lift or randomized incrementality results are supplied; experiment calibration remains `NO_EXPERIMENTS_AVAILABLE`. Synthetic fixtures validate implementation only and are not experimental evidence.

Predictive accuracy, model-estimated incremental contribution and causal effects are distinct. Observational MMM relies on assumptions about confounding, media allocation endogeneity, timing, interference, functional form and independent media variation that cannot be proven from this simulated panel. Broad posterior intervals, weak channel support, temporal/geographic generalization warnings, convergence concerns and incomplete specification sensitivity preclude decision-grade claims.

The project must retain:

`NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`

No champion specification, channel ranking, optimized budget mix or campaign recommendation is approved by the current evidence.

## 10. Acceptance checklist

| Requirement | Status | Evidence / outstanding condition |
|---|---|---|
| Audited main revision | PASS | `aabb1cf28c234d85c8a2b8386630eaa894f43822` |
| Python 3.11 core CI | PASS | Run #47410885317; 203 passed, 1 optional skip; Ruff passed |
| Python 3.12 core CI | PASS | Run #47410885317; 203 passed, 1 optional skip; Ruff passed |
| Wheel and source distribution build | PASS | Run #47410885501 on both Python versions |
| Clean distribution installs and CLI smoke checks | PASS | Run #47410885501 on both Python versions |
| Scalar-safe R-hat implementation merged | PASS | PR #50 |
| Corrected seven-scenario run | IN_PROGRESS | Run #47408638621; one scenario COMPLETE but ineligible, binomial lag-8 active, five queued |
| Reference scenario execution | COMPLETE | Artifact #15880504526; standard sample profile and panel lineage match |
| Reference scenario convergence / native health | FAIL | Max R-hat 1.09012; 330 above 1.01; 97 divergences; ESS min 31.45; Meridian health FAIL |
| Reference scenario memory telemetry | OBSERVED | VmHWM 3.35 GiB; host MemAvailable minimum 11.37 GiB; cgroup limits unavailable |
| Seven terminal scenario manifests | NOT_ASSESSED | Six scenario outcomes not yet terminal |
| Matrix-wide R-hat / ESS / divergence / eligibility gates | IN_PROGRESS | Only the reference scenario has final diagnostics; it is not eligible |
| Sensitivity ranking stability | NOT_ASSESSED | No eligible corrected scenario set yet |
| Current falsification statistics | NOT_ASSESSED | Corrected-run job completed; its artifact must be inspected |
| Primary historical hash parity | WARNING | Original primary manifest has no canonical panel SHA-256 |
| Current integrated post-fit review | BLOCKED | Latest available run #47372542100 is historical |
| Current authoritative stakeholder HTML | BLOCKED | Must be generated from the corrected exact-run evidence |
| Full standard AKS candidate validation | NOT_ASSESSED | Smoke run only; standard candidate still required |
| Experimental calibration | NOT_ASSESSED | `NO_EXPERIMENTS_AVAILABLE` |
| Fresh-environment full reproducibility runbook | NOT_ASSESSED | Not yet verified end to end |
| Technical release readiness | BLOCKED | Corrected sensitivity matrix and integrated report incomplete |
| Real campaign-use approval | BLOCKED / PROHIBITED | Retain `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS` |

## 11. Required next actions

1. Allow the corrected run #47408638621 to reach terminal states; inspect every scenario manifest, R-hat table, undefined-parameter count, bulk ESS, divergence count, model-health output and decision-evidence eligibility.
2. Reconcile the seven scenario manifests, standard sampling settings, source commit/blob, canonical panel fingerprint, dates, holdout and seed. Preserve interrupted and failed records; do not silently omit them.
3. Inspect the corrected run's falsification artifact and record its own p-values and provenance assessment. Preserve the historical primary-manifest hash limitation where relevant.
4. Run the integrated post-fit governance review on that exact evidence set. Inspect the JSON assessment, findings register, Markdown summary and generated stakeholder HTML for numerical and status parity.
5. Complete the full standard-profile AKS candidate review and fresh-environment reproducibility runbook before reconsidering technical release readiness.

**Final technical readiness: BLOCKED — not release-complete.**  
**Decision-use status: NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS.**
