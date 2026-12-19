from __future__ import annotations

import numpy as np
import pandas as pd

from mmm_decision_lab.allocation_review import audit_allocation


def test_audit_integrates_optimized_returns_and_response_curve_checks():
    channels = ["Channel0", "Channel1", "Channel2"]
    baseline = pd.DataFrame({"channel": channels, "spend": [50.0, 30.0, 20.0]})
    optimized_rows = []
    curve_rows = []
    for index, channel in enumerate(channels):
        spend = [50.0, 30.0, 20.0][index]
        for metric, multiplier in (("mean", 1.0), ("ci_lo", 0.7), ("ci_hi", 1.3)):
            optimized_rows.append({
                "channel": channel,
                "metric": metric,
                "spend": spend,
                "incremental_outcome": spend * 2.0 * multiplier,
                "roi": 2.0 * multiplier,
                "mroi": 1.2 * multiplier,
            })
        for grid_spend in np.linspace(0.0, 100.0, 21):
            mean = 8.0 * np.sqrt(grid_spend)
            curve_rows.extend([
                {"channel": channel, "metric": "mean", "spend": grid_spend,
                 "incremental_outcome": mean},
                {"channel": channel, "metric": "ci_lo", "spend": grid_spend,
                 "incremental_outcome": max(0.0, mean - 2.0)},
                {"channel": channel, "metric": "ci_hi", "spend": grid_spend,
                 "incremental_outcome": mean + 2.0},
            ])
    draw_rows = []
    for chain, spends in ((0, [50.0, 30.0, 20.0]), (1, [40.0, 40.0, 20.0])):
        for channel, spend in zip(channels, spends, strict=True):
            draw_rows.append({
                "chain": chain,
                "draw": 0,
                "channel": channel,
                "spend": spend,
                "share": spend / 100.0,
                "historical_spend": [50.0, 30.0, 20.0][channels.index(channel)],
            })
    assessment = audit_allocation(
        baseline,
        pd.DataFrame(optimized_rows),
        response_curves_csv=pd.DataFrame(curve_rows),
        allocation_draws_csv=pd.DataFrame(draw_rows),
    )

    assert assessment["allocation_uncertainty"]["status"] == "assessed"
    assert assessment["allocation_uncertainty"]["draw_count"] == 2
    assert assessment["allocation_draw_distribution"]["status"] == "assessed"
    assert assessment["allocation_draw_distribution"]["channel_summary"]["Channel0"]["probability_spend_below_historical"] == 0.5
    assert assessment["allocation_uncertainty"]["posterior_return_intervals_available"] is True
    assert assessment["campaign_recommendation_gate"]["status"] == "not_approved"
    assert not any(
        "draw-level re-optimized allocation uncertainty is unavailable" in reason
        for reason in assessment["campaign_recommendation_gate"]["reasons"]
    )
    assert assessment["response_curve_review"]["status"] == "screen_passed"
    channel = next(row for row in assessment["channels"] if row["channel"] == "Channel0")
    assert channel["optimized_posterior_returns"]["spend_is_fixed_across_return_intervals"] is True
    assert channel["response_curve_review"]["inside_response_curve_grid"] is True
