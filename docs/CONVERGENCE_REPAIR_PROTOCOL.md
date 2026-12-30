# Meridian convergence repair protocol

## Current release status

This document defines the next controlled repair experiment. It does not claim that the model has been repaired or that a new posterior has been fitted. The reference model, priors and fit configuration remain unchanged until a candidate passes the gates below.

The latest diagnostic review reports:

- The standard profile uses four chains and 1,000 retained draws per chain, with the documented adaptation, burn-in and prior-draw settings. The time-effect basis contains 62 training-selected knots.
- There are 662 scalar parameter rows: 656 stochastic and six deterministic-prior parameters. Of the stochastic parameters, 655 have assessed rank-normalized R-hat and one remains unassessed.
- 252 of the 655 assessed stochastic parameters exceed rank-normalized R-hat 1.01; the maximum is 1.0715.
- The posterior contains 94 divergent transitions among 4,000 retained draws (2.35%), distributed across all four chains.
- The strict convergence gate fails. Meridian's native model-health PASS is not a substitute for the independent diagnostics.
- The national 13-week temporal holdout has R-squared -0.0295 and wMAPE 3.59%. The geo-week holdout has R-squared 0.7392 and wMAPE 21.19%. These outcomes must remain separate.
- Seven sensitivity scenarios have completed execution, but zero of seven are eligible as decision evidence.
- No genuine incrementality experiment is present. Experiment calibration must remain in NO_EXPERIMENTS_AVAILABLE state.

## Phase 1: freeze and reproduce the baseline

1. Preserve the current reference panel, canonical provenance, source commit/blob identifiers, environment lock, model specification, seed and standard sampling profile.
2. Re-run the current reference fit without modifying priors or the model specification.
3. Compare the regenerated diagnostic CSV/JSON with the reviewed baseline. Reconcile parameter counts, direct ArviZ cross-checks and per-chain divergence counts before changing anything.
4. If the baseline cannot be reproduced, stop and resolve data, environment or code drift first.

## Phase 2: investigate identifiability and scaling before sampling changes

Use the existing channel-identifiability report and training-only data. For each modeled channel, inspect the zero-spend share, number of active weeks/geographies, scale and variance. Inspect pairwise channel correlations and VIFs, residual scale and overlap with controls or time effects.

Check:
- KPI units and scale, revenue-per-KPI requirements and any normalization applied before Meridian ingestion;
- media spend scale and channel-specific dispersion;
- near-zero or highly correlated channels that cannot support separate response estimates;
- geographies and dates with incomplete or non-comparable data;
- control-variable collinearity and the 62-knot time-effect basis;
- whether adstock, saturation and geo-level variation are separately identifiable from the available panel.

Do not delete channels, collapse geographies or transform the KPI merely to improve convergence. Every change needs a documented data/model rationale and must be compared against the same frozen panel.

## Phase 3: prior-predictive and parameter-recovery experiments

Before another campaign-facing fit:

1. Generate prior-predictive KPI and response curves under the existing specification. Check whether implied outcome ranges and channel responses are plausible on the actual KPI scale.
2. Verify transformations and units with deterministic tests and a small set of hand-calculated examples.
3. Create a separate parameter-recovery experiment using multiple simulated panels with known channel effects, carryover, saturation and geo variation. Fit the same Meridian model to those panels and record bias, interval coverage and rank recovery.
4. Keep the recovery data, true parameters, seeds and output separate from the reference project panel. Recovery on synthetic data tests implementation and identifiability; it is not real campaign evidence.

A prior is not justified because it makes a posterior look smoother. Any prior change must be supported by prior-predictive plausibility and independent experiment evidence where available.

## Phase 4: simpler candidate model, one change at a time

Only after phases 1-3, prepare a separately named research candidate. Change one modeling assumption per candidate, preserving the reference fit:

- test a reduced time-effect basis if the 62-knot basis is not supported by the panel;
- test a simpler adstock/saturation specification where channel activity does not identify both effects;
- remove or combine a channel only when the data contract and identifiability analysis support that decision;
- compare documented prior alternatives through prior-predictive behavior, not by searching for the best-looking posterior.

Record the candidate specification, rationale and expected diagnostic effect before running it. Keep the reference model and all seven existing sensitivity scenarios intact.

## Phase 5: independent convergence gate

The implementation's existing gate is the acceptance contract. A candidate must satisfy every check:

1. The complete standard sampling profile was used.
2. Every stochastic parameter has a defined rank-normalized R-hat.
3. Maximum rank-normalized R-hat is at most 1.01 and no stochastic parameter exceeds 1.01.
4. Divergence dimensions match the posterior and the number of divergent transitions is zero.
5. Bulk ESS and tail ESS are finite and positive for every stochastic parameter.
6. Mean MCSE is finite and nonnegative for every stochastic parameter.
7. Per-parameter diagnostic exports agree with direct ArviZ calculations.

Undefined diagnostics are not passes. Deterministic-prior parameters may be not applicable only when the model specification proves they are deterministic. Do not relabel an unassessed stochastic parameter as deterministic. A positive ESS is only the repository's current minimum gate; also inspect whether Monte Carlo error is small relative to the decision quantity being reported.

Do not respond to divergences by only increasing draws, weakening the 1.01 threshold or relying on Meridian's native health status. Resolve geometry, scale or identifiability problems and then repeat the complete profile.

## Phase 6: predictive validation and sensitivity

Run the existing geographic and temporal holdouts independently. Report R-squared, wMAPE, bias and coverage for each; do not pool a weak national temporal result into a stronger geo-week score. Retain all negative or failed holdouts in the report.

Re-run the seven one-at-a-time sensitivity scenarios. A scenario is not decision evidence unless it independently passes the convergence gate, model-health checks and the existing decision-evidence eligibility rules. The goal is not to maximize the count of completed runs; it is to establish whether conclusions are stable across defensible model specifications.

## Phase 7: decision-use and experiment evidence

Until convergence, predictive holdouts, identifiability and sensitivity all pass:
- do not present ROI or marginal ROI as approved estimates;
- do not present response curves or budget allocations as decision-ready;
- do not claim causal lift from the simulated panel;
- do not calibrate priors from synthetic or non-zero-spend marginal-lift examples;
- keep experiment calibration blocked until traceable, relevant, zero-spend-counterfactual incrementality evidence is supplied and independently reviewed.

A convergence PASS is necessary but not sufficient for model approval. Causal validity, data provenance, experiment calibration and business review remain separate acceptance requirements.

## Refit run record

For each candidate, save:
- candidate id, parent reference commit and exact data/panel hash;
- specification diff and written rationale;
- profile, seed, software versions and hardware;
- prior-predictive and parameter-recovery report references;
- parameter-level diagnostics and per-chain divergence counts;
- geographic and temporal holdout reports;
- sensitivity results and decision-evidence gate;
- reviewer decision and explicit limitations.

The next runnable milestone is a reproducible baseline rerun followed by identifiability, prior-predictive and parameter-recovery reports. A new posterior should be fitted only after those reports explain which model change is warranted.
