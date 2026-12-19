# Geographic generalisation and holdout validation

## Purpose

This is a separate geographic generalisation experiment that complements the
primary global chronological 13-week holdout. It does not alter the primary model
pipeline, temporal holdout, allocation audit, sensitivity or governance modules.

The runner takes the existing balanced panel of 40 simulated geographies and 156
weekly periods. It makes one deterministic 80/20 split: 32 training geographies
and 8 held-out geographies. All weekly KPI outcomes for the held-out geographies
are excluded through Meridian's geographic holdout across the entire selected
input period. The exact IDs, seed and dates are saved in a manifest.

The test measures predictive generalisation within this simulated panel. It is
not evidence that the model works in unseen real markets, is causally valid, or
has been experimentally calibrated.

## Meridian holdout specification

The runner uses the pinned Google Meridian 2.2.2 API:

\`GeoHoldoutSpec(geos=heldout_geo_ids, date_ranges=[DateRange(start_date, end_date)])\`

wrapped as:

\`HoldoutSpec(spec=[geo_holdout_spec])\`

The \`HoldoutSpec.spec\` is a sequence of \`GeoHoldoutSpec\` objects only. It must
not combine that sequence with global \`DateRange\` entries. The one
\`GeoHoldoutSpec\` spans the complete input date period, inclusive.

Meridian excludes the selected geographies' KPI observations from the likelihood
for those dates. It retains the corresponding media observations so the model can
construct media inputs and adstock/carryover values. The code uses the project's
existing \`build_meridian_input\` and lazy import adapter; it does not change
\`meridian_model.py\`.

Reference settings retained from the primary model:

- Meridian version: \`google-meridian[schema]==2.2.2\`.
- Paid media: five existing channels and their existing impression/spend columns.
- Organic media: the existing organic impression series.
- Controls: competitor sales and sentiment.
- Non-media treatment: promotion.
- Adstock: geometric, maximum lag of eight weeks.
- Saturation: Hill.
- Media prior type: ROI.
- Sampling: the existing \`PROFILES\` constants; smoke or standard is selected
  explicitly, with seed 2026 by default.

The geographic holdout is not combined with the primary model's global
chronological 13-week holdout.

## Deterministic 32/8 split

The unique geography IDs are sorted before selection. Eight are selected without
replacement using:

\`numpy.random.default_rng(seed).choice(sorted_geo_ids, size=8, replace=False)\`

The training and held-out ID lists are sorted before writing the manifest. This
makes the result reproducible even if source row order changes. The manifest
records the selection method, seed, all 40 IDs split into their cohorts and the
overlap count.

Panel validation checks the required project schema, 40 non-null and non-blank
geography IDs, 156 consecutive weekly dates, complete common coverage for every
geography, one row per geo-week and exactly 6,240 balanced rows. Invalid IDs,
duplicate geo-week records or incomplete dates fail before model construction.

## Predictive evaluation

### Native Meridian predictive accuracy

The runner calls \`Analyzer.predictive_accuracy(use_kpi=True)\` and saves the native
xarray table as \`predictive_accuracy.csv\`. The Meridian 2.2.2 output schema
contains:

- metric: \`R_Squared\`, \`MAPE\`, \`wMAPE\`;
- geo granularity: \`geo\` or \`national\`;
- evaluation set: \`Train\`, \`Test\`, \`All Data\`;
- value: metric value.

For this geographic split, the Train subset represents the 32 unmasked training
geographies and Test represents the 8 held-out geographies. The JSON report shows
the two cohort values and the held-out-minus-training difference for each metric
and granularity, when supplied by the API. National values are reported as
Meridian emits them; they are not divided or disaggregated into per-geo values.

### Per-geography metrics

Where Meridian exposes the documented geo-by-time output, the runner calls
\`Analyzer.expected_vs_actual_data(aggregate_geos=False, aggregate_times=False,
use_kpi=True, split_by_holdout_id=True)\`. It selects the expected posterior-mean
rows and the corresponding observed KPI series for each geography. It then
calculates per-geography R-squared, MAPE and wMAPE, marking metrics unavailable
when their denominators or observations do not support calculation.

The resulting \`per_geo_metrics.csv\` reports the geography, cohort, observation
count, metric scale, metric values and any unavailable metrics. These are
predictive metrics derived from Meridian's geo-by-time expected posterior means;
they are not per-geography posterior parameter estimates or channel-effect
intervals. If the public API output lacks the required dimensions/columns, the
report says unavailable and records the reason. The implementation does not
manufacture per-geo values from national summaries.

## Model health and convergence

The run saves the Meridian ModelReviewer result in \`model_health.json\` and its
HTML card when the API supports it. It also attempts numeric ArviZ diagnostics
from the fitted InferenceData:

- rank-normalized R-hat: count, median, 95th percentile, maximum and counts above
  1.01 and 1.05;
- bulk effective sample size: count, minimum and median;
- divergent transitions: count and fraction, when sample statistics expose them.

Parameter-level R-hat and bulk ESS are saved to
\`convergence_parameter_diagnostics.csv\`; the summary is
\`convergence_diagnostics.json\`. Missing ArviZ, posterior groups or divergence
statistics are explicitly labelled unavailable. Missing diagnostics are not a
pass.

If prior or posterior sampling raises an exception, the runner updates
\`run_manifest.json\` with \`run_status: sampling_failed\`, saves the exception type
and message, and raises RuntimeError. A failed fit is not reported as a valid
analysis.

## Sampling profiles

- Smoke: 2 chains, 100 adaptation, 100 burn-in, 200 retained draws per chain,
  200 prior draws. This checks wiring only. The manifest marks
  \`profile_is_decision_grade: false\`. Smoke output must not be used to make
  analytical or budget recommendations.
- Standard: 4 chains, 1,000 adaptation, 500 burn-in, 1,000 retained draws per
  chain, 500 prior draws. This is the intended analytical profile, subject to
  convergence, model-health and substantive review. A standard profile is not
  automatically an approved or reliable model.

Only one predeclared geographic holdout is fitted. This sprint does not run five
separate MCMC fits or claim repeated cross-validation.

## Running the experiment

Install the pinned Meridian extra and project dependencies as described in the
repository README. Then run the smoke profile:

\`\`\`bash
python -m mmm_decision_lab.geo_validation \\
  --data data/raw/geo_all_channels.csv \\
  --parquet-cache data/processed/meridian_panel.parquet \\
  --profile smoke \\
  --seed 2026
\`\`\`

For meaningful analytical assessment, use \`--profile standard\`. The default
output root is \`artifacts/geo_validation\`; an example output directory is
\`artifacts/geo_validation/geo-holdout-standard-seed-2026\`. This is separate from
the primary temporal-holdout artifacts. The runner refuses to overwrite a
non-empty run directory; use a new output root when starting a fresh fit.

The final JSON report is \`geographic_validation_report.json\`. The manifest
records the profile, sampling settings, seed, exact train/test IDs, full date
coverage, Meridian settings and generated artifact paths.

## Output files

| File | Evidence |
|---|---|
| \`run_manifest.json\` | Run status, seed, cohort IDs, date range, settings and output paths |
| \`geographic_validation_report.json\` | Cohort counts, metrics, health, convergence, unavailable evidence and limitations |
| \`predictive_accuracy.csv\` | Native Meridian predictive-accuracy table |
| \`per_geo_metrics.csv\` | Per-geography posterior-mean prediction metrics, when supported |
| \`model_health.json\` / \`model_health.html\` | Meridian ModelReviewer result and health card |
| \`convergence_diagnostics.json\` | R-hat, ESS and divergence summary or unavailable reason |
| \`convergence_parameter_diagnostics.csv\` | Parameter-level R-hat and bulk ESS, when available |
| \`rhat_diagnostics.html\` | Meridian R-hat plot, when available |

## Tests and CI

Normal CI uses mocked Meridian components; the test suite does not run MCMC. Tests
cover deterministic selection, disjoint 32/8 cohorts, null/blank/duplicate IDs,
panel balance, exact GeoHoldoutSpec construction, full-period dates, preserved
model settings and smoke profile, manifest/output paths, missing metrics and
failed sampling.

The standard repository PR workflow runs on Python 3.11 and 3.12 and includes
Ruff, pytest, pinned-data validation and the chronological OLS benchmark. This
is separate from the optional Meridian MCMC workflow. A smoke fit should only be
run where the pinned Meridian runtime and compute resources are installed. Mocked
tests and CI do not substitute for a real smoke fit or standard MCMC run.

## Official references

- GeoHoldoutSpec API (Link: https://developers.google.com/meridian/reference/api/meridian/model/spec/GeoHoldoutSpec)
- HoldoutSpec API (Link: https://developers.google.com/meridian/reference/api/meridian/model/spec/HoldoutSpec)
- Holdout observations and adstock handling (Link: https://developers.google.com/meridian/docs/advanced-modeling/holdout-observations)
- Meridian Analyzer API (Link: https://developers.google.com/meridian/reference/api/meridian/analysis/analyzer/Analyzer)
- Meridian ModelDiagnostics API (Link: https://developers.google.com/meridian/reference/api/meridian/analysis/visualizer/ModelDiagnostics)

## Interpretation boundary

A geographic holdout tests whether the model predicts outcomes in geographies
whose KPI histories were excluded from its likelihood, while retaining their
media observations as required for carryover. This is within-panel
generalisation on simulated data. It does not prove transportability to new real
markets, identify causal effects, establish experimental calibration or approve
the model for a live budget.


## Dataset and panel lineage

The run manifest records the pinned upstream source identity from the project's
data contract:

- repository: `google/meridian`;
- source commit: `4229a279581b11ee09ad6f616324f90778480a25`;
- source path: `meridian/data/simulated_data/csv/geo_all_channels.csv`;
- expected Git blob SHA-1: `855e25fe5f76cc895d458f456f7a1d45ba5d87b8`.

The CLI passes the local CSV path to the runner. The runner recomputes Git's
blob SHA-1 from the file bytes and fails closed if the file differs from the
pinned source blob. Direct callers that supply only an in-memory DataFrame
still get the expected upstream identity and panel fingerprint, but the
manifest explicitly labels raw-file verification as
`not_verified_dataframe_input`; it does not claim the DataFrame came from
that file.

The exact normalized panel passed to Meridian is independently fingerprinted
using SHA-256 over canonical UTF-8 CSV bytes, with `REQUIRED_COLUMNS` order,
rows sorted by geography and week, ISO week dates, 17-significant-digit float
formatting, and an explicit null sentinel. The manifest records the algorithm,
digest, row count and columns. This makes row-order-only changes immaterial
while changes to panel values or schema change the fingerprint.


## Execution and API verification note

The implementation's holdout constructor was checked against the upstream Google Meridian source at tag `v2.2.2` (`meridian/model/spec.py`). In that version:

- `GeoHoldoutSpec` has `geos` and `date_ranges` fields.
- `HoldoutSpec.spec` accepts a sequence of `GeoHoldoutSpec` or a sequence of global `DateRange` values.
- Those two sequence forms are mutually exclusive.

The seed-2026 split for this pinned panel selects the following eight geographies for the full-window geographic holdout: `Geo0, Geo11, Geo14, Geo20, Geo21, Geo24, Geo3, Geo34`. The other 32 geographies form the training cohort. The split, source commit, source blob, canonical panel fingerprint and the exact date boundaries are recorded in `evidence/allocation_assessment_47153434057.json`.

The primary standard model run `47153434057` is a separate global chronological validation: KPI training ends on `2023-10-16`, and the temporal test covers `2023-10-23`-`2024-01-15`. The geographic design masks the eight selected geographies across the complete `2021-01-25`-`2024-01-15` period. It is not an additional global temporal holdout and should not be conflated with in-sample fit.

Execution and evidence note (2026-12-04): the standard geographic fit completed in the pinned Python 3.11.18 / Meridian 2.2.2 runtime. Workflow 47314525104 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47314525104) completed the 4-chain standard fit and uploaded sampler artifact 15831890320. The NetCDF posterior is 26,207,048 bytes with SHA-256 `6af84d485378c9729c7624f3ad8d6d115956a5c3102b678eb39b89f6d1431b04`. Its manifest verifies the pinned upstream Git blob, 6,240-row panel fingerprint, seed-2026 disjoint 32/8 split, full dates and standard draws.

The saved posterior was reused, not refitted, for native predictive analysis in successful workflow 47321619817 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47321619817), artifact 15834061297. Its final manifest reports `sampler_evidence.status=available` and `reason=null`; the NetCDF SHA-256 matches the original sampler artifact. Native Meridian KPI accuracy is:

| Granularity / metric | Train | Held-out | Held-out minus Train |
|---|---:|---:|---:|
| Geo R-squared | 0.769278 | 0.550751 | -0.218527 |
| Geo MAPE | 24.83% | 44.15% | +19.31 pp |
| Geo wMAPE | 19.49% | 30.43% | +10.94 pp |
| National R-squared | 0.940711 | -2.661479 | -3.602190 |
| National MAPE | 1.48% | 22.23% | +20.75 pp |
| National wMAPE | 1.47% | 20.46% | +18.99 pp |

All eight held-out geography R-squared values are negative. Per-geo wMAPE ranges from 24.06% to 41.62%; each geography has 156 weekly predictions and positive mean prediction error. The detailed values and expected-versus-actual series are in the predictive artifact's `geo_level_metrics.csv` and `geo_expected_vs_actual.csv`.

Native Meridian health review was executed from the same saved posterior in successful workflow 47320126129 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47320126129), artifact 15834175163. The native reviewer reports `Status.PASS` and health score 98.7479, with summary “Passed with reviews: Review is needed.” The `GoodnessOfFitCheckResult` is `REVIEW`; `ConvergenceCheckResult`, baseline, Bayesian posterior predictive, prior/posterior shift, implausible ROI, high variance and potential-bias checks are `PASS`. Channel-calibration flags are false; no experimental calibration is claimed.

Independent numeric sampler diagnostics were also computed against the saved NetCDF in the same successful workflow, artifact 15833467237, using ArviZ 0.19.0. The script evaluates each scalar coordinate separately across the 25 posterior variables:
- 756 scalar parameters were enumerated; 749 have defined rank-normalized R-hat, while 7 constant-valued parameters have undefined R-hat.
- Defined R-hat median 1.0052, 95th percentile 1.0299, maximum 1.0354; 323/749 defined values exceed 1.01 and none exceed 1.05.
- Bulk ESS median 861, minimum 66.37; 338/756 parameters have bulk ESS below 400.
- Mean MCSE median 0.0120, 95th percentile 0.0242, maximum 0.0829.
- 30 divergences in 4,000 draws (0.75%).

The numeric results merit caution: a substantial fraction of parameters exceed the stricter R-hat 1.01 screen or have bulk ESS below 400, even though Meridian's native convergence check reports PASS. The native health status is not a substitute for this independent parameter-level evidence. The seven undefined R-hat values are listed in the numeric diagnostics JSON; their ESS is 4,000 and MCSE is zero, consistent with constant-valued posterior coordinates.

Taken together, the geographic holdout shows a material generalisation gap: held-out national R-squared is negative (-2.6615), held-out national wMAPE is 20.46%, and all eight held-out geo-level R-squared values are negative. The numeric MCMC diagnostics also indicate sampling-quality limitations for part of the posterior. The current allocation should therefore not be treated as robust to geographic holdout or approved for deployment on this evidence. This is one deterministic holdout on simulated geographies; it does not prove transportability to real markets or causal validity. The separate allocation audit remains `review_required` and is not promoted to approval.


## Dedicated standard geographic MCMC workflow

The repository separates the work into three GitHub Actions workflows. The fit
workflow creates and saves the standard posterior. The predictive-metrics workflow
reloads that checkpoint to calculate native prediction metrics. The diagnostics
workflow reloads the same checkpoint to calculate ArviZ diagnostics and native
ModelReviewer health.
Normal pull-request CI uses mocked Meridian objects and does not count as a
posterior fit.

To run the one predeclared standard experiment:

1. Open Actions → Geographic holdout: standard MCMC.
2. Select Run workflow and use the `main` branch
   (or the exact reviewed PR head).
3. Start the workflow once. It fixes Python 3.11, installs the pinned
   `google-meridian[schema]==2.2.2` extra, downloads the pinned upstream CSV,
   verifies its Git blob SHA-1, and runs `--profile standard --seed 2026`.
4. The fit workflow uploads a `geo-validation-sampler-<sha>` checkpoint
   immediately after the standard posterior is saved. Trigger the predictive
   and diagnostics workflows separately; each verifies and reloads
   that checkpoint without another MCMC fit. The predictive workflow uploads
   `geo-validation-predictive-<sha>`; the diagnostics workflow uploads separate
   numeric-diagnostics and native-health artifacts. A failed stage is not
   converted into a successful validation.

The report job verifies the sampler checkpoint's source revision, canonical
panel fingerprint, seed, sampling profile and exact 32/8 geography IDs before
loading the saved posterior into Meridian. The analysis phase does not call
`sample_prior` or `sample_posterior`; it cannot silently retrain or change the
fit that the sampler artifact represents.

The manifest records the source revision from `github.sha`, workflow run ID,
Python version, pinned input source, raw dataset Git blob verification, exact
normalized panel SHA-256, panel dimensions, geography IDs, holdout dates and
the standard sampler settings. It refuses to overwrite an existing run folder.

The standard artifact includes these requested reviewer-facing names (legacy
filenames are also retained where the original tests and reports depend on
them):

- `geo_validation_manifest.json`: exact source revision, split, panel and run status.
- `geo_predictive_accuracy.csv`: native Meridian predictive-accuracy table.
- `geo_level_metrics.csv`: held-out and training geography metrics, when the
  actual API exposes the necessary geography/time output.
- `geo_model_health.json`: native Meridian ModelReviewer result.
- `geo_convergence_diagnostics.json` and
  `geo_convergence_parameter_diagnostics.csv`: rank R-hat, bulk ESS, MCSE,
  and divergence counts when available.
- `geo_sampler_evidence.json` and `geo_inference_data.nc`: sampler settings
  and the native posterior inference data when serializable.
- `geo_expected_vs_actual.csv`: native expected-versus-actual posterior
  output for error inspection, when available.
- `geo_validation_report.md`: readable summary with held-out per-geo error
  metrics and explicit unavailable markers.

ArviZ diagnostics are extracted from the fitted posterior. Unsupported
diagnostics or Meridian output fields remain unavailable; they are never
imputed from mocked tests or borrowed from the primary temporal holdout. If
NetCDF serialization is unavailable, the manifest records the reason and
keeps other diagnostic evidence.

A successful Actions job means that the fit and artifact-producing code ran;
it does not by itself mean that the sampler converged or that geographic
generalisation is acceptable. The numeric diagnostics, native model-health
status, prediction errors and geography-to-geography variation require
independent interpretation. This is one holdout on simulated geographies,
not proof of transportability to new real markets.


## Current independent transportability review: 5 December 2026

The latest post-fit geographic error-attribution review is workflow #47529071237 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47529071237), artifact #15936536943 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47529071237/artifacts/15936536943). It reuses the retained seed-2026 split and saved posterior predictive outputs; no Meridian refit was performed. The report and reconciliation outputs are contained in that artifact and are also described in PR #62 (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/62) (closed, unmerged).

| Held-out scoring unit | R² | wMAPE | Observations |
|---|---:|---:|---:|
| Pooled geo-week cells (8 geographies × 156 weeks) | 0.5508 | 30.43% | 1,248 |
| National weekly totals (same 8 geographies summed each week) | -2.6615 | 20.46% | 156 |

All eight individual held-out geographies have negative within-geography R² and positive mean prediction bias (overprediction). Pooled geo-week R² is calculated after centring all 1,248 cells on one grand mean; each individual geography R² uses that geography's own weekly mean; national R² is calculated on the 156 weekly sums. The pooled result is not the average of the eight individual values and cannot be used to imply that every held-out geography is predicted adequately.

The review reports approximately 20.09% positive held-out bias. Its pooled model wMAPE (30.43%) is worse than the same-week cross-sectional naive benchmark (27.80%). The eight-cluster bootstrap is a descriptive sensitivity range with substantial uncertainty, not a precise population-of-markets interval. No posterior predictive intervals were generated because the retained sampler groups did not include the required held-out posterior-predictive draws.

Conclusion: the evidence does not establish geographic transportability. It applies to one deterministic split of simulated geographies and does not prove performance in real markets, causal validity, experimental calibration or campaign readiness. Keep `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS` unchanged.


## Geographic OLS benchmark without geography fixed effects

The geography evaluation now includes a transparent OLS comparator fitted on the
32 training geographies across the full panel. Held-out geography KPI rows are not
used in fitting. The benchmark uses the common per-capita media, control, promotion
and time features, but omits geography fixed effects because those effects cannot
be estimated for unseen geographies.

The output includes pooled and per-geography errors and 90% observation prediction
interval coverage where the fitted statsmodels version supports it. These are
frequentist OLS intervals on a transformed log-per-capita outcome, not Bayesian
credible intervals.

## Meridian posterior interval coverage

The existing 90% Meridian expected-versus-actual output includes posterior mean,
lower and upper expected-KPI summaries by geo and week. Per-geography reporting now
records interval coverage, average width and width relative to actual KPI for the
training and held-out cohorts. This is a descriptive within-panel check against
observed KPI, not external calibration and not an observation-level predictive
interval.
