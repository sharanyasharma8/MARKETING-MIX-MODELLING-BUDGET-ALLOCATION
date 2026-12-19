from __future__ import annotations

import importlib

import numpy as np
import pandas as pd
import pytest

allocation_robustness = importlib.import_module("mmm_decision_lab.allocation_robustness")


CHANNELS = ["Channel0", "Channel1", "Channel2"]


def optimized_export() -> pd.DataFrame:
    rows = []
    for index, channel in enumerate(CHANNELS):
        spend = [50.0, 30.0, 20.0][index]
        for metric, multiplier in (("mean", 1.0), ("ci_lo", 0.7), ("ci_hi", 1.3)):
            rows.append({
                "channel": channel,
                "metric": metric,
                "spend": spend,
                "incremental_outcome": spend * 2.0 * multiplier,
                "roi": 2.0 * multiplier,
                "mroi": 1.2 * multiplier,
            })
    return pd.DataFrame(rows)


def response_curve_export() -> pd.DataFrame:
    rows = []
    grid = np.linspace(0.0, 100.0, 21)
    for channel in CHANNELS:
        for spend in grid:
            mean = 8.0 * np.sqrt(spend)
            rows.extend([
                {"channel": channel, "metric": "mean", "spend": spend,
                 "incremental_outcome": mean},
                {"channel": channel, "metric": "ci_lo", "spend": spend,
                 "incremental_outcome": max(0.0, mean - 2.0)},
                {"channel": channel, "metric": "ci_hi", "spend": spend,
                 "incremental_outcome": mean + 2.0},
            ])
    return pd.DataFrame(rows)


def test_optimized_return_intervals_are_conditional_on_fixed_spend():
    exported = optimized_export()
    result = allocation_robustness.extract_optimized_return_intervals(exported, CHANNELS)

    channel = result["Channel0"]
    assert channel["spend_is_fixed_across_return_intervals"] is True
    assert channel["selected_optimizer_spend"] == 50.0
    assert channel["incremental_outcome"]["mean"] == 100.0
    assert channel["incremental_outcome"]["ci_low"] == 70.0
    assert channel["incremental_outcome"]["ci_high"] == 130.0
    assert np.isclose(channel["roi"]["width_to_abs_mean"], 0.6)


def test_response_curve_review_interpolates_and_flags_out_of_grid_spend():
    curves = response_curve_export()
    in_range = allocation_robustness.review_response_curves(
        curves, CHANNELS, {"Channel0": 50.0, "Channel1": 30.0, "Channel2": 20.0}
    )
    assert in_range["status"] == "screen_passed"
    assert in_range["channels"]["Channel0"]["inside_response_curve_grid"] is True
    assert in_range["channels"]["Channel0"]["expected_incremental_outcome_at_optimized_spend"] > 0

    out_of_range = allocation_robustness.review_response_curves(
        curves, CHANNELS, {"Channel0": 150.0, "Channel1": 30.0, "Channel2": 20.0}
    )
    assert out_of_range["status"] == "review_required"
    assert out_of_range["channels"]["Channel0"]["inside_response_curve_grid"] is False


def test_allocation_uncertainty_is_not_claimed_from_return_intervals():
    result = allocation_robustness.allocation_uncertainty_status(
        posterior_return_intervals_available=True,
        posterior_return_intervals_complete=True,
    )
    assert result["status"] == "not_assessed"
    assert result["posterior_return_intervals_available"] is True
    assert result["posterior_return_intervals_complete"] is True
    assert result["optimized_spend_draw_distribution_available"] is False


def test_campaign_gate_fails_closed():
    result = allocation_robustness.real_campaign_recommendation_gate()
    assert result["disposition"] == "DECLINE_REAL_CAMPAIGN_ALLOCATION"
    assert result["status"] == "not_approved"
    assert any("simulated" in reason for reason in result["reasons"])



def test_malformed_response_curve_evidence_is_unavailable_not_a_pass():
    result = allocation_robustness.review_response_curves(
        pd.DataFrame({"channel": CHANNELS, "spend": [10.0, 20.0, 30.0]}),
        CHANNELS,
        {"Channel0": 10.0, "Channel1": 20.0, "Channel2": 30.0},
    )
    assert result["status"] == "unavailable"
    assert all(row["status"] == "unavailable" for row in result["channels"].values())


def allocation_draw_export() -> pd.DataFrame:
    rows = []
    spends = {
        (0, 0): [50.0, 30.0, 20.0],
        (1, 0): [40.0, 40.0, 20.0],
    }
    for (chain, draw), values in spends.items():
        for channel, spend in zip(CHANNELS, values, strict=True):
            rows.append({
                "chain": chain,
                "draw": draw,
                "channel": channel,
                "spend": spend,
                "share": spend / 100.0,
            })
    return pd.DataFrame(rows)


def test_joint_allocation_draws_require_complete_aligned_fixed_budget_vectors():
    result = allocation_robustness.summarize_optimized_allocation_draws(
        allocation_draw_export(),
        CHANNELS,
        expected_draw_count=2,
        total_budget=100.0,
    )

    assert result["status"] == "assessed"
    assert result["draw_count"] == 2
    assert result["chain_count"] == 2
    assert result["channel_summary"]["Channel0"]["spend_mean"] == 45.0
    assert result["channel_summary"]["Channel0"]["share_q05"] == 0.405
    assert result["spend_sum_max_abs_error"] == 0.0


def test_joint_allocation_draws_reject_incomplete_or_mismatched_vectors():
    incomplete = allocation_draw_export().iloc[:-1]
    with pytest.raises(ValueError, match="exactly one row for every paid channel"):
        allocation_robustness.summarize_optimized_allocation_draws(incomplete, CHANNELS)

    mismatched = allocation_draw_export()
    mismatched.loc[0, "share"] = 0.1
    with pytest.raises(ValueError, match="shares must sum to one"):
        allocation_robustness.summarize_optimized_allocation_draws(mismatched, CHANNELS)


def test_allocation_uncertainty_requires_joint_draw_evidence():
    draw_summary = allocation_robustness.summarize_optimized_allocation_draws(
        allocation_draw_export(),
        CHANNELS,
        total_budget=100.0,
    )
    result = allocation_robustness.allocation_uncertainty_status(
        posterior_return_intervals_available=True,
        posterior_return_intervals_complete=True,
        draw_level_allocation_summary=draw_summary,
    )
    assert result["status"] == "assessed"
    assert result["optimized_spend_draw_distribution_available"] is True
    assert result["draw_count"] == 2
