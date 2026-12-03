# Model card

## Identity

- Name: MMM Decision Lab — Meridian geo-level MMM
- Purpose: educational assessment of marketing effectiveness and budget-allocation methodology
- Framework: Google Meridian 2.2.2
- Data: Google Meridian simulated geo-level dataset; immutable source identity is documented in DATA_PROVENANCE.md
- Target: weekly conversions, with revenue per conversion for revenue-based return metrics
- Intended audience: portfolio reviewers and technical interviewers

## Intended use

Demonstrate data preparation, geo-level Bayesian MMM, media carryover and saturation, model diagnostics, channel contribution, ROI/ROAS, response curves and constrained scenario optimization.

## Unsupported use

- Do not describe outputs as American Express analysis or real campaign findings.
- Do not use the outputs to set a real advertiser's budget.
- Do not treat posterior mean ROI as guaranteed causal return.
- Do not treat smoke-profile sampling or a CI pass as a converged or approved model.
- Do not claim experimental calibration or causal validation.

## Inputs

40 simulated geographies × 156 weekly periods. Five paid-media channels with spend and impressions; one organic-media impressions series; conversions; revenue per conversion; population; two controls; one promotion treatment.

## Model design

Geo-level hierarchical Bayesian model with ROI media prior type, geometric adstock (maximum lag eight weeks), Hill saturation and a common final 13-week holdout. Standard sampling profile: four chains, 1,000 adaptation, 500 burn-in and 1,000 retained draws per chain.

## Diagnostics required before interpretation

- Overall and per-parameter convergence, R-hat and divergence behavior.
- Meridian model-health checks and Bayesian posterior predictive assessment.
- Predictive accuracy on train and held-out time periods.
- Prior/posterior comparisons for channel ROI.
- Channel contribution, ROI/mROI credible intervals and response-curve shape.
- Sensitivity to priors, lag choices, controls and channel aggregation.
- Feasible optimizer range versus observed spend support.

## Data and performance caveats

The source is simulated, not a real campaign dataset. There is no lift-test calibration evidence. Geographic interference, channel confounding, media allocation endogeneity and omitted controls cannot be fully assessed. The project does not claim production readiness, model approval or validated causal effects.

## Review status

A complete code path is not equivalent to model-use approval. Actual model output, health status, posterior diagnostics and optimizer outputs must be generated and inspected for the specific run being discussed.
