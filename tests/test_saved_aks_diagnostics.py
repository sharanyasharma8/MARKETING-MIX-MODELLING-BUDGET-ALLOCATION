from __future__ import annotations

import importlib.util
from pathlib import Path

import pandas as pd
import pytest

from mmm_decision_lab.predictive_diagnostics import _posterior_risk_register


def _load_script(module_name: str):
    script_path = Path(__file__).resolve().parents[1] / "scripts" / f"{module_name}.py"
    spec = importlib.util.spec_from_file_location(module_name, script_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load script module at {script_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _candidate_source() -> dict[str, object]:
    return {
        "workflow_run_id": 47525444481,
        "workflow_run_attempt": 1,
        "workflow_ref": "refs/heads/main",
        "workflow_sha": "f1223c5f1e8fcabb76fb35ee86c92918c8556c49",
        "candidate_repository": "sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION",
        "candidate_branch": "priority1/aks-posterior-diagnostics",
        "candidate_commit": "4164295340a186fa0c4af6457ba5a28c00a9209d",
        "pull_request": 56,
        "profile": "standard",
        "time_effects": "training-only-aks",
        "meridian_version": "2.2.2",
        "seed": 2026,
        "holdout_weeks": 13,
    }


def test_saved_aks_candidate_identity_is_verified_fail_closed() -> None:
    script = _load_script("recompute_saved_aks_diagnostics")
    script.validate_candidate_source(_candidate_source())

    wrong = _candidate_source()
    wrong["candidate_commit"] = "not-the-fitted-commit"
    with pytest.raises(ValueError, match="candidate provenance mismatch"):
        script.validate_candidate_source(wrong)


def test_finalizer_rejects_wrong_primary_aks_artifact_candidate() -> None:
    script = _load_script("finalize_reproducibility_manifest")
    script.validate_primary_candidate_source(_candidate_source(), 47525444481)

    wrong = _candidate_source()
    wrong["pull_request"] = 60
    with pytest.raises(ValueError, match="candidate provenance mismatch"):
        script.validate_primary_candidate_source(wrong, 47525444481)


def test_prior_aware_risk_register_separates_deterministic_and_stochastic_scalars() -> None:
    posterior = pd.DataFrame(
        [
            {
                "parameter": "slope_m[Channel0]",
                "mean": 1.0,
                "sd": 0.0,
                "mcse_mean": 0.0,
                "mcse_sd": 0.0,
                "ess_bulk": 4000.0,
                "ess_tail": 4000.0,
                "r_hat": float("nan"),
            },
            {
                "parameter": "tau_g[Geo10]",
                "mean": 0.0,
                "sd": 0.0,
                "mcse_mean": 0.0,
                "mcse_sd": 0.0,
                "ess_bulk": 4000.0,
                "ess_tail": 4000.0,
                "r_hat": float("nan"),
            },
            {
                "parameter": "alpha_m[Channel0]",
                "mean": 0.5,
                "sd": 0.3,
                "mcse_mean": 0.02,
                "mcse_sd": 0.01,
                "ess_bulk": 350.0,
                "ess_tail": 450.0,
                "r_hat": 1.02,
            },
        ]
    )
    parameter_diagnostics = pd.DataFrame(
        [
            {"parameter": "slope_m[Channel0]", "deterministic_prior": True},
            {"parameter": "tau_g[Geo10]", "deterministic_prior": False},
            {"parameter": "alpha_m[Channel0]", "deterministic_prior": False},
        ]
    )
    diagnostics = {"chains": 4, "kept_draws_per_chain": 1000, "divergence_count": 0}
    manifest = {"meridian": {"chains": 4, "kept_draws_per_chain": 1000}}

    risk, summary = _posterior_risk_register(
        posterior, diagnostics, manifest, parameter_diagnostics
    )
    rows = risk.set_index("parameter")

    assert rows.loc["slope_m[Channel0]", "severity"] == "NOT_APPLICABLE"
    assert rows.loc["tau_g[Geo10]", "severity"] == "NOT_ASSESSED"
    assert rows.loc["alpha_m[Channel0]", "severity"] == "WARNING"
    assert summary["parameter_count"] == 3
    assert summary["deterministic_prior_parameter_count"] == 1
    assert summary["stochastic_parameter_count"] == 2
    assert summary["defined_r_hat_count"] == 1
    assert summary["undefined_r_hat_count"] == 1
    assert summary["undefined_r_hat_parameters"] == ["tau_g[Geo10]"]
    assert summary["r_hat_gt_1_01_count"] == 1
    assert {item["family"] for item in summary["parameter_family_summary"]} == {
        "tau_g",
        "alpha_m",
    }



def _transportability_findings() -> dict[str, object]:
    training = [
        "Geo1", "Geo10", "Geo12", "Geo13", "Geo15", "Geo16", "Geo17",
        "Geo18", "Geo19", "Geo2", "Geo22", "Geo23", "Geo25", "Geo26",
        "Geo27", "Geo28", "Geo29", "Geo30", "Geo31", "Geo32", "Geo33",
        "Geo35", "Geo36", "Geo37", "Geo38", "Geo39", "Geo4", "Geo5",
        "Geo6", "Geo7", "Geo8", "Geo9",
    ]
    heldout = ["Geo0", "Geo11", "Geo14", "Geo20", "Geo21", "Geo24", "Geo3", "Geo34"]
    return {
        "analysis_id": "geo-transportability-review-v1",
        "status": "completed",
        "analysis_type": "independent_post_fit_geographic_error_attribution",
        "holdout_integrity": {
            "seed": 2026,
            "training_geography_count": 32,
            "heldout_geography_count": 8,
            "training_geo_ids": training,
            "heldout_geo_ids": heldout,
            "input_week_count": 156,
            "original_split_and_dates_changed": False,
            "heldout_outcomes_used_for_fit_or_baseline": False,
            "primary_chronological_13_week_holdout_modified": False,
            "meridian_refit_performed": False,
        },
        "provenance": {
            "predictive_workflow_run_id": 47321619817,
            "predictive_artifact_id": 15834061297,
            "predictive_export_sha256": "0" * 64,
            "panel_lineage": {
                "source_repository": "google/meridian",
                "source_commit": "4229a279581b11ee09ad6f616324f90778480a25",
                "actual_git_blob_sha1": "855e25fe5f76cc895d458f456f7a1d45ba5d87b8",
                "raw_blob_verified": True,
                "canonical_panel_sha256": "3c89719240dfac038d58664285ffd68affbcaadef07f9d4c02c8dc485b007709",
                "canonical_panel_fingerprint_matches_manifest": True,
                "row_count": 6240,
                "geography_count": 40,
                "week_count": 156,
            },
        },
        "metrics": {
            "heldout_geo_pooled": {
                "r_squared": 0.550751,
                "wmape": 0.304305,
                "mae": 2475752.1,
                "rmse": 3410663.2,
                "baseline": {"mae": 2261558.5, "wmape": 0.277978},
            },
            "heldout_national_weekly": {
                "r_squared": -2.661479,
                "wmape": 0.204610,
                "mae": 13317259.4,
                "rmse": 15814785.4,
                "baseline": {"mae": 9458654.4, "wmape": 0.145326},
            },
            "per_geography": [
                {"geo": geo, "r_squared": -0.25} for geo in heldout
            ],
        },
        "error_attribution": {
            "systematic_level_bias": {
                "bias_direction": "overprediction",
                "percentage_bias": 20.0925,
                "squared_error_share_from_squared_mean_bias": 0.2297,
            },
            "temporal_variation_or_trend": {
                "median_within_geo_temporal_correlation": 0.2195,
                "median_predicted_to_actual_within_geo_temporal_std_ratio": 0.3777,
            },
            "covariate_support": {
                "status": "potential_support_gap",
                "flagged_feature_count": 31,
            },
            "error_concentration": {"top_two_squared_error_share": 0.4663},
        },
        "naive_baseline_definition": "training-only same-week population rate",
        "uncertainty": {
            "replications": 2000,
            "seed": 2026,
            "cluster_count": 8,
            "metric_intervals": [],
            "limitations": ["Only eight held-out geography clusters are available."],
        },
        "decision_boundary": {"project_status": "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS"},
    }


def test_transportability_summary_preserves_exact_saved_split_and_provenance() -> None:
    script = _load_script("prepare_review_bundle_inputs")

    summary = script._transportability_summary(
        _transportability_findings(),
        expected_training_geo_ids=_transportability_findings()["holdout_integrity"]["training_geo_ids"],
        expected_heldout_geo_ids=_transportability_findings()["holdout_integrity"]["heldout_geo_ids"],
    )

    assert summary["status"] == "completed"
    assert summary["source_workflow_run_id"] == 47529071237
    assert summary["source_artifact_id"] == 15936536943
    assert summary["negative_per_geo_r_squared_count"] == 8
    assert summary["all_heldout_geographies_negative_r_squared"] is True
    assert len(summary["per_geography"]) == 8
    assert summary["per_geography"][0]["geo"] == "Geo0"
    assert summary["posterior_predictive_intervals"] == "NOT_ASSESSED"
    assert summary["decision_use_status"] == "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS"


def test_transportability_summary_rejects_wrong_geography_split() -> None:
    script = _load_script("prepare_review_bundle_inputs")
    findings = _transportability_findings()
    with pytest.raises(ValueError, match="32/8 split"):
        script._transportability_summary(
            findings,
            expected_training_geo_ids=["Geo0"] + findings["holdout_integrity"]["training_geo_ids"][1:],
            expected_heldout_geo_ids=findings["holdout_integrity"]["heldout_geo_ids"],
        )


def test_transportability_summary_rejects_holdout_leakage_or_refit() -> None:
    script = _load_script("prepare_review_bundle_inputs")
    findings = _transportability_findings()
    findings["holdout_integrity"]["meridian_refit_performed"] = True
    with pytest.raises(ValueError, match="immutable post-fit validation boundary"):
        script._transportability_summary(
            findings,
            expected_training_geo_ids=findings["holdout_integrity"]["training_geo_ids"],
            expected_heldout_geo_ids=findings["holdout_integrity"]["heldout_geo_ids"],
        )


def test_transportability_summary_rejects_panel_fingerprint_mismatch() -> None:
    script = _load_script("prepare_review_bundle_inputs")
    findings = _transportability_findings()
    findings["provenance"]["panel_lineage"]["canonical_panel_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="panel/predictive provenance"):
        script._transportability_summary(
            findings,
            expected_training_geo_ids=findings["holdout_integrity"]["training_geo_ids"],
            expected_heldout_geo_ids=findings["holdout_integrity"]["heldout_geo_ids"],
        )
