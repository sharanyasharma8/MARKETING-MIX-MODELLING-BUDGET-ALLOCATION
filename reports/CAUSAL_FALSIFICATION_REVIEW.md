# Independent causal falsification review

Review date: 5 December 2026  
Repository: `sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION`  
Baseline main commit: `e165b18c646d65a23840987b76ca20edaf021781`  
Evidence run: Sensitivity and falsification run #47414190377 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377)  
Consolidated artifact: #15894617255 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377/artifacts/15894617255)  
Integrated post-fit review: run #47434253362 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47434253362), artifact #15895710535 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47434253362/artifacts/15895710535)

## Executive verdict

The warning remains. The explanation is clearer..

The predeclared future-media lead omnibus remains significant: Wald \(\chi^2(15)=35.8313\), \(p=0.00186959\). No channel-level three-horizon test passes the five-channel Benjamini-Hochberg adjustment. The circular-shift placebo remains non-significant: observed partial \(R^2=0.00067794\), empirical upper-tail \(p=0.6087824\) from 500 replications. Neither result establishes or rules out causal validity.

This review does not alter the original lead horizons, alpha, joint-test result, BH family, placebo statistic, offsets, seed, replication count, holdout, Meridian settings or governance thresholds. It adds descriptive diagnostics and a finite-cluster reference sensitivity; it does not add an overlapping falsification engine or modify the model.

## 1. Data, provenance and holdout

The panel is Google's public simulated Meridian dataset, not observed advertiser data. The source is pinned to commit `4229a279581b11ee09ad6f616324f90778480a25`; the source CSV Git blob is `855e25fe5f76cc895d458f456f7a1d45ba5d87b8`. The recorded canonical panel SHA-256 is:

`88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7`

There are 6,240 geo-week rows, 40 geographies and 156 consecutive weeks (2021-01-25 through 2024-01-15). The predeclared 13-week holdout, 2023-10-23 through 2024-01-15, is excluded before either diagnostic. The training period is 2021-01-25 through 2023-10-16: 5,720 geo-weeks, 40 geographies and 143 weeks.

The historical primary Meridian run #47153434057 has matching source commit/blob, dimensions, geography IDs, date range, holdout and seed, but no canonical panel SHA-256. Therefore direct hash parity remains `warning_primary_hash_unavailable`; it is not upgraded to a full hash match.

## 2. Audit of the original future-media lead test

### Specification and sample

The response is \(\log(1+1000\,conversions/population)\). The fifteen lead regressors are the five channels crossed with 1-, 4- and 8-week future log spend per 1,000 residents. The model includes the supplied competitor-sales and sentiment controls, promotion (`Promo`), geography fixed effects and calendar-week fixed effects. Standard errors are geography-clustered with the finite-sample covariance correction.

Lead construction uses within-geography shifts, then checks exact target dates. The current KPI row is retained only where all fifteen requested future-spend values exist within the training period. The maximum 8-week lead removes 8 weeks × 40 geographies = 320 rows, leaving 5,400 regression observations over 40 clusters. The analysis endpoint is 2023-08-21. No holdout rows are used.

The fitted matrix contains 192 parameters and 5,208 residual degrees of freedom. Code inspection confirms that the specified nuisance/lead design is checked for finiteness, full column rank and residual degrees of freedom before fitting. The reported covariance-rank degrees of freedom for the global Wald test are 15.

### Omnibus and channel results

The global test is Wald \(\chi^2(15)=35.8312869\), p = 0.00186959395. This is a joint test that all 15 future-lead coefficients are zero under the stated conditional regression. It is not a test that all coefficients are positive.

| Channel | Joint Wald \(\chi^2(3)\) | Raw p | BH q | Passes BH at 0.05? |
|---|---:|---:|---:|---|
| Channel0 | 0.9877 | 0.80424 | 0.89476 | No |
| Channel1 | 3.4181 | 0.33154 | 0.55257 | No |
| Channel2 | 6.7290 | 0.08106 | 0.20264 | No |
| Channel3 | 9.6052 | 0.02224 | 0.11119 | No |
| Channel4 | 0.6073 | 0.89476 | 0.89476 | No |

Channel3 has the smallest raw channel-level p-value, but its q-value is 0.11119. The most notable single coefficient is Channel3's four-week lead: \(\hat\beta=-0.0179071\), 95% CI [−0.0305058, −0.0053084], unadjusted coefficient p = 0.00651. Its sign is negative, not the simple positive pattern expected from a one-direction story. Channel2's one-week lead is also negative (−0.01194, p = 0.08954). The remaining lead coefficient estimates are smaller and their 95% intervals include zero. Full coefficient-level evidence is kept in the original artifact and copied into the machine-readable review.

### Cluster reference sensitivity

The implementation calculates the global Wald statistic from the geography-clustered covariance and compares it with an asymptotic chi-square reference. This is mathematically consistent with its documented test, but finite-cluster inference merits additional caution with 40 clusters and 15 restrictions. As a sensitivity-only approximation, converting \(W/q\) to an \(F(q, G-1)\) reference gives \(F(15,39)=2.38875\), p = 0.01476. It remains below 0.05. The five channel tests under analogous \(F(3,39)\) approximations all remain non-significant after BH (smallest q = 0.16828).

This is a post-hoc exploratory sensitivity calculation, not a predeclared confirmatory test. Its hypothesis is that the same 15 lead restrictions are jointly zero; its design retains the original cluster-robust Wald statistic W and compares W/q with F(q, G−1), where q is the number of restrictions and G=40 geography clusters (q=15 for the omnibus and q=3 for each channel). It assumes geography clusters are the relevant independent units and uses the conventional denominator degrees of freedom G−1. The exploratory decision rule is nominal p<0.05, retaining BH adjustment across the five channel-level calculations. This sensitivity is not a wild-cluster bootstrap, must not replace the original chi-square p-value, and must not be treated as confirmatory evidence. The original p-value remains the primary reported result. Cameron and Miller, and Cameron, Gelbach and Miller, explain why cluster count and finite-sample reference distributions matter; a pre-registered wild-cluster-bootstrap joint test is a reasonable future inference audit. Cameron & Miller (2015) (Link: Link: https://doi.org/10.3368/jhr.50.2.317); Cameron, Gelbach & Miller (2008) (Link: Link: https://doi.org/10.1162/rest.90.3.414).

## 3. Circular-shift placebo audit

The observed, predeclared statistic is the incremental in-sample partial \(R^2\) of the five contemporaneous paid-spend predictors after residualizing KPI and spend against the supplied controls, promotion, geography effects and calendar-week effects. It is not the future-lead statistic.

There are 143 training weeks. With an eight-week carryover exclusion, the admissible circular offsets are 9 through 134 inclusive (126 offsets); their shortest circular distances range from 9 to 71 weeks, hence strictly exceed eight. For each geography and replication, the same offset is applied to every channel's spend and impression series, preserving spend/impression pairing and cross-channel alignment. KPI, controls, population, geography labels and dates are fixed. Population is constant within each geography in the underlying 5,720-row training panel, so holding the population denominator fixed does not break the shifted per-capita scaling here.

All 500 replications complete with seed 2026. The observed partial \(R^2\) is 0.0006779361; the placebo mean is 0.0009173711, median 0.0008255791 and 95th percentile 0.0019859864. There are 304 placebo values greater than or equal to the observed value, so the add-one p-value is \((304+1)/(500+1)=0.6087824\). The calculation is correct.

What this placebo does say: the observed contemporaneous, nuisance-residualized spend/KPI alignment is not unusually large relative to this specific distribution of within-geo phase-shifted media panels.

What it does not say: it does not test the 1/4/8-week lead coefficients; prove no reverse targeting; rule out anticipated demand; rule out unobserved geo-time confounding; validate the model's lag/saturation form; or establish conditional exchangeability. A non-significant value is failure to detect this specified discrepancy, not evidence of no confounding.

The design's main strengths are a predeclared statistic, deterministic seed, 500 completed replications, explicit carryover-distance restrictions, same-offset channel alignment and holdout exclusion. Limitations are the circular/stationary boundary assumption, loss of actual calendar-season alignment, the potential mismatch between a generic phase-shift null and actual campaign-planning behavior, and only 500 Monte Carlo draws (minimum attainable add-one p-value 1/501). As Lipsitch et al. emphasize, negative controls are informative only with a clearly justified relationship to the suspected confounding process; a null result is not a universal confounding check. Lipsitch et al. (2010) (Link: Link: https://doi.org/10.1097/EDE.0b013e3181d61eeb).

## 4. Supplementary, training-only descriptive checks

These checks were selected as descriptive summaries before interpretation. They do not change or multiply the original hypothesis tests, do not use the holdout, and are not treated as confirmatory p-values.

- Within/between geography variation. For each channel, more than 99.2% of the variance in log normalized spend is within geography; the between-geography share is about 0.5%-0.8%. This means the panel's spend variation is largely temporal within geo, not stable differences in average geo budgets.
- Zeros and persistence. Exact zero-spend geo-week shares range from 2.9% (Channel3) to 65.3% (Channel2). Median within-geo lag autocorrelations of log normalized spend are modest (approximately −0.009 to 0.089 across channels and lags 1/4/8); Channel3 is the most persistent among the medians, while Channel2 has sparse spend.
- Cross-channel allocation. Two-way-demeaned pairwise spend correlations are 0.133-0.347. These are moderate positive relationships, supporting a plausible coordinated-allocation explanation for some joint signal, but not showing near-perfect collinearity or identifying an allocation mechanism.
- Calendar pattern. Monthly geometric spend indices range roughly 0.67-1.80 of the training-period mean depending on channel and month. The corresponding monthly KPI index is much less variable (approximately 0.96-1.04). Calendar-week fixed effects absorb common week shocks in the original lead regression; the descriptive monthly pattern does not by itself explain the residual association, but geography-specific campaign calendars or local seasonal interactions remain possible.
- Raw lead co-movement. Median within-geo unadjusted Pearson correlations between current KPI and future normalized spend are near zero and mixed in sign at each horizon. Across the 15 channel/horizon combinations, the 25th-to-75th percentile ranges generally straddle zero. Annual slices change sign for several combinations. These are not the original multivariate lead regression and are not independent confirmations.

Detailed row-level summaries and definitions are in `falsification_panel_descriptives.csv` and `falsification_lead_exploration.csv`. All 60 channel/horizon/period summaries use the 40 training geographies; annual slices use source weeks in each year and require at least ten observations per geography before a correlation is computed.

## 5. Assessment of plausible mechanisms

| Explanation | Evidence supporting it | Evidence against / weakening it | Missing evidence | Distinguishable here? |
|---|---|---|---|---|
| Reverse targeting | The future-media omnibus is significant after supplied controls and fixed effects. | No channel passes BH; raw lead signs are mixed; Channel3's notable 4-week coefficient is negative. | Spend decision timestamps, allocation policy, KPI nowcasts, campaign-manager actions, platform/bid logs. | No |
| Demand anticipation | Media has strong month-specific scheduling patterns; planned future spend may proxy expected demand. | Week fixed effects already absorb common calendar shocks; KPI seasonality is much smaller; no consistent positive raw lead pattern. | Forecast vintages, planned promotions/events, demand plans, campaign flight calendars. | No |
| Omitted temporal confounding | Only two supplied continuous controls plus promotion accompany geo/week FE; local time-varying conditions may affect both spend and KPI. | Geo and week FE remove time-invariant geo factors and common weekly shocks. | Geo-specific prices, availability, distribution, holidays/events, macro/demand measures and a defensible causal graph. | No |
| Cross-channel allocation | All-channel omnibus is significant; two-way-demeaned spend correlations are moderately positive. | Pairwise correlations are not extreme; no individual channel-level family result passes BH. | Common budget constraints, substitution rules, shared campaigns and channel allocation logs. | No |
| Measurement / timing | Weekly aggregation cannot resolve within-week sequencing, impression delivery and KPI reporting lags. | Dates are consecutive Mondays; all leads check exact 1/4/8-week date alignment; population is constant within geo. | Campaign flight dates, intrawweek timestamps, reporting-delay logs and date conventions. | No |

These explanations are not mutually exclusive. The dataset contains no allocation-policy or campaign-timing variables with which to discriminate them. The simulated panel cannot establish which mechanism generated the warning. A plausible mechanism is not a verified cause.

## 6. Research and methodological grounding

The research register is extended with the following references:

- Negative controls: Lipsitch, Tchetgen Tchetgen and Cohen (2010), *Epidemiology*, 21(3), 383-388. Negative-control exposure/outcome designs can probe bias only when their assumptions and causal relationship to the confounding process are explicit. DOI (Link: Link: https://doi.org/10.1097/EDE.0b013e3181d61eeb).
- Cluster-robust inference: Cameron and Miller (2015), *Journal of Human Resources*, 50(2), 317-372. Covers clustered covariance, fixed effects and few-cluster issues. DOI (Link: Link: https://doi.org/10.3368/jhr.50.2.317).
- Bootstrap inference: Cameron, Gelbach and Miller (2008), *Review of Economics and Statistics*, 90(3), 414-427. Motivates bootstrap-t approaches where conventional cluster asymptotics can be unreliable. DOI (Link: Link: https://doi.org/10.1162/rest.90.3.414).
- Serial dependence: Bertrand, Duflo and Mullainathan (2004), *Quarterly Journal of Economics*, 119(1), 249-275. Shows how serial correlation can compromise inference in panel policy designs. DOI (Link: Link: https://doi.org/10.1162/003355304772839588).
- Panel econometrics: Wooldridge (2010), *Econometric Analysis of Cross Section and Panel Data*, 2nd ed., MIT Press. Reference for panel dynamics, endogeneity and behavioural assumptions. MIT Press (Link: Link: https://mitpress.mit.edu/9780262232586/econometric-analysis-of-cross-section-and-panel-data/).
- MMM causal assumptions: Google's Meridian documentation explains that conditional exchangeability depends on a defensible control set and is not testable from observational data alone; fit metrics do not establish it. Methodology (Link: Link: https://developers.google.com/meridian/docs/causal-inference/about-mmm-causal-inference-methodology); causal graph (Link: Link: https://developers.google.com/meridian/docs/causal-inference/causal-graph).

These sources ground methodological cautions. None validates this simulated panel or identifies the mechanism behind its lead association.

## 7. Recommendations and governance

1. Retain the original future-lead warning, original p-value and all 1/4/8-week coefficients. Do not recast the null circular-shift result as a pass for causal assumptions.
2. Preserve the current placebo design and its caveats. A future confirmatory inference upgrade should be pre-registered as a wild-cluster-bootstrap joint test with the same sample, design matrix, restrictions and cluster unit, reported alongside, not instead of, the original Wald result.
3. To distinguish reverse targeting from demand anticipation or omitted confounding, collect allocation-policy documents, budget/forecast vintages, campaign flight and delivery dates, spend approval timestamps, demand forecasts, local pricing/availability and relevant geo-time covariates.
4. Prefer genuine geo-randomized lift/holdout experiments or credible quasi-experimental budget variation with documented assumptions. Use only actual experiment summaries for calibration.
5. Keep `NO_EXPERIMENTS_AVAILABLE` and `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`. Do not approve channel ranking or optimized budget use from this evidence.

The original test implementation was reviewed and left unchanged: no defect was found that justifies replacing its declared specification or building a parallel diagnostic framework. No final holdout observations were used for this review. The new supplemental files are traceable to the pinned data source, canonical panel fingerprint and this review commit.

## 8. Reproducibility and completion state

- Original workflow #47414190377 completed successfully, including the falsification job, all seven sensitivity jobs and aggregate artifact upload.
- Integrated post-fit review #47434253362 completed; its analytical disposition is BLOCKED, not approved.
- Source code tests and Ruff were not re-run locally in this review environment because the repository clone could not be resolved from the container. This PR contains no executable code changes; its PR checks remain the authoritative engineering check.
- No production code, Meridian settings, priors, convergence thresholds, sampling configuration, sensitivity matrix, allocation or governance logic were changed.

Final verdict: The warning remains. The explanation is clearer..
