"""Posterior-return and response-curve checks for Meridian allocations.

This module audits exported evidence. It does not fit Meridian or rerun its optimizer.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

RETURN_METRICS = ("incremental_outcome", "roi", "mroi")
STATISTIC_ALIASES = {
    "mean": "mean",
    "ci_lo": "ci_low",
    "ci_low": "ci_low",
    "ci_hi": "ci_high",
    "ci_high": "ci_high",
}


def _load_frame(source: str | Path | pd.DataFrame) -> pd.DataFrame:
    if isinstance(source, pd.DataFrame):
        return source.copy()
    path = Path(source)
    if not path.is_file():
        raise FileNotFoundError(f"Evidence CSV not found: {path}")
    return pd.read_csv(path)


def _columns(frame: pd.DataFrame) -> dict[str, str]:
    return {str(column).strip().casefold(): str(column) for column in frame.columns}


def extract_optimized_return_intervals(
    source: str | Path | pd.DataFrame,
    channels: list[str] | tuple[str, ...],
) -> dict[str, dict[str, Any]]:
    """Read posterior return intervals at the single optimizer-selected spend vector."""
    frame = _load_frame(source)
    names = _columns(frame)
    required = {"channel", "metric"}
    if not required.issubset(names):
        return {
            channel: {"status": "unavailable", "reason": "Optimized table lacks channel or metric coordinates."}
            for channel in channels
        }
    channel_col, metric_col = names["channel"], names["metric"]
    result: dict[str, dict[str, Any]] = {}
    for channel in channels:
        rows = frame[frame[channel_col].astype(str).eq(str(channel))].copy()
        rows["_statistic"] = rows[metric_col].astype(str).str.casefold().map(STATISTIC_ALIASES)
        rows = rows[rows["_statistic"].notna()]
        summary: dict[str, Any] = {
            "status": "available",
            "spend_interpretation": "fixed selected optimizer spend; not a posterior spend distribution",
            "selected_optimizer_spend": None,
            "spend_is_fixed_across_return_intervals": None,
        }
        spend_col = names.get("spend")
        if spend_col is not None:
            spend_values = pd.to_numeric(rows[spend_col], errors="coerce").dropna().to_numpy(dtype=float)
            if spend_values.size:
                summary["selected_optimizer_spend"] = float(spend_values[0])
                summary["spend_values_across_summary_rows"] = sorted(set(float(value) for value in spend_values))
                summary["spend_is_fixed_across_return_intervals"] = bool(
                    np.allclose(spend_values, spend_values[0], rtol=1e-9, atol=1e-6)
                )
                if not summary["spend_is_fixed_across_return_intervals"]:
                    summary["status"] = "review_required"
                    summary["reason"] = "Spend differs across posterior return summary rows; conditional fixed-spend interpretation is not established."
        for metric in RETURN_METRICS:
            column = names.get(metric)
            values: dict[str, float | None] = {}
            for statistic in ("mean", "ci_low", "ci_high"):
                value = None
                if column is not None:
                    selected = pd.to_numeric(
                        rows.loc[rows["_statistic"].eq(statistic), column],
                        errors="coerce",
                    ).dropna()
                    if not selected.empty:
                        value = float(selected.iloc[0])
                values[statistic] = value
            complete = all(values[key] is not None and np.isfinite(values[key])
                           for key in ("mean", "ci_low", "ci_high"))
            if complete:
                mean = float(values["mean"])
                low = float(values["ci_low"])
                high = float(values["ci_high"])
                if low > high:
                    complete = False
                else:
                    values.update(
                        width_to_abs_mean=(high - low) / max(abs(mean), 1e-12),
                        interval_crosses_zero=bool(low <= 0.0 <= high),
                    )
            summary[metric] = {
                **values,
                "status": "available" if complete else "unavailable",
            }
        available = [summary[name] for name in RETURN_METRICS if summary[name]["status"] == "available"]
        if not available:
            summary["status"] = "unavailable"
            summary["reason"] = "No complete posterior return interval was found in the optimized export."
        result[str(channel)] = summary
    return result


def review_response_curves(
    source: str | Path | pd.DataFrame | None,
    channels: list[str] | tuple[str, ...],
    optimized_spend: Mapping[str, float],
    *,
    credible_width_ratio_threshold: float = 1.0,
    boundary_fraction: float = 0.02,
) -> dict[str, Any]:
    """Evaluate support and local shape of posterior mean response curves."""
    if source is None:
        return {
            "status": "not_assessed",
            "reason": "No response_curves.csv was supplied.",
            "channels": {
                channel: {"status": "not_assessed", "reason": "Response curve evidence missing."}
                for channel in channels
            },
        }
    if credible_width_ratio_threshold <= 0:
        raise ValueError("credible_width_ratio_threshold must be positive.")
    if not 0.0 <= boundary_fraction < 0.5:
        raise ValueError("boundary_fraction must be in [0, 0.5).")
    try:
        frame = _load_frame(source)
    except (FileNotFoundError, pd.errors.EmptyDataError, OSError) as exc:
        return {
            "status": "unavailable",
            "reason": f"Response curve evidence could not be read: {type(exc).__name__}: {exc}",
            "channels": {
                channel: {"status": "unavailable", "reason": "Response curve evidence could not be read."}
                for channel in channels
            },
        }
    names = _columns(frame)
    required = {"channel", "metric", "spend", "incremental_outcome"}
    if not required.issubset(names):
        return {
            "status": "unavailable",
            "reason": f"Response curve CSV is missing required columns: {sorted(required - set(names))}.",
            "channels": {
                channel: {"status": "unavailable", "reason": "Response curve CSV has an incomplete schema."}
                for channel in channels
            },
        }
    channel_col, metric_col = names["channel"], names["metric"]
    spend_col, outcome_col = names["spend"], names["incremental_outcome"]
    frame[spend_col] = pd.to_numeric(frame[spend_col], errors="coerce")
    frame[outcome_col] = pd.to_numeric(frame[outcome_col], errors="coerce")
    frame["_metric"] = frame[metric_col].astype(str).str.casefold().map(STATISTIC_ALIASES)
    results: dict[str, dict[str, Any]] = {}
    for channel in channels:
        rows = frame[
            frame[channel_col].astype(str).eq(str(channel))
            & frame["_metric"].notna()
        ].copy()
        rows = rows.dropna(subset=[spend_col, outcome_col])
        if rows.empty:
            results[str(channel)] = {"status": "unavailable", "reason": "No usable response curve rows."}
            continue
        duplicates = rows.duplicated(subset=[spend_col, "_metric"])
        if duplicates.any():
            results[str(channel)] = {"status": "unavailable", "reason": "Duplicate spend/statistic response points."}
            continue
        pivot = rows.pivot(index=spend_col, columns="_metric", values=outcome_col).sort_index()
        if "mean" not in pivot.columns or len(pivot) < 3:
            results[str(channel)] = {"status": "unavailable", "reason": "Mean response curve requires at least three spend points."}
            continue
        x = pivot.index.to_numpy(dtype=float)
        mean = pivot["mean"].to_numpy(dtype=float)
        if not np.isfinite(x).all() or not np.isfinite(mean).all() or np.any(np.diff(x) <= 0):
            results[str(channel)] = {"status": "unavailable", "reason": "Spend grid or expected response contains invalid values."}
            continue
        proposed = float(optimized_spend[channel])
        support_low, support_high = float(x[0]), float(x[-1])
        supported = support_low <= proposed <= support_high
        near_boundary = (
            supported
            and min(proposed - support_low, support_high - proposed)
            <= boundary_fraction * max(support_high - support_low, 1e-12)
        )
        if supported:
            expected_at_proposal = float(np.interp(proposed, x, mean))
            lower = (
                float(np.interp(proposed, x, pivot["ci_low"].to_numpy(dtype=float)))
                if "ci_low" in pivot.columns and pivot["ci_low"].notna().all() else None
            )
            upper = (
                float(np.interp(proposed, x, pivot["ci_high"].to_numpy(dtype=float)))
                if "ci_high" in pivot.columns and pivot["ci_high"].notna().all() else None
            )
            width_ratio = (
                (upper - lower) / max(abs(expected_at_proposal), 1e-12)
                if lower is not None and upper is not None and lower <= upper else None
            )
            crosses_zero = bool(lower <= 0.0 <= upper) if lower is not None and upper is not None else None
            upper_index = int(np.searchsorted(x, proposed, side="right"))
            left_index = max(0, min(upper_index - 1, len(x) - 2))
            local_slope = float(
                (mean[left_index + 1] - mean[left_index]) /
                (x[left_index + 1] - x[left_index])
            )
        else:
            expected_at_proposal = lower = upper = width_ratio = local_slope = None
            crosses_zero = None

        slopes = np.diff(mean) / np.diff(x)
        tolerance = max(float(np.nanmax(np.abs(slopes))) * 0.02, 1e-12)
        negative_slope_share = float(np.mean(slopes < -tolerance))
        increasing_slope_share = float(np.mean(np.diff(slopes) > tolerance)) if len(slopes) > 1 else 0.0
        non_monotone = negative_slope_share > 0.05
        diminishing_returns_violation = increasing_slope_share > 0.10
        interval_unstable = (
            width_ratio is None
            or width_ratio >= credible_width_ratio_threshold
            or crosses_zero is True
        )
        reasons = []
        if not supported:
            reasons.append("optimized spend falls outside the exported response-curve grid")
        if near_boundary:
            reasons.append("optimized spend is close to a response-curve grid boundary")
        if non_monotone:
            reasons.append("expected response decreases over part of the spend grid")
        if diminishing_returns_violation:
            reasons.append("marginal response slope increases over part of the spend grid")
        if interval_unstable:
            reasons.append("posterior response interval at proposed spend is missing, crosses zero or is wide")
        results[str(channel)] = {
            "status": "review_required" if reasons else "screen_passed",
            "optimized_spend": proposed,
            "response_curve_spend_min": support_low,
            "response_curve_spend_max": support_high,
            "inside_response_curve_grid": bool(supported),
            "near_response_curve_boundary": bool(near_boundary),
            "expected_incremental_outcome_at_optimized_spend": expected_at_proposal,
            "posterior_interval_lower_at_optimized_spend": lower,
            "posterior_interval_upper_at_optimized_spend": upper,
            "posterior_interval_width_to_abs_mean": width_ratio,
            "posterior_interval_crosses_zero": crosses_zero,
            "local_expected_marginal_response": local_slope,
            "negative_slope_share": negative_slope_share,
            "increasing_marginal_slope_share": increasing_slope_share,
            "non_monotone_response_flag": bool(non_monotone),
            "diminishing_returns_shape_flag": bool(diminishing_returns_violation),
            "reasons": reasons,
        }
    statuses = [row["status"] for row in results.values()]
    overall = (
        "unavailable" if all(status == "unavailable" for status in statuses)
        else "review_required" if any(status in {"unavailable", "review_required"} for status in statuses)
        else "screen_passed"
    )
    return {
        "status": overall,
        "method": "Interpolation of exported posterior mean and interval response curves; finite-difference shape screening.",
        "channels": results,
        "interpretation": (
            "A screen_passed curve is only locally supported by the exported grid and interval checks. "
            "It is not evidence of causal response, converged posterior inference or a stable re-optimized allocation."
        ),
    }


def allocation_uncertainty_status(
    *,
    posterior_return_intervals_available: bool = False,
    posterior_return_intervals_complete: bool = False,
) -> dict[str, Any]:
    """Describe what the fixed-spend optimizer export cannot establish."""
    return {
        "status": "not_assessed",
        "optimized_spend_draw_distribution_available": False,
        "posterior_return_intervals_available": bool(posterior_return_intervals_available),
        "posterior_return_intervals_complete": bool(posterior_return_intervals_complete),
        "reason": (
            "Meridian budget_optimized.csv reports posterior intervals for incremental outcome, ROI "
            "and mROI conditional on one selected spend vector. Its spend column is fixed across "
            "mean and interval rows, so it does not provide draw-by-draw optimized spend vectors "
            "or a joint posterior distribution over allocations."
        ),
        "required_evidence": (
            "Re-optimize under aligned joint posterior draws, preserve the resulting spend vector "
            "for each draw, and summarize channel spend/share distributions and allocation "
            "probabilities. Marginal channel return intervals cannot be used as a substitute."
        ),
    }


def real_campaign_recommendation_gate() -> dict[str, Any]:
    """Fail closed for this simulated-data project and specify decline conditions."""
    return {
        "disposition": "DECLINE_REAL_CAMPAIGN_ALLOCATION",
        "status": "not_approved",
        "reasons": [
            "The source panel is simulated and cannot substantiate a real advertiser's response.",
            "A recommendation is declined whenever the registered convergence gate fails or required sampler diagnostics are unavailable.",
            "A recommendation is declined when prior sensitivity changes the allocation materially or no sensitivity scenario is eligible as decision evidence.",
            "A recommendation is declined when target-geography prediction is weak, uncertain or not established.",
            "A recommendation is declined when response curves are unsupported, unstable or materially uncertain at the proposed spend.",
            "A recommendation is declined when draw-level re-optimized allocation uncertainty is unavailable for the decision being claimed.",
            "A recommendation is declined without appropriate experimental calibration for causal campaign use.",
        ],
        "interpretation": (
            "The optimizer output can be inspected as a research artifact. This gate never authorizes "
            "a real campaign budget decision, even when mechanical constraints are satisfied."
        ),
    }
