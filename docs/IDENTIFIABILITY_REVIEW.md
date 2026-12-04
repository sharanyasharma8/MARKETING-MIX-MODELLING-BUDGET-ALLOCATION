# Channel identifiability review

## Purpose

This is an independent audit of whether the paid-media input design contains enough independent empirical movement to distinguish separate channel effects. It does not modify or refit Meridian, run MCMC, select or remove channels, rank channels by ROI, duplicate the sensitivity/falsification engines, or replace the optimizer support review.

The callable entry point accepts the validated geo-week Pandas panel and the actual Meridian run manifest. An optional response-curves artifact supplies aggregate spend-axis context. No new dependency is introduced.

## Reproduction

After obtaining the pinned dataset through the normal project validation step, run:

    python -m mmm_decision_lab.identifiability \
      --manifest reports/identifiability/input/meridian_run_manifest.json \
      --response-curves reports/identifiability/input/response_curve_spend_range.csv \
      --output artifacts/identifiability

This is a data-only computation. It does not import Meridian or execute sampling.

## Provenance and temporal boundary

The panel must satisfy the shared REQUIRED_COLUMNS contract and be a balanced one-row-per-geography-week panel with consecutive seven-day dates and finite non-negative spend/exposure inputs. The supplied run manifest must identify the pinned Google Meridian source commit 4229a279581b11ee09ad6f616324f90778480a25 and Git blob SHA-1 855e25fe5f76cc895d458f456f7a1d45ba5d87b8. Dataset row/dimension/date metadata, baseline train end and Meridian training/holdout boundaries are checked. When the referenced standard run is supplied, its run commit, branch and geography identifiers are checked too.

The project's versioned canonical panel SHA-256 is recomputed. The archived primary model manifest predates publication of that digest, so this assessment reports the computed fingerprint and explicitly labels historical comparison as unavailable; it does not claim a hash match that cannot be verified.

The primary diagnostics use only the Meridian training_start through training_end inclusive. For the referenced standard run, training ends 2023-10-16, and the reserved 13-week holdout is 2023-10-23 through 2024-01-15. Holdout media and KPI do not enter channel statistics, correlations, matrix rank, condition number, VIF or response support. KPI is not used in the diagnostic matrices. The full-panel fingerprint is only a lineage check.

Incompatible source provenance, missing or invalid boundaries, malformed geography/time structure, media missingness/non-finite/negative values, mismatched dataset dimensions or inadequate training history are rejected with explicit statuses. A blocked input cannot silently produce a passing assessment.

## Channel variation

Spend and impressions are distinct measures and are never substituted for each other. Meridian's paid-media regressors are impressions; spend is reported separately because it is relevant to commercial input and to the response curve spend axis.

For each channel and each basis the outputs include:
- zero-spend/exposure count and percentage, non-zero percentage and distinct observations;
- mean, standard deviation, coefficient of variation, skewness and top-decile observation share;
- average within-geography temporal standard deviation and coefficient of variation;
- between-geography variation in geography means;
- within/between variance decomposition;
- residual standard-deviation ratio after additive geography and calendar-week demeaning; and
- weekly aggregate coefficient of variation.

The within/between variance decomposition is descriptive for this balanced panel. It helps distinguish raw variation that is mostly between geographies from temporal variation within a geography.

## Channel co-movement

Pairwise Pearson correlations are calculated for both spend and impressions, separately on level and log1p values. Each pair is reported for:
1. Pooled training observations.
2. Geography-demeaned observations (remove each geography's training-period mean).
3. Geography and calendar-week demeaned observations.

The balanced-panel two-way transformation is x_igw - mean_geo(x) - mean_week(x) + grand_mean(x). It removes additive geography-level means and common week means for diagnostic purposes. It is not a fitted causal adjustment and cannot prove that all confounding has been removed. Correlation is evidence of co-movement, not proof of causal confounding.

## Multicollinearity and design construction

For each media family (spend and impressions), six five-column designs are constructed: level or log1p scaling, each with pooled, geography-demeaned or geography-plus-week-demeaned scope. Rows are geo-weeks from the training window; columns are the five paid channels in the named family.

Columns are z-standardized **after** the selected transformation/residualization using population standard deviations. Matrix rank and singular values are computed on this standardized matrix. The condition number is the largest divided by the smallest singular value, and is reported only for full-column-rank designs. VIF is the diagonal of the inverse five-column correlation matrix and is computed only when every column varies and the design is full rank. Singular/rank-deficient designs receive null VIF values and an explicit not-computable status. No singular VIF is represented as authoritative.

The level and log1p designs show sensitivity to transformation as well as to geography and time residualization. Standardization prevents units alone from dominating the condition number, although the log transform can change relationships in skewed distributions. Pairwise correlations do not reveal every multivariate dependency; rank, condition and VIF complement them.

## Configurable review flags

The defaults are investigation conventions, not universal identifiability laws:

| Diagnostic | Review flag | Severe flag |
|---|---:|---:|
| Zero exposure share | at least 20% | at least 50% |
| Absolute adjusted pair correlation | at least 0.80 | at least 0.90 |
| Two-way fixed-effect impression VIF | at least 5 | at least 10 |
| Residual SD / pooled SD after geography + week demeaning | below 0.25 | below 0.10 |
| Distinct training-period observations | fewer than 30 | fewer than 30 |

The labels relatively_stronger_support, review_required and limited_independent_support describe the empirical design evidence, not the channel effect. A flag does not mean the channel has zero effect. No single numerical identifiability score is produced. No flag is not proof that causal effects, channel rankings, individual ROI/mROI estimates or response curves are reliable.

## Response-curve range context

The supplied response curve projection preserves the per-channel minimum and maximum spend axis from the original Meridian response_curves.csv (mean, lower and upper series). It is compared with cumulative training-period spend. This reveals when the fitted curve axis extends beyond the aggregate historical total; it does not establish support for every geo-week spend or exposure value. This narrow comparison does not duplicate the existing allocation-review spend bounds or historical-support audit.

Input provenance for the range projection is recorded in meridian_run_manifest.json: original workflow run, artifact ID and archive SHA-256, plus the projection SHA-256. The compact range file is a range projection, not a substitute for the full posterior response-curve artifact.

## Output contract

The output directory contains:
- identifiability_assessment.json — schema version mmm-channel-identifiability.v1, status, run dates, provenance, criteria, warnings, errors and channel-support summary.
- channel_identifiability.csv — one row per channel; spend and impression fields remain separate.
- channel_correlation_matrix.csv — row-oriented square matrices keyed by basis, transformation and residualization scope.
- media_design_diagnostics.csv — one row per design and channel, with rank, condition number, VIF and VIF status.
- identifiability_report.md — generated report with interpretation and tables.
- response_curve_support.csv — optional when response curves are supplied.

JSON null represents undefined or unavailable quantities; CSV cells are blank. Status values include completed_with_no_threshold_flags, review_required, insufficient_observations, blocked_provenance_mismatch, blocked_invalid_manifest, blocked_invalid_panel and blocked_invalid_input. Warnings are non-blocking; errors describe rejected inputs. Increment the schema version for a breaking contract change.

## Implications for future measurement and model development

1. Retain channel-level spend, impressions, reach/frequency, geography and weekly campaign timing; keep planned and delivered exposure distinct.
2. Record explicit reasons for zero-delivery periods rather than treating all zeros as equivalent.
3. Where feasible, plan independent channel pulses or staggered geography activations so the channels do not always move together.
4. Use randomized or well-identified quasi-experimental variation to calibrate ROI/mROI comparisons; another fit to the same synchronized inputs does not create new information.
5. Revisit channel rankings and response curves alongside posterior uncertainty, prior sensitivity and experimental calibration.

The underlying source is Google's simulated Meridian dataset, not a real advertiser campaign. These diagnostics are not business or causal findings.
