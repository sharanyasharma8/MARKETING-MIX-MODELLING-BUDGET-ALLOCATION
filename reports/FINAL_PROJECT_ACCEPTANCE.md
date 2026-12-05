# Final Project Acceptance Report — Documentation and Evidence Refresh

**Audit date:** 2026-12-05  
**Audited main commit:** `121d6fd8eda9d5367bda6722ac9982c825787bf2`  
**Disposition:** **BLOCKED — NOT READY FOR v1.0.0 RELEASE**  
**Decision-use status:** `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`

## 1. Executive summary

The code and engineering foundation is substantially implemented. Main-branch CI on Python 3.11 and 3.12 passes, distribution packaging and clean-environment installs have passed, and the sensitivity workflow has now completed its full seven-scenario standard matrix.

The authoritative corrected sensitivity run is [#47414190377](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377), from main commit `121d6fd8eda9d5367bda6722ac9982c825787bf2`. All seven scenario jobs and the aggregate job completed successfully. The scenario register records **7 COMPLETE, 0 PARTIAL, 0 FAILED, 0 NOT_RUN**. This is an execution-complete matrix, not a statistically accepted matrix: **0/7 scenarios are decision-evidence eligible**. Every scenario fails the strict convergence gate; maximum R-hat ranges from 1.0329 to 1.1212, each has parameters above 1.01, and each has non-zero divergent transitions. Three scenarios have Meridian native health `Status.PASS`, but their independent convergence gates still fail. No channel-ranking stability conclusion is emitted.

The automatic saved-evidence review [#47434253362](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47434253362) completed and uploaded review artifact [#15895710535](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47434253362/artifacts/15895710535). It generated a self-contained stakeholder HTML report and a complete review bundle. Its machine-readable disposition is **BLOCKED**: sensitivity is WARNING (7 complete, 0/7 eligible), falsification is WARNING, predictive/geographic and allocation reviews carry warnings, calibration is NOT_ASSESSED, and governance is BLOCKED / NOT_READY.

The current falsification result is `potential_falsification_warning`: the future-media lead joint test has p=0.00187, while the circular-shift placebo empirical p=0.6088. The lead result is a warning signal, not proof of reverse causality or automatic proof the model is invalid. Panel/source metadata match the pinned panel, but direct canonical-hash parity with the archived primary fit remains unavailable because the original primary manifest has no canonical panel SHA-256.

Core CI run [#47414190187](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190187) passed on Python 3.11 and 3.12: 203 passed, one optional Meridian-dependent test skipped on each version, and Ruff passed. Packaging run [#47413450501](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47413450501) passed wheel/sdist builds, metadata validation, clean installs and CLI smoke checks on both versions.

**Conclusion:** software construction, automated CI/package verification, seven-scenario execution and stakeholder report generation are complete. Statistical model acceptance, allocation robustness, full standard-profile AKS validation, end-to-end fresh-clone reproduction and v1.0.0 release acceptance remain outstanding. The project must retain `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`; its data are simulated and no genuine experiment/lift-test calibration evidence is present.
## 2. Audited revision and engineering verification

Audited main: `121d6fd8eda9d5367bda6722ac9982c825787bf2`. The only code/workflow change in this commit relative to the preceding integration is the one-time recovery trigger in the sensitivity workflow; it does not alter model code, priors, sample counts, holdout, diagnostics or eligibility thresholds.

| Check | Run | Verified result |
|---|---|---|
| Core CI | [#47414190187](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190187) | Python 3.11 and 3.12: 203 passed, 1 optional Meridian-dependent skip each; Ruff, pinned-panel validation, OLS benchmark, identifiability and CLI smoke checks passed |
| Release packaging | [#47413450501](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47413450501) | Wheel and source distribution built, metadata checked, clean installs, `pip check` and CLI/package smoke checks passed on Python 3.11 and 3.12 |
| Seven-scenario sensitivity/falsification | [#47414190377](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377) | All 7 model scenarios and aggregate job completed; 7 COMPLETE, 0 PARTIAL, 0 FAILED; 0/7 decision-evidence eligible; falsification output generated |
| Integrated post-fit review | [#47434253362](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47434253362) | Review job and HTML generation passed; integrated pipeline disposition BLOCKED; artifact #15895710535 |

The standard CI job intentionally installs the core development extra, not the optional Meridian extra. The single skipped test imports a Meridian integration dependency unavailable in that environment. Passing core CI does not establish MCMC convergence or decision-evidence eligibility.

### Recent relevant integrations

- PR #42 added cgroup v1/v2 and host-memory telemetry fallback.
- PR #43 changed R-hat and bulk-ESS evaluation to process posterior variables one at a time.
- PRs #46 and #47 aligned the primary and sensitivity workflows on the recovered shared concurrency group and prevented workflow-only edits from launching an unnecessary primary smoke fit.
- PR #48 added persistent per-scenario process memory telemetry (`VmRSS`, `VmHWM`, `VmSize`, `VmData`).
- PR #49 corrected governance handling of undefined R-hat values for zero-variance parameters.
- PR #50 fixed scalar ArviZ R-hat serialization.
- The recovery-triggered run #47414190377 cleared the stalled execution lane and completed all seven scenarios, exposing genuine convergence failures rather than the previous scalar-export error.

The primary model-fit and sensitivity workflows share `account3-standard-evidence-refs/heads/main-v3`. The primary workflow uses `cancel-in-progress: false`; the sensitivity workflow has a narrow one-time recovery condition for a main push carrying `[reclaim-obsolete-rhat-run]`. Ordinary pushes and manual dispatches remain serialized without cancelling an active run. Sampling and convergence thresholds remain unchanged.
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

## 6. Corrected seven-scenario matrix — execution complete, statistical eligibility failed

PR #50, [Fix scalar R-hat export in sensitivity scenarios](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/50), merged the scalar-safe ArviZ diagnostic exporter. The exporter now reads diagnostic arrays and coordinate labels without converting scalar-only xarray datasets to a DataFrame. Undefined R-hat values remain explicitly null/unassessed; assessed/unassessed counts and sampler-native divergence totals are recorded. Eligibility still requires max R-hat ≤ 1.01, zero parameters above threshold, zero divergences and the existing health/ESS gates. No threshold was relaxed.

The authoritative recovery-triggered matrix is [workflow run #47414190377](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377), on main commit `121d6fd8eda9d5367bda6722ac9982c825787bf2`. The workflow and aggregate job completed successfully; all seven standard-profile model jobs produced terminal scenario manifests and result artifacts. The consolidated artifact is [#15894617255](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377/artifacts/15894617255).

### Scenario-level results

All scenarios use four chains, 1,000 adaptation steps, 500 burn-in draws, 1,000 retained draws per chain, 500 prior draws, seed 2026 and the same final 13-week holdout. All seven share the canonical panel fingerprint `88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7` and analysis code commit `121d6fd8eda9d5367bda6722ac9982c825787bf2`.

| Scenario | Execution | Native health | Max R-hat | Parameters >1.01 | Divergences | Minimum bulk ESS | Eligible |
|---|---|---|---:|---:|---:|---:|---|
| Reference geometric lag 8 / Hill / default prior | COMPLETE | FAIL | 1.0901 | 330 | 97 | 31.45 | No |
| Binomial lag 8 / Hill / default prior | COMPLETE | FAIL | 1.0973 | 332 | 95 | 30.54 | No |
| Geometric lag 4 / Hill / default prior | COMPLETE | FAIL | 1.1212 | 668 | 630 | 23.67 | No |
| Geometric lag 12 / Hill / default prior | COMPLETE | FAIL | 1.0788 | 336 | 154 | 34.58 | No |
| Geometric lag 8 / no saturation / default prior | COMPLETE | PASS | 1.0329 | 326 | 22 | 75.47 | No |
| Geometric lag 8 / Hill / lower-centre prior | COMPLETE | PASS | 1.0709 | 338 | 79 | 39.26 | No |
| Geometric lag 8 / Hill / wider prior | COMPLETE | PASS | 1.0935 | 363 | 117 | 31.34 | No |

The scenario register records **7 COMPLETE, 0 PARTIAL, 0 FAILED, 0 NOT_RUN**, and the aggregator reports `COMPLETE`. However, **0/7 scenarios are decision-evidence eligible** because every scenario fails the R-hat convergence threshold and has non-zero divergences. The three native Meridian `Status.PASS` results do not override independent convergence failures. Minimum bulk ESS values are reported and assessed, but do not rescue scenarios that fail R-hat/divergence gates.

The empty `sensitivity_ranking_stability.csv` is an intentional withholding of a ranking-stability conclusion because no scenario is eligible; it is not evidence that rankings are stable or that the execution matrix is incomplete. The other scenario-specific ROI/mROI, predictive and allocation outputs are available as conditional model outputs, but must not be treated as decision-grade while convergence eligibility is false.

### Memory and execution observations

All seven jobs reached terminal records with process exit code 0; the run produced no scenario failure-register entries. Execution completion demonstrates that the runner/serializer path worked for this matrix. It does not establish posterior adequacy or make channel allocation outputs safe to use.

### Acceptance consequence

The sensitivity framework and actual seven-fit execution are now complete. The analytical objective—demonstrating robustness across eligible specifications—is **not met**. Do not select the scenario with the best diagnostic values, relax the 1.01 R-hat threshold, ignore divergent transitions or report channel-ranking stability. A pre-registered model-remediation hypothesis and independent statistical review are required before any sensitivity-based allocation conclusion can be accepted.
## 7. Falsification and lineage

The current falsification output is from the completed matrix run #47414190377, artifact #15894617255. Its overall status is `potential_falsification_warning`.

- Future-media lead joint Wald test: chi-square 35.83, 15 degrees of freedom, p=0.00187.
- Within-geography circular-shift placebo: 500 requested replications, empirical upper-tail p=0.6088; status `no_detectable_placebo_relationship`.
- The combined warning is driven by the significant future-media lead relationship. It is compatible with reverse media targeting, anticipatory demand or omitted temporal confounding; it is not, by itself, proof of reverse causality or a definitive invalidation of the model.
- Panel provenance matches the pinned Google Meridian source commit/blob, 6,240 rows, 40 geographies, 156 weeks, dates, holdout and seed. The sensitivity/falsification canonical panel SHA-256 is `88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7`.
- Direct canonical-hash parity with the archived primary fit remains unavailable because its historical manifest has no canonical panel SHA-256. The comparison status is `warning_primary_hash_unavailable`, despite matching source and panel metadata.

A non-significant circular-shift placebo does not prove exchangeability or causal validity. Retain both the warning and the lineage limitation in every report.
## 8. Stakeholder presentation and integrated post-fit review

The reporting implementation is present and the latest integrated saved-evidence review is [workflow run #47434253362](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47434253362). It completed successfully and uploaded [artifact #15895710535](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47434253362/artifacts/15895710535), containing `review_pipeline.json`, governance outputs, staged evidence and a self-contained `stakeholder_report.html`.

The review's `overall_status` is **BLOCKED**, not PASS. Its stages are:
- Model-run integrity: PASS.
- Panel provenance: WARNING because the archived primary model hash is unavailable for direct canonical-fingerprint equality.
- Sensitivity: WARNING — seven complete, zero partial/failed, but 0/7 decision-evidence eligible.
- Falsification: WARNING — future-media lead p=0.00187; placebo p=0.6088.
- Geographic validation: WARNING — held-out national R-squared -2.6615.
- Independent primary diagnostics: WARNING / blocked for campaign use — temporal national holdout R-squared -4.8752.
- Identifiability: WARNING, review required.
- Calibration: NOT_ASSESSED — `NO_EXPERIMENTS_AVAILABLE`.
- Allocation audit: WARNING, `review_required`, ten warnings and zero mechanical failures.
- Governance: BLOCKED, technical readiness `NOT_READY`.
- Stakeholder HTML generation: PASS.

The HTML generation step passing means a report was produced, not that the model or budget allocation passed. Inspect the artifact's stage table, convergence values, provenance caveat and findings together; do not describe the integrated review as approved or release-ready.
## 9. Governance, experimental calibration and intended use

The underlying dataset is public simulated data. No genuine geo-lift, conversion-lift or randomized incrementality results are supplied; experiment calibration remains `NO_EXPERIMENTS_AVAILABLE`. Synthetic fixtures validate implementation only and are not experimental evidence.

Predictive accuracy, model-estimated incremental contribution and causal effects are distinct. Observational MMM relies on assumptions about confounding, media allocation endogeneity, timing, interference, functional form and independent media variation that cannot be proven from this simulated panel. Broad posterior intervals, weak channel support, temporal/geographic generalization warnings, convergence concerns and incomplete specification sensitivity preclude decision-grade claims.

The project must retain:

`NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`

No champion specification, channel ranking, optimized budget mix or campaign recommendation is approved by the current evidence.

## 10. Acceptance checklist

| Requirement | Status | Evidence / outstanding condition |
|---|---|---|
| Audited main revision | PASS | `121d6fd8eda9d5367bda6722ac9982c825787bf2` |
| Python 3.11 core CI | PASS | Run #47414190187; 203 passed, 1 optional Meridian skip; Ruff passed |
| Python 3.12 core CI | PASS | Run #47414190187; 203 passed, 1 optional Meridian skip; Ruff passed |
| Wheel and source distribution build | PASS | Run #47413450501 on both Python versions |
| Clean distribution installs and CLI smoke checks | PASS | Run #47413450501 on both Python versions |
| Scalar-safe R-hat implementation merged | PASS | PR #50 |
| Corrected seven-scenario execution | COMPLETE | Run #47414190377; 7 COMPLETE, 0 PARTIAL, 0 FAILED, 0 NOT_RUN |
| Seven scenario manifests and result artifacts | COMPLETE | All seven share code commit, panel fingerprint, seed and standard sampling profile |
| Matrix-wide convergence / health eligibility | FAIL | 0/7 eligible; all seven exceed R-hat 1.01 and have non-zero divergences |
| Sensitivity ranking stability | WITHHELD | No eligible scenario set; empty ranking-stability output is intentional |
| Current falsification evidence | WARNING | Future-media lead p=0.00187; circular-shift placebo p=0.6088 |
| Primary historical hash parity | WARNING | Original primary manifest has no canonical panel SHA-256 |
| Current integrated post-fit review | COMPLETE / BLOCKED | Run #47434253362; overall status BLOCKED |
| Current authoritative stakeholder HTML | GENERATED | Artifact #15895710535; report generation passed, governance remains NOT_READY |
| Primary model statistical acceptance | FAIL / BLOCKED | Max R-hat 1.05; 288/749 above 1.01; 62 divergences; national temporal holdout R-squared -4.8752 |
| Geographic generalization | WARNING | Held-out national R-squared -2.6615; all eight held-out geographies negative |
| Full standard AKS candidate validation | NOT_ASSESSED | Only smoke profile exists (2 chains, 200 draws/chain); full standard candidate still required |
| Experimental calibration | NOT_ASSESSED | `NO_EXPERIMENTS_AVAILABLE`; no genuine lift-test supplied |
| Fresh-clone full reproducibility runbook | NOT_ASSESSED | Package wheel/sdist installation is verified, but complete end-to-end reproduction from fresh clone is not |
| Technical release readiness | BLOCKED | Primary model, matrix convergence and governance gates do not pass |
| Real campaign-use approval | BLOCKED / PROHIBITED | Retain `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS` |
## 11. Required next actions

1. Investigate the convergence failures across all seven standard scenarios. Use a documented, pre-registered modelling hypothesis; do not relax R-hat/divergence thresholds, tune against the final holdout or select the sole least-bad scenario as a champion.
2. Validate the training-only AKS alternative with a full four-chain standard profile and unchanged 13-week holdout. Compare diagnostics, predictive results and channel posterior shifts side by side with the historical reference; reject it if the existing gates still fail.
3. Preserve and independently review the current falsification warning. Document plausible reverse-targeting, anticipation and omitted-confounding explanations; do not reinterpret the placebo's non-significant result as causal proof.
4. Improve or extend the geographic evaluation and investigate the weak held-out performance. The existing single 32/8 geographic holdout is a warning, not proof of transportability.
5. Obtain genuine, documented geo-lift, conversion-lift or randomized incrementality evidence before claiming experiment calibration or using the simulated model to support real advertiser decisions.
6. Complete the full fresh-clone reproducibility exercise and verify that the stakeholder report, manifests and governance outputs remain aligned after any accepted model remediation.
7. Re-run the seven-scenario matrix and exact-run post-fit review only after a justified model change. Reconsider technical release readiness only if the primary and matrix-level statistical/gov gates pass.

**Final technical readiness: BLOCKED — not release-complete.**  
**Decision-use status: NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS.**

## Causal falsification independent review — 5 December 2026

**Review:** [CAUSAL_FALSIFICATION_REVIEW.md](CAUSAL_FALSIFICATION_REVIEW.md)  
**Machine evidence:** [falsification_review.json](falsification_review.json)  
**Supplemental CSVs:** `falsification_lead_exploration.csv`, `falsification_panel_descriptives.csv`, `cluster_reference_sensitivity.csv`

The immutable original lead omnibus remains Wald chi-square 35.8312869 (15 df), p=0.00186959; no channel passes BH correction. The original circular-shift placebo remains p=0.6087824 (500 replications, seed 2026). A finite-cluster F-reference approximation leaves the omnibus below 0.05 (p=0.01476) but is sensitivity-only, not a wild-cluster bootstrap. Supplemental descriptions improve the assessment but do not identify reverse targeting, anticipation or omitted confounding.

**Verdict: WARNING RETAINED — EXPLANATION IMPROVED.** This does not change the blocked integrated disposition, `NO_EXPERIMENTS_AVAILABLE`, or `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`.
