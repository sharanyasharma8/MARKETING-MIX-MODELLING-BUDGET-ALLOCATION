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
  [Meridian 2.2.2 sampler API](https://github.com/google/meridian/blob/v2.2.2/meridian/model/model.py)
  and [memory troubleshooting guidance](https://developers.google.com/meridian/docs/post-modeling/model-debugging#gpu-oom-error).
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
[#47153434057](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057)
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

To resume a workflow without repeating successful MCMC fits, use GitHub Actions
**Re-run failed jobs** for the existing workflow run. Successful scenario jobs and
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

The Meridian model-fit and sensitivity evidence workflows share the active
concurrency group `account3-standard-evidence-refs/heads/main-v3`. The primary model-fit
workflow uses `cancel-in-progress: false`. The sensitivity workflow has a narrowly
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

## Historical pre-fix execution — 4 December 2026

The last completed pre-fix matrix was [workflow run #47385751179](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47385751179), on analysis commit `6a1c4ccf5162934c73fe5111ac791f6d0cec08d6`. Its consolidated artifact is [15879817211](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47385751179/artifacts/15879817211), SHA-256 `cb10d642a45515343c9e973767f69a8d10431412d4f7631ec54c74a978481956`.

The manifest recorded **0 COMPLETE, 7 PARTIAL, 0 FAILED, 0 NOT_RUN and 0/7 decision-evidence-eligible scenarios**. All seven scenario runners encountered `ValueError: no valid index for a 0-dimensional object` while exporting scalar ArviZ R-hat values. Bulk ESS and native health outputs were recorded, but maximum/median R-hat, R-hat threshold counts and divergence totals were null. Three native Meridian health summaries were PASS and four were FAIL; none was eligible because the R-hat evidence was missing.

This was a diagnostic serialization defect, not evidence that seven models statistically failed convergence. The Actions jobs exited non-zero, while the scenario register correctly classified the incomplete records as PARTIAL. The aggregate report withheld channel ranking stability; the empty stability output is not evidence of stable or unstable channel ranks. Archived scenario bundles do not contain posterior draws, so missing diagnostics cannot be reconstructed after the fact. The pre-fix matrix is superseded and must not be presented as a current sensitivity assessment.

## Scalar-safe R-hat correction merged

PR #50, [Fix scalar R-hat export in sensitivity scenarios](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/50), was merged as commit `a089eb996bff122c7e25a1d90a65fc8ae8d31004`. The implementation evaluates R-hat on each posterior variable and reads the resulting array values and dimension coordinates directly rather than converting scalar xarray datasets to a DataFrame. It preserves undefined R-hat values explicitly (`r_hat: null`, `rhat_status: undefined`), counts assessed/unassessed values, and extracts the native divergence count. Eligibility still requires all R-hat values assessed, maximum R-hat at or below 1.01, zero values above threshold, and exactly zero divergences. The correction does not relax model, sampling or decision-evidence gates.

## Corrected replacement run — 5 December 2026

The corrected standard-profile replacement is [workflow run #47408638621](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47408638621), launched from main commit `a089eb996bff122c7e25a1d90a65fc8ae8d31004`.

At the latest inspection:
- The authoritative-main guard passed and the pinned-panel falsification job completed successfully.
- `reference_geometric_lag8_hill_default_prior` completed its standard-profile fit and uploaded a result artifact. Its execution status is COMPLETE, but its health/convergence gates failed and it is not decision-evidence eligible.
- `binomial_lag8_hill_default_prior` is running; the other five standard-profile scenario jobs are queued.
- The seven-scenario aggregate is not terminal. Cross-scenario stability and matrix-wide eligibility remain NOT_ASSESSED.

### First corrected scenario result

The first result artifact, [15880504526](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47408638621/artifacts/15880504526), contains a complete standard-profile fit and terminal scenario manifest for `reference_geometric_lag8_hill_default_prior`. The execution record has exit code 0, 4 chains × 1,000 retained draws, 1,000 adaptation, 500 burn-in, 500 prior draws, seed 2026, and the 13-week holdout. The panel fingerprint is `88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7`, with no provenance mismatches.

The fit is **not decision-evidence eligible**:
- Meridian native model health: `Status.FAIL`; convergence check FAIL; goodness-of-fit REVIEW.
- Max rank-normalized R-hat: **1.09012**; median 1.00546; **330** parameters above 1.01.
- **749** R-hat values assessed; **7** undefined for zero-variance parameters.
- **97** divergent transitions across 4,000 retained draws.
- Bulk ESS assessed for 756 parameters; minimum **31.45**, median **884.34**.

The scalar-safe output path now records the diagnostic values and undefined status instead of aborting the scenario. These are genuine convergence/health warnings from the fit, not an export-format failure. Because the thresholds fail, do not interpret this scenario's ROI, mROI, budget allocations or channel ranking as decision-grade.

The saved `memory_telemetry.log` recorded process `VmHWM` peak **3,509,740 kB (3.35 GiB)** and `VmRSS` peak 3,442,628 kB (3.28 GiB). Host `MemAvailable` remained at least 11.37 GiB during sampling. Cgroup usage/limit was not exposed by the runner. This is useful process-level evidence for the next memory review; it does not prove all runner resource constraints are known.

The standard sampling contract remains four chains, 1,000 adaptation, 500 burn-in, 1,000 retained draws per chain, 500 prior draws, seed 2026 and the final 13-week holdout. The current main workflow records posterior chain batches `[1,1,1,1]`, prior batch size 10, posterior reconstruction batch size 5 and `parallel_iterations=1`. PR #51 proposed lower prior/reconstruction batch sizes but was closed as superseded while the corrected matrix was active. No batch-size change was merged; the current run retains prior batch size 10 and posterior reconstruction batch size 5. Its per-process VmRSS/VmHWM telemetry will inform whether a separate tuning change is justified after the run reaches a terminal state.

Main-branch engineering checks on the current post-merge documentation revision `aabb1cf28c234d85c8a2b8386630eaa894f43822` passed:
- [CI run #47410885317](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47410885317): Python 3.11 and 3.12 each reported 203 passed, 1 optional Meridian-dependent test skipped; Ruff passed.
- [Packaging run #47410885501](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47410885501): wheel and source distribution built, metadata validated, and both distributions installed and smoke-tested in clean environments on Python 3.11 and 3.12.

These engineering checks do not establish that the new MCMC run converged. Refresh this section only from terminal job states, scenario manifests, final diagnostics, and the aggregate artifact. A workflow success alone is not analytical acceptance.

The pre-fix run's falsification task reported `potential_falsification_warning` (future-media lead joint Wald p=0.00187; circular-shift placebo empirical p=0.6088). The corrected run #47408638621 has a separate falsification job that passed its execution step; consult that run's own artifact for the current numerical results. Do not copy numerical results from the pre-fix attempt as if they were the new run's output.

Cross-workstream integration remains blocked until all seven current scenario outcomes are terminal, their panel/code lineage is verified, and the exact-run integrated review is generated.
