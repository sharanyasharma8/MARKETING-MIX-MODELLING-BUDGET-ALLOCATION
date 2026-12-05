from __future__ import annotations

import json

from mmm_decision_lab.reporting import generate_stakeholder_report

SECTIONS = (
    "Executive summary",
    "Dataset and provenance",
    "Data quality",
    "OLS benchmark",
    "Bayesian modelling methodology",
    "Model health and convergence",
    "Temporal predictive validation",
    "Geographic validation",
    "Channel identifiability",
    "Sensitivity results",
    "Causal falsification",
    "ROI and mROI uncertainty",
    "Budget allocation assessment",
    "Experiment readiness",
    "Governance findings and missing evidence",
    "Final disposition",
)


def _write_json(path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def _write_csv(path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value, encoding="utf-8")


def _stage(name: str, status: str = "PASS", summary: str = "Recorded test stage.") -> dict:
    return {"name": name, "status": status, "summary": summary, "details": {}}


def _seed_complete_evidence(root) -> None:
    scenario_ids = [
        "reference_geometric_lag8_hill_default_prior",
        "binomial_lag8_hill_default_prior",
        "geometric_lag4_hill_default_prior",
        "geometric_lag12_hill_default_prior",
        "geometric_lag8_no_saturation_default_prior",
        "geometric_lag8_hill_lower_centre_prior",
        "geometric_lag8_hill_wider_prior",
    ]
    scenarios = [
        {
            "scenario_id": scenario_id,
            "status": "COMPLETE",
            "decision_evidence_eligible": True,
            "health_status": "PASS",
            "max_rhat": 1.003,
            "bulk_ess_min": 450,
            "divergences": 0,
            "run_id": str(1000 + index),
            "run_attempt": "1",
            "commit": "scenario-commit",
            "panel_sha256": "panel-fingerprint",
            "seed": 2026,
            "profile": "standard",
            "bulk_ess_status": "available",
            "sampling_settings": {"chains": 4, "adapt": 1000, "burnin": 500, "draws": 1000, "prior_draws": 500},
            "sampling_execution": {"posterior_chain_batches": [1, 1, 1, 1], "prior_sampling_batch_size": 10, "posterior_reconstruction_batch_size": 5, "posterior_parallel_iterations": 1},
            "spend_constraint_relative": 0.3,
        }
        for index, scenario_id in enumerate(scenario_ids)
    ]
    _write_json(
        root / "run_manifest.json",
        {
            "dataset_url": "https://example.test/simulated.csv",
            "dataset_source_commit": "source-commit",
            "dataset_git_blob_sha1": "blob-sha1",
            "dataset_rows": 120,
            "meridian": {
                "framework": "Google Meridian",
                "framework_version": "2.2.2",
                "profile": "standard",
                "decision_grade_sampling_profile": True,
                "chains": 4,
                "adapt_draws_per_chain": 1000,
                "burnin_draws_per_chain": 500,
                "kept_draws_per_chain": 1000,
                "prior_draws": 500,
                "seed": 2026,
                "holdout_weeks": 13,
                "holdout_kpi_excluded_from_likelihood": True,
                "adstock": "geometric",
                "saturation": "Hill",
            },
        },
    )
    _write_json(
        root / "data_profile.json",
        {
            "rows": 120,
            "geographies": 4,
            "weeks": 30,
            "start_date": "2023-01-02",
            "end_date": "2023-07-24",
            "paid_channels": [{"channel": "Search", "spend_share_pct": 30.0}],
        },
    )
    _write_json(
        root / "data_quality.json",
        {
            "missing_values": 0,
            "duplicate_geo_weeks": 0,
            "non_weekly_gaps": 0,
            "checks": {"required_schema": True, "balanced_panel": True},
            "warnings": [],
        },
    )
    _write_json(
        root / "baseline_metrics.json",
        {
            "r_squared": 0.7,
            "mae": 10.0,
            "rmse": 12.0,
            "mape_pct": 8.0,
            "wmape_pct": 7.0,
            "train_end": "2023-04-24",
            "test_start": "2023-05-01",
            "holdout_weeks": 13,
        },
    )
    _write_json(
        root / "model_health.json",
        {"overall_status": "PASS", "health_score": 99, "checks_status": {"fit": "PASS"}},
    )
    _write_json(
        root / "posterior_diagnostics.json",
        {
            "rhat_method": "rank-normalized split R-hat",
            "max_r_hat": 1.003,
            "median_r_hat": 1.001,
            "parameters_r_hat_over_1_01": 0,
            "parameters_r_hat_over_1_05": 0,
            "divergence_count": 0,
            "divergence_rate": 0.0,
            "parameter_count": 12,
            "convergence_gate": {
                "status": "PASS",
                "checks": {
                    "all_stochastic_parameter_rhat_defined": True,
                    "maximum_rank_normalized_rhat_at_most_1_01": True,
                    "zero_divergences": True,
                },
            },
        },
    )
    _write_csv(root / "predictive_accuracy.csv", "metric,geo_granularity,evaluation_set,value\nR_Squared,geo,Test,0.7\n")
    _write_csv(root / "channel_summary.csv", "channel,distribution,roi\nSearch,posterior,1.2\n")
    _write_csv(
        root / "analyzer_summary_metrics.csv",
        "channel,metric,distribution,roi,mroi\nSearch,mean,posterior,1.2,0.8\n",
    )
    _write_csv(
        root / "budget_nonoptimized.csv",
        "channel,spend,roi,mroi\nSearch,100,1.2,0.8\n",
    )
    _write_csv(
        root / "budget_optimized.csv",
        "channel,spend,roi,mroi\nSearch,110,1.1,0.6\n",
    )
    _write_json(
        root / "sensitivity_run_manifest.json",
        {
            "scenario_count": 7,
            "completed_scenarios": 7,
            "partial_scenarios": 0,
            "decision_evidence_eligible_scenarios": 7,
            "scenario_statuses": scenarios,
            "profile": "standard",
            "design": "one_factor_at_a_time",
            "sampling_settings": {"chains": 4, "adapt": 1000, "burnin": 500, "draws": 1000},
            "seed": 2026,
            "cross_workstream_lineage": {"status": "matched", "mismatches": []},
        },
    )
    _write_csv(root / "sensitivity_roi_mroi.csv", "scenario_id,channel,roi_mean\nreference,Search,1.2\n")
    _write_csv(root / "sensitivity_allocations.csv", "scenario_id,channel,spend\nreference,Search,100\n")
    _write_csv(root / "sensitivity_predictive_accuracy.csv", "scenario_id,metric,value\nreference,r2,0.7\n")
    _write_csv(root / "sensitivity_ranking_stability.csv", "channel,rank_frequency\nSearch,1.0\n")
    _write_json(
        root / "falsification_results.json",
        {
            "diagnostic_status": "potential_falsification_warning",
            "overall_status": "potential_falsification_warning",
            "lineage_status": "matched",
            "alpha": 0.05,
            "causal_validity_claimed": False,
            "future_media_lead_test": {
                "method": "Future-media lead test",
                "joint_test_all_leads": {"statistic": 8.2, "df": 3, "p_value": 0.03},
                "channel_joint_tests": {"Search": {"statistic": 8.2, "df": 3, "p_value": 0.03}},
                "interpretation": "Diagnostic association; not causal proof.",
            },
            "temporal_circular_shift_placebo": {"empirical_p_value": 0.55},
        },
    )
    _write_json(
        root / "geographic_validation_report.json",
        {
            "predictive_accuracy": {
                "status": "available",
                "metrics": {
                    "R_Squared": {
                        "status": "available",
                        "by_geo_granularity": {
                            "geo": {"training": 0.77, "heldout": 0.55, "heldout_minus_training": -0.22},
                            "national": {"training": 0.94, "heldout": -2.66, "heldout_minus_training": -3.60},
                        },
                    }
                },
            },
            "heldout_geographies": {"count": 1, "identifiers": ["Geo3"]},
            "interpretation_boundary": "Within-panel predictive generalisation only.",
            "limitations": ["Simulated panel."],
        },
    )
    _write_json(
        root / "identifiability_assessment.json",
        {
            "status": "review_required",
            "channel_support_summary": [
                {"channel": "Search", "support_classification": "limited", "support_flags": "high VIF"}
            ],
            "warnings": ["Channel overlap requires review."],
            "errors": [],
        },
    )
    _write_json(
        root / "calibration_readiness.json",
        {
            "status": "NO_EXPERIMENTS_AVAILABLE",
            "experiment_count": 0,
            "ready_for_calibration": False,
            "experimental_calibration_claimed": False,
            "summary": "No lift-test evidence supplied.",
        },
    )
    _write_json(
        root / "model_diagnostics_review.json",
        {
            "provenance": {
                "artifact_id": 15935818860,
                "downloaded_archive_sha256": "7ae0c2a8ded05d488bc3661bab68a485dea2e84b7e790d2a40d19abc52791316",
            },
            "channel_review": {
                "channels": [
                    {
                        "channel": "Search",
                        "roi": {
                            "posterior_mean": 1.2,
                            "posterior_ci90_low": 0.5,
                            "posterior_ci90_high": 2.0,
                            "ci_width_to_abs_mean": 1.25,
                        },
                        "mroi": {
                            "posterior_mean": 0.8,
                            "posterior_ci90_low": 0.2,
                            "posterior_ci90_high": 1.4,
                            "ci_width_to_abs_mean": 1.5,
                        },
                    }
                ]
            }
        },
    )
    _write_json(
        root / "allocation_assessment.json",
        {
            "assessment_status": "review_required",
            "not_an_approval": True,
            "budget_check": {"within_tolerance": True, "relative_delta": 0.0},
            "channels": [
                {
                    "channel": "Search",
                    "historical_spend": 100,
                    "optimized_spend": 110,
                    "spend_change_pct": 10,
                    "historical_share": 0.3,
                    "optimized_share": 0.33,
                    "constraint": {"within_bounds": True},
                    "meridian_metrics": {
                        "nonoptimized": {"roi": 1.2, "mroi": 0.8},
                        "optimized": {"roi": 1.1, "mroi": 0.6},
                    },
                    "posterior_summary": {
                        "roi_mean": 1.2,
                        "roi_ci_low": 0.5,
                        "roi_ci_high": 2.0,
                        "mroi_mean": 0.8,
                        "mroi_ci_low": 0.2,
                        "mroi_ci_high": 1.4,
                    },
                }
            ],
            "scenarios": [],
            "warnings": [],
        },
    )
    _write_json(
        root / "governance_assessment.json",
        {
            "technical_readiness": "REVIEW_REQUIRED",
            "decision_use_status": "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS",
            "dataset_scope": "SIMULATED",
            "finding_counts": {"MODERATE": 1},
            "gates": [{"name": "sensitivity_evidence", "status": "PASS", "summary": "Complete."}],
            "findings": [
                {
                    "id": "SCOPE-001",
                    "severity": "MODERATE",
                    "category": "Scope",
                    "title": "Simulated data only",
                    "status": "OPEN",
                    "evidence": "Synthetic panel",
                    "impact": "No real advertiser inference",
                    "recommendation": "Retain scope limitation",
                }
            ],
        },
    )
    _write_json(
        root / "review_pipeline.json",
        {
            "overall_status": "WARNING",
            "stages": [
                _stage(name)
                for name in (
                    "model_run_integrity",
                    "panel_provenance",
                    "sensitivity",
                    "falsification",
                    "geo_validation",
                    "diagnostics",
                    "identifiability",
                    "calibration",
                    "allocation_audit",
                    "governance",
                )
            ],
        },
    )


def test_report_reads_primary_workflow_run_id_from_candidate_source(tmp_path) -> None:
    _write_json(
        tmp_path / "candidate_source.json",
        {"workflow_run_id": 47525444481},
    )

    target = generate_stakeholder_report(tmp_path)
    content = target.read_text(encoding="utf-8")

    assert "Primary model workflow run ID</td><td>47525444481</td>" in content


def test_report_with_missing_artifacts_is_self_contained_and_explicit(tmp_path) -> None:
    target = generate_stakeholder_report(tmp_path)
    content = target.read_text(encoding="utf-8")

    assert target.is_file()
    assert content.startswith("<!doctype html>")
    assert "https://" not in content
    assert "<script" not in content.lower()
    assert all(section in content for section in SECTIONS)
    assert "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS" in content
    assert "Unavailable" in content
    assert "sensitivity_run_manifest.json" in content
    assert "not advertiser-specific" in content


def test_report_renders_complete_recorded_evidence_without_approving_campaign_use(tmp_path) -> None:
    _seed_complete_evidence(tmp_path)
    target = generate_stakeholder_report(tmp_path)
    content = target.read_text(encoding="utf-8")

    assert all(section in content for section in SECTIONS)
    assert "Search" in content
    assert "COMPLETE" in content
    assert "Primary model artifact ID</td><td>15935818860</td>" in content
    assert "Primary model artifact SHA-256</td><td>7ae0c2a8ded05d488bc3661bab68a485dea2e84b7e790d2a40d19abc52791316" in content
    assert "1.003" in content
    assert "0.03" in content
    assert "0.55" in content
    assert "Bulk ESS status" in content
    assert "Sampling execution" in content
    assert "scenario-commit" in content
    assert "Held-out minus training" in content
    assert "-2.66" in content
    assert "Placebo empirical upper-tail p-value" in content
    assert "NO_EXPERIMENTS_AVAILABLE" in content
    assert "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS" in content
    assert "Integrated disposition" in content
    assert "potential_falsification_warning" in content


def test_report_keeps_native_health_separate_from_failed_strict_gate_and_shows_roi_budget(
    tmp_path,
) -> None:
    _seed_complete_evidence(tmp_path)
    diagnostics_path = tmp_path / "posterior_diagnostics.json"
    diagnostics = json.loads(diagnostics_path.read_text(encoding="utf-8"))
    diagnostics["convergence_gate"] = {
        "status": "FAIL",
        "checks": {
            "all_stochastic_parameter_rhat_defined": False,
            "maximum_rank_normalized_rhat_at_most_1_01": False,
            "zero_divergences": False,
        },
    }
    _write_json(diagnostics_path, diagnostics)

    content = generate_stakeholder_report(tmp_path).read_text(encoding="utf-8")

    assert "Native model-health status" in content
    assert "Strict sampler convergence gate" in content
    assert "FAIL" in content
    assert "maximum_rank_normalized_rhat_at_most_1_01" in content
    assert "Native health does not override the strict posterior convergence gate" in content
    assert "Native Meridian posterior ROI/mROI and contribution summary" in content
    assert "Meridian baseline budget export" in content
    assert "Meridian optimized budget export" in content
    assert "Posterior ROI mean" in content
    assert "Posterior mROI mean" in content
    assert "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS" in content


def test_partial_sensitivity_remains_warning_and_stability_is_withheld(tmp_path) -> None:
    _seed_complete_evidence(tmp_path)
    manifest = json.loads((tmp_path / "sensitivity_run_manifest.json").read_text())
    manifest["completed_scenarios"] = 6
    manifest["partial_scenarios"] = 1
    manifest["decision_evidence_eligible_scenarios"] = 6
    manifest["scenario_statuses"][-1]["status"] = "PARTIAL"
    manifest["scenario_statuses"][-1]["decision_evidence_eligible"] = False
    manifest["scenario_statuses"][-1]["reason"] = "Final manifest not uploaded."
    manifest["cross_workstream_lineage"]["status"] = "blocked_incomplete"
    _write_json(tmp_path / "sensitivity_run_manifest.json", manifest)

    content = generate_stakeholder_report(tmp_path).read_text(encoding="utf-8")

    assert "PARTIAL" in content
    assert "Final manifest not uploaded." in content
    assert "Scenario execution is incomplete: 6/7 scenarios are COMPLETE; 1 are PARTIAL." in content
    assert "blocked_incomplete" in content
    assert "Channel ranking stability is withheld" in content
    assert "rank_frequency" not in content


def test_complete_but_ineligible_scenario_withholds_ranking_stability(tmp_path) -> None:
    _seed_complete_evidence(tmp_path)
    manifest = json.loads((tmp_path / "sensitivity_run_manifest.json").read_text())
    manifest["decision_evidence_eligible_scenarios"] = 6
    manifest["scenario_statuses"][-1]["decision_evidence_eligible"] = False
    manifest["scenario_statuses"][-1]["health_status"] = "review_required"
    manifest["cross_workstream_lineage"]["status"] = "blocked_incomplete"
    _write_json(tmp_path / "sensitivity_run_manifest.json", manifest)

    content = generate_stakeholder_report(tmp_path).read_text()

    assert "COMPLETE" in content
    assert "review_required" in content
    assert "Channel ranking stability is withheld" in content
    assert "rank_frequency" not in content


def test_warning_and_blocked_review_stages_drive_final_disposition(tmp_path) -> None:
    _seed_complete_evidence(tmp_path)
    pipeline = json.loads((tmp_path / "review_pipeline.json").read_text())
    pipeline["stages"][2]["status"] = "WARNING"
    _write_json(tmp_path / "review_pipeline.json", pipeline)
    warning_report = generate_stakeholder_report(tmp_path).read_text()
    assert "Integrated disposition" in warning_report
    assert "WARNING" in warning_report

    pipeline["stages"][1]["status"] = "BLOCKED"
    _write_json(tmp_path / "review_pipeline.json", pipeline)
    blocked_report = generate_stakeholder_report(tmp_path).read_text()
    assert "BLOCKED" in blocked_report


def test_all_passing_stages_are_not_overridden_by_preliminary_warning_placeholder(tmp_path) -> None:
    _seed_complete_evidence(tmp_path)
    pipeline = json.loads((tmp_path / "review_pipeline.json").read_text())
    pipeline["overall_status"] = "WARNING"
    _write_json(tmp_path / "review_pipeline.json", pipeline)

    content = generate_stakeholder_report(tmp_path).read_text()

    assert "PASS" in content
    assert "Disposition derived from stage statuses" in content
    assert "<td>Blocking/failed stages</td><td>[]</td>" in content


def test_failed_model_health_is_shown_as_failed_not_passed(tmp_path) -> None:
    _seed_complete_evidence(tmp_path)
    _write_json(
        tmp_path / "model_health.json",
        {"overall_status": "FAIL", "checks_status": {"convergence": "FAIL"}},
    )

    content = generate_stakeholder_report(tmp_path).read_text()

    assert "Native model-health status" in content
    assert "FAIL" in content


def test_untrusted_input_values_are_html_escaped(tmp_path) -> None:
    _seed_complete_evidence(tmp_path)
    manifest = json.loads((tmp_path / "run_manifest.json").read_text())
    manifest["dataset_url"] = '<img src=x onerror="alert(1)">'
    _write_json(tmp_path / "run_manifest.json", manifest)
    _write_csv(tmp_path / "channel_summary.csv", "channel,roi\n<script>alert(1)</script>,1.2\n")

    content = generate_stakeholder_report(tmp_path).read_text()

    assert '<img src=x onerror="alert(1)">' not in content
    assert "<script>alert(1)</script>" not in content
    assert "&lt;img" in content
    assert "&lt;script&gt;" in content


def test_no_experiment_evidence_is_explicit_and_never_claimed(tmp_path) -> None:
    _seed_complete_evidence(tmp_path)
    _write_json(
        tmp_path / "calibration_readiness.json",
        {
            "status": "NO_EXPERIMENTS_AVAILABLE",
            "experiment_count": 0,
            "ready_for_calibration": False,
            "experimental_calibration_claimed": False,
            "summary": "No randomized experiment or lift test supplied.",
        },
    )

    content = generate_stakeholder_report(tmp_path).read_text()

    assert "NO_EXPERIMENTS_AVAILABLE" in content
    assert "No randomized experiment or lift-test evidence is available" in content
    assert "Experimental calibration claimed" in content


def test_report_build_pass_does_not_imply_campaign_approval(tmp_path) -> None:
    _seed_complete_evidence(tmp_path)
    content = generate_stakeholder_report(tmp_path).read_text()

    assert "stakeholder_report" not in content
    assert "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS" in content
    assert "approve any real campaign decision" in content


def test_final_disposition_preserves_non_pass_stage_statuses(tmp_path) -> None:
    for stage_status, expected in (
        ("WARNING", "WARNING"),
        ("NOT_ASSESSED", "WARNING"),
        ("FAILED", "BLOCKED"),
    ):
        case_root = tmp_path / stage_status
        _seed_complete_evidence(case_root)
        pipeline = json.loads((case_root / "review_pipeline.json").read_text())
        pipeline["stages"][0]["status"] = stage_status
        _write_json(case_root / "review_pipeline.json", pipeline)

        content = generate_stakeholder_report(case_root).read_text()

        assert expected in content


def test_source_campaign_approval_cannot_override_report_policy(tmp_path) -> None:
    _seed_complete_evidence(tmp_path)
    _write_json(
        tmp_path / "review_pipeline.json",
        {"overall_status": "PASS", "stages": []},
    )
    _write_json(
        tmp_path / "model_diagnostics_review.json",
        {
            "disposition": "PASS",
            "dispositions": {"campaign_use_approval": "APPROVED"},
        },
    )

    content = generate_stakeholder_report(tmp_path).read_text(encoding="utf-8")
    final = content.split('id="final-disposition"', 1)[1]

    assert "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS" in final
    assert "real campaign decisions" in final.lower()


def test_custom_output_path_is_created(tmp_path) -> None:
    output = tmp_path / "reports" / "executive.html"
    target = generate_stakeholder_report(tmp_path, output)

    assert target == output
    assert output.is_file()


def test_report_is_self_contained_with_embedded_css_only(tmp_path) -> None:
    content = generate_stakeholder_report(tmp_path).read_text(encoding="utf-8")

    assert "<style>" in content and "</style>" in content
    assert "<script" not in content.lower()
    assert "cdn." not in content.lower()
    assert "fonts.googleapis" not in content.lower()
    assert 'src="https://' not in content
    assert 'href="https://' not in content



def test_report_distinguishes_completed_but_ineligible_sensitivity_execution(tmp_path) -> None:
    _seed_complete_evidence(tmp_path)
    manifest_path = tmp_path / "sensitivity_run_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for scenario in manifest["scenario_statuses"]:
        scenario["decision_evidence_eligible"] = False
    manifest["decision_evidence_eligible_scenarios"] = 0
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    content = generate_stakeholder_report(tmp_path).read_text(encoding="utf-8")

    assert "Scenario execution is COMPLETE: 7/7 scenarios completed; 0/7 are decision-evidence eligible." in content
    assert "This is not an incomplete execution" in content
    assert "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS" in content


def test_report_renders_per_geography_scores_and_prior_aware_unassessed_parameter(tmp_path) -> None:
    _seed_complete_evidence(tmp_path)
    geography_path = tmp_path / "geographic_validation_report.json"
    geography = json.loads(geography_path.read_text(encoding="utf-8"))
    geography["transportability_review"] = {
        "status": "completed",
        "source_workflow_run_id": 47529071237,
        "source_artifact_id": 15936536943,
        "source_artifact_sha256": "sha256:87ea3ff8a0d6012ce58cd32d0d23163b44c2a0b086bc7073ae3fb8bc2c039dfc",
        "panel_sha256": "3c89719240dfac038d58664285ffd68affbcaadef07f9d4c02c8dc485b007709",
        "split_seed": 2026,
        "training_geography_count": 32,
        "heldout_geography_count": 8,
        "per_geo_r_squared_min": -0.750522,
        "per_geo_r_squared_max": -0.025585,
        "per_geography": [
            {"geo": "Geo0", "r_squared": -0.376028, "wmape": 0.334001, "percentage_bias": 26.1843, "bias_direction": "overprediction"},
            {"geo": "Geo11", "r_squared": -0.698766, "wmape": 0.317087, "percentage_bias": 25.3903, "bias_direction": "overprediction"},
            {"geo": "Geo14", "r_squared": -0.025585, "wmape": 0.293291, "percentage_bias": 17.5819, "bias_direction": "overprediction"},
            {"geo": "Geo20", "r_squared": -0.392165, "wmape": 0.278013, "percentage_bias": 14.1045, "bias_direction": "overprediction"},
            {"geo": "Geo21", "r_squared": -0.750522, "wmape": 0.416194, "percentage_bias": 34.9825, "bias_direction": "overprediction"},
            {"geo": "Geo24", "r_squared": -0.267574, "wmape": 0.275579, "percentage_bias": 13.1006, "bias_direction": "overprediction"},
            {"geo": "Geo3", "r_squared": -0.535210, "wmape": 0.308081, "percentage_bias": 14.6341, "bias_direction": "overprediction"},
            {"geo": "Geo34", "r_squared": -0.260598, "wmape": 0.240605, "percentage_bias": 13.9095, "bias_direction": "overprediction"},
        ],
        "heldout_geo_pooled": {"r_squared": 0.550751, "wmape": 0.304305},
        "heldout_national_weekly": {"r_squared": -2.661479, "wmape": 0.204610},
        "level_bias": {"percentage_bias": 20.0925},
        "naive_same_week_population_rate_baseline": {"wmape": 0.277978},
        "covariate_support": {"flagged_feature_count": 31},
        "posterior_predictive_intervals": "NOT_ASSESSED",
        "geography_cluster_bootstrap": {},
        "interpretation_boundary": "Supplementary post-fit simulated-panel evidence only.",
        "decision_use_status": "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS",
    }
    _write_json(geography_path, geography)
    rhat_rows = [
        *(f"slope_m[{index}],not_applicable_deterministic_prior,True" for index in range(5)),
        "slope_om[0],not_applicable_deterministic_prior,True",
        "tau_g[Geo10],undefined,False",
    ]
    _write_csv(
        tmp_path / "rhat_by_parameter.csv",
        "parameter,rhat_status,deterministic_prior\n" + "\n".join(rhat_rows) + "\n",
    )

    content = generate_stakeholder_report(tmp_path).read_text(encoding="utf-8")

    assert "Geo0" in content and "Geo34" in content
    assert "Held-out geography" in content
    assert "32 training / 8 held out over 156 weeks" in content
    assert "6 deterministic-prior scalar parameters are NOT_APPLICABLE" in content
    assert "tau_g[Geo10]" in content
    assert "optional primary/native geo_level_metrics.csv export was not supplied" in content.lower()
    assert "geo_level_metrics.csv is missing, empty or unreadable" not in content
    assert "Portfolio/software status" in content
    assert "COMPLETE (release candidate; not yet tagged)" in content
