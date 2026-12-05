# Final project acceptance and evidence closeout

**Audit date:** 5 December 2026  
**Repository scope:** PR #60 and PR #61 merged; final `main` is `5a1b72689f6f7c1644f1c6afc16edc2d30bff2f2`; PR #61 validated head `cb3995e5ef8ee17ed498a9f9d9ca46c5a6667675`  
**Portfolio/software status:** `COMPLETE` (release candidate; not yet tagged)  
**Statistical/campaign-use status:** `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`  
**Statistical readiness:** `NOT_READY`

## 1. Executive disposition

The project demonstrates a reproducible, end-to-end simulated marketing-mix modelling workflow: data validation and provenance, an OLS benchmark, Google Meridian Bayesian MMM, adstock and saturation, posterior diagnostics, temporal and geographic predictive evaluation, contribution/ROI/mROI and response curves, constrained budget allocation, sensitivity analysis, causal falsification, experiment-evidence intake, governance and clean-clone reproducibility.

The software/portfolio status is **`COMPLETE`** (release candidate; not yet tagged), not a statement of statistical fitness. PR #56, PR #60 and the no-refit restoration PR #65 are merged. PR #60's merge commit is `93b690b84ccd5c9ccce4fb03fb0774e3b9d3de07`; PR #61's merge commit is `5a1b72689f6f7c1644f1c6afc16edc2d30bff2f2`. PR #61 was validated at head `cb3995e5ef8ee17ed498a9f9d9ca46c5a6667675`: CI #47552069652, release packaging #47552069667 and clean-clone/report review #47552069664 all passed on Python 3.11 and 3.12. The final stakeholder report is artifact #15946616460 (SHA-256 `708215a30154731fe4bc650ce890078cb56d6c671110892d6309cf01288faa00`). The final main-branch CI #47552851162 and release packaging #47552851110 also passed on `5a1b72689f6f7c1644f1c6afc16edc2d30bff2f2`. Both PRs are closed and merged; no open PR dependencies remain. A `v1.0.0` tag/GitHub Release has not yet been created, and independent Account 3/Account 4 review is not recorded in the GitHub PR review history.

The current fitted model is **not converged under the strict diagnostic gate**. The sensitivity matrix finished execution but no scenario is decision-evidence eligible. The geographic holdout does not establish transportability. A future-media lead test raises a falsification warning, and no genuine experiment/lift-test evidence exists. Consequently, the separate statistical/campaign-use status remains **`NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`**. No channel ranking, optimized mix, model champion or live campaign recommendation is approved.

## 2. Evidence provenance

The modelling and analysis use Google's public simulated Meridian panel, not advertiser-provided campaign data.

- Source: `google/meridian`, pinned commit [`4229a279581b11ee09ad6f616324f90778480a25`](https://github.com/google/meridian/tree/4229a279581b11ee09ad6f616324f90778480a25).
- Source CSV Git blob SHA-1: `855e25fe5f76cc895d458f456f7a1d45ba5d87b8`.
- Canonical panel SHA-256 recorded by the current AKS and sensitivity evidence: `88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7`.
- Dimensions: 6,240 geo-week rows, 40 simulated geographies, 156 weekly periods from 2021-01-25 through 2024-01-15.
- Primary chronological split: 143 training weeks through 2023-10-16; final 13-week holdout 2023-10-23 through 2024-01-15.

The current AKS manifest records the canonical panel fingerprint and matches the pinned source identity. The sensitivity and falsification evidence also records this canonical fingerprint. The geographic review verifies the raw source blob and its own normalized panel fingerprint; it is a distinct evidence stream and should not be assumed to share the same canonical-fingerprint recipe without comparing the declared schemas.

## 3. Current primary standard AKS model

**Source:** [workflow #47525444481](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47525444481), [artifact #15935818860](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47525444481/artifacts/15935818860), artifact digest `sha256:7ae0c2a8ded05d488bc3661bab68a485dea2e84b7e790d2a40d19abc52791316`.

### Configuration and holdout protection

- Google Meridian 2.2.2; standard profile; seed 2026.
- Four chains; 1,000 adaptation steps, 500 burn-in steps and 1,000 retained draws per chain; 500 prior draws.
- Training-only automatic A-spline knot selection selected **62 knots**, with selection cutoff 2023-10-16.
- The final 13-week holdout KPI was excluded from the model likelihood and was not used for knot selection. Holdout media remains available for the required adstock context.
- Geometric adstock, maximum lag eight weeks; Hill saturation; ROI media prior.
- Fixed-budget optimization on the training window only, with configured channel bounds of 70%-130% of historical channel allocation.

### Predictive results

| Evaluation scale | R² | wMAPE |
|---|---:|---:|
| Geo-week temporal holdout (520 cells) | **0.7392** | **21.19%** |
| National temporal holdout (13 weekly totals) | **-0.0295** | **3.59%** |

Training-period R² is 0.7760 geo-week and 0.7734 national. The negative national holdout R² remains visible and must not be masked by the positive geo-week score. The two test R² values use different aggregation units and variance denominators. They are not interchangeable measures of the same predictive target.

The separate exported OLS benchmark on the 520 geo-week holdout rows reports R² 0.6829, MAE 2,527,237, RMSE 3,521,542, MAPE 31.11% and wMAPE 22.89%. It is a transparent predictive benchmark, not a causal comparator or a reason to tune the Meridian model against the final test.

### Prior-aware posterior diagnostic reconciliation

The saved standard artifact was produced before the post-sampling diagnostic-classification correction in [PR #56](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/56). Applying the corrected prior-aware classification to the saved parameter rows does not refit the model or change any sampled value:

- 662 scalar parameter rows in total.
- Six fixed-prior quantities (`slope_m[Channel0..4]` and `slope_om[Organic_channel0]`) are `not_applicable_deterministic_prior`, not stochastic convergence failures.
- 656 stochastic parameters; 655 have defined R-hat.
- Stochastic `tau_g[Geo10]` remains undefined/unassessed. Its prior is stochastic; constant saved draws do not justify relabelling it deterministic.
- Of the 655 assessed stochastic parameters, **252 exceed R-hat 1.01** and **182 exceed 1.05**; maximum R-hat is **1.0715**.
- Bulk ESS minimum / median (656 stochastic scalars): **57.95 / 1,668.65**; tail ESS minimum / median: **93.34 / 1,918.24**.
- Mean MCSE maximum / median: **0.04110 / 0.00742**; MCSE/SD maximum / median across 655 defined ratios: **0.12964 / 0.02412**; direct-ArviZ/summary mismatches: **0**.
- Divergences: **94/4,000 retained draws (2.35%)**, with per-chain counts 28, 22, 18 and 26.

The strict convergence gate is **FAIL**: at least one stochastic R-hat is unassessed, the maximum exceeds 1.01, many assessed parameters exceed 1.01, and divergent transitions are non-zero. The Meridian native health card reports `Status.PASS`; it does not override the strict posterior gate. **Do not describe this fit as converged or statistically approved.**

## 4. Sensitivity analysis: execution complete, evidence eligibility failed

**Source:** [workflow #47414190377](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377), consolidated [artifact #15894617255](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377/artifacts/15894617255).

The seven-scenario standard-profile matrix is terminal and complete:

| Execution status | Count |
|---|---:|
| COMPLETE | **7** |
| PARTIAL | **0** |
| FAILED | **0** |
| NOT_RUN | **0** |
| Decision-evidence eligible | **0/7** |

All seven scenarios completed their execution, but all fail the required convergence/eligibility conditions and have non-zero divergent transitions. Maximum R-hat ranges from 1.0329 to 1.1212; minimum bulk ESS ranges from 23.67 to 75.47. Three scenarios show Meridian native `Status.PASS`, but those native health labels do not meet the independent convergence gate. The matrix is not missing or incomplete: **execution is complete; decision-evidence eligibility is not**. Channel-ranking stability and decision-level robustness conclusions remain withheld.

## 5. Geographic holdout and transportability

**Source:** [geographic review workflow #47529071237](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47529071237), artifact [#15936536943](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47529071237/artifacts/15936536943), also documented in [PR #62](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/62). This is an independent post-fit diagnostic of the retained seed-2026 split: 32 training geographies and 8 held-out geographies over 156 weeks. No Meridian refit was performed.

| Evaluation unit | R² | wMAPE | Interpretation |
|---|---:|---:|---|
| Pooled held-out geo-week cells (1,248 cells) | **0.5508** | **30.43%** | One score over all held-out cells |
| National weekly totals (156 weeks) | **-2.6615** | **20.46%** | A separate score over weekly sums |

All **eight** held-out geographies have negative individual within-geography R² and positive overprediction bias. The pooled geo-week R² centres all 1,248 cells on a single held-out-cohort mean; each individual geography R² centres its own 156-week series; the national R² evaluates 156 weekly sums. The pooled score is not the average of the eight individual scores, and a positive pooled result does not negate the negative individual scores.

The held-out geographies show approximately 20.09% positive mean prediction bias. These results do **not** establish geographic transportability, either to other simulated splits or to real markets. The bootstrap uses only eight geography clusters and produces uncertain sensitivity ranges, not precise population-of-markets coverage.

## 6. Causal falsification and negative controls

**Source:** [falsification output within workflow #47414190377](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47414190377), artifact #15894617255; see [docs/FALSIFICATION_TESTS.md](../docs/FALSIFICATION_TESTS.md) and [causal falsification review](CAUSAL_FALSIFICATION_REVIEW.md).

- Future-media lead joint Wald test: **χ² = 35.83**, 15 df, **p ≈ 0.00187**.
- No individual channel survives Benjamini–Hochberg correction.
- Circular-shift placebo: empirical **p ≈ 0.6088** over 500 repetitions (seed 2026).

The future-media lead result is a diagnostic warning compatible with reverse targeting, demand anticipation or omitted temporal confounding; it is not proof of reverse causality. The non-significant circular-shift placebo does not establish causal validity or rule out confounding. Both analyses exclude the final 13-week holdout.

## 7. Data, experiment and allocation limitations

- The model uses Google's public **simulated** geo-level panel. The geographies are not identified as real markets and the currency-like scale must not be presented as real advertiser spend or revenue.
- No genuine advertiser experiment, geo-lift, conversion-lift or randomized incrementality records were supplied.
- Experiment/calibration evidence remains **`NO_EXPERIMENTS_AVAILABLE`**. No experimental calibration or real-world campaign result is claimed.
- ROI, mROI, contribution, response curves and budget allocations are conditional on a model that fails strict convergence. They are not validated causal returns or approved recommendations.
- The allocation assessment remains `review_required`; no champion model, channel ranking or live budget change is approved.

## 8. Software, CI and reproducibility evidence

| Check | Evidence | Result |
|---|---|---|
| PR #60 exact-head CI | [run #47550834531](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47550834531) | Success on Python 3.11 and 3.12 on final PR head `c50240fbad1bd94ada2e0cd475017f69baedc154` |
| PR #60 exact-head release packaging | [run #47550834399](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47550834399) | Success on Python 3.11 and 3.12 on final PR head `c50240fbad1bd94ada2e0cd475017f69baedc154` |
| PR #60 experiment-calibration validation | [run #47550834446](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47550834446) | Success on Python 3.11 and 3.12 on final PR head `c50240fbad1bd94ada2e0cd475017f69baedc154` |
| PR #61 exact-head CI | [run #47552069652](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47552069652) | Success on Python 3.11 and 3.12 on validated head `cb3995e5ef8ee17ed498a9f9d9ca46c5a6667675`; saved-AKS restoration passed |
| PR #61 exact-head release packaging | [run #47552069667](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47552069667) | Success on Python 3.11 and 3.12 on validated head `cb3995e5ef8ee17ed498a9f9d9ca46c5a6667675` |
| PR #61 exact-head clean-clone and saved-evidence review | [run #47552069664](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47552069664), [artifact #15946616460](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47552069664/artifacts/15946616460) | Success on head `cb3995e5ef8ee17ed498a9f9d9ca46c5a6667675`; manifest `PASS`, `errors=[]`; archive SHA-256 `708215a30154731fe4bc650ce890078cb56d6c671110892d6309cf01288faa00` |
| Saved-posterior restoration | [PR #65 / run #47542460150](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47542460150), [artifact #15942610117](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47542460150/artifacts/15942610117) | Pass; retained posterior restored without MCMC or posterior resampling; strict convergence gate remains FAIL |

The post-rebase clean-clone bundle from run #47551439733 / artifact #15945289288 records `reproduction_status=PASS` and `errors=[]`, consumes the current primary AKS run #47525444481 / artifact #15935818860 with its matching digest, and completes integrated JSON/HTML status reconciliation. Both Python 3.11 and 3.12 clean-room jobs passed their deterministic data, OLS and identifiability checks. The review job also completed saved-AKS diagnostic recomputation, evidence aggregation, report generation, provenance verification and artifact upload. These engineering and evidence-processing checks do **not** run new Meridian MCMC or prove convergence.

PR #56 (prior-aware diagnostic exporter), PR #60 (merge `93b690b84ccd5c9ccce4fb03fb0774e3b9d3de07`), PR #61 (merge `5a1b72689f6f7c1644f1c6afc16edc2d30bff2f2`) and PR #65 (saved-posterior restoration verification) are merged. Final `main` is `5a1b72689f6f7c1644f1c6afc16edc2d30bff2f2`. PR #62 and PR #63 remain closed and unmerged; PR #62's saved artifact is supplementary post-fit evidence, not a release dependency. There are no open PR dependencies. The version tag/release is not yet published.

## 9. Stakeholder HTML currency

The latest merged-main saved-evidence bundle is [run #47552069664 / artifact #15946616460](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47552069664/artifacts/15946616460), archive SHA-256 `708215a30154731fe4bc650ce890078cb56d6c671110892d6309cf01288faa00`. It completed on validated PR #61 head `cb3995e5ef8ee17ed498a9f9d9ca46c5a6667675`. Both clean-room Python jobs passed; the integrated review downloaded and verified all retained source evidence, recomputed diagnostics from the saved AKS posterior without a refit, rebuilt the JSON/HTML, reconciled provenance and uploaded the bundle. The integrated manifest reports `reproduction_status=PASS` and `errors=[]`. This is the final current stakeholder bundle.

**The final stakeholder HTML (merged-main artifact #15946616460) presents:** primary temporal AKS geo-week R² 0.7392 / wMAPE 21.19% and national R² -0.0295 / wMAPE 3.59%; primary run #47525444481, artifact #15935818860 and its SHA-256; sensitivity execution COMPLETE (7/7) with 0/7 decision-evidence eligible and ranking stability withheld; matched cross-scenario lineage; falsification values; portfolio/software COMPLETE (release candidate; not yet tagged) separately from campaign-use NOT_APPROVED; six deterministic-prior scalar parameters NOT_APPLICABLE and stochastic `tau_g[Geo10]` unassessed; and the supplementary 32/8 post-fit geographic transportability review from run #47529071237 / artifact #15936536943. It renders all eight individual held-out geography rows with negative R² and overprediction, plus the distinct pooled geo-week R² 0.5508 / wMAPE 30.43% and national R² -2.6615 / wMAPE 20.46%. The merged-main clean-clone workflow #47552069664 rebuilt the saved-evidence bundle from the same retained source artifacts. This geographic review remains supplementary and distinct from the 13-week temporal AKS holdout; it does not prove transportability to real markets.

**One minor presentation note remains:** the renderer still emits an empty-state message for the optional native `geo_level_metrics.csv` export (`missing, empty or unreadable`) while the separate PR #62 post-fit per-geography table contains all eight geographies. The native export was not supplied; the supplementary geography rows are present. The wording should identify the native export as optional rather than imply that the geographic assessment is missing. The HTML is generated from saved evidence and is retained in the workflow artifact, not tracked in the repository. No new Meridian sampling, MCMC or posterior resampling is needed.

The earlier HTML in artifact #15936993978 is historical and used the superseded #471534 primary model. The latest merged-main bundle is artifact #15946616460; integrated review remains BLOCKED / governance NOT_READY / campaign-use NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS.

## 10. Acceptance checklist

| Requirement | Status | Evidence / limitation |
|---|---|---|
| Data validation and pinned-panel provenance | PASS | Source blob and canonical fingerprint recorded in current standard and sensitivity evidence |
| OLS benchmark | PASS | Reproduced in current AKS evidence and merged-main clean-clone workflow #47552069664 |
| Standard Meridian AKS candidate execution | COMPLETE | Run #47525444481, artifact #15935818860; 62 training-only knots |
| Standard candidate strict convergence | FAIL | 1 stochastic R-hat unassessed; 252/655 assessed stochastic R-hat >1.01; max 1.0715; 94 divergences |
| Temporal predictive performance | MIXED / WARNING | Geo-week R² 0.7392; national R² -0.0295 |
| Seven-scenario sensitivity execution | COMPLETE | 7 COMPLETE, 0 PARTIAL, 0 FAILED, 0 NOT_RUN |
| Sensitivity decision-evidence eligibility | FAIL | 0/7 eligible; ranking stability withheld |
| Geographic transportability | WARNING / NOT ESTABLISHED | Eight individual geographies negative R²; national R² -2.6615 |
| Causal falsification review | WARNING | Lead p=0.00187; no individual channel survives BH; placebo p=0.6088 |
| Genuine experiment calibration | NOT AVAILABLE | `NO_EXPERIMENTS_AVAILABLE` |
| Documentation PR #60 CI | PASS | Final PR head `c50240fb...`, run #47550834531, Python 3.11/3.12; saved-AKS verification passed |
| Documentation PR #60 packaging | PASS | Final PR head `c50240fb...`, run #47550834399, Python 3.11/3.12 |
| Documentation PR #60 calibration validation | PASS | Final PR head `c50240fb...`, run #47550834446, Python 3.11/3.12 |
| PR #61 exact-head CI | PASS | Validated head `cb3995e...`, run #47552069652, Python 3.11/3.12 |
| PR #61 exact-head packaging | PASS | Validated head `cb3995e...`, run #47552069667, Python 3.11/3.12 |
| PR #61 exact-head clean-clone/report bundle | PASS | Validated head `cb3995e...`, run #47552069664 / artifact #15946616460; manifest PASS, errors=[] |
| Saved-posterior restoration | PASS | PR #65 / run #47542460150 / artifact #15942610117; no MCMC or resampling; strict gate remains FAIL |
| PR #61 integration | MERGED | Merge commit `5a1b72689f6f7c1644f1c6afc16edc2d30bff2f2`; main-branch checks passed on final SHA |
| Current stakeholder HTML bundle | GENERATED / MINOR LABEL NOTE | Merged-main bundle #47552069664 / artifact #15946616460; optional native geo CSV empty-state wording remains a presentation-only issue |
| Portfolio/software status | `COMPLETE` | Release candidate; engineering, tests, documentation and reproducibility checks have passed; not yet tagged/released |
| Statistical/campaign-use status | `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS` | Strict convergence failure, predictive/geographic limits, no experiment evidence |

## 11. Required handoffs and remaining evidence

1. Account 1: optionally relabel the empty-state warning for the absent native `geo_level_metrics.csv` as an optional native export not supplied, or suppress it when the supplementary PR #62 table is present. This is a presentation-only refinement; the eight supplementary geography rows are already retained.
2. Preserve PR #56's distinction between six deterministic-prior N/A values and stochastic `tau_g[Geo10]` unassessed; do not modify model sampling or loosen the strict convergence gate as part of release closeout.
3. PR #60 and PR #61 are merged. Final main CI #47552851162 and packaging #47552851110 passed on `5a1b726...`. The remaining release blockers are recording independent Account 3/Account 4 review and creating the `v1.0.0` tag/GitHub Release.
4. Obtain genuine, documented geo-lift, conversion-lift or randomized incrementality evidence before claiming experimental calibration or using this simulated analysis to support real campaign decisions.

No new model fit, MCMC execution, sensitivity run, geographic refit or optimizer change is part of this closeout. The two statuses are separate and must remain separate in every report. Promote portfolio/software to `RELEASED_WITH_DOCUMENTED_LIMITATIONS` only after independent final review is recorded and the `v1.0.0` tag/GitHub Release is actually created. Statistical/campaign-use status remains `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS` regardless of software release.
