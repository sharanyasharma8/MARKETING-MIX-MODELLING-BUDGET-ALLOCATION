# Posterior-aware budget-allocation robustness

## Purpose and decision boundary

`python -m mmm_decision_lab.posterior_allocation` reloads an existing Google Meridian 2.2.2 serialized model and evaluates its saved posterior across a training-period fixed-budget response grid. It does not fit a model, sample a new posterior, alter the Meridian model, or modify the native budget-optimizer implementation.

The assessment answers a narrower question than campaign optimization: how sensitive is Meridian's model-conditional fixed-budget allocation to posterior uncertainty and to channel bounds of ±15%, ±30% and ±50%? The source dataset is simulated. Outputs are not realized revenue, causal lift, external experimental validation, or campaign recommendations. The project status remains `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`.

## Meridian 2.2.2 semantics

The normal Meridian optimization path creates a spend grid and a posterior-mean incremental-outcome grid, then `OptimizationGrid.optimize` runs the native discrete hill-climbing optimizer. The regular grid outcome is an average over chain and draw dimensions; it is not a distribution of optimized allocations.

This module uses the saved `meridian_model.binpb` posterior and evaluates `Analyzer.incremental_outcome` at each native grid point while retaining the four chains and all 1,000 draws per chain. It checks that the average of these draw-level response values reconciles to Meridian's original posterior-mean optimizer grid. It then applies Meridian's own `OptimizationGrid.optimize` method separately to every posterior draw and each constraint scenario. Those channel spend distributions are genuine draw-wise native-grid optimization outputs.

The module also evaluates fixed candidate allocations (historical spend and the archived posterior-mean optimizer proposal) on the same posterior draw response curves. Those are **fixed-allocation posterior evaluations**, not posterior distributions of optimized allocations. A fixed candidate outside the response-grid range is not extrapolated; it is marked `NOT_ASSESSED`.

## Objective, ROI and marginal ROI

The objective is the sum of paid-channel incremental revenue over the training time window, using the model's default revenue scale and the native optimizer's channel-additive response-grid objective. This is conditional on Meridian's response assumptions, including the additivity used for the paid-channel incremental-outcome grid.

Channel ROI is draw-level incremental revenue divided by the candidate's channel spend. The reported `grid_marginal_roi` is the local finite-difference slope of the draw-specific response curve around the candidate spend. It is explicitly a grid approximation, not a separate continuous `Analyzer.marginal_roi` call.

The native optimizer uses a discrete greedy grid search. Its result is the native Meridian solution on the supplied grid; it is not a proof of a continuous global optimum. A `gtol` of 0.001 gives a $1M grid step. At this precision, Meridian rounds the unrounded historical training-window spend of about $198.727M to a native fixed total of $199M. The historical and archived point-estimate candidate mixes are proportionally rebased to the same $199M total before paired posterior-objective, outperformance and regret comparisons; their channel shares are preserved and the factors are serialized. The archived run used a finer $100k grid. The analysis records this coarser-resolution choice and reconciles the reference-constraint mean-grid solution to the archived point allocation within one coarse grid step.

## Constraints and reported measures

The total budget is held fixed at Meridian's native rounded total. The optimizer is run with per-channel relative constraints of ±15%, ±30% and ±50% around historical channel proportions, with native grid rounding applied to each bound. For each constraint case the assessment records posterior means, medians, standard deviations and 50%, 90% and 95% equal-tail intervals for channel spend, budget share, incremental revenue, ROI, grid mROI and contribution share; direction probabilities relative to historical and saved point-estimate mixes; rank probabilities; tie-aware probability of being the largest contributor; and lower/upper constraint-binding probabilities.

Fixed historical and archived point-estimate proposals are evaluated on every posterior draw. The output also records their feasibility against each constraint scenario, probability of outperforming historical mix under the model objective, and regret relative to the draw-specific native optimizer solution where the fixed candidate is feasible. No regret comparison is treated as constraint-comparable when the fixed allocation violates that scenario.

The equal-weight allocation is assessed only where every channel lies inside the native ±50% response-grid support. If not, it is recorded as `NOT_ASSESSED`; the implementation does not fabricate or extrapolate an outcome. A fixed candidate may be outside a tighter scenario's rounded bound even though it passed the archived finer $100k-grid feasibility check; the result records that scenario-specific infeasibility and withholds regret comparisons there.


## Draw concentration and separate geography evidence

The draw-influence output reports top-1% objective concentration, the mean after upper-tail removal, a symmetric 1% trimmed-mean sensitivity and between-chain objective-mean range. This diagnoses whether a small posterior tail dominates the reported objective; it is not a resampling, thinning or exclusion rule. All 4,000 retained posterior draws remain included in every draw-wise optimization and all standard posterior distributions.

The geographic-sampler artifact (workflow run `47314525104`, artifact `15831890320`) is a different experiment with 32 training and 8 held-out geographies. It contains a saved four-chain, 1,000-draw InferenceData checkpoint, but its manifest explicitly records `global_temporal_holdout_combined: false`: the 32 training geographies use all 156 weeks (2021-01-25 through 2024-01-15), including the final 13-week KPI values reserved by the primary temporal model. It is therefore not a like-for-like 143-week training posterior and is recorded as `NOT_USED_INCOMPARABLE_TEMPORAL_BOUNDARY`; it is not pooled with or substituted for the primary model's posterior. A future compatible comparison would require the geographic model to apply the same 13-week temporal KPI holdout within its training geographies.

The per-channel objective-contribution share is each channel's draw-specific incremental revenue divided by the additive paid-channel portfolio objective. This is a model-conditional contribution ratio under Meridian's native channel-additive grid, not an interaction-aware causal attribution. Contribution rank probabilities are tie-aware.

## Statistical eligibility

The source posterior's convergence diagnostics are recomputed from the retained diagnostic export and the sampler divergence array in the serialized model. Undefined R-hat remains unassessed; it is not a pass. A model with R-hat above 1.01, undefined R-hat, invalid ESS/MCSE, or divergences is not eligible for decision evidence. Meridian's native health `PASS` does not override this independent gate.

Consequently, posterior summaries may be computed even when they are not decision-evidence eligible. This separation is deliberate: numerical availability is not statistical adequacy. Do not declare channel winners, robust recipients or a suitable campaign budget when the source posterior fails the existing gate.

## Reproducibility and provenance

The JSON manifest records the source workflow run, model artifact ID and archive SHA-256, serialized model SHA-256, source model code commit, dataset source commit/blob SHA-1, Meridian version, sampling configuration, chain/draw count and draw selection rule, training window, reserved holdout, total budget, constraints, grid tolerance and step size. It uses all 4,000 saved draws: no thinning, subsampling, or favorable draw selection. The analysis is deterministic and does not use a random seed to select draws.

## CLI

Install the pinned Meridian and development extras:

```bash
python -m pip install -e ".[mmm,dev]"
```

Then run the analysis against a completed Meridian artifact directory:

```bash
python -m mmm_decision_lab.posterior_allocation \
  --model artifacts/meridian-standard/meridian_model.binpb \
  --baseline-csv artifacts/meridian-standard/budget_nonoptimized.csv \
  --optimized-csv artifacts/meridian-standard/budget_optimized.csv \
  --posterior-diagnostics artifacts/meridian-standard/posterior_diagnostics.json \
  --rhat-by-parameter artifacts/meridian-standard/rhat_by_parameter.csv \
  --output artifacts/posterior-allocation \
  --source-model-run-id 47153434057 \
  --source-model-artifact-id 15753848694 \
  --source-model-artifact-sha256 f9d116a2a87db0c360ff94c23bfc838f46a67ce20bd7b05400d4f1affd065abf \
  --source-model-code-commit d0ceb44aeeaad9e49af60d52ee183b9c61a8c5fc \
  --analysis-code-commit "$(git rev-parse HEAD)" \
  --source-dataset-commit 4229a279581b11ee09ad6f616324f90778480a25 \
  --source-dataset-blob-sha1 855e25fe5f76cc895d458f456f7a1d45ba5d87b8
```

## Output files

- `posterior_allocation_robustness.json`: provenance, convergence disposition, native-grid reconciliation and scenario summaries.
- `draw_level_optimized_allocations.csv`: all chain/draw/channel spend, share, outcome, ROI, grid mROI and binding state for each true draw-wise optimization.
- `mean_grid_optimized_allocations.csv`: scenario optima from the native posterior-mean grid, separate from draw-wise optimization.
- `draw_level_portfolio_objectives.csv`: draw-level objective and comparisons against historical and archived fixed allocations.
- `fixed_candidate_draw_evaluations.csv` and `fixed_candidate_channel_draws.csv`: separate posterior evaluations for fixed allocations.
- `channel_allocation_summary.csv`: channel spend/share/ROI/mROI/contribution-share distributions, reallocation direction and constraint-binding probabilities.
- `channel_spend_rank_probabilities.csv`, `channel_roi_rank_probabilities.csv`, `channel_mroi_rank_probabilities.csv` and `channel_contribution_rank_probabilities.csv`: posterior rank probabilities (rank 1 is largest; ties split rank mass evenly).
- `draw_influence_summary.csv`: equal-weight objective concentration, upper-tail sensitivity and between-chain objective-mean diagnostics; no draw is excluded.
- `constraint_binding_probabilities.csv`: probability each channel is at its lower or upper bound.
- `constraint_sensitivity_and_regret.csv`: scenario-level fixed-candidate comparisons and regret where feasible.
- `POSTERIOR_ALLOCATION_ROBUSTNESS_REPORT.md`: generated assessment narrative.

The GitHub Actions workflow downloads the immutable saved primary model artifact by its original run/artifact ID, verifies the artifact archive SHA-256, installs the pinned Meridian runtime and executes the analysis. It does not launch MCMC.
