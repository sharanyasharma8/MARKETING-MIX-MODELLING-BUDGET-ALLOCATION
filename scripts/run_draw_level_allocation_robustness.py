"""Re-optimize the Meridian budget for every aligned posterior draw.

The routine is pinned to Meridian 2.2.2 and reuses its spend grid and
OptimizationGrid search. It restores a saved model and never samples or refits.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import warnings
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import xarray as xr
from meridian import backend
from meridian import constants as c
from meridian.analysis import optimizer, tensors
from meridian.model import equations
from meridian.schema.serde import meridian_serde

from mmm_decision_lab.allocation_review import audit_allocation
from mmm_decision_lab.allocation_robustness import summarize_optimized_allocation_draws

EXPECTED_MODEL_SHA256 = "2163e58e8496ffd592eb4e8366ab108d520dfcb23e98e2731c2edab0f408ab4a"
EXPECTED_RUN_ID = 47525444481
EXPECTED_MERIDIAN_VERSION = "2.2.2"
SPEND_CONSTRAINT = 0.30
GRID_GTOL = 0.0001
MONOTONICITY_RTOL = 1e-5


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _resolve_artifact_dir(path: Path) -> Path:
    if (path / "candidate_source.json").is_file():
        return path
    matches = sorted(
        candidate.parent
        for candidate in path.rglob("candidate_source.json")
        if candidate.is_file()
    )
    if len(matches) != 1:
        raise ValueError(
            f"Expected one candidate_source.json beneath {path}; found {len(matches)}."
        )
    return matches[0]


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object.")
    return value


class DrawLevelBudgetOptimizer(optimizer.BudgetOptimizer):
    """Meridian optimizer that retains the chain and draw axes in response grids."""

    @backend.function(jit_compile=True, static_argnames=["n_times_output"])
    def _eval_media_grid_row_by_draw(
        self,
        multiplier_row: backend.Tensor,
        alpha_m: backend.Tensor,
        slope_m: backend.Tensor,
        media_base: backend.Tensor,
        base_t1: backend.Tensor,
        t2: backend.Tensor,
        weight_gtm: backend.Tensor,
        is_hill_mask: backend.Tensor,
        n_times_output: int,
        time_indices: backend.Tensor | None = None,
    ) -> backend.Tensor:
        model_context = self._analyzer.model_context
        model_equations = equations.ModelEquations(model_context)
        selected = model_equations.apply_adstock_hill_media(
            multiplier=multiplier_row,
            alpha=alpha_m,
            slope=slope_m,
            media_base=media_base,
            base_t1=base_t1,
            t2=t2,
            saturation_mask=is_hill_mask,
            n_times_output=n_times_output,
            decay_functions=model_context.adstock_decay_spec.media,
            time_indices=time_indices,
        )
        return backend.einsum("cdgtm,cdgtm->cdm", selected, weight_gtm)

    def iter_draw_response_grids(
        self,
        base_grid: optimizer.OptimizationGrid,
        *,
        batch_size: int,
    ):
        """Yield response grids with shape (grid, chain, draw, media_channel)."""
        model_context = self._analyzer.model_context
        if model_context.n_rf_channels:
            raise ValueError("This saved-model routine currently expects media-only paid channels.")
        if model_context.n_media_channels != len(base_grid.channels):
            raise ValueError("Paid channel count differs from the media channel count.")

        filled_data = tensors.DataTensors().validate_and_fill_missing_data(
            required_tensors_names=c.PERFORMANCE_DATA + (c.TIME,),
            model_context=model_context,
        )
        inputs = tensors.DataTensorsBuilder(model_context).build_counterfactual_inputs(
            new_data=filled_data.filter_fields(c.PAID_DATA),
            scaling_factor=1.0,
            selected_geos=base_grid.selected_geos,
            selected_times=base_grid.selected_times,
            include_non_paid_channels=False,
            is_baseline=False,
        )
        scaled_media = inputs.tensors.media
        if scaled_media is None:
            raise ValueError("The fitted model has no paid-media tensor.")
        n_times_output = (
            model_context.n_times
            if scaled_media.shape[1] == model_context.n_media_times
            else scaled_media.shape[1]
        )
        scale_gt = self._analyzer.inverse_outcome(
            backend.ones(
                (model_context.n_geos, n_times_output, 1),
                dtype=scaled_media.dtype,
            ),
            use_kpi=base_grid.use_kpi,
            revenue_per_kpi=inputs.tensors.revenue_per_kpi,
        )
        if inputs.geo_indices is not None:
            scaled_media = backend.gather(scaled_media, inputs.geo_indices, axis=0)
            scale_gt = backend.gather(scale_gt, inputs.geo_indices, axis=0)
        if inputs.time_indices is not None:
            scale_gt = backend.gather(scale_gt, inputs.time_indices, axis=1)

        model_equations = equations.ModelEquations(model_context)
        saturation_mask = model_equations.get_saturation_mask(
            model_context.saturation_spec.media,
            model_context.n_media_channels,
        )
        spend_grid = np.asarray(base_grid.spend_grid.values, dtype=np.float64)
        historical_spend = np.asarray(base_grid.historical_spend, dtype=np.float64)
        multipliers = np.divide(
            spend_grid,
            historical_spend[None, :],
            out=np.full_like(spend_grid, np.nan),
            where=historical_spend[None, :] != 0,
        )
        media_multipliers = backend.to_tensor(
            np.nan_to_num(multipliers, nan=0.0),
            dtype=backend.float_dtype,
        )
        parameters = [c.ALPHA_M, c.EC_M, c.SLOPE_M, c.BETA_GM]
        time_indices = self._analyzer._changepoint_time_indices(inputs.tensors.time)
        draw_offset = 0

        for distribution in self._analyzer._yield_batched_distribution_tensors(
            param_list=parameters,
            use_posterior=True,
            batch_size=batch_size,
            time_indices=time_indices,
        ):
            batch_draws = int(distribution.alpha_m.shape[1])
            batch_chains = int(distribution.alpha_m.shape[0])
            media_base, base_t1, t2, weight_gtm = self._prepare_media_grid_batch(
                scaled_media=scaled_media,
                alpha_m=distribution.alpha_m,
                ec_m=distribution.ec_m,
                slope_m=distribution.slope_m,
                beta_gm=distribution.beta_gm,
                scale_gt=scale_gt,
                n_times_output=n_times_output,
                geo_indices=inputs.geo_indices,
                time_indices=inputs.time_indices,
            )
            grid_values = np.full(
                (
                    len(spend_grid),
                    batch_chains,
                    batch_draws,
                    model_context.n_media_channels,
                ),
                np.nan,
                dtype=np.float64,
            )
            for row_index in range(len(spend_grid)):
                row = self._eval_media_grid_row_by_draw(
                    multiplier_row=media_multipliers[row_index, : model_context.n_media_channels],
                    alpha_m=distribution.alpha_m,
                    slope_m=distribution.slope_m,
                    media_base=media_base,
                    base_t1=base_t1,
                    t2=t2,
                    weight_gtm=weight_gtm,
                    is_hill_mask=saturation_mask,
                    n_times_output=n_times_output,
                    time_indices=inputs.time_indices,
                )
                grid_values[row_index] = np.asarray(row, dtype=np.float64)

            # Meridian evaluates padded grid cells at zero multiplier internally,
            # then restores NaN outside each channel's spend range. Preserve that
            # mask so padded cells cannot contaminate draw-grid reconciliation.
            grid_values = np.where(
                np.isnan(spend_grid[:, None, None, :]),
                np.nan,
                grid_values,
            )
            yield draw_offset, grid_values
            draw_offset += batch_draws


def _interpolate_channel_outcome(
    spend_grid: np.ndarray,
    outcome_grid: np.ndarray,
    spend: float,
) -> float:
    valid = np.isfinite(spend_grid) & np.isfinite(outcome_grid)
    x = spend_grid[valid]
    y = outcome_grid[valid]
    if len(x) < 2 or spend < x[0] - 1e-6 or spend > x[-1] + 1e-6:
        raise ValueError(f"Spend {spend} is outside the posterior response grid.")
    return float(np.interp(spend, x, y))


def _draw_has_non_monotonic_curve(
    spend_grid: np.ndarray,
    outcome_grid: np.ndarray,
) -> bool:
    for channel_index in range(spend_grid.shape[1]):
        valid = (
            np.isfinite(spend_grid[:, channel_index])
            & np.isfinite(outcome_grid[:, channel_index])
        )
        values = outcome_grid[valid, channel_index]
        if values.size < 2:
            continue
        tolerance = MONOTONICITY_RTOL * np.max(np.abs(values))
        if np.any(np.maximum.accumulate(values) - values > tolerance):
            return True
    return False


def run_draw_level_optimization(
    artifact_dir: Path,
    output_dir: Path,
    *,
    batch_size: int = 100,
) -> dict[str, Any]:
    artifact_dir = _resolve_artifact_dir(artifact_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    candidate = _read_json(artifact_dir / "candidate_source.json")
    manifest = _read_json(artifact_dir / "run_manifest.json")
    model_path = artifact_dir / "meridian_model.binpb"
    if not model_path.is_file():
        raise FileNotFoundError(f"Saved Meridian model not found: {model_path}")
    if candidate.get("workflow_run_id") != EXPECTED_RUN_ID:
        raise ValueError("Saved model was not produced by the pinned standard AKS workflow.")
    if candidate.get("meridian_version") != EXPECTED_MERIDIAN_VERSION:
        raise ValueError("Saved candidate Meridian version is not the pinned version.")
    model_hash = _sha256(model_path)
    if model_hash != EXPECTED_MODEL_SHA256:
        raise ValueError(f"Saved model checksum mismatch: {model_hash}")
    if manifest.get("meridian", {}).get("framework_version") != EXPECTED_MERIDIAN_VERSION:
        raise ValueError("Run manifest Meridian version differs from the pinned version.")
    if batch_size <= 0:
        raise ValueError("batch_size must be a positive integer.")

    model = meridian_serde.load_meridian(str(model_path))
    posterior = model.inference_data.posterior
    chain_labels = np.asarray(posterior.coords["chain"].values)
    draw_labels = np.asarray(posterior.coords["draw"].values)
    n_chains = int(posterior.sizes["chain"])
    n_draws = int(posterior.sizes["draw"])
    if (n_chains, n_draws) != (4, 1000):
        raise ValueError(f"Expected the full 4 x 1,000 posterior, got {n_chains} x {n_draws}.")

    meridian_config = manifest["meridian"]
    start_date = meridian_config["optimization_start"]
    end_date = meridian_config["optimization_end"]
    draw_optimizer = DrawLevelBudgetOptimizer(model)
    base_grid = draw_optimizer.create_optimization_grid(
        use_posterior=True,
        start_date=start_date,
        end_date=end_date,
        spend_constraint_lower=SPEND_CONSTRAINT,
        spend_constraint_upper=SPEND_CONSTRAINT,
        gtol=GRID_GTOL,
        use_optimal_frequency=True,
        batch_size=batch_size,
    )
    channels = list(base_grid.channels)
    spend_grid = np.asarray(base_grid.spend_grid.values, dtype=np.float64)
    base_mean_grid = np.asarray(
        base_grid.incremental_outcome_grid.values,
        dtype=np.float64,
    )
    mean_optimization = base_grid.optimize(
        optimizer.FixedBudgetScenario(total_budget=None),
        spend_constraint_lower=SPEND_CONSTRAINT,
        spend_constraint_upper=SPEND_CONSTRAINT,
    )
    mean_optimizer_spend = np.asarray(mean_optimization["optimized"].values, dtype=np.float64)
    saved_optimized = pd.read_csv(artifact_dir / "budget_optimized.csv")
    saved_optimized = saved_optimized[
        saved_optimized["metric"].astype(str).str.casefold().eq("mean")
    ].set_index("channel")["spend"]
    saved_optimized = saved_optimized.reindex(channels).to_numpy(dtype=np.float64)
    if not np.allclose(mean_optimizer_spend, saved_optimized, rtol=0.0, atol=1e-6):
        raise ValueError(
            "The reconstructed posterior-mean allocation does not match the saved "
            f"budget_optimized.csv mean rows. Reconstructed={mean_optimizer_spend.tolist()}, "
            f"saved={saved_optimized.tolist()}."
        )

    historical_spend = np.asarray(base_grid.historical_spend, dtype=np.float64)
    total_budget = float(np.sum(historical_spend))
    if not np.isfinite(total_budget) or total_budget <= 0:
        raise ValueError("Historical optimization budget must be finite and positive.")
    lower_bounds = np.nanmin(spend_grid, axis=0)
    upper_bounds = np.nanmax(spend_grid, axis=0)
    spend_draws = np.full((n_chains, n_draws, len(channels)), np.nan)
    channel_outcome_draws = np.full_like(spend_draws, np.nan)
    scenario_rows: list[dict[str, Any]] = []
    mean_grid_sum = np.zeros_like(base_mean_grid, dtype=np.float64)
    mean_grid_count = np.zeros_like(base_mean_grid, dtype=np.int64)
    non_monotonic_draws = np.zeros((n_chains, n_draws), dtype=bool)
    optimized_total_budget = float(
        np.sum(np.round(historical_spend, base_grid.round_factor).astype(int))
    )

    for draw_offset, response_grid_batch in draw_optimizer.iter_draw_response_grids(
        base_grid,
        batch_size=batch_size,
    ):
        finite = np.isfinite(response_grid_batch)
        mean_grid_sum += np.nansum(response_grid_batch, axis=(1, 2))
        mean_grid_count += finite.sum(axis=(1, 2))
        batch_draws = response_grid_batch.shape[2]
        for chain_index in range(n_chains):
            for batch_draw_index in range(batch_draws):
                draw_index = draw_offset + batch_draw_index
                if draw_index >= n_draws:
                    raise ValueError("Posterior response grid contains more draws than the saved posterior.")
                draw_outcomes = response_grid_batch[:, chain_index, batch_draw_index, :]
                non_monotonic_draws[chain_index, draw_index] = _draw_has_non_monotonic_curve(
                    spend_grid,
                    draw_outcomes,
                )
                draw_dataset = base_grid.grid_dataset.copy(deep=True)
                draw_dataset["incremental_outcome_grid"] = xr.DataArray(
                    draw_outcomes,
                    dims=base_grid.incremental_outcome_grid.dims,
                    coords=base_grid.incremental_outcome_grid.coords,
                )
                draw_grid = dataclasses.replace(base_grid, _grid_dataset=draw_dataset)
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", UserWarning)
                    allocation = draw_grid.optimize(
                        optimizer.FixedBudgetScenario(total_budget=None),
                        spend_constraint_lower=SPEND_CONSTRAINT,
                        spend_constraint_upper=SPEND_CONSTRAINT,
                    )
                selected_spend = np.asarray(allocation["optimized"].values, dtype=np.float64)
                spend_draws[chain_index, draw_index] = selected_spend
                selected_channel_outcomes = np.asarray(
                    [
                        _interpolate_channel_outcome(
                            spend_grid[:, channel_index],
                            draw_outcomes[:, channel_index],
                            selected_spend[channel_index],
                        )
                        for channel_index in range(len(channels))
                    ],
                    dtype=np.float64,
                )
                channel_outcome_draws[chain_index, draw_index] = selected_channel_outcomes
                if not np.isclose(
                    np.sum(selected_spend),
                    optimized_total_budget,
                    rtol=0.0,
                    atol=max(base_grid.spend_step_size, 1e-6),
                ):
                    raise ValueError("A posterior draw did not preserve the rounded fixed budget.")
                if np.any(selected_spend < lower_bounds - base_grid.spend_step_size):
                    raise ValueError("A posterior draw fell below the optimization spend grid.")
                if np.any(selected_spend > upper_bounds + base_grid.spend_step_size):
                    raise ValueError("A posterior draw exceeded the optimization spend grid.")

                mean_allocation_outcome = sum(
                    _interpolate_channel_outcome(
                        spend_grid[:, channel_index],
                        draw_outcomes[:, channel_index],
                        mean_optimizer_spend[channel_index],
                    )
                    for channel_index in range(len(channels))
                )
                historical_allocation_outcome = sum(
                    _interpolate_channel_outcome(
                        spend_grid[:, channel_index],
                        draw_outcomes[:, channel_index],
                        historical_spend[channel_index],
                    )
                    for channel_index in range(len(channels))
                )
                scenario_rows.append(
                    {
                        "chain": chain_labels[chain_index].item()
                        if hasattr(chain_labels[chain_index], "item") else chain_labels[chain_index],
                        "draw": draw_labels[draw_index].item()
                        if hasattr(draw_labels[draw_index], "item") else draw_labels[draw_index],
                        "expected_incremental_outcome_at_draw_optimizer": float(
                            np.sum(selected_channel_outcomes)
                        ),
                        "expected_incremental_outcome_at_posterior_mean_allocation": float(
                            mean_allocation_outcome
                        ),
                        "expected_incremental_outcome_at_historical_allocation": float(
                            historical_allocation_outcome
                        ),
                        "oracle_gain_vs_posterior_mean_allocation": float(
                            np.sum(selected_channel_outcomes) - mean_allocation_outcome
                        ),
                        "oracle_gain_vs_historical_allocation": float(
                            np.sum(selected_channel_outcomes) - historical_allocation_outcome
                        ),
                        "draw_has_non_monotonic_response_curve": bool(
                            non_monotonic_draws[chain_index, draw_index]
                        ),
                    }
                )

    if np.isnan(spend_draws).any() or np.isnan(channel_outcome_draws).any():
        raise ValueError("Not every chain/draw/channel allocation was populated.")
    posterior_mean_grid = np.divide(
        mean_grid_sum,
        mean_grid_count,
        out=np.full_like(mean_grid_sum, np.nan),
        where=mean_grid_count > 0,
    )
    if not np.allclose(posterior_mean_grid, base_mean_grid, rtol=1e-5, atol=1e-3, equal_nan=True):
        max_error = float(np.nanmax(np.abs(posterior_mean_grid - base_mean_grid)))
        raise ValueError(
            "Draw-preserving response grids do not reconcile to Meridian's posterior-mean "
            f"grid. Maximum absolute difference: {max_error}."
        )

    draw_rows: list[dict[str, Any]] = []
    for chain_index in range(n_chains):
        for draw_index in range(n_draws):
            for channel_index, channel in enumerate(channels):
                draw_rows.append(
                    {
                        "chain": chain_labels[chain_index].item()
                        if hasattr(chain_labels[chain_index], "item") else chain_labels[chain_index],
                        "draw": draw_labels[draw_index].item()
                        if hasattr(draw_labels[draw_index], "item") else draw_labels[draw_index],
                        "channel": channel,
                        "spend": float(spend_draws[chain_index, draw_index, channel_index]),
                        "share": float(
                            spend_draws[chain_index, draw_index, channel_index] / optimized_total_budget
                        ),
                        "historical_spend": float(historical_spend[channel_index]),
                        "lower_bound": float(lower_bounds[channel_index]),
                        "upper_bound": float(upper_bounds[channel_index]),
                        "conditional_incremental_outcome": float(
                            channel_outcome_draws[chain_index, draw_index, channel_index]
                        ),
                    }
                )

    allocation_draws = pd.DataFrame(draw_rows)
    scenario_draws = pd.DataFrame(scenario_rows)
    allocation_summary = summarize_optimized_allocation_draws(
        allocation_draws,
        channels,
        expected_draw_count=n_chains * n_draws,
        total_budget=optimized_total_budget,
    )
    channel_summary_rows = [
        {"channel": channel, **values}
        for channel, values in allocation_summary["channel_summary"].items()
    ]
    channel_summary = pd.DataFrame(channel_summary_rows)
    share_correlations = pd.DataFrame(allocation_summary["share_correlation"]).rename_axis("channel")
    scenario_metrics = {}
    for column in (
        "expected_incremental_outcome_at_draw_optimizer",
        "expected_incremental_outcome_at_posterior_mean_allocation",
        "expected_incremental_outcome_at_historical_allocation",
        "oracle_gain_vs_posterior_mean_allocation",
        "oracle_gain_vs_historical_allocation",
    ):
        values = scenario_draws[column].to_numpy(dtype=float)
        scenario_metrics[column] = {
            "mean": float(np.mean(values)),
            "median": float(np.median(values)),
            "sd": float(np.std(values, ddof=1)),
            "q05": float(np.quantile(values, 0.05)),
            "q95": float(np.quantile(values, 0.95)),
        }

    scenario_metrics["probability_draw_optimizer_outperforms_mean_allocation"] = float(
        np.mean(
            scenario_draws["oracle_gain_vs_posterior_mean_allocation"].to_numpy(dtype=float) > 0
        )
    )
    scenario_metrics["probability_draw_optimizer_outperforms_historical_allocation"] = float(
        np.mean(
            scenario_draws["oracle_gain_vs_historical_allocation"].to_numpy(dtype=float) > 0
        )
    )
    diagnostics = _read_json(artifact_dir / "posterior_diagnostics.json")
    convergence_status = diagnostics.get("convergence_gate", {}).get("status", "UNASSESSED")
    non_monotonic_count = int(non_monotonic_draws.sum())
    draw_count = n_chains * n_draws
    report = {
        "schema_version": "draw-level-allocation-robustness.v1",
        "status": "PASS",
        "artifact": {
            "workflow_run_id": EXPECTED_RUN_ID,
            "model_sha256": model_hash,
            "meridian_version": EXPECTED_MERIDIAN_VERSION,
        },
        "optimization": {
            "start_date": start_date,
            "end_date": end_date,
            "channels": channels,
            "chains": n_chains,
            "draws_per_chain": n_draws,
            "joint_draw_count": draw_count,
            "fixed_total_budget": optimized_total_budget,
            "spend_constraint_lower": SPEND_CONSTRAINT,
            "spend_constraint_upper": SPEND_CONSTRAINT,
            "grid_gtol": GRID_GTOL,
            "grid_step_size": float(base_grid.spend_step_size),
            "grid_points": int(len(spend_grid)),
            "mean_optimizer_reconciles_to_saved_export": True,
            "draw_response_grid_mean_max_abs_error": float(
                np.nanmax(np.abs(posterior_mean_grid - base_mean_grid))
            ),
            "fixed_budget_preserved_for_every_draw": True,
            "all_draws_within_grid_bounds": True,
        },
        "allocation_uncertainty": allocation_summary,
        "scenario_outcome_draws": scenario_metrics,
        "optimizer_shape_diagnostics": {
            "draws_with_non_monotonic_response_curves": non_monotonic_count,
            "draw_share_with_non_monotonic_response_curves": non_monotonic_count / draw_count,
            "search_method": "Meridian 2.2.2 OptimizationGrid greedy marginal-ROI search",
            "interpretation": (
                "Meridian warns that its hill-climbing search may not find a global optimum "
                "when a channel response curve is non-monotonic. Such draws are counted and "
                "must be treated as optimizer-risk cases."
            ),
        },
        "model_convergence": {
            "saved_convergence_gate": convergence_status,
            "divergences": diagnostics.get("divergence_count"),
            "max_rank_normalized_rhat": diagnostics.get("max_r_hat"),
            "interpretation": (
                "Allocation distributions are conditional on this saved posterior. They do not "
                "repair or override the saved model convergence gate."
            ),
        },
        "interpretation": (
            "Each retained chain/draw was optimized independently using the same Meridian spend "
            "grid, total budget, constraints, historical flighting pattern and cost-per-media-unit "
            "assumptions. The resulting distribution measures parameter-draw sensitivity of the "
            "conditional optimizer. It is not an implementable per-draw campaign policy, observed "
            "outcome prediction, causal validation or approval for real campaign allocation."
        ),
    }

    allocation_draws.to_csv(output_dir / "optimized_allocation_draws.csv", index=False)
    scenario_draws.to_csv(output_dir / "allocation_scenario_draws.csv", index=False)
    channel_summary.to_csv(output_dir / "allocation_channel_posterior_summary.csv", index=False)
    share_correlations.to_csv(output_dir / "allocation_share_correlations.csv")
    (output_dir / "draw_level_allocation_diagnostics.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    audit_allocation(
        artifact_dir / "budget_nonoptimized.csv",
        artifact_dir / "budget_optimized.csv",
        response_curves_csv=artifact_dir / "response_curves.csv",
        allocation_draws_csv=output_dir / "optimized_allocation_draws.csv",
        optimization_start=start_date,
        optimization_end=end_date,
        output_json=output_dir / "allocation_assessment.json",
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Re-optimize a fixed budget for every saved Meridian posterior draw."
    )
    parser.add_argument("--artifact-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--batch-size", type=int, default=100)
    args = parser.parse_args()
    report = run_draw_level_optimization(
        args.artifact_dir,
        args.output_dir,
        batch_size=args.batch_size,
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "joint_draw_count": report["optimization"]["joint_draw_count"],
                "channels": report["optimization"]["channels"],
                "draws_with_non_monotonic_response_curves": (
                    report["optimizer_shape_diagnostics"]["draws_with_non_monotonic_response_curves"]
                ),
                "saved_convergence_gate": report["model_convergence"]["saved_convergence_gate"],
                "output_dir": str(args.output_dir),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
