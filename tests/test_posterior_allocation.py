"""Pure deterministic tests for posterior-allocation summaries and grid handling."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from mmm_decision_lab.posterior_allocation import (
    _grid_outcome_at_optimized_spend,
    _native_bounds,
    _optimize_single_draw,
    _posterior_gate,
    interpolate_response,
    lower_tail_expected_value,
    draw_influence_summary,
    rebalance_candidate_spend,
    rank_probabilities,
    summarize_draws,
)


def test_summarize_draws_reports_mean_median_sd_and_equal_tail_intervals() -> None:
    result = summarize_draws([1, 2, 3, 4, 5])
    assert result["n"] == 5
    assert result["mean"] == pytest.approx(3.0)
    assert result["median"] == pytest.approx(3.0)
    assert result["sd"] == pytest.approx(np.std([1, 2, 3, 4, 5], ddof=1))
    assert result["ci50_low"] == pytest.approx(2.0)
    assert result["ci50_high"] == pytest.approx(4.0)
    assert result["ci95_low"] < result["ci90_low"]
    assert result["ci90_high"] < result["ci95_high"]


def test_summarize_draws_keeps_empty_values_explicit() -> None:
    result = summarize_draws([np.nan, np.inf])
    assert result["n"] == 0
    assert result["mean"] is None
    assert result["ci95_low"] is None


def test_lower_tail_expected_value_is_deterministic_and_uses_worst_five_percent() -> None:
    assert lower_tail_expected_value(np.arange(1, 101), 0.05) == pytest.approx(3.0)
    with pytest.raises(ValueError, match="tail_probability"):
        lower_tail_expected_value([1, 2], 1.0)


def test_rank_probabilities_count_all_rank_positions() -> None:
    draws = np.array(
        [
            [5.0, 4.0, 3.0],
            [3.0, 5.0, 4.0],
            [4.0, 3.0, 5.0],
        ]
    )
    result = rank_probabilities(draws, ["A", "B", "C"])
    assert result["rank_1_probability"].tolist() == pytest.approx([1 / 3] * 3)
    assert result["rank_2_probability"].tolist() == pytest.approx([1 / 3] * 3)
    assert result["rank_3_probability"].tolist() == pytest.approx([1 / 3] * 3)
    assert result["mean_rank"].tolist() == pytest.approx([2.0, 2.0, 2.0])


def test_interpolate_response_returns_draw_level_evaluations_and_no_extrapolation() -> None:
    spend = np.array([[10.0, 20.0], [20.0, 40.0], [30.0, np.nan]])
    outcomes = np.empty((2, 2, 3, 2), dtype=float)
    for chain in range(2):
        for draw in range(2):
            outcomes[chain, draw, :, 0] = [1.0, 2.0, 3.0]
            outcomes[chain, draw, :, 1] = [4.0, 8.0, np.nan]
    result = interpolate_response(spend, outcomes, [15.0, 60.0])
    assert result.shape == (2, 2, 2)
    assert result[:, :, 0] == pytest.approx(1.5)
    assert np.isnan(result[:, :, 1]).all()


def test_grid_outcome_lookup_preserves_chain_and_draw_axes() -> None:
    spend = np.array([[10.0, 100.0], [20.0, 200.0], [30.0, np.nan]])
    values = np.zeros((2, 3, 3, 2), dtype=float)
    for chain in range(2):
        for draw in range(3):
            values[chain, draw, :, 0] = [1.0, 2.0, 3.0]
            values[chain, draw, :, 1] = [10.0, 20.0, np.nan]
    target = np.empty((2, 3, 2), dtype=float)
    target[:, :, 0] = 20.0
    target[:, :, 1] = 200.0
    channel_outcomes, mroi = _grid_outcome_at_optimized_spend(spend, values, target)
    assert channel_outcomes.shape == (2, 3, 2)
    assert channel_outcomes[:, :, 0] == pytest.approx(2.0)
    assert channel_outcomes[:, :, 1] == pytest.approx(20.0)
    assert mroi[:, :, 0] == pytest.approx(0.1)
    assert mroi[:, :, 1] == pytest.approx(0.1)


def test_native_bounds_apply_meridian_decimal_rounding() -> None:
    historical = np.array([10_000_000.0, 20_000_000.0])
    lower, upper = _native_bounds(historical, 30_000_000.0, 0.15, -6)
    np.testing.assert_array_equal(lower, [8_000_000.0, 17_000_000.0])
    np.testing.assert_array_equal(upper, [12_000_000.0, 23_000_000.0])


def test_posterior_gate_fails_closed_for_bad_rhat_divergences_and_mcse(tmp_path) -> None:
    rhat_path = tmp_path / "rhat.csv"
    pd.DataFrame(
        {
            "r_hat": [1.0, 1.02, np.nan],
            "ess_bulk": [100.0, 200.0, 50.0],
            "ess_tail": [100.0, 180.0, 45.0],
            "mcse_mean": [0.1, 0.2, 0.3],
        }
    ).to_csv(rhat_path, index=False)
    gate = _posterior_gate({"rhat_method": "rank", "divergence_count": 2}, rhat_path, 2)
    assert gate["status"] == "FAIL"
    assert gate["decision_evidence_eligible"] is False
    assert gate["undefined_rhat_count"] == 1
    assert gate["rhat_above_1_01_count"] == 1
    assert gate["sampler_divergence_count"] == 2


def test_posterior_gate_rejects_mcse_and_divergence_manifest_mismatch(tmp_path) -> None:
    rhat_path = tmp_path / "rhat.csv"
    pd.DataFrame(
        {
            "r_hat": [1.0],
            "ess_bulk": [100.0],
            "ess_tail": [100.0],
            "mcse_mean": [np.nan],
        }
    ).to_csv(rhat_path, index=False)
    gate = _posterior_gate({"divergence_count": 0}, rhat_path, 1)
    assert gate["status"] == "FAIL"
    assert gate["all_mcse_finite_nonnegative"] is False
    assert gate["divergence_count_reconciles"] is False


def test_posterior_gate_can_pass_only_when_all_independent_checks_reconcile(tmp_path) -> None:
    rhat_path = tmp_path / "rhat.csv"
    pd.DataFrame(
        {
            "r_hat": [1.0, 1.005],
            "ess_bulk": [800.0, 900.0],
            "ess_tail": [700.0, 850.0],
            "mcse_mean": [0.01, 0.02],
        }
    ).to_csv(rhat_path, index=False)
    diagnostics = {
        "rhat_method": "rank-normalized",
        "parameter_count": 2,
        "parameters_r_hat_over_1_01": 0,
        "max_r_hat": 1.005,
        "divergence_count": 0,
    }
    gate = _posterior_gate(diagnostics, rhat_path, 0)
    assert gate["status"] == "PASS"
    assert gate["decision_evidence_eligible"] is True
    assert gate["parameter_count_reconciles"] is True
    assert gate["max_rhat_reconciles"] is True
    assert gate["rhat_count_reconciles"] is True


def test_rank_probabilities_split_ties_without_channel_order_bias() -> None:
    draws = np.array(
        [
            [10.0, 10.0, 5.0],
            [5.0, 10.0, 10.0],
        ]
    )
    result = rank_probabilities(draws, ["A", "B", "C"])
    assert result["mean_rank"].tolist() == pytest.approx([2.25, 1.5, 2.25])
    assert result["rank_1_probability"].tolist() == pytest.approx([0.25, 0.5, 0.25])
    assert result["rank_2_probability"].tolist() == pytest.approx([0.25, 0.5, 0.25])
    assert result["rank_3_probability"].tolist() == pytest.approx([0.5, 0.0, 0.5])
    np.testing.assert_allclose(
        result[["rank_1_probability", "rank_2_probability", "rank_3_probability"]].sum(axis=1),
        np.ones(3),
    )


def test_write_report_uses_each_scenario_for_rank_probability_rows(tmp_path) -> None:
    from mmm_decision_lab.posterior_allocation import _write_report

    channels = ["Channel0", "Channel1"]
    scenario = "reference_30"
    channel_rows = [
        {"channel": channel, "median": 10.0, "ci90_low": 9.0, "ci90_high": 11.0}
        for channel in channels
    ]
    stability_rows = [
        {
            "channel": channel,
            "probability_spend_above_historical": 0.5,
            "probability_lower_constraint_binding": 0.1,
            "probability_upper_constraint_binding": 0.2,
            "probability_largest_incremental_revenue_contributor": 0.5,
        }
        for channel in channels
    ]
    draw_summary = {
        "constraint_fraction": 0.30,
        "objective_incremental_revenue": {
            "mean": 100.0,
            "median": 99.0,
            "ci90_low": 90.0,
            "ci90_high": 110.0,
        },
        "probability_outperforms_historical_allocation": 0.6,
        "mean_objective_improvement_over_historical": 5.0,
        "objective_lower_5pct_expected_value": 80.0,
        "channel_spend_summary": channel_rows,
        "channel_share_summary": channel_rows,
        "channel_roi_summary": channel_rows,
        "channel_grid_mroi_summary": channel_rows,
        "channel_objective_contribution_share_summary": channel_rows,
        "channel_stability_probabilities": stability_rows,
        "objective_draw_influence": {
            "objective_mean": 100.0,
            "top_tail_share_of_total_objective": 0.02,
            "top_tail_share_multiple_of_equal_draw_weight": 2.0,
            "relative_mean_change_without_top_tail": -0.01,
        },
        "chain_mean_objective_range": 2.0,
    }
    rank_rows = [
        {"scenario": scenario, "label": channel, "rank_1_probability": 0.5}
        for channel in channels
    ]
    result = {
        "disposition": "DESCRIPTIVE_ONLY_CONVERGENCE_GATE_FAILED",
        "approval_status": "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS",
        "source_model": {
            "workflow_run_id": 1,
            "artifact_id": 2,
            "serialized_model_sha256": "abc",
            "meridian_version": "2.2.2",
            "posterior_draws_used": 4000,
            "model_diagnostic_gate": {
                "status": "FAIL",
                "decision_evidence_eligible": False,
                "max_defined_rhat": 1.05,
                "rhat_above_1_01_count": 288,
                "undefined_rhat_count": 7,
                "minimum_bulk_ess": 66.0,
                "minimum_tail_ess": 201.0,
                "sampler_divergence_count": 62,
            },
        },
        "optimization": {
            "optimization_start": "2021-01-25",
            "optimization_end": "2023-10-16",
            "optimization_weeks": 143,
            "holdout_start": "2023-10-23",
            "holdout_end": "2024-01-15",
            "total_budget": 100.0,
            "native_grid_rounded_fixed_budget": 100.0,
            "grid_step_size": 1.0,
            "grid_gtol": 0.001,
            "channels": channels,
        },
        "draw_wise_optimization": {scenario: draw_summary},
        "channel_rank_probabilities": {
            "optimized_spend": rank_rows,
            "optimized_roi": rank_rows,
            "grid_marginal_roi": rank_rows,
            "incremental_revenue_contribution": rank_rows,
        },
        "fixed_candidate_assessments": {
            "equal_weight_assumption": {"status": "NOT_ASSESSED"}
        },
        "source_export_reconciliation": {
            "historical_allocation": {
                "status": "RECONCILED_WITHIN_2PCT",
                "max_channel_relative_error": 0.001,
                "max_channel_roi_relative_error": 0.001,
            }
        },
        "native_grid_reconciliation": {
            "saved_point_allocation_comparison": {
                "max_absolute_channel_difference": 1.0,
                "reconciles_within_one_coarse_grid_step": True,
            }
        },
        "constraint_sensitivity": [],
    }

    _write_report(result, tmp_path)
    report = (tmp_path / "POSTERIOR_ALLOCATION_ROBUSTNESS_REPORT.md").read_text(
        encoding="utf-8"
    )
    assert report.count("| ±30% | Channel") == 4
    assert "P(rank 1: spend)" in report
    assert "P(rank 1: incremental revenue contribution)" in report
    assert "Draw influence and objective concentration" in report


def test_draw_influence_summary_reports_concentration_without_filtering_draws() -> None:
    values = np.array([1.0] * 99 + [100.0])
    result = draw_influence_summary(values, extreme_fraction=0.01)
    assert result["draw_count"] == 100
    assert result["extreme_draw_count_each_tail"] == 1
    assert result["objective_mean"] == pytest.approx(1.99)
    assert result["mean_without_top_tail"] == pytest.approx(1.0)
    assert result["top_tail_share_of_total_objective"] == pytest.approx(100 / 199)
    assert result["top_tail_share_multiple_of_equal_draw_weight"] == pytest.approx(100 / 1.99)
    assert "every draw remains" in result["interpretation"]


def test_draw_influence_summary_rejects_invalid_fraction_and_empty_values() -> None:
    with pytest.raises(ValueError, match="extreme_fraction"):
        draw_influence_summary([1.0, 2.0], extreme_fraction=0.5)
    with pytest.raises(ValueError, match="at least one finite"):
        draw_influence_summary([np.nan, np.inf])


def test_optimize_single_draw_uses_meridian_grid_optimize_with_draw_specific_values() -> None:
    from dataclasses import dataclass
    from types import SimpleNamespace

    class FakeDataset:
        def __init__(self, values=None):
            self.values = values
            self.dims = ("grid_spend_index", "channel")
            self.attrs = {}

    class FakeGridDataset:
        def __init__(self, values):
            self.incremental_outcome_grid = FakeDataset(values)

        def copy(self, deep=False):
            assert deep is False
            return FakeGridDataset(self.incremental_outcome_grid.values.copy())

        def __setitem__(self, key, value):
            assert key == "incremental_outcome_grid"
            self.incremental_outcome_grid = FakeDataset(value[1])

    calls = []

    @dataclass
    class FakeGrid:
        _grid_dataset: FakeGridDataset

        @property
        def grid_dataset(self):
            return self._grid_dataset

        @property
        def incremental_outcome_grid(self):
            return self._grid_dataset.incremental_outcome_grid

        def optimize(self, scenario, spend_constraint_lower, spend_constraint_upper):
            calls.append(
                (
                    scenario,
                    spend_constraint_lower,
                    spend_constraint_upper,
                    self.grid_dataset.incremental_outcome_grid.values.copy(),
                )
            )
            return {"optimized": SimpleNamespace(values=np.array([60.0, 40.0]))}

    class FakeFixedBudgetScenario:
        def __init__(self, total_budget=None):
            self.total_budget = total_budget

    grid = FakeGrid(FakeGridDataset(np.zeros((2, 2))))
    draw_grid = np.array([[1.0, 2.0], [3.0, 4.0]])
    result = _optimize_single_draw(
        grid, SimpleNamespace(FixedBudgetScenario=FakeFixedBudgetScenario), draw_grid, 0.15
    )
    np.testing.assert_array_equal(result, [60.0, 40.0])
    assert grid.grid_dataset.incremental_outcome_grid.values.tolist() == [[0.0, 0.0], [0.0, 0.0]]
    assert calls[0][0].total_budget is None
    assert calls[0][1:3] == (0.15, 0.15)
    np.testing.assert_array_equal(calls[0][3], draw_grid)


def test_rebalance_candidate_spend_preserves_channel_mix_and_matches_native_budget() -> None:
    source = np.array([20.0, 30.0, 50.0])
    rebalanced, factor = rebalance_candidate_spend(source, 101.0)
    assert factor == pytest.approx(1.01)
    assert np.sum(rebalanced) == pytest.approx(101.0)
    np.testing.assert_allclose(rebalanced / np.sum(rebalanced), source / np.sum(source))


def test_rebalance_candidate_spend_rejects_invalid_candidate_or_budget() -> None:
    with pytest.raises(ValueError, match="finite one-dimensional"):
        rebalance_candidate_spend([[1.0, 2.0]], 3.0)
    with pytest.raises(ValueError, match="finite and positive"):
        rebalance_candidate_spend([1.0, 2.0], 0.0)


def test_export_reader_fails_closed_on_missing_expected_channel(tmp_path) -> None:
    from mmm_decision_lab.posterior_allocation import _load_exported_mean_metrics

    path = tmp_path / "budget.csv"
    pd.DataFrame(
        [
            {"channel": "Channel0", "metric": "mean", "spend": 1, "incremental_outcome": 2, "roi": 2, "mroi": 1},
            {"channel": "Channel1", "metric": "mean", "spend": 1, "incremental_outcome": 2, "roi": 2, "mroi": 1},
        ]
    ).to_csv(path, index=False)
    with pytest.raises(ValueError, match="channel set does not match"):
        _load_exported_mean_metrics(path, ["Channel0", "Channel1", "Channel2"])


def test_export_reader_fails_closed_on_nonfinite_mean_metrics(tmp_path) -> None:
    from mmm_decision_lab.posterior_allocation import _load_exported_mean_metrics

    path = tmp_path / "budget.csv"
    pd.DataFrame(
        [
            {"channel": "Channel0", "metric": "mean", "spend": np.nan, "incremental_outcome": 2, "roi": 2, "mroi": 1},
            {"channel": "Channel1", "metric": "mean", "spend": 1, "incremental_outcome": 2, "roi": 2, "mroi": 1},
        ]
    ).to_csv(path, index=False)
    with pytest.raises(ValueError, match="non-finite spend means"):
        _load_exported_mean_metrics(path, ["Channel0", "Channel1"])
