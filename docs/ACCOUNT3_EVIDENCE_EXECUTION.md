# Account 3 evidence execution workflow

The workflow `.github/workflows/account3-evidence.yml` executes the sensitivity
and falsification APIs on the pinned Google Meridian panel. It starts on pushes to
`account-3/falsification-checks` when Account 3 implementation, runner, documentation
or workflow files change.

## Runs

- Seven serialized matrix jobs call the existing
  `run_sensitivity_analysis()` API with one scenario each, all using Google Meridian
  2.2.2 and the standard profile: four chains, 1,000 adaptation steps, 500 burn-in
  draws and 1,000 retained draws per chain, plus 500 prior draws. Every scenario
  uses seed 2026 and the final 13-week holdout.
- One parallel job calls `run_falsification_checks()` on the same pinned source
  panel with 1-, 4- and 8-week future-media leads, 500 circular shifts, seed 2026,
  an eight-week carryover horizon and alpha 0.05.
- The matrix uses max-parallel 1 to limit concurrent JAX/TensorFlow memory pressure. A post-step writes an explicit failure record when the model process terminates before its scenario manifest is produced. Every scenario uploads its run manifest and scenario-level outputs even on failure.
  The aggregation job preserves complete, partial and failed classifications, then
  combines the sensitivity outputs and compares the canonical fingerprint, source
  identity, dates, holdout and seed across workstreams.
- The final workflow artifact is named
  `account3-robustness-falsification-evidence`. It contains the combined sensitivity
  report and manifest, per-scenario results, all falsification JSON/CSV/report files,
  and `account3_evidence_report.md`.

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
