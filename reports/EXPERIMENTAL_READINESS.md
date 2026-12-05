# Experimental readiness report

**Assessment date:** 5 December 2026  
**Real experimental evidence status:** NOT_ASSESSED  
**Decision-use status:** NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS

## Current evidence

The repository does not contain genuine randomized geo-lift, conversion-lift or incrementality experiment observations. No external experiment identifier, study report, randomization record, treatment effect, confidence interval or experiment measurement dates have been supplied.

The existing MMM uses Google's simulated geo-level panel. That data is used for model development, historical diagnostics and experiment design planning only. It is not randomized experiment evidence.

## Framework implementation

The experiment framework provides:

- A versioned raw geo-week experiment contract and validation states.
- Reproducible simple-random, blocked and matched-pair geo assignment plans.
- A pre-registration template with a declared estimand, analysis plan, sample size assumptions and known risks.
- Geography-level MDE and power simulation using training-period historical variation and contiguous time blocks.
- ITT, ANCOVA and difference-in-differences estimators using one observation per geography.
- HC2 geography-level uncertainty and randomization inference that follows the recorded assignment mechanism.
- Checks for balance, pre-treatment exposure leakage, control contamination, treatment non-compliance, concurrent interventions, geographic migration and measured cross-geo exposure.
- A strict comparison interface that accepts only posterior draws for the same experimental estimand.
- A registry that rejects synthetic and design-only outputs.

These components establish that the software can prepare and analyse future experiment evidence. They do not establish that an experiment has been run or that the current MMM has been calibrated.

## Design planning limits

The available panel contains 40 simulated geographies. The design and power outputs are therefore labelled DESIGN_ONLY and synthetic. The calculations use historical simulated variation and hypothetical effects. They are not observations from randomized treatment and control groups.

Power estimates depend on the assumed intervention effect, measurement window, variance structure, temporal dependence and randomization mechanism. Small geography counts can make cluster-level inference unstable. The plan must be reviewed against the actual market structure, media delivery, interference risks and operational ability to isolate treatment before a real experiment begins.

## Calibration limits

The existing Meridian channel ROI and mROI summaries describe historical model quantities. They are not posterior draws for the exact treatment effect, population, channel, geography and measurement window of a randomized experiment.

Until both a genuine experiment and posterior draws for the same experimental estimand are supplied, the MMM-to-experiment comparison remains NOT_ASSESSED or NOT_COMPARABLE. A single aligned interval comparison would still not validate all channels, markets or periods.

## Required evidence before calibration can be assessed

1. A genuine randomized experiment report and raw geo-week observations.
2. A versioned manifest with assignment mechanism, seed, eligibility rules, exclusions, pre-analysis plan and source checksum.
3. Evidence that the assignment and measurement process were implemented as declared.
4. Treatment delivery, control exposure, concurrent intervention and spillover measurements.
5. An independently reviewed geography-level effect estimate and uncertainty interval.
6. MMM posterior draws for the same experimental estimand and exact matching metadata.
7. A completed comparison and an independent review of its scientific limitations.

## Final disposition

Real experimental calibration remains NOT_ASSESSED because no genuine experiment data have been supplied. No simulated assignment or test fixture is included in the experiment evidence registry. The project continues to report NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS.
