# Budget allocation robustness and decision review

**Assessment date:** 2026-12-04  
**Disposition:** review_required  
**Approval status:** Not approved; this report does not authorize campaign activation or budget deployment.

## 1. Executive assessment

The saved Meridian proposal is arithmetically feasible under the optimizer's documented fixed-budget and default channel-bound constraints. The proposed total remains **$198.70 million**, exactly matching the baseline, and all five optimized channel totals pass the 70%-130% channel bounds after the documented $100,000 optimizer-grid rounding. The post-fit allocation audit also finds that every optimized average weekly channel spend lies inside its historical 5th-95th percentile range over the 143-week optimization window.

Those checks establish mechanical feasibility and aggregate historical spend support; they do **not** establish that the proposed channel mix is statistically robust, transferable to new geographies, or sufficiently certain for business use.

Three material limitations determine this disposition:

1. **Sensitivity robustness is unproven.** The latest integrated sensitivity analysis evidence bundle contains seven scenario records, all PARTIAL, with zero complete and zero decision-evidence-eligible scenarios. Its scenario-specific ROI/mROI, allocation, predictive-comparison and ranking-stability CSVs are empty. Consequently, no scenario-conditioned allocation range, maximum allocation movement, stable channel ranking or preferred adstock/saturation/prior specification can be established.
2. **Geographic generalization is poor in the saved holdout experiment.** The national held-out R-squared is **−2.6615** and national held-out wMAPE is **20.46%**; all eight held-out geographies have negative individual R-squared. This is a material warning against treating the current allocation as robust to geography changes.
3. **Channel-return uncertainty is large relative to its point estimates.** The saved allocation audit raises ten warnings: one ROI and one mROI interval-width warning for each of the five channels. These are baseline posterior channel intervals, not credible intervals for the optimized allocation.

The independent allocation audit therefore remains review_required. The proposed mix is **feasible under the supplied rules**, but it is **not demonstrated to be robust across specifications or geographies** and is not suitable for campaign approval. No model fit or optimizer rerun was performed for this review.

## 2. Baseline allocation and proposed spend

The source is the saved standard Meridian run **47153434057** (Google Meridian 2.2.2, four chains, 1,000 adaptation draws, 500 burn-in draws, 1,000 retained draws per chain, 500 prior draws, seed 2026). The allocation's optimization window is **2021-01-25 through 2023-10-16**.

The baseline and proposed allocation totals are both $198.70 million, with zero absolute and relative difference. The table reports the saved optimizer output and the allocation audit's spend/share deltas; values are rounded for display.

| Channel | Baseline spend ($M) | Proposed spend ($M) | Spend change | Baseline share | Proposed share | Share change |
|---|---:|---:|---:|---:|---:|---:|
| Channel0 | 36.70 | 41.70 | +5.00M (+13.62%) | 18.47% | 20.99% | +2.52 pp |
| Channel1 | 28.10 | 24.30 | −3.80M (−13.52%) | 14.14% | 12.23% | −1.91 pp |
| Channel2 | 10.60 | 13.80 | +3.20M (+30.19%) | 5.33% | 6.95% | +1.61 pp |
| Channel3 | 79.90 | 62.50 | −17.40M (−21.78%) | 40.21% | 31.45% | −8.76 pp |
| Channel4 | 43.40 | 56.40 | +13.00M (+29.95%) | 21.84% | 28.38% | +6.54 pp |
| **Total** | **198.70** | **198.70** | **0.00** | **100.00%** | **100.00%** | **0.00 pp** |

The allocation shifts $17.4M away from Channel3 and $3.8M away from Channel1, funding increases in Channel0, Channel2 and Channel4. Channel2 and Channel4 are at their **upper rounded default channel bounds** in the saved proposal. Channel2's proposed $13.8M equals its rounded $13.8M upper limit; Channel4's proposed $56.4M equals its rounded $56.4M upper limit.

Meridian's exported point estimates change between the nonoptimized and optimized tables as follows. These are point outputs from the saved model/optimizer export, not uncertainty intervals or independent forecasts.

| Channel | ROI point: baseline → proposed | mROI point: baseline → proposed |
|---|---:|---:|
| Channel0 | 1.2934 → 1.2095 | 0.6272 → 0.5564 |
| Channel1 | 0.9886 → 1.0610 | 0.4926 → 0.5569 |
| Channel2 | 1.5204 → 1.3491 | 0.8607 → 0.7061 |
| Channel3 | 0.9062 → 1.0185 | 0.4504 → 0.5566 |
| Channel4 | 1.8088 → 1.5717 | 0.8817 → 0.6848 |

The allocation audit's baseline mROI directional screen reports a spend-weighted baseline mROI of **0.8185** for the receiving group (Channels0, 2 and 4) versus **0.4580** for the funding group (Channels1 and 3). This is only a weighted point-estimate screen. It is not a joint-posterior comparison, causal estimate or test that the optimizer's proposed transfers improve realized returns.

## 3. Historical channel-spend support and constraints

The audit supplied the pinned pre-holdout geo-week panel and filtered it to the exact 143-week optimization window. It aggregated spend across the 40 geographies for each week, then compared each proposed channel total divided by 143 with that channel's empirical distribution of weekly national spend.

| Channel | Historical weekly spend q05 ($) | Historical weekly spend q95 ($) | Proposed average weekly spend ($) | Inside q05-q95? |
|---|---:|---:|---:|---|
| Channel0 | 116,235 | 420,508 | 291,608 | Yes |
| Channel1 | 65,758 | 387,099 | 169,930 | Yes |
| Channel2 | 4,254 | 202,967 | 96,503 | Yes |
| Channel3 | 305,981 | 864,944 | 437,063 | Yes |
| Channel4 | 100,202 | 518,492 | 394,406 | Yes |

All five proposed weekly averages also fall within the observed weekly minimum/maximum. Baseline spend reconciles closely to the historical panel aggregation; the saved per-channel relative reconciliation errors are below 0.34%.

The default constraints in the saved audit are a 30% decrease/increase around each channel's baseline spend, equivalent to 70%-130%. Meridian 2.2.2's optimizer grid is reflected by $100,000 rounding before the limits are checked. All five channels pass after rounding. These checks support the statement that the total is preserved, the channel bounds are met, and the proposed *average weekly national* spend is inside the central historical weekly distribution.

They do not establish that every geography's spend or every geo-week exposure level is supported. This distinction matters for Channel2: the separate channel-identifiability assessment reports **65.33% zero-exposure geo-weeks** and classifies its independent empirical support as limited. Channel1 also has elevated zero exposure at **28.57%**. The aggregate weekly spend check can pass while the channel has substantial geo-week sparsity.

The response-curve support projection adds another caution: the fitted response-curve spend axis extends to roughly **2.41-2.49 times** each channel's aggregate observed training-period spend, depending on channel. This is a comparison of the response-curve axis with cumulative training spend; it does not prove that the proposed optimizer point is outside historical support. It does mean that interpretation of the full fitted curve, especially away from observed activity, should not be treated as equally supported by observed data.

### Alternative constraint checks

The PR #3 audit's alternative cases are **feasibility checks on an existing allocation**, not additional optimizer solutions:

| Audit-only scenario | Fixed total preserved? | Existing allocation feasible? | Channels failing bounds | Predicted returns / optimizer rerun |
|---|---|---|---|---|
| Default ±30% bounds | Yes | Yes | None | None; no rerun |
| Tighter ±15% bounds | Yes | No | Channel2, Channel3, Channel4 | None; no rerun |
| Wider ±50% bounds | Yes | Yes | None | None; no rerun |
| Equal-weight 20% assumption | Yes | No | Channel1, Channel2, Channel3 | None; no rerun |

The tighter-bound case shows that the current proposal relies on the wider ±30% constraints for three channels. The equal-weight case is an assumption, not a forecast. The wider-bound case is not additional evidence of historical support or expected return.

## 4. ROI and mROI uncertainty

The saved analyzer_summary_metrics.csv provides baseline posterior means and 90% credible intervals for channel ROI and mROI. The table reports those intervals from the original model run. Every interval is positive in the saved summary, but every interval is broad relative to its posterior mean.

| Channel | Baseline posterior ROI mean (90% CrI) | ROI width / |mean| | Baseline posterior mROI mean (90% CrI) | mROI width / |mean| |
|---|---:|---:|---:|---:|
| Channel0 | 1.289 [0.349, 2.693] | 1.82× | 0.621 [0.139, 1.366] | 1.98× |
| Channel1 | 0.981 [0.264, 2.152] | 1.92× | 0.485 [0.112, 1.091] | 2.02× |
| Channel2 | 1.512 [0.585, 2.733] | 1.42× | 0.847 [0.299, 1.581] | 1.51× |
| Channel3 | 0.905 [0.321, 1.695] | 1.52× | 0.448 [0.139, 0.855] | 1.60× |
| Channel4 | 1.812 [0.518, 3.483] | 1.64× | 0.877 [0.220, 1.654] | 1.64× |

The allocation audit emits **ten warnings**, two per channel, because the 90% interval width is at least the absolute posterior mean for both ROI and mROI. These warnings are evidence of substantial uncertainty relative to magnitude, not evidence that any channel's effect is zero.

A crucial distinction: these intervals describe baseline posterior channel ROI/mROI uncertainty. The optimizer's exported proposed-spend ROI/mROI values are point estimates. The saved exports do **not** provide posterior draws or credible intervals for the optimized allocation itself. It is therefore not valid to present the baseline interval as an uncertainty interval for the optimized allocation, or to claim that the optimizer's point-estimate reallocation is likely to deliver the reported incremental outcomes.

No joint posterior probability that the receiving channels outperform the funding channels is available in the supplied allocation evidence.

## 5. Sensitivity-conditioned allocation comparison

### Seven-scenario evidence status

the final one-factor-at-a-time sensitivity matrix is intended to compare the reference specification with changes to adstock, lag, saturation and ROI prior:

| Scenario | Changed assumption relative to reference | Saved aggregate status |
|---|---|---|
| reference_geometric_lag8_hill_default_prior | Reference: geometric adstock, 8-week lag, Hill saturation, default ROI prior | PARTIAL |
| binomial_lag8_hill_default_prior | Binomial instead of geometric adstock | PARTIAL |
| geometric_lag4_hill_default_prior | 4-week instead of 8-week maximum lag | PARTIAL |
| geometric_lag12_hill_default_prior | 12-week instead of 8-week maximum lag | PARTIAL |
| geometric_lag8_no_saturation_default_prior | No saturation instead of Hill saturation | PARTIAL |
| geometric_lag8_hill_lower_centre_prior | Lower-centre ROI prior | PARTIAL |
| geometric_lag8_hill_wider_prior | Wider ROI prior | PARTIAL |

The integrated evidence report from workflow run **47353524442** records **0 complete / 7 partial / 0 failed**. Each scenario's start/execution evidence exists, but the final scenario manifest and complete model output were not uploaded. The report states that no scenario passed the standard-sampling, Meridian-health and convergence gate; it correctly withholds channel robustness classification.

This is not a result that the seven fits all failed, nor evidence that channel effects are zero. The execution artifacts are incomplete: health is not_run, convergence is not_assessed, and each reason is “Scenario started, but no final scenario manifest was uploaded.” The following generated aggregate files are empty in that evidence bundle: sensitivity_roi_mroi.csv, sensitivity_allocations.csv, sensitivity_predictive_accuracy.csv, and sensitivity_ranking_stability.csv.

A newer main-branch sensitivity analysis workflow run **47353511700** was also in progress at the latest check: the pinned-panel falsification job had completed; the reference scenario had been cancelled; the binomial scenario was still in progress; and the remaining five scenario jobs were queued. It did not provide a completed seven-scenario result set. PR #25 subsequently merged the single-main-lane execution guard, but that workflow change cannot retroactively complete the older queued/in-progress jobs.

### Conclusions that cannot be established

Because there are no validated completed scenario outputs, this review cannot quantify:

- per-channel ROI or mROI changes across the seven specifications;
- scenario-specific optimized allocation shares or spend shifts;
- minimum/maximum allocation range or maximum movement by channel;
- scenario-conditioned ROI/mROI ranking stability;
- uncertainty around changes in allocation across scenarios;
- whether the proposed allocation is sensitive to geometric versus binomial adstock, 4/8/12-week lag, Hill versus no saturation, or the lower-centre/wider ROI priors; or
- whether a consistent set of channel changes remains supported across model specifications.

The maximum scenario allocation movement is **unknown**, not zero. No channel can be described as consistently supported or unstable *across scenarios* from this evidence. The baseline point estimates and the audit-only alternative allocation cases are not substitutes for the seven fitted scenario results. No scenario was selected, and no optimizer was rerun for this review.

## 6. Geographic generalization implications

PR #7's standard geographic holdout used a deterministic 32-train / 8-held-out geography split (seed 2026) on the pinned simulated panel. The held-out geographies are Geo0, Geo11, Geo14, Geo20, Geo21, Geo24, Geo3 and Geo34.

| Metric | Training geographies | Held-out geographies |
|---|---:|---:|
| Geo-level R-squared | 0.7693 | 0.5508 |
| Geo-level MAPE | 24.83% | 44.15% |
| Geo-level wMAPE | 19.49% | 30.43% |
| National R-squared | 0.9407 | **−2.6615** |
| National MAPE | 1.48% | 22.23% |
| National wMAPE | 1.47% | **20.46%** |

All eight held-out geographies have negative individual R-squared; held-out per-geography wMAPE ranges from **24.06% to 41.62%**. The native Meridian ModelReviewer reported overall Status.PASS with health score 98.7479, but its goodness-of-fit check was REVIEW. Independent ArviZ diagnostics from the same saved posterior show 323/749 defined R-hat values above 1.01, 338/756 bulk ESS values below 400, and 30/4,000 divergent draws (0.75%). No channel was experimentally calibrated.

The geographic evidence is a material warning: it does not demonstrate reliable generalization of this model to held-out geographies. It is not direct proof that every allocation value is wrong; it does weaken the claim that the current national mix is robust to changing geography composition. It is one deterministic holdout on simulated geographies, not repeated geographic cross-validation, real-market transportability or causal validity.

## 7. Allocation findings by severity

### High: no cross-specification robustness evidence

All seven sensitivity scenarios in the integrated aggregation are partial and none is decision-evidence eligible. The allocation cannot be described as robust across adstock, lag, saturation or prior assumptions. No scenario-specific allocation movement, ROI/mROI ranking or channel stability conclusion is available.

### High: geographic generalization gap

National held-out R-squared is negative and all eight held-out geographies have negative individual R-squared. The current allocation should not be represented as robust to geography changes.

### High: baseline ROI/mROI uncertainty is substantial

All ten baseline ROI/mROI interval-width checks triggered. The existing posterior intervals are not optimized-allocation intervals, and no joint posterior evidence establishes that the proposed reallocations improve realized returns.

### Medium-High: sparse exposure in a channel receiving a near-maximum increase

Channel2 receives an additional $3.2M (+30.19%) and sits at its rounded default upper spend bound. The independent design review classifies Channel2 as having limited independent support because 65.33% of its geo-week exposure observations are zero. Its average weekly proposed spend remains inside historical aggregate q05-q95 support, but that does not remove the geo-week sparsity concern. Channel1 is also flagged for elevated zero exposure (28.57%).

### Medium: two proposed channel totals sit at the default upper bounds

Channels2 and 4 are at their rounded upper default bounds. This is constraint-feasible, but it means there is no remaining upward headroom under the chosen ±30% rule for those channels. It should be treated as a binding constraint, not evidence that those channels are optimal recipients.

### Low: arithmetic, default constraints and aggregate weekly support pass

The total budget is preserved exactly; all five channels satisfy the default rounded bounds; and all five optimized average weekly spends lie within the supplied historical central weekly ranges. These are necessary feasibility checks, not sufficient decision evidence.

## 8. Limitations and interpretation boundaries

- The underlying Google Meridian dataset is simulated, not actual advertiser or experimental data.
- The geographic holdout is one deterministic split. It does not provide repeated cross-validation or real-market transportability evidence.
- The historical-support check aggregates spend across 40 geographies to national weekly totals. It does not establish per-geography or geo-week causal support.
- Channel2's sparse exposure is a separate input-design limitation even though its proposed average weekly spend passes the aggregate q05-q95 screen.
- The sensitivity aggregate is incomplete. Missing scenarios are not coded as zero ROI, a convergence failure, or a completed fit.
- Baseline posterior ROI/mROI intervals are not uncertainty intervals for optimized allocations. The optimized allocation exports provide point metrics only.
- The audit-only tighter/wider/equal-weight cases are feasibility comparisons, not alternative optimizations or predicted-return scenarios.
- No randomized experiment or external lift-test evidence is available; no channel is experimentally calibrated.
- Response-curve axis-range comparison is not proof that the proposed allocation is out of support; it is a caution about interpreting the fitted response curve beyond aggregate observed training spend.
- This review does not refit Meridian, run MCMC, rerun the optimizer, change thresholds, select a champion specification or approve a campaign.

## 9. Final disposition

| Decision question | Finding |
|---|---|
| Is the total budget preserved? | **Yes**: $198.70M baseline and proposed totals match exactly. |
| Does the proposal pass the default channel constraints? | **Yes**: all five channels pass after $100,000 grid rounding. |
| Are optimized average weekly spends inside historical aggregate q05-q95 support? | **Yes**: for all five channels, over 143 optimization weeks. |
| Are channel ROI/mROI estimates precise enough to hide no material uncertainty? | **No**: ten interval-width warnings; optimized-allocation uncertainty is not supplied. |
| Is the allocation robust across the seven model specifications? | **Not established**: 0/7 complete, 0/7 decision-evidence eligible in the integrated saved evidence. |
| Is the allocation robust to held-out geographies? | **No**: the saved geographic holdout has a material generalization gap. |
| Is a channel ranking or an individual optimized ROI/mROI claim established? | **No**: scenario comparisons are unavailable and baseline posterior intervals are broad. |
| Is the proposal suitable for campaign approval? | **No**: the evidence supports further independent review only. |

**Final status: review_required; not_an_approval = true.**

The saved proposal is feasible under the existing budget and channel-bound rules and its average weekly spends pass the aggregate historical support screen. That is not sufficient to call it a robust or statistically supported budget recommendation. Specification robustness remains unknown because the seven genuine scenario outputs are incomplete; geographic generalization is materially weak; and the baseline ROI/mROI intervals are wide relative to their means. Do not present the current mix as approved, deployment-ready, or as a reliable forecast of campaign returns.

Further decision review should wait for a provenance-verified, complete seven-scenario standard evidence set with health/convergence checks and scenario-specific posterior ROI/mROI and allocation outputs. It should also consider stronger geographic validation and independent experimental calibration. The model and optimizer should not be re-run merely to generate a preferred-looking allocation.

---

## Evidence provenance

- **Latest main used for this review branch:** a5e30ef791ada642f2d0928a8720ed1448d313a7.
- **Primary Meridian standard run:** [47153434057](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153434057); artifact ID 15753848694; archive SHA-256 f9d116a2a87db0c360ff94c23bfc838f46a67ce20bd7b05400d4f1affd065abf.
- **Geographic sampler checkpoint:** [47314525104](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47314525104); artifact ID 15831890320; saved posterior SHA-256 6af84d485378c9729c7624f3ad8d6d115956a5c3102b678eb39b89f6d1431b04.
- **Geographic predictive / health and convergence evidence:** PR #7 and runs [47321619817](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47321619817) and [47320126129](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47320126129).
- **Integrated saved-evidence review:** [47353524442](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47353524442); artifact ID 15850787990; archive SHA-256 4bb8096fe54037ecb3c43fb0981299af907c7a3ada120d55fbc15625dfcf591d. Its aggregate sensitivity report records 0 complete / 7 partial scenarios.
- **Latest checked main-branch sensitivity workflow:** [47353511700](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47353511700), still incomplete at review time.
- **Allocation implementation and original audit:** [PR #3](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/3).
- **Geographic holdout and allocation evidence:** [PR #7](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/7).
- **Sensitivity implementation and governance:** [PR #4](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/4); sensitivity workflow execution guard [PR #25](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/25).
- **Independent channel identifiability:** [PR #8](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/8).
