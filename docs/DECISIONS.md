# Architecture decisions

## ADR-001 — Use Google Meridian as the single primary MMM

**Decision:** use Google Meridian 2.2.2; do not implement a competing PyMC-Marketing or Robyn model in the same repository.

**Reason:** the simulated dataset is a balanced geo-week panel and Meridian directly supports geo-level hierarchical Bayesian MMM, ROI prior type, holdout dates, geometric/binomial adstock, Hill saturation, diagnostics, response curves and constrained optimization.

**Trade-off:** Meridian is compute-heavy; full MCMC is excluded from fast CI and requires Python 3.11/3.12 plus suitable compute. PyMC-Marketing and Meta Robyn are documented alternatives only.

## ADR-002 — Keep the geo-week panel and use a chronological holdout

**Decision:** retain all 40 geographies and weekly ordering; reserve the last 13 weeks as a common holdout.

**Reason:** geo-level variation is a key motivation in the cited Google research. A time-aware holdout is appropriate for weekly outcomes; random row splitting is not used.

**Trade-off:** the final evaluation window is relatively short; the selected dataset is simulated and does not establish real-world validity.

## ADR-003 — Use Polars and DuckDB for distinct data responsibilities

**Decision:** Polars handles lazy CSV preparation and Parquet staging; DuckDB executes SQL-based data-quality checks.

**Reason:** these tools are not present in the package manifests inspected in the other portfolio repositories, and they add relevant columnar ETL and analytical SQL capabilities.

**Trade-off:** Meridian and statsmodels consume Pandas, so one explicit conversion boundary remains. This adds dependencies but avoids introducing a separately deployed database or distributed compute cluster.

## ADR-004 — Benchmark with fixed-effects OLS, not a second MMM

**Decision:** use statsmodels OLS as a transparent predictive comparator with a final-period holdout. Model conversions per 1,000 residents against channel spend per 1,000 residents, controls, seasonal terms, trend and geography fixed effects.

**Reason:** a simple baseline helps explain the value and limits of the more complex MMM.

**Trade-off:** it does not estimate adstock, saturation or causal media response.

## ADR-005 — Constrain the optimizer around observed spend

**Decision:** fixed historical total budget; each paid channel constrained to ±30% of its historical allocation.

**Reason:** reduce broad extrapolation and make the feasible region explicit.

**Trade-off:** the constraint does not prove empirical support at every feasible point. Review historical spend distributions and posterior uncertainty.

## ADR-006 — Do not claim experimental calibration

**Decision:** no lift-test calibration is configured.

**Reason:** the selected source contains no experiment dataset or defensible calibration inputs.

**Trade-off:** causal interpretation remains conditional on observational assumptions; genuine experiment triangulation is future work.
