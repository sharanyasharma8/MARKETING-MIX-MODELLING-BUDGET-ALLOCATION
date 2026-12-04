"""Self-contained stakeholder reporting from saved MMM evidence artifacts."""

from __future__ import annotations

import argparse
import csv
import html
import json
import math
from pathlib import Path
from typing import Any

from mmm_decision_lab.governance import assess_run

CAMPAIGN_USE_POLICY = "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS"

CORE_FILES = (
    "run_manifest.json", "data_profile.json", "data_quality.json",
    "baseline_metrics.json", "model_health.json", "posterior_diagnostics.json",
    "baseline_predictions.csv", "predictive_accuracy.csv", "channel_summary.csv",
    "budget_nonoptimized.csv", "budget_optimized.csv",
)
REVIEW_FILES = (
    "review_pipeline.json", "model_diagnostics_review.json",
    "geographic_validation_report.json", "identifiability_assessment.json",
    "sensitivity_run_manifest.json", "scenario_statuses.json",
    "falsification_results.json", "allocation_assessment.json",
    "calibration_readiness.json", "governance_assessment.json",
)


def _json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _json_any(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _fmt(value: Any) -> str:
    if value is None:
        return "Unavailable"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return f"{value:,.6g}" if math.isfinite(value) else "Unavailable"
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, (dict, list)):
        try:
            return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, default=str)
        except (TypeError, ValueError):
            return str(value)
    return str(value)


def _e(value: Any) -> str:
    return html.escape(_fmt(value), quote=True)


def _read_csv(path: Path, limit: int = 25) -> tuple[list[str], list[list[str]], bool]:
    if not path.is_file():
        return [], [], False
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            headers = next(reader, [])
            rows = []
            truncated = False
            for index, row in enumerate(reader):
                if index >= limit:
                    truncated = True
                    break
                rows.append(row)
            return headers, rows, truncated
    except (OSError, csv.Error):
        return [], [], False


def _table(headers: list[str], rows: list[list[Any]], empty: str = "No artifact available.") -> str:
    if not headers:
        return '<p class="empty">' + _e(empty) + "</p>"
    head = "".join("<th>" + html.escape(str(item), quote=True) + "</th>" for item in headers)
    body = "".join(
        "<tr>" + "".join("<td>" + _e(value) + "</td>" for value in row) + "</tr>"
        for row in rows
    )
    if not rows:
        body = '<tr><td colspan="' + str(len(headers)) + '">' + _e(empty) + "</td></tr>"
    return '<div class="table-wrap"><table><thead><tr>' + head + "</tr></thead><tbody>" + body + "</tbody></table></div>"


def _dict_table(values: dict[str, Any], empty: str = "No artifact available.") -> str:
    if not values:
        return '<p class="empty">' + _e(empty) + "</p>"
    return _table(["Field", "Recorded value"], [[key, value] for key, value in values.items()])


def _cards(values: list[tuple[str, Any, str]]) -> str:
    result = ['<div class="metric-grid">']
    for label, value, note in values:
        result.append(
            '<div class="metric-card"><div class="metric-label">'
            + html.escape(label, quote=True)
            + '</div><div class="metric-value">'
            + _e(value)
            + '</div><div class="metric-note">'
            + html.escape(note, quote=True)
            + "</div></div>"
        )
    result.append("</div>")
    return "".join(result)


def _section(title: str, section_id: str, content: str) -> str:
    return '<section id="' + html.escape(section_id, quote=True) + '"><h2>' + html.escape(title, quote=True) + "</h2>" + content + "</section>"


def _csv_section(root: Path, filename: str, title: str, limit: int = 25) -> str:
    headers, rows, truncated = _read_csv(root / filename, limit)
    result = "<h3>" + html.escape(title, quote=True) + "</h3>" + _table(
        headers, rows, filename + " is not available."
    )
    if truncated:
        result += '<p class="note">Showing the first ' + str(limit) + " rows.</p>"
    return result


def _records_table(records: Any, fields: list[tuple[str, str]], empty: str) -> str:
    if not isinstance(records, list):
        return '<p class="empty">' + _e(empty) + "</p>"
    rows = [
        [item.get(key) for _, key in fields]
        for item in records if isinstance(item, dict)
    ]
    return _table([label for label, _ in fields], rows, empty)


def _sensitivity(root: Path, manifest: dict[str, Any], fallback: Any) -> str:
    records = manifest.get("scenario_statuses")
    if not isinstance(records, list):
        if isinstance(fallback, list):
            records = fallback
        elif isinstance(fallback, dict):
            records = fallback.get("scenario_statuses", fallback.get("scenarios", []))
        else:
            records = []
    records = [item for item in records if isinstance(item, dict)] if isinstance(records, list) else []
    statuses = [str(item.get("status", "NOT_RUN")).upper() for item in records]
    complete = sum(status == "COMPLETE" for status in statuses)
    partial = sum(status == "PARTIAL" for status in statuses)
    failed = sum(status in {"FAILED", "FAIL", "CANCELLED", "TIMED_OUT"} for status in statuses)
    not_run = sum(status in {"NOT_RUN", "NOT STARTED"} for status in statuses)
    eligible = sum(item.get("decision_evidence_eligible") is True for item in records)
    expected = manifest.get("scenario_count", len(records) or "Unavailable")
    lineage = manifest.get("sensitivity_cross_run_lineage")
    if not isinstance(lineage, dict):
        lineage = manifest.get("cross_workstream_lineage")
    if not isinstance(lineage, dict):
        lineage = {}
    content = _cards([
        ("Scenarios recorded", str(len(records)) + " / " + str(expected), "Scenario-level records"),
        ("Complete", complete, "Terminal COMPLETE status only"),
        ("Partial", partial, "Not treated as completed fits"),
        ("Failed / not run", str(failed) + " / " + str(not_run), "Recorded terminal states"),
        ("Evidence eligible", str(eligible) + " / " + str(expected), "Explicit eligibility flag only"),
        ("Lineage", lineage.get("status", "Unavailable"), "Recorded cross-run disposition"),
    ])
    content += "<h3>Scenario dispositions</h3>" + _records_table(records, [
        ("Scenario", "scenario_id"), ("Status", "status"), ("Run ID", "run_id"),
        ("Attempt", "run_attempt"), ("Health", "health_status"),
        ("Max R-hat", "max_rhat"), ("Minimum bulk ESS", "bulk_ess_min"),
        ("Divergences", "divergences"), ("Eligible", "decision_evidence_eligible"),
        ("Terminal reason", "reason"),
    ], "No scenario-level sensitivity records are available.")
    content += "<h3>Lineage record</h3>" + _dict_table({
        "Status": lineage.get("status"),
        "Message": lineage.get("message"),
        "Scenario manifests found": lineage.get("scenario_run_manifests_found"),
        "Analysis code commits": lineage.get("analysis_code_commits"),
        "Panel hashes": lineage.get("canonical_panel_hashes"),
    })
    content += _csv_section(root, "sensitivity_roi_mroi.csv", "Sensitivity ROI and mROI")
    content += _csv_section(root, "sensitivity_allocations.csv", "Sensitivity allocations")
    content += _csv_section(root, "sensitivity_predictive_accuracy.csv", "Sensitivity predictive metrics")
    content += _csv_section(root, "sensitivity_ranking_stability.csv", "Sensitivity ranking stability")
    content += '<p class="note">No stability conclusion is made by this renderer. It displays the scenario, eligibility and lineage dispositions recorded in the supplied evidence.</p>'
    return content


def _falsification(payload: dict[str, Any]) -> str:
    lead = payload.get("future_media_lead_test")
    lead = lead if isinstance(lead, dict) else {}
    joint = lead.get("joint_test_all_leads")
    joint = joint if isinstance(joint, dict) else {}
    placebo = payload.get("temporal_circular_shift_placebo")
    placebo = placebo if isinstance(placebo, dict) else {}
    comparison = payload.get("primary_model_comparison")
    comparison = comparison if isinstance(comparison, dict) else {}
    content = _cards([
        ("Diagnostic status", payload.get("overall_status", payload.get("diagnostic_status")), "Recorded falsification status"),
        ("Future-media joint p-value", joint.get("p_value"), "Lead-test diagnostic"),
        ("Circular-shift empirical p", placebo.get("empirical_upper_tail_probability"), "Placebo diagnostic"),
        ("Completed replications", str(placebo.get("replications_completed", "Unavailable")) + " / " + str(placebo.get("replications_requested", "Unavailable")), "Completed / requested"),
    ])
    channel_tests = lead.get("channel_joint_tests")
    rows = [
        [name, item.get("statistic"), item.get("df"), item.get("p_value")]
        for name, item in channel_tests.items() if isinstance(item, dict)
    ] if isinstance(channel_tests, dict) else []
    content += "<h3>Future-media lead tests</h3>" + _table(
        ["Channel", "Wald statistic", "df", "p-value"], rows,
        "Channel-level future-media tests are unavailable."
    )
    content += "<h3>Circular-shift placebo</h3>" + _dict_table({
        "Status": placebo.get("status"),
        "Observed partial R-squared": placebo.get("observed_partial_r_squared"),
        "Placebo 95th percentile": placebo.get("placebo_95th_percentile"),
        "Replications completed": placebo.get("replications_completed"),
        "Seed": placebo.get("seed"),
        "Method": placebo.get("method"),
    })
    content += "<h3>Primary-model lineage</h3>" + _dict_table({
        "Status": comparison.get("status"),
        "Message": comparison.get("message"),
        "Mismatches": comparison.get("mismatches"),
    })
    content += '<p class="note">A lead-test warning is a potential falsification signal. A non-significant placebo does not prove causal validity, and neither diagnostic replaces experiment evidence.</p>'
    return content


def _geo(payload: dict[str, Any]) -> str:
    predictive = payload.get("predictive_accuracy")
    predictive = predictive if isinstance(predictive, dict) else {}
    metrics = predictive.get("metrics")
    metrics = metrics if isinstance(metrics, dict) else {}
    rows = []
    for metric in ("R_Squared", "MAPE", "wMAPE"):
        item = metrics.get(metric)
        item = item if isinstance(item, dict) else {}
        by_scale = item.get("by_geo_granularity")
        by_scale = by_scale if isinstance(by_scale, dict) else {}
        for scale in ("geo", "national"):
            value = by_scale.get(scale)
            value = value if isinstance(value, dict) else {}
            rows.append([metric, scale, value.get("training"), value.get("heldout"), value.get("heldout_minus_training")])
    convergence = payload.get("numeric_convergence")
    convergence = convergence if isinstance(convergence, dict) else {}
    rhat = convergence.get("r_hat")
    rhat = rhat if isinstance(rhat, dict) else {}
    ess = convergence.get("bulk_ess")
    ess = ess if isinstance(ess, dict) else {}
    divergences = convergence.get("divergences")
    divergences = divergences if isinstance(divergences, dict) else {}
    return (
        _cards([
            ("Assessment type", payload.get("assessment_type"), "Separate geographic split"),
            ("Training geographies", (payload.get("training_geographies") or {}).get("count"), "Recorded split"),
            ("Held-out geographies", (payload.get("heldout_geographies") or {}).get("count"), "Recorded split"),
            ("Predictive status", predictive.get("status"), "Recorded assessment"),
        ])
        + "<h3>Predictive metrics</h3>"
        + _table(["Metric", "Aggregation", "Training", "Held out", "Change"], rows, "Geographic metrics are unavailable.")
        + "<h3>Sampler diagnostics</h3>"
        + _dict_table({
            "Status": convergence.get("status"),
            "Parameters": convergence.get("parameter_count"),
            "Maximum R-hat": rhat.get("maximum"),
            "R-hat above 1.01": rhat.get("count_above_1_01"),
            "Minimum bulk ESS": ess.get("minimum"),
            "Divergences": divergences.get("count"),
            "Divergence fraction": divergences.get("fraction"),
            "Interpretation boundary": payload.get("interpretation_boundary"),
        })
        + '<p class="note">Geographic holdout is a within-panel predictive assessment. It does not establish unseen-market transportability or causal validity.</p>'
    )


def _roi(diagnostics: dict[str, Any]) -> str:
    review = diagnostics.get("channel_review")
    review = review if isinstance(review, dict) else {}
    rows = []
    channels = review.get("channels")
    if isinstance(channels, list):
        for item in channels:
            if not isinstance(item, dict):
                continue
            roi = item.get("roi") if isinstance(item.get("roi"), dict) else {}
            mroi = item.get("mroi") if isinstance(item.get("mroi"), dict) else {}
            rows.append([
                item.get("channel"), roi.get("posterior_mean"), roi.get("posterior_ci90_low"),
                roi.get("posterior_ci90_high"), roi.get("ci_width_to_abs_mean"),
                mroi.get("posterior_mean"), mroi.get("posterior_ci90_low"),
                mroi.get("posterior_ci90_high"), mroi.get("ci_width_to_abs_mean"),
            ])
    return _dict_table({
        "Review status": review.get("status"),
        "Paid-channel count": review.get("paid_channel_count"),
        "Rankings meaningfully distinguishable": review.get("rankings_meaningfully_distinguishable"),
        "Common ROI interval intersection": review.get("all_paid_roi_common_intersection"),
        "Common mROI interval intersection": review.get("all_paid_mroi_common_intersection"),
        "Interpretation": review.get("interpretation"),
    }) + _table([
        "Channel", "ROI mean", "ROI 90% low", "ROI 90% high", "ROI width / |mean|",
        "mROI mean", "mROI 90% low", "mROI 90% high", "mROI width / |mean|",
    ], rows, "Independent posterior ROI and mROI intervals are unavailable.") + (
        '<p class="note">ROI and mROI are model-dependent posterior summaries. Wide or overlapping intervals limit ranking claims; baseline posterior intervals are not optimized-allocation uncertainty.</p>'
    )


def _allocation(payload: dict[str, Any], root: Path) -> str:
    budget = payload.get("budget_check")
    budget = budget if isinstance(budget, dict) else {}
    rows = []
    channels = payload.get("channels")
    if isinstance(channels, list):
        for item in channels:
            if not isinstance(item, dict):
                continue
            metrics = item.get("meridian_metrics")
            metrics = metrics if isinstance(metrics, dict) else {}
            base = metrics.get("nonoptimized")
            base = base if isinstance(base, dict) else {}
            opt = metrics.get("optimized")
            opt = opt if isinstance(opt, dict) else {}
            rows.append([
                item.get("channel"), item.get("historical_spend"), item.get("optimized_spend"),
                item.get("spend_change_pct"), base.get("roi"), opt.get("roi"),
                base.get("mroi"), opt.get("mroi"), item.get("extrapolation_flag"),
            ])
    warnings = payload.get("warnings")
    warning_rows = [
        [item.get("channel"), item.get("metric"),
         (item.get("observed_value") or {}).get("width_to_abs_mean"), item.get("reason")]
        for item in warnings if isinstance(item, dict)
    ] if isinstance(warnings, list) else []
    content = _cards([
        ("Assessment", payload.get("assessment_status"), "Independent allocation review"),
        ("Historical total", budget.get("historical_total"), "Source spend units; no currency assigned"),
        ("Optimized total", budget.get("optimized_total"), "Source spend units; no currency assigned"),
        ("Budget within tolerance", budget.get("within_tolerance"), "Recorded reconciliation check"),
        ("Uncertainty warnings", len(warnings) if isinstance(warnings, list) else "Unavailable", "Not an approval"),
    ])
    content += _table([
        "Channel", "Historical spend", "Optimized spend", "Spend change (%)",
        "Baseline ROI", "Optimized ROI", "Baseline mROI", "Optimized mROI", "Support flag",
    ], rows, "Independent channel allocation evidence is unavailable.")
    content += "<h3>Uncertainty warnings</h3>" + _table(
        ["Channel", "Metric", "Width / |mean|", "Reason"], warning_rows,
        "No allocation uncertainty warnings were recorded."
    )
    content += _csv_section(root, "budget_nonoptimized.csv", "Historical allocation export")
    content += _csv_section(root, "budget_optimized.csv", "Optimized scenario export")
    content += '<p class="note">Allocation values use source spend units. No currency assigned by this report. Optimized allocation is a model-conditional scenario, not a campaign recommendation or approval.</p>'
    return content


def generate_stakeholder_report(
    artifact_dir: str | Path,
    output_path: str | Path | None = None,
) -> Path:
    """Render the sixteen stakeholder sections from one coherent evidence directory."""
    root = Path(artifact_dir)
    root.mkdir(parents=True, exist_ok=True)
    target = Path(output_path) if output_path else root / "stakeholder_report.html"
    target.parent.mkdir(parents=True, exist_ok=True)

    manifest = _json(root / "run_manifest.json")
    profile = _json(root / "data_profile.json")
    quality = _json(root / "data_quality.json")
    baseline = _json(root / "baseline_metrics.json")
    health = _json(root / "model_health.json")
    posterior = _json(root / "posterior_diagnostics.json")
    governance = _json(root / "governance_assessment.json")
    if not governance:
        governance = assess_run(root, write_outputs=False)
    pipeline = _json(root / "review_pipeline.json")
    diagnostics = _json(root / "model_diagnostics_review.json")
    geo = _json(root / "geographic_validation_report.json")
    ident = _json(root / "identifiability_assessment.json")
    sensitivity = _json(root / "sensitivity_run_manifest.json")
    scenarios = _json_any(root / "scenario_statuses.json")
    falsification = _json(root / "falsification_results.json")
    allocation = _json(root / "allocation_assessment.json")
    calibration = _json(root / "calibration_readiness.json")

    meridian = manifest.get("meridian")
    meridian = meridian if isinstance(meridian, dict) else {}
    paid_channels = profile.get("paid_channels")
    if not isinstance(paid_channels, list):
        paid_channels = []
    channel_rows = [
        [item.get("channel"), item.get("spend_share_pct"),
         item.get("zero_spend_observation_pct"), item.get("weekly_spend_coefficient_of_variation")]
        for item in paid_channels if isinstance(item, dict)
    ]
    quality_checks = quality.get("checks")
    quality_checks = quality_checks if isinstance(quality_checks, dict) else {}
    governance_gates = governance.get("gates")
    governance_gates = governance_gates if isinstance(governance_gates, list) else []
    findings = governance.get("findings")
    findings = findings if isinstance(findings, list) else []
    stages = pipeline.get("stages")
    stages = stages if isinstance(stages, list) else []
    finding_counts = governance.get("finding_counts")
    finding_counts = finding_counts if isinstance(finding_counts, dict) else {}
    warning_stage_count = sum(
        str(item.get("status", "")).upper() in {"WARNING", "BLOCKED", "FAILED", "NOT_ASSESSED"}
        for item in stages if isinstance(item, dict)
    )
    readiness = governance.get("technical_readiness", "REVIEW_REQUIRED")
    review_status = pipeline.get("overall_status", "NOT_RUN")
    source_decision_status = governance.get("decision_use_status", "Unavailable")
    model_disposition = diagnostics.get("disposition", "Unavailable")

    missing = [
        name for name in CORE_FILES + REVIEW_FILES if not (root / name).is_file()
    ]
    missing_html = _table(
        ["Missing artifact"], [[name] for name in missing],
        "All listed core and optional artifact files are present."
    )

    executive = _cards([
        ("Integrated review", review_status, "Recorded review pipeline status"),
        ("Technical readiness", readiness, "Governance evidence assessment"),
        ("Campaign-use status", CAMPAIGN_USE_POLICY, "Reporting policy; approval is not granted"),
        ("Sensitivity scenarios", str(sensitivity.get("completed_scenarios", "Unavailable")) + " / " + str(sensitivity.get("scenario_count", "Unavailable")), "Completed count from saved manifest"),
        ("Experiment readiness", calibration.get("status", "Unavailable"), "Recorded experimental evidence state"),
        ("Warning / blocked stages", warning_stage_count, "Count of recorded warning-level stages"),
    ]) + (
        "<p>This is a report of saved evidence, not a successful-model claim. "
        "HTML generation success only confirms that the report was written.</p>"
    )

    dataset = _cards([
        ("Observations", profile.get("rows", manifest.get("dataset_rows")), "Recorded panel rows"),
        ("Geographies", profile.get("geographies"), "Recorded geography count"),
        ("Weekly periods", profile.get("weeks"), "Recorded weekly periods"),
        ("Observation window", str(profile.get("start_date", "Unavailable")) + " to " + str(profile.get("end_date", "Unavailable")), "Recorded panel dates"),
    ]) + _dict_table({
        "Dataset URL": manifest.get("dataset_url"),
        "Immutable source commit": manifest.get("dataset_source_commit"),
        "Source Git blob SHA-1": manifest.get("dataset_git_blob_sha1"),
        "Canonical panel SHA-256": manifest.get("canonical_panel_sha256", sensitivity.get("panel_sha256")),
        "Package version": manifest.get("package_version"),
    }) + "<h3>Paid-channel profile</h3>" + _table(
        ["Channel", "Spend share (%)", "Zero-spend observations (%)", "Weekly spend CV"],
        channel_rows, "Paid-channel profile is unavailable."
    )

    quality_content = _table(
        ["Data-quality check", "Recorded result"],
        [[key, value] for key, value in quality_checks.items()],
        "Data-quality checks are unavailable."
    ) + _dict_table({
        key: quality.get(key)
        for key in ("missing_values", "duplicate_geo_weeks", "non_weekly_gaps", "sql_engine", "warnings")
    })

    ols = _cards([
        ("R-squared", baseline.get("r_squared"), "OLS chronological holdout benchmark"),
        ("MAE", baseline.get("mae"), "Outcome/source units; no currency inferred"),
        ("RMSE", baseline.get("rmse"), "Outcome/source units; no currency inferred"),
        ("MAPE (%)", baseline.get("mape_pct"), "Percentage prediction error"),
        ("wMAPE (%)", baseline.get("wmape_pct"), "Weighted percentage prediction error"),
    ]) + _dict_table({
        "Training rows": baseline.get("train_rows"),
        "Holdout rows": baseline.get("test_rows"),
        "Holdout weeks": baseline.get("holdout_weeks"),
        "Training end": baseline.get("train_end"),
        "Holdout start": baseline.get("test_start"),
    }) + '<p class="note">OLS metrics are predictive benchmark measures, not causal media-effect estimates. Error values remain in source outcome units.</p>' + _csv_section(
        root, "baseline_predictions.csv", "Recorded holdout predictions"
    )

    methodology = _dict_table({
        "Framework": meridian.get("framework"),
        "Framework version": meridian.get("framework_version"),
        "Profile": meridian.get("profile"),
        "Decision-grade sampling marker": meridian.get("decision_grade_sampling_profile"),
        "Chains": meridian.get("chains"),
        "Adapt iterations per chain": meridian.get("adapt_draws_per_chain"),
        "Burn-in iterations per chain": meridian.get("burnin_draws_per_chain"),
        "Retained draws per chain": meridian.get("kept_draws_per_chain"),
        "Prior draws": meridian.get("prior_draws"),
        "Seed": meridian.get("seed"),
        "Adstock": meridian.get("adstock"),
        "Maximum lag (weeks)": meridian.get("max_lag_weeks"),
        "Saturation": meridian.get("saturation"),
        "Prior type": meridian.get("media_prior_type"),
        "Training end": meridian.get("training_end"),
        "Holdout start": meridian.get("holdout_start"),
        "Holdout end": meridian.get("holdout_end"),
        "Holdout KPI excluded from likelihood": meridian.get("holdout_kpi_excluded_from_likelihood"),
        "Optimization end": meridian.get("optimization_end"),
        "Spend bounds relative to historical allocation": meridian.get("spend_bounds_relative_to_historical_channel_allocation"),
    }) + '<p class="note">Bayesian estimates depend on the chosen data, specification, priors and posterior exploration. They are model-dependent and are not experimental estimates.</p>'

    posterior_review = diagnostics.get("posterior_review")
    posterior_review = posterior_review if isinstance(posterior_review, dict) else {}
    health_checks = health.get("checks_status")
    health_checks = health_checks if isinstance(health_checks, dict) else {}
    health_content = _cards([
        ("Native health", health.get("overall_status", meridian.get("health_status")), "ModelReviewer status"),
        ("Native health score", health.get("health_score", meridian.get("health_score")), "Recorded score"),
        ("Maximum R-hat", posterior.get("max_r_hat"), "Recorded split R-hat"),
        ("Parameters with R-hat > 1.01", posterior.get("parameters_r_hat_over_1_01"), "Recorded parameter count"),
        ("Minimum bulk ESS", posterior_review.get("min_ess_bulk"), "Independent posterior review"),
        ("Divergences", posterior.get("divergence_count"), "Recorded divergence count"),
    ]) + "<h3>Native health checks</h3>" + _table(
        ["Check", "Status"], [[key, value] for key, value in health_checks.items()],
        "Native model-health checks are unavailable."
    ) + "<h3>Independent posterior review</h3>" + _dict_table(posterior_review) + _csv_section(
        root, "rhat_by_parameter.csv", "R-hat by parameter"
    ) + '<p class="note">Native health PASS does not override independent convergence warnings, low effective sample size, divergences or predictive weaknesses.</p>'

    predictive = diagnostics.get("predictive_review")
    predictive = predictive if isinstance(predictive, dict) else {}
    national_train = predictive.get("meridian_national_train")
    national_train = national_train if isinstance(national_train, dict) else {}
    national_test = predictive.get("meridian_national_test")
    national_test = national_test if isinstance(national_test, dict) else {}
    geo_test = predictive.get("meridian_geo_test")
    geo_test = geo_test if isinstance(geo_test, dict) else {}
    ols_test = predictive.get("ols_national_test")
    ols_test = ols_test if isinstance(ols_test, dict) else {}
    temporal_rows = [
        ["Meridian", "National", "Training", national_train.get("r_squared"), national_train.get("mape_pct"), national_train.get("wmape_pct")],
        ["Meridian", "National", "Holdout", national_test.get("r_squared"), national_test.get("mape_pct"), national_test.get("wmape_pct")],
        ["Meridian", "Geo-week", "Holdout", geo_test.get("r_squared"), geo_test.get("mape_pct"), geo_test.get("wmape_pct")],
        ["OLS", "National", "Holdout", ols_test.get("r_squared"), ols_test.get("mape_pct"), ols_test.get("wmape_pct")],
    ]
    temporal = _cards([
        ("Holdout window", str(predictive.get("holdout_start", "Unavailable")) + " to " + str(predictive.get("holdout_end", "Unavailable")), "Recorded primary temporal holdout"),
        ("Holdout weeks", predictive.get("holdout_weeks"), "Recorded test window"),
        ("National holdout R-squared", national_test.get("r_squared"), "National aggregation"),
        ("Holdout weeks overpredicted", predictive.get("weeks_overpredicted"), "Recorded weekly residual summary"),
        ("Bias (% of actual mean)", predictive.get("bias_pct_of_actual_mean"), "National holdout"),
    ]) + _table(
        ["Model", "Aggregation", "Period", "R-squared", "MAPE (%)", "wMAPE (%)"],
        temporal_rows, "Temporal predictive metrics are unavailable."
    ) + _dict_table({
        "National holdout MAE": national_test.get("mae"),
        "National holdout RMSE": national_test.get("rmse"),
        "Mean bias": predictive.get("mean_bias"),
        "Bias share of squared error (%)": predictive.get("bias_component_share_of_sse_pct"),
        "Geo error attribution": predictive.get("geo_error_attribution"),
    }) + '<p class="note">National and geo-week metrics have different aggregation levels. OLS revenue-scale comparisons, where supplied, use their stated transformation and do not constitute a separately trained revenue forecast.</p>' + _csv_section(
        root, "predictive_accuracy.csv", "Recorded predictive accuracy export"
    )

    ident_scope = ident.get("scope")
    ident_scope = ident_scope if isinstance(ident_scope, dict) else {}
    ident_warnings = ident.get("warnings")
    ident_warnings = ident_warnings if isinstance(ident_warnings, list) else []
    identifiability = _cards([
        ("Assessment", ident.get("status"), "Independent training-period design review"),
        ("Training rows", ident_scope.get("training_rows"), "Holdout excluded"),
        ("Geographies", ident_scope.get("geographies"), "Recorded design scope"),
        ("Errors", len(ident.get("errors", [])) if isinstance(ident.get("errors"), list) else "Unavailable", "Recorded errors"),
        ("Warnings", len(ident_warnings), "Recorded warnings"),
    ]) + "<h3>Channel support summary</h3>" + _records_table(
        ident.get("channel_support_summary"),
        [("Channel", "channel"), ("Classification", "support_classification"), ("Flags", "support_flags")],
        "Channel support classifications are unavailable."
    ) + _csv_section(root, "channel_identifiability.csv", "Channel identifiability") + _csv_section(
        root, "media_design_diagnostics.csv", "Media design diagnostics"
    ) + "<h3>Warnings</h3>" + _table(
        ["Recorded warning"], [[item] for item in ident_warnings],
        "No identifiability warnings were recorded."
    )

    roi = _roi(diagnostics)
    sensitivity_html = _sensitivity(root, sensitivity, scenarios)
    falsification_html = _falsification(falsification) + _csv_section(
        root, "falsification_lead_tests.csv", "Recorded lead-test regression output"
    )
    allocation_html = _allocation(allocation, root)

    calibration_content = _dict_table({
        "Status": calibration.get("status"),
        "Experiment count": calibration.get("experiment_count"),
        "Ready for calibration": calibration.get("ready_for_calibration"),
        "Experimental calibration claimed": calibration.get("experimental_calibration_claimed"),
        "Summary": calibration.get("summary"),
    }) + '<p class="note">Synthetic test fixtures are not randomized lift-test evidence. An empty experiment intake is not evidence of calibration.</p>'

    governance = _cards([
        ("Technical readiness", readiness, "Recorded governance field"),
        ("Critical findings", finding_counts.get("CRITICAL"), "Recorded severity count"),
        ("High findings", finding_counts.get("HIGH"), "Recorded severity count"),
        ("Moderate findings", finding_counts.get("MODERATE"), "Recorded severity count"),
    ]) + "<h3>Governance gates</h3>" + _records_table(
        governance_gates,
        [("Gate", "name"), ("Status", "status"), ("Summary", "summary")],
        "Governance gates are unavailable."
    ) + "<h3>Findings register</h3>" + _records_table(
        findings,
        [("ID", "id"), ("Severity", "severity"), ("Category", "category"),
         ("Finding", "title"), ("Evidence", "evidence"), ("Impact", "impact"),
         ("Recommendation", "recommendation"), ("Status", "status")],
        "No governance findings are available."
    ) + _csv_section(root, "governance_findings.csv", "Governance findings export")

    final_disposition = _cards([
        ("Integrated review", review_status, "Recorded pipeline status"),
        ("Independent model disposition", model_disposition, "Recorded diagnostics decision"),
        ("Technical readiness", readiness, "Recorded governance field"),
        ("Campaign-use policy", CAMPAIGN_USE_POLICY, "This report never grants approval"),
        ("Source governance decision-use field", source_decision_status, "Displayed for audit only; not an approval from this report"),
        ("Falsification status", falsification.get("overall_status", falsification.get("diagnostic_status")), "Recorded diagnostic status"),
    ]) + "<h3>Integrated review pipeline — workstream dispositions</h3>" + _records_table(
        stages,
        [("Stage", "name"), ("Status", "status"), ("Summary", "summary"),
         ("Warnings", "warnings"), ("Errors", "errors")],
        "Integrated review stages are unavailable."
    ) + "<h3>Missing evidence</h3>" + missing_html + "<h3>Recorded limitations</h3>" + _table(
        ["Limitation"], [[item] for item in pipeline.get("limitations", [])] if isinstance(pipeline.get("limitations"), list) else [],
        "No integrated-review limitation list is available."
    ) + (
        '<p class="warning"><strong>Use restriction.</strong> The source panel is simulated. '
        'Do not use this report or its model estimates to set a real campaign budget, claim causal ROI, '
        'or interpret technical PASS as campaign-use approval.</p>'
    )

    sections = [
        _section("Executive summary", "executive-summary", executive),
        _section("Dataset and provenance", "dataset-provenance", dataset),
        _section("Data quality", "data-quality", quality_content),
        _section("OLS benchmark", "ols-benchmark", ols),
        _section("Bayesian modelling methodology", "bayesian-methodology", methodology),
        _section("Model health and convergence", "model-health-convergence", health_content),
        _section("Temporal predictive validation", "temporal-predictive-validation", temporal),
        _section("Geographic validation", "geographic-validation", _geo(geo)),
        _section("Channel identifiability", "channel-identifiability", identifiability),
        _section("Sensitivity results", "sensitivity-results", sensitivity_html),
        _section("Causal falsification", "causal-falsification", falsification_html),
        _section("ROI and mROI uncertainty", "roi-mroi-uncertainty", roi),
        _section("Budget allocation assessment", "budget-allocation-assessment", allocation_html),
        _section("Experiment readiness", "experiment-readiness", calibration_content),
        _section("Governance findings", "governance-findings", governance),
        _section("Final disposition", "final-disposition", final_disposition),
    ]

    document = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="generator" content="MMM Decision Lab stakeholder reporting">
<title>MMM Decision Lab — Stakeholder Report</title>
<style>
:root{color-scheme:light;--ink:#182230;--muted:#5b6675;--line:#dce2e9;--paper:#f5f7fa;--navy:#142b47}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1240px;margin:0 auto;padding:32px 24px 64px}header{padding:30px;border-radius:16px;background:var(--navy);color:#fff;margin-bottom:18px}
header h1{font-size:clamp(28px,4vw,42px);line-height:1.15;margin:0 0 10px}header p{margin:0;color:#d7e3f0;max-width:900px}
section{background:#fff;border:1px solid var(--line);border-radius:14px;padding:22px;margin:16px 0;min-width:0}
h2{font-size:21px;line-height:1.3;margin:0 0 14px}h3{font-size:16px;line-height:1.4;margin:20px 0 8px}p{margin:8px 0 12px}
.metric-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:12px;margin:12px 0}
.metric-card{min-width:0;border:1px solid var(--line);border-radius:10px;padding:13px;background:#fff}
.metric-label{color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.05em}
.metric-value{font-size:19px;font-weight:700;overflow-wrap:anywhere;margin-top:5px}.metric-note,.note,.empty{color:var(--muted);font-size:12px;overflow-wrap:anywhere}
.note{margin:8px 0 14px}.warning{padding:15px 17px;background:#fff5df;border:1px solid #ead7a5;border-radius:10px;margin:15px 0}
.table-wrap{overflow-x:auto;border:1px solid var(--line);border-radius:9px;margin:10px 0}
table{border-collapse:collapse;width:100%;font-size:12px;background:#fff}th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top;overflow-wrap:anywhere;max-width:440px}
th{background:#f0f3f7;font-weight:650}tr:last-child td{border-bottom:0}ul{padding-left:22px}footer{color:var(--muted);font-size:12px;margin-top:24px}
@media(max-width:680px){main{padding:12px 10px 36px}header,section{padding:16px}section{margin:10px 0}.metric-grid{grid-template-columns:repeat(auto-fit,minmax(145px,1fr))}.metric-value{font-size:16px}}
@media print{body{background:#fff}main{max-width:none;padding:0}section{break-inside:avoid;border-color:#bbb}header{background:#fff;color:#000;border:1px solid #bbb}header p{color:#333}}
</style>
</head>
<body><main>
<header><h1>MMM Decision Lab</h1><p>Marketing Mix Modelling and Budget Allocation — evidence-led stakeholder report</p></header>
""" + "\n".join(sections) + """
<footer>Generated from saved artifacts. Self-contained offline HTML; no frontend server, JavaScript, CDN, tracking or remote runtime dependency. This report is not an independent business approval.</footer>
</main></body></html>
"""
    target.write_text(document, encoding="utf-8")
    return target


def main() -> int:
    """Generate the stakeholder HTML report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, default=Path("artifacts"))
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    target = generate_stakeholder_report(args.artifacts, args.output)
    print(f"Stakeholder report written to {target}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
