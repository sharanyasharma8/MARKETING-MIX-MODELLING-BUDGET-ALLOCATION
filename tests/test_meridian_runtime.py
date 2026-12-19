from __future__ import annotations

import json
import sys
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from mmm_decision_lab import cli
from mmm_decision_lab.cli import build_parser
from mmm_decision_lab.meridian_model import (
    _is_meridian_sampling_error,
    _resolve_time_windows,
    _select_training_only_knots,
    _write_posterior_diagnostics,
)


def test_resolve_time_windows_keeps_the_final_13_weeks_out_of_training(panel) -> None:
    windows = _resolve_time_windows(panel, holdout_weeks=13)
    dates = pd.DatetimeIndex(pd.to_datetime(panel["time"]).unique()).sort_values()

    assert windows["training_weeks"] == len(dates) - 13
    assert windows["holdout_weeks"] == 13
    assert windows["training_end"] == dates[-14].date().isoformat()
    assert windows["holdout_start"] == dates[-13].date().isoformat()
    assert windows["holdout_end"] == dates[-1].date().isoformat()
    assert windows["training_end"] < windows["holdout_start"]


@pytest.mark.parametrize("holdout_weeks", [0, -1, True, 13.0])
def test_resolve_time_windows_rejects_invalid_holdout_size(
    panel, holdout_weeks: int
) -> None:
    with pytest.raises(ValueError, match="positive integer"):
        _resolve_time_windows(panel, holdout_weeks=holdout_weeks)


def test_resolve_time_windows_rejects_a_gapped_weekly_panel(panel) -> None:
    dates = pd.DatetimeIndex(pd.to_datetime(panel["time"]).unique()).sort_values()
    panel = panel.loc[pd.to_datetime(panel["time"]) != dates[8]]

    with pytest.raises(ValueError, match="complete, consecutive weekly timeline"):
        _resolve_time_windows(panel, holdout_weeks=13)


def test_resolve_time_windows_rejects_missing_dates(panel) -> None:
    panel.loc[panel.index[0], "time"] = pd.NaT

    with pytest.raises(ValueError, match="missing weekly dates"):
        _resolve_time_windows(panel, holdout_weeks=13)


def _fake_arviz_components():
    class FakeArray:
        def __init__(self, values, dims=(), coords=None):
            self.values = np.asarray(values)
            self.dims = dims
            self.coords = coords or {}

    class FakeDataset:
        def __init__(self, data_vars):
            self.data_vars = data_vars

        def __getitem__(self, key):
            return self.data_vars[key]

        def __contains__(self, key):
            return key in self.data_vars

    class FakePosterior:
        def __init__(self, data_vars, sizes):
            self.data_vars = data_vars
            self.sizes = sizes

        def __getitem__(self, keys):
            return FakeDataset({key: self.data_vars[key] for key in keys})

    return FakeArray, FakeDataset, FakePosterior


def test_posterior_diagnostics_recompute_rank_rhat_ess_mcse_and_chain_divergences(
    tmp_path, monkeypatch
) -> None:
    from mmm_decision_lab.config import PROFILES

    FakeArray, FakeDataset, FakePosterior = _fake_arviz_components()
    posterior = FakePosterior(
        {
            "alpha": FakeArray(
                [1.0, 2.0],
                dims=("channel",),
                coords={"channel": ["Channel0", "Channel1"]},
            ),
            "beta": FakeArray(0.5),
        },
        sizes={"chain": 4, "draw": 1000, "channel": 2},
    )
    summary_frames = {
        "alpha": pd.DataFrame(
            {
                "mean": [0.7, 1.2],
                "sd": [0.1, 0.2],
                "hdi_5%": [0.5, 0.8],
                "hdi_95%": [0.9, 1.6],
                "mcse_mean": [0.01, 0.02],
                "mcse_sd": [0.001, 0.002],
                "ess_bulk": [250.0, 40.0],
                "ess_tail": [200.0, 30.0],
                "r_hat": [1.005, 1.02],
            },
            index=pd.Index(["alpha[Channel0]", "alpha[Channel1]"], name="parameter"),
        ),
        "beta": pd.DataFrame(
            {
                "mean": [0.5],
                "sd": [0.0],
                "hdi_5%": [0.5],
                "hdi_95%": [0.5],
                "mcse_mean": [0.0],
                "mcse_sd": [0.0],
                "ess_bulk": [4000.0],
                "ess_tail": [4000.0],
                "r_hat": [np.nan],
            },
            index=pd.Index(["beta"], name="parameter"),
        ),
    }

    class FakeArviz:
        @staticmethod
        def summary(target, **kwargs):
            name = next(iter(target.data_vars))
            assert kwargs["hdi_prob"] == 0.90
            return summary_frames[name].copy()

        @staticmethod
        def rhat(target, method):
            assert method == "rank"
            name = next(iter(target.data_vars))
            values = {"alpha": [1.005, 1.02], "beta": np.nan}[name]
            return FakeDataset({name: FakeArray(values)})

        @staticmethod
        def ess(target, method):
            name = next(iter(target.data_vars))
            values = {
                "bulk": {"alpha": [250.0, 40.0], "beta": 4000.0},
                "tail": {"alpha": [200.0, 30.0], "beta": 4000.0},
            }[method][name]
            return FakeDataset({name: FakeArray(values)})

        @staticmethod
        def mcse(target, method):
            assert method == "mean"
            name = next(iter(target.data_vars))
            values = {"alpha": [0.01, 0.02], "beta": 0.0}[name]
            return FakeDataset({name: FakeArray(values)})

    monkeypatch.setitem(sys.modules, "arviz", FakeArviz)
    divergence_values = np.zeros((4, 5), dtype=bool)
    divergence_values[0, 1] = True
    divergence_values[2, 4] = True
    inference_data = SimpleNamespace(
        posterior=posterior,
        sample_stats=FakeDataset(
            {"diverging": FakeArray(divergence_values, dims=("chain", "draw"))}
        ),
    )

    result = _write_posterior_diagnostics(
        inference_data, tmp_path, "standard", PROFILES["standard"]
    )

    assert result["chains"] == 4
    assert result["kept_draws_per_chain"] == 1000
    assert result["parameter_count"] == 3
    assert result["rhat_method"] == "ArviZ az.rhat(method='rank')"
    assert result["rhat_parameters_assessed"] == 2
    assert result["rhat_parameters_unassessed"] == 1
    assert result["max_r_hat"] == pytest.approx(1.02)
    assert result["parameters_r_hat_over_1_01"] == 1
    assert result["bulk_ess_min"] == pytest.approx(40.0)
    assert result["tail_ess_min"] == pytest.approx(30.0)
    assert result["mcse_mean_max"] == pytest.approx(0.02)
    assert result["divergence_count"] == 2
    assert result["divergence_rate"] == pytest.approx(0.10)
    assert result["divergences_by_chain"] == [1, 0, 1, 0]
    assert result["convergence_gate"]["status"] == "FAIL"
    assert not result["convergence_gate"]["checks"]["all_stochastic_parameter_rhat_defined"]

    exported = pd.read_csv(tmp_path / "rhat_by_parameter.csv")
    beta = exported.loc[exported["parameter"] == "beta"].iloc[0]
    assert pd.isna(beta["r_hat"])
    assert beta["rhat_status"] == "undefined"
    assert bool(beta["diagnostic_summary_consistent"])

    persisted = json.loads((tmp_path / "posterior_diagnostics.json").read_text())
    assert persisted["rhat_parameters_unassessed"] == 1
    assert persisted["divergences_by_chain"] == [1, 0, 1, 0]


def test_convergence_gate_requires_all_diagnostics_and_exact_standard_profile(
    tmp_path, monkeypatch
) -> None:
    from mmm_decision_lab.config import PROFILES

    FakeArray, FakeDataset, FakePosterior = _fake_arviz_components()
    summary = pd.DataFrame(
        {
            "mean": [0.7],
            "sd": [0.1],
            "hdi_5%": [0.5],
            "hdi_95%": [0.9],
            "mcse_mean": [0.01],
            "mcse_sd": [0.001],
            "ess_bulk": [500.0],
            "ess_tail": [450.0],
            "r_hat": [1.01],
        },
        index=pd.Index(["alpha"], name="parameter"),
    )

    class FakeArviz:
        @staticmethod
        def summary(target, **kwargs):
            return summary.copy()

        @staticmethod
        def rhat(target, method):
            assert method == "rank"
            return FakeDataset({"alpha": FakeArray(1.01)})

        @staticmethod
        def ess(target, method):
            return FakeDataset({"alpha": FakeArray(500.0 if method == "bulk" else 450.0)})

        @staticmethod
        def mcse(target, method):
            return FakeDataset({"alpha": FakeArray(0.01)})

    monkeypatch.setitem(sys.modules, "arviz", FakeArviz)
    posterior = FakePosterior(
        {"alpha": FakeArray(0.5)},
        sizes={"chain": 4, "draw": 1000},
    )
    inference_data = SimpleNamespace(
        posterior=posterior,
        sample_stats=FakeDataset(
            {"diverging": FakeArray(np.zeros((4, 1000), dtype=bool), dims=("chain", "draw"))}
        ),
    )

    standard = _write_posterior_diagnostics(
        inference_data, tmp_path / "standard", "standard", PROFILES["standard"]
    )
    assert standard["convergence_gate"]["status"] == "PASS"
    assert standard["convergence_gate"]["checks"]["maximum_rank_normalized_rhat_at_most_1_01"]

    smoke = _write_posterior_diagnostics(
        inference_data, tmp_path / "smoke", "smoke", PROFILES["smoke"]
    )
    assert smoke["convergence_gate"]["status"] == "FAIL"
    assert not smoke["convergence_gate"]["checks"]["full_standard_profile"]


def test_deterministic_prior_parameters_are_not_counted_as_unassessed(
    tmp_path, monkeypatch
) -> None:
    from mmm_decision_lab.config import PROFILES

    FakeArray, FakeDataset, FakePosterior = _fake_arviz_components()
    stochastic_summary = pd.DataFrame(
        {
            "mean": [0.7],
            "sd": [0.1],
            "hdi_5%": [0.5],
            "hdi_95%": [0.9],
            "mcse_mean": [0.01],
            "mcse_sd": [0.001],
            "ess_bulk": [500.0],
            "ess_tail": [450.0],
            "r_hat": [1.005],
        },
        index=pd.Index(["alpha"], name="parameter"),
    )
    fixed_summary = pd.DataFrame(
        {
            "mean": [1.0],
            "sd": [0.0],
            "hdi_5%": [1.0],
            "hdi_95%": [1.0],
            "mcse_mean": [0.0],
            "mcse_sd": [0.0],
            "ess_bulk": [4000.0],
            "ess_tail": [4000.0],
            "r_hat": [np.nan],
        },
        index=pd.Index(["slope_m[Channel0]"], name="parameter"),
    )

    class FakeArviz:
        @staticmethod
        def summary(target, **kwargs):
            name = next(iter(target.data_vars))
            return (stochastic_summary if name == "alpha" else fixed_summary).copy()

        @staticmethod
        def rhat(target, method):
            name = next(iter(target.data_vars))
            return FakeDataset({name: FakeArray(1.005 if name == "alpha" else np.nan)})

        @staticmethod
        def ess(target, method):
            name = next(iter(target.data_vars))
            value = 500.0 if name == "alpha" and method == "bulk" else (
                450.0 if name == "alpha" else 4000.0
            )
            return FakeDataset({name: FakeArray(value)})

        @staticmethod
        def mcse(target, method):
            name = next(iter(target.data_vars))
            return FakeDataset({name: FakeArray(0.01 if name == "alpha" else 0.0)})

    class Deterministic:
        pass

    monkeypatch.setitem(sys.modules, "arviz", FakeArviz)
    posterior = FakePosterior(
        {"alpha": FakeArray(0.5), "slope_m": FakeArray(1.0)},
        sizes={"chain": 4, "draw": 1000},
    )
    inference_data = SimpleNamespace(
        posterior=posterior,
        sample_stats=FakeDataset(
            {"diverging": FakeArray(np.zeros((4, 1000), dtype=bool), dims=("chain", "draw"))}
        ),
    )
    model_spec = SimpleNamespace(prior=SimpleNamespace(slope_m=Deterministic()))

    result = _write_posterior_diagnostics(
        inference_data,
        tmp_path,
        "standard",
        PROFILES["standard"],
        model_spec=model_spec,
    )

    assert result["convergence_gate"]["status"] == "PASS"
    assert result["parameter_count"] == 2
    assert result["stochastic_parameter_count"] == 1
    assert result["deterministic_prior_parameter_count"] == 1
    assert result["deterministic_prior_families"] == ["slope_m"]
    assert result["rhat_parameters_assessed"] == 1
    assert result["rhat_parameters_unassessed"] == 0
    assert result["rhat_parameters_not_applicable"] == 1

    exported = pd.read_csv(tmp_path / "rhat_by_parameter.csv")
    slope = exported.loc[exported["parameter_family"] == "slope_m"].iloc[0]
    assert pd.isna(slope["r_hat"])
    assert slope["rhat_status"] == "not_applicable_deterministic_prior"
    assert slope["ess_bulk_status"] == "not_applicable_deterministic_prior"
    assert slope["ess_tail_status"] == "not_applicable_deterministic_prior"
    assert slope["mcse_status"] == "not_applicable_deterministic_prior"


def test_sampling_failure_is_persisted_with_exact_profile_and_error(tmp_path) -> None:
    from mmm_decision_lab.config import PROFILES
    from mmm_decision_lab.meridian_model import _write_sampling_failure

    windows = {
        "start_date": "2021-01-04",
        "training_end": "2023-10-16",
        "holdout_start": "2023-10-23",
        "holdout_end": "2024-01-15",
    }
    _write_sampling_failure(
        tmp_path,
        RuntimeError("synthetic sampling failure"),
        "standard",
        PROFILES["standard"],
        2026,
        windows,
    )

    failure = json.loads((tmp_path / "sampling_failure.json").read_text())
    assert failure["profile"] == "standard"
    assert failure["chains"] == 4
    assert failure["adapt_draws_per_chain"] == 1000
    assert failure["burnin_draws_per_chain"] == 500
    assert failure["kept_draws_per_chain"] == 1000
    assert failure["prior_draws"] == 500
    assert failure["exception_type"] == "RuntimeError"
    assert failure["message"] == "synthetic sampling failure"
    assert failure["holdout_start"] == "2023-10-23"


def test_only_meridian_nonconvergence_plot_error_is_treated_as_diagnostic_unavailable() -> None:
    class MCMCSamplingError(RuntimeError):
        pass

    assert _is_meridian_sampling_error(MCMCSamplingError("not converged"))
    assert not _is_meridian_sampling_error(ValueError("unrelated plotting problem"))


class _FakeTrainingInputBuilder:
    def __init__(self, **kwargs) -> None:
        self.kpi_frame = None

    def with_kpi(self, frame):
        self.kpi_frame = frame.copy()
        return self

    def __getattr__(self, name):
        if name.startswith("with_"):
            return lambda *args, **kwargs: self
        raise AttributeError(name)

    def build(self):
        return {"kpi": self.kpi_frame}


class _FakeTrainingBuilderModule:
    DataFrameInputDataBuilder = _FakeTrainingInputBuilder


def test_validate_cli_does_not_access_run_only_aks_options(
    panel, tmp_path, monkeypatch, capsys
) -> None:
    data_path = tmp_path / "panel.csv"
    data_path.write_text("validated by the fixture", encoding="utf-8")

    class FakeQuality:
        @staticmethod
        def to_dict():
            return {"status": "pass"}

    monkeypatch.setattr(cli, "_load_model_frame", lambda args: (panel, None))
    monkeypatch.setattr(cli, "validate_panel", lambda frame: FakeQuality())
    monkeypatch.setattr(cli, "profile_panel", lambda frame, output: {"rows": len(frame)})

    output = tmp_path / "validation-output"
    result = cli.main(
        ["validate", "--data", str(data_path), "--output", str(output)]
    )

    assert result == 0
    assert (output / "data_quality.json").is_file()
    assert '"status": "pass"' in capsys.readouterr().out


def test_training_only_aks_selects_knots_without_holdout_kpi(panel) -> None:
    dates = pd.DatetimeIndex(pd.to_datetime(panel["time"]).unique()).sort_values()
    training_end = dates[-14].date().isoformat()
    captured = {}

    class FakeAKS:
        def __init__(self, input_data) -> None:
            captured["input_data"] = input_data

        def automatic_knot_selection(self):
            return SimpleNamespace(knots=np.asarray([0, 7, 18], dtype=int))

    knots = _select_training_only_knots(
        panel,
        training_end,
        _FakeTrainingBuilderModule,
        FakeAKS,
    )

    training_frame = captured["input_data"]["kpi"]
    training_times = pd.to_datetime(training_frame["time"])

    assert knots == [0, 7, 18]
    assert training_times.max().date().isoformat() == training_end
    assert len(training_times.unique()) == 19
    assert training_frame.groupby("geo")["time"].count().eq(19).all()
    assert not (training_times > pd.Timestamp(training_end)).any()


def test_training_only_aks_allows_zero_internal_knots(panel) -> None:
    dates = pd.DatetimeIndex(pd.to_datetime(panel["time"]).unique()).sort_values()
    training_end = dates[-14].date().isoformat()
    captured = {}

    class ZeroMinimumAKS:
        def __init__(self, input_data) -> None:
            captured["input_data"] = input_data

        def automatic_knot_selection(self, **kwargs):
            captured["kwargs"] = kwargs
            return SimpleNamespace(knots=np.asarray([0], dtype=int))

    knots = _select_training_only_knots(
        panel,
        training_end,
        _FakeTrainingBuilderModule,
        ZeroMinimumAKS,
        min_internal_knots=0,
        max_internal_knots=8,
        base_penalty=np.geomspace(0.01, 100.0, num=5),
    )

    assert knots == [0]
    assert captured["kwargs"]["min_internal_knots"] == 0
    assert captured["kwargs"]["max_internal_knots"] == 8
    observed_dates = pd.to_datetime(captured["input_data"]["kpi"]["time"])
    assert observed_dates.max().date().isoformat() == training_end


def test_training_only_aks_passes_penalty_and_internal_knot_bounds(panel) -> None:
    dates = pd.DatetimeIndex(pd.to_datetime(panel["time"]).unique()).sort_values()
    training_end = dates[-14].date().isoformat()
    captured = {}
    penalties = np.geomspace(10.0, 200.0, num=5)

    class TunedAKS:
        def __init__(self, input_data) -> None:
            captured["input_data"] = input_data

        def automatic_knot_selection(self, **kwargs):
            captured["kwargs"] = kwargs
            return SimpleNamespace(knots=np.asarray([0, 7, 18], dtype=int))

    knots = _select_training_only_knots(
        panel,
        training_end,
        _FakeTrainingBuilderModule,
        TunedAKS,
        min_internal_knots=2,
        max_internal_knots=8,
        base_penalty=penalties,
    )

    assert knots == [0, 7, 18]
    assert captured["kwargs"]["min_internal_knots"] == 2
    assert captured["kwargs"]["max_internal_knots"] == 8
    np.testing.assert_array_equal(captured["kwargs"]["base_penalty"], penalties)
    observed_dates = pd.to_datetime(captured["input_data"]["kpi"]["time"])
    assert observed_dates.max().date().isoformat() == training_end
    assert not (observed_dates > pd.Timestamp(training_end)).any()


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"min_internal_knots": -1, "max_internal_knots": 8}, "min_internal_knots"),
        ({"min_internal_knots": 4, "max_internal_knots": 3}, "max_internal_knots"),
        ({"base_penalty": np.asarray([10.0, np.nan])}, "base_penalty"),
        ({"base_penalty": np.asarray([10.0, 5.0])}, "base_penalty"),
        ({"base_penalty": np.asarray([10.0])}, "base_penalty"),
    ],
)
def test_training_only_aks_rejects_invalid_regularisation_settings(
    panel, kwargs, message
) -> None:
    dates = pd.DatetimeIndex(pd.to_datetime(panel["time"]).unique()).sort_values()
    training_end = dates[-14].date().isoformat()

    class UnusedAKS:
        def __init__(self, input_data) -> None:
            pass

        def automatic_knot_selection(self, **options):
            raise AssertionError("Invalid AKS settings must fail before selection.")

    with pytest.raises(ValueError, match=message):
        _select_training_only_knots(
            panel,
            training_end,
            _FakeTrainingBuilderModule,
            UnusedAKS,
            **kwargs,
        )


def test_cli_exposes_aks_regularisation_options() -> None:
    args = build_parser().parse_args(
        [
            "run",
            "--train-only-aks",
            "--aks-min-internal-knots",
            "2",
            "--aks-max-internal-knots",
            "8",
            "--aks-base-penalty-min",
            "10",
            "--aks-base-penalty-max",
            "200",
            "--aks-penalty-points",
            "100",
        ]
    )

    assert args.train_only_aks is True
    assert args.aks_min_internal_knots == 2
    assert args.aks_max_internal_knots == 8
    assert args.aks_base_penalty_min == 10.0
    assert args.aks_base_penalty_max == 200.0
    assert args.aks_penalty_points == 100


def test_training_only_aks_rejects_knots_in_the_reserved_holdout(panel) -> None:
    dates = pd.DatetimeIndex(pd.to_datetime(panel["time"]).unique()).sort_values()
    training_end = dates[-14].date().isoformat()

    class InvalidAKS:
        def __init__(self, input_data) -> None:
            self.input_data = input_data

        def automatic_knot_selection(self):
            return SimpleNamespace(knots=np.asarray([0, 7, 19], dtype=int))

    with pytest.raises(ValueError, match="outside the pre-holdout training period"):
        _select_training_only_knots(
            panel,
            training_end,
            _FakeTrainingBuilderModule,
            InvalidAKS,
        )


def test_cli_exposes_training_only_aks_as_an_opt_in_flag() -> None:
    default_args = build_parser().parse_args(["run"])
    aks_args = build_parser().parse_args(["run", "--train-only-aks"])

    assert default_args.train_only_aks is False
    assert aks_args.train_only_aks is True


def test_training_only_aks_is_invariant_to_holdout_kpi_changes(panel) -> None:
    dates = pd.DatetimeIndex(pd.to_datetime(panel["time"]).unique()).sort_values()
    training_end = dates[-14].date().isoformat()
    altered = panel.copy()
    holdout_mask = pd.to_datetime(altered["time"]) > pd.Timestamp(training_end)
    altered.loc[holdout_mask, "conversions"] = 1e30
    observed_training_kpis = []
    observed_training_dates = []

    class ValueAwareAKS:
        def __init__(self, input_data) -> None:
            training = input_data["kpi"].copy()
            observed_training_kpis.append(training["conversions"].to_numpy())
            observed_training_dates.append(pd.to_datetime(training["time"]))

        def automatic_knot_selection(self):
            return SimpleNamespace(knots=np.asarray([0, 7, 18], dtype=int))

    original_knots = _select_training_only_knots(
        panel, training_end, _FakeTrainingBuilderModule, ValueAwareAKS
    )
    altered_knots = _select_training_only_knots(
        altered, training_end, _FakeTrainingBuilderModule, ValueAwareAKS
    )

    assert original_knots == altered_knots == [0, 7, 18]
    np.testing.assert_array_equal(observed_training_kpis[0], observed_training_kpis[1])
    for training_dates in observed_training_dates:
        assert training_dates.max() == pd.Timestamp(training_end)
        assert not (training_dates > pd.Timestamp(training_end)).any()

@pytest.mark.parametrize(
    ("knots", "message"),
    [
        (np.asarray([], dtype=int), "empty knot selection"),
        (np.asarray([1.0, 2.0]), "one-dimensional integer knot array"),
        (np.asarray([1, 1], dtype=int), "duplicate knot locations"),
        (np.asarray([-1, 2], dtype=int), "outside the pre-holdout training period"),
        (np.asarray([19], dtype=int), "outside the pre-holdout training period"),
        (np.asarray([[1, 2]], dtype=int), "one-dimensional integer knot array"),
    ],
)
def test_training_only_aks_rejects_invalid_knot_outputs(panel, knots, message) -> None:
    dates = pd.DatetimeIndex(pd.to_datetime(panel["time"]).unique()).sort_values()
    training_end = dates[-14].date().isoformat()

    class InvalidAKS:
        def __init__(self, input_data) -> None:
            self.input_data = input_data

        def automatic_knot_selection(self):
            return SimpleNamespace(knots=knots)

    with pytest.raises(ValueError, match=message):
        _select_training_only_knots(
            panel,
            training_end,
            _FakeTrainingBuilderModule,
            InvalidAKS,
        )

