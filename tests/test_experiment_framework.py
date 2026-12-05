from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mmm_decision_lab.experiment_analysis import (
    analyze_randomized_experiment,
    register_experiment_evidence,
    validate_experiment_data,
)
from mmm_decision_lab.experiment_budget import (
    _channel_comparisons,
    summarize_experiment_budget_evidence,
)
from mmm_decision_lab.experiment_calibration import (
    ALIGNMENT_FIELDS,
    compare_experiment_with_mmm_posterior,
)
from mmm_decision_lab.experiment_design import (
    _analytical_power,
    plan_geo_experiment,
    simulate_geo_power,
    write_power_outputs,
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
        "population_definition": "Resident population in the assigned geography",
        "counterfactual_definition": "No incremental treatment media exposure",
        "treatment_definition": "Apply incremental Channel0 media exposure in assigned treatment geographies",
        "primary_estimator": "ancova",
        "geographies": geographies,
        "eligibility_criteria": ["Eligible geography was included before randomization."],
        "baseline_covariates": ["baseline_index"],
        "planned_exclusions": [],
        "source": {"kind": "synthetic_test_fixture"},
        "pre_analysis_plan_reference": "synthetic test fixture only",
    }
    return manifest, observations


def test_versioned_json_schemas_cover_manifest_and_observation_contract() -> None:
    root = Path(__file__).resolve().parents[1]
    manifest_schema = json.loads(
        (root / "schemas/geo-incrementality-experiment.v1.schema.json").read_text()
    )
    observation_schema = json.loads(
        (root / "schemas/geo-incrementality-observation.v1.schema.json").read_text()
    )
    assert manifest_schema["properties"]["schema_version"]["const"] == "geo-incrementality-experiment.v1"
    assert "synthetic" in manifest_schema["required"]
    assert "source" in manifest_schema["required"]
    assert "treatment_exposure" in observation_schema["required"]
    assert "assignment" in observation_schema["required"]


def test_incomplete_experiment_inputs_are_not_assessed_and_designs_stay_design_only() -> None:
    manifest, observations = _experiment_fixture()

    assert validate_experiment_data(manifest, None)["status"] == "NOT_ASSESSED"
    assert validate_experiment_data(None, observations)["status"] == "NOT_ASSESSED"

    planning_panel = _planning_panel(24, 52)
    design = plan_geo_experiment(planning_panel, method="blocked", seed=14)
    design_validation = validate_experiment_data(design["manifest"], None)
    assert design_validation["status"] == "DESIGN_ONLY"
    assert design_validation["synthetic"] is True
    assert design_validation["valid"] is False


def test_budget_channel_comparisons_require_exact_estimand_alignment() -> None:
    base = {
        "channel_group": "Channel0",
        "experiment_id": "FIXTURE-A",
        "estimand": "itt_geo_mean_post_kpi_per_1000",
        "kpi_definition": "Conversions",
        "kpi_unit": "Conversions per 1,000 residents",
        "population_definition": "Residents",
        "geographies": ["Geo01", "Geo02", "Geo03", "Geo04"],
        "pre_period_start": "2024-01-01",
        "pre_period_end": "2024-02-01",
        "baseline_covariates": ["baseline_index"],
        "treatment_start": "2024-02-08",
        "treatment_end": "2024-03-01",
        "post_period_start": "2024-02-08",
        "post_period_end": "2024-03-01",
        "counterfactual_definition": "No incremental media treatment",
        "exposure_definition": "Incremental media exposure",
        "spend_definition": "Total channel spend",
        "incremental_kpi_per_1000": 5.0,
        "confidence_interval_low": 2.0,
        "confidence_interval_high": 8.0,
    }
    second = {
        **base,
        "channel_group": "Channel1",
        "experiment_id": "FIXTURE-B",
        "incremental_kpi_per_1000": 3.0,
        "confidence_interval_low": 1.0,
        "confidence_interval_high": 5.0,
    }
    mismatched = {
        **second,
        "channel_group": "Channel2",
        "experiment_id": "FIXTURE-C",
        "geographies": ["Geo01", "Geo02", "Geo03", "Geo05"],
    }

    comparisons = _channel_comparisons([base, second, mismatched])

    assert len(comparisons) == 1
    assert comparisons[0]["comparison_type"] == "DESCRIPTIVE_ONLY"
    assert comparisons[0]["difference_a_minus_b_per_1000"] == 2.0
    assert comparisons[0]["intervals_overlap_descriptively"] is True
    assert comparisons[0]["significance_test_performed"] is False



def test_two_sample_power_approximation_uses_n_minus_two_degrees_of_freedom() -> None:
    from scipy.stats import nct, t

    effect = 4.0
    standard_deviation = 12.0
    geography_count = 20
    treatment_count = 10
    control_count = 10
    standard_error = standard_deviation * np.sqrt(
        1.0 / treatment_count + 1.0 / control_count
    )
    degrees_freedom = geography_count - 2
    critical = t.ppf(0.975, degrees_freedom)
    noncentrality = effect / standard_error
    expected = nct.sf(critical, degrees_freedom, noncentrality) + nct.cdf(
        -critical, degrees_freedom, noncentrality
    )

    assert _analytical_power(effect, standard_deviation, geography_count, 0.5, 0.05) == pytest.approx(expected)


def test_ancova_baseline_population_uses_pre_period_values_only() -> None:
    manifest, observations = _experiment_fixture()
    observations = observations.copy()
    for geo in manifest["geographies"]:
        assigned_treatment = (
            observations.loc[observations["geo"] == geo, "assignment"].iloc[0]
            == "treatment"
        )
        post_mask = (observations["geo"] == geo) & (observations["period"] == "post")
        multiplier = 1.25 if assigned_treatment else 1.0
        original_population = observations.loc[post_mask, "population"].copy()
        observations.loc[post_mask, "population"] = original_population * multiplier
        observations.loc[post_mask, "kpi_value"] *= multiplier

    result = analyze_randomized_experiment(
        manifest, observations, allow_synthetic=True, n_permutations=99, seed=17
    )
    geo_effects = result["_geo_effects"].set_index("geo")
    expected_treatment_population = 0.0
    for index, geo in enumerate(manifest["geographies"]):
        original_population = 100_000 + index * 2_500
        assert geo_effects.loc[geo, "baseline_population"] == pytest.approx(original_population)
        multiplier = 1.25 if geo_effects.loc[geo, "assignment"] == "treatment" else 1.0
        assert geo_effects.loc[geo, "post_population"] == pytest.approx(
            original_population * multiplier
        )
        if geo_effects.loc[geo, "assignment"] == "treatment":
            expected_treatment_population += original_population * multiplier

    primary_effect = result["primary_effect"]
    assert primary_effect["treatment_population"] == pytest.approx(expected_treatment_population)
    assert primary_effect["incremental_kpi_total_homogeneous_effect_approximation"] is not None
    assert "unweighted mean geo-level effect" in primary_effect["incremental_kpi_total_assumption"]
    assert any(
        "Aggregate incremental KPI is reported only as a homogeneous-effect scenario"
        in warning
        for warning in result["warnings"]
    )


def _make_genuine_experiment_inputs(tmp_path):
    manifest, observations = _experiment_fixture()
    manifest["synthetic"] = False
    observation_path = tmp_path / "observed_geo_week.csv"
    observations.to_csv(observation_path, index=False, date_format="%Y-%m-%d")
    manifest["source"] = {
        "kind": "observed_experiment",
        "name": "Test observation CSV",
        "uri": str(observation_path),
        "sha256": hashlib.sha256(observation_path.read_bytes()).hexdigest(),
    }
    return manifest, observation_path


def test_registration_recomputes_source_before_accepting_review(tmp_path) -> None:
    manifest, observation_path = _make_genuine_experiment_inputs(tmp_path)
    analysis = analyze_randomized_experiment(
        manifest, observation_path, n_permutations=99, seed=23
    )
    assert analysis["status"] == "EXPERIMENT_ANALYSIS_COMPLETE"
    registry = tmp_path / "registry.json"

    register_experiment_evidence(
        analysis,
        manifest,
        registry,
        observations_source=observation_path,
        reviewed_by="Independent reviewer",
        review_reference="https://example.test/review/42",
        reviewed_at="2026-12-05",
    )

    payload = json.loads(registry.read_text())
    assert analysis["review_status"] == "INDEPENDENTLY_REVIEWED"
    assert payload[0]["status"] == "INDEPENDENTLY_REVIEWED"
    assert payload[0]["source"]["sha256"] == manifest["source"]["sha256"]


def test_registration_rejects_forged_analysis_even_with_valid_source_hash(tmp_path) -> None:
    manifest, observation_path = _make_genuine_experiment_inputs(tmp_path)
    analysis = analyze_randomized_experiment(
        manifest, observation_path, n_permutations=99, seed=29
    )
    analysis["primary_effect"]["estimate"] += 10.0

    with pytest.raises(ValueError, match="fresh recomputation"):
        register_experiment_evidence(
            analysis,
            manifest,
            tmp_path / "registry.json",
            observations_source=observation_path,
            reviewed_by="Independent reviewer",
            review_reference="review/43",
            reviewed_at="2026-12-05",
        )
    assert not (tmp_path / "registry.json").exists()


def test_design_exclusion_on_treatment_start_is_rejected() -> None:
    panel = _planning_panel(24, 52)
    dates = pd.DatetimeIndex(sorted(pd.to_datetime(panel["time"]).unique()))
    treatment_start = dates[:-13][-8].date().isoformat()
    exclusions = [
        {
            "geo": "Geo00",
            "reason": "Pre-specified market eligibility failure",
            "decision_date": treatment_start,
            "pre_randomization": True,
        }
    ]

    with pytest.raises(ValueError, match="before treatment starts"):
        plan_geo_experiment(
            panel,
            method="blocked",
            seed=91,
            planned_exclusions=exclusions,
        )


def test_power_rejects_edited_assignment_and_block_manifest() -> None:
    panel = _planning_panel(24, 52)
    design = plan_geo_experiment(panel, method="blocked", seed=91)
    manifest = json.loads(json.dumps(design["manifest"]))
    manifest["randomization_blocks"]["BLOCK-01"].pop()

    with pytest.raises(ValueError, match="partition the eligible geography set"):
        simulate_geo_power(
            panel,
            manifest,
            effect_grid=[0.0, 2.0],
            simulations=50,
            randomization_permutations=99,
            seed=9,
        )



def test_power_rejects_balanced_assignment_edit_against_declared_seed() -> None:
    panel = _planning_panel(24, 52)
    design = plan_geo_experiment(panel, method="blocked", seed=97)
    manifest = json.loads(json.dumps(design["manifest"]))
    members = manifest["randomization_blocks"]["BLOCK-01"]
    records = {item["geo"]: item for item in manifest["assignment"]}
    treatment_geo = next(
        geo for geo in members if records[geo]["assignment"] == "treatment"
    )
    control_geo = next(
        geo for geo in members if records[geo]["assignment"] == "control"
    )
    records[treatment_geo]["assignment"] = "control"
    records[control_geo]["assignment"] = "treatment"

    with pytest.raises(ValueError, match="declared randomization seed"):
        simulate_geo_power(
            panel,
            manifest,
            effect_grid=[0.0, 2.0],
            simulations=50,
            randomization_permutations=99,
            seed=11,
        )


def test_calibration_uses_verified_posterior_file_and_95_percent_intervals(tmp_path) -> None:
    manifest, observations_path = _make_genuine_experiment_inputs(tmp_path)
    analysis = analyze_randomized_experiment(
        manifest, observations_path, n_permutations=99, seed=41
    )
    register_experiment_evidence(
        analysis,
        manifest,
        tmp_path / "registry.json",
        observations_source=observations_path,
        reviewed_by="Independent reviewer",
        review_reference="review/44",
        reviewed_at="2026-12-05",
    )
    posterior_path = tmp_path / "experimental_estimand_posterior.csv"
    estimate = float(analysis["primary_effect"]["estimate"])
    pd.DataFrame(
        {"posterior_effect": estimate + np.linspace(-0.2, 0.2, 300)}
    ).to_csv(posterior_path, index=False)
    posterior_hash = hashlib.sha256(posterior_path.read_bytes()).hexdigest()
    metadata = {field: manifest[field] for field in ALIGNMENT_FIELDS}
    metadata.update(
        {
            "posterior_kind": "experimental_estimand_posterior",
            "posterior_draws_sha256": posterior_hash,
            "posterior_model_run_reference": "meridian-run-2026-12-05",
            "posterior_model_artifact_sha256": "a" * 64,
        }
    )
    registry = json.loads((tmp_path / "registry.json").read_text(encoding="utf-8"))

    comparison = compare_experiment_with_mmm_posterior(
        analysis, manifest, posterior_path, metadata, registry
    )

    assert comparison["status"] in {"CALIBRATION_COMPLETE", "CALIBRATION_FAILED"}, comparison
    assert comparison["comparison_interval_level"].startswith("95% experimental")
    assert len(comparison["mmm_95_percent_credible_interval"]) == 2
    assert comparison["posterior_draws_sha256"] == posterior_hash
    assert comparison["analysis_file_hash"] == registry[0]["analysis_file_hash"]


def test_calibration_rejects_posterior_file_with_wrong_checksum(tmp_path) -> None:
    manifest, observations_path = _make_genuine_experiment_inputs(tmp_path)
    analysis = analyze_randomized_experiment(
        manifest, observations_path, n_permutations=99, seed=43
    )
    register_experiment_evidence(
        analysis,
        manifest,
        tmp_path / "registry.json",
        observations_source=observations_path,
        reviewed_by="Independent reviewer",
        review_reference="review/45",
        reviewed_at="2026-12-05",
    )
    posterior_path = tmp_path / "experimental_estimand_posterior.csv"
    pd.DataFrame({"posterior_effect": np.linspace(4.0, 6.0, 200)}).to_csv(
        posterior_path, index=False
    )
    metadata = {field: manifest[field] for field in ALIGNMENT_FIELDS}
    metadata.update(
        {
            "posterior_kind": "experimental_estimand_posterior",
            "posterior_draws_sha256": "0" * 64,
            "posterior_model_run_reference": "meridian-run-2026-12-05",
            "posterior_model_artifact_sha256": "b" * 64,
        }
    )
    registry = json.loads((tmp_path / "registry.json").read_text(encoding="utf-8"))

    result = compare_experiment_with_mmm_posterior(
        analysis, manifest, posterior_path, metadata, registry
    )

    assert result["status"] == "DATA_INVALID", result
    assert "SHA-256" in result["reasons"][0]



def test_budget_view_ignores_calibration_not_bound_to_registered_analysis(tmp_path) -> None:
    manifest, observations_path = _make_genuine_experiment_inputs(tmp_path)
    analysis = analyze_randomized_experiment(
        manifest, observations_path, n_permutations=99, seed=47
    )
    registry_path = tmp_path / "registry.json"
    register_experiment_evidence(
        analysis,
        manifest,
        registry_path,
        observations_source=observations_path,
        reviewed_by="Independent reviewer",
        review_reference="review/46",
        reviewed_at="2026-12-05",
    )
    analysis_path = tmp_path / "analysis.json"
    analysis_payload = {
        key: value for key, value in analysis.items() if not key.startswith("_")
    }
    analysis_path.write_text(json.dumps(analysis_payload), encoding="utf-8")
    stale_comparison_path = tmp_path / "stale_comparison.json"
    stale_comparison_path.write_text(
        json.dumps(
            {
                "experiment_id": manifest["experiment_id"],
                "estimand": manifest["estimand"],
                "manifest_sha256": json.loads(registry_path.read_text())[0]["manifest_sha256"],
                "analysis_file_hash": "f" * 64,
                "status": "CALIBRATION_COMPLETE",
                "difference_mmm_median_minus_experiment": 12.0,
            }
        ),
        encoding="utf-8",
    )

    result = summarize_experiment_budget_evidence(
        registry_path,
        [analysis_path],
        calibration_sources=[stale_comparison_path],
    )

    assert result["experiment_count"] == 1
    row = result["evidence_rows"][0]
    assert row["calibration_status"] == "NOT_ASSESSED"
    assert row["calibration_provenance_status"] == "STALE_OR_UNVERIFIED_COMPARISON"
    assert row["mmm_experiment_difference"] is None


def test_budget_view_rejects_duplicate_analysis_ids(tmp_path) -> None:
    manifest, observations_path = _make_genuine_experiment_inputs(tmp_path)
    analysis = analyze_randomized_experiment(
        manifest, observations_path, n_permutations=99, seed=53
    )
    registry_path = tmp_path / "registry.json"
    register_experiment_evidence(
        analysis,
        manifest,
        registry_path,
        observations_source=observations_path,
        reviewed_by="Independent reviewer",
        review_reference="review/47",
        reviewed_at="2026-12-05",
    )
    analysis_path = tmp_path / "analysis.json"
    analysis_payload = {
        key: value for key, value in analysis.items() if not key.startswith("_")
    }
    analysis_path.write_text(json.dumps(analysis_payload), encoding="utf-8")

    with pytest.raises(ValueError, match="Duplicate experiment IDs"):
        summarize_experiment_budget_evidence(
            registry_path, [analysis_path, analysis_path]
        )


def test_calibration_rejects_duplicate_registry_ids(tmp_path) -> None:
    manifest, observations_path = _make_genuine_experiment_inputs(tmp_path)
    analysis = analyze_randomized_experiment(
        manifest, observations_path, n_permutations=99, seed=59
    )
    register_experiment_evidence(
        analysis,
        manifest,
        tmp_path / "registry.json",
        observations_source=observations_path,
        reviewed_by="Independent reviewer",
        review_reference="review/48",
        reviewed_at="2026-12-05",
    )
    registry = json.loads((tmp_path / "registry.json").read_text(encoding="utf-8"))
    registry.append(dict(registry[0]))
    posterior_path = tmp_path / "posterior.csv"
    pd.DataFrame({"posterior_effect": np.linspace(0.0, 1.0, 200)}).to_csv(
        posterior_path, index=False
    )
    metadata = {field: manifest[field] for field in ALIGNMENT_FIELDS}
    metadata["posterior_kind"] = "experimental_estimand_posterior"

    result = compare_experiment_with_mmm_posterior(
        analysis,
        manifest,
        posterior_path,
        metadata,
        registry,
    )

    assert result["status"] == "DATA_INVALID", result
    assert "duplicate experiment IDs" in result["reasons"][0]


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
    target = panel["time"].drop_duplicates().sort_values().iloc[5]
    panel = panel.loc[panel["time"] != target]

    with pytest.raises(ValueError, match="balanced geography-week panel|consecutive weekly"):
        plan_geo_experiment(panel, method="simple_random")


def test_power_simulation_is_reproducible_and_reports_mc_uncertainty(tmp_path) -> None:
    panel = _planning_panel(24, 52)
    design = plan_geo_experiment(panel, method="blocked", seed=91)
    first = simulate_geo_power(
        panel,
        design["manifest"],
        effect_grid=[0.0, 2.0, 4.0, 8.0],
        simulations=50,
        randomization_permutations=99,
        seed=9,
        allocation_ratios=(0.5, 0.7),
    )
    second = simulate_geo_power(
        panel,
        design["manifest"],
        effect_grid=[0.0, 2.0, 4.0, 8.0],
        simulations=50,
        randomization_permutations=99,
        seed=9,
        allocation_ratios=(0.5, 0.7),
    )

    assert first["status"] == "DESIGN_ONLY"
    assert first["synthetic"] is True
    assert first["evidence_eligible"] is False
    assert first["simulations_per_effect_and_allocation"] == 50
    assert first["randomization_permutations_per_simulation"] == 99
    assert "randomization inference" in first["method"]
    assert first["power_curve"] == second["power_curve"]
    assert {row["allocation_ratio"] for row in first["power_curve"]} == {0.5, 0.7}
    assert all(0.0 <= row["power"] <= 1.0 for row in first["power_curve"])
    assert all(row["monte_carlo_se"] >= 0 for row in first["power_curve"])
    assert first["temporal_resampling"]["geography_unit_preserved"] is True
    assert first["temporal_resampling"]["baseline_post_temporal_link_preserved"] is True
    assert first["temporal_resampling"]["block_length_weeks"] == (
        first["baseline_weeks"] + first["treatment_weeks"]
    )
    assert first["approximate_required_geographies"] is not None
    assert first["mde_by_allocation_ratio"]["0.5"]["0.8"] is not None
    assert first["mde_method"].startswith("first crossing")
    assert first["type_i_error_by_allocation_ratio"]["0.5"]["nominal_alpha"] == 0.05
    assert first["approximate_required_geographies_by_allocation_ratio"]["0.5"]["0.8"] is not None
    assert first["approximate_required_geographies_for_largest_effect_scenario"]["0.5"]["0.8"] is not None
    assert first["baseline_mean_kpi_per_1000"] > 0

    output = tmp_path / "power-output"
    write_power_outputs(first, output)
    assert (output / "power_analysis.json").is_file()
    assert (output / "power_curve.csv").is_file()
    assert "<svg" in (output / "power_curve.svg").read_text()
    power_report = (output / "power_report.md").read_text()
    assert "DESIGN_ONLY" in power_report
    assert "Interpolated MDE" in power_report
    assert "Null rejection rates" in power_report
    assert "does not include the ANCOVA covariate precision" in power_report


def test_pre_registered_exclusions_are_removed_from_design_and_power() -> None:
    panel = _planning_panel(24, 52)
    exclusions = [
        {
            "geo": "Geo00",
            "reason": "Did not meet the pre-specified market eligibility rule",
            "decision_date": "2022-01-03",
            "pre_randomization": True,
        },
        {
            "geo": "Geo01",
            "reason": "Did not meet the pre-specified market eligibility rule",
            "decision_date": "2022-01-03",
            "pre_randomization": True,
        },
    ]
    design = plan_geo_experiment(
        panel,
        method="blocked",
        seed=31,
        planned_exclusions=exclusions,
    )
    assert design["manifest"]["status"] == "DESIGN_ONLY"
    assert design["manifest"]["n_geographies"] == 22
    assert design["manifest"]["excluded_geographies"] == ["Geo00", "Geo01"]
    assert not set(design["assignment"]["geo"]) & {"Geo00", "Geo01"}

    power = simulate_geo_power(
        panel,
        design["manifest"],
        effect_grid=[0.0, 2.0, 4.0],
        simulations=50,
        seed=19,
        allocation_ratios=(0.5, 0.7),
    )
    assert power["geographies"] == 22
    assert power["status"] == "DESIGN_ONLY"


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

    assert validation["status"] == "DESIGN_ONLY"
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


def test_eligibility_and_exclusion_contract_is_enforced() -> None:
    manifest, observations = _experiment_fixture()
    missing_eligibility = dict(manifest)
    missing_eligibility["eligibility_criteria"] = []
    result = validate_experiment_data(missing_eligibility, observations)
    assert result["status"] == "DATA_INVALID"
    assert "eligibility_criteria" in result["issues"][0]

    excluded_overlap = dict(manifest)
    excluded_overlap["planned_exclusions"] = [
        {
            "geo": manifest["geographies"][0],
            "reason": "Did not meet the pre-specified population threshold",
            "decision_date": manifest["pre_period_start"],
            "pre_randomization": True,
        }
    ]
    result = validate_experiment_data(excluded_overlap, observations)
    assert result["status"] == "DATA_INVALID"
    assert "excluded geography" in result["issues"][0].lower()


def test_bad_randomization_and_shared_campaign_flags_are_not_silent() -> None:
    manifest, observations = _experiment_fixture()
    manifest["shared_national_campaigns"] = True
    result = validate_experiment_data(manifest, observations)
    assert result["status"] == "DESIGN_ONLY"
    analysis = analyze_randomized_experiment(
        manifest,
        observations,
        allow_synthetic=True,
        n_permutations=99,
    )
    assert analysis["status"] == "DESIGN_ONLY"
    assert any("shared national campaign" in warning.lower() for warning in analysis["warnings"])
    assert analysis["validity_diagnostics"]["shared_national_campaigns"]["status"] == "WARNING"


def test_post_measurement_can_continue_after_media_treatment_ends() -> None:
    manifest, observations = _experiment_fixture()
    dates = pd.DatetimeIndex(sorted(pd.to_datetime(observations["time"]).unique()))
    manifest["treatment_end"] = dates[-2].date().isoformat()
    manifest["post_period_end"] = dates[-1].date().isoformat()
    post_end_mask = pd.to_datetime(observations["time"]) == dates[-1]
    observations.loc[post_end_mask, "treatment_exposure"] = 0.0

    validation = validate_experiment_data(manifest, observations)
    assert validation["status"] == "DESIGN_ONLY"
    assert validation["valid"] is True

    analysis = analyze_randomized_experiment(
        manifest,
        observations,
        allow_synthetic=True,
        n_permutations=99,
    )
    assert analysis["analysis_complete"] is True
    assert not any("no recorded exposure during the declared treatment window" in item for item in analysis["warnings"])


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


def test_calibration_never_relabels_a_synthetic_fixture_as_real() -> None:
    manifest, observations = _experiment_fixture()
    analysis = analyze_randomized_experiment(
        manifest, observations, allow_synthetic=True, n_permutations=99
    )
    metadata = {
        "posterior_kind": "experimental_estimand_posterior",
        "kpi_definition": manifest["kpi_definition"],
    }
    result = compare_experiment_with_mmm_posterior(
        analysis,
        manifest,
        np.linspace(1.0, 2.0, 200),
        metadata,
    )
    assert result["status"] == "NOT_COMPARABLE"
    assert result["calibration_claimed"] is False
    assert "Synthetic" in result["reasons"][0]
