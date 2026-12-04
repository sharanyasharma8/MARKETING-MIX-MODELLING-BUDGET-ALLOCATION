from __future__ import annotations

import sys
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from mmm_decision_lab.meridian_model import (
    _is_meridian_sampling_error,
    _resolve_time_windows,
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


def test_posterior_diagnostics_write_numeric_rhat_and_divergence_outputs(
    tmp_path, monkeypatch
) -> None:
    posterior_summary = pd.DataFrame(
        {
            "mean": [0.7, 1.2],
            "sd": [0.1, 0.2],
            "hdi_5%": [0.5, 0.8],
            "hdi_95%": [0.9, 1.6],
            "mcse_mean": [0.01, 0.02],
            "ess_bulk": [300.0, 250.0],
            "ess_tail": [280.0, 240.0],
            "r_hat": [1.005, 1.02],
        },
        index=pd.Index(["alpha", "beta"], name="parameter"),
    )
    monkeypatch.setitem(
        sys.modules,
        "arviz",
        SimpleNamespace(
            summary=lambda posterior, **kwargs: posterior_summary,
        ),
    )
    inference_data = SimpleNamespace(
        posterior=SimpleNamespace(sizes={"chain": 2, "draw": 200}),
        sample_stats={
            "diverging": SimpleNamespace(
                values=np.asarray([[False, False], [True, False]])
            )
        },
    )

    result = _write_posterior_diagnostics(inference_data, tmp_path)

    assert result["chains"] == 2
    assert result["kept_draws_per_chain"] == 200
    assert result["max_r_hat"] == pytest.approx(1.02)
    assert result["parameters_r_hat_over_1_01"] == 1
    assert result["parameters_r_hat_over_1_05"] == 0
    assert result["divergence_count"] == 1
    assert result["divergence_rate"] == pytest.approx(0.25)
    assert (tmp_path / "posterior_summary.csv").is_file()
    assert (tmp_path / "rhat_by_parameter.csv").is_file()
    assert (tmp_path / "posterior_diagnostics.json").is_file()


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

    import json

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
