# sensitivity workstream evidence execution workflow

The workflow `.github/workflows/sensitivity-evidence.yml` executes the sensitivity
and falsification APIs on the pinned Google Meridian panel. Automatic pushes are
restricted to `main` and to changes in the sensitivity/falsification implementation
or scenario runner. Workflow-file-only edits do not launch another expensive matrix.
Manual dispatch is permitted only from `main`; a validation job rejects other refs.

## Runs

- Seven serialized matrix jobs call the existing
  `run_sensitivity_analysis()` API with one scenario each, all using Google Meridian
  2.2.2 and the standard profile: four total chains, 1,000 adaptation steps per
  chain, 500 burn-in draws per chain and 1,000 retained draws per chain, plus 500
  prior draws. Every scenario uses seed 2026 and the final 13-week holdout.
- Meridian's documented sequential-chain mode runs those four chains as
  `n_chains=[1, 1, 1, 1]`. Its RNG handler advances between batches, so each chain
  uses a distinct sampler seed. Prior transformations are processed in batches
  of 10, posterior deterministic reconstruction in batches of 5, with sampler
  `parallel_iterations=1`. These execution controls lower peak working memory; they
  do not lower the number of chains or prior, adaptation, burn-in or retained draws.
  The R-hat threshold (1.01) and zero-divergence requirement remain unchanged. A
  scenario also needs an assessed finite positive bulk ESS to be decision-evidence
  eligible; no numerical ESS cutoff is invented. The smaller per-batch chain groups can
  require more adaptation for convergence, so every scenario must still pass the
  same recorded R-hat, divergence, bulk-ESS and health gates. See the
  Meridian 2.2.2 sampler API (Link: https://github.com/google/meridian/blob/v2.2.2/meridian/model/model.py)
  and memory troubleshooting guidance (Link: https://developers.google.com/meridian/docs/post-modeling/model-debugging#gpu-oom-error).
- One parallel job calls `run_falsification_checks()` on the same pinned source
  panel with 1-, 4- and 8-week future-media leads, 500 circular shifts, seed 2026,
  an eight-week carryover horizon and alpha 0.05.
- The matrix uses max-parallel 1 to limit concurrent JAX/TensorFlow memory pressure. A post-step preserves a `PARTIAL` execution/interruption record when the model process ends before its scenario manifest is produced. Each scenario uploads its started record and whatever result or failure files were produced; a missing run manifest is not fabricated.
  The aggregation job preserves complete, partial and failed classifications, then
  combines the sensitivity outputs and compares the canonical fingerprint, source
  identity, dates, holdout and seed across workstreams.
- The final workflow artifact is named
  `sensitivity-falsification-evidence-attempt-<attempt>`. It contains the combined sensitivity
  report and manifest, per-scenario results, all falsification JSON/CSV/report files,
  and `sensitivity_evidence_report.md`.

The seven MCMC jobs are independently scheduled, so one failed model does not erase
the other scenario outputs. An absent artifact or failed scenario is explicitly
classified as failed; it is not silently excluded from the seven-scenario manifest.
The aggregation step returns non-zero when lineage is blocked or a scenario failed,
but always uploads any partial evidence generated.

## Lineage

The same `mmm_panel_fingerprint_v1`-style convention is implemented by
`canonical_panel_provenance()` in `mmm_decision_lab.provenance` and used by both
analyses. It fingerprints exactly `config.REQUIRED_COLUMNS` in declaration order,
sorts rows lexicographically by geography and ascending date, formats dates as
`YYYY-MM-DD`, normalizes numeric fields to float64 rendered with `.17g`, and hashes
a compact UTF-8 JSON header plus compact JSON arrays per row, each LF terminated.
The manifest includes the pinned source commit and raw source Git blob SHA-1, the
canonical SHA-256, row count, geography IDs/count, week count, full date range,
holdout boundary, seed, placebo replication count and carryover weeks.

The archived primary standard run #47153434057 has no canonical panel SHA-256 in
its manifest. Therefore a match on the archived source/panel/date/holdout/seed
metadata is reported as `warning_primary_hash_unavailable`; known metadata
mismatches are blocked. The sensitivity and falsification results must have identical
candidate panel fingerprints and matching execution controls before they are
integrated.


## Primary run used for comparison

The consolidated comparison uses the inspected primary standard artifact
#47153434057 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057)
(runtime commit `d0ceb44aeeaad9e49af60d52ee183b9c61a8c5fc`). It used Meridian 2.2.2,
four chains, 1,000 adaptation, 500 burn-in, 1,000 retained draws per chain, 500 prior
draws, seed 2026 and the final 13-week temporal holdout. The primary artifact has no
canonical panel SHA-256, so hash parity is marked as unavailable while all recorded
source/panel/date/holdout/sampling metadata are checked. The primary diagnostics were
max R-hat 1.05, 288/749 defined parameters above 1.01 and 62 divergences; its national
holdout R-squared was -4.875208 despite positive geo-level holdout R-squared 0.690781.


## Execution failure investigation and recovery

The 2026-12-03 workflow run #47166989024 completed the pinned-panel falsification
job but did not complete the seven-scenario standard MCMC matrix. The job logs show
process exit 137 with a shell-level `Killed` message for the binomial and
no-saturation scenarios, and exit 143 after a runner shutdown signal for the lag-4
scenario. Other scenario attempts were also cancelled during runner shutdown.
These records establish process termination, but do not prove that every shutdown
was caused by an out-of-memory condition or identify a single infrastructure root
cause. They are execution outcomes, not convergence findings.

The aggregation traceback was separately traced to
`_write_analysis_report()`: the aggregator passed a null
`primary_model_comparison` when no sensitivity run manifest had been uploaded.
The aggregator now supplies an explicit not-available comparison and treats absent,
malformed and partial manifests as data states rather than exceptions.

## Resource controls, scenario identity and recovery

Each matrix leg remains an isolated one-scenario job, serialized with
`max-parallel: 1`. The requested four chains, 1,000 adaptation, 500 burn-in,
1,000 retained draws per chain, 500 prior draws and seed 2026 are unchanged.
CPU thread pools are bounded to reduce oversubscription. The current main
workflow records prior sampling batch size 10, posterior reconstruction batch size 5
and sampler `parallel_iterations=1`; posterior chains are processed sequentially in
batches `[1,1,1,1]`. The monitor writes cgroup v1/v2 usage and limits when available,
host memory and swap, and fit-process `VmRSS`, `VmHWM`, `VmSize` and `VmData`
every 30 seconds. These controls do not lower the requested sampling profile or
change the R-hat/divergence thresholds. Each scenario leg has a 360-minute job timeout.

Before MCMC, the scenario runner writes a started record containing scenario ID,
workflow run ID and attempt, commit, profile, seed, holdout and canonical panel
fingerprint. That marker is uploaded as a separate immutable artifact. A caught
Python exception writes a structured FAILED record. When the process exits non-zero
without a final manifest or Python failure record, the workflow recovery step captures
the exact process exit code and writes a ProcessExit failure record if the runner
remains available. A cancelled or unknown outcome remains PARTIAL. If the runner
service shuts down before recovery executes, only the earlier started record may be
available; aggregation then keeps the scenario PARTIAL and states that the terminal
cause was not captured. No estimate or convergence result is inferred.

To continue a workflow without repeating successful MCMC fits, use GitHub Actions
Re-run failed jobs for the existing workflow run. Successful scenario jobs and
their immutable artifacts are retained; only failed or cancelled jobs and the
dependent aggregation job are retried. Artifact names include the workflow attempt,
so a later attempt does not overwrite the started/result evidence from an earlier
attempt. The aggregator selects the latest attempt for each scenario and verifies
that the analysis commit, pinned source/blob, canonical panel fingerprint, standard
profile, seed and holdout agree before combining outputs.

Every selected scenario is classified as `COMPLETE`, `PARTIAL`, `FAILED` or
`NOT_RUN`. A complete result requires a valid scenario manifest, run manifest,
execution identity, model-health and convergence fields (R-hat, bulk ESS and
divergences), and schema-valid ROI/mROI, predictive and allocation outputs.
Combined CSVs contain only schema- and provenance-verified complete scenarios.
Channel stability is emitted only when all seven are complete, provenance-compatible
and decision-evidence eligible; otherwise the stability file is empty and the report
states why.

## Falsification output preservation

The original falsification JSON, CSVs and Markdown report are copied unchanged.
Lineage assessment is written separately to
`falsification_lineage_assessment.json`, preserving the observed
`potential_falsification_warning`, its p-values and the declared alpha. A
significant future-media lead relationship can reflect reverse targeting,
anticipatory demand or omitted temporal confounding; it does not independently
prove or disprove causal validity.


## Workflow-level concurrency

The Meridian model-fit and sensitivity evidence workflows share one
concurrency group. The primary model-fit workflow uses
`cancel-in-progress: false`. The sensitivity workflow has a narrowly
scoped one-time recovery exception: it can cancel an in-flight run only for a push to
`main` whose commit message contains `[reclaim-obsolete-rhat-run]`. This exception was
used to replace the pre-fix sensitivity matrix after the scalar-safe R-hat correction
was merged. Ordinary pushes and manual dispatches remain serialized and non-cancelling.
Both workflows validate manual dispatch against `main`; sensitivity push triggers are
restricted to the declared implementation paths.

Do not use the recovery marker for ordinary updates or dispatch another fit/matrix while
the corrected run holds this group. GitHub retains only one pending run per concurrency
group, so inspect the Actions queue before retrying. The `main-v3` suffix is the active
lock; older `main` and `main-v2` groups are historical.


## Memory profile update

The run manifest records a separate `sampling_execution` object. The aggregator
checks it against the exact expected execution profile:
`posterior_chain_batches=[1,1,1,1]`, `prior_sampling_batch_size=10`,
`posterior_reconstruction_batch_size=5`, and
`posterior_parallel_iterations=1`. The standard profile
(`chains=4`, `adapt=1000`, `burnin=500`, `draws=1000`,
`prior_draws=500`) remains unchanged and is checked separately. The workflow logs
cgroup v1/v2 usage and limits when available, host memory and swap, and the fit
process's `VmRSS`, `VmHWM`, `VmSize` and `VmData` every 30 seconds. Unavailable
cgroup values are reported as unavailable, not interpreted as zero or as proof of OOM.

## Historical pre-fix execution: 4 December 2026

The last completed pre-fix matrix was workflow run #47385751179 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47385751179), on analysis commit `6a1c4ccf5162934c73fe5111ac791f6d0cec08d6`. Its consolidated artifact is 15879817211 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47385751179/artifacts/15879817211), SHA-256 `cb10d642a45515343c9e973767f69a8d10431412d4f7631ec54c74a978481956`.

The manifest recorded 0 COMPLETE, 7 PARTIAL, 0 FAILED, 0 NOT_RUN and 0/7 decision-evidence-eligible scenarios. All seven scenario runners encountered `ValueError: no valid index for a 0-dimensional object` while exporting scalar ArviZ R-hat values. Bulk ESS and native health outputs were recorded, but maximum/median R-hat, R-hat threshold counts and divergence totals were null. Three native Meridian health summaries were PASS and four were FAIL; none was eligible because the R-hat evidence was missing.

This was a diagnostic serialization defect, not evidence that seven models statistically failed convergence. The Actions jobs exited non-zero, while the scenario register correctly classified the incomplete records as PARTIAL. The aggregate report withheld channel ranking stability; the empty stability output is not evidence of stable or unstable channel ranks. Archived scenario bundles do not contain posterior draws, so missing diagnostics cannot be reconstructed after the fact. The pre-fix matrix is superseded and must not be presented as a current sensitivity assessment.

## Scalar-safe R-hat correction merged

PR #50, Fix scalar R-hat export in sensitivity scenarios (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/50), was merged as commit `a089eb996bff122c7e25a1d90a65fc8ae8d31004`. The implementation evaluates R-hat on each posterior variable and reads the resulting array values and dimension coordinates directly rather than converting scalar xarray datasets to a DataFrame. It preserves undefined R-hat values explicitly (`r_hat: null`, `rhat_status: undefined`), counts assessed/unassessed values, and extracts the native divergence count. Eligibility still requires all R-hat values assessed, maximum R-hat at or below 1.01, zero values above threshold, and exactly zero divergences. The correction does not relax model, sampling or decision-evidence gates.

## Completed standard-profile matrix: 5 December 2026

The authoritative corrected seven-scenario execution is workflow run #47414190377 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377), consolidated artifact #15894617255 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377/artifacts/15894617255). The run completed all seven scenario jobs and the aggregate job. The final scenario register records:

| Status | Count |
|---|---:|
| COMPLETE | 7 |
| PARTIAL | 0 |
| FAILED | 0 |
| NOT_RUN | 0 |
| Decision-evidence eligible | 0 of 7 |

All scenarios completed technically at the unchanged standard profile (four chains, 1,000 adaptation, 500 burn-in, 1,000 retained draws/chain, 500 prior draws, seed 2026). They remain ineligible because each fails the strict convergence criteria and has non-zero divergent transitions. The matrix-wide status is execution-complete, but statistical eligibility is failed; this must not be described as an incomplete matrix or as evidence supporting model choice.

### Scenario diagnostic register

| Scenario | Execution | Meridian health | Maximum R-hat | Minimum bulk ESS | Divergences | Decision eligible |
|---|---|---|---:|---:|---:|---|
| Reference geometric lag 8 / Hill / default prior | COMPLETE | FAIL | 1.0901 | 31.45 | 97 | No |
| Binomial lag 8 / Hill / default prior | COMPLETE | FAIL | 1.0973 | 30.54 | 95 | No |
| Geometric lag 4 / Hill / default prior | COMPLETE | FAIL | 1.1212 | 23.67 | 630 | No |
| Geometric lag 12 / Hill / default prior | COMPLETE | FAIL | 1.0788 | 34.58 | 154 | No |
| Geometric lag 8 / no saturation / default prior | COMPLETE | PASS | 1.0329 | 75.47 | 22 | No |
| Geometric lag 8 / Hill / lower-centre prior | COMPLETE | PASS | 1.0709 | 39.26 | 79 | No |
| Geometric lag 8 / Hill / wider prior | COMPLETE | PASS | 1.0935 | 31.34 | 117 | No |

Three Meridian native `Status.PASS` health summaries do not satisfy the independent convergence gate: each of those scenarios still has R-hat above 1.01 and non-zero divergences. Maximum R-hat ranges from 1.0329 to 1.1212; minimum bulk ESS ranges from 23.67 to 75.47. No scenario qualifies for sensitivity-based decision evidence.

### Interpretation and decision

- Execution: complete for all seven predeclared scenarios.
- Statistical eligibility: zero of seven; all are excluded from decision-evidence comparisons.
- Channel ranking stability: withheld.
- Decision-level robustness: not established.
- Model selection: no scenario is selected or authorized as a champion.

Do not rank channels, choose a preferred prior/lag/saturation configuration or promote an allocation based on this matrix. The completed execution is useful evidence that the scenario workflow runs; its posterior estimates are not decision-grade under the unchanged criteria.

### Causal falsification evidence in the consolidated artifact

The same workflow's falsification bundle records:

- Future-media lead joint Wald test: `χ² = 35.8312869`, 15 df, `p = 0.00186959395`.
- No individual channel survives the Benjamini–Hochberg adjustment across five channel-level joint tests.
- Circular-shift placebo empirical upper-tail probability: `p = 0.6087824351` from 500 repetitions, seed 2026.

The lead warning is compatible with reverse targeting, demand anticipation or omitted temporal confounding; it is not proof of reverse causality. The non-significant placebo is not evidence proving causal validity or absence of confounding. The final 13-week holdout is excluded from both diagnostics. See docs/FALSIFICATION_TESTS.md (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/docs/FALSIFICATION_TESTS.md) and reports/CAUSAL_FALSIFICATION_REVIEW.md (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/reports/CAUSAL_FALSIFICATION_REVIEW.md).

### Provenance

The consolidated sensitivity and falsification manifests share canonical panel SHA-256 `88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7`, seed 2026, source commit `4229a279581b11ee09ad6f616324f90778480a25`, source Git blob SHA-1 `855e25fe5f76cc895d458f456f7a1d45ba5d87b8` and the 13-week holdout boundary. The manifests report matched sensitivity/falsification lineage. No new run was started for this documentation update.
