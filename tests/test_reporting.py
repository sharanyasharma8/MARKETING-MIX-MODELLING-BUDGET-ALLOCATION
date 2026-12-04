from __future__ import annotations

import json

from mmm_decision_lab.reporting import generate_stakeholder_report

SECTIONS = (
    "executive-summary", "dataset-provenance", "data-quality", "ols-benchmark",
    "bayesian-methodology", "model-health-convergence", "temporal-predictive-validation",
    "geographic-validation", "channel-identifiability", "sensitivity-results",
    "causal-falsification", "roi-mroi-uncertainty", "budget-allocation-assessment",
    "experiment-readiness", "governance-findings", "final-disposition",
)


def _write_json(path, value) -> None:
    path.write_text(json.dumps(value), encoding="utf-8")


def _complete_fixture(root) -> None:
    _write_json(root / "run_manifest.json", {
        "package_version": "1.2.0", "dataset_rows": 6240,
        "dataset_url": "https://example.invalid/simulated.csv",
        "dataset_source_commit": "a" * 40, "dataset_git_blob_sha1": "b" * 40,
        "canonical_panel_sha256": "c" * 64,
        "meridian": {
            "framework": "Google Meridian", "framework_version": "2.2.2",
            "profile": "standard", "decision_grade_sampling_profile": True,
            "chains": 4, "adapt_draws_per_chain": 1000,
            "burnin_draws_per_chain": 500, "kept_draws_per_chain": 1000,
            "prior_draws": 500, "seed": 2026, "adstock": "geometric",
            "max_lag_weeks": 8, "saturation": "Hill",
            "holdout_start": "2023-10-23", "holdout_end": "2024-01-15",
            "training_end": "2023-10-16", "holdout_kpi_excluded_from_likelihood": True,
            "optimization_end": "2023-10-16", "health_status": "Status.PASS",
        },
    })
    _write_json(root / "data_profile.json", {
        "rows": 6240, "geographies": 40, "weeks": 156,
        "start_date": "2021-01-25", "end_date": "2024-01-15",
        "paid_channels": [{"channel": "Channel0", "spend_share_pct": 20.0}],
    })
    _write_json(root / "data_quality.json", {
        "missing_values": 0, "duplicate_geo_weeks": 0, "non_weekly_gaps": 0,
        "sql_engine": "DuckDB", "warnings": [],
        "checks": {"required_schema": True, "balanced_panel": True},
    })
    _write_json(root / "baseline_metrics.json", {
        "r_squared": 0.68, "mae": 123.0, "rmse": 456.0,
        "mape_pct": 12.3, "wmape_pct": 10.1, "train_rows": 5720,
        "test_rows": 520, "holdout_weeks": 13,
        "train_end": "2023-10-16", "test_start": "2023-10-23",
    })
    _write_json(root / "model_health.json", {
        "overall_status": "Status.PASS", "health_score": 99.1,
        "checks_status": {"ConvergenceCheckResult": "PASS", "GoodnessOfFitCheckResult": "REVIEW"},
        "experimental_calibration_claimed": False,
    })
    _write_json(root / "posterior_diagnostics.json", {
        "max_r_hat": 1.02, "parameters_r_hat_over_1_01": 4,
        "divergence_count": 2, "divergence_rate": 0.0005,
    })
    _write_json(root / "review_pipeline.json", {
        "overall_status": "WARNING",
        "stages": [
            {"name": "sensitivity", "status": "WARNING", "summary": "Incomplete."},
            {"name": "diagnostics", "status": "BLOCKED", "summary": "Campaign use blocked."},
        ],
        "limitations": ["Simulated data only."],
    })
    _write_json(root / "model_diagnostics_review.json", {
        "disposition": "BLOCKED_FOR_CAMPAIGN_USE",
        "posterior_review": {"min_ess_bulk": 66.0, "max_defined_r_hat": 1.05},
        "predictive_review": {
            "holdout_start": "2023-10-23", "holdout_end": "2024-01-15", "holdout_weeks": 13,
            "meridian_national_train": {"r_squared": 0.93, "mape_pct": 1.4, "wmape_pct": 1.4},
            "meridian_national_test": {"r_squared": -4.8, "mape_pct": 11.1, "wmape_pct": 10.9},
            "meridian_geo_test": {"r_squared": 0.69, "mape_pct": 33.3, "wmape_pct": 22.8},
        },
        "channel_review": {
            "status": "WARNING", "paid_channel_count": 1,
            "rankings_meaningfully_distinguishable": False,
            "all_paid_roi_common_intersection": [0.5, 1.5],
            "all_paid_mroi_common_intersection": [0.2, 0.8],
            "channels": [{
                "channel": "Channel0",
                "roi": {"posterior_mean": 1.2, "posterior_ci90_low": 0.3,
                        "posterior_ci90_high": 2.7, "ci_width_to_abs_mean": 2.0},
                "mroi": {"posterior_mean": 0.6, "posterior_ci90_low": 0.1,
                         "posterior_ci90_high": 1.4, "ci_width_to_abs_mean": 2.1},
            }],
        },
    })
    _write_json(root / "geographic_validation_report.json", {
        "assessment_type": "geographic_generalisation_validation",
        "training_geographies": {"count": 32}, "heldout_geographies": {"count": 8},
        "interpretation_boundary": "Within-panel predictive generalisation only.",
        "predictive_accuracy": {
            "status": "available", "metrics": {
                "R_Squared": {"by_geo_granularity": {
                    "geo": {"training": 0.77, "heldout": 0.55, "heldout_minus_training": -0.22},
                    "national": {"training": 0.94, "heldout": -2.66, "heldout_minus_training": -3.6},
                }},
            },
        },
        "numeric_convergence": {
            "status": "partially_available", "parameter_count": 756,
            "r_hat": {"maximum": 1.03, "count_above_1_01": 323},
            "bulk_ess": {"minimum": 66},
            "divergences": {"count": 30, "fraction": 0.0075},
        },
    })
    _write_json(root / "identifiability_assessment.json", {
        "status": "review_required", "scope": {"training_rows": 5720, "geographies": 40},
        "errors": [], "warnings": ["Holdout excluded."],
        "channel_support_summary": [{
            "channel": "Channel0", "support_classification": "review_required",
            "support_flags": "limited variation",
        }],
    })
    _write_json(root / "sensitivity_run_manifest.json", {
        "scenario_count": 7, "completed_scenarios": 0, "partial_scenarios": 7,
        "decision_evidence_eligible_scenarios": 0,
        "scenario_statuses": [{
            "scenario_id": "reference_geometric_lag8_hill_default_prior",
            "status": "PARTIAL", "run_id": "123", "run_attempt": "1",
            "health_status": "not_run", "max_rhat": None, "bulk_ess_min": None,
            "divergences": None, "decision_evidence_eligible": False,
            "reason": "Scenario started but no final scenario manifest was uploaded.",
        }],
        "sensitivity_cross_run_lineage": {
            "status": "blocked_incomplete", "message": "No complete scenario manifests.",
        },
    })
    _write_json(root / "falsification_results.json", {
        "overall_status": "potential_falsification_warning",
        "future_media_lead_test": {
            "joint_test_all_leads": {"p_value": 0.0019},
            "channel_joint_tests": {
                "Channel0": {"statistic": 4.1, "df": 3, "p_value": 0.02},
            },
        },
        "temporal_circular_shift_placebo": {
            "status": "no_detectable_placebo_relationship",
            "empirical_upper_tail_probability": 0.61,
            "replications_completed": 500, "replications_requested": 500,
            "observed_partial_r_squared": 0.0006, "placebo_95th_percentile": 0.002,
            "seed": 2026, "holdout_rows_used": 0,
        },
    })
    _write_json(root / "allocation_assessment.json", {
        "assessment_status": "review_required",
        "budget_check": {"historical_total": 100.0, "optimized_total": 100.0, "within_tolerance": True},
        "channels": [{
            "channel": "Channel0", "historical_spend": 20.0, "optimized_spend": 25.0,
            "spend_change_pct": 25.0,
            "meridian_metrics": {
                "nonoptimized": {"roi": 1.2, "mroi": 0.6},
                "optimized": {"roi": 1.1, "mroi": 0.5},
            },
            "extrapolation_flag": "within_observed_support",
        }],
        "warnings": [{
            "channel": "Channel0", "metric": "roi_credible_interval_width",
            "observed_value": {"width_to_abs_mean": 2.0}, "reason": "Wide interval.",
        }],
    })
    _write_json(root / "calibration_readiness.json", {
        "status": "NO_EXPERIMENTS_AVAILABLE", "experiment_count": 0,
        "ready_for_calibration": False, "experimental_calibration_claimed": False,
        "summary": "No real experiment evidence supplied.",
    })


def test_all_sixteen_sections_exist_with_missing_evidence(tmp_path) -> None:
    content = generate_stakeholder_report(tmp_path).read_text(encoding="utf-8")
    assert "MMM Decision Lab" in content
    for section in SECTIONS:
        assert f'id="{section}"' in content
    assert "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS" in content
    assert "Unavailable" in content
    assert "frontend server" in content.lower()


def test_complete_evidence_renders_values_without_currency_or_external_assets(tmp_path) -> None:
    _complete_fixture(tmp_path)
    _write_json(tmp_path / "governance_assessment.json", {
        "technical_readiness": "REVIEW_REQUIRED",
        "decision_use_status": "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS",
        "finding_counts": {"CRITICAL": 0, "HIGH": 1, "MODERATE": 2},
        "gates": [{"name": "data_quality", "status": "PASS", "summary": "Recorded checks passed."}],
        "findings": [{
            "id": "GOV-001", "severity": "HIGH", "category": "Model risk",
            "title": "Review required", "evidence": "One warning.",
            "impact": "Channel claims limited.", "recommendation": "Obtain evidence.",
            "status": "OPEN",
        }],
    })
    (tmp_path / "predictive_accuracy.csv").write_text(
        "metric,geo_granularity,evaluation_set,value\nR_Squared,national,Test,-4.8\n",
        encoding="utf-8",
    )
    content = generate_stakeholder_report(tmp_path).read_text(encoding="utf-8")
    assert "6,240" in content
    assert "Google Meridian" in content
    assert "0.0019" in content
    assert "NO_EXPERIMENTS_AVAILABLE" in content
    assert "Budget allocation assessment" in content
    assert "Channel0" in content
    assert "No currency assigned" in content
    assert 'src="https://' not in content
    assert 'href="https://' not in content
    assert "<script" not in content
    assert "BLOCKED_FOR_CAMPAIGN_USE" in content


def test_partial_sensitivity_is_not_promoted_to_complete_or_eligible(tmp_path) -> None:
    _complete_fixture(tmp_path)
    content = generate_stakeholder_report(tmp_path).read_text(encoding="utf-8")
    assert "0 / 7" in content
    assert "PARTIAL" in content
    assert "blocked_incomplete" in content
    assert "not_run" in content
    assert "No stability conclusion" in content


def test_missing_artifacts_are_listed_not_assumed_zero(tmp_path) -> None:
    content = generate_stakeholder_report(tmp_path).read_text(encoding="utf-8")
    assert "Missing evidence" in content
    assert "run_manifest.json" in content
    assert "sensitivity_run_manifest.json" in content
    assert "calibration_readiness.json" in content
    assert "Unavailable" in content


def test_warning_and_blocked_stages_preserve_recorded_status(tmp_path) -> None:
    _complete_fixture(tmp_path)
    content = generate_stakeholder_report(tmp_path).read_text(encoding="utf-8")
    assert "WARNING" in content
    assert "BLOCKED" in content
    assert "Incomplete." in content
    assert "Campaign use blocked." in content


def test_failed_model_checks_are_visible(tmp_path) -> None:
    _complete_fixture(tmp_path)
    _write_json(tmp_path / "model_health.json", {
        "overall_status": "Status.FAIL", "health_score": 21,
        "checks_status": {
            "ConvergenceCheckResult": "FAIL",
            "GoodnessOfFitCheckResult": "FAIL",
        },
    })
    content = generate_stakeholder_report(tmp_path).read_text(encoding="utf-8")
    assert "Status.FAIL" in content
    assert "ConvergenceCheckResult" in content
    assert "GoodnessOfFitCheckResult" in content
    assert "FAIL" in content


def test_untrusted_json_csv_and_pipeline_content_is_escaped(tmp_path) -> None:
    _complete_fixture(tmp_path)
    _write_json(tmp_path / "identifiability_assessment.json", {
        "status": "review_required", "warnings": ["<script>alert('x')</script>"],
        "channel_support_summary": [{
            "channel": "<img src=x onerror=alert(1)>",
            "support_classification": "review_required", "support_flags": "",
        }],
    })
    _write_json(tmp_path / "review_pipeline.json", {
        "overall_status": "WARNING",
        "stages": [{
            "name": "<script>bad()</script>", "status": "WARNING",
            "summary": "<b>unsafe</b>", "warnings": [], "errors": [],
        }],
    })
    (tmp_path / "falsification_lead_tests.csv").write_text(
        "channel,p_value\n<script>alert(1)</script>,0.2\n", encoding="utf-8",
    )
    content = generate_stakeholder_report(tmp_path).read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in content
    assert "&lt;script&gt;alert(&#x27;x&#x27;)&lt;/script&gt;" in content
    assert "&lt;img src=x onerror=alert(1)&gt;" in content
    assert "&lt;b&gt;unsafe&lt;/b&gt;" in content


def test_no_experiment_state_is_explicit(tmp_path) -> None:
    _complete_fixture(tmp_path)
    content = generate_stakeholder_report(tmp_path).read_text(encoding="utf-8")
    assert "NO_EXPERIMENTS_AVAILABLE" in content
    assert "No real experiment evidence supplied." in content
    assert "false" in content


def test_source_campaign_approval_cannot_override_report_policy(tmp_path) -> None:
    _complete_fixture(tmp_path)
    _write_json(tmp_path / "review_pipeline.json", {"overall_status": "PASS", "stages": []})
    _write_json(tmp_path / "governance_assessment.json", {
        "technical_readiness": "PASS", "decision_use_status": "APPROVED",
        "finding_counts": {}, "gates": [], "findings": [],
    })
    _write_json(tmp_path / "model_diagnostics_review.json", {
        "disposition": "PASS", "dispositions": {"campaign_use_approval": "APPROVED"},
    })
    content = generate_stakeholder_report(tmp_path).read_text(encoding="utf-8")
    final = content.split('id="final-disposition"', 1)[1]
    assert "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS" in final
    assert "APPROVED" in final
    assert "not an approval from this report" in final


def test_custom_output_path_is_created(tmp_path) -> None:
    output = tmp_path / "reports" / "executive.html"
    target = generate_stakeholder_report(tmp_path, output)
    assert target == output
    assert output.is_file()


def test_report_is_self_contained_with_embedded_css_only(tmp_path) -> None:
    content = generate_stakeholder_report(tmp_path).read_text(encoding="utf-8")
    assert "<style>" in content and "</style>" in content
    assert "<script" not in content
    assert "fonts.googleapis" not in content
    assert "cdn." not in content
    assert "http://" not in content.replace("https://", "")
