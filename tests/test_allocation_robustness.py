from __future__ import annotations

import importlib

import numpy as np
import pandas as pd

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
