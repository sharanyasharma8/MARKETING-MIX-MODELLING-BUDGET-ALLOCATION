from __future__ import annotations

import json

import pandas as pd
import pytest

from mmm_decision_lab.allocation_review import audit_allocation


@pytest.fixture
def budget_exports() -> tuple[pd.DataFrame, pd.DataFrame]:
    nonoptimized = pd.DataFrame(
        {
            "channel": ["Channel0", "Channel1", "Channel2"],
            "spend": [100.0, 200.0, 300.0],
            "roi": [1.8, 1.3, 1.1],
            "mroi": [1.5, 1.0, 0.7],
        }
    )
    optimized = pd.DataFrame(
        {
            "channel": ["Channel0", "Channel1", "Channel2"],
            "spend": [130.0, 180.0, 290.0],
            "roi": [1.7, 1.4, 1.2],
            "mroi": [1.2, 1.1, 0.8],
        }
    )
    return nonoptimized, optimized


@pytest.fixture
def historical_panel() -> pd.DataFrame:
    rows = []
    for week, date in enumerate(pd.date_range("2024-01-01", periods=8, freq="W-MON")):
        for geo in range(2):
            rows.append(
                {
                    "geo": f"G{geo}",
                    "time": date,
                    "Channel0_spend": 45.0 + week + geo,
                    "Channel1_spend": 90.0 + 2 * week + geo,
                    "Channel2_spend": 135.0 + 3 * week + geo,
                }
            )
    return pd.DataFrame(rows)


@pytest.fixture
def posterior_summary() -> pd.DataFrame:
    rows = []
    values = {
        "Channel0": (1.8, 1.0, 2.5, 1.5, 0.9, 2.0),
        "Channel1": (1.3, 0.8, 1.8, 1.0, 0.6, 1.4),
        "Channel2": (1.1, 0.4, 1.7, 0.7, 0.3, 1.2),
    }
    for channel, (roi_mean, roi_low, roi_high, mroi_mean, mroi_low, mroi_high) in values.items():
        for metric, roi, mroi in (
            ("mean", roi_mean, mroi_mean),
            ("ci_low", roi_low, mroi_low),
            ("ci_high", roi_high, mroi_high),
        ):
            rows.append(
                {
                    "channel": channel,
                    "metric": metric,
                    "distribution": "posterior",
                    "roi": roi,
                    "mroi": mroi,
                }
            )
    return pd.DataFrame(rows)


def test_checks_fixed_budget_bounds_shares_and_scenarios(
    budget_exports, historical_panel, posterior_summary
) -> None:
    baseline, optimized = budget_exports
    assessment = audit_allocation(
        baseline,
        optimized,
        historical_panel_csv=historical_panel,
        summary_metrics_csv=posterior_summary,
        optimization_start="2024-01-01",
        optimization_end="2024-02-19",
    )

    assert assessment["budget_check"]["within_tolerance"] is True
    channels = {row["channel"]: row for row in assessment["channels"]}
    assert channels["Channel0"]["share_change_percentage_points"] == pytest.approx(5.0)
    assert channels["Channel0"]["constraint"]["within_bounds"] is True
    assert channels["Channel0"]["historical_support"]["optimization_weeks"] == 8
    assert channels["Channel0"]["extrapolation_flag"] == "outside_observed_range"
    assert any(
        warning["channel"] == "Channel0"
        and warning["metric"] == "optimized_weekly_spend_vs_observed_range"
        for warning in assessment["warnings"]
    )
    scenario_names = {scenario["name"] for scenario in assessment["scenarios"]}
    assert {
        "meridian_fixed_budget_default_constraints",
        "tighter_15_percent_constraints",
        "wider_50_percent_constraints",
        "equal_weight_assumption",
    }.issubset(scenario_names)
    assert all(scenario["expected_returns"] is None for scenario in assessment["scenarios"])
    assert assessment["directional_return_review"]["point_estimate_supports_reallocation"] is not None


def test_budget_mismatch_and_constraint_violation_are_channel_specific(
    budget_exports,
) -> None:
    baseline, optimized = budget_exports
    optimized.loc[optimized["channel"].eq("Channel0"), "spend"] = 190.0
    assessment = audit_allocation(baseline, optimized)
    assert assessment["budget_check"]["within_tolerance"] is False
    assert any(warning["channel"] == "ALL_PAID_CHANNELS" for warning in assessment["warnings"])
    channel_warnings = [
        warning for warning in assessment["warnings"] if warning["metric"] == "spend_constraint"
    ]
    assert any(warning["channel"] == "Channel0" for warning in channel_warnings)
    assert all(
        {"channel", "metric", "observed_value", "reason"}.issubset(warning)
        for warning in assessment["warnings"]
    )


def test_missing_historical_and_uncertainty_evidence_is_explicit(budget_exports) -> None:
    baseline, optimized = budget_exports
    assessment = audit_allocation(baseline, optimized)
    assert all(row["extrapolation_flag"] == "not_assessed" for row in assessment["channels"])
    assert any(warning["metric"] == "historical_spend_support" for warning in assessment["warnings"])
    assert any(warning["metric"] == "mroi_credible_interval" for warning in assessment["warnings"])


def test_reads_meridian_long_form_posterior_metrics(budget_exports) -> None:
    baseline, optimized = budget_exports
    summary = pd.DataFrame(
        [
            {"channel": "Channel0", "metric": "mean", "distribution": "posterior", "roi": 2.0, "mroi": 1.4},
            {"channel": "Channel0", "metric": "ci_low", "distribution": "posterior", "roi": 1.2, "mroi": 0.9},
            {"channel": "Channel0", "metric": "ci_high", "distribution": "posterior", "roi": 2.7, "mroi": 1.9},
        ]
    )
    assessment = audit_allocation(baseline, optimized, summary_metrics_csv=summary)
    channel0 = next(row for row in assessment["channels"] if row["channel"] == "Channel0")
    assert channel0["posterior_summary"]["mroi_mean"] == pytest.approx(1.4)
    assert channel0["posterior_summary"]["mroi_ci_low"] == pytest.approx(0.9)
    assert channel0["posterior_summary"]["mroi_ci_high"] == pytest.approx(1.9)


def test_custom_scenario_requires_complete_shares_and_writes_json(
    tmp_path, budget_exports
) -> None:
    baseline, optimized = budget_exports
    output = tmp_path / "assessment.json"
    assessment = audit_allocation(
        baseline,
        optimized,
        allocation_scenarios={
            "search_heavy": {"Channel0": 0.4, "Channel1": 0.3, "Channel2": 0.3}
        },
        output_json=output,
    )
    saved = json.loads(output.read_text(encoding="utf-8"))
    assert saved["assessment_type"] == assessment["assessment_type"]
    assert "search_heavy" in {scenario["name"] for scenario in saved["scenarios"]}
    with pytest.raises(ValueError, match="exactly the paid channels"):
        audit_allocation(
            baseline,
            optimized,
            allocation_scenarios={"incomplete": {"Channel0": 1.0}},
        )


def test_invalid_channel_contract_raises(budget_exports) -> None:
    baseline, optimized = budget_exports
    with pytest.raises(ValueError, match="same paid channels"):
        audit_allocation(baseline, optimized.iloc[:-1])



def test_meridian_grid_rounding_is_applied_to_channel_bounds() -> None:
    baseline = pd.DataFrame(
        {
            "channel": ["Channel0", "Channel1", "Channel2", "Channel3", "Channel4"],
            "spend": [36_700_000, 28_100_000, 10_600_000, 79_900_000, 43_400_000],
        }
    )
    optimized = pd.DataFrame(
        {
            "channel": ["Channel0", "Channel1", "Channel2", "Channel3", "Channel4"],
            "spend": [40_100_000, 26_100_000, 13_800_000, 62_300_000, 56_400_000],
        }
    )

    assessment = audit_allocation(baseline, optimized)
    channel2 = next(row for row in assessment["channels"] if row["channel"] == "Channel2")
    assert assessment["budget_check"]["within_tolerance"] is True
    assert assessment["inputs"]["meridian_round_factor"] == -5
    assert assessment["inputs"]["meridian_spend_rounding_unit"] == 100_000.0
    assert channel2["constraint"]["raw_upper_bound"] == pytest.approx(13_780_000)
    assert channel2["constraint"]["upper_bound"] == pytest.approx(13_800_000)
    assert channel2["constraint"]["within_bounds"] is True

    # An additional 100k exceeds Meridian's already-rounded 13.8m upper bound.
    optimized.loc[optimized["channel"].eq("Channel2"), "spend"] = 13_900_000
    violating = audit_allocation(baseline, optimized)
    channel2_warnings = [
        warning
        for warning in violating["warnings"]
        if warning["channel"] == "Channel2" and warning["metric"] == "spend_constraint"
    ]
    assert channel2_warnings
