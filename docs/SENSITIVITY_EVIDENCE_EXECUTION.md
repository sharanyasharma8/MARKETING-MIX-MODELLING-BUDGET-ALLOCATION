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
CPU thread pools are bounded to reduce oversubscription. Prior and reconstruction
batches are smaller and sampler `parallel_iterations=1`; a lightweight monitor logs
cgroup memory and top-process RSS every 30 seconds during each fit. These controls do
not lower the sampling profile or change the R-hat/divergence thresholds. Each leg
has a 360-minute job timeout.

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
concurrency group `account3-standard-evidence-refs/heads/main-v3` with
`cancel-in-progress: false`. This serializes the primary model fit and the seven-scenario
sensitivity matrix so they cannot compete for the same hosted compute lane. Both
workflows validate that manual dispatch targets `main`; the sensitivity workflow
also restricts automatic push execution to its declared implementation paths.

Do not dispatch another fit or matrix while a run holds this group. GitHub retains only
one pending run per concurrency group, so inspect the Actions queue before retrying.
The `main-v3` suffix is the currently configured lock; older `main` and `main-v2`
groups are historical and should not be described as the active setting.


## Memory profile update

The run manifest records a separate `sampling_execution` object. The aggregator
checks it against the exact expected execution profile:
`posterior_chain_batches=[1,1,1,1]`, `prior_sampling_batch_size=10`,
`posterior_reconstruction_batch_size=5`, and
`posterior_parallel_iterations=1`. The standard profile
(`chains=4`, `adapt=1000`, `burnin=500`, `draws=1000`,
`prior_draws=500`) remains unchanged and is checked separately. The workflow logs
cgroup memory and top-process RSS during sampling to help diagnose memory pressure
versus external runner shutdown.

## Latest observed execution — 4 December 2026

The latest seven-scenario standard attempt is [workflow run #47385751179](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47385751179), on analysis commit `6a1c4ccf5162934c73fe5111ac791f6d0cec08d6`. Its consolidated evidence artifact is [15879817211](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47385751179/artifacts/15879817211), SHA-256 `cb10d642a45515343c9e973767f69a8d10431412d4f7631ec54c74a978481956`.

The machine-readable run manifest records **0 COMPLETE, 7 PARTIAL, 0 FAILED, 0 NOT_RUN and 0/7 decision-evidence-eligible scenarios**. All seven scenarios reached the R-hat diagnostic/export stage and recorded the same exception: `ValueError: no valid index for a 0-dimensional object`. The exception arises when an ArviZ diagnostic dataset containing a scalar (zero-dimensional) parameter is converted to a pandas DataFrame. Bulk ESS values were recorded, and Meridian health was PASS for three scenarios and FAIL for four; however, maximum/median R-hat, parameter counts and divergence totals are null for all seven. Therefore none of the seven outputs is a complete sensitivity result. Do not interpret these outcomes as seven statistical convergence failures, and do not treat any native health PASS as a substitute for missing R-hat diagnostics.

The Action jobs ended with process exit code 1 because the R-hat diagnostic error is raised into the scenario runner. The scenario-level register classifies them as PARTIAL, not FAILED. The aggregation job also returned failure and preserved the partial artifact; its empty ranking-stability output is an intentional withheld result, not evidence of stable or unstable rankings. A scalar-output handling correction and regression test are proposed separately; a new standard-profile run is still required before this workstream can be accepted.

The falsification job in the same workflow completed independently. It retained `potential_falsification_warning` (future-media lead joint Wald p=0.00187); the circular-shift placebo empirical p-value was 0.6088. The comparison to the archived primary fit remains `warning_primary_hash_unavailable` because the older primary manifest has no canonical panel SHA-256. Cross-workstream integration remains blocked while the seven-scenario matrix is incomplete.
