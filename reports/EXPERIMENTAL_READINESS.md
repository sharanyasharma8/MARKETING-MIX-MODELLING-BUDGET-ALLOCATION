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

## Reproducible design-planning run

The workflow ran the blocked design and power analysis against the pinned historical panel on 5 December 2026. The final 13 weeks were excluded from all planning features. The design used eight baseline weeks, eight treatment weeks, 40 geography clusters and 500 Monte Carlo simulations per effect and allocation. Each simulation used 199 assignment permutations for a baseline-adjusted ANCOVA statistic, with treatment assigned at the geography level.

The historical mean KPI was 19,021.32 conversions per 1,000 residents. The reported effects below are hypothetical assumptions, not observed lift.

### Interpolated MDE

| Treatment/control allocation | 80% power MDE per 1,000 | Baseline-relative lift | 90% power MDE per 1,000 | Baseline-relative lift |
|---|---:|---:|---:|---:|
| 50/50 | 2,555.74 | 13.44% | 2,993.37 | 15.74% |
| 60/40 | 2,555.63 | 13.44% | 2,944.02 | 15.48% |
| 70/30 | 2,716.76 | 14.28% | 3,123.50 | 16.42% |

MDE is linearly interpolated between points of the monotone cumulative maximum of the empirical Monte Carlo power curve. It is a planning estimate from a finite effect grid.

For a 50/50 allocation, simulated power was 9.0% at an assumed 621 conversions per 1,000 (3.27% of baseline), 26.4% at 1,243 (6.54%), 55.2% at 1,864 (9.80%), 78.4% at 2,486 (13.07%) and 92.6% at 3,107 (16.33%).

### Null rejection and cluster-count sensitivity

| Allocation | Rejection rate at zero assumed effect | Monte Carlo SE | Approximate geographies at 80% MDE | Approximate geographies at 90% MDE |
|---|---:|---:|---:|---:|
| 50/50 | 3.8% | 0.86 percentage points | 37 | 36 |
| 60/40 | 5.0% | 0.97 percentage points | 38 | 39 |
| 70/30 | 4.2% | 0.90 percentage points | 39 | 39 |

The geography counts in the final two columns are a separate two-sample non-central-t approximation. It does not include ANCOVA covariate precision and is not the primary randomization-inference result. The 36 to 39 required geographies are close to the 40 available clusters, leaving little room for exclusions or unusable markets.

**Design conclusion:** the panel may be able to plan for very large effects under the stated assumptions, but it does not support well-powered detection of modest effects. At the 50/50 split, an assumed 3.3% baseline-relative lift produced only 9% simulated power. A useful real study would need more independent geographies, a materially longer or more informative outcome window, or a scientifically defensible source of variance reduction. It must not obtain apparent power by treating geo-week rows as independent units.

This run remains DESIGN_ONLY. The data are simulated historical panel variation, the effects are assumed, and no randomized treatment or control group was observed. The Type I rejection rates are Monte Carlo checks of the planning algorithm, not experiment results or evidence of MMM causal validity.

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
