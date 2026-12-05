from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from mmm_decision_lab.experiment_analysis import (
    analyze_randomized_experiment,
    register_experiment_evidence,
    validate_experiment_data,
)
from mmm_decision_lab.experiment_calibration import (
    compare_experiment_with_mmm_posterior,
)
from mmm_decision_lab.experiment_design import (
    plan_geo_experiment,
    simulate_geo_power,
)


def _planning_panel(n_geos: int = 24, n_weeks: int = 52) -> pd.DataFrame:
    rng = np.random.default_rng(341)
    dates = pd.date_range("2022-01-03", periods=n_weeks, freq="7D")
    rows = []
    for geo_index in range(n_geos):
        geo = f"Geo{geo_index:02d}"
        population = 80_000 + geo_index * 4_000
        geo_level = 95 + 0.7 * geo_index
        for week_index, date in enumerate(dates):
            rate = (
                geo_level
                + 0.15 * week_index
                + 1.5 * np.sin(week_index / 4.0)
                + rng.normal(0, 1.6)
            )
            rows.append(
                {
                    "geo": geo,
                    "time": date,
                    "conversions": max(rate, 1.0) * population / 1000.0,
                    "population": population,
                }
            )
    return pd.DataFrame(rows)


def _experiment_fixture(n_geos: int = 20, n_weeks: int = 16):
    rng = np.random.default_rng(2026)
    dates = pd.date_range("2024-01-01", periods=n_weeks, freq="7D")
    geographies = [f"Geo{index:02d}" for index in range(n_geos)]
    pairs = {
        f"PAIR-{index // 2 + 1:02d}": geographies[index : index + 2]
        for index in range(0, n_geos, 2)
    }
    assignments = {}
    for members in pairs.values():
        treated = members[int(rng.integers(0, 2))]
        for geo in members:
            assignments[geo] = "treatment" if geo == treated else "control"

    rows = []
    for geo_index, geo in enumerate(geographies):
        population = 100_000 + geo_index * 2_500
        base = 110 + geo_index * 0.6
        for week_index, date in enumerate(dates):
            post = week_index >= n_weeks // 2
            assignment = assignments[geo]
            effect = 5.0 if post and assignment == "treatment" else 0.0
            rate = base + 0.2 * week_index + effect + rng.normal(0, 0.25)
            exposure = 1.0 if post and assignment == "treatment" else 0.0
            rows.append(
                {
                    "experiment_id": "TEST-ONLY-SYNTHETIC",
                    "geo": geo,
                    "assignment": assignment,
                    "randomization_block": next(
                        key for key, value in pairs.items() if geo in value
                    ),
                    "time": date,
                    "period": "post" if post else "pre",
                    "kpi_value": rate * population / 1000.0,
                    "treatment_exposure": exposure,
                    "media_spend": 500.0 + 100.0 * exposure,
                    "channel": "Channel0",
                    "population": population,
                    "pre_treatment_covariates": json.dumps(
                        {"baseline_index": float(geo_index)}
                    ),
                }
            )
    observations = pd.DataFrame(rows)
    manifest = {
        "schema_version": "geo-incrementality-experiment.v1",
        "experiment_id": "TEST-ONLY-SYNTHETIC",
        "version": 1,
        "synthetic": True,
        "design_only": False,
        "randomization_unit": "geo",
        "randomization_method": "matched_pair",
        "randomization_seed": 2026,
        "pre_period_start": dates[0].date().isoformat(),
        "pre_period_end": dates[n_weeks // 2 - 1].date().isoformat(),
        "treatment_start": dates[n_weeks // 2].date().isoformat(),
        "treatment_end": dates[-1].date().isoformat(),
        "post_period_start": dates[n_weeks // 2].date().isoformat(),
        "post_period_end": dates[-1].date().isoformat(),
        "kpi_definition": "Weekly conversions",
        "kpi_unit": "Conversions per 1,000 residents",
        "exposure_definition": "Incremental treatment exposure units for Channel0",
        "spend_definition": "Weekly total Channel0 media spend",
        "channel_group": "Channel0",
        "estimand": "itt_geo_mean_post_kpi_per_1000",
        "primary_estimator": "ancova",
        "geographies": geographies,
        "baseline_covariates": ["baseline_index"],
        "planned_exclusions": [],
        "source": {"kind": "synthetic_test_fixture"},
        "pre_analysis_plan_reference": "synthetic test fixture only",
    }
    return manifest, observations


def test_no_experiment_evidence_is_not_assessed() -> None:
    result = validate_experiment_data(None, None)

    assert result["status"] == "NOT_ASSESSED"
    assert result["valid"] is False
    assert "No genuine randomized experiment" in result["warnings"][0]


@pytest.mark.parametrize("method", ["simple_random", "matched_pair", "blocked"])
def test_design_assignment_is_reproducible_and_design_only(method: str) -> None:
    panel = _planning_panel(24, 52)
    first = plan_geo_experiment(
        panel,
        method=method,
        seed=77,
        min_geos_per_arm=8,
        baseline_weeks=8,
        treatment_weeks=8,
    )
    second = plan_geo_experiment(
        panel,
        method=method,
        seed=77,
        min_geos_per_arm=8,
        baseline_weeks=8,
        treatment_weeks=8,
    )

    assert first["status"] == "DESIGN_ONLY"
    assert first["manifest"]["synthetic"] is True
    assert first["manifest"]["experiment_id"] is None
    assert first["manifest"]["evidence_eligible"] is False
    pd.testing.assert_frame_equal(first["assignment"], second["assignment"])
    assert first["manifest"]["training_end"] < "2022-12-31"
    assert first["manifest"]["n_treatment"] >= 8
    assert first["manifest"]["n_control"] >= 8


def test_design_planner_rejects_training_window_gaps(panel) -> None:
    panel = panel.copy()
    target = panel.loc[panel["time"].sort_values().unique()[5], "time"]
    panel = panel.loc[panel["time"] != target]

    with pytest.raises(ValueError, match="balanced geography-week panel|consecutive weekly"):
        plan_geo_experiment(panel, method="simple_random")


def test_power_simulation_is_reproducible_and_reports_mc_uncertainty() -> None:
    panel = _planning_panel(24, 52)
    design = plan_geo_experiment(panel, method="blocked", seed=91)
    first = simulate_geo_power(
        panel,
        design["manifest"],
        effect_grid=[0.0, 2.0, 4.0, 8.0],
        simulations=50,
        seed=9,
        allocation_ratios=(0.5, 0.7),
    )
    second = simulate_geo_power(
        panel,
        design["manifest"],
        effect_grid=[0.0, 2.0, 4.0, 8.0],
        simulations=50,
        seed=9,
        allocation_ratios=(0.5, 0.7),
    )

    assert first["status"] == "DESIGN_ONLY"
    assert first["synthetic"] is True
    assert first["evidence_eligible"] is False
    assert first["simulations_per_effect_and_allocation"] == 50
    assert first["power_curve"] == second["power_curve"]
    assert {row["allocation_ratio"] for row in first["power_curve"]} == {0.5, 0.7}
    assert all(0.0 <= row["power"] <= 1.0 for row in first["power_curve"])
    assert all(row["monte_carlo_se"] >= 0 for row in first["power_curve"])
    assert first["temporal_resampling"]["geography_unit_preserved"] is True
    assert first["approximate_required_geographies"] is not None


def test_power_requires_design_only_manifest() -> None:
    with pytest.raises(ValueError, match="DESIGN_ONLY"):
        simulate_geo_power(
            _planning_panel(),
            {"status": "EXPERIMENT_ANALYSIS_COMPLETE", "synthetic": False},
            simulations=50,
        )


def test_synthetic_fixture_is_valid_for_tests_but_not_production_analysis() -> None:
    manifest, observations = _experiment_fixture()
    validation = validate_experiment_data(manifest, observations)

    assert validation["status"] == "DATA_VALID"
    assert validation["valid"] is True
    assert validation["synthetic"] is True

    default_result = analyze_randomized_experiment(manifest, observations)
    assert default_result["status"] == "DESIGN_ONLY"
    assert default_result["analysis_complete"] is False


def test_geo_level_estimators_and_randomization_inference_use_clusters() -> None:
    manifest, observations = _experiment_fixture()
    result = analyze_randomized_experiment(
        manifest,
        observations,
        allow_synthetic=True,
        n_permutations=199,
        seed=13,
    )

    assert result["status"] == "DESIGN_ONLY"
    assert result["analysis_complete"] is True
    assert result["synthetic"] is True
    assert result["evidence_eligible"] is False
    assert result["randomization_unit"] == "geo"
    assert result["geography_count"] == 20
    assert result["geo_week_rows"] == 320
    assert result["primary_estimator"] == "ancova"
    assert result["primary_effect"]["estimate"] > 0
    assert result["estimators"]["itt"]["inference_unit"] == "geography"
    assert result["estimators"]["difference_in_differences"]["standard_error_method"].startswith("HC2")
    assert result["estimators"]["ancova"]["ci_low"] < result["estimators"]["ancova"]["ci_high"]
    assert result["randomization_inference"]["assignment_mechanism_preserved"] is True
    assert result["randomization_inference"]["p_value"] > 0
    assert len(result["balance"]) == 3
    assert result["pretrend"]["status"] == "ASSESSED"
    assert result["validity_diagnostics"]["concurrent_interventions"]["status"] == "NOT_ASSESSED"
    assert result["validity_diagnostics"]["cross_geo_spillovers"]["status"] == "NOT_ASSESSED"


def test_assignment_leakage_and_cross_arm_geo_assignment_are_invalid() -> None:
    manifest, observations = _experiment_fixture()
    leaked = observations.copy()
    pre_index = leaked.index[leaked["period"] == "pre"][0]
    leaked.loc[pre_index, "treatment_exposure"] = 1.0
    result = validate_experiment_data(manifest, leaked)
    assert result["status"] == "DATA_INVALID"
    assert "leakage" in result["issues"][0]

    mixed = observations.copy()
    geo = mixed["geo"].iloc[0]
    mixed.loc[mixed["geo"] == geo, "assignment"] = "control"
    mixed.loc[(mixed["geo"] == geo) & (mixed["period"] == "post"), "assignment"] = "treatment"
    result = validate_experiment_data(manifest, mixed)
    assert result["status"] == "DATA_INVALID"
    assert "both treatment and control" in result["issues"][0]


def test_duplicate_geo_week_and_unbalanced_windows_are_invalid() -> None:
    manifest, observations = _experiment_fixture()
    duplicate = pd.concat([observations, observations.iloc[[0]]], ignore_index=True)
    result = validate_experiment_data(manifest, duplicate)
    assert result["status"] == "DATA_INVALID"
    assert "Duplicate geography-week" in result["issues"][0]

    unbalanced = observations.drop(observations.index[0])
    result = validate_experiment_data(manifest, unbalanced)
    assert result["status"] == "DATA_INVALID"
    assert "balanced observation windows" in result["issues"][0]


def test_registry_rejects_synthetic_evidence(tmp_path) -> None:
    manifest, observations = _experiment_fixture()
    result = analyze_randomized_experiment(
        manifest, observations, allow_synthetic=True, n_permutations=99
    )

    with pytest.raises(ValueError, match="Synthetic or design-only"):
        register_experiment_evidence(
            result, manifest, tmp_path / "experiment_registry.json"
        )
    assert not (tmp_path / "experiment_registry.json").exists()


def test_calibration_is_not_assessed_without_real_experiment_and_posterior() -> None:
    result = compare_experiment_with_mmm_posterior(None, None, None, None)

    assert result["status"] == "NOT_ASSESSED"
    assert result["calibration_claimed"] is False


def test_synthetic_or_historical_roi_evidence_is_not_comparable() -> None:
    manifest, observations = _experiment_fixture()
    analysis = analyze_randomized_experiment(
        manifest, observations, allow_synthetic=True, n_permutations=99
    )
    result = compare_experiment_with_mmm_posterior(
        analysis,
        manifest,
        np.linspace(1.0, 2.0, 200),
        {"posterior_kind": "historical_channel_roi"},
    )

    assert result["status"] == "NOT_COMPARABLE"
    assert result["calibration_claimed"] is False


def test_calibration_refuses_estimand_mismatch_even_with_draws() -> None:
    manifest, observations = _experiment_fixture()
    analysis = analyze_randomized_experiment(
        manifest, observations, allow_synthetic=True, n_permutations=99
    )
    manifest["synthetic"] = False
    manifest["source"] = {
        "kind": "observed_experiment",
        "name": "test",
        "uri": "test://fixture",
        "sha256": "0" * 64,
    }
    analysis["status"] = "EXPERIMENT_ANALYSIS_COMPLETE"
    analysis["synthetic"] = False
    metadata = {
        "posterior_kind": "experimental_estimand_posterior",
        **{
            key: manifest.get(key)
            for key in (
                "kpi_definition",
                "kpi_unit",
                "channel_group",
                "treatment_start",
                "treatment_end",
                "post_period_start",
                "post_period_end",
                "exposure_definition",
                "spend_definition",
                "estimand",
            )
        },
        "population_definition": "per-capita",
        "counterfactual_definition": "zero incremental treatment exposure",
        "geographies": manifest["geographies"],
    }
    result = compare_experiment_with_mmm_posterior(
        analysis,
        manifest,
        np.linspace(1.0, 2.0, 200),
        metadata,
    )
    assert result["status"] == "NOT_COMPARABLE"
    assert any("population_definition" in item for item in result["reasons"])
