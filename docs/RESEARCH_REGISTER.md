# Research and framework register

## Primary methodology sources

| Source | Date | Methodological contribution | Limitation / caution | Application |
|---|---|---|---|---|
| Jin, Wang, Sun, Chan & Koehler, Bayesian Methods for Media Mix Modeling with Carryover and Shape Effects (Link: Link: https://research.google/pubs/bayesian-methods-for-media-mix-modeling-with-carryover-and-shape-effects/) | 2017 | Bayesian MMM with flexible functional forms for ad carryover and diminishing-return shape; ROAS and marginal ROAS calculated from posterior samples | The paper reports that priors can influence estimates in small samples and optimal media mixes may have high variance | Bayesian model, internal adstock/Hill effects, posterior intervals and prior-sensitivity caveats |
| Sun, Wang, Jin, Chan & Koehler, Geo-level Bayesian Hierarchical Media Mix Modeling (Link: Link: https://research.google/pubs/geo-level-bayesian-hierarchical-media-mix-modeling/) | 2017 | Geo-level hierarchical model uses sub-national variation and partial pooling; reports tighter credible intervals than national aggregation in studied settings | Benefits require meaningful geo variation and coverage; missing geo media series can deteriorate estimates | Preserve the 40 geo-week panel; do not aggregate to one national series before fitting |
| Gelman & Rubin, Inference from Iterative Simulation Using Multiple Sequences (Link: Link: https://doi.org/10.1214/ss/1177011136) | 1992 | Potential scale-reduction diagnostic for comparing MCMC chains | R-hat does not validate model specification, identification or business interpretation | Multiple chains and Meridian convergence diagnostics |

## Framework review

### Google Meridian: selected

Official resources: documentation (Link: Link: https://developers.google.com/meridian/), model specification (Link: Link: https://developers.google.com/meridian/docs/advanced-modeling/model-spec), data requirements (Link: Link: https://developers.google.com/meridian/docs/pre-modeling/collect-data), diagnostics (Link: Link: https://developers.google.com/meridian/docs/user-guide/model-diagnostics), causal methodology (Link: Link: https://developers.google.com/meridian/docs/causal-inference/about-mmm-causal-inference-methodology).

Meridian is selected because the dataset is a geo-level weekly panel. The framework provides hierarchical Bayesian MMM, adstock and saturation, ROI-style priors, holdout dates, model health, response curves and constrained allocation in one supported implementation.

### PyMC-Marketing: evaluated, not installed

Official resources: MMM API (Link: Link: https://www.pymc-marketing.io/en/stable/api/generated/pymc_marketing.mmm.mmm.MMM.html), quickstart (Link: Link: https://www.pymc-marketing.io/en/latest/notebooks/mmm/mmm_quickstart.html).

PyMC-Marketing offers flexible Bayesian modelling, custom adstock/saturation functions, time-varying effects, multidimensional panels and lift-test measurements. It is a credible alternative, but implementing it alongside Meridian would duplicate the primary MMM and dilute review effort.

### Meta Robyn: evaluated, not installed

Official resource: Robyn (Link: Link: https://facebookexperimental.github.io/Robyn/).

Robyn uses regularized regression, evolutionary hyperparameter search, time-series decomposition and a constrained budget allocator. It is a useful contrasting methodology for wide media feature sets and automated candidate search. It is not selected because this project prioritizes Bayesian geo-level estimation and posterior uncertainty.

## Engineering technologies added for this project

| Technology | Official source | How it is used | Why it is not decorative |
|---|---|---|---|
| Polars 2.2.0 | Documentation (Link: Link: https://docs.pola.rs/) | Lazy CSV scan, date typing, geo-week ordering and Parquet cache | Adds columnar ETL distinct from pandas-centric existing project code |
| DuckDB 2.0.1 | Python API (Link: Link: https://duckdb.org/docs/stable/clients/python/overview) | SQL-based data-quality checks | Demonstrates SQL analytics on local data without a separately deployed DB service |

Versions are pinned so updates in the release train do not silently change the reproducibility baseline.


## Causal falsification and panel-inference review (5 December 2026)

| Source | Date | Methodological contribution | Limitation / caution | Application |
|---|---|---|---|---|
| Lipsitch, Tchetgen Tchetgen & Cohen, Negative controls: a tool for detecting confounding and bias in observational studies (Link: Link: https://doi.org/10.1097/EDE.0b013e3181d61eeb) | 2010 | Defines negative-control exposure/outcome logic as a way to detect some confounding and bias when the control shares relevant bias structure but is not causally affected through the exposure pathway | A non-significant placebo is not a generic proof of no confounding; negative-control validity requires substantive assumptions | Interpret future-media leads and circular shifts narrowly; do not treat the null shift result as causal clearance |
| Cameron & Miller, A Practitioner's Guide to Cluster-Robust Inference (Link: Link: https://doi.org/10.3368/jhr.50.2.317) | 2015 | Explains clustered covariance, fixed-effect settings and finite-cluster inference concerns | Cluster-robust asymptotics depend on cluster count and design; cluster correction alone is not a universal finite-sample guarantee | The lead model clusters on 40 geographies; retain finite-cluster caution for 15 restrictions |
| Cameron, Gelbach & Miller, Bootstrap-Based Improvements for Inference with Clustered Errors (Link: Link: https://doi.org/10.1162/rest.90.3.414) | 2008 | Develops cluster bootstrap-t refinements for inference with grouped errors | Bootstrap validity and implementation depend on the design and resampling scheme | Motivates a pre-registered wild-cluster-bootstrap sensitivity as future work, not an after-the-fact replacement |
| Bertrand, Duflo & Mullainathan, How Much Should We Trust Differences-in-Differences Estimates? (Link: Link: https://doi.org/10.1162/003355304772839588) | 2004 | Demonstrates that serial correlation can materially distort panel inference | Their policy-panel design is not the same as this simulated MMM panel | Supports explicit review of temporal dependence and weekly aggregation |
| Wooldridge, Econometric Analysis of Cross Section and Panel Data (2nd ed.) (Link: Link: https://mitpress.mit.edu/9780262232586/econometric-analysis-of-cross-section-and-panel-data/) | 2010 | Authoritative treatment of panel data, dynamics, endogeneity and identification assumptions | General reference; not a validation of this dataset | Frames reverse targeting, omitted time-varying confounding and panel variation |
| Google Meridian, About MMM as a causal inference methodology (Link: Link: https://developers.google.com/meridian/docs/causal-inference/about-mmm-causal-inference-methodology) and Causal graph (Link: Link: https://developers.google.com/meridian/docs/causal-inference/causal-graph) | Current documentation | Clarifies conditional exchangeability, backdoor control selection, mediators and why observational fit is not a causal test | Framework guidance does not establish the assumptions for a particular application | Establishes why the observed diagnostics cannot prove causal validity or invalidity |
