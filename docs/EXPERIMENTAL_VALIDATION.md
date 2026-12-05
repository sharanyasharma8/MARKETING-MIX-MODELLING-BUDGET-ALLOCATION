# Geographic experiment design and validation

## Current evidence status

**Real experimental calibration: NOT_ASSESSED.** The repository contains no genuine randomized geo-lift, conversion-lift or incrementality observations. The public Meridian panel is simulated. It is used only to estimate historical variation for experiment planning and to build deterministic test fixtures.

The framework does not create experiment IDs, observed treatment outcomes, source records or randomized field evidence. A design assignment is marked DESIGN_ONLY, synthetic=true and evidence_eligible=false. It cannot be added to the experiment evidence registry.

The existing experiments.py module remains a separate adapter for reviewing aggregated experiment estimates before explicitly building Meridian ROI prior objects. That adapter does not analyse raw geo-week experiments and does not establish model calibration. The new framework adds raw experiment validation, design planning, cluster-level analysis and a strict interface for comparing posterior draws of an experimental estimand.

## 1. Raw geo-week data contract

The input consists of two files:

1. A versioned JSON experiment manifest.
2. A CSV with one row per geography and week.

The machine-readable manifest contract is stored at `schemas/geo-incrementality-experiment.v1.schema.json`; observation rows are described by `schemas/geo-incrementality-observation.v1.schema.json`. The Python validator enforces cross-row rules that JSON Schema cannot express, including assignment uniqueness, complete balanced windows, contamination checks and geography-level block structure. The manifest uses schema version geo-incrementality-experiment.v1. The required fields are:

| Field | Meaning |
|---|---|
| experiment_id, version | Supplied experiment identifier and version. The framework does not invent them. |
| synthetic, design_only | Explicit booleans. Genuine observed records use false for both. Unit fixtures use synthetic=true. |
| randomization_unit | Must be geo for this implementation. |
| randomization_method, randomization_seed | simple_random, matched_pair or blocked, and the recorded integer seed. |
| pre_period_start, pre_period_end | Inclusive baseline measurement dates. |
| treatment_start, treatment_end | Inclusive media intervention dates. |
| post_period_start, post_period_end | Inclusive post-treatment KPI measurement dates. Version 1 starts post-period measurement when treatment starts. The post-period end may be later than the treatment end so outcomes can be measured after media delivery stops. |
| kpi_definition, kpi_unit | Exact outcome definition and units. |
| exposure_definition, spend_definition | Definitions of incremental treatment exposure and total channel spend. |
| channel_group, treatment_definition | The channel or channel group and intervention being tested. |
| population_definition | Population represented by each geography. |
| counterfactual_definition | What the control condition represents. |
| estimand, primary_estimator | Pre-specified effect and primary analysis. The estimator is itt, ancova or difference_in_differences. |
| geographies | Complete list of assigned geography identifiers. |
| eligibility_criteria | Non-empty list of pre-specified geography eligibility rules. |
| baseline_covariates | List of pre-treatment covariate names, which must be present in the row data. |
| planned_exclusions | Exclusions declared before assignment. Each exclusion records a geography, reason, decision date and pre_randomization=true. Excluded geographies cannot appear in the randomized observations. |
| source | Source identity and provenance. |
| pre_analysis_plan_reference | A supplied reference to the signed or versioned analysis plan. |

For observed data, source must contain kind=observed_experiment, a source name, a traceable URI and a SHA-256 checksum. When the observations are read from a CSV path, the checksum is checked against the input file bytes. The experiment ID and pre-analysis plan reference must come from the source study.

The observation CSV requires:

| Column | Meaning |
|---|---|
| experiment_id | Must match the manifest. |
| geo | Randomization unit identifier. |
| assignment | treatment or control. Assignment cannot change within a geography. |
| time, period | Weekly date and optional pre or post label. If period is omitted, it is derived from manifest dates. |
| kpi_value | Observed KPI for the geography and week. |
| treatment_exposure | Experiment-specific incremental intervention exposure. It must be zero before treatment begins. |
| media_spend | Total spend for the named channel or channel group. |
| channel | Must match the manifest channel group. |
| population | Population denominator for that geography and week. Time variation is allowed and flagged for review. |
| randomization_block | Required for matched-pair and blocked allocation. |
| pre_treatment_covariates | Optional JSON object with the declared baseline covariates. Values must be numeric and constant within a geography. |
| concurrent_intervention | Optional boolean flag for concurrent interventions. |
| geo_migration | Optional boolean flag for geography or composition changes. |
| neighbor_treatment_share | Optional share from zero to one for nearby treatment exposure. |

There must be one observation per experiment_id, geo and time. Both arms must be present, geography assignments must be unique, and treatment and control geographies must have the same complete weekly pre and post windows. KPI, population, exposure and spend must be finite and non-negative, with positive population. The implementation requires at least four pre-period weeks and two post-period weeks.

Pre-period treatment exposure is a data-integrity failure. Positive treatment exposure in a control geography during the declared treatment dates is reported as contamination. Zero exposure in an assigned treatment geography during those dates is reported as non-compliance. Zero exposure after the treatment end is expected and is not counted as non-compliance. These observations are not silently removed from the intention-to-treat analysis.

Missing optional indicators are reported as NOT_ASSESSED. The absence of a field is not interpreted as proof that interference, contamination or concurrent interventions did not occur.

## 2. Validation states

| State | Meaning |
|---|---|
| NOT_ASSESSED | No experiment data or no manifest was supplied. |
| DATA_INVALID | The manifest, assignment or observation data fail the contract. |
| DATA_VALID | The supplied records pass structural and provenance checks. This is not proof that the experiment was properly randomized. |
| DESIGN_ONLY | Hypothetical assignments or synthetic fixtures. They are never eligible for empirical validation. |
| EXPERIMENT_ANALYSIS_COMPLETE | Effect estimates and diagnostics were computed from validated, non-synthetic observations. Independent review is still required. |
| NOT_COMPARABLE | Experiment and MMM posterior refer to different estimands or populations. |
| CALIBRATION_COMPLETE | An aligned comparison was calculated and the two reported intervals overlap. This is not broad model validation. |
| CALIBRATION_FAILED | An aligned comparison was calculated but the experiment confidence interval and MMM credible interval do not overlap. Investigate the study and model. |

## 3. Geographic design planner

The planner accepts the historical panel but removes the final 13 weeks before calculating any design features. It uses the pre-treatment KPI rate and log population to form matched pairs or blocks.

Supported assignments:

- simple_random: select treatment geographies uniformly without replacement.
- matched_pair: greedily match geographies on standardized baseline KPI and population, then randomly assign one member of each pair to treatment.
- blocked: sort geographies by pre-treatment KPI and population, form blocks and randomize within each block.

The seed, method, block membership, assignment, dates, minimum cluster count and warnings are written to design_manifest.json and design_assignment.csv. The power simulator independently checks that assignment rows, block membership, baseline features and measurement windows still match the checksum-verified planning panel before resampling. The manifest also records the training-only panel checksum, pinned source repository identity when run through the project CLI, and the exact excluded holdout length. A pre-registration template is written to pre_analysis_plan.md. No experiment identifier is created. The manifest has status=DESIGN_ONLY, synthetic=true and evidence_eligible=false.

The planner reports a warning if fewer than the requested minimum number of geographies are assigned to either arm. A matched-pair plan requires an even geography count.

Example:

~~~bash
mmm-lab experiment-design \
  --method blocked \
  --seed 2026 \
  --baseline-weeks 8 \
  --treatment-weeks 8 \
  --min-geos-per-arm 8 \
  --channel-group Channel0 \
  --output artifacts/experiment-design
~~~

## 4. MDE and statistical power

Power simulation uses only the pre-holdout training panel. KPI values are expressed as conversions per 1,000 residents. The historical geo-week rate matrix is residualized for geography and week means. Each Monte Carlo replicate samples one contiguous block whose length is the baseline window plus the treatment window. The first part generates the replicate's baseline covariate, and the next part generates its post-period outcome. The same calendar block is used across geographies, preserving the baseline-to-post temporal link and common time alignment. Treatment is assigned at geography level using the planned simple, blocked or matched-pair mechanism.

The simulated post-period outcome adds an explicitly hypothetical treatment effect to the geography-level baseline and sampled post residual. Each replicate draws a reference distribution from the declared geography-level assignment mechanism and tests the baseline-adjusted ANCOVA treatment coefficient by Monte Carlo randomization inference. Geo-week rows are not treated as independent clusters.

The output includes:
- Power at each hypothetical effect size.
- Power curves for 50/50, 60/40 and 70/30 treatment/control allocation where the selected randomization design supports them.
- Monte Carlo standard errors for each estimated power.
- MDEs at 80% and 90% target power, interpolated between points on the monotone Monte Carlo power curve.
- Null rejection rates and Monte Carlo uncertainty at zero assumed effect.
- Approximate required geography counts for each interpolated MDE and allocation ratio, using a separate non-central t approximation that does not include ANCOVA covariate precision.
- A separately labelled required-geography scenario for the largest hypothetical effect. It is not the sample-size estimate for the MDE.
- Warnings when approximate cluster counts exceed the available 40 geographies.

The paired moving-block simulation is the main power estimate. MDE is linearly interpolated between points on the monotone Monte Carlo curve. Required-geography results are labelled separately as an analytical approximation. This calculation can differ from the ANCOVA simulation because it uses a simpler two-sample variance model without baseline covariates. Both depend on the simulated panel, chosen window lengths and hypothetical effects. They are not empirical results from an experiment and do not establish that a future test will have the reported power.

Example:

~~~bash
mmm-lab experiment-power \
  --design-manifest artifacts/experiment-design/design_manifest.json \
  --simulations 500 \
  --seed 2026 \
  --output artifacts/experiment-power
~~~

The outputs are power_analysis.json, power_curve.csv, power_curve.svg and power_report.md.
The report separates interpolated MDEs and their relative baseline lifts from the
approximate geography requirements and the largest-effect scenario.

## 5. Experimental effect estimation

The analysis first reduces weekly observations to one record per geography. Outcomes are computed as the mean weekly KPI per 1,000 residents in the declared pre and post measurement windows. Treatment delivery and compliance are measured only between the declared treatment start and end dates. All standard errors and confidence intervals use the geography as the unit of inference.

Three estimators are reported:

1. **ITT:** difference in post-period geo means by randomized assignment. This preserves randomized assignment and does not condition on actual delivery.
2. **Difference-in-differences:** difference between post and pre geo means by assignment. Its interpretation requires stable measurement, no differential concurrent shocks and a defensible parallel-trends assumption. The pre-period slope comparison is reported as a diagnostic, not proof of parallel trends.
3. **ANCOVA:** post-period geo mean regressed on assignment, pre-period KPI, log population and declared pre-treatment covariates. Covariates are fixed by the manifest and cannot be selected after viewing the preferred result.

The primary_estimator in the manifest determines the primary effect. The framework does not select the most favourable estimator. Other estimates are reported as sensitivity analyses. ANCOVA baseline population is calculated from the pre-period only; post-period population is kept separately. The reported total KPI scale-up is explicitly a homogeneous-effect scenario because the primary estimate is an unweighted mean across geographies.

Inference includes HC2 geography-level standard errors, t-based confidence intervals, and randomization inference that reproduces the recorded assignment mechanism. The randomization p-value uses a Monte Carlo permutation test with the add-one correction. It is not a row-level test. The report includes treatment/control geography counts, population, baseline KPI balance, standardized mean differences, pre-trend differences, control exposure, treatment non-compliance, differential media spend and available interference indicators. The observed-experiment analysis uses geography-level HC2 standard errors and a separate randomization-inference test.

Example:

~~~bash
mmm-lab experiment-analyze \
  --manifest path/to/experiment_manifest.json \
  --observations path/to/geo_week_experiment.csv \
  --permutations 4999 \
  --seed 2026 \
  --output artifacts/experiment-analysis
~~~

When the paths are omitted, the command returns NOT_ASSESSED and writes that state. Synthetic fixtures can be analysed in unit tests only when the function is called with allow_synthetic=true. They remain DESIGN_ONLY and cannot be added to the evidence registry.

## 6. MMM-to-experiment comparison

The comparison accepts posterior draws only when the supplied metadata identifies them as posterior_kind=experimental_estimand_posterior. The model-side metadata must match the experiment on all of the following:

- KPI definition and unit.
- Exact geography set and population definition.
- Channel group and treatment definition.
- Pre-period dates and declared baseline covariates.
- Treatment and post-measurement dates.
- Exposure and spend definitions.
- Counterfactual definition.
- Estimand.

Historical channel ROI, historical mROI, posterior channel means and generic predictive draws do not represent the randomized experiment estimand. They return NOT_COMPARABLE.

When aligned posterior draws and genuine experiment analysis are supplied, the framework also requires the matching independently reviewed registry record. The registry's analysis hash, manifest checksum and review record must match the supplied analysis. Calibration accepts a persisted posterior-draw CSV only, verifies its SHA-256 checksum, and requires a traceable model-run reference and source model-artifact SHA-256 in the metadata. These checks establish file-level provenance; they do not cryptographically authenticate the model run or reviewer.

The comparison reports the experimental estimate and 95% confidence interval, MMM posterior mean, both 90% and 95% credible intervals, difference, relative difference, interval inclusion and overlap, posterior probability of the experimental effect direction, and experiment-to-MMM ratio when its denominator is non-zero. The status uses a like-for-like 95% experimental confidence interval and 95% MMM credible interval; the 90% interval is descriptive only.

CALIBRATION_COMPLETE means only that an aligned comparison was calculated and the two 95% intervals overlap. CALIBRATION_FAILED means the intervals do not overlap and should trigger investigation. Interval overlap is not a formal proof of equivalence or model validity. Neither status validates every channel, geography or time period. No existing Meridian fit is altered and no calibrated prior is applied automatically.

Example:

~~~bash
mmm-lab experiment-calibrate \
  --experiment-result artifacts/experiment-analysis/experiment_analysis.json \
  --experiment-manifest path/to/experiment_manifest.json \
  --mmm-posterior-draws path/to/experimental_estimand_posterior_draws.csv \
  --mmm-metadata path/to/mmm_experimental_estimand_metadata.json \
  --output artifacts/experiment-calibration-review
~~~

The existing Meridian model artifacts do not currently provide posterior draws for this exact experimental estimand. The current channel_summary.csv and ROI/mROI summaries are not substitutes. Without a matching posterior or matching independently reviewed registry entry, the comparison remains NOT_ASSESSED or NOT_COMPARABLE.

## 7. Evidence registry and synthetic-data safeguards

The evidence registry is append-only and accepts only analysis results marked EXPERIMENT_ANALYSIS_COMPLETE with synthetic=false and design_only=false. It also requires a matching manifest checksum, the original observation file to have been checked against its SHA-256, and an explicit independent review record containing reviewer identity, review reference and review date. Before registration, the command recomputes the analysis from the original CSV with the recorded permutation count and random seed, then rejects any submitted analysis JSON that differs from that fresh result. The registry stores the manifest SHA-256, source checksum and reviewed analysis hash. Registering an experiment changes its review status to INDEPENDENTLY_REVIEWED. Duplicate experiment identifiers are rejected. Design plans, simulated power runs and unit fixtures cannot enter the registry.

Reviewer identity and review reference are external attestations. The framework checks that they are supplied and consistent but does not authenticate reviewer credentials, validate the referenced review document, or digitally sign the review.

The repository's current registry remains empty. No experiment outcomes, experiment IDs, dates, source links or randomized treatment effects have been created for this project.

An analysis file can be registered only after an independent reviewer supplies their identity, a review reference and a review date. The command also requires the exact manifest and the original observation file to have passed checksum verification:

~~~bash
mmm-lab experiment-register \\
  --manifest path/to/experiment_manifest.json \\
  --analysis artifacts/experiment-analysis/experiment_analysis.json \\
  --observations path/to/geo_week_experiment.csv \\
  --registry evidence/experiment_registry.json \\
  --reviewed-by "Reviewer identifier" \\
  --review-reference path/to/independent_review.md \\
  --reviewed-at 2026-12-05
~~~

This command records the review in the analysis and registry. It does not create an experiment result or automatically approve model calibration.

## 8. Experiment-to-budget evidence interface

The budget evidence summary displays the experiments that have passed the explicit independent review step. It reports channel coverage, study windows, sample sizes, experimental effects and intervals, randomization p-values, treatment-end age, reviewer details, source provenance and any available MMM comparison. Results remain at the experiment level. It forms a descriptive channel comparison only when the KPI, estimand, population, geography set, baseline and measurement dates, counterfactual, exposure and spend definitions align. It does not pool results or perform a significance test between channel point estimates. The framework does not average unrelated experiments or turn an effect from one campaign into a universal channel ROI.

~~~bash
mmm-lab experiment-budget-evidence \\
  --registry evidence/experiment_registry.json \\
  --analysis artifacts/experiment-analysis/experiment_analysis.json \\
  --calibration artifacts/experiment-calibration-review/mmm_experiment_comparison.json \\
  --model-channels Channel0 Channel1 Channel2 Channel3 Channel4 \\
  --output artifacts/experiment-budget-evidence
~~~

The output files are experiment_budget_evidence.json, experiment_budget_evidence.csv and experiment_budget_evidence.md. The budget optimizer and its constraints are not modified. With no reviewed experiments, the status remains NOT_ASSESSED and channel coverage remains NO_EVIDENCE.

## 9. Research basis

The design and analysis choices are informed by the following sources. They motivate methods; they do not validate this project's model or dataset.

- Peng Ding (2024), *A First Course in Causal Inference*, CRC Press. DOI: [10.1201/9781003484080](https://doi.org/10.1201/9781003484080).
- Guido W. Imbens and Donald B. Rubin (2015), *Causal Inference for Statistics, Social, and Biomedical Sciences: An Introduction*, Cambridge University Press. DOI: [10.1017/CBO9781139025751](https://doi.org/10.1017/CBO9781139025751).
- Alberto Abadie, Susan Athey, Guido W. Imbens and Jeffrey M. Wooldridge (2020), "Sampling-Based versus Design-Based Uncertainty in Regression Analysis", *Econometrica*, 88(1), 265-296. DOI: [10.3982/ECTA12675](https://doi.org/10.3982/ECTA12675).
- Jon Vaver and Jim Koehler (2011), "Measuring Ad Effectiveness Using Geo Experiments", Google Research: [research.google/pubs](https://research.google/pubs/measuring-ad-effectiveness-using-geo-experiments/).
- Jouni Kerman, Peng Wang and Jon Vaver (2017), "Estimating Ad Effectiveness using Geo Experiments in a Time-Based Regression Framework", Google Research: [research.google/pubs](https://research.google/pubs/estimating-ad-effectiveness-using-geo-experiments-in-a-time-based-regression-framework/).
- Benjamin F. Arnold et al. (2024), "Geographic pair matching in large-scale cluster randomized trials", *Nature Communications*, 15, 1069. DOI: [10.1038/s41467-024-45152-y](https://doi.org/10.1038/s41467-024-45152-y).
- Yuehao Bai, Jizhou Liu, Azeem M. Shaikh and Max Tabord-Meehan (2024), "Inference in cluster randomized trials with matched pairs", *Journal of Econometrics*, 245, 105873. DOI: [10.1016/j.jeconom.2024.105873](https://doi.org/10.1016/j.jeconom.2024.105873).

## 10. Limitations and current disposition

The panel has 40 simulated geographies. This is a small number of independent clusters for many cluster-randomized designs. The planner can show balance and power sensitivity, but it cannot guarantee that the real campaign has enough independent markets. Shared national campaigns, geo spillovers, cross-market travel, treatment leakage and concurrent interventions require operational measurements that are not in the historical panel.

The framework does not duplicate the project's lead-variable or placebo falsification tests. It evaluates future randomized evidence. Predictive performance, observational attribution, a design plan, a simulated power calculation and a passed code test are not randomized experiment evidence.

A schema-valid observation set is not automatically decision eligible. Analysed genuine data remain NOT_REVIEWED until the explicit independent review and registration step is completed.

The current real-world experimental status remains NOT_ASSESSED. The project continues to report NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS.
