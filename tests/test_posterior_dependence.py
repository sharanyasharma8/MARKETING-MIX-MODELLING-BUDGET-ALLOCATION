from __future__ import annotations

import json
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from mmm_decision_lab.posterior_dependence import (
    DEFAULT_PARAMETER_FAMILIES,
    analyze_posterior_dependence,
)


class FakeArray:
    def __init__(self, values, dims, coords):
        self.values = np.asarray(values, dtype=float)
        self.dims = tuple(dims)
        self.coords = {
            name: SimpleNamespace(
                values=np.asarray(items.values if hasattr(items, "values") else items)
            )
            for name, items in coords.items()
        }

    def transpose(self, *dims):
        axes = [self.dims.index(name) for name in dims]
        result = FakeArray(np.transpose(self.values, axes), dims, self.coords)
        return result


class FakePosterior:
    def __init__(self, data_vars):
        self.data_vars = data_vars

    def __getitem__(self, key):
        return self.data_vars[key]


def test_posterior_dependence_finds_channel_level_tradeoffs(tmp_path):
    rng = np.random.default_rng(7)
    chain_draw = rng.normal(size=(4, 500))
    alpha = np.stack([chain_draw, rng.normal(size=(4, 500))], axis=-1)
    ec = np.stack([-chain_draw + rng.normal(0, 0.08, size=(4, 500)),
                   rng.normal(size=(4, 500))], axis=-1)
    roi = np.stack([chain_draw * 0.8 + rng.normal(0, 0.1, size=(4, 500)),
                    rng.normal(size=(4, 500))], axis=-1)
    posterior = FakePosterior({
        "alpha_m": FakeArray(alpha, ("chain", "draw", "media_channel"),
                             {"media_channel": ["Channel0", "Channel1"]}),
        "ec_m": FakeArray(ec, ("chain", "draw", "media_channel"),
                          {"media_channel": ["Channel0", "Channel1"]}),
        "roi_m": FakeArray(roi, ("chain", "draw", "media_channel"),
                           {"media_channel": ["Channel0", "Channel1"]}),
        "slope_m": FakeArray(np.ones((4, 500, 2)), ("chain", "draw", "media_channel"),
                             {"media_channel": ["Channel0", "Channel1"]}),
    })
    summary = analyze_posterior_dependence(
        SimpleNamespace(posterior=posterior),
        deterministic_prior_families={"slope_m"},
        output_dir=tmp_path,
    )
    pairs = pd.read_csv(tmp_path / "posterior_parameter_dependence.csv")
    channel0 = pairs[pairs.group.eq("media_channel:Channel0")]
    tradeoff = channel0[
        channel0.parameter_left.str.contains("alpha_m")
        & channel0.parameter_right.str.contains("ec_m")
    ].iloc[0]

    assert summary["status"] == "available"
    assert summary["deterministic_prior_families_excluded"] == ["slope_m"]
    assert tradeoff.pearson_correlation < -0.95
    assert summary["strong_posterior_dependence_pairs"] >= 1
    assert json.loads((tmp_path / "posterior_dependence_summary.json").read_text())[
        "pairwise_comparisons_assessed"
    ] > 0


def test_constant_stochastic_draws_are_not_relabelled_as_deterministic():
    posterior = FakePosterior({
        "alpha_m": FakeArray(np.ones((4, 100, 1)), ("chain", "draw", "media_channel"),
                             {"media_channel": ["Channel0"]}),
    })
    result = analyze_posterior_dependence(SimpleNamespace(posterior=posterior))
    assert result["constant_posterior_parameters_unresolved"] == ["alpha_m[Channel0]"]
    assert result["deterministic_prior_families_excluded"] == []


def test_dependence_rejects_invalid_threshold():
    posterior = FakePosterior({
        "alpha_m": FakeArray(np.ones((2, 10)), ("chain", "draw"), {}),
    })
    with pytest.raises(ValueError, match="strong_correlation_threshold"):
        analyze_posterior_dependence(
            SimpleNamespace(posterior=posterior), strong_correlation_threshold=0
        )


def test_default_screen_includes_temporal_and_geography_effect_families():
    assert "mu_t" in DEFAULT_PARAMETER_FAMILIES
    assert "knot_values" in DEFAULT_PARAMETER_FAMILIES
    assert "gamma_gc" in DEFAULT_PARAMETER_FAMILIES
    assert "beta_gn" in DEFAULT_PARAMETER_FAMILIES


def test_geographic_effects_are_compared_within_geography():
    rng = np.random.default_rng(19)
    shared = rng.normal(size=(3, 100))
    beta = np.stack(
        [
            np.stack([shared[0], shared[1]], axis=-1),
            np.stack([shared[0] * 0.9 + rng.normal(0, .1, 100),
                      shared[1] * 0.9 + rng.normal(0, .1, 100)], axis=-1),
        ],
        axis=-1,
    )
    tau = np.stack([shared[0], shared[1]], axis=-1)
    posterior = FakePosterior({
        "beta_gn": FakeArray(
            beta, ("chain", "draw", "geo"),
            {"geo": ["Geo0", "Geo1"]},
        ),
        "tau_g": FakeArray(
            tau, ("chain", "draw", "geo"),
            {"geo": ["Geo0", "Geo1"]},
        ),
    })
    result = analyze_posterior_dependence(
        SimpleNamespace(posterior=posterior),
        parameter_families=("beta_gn", "tau_g"),
    )
    pairs = result["pairwise_comparisons"]
    assert pairs == 2
