# Research and framework register

## Primary methodology sources

| Source | Date | Methodological contribution | Limitation / caution | Application |
|---|---|---|---|---|
| Jin, Wang, Sun, Chan & Koehler, [Bayesian Methods for Media Mix Modeling with Carryover and Shape Effects](https://research.google/pubs/bayesian-methods-for-media-mix-modeling-with-carryover-and-shape-effects/) | 2017 | Bayesian MMM with flexible functional forms for ad carryover and diminishing-return shape; ROAS and marginal ROAS calculated from posterior samples | The paper reports that priors can influence estimates in small samples and optimal media mixes may have high variance | Bayesian model, internal adstock/Hill effects, posterior intervals and prior-sensitivity caveats |
| Sun, Wang, Jin, Chan & Koehler, [Geo-level Bayesian Hierarchical Media Mix Modeling](https://research.google/pubs/geo-level-bayesian-hierarchical-media-mix-modeling/) | 2017 | Geo-level hierarchical model uses sub-national variation and partial pooling; reports tighter credible intervals than national aggregation in studied settings | Benefits require meaningful geo variation and coverage; missing geo media series can deteriorate estimates | Preserve the 40 geo-week panel; do not aggregate to one national series before fitting |
| Gelman & Rubin, [Inference from Iterative Simulation Using Multiple Sequences](https://doi.org/10.1214/ss/1177011136) | 1992 | Potential scale-reduction diagnostic for comparing MCMC chains | R-hat does not validate model specification, identification or business interpretation | Multiple chains and Meridian convergence diagnostics |

## Framework review

### Google Meridian — selected

Official resources: [documentation](https://developers.google.com/meridian/), [model specification](https://developers.google.com/meridian/docs/advanced-modeling/model-spec), [data requirements](https://developers.google.com/meridian/docs/pre-modeling/collect-data), [diagnostics](https://developers.google.com/meridian/docs/user-guide/model-diagnostics), [causal methodology](https://developers.google.com/meridian/docs/causal-inference/about-mmm-causal-inference-methodology).

Meridian is selected because the dataset is a geo-level weekly panel. The framework provides hierarchical Bayesian MMM, adstock and saturation, ROI-style priors, holdout dates, model health, response curves and constrained allocation in one supported implementation.

### PyMC-Marketing — evaluated, not installed

Official resources: [MMM API](https://www.pymc-marketing.io/en/stable/api/generated/pymc_marketing.mmm.mmm.MMM.html), [quickstart](https://www.pymc-marketing.io/en/latest/notebooks/mmm/mmm_quickstart.html).

PyMC-Marketing offers flexible Bayesian modelling, custom adstock/saturation functions, time-varying effects, multidimensional panels and lift-test measurements. It is a credible alternative, but implementing it alongside Meridian would duplicate the primary MMM and dilute review effort.

### Meta Robyn — evaluated, not installed

Official resource: [Robyn](https://facebookexperimental.github.io/Robyn/).

Robyn uses regularized regression, evolutionary hyperparameter search, time-series decomposition and a constrained budget allocator. It is a useful contrasting methodology for wide media feature sets and automated candidate search. It is not selected because this project prioritizes Bayesian geo-level estimation and posterior uncertainty.

## Engineering technologies added for this project

| Technology | Official source | Project role | Why it is not decorative |
|---|---|---|---|
| Polars 2.2.0 | [Documentation](https://docs.pola.rs/) | Lazy CSV scan, date typing, geo-week ordering and Parquet cache | Adds columnar ETL distinct from pandas-centric existing project code |
| DuckDB 2.0.1 | [Python API](https://duckdb.org/docs/stable/clients/python/overview) | SQL-based data-quality checks | Demonstrates SQL analytics on local data without a separately deployed DB service |

Versions are pinned so updates in the release train do not silently change the reproducibility baseline.
