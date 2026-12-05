"""Posterior-draw robustness audit for Meridian fixed-budget allocation.

The module reloads an existing Meridian 2.2.2 model artifact. It never fits a
model or samples a posterior. Draw-specific response grids are evaluated over
the saved posterior, and Meridian's own OptimizationGrid.optimize method is
used for each draw and constraint scenario.

Results are model-conditional diagnostics for the simulated panel. The
historical model fails the project's existing convergence gate, so all
posterior summaries are descriptive and are never decision-evidence eligible.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import math
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import rankdata

SCENARIOS: Mapping[str, float] = {"tight_15": 0.15, "reference_30": 0.30, "wide_50": 0.50}
EXPECTED_MERIDIAN_VERSION = "2.2.2"
EXPECTED_CHANNELS = tuple(f"Channel{i}" for i in range(5))
DEFAULT_GRID_GTOL = 0.001
DEFAULT_BATCH_SIZE = 250


def _sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _load_json(path: str | Path) -> dict[str, Any]:
    with Path(path).open(encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return value


def _load_exported_mean_metrics(
    path: str | Path, expected_channels: Sequence[str]
) -> dict[str, dict[str, float]]:
    """Read and validate the mean channel rows from a Meridian budget export."""
    frame = pd.read_csv(path)
    required = {"channel", "metric", "spend", "incremental_outcome", "roi", "mroi"}
    if not required.issubset(frame.columns):
        raise ValueError(f"{path} must contain {sorted(required)}")
    means = frame.loc[frame["metric"].astype(str).str.lower().eq("mean")].copy()
    means["channel"] = means["channel"].astype(str).str.strip()
    means = means.loc[means["channel"].isin(expected_channels)]
    if means["channel"].duplicated().any():
        raise ValueError(f"{path} contains duplicate channel means")
    result: dict[str, dict[str, float]] = {}
    for column in ("spend", "incremental_outcome", "roi", "mroi"):
        means[column] = pd.to_numeric(means[column], errors="coerce")
        if means[column].isna().any() or not np.isfinite(means[column].to_numpy()).all():
            raise ValueError(f"{path} contains missing or non-finite {column} means")
    if set(means["channel"]) != set(expected_channels):
        raise ValueError(
            f"{path} channel set does not match the five paid channels; "
            f"missing={sorted(set(expected_channels) - set(means['channel']))}"
        )
    for row in means.to_dict("records"):
        result[row["channel"]] = {
            "spend": float(row["spend"]),
            "incremental_outcome": float(row["incremental_outcome"]),
            "roi": float(row["roi"]),
            "mroi": float(row["mroi"]),
        }
    return {channel: result[channel] for channel in expected_channels}


def _load_exported_spend(path: str | Path, expected_channels: Sequence[str]) -> dict[str, float]:
    """Read the posterior-mean spend row from a Meridian budget export."""
    metrics = _load_exported_mean_metrics(path, expected_channels)
    return {channel: metrics[channel]["spend"] for channel in expected_channels}


def _posterior_gate(
    diagnostics: Mapping[str, Any], rhat_path: str | Path, sampler_divergences: int
) -> dict[str, Any]:
    """Recompute convergence summary and preserve ineligible status explicitly."""
    frame = pd.read_csv(rhat_path)
    if "r_hat" not in frame.columns:
        raise ValueError("rhat_by_parameter.csv is missing the r_hat column")
    rhat = pd.to_numeric(frame["r_hat"], errors="coerce")
    finite = rhat[np.isfinite(rhat.to_numpy(dtype=float))]
    undefined = int((~np.isfinite(rhat.to_numpy(dtype=float))).sum())
    max_rhat = float(finite.max()) if not finite.empty else None
    over_threshold = int((finite > 1.01).sum())
    manifest_over_threshold = int(diagnostics.get("parameters_r_hat_over_1_01", -1))
    rhat_count_reconciles = manifest_over_threshold == over_threshold
    manifest_parameter_count = int(diagnostics.get("parameter_count", -1))
    parameter_count_reconciles = manifest_parameter_count == len(frame)
    manifest_max_rhat = diagnostics.get("max_r_hat")
    max_rhat_reconciles = (
        max_rhat is not None
        and manifest_max_rhat is not None
        and math.isclose(max_rhat, float(manifest_max_rhat), rel_tol=0.0, abs_tol=0.005)
    )
    if "ess_bulk" not in frame or "ess_tail" not in frame.columns or "mcse_mean" not in frame.columns:
        raise ValueError("rhat_by_parameter.csv must include ess_bulk, ess_tail and mcse_mean")
    bulk = pd.to_numeric(frame["ess_bulk"], errors="coerce").to_numpy(dtype=float)
    tail = pd.to_numeric(frame["ess_tail"], errors="coerce").to_numpy(dtype=float)
    mcse = pd.to_numeric(frame["mcse_mean"], errors="coerce").to_numpy(dtype=float)
    ess_valid = bool(
        np.isfinite(bulk).all()
        and np.isfinite(tail).all()
        and (bulk > 0).all()
        and (tail > 0).all()
    )
    mcse_valid = bool(np.isfinite(mcse).all() and (mcse >= 0).all())
    divergence_count = int(sampler_divergences)
    expected_divergences = int(diagnostics.get("divergence_count", -1))
    diagnostics_reconcile = expected_divergences == divergence_count
    passed = (
        undefined == 0
        and over_threshold == 0
        and max_rhat is not None
        and max_rhat <= 1.01
        and divergence_count == 0
        and diagnostics_reconcile
        and rhat_count_reconciles
        and parameter_count_reconciles
        and max_rhat_reconciles
        and ess_valid
        and mcse_valid
    )
    return {
        "status": "PASS" if passed else "FAIL",
        "decision_evidence_eligible": bool(passed),
        "rhat_method": diagnostics.get("rhat_method"),
        "parameter_rows": int(len(frame)),
        "defined_rhat_count": int(len(finite)),
        "undefined_rhat_count": undefined,
        "max_defined_rhat": max_rhat,
        "rhat_above_1_01_count": over_threshold,
        "manifest_rhat_above_1_01_count": manifest_over_threshold,
        "rhat_count_reconciles": rhat_count_reconciles,
        "manifest_parameter_count": manifest_parameter_count,
        "parameter_count_reconciles": parameter_count_reconciles,
        "manifest_max_defined_rhat": manifest_max_rhat,
        "max_rhat_reconciles": max_rhat_reconciles,
        "minimum_bulk_ess": float(np.nanmin(bulk)) if np.isfinite(bulk).any() else None,
        "minimum_tail_ess": float(np.nanmin(tail)) if np.isfinite(tail).any() else None,
        "all_ess_finite_positive": ess_valid,
        "all_mcse_finite_nonnegative": mcse_valid,
        "maximum_mcse_mean": float(np.max(mcse)) if np.isfinite(mcse).all() else None,
        "sampler_divergence_count": divergence_count,
        "manifest_divergence_count": expected_divergences,
        "divergence_count_reconciles": diagnostics_reconcile,
        "native_meridian_health_status": None,
        "interpretation": (
            "Posterior computations are numerically descriptive only. This model fails the "
            "existing strict convergence gate; no allocation robustness result is decision-grade."
            if not passed
            else "The convergence screen passed; this alone is not causal validation or campaign approval."
        ),
    }


def summarize_draws(values: Sequence[float] | np.ndarray) -> dict[str, float | int | None]:
    """Return consistent mean/median/SD and 50/90/95% equal-tail intervals."""
    array = np.asarray(values, dtype=float).reshape(-1)
    finite = array[np.isfinite(array)]
    if finite.size == 0:
        return {
            "n": 0,
            "mean": None,
            "median": None,
            "sd": None,
            "ci50_low": None,
            "ci50_high": None,
            "ci90_low": None,
            "ci90_high": None,
            "ci95_low": None,
            "ci95_high": None,
        }
    q = np.quantile(finite, [0.025, 0.05, 0.25, 0.50, 0.75, 0.95, 0.975])
    return {
        "n": int(finite.size),
        "mean": float(np.mean(finite)),
        "median": float(q[3]),
        "sd": float(np.std(finite, ddof=1)) if finite.size > 1 else 0.0,
        "ci50_low": float(q[2]),
        "ci50_high": float(q[4]),
        "ci90_low": float(q[1]),
        "ci90_high": float(q[5]),
        "ci95_low": float(q[0]),
        "ci95_high": float(q[6]),
    }


def lower_tail_expected_value(values: Sequence[float] | np.ndarray, tail_probability: float = 0.05) -> float:
    """Mean of the worst `tail_probability` fraction of finite objective draws."""
    if not 0.0 < tail_probability < 1.0:
        raise ValueError("tail_probability must be in (0, 1)")
    data = np.asarray(values, dtype=float).reshape(-1)
    data = np.sort(data[np.isfinite(data)])
    if data.size == 0:
        return float("nan")
    count = max(1, int(math.ceil(data.size * tail_probability)))
    return float(np.mean(data[:count]))


def upper_tail_expected_value(values: Sequence[float] | np.ndarray, tail_probability: float = 0.05) -> float:
    """Mean of the largest `tail_probability` fraction of finite draws."""
    if not 0.0 < tail_probability < 1.0:
        raise ValueError("tail_probability must be in (0, 1)")
    data = np.asarray(values, dtype=float).reshape(-1)
    data = np.sort(data[np.isfinite(data)])
    if data.size == 0:
        return float("nan")
    count = max(1, int(math.ceil(data.size * tail_probability)))
    return float(np.mean(data[-count:]))


def draw_influence_summary(values: Sequence[float] | np.ndarray, extreme_fraction: float = 0.01) -> dict[str, Any]:
    """Measure upper-tail objective concentration without filtering posterior draws."""
    if not 0.0 < extreme_fraction < 0.5:
        raise ValueError("extreme_fraction must be in (0, 0.5)")
    data = np.asarray(values, dtype=float).reshape(-1)
    data = data[np.isfinite(data)]
    if data.size == 0:
        raise ValueError("draw influence analysis requires at least one finite value")
    ordered = np.sort(data)
    count = max(1, int(math.ceil(data.size * extreme_fraction)))
    full_mean = float(np.mean(data))
    without_top = ordered[:-count]
    trimmed = ordered[count:-count]
    top = ordered[-count:]
    total = float(np.sum(data))
    top_share = float(np.sum(top) / total) if abs(total) > 1e-12 else None
    return {
        "draw_count": int(data.size),
        "extreme_fraction": float(extreme_fraction),
        "extreme_draw_count_each_tail": int(count),
        "objective_mean": full_mean,
        "objective_median": float(np.median(data)),
        "objective_min": float(ordered[0]),
        "objective_max": float(ordered[-1]),
        "top_tail_mean": float(np.mean(top)),
        "top_tail_share_of_total_objective": top_share,
        "top_tail_share_multiple_of_equal_draw_weight": float(top_share / (count / data.size)) if top_share is not None else None,
        "mean_without_top_tail": float(np.mean(without_top)) if without_top.size else None,
        "relative_mean_change_without_top_tail": float((np.mean(without_top) - full_mean) / abs(full_mean)) if without_top.size and abs(full_mean) > 1e-12 else None,
        "symmetric_one_percent_trimmed_mean": float(np.mean(trimmed)) if trimmed.size else None,
        "relative_trimmed_mean_change": float((np.mean(trimmed) - full_mean) / abs(full_mean)) if trimmed.size and abs(full_mean) > 1e-12 else None,
        "interpretation": "Sensitivity screen only; every draw remains in all optimizations and posterior summaries.",
    }


def _optimize_single_draw(grid: Any, optimizer_module: Any, draw_response_grid: np.ndarray, constraint: float) -> np.ndarray:
    """Call Meridian's native optimizer with one saved draw response grid."""
    dataset = grid.grid_dataset.copy(deep=False)
    dataset["incremental_outcome_grid"] = (grid.incremental_outcome_grid.dims, np.asarray(draw_response_grid, dtype=np.float64))
    draw_grid_object = dataclasses.replace(grid, _grid_dataset=dataset)
    result = draw_grid_object.optimize(
        optimizer_module.FixedBudgetScenario(total_budget=None),
        spend_constraint_lower=constraint,
        spend_constraint_upper=constraint,
    )
    return np.asarray(result["optimized"].values, dtype=float)


def rebalance_candidate_spend(spend: Sequence[float] | np.ndarray, target_budget: float) -> tuple[np.ndarray, float]:
    """Proportionally rebase a fixed candidate to Meridian's native rounded budget."""
    values = np.asarray(spend, dtype=float)
    if values.ndim != 1 or values.size == 0 or not np.isfinite(values).all():
        raise ValueError("candidate spend must be a finite one-dimensional vector")
    current_budget = float(np.sum(values))
    if not math.isfinite(current_budget) or current_budget <= 0 or not math.isfinite(target_budget) or target_budget <= 0:
        raise ValueError("candidate and target budgets must be finite and positive")
    factor = target_budget / current_budget
    return values * factor, factor


def rank_probabilities(values: np.ndarray, labels: Sequence[str]) -> pd.DataFrame:
    """Calculate per-item probabilities for ranks 1..N (1 = largest value)."""
    matrix = np.asarray(values, dtype=float)
    if matrix.ndim != 2 or matrix.shape[1] != len(labels):
        raise ValueError("rank values must be draws x labels")
    if not np.isfinite(matrix).all():
        raise ValueError("rank values must be finite")
    ranks = rankdata(-matrix, axis=1, method="average")
    # Split each tied draw's probability mass evenly across the rank positions
    # occupied by the tie; do not let channel column order break ties.
    rank_mass = np.zeros((matrix.shape[0], matrix.shape[1], matrix.shape[1]), dtype=float)
    for draw_index, row_values in enumerate(matrix):
        sorted_values = np.sort(row_values)[::-1]
        index = 0
        while index < len(labels):
            end = index + 1
            while end < len(labels) and sorted_values[end] == sorted_values[index]:
                end += 1
            rank_mass[draw_index, :, index:end] = 0.0
            tied_channels = np.flatnonzero(row_values == sorted_values[index])
            rank_mass[draw_index, tied_channels, index:end] = 1.0 / (end - index)
            index = end
    rows = []
    for index, label in enumerate(labels):
        row: dict[str, Any] = {"label": label, "mean_rank": float(np.mean(ranks[:, index]))}
        for rank in range(1, len(labels) + 1):
            row[f"rank_{rank}_probability"] = float(np.mean(rank_mass[:, index, rank - 1]))
        rows.append(row)
    return pd.DataFrame(rows)


def interpolate_response(
    spend_grid: np.ndarray,
    outcome_grid: np.ndarray,
    candidate_spend: Sequence[float],
) -> np.ndarray:
    """Linearly evaluate per-channel curves for each posterior draw.

    Args:
      spend_grid: grid rows x channels with NaN padding where a channel has no row.
      outcome_grid: chains x draws x grid rows x channels.
      candidate_spend: candidate spend by channel.

    Returns:
      chains x draws x channels; values outside native grid support are NaN.
    """
    spend = np.asarray(spend_grid, dtype=float)
    outcomes = np.asarray(outcome_grid, dtype=float)
    candidate = np.asarray(candidate_spend, dtype=float)
    if outcomes.ndim != 4 or spend.ndim != 2:
        raise ValueError("unexpected response-grid dimensions")
    chains, draws, rows, channels = outcomes.shape
    if spend.shape != (rows, channels) or candidate.shape != (channels,):
        raise ValueError("candidate response-grid shape mismatch")
    result = np.full((chains, draws, channels), np.nan, dtype=float)
    for channel in range(channels):
        valid = np.isfinite(spend[:, channel]) & np.isfinite(outcomes[0, 0, :, channel])
        xp = spend[valid, channel]
        if xp.size < 2:
            continue
        order = np.argsort(xp)
        xp = xp[order]
        if candidate[channel] < xp[0] or candidate[channel] > xp[-1]:
            continue
        fp = outcomes[:, :, valid, channel][:, :, order]
        for chain in range(chains):
            for draw in range(draws):
                result[chain, draw, channel] = np.interp(
                    candidate[channel], xp, fp[chain, draw]
                )
    return result


def _local_grid_mroi(spend: np.ndarray, outcome: np.ndarray, target: np.ndarray) -> np.ndarray:
    """Finite-difference marginal ROI at a native grid allocation (USD/USD)."""
    chains, draws, _, channels = outcome.shape
    result = np.full((chains, draws, channels), np.nan, dtype=float)
    for channel in range(channels):
        valid = np.isfinite(spend[:, channel]) & np.isfinite(outcome[0, 0, :, channel])
        x = spend[valid, channel]
        order = np.argsort(x)
        x = x[order]
        y = outcome[:, :, valid, channel][:, :, order]
        for chain in range(chains):
            for draw in range(draws):
                idx = int(np.argmin(np.abs(x - target[chain, draw, channel])))
                left = max(0, min(idx, len(x) - 2))
                dx = x[left + 1] - x[left]
                if dx > 0:
                    result[chain, draw, channel] = (y[chain, draw, left + 1] - y[chain, draw, left]) / dx
    return result


def _native_bounds(
    historical: np.ndarray, budget: float, constraint: float, round_factor: int
) -> tuple[np.ndarray, np.ndarray]:
    """Match Meridian's rounded channel-bound construction for fixed budget."""
    allocated = budget * (historical / np.sum(historical))
    lower = np.round(allocated * (1.0 - constraint), round_factor)
    upper = np.round(allocated * (1.0 + constraint), round_factor)
    return lower, upper


def _evaluate_objective(channel_outcome: np.ndarray) -> np.ndarray:
    return np.sum(channel_outcome, axis=-1)


def _feasibility(spend: Sequence[float], lower: np.ndarray, upper: np.ndarray, tolerance: float) -> tuple[bool, list[str]]:
    values = np.asarray(spend, dtype=float)
    violated = [
        str(i)
        for i, (value, lo, hi) in enumerate(zip(values, lower, upper, strict=True))
        if value < lo - tolerance or value > hi + tolerance
    ]
    return not violated, violated


def _grid_outcome_at_optimized_spend(
    spend_grid: np.ndarray,
    draw_grid: np.ndarray,
    optimized_spend: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Extract outcomes and local slopes at a native optimizer result."""
    chains, draws, rows, channels = draw_grid.shape
    channel_outcomes = np.full((chains, draws, channels), np.nan)
    channel_mroi = np.full_like(channel_outcomes, np.nan)
    for channel in range(channels):
        valid = np.isfinite(spend_grid[:, channel])
        x = spend_grid[valid, channel]
        order = np.argsort(x)
        x = x[order]
        y = draw_grid[:, :, valid, channel][:, :, order]
        for chain in range(chains):
            for draw in range(draws):
                idx = int(np.argmin(np.abs(x - optimized_spend[chain, draw, channel])))
                if not np.isclose(x[idx], optimized_spend[chain, draw, channel], rtol=0.0, atol=1.0):
                    raise ValueError("Native optimizer selected spend not present in its grid")
                channel_outcomes[chain, draw, channel] = y[chain, draw, idx]
                left = max(0, min(idx, len(x) - 2))
                dx = x[left + 1] - x[left]
                if dx > 0:
                    channel_mroi[chain, draw, channel] = (
                        y[chain, draw, left + 1] - y[chain, draw, left]
                    ) / dx
    return channel_outcomes, channel_mroi


def _get_model_runtime():  # pragma: no cover - requires pinned Meridian extra
    try:
        from meridian import backend, constants
        from meridian.analysis import analyzer, optimizer, tensors
        from meridian.schema.serde import meridian_serde
    except ImportError as exc:
        raise RuntimeError(
            "Google Meridian 2.2.2 is required. Install with `pip install -e '.[mmm,dev]'`."
        ) from exc
    return backend, constants, analyzer, optimizer, tensors, meridian_serde


def _summarize_matrix(values: np.ndarray, labels: Sequence[str]) -> list[dict[str, Any]]:
    rows = []
    for index, label in enumerate(labels):
        summary = summarize_draws(values[..., index])
        rows.append({"channel": label, **summary})
    return rows


def run_posterior_allocation_assessment(
    *,
    model_path: str | Path,
    baseline_csv: str | Path,
    optimized_csv: str | Path,
    posterior_diagnostics_path: str | Path,
    rhat_by_parameter_path: str | Path,
    output_dir: str | Path,
    source_model_run_id: int,
    source_model_artifact_id: int,
    source_model_artifact_sha256: str,
    source_model_code_commit: str,
    analysis_code_commit: str,
    analysis_workflow_run_id: int | None,
    source_dataset_commit: str,
    source_dataset_blob_sha1: str,
    meridian_version: str = EXPECTED_MERIDIAN_VERSION,
    analysis_seed: int = 2026,
    grid_gtol: float = DEFAULT_GRID_GTOL,
    batch_size: int = DEFAULT_BATCH_SIZE,
    progress_every: int = 10,
) -> dict[str, Any]:
    """Run posterior draw-wise native Meridian optimization and fixed allocation audits."""
    started = time.perf_counter()
    if meridian_version != EXPECTED_MERIDIAN_VERSION:
        raise ValueError(f"Expected Meridian {EXPECTED_MERIDIAN_VERSION}, got {meridian_version}")
    if not 0.0 < grid_gtol < 1.0:
        raise ValueError("grid_gtol must be in (0, 1)")
    if batch_size < 1:
        raise ValueError("batch_size must be positive")

    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    model_file = Path(model_path)
    diagnostics = _load_json(posterior_diagnostics_path)
    posterior_manifest = _load_json(Path(posterior_diagnostics_path).parent / "run_manifest.json")
    model_manifest = posterior_manifest.get("meridian", {})
    if posterior_manifest.get("dataset_source_commit") != source_dataset_commit:
        raise ValueError("Source dataset commit does not match the primary model manifest")
    if posterior_manifest.get("dataset_git_blob_sha1") != source_dataset_blob_sha1:
        raise ValueError("Source dataset Git blob SHA-1 does not match the primary model manifest")
    if model_manifest.get("framework_version") != EXPECTED_MERIDIAN_VERSION:
        raise ValueError("Source run manifest does not identify Meridian 2.2.2")
    if model_manifest.get("profile") != "standard":
        raise ValueError("Source model is not from the standard sampling profile")
    if model_manifest.get("optimization_start") != "2021-01-25" or model_manifest.get("optimization_end") != "2023-10-16":
        raise ValueError("Source model optimization period differs from the specified training-only window")
    if model_manifest.get("holdout_start") != "2023-10-23" or model_manifest.get("holdout_end") != "2024-01-15":
        raise ValueError("Source model holdout boundary differs from the reserved final 13 weeks")
    if model_manifest.get("holdout_kpi_excluded_from_likelihood") is not True:
        raise ValueError("Source manifest does not confirm holdout KPI exclusion")

    expected_profile = {
        "chains": 4,
        "adapt_draws_per_chain": 1000,
        "burnin_draws_per_chain": 500,
        "kept_draws_per_chain": 1000,
        "prior_draws": 500,
        "seed": 2026,
    }
    for key, expected in expected_profile.items():
        if model_manifest.get(key) != expected:
            raise ValueError(f"Source sampling setting {key}={model_manifest.get(key)!r}; expected {expected}")

    backend, constants, analyzer_module, optimizer_module, tensors_module, meridian_serde = _get_model_runtime()
    print("Loading saved Meridian model artifact; no model fitting or sampling will be run.", flush=True)
    mmm = meridian_serde.load_meridian(str(model_file))
    if getattr(mmm, "inference_data", None) is None or "posterior" not in mmm.inference_data.groups():
        raise ValueError("Serialized Meridian model has no posterior group")
    posterior = mmm.inference_data.posterior
    chains = int(posterior.sizes.get("chain", 0))
    draws = int(posterior.sizes.get("draw", 0))
    if (chains, draws) != (4, 1000):
        raise ValueError(f"Saved posterior shape is {(chains, draws)}, expected (4, 1000)")
    if "sample_stats" not in mmm.inference_data.groups() or "diverging" not in mmm.inference_data.sample_stats:
        raise ValueError("Saved inference data is missing sampler divergence indicators")
    divergence_array = np.asarray(mmm.inference_data.sample_stats["diverging"].values, dtype=bool)
    if divergence_array.size != chains * draws:
        raise ValueError("Sampler divergence array does not cover all posterior chain/draw samples")
    sampler_divergences = int(divergence_array.sum())

    gate = _posterior_gate(diagnostics, rhat_by_parameter_path, sampler_divergences)
    expected_channels = tuple(str(channel) for channel in mmm.input_data.get_all_paid_channels())
    if expected_channels != EXPECTED_CHANNELS:
        raise ValueError(f"Unexpected paid channel order: {expected_channels}")
    if int(mmm.model_context.n_rf_channels) != 0 or int(mmm.model_context.n_media_channels) != 5:
        raise ValueError("This analysis currently supports the five paid media channels only (no RF channels)")

    baseline_metrics_export = _load_exported_mean_metrics(baseline_csv, expected_channels)
    optimized_metrics_export = _load_exported_mean_metrics(optimized_csv, expected_channels)
    baseline_export = {channel: baseline_metrics_export[channel]["spend"] for channel in expected_channels}
    optimized_export = {channel: optimized_metrics_export[channel]["spend"] for channel in expected_channels}

    analyzer = analyzer_module.Analyzer(mmm)
    budget_optimizer = optimizer_module.BudgetOptimizer(mmm)
    training_start = str(model_manifest["optimization_start"])
    training_end = str(model_manifest["optimization_end"])
    print(
        f"Creating Meridian posterior-mean spend grid for {training_start} through {training_end}; "
        f"grid gtol={grid_gtol}.",
        flush=True,
    )
    grid = budget_optimizer.create_optimization_grid(
        use_posterior=True,
        start_date=training_start,
        end_date=training_end,
        spend_constraint_lower=0.50,
        spend_constraint_upper=0.50,
        use_optimal_frequency=False,
        use_kpi=False,
        gtol=grid_gtol,
        batch_size=batch_size,
    )
    channels = list(grid.channels)
    historical = np.asarray(grid.historical_spend, dtype=float)
    unrounded_historical_budget = float(np.sum(historical))
    native_rounded_budget = float(np.sum(np.round(historical, grid.round_factor)))
    # Meridian rounds each channel before preserving its fixed total budget.
    # Rebase fixed candidate mixes to that identical rounded total.
    total_budget = native_rounded_budget
    baseline_export_spend_before_rebalance = np.array(
        [baseline_export[channel] for channel in expected_channels], dtype=float
    )
    baseline_spend, historical_budget_rebalancing_factor = rebalance_candidate_spend(
        historical, total_budget
    )
    existing_spend_raw = np.array([optimized_export[channel] for channel in expected_channels], dtype=float)
    existing_point_spend, existing_budget_rebalancing_factor = rebalance_candidate_spend(
        existing_spend_raw, total_budget
    )
    spend_grid = np.asarray(grid.spend_grid.values, dtype=float)
    mean_response_grid = np.asarray(grid.incremental_outcome_grid.values, dtype=float)
    if spend_grid.shape != mean_response_grid.shape or spend_grid.shape[1] != len(channels):
        raise ValueError("Meridian optimization grid has inconsistent spend/outcome dimensions")
    if int(len(grid.selected_times or [])) != 143:
        raise ValueError("Meridian optimizer grid does not cover exactly 143 training weeks")
    if abs(sum(baseline_export.values()) - total_budget) > total_budget * 0.005:
        raise ValueError("Exported historical baseline does not reconcile to loaded model optimizer spend")
    if abs(sum(optimized_export.values()) - total_budget) > total_budget * 0.005:
        raise ValueError("Exported point-estimate optimized allocation does not preserve the fixed budget")
    for channel_index, channel in enumerate(channels):
        if abs(baseline_export[channel] - historical[channel_index]) > 200_000:
            raise ValueError(f"Historical export does not reconcile to model spend for {channel}")

    # Read and fill exactly the same paid-channel performance inputs used by the native optimizer.
    filled_data = tensors_module.DataTensors().validate_and_fill_missing_data(
        required_tensors_names=constants.PERFORMANCE_DATA + (constants.TIME,),
        model_context=mmm.model_context,
    )
    grid_rows = int(spend_grid.shape[0])
    draw_grid = np.full((chains, draws, grid_rows, len(channels)), np.nan, dtype=np.float64)
    media = filled_data.media
    if media is None:
        raise ValueError("Loaded model has no paid media tensor")
    selected_times = list(grid.selected_times or [])
    for row_index in range(grid_rows):
        row_spend = spend_grid[row_index]
        multipliers = np.divide(
            row_spend,
            historical,
            out=np.zeros_like(historical),
            where=np.isfinite(row_spend) & (historical > 0),
        )
        scaled_media = backend.to_tensor(multipliers, dtype=backend.float_dtype) * media
        new_data = tensors_module.DataTensors(
            media=scaled_media,
            reach=filled_data.reach,
            frequency=filled_data.frequency,
            revenue_per_kpi=filled_data.revenue_per_kpi,
            time=filled_data.time,
        )
        values = analyzer.incremental_outcome(
            use_posterior=True,
            new_data=new_data,
            selected_geos=grid.selected_geos,
            selected_times=selected_times,
            aggregate_geos=True,
            aggregate_times=True,
            use_kpi=False,
            include_non_paid_channels=False,
            batch_size=batch_size,
        )
        values = np.asarray(values, dtype=np.float64)
        if values.shape != (chains, draws, len(channels)):
            raise ValueError(f"Meridian incremental_outcome returned unexpected shape {values.shape}")
        for channel_index in range(len(channels)):
            if np.isfinite(row_spend[channel_index]):
                draw_grid[:, :, row_index, channel_index] = values[:, :, channel_index]
        if (row_index + 1) % max(1, progress_every) == 0 or row_index + 1 == grid_rows:
            print(
                f"Evaluated response grid row {row_index + 1}/{grid_rows} across "
                f"{chains * draws} posterior draws.",
                flush=True,
            )
    print(f"Evaluated {grid_rows} native spend-grid rows across all {chains * draws} posterior draws.", flush=True)

    # Cross-check custom preserved-draw calculations against Meridian's own posterior-mean grid.
    draw_grid_mean = np.nanmean(draw_grid, axis=(0, 1))
    valid = np.isfinite(mean_response_grid) & np.isfinite(draw_grid_mean)
    grid_difference = np.abs(draw_grid_mean[valid] - mean_response_grid[valid])
    grid_relative_error = np.divide(
        grid_difference,
        np.maximum(np.abs(mean_response_grid[valid]), 1.0),
    )
    max_grid_absolute_error = float(np.max(grid_difference)) if grid_difference.size else None
    max_grid_relative_error = float(np.max(grid_relative_error)) if grid_relative_error.size else None
    grid_reconciles = bool(
        grid_difference.size > 0
        and np.allclose(draw_grid_mean[valid], mean_response_grid[valid], rtol=1e-3, atol=1.0)
    )
    if not grid_reconciles:
        raise ValueError(
            "Preserved draw-level Analyzer.incremental_outcome does not reconcile to "
            "Meridian's native posterior-mean optimization grid; refusing optimization. "
            f"max_abs_error={max_grid_absolute_error}, max_relative_error={max_grid_relative_error}"
        )

    # The original allocation export is a separate reconciliation target at the source's $100k grid.
    native_mean_results: dict[str, dict[str, Any]] = {}
    source_step_size = float(grid.spend_step_size)
    for scenario_name, constraint in SCENARIOS.items():
        mean_solution = grid.optimize(
            optimizer_module.FixedBudgetScenario(total_budget=None),
            spend_constraint_lower=constraint,
            spend_constraint_upper=constraint,
        )
        mean_spend = np.asarray(mean_solution["optimized"].values, dtype=float)
        if abs(float(np.sum(mean_spend)) - native_rounded_budget) > max(source_step_size * 1e-6, 1.0):
            raise ValueError("Native posterior-mean optimizer did not preserve the rounded fixed budget")
        mean_outcomes = interpolate_response(spend_grid, draw_grid_mean[None, None, ...], mean_spend)
        if not np.isfinite(mean_outcomes).all():
            raise ValueError(f"Native mean-grid optimum for {scenario_name} is outside response-grid support")
        native_mean_results[scenario_name] = {
            "spend": mean_spend.tolist(),
            "objective": float(np.sum(mean_outcomes[0, 0])),
            "spend_step_size": source_step_size,
            "rounded_fixed_budget": native_rounded_budget,
        }

    scenario_draws: dict[str, dict[str, np.ndarray]] = {}
    optimized_records: list[dict[str, Any]] = []
    objective_records: list[dict[str, Any]] = []
    optimized_rank_tables: list[pd.DataFrame] = []
    roi_rank_tables: list[pd.DataFrame] = []
    mroi_rank_tables: list[pd.DataFrame] = []
    contribution_rank_tables: list[pd.DataFrame] = []
    tolerance = max(source_step_size * 1e-6, 1.0)
    for scenario_name, constraint in SCENARIOS.items():
        lower, upper = _native_bounds(historical, unrounded_historical_budget, constraint, grid.round_factor)
        spend_draws = np.empty((chains, draws, len(channels)), dtype=float)
        outcome_draws = np.empty_like(spend_draws)
        mroi_draws = np.empty_like(spend_draws)
        for chain in range(chains):
            for draw in range(draws):
                spend = _optimize_single_draw(
                    grid, optimizer_module, draw_grid[chain, draw], constraint
                )
                spend_draws[chain, draw] = spend
                if abs(float(np.sum(spend)) - native_rounded_budget) > tolerance:
                    raise ValueError("Draw-wise native optimizer did not preserve Meridian's rounded fixed budget")
                feasible, violated = _feasibility(spend, lower, upper, tolerance)
                if not feasible:
                    raise ValueError(
                        f"Native Meridian optimizer returned infeasible {scenario_name} allocation: {violated}"
                    )
                channel_outcomes, channel_mroi = _grid_outcome_at_optimized_spend(
                    spend_grid, draw_grid[chain : chain + 1, draw : draw + 1], spend[None, None, :]
                )
                outcome_draws[chain, draw] = channel_outcomes[0, 0]
                mroi_draws[chain, draw] = channel_mroi[0, 0]
                objective = float(np.sum(channel_outcomes[0, 0]))
                objective_records.append(
                    {
                        "scenario": scenario_name,
                        "chain": chain,
                        "draw": draw,
                        "objective_incremental_revenue": objective,
                    }
                )
                for channel_index, channel in enumerate(channels):
                    value = float(spend[channel_index])
                    optimized_records.append(
                        {
                            "scenario": scenario_name,
                            "chain": chain,
                            "draw": draw,
                            "channel": channel,
                            "spend": value,
                            "share": value / total_budget,
                            "change_from_historical": value - historical[channel_index],
                            "change_from_historical_pct": value / historical[channel_index] - 1.0,
                            "change_from_existing_point_estimate": value - existing_point_spend[channel_index],
                            "change_from_existing_point_estimate_pct": value / existing_point_spend[channel_index] - 1.0,
                            "incremental_revenue": float(channel_outcomes[0, 0, channel_index]),
                            "roi": float(channel_outcomes[0, 0, channel_index] / value),
                            "grid_marginal_roi": float(channel_mroi[0, 0, channel_index]),
                            "lower_bound": float(lower[channel_index]),
                            "upper_bound": float(upper[channel_index]),
                            "binding_lower": bool(abs(value - lower[channel_index]) <= tolerance),
                            "binding_upper": bool(abs(value - upper[channel_index]) <= tolerance),
                        }
                    )
                if (draw + 1) % 250 == 0:
                    print(
                        f"Completed {scenario_name}: chain {chain + 1}/{chains}, "
                        f"draw {draw + 1}/{draws}.",
                        flush=True,
                    )
            print(f"Completed native draw-wise {scenario_name}: chain {chain + 1}/{chains}.", flush=True)
        scenario_draws[scenario_name] = {
            "spend": spend_draws,
            "outcome": outcome_draws,
            "mroi": mroi_draws,
            "objective": _evaluate_objective(outcome_draws),
        }
        optimized_rank_tables.append(
            rank_probabilities(spend_draws.reshape(-1, len(channels)), channels).assign(scenario=scenario_name, rank_basis="optimized_spend")
        )
        roi_rank_tables.append(
            rank_probabilities(
                (outcome_draws / spend_draws).reshape(-1, len(channels)), channels
            ).assign(scenario=scenario_name, rank_basis="optimized_roi")
        )
        mroi_rank_tables.append(
            rank_probabilities(mroi_draws.reshape(-1, len(channels)), channels).assign(scenario=scenario_name, rank_basis="grid_marginal_roi")
        )
        contribution_rank_tables.append(
            rank_probabilities(outcome_draws.reshape(-1, len(channels)), channels).assign(
                scenario=scenario_name, rank_basis="incremental_revenue_contribution"
            )
        )

    # Fixed candidate mixes are evaluated separately after rebasing to the rounded native total.
    existing_spend = existing_point_spend.copy()
    equal_spend = np.repeat(total_budget / len(channels), len(channels))
    fixed_candidates = {
        "historical_allocation": baseline_spend,
        "existing_point_estimate_optimized": existing_spend,
        "equal_weight_assumption": equal_spend,
    }
    fixed_candidate_records: list[dict[str, Any]] = []
    fixed_candidate_channel_records: list[dict[str, Any]] = []
    fixed_channel_draws: dict[str, np.ndarray] = {}
    fixed_objectives: dict[str, np.ndarray] = {}
    candidate_assessment: dict[str, Any] = {}
    for candidate_name, candidate_spend in fixed_candidates.items():
        within_grid = all(
            np.nanmin(spend_grid[:, index]) <= candidate_spend[index] <= np.nanmax(spend_grid[:, index])
            for index in range(len(channels))
        )
        if not within_grid:
            candidate_assessment[candidate_name] = {
                "status": "NOT_ASSESSED",
                "reason": "One or more candidate channel spends are outside the native ±50% response grid; no extrapolation was performed.",
                "spend": candidate_spend.tolist(),
            }
            continue
        if abs(float(np.sum(candidate_spend)) - total_budget) > total_budget * 1e-8:
            raise ValueError(f"Fixed candidate {candidate_name} does not preserve the exact source-model budget")
        multipliers = candidate_spend / historical
        scaled_media = backend.to_tensor(multipliers, dtype=backend.float_dtype) * media
        fixed_data = tensors_module.DataTensors(
            media=scaled_media,
            reach=filled_data.reach,
            frequency=filled_data.frequency,
            revenue_per_kpi=filled_data.revenue_per_kpi,
            time=filled_data.time,
        )
        channel_draws = np.asarray(
            analyzer.incremental_outcome(
                use_posterior=True,
                new_data=fixed_data,
                selected_geos=grid.selected_geos,
                selected_times=selected_times,
                aggregate_geos=True,
                aggregate_times=True,
                use_kpi=False,
                include_non_paid_channels=False,
                batch_size=batch_size,
            ),
            dtype=np.float64,
        )
        if channel_draws.shape != (chains, draws, len(channels)) or not np.isfinite(channel_draws).all():
            raise ValueError(f"Fixed candidate {candidate_name} did not return a complete finite posterior response")
        objective_draws = _evaluate_objective(channel_draws)
        candidate_spend_draws = np.broadcast_to(candidate_spend, (chains, draws, len(channels)))
        candidate_mroi_draws = _local_grid_mroi(spend_grid, draw_grid, candidate_spend_draws)
        fixed_channel_draws[candidate_name] = channel_draws
        fixed_objectives[candidate_name] = objective_draws
        candidate_assessment[candidate_name] = {
            "status": "EVALUATED_FIXED_ALLOCATION",
            "spend": candidate_spend.tolist(),
            "share": (candidate_spend / total_budget).tolist(),
            "source_export_spend_before_rebalance": (
                baseline_export_spend_before_rebalance.tolist()
                if candidate_name == "historical_allocation"
                else existing_spend_raw.tolist()
                if candidate_name == "existing_point_estimate_optimized"
                else None
            ),
            "budget_rebalancing_factor": (
                historical_budget_rebalancing_factor
                if candidate_name == "historical_allocation"
                else existing_budget_rebalancing_factor
                if candidate_name == "existing_point_estimate_optimized"
                else 1.0
            ),
            "objective_summary": summarize_draws(objective_draws),
            "objective_lower_5pct_expected_value": lower_tail_expected_value(objective_draws, 0.05),
            "probability_outperforms_historical": (
                0.0
                if candidate_name == "historical_allocation"
                else float(np.mean(objective_draws > fixed_objectives["historical_allocation"]))
            ),
            "probability_inferior_to_historical": (
                0.0
                if candidate_name == "historical_allocation"
                else float(np.mean(objective_draws < fixed_objectives["historical_allocation"]))
            ),
            "channel_incremental_revenue_summary": _summarize_matrix(channel_draws, channels),
            "channel_roi_summary": _summarize_matrix(channel_draws / candidate_spend[None, None, :], channels),
            "channel_grid_mroi_summary": _summarize_matrix(candidate_mroi_draws, channels),
            "is_optimizer_output": False,
            "interpretation": "Posterior evaluation of a fixed candidate allocation; not a distribution of optimized allocations.",
        }
        for chain in range(chains):
            for draw in range(draws):
                objective = float(objective_draws[chain, draw])
                fixed_candidate_records.append(
                    {
                        "candidate": candidate_name,
                        "chain": chain,
                        "draw": draw,
                        "objective_incremental_revenue": objective,
                    }
                )
                for channel_index, channel in enumerate(channels):
                    fixed_candidate_channel_records.append(
                        {
                            "candidate": candidate_name,
                            "chain": chain,
                            "draw": draw,
                            "channel": channel,
                            "spend": float(candidate_spend[channel_index]),
                            "share": float(candidate_spend[channel_index] / total_budget),
                            "incremental_revenue": float(channel_draws[chain, draw, channel_index]),
                            "roi": float(channel_draws[chain, draw, channel_index] / candidate_spend[channel_index]),
                            "grid_marginal_roi": float(candidate_mroi_draws[chain, draw, channel_index]),
                        }
                    )

    export_reconciliation: dict[str, Any] = {}
    for candidate_name, export_metrics in (
        ("historical_allocation", baseline_metrics_export),
        ("existing_point_estimate_optimized", optimized_metrics_export),
    ):
        if candidate_name not in fixed_objectives:
            export_reconciliation[candidate_name] = {"status": "NOT_ASSESSED"}
            continue
        channel_draws = fixed_channel_draws[candidate_name]
        candidate_spend = baseline_spend if candidate_name == "historical_allocation" else existing_spend
        computed_means = np.mean(channel_draws, axis=(0, 1))
        details = []
        for channel_index, channel in enumerate(channels):
            exported = export_metrics[channel]["incremental_outcome"]
            computed = float(computed_means[channel_index])
            absolute_error = abs(computed - exported)
            relative_error = absolute_error / max(abs(exported), 1.0)
            computed_roi = computed / candidate_spend[channel_index]
            exported_roi = export_metrics[channel]["roi"]
            roi_relative_error = abs(computed_roi - exported_roi) / max(abs(exported_roi), 1e-12)
            details.append(
                {
                    "channel": channel,
                    "exported_spend": export_metrics[channel]["spend"],
                    "evaluated_spend": float(candidate_spend[channel_index]),
                    "exported_incremental_outcome": exported,
                    "posterior_evaluation_mean": computed,
                    "absolute_error": absolute_error,
                    "relative_error": relative_error,
                    "exported_roi": exported_roi,
                    "posterior_evaluation_roi": computed_roi,
                    "roi_relative_error": roi_relative_error,
                }
            )
        max_relative_error = max(item["relative_error"] for item in details)
        max_absolute_error = max(item["absolute_error"] for item in details)
        max_roi_relative_error = max(item["roi_relative_error"] for item in details)
        reconciles = max(max_relative_error, max_roi_relative_error) <= 0.02
        export_reconciliation[candidate_name] = {
            "status": "RECONCILED_WITHIN_2PCT" if reconciles else "REVIEW_REQUIRED",
            "max_channel_relative_error": max_relative_error,
            "max_channel_roi_relative_error": max_roi_relative_error,
            "max_channel_absolute_error": max_absolute_error,
            "channels": details,
            "note": (
                "Fixed candidate outcome means are recalculated from the saved posterior and coarse native response grid; "
                "the point-optimized mix is budget-rebalanced proportionally to the model's exact historical total before evaluation."
            ),
        }

    constraint_rows: list[dict[str, Any]] = []
    for scenario_name, constraint in SCENARIOS.items():
        current = scenario_draws[scenario_name]
        best_objective = current["objective"].reshape(-1)
        historical_objective = fixed_objectives.get("historical_allocation")
        lower, upper = _native_bounds(historical, unrounded_historical_budget, constraint, grid.round_factor)
        for candidate_name, candidate_spend in fixed_candidates.items():
            row: dict[str, Any] = {
                "scenario": scenario_name,
                "constraint_fraction": constraint,
                "candidate": candidate_name,
                "candidate_type": "fixed_allocation_evaluation",
                "optimizer_rerun_for_candidate": False,
            }
            feasible, violated_indices = _feasibility(candidate_spend, lower, upper, tolerance)
            row["feasible_under_scenario_constraints"] = feasible
            row["violating_channels"] = [channels[int(index)] for index in violated_indices]
            if candidate_name not in fixed_objectives:
                row["assessment_status"] = "NOT_ASSESSED"
                row["reason"] = candidate_assessment[candidate_name]["reason"]
                constraint_rows.append(row)
                continue
            values = fixed_objectives[candidate_name].reshape(-1)
            row["assessment_status"] = "EVALUATED_FIXED_ALLOCATION"
            row.update({f"objective_{key}": value for key, value in summarize_draws(values).items() if key != "n"})
            row["probability_outperforms_historical"] = (
                float(np.mean(values > historical_objective.reshape(-1)))
                if historical_objective is not None and candidate_name != "historical_allocation"
                else (0.0 if candidate_name == "historical_allocation" else None)
            )
            row["probability_inferior_to_historical"] = (
                float(np.mean(values < historical_objective.reshape(-1)))
                if candidate_name != "historical_allocation"
                else 0.0
            )
            if feasible:
                # The comparator is the native discrete grid solution, not a
                # claim of continuous global optimality. Keep negative
                # differences visible rather than clipping them into a pass.
                regret = best_objective - values
                row["mean_native_optimizer_advantage_over_candidate"] = float(np.mean(regret))
                row["probability_native_optimizer_advantage_positive"] = float(np.mean(regret > 0))
                row["mean_positive_part_opportunity_cost"] = float(np.mean(np.maximum(regret, 0.0)))
                row["opportunity_cost_ci90_low"] = summarize_draws(regret)["ci90_low"]
                row["opportunity_cost_ci90_high"] = summarize_draws(regret)["ci90_high"]
                row["opportunity_cost_worst_5pct_expected_value"] = upper_tail_expected_value(regret, 0.05)
            else:
                row["mean_native_optimizer_advantage_over_candidate"] = None
                row["probability_native_optimizer_advantage_positive"] = None
                row["mean_positive_part_opportunity_cost"] = None
                row["opportunity_cost_ci90_low"] = None
                row["opportunity_cost_ci90_high"] = None
                row["opportunity_cost_worst_5pct_expected_value"] = None
                row["regret_status"] = "NOT_COMPARABLE_FIXED_ALLOCATION_INFEASIBLE"
            if not feasible:
                row["interpretation"] = (
                    "Fixed allocation is evaluated under the posterior response curves, but it is infeasible under this scenario's constraints; "
                    "it is not a candidate solution to this scenario."
                )
            constraint_rows.append(row)

    allocation_summary_rows: list[dict[str, Any]] = []
    binding_summary_rows: list[dict[str, Any]] = []
    for scenario_name, draw_values in scenario_draws.items():
        spends = draw_values["spend"].reshape(-1, len(channels))
        shares = spends / total_budget
        mrois = draw_values["mroi"].reshape(-1, len(channels))
        channel_outcomes = draw_values["outcome"].reshape(-1, len(channels))
        objectives = draw_values["objective"].reshape(-1)
        contribution_shares = np.divide(
            channel_outcomes, objectives[:, None],
            out=np.full_like(channel_outcomes, np.nan),
            where=np.abs(objectives[:, None]) > 1e-12,
        )
        rois = channel_outcomes / spends
        historical_objective = fixed_objectives["historical_allocation"].reshape(-1)
        contribution_rank_one = rank_probabilities(channel_outcomes, channels)["rank_1_probability"].to_numpy(dtype=float)
        for index, channel in enumerate(channels):
            spend_summary = summarize_draws(spends[:, index])
            share_summary = summarize_draws(shares[:, index])
            mroi_summary = summarize_draws(mrois[:, index])
            outcome_summary = summarize_draws(channel_outcomes[:, index])
            roi_summary = summarize_draws(rois[:, index])
            contribution_summary = summarize_draws(contribution_shares[:, index])
            allocation_summary_rows.append(
                {
                    "scenario": scenario_name,
                    "constraint_fraction": SCENARIOS[scenario_name],
                    "channel": channel,
                    **{f"spend_{key}": value for key, value in spend_summary.items()},
                    **{f"share_{key}": value for key, value in share_summary.items()},
                    **{f"incremental_revenue_{key}": value for key, value in outcome_summary.items()},
                    **{f"objective_contribution_share_{key}": value for key, value in contribution_summary.items()},
                    **{f"roi_{key}": value for key, value in roi_summary.items()},
                    "probability_largest_incremental_revenue_contributor": float(contribution_rank_one[index]),
                    **{f"grid_mroi_{key}": value for key, value in mroi_summary.items()},
                    "probability_spend_above_historical": float(np.mean(spends[:, index] > historical[index])),
                    "probability_spend_below_historical": float(np.mean(spends[:, index] < historical[index])),
                    "probability_spend_equal_historical": float(np.mean(spends[:, index] == historical[index])),
                    "probability_binding_lower": float(np.mean(np.isclose(spends[:, index], _native_bounds(historical, unrounded_historical_budget, SCENARIOS[scenario_name], grid.round_factor)[0][index], atol=tolerance, rtol=0))),
                    "probability_binding_upper": float(np.mean(np.isclose(spends[:, index], _native_bounds(historical, unrounded_historical_budget, SCENARIOS[scenario_name], grid.round_factor)[1][index], atol=tolerance, rtol=0))),
                    "probability_receiving_more_than_historical": float(np.mean(spends[:, index] > historical[index])),
                    "change_from_historical_summary": summarize_draws(spends[:, index] - historical[index]),
                    "change_from_historical_pct_summary": summarize_draws(spends[:, index] / historical[index] - 1.0),
                    "probability_spend_above_existing_point_estimate": float(np.mean(spends[:, index] > existing_point_spend[index])),
                }
            )
        lower, upper = _native_bounds(historical, unrounded_historical_budget, SCENARIOS[scenario_name], grid.round_factor)
        for index, channel in enumerate(channels):
            binding_summary_rows.append(
                {
                    "scenario": scenario_name,
                    "channel": channel,
                    "lower_bound": float(lower[index]),
                    "upper_bound": float(upper[index]),
                    "probability_lower_binding": float(np.mean(np.isclose(spends[:, index], lower[index], atol=tolerance, rtol=0))),
                    "probability_upper_binding": float(np.mean(np.isclose(spends[:, index], upper[index], atol=tolerance, rtol=0))),
                }
            )
        objectives = draw_values["objective"].reshape(-1)
        historical_objective_draws = fixed_objectives["historical_allocation"].reshape(-1)
        constraint_rows.append(
            {
                "scenario": scenario_name,
                "constraint_fraction": SCENARIOS[scenario_name],
                "candidate": "draw_wise_native_optimized_allocation",
                "candidate_type": "actual_draw_wise_meridian_native_grid_optimization",
                "optimizer_rerun_for_candidate": True,
                "assessment_status": "DRAW_WISE_OPTIMIZATION",
                "feasible_under_scenario_constraints": True,
                "objective_mean": float(np.mean(objectives)),
                "objective_median": float(np.median(objectives)),
                "objective_sd": float(np.std(objectives, ddof=1)),
                "objective_ci90_low": float(np.quantile(objectives, 0.05)),
                "objective_ci90_high": float(np.quantile(objectives, 0.95)),
                "probability_outperforms_historical": float(np.mean(objectives > historical_objective_draws)),
                "objective_lower_5pct_expected_value": lower_tail_expected_value(objectives, 0.05),
                "mean_objective_improvement_over_historical": float(np.mean(objectives - historical_objective_draws)),
                "probability_best_native_solution_below_historical": float(np.mean(objectives < historical_objective_draws)),
                "interpretation": "Actual draw-wise fixed-budget optimizations using the Meridian OptimizationGrid.optimize method on each saved posterior draw's response grid.",
            }
        )

    draw_objective_frame = pd.DataFrame(objective_records)
    for scenario_name, draw_values in scenario_draws.items():
        objective = draw_values["objective"].reshape(-1)
        historical_objective = fixed_objectives["historical_allocation"].reshape(-1)
        existing_objective = fixed_objectives.get("existing_point_estimate_optimized")
        draw_objective_frame.loc[
            draw_objective_frame["scenario"].eq(scenario_name), "historical_objective_incremental_revenue"
        ] = historical_objective
        if existing_objective is not None:
            draw_objective_frame.loc[
                draw_objective_frame["scenario"].eq(scenario_name), "existing_point_estimate_objective_incremental_revenue"
            ] = existing_objective.reshape(-1)
            draw_objective_frame.loc[
                draw_objective_frame["scenario"].eq(scenario_name), "regret_vs_existing_point_estimate"
            ] = objective - existing_objective.reshape(-1)
        draw_objective_frame.loc[
            draw_objective_frame["scenario"].eq(scenario_name), "regret_vs_historical"
        ] = objective - historical_objective
        draw_objective_frame.loc[
            draw_objective_frame["scenario"].eq(scenario_name), "outperforms_historical"
        ] = objective > historical_objective

    # Native mean-grid optima and the saved ±30% point solution are separately reconciled.
    # Compare like-for-like fixed-budget mixes: the archived proposal is normalized
    # to Meridian's rounded total before reporting the grid discretization delta.
    source_solution = existing_point_spend.copy()
    reference_solution = native_mean_results["reference_30"]["spend"]
    reference_delta = np.asarray(reference_solution) - source_solution
    reference_reconciliation = {
        "saved_export_channel_spend": source_solution.tolist(),
        "native_mean_grid_channel_spend": reference_solution,
        "channel_spend_difference": reference_delta.tolist(),
        "max_absolute_channel_difference": float(np.max(np.abs(reference_delta))),
        "grid_step_size": source_step_size,
        "reconciles_within_one_coarse_grid_step": bool(np.max(np.abs(reference_delta)) <= source_step_size + tolerance),
        "note": "The reference comparison uses a 1M native spend grid (gtol 0.001) to make full draw-wise optimization tractable; the archived proposal used Meridian's finer $100k grid. Any residual difference is discretization, not a refit.",
    }

    # Output draw-level results: these are all 4,000 saved draws; no thinning or favorable filtering.
    mean_grid_rows = []
    for scenario_name, mean_result in native_mean_results.items():
        for channel_index, channel in enumerate(channels):
            mean_grid_rows.append(
                {
                    "scenario": scenario_name,
                    "constraint_fraction": SCENARIOS[scenario_name],
                    "channel": channel,
                    "native_mean_grid_optimized_spend": mean_result["spend"][channel_index],
                    "total_budget": total_budget,
                    "share": mean_result["spend"][channel_index] / total_budget,
                    "optimizer_type": "Meridian OptimizationGrid.optimize on posterior-mean grid",
                }
            )
    pd.DataFrame(mean_grid_rows).to_csv(output / "mean_grid_optimized_allocations.csv", index=False)
    pd.DataFrame(optimized_records).to_csv(output / "draw_level_optimized_allocations.csv", index=False)
    draw_objective_frame.to_csv(output / "draw_level_portfolio_objectives.csv", index=False)
    pd.DataFrame(fixed_candidate_records).to_csv(output / "fixed_candidate_draw_evaluations.csv", index=False)
    pd.DataFrame(fixed_candidate_channel_records).to_csv(output / "fixed_candidate_channel_draws.csv", index=False)
    pd.DataFrame(allocation_summary_rows).to_csv(output / "channel_allocation_summary.csv", index=False)
    pd.concat(optimized_rank_tables, ignore_index=True).to_csv(output / "channel_spend_rank_probabilities.csv", index=False)
    pd.concat(roi_rank_tables, ignore_index=True).to_csv(output / "channel_roi_rank_probabilities.csv", index=False)
    pd.concat(mroi_rank_tables, ignore_index=True).to_csv(output / "channel_mroi_rank_probabilities.csv", index=False)
    pd.concat(contribution_rank_tables, ignore_index=True).to_csv(output / "channel_contribution_rank_probabilities.csv", index=False)
    pd.DataFrame(binding_summary_rows).to_csv(output / "constraint_binding_probabilities.csv", index=False)
    pd.DataFrame(constraint_rows).to_csv(output / "constraint_sensitivity_and_regret.csv", index=False)

    scenario_summaries: dict[str, Any] = {}
    for scenario_name, result in scenario_draws.items():
        objective = result["objective"].reshape(-1)
        spend = result["spend"].reshape(-1, len(channels))
        lower, upper = _native_bounds(historical, unrounded_historical_budget, SCENARIOS[scenario_name], grid.round_factor)
        stability = []
        for index, channel in enumerate(channels):
            stability.append(
                {
                    "channel": channel,
                    "probability_spend_above_historical": float(np.mean(spend[:, index] > historical[index])),
                    "probability_spend_below_historical": float(np.mean(spend[:, index] < historical[index])),
                    "probability_spend_equal_historical": float(np.mean(spend[:, index] == historical[index])),
                    "probability_spend_above_existing_point_estimate": float(
                        np.mean(spend[:, index] > existing_point_spend[index])
                    ),
                    "probability_largest_incremental_revenue_contributor": float(
                        rank_probabilities(result["outcome"].reshape(-1, len(channels)), channels)[
                            "rank_1_probability"
                        ].iloc[index]
                    ),
                    "probability_lower_constraint_binding": float(
                        np.mean(np.isclose(spend[:, index], lower[index], atol=tolerance, rtol=0))
                    ),
                    "probability_upper_constraint_binding": float(
                        np.mean(np.isclose(spend[:, index], upper[index], atol=tolerance, rtol=0))
                    ),
                }
            )
        scenario_summaries[scenario_name] = {
            "constraint_fraction": SCENARIOS[scenario_name],
            "optimizer_method": "Meridian OptimizationGrid.optimize applied separately to each posterior draw",
            "draw_count": int(chains * draws),
            "objective_incremental_revenue": summarize_draws(objective),
            "objective_lower_5pct_expected_value": lower_tail_expected_value(objective, 0.05),
            "objective_draw_influence": draw_influence_summary(objective),
            "chain_mean_objective": np.mean(result["objective"], axis=1).astype(float).tolist(),
            "chain_mean_objective_range": float(np.ptp(np.mean(result["objective"], axis=1))),
            "probability_outperforms_historical_allocation": float(np.mean(objective > fixed_objectives["historical_allocation"].reshape(-1))),
            "mean_objective_improvement_over_historical": float(
                np.mean(objective - fixed_objectives["historical_allocation"].reshape(-1))
            ),
            "probability_native_solution_below_historical": float(
                np.mean(objective < fixed_objectives["historical_allocation"].reshape(-1))
            ),
            "channel_spend_summary": _summarize_matrix(spend, channels),
            "channel_share_summary": _summarize_matrix(spend / total_budget, channels),
            "channel_incremental_revenue_summary": _summarize_matrix(result["outcome"].reshape(-1, len(channels)), channels),
            "channel_objective_contribution_share_summary": _summarize_matrix(
                np.divide(
                    result["outcome"].reshape(-1, len(channels)), objective[:, None],
                    out=np.full_like(result["outcome"].reshape(-1, len(channels)), np.nan),
                    where=np.abs(objective[:, None]) > 1e-12,
                ), channels
            ),
            "channel_roi_summary": _summarize_matrix(
                result["outcome"].reshape(-1, len(channels)) / spend, channels
            ),
            "channel_grid_mroi_summary": _summarize_matrix(result["mroi"].reshape(-1, len(channels)), channels),
            "channel_stability_probabilities": stability,
        }

    influence_rows = [
        {
            "scenario": name,
            "constraint_fraction": summary["constraint_fraction"],
            **summary["objective_draw_influence"],
            "chain_mean_objective": summary["chain_mean_objective"],
            "chain_mean_objective_range": summary["chain_mean_objective_range"],
        }
        for name, summary in scenario_summaries.items()
    ]
    pd.DataFrame(influence_rows).to_csv(output / "draw_influence_summary.csv", index=False)

    rank_outputs = {
        "optimized_spend": pd.concat(optimized_rank_tables, ignore_index=True).to_dict("records"),
        "optimized_roi": pd.concat(roi_rank_tables, ignore_index=True).to_dict("records"),
        "grid_marginal_roi": pd.concat(mroi_rank_tables, ignore_index=True).to_dict("records"),
        "incremental_revenue_contribution": pd.concat(contribution_rank_tables, ignore_index=True).to_dict("records"),
    }

    output_manifest = {
        "schema_version": "posterior-allocation-robustness.v1",
        "assessment_type": "posterior_draw_wise_budget_allocation_robustness",
        "created_by": "mmm-decision-lab",
        "analysis": {
            "code_commit": analysis_code_commit,
            "workflow_run_id": analysis_workflow_run_id,
            "elapsed_seconds": round(time.perf_counter() - started, 3),
        },
        "source_model": {
            "workflow_run_id": int(source_model_run_id),
            "artifact_id": int(source_model_artifact_id),
            "artifact_zip_sha256": source_model_artifact_sha256,
            "serialized_model_sha256": _sha256(model_file),
            "model_code_commit": source_model_code_commit,
            "meridian_version": EXPECTED_MERIDIAN_VERSION,
            "panel_source_commit": source_dataset_commit,
            "panel_source_blob_sha1": source_dataset_blob_sha1,
            "sampling": expected_profile,
            "chains": chains,
            "draws_per_chain": draws,
            "posterior_draws_used": chains * draws,
            "draw_selection_rule": "All 4 chains and all 1,000 retained draws per chain; no thinning, subsampling, or favorable filtering.",
            "model_diagnostic_gate": gate,
            "native_meridian_health_status": model_manifest.get("health_status"),
            "native_meridian_health_score": model_manifest.get("health_score"),
        },
        "optimization": {
            "optimization_start": training_start,
            "optimization_end": training_end,
            "optimization_weeks": len(selected_times),
            "holdout_start": model_manifest.get("holdout_start"),
            "holdout_end": model_manifest.get("holdout_end"),
            "holdout_weeks": model_manifest.get("holdout_weeks"),
            "holdout_kpi_used": False,
            "total_budget": total_budget,
            "unrounded_historical_total_budget": unrounded_historical_budget,
            "native_grid_rounded_fixed_budget": native_rounded_budget,
            "historical_budget_rebalancing_factor": historical_budget_rebalancing_factor,
            "existing_point_estimate_rebalancing_factor": existing_budget_rebalancing_factor,
            "channels": channels,
            "original_optimizer_constraints": [0.70, 1.30],
            "scenarios": {key: value for key, value in SCENARIOS.items()},
            "grid_gtol": grid_gtol,
            "grid_step_size": source_step_size,
            "spend_grid_rows": grid_rows,
            "analysis_seed": int(analysis_seed),
            "stochastic_analysis": False,
            "objective": "Sum of paid-channel incremental revenue (USD) over training dates, matching the model's fixed-budget Meridian optimization objective.",
            "mroi_definition": "Finite-difference slope of the posterior draw's native spend/outcome grid at the optimized spend; grid approximation, not a separate Analyzer.marginal_roi call.",
        },
        "native_grid_reconciliation": {
            "max_absolute_response_error": max_grid_absolute_error,
            "max_relative_response_error": max_grid_relative_error,
            "reconciles_to_meridian_posterior_mean_grid": grid_reconciles,
            "saved_point_allocation_comparison": reference_reconciliation,
        },
        "fixed_candidate_assessments": candidate_assessment,
        "excluded_geographic_posterior": {
            "assessment": "geographic_generalisation_holdout",
            "workflow_run_id": 47314525104,
            "artifact_id": 15831890320,
            "artifact_zip_sha256": "37bf22bba9bf888e8bb52b1fbcf2dbb8a1b14a2fd76ec0b79eff78d5891b8deb",
            "inference_data_sha256": "6af84d485378c9729c7624f3ad8d6d115956a5c3102b678eb39b89f6d1431b04",
            "panel_fingerprint_sha256": "3c89719240dfac038d58664285ffd68affbcaadef07f9d4c02c8dc485b007709",
            "training_geographies": 32,
            "heldout_geographies": 8,
            "temporal_holdout_combined": False,
            "temporal_coverage": "2021-01-25 through 2024-01-15 (all 156 weeks)",
            "status": "NOT_USED_INCOMPARABLE_TEMPORAL_BOUNDARY",
            "reason": (
                "The geographic-only fit uses all 156 weeks for its 32 training geographies; "
                "the final 13-week KPI values therefore contributed to this posterior. "
                "It cannot be used for a like-for-like allocation restricted to the primary "
                "model's 143-week temporal training window without violating the reserved holdout."
            ),
        },
        "source_export_reconciliation": export_reconciliation,
        "draw_wise_optimization": scenario_summaries,
        "channel_rank_probabilities": rank_outputs,
        "constraint_sensitivity": constraint_rows,
        "decision_evidence_eligible": bool(gate["decision_evidence_eligible"]),
        "disposition": "DESCRIPTIVE_ONLY_CONVERGENCE_GATE_FAILED" if not gate["decision_evidence_eligible"] else "DESCRIPTIVE_ONLY_PENDING_CAUSAL_AND_GOVERNANCE_REVIEW",
        "intended_use": "Educational posterior robustness assessment on simulated data only. Not a real-world campaign recommendation.",
        "approval_status": "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS",
        "elapsed_seconds": round(time.perf_counter() - started, 3),
    }
    (output / "posterior_allocation_robustness.json").write_text(
        json.dumps(output_manifest, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    _write_report(output_manifest, output)
    print(f"Posterior allocation assessment completed in {output_manifest['elapsed_seconds']} seconds.", flush=True)
    return output_manifest


def _write_report(result: Mapping[str, Any], output: Path) -> None:
    """Write a concise evidence-backed report from the machine-readable assessment."""
    gate = result["source_model"]["model_diagnostic_gate"]
    opt = result["optimization"]
    lines = [
        "# Posterior-aware budget allocation robustness assessment",
        "",
        f"**Disposition:** `{result['disposition']}`  ",
        f"**Approval:** `{result['approval_status']}`",
        "",
        "## Scope and provenance",
        "",
        f"- Source model run: `{result['source_model']['workflow_run_id']}`; artifact `{result['source_model']['artifact_id']}`.",
        f"- Serialized model SHA-256: `{result['source_model']['serialized_model_sha256']}`.",
        f"- Meridian: `{result['source_model']['meridian_version']}`; posterior draws: `{result['source_model']['posterior_draws_used']}` (all chains/draws; no thinning).",
        f"- Training-only optimization window: `{opt['optimization_start']}` to `{opt['optimization_end']}` ({opt['optimization_weeks']} weeks).",
        f"- Reserved holdout: `{opt['holdout_start']}` to `{opt['holdout_end']}`; holdout KPI not used for this analysis.",
        f"- Fixed total budget: `${opt['total_budget']:,.0f}`; native rounded grid total: `${opt['native_grid_rounded_fixed_budget']:,.0f}`; grid step: `${opt['grid_step_size']:,.0f}` (gtol {opt['grid_gtol']}).",
        "",
        "## Posterior diagnostic gate",
        "",
        f"- Status: `{gate['status']}`; decision-evidence eligible: `{gate['decision_evidence_eligible']}`.",
        f"- Maximum defined rank-normalized R-hat: `{gate['max_defined_rhat']}`; values above 1.01: `{gate['rhat_above_1_01_count']}`; undefined: `{gate['undefined_rhat_count']}`.",
        f"- Minimum bulk ESS: `{gate['minimum_bulk_ess']}`; minimum tail ESS: `{gate['minimum_tail_ess']}`.",
        f"- Divergences: `{gate['sampler_divergence_count']}`.",
        "",
        "The source posterior fails the existing convergence screen. This analysis is therefore descriptive and cannot establish a robust or decision-ready allocation. Meridian's native health status does not override the independent convergence evidence.",
        "",
        "## Draw-wise optimization method",
        "",
        "The saved Meridian 2.2.2 model was loaded without refitting. Meridian's native posterior-mean spend grid was built over the training period. `Analyzer.incremental_outcome` was evaluated at each grid point while retaining the chain and draw dimensions; the average response grid was reconciled against Meridian's own optimizer grid. For each posterior draw, the native `OptimizationGrid.optimize` method was then run under ±15%, ±30% and ±50% constraints. These are genuine draw-wise native-grid optimizer outputs, not fixed-allocation evaluations.",
        "Meridian 2.2.2 does not expose a public argument to replace the posterior-mean response grid with one draw's response values. The adapter therefore creates a fresh pinned `OptimizationGrid` dataclass copy with a draw-specific backing xarray grid and calls its native public `optimize` method; no optimizer algorithm or grid-search routine is reimplemented.",
        "",
        "The response grid uses a coarser $1M spend step (gtol 0.001) to make all 4,000 draw-wise optimizations tractable. At this precision Meridian rounds the $198.727M unrounded historical spend to a $199M fixed budget; the historical and archived point-estimate mixes are proportionally rebased to this same rounded total for paired objective comparisons. The archived point estimate used a finer $100k grid, so the reference-constraint mean-grid solution is reconciled to the archived proposal within one coarse-grid step. Per-channel mROI is a local finite-difference slope on this grid, not a separate continuous `Analyzer.marginal_roi` estimate.",
        "",
        "## Portfolio objective by constraint",
        "",
        "| Constraint | Mean incremental revenue | Median | 90% CrI | P(objective > historical) | Mean improvement | Lower-tail 5% expected revenue |",
        "|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for _scenario_name, summary in result["draw_wise_optimization"].items():
        objective = summary["objective_incremental_revenue"]
        lines.append(
            f"| ±{summary['constraint_fraction']:.0%} | ${objective['mean']:,.0f} | ${objective['median']:,.0f} | "
            f"[${objective['ci90_low']:,.0f}, ${objective['ci90_high']:,.0f}] | "
            f"{summary['probability_outperforms_historical_allocation']:.1%} | "
            f"${summary['mean_objective_improvement_over_historical']:,.0f} | "
            f"${summary['objective_lower_5pct_expected_value']:,.0f} |"
        )
    lines.extend(
        [
            "",
            "## Channel-level draw-wise allocation uncertainty",
            "",
            "Values below are posterior-draw summaries of actual Meridian-native draw-wise optimizations. Spend intervals are USD; share intervals are percentage points of the fixed budget.",
            "",
            "| Constraint | Channel | Spend median (90% CrI) | Share median (90% CrI) | P(spend > historical) | P(lower bound) | P(upper bound) | ROI median (90% CrI) | Grid mROI median (90% CrI) | Contribution share median (90% CrI) | P(largest contribution) |",
            "|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for _scenario_name, summary in result["draw_wise_optimization"].items():
        spend_by_channel = {row["channel"]: row for row in summary["channel_spend_summary"]}
        share_by_channel = {row["channel"]: row for row in summary["channel_share_summary"]}
        roi_by_channel = {row["channel"]: row for row in summary["channel_roi_summary"]}
        mroi_by_channel = {row["channel"]: row for row in summary["channel_grid_mroi_summary"]}
        contribution_by_channel = {row["channel"]: row for row in summary["channel_objective_contribution_share_summary"]}
        stability = {row["channel"]: row for row in summary["channel_stability_probabilities"]}
        for channel in opt["channels"]:
            spend_row = spend_by_channel[channel]
            share_row = share_by_channel[channel]
            roi_row = roi_by_channel[channel]
            mroi_row = mroi_by_channel[channel]
            contribution_row = contribution_by_channel[channel]
            stable_row = stability[channel]
            lines.append(
                f"| ±{summary['constraint_fraction']:.0%} | {channel} | "
                f"${spend_row['median']:,.0f} [${spend_row['ci90_low']:,.0f}, ${spend_row['ci90_high']:,.0f}] | "
                f"{share_row['median']:.2%} [{share_row['ci90_low']:.2%}, {share_row['ci90_high']:.2%}] | "
                f"{stable_row['probability_spend_above_historical']:.1%} | "
                f"{stable_row['probability_lower_constraint_binding']:.1%} | "
                f"{stable_row['probability_upper_constraint_binding']:.1%} | "
                f"{roi_row['median']:.3f} [{roi_row['ci90_low']:.3f}, {roi_row['ci90_high']:.3f}] | "
                f"{mroi_row['median']:.3f} [{mroi_row['ci90_low']:.3f}, {mroi_row['ci90_high']:.3f}] | "
                f"{contribution_row['median']:.1%} [{contribution_row['ci90_low']:.1%}, {contribution_row['ci90_high']:.1%}] | "
                f"{stable_row['probability_largest_incremental_revenue_contributor']:.1%} |"
            )
    lines.extend(
        [
            "",
            "## Rank uncertainty",
            "",
            "Rank 1 denotes the largest draw-level value. Tied values divide rank probability evenly across the tied positions, avoiding channel-order tie breaking. Full rank distributions are in the three rank-probability CSV exports.",
            "",
            "| Constraint | Channel | P(rank 1: spend) | P(rank 1: ROI) | P(rank 1: grid mROI) | P(rank 1: incremental revenue contribution) |",
            "|---:|---|---:|---:|---:|---:|",
        ]
    )
    rank_data = result["channel_rank_probabilities"]
    for _scenario_name, summary in result["draw_wise_optimization"].items():
        rank_tables = {
            basis: {
                row["label"]: row
                for row in rank_data[basis]
                if row["scenario"] == _scenario_name
            }
            for basis in ("optimized_spend", "optimized_roi", "grid_marginal_roi", "incremental_revenue_contribution")
        }
        for channel in opt["channels"]:
            values = [rank_tables[basis][channel]["rank_1_probability"] for basis in rank_tables]
            lines.append(
                f"| ±{summary['constraint_fraction']:.0%} | {channel} | "
                f"{values[0]:.1%} | {values[1]:.1%} | {values[2]:.1%} | {values[3]:.1%} |"
            )
    lines.extend(
        [
            "",
            "## Draw influence and objective concentration",
            "",
            "The influence screen keeps every saved draw in the posterior analysis. It reports the share of total draw objective contributed by the top 1% of draws, the mean change after removing only that upper tail, and a symmetric 1% trimmed mean as diagnostics of concentration. These calculations do not alter optimizer inputs or exclude any draws from the reported posterior distributions.",
            "",
            "| Constraint | Mean objective | Top 1% objective share | Top-tail share / equal-weight share | Mean change after top 1% removal | Chain mean objective range |",
            "|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for _scenario_name, summary in result["draw_wise_optimization"].items():
        influence = summary["objective_draw_influence"]
        top_share = influence["top_tail_share_of_total_objective"]
        top_multiple = influence["top_tail_share_multiple_of_equal_draw_weight"]
        mean_shift = influence["relative_mean_change_without_top_tail"]
        lines.append(
            f"| ±{summary['constraint_fraction']:.0%} | {chr(36)}{influence['objective_mean']:,.0f} | "
            f"{(f'{top_share:.1%}' if top_share is not None else '—')} | "
            f"{(f'{top_multiple:.2f}×' if top_multiple is not None else '—')} | "
            f"{(f'{mean_shift:+.2%}' if mean_shift is not None else '—')} | "
            f"{chr(36)}{summary['chain_mean_objective_range']:,.0f} |"
        )
    lines.extend(
        [
            "",
            "Channel contribution shares are draw-specific shares of the additive Meridian portfolio objective. They are model-conditional contribution ratios under the native grid's channel-additive objective, not interaction-aware causal attribution.",
        ]
    )
    lines.extend(
        [
            "",
            "## Fixed candidate posterior evaluations (not optimized draws)",
            "",
            "| Candidate | Status | Mean incremental revenue | 90% CrI | P(outperforms historical) | Lower-tail 5% expected revenue |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )
    for candidate_name, assessment in result["fixed_candidate_assessments"].items():
        if assessment["status"] != "EVALUATED_FIXED_ALLOCATION":
            lines.append(f"| {candidate_name} | {assessment['status']} | — | — | — | — |")
            continue
        objective = assessment["objective_summary"]
        lines.append(
            f"| {candidate_name} | {assessment['status']} | ${objective['mean']:,.0f} | "
            f"[${objective['ci90_low']:,.0f}, ${objective['ci90_high']:,.0f}] | "
            f"{assessment['probability_outperforms_historical']:.1%} | "
            f"${assessment['objective_lower_5pct_expected_value']:,.0f} |"
        )
    lines.extend(
        [
            "",
            "The historical and archived point-estimate mixes are fixed-allocation evaluations, not optimization distributions. The equal-weight assumption is shown as not assessed when its channel spend falls outside native ±50% response-grid support.",
            "The separate geographic sampler checkpoint (workflow 47314525104; artifact 15831890320) is not pooled into this posterior: its 32 training geographies use all 156 weeks and no temporal holdout is combined, so final-13-week KPI values have influenced those draws. Its model-conditional allocation would not be comparable to this primary 143-week training-only assessment.",
            "",
            "## Reconciliation to archived allocation exports",
            "",
            "| Fixed candidate | Status | Max channel outcome relative error | Max channel ROI relative error |",
            "|---|---|---:|---:|",
        ]
    )
    for candidate_name, check in result["source_export_reconciliation"].items():
        outcome_error = check.get("max_channel_relative_error")
        roi_error = check.get("max_channel_roi_relative_error")
        lines.append(
            f"| {candidate_name} | {check['status']} | "
            f"{(f'{outcome_error:.2%}' if outcome_error is not None else '—')} | "
            f"{(f'{roi_error:.2%}' if roi_error is not None else '—')} |"
        )
    mean_grid_check = result["native_grid_reconciliation"]["saved_point_allocation_comparison"]
    lines.extend(
        [
            "",
            f"The saved ±30% proposal's native posterior-mean grid comparison has maximum absolute channel spend difference `${mean_grid_check['max_absolute_channel_difference']:,.0f}` and reconciliation within one coarse grid step `{mean_grid_check['reconciles_within_one_coarse_grid_step']}`. The archived export used a finer grid; see the JSON manifest for the exact per-channel delta.",
            "",
            "## Constraint sensitivity and regret",
            "",
            "| Constraint | Fixed candidate | Feasible? | P(outperforms historical) | Mean native-solution advantage | Mean positive-part opportunity cost |",
            "|---:|---|---:|---:|---:|---:|",
        ]
    )
    for row in result["constraint_sensitivity"]:
        if row["candidate_type"] != "fixed_allocation_evaluation":
            continue
        feasible = row.get("feasible_under_scenario_constraints")
        advantage = row.get("mean_native_optimizer_advantage_over_candidate")
        opportunity = row.get("mean_positive_part_opportunity_cost")
        probability = row.get("probability_outperforms_historical")
        lines.append(
            f"| ±{row['constraint_fraction']:.0%} | {row['candidate']} | "
            f"{'Yes' if feasible else 'No'} | "
            f"{(f'{probability:.1%}' if probability is not None else '—')} | "
            f"{(f'${advantage:,.0f}' if advantage is not None else '—')} | "
            f"{(f'${opportunity:,.0f}' if opportunity is not None else '—')} |"
        )
    lines.extend(
        [
            "",
            "The comparator is a discrete greedy-grid solution, not a proof of a continuous global optimum; a negative objective difference can expose grid/greedy limitations and is not silently clipped. The positive-part opportunity-cost metric is separately reported. Regret is withheld when a fixed allocation is infeasible under the applicable constraint scenario.",
            "",
            "## Interpretation and limitations",
            "",
            "- The source data and outputs are simulated and conditional on the fitted model assumptions.",
            "- Meridian's optimizer maximizes modelled incremental revenue under channel bounds; this is not realized revenue or a causal effect.",
            "- The optimizer is a discrete greedy grid search; it is a native Meridian solution on the supplied grid, not a proof of a global optimum over continuous spend.",
            "- Baseline and point-estimate allocations evaluated over posterior draws are fixed-allocation comparisons; they are not optimization distributions.",
            "- Channel ranking distributions describe model-conditional allocations and grid-based ROI/mROI; convergence failure prevents a reliable recipient ranking conclusion.",
            "- `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS` remains in force.",
            "",
        ]
    )
    (output / "POSTERIOR_ALLOCATION_ROBUSTNESS_REPORT.md").write_text("\n".join(lines), encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--baseline-csv", type=Path, required=True)
    parser.add_argument("--optimized-csv", type=Path, required=True)
    parser.add_argument("--posterior-diagnostics", type=Path, required=True)
    parser.add_argument("--rhat-by-parameter", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source-model-run-id", type=int, required=True)
    parser.add_argument("--source-model-artifact-id", type=int, required=True)
    parser.add_argument("--source-model-artifact-sha256", required=True)
    parser.add_argument("--source-model-code-commit", required=True)
    parser.add_argument("--analysis-code-commit", required=True)
    parser.add_argument("--analysis-workflow-run-id", type=int)
    parser.add_argument("--source-dataset-commit", required=True)
    parser.add_argument("--source-dataset-blob-sha1", required=True)
    parser.add_argument("--analysis-seed", type=int, default=2026)
    parser.add_argument("--grid-gtol", type=float, default=DEFAULT_GRID_GTOL)
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    run_posterior_allocation_assessment(
        model_path=args.model,
        baseline_csv=args.baseline_csv,
        optimized_csv=args.optimized_csv,
        posterior_diagnostics_path=args.posterior_diagnostics,
        rhat_by_parameter_path=args.rhat_by_parameter,
        output_dir=args.output,
        source_model_run_id=args.source_model_run_id,
        source_model_artifact_id=args.source_model_artifact_id,
        source_model_artifact_sha256=args.source_model_artifact_sha256,
        source_model_code_commit=args.source_model_code_commit,
        analysis_code_commit=args.analysis_code_commit,
        analysis_workflow_run_id=args.analysis_workflow_run_id,
        source_dataset_commit=args.source_dataset_commit,
        source_dataset_blob_sha1=args.source_dataset_blob_sha1,
        analysis_seed=args.analysis_seed,
        grid_gtol=args.grid_gtol,
        batch_size=args.batch_size,
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
