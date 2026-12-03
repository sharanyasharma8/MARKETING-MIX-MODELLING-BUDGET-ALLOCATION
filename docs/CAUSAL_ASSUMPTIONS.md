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
- A 40-geo weekly panel cannot demonstrate deployment, governance or measurement quality in a real US portfolio.
- The model does not prove incremental effects, budget lift or business outcomes for American Express or another advertiser.
