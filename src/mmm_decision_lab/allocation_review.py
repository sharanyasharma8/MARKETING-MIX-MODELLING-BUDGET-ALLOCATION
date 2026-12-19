"""Independent audit of Google Meridian budget-allocation CSV exports.

This module deliberately does not fit a model or re-run Meridian's optimizer. It
checks the exported proposal against its baseline, supplied constraints, observed
weekly spend support, and channel-level ROI / marginal-ROI evidence.
"""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from mmm_decision_lab.allocation_robustness import (
    allocation_uncertainty_status,
    extract_optimized_return_intervals,
    real_campaign_recommendation_gate,
    review_response_curves,
    summarize_optimized_allocation_draws,
)

DEFAULT_SPEND_CONSTRAINT = 0.30
DEFAULT_BUDGET_TOLERANCE = 0.005  # 0.5% of the historical total budget.
DEFAULT_SPEND_EPSILON = 1e-6
DEFAULT_MERIDIAN_GRID_GTOL = 0.0001
DEFAULT_SUPPORT_QUANTILES = (0.05, 0.95)


def _norm(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")


def _native(value: Any) -> Any:
    """Convert NumPy/Pandas values to JSON-safe Python values."""
    if value is None:
        return None
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value) if np.isfinite(value) else None
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, (pd.Timestamp,)):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {str(k): _native(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, np.ndarray)):
        return [_native(v) for v in value]
    if pd.isna(value):
        return None
    return value


def _read_csv(source: str | Path | pd.DataFrame, label: str) -> pd.DataFrame:
    if isinstance(source, pd.DataFrame):
        return source.copy()
    path = Path(source)
    if not path.is_file():
        raise FileNotFoundError(f"{label} CSV not found: {path}")
    return pd.read_csv(path)


def _column(frame: pd.DataFrame, aliases: Sequence[str]) -> str | None:
    by_normalised = {_norm(column): column for column in frame.columns}
    for alias in aliases:
        if _norm(alias) in by_normalised:
            return by_normalised[_norm(alias)]
    return None


def _filter_summary_rows(frame: pd.DataFrame) -> pd.DataFrame:
    """Select posterior means when Meridian's xarray export has summary dimensions."""
    result = frame.copy()
    distribution_col = _column(result, ("distribution",))
    if distribution_col:
        distribution = result[distribution_col].astype(str).str.lower()
        posterior = result[distribution.eq("posterior")]
        if not posterior.empty:
            result = posterior

    metric_col = _column(result, ("metric",))
    if metric_col:
        metric = result[metric_col].astype(str).str.lower().map(_norm)
        mean_rows = result[metric.eq("mean")]
        if not mean_rows.empty:
            result = mean_rows
    return result


def _extract_channel_spend(
    source: str | Path | pd.DataFrame,
    label: str,
) -> tuple[dict[str, float], dict[str, dict[str, float]]]:
    """Read Meridian ``budget_nonoptimized`` or ``budget_optimized`` exports.

    Meridian's xarray ``to_dataframe().reset_index()`` export has a ``channel``
    coordinate and a ``spend`` data variable. A few common title-case aliases are
    accepted for hand-inspected or re-saved versions of that CSV.
    """
    frame = _read_csv(source, label)
    channel_col = _column(frame, ("channel",))
    spend_col = _column(frame, ("spend", "optimized_spend", "budget"))
    if channel_col is None or spend_col is None:
        raise ValueError(
            f"{label} must contain a channel column and a spend column; "
            f"found columns: {list(frame.columns)}"
        )

    selected = _filter_summary_rows(frame)
    selected = selected.loc[selected[channel_col].notna()].copy()
    selected[channel_col] = selected[channel_col].astype(str).str.strip()
    selected = selected[~selected[channel_col].str.lower().isin({"all paid channels", "total"})]
    selected[spend_col] = pd.to_numeric(selected[spend_col], errors="coerce")
    if selected[spend_col].isna().any():
        bad = selected.loc[selected[spend_col].isna(), channel_col].tolist()
        raise ValueError(f"{label} contains non-numeric spend for channels: {bad}")
    if not np.isfinite(selected[spend_col].to_numpy(dtype=float)).all():
        raise ValueError(f"{label} contains non-finite spend values")

    metrics: dict[str, dict[str, float]] = {}
    for metric in ("roi", "mroi", "pct_of_spend", "incremental_outcome"):
        metric_col = _column(selected, (metric,))
        if metric_col is None:
            continue
        selected[metric_col] = pd.to_numeric(selected[metric_col], errors="coerce")
        if selected[metric_col].notna().any():
            for channel, value in selected.groupby(channel_col, sort=False)[metric_col].first().items():
                if pd.notna(value) and np.isfinite(float(value)):
                    metrics.setdefault(str(channel), {})[metric] = float(value)

    if selected[channel_col].duplicated().any():
        duplicates = sorted(selected.loc[selected[channel_col].duplicated(), channel_col].unique())
        raise ValueError(
            f"{label} has more than one selected spend row per channel: {duplicates}. "
            "Expected one row per channel after selecting posterior means."
        )

    spends = {
        str(row[channel_col]): float(row[spend_col])
        for _, row in selected.iterrows()
    }
    if not spends:
        raise ValueError(f"{label} contains no channel-level spend rows")
    return spends, metrics


def _number_from_text(value: Any) -> list[float]:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return []
    if isinstance(value, (int, float, np.integer, np.floating)):
        return [float(value)] if np.isfinite(float(value)) else []
    # Handles formatted Meridian summary cells such as "1.23 (0.95, 1.52)".
    return [float(item) for item in re.findall(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?", str(value))]


def _summary_metric_values(
    source: str | Path | pd.DataFrame | None,
    channels: Sequence[str],
) -> dict[str, dict[str, float | None]]:
    """Extract posterior ROI/mROI means and credible intervals.

    Preferred input is ``analyzer_summary_metrics.csv`` (an xarray table with
    channel / metric / distribution coordinates). Formatted ``channel_summary.csv``
    output is also accepted as a best-effort fallback.
    """
    if source is None:
        return {}
    frame = _read_csv(source, "channel summary")
    channel_col = _column(frame, ("channel",))
    if channel_col is None:
        return {}

    result: dict[str, dict[str, float | None]] = {channel: {} for channel in channels}
    distribution_col = _column(frame, ("distribution",))
    metric_col = _column(frame, ("metric",))
    if distribution_col:
        posterior = frame[frame[distribution_col].astype(str).str.lower().eq("posterior")]
        if not posterior.empty:
            frame = posterior

    # Long-format Meridian xarray export: one row per channel / statistic / distribution.
    if metric_col:
        metric_labels = frame[metric_col].astype(str).map(_norm)
        stat_aliases = {
            "mean": "mean",
            "median": "median",
            "ci_lo": "ci_low",
            "ci_low": "ci_low",
            "credible_interval_low": "ci_low",
            "ci_hi": "ci_high",
            "ci_high": "ci_high",
            "credible_interval_high": "ci_high",
        }
        for metric_name in ("roi", "mroi"):
            value_col = _column(frame, (metric_name,))
            if value_col is None:
                continue
            for channel in channels:
                rows = frame[frame[channel_col].astype(str).eq(channel)]
                for stat_label, target in stat_aliases.items():
                    stat_rows = rows[metric_labels.loc[rows.index].eq(stat_label)]
                    if not stat_rows.empty:
                        values = pd.to_numeric(stat_rows[value_col], errors="coerce").dropna()
                        if not values.empty:
                            result[channel][f"{metric_name}_{target}"] = float(values.iloc[0])

    # Wide/pretty summary formats: roi, roi_mean, roi_ci_low, etc.
    for metric_name in ("roi", "mroi"):
        direct = _column(frame, (metric_name,))
        for channel in channels:
            rows = frame[frame[channel_col].astype(str).eq(channel)]
            if rows.empty:
                continue
            row = rows.iloc[0]
            if direct is not None and not metric_col:
                parsed = _number_from_text(row[direct])
                if parsed:
                    result[channel].setdefault(f"{metric_name}_mean", parsed[0])
                    if len(parsed) >= 3:
                        result[channel].setdefault(f"{metric_name}_ci_low", parsed[1])
                        result[channel].setdefault(f"{metric_name}_ci_high", parsed[2])
            for suffix, target in (
                ("mean", "mean"),
                ("median", "median"),
                ("ci_lo", "ci_low"),
                ("ci_low", "ci_low"),
                ("ci_hi", "ci_high"),
                ("ci_high", "ci_high"),
                ("lower", "ci_low"),
                ("upper", "ci_high"),
            ):
                col = _column(frame, (f"{metric_name}_{suffix}", f"{metric_name}_{suffix}_90"))
                if col is not None:
                    parsed = _number_from_text(row[col])
                    if parsed:
                        result[channel].setdefault(f"{metric_name}_{target}", parsed[0])

    return {
        channel: values
        for channel, values in result.items()
        if any(value is not None for value in values.values())
    }


def _historical_weekly_spend(
    source: str | Path | pd.DataFrame | None,
    channels: Sequence[str],
    optimization_start: str | None,
    optimization_end: str | None,
    support_quantiles: tuple[float, float],
) -> tuple[dict[str, dict[str, float | int]], int, str] | None:
    """Return weekly spend totals by channel from a geo-week panel or long table.

    A wide panel uses ``ChannelN_spend`` columns plus a ``time`` column. A long
    table uses ``time``, ``channel`` and ``spend``. Rows are summed over geographies
    before percentiles are calculated, matching Meridian's channel-total budget
    unit after dividing the optimizer's total by the number of weeks.
    """
    if source is None:
        return None
    frame = _read_csv(source, "historical spend panel")
    time_col = _column(frame, ("time", "date", "week"))
    if time_col is None:
        raise ValueError("historical panel must contain a weekly time/date column")
    frame[time_col] = pd.to_datetime(frame[time_col], errors="coerce")
    frame = frame.loc[frame[time_col].notna()].copy()
    if optimization_start:
        frame = frame[frame[time_col] >= pd.Timestamp(optimization_start)]
    if optimization_end:
        frame = frame[frame[time_col] <= pd.Timestamp(optimization_end)]
    if frame.empty:
        raise ValueError("No historical panel rows remain inside the requested optimization window")

    channel_col = _column(frame, ("channel",))
    spend_col = _column(frame, ("spend",))
    weekly: pd.DataFrame
    scope = "supplied historical panel"
    if channel_col is not None and spend_col is not None:
        work = frame[[time_col, channel_col, spend_col]].copy()
        work[channel_col] = work[channel_col].astype(str)
        work[spend_col] = pd.to_numeric(work[spend_col], errors="coerce")
        work = work.dropna(subset=[spend_col])
        weekly = work.groupby([time_col, channel_col], as_index=False)[spend_col].sum()
        weekly = weekly.pivot(index=time_col, columns=channel_col, values=spend_col)
    else:
        spend_columns: dict[str, str] = {}
        for column in frame.columns:
            normalised = _norm(column)
            if normalised.endswith("_spend"):
                candidate = str(column)[: -len("_spend")]
                if candidate in channels:
                    spend_columns[candidate] = str(column)
        missing = sorted(set(channels) - set(spend_columns))
        if missing:
            raise ValueError(
                "historical panel must be long-format (time/channel/spend) or contain "
                f"one <channel>_spend column per paid channel; missing: {missing}"
            )
        values = frame[[time_col, *spend_columns.values()]].copy()
        for column in spend_columns.values():
            values[column] = pd.to_numeric(values[column], errors="coerce")
        weekly = values.groupby(time_col, as_index=True)[list(spend_columns.values())].sum(min_count=1)
        weekly = weekly.rename(columns={column: channel for channel, column in spend_columns.items()})

    weekly = weekly.sort_index()
    weeks = int(weekly.index.nunique())
    if weeks < 2:
        raise ValueError("At least two distinct weekly observations are required for support analysis")

    support: dict[str, dict[str, float | int]] = {}
    for channel in channels:
        if channel not in weekly.columns:
            raise ValueError(f"historical panel has no spend observations for {channel}")
        weekly_values = pd.to_numeric(weekly[channel], errors="coerce")
        values = weekly_values.dropna().to_numpy(dtype=float)
        if len(values) != weeks:
            raise ValueError(
                f"historical spend observations for {channel} cover {len(values)} of {weeks} weeks; "
                "provide a complete channel-week panel"
            )
        if not len(values) or not np.isfinite(values).all():
            raise ValueError(f"historical spend observations for {channel} are empty or non-finite")
        q_low, q50, q_high = np.quantile(
            values, [support_quantiles[0], 0.50, support_quantiles[1]]
        )
        support[channel] = {
            "observed_weeks": int(len(values)),
            "weekly_min": float(np.min(values)),
            "weekly_lower_support": float(q_low),
            "weekly_median": float(q50),
            "weekly_upper_support": float(q_high),
            "weekly_max": float(np.max(values)),
            "weekly_mean": float(np.mean(values)),
        }
    if optimization_start or optimization_end:
        scope = f"historical panel filtered to {optimization_start or 'start'} through {optimization_end or 'end'}"
    return support, weeks, scope


def _constraint_value(
    constraint: float | Mapping[str, float], channel: str, label: str
) -> float:
    value = constraint[channel] if isinstance(constraint, Mapping) else constraint
    number = float(value)
    if not np.isfinite(number) or not 0.0 <= number < 1.0:
        raise ValueError(f"{label} for {channel} must be finite and in [0, 1)")
    return number


def _meridian_round_factor(budget: float, gtol: float) -> int:
    """Mirror Meridian 2.2.2's spend-grid precision calculation."""
    if not np.isfinite(gtol) or not 0.0 < gtol < 1.0:
        raise ValueError("meridian_grid_gtol must be finite and in (0, 1)")
    if not np.isfinite(budget) or budget <= 0.0:
        raise ValueError("historical total budget must be finite and positive")
    tolerance = budget * gtol
    if tolerance < 1.0:
        return 0
    return -int(np.floor(np.log10(tolerance))) - 1


def _round_meridian_spend(value: float, round_factor: int) -> float:
    """Round a channel bound as Meridian rounds optimizer grid bounds."""
    return float(np.round(value, round_factor))


def _warning(
    channel: str,
    metric: str,
    observed_value: Any,
    reason: str,
    severity: str = "warning",
) -> dict[str, Any]:
    return {
        "channel": channel,
        "metric": metric,
        "observed_value": _native(observed_value),
        "reason": reason,
        "severity": severity,
    }


def _scenario_check(
    name: str,
    spends: Mapping[str, float],
    historical_spends: Mapping[str, float],
    lower: float | Mapping[str, float],
    upper: float | Mapping[str, float],
    total_budget: float,
    note: str,
    budget_tolerance: float = DEFAULT_BUDGET_TOLERANCE,
    round_factor: int = 0,
) -> dict[str, Any]:
    channels = list(historical_spends)
    rows: list[dict[str, Any]] = []
    feasible = True
    for channel in channels:
        low_ratio = _constraint_value(lower, channel, "lower constraint")
        high_ratio = _constraint_value(upper, channel, "upper constraint")
        raw_low = historical_spends[channel] * (1.0 - low_ratio)
        raw_high = historical_spends[channel] * (1.0 + high_ratio)
        low = _round_meridian_spend(raw_low, round_factor)
        high = _round_meridian_spend(raw_high, round_factor)
        spend = float(spends[channel])
        in_bounds = low - DEFAULT_SPEND_EPSILON <= spend <= high + DEFAULT_SPEND_EPSILON
        feasible = feasible and in_bounds
        rows.append(
            {
                "channel": channel,
                "spend": spend,
                "share": spend / total_budget if total_budget else None,
                "raw_lower_bound": raw_low,
                "raw_upper_bound": raw_high,
                "lower_bound": low,
                "upper_bound": high,
                "rounding_unit": float(10 ** (-round_factor)),
                "within_constraints": in_bounds,
            }
        )
    actual_total = float(sum(spends.values()))
    return {
        "name": name,
        "total_budget": actual_total,
        "target_total_budget": float(total_budget),
        "fixed_budget_delta": actual_total - float(total_budget),
        "fixed_budget_preserved": bool(
            abs(actual_total - total_budget) <= max(abs(total_budget) * budget_tolerance, 1e-9)
        ),
        "constraints_feasible": bool(feasible),
        "channel_allocations": rows,
        "expected_returns": None,
        "optimizer_rerun": False,
        "note": note,
    }


def audit_allocation(
    nonoptimized_csv: str | Path | pd.DataFrame,
    optimized_csv: str | Path | pd.DataFrame,
    *,
    historical_panel_csv: str | Path | pd.DataFrame | None = None,
    summary_metrics_csv: str | Path | pd.DataFrame | None = None,
    response_curves_csv: str | Path | pd.DataFrame | None = None,
    allocation_draws_csv: str | Path | pd.DataFrame | None = None,
    spend_constraint_lower: float | Mapping[str, float] = DEFAULT_SPEND_CONSTRAINT,
    spend_constraint_upper: float | Mapping[str, float] = DEFAULT_SPEND_CONSTRAINT,
    budget_tolerance: float = DEFAULT_BUDGET_TOLERANCE,
    meridian_grid_gtol: float = DEFAULT_MERIDIAN_GRID_GTOL,
    optimization_start: str | None = None,
    optimization_end: str | None = None,
    support_quantiles: tuple[float, float] = DEFAULT_SUPPORT_QUANTILES,
    allocation_scenarios: Mapping[str, Mapping[str, float]] | None = None,
    output_json: str | Path | None = None,
) -> dict[str, Any]:
    """Audit a Meridian allocation without fitting or changing its optimizer.

    Args:
        nonoptimized_csv: Meridian ``budget_nonoptimized.csv``.
        optimized_csv: Meridian ``budget_optimized.csv``.
        historical_panel_csv: Optional geo-week panel with ``time`` and
            ``ChannelN_spend`` columns, or long ``time/channel/spend`` data. It
            should cover the optimization period (not the final holdout).
        summary_metrics_csv: Prefer ``analyzer_summary_metrics.csv``. Its xarray
            export includes posterior ``mean``, ``ci_low``/``ci_high`` ROI and mROI
            at the nonoptimized baseline.
        response_curves_csv: Optional Meridian ``response_curves.csv`` with posterior
            mean and interval response values over a spend grid.
        spend_constraint_lower / spend_constraint_upper: Meridian's fractional
            lower/upper spend shifts, scalar or channel-specific mappings. A value
            of 0.30 means 70%/130% of the baseline channel allocation.
        budget_tolerance: Relative total-budget tolerance; default is 0.5%.
        meridian_grid_gtol: Meridian optimizer-grid gtol; default 0.0001, matching
            Meridian 2.2.2. It determines the decimal precision to which Meridian
            rounds channel spend bounds before checking its discrete spend grid.
        optimization_start / optimization_end: Inclusive dates used to filter the
            historical panel to the optimizer's window.
        support_quantiles: Lower and upper empirical support quantiles.
        allocation_scenarios: Optional named channel-to-share assumptions. These
            are feasibility checks only and never carry predicted returns.
        output_json: Optional path for machine-readable JSON output.

    Returns:
        A JSON-serialisable dictionary with channel-level metrics, warnings and
        audit-only scenarios. A clean result is not model approval or a business
        recommendation.
    """
    if not 0.0 <= budget_tolerance < 1.0:
        raise ValueError("budget_tolerance must be in [0, 1)")
    low_q, high_q = support_quantiles
    if not 0.0 <= low_q < high_q <= 1.0:
        raise ValueError("support_quantiles must satisfy 0 <= lower < upper <= 1")

    baseline, baseline_metrics = _extract_channel_spend(nonoptimized_csv, "budget_nonoptimized")
    proposed, proposed_metrics = _extract_channel_spend(optimized_csv, "budget_optimized")
    if set(baseline) != set(proposed):
        raise ValueError(
            "Nonoptimized and optimized exports must contain the same paid channels; "
            f"baseline-only={sorted(set(baseline) - set(proposed))}, "
            f"optimized-only={sorted(set(proposed) - set(baseline))}"
        )
    channels = list(baseline)
    optimized_return_intervals = extract_optimized_return_intervals(
        optimized_csv, channels
    )
    response_curve_review = review_response_curves(
        response_curves_csv, channels, proposed
    )
    channels_with_any_optimized_return_intervals = [
        channel for channel in channels
        if any(
            optimized_return_intervals.get(channel, {}).get(metric, {}).get("status") == "available"
            for metric in ("incremental_outcome", "roi", "mroi")
        )
    ]
    optimized_return_intervals_complete = bool(channels) and all(
        optimized_return_intervals.get(channel, {}).get("spend_is_fixed_across_return_intervals") is True
        and all(
            optimized_return_intervals.get(channel, {}).get(metric, {}).get("status") == "available"
            for metric in ("incremental_outcome", "roi", "mroi")
        )
        for channel in channels
    )
    if any(value < 0 for value in [*baseline.values(), *proposed.values()]):
        raise ValueError("Channel spend cannot be negative")

    total_baseline = float(sum(baseline.values()))
    total_proposed = float(sum(proposed.values()))
    budget_delta = total_proposed - total_baseline
    budget_delta_pct = budget_delta / total_baseline if total_baseline else None
    budget_ok = abs(budget_delta) <= max(abs(total_baseline) * budget_tolerance, 1e-9)
    meridian_round_factor = _meridian_round_factor(total_baseline, meridian_grid_gtol)
    meridian_rounding_unit = float(10 ** (-meridian_round_factor))

    allocation_draw_summary = (
        summarize_optimized_allocation_draws(
            allocation_draws_csv, channels, total_budget=total_proposed
        )
        if allocation_draws_csv is not None else None
    )
    summary_metrics = _summary_metric_values(summary_metrics_csv, channels)
    historical = _historical_weekly_spend(
        historical_panel_csv, channels, optimization_start, optimization_end, support_quantiles
    )
    warnings: list[dict[str, Any]] = []
    if not budget_ok:
        warnings.append(
            _warning(
                "ALL_PAID_CHANNELS",
                "total_budget_delta",
                {"baseline_total": total_baseline, "optimized_total": total_proposed, "delta": budget_delta},
                f"Optimized total differs from historical total by more than the documented {budget_tolerance:.2%} relative tolerance.",
            )
        )

    channel_results: list[dict[str, Any]] = []
    for channel in channels:
        old_spend = baseline[channel]
        new_spend = proposed[channel]
        low_ratio = _constraint_value(spend_constraint_lower, channel, "lower constraint")
        high_ratio = _constraint_value(spend_constraint_upper, channel, "upper constraint")
        raw_lower_bound = old_spend * (1.0 - low_ratio)
        raw_upper_bound = old_spend * (1.0 + high_ratio)
        lower_bound = _round_meridian_spend(raw_lower_bound, meridian_round_factor)
        upper_bound = _round_meridian_spend(raw_upper_bound, meridian_round_factor)
        spend_delta = new_spend - old_spend
        relative_change = spend_delta / old_spend if old_spend else None
        old_share = old_spend / total_baseline if total_baseline else None
        new_share = new_spend / total_proposed if total_proposed else None
        within_bounds = lower_bound - DEFAULT_SPEND_EPSILON <= new_spend <= upper_bound + DEFAULT_SPEND_EPSILON
        if not within_bounds:
            warnings.append(
                _warning(
                    channel,
                    "spend_constraint",
                    {
                        "optimized_spend": new_spend,
                        "raw_lower_bound": raw_lower_bound,
                        "raw_upper_bound": raw_upper_bound,
                        "meridian_rounded_lower_bound": lower_bound,
                        "meridian_rounded_upper_bound": upper_bound,
                        "rounding_unit": meridian_rounding_unit,
                    },
                    "Proposed channel spend falls outside the supplied spend constraint after applying Meridian's optimizer-grid rounding to the channel bounds.",
                )
            )

        row: dict[str, Any] = {
            "channel": channel,
            "historical_spend": old_spend,
            "optimized_spend": new_spend,
            "spend_delta": spend_delta,
            "spend_change_pct": relative_change * 100.0 if relative_change is not None else None,
            "historical_share": old_share,
            "optimized_share": new_share,
            "share_change_percentage_points": (new_share - old_share) * 100.0
            if old_share is not None and new_share is not None
            else None,
            "constraint": {
                "lower_shift": low_ratio,
                "upper_shift": high_ratio,
                "raw_lower_bound": raw_lower_bound,
                "raw_upper_bound": raw_upper_bound,
                "lower_bound": lower_bound,
                "upper_bound": upper_bound,
                "rounding_unit": meridian_rounding_unit,
                "within_bounds": bool(within_bounds),
            },
            "meridian_metrics": {
                "nonoptimized": baseline_metrics.get(channel, {}),
                "optimized": proposed_metrics.get(channel, {}),
            },
            "posterior_summary": summary_metrics.get(channel, {}),
            "optimized_posterior_returns": optimized_return_intervals.get(channel, {}),
            "response_curve_review": response_curve_review.get("channels", {}).get(channel, {}),
            "historical_support": None,
            "extrapolation_flag": None,
        }

        if historical is None:
            row["extrapolation_flag"] = "not_assessed"
            warnings.append(
                _warning(
                    channel,
                    "historical_spend_support",
                    None,
                    "No historical geo-week spend panel was supplied; optimized spend cannot be compared with the observed spend distribution.",
                )
            )
        else:
            support, weeks, scope = historical
            observed = support[channel]
            candidate_weekly = new_spend / weeks
            baseline_weekly = old_spend / weeks
            outside_range = candidate_weekly < observed["weekly_min"] or candidate_weekly > observed["weekly_max"]
            below_central = candidate_weekly < observed["weekly_lower_support"]
            above_central = candidate_weekly > observed["weekly_upper_support"]
            row["historical_support"] = {
                **observed,
                "optimization_weeks": weeks,
                "baseline_average_weekly_spend": baseline_weekly,
                "optimized_average_weekly_spend": candidate_weekly,
                "scope": scope,
                "inside_observed_min_max": not outside_range,
                "inside_central_support": not (below_central or above_central),
                "support_quantiles": [low_q, high_q],
            }
            if outside_range:
                row["extrapolation_flag"] = "outside_observed_range"
                warnings.append(
                    _warning(
                        channel,
                        "optimized_weekly_spend_vs_observed_range",
                        candidate_weekly,
                        "Average proposed weekly channel spend is outside the minimum/maximum weekly channel spend observed in the supplied optimization-window panel; this is extrapolation relative to observed spend support.",
                    )
                )
            elif below_central or above_central:
                row["extrapolation_flag"] = "outside_central_support"
                warnings.append(
                    _warning(
                        channel,
                        "optimized_weekly_spend_vs_central_support",
                        candidate_weekly,
                        f"Average proposed weekly spend is outside the empirical {low_q:.0%}–{high_q:.0%} quantile range, though it remains inside the observed minimum/maximum range.",
                    )
                )
            else:
                row["extrapolation_flag"] = "within_observed_central_support"

            baseline_total_observed = observed["weekly_mean"] * weeks
            baseline_reconciliation = abs(baseline_total_observed - old_spend) / max(abs(old_spend), 1e-9)
            row["historical_support"]["baseline_total_reconciliation_relative_error"] = baseline_reconciliation
            if baseline_reconciliation > max(budget_tolerance, 0.01):
                warnings.append(
                    _warning(
                        channel,
                        "historical_window_reconciliation",
                        {"csv_baseline_spend": old_spend, "panel_mean_weekly_times_weeks": baseline_total_observed},
                        "The supplied historical panel's mean weekly spend multiplied by its week count does not reconcile to the nonoptimized Meridian spend. Check that the panel is geo-aggregated and filtered to the exact optimization window.",
                    )
                )

        optimized_returns = optimized_return_intervals.get(channel, {})
        for metric_name in ("incremental_outcome", "roi", "mroi"):
            metric_evidence = optimized_returns.get(metric_name, {})
            if metric_evidence.get("status") != "available":
                warnings.append(
                    _warning(
                        channel,
                        f"optimized_{metric_name}_posterior_interval",
                        metric_evidence,
                        "The optimized budget export does not contain a complete posterior mean and interval at the selected spend vector; uncertainty for this optimized return cannot be assessed.",
                    )
                )
                continue
            if metric_evidence.get("interval_crosses_zero"):
                warnings.append(
                    _warning(
                        channel,
                        f"optimized_{metric_name}_posterior_interval",
                        metric_evidence,
                        "The posterior return interval at the selected spend vector crosses zero.",
                    )
                )
            elif metric_evidence.get("width_to_abs_mean", 0.0) >= 1.0:
                warnings.append(
                    _warning(
                        channel,
                        f"optimized_{metric_name}_posterior_interval_width",
                        metric_evidence,
                        "The posterior interval width at the selected spend vector is at least as large as the absolute posterior mean.",
                    )
                )
        if optimized_returns.get("spend_is_fixed_across_return_intervals") is False:
            warnings.append(
                _warning(
                    channel,
                    "optimized_spend_consistency",
                    optimized_returns.get("spend_values_across_summary_rows"),
                    "Spend differs across return summary rows, so the export does not establish intervals conditional on one fixed selected spend.",
                )
            )

        curve_evidence = response_curve_review.get("channels", {}).get(channel, {})
        if curve_evidence.get("status") != "screen_passed":
            warnings.append(
                _warning(
                    channel,
                    "response_curve_support_or_stability",
                    curve_evidence,
                    "Response-curve support, interval precision or shape requires review before interpreting the selected spend.",
                )
            )

        metrics = summary_metrics.get(channel, {})
        for metric_name in ("roi", "mroi"):
            mean = metrics.get(f"{metric_name}_mean")
            ci_low = metrics.get(f"{metric_name}_ci_low")
            ci_high = metrics.get(f"{metric_name}_ci_high")
            if mean is None or ci_low is None or ci_high is None:
                warnings.append(
                    _warning(
                        channel,
                        f"{metric_name}_credible_interval",
                        {"mean": mean, "ci_low": ci_low, "ci_high": ci_high},
                        "Posterior mean and both credible-interval endpoints were not available in the supplied summary CSV; uncertainty for this channel cannot be fully assessed.",
                    )
                )
            else:
                width_ratio = (ci_high - ci_low) / max(abs(mean), 1e-12)
                if ci_low <= 0.0 <= ci_high:
                    warnings.append(
                        _warning(
                            channel,
                            f"{metric_name}_credible_interval",
                            {"mean": mean, "ci_low": ci_low, "ci_high": ci_high},
                            "The posterior credible interval includes zero, so the sign of the channel return estimate is uncertain.",
                        )
                    )
                elif width_ratio >= 1.0:
                    warnings.append(
                        _warning(
                            channel,
                            f"{metric_name}_credible_interval_width",
                            {"mean": mean, "ci_low": ci_low, "ci_high": ci_high, "width_to_abs_mean": width_ratio},
                            "The credible-interval width is at least as large as the absolute posterior mean; the channel estimate is imprecise relative to its magnitude.",
                        )
                    )
        channel_results.append(row)

    # Directional check: before reallocating, increased-spend channels should have
    # stronger baseline marginal returns than the channels funding those increases.
    receivers = [row for row in channel_results if row["spend_delta"] > DEFAULT_SPEND_EPSILON]
    donors = [row for row in channel_results if row["spend_delta"] < -DEFAULT_SPEND_EPSILON]
    receiver_weight = sum(abs(row["spend_delta"]) for row in receivers)
    donor_weight = sum(abs(row["spend_delta"]) for row in donors)
    receiver_mroi = [
        (row, row["meridian_metrics"]["nonoptimized"].get("mroi")) for row in receivers
    ]
    donor_mroi = [
        (row, row["meridian_metrics"]["nonoptimized"].get("mroi")) for row in donors
    ]
    available_receivers = [(row, value) for row, value in receiver_mroi if value is not None]
    available_donors = [(row, value) for row, value in donor_mroi if value is not None]
    directional_review: dict[str, Any] = {
        "receiving_channels": [row["channel"] for row in receivers],
        "funding_channels": [row["channel"] for row in donors],
        "receiver_weighted_baseline_mroi": None,
        "donor_weighted_baseline_mroi": None,
        "point_estimate_supports_reallocation": None,
        "interpretation": "Marginal ROI point estimates from budget_nonoptimized.csv are compared across channels; this is a directional screen, not a causal or joint-posterior optimality test.",
    }
    if receivers and donors and len(available_receivers) == len(receivers) and len(available_donors) == len(donors):
        receiver_avg = sum(
            value * abs(row["spend_delta"]) for row, value in available_receivers
        ) / receiver_weight
        donor_avg = sum(value * abs(row["spend_delta"]) for row, value in available_donors) / donor_weight
        supported = receiver_avg > donor_avg
        directional_review.update(
            {
                "receiver_weighted_baseline_mroi": receiver_avg,
                "donor_weighted_baseline_mroi": donor_avg,
                "point_estimate_supports_reallocation": bool(supported),
            }
        )
        if not supported:
            for row, value in available_receivers:
                warnings.append(
                    _warning(
                        row["channel"],
                        "mroi_reallocation_direction",
                        value,
                        f"This channel receives more spend, but its baseline mROI ({value:.6g}) does not exceed the spend-weighted baseline mROI of the channels funding the shift ({donor_avg:.6g}).",
                    )
                )
            for row, value in available_donors:
                warnings.append(
                    _warning(
                        row["channel"],
                        "mroi_reallocation_direction",
                        value,
                        f"This channel funds the increase, but its baseline mROI ({value:.6g}) is not below the spend-weighted baseline mROI of the receiving channels ({receiver_avg:.6g}).",
                    )
                )
    elif receivers or donors:
        for row in [*receivers, *donors]:
            warnings.append(
                _warning(
                    row["channel"],
                    "mroi_reallocation_direction",
                    row["meridian_metrics"]["nonoptimized"].get("mroi"),
                    "Baseline mROI is missing for at least one channel participating in the reallocation; the direction of the shift cannot be independently compared.",
                )
            )

    # Compare baseline and optimized marginal returns as a within-channel check.
    for row in channel_results:
        delta = row["spend_delta"]
        old_mroi = row["meridian_metrics"]["nonoptimized"].get("mroi")
        new_mroi = row["meridian_metrics"]["optimized"].get("mroi")
        if old_mroi is None or new_mroi is None or abs(delta) <= DEFAULT_SPEND_EPSILON:
            continue
        moved_against_diminishing_returns = (delta > 0 and new_mroi > old_mroi) or (
            delta < 0 and new_mroi < old_mroi
        )
        if moved_against_diminishing_returns:
            warnings.append(
                _warning(
                    row["channel"],
                    "optimized_mroi_change",
                    {"nonoptimized_mroi": old_mroi, "optimized_mroi": new_mroi, "spend_delta": delta},
                    "The exported optimized mROI moves opposite to the usual diminishing-returns direction for this spend change; inspect response-curve shape, time-window consistency and optimization outputs.",
                )
            )

    # Audit-only scenario cases: the tight/wide cases test feasibility of the
    # current Meridian proposal; the equal-weight/custom cases test assumptions.
    scenarios: list[dict[str, Any]] = []
    scenarios.append(
        _scenario_check(
            "meridian_fixed_budget_default_constraints",
            proposed,
            baseline,
            spend_constraint_lower,
            spend_constraint_upper,
            total_baseline,
            "Checks the Meridian proposal's fixed-total-budget and supplied default channel bounds. No optimization is rerun.",
            budget_tolerance,
            meridian_round_factor,
        )
    )
    tighter = {channel: min(_constraint_value(spend_constraint_lower, channel, "lower constraint"), 0.15) for channel in channels}
    tighter_upper = {channel: min(_constraint_value(spend_constraint_upper, channel, "upper constraint"), 0.15) for channel in channels}
    scenarios.append(
        _scenario_check(
            "tighter_15_percent_constraints",
            proposed,
            baseline,
            tighter,
            tighter_upper,
            total_baseline,
            "Feasibility of the existing Meridian proposal under +/-15% channel bounds; a true tighter-bound optimum requires a separate Meridian optimizer run.",
            budget_tolerance,
            meridian_round_factor,
        )
    )
    wider = {channel: max(_constraint_value(spend_constraint_lower, channel, "lower constraint"), 0.50) for channel in channels}
    wider_upper = {channel: max(_constraint_value(spend_constraint_upper, channel, "upper constraint"), 0.50) for channel in channels}
    scenarios.append(
        _scenario_check(
            "wider_50_percent_constraints",
            proposed,
            baseline,
            wider,
            wider_upper,
            total_baseline,
            "Feasibility of the existing Meridian proposal under +/-50% channel bounds; wider bounds do not establish empirical support or expected returns.",
            budget_tolerance,
            meridian_round_factor,
        )
    )

    assumptions: dict[str, Mapping[str, float]] = {
        "equal_weight_assumption": {channel: 1.0 / len(channels) for channel in channels}
    }
    if allocation_scenarios:
        assumptions.update(allocation_scenarios)
    for name, shares in assumptions.items():
        if set(shares) != set(channels):
            raise ValueError(
                f"Scenario {name!r} must specify exactly the paid channels: {channels}"
            )
        clean_shares = {channel: float(shares[channel]) for channel in channels}
        if any(not np.isfinite(value) or value < 0 for value in clean_shares.values()):
            raise ValueError(f"Scenario {name!r} shares must be finite and nonnegative")
        if not np.isclose(sum(clean_shares.values()), 1.0, atol=1e-8):
            raise ValueError(f"Scenario {name!r} shares must sum to 1.0")
        assumed_spends = {channel: total_baseline * share for channel, share in clean_shares.items()}
        scenarios.append(
            _scenario_check(
                name,
                assumed_spends,
                baseline,
                spend_constraint_lower,
                spend_constraint_upper,
                total_baseline,
                "User-specified investment-share assumption; feasibility only. No Meridian optimization, expected-return forecast or ROI claim is made.",
                budget_tolerance,
                meridian_round_factor,
            )
        )

    assessment = {
        "assessment_type": "independent_meridian_allocation_review",
        "assessment_status": "review_required" if warnings else "no_automated_flags_review_still_required",
        "not_an_approval": True,
        "inputs": {
            "nonoptimized_csv": str(nonoptimized_csv) if not isinstance(nonoptimized_csv, pd.DataFrame) else "<dataframe>",
            "optimized_csv": str(optimized_csv) if not isinstance(optimized_csv, pd.DataFrame) else "<dataframe>",
            "historical_panel_supplied": historical_panel_csv is not None,
            "summary_metrics_supplied": summary_metrics_csv is not None,
            "response_curves_supplied": response_curves_csv is not None,
            "optimized_return_intervals_extracted": optimized_return_intervals_complete,
            "channels_with_any_optimized_return_intervals": channels_with_any_optimized_return_intervals,
            "budget_tolerance_relative": budget_tolerance,
            "spend_constraint_default_reference": "fractional change relative to nonoptimized channel spend",
            "meridian_grid_gtol": meridian_grid_gtol,
            "meridian_round_factor": meridian_round_factor,
            "meridian_spend_rounding_unit": meridian_rounding_unit,
            "optimization_start": optimization_start,
            "optimization_end": optimization_end,
        },
        "budget_check": {
            "historical_total": total_baseline,
            "optimized_total": total_proposed,
            "absolute_delta": budget_delta,
            "relative_delta": budget_delta_pct,
            "relative_tolerance": budget_tolerance,
            "within_tolerance": bool(budget_ok),
        },
        "channels": channel_results,
        "directional_return_review": directional_review,
        "optimized_posterior_return_intervals": optimized_return_intervals,
        "response_curve_review": response_curve_review,
        "allocation_uncertainty": allocation_uncertainty_status(
            posterior_return_intervals_available=bool(channels_with_any_optimized_return_intervals),
            posterior_return_intervals_complete=optimized_return_intervals_complete,
            draw_level_allocation_summary=allocation_draw_summary,
        ),
        "allocation_draw_distribution": allocation_draw_summary,
        "campaign_recommendation_gate": real_campaign_recommendation_gate(
            draw_level_allocation_available=allocation_draw_summary is not None,
        ),
        "scenarios": scenarios,
        "warnings": warnings,
        "limitations": [
            "This module audits exported Meridian outputs; it does not fit a model or rerun the optimizer.",
            "The optimized budget export contains posterior intervals for incremental outcome, ROI and mROI conditional on one selected spend vector; its spend values are fixed across mean and interval rows.",
            (
                "No draw-level re-optimized spend distribution was supplied to this audit."
                if allocation_draw_summary is None else
                "The supplied draw-level allocation distribution is conditional on the saved posterior and Meridian's discrete optimization grid; inspect convergence and non-monotonicity diagnostics before interpreting it."
            ),
            "Posterior return intervals at a fixed selected spend are not substitutes for re-optimized allocation draws.",
            "Response-curve checks interpolate exported posterior mean and interval values on the saved spend grid; they are support and shape screens, not external validation or a draw-level re-optimization.",
            "Historical support is only assessed when a matching weekly historical panel is supplied and filtered to the optimizer's exact time window.",
            "Spend support checks compare aggregate channel spend per week across geographies; they do not prove the counterfactual is causally identified.",
            "Scenarios are feasibility or allocation-assumption checks only. They contain no invented returns or predicted outcomes.",
            "A lack of automated warnings is not model validation, business approval or a recommendation to invest.",
        ],
    }
    assessment = _native(assessment)
    if output_json is not None:
        destination = Path(output_json)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(assessment, indent=2, allow_nan=False), encoding="utf-8")
    return assessment


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Independently audit Meridian budget CSV exports.")
    parser.add_argument("--nonoptimized", required=True, type=Path, help="budget_nonoptimized.csv")
    parser.add_argument("--optimized", required=True, type=Path, help="budget_optimized.csv")
    parser.add_argument("--historical-panel", type=Path, help="pre-holdout geo-week panel CSV")
    parser.add_argument(
        "--summary-metrics",
        type=Path,
        help="analyzer_summary_metrics.csv (posterior ROI/mROI intervals at baseline spend)",
    )
    parser.add_argument(
        "--response-curves",
        type=Path,
        help="response_curves.csv (posterior mean and intervals over spend grid)",
    )
    parser.add_argument(
        "--allocation-draws",
        type=Path,
        help="long-form chain/draw/channel CSV from draw-level re-optimization",
    )
    parser.add_argument("--optimization-start", help="inclusive optimization start date (YYYY-MM-DD)")
    parser.add_argument("--optimization-end", help="inclusive optimization end date (YYYY-MM-DD)")
    parser.add_argument("--spend-constraint", type=float, default=DEFAULT_SPEND_CONSTRAINT)
    parser.add_argument("--budget-tolerance", type=float, default=DEFAULT_BUDGET_TOLERANCE)
    parser.add_argument(
        "--meridian-grid-gtol", type=float, default=DEFAULT_MERIDIAN_GRID_GTOL,
        help="Meridian optimization-grid gtol (default 0.0001 for Meridian 2.2.2)",
    )
    parser.add_argument("--output", type=Path, default=Path("artifacts/allocation_assessment.json"))
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = audit_allocation(
        args.nonoptimized,
        args.optimized,
        historical_panel_csv=args.historical_panel,
        summary_metrics_csv=args.summary_metrics,
        response_curves_csv=args.response_curves,
        allocation_draws_csv=args.allocation_draws,
        spend_constraint_lower=args.spend_constraint,
        spend_constraint_upper=args.spend_constraint,
        budget_tolerance=args.budget_tolerance,
        meridian_grid_gtol=args.meridian_grid_gtol,
        optimization_start=args.optimization_start,
        optimization_end=args.optimization_end,
        output_json=args.output,
    )
    print(
        json.dumps(
            {
                "assessment_status": result["assessment_status"],
                "warnings": len(result["warnings"]),
                "campaign_recommendation": result["campaign_recommendation_gate"]["disposition"],
                "allocation_uncertainty": result["allocation_uncertainty"]["status"],
                "response_curve_review": result["response_curve_review"]["status"],
                "output": str(args.output),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI wrapper
    raise SystemExit(main())
