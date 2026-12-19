# Training-only time-knot remediation experiment

## Status and scope

This is a separately versioned, opt-in model-specification experiment motivated by the independent review of the original primary Meridian 2.2.2 artifact. It is not a claim that the primary model has been repaired, and it does not replace the archived original fit.

The original run remains the reference. The new option is `mmm-lab run --train-only-aks`; omitting it preserves Meridian's existing geo-model default specification. The candidate is evaluated beside the original and must never overwrite the original artifact directory.

## Why test the time-effect knot specification?

The archived primary fit has max rank-normalized R-hat 1.05, 288/749 defined scalar R-hat values above 1.01, 62 divergences in 4,000 retained draws (1.55%), and low bulk ESS for a material set of parameters. The independent review finds weak mixing concentrated in `knot_values` and `mu_t`: each family has 143/156 parameters above R-hat 1.01, median bulk ESS 74 and minimum 66.

Meridian 2.2.2 documents that a geo-level model with `knots=None` has one time-effect knot per time period. The time-varying baseline can therefore carry many parameters. Meridian documents Automatic Knot Selection (AKS) as a way to choose a reduced knot set from the data:

- Meridian: Setting knots (Link: https://developers.google.com/meridian/docs/advanced-modeling/setting-knots)
- Meridian 2.2.2 ModelSpec (Link: https://github.com/google/meridian/blob/v2.2.2/meridian/model/spec.py)
- Meridian 2.2.2 AKS implementation (Link: https://github.com/google/meridian/blob/v2.2.2/meridian/model/knots.py)

The motivation is specific: investigate whether a less flexible time-effect parameterization improves posterior geometry and mixing. It is not a result until a fit completes and diagnostics are inspected.

## Holdout-leakage protection

Meridian's AKS implementation consumes the KPI values in the `InputData` object supplied to it. The candidate therefore builds a separate AKS input object using only rows with dates on or before the primary model's `training_end`. The selector does not receive any of the final 13 holdout weeks or their KPI values.

The resulting integer knot locations are then used in the full model's `ModelSpec(knots=...)`. The full model still receives the original full panel and exactly the same deterministic final 13-week holdout. The selected knot indices are valid on the original timeline because the training and full panel share the same start date and weekly index.

The fit manifest records:
- the time-effect selection method;
- the selected knot indices, explicit knot count and corresponding dates on the full panel timeline;
- the training cutoff used for selection;
- `holdout_kpi_used_for_selection=false`;
- the versioned canonical panel SHA-256 and source/panel metadata;
- the complete model specification and standard sampling settings.

The runtime also exports direct ArviZ rank-normalized R-hat, bulk/tail ESS and mean-MCSE values for every scalar parameter, checks those values against the ArviZ summary, counts undefined diagnostics explicitly, and records divergent transitions by chain. The independent convergence gate remains strict: the exact standard profile, all defined parameter diagnostics, maximum R-hat at most 1.01, zero divergences, finite positive bulk/tail ESS and consistent summary exports are all required. No numerical ESS cutoff is added. These are reporting and evidence-integrity controls; they do not change AKS selection or make a candidate pass by construction.

The selection is rejected if it returns non-integer, duplicate, empty or out-of-training-period knot positions. The existing default model path is unchanged.

## Run as a separate experiment

Install the pinned Meridian extra, then run a standard-profile candidate into a new output directory:

```bash
python -m pip install -e ".[mmm,dev]"
mmm-lab run \
  --profile standard \
  --holdout-weeks 13 \
  --seed 2026 \
  --spend-constraint 0.30 \
  --train-only-aks \
  --output artifacts/meridian-standard-train-only-aks
```

Do not use the original output directory. The standard sampling settings remain four chains, 1,000 adaptation steps, 500 burn-in draws, 1,000 retained draws per chain and 500 prior draws; seed 2026 and the final 13-week holdout are unchanged.

The repository's Meridian workflow also offers a manual `time_effects` choice. Use `training-only-aks` only for this separately identified candidate. Do not run a second candidate concurrently with the seven-scenario sensitivity workflow on the same constrained runner.

## Acceptance of the candidate

Do not call this a fix merely because the code runs or Meridian's native health card says PASS. Compare the candidate against the original run and preserve both outputs. Inspect at least:

- rank-normalized R-hat, number above 1.01 and maximum;
- bulk and tail ESS, including minima and parameter families;
- divergent transitions and rate;
- MCSE relative to posterior standard deviation;
- Meridian ModelReviewer checks and goodness-of-fit;
- predictive metrics on the unchanged training and final holdout dates;
- channel ROI/mROI intervals, identifiability and prior/posterior movement.

The existing governance criteria remain unchanged: R-hat must be at or below 1.01, there must be zero divergences, and numeric posterior diagnostics must be present and internally consistent. Bulk ESS must be assessed and finite/positive, but no unsupported universal numerical cutoff is added. Any candidate that misses an existing gate remains ineligible.

A candidate that improves convergence but materially worsens predictive fit or changes posterior channel conclusions still requires independent review; no single diagnostic decides model adequacy. If the candidate remains poor, report it as failed/ineligible and investigate a pre-registered modelling hypothesis rather than iterating against the final holdout.

## What this does not solve

The original national temporal holdout R-squared of approximately -4.875 and persistent positive level bias remain findings for the original model. Meridian's documentation cautions that the framework is not designed as a large-contiguous-time-holdout forecasting tool; this caveat does not permit changing the reported metric, hiding the observed result, or claiming the current model forecasts well.

The separate geographic holdout's negative R-squared across held-out geographies, weak channel exposure support, overlapping ROI/mROI intervals and absence of genuine experimental calibration remain separate limitations. No code-only change can create missing media variation or randomized lift-test evidence.

The project continues to state `NO_EXPERIMENTS_AVAILABLE` and `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`. This optional alternative does not confer campaign-use approval.

## Full standard-profile candidate result - 5 December 2026

The predeclared training-only AKS candidate completed its standard-profile run in workflow #47525444481 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47525444481). The retained artifact is #15935818860 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47525444481/artifacts/15935818860), archive SHA-256 `7ae0c2a8ded05d488bc3661bab68a485dea2e84b7e790d2a40d19abc52791316`. It contains `meridian_model.binpb`, the per-parameter ArviZ export, posterior diagnostic JSON, run manifest and native health report. The fit was executed against candidate commit `4164295340a186fa0c4af6457ba5a28c00a9209d`; the later PR correction changes diagnostic classification/reporting only, not the fit, model specification or sampler settings.

The run used Meridian 2.2.2, four chains, 1,000 adaptation steps, 500 burn-in draws, 1,000 retained draws per chain, 500 prior draws and seed 2026. The original 13-week holdout remains 2023-10-23 through 2024-01-15, with KPI excluded from the likelihood. Training-only AKS selected 62 knot locations through 2023-10-16. The run manifest records canonical input-panel SHA-256 `88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7`.

### Prior-aware diagnostic correction

Meridian 2.2.2 defines the default `slope_m` and `slope_om` priors as `Deterministic(1.0)`. The six corresponding scalar posterior entries are therefore not applicable to stochastic convergence assessment. This classification is based on the configured prior family, not inferred from zero empirical posterior standard deviation. The stochastic `tau_g[Geo10]` parameter has undefined R-hat and remains unassessed; it is not reclassified as deterministic.

The saved per-parameter export was rechecked under the corrected PR #56 classification. The direct ArviZ values and summary cross-checks are unchanged; only the six deterministic rows are removed from stochastic diagnostic denominators.

| Corrected diagnostic | Result |
|---|---:|
| Scalar parameters retained | 662 |
| Deterministic-prior parameters, not applicable | 6 |
| Stochastic parameters | 656 |
| Stochastic R-hat assessed / unassessed | 655 / 1 |
| Maximum / median rank-normalized R-hat | 1.071535 / 1.003661 |
| R-hat above 1.01 / above 1.05 | 252 / 182 |
| Bulk ESS minimum / median (656 stochastic parameters) | 57.95 / 1,668.65 |
| Tail ESS minimum / median (656 stochastic parameters) | 93.34 / 1,918.24 |
| Mean MCSE maximum / median | 0.04110 / 0.00742 |
| MCSE / posterior SD maximum / median (655 defined ratios) | 0.12964 / 0.02412 |
| Direct-ArviZ vs summary mismatches | 0 |
| Divergent transitions | 94 / 4,000 (2.35%) |

Divergences by chain are 28, 22, 18 and 26. The strict independent convergence gate remains FAIL: one stochastic R-hat remains unassessed, 252 stochastic parameters exceed 1.01, maximum R-hat is 1.071535, and 94 divergent transitions remain. Finite positive bulk/tail ESS and consistent summary exports do not offset those failures.

Meridian's native health result is `Status.PASS` (score 99.711), but goodness-of-fit remains `REVIEW`; neither native health nor successful workflow completion overrides the independent convergence failure. This AKS candidate is not an accepted remediation and must not be described as converged or decision-grade. No additional fit was launched for the diagnostic correction.



## Second-stage capped AKS experiment grid

The first training-only AKS candidate selected 62 knot locations and still failed the
strict convergence gate. Its maximum rank-normalized R-hat was 1.071535, 252 stochastic
parameters exceeded 1.01, one stochastic parameter had undefined R-hat, and 94
divergent transitions remained. Increasing the number of MCMC draws alone is not the
first response to that parameterisation.

Meridian 2.2.2 supports a stronger penalty range and explicit bounds on the number
of internal knots in `AKS.automatic_knot_selection`. Meridian documents a penalty
grid from 10 to 200 and a maximum of 10 internal knots as an example for encouraging
fewer knots:

- Meridian setting knots guide:
  https://developers.google.com/meridian/docs/advanced-modeling/setting-knots
- Meridian 2.2.2 AKS implementation:
  https://github.com/google/meridian/blob/v2.2.2/meridian/model/knots.py

The next predeclared candidate grid is:

| Candidate | Minimum internal knots | Maximum internal knots | Base-penalty grid |
|---|---:|---:|---|
| `aks-cap-8` | 0 | 8 | 100 geometric values from 0.01 to 100 |
| `aks-cap-10` | 0 | 10 | 100 geometric values from 0.01 to 100 |
| `aks-cap-16` | 0 | 16 | 100 geometric values from 0.01 to 100 |

The maximum applies to internal knots. Meridian adds boundary knots to the selected
locations. All candidates use the same pinned panel, training-only knot selection,
four chains, 1,000 adaptation steps, 500 burn-in draws, 1,000 retained draws per
chain, 500 prior draws, seed 2026, geometric adstock, Hill saturation, ROI media
priors, the same training window and the same 13-week holdout. Holdout KPI remains
excluded from knot selection and the model likelihood.

Run an individual candidate with:

```bash
mmm-lab run \
  --profile standard \
  --holdout-weeks 13 \
  --seed 2026 \
  --spend-constraint 0.30 \
  --train-only-aks \
  --aks-min-internal-knots 0 \
  --aks-max-internal-knots 10 \
  --aks-base-penalty-min 0.01 \
  --aks-base-penalty-max 100 \
  --aks-penalty-points 100 \
  --output artifacts/time-effects-remediation/aks-cap-10
```

The `--aks-*` options are opt-in and require `--train-only-aks`. Omitting them
preserves the previous AKS behavior. The workflow executes the three candidates
sequentially and writes `candidate_comparison.json` and
`candidate_comparison.csv` alongside each candidate's full model artifacts.

The final holdout is not used to select a candidate. The comparison summary does not
automatically choose a winner or approve campaign use. Candidate evaluation must
consider strict convergence, model health, predictive behavior, channel
identifiability and the substantive stability of channel effects. A candidate that
does not meet the existing strict convergence criteria remains ineligible regardless
of Meridian's native health-card status or workflow completion.

These experiments can test whether reducing time-effect flexibility improves
posterior geometry. They cannot create missing channel variation, repair the
future-media falsification signal by construction, or supply randomized lift-test
evidence. Simulated data remain unsuitable for real campaign budget approval.


### First candidate attempt and correction

The first automated attempt used a minimum of two internal knots and a penalty
range of 10 to 200. Meridian 2.2.2 reported that the available selected knot
counts across this penalty grid were only zero and one, so all three candidates
were rejected before model construction or MCMC. No posterior was produced by
that attempt.

The corrected experiment allows zero internal knots and uses a broader penalty
range of 0.01 to 100. The maximum knot caps remain 8, 10 and 16. This change
follows Meridian's API contract: a minimum of zero is permitted when an explicit
maximum is supplied. The standard fit and strict acceptance gates remain
unchanged. A failed knot-selection attempt is written to
`aks_selection_failure.json` and is not reported as a sampling failure or a
posterior diagnostic result.
