# Training-only time-knot remediation experiment

## Status and scope

This is a separately versioned, opt-in model-specification experiment motivated by the independent review of the original primary Meridian 2.2.2 artifact. It is not a claim that the primary model has been repaired, and it does not replace the archived original fit.

The original run remains the reference. The new option is `mmm-lab run --train-only-aks`; omitting it preserves Meridian's existing geo-model default specification. The candidate is evaluated beside the original and must never overwrite the original artifact directory.

## Why test the time-effect knot specification?

The archived primary fit has max rank-normalized R-hat 1.05, 288/749 defined scalar R-hat values above 1.01, 62 divergences in 4,000 retained draws (1.55%), and low bulk ESS for a material set of parameters. The independent review finds weak mixing concentrated in `knot_values` and `mu_t`: each family has 143/156 parameters above R-hat 1.01, median bulk ESS 74 and minimum 66.

Meridian 2.2.2 documents that a geo-level model with `knots=None` has one time-effect knot per time period. The time-varying baseline can therefore carry many parameters. Meridian documents Automatic Knot Selection (AKS) as a way to choose a reduced knot set from the data:

- [Meridian: Setting knots](https://developers.google.com/meridian/docs/advanced-modeling/setting-knots)
- [Meridian 2.2.2 ModelSpec](https://github.com/google/meridian/blob/v2.2.2/meridian/model/spec.py)
- [Meridian 2.2.2 AKS implementation](https://github.com/google/meridian/blob/v2.2.2/meridian/model/knots.py)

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
