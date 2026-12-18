# Causal assumptions, identification and limitations

Marketing Mix Models use observational panel/time-series data to estimate the contribution of marketing activity. A predictive model that reproduces the KPI is not automatically an identified causal model.

## Assumptions to challenge

| Topic | Why it matters | What this project can establish |
|---|---|---|
| Conditional exchangeability | Conditional on controls and model structure, media exposure must not share unmeasured causes with the KPI | Not established from this simulated data |
| Confounding | Pricing, promotions, competitor activity, seasonality, macro conditions and demand may move with media | Only supplied controls and promotion are present; important confounders may be absent |
| Media allocation endogeneity | Marketers may raise spend when demand is forecast to be high or weak | No randomized spend assignment or complete allocation policy is supplied |
| Mediators | Downstream variables can absorb or distort part of a media effect if controlled | No full causal graph or timing metadata is supplied |
| Geographic interference | Media in one geography may affect neighboring geographies | Cross-geo spillovers are not measured |
| Collinearity and identifiability | Correlated channels can make attribution weakly identified | Must be assessed through correlations, posterior intervals and sensitivity |
| Prior sensitivity | Sparse or weakly varying channels can be prior-dominated | Meridian prior/posterior diagnostics are generated; sensitivity still requires interpretation |
| Functional-form risk | Wrong lag, saturation, trend or seasonality can change allocation | One geometric-adstock/Hill specification is fitted; competing specifications are not claimed tested |
| Extrapolation | Optimizer may allocate into spend ranges without historical support | Default ±30% constraints reduce but do not remove this risk |
| Experimental calibration | Lift tests can anchor response estimates | No lift-test evidence is supplied; calibration is not claimed |

## Interpretation ladder

1. Prediction: ability to predict held-out observed KPI values.
2. Association: conditional relationships within the fitted specification.
3. Model-estimated incremental contribution: output under the model's counterfactual construction and priors.
4. Causal effect: requires defensible identification assumptions, diagnostics and preferably triangulation with experiments or credible quasi-experimental evidence.

The repository reports these separately and does not use a high R-squared as proof of causality.

## Experimentation and calibration

No geo-lift, conversion-lift or randomized experiment data accompanies the selected dataset. Do not invent an experiment, calibration adjustment or observed lift. A future extension may import genuine experiment summaries with documented treatment/control design, outcome, uncertainty, time window and geography mapping, then configure Meridian calibration. It must not insert fabricated inputs.

## Limitations

- The dataset is simulated; its data-generating process is not a substitute for real campaign operations.
- No campaign objective, attribution window, media taxonomy or currency definition is supplied.
- Controls are limited and do not constitute a complete confounder set.
- A 40-geography weekly panel cannot demonstrate deployment, governance or measurement quality in a live advertising environment.
- The model does not prove incremental effects, budget lift or business outcomes for any real advertiser.


## Independent falsification review findings (5 December 2026)

The training-only lead regression remains a warning, not a causal diagnosis: `Wald chi-square(15)=35.8313, p=0.00186959`; no channel passes the five-test BH adjustment. The circular-shift placebo remains `p=0.6087824` (500 replications). A conventional finite-cluster F-reference approximation gives omnibus `p=0.01476`, still below 0.05; this is not a wild-cluster bootstrap.

| Candidate mechanism | Panel evidence | What remains unknown | Assessment |
|---|---|---|---|
| Reverse targeting | Joint future-media lead association is significant | No spend decision timestamps, policy, demand-nowcast or allocation logs | Compatible, not established |
| Demand anticipation | Monthly spend patterns are strong and channel-specific | No budget forecasts, demand vintages, campaign calendars or planned-event metadata | Compatible, not established |
| Omitted temporal confounding | Only competitor sales, sentiment and promotion supplement geo/week FE | No local prices, availability, distribution, geo-time macro/demand or complete causal graph | Cannot be excluded |
| Cross-channel allocation | Two-way-demeaned spend correlations range 0.133-0.347; omnibus is significant | No cross-channel budget constraint, substitution or campaign coordination records | Possible contributor, not established |
| Measurement/timing | Weekly aggregation cannot determine order within a week | No delivery timestamps, campaign flights, reporting-delay metadata | Cannot be resolved |

The monthly spend profiles are descriptive: common calendar-week shocks are already absorbed by the lead model's calendar-week fixed effects. Geography-specific schedules or local seasonal demand could remain. Raw within-geography current-KPI/future-spend correlations are near zero and mixed in sign; they are not the multivariate adjusted test.

The source panel is simulated. These diagnostics cannot show which mechanism generated the association, prove conditional exchangeability, or establish real advertising effectiveness. For interpretation, see the full review (Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/blob/main/reports/CAUSAL_FALSIFICATION_REVIEW.md). Keep `NO_EXPERIMENTS_AVAILABLE` and `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`.
