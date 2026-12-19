from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from mmm_decision_lab import sensitivity
from mmm_decision_lab.config import CHANNELS


def test_sensitivity_matrix_is_one_factor_at_a_time() -> None:
    scenarios = sensitivity.build_sensitivity_matrix()
    assert len(scenarios) == 9
    reference = scenarios[0]
    assert (reference.adstock, reference.max_lag, reference.saturation) == (
        "geometric",
        8,
        "hill",
    )
    assert reference.prior == sensitivity.DEFAULT_ROI_PRIOR

    expected = {
        "binomial_lag8_hill_default_prior": {"adstock"},
        "geometric_lag4_hill_default_prior": {"max_lag"},
        "geometric_lag12_hill_default_prior": {"max_lag"},
        "geometric_lag8_no_saturation_default_prior": {"saturation"},
        "geometric_lag8_hill_lower_centre_prior": {"prior"},
        "geometric_lag8_hill_wider_prior": {"prior"},
        "geometric_lag8_hill_beta_alpha_prior": {"adstock_prior"},
        "geometric_lag8_hill_later_ec_prior": {"saturation_prior"},
    }
    for scenario in scenarios[1:]:
        changed = set()
        if scenario.adstock != reference.adstock:
            changed.add("adstock")
        if scenario.max_lag != reference.max_lag:
            changed.add("max_lag")
        if scenario.saturation != reference.saturation:
            changed.add("saturation")
        if scenario.prior != reference.prior:
            changed.add("prior")
        if scenario.adstock_prior != reference.adstock_prior:
            changed.add("adstock_prior")
        if scenario.saturation_prior != reference.saturation_prior:
            changed.add("saturation_prior")
        assert changed == expected[scenario.scenario_id]


def test_adstock_and_saturation_prior_sensitivity_settings_are_explicit() -> None:
    scenarios = {item.scenario_id: item for item in sensitivity.build_sensitivity_matrix()}
    adstock = scenarios["geometric_lag8_hill_beta_alpha_prior"].adstock_prior
    saturation = scenarios["geometric_lag8_hill_later_ec_prior"].saturation_prior

    assert adstock is not None
    assert (adstock.concentration1, adstock.concentration0) == (2.0, 2.0)
    assert saturation is not None
    assert (saturation.loc, saturation.scale, saturation.low, saturation.high) == (
        1.2, 0.8, 0.1, 10.0
    )


def test_matrix_covers_required_lags_and_shapes() -> None:
    scenarios = sensitivity.build_sensitivity_matrix()
    assert {scenario.adstock for scenario in scenarios} == {"geometric", "binomial"}
    assert {scenario.max_lag for scenario in scenarios} == {4, 8, 12}
    assert {scenario.saturation for scenario in scenarios} == {"hill", "none"}
    assert {scenario.prior.name for scenario in scenarios} == {
        "default",
        "lower_centre",
        "wider",
    }


def _summary_fixture() -> pd.DataFrame:
    rows = []
    for index, channel in enumerate(CHANNELS):
        for distribution, offset in (("prior", 0.0), ("posterior", 0.2 + index * 0.1)):
            for metric, bump in (("mean", 0.0), ("ci_lo", -0.5), ("ci_hi", 0.5)):
                rows.append(
                    {
                        "channel": channel,
                        "metric": metric,
                        "distribution": distribution,
                        "roi": 1.0 + offset + bump,
                        "mroi": 0.8 + offset + bump,
                    }
                )
    return pd.DataFrame(rows)


def test_rhat_diagnostics_requires_and_reports_bulk_ess() -> None:
    result = sensitivity._rhat_diagnostics(
        SimpleNamespace(sample_stats={"diverging": np.asarray([[False, False]])}),
        FakeArviz,
    )

    assert result["status"] == "review_required"
    assert result["max_rhat"] == pytest.approx(1.02)
    assert result["bulk_ess_status"] == "assessed"
    assert result["bulk_ess_min"] == pytest.approx(180.0)
    assert result["bulk_ess_parameters_assessed"] == 2


def test_channel_metrics_include_interval_movement_and_ranks() -> None:
    scenario = sensitivity.build_sensitivity_matrix()[0]
    result = sensitivity._channel_metrics(_summary_fixture(), scenario)
    assert len(result) == len(CHANNELS)
    first = result.loc[result["channel"] == CHANNELS[0]].iloc[0]
    assert first["prior_roi_mean"] == pytest.approx(1.0)
    assert first["posterior_roi_mean"] == pytest.approx(1.2)
    assert first["roi_prior_to_posterior_shift"] == pytest.approx(0.2)
    assert first["roi_prior_ci_width"] == pytest.approx(1.0)
    assert first["roi_posterior_ci_width"] == pytest.approx(1.0)
    assert first["roi_ci_width_change_pct"] == pytest.approx(0.0)
    assert first["roi_rank"] == len(CHANNELS)


def test_stability_table_flags_material_rank_or_allocation_movement() -> None:
    roi = pd.DataFrame(
        [
            {"scenario_id": "a", "channel": "Channel0", "posterior_roi_mean": 5, "posterior_mroi_mean": 4, "roi_rank": 1, "mroi_rank": 1},
            {"scenario_id": "b", "channel": "Channel0", "posterior_roi_mean": 2, "posterior_mroi_mean": 1, "roi_rank": 3, "mroi_rank": 2},
        ]
    )
    allocations = pd.DataFrame(
        [
            {"scenario_id": "a", "channel": "Channel0", "allocation_share": 0.40, "allocation_rank": 1},
            {"scenario_id": "b", "channel": "Channel0", "allocation_share": 0.52, "allocation_rank": 1},
        ]
    )
    result = sensitivity._stability_table(roi, allocations)
    assert result.loc[0, "roi_rank_range"] == pytest.approx(2.0)
    assert result.loc[0, "allocation_share_range"] == pytest.approx(0.12)
    assert result.loc[0, "stability_label"] == "sensitive"


def test_data_fingerprint_is_independent_of_input_row_order(panel) -> None:
    assert sensitivity._data_fingerprint(panel) == sensitivity._data_fingerprint(
        panel.sample(frac=1.0, random_state=4)
    )


class FakeRhatDataset:
    data_vars = {"beta_m": np.asarray([1.00, 1.02])}

    def __getitem__(self, key):
        return self.data_vars[key]

    def to_dataframe(self):
        return pd.DataFrame({"beta_m": [1.00, 1.02]})


class FakeESSDataset:
    data_vars = {"beta_m": np.asarray([250.0, 180.0])}

    def __getitem__(self, key):
        return self.data_vars[key]

    def to_dataframe(self):
        return pd.DataFrame({"beta_m": [250.0, 180.0]})


class FakeArviz:
    @staticmethod
    def rhat(inference_data, method):
        assert method == "rank"
        return FakeRhatDataset()

    @staticmethod
    def ess(inference_data, method):
        assert method == "bulk"
        return FakeESSDataset()


class FakeVariableDataset:
    def __init__(self, data_vars):
        self.data_vars = data_vars

    def __getitem__(self, key):
        return self.data_vars[key]

    def to_dataframe(self):
        if any(np.asarray(value).ndim == 0 for value in self.data_vars.values()):
            raise ValueError("no valid index for a 0-dimensional object")
        return pd.DataFrame(self.data_vars)


class FakePosterior:
    def __init__(self):
        self.data_vars = {
            "alpha": np.asarray([10.0, 20.0]),
            "beta": np.asarray(30.0),
        }

    def __getitem__(self, names):
        if isinstance(names, str):
            names = [names]
        assert len(names) == 1
        return FakeVariableDataset({name: self.data_vars[name] for name in names})


class StreamingFakeArviz:
    calls = []

    @classmethod
    def rhat(cls, posterior_variable, method):
        assert method == "rank"
        names = list(posterior_variable.data_vars)
        assert len(names) == 1
        name = names[0]
        cls.calls.append(("rhat", name))
        values = {
            "alpha": np.asarray([1.00, 1.02]),
            "beta": np.asarray(1.03),
        }
        return FakeVariableDataset({name: values[name]})

    @classmethod
    def ess(cls, posterior_variable, method):
        assert method == "bulk"
        names = list(posterior_variable.data_vars)
        assert len(names) == 1
        name = names[0]
        cls.calls.append(("ess", name))
        values = {
            "alpha": np.asarray([250.0, 180.0]),
            "beta": np.asarray(160.0),
        }
        return FakeVariableDataset({name: values[name]})


def test_rhat_and_bulk_ess_process_posterior_variables_individually() -> None:
    StreamingFakeArviz.calls.clear()
    inference_data = SimpleNamespace(
        posterior=FakePosterior(),
        sample_stats={"diverging": np.asarray([[False, False], [False, False]])},
    )

    result = sensitivity._rhat_diagnostics(inference_data, StreamingFakeArviz)

    assert StreamingFakeArviz.calls == [
        ("rhat", "alpha"),
        ("rhat", "beta"),
        ("ess", "alpha"),
        ("ess", "beta"),
    ]
    assert result["max_rhat"] == pytest.approx(1.03)
    assert result["parameters_over_threshold"] == 2
    assert result["rhat_parameters_assessed"] == 3
    assert result["rhat_parameters_unassessed"] == 0
    assert result["rhat_table"][-1] == {
        "variable": "beta",
        "r_hat": pytest.approx(1.03),
        "rhat_status": "assessed",
    }
    assert result["bulk_ess_status"] == "assessed"
    assert result["bulk_ess_min"] == pytest.approx(160.0)
    assert result["bulk_ess_parameters_assessed"] == 3
    assert result["divergences"] == 0


def test_undefined_scalar_rhat_is_recorded_without_crashing_and_not_passed() -> None:
    class UndefinedScalarArviz(StreamingFakeArviz):
        @classmethod
        def rhat(cls, posterior_variable, method):
            names = list(posterior_variable.data_vars)
            name = names[0]
            values = {
                "alpha": np.asarray([1.002, 1.004]),
                "beta": np.asarray(float("nan")),
            }
            return FakeVariableDataset({name: values[name]})

    result = sensitivity._rhat_diagnostics(
        SimpleNamespace(
            posterior=FakePosterior(),
            sample_stats={"diverging": np.asarray([[False, False]])},
        ),
        UndefinedScalarArviz,
    )

    assert result["status"] == "review_required"
    assert result["rhat_parameters_assessed"] == 2
    assert result["rhat_parameters_unassessed"] == 1
    assert result["parameters_over_threshold"] == 0
    assert result["rhat_table"][-1]["r_hat"] is None
    assert result["rhat_table"][-1]["rhat_status"] == "undefined"


class FakeModel:
    instances = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.inference_data = SimpleNamespace(
            sample_stats={"diverging": np.asarray([[False, False], [False, False]])}
        )
        self.prior_call = None
        self.posterior_call = None
        self.__class__.instances.append(self)

    def sample_prior(self, n_draws, seed, batch_size=100):
        self.prior_call = (n_draws, seed, batch_size)

    def sample_posterior(self, **kwargs):
        self.posterior_call = kwargs


class FakeMediaSummary:
    def __init__(self, model, **kwargs):
        self.selected_times = kwargs["selected_times"]
        self.confidence_level = kwargs["confidence_level"]

    def get_paid_summary_metrics(self, aggregate_times):
        assert aggregate_times is True
        return _summary_fixture()

    def summary_table(self, **kwargs):
        return pd.DataFrame(
            {"channel": list(CHANNELS), "formatted_roi": ["1.0"] * len(CHANNELS)}
        )


class FakeDiagnostics:
    def __init__(self, model):
        self.model = model

    def predictive_accuracy_table(self):
        return pd.DataFrame({"split": ["train", "test"], "rmse": [2.0, 3.0]})


class FakeReviewerResult:
    overall_status = "WARN"
    summary_message = "Synthetic test health status."
    health_score = 75.0
    checks_status = {"convergence": "WARN"}
    channel_calibration_status = {}


class FakeReviewer:
    def __init__(self, model):
        self.model = model

    def run(self):
        return FakeReviewerResult()


class FakeOptimizer:
    def __init__(self, model):
        self.model = model

    def optimize(self, **kwargs):
        assert kwargs["fixed_budget"] is True
        assert kwargs["end_date"] == "2023-07-03"
        spend = np.arange(1, len(CHANNELS) + 1, dtype=float)
        frame = pd.DataFrame(
            {
                "channel": list(CHANNELS),
                "spend": spend,
                "pct_of_spend": spend / spend.sum(),
            }
        )
        return SimpleNamespace(optimized_data=frame, nonoptimized_data=frame)


class FakeSpec:
    @staticmethod
    def DateRange(**kwargs):
        return kwargs

    @staticmethod
    def HoldoutSpec(**kwargs):
        return kwargs

    @staticmethod
    def ModelSpec(**kwargs):
        return kwargs


class FakePrior:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


def _fake_components():
    return SimpleNamespace(
        arviz=FakeArviz(),
        tfp_jax=SimpleNamespace(
            distributions=SimpleNamespace(
                LogNormal=lambda *args, **kwargs: (args, kwargs),
                Beta=lambda *args, **kwargs: (args, kwargs),
                TruncatedNormal=lambda *args, **kwargs: (args, kwargs),
            )
        ),
        constants=SimpleNamespace(ROI_M="roi_m", ALPHA_M="alpha_m", EC_M="ec_m"),
        optimizer=SimpleNamespace(BudgetOptimizer=FakeOptimizer),
        visualizer=SimpleNamespace(
            MediaSummary=FakeMediaSummary,
            ModelDiagnostics=FakeDiagnostics,
        ),
        reviewer=SimpleNamespace(ModelReviewer=FakeReviewer),
        data_frame_input_data_builder=object(),
        model=SimpleNamespace(Meridian=FakeModel),
        prior_distribution=SimpleNamespace(PriorDistribution=FakePrior),
        spec=FakeSpec,
    )


def test_runner_uses_paired_holdout_seed_and_training_only_outputs(panel, tmp_path, monkeypatch) -> None:
    FakeModel.instances.clear()
    monkeypatch.setattr(sensitivity, "_load_meridian_components", _fake_components)
    monkeypatch.setattr(
        sensitivity,
        "build_meridian_input",
        lambda frame, builder: {"rows": len(frame)},
    )

    selected = [scenario.scenario_id for scenario in sensitivity.build_sensitivity_matrix()]
    result = sensitivity.run_sensitivity_analysis(
        panel,
        tmp_path,
        profile_name="smoke",
        holdout_weeks=5,
        seed=41,
        scenario_ids=selected,
    )

    assert result["manifest"]["scenario_count"] == len(selected)
    assert result["manifest"]["holdout_start"] == "2023-07-10"
    assert result["manifest"]["holdout_end"] == "2023-08-07"
    assert result["manifest"]["training_end"] == "2023-07-03"
    assert result["manifest"]["seed"] == 41
    assert result["manifest"]["completed_scenarios"] == len(selected)
    assert result["manifest"]["decision_evidence_eligible_scenarios"] == 0
    assert result["stability"].empty
    assert all(
        not item["manifest"]["decision_evidence_eligible"]
        for item in result["scenario_results"]
    )
    assert all(model.prior_call == (200, 41, 10) for model in FakeModel.instances)
    assert all(model.posterior_call["seed"] == 41 for model in FakeModel.instances)
    assert all(model.posterior_call["n_chains"] == [1, 1] for model in FakeModel.instances)
    assert all(
        model.posterior_call["reconstruction_batch_size"] == 5
        for model in FakeModel.instances
    )
    assert all(
        model.posterior_call["parallel_iterations"] == 1
        for model in FakeModel.instances
    )
    assert all(
        item["manifest"]["bulk_ess_passed"]
        for item in result["scenario_results"]
    )
    assert all(
        model.kwargs["model_spec"]["holdout"]["spec"][0]["start_date"] == "2023-07-10"
        for model in FakeModel.instances
    )
    assert {model.kwargs["model_spec"]["max_lag"] for model in FakeModel.instances} == {4, 8, 12}
    assert {
        model.kwargs["model_spec"]["adstock_decay_spec"] for model in FakeModel.instances
    } == {"geometric", "binomial"}
    assert {
        model.kwargs["model_spec"]["saturation_spec"] for model in FakeModel.instances
    } == {"hill", "none"}
    assert len(result["roi_metrics"]) == len(selected) * len(CHANNELS)
    assert len(result["allocations"]) == len(selected) * len(CHANNELS)
    assert "Smoke-only evidence" in (tmp_path / "sensitivity_report.md").read_text()
    assert (tmp_path / "sensitivity_matrix.csv").exists()
    assert (tmp_path / "sensitivity_ranking_stability.csv").exists()
    for scenario_id in selected:
        assert (tmp_path / "scenarios" / scenario_id / "scenario_manifest.json").exists()
        assert (tmp_path / "scenarios" / scenario_id / "channel_roi_mroi.csv").exists()


def test_missing_bulk_ess_prevents_complete_eligible_scenario(panel, tmp_path, monkeypatch) -> None:
    FakeModel.instances.clear()
    components = _fake_components()
    components.arviz = SimpleNamespace(rhat=FakeArviz.rhat)
    monkeypatch.setattr(sensitivity, "_load_meridian_components", lambda: components)
    monkeypatch.setattr(
        sensitivity,
        "build_meridian_input",
        lambda frame, builder: {"rows": len(frame)},
    )

    scenario_id = sensitivity.build_sensitivity_matrix()[0].scenario_id
    result = sensitivity.run_sensitivity_analysis(
        panel,
        tmp_path,
        profile_name="standard",
        holdout_weeks=5,
        seed=41,
        scenario_ids=[scenario_id],
    )

    manifest = result["scenario_results"][0]["manifest"]
    assert manifest["status"] == "partial"
    assert manifest["bulk_ess_passed"] is False
    assert manifest["decision_evidence_eligible"] is False
    assert any("Bulk ESS diagnostics" in error for error in manifest["errors"])


def test_unknown_scenario_id_is_rejected(panel, tmp_path) -> None:
    with pytest.raises(ValueError, match="Unknown scenario IDs"):
        sensitivity.run_sensitivity_analysis(panel, tmp_path, scenario_ids=["not-a-real-scenario"])


def test_holdout_must_leave_training_weeks(panel, tmp_path) -> None:
    with pytest.raises(ValueError, match="shorter than the available history"):
        sensitivity.run_sensitivity_analysis(panel, tmp_path, holdout_weeks=32)


def test_analysis_report_tolerates_null_nested_evidence(tmp_path) -> None:
    scenario = sensitivity.build_sensitivity_matrix()[0]
    result = {
        "manifest": {
            "scenario_id": scenario.scenario_id,
            "status": "partial",
            "adstock": scenario.adstock,
            "max_lag": scenario.max_lag,
            "saturation": scenario.saturation,
            "prior": None,
            "health": None,
            "convergence": None,
            "decision_evidence_eligible": False,
            "errors": None,
        },
        "roi_metrics": pd.DataFrame(),
        "predictive": pd.DataFrame(),
        "allocation": pd.DataFrame(),
    }
    run_manifest = {
        "profile": "standard",
        "failed_scenarios": None,
        "panel_sha256": None,
        "geographies": None,
        "panel_start": None,
        "panel_end": None,
        "holdout_start": None,
        "holdout_end": None,
        "seed": 2026,
        "primary_model_comparison": None,
    }

    sensitivity._write_analysis_report(
        tmp_path,
        run_manifest,
        [result],
        pd.DataFrame(),
    )

    report = (tmp_path / "sensitivity_report.md").read_text(encoding="utf-8")
    assert "Complete / partial / failed: **0 / 1 / 0**" in report
    assert "Primary-run lineage comparison: **not recorded**" in report
    assert "Health | not available" not in report
    assert "LogNormal(not available, not available)" in report
    assert "No validated final artifact was uploaded." in report or "not available" in report

