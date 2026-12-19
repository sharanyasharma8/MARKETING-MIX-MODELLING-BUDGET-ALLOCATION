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


def summarize_optimized_allocation_draws(
    source: str | Path | pd.DataFrame,
    channels: list[str] | tuple[str, ...],
    *,
    expected_draw_count: int | None = None,
    total_budget: float | None = None,
    total_budget_tolerance: float = 1e-6,
) -> dict[str, Any]:
    """Validate aligned draw-level allocations and summarize channel uncertainty."""
    frame = _load_frame(source)
    required = {"chain", "draw", "channel", "spend", "share"}
    names = _columns(frame)
    missing = sorted(required - set(names))
    if missing:
        raise ValueError(f"Allocation draw export is missing required columns: {missing}.")
    frame = frame.rename(columns={names[name]: name for name in required})
    if frame.empty:
        raise ValueError("Allocation draw export must contain at least one draw.")
    if frame[["chain", "draw"]].isna().any().any():
        raise ValueError("Allocation draw identifiers cannot be missing.")
    if expected_draw_count is not None and expected_draw_count < 1:
        raise ValueError("expected_draw_count must be positive when supplied.")
    if total_budget_tolerance < 0 or not np.isfinite(total_budget_tolerance):
        raise ValueError("total_budget_tolerance must be finite and non-negative.")
    frame["channel"] = frame["channel"].astype(str)
    expected_channels = [str(channel) for channel in channels]
    if len(set(expected_channels)) != len(expected_channels) or not expected_channels:
        raise ValueError("channels must be a non-empty sequence of unique names.")
    observed_channels = set(frame["channel"])
    if observed_channels != set(expected_channels):
        raise ValueError(
            "Allocation draw channels do not match the paid-channel set: "
            f"expected={sorted(expected_channels)}, observed={sorted(observed_channels)}."
        )
    if frame.duplicated(["chain", "draw", "channel"]).any():
        raise ValueError("Allocation draw export contains duplicate chain/draw/channel rows.")
    frame["spend"] = pd.to_numeric(frame["spend"], errors="coerce")
    frame["share"] = pd.to_numeric(frame["share"], errors="coerce")
    if not np.isfinite(frame[["spend", "share"]].to_numpy(dtype=float)).all():
        raise ValueError("Allocation draw export contains non-finite spend or share values.")
    if (frame["spend"] < 0).any() or (frame["share"] < 0).any():
        raise ValueError("Allocation draw spend and shares must be non-negative.")

    grouped = frame.groupby(["chain", "draw"], sort=True, dropna=False)
    channel_counts = grouped["channel"].nunique()
    row_counts = grouped.size()
    if not (channel_counts.eq(len(expected_channels)) & row_counts.eq(len(expected_channels))).all():
        raise ValueError("Every posterior draw must contain exactly one row for every paid channel.")
    draw_count = int(len(channel_counts))
    if expected_draw_count is not None and draw_count != expected_draw_count:
        raise ValueError(
            f"Expected {expected_draw_count} joint posterior draws, found {draw_count}."
        )
    per_draw = grouped.agg(total_spend=("spend", "sum"), total_share=("share", "sum"))
    if not np.allclose(per_draw["total_share"], 1.0, rtol=0.0, atol=total_budget_tolerance):
        raise ValueError("Channel shares must sum to one within every posterior draw.")
    if total_budget is not None and not np.allclose(
        per_draw["total_spend"], total_budget, rtol=0.0,
        atol=max(abs(total_budget) * total_budget_tolerance, 1e-8),
    ):
        raise ValueError("The fixed total budget is not preserved in every posterior draw.")

    wide_spend = frame.pivot(index=["chain", "draw"], columns="channel", values="spend")
    wide_share = frame.pivot(index=["chain", "draw"], columns="channel", values="share")
    wide_spend = wide_spend.reindex(columns=expected_channels)
    wide_share = wide_share.reindex(columns=expected_channels)
    channel_summary: dict[str, dict[str, float]] = {}
    for channel in expected_channels:
        spend = wide_spend[channel].to_numpy(dtype=float)
        share = wide_share[channel].to_numpy(dtype=float)
        channel_rows = frame.loc[frame["channel"].eq(channel)]
        additional = {}
        if "historical_spend" in channel_rows:
            historical_values = pd.to_numeric(
                channel_rows["historical_spend"], errors="coerce"
            ).dropna().unique()
            if len(historical_values) != 1:
                raise ValueError(f"Historical spend must be fixed across draws for {channel}.")
            historical_value = float(historical_values[0])
            additional.update({
                "historical_spend": historical_value,
                "probability_spend_above_historical": float(np.mean(spend > historical_value)),
                "probability_spend_below_historical": float(np.mean(spend < historical_value)),
            })
        if {"lower_bound", "upper_bound"}.issubset(channel_rows.columns):
            lower_values = pd.to_numeric(channel_rows["lower_bound"], errors="coerce").dropna().unique()
            upper_values = pd.to_numeric(channel_rows["upper_bound"], errors="coerce").dropna().unique()
            if len(lower_values) != 1 or len(upper_values) != 1:
                raise ValueError(f"Spend grid bounds must be fixed across draws for {channel}.")
            additional.update({
                "lower_bound": float(lower_values[0]),
                "upper_bound": float(upper_values[0]),
                "probability_at_lower_bound": float(np.mean(np.isclose(spend, lower_values[0]))),
                "probability_at_upper_bound": float(np.mean(np.isclose(spend, upper_values[0]))),
            })
        channel_summary[channel] = {
            **additional,
            "spend_mean": float(np.mean(spend)),
            "spend_median": float(np.median(spend)),
            "spend_sd": float(np.std(spend, ddof=1)) if draw_count > 1 else 0.0,
            "spend_q05": float(np.quantile(spend, 0.05)),
            "spend_q95": float(np.quantile(spend, 0.95)),
            "share_mean": float(np.mean(share)),
            "share_median": float(np.median(share)),
            "share_sd": float(np.std(share, ddof=1)) if draw_count > 1 else 0.0,
            "share_q05": float(np.quantile(share, 0.05)),
            "share_q95": float(np.quantile(share, 0.95)),
        }
    correlation_frame = wide_share.corr()
    correlations = {
        str(row): {
            str(column): (
                float(correlation_frame.loc[row, column])
                if np.isfinite(correlation_frame.loc[row, column]) else None
            )
            for column in correlation_frame.columns
        }
        for row in correlation_frame.index
    }
    return {
        "status": "assessed",
        "draw_count": draw_count,
        "chain_count": int(frame["chain"].nunique()),
        "channel_count": len(expected_channels),
        "fixed_total_budget": float(total_budget) if total_budget is not None else None,
        "share_sum_max_abs_error": float(np.max(np.abs(per_draw["total_share"].to_numpy() - 1.0))),
        "spend_sum_max_abs_error": (
            float(np.max(np.abs(per_draw["total_spend"].to_numpy() - total_budget)))
            if total_budget is not None else None
        ),
        "channel_summary": channel_summary,
        "share_correlation": correlations,
        "interpretation": (
            "These are conditional optimizer allocations obtained by re-optimizing each aligned "
            "joint posterior draw. They quantify parameter-draw sensitivity under Meridian's "
            "additive-channel response and fixed flighting/cost assumptions. They are not a real "
            "campaign recommendation or a predictive distribution for observed outcomes."
        ),
    }


def allocation_uncertainty_status(
    *,
    posterior_return_intervals_available: bool = False,
    posterior_return_intervals_complete: bool = False,
    draw_level_allocation_summary: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Describe whether re-optimized posterior allocation draws were assessed."""
    draw_level_available = (
        isinstance(draw_level_allocation_summary, Mapping)
        and draw_level_allocation_summary.get("status") == "assessed"
        and int(draw_level_allocation_summary.get("draw_count", 0)) > 0
    )
    return {
        "status": "assessed" if draw_level_available else "not_assessed",
        "optimized_spend_draw_distribution_available": bool(draw_level_available),
        "draw_count": (
            int(draw_level_allocation_summary["draw_count"])
            if draw_level_available else 0
        ),
        "posterior_return_intervals_available": bool(posterior_return_intervals_available),
        "posterior_return_intervals_complete": bool(posterior_return_intervals_complete),
        "reason": (
            "Aligned joint posterior draws were re-optimized over Meridian's discrete spend grid. "
            "The resulting draw-by-draw spend vectors are available for channel allocation summaries."
            if draw_level_available else
            "Meridian budget_optimized.csv reports posterior return intervals conditional on one "
            "selected spend vector. Those rows do not contain draw-by-draw optimized spend vectors. "
            "Allocation uncertainty remains unassessed until aligned joint posterior draws are "
            "re-optimized and their channel spend shares are summarized."
        ),
        "required_evidence": (
            "Keep chain/draw identifiers aligned across channels, re-optimize every draw under the "
            "same fixed-budget and spend constraints, and validate that every draw preserves the "
            "total budget. Do not combine marginal channel intervals as a substitute."
            if not draw_level_available else
            "Interpret the allocation distribution together with convergence, sampler and response-curve "
            "diagnostics. A generated distribution does not override failed model diagnostics."
        ),
    }


def real_campaign_recommendation_gate(
    *,
    draw_level_allocation_available: bool = False,
) -> dict[str, Any]:
    """Fail closed for this simulated-data project and report current evidence limits."""
    reasons = [
        "The source panel is simulated and cannot substantiate a real advertiser's response.",
        "A recommendation is declined whenever the registered convergence gate fails or required sampler diagnostics are unavailable.",
        "A recommendation is declined when prior sensitivity changes the allocation materially or no sensitivity scenario is eligible as decision evidence.",
        "A recommendation is declined when target-geography prediction is weak, uncertain or not established.",
        "A recommendation is declined when response curves are unsupported, unstable or materially uncertain at the proposed spend.",
        "A recommendation is declined without appropriate experimental calibration for causal campaign use.",
    ]
    if draw_level_allocation_available:
        reasons.append(
            "Draw-level allocation sensitivity is available, but remains conditional on the saved posterior and optimizer assumptions; it does not establish causal response or decision-grade uncertainty."
        )
    else:
        reasons.append(
            "A recommendation is declined when draw-level re-optimized allocation uncertainty is unavailable for the decision being claimed."
        )
    return {
        "disposition": "DECLINE_REAL_CAMPAIGN_ALLOCATION",
        "status": "not_approved",
        "reasons": reasons,
        "interpretation": (
            "The optimizer output can be inspected as a research artifact. This gate never authorizes "
            "a real campaign budget decision, even when mechanical constraints are satisfied."
        ),
    }
