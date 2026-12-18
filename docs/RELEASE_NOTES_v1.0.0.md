# MMM Decision Lab v1.0.0 — Release notes

Release type: GitHub source release for an educational portfolio project  
Release status: Candidate prepared; independent review and publication remain pending  
Repository: sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION)  
Implementation baseline verified before the documentation-only PR #69: `37185c71da6e791ada0999d2d97441a966257b9e`

## What is included

MMM Decision Lab is a reproducible, research-informed geo-level Marketing Mix Modelling (MMM) workflow built around Google Meridian 2.2.2 and Google's public simulated geo-level panel.

The project demonstrates:

- Immutable panel provenance, schema and data-quality checks.
- A chronological fixed-effects OLS benchmark.
- A four-chain Bayesian MMM workflow with documented adstock, saturation, priors and training-only time-effect knot selection.
- Separate temporal and geographic holdouts.
- Posterior convergence, identifiability, sensitivity and falsification reviews.
- Channel contribution, ROI/mROI uncertainty, response-curve and constrained budget-allocation reporting.
- Fail-closed governance and a self-contained stakeholder HTML report.
- Reproducible CLI, tests, packaging and clean-room checks on Python 3.11 and 3.12.

The workflow-name repair and sampling guard in PR #68 ensure the final release-only workflow maintenance does not accidentally launch the seven-scenario sensitivity matrix. Deliberate sensitivity execution remains an explicit manual action.

## Verification record

| Area | Evidence | Result |
|---|---|---|
| Main-commit CI | Run #47557985949 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47557985949) on `37185c71da6e791ada0999d2d97441a966257b9e` | Passed on Python 3.11 and 3.12 |
| PR #68 exact-head CI and saved-posterior verification | Run #47557790733 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47557790733) on `0a8f4c9ab8a77c9bf02b1db678c9b1f47a0cc294` | Passed; the retained AKS artifact was restored and diagnostics regenerated without MCMC |
| Distribution packaging | PR #67 run #47556926065 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926065) | Wheel and source distribution built, installed and smoke-tested on Python 3.11 and 3.12 |
| Clean-room and integrated evidence review | PR #67 run #47556926108 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926108) | Both clean-room Python matrices, saved-posterior diagnostics, integrated review and provenance reconciliation passed |
| Stakeholder evidence bundle | Artifact #15948840093 (Link: Link: https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47556926108/artifacts/15948840093) | SHA-256 `b664e95c5b825c18f17e4c2e43e568f7bb74b59e2b0554d4b2af86b291f92f26` |

The report artifact was built by the full PR #67 review workflow. The later PR #68 changed workflow display names and guarded the sensitivity workflow trigger; it did not change the reporting implementation or model evidence. The package source was not modified by PR #68.

## Statistical findings and limitations

This is a software and methodology demonstration, not an approved campaign measurement system.

- Posterior convergence: FAIL. The strict posterior gate remains failed. Six deterministic-prior scalars are not applicable to stochastic convergence metrics; one stochastic scalar, `tau_g[Geo10]`, remains unassessed. Of 655 assessed stochastic R-hat values, 252 exceed 1.01 and the maximum is 1.0715347. There are 94 divergent transitions among 4,000 retained draws (2.35%).
- Temporal prediction is aggregation-dependent. Geo-week holdout R² is 0.7392 with wMAPE 21.19%; national holdout R² is -0.0295 with wMAPE 3.59%. These results answer different aggregation questions and should not be conflated.
- Sensitivity execution is not evidence approval. All seven scenarios executed, but 0/7 are eligible as decision evidence. Channel-ranking stability is withheld.
- Geographic transportability is not established. In the separate 32/8 post-fit geography assessment, all eight held-out geographies have negative individual R². The result does not establish external-market transportability.
- Falsification remains a warning. The future-media lead omnibus test is significant (χ²=35.83, 15 df, p≈0.00187), while no individual channel survives Benjamini–Hochberg correction. The circular-shift placebo empirical p-value is approximately 0.6088. Neither result proves reverse causality or causal validity.
- Experiment evidence is absent. The evidence state remains `NO_EXPERIMENTS_AVAILABLE`; no genuine geo-lift, conversion-lift or randomized incrementality study was supplied.
- ROI, mROI and budget outputs are model-conditional. They are retained for transparent inspection, not approved as causal returns, channel rankings or budget recommendations.

Campaign-use disposition: `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`. Do not use this model to set, shift or justify real campaign budgets.

## Installation and reproducibility

From a clean clone, use the documented project extras:

```bash
python -m pip install -e ".[mmm,dev]"
```

Run the repository's documented CLI and verification commands from the README and reproducibility runbook. The build artifacts in the Actions packaging run are verification outputs; this project has not been published to PyPI.

## Publication checklist

- [ ] Independent final review recorded on the release candidate.
- [ ] Create the annotated `v1.0.0` tag on the final reviewed `main` commit.
- [ ] Publish the GitHub Release using this document as the release description.
- [ ] Only after tag and release publication, change the portfolio/software label to `RELEASED_WITH_DOCUMENTED_LIMITATIONS`.

As of this document's preparation, no `v1.0.0` tag or GitHub Release exists and no independent PR review is recorded. This file is prepared release documentation, not evidence that publication has occurred.
