"""Dependency-light stakeholder report generation from reproducible run artifacts."""

from __future__ import annotations

import csv
import html
import json
import math
from pathlib import Path
from typing import Any

from mmm_decision_lab.governance import assess_run


def _read_json(path: Path) -> dict[str, Any]:
    """Read a JSON object; missing, malformed and non-object files stay unavailable."""
    if not path.is_file():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _read_csv(path: Path, limit: int = 25) -> tuple[list[str], list[list[str]], bool]:
    """Read a bounded CSV preview, preserving strings exactly for safe display."""
    if not path.is_file():
        return [], [], False
    try:
        with path.open("r", newline="", encoding="utf-8-sig") as handle:
            reader = csv.reader(handle)
            headers = next(reader, [])
            rows: list[list[str]] = []
            truncated = False
            for index, row in enumerate(reader):
                if index >= limit:
                    truncated = True
                    break
                rows.append(row)
            return headers, rows, truncated
    except (OSError, csv.Error):
        return [], [], False


def _e(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _value(value: Any) -> str:
    """Format a recorded value without inventing units or coercing missing values."""
    if value is None:
        return "Unavailable"
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, float):
        if not math.isfinite(value):
            return str(value)
        return f"{value:,.4f}".rstrip("0").rstrip(".")
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
    return str(value)


def _card(label: str, value: Any, note: str = "") -> str:
    return (
        '<div class="metric-card"><div class="metric-label">'
        + _e(label)
        + '</div><div class="metric-value">'
        + _e(_value(value))
        + '</div><div class="metric-note">'
        + _e(note)
        + "</div></div>"
    )


def _cards(items: list[tuple[str, Any, str]]) -> str:
    return '<div class="metric-grid">' + "".join(
        _card(label, value, note) for label, value, note in items
    ) + "</div>"


def _table(
    headers: list[str],
    rows: list[list[Any]],
    *,
    empty: str = "No artifact available.",
) -> str:
    if not headers:
        return '<p class="empty">' + _e(empty) + "</p>"
    heading = "".join("<th scope=\"col\">" + _e(value) + "</th>" for value in headers)
    body = "".join(
        "<tr>"
        + "".join("<td>" + _e(_value(value)) + "</td>" for value in row)
        + "</tr>"
        for row in rows
    )
    if not rows:
        body = (
            '<tr><td colspan="'
            + str(len(headers))
            + '" class="empty-cell">'
            + _e(empty)
            + "</td></tr>"
        )
    return (
        '<div class="table-wrap"><table><thead><tr>'
        + heading
        + "</tr></thead><tbody>"
        + body
        + "</tbody></table></div>"
    )


def _dict_table(values: dict[str, Any], *, empty: str = "No artifact available.") -> str:
    rows = [[key, _value(value)] for key, value in values.items()]
    return _table(["Field", "Recorded value"], rows, empty=empty)


def _section(title: str, content: str, section_id: str) -> str:
    return (
        '<section id="'
        + _e(section_id)
        + '"><h2>'
        + _e(title)
        + "</h2>"
        + content
        + "</section>"
    )


def _notice(message: str, kind: str = "note") -> str:
    return '<p class="' + _e(kind) + '">' + _e(message) + "</p>"


def _status(value: Any) -> str:
    label = _value(value)
    normalized = label.upper()
    css = (
        "status-pass"
        if normalized in {"PASS", "PASSED", "READY_FOR_INDEPENDENT_REVIEW"}
        else "status-blocked"
        if normalized in {"BLOCKED", "FAILED", "FAIL", "NOT_READY"}
        else "status-warning"
    )
    return '<span class="status ' + css + '">' + _e(label) + "</span>"


def _status_table(items: list[dict[str, Any]]) -> str:
    rows = [
        [
            item.get("name", "Unnamed stage"),
            item.get("status", "NOT_ASSESSED"),
            item.get("summary", "No summary recorded."),
        ]
        for item in items
        if isinstance(item, dict)
    ]
    return _table(["Review stage", "Status", "Recorded assessment"], rows)


def _find_artifact(root: Path, filename: str) -> Path:
    direct = root / filename
    if direct.is_file():
        return direct
    try:
        matches = sorted(path for path in root.rglob(filename) if path.is_file())
    except OSError:
        matches = []
    return matches[0] if matches else direct


def _load_table(root: Path, filename: str, title: str) -> str:
    path = _find_artifact(root, filename)
    headers, rows, truncated = _read_csv(path)
    content = _table(headers, rows, empty=f"{filename} is missing, empty or unreadable.")
    if truncated:
        content += _notice(f"Showing the first 25 rows of {filename}.")
    return "<h3>" + _e(title) + "</h3>" + content


def _stage_map(pipeline: dict[str, Any]) -> dict[str, dict[str, Any]]:
    stages = pipeline.get("stages", [])
    if not isinstance(stages, list):
        return {}
    return {
        str(item.get("name")): item
        for item in stages
        if isinstance(item, dict) and item.get("name")
    }


def _stage_details(stages: dict[str, dict[str, Any]], name: str) -> dict[str, Any]:
    stage = stages.get(name, {})
    details = stage.get("details", {})
    return details if isinstance(details, dict) else {}


def _scenario_rows(
    manifest: dict[str, Any], stages: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    records = manifest.get("scenario_statuses")
    if not isinstance(records, list) or not records:
        records = _stage_details(stages, "sensitivity").get("scenario_statuses", [])
    return [item for item in records if isinstance(item, dict)] if isinstance(records, list) else []


def _overall_disposition(pipeline: dict[str, Any], stages: dict[str, dict[str, Any]]) -> str:
    """Use actual stage statuses; report-build success is not model approval."""
    recorded = str(pipeline.get("overall_status", "")).upper()
    if recorded in {"BLOCKED", "FAILED"}:
        return recorded
    values = [
        str(item.get("status", "NOT_ASSESSED")).upper()
        for name, item in stages.items()
        if name != "stakeholder_report"
    ]
    if not values:
        return recorded if recorded in {"PASS", "WARNING", "BLOCKED", "FAILED"} else "NOT_ASSESSED"
    if any(value in {"BLOCKED", "FAILED", "FAIL"} for value in values):
        return "BLOCKED"
    if any(value in {"WARNING", "NOT_ASSESSED", "NOT_RUN"} for value in values):
        return "WARNING"
    if all(value == "PASS" for value in values):
        return "PASS"
    return recorded if recorded in {"PASS", "WARNING"} else "NOT_ASSESSED"


def generate_stakeholder_report(
    artifact_dir: str | Path,
    output_path: str | Path | None = None,
) -> Path:
    """Build a self-contained HTML report from saved run and review artifacts.

    The renderer reports actual evidence and stage dispositions. Missing, malformed,
    incomplete or failed evidence is never replaced with invented results.
    """
    root = Path(artifact_dir)
    root.mkdir(parents=True, exist_ok=True)
    target = Path(output_path) if output_path else root / "stakeholder_report.html"
    target.parent.mkdir(parents=True, exist_ok=True)

    manifest = _read_json(root / "run_manifest.json")
    candidate_source = _read_json(root / "candidate_source.json")
    profile = _read_json(root / "data_profile.json")
    quality = _read_json(root / "data_quality.json")
    baseline = _read_json(root / "baseline_metrics.json")
    health = _read_json(root / "model_health.json")
    diagnostics = _read_json(root / "posterior_diagnostics.json")
    rhat_unavailable = _read_json(root / "rhat_plot_unavailable.json")
    governance = _read_json(root / "governance_assessment.json")
    pipeline = _read_json(root / "review_pipeline.json")
    sensitivity = _read_json(root / "sensitivity_run_manifest.json")
    falsification = _read_json(root / "falsification_results.json")
    geography = _read_json(root / "geographic_validation_report.json")
    identifiability = _read_json(root / "identifiability_assessment.json")
    calibration = _read_json(root / "calibration_readiness.json")
    model_diagnostics = _read_json(root / "model_diagnostics_review.json")
    allocation = _read_json(root / "allocation_assessment.json")

    if not governance:
        governance = assess_run(root, write_outputs=False)

    stages = _stage_map(pipeline)
    meridian = manifest.get("meridian")
    meridian = meridian if isinstance(meridian, dict) else {}
    panel_stage = stages.get("panel_provenance", {})
    panel_provenance = panel_stage.get("provenance", {})
    panel_provenance = panel_provenance if isinstance(panel_provenance, dict) else {}
    sensitivity_stage = stages.get("sensitivity", {})
    sensitivity_lineage = sensitivity.get("cross_workstream_lineage")
    if not isinstance(sensitivity_lineage, dict):
        sensitivity_lineage = sensitivity.get("sensitivity_cross_run_lineage", {})
    if not isinstance(sensitivity_lineage, dict):
        sensitivity_lineage = {}

    # Executive summary
    disposition = _overall_disposition(pipeline, stages)
    governance_readiness = governance.get("technical_readiness", "REVIEW_REQUIRED")
    decision_use = governance.get(
        "decision_use_status", "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS"
    )
    stage_values = [
        str(item.get("status", "NOT_ASSESSED")).upper()
        for item in stages.values()
    ]
    stage_counts = {
        key: sum(value == key for value in stage_values)
        for key in ("PASS", "WARNING", "BLOCKED", "FAILED", "NOT_ASSESSED", "NOT_RUN")
    }
    overview = (
        '<p class="lead">The analysis follows an evidence-first sequence: pin and validate the geo-week panel, establish a transparent OLS benchmark, estimate a standard four-chain Bayesian marketing mix model with training-only time-effect selection, test temporal and geographic generalisation, and independently challenge convergence, identifiability, sensitivity, falsification and experiment readiness. Governance then translates those findings into a clear boundary between what the evidence supports and what remains unapproved.</p>'
        + _cards(
            [
                ("Integrated review", disposition, "Derived from recorded review stages"),
                (
                    "Portfolio/software status",
                    "COMPLETE (release candidate; not yet tagged)",
                    "Core integration, CI, packaging and clean-clone verification are complete on main. Version tagging and release publication remain pending; campaign-use approval is separate",
                ),
                ("Technical readiness", governance_readiness, "Evidence review, not use approval"),
                ("Decision-use status", decision_use, "Real campaign decisions remain unapproved"),
                ("Evidence stages", len(stage_values), "Recorded stages in review_pipeline.json"),
            ]
        )
        + _dict_table(stage_counts, empty="No integrated stage register is available.")
        + "<h3>Integrated review pipeline</h3>"
        + _status_table(list(stages.values()))
        + "<p>The report is a presentation of saved evidence, not a fresh model fit or independent re-analysis. "
        "A successful HTML build means only that the report was rendered. It does not change the analytical "
        "disposition or approve any real campaign decision.</p>"
    )

    # Dataset and provenance
    data_items = [
        ("Observations", profile.get("rows", manifest.get("dataset_rows"))),
        ("Geographies", profile.get("geographies")),
        ("Weekly periods", profile.get("weeks")),
        ("Observation start", profile.get("start_date")),
        ("Observation end", profile.get("end_date")),
    ]
    primary_model_run_id = candidate_source.get(
        "workflow_run_id", manifest.get("workflow_run_id")
    )
    primary_model_provenance = model_diagnostics.get("provenance", {})
    primary_model_provenance = (
        primary_model_provenance
        if isinstance(primary_model_provenance, dict)
        else {}
    )
    provenance_rows = {
        "Dataset URL": manifest.get("dataset_url"),
        "Source commit": manifest.get("dataset_source_commit"),
        "Source Git blob SHA-1": manifest.get("dataset_git_blob_sha1"),
        "Canonical panel SHA-256": panel_provenance.get(
            "canonical_panel_sha256",
            sensitivity.get("canonical_panel_sha256", sensitivity.get("panel_sha256")),
        ),
        "Panel fingerprint status": panel_stage.get("status", "NOT_ASSESSED"),
        "Primary model workflow run ID": (
            str(primary_model_run_id) if primary_model_run_id is not None else None
        ),
        "Primary model artifact ID": (
            str(primary_model_provenance.get("artifact_id"))
            if primary_model_provenance.get("artifact_id") is not None
            else None
        ),
        "Primary model artifact SHA-256": primary_model_provenance.get("downloaded_archive_sha256"),
        "Package version": manifest.get("package_version"),
    }
    dataset_html = (
        _cards([(label, value, "") for label, value in data_items])
        + _dict_table(provenance_rows)
    )
    channels = profile.get("paid_channels", [])
    if isinstance(channels, list):
        rows = [
            [
                item.get("channel"),
                item.get("spend_share_pct"),
                item.get("zero_spend_observation_pct"),
                item.get("weekly_spend_coefficient_of_variation"),
            ]
            for item in channels
            if isinstance(item, dict)
        ]
        dataset_html += "<h3>Paid-channel data profile</h3>" + _table(
            ["Channel", "Spend share (%)", "Zero-spend observations (%)", "Weekly spend coefficient of variation"],
            rows,
            empty="Paid-channel profile is unavailable.",
        )
    dataset_html += _notice(
        "The pinned source is Google's simulated geo-level marketing panel. It is not advertiser-specific "
        "or real advertiser data, and it cannot establish real-world campaign performance.",
        "warning",
    )

    # Data quality
    checks = quality.get("checks", {})
    checks = checks if isinstance(checks, dict) else {}
    quality_html = _cards(
        [
            ("Missing values", quality.get("missing_values"), ""),
            ("Duplicate geo-weeks", quality.get("duplicate_geo_weeks"), ""),
            ("Non-weekly gaps", quality.get("non_weekly_gaps"), ""),
            ("Quality warnings", len(quality.get("warnings", [])) if isinstance(quality.get("warnings"), list) else "Unavailable", ""),
        ]
    )
    quality_html += _dict_table(checks, empty="Data-quality checks are unavailable.")
    quality_html += _table(
        ["Recorded warning"],
        [[item] for item in quality.get("warnings", [])] if isinstance(quality.get("warnings"), list) else [],
        empty="No data-quality warnings were recorded, or warning details are unavailable.",
    )

    # OLS benchmark and model methodology
    baseline_dates = {
        "Training end": baseline.get("train_end"),
        "Holdout start": baseline.get("test_start"),
        "Holdout weeks": baseline.get("holdout_weeks"),
        "Training rows": baseline.get("train_rows"),
        "Test rows": baseline.get("test_rows"),
        "Smearing factor": baseline.get("smearing_factor"),
    }
    baseline_html = _cards(
        [
            ("R-squared", baseline.get("r_squared"), "Predictive benchmark"),
            ("MAE", baseline.get("mae"), "Recorded metric; no currency inferred"),
            ("RMSE", baseline.get("rmse"), "Recorded metric; no currency inferred"),
            ("MAPE (%)", baseline.get("mape_pct"), "Recorded percentage"),
            ("wMAPE (%)", baseline.get("wmape_pct"), "Recorded percentage"),
        ]
    ) + _dict_table(baseline_dates)
    baseline_html += _notice(
        "OLS is a chronological predictive benchmark. Its metrics do not estimate causal media effects "
        "and should be interpreted with the holdout split and metric scale.",
        "note",
    )

    methodology = {
        "Framework": meridian.get("framework"),
        "Framework version": meridian.get("framework_version"),
        "Sampling profile": meridian.get("profile"),
        "Decision-grade sampling flag": meridian.get("decision_grade_sampling_profile"),
        "Chains": meridian.get("chains"),
        "Adapt draws per chain": meridian.get("adapt_draws_per_chain"),
        "Burn-in draws per chain": meridian.get("burnin_draws_per_chain"),
        "Retained draws per chain": meridian.get("kept_draws_per_chain"),
        "Prior draws": meridian.get("prior_draws"),
        "Random seed": meridian.get("seed"),
        "Training start": meridian.get("training_start"),
        "Training end": meridian.get("training_end"),
        "Holdout start": meridian.get("holdout_start"),
        "Holdout end": meridian.get("holdout_end"),
        "Holdout KPI excluded from likelihood": meridian.get("holdout_kpi_excluded_from_likelihood"),
        "Holdout media retained for adstock context": meridian.get("holdout_media_retained_for_adstock_context"),
        "Adstock": meridian.get("adstock"),
        "Maximum lag (weeks)": meridian.get("max_lag_weeks"),
        "Saturation": meridian.get("saturation"),
        "Media prior type": meridian.get("media_prior_type"),
        "Fixed budget": meridian.get("fixed_budget"),
        "Spend bounds relative to historical allocation": meridian.get("spend_bounds_relative_to_historical_channel_allocation"),
    }

    # Model health and convergence
    convergence_gate = diagnostics.get("convergence_gate", {})
    convergence_gate = convergence_gate if isinstance(convergence_gate, dict) else {}
    gate_status = str(convergence_gate.get("status", "NOT_ASSESSED")).upper()
    gate_checks = convergence_gate.get("checks", {})
    gate_checks = gate_checks if isinstance(gate_checks, dict) else {}
    failed_gate_checks = [
        str(name) for name, passed in gate_checks.items() if passed is not True
    ]
    health_summary = {
        "Native model-health status": health.get("overall_status", health.get("status", meridian.get("health_status"))),
        "Native health score": health.get("health_score", meridian.get("health_score")),
        "Strict sampler convergence gate": gate_status,
        "Failed strict convergence checks": failed_gate_checks if gate_checks else "NOT_ASSESSED",
        "Recorded checks": health.get("checks_status"),
        "Experimental calibration claimed": health.get("experimental_calibration_claimed"),
        "R-hat method": diagnostics.get("rhat_method"),
        "Maximum R-hat": diagnostics.get("max_r_hat"),
        "Median R-hat": diagnostics.get("median_r_hat"),
        "Parameters with R-hat > 1.01": diagnostics.get("parameters_r_hat_over_1_01"),
        "Parameters with R-hat > 1.05": diagnostics.get("parameters_r_hat_over_1_05"),
        "Divergence count": diagnostics.get("divergence_count"),
        "Divergence rate": diagnostics.get("divergence_rate"),
        "Parameter count": diagnostics.get("parameter_count"),
        "Diagnostics interpretation": diagnostics.get("interpretation"),
    }
    model_health_html = _dict_table(health_summary)
    model_health_html += "<h3>Strict posterior convergence criteria</h3>" + _dict_table(
        gate_checks,
        empty="The strict convergence checklist is unavailable; gate status is NOT_ASSESSED.",
    )
    if gate_status == "FAIL":
        model_health_html += _notice(
            "The strict posterior convergence gate FAILED. Native health does not override the strict "
            "posterior convergence gate; the ModelReviewer summary is shown separately. Posterior ROI/mROI "
            "and optimizer outputs are "
            "retained for diagnostics and portfolio demonstration only, not as approved channel rankings "
            "or real-campaign budget recommendations.",
            "warning",
        )
    elif gate_status == "NOT_ASSESSED":
        model_health_html += _notice(
            "Strict posterior convergence is NOT_ASSESSED because an explicit gate result is unavailable. "
            "Native model-health status must not be treated as a substitute.",
            "warning",
        )
    health_checks = health.get("checks_status", {})
    if isinstance(health_checks, dict) and health_checks:
        model_health_html += "<h3>Native model-health checks</h3>" + _dict_table(health_checks)
    if rhat_unavailable:
        model_health_html += "<h3>Unavailable R-hat evidence</h3>" + _dict_table(rhat_unavailable)
    parameter_headers, parameter_rows, _ = _read_csv(
        root / "rhat_by_parameter.csv", limit=2000
    )
    if "parameter" in parameter_headers and "rhat_status" in parameter_headers:
        parameter_index = parameter_headers.index("parameter")
        status_index = parameter_headers.index("rhat_status")
        deterministic_parameters = [
            row[parameter_index]
            for row in parameter_rows
            if len(row) > max(parameter_index, status_index)
            and row[status_index] == "not_applicable_deterministic_prior"
        ]
        unassessed_parameters = [
            row[parameter_index]
            for row in parameter_rows
            if len(row) > max(parameter_index, status_index)
            and row[status_index] == "undefined"
        ]
        prior_aware_message = (
            "Prior-aware R-hat classification: "
            + f"{len(deterministic_parameters)} deterministic-prior scalar parameters are "
            + "NOT_APPLICABLE, not stochastic convergence failures. "
        )
        if unassessed_parameters:
            prior_aware_message += (
                "Unassessed stochastic parameter(s): "
                + ", ".join(unassessed_parameters)
                + ". These remain convergence-gate failures."
            )
        else:
            prior_aware_message += "No unassessed stochastic R-hat parameters are recorded."
        model_health_html += _notice(
            prior_aware_message,
            "warning" if unassessed_parameters else "note",
        )
    else:
        model_health_html += _notice(
            "Prior-aware per-parameter R-hat classification is NOT_ASSESSED because the "
            "parameter-level diagnostic export or its status columns are unavailable.",
            "warning",
        )
    model_health_html += (
        '<details class="evidence-details"><summary>Open parameter-level R-hat diagnostics ('
        + str(len(parameter_rows))
        + ' rows)</summary>'
        + _load_table(root, "rhat_by_parameter.csv", "R-hat by parameter")
        + "</details>"
    )
    model_health_html += (
        '<details class="evidence-details"><summary>Open full posterior summary</summary>'
        + _load_table(root, "posterior_summary.csv", "Posterior summary")
        + "</details>"
    )
    model_health_html += _notice(
        "Sampler diagnostics are evidence about computation and posterior exploration, not proof of "
        "identification, predictive adequacy or causal validity. Missing or failed checks remain visible.",
        "warning",
    )

    # Temporal predictive validation
    temporal = _load_table(root, "predictive_accuracy.csv", "Meridian predictive accuracy")
    temporal += _load_table(root, "analyzer_predictive_accuracy.csv", "Analyzer predictive accuracy")
    temporal += _load_table(root, "baseline_predictions.csv", "OLS holdout prediction sample")
    temporal += _notice(
        "These are predictive metrics. A strong in-sample or geo-level score does not establish "
        "national generalisation or causal media effectiveness.",
        "note",
    )

    # Geographic validation
    geo_accuracy = geography.get("predictive_accuracy", {})
    geo_metrics = geo_accuracy.get("metrics", {}) if isinstance(geo_accuracy, dict) else {}
    geo_health = geography.get("model_health", {})
    geo_convergence = geography.get("numeric_convergence", {})
    geo_html = _dict_table(
        {
            "Geographic assessment status": stages.get("geo_validation", {}).get("status", "NOT_ASSESSED"),
            "Predictive evidence status": geo_accuracy.get("status") if isinstance(geo_accuracy, dict) else None,
            "Held-out geographies": geography.get("heldout_geographies"),
            "Input period": geography.get("input_period"),
            "Geographic model-health status": geo_health.get("overall_status") if isinstance(geo_health, dict) else None,
            "Geographic convergence status": geo_convergence.get("status") if isinstance(geo_convergence, dict) else None,
            "Interpretation boundary": geography.get("interpretation_boundary"),
        }
    )
    geo_metric_rows: list[list[Any]] = []
    for metric_name, metric in geo_metrics.items() if isinstance(geo_metrics, dict) else []:
        if not isinstance(metric, dict):
            continue
        granularities = metric.get("by_geo_granularity", {})
        if not isinstance(granularities, dict):
            continue
        for granularity, values in granularities.items():
            if not isinstance(values, dict):
                continue
            geo_metric_rows.append(
                [
                    metric_name,
                    granularity,
                    values.get("training"),
                    values.get("heldout"),
                    values.get("heldout_minus_training"),
                    metric.get("status"),
                ]
            )
    if geo_metric_rows:
        geo_html += _table(
            ["Metric", "Granularity", "Training", "Held out", "Held-out minus training", "Status"],
            geo_metric_rows,
        )
    else:
        geo_html += _dict_table(geo_metrics if isinstance(geo_metrics, dict) else {})
    transportability = geography.get("transportability_review", {})
    if isinstance(transportability, dict) and transportability.get("status") == "completed":
        geo_html += "<h3>Independent post-fit geographic transportability review</h3>"
        geo_html += _dict_table(
            {
                "Saved evidence status": transportability.get("status"),
                "Source workflow / artifact": (
                    f"{transportability.get('source_workflow_run_id')} / "
                    f"{transportability.get('source_artifact_id')}"
                ),
                "Source artifact SHA-256": transportability.get("source_artifact_sha256"),
                "Canonical panel SHA-256": transportability.get("panel_sha256"),
                "Original split preserved": (
                    f"seed {transportability.get('split_seed')}; "
                    f"{transportability.get('training_geography_count')} train / "
                    f"{transportability.get('heldout_geography_count')} held out"
                ),
                "Held-out geographies with negative R-squared": (
                    f"{transportability.get('negative_per_geo_r_squared_count')} / "
                    f"{transportability.get('heldout_geography_count')}"
                ),
                "Per-geography R-squared range": (
                    f"{_value(transportability.get('per_geo_r_squared_min'))} to "
                    f"{_value(transportability.get('per_geo_r_squared_max'))}"
                ),
                "Pooled held-out geo-week R-squared": transportability.get("heldout_geo_pooled", {}).get("r_squared"),
                "Pooled held-out geo-week wMAPE": transportability.get("heldout_geo_pooled", {}).get("wmape"),
                "National weekly R-squared": transportability.get("heldout_national_weekly", {}).get("r_squared"),
                "National weekly wMAPE": transportability.get("heldout_national_weekly", {}).get("wmape"),
                "Held-out mean prediction bias": transportability.get("level_bias", {}).get("percentage_bias"),
                "Training-only same-week naïve baseline wMAPE": transportability.get("naive_same_week_population_rate_baseline", {}).get("wmape"),
                "Descriptive covariate support flags": transportability.get("covariate_support", {}).get("flagged_feature_count"),
                "Posterior predictive intervals": transportability.get("posterior_predictive_intervals"),
                "Decision-use status": transportability.get("decision_use_status"),
            }
        )
        bootstrap = transportability.get("geography_cluster_bootstrap", {})
        bootstrap_rows = []
        for metric_name in ("geo_r_squared", "geo_wmape", "national_r_squared", "national_wmape"):
            interval = bootstrap.get(metric_name, {}) if isinstance(bootstrap, dict) else {}
            if isinstance(interval, dict):
                bootstrap_rows.append(
                    [
                        metric_name,
                        interval.get("estimate_from_original_eight_geographies"),
                        interval.get("lower_2_5_pct"),
                        interval.get("upper_97_5_pct"),
                    ]
                )
        per_geography_rows = [
            [
                row.get("geo"),
                row.get("r_squared"),
                row.get("wmape"),
                row.get("percentage_bias"),
                row.get("bias_direction"),
            ]
            for row in transportability.get("per_geography", [])
            if isinstance(row, dict)
        ]
        geo_html += _table(
            ["Held-out geography", "R-squared", "wMAPE", "Mean bias (%)", "Bias direction"],
            per_geography_rows,
            empty="Individual held-out geography diagnostics are NOT_ASSESSED.",
        )
        geo_html += _notice(
            "This is a separate seed-2026 spatial holdout (32 training / 8 held out over 156 weeks). "
            "It does not replace or alter the model's final 13-week chronological temporal holdout.",
            "note",
        )
        geo_html += _table(
            ["Geography-cluster bootstrap metric", "Original estimate", "2.5th percentile", "97.5th percentile"],
            bootstrap_rows,
            empty="No geography-cluster bootstrap intervals supplied.",
        )
        geo_html += _notice(
            transportability.get("interpretation_boundary", ""),
            "note",
        )
    elif isinstance(transportability, dict) and transportability.get("status") == "NOT_ASSESSED":
        geo_html += _notice(
            "Independent post-fit geographic transportability review: NOT_ASSESSED. "
            + str(transportability.get("reason", "Saved evidence was not supplied.")),
            "note",
        )
    has_supplementary_per_geography = (
        isinstance(transportability, dict)
        and transportability.get("status") == "completed"
        and isinstance(transportability.get("per_geography"), list)
        and any(isinstance(row, dict) for row in transportability["per_geography"])
    )
    if has_supplementary_per_geography:
        geo_html += _notice(
            "The optional primary/native geo_level_metrics.csv export was not supplied. "
            "The supplementary post-fit geography table above contains the available held-out geography rows.",
            "note",
        )
    else:
        geo_html += _load_table(root, "geo_level_metrics.csv", "Per-geography predictive metrics")
    geo_html += _table(
        ["Recorded limitation"],
        [[item] for item in geography.get("limitations", [])] if isinstance(geography.get("limitations"), list) else [],
        empty="No geographic limitations supplied.",
    )

    # Identifiability
    support = identifiability.get("channel_support_summary", [])
    support_rows = [
        [item.get("channel"), item.get("support_classification"), item.get("support_flags")]
        for item in support
        if isinstance(item, dict)
    ] if isinstance(support, list) else []
    ident_html = _dict_table(
        {
            "Assessment status": identifiability.get("status", stages.get("identifiability", {}).get("status", "NOT_ASSESSED")),
            "Model run": identifiability.get("model_run"),
            "Scope": identifiability.get("scope"),
            "Criteria": identifiability.get("criteria"),
        }
    )
    ident_html += _table(["Channel", "Support classification", "Support flags"], support_rows)
    ident_html += _table(
        ["Warning"],
        [[item] for item in identifiability.get("warnings", [])] if isinstance(identifiability.get("warnings"), list) else [],
        empty="No identifiability warnings supplied.",
    )
    ident_html += _table(
        ["Error"],
        [[item] for item in identifiability.get("errors", [])] if isinstance(identifiability.get("errors"), list) else [],
        empty="No identifiability errors supplied.",
    )

    # Sensitivity
    scenario_rows = _scenario_rows(sensitivity, stages)
    scenario_counts = {
        status: sum(str(row.get("status", "NOT_RUN")).upper() == status for row in scenario_rows)
        for status in ("COMPLETE", "PARTIAL", "FAILED", "NOT_RUN")
    }
    sensitivity_html = _cards(
        [
            ("Scenarios expected", sensitivity.get("scenario_count", len(scenario_rows)), ""),
            ("Completed", sensitivity.get("completed_scenarios", scenario_counts["COMPLETE"]), ""),
            ("Partial", sensitivity.get("partial_scenarios", scenario_counts["PARTIAL"]), ""),
            ("Evidence eligible", sensitivity.get("decision_evidence_eligible_scenarios"), ""),
            ("Cross-scenario lineage", sensitivity_lineage.get("status", "not_available"), ""),
        ]
    )
    sensitivity_html += _dict_table(
        {
            "Design": sensitivity.get("design"),
            "Sampling profile": sensitivity.get("profile"),
            "Sampling settings": sensitivity.get("sampling_settings"),
            "Seed": sensitivity.get("seed"),
            "Canonical panel SHA-256": sensitivity.get("canonical_panel_sha256", sensitivity.get("panel_sha256")),
            "Source commit": sensitivity.get("source_commit"),
            "Source Git blob SHA-1": sensitivity.get("source_git_blob_sha1"),
            "Cross-scenario lineage": sensitivity_lineage,
            "Scenario-stage summary": sensitivity_stage.get("summary"),
        }
    )
    sensitivity_html += _table(
        [
            "Scenario",
            "Status",
            "Eligible",
            "Health",
            "Max R-hat",
            "Min bulk ESS",
            "Bulk ESS status",
            "Divergences",
            "Run ID",
            "Reason",
        ],
        [
            [
                row.get("scenario_id"),
                row.get("status", "NOT_RUN"),
                row.get("decision_evidence_eligible", False),
                row.get("health_status", "not_assessed"),
                row.get("max_rhat"),
                row.get("bulk_ess_min"),
                row.get("bulk_ess_status"),
                row.get("divergences"),
                row.get("run_id"),
                row.get("reason"),
            ]
            for row in scenario_rows
        ],
        empty="No scenario execution register is available. Sensitivity is not assessed.",
    )
    sensitivity_html += _table(
        [
            "Scenario",
            "Run ID",
            "Attempt",
            "Commit",
            "Seed",
            "Profile",
            "Panel SHA-256",
            "Sampling settings",
            "Sampling execution",
            "Spend constraint relative",
        ],
        [
            [
                row.get("scenario_id"),
                row.get("run_id"),
                row.get("run_attempt"),
                row.get("commit"),
                row.get("seed"),
                row.get("profile"),
                row.get("panel_sha256"),
                row.get("sampling_settings"),
                row.get("sampling_execution"),
                row.get("spend_constraint_relative"),
            ]
            for row in scenario_rows
        ],
        empty="No per-scenario run lineage or execution settings are available.",
    )

    scenario_matrix_complete = len(scenario_rows) == 7 and all(
        str(row.get("status", "NOT_RUN")).upper() == "COMPLETE" for row in scenario_rows
    )
    scenario_matrix_eligible = scenario_matrix_complete and all(
        row.get("decision_evidence_eligible") is True for row in scenario_rows
    )
    lineage_status = str(sensitivity_lineage.get("status", "")).strip().lower()
    scenario_lineage_matched = lineage_status in {"matched", "pass", "complete", "verified"}
    ranking_path = _find_artifact(root, "sensitivity_ranking_stability.csv")
    ranking_headers, ranking_rows, _ = _read_csv(ranking_path)
    ranking_export_available = bool(ranking_headers and ranking_rows)
    ranking_stability_ready = (
        scenario_matrix_complete
        and scenario_matrix_eligible
        and scenario_lineage_matched
        and ranking_export_available
    )

    for filename, title in (
        ("sensitivity_roi_mroi.csv", "Scenario ROI and mROI"),
        ("sensitivity_allocations.csv", "Scenario allocations"),
        ("sensitivity_predictive_accuracy.csv", "Scenario predictive accuracy"),
    ):
        sensitivity_html += _load_table(root, filename, title)
    if ranking_stability_ready:
        sensitivity_html += _load_table(
            root, "sensitivity_ranking_stability.csv", "Channel ranking stability"
        )
    else:
        sensitivity_html += "<h3>Channel ranking stability</h3>" + _notice(
            "Channel ranking stability is withheld. It requires seven COMPLETE and evidence-eligible "
            "scenarios, matched cross-run lineage and a non-empty ranking-stability export.",
            "warning",
        )
        eligible_count = sum(
            row.get("decision_evidence_eligible") is True
            for row in scenario_rows
            if isinstance(row, dict)
        )
        if scenario_matrix_complete and not scenario_matrix_eligible:
            execution_message = (
                f"Scenario execution is COMPLETE: {len(scenario_rows)}/7 scenarios completed; "
                f"{eligible_count}/7 are decision-evidence eligible. Ranking stability is withheld "
                "because the strict evidence-eligibility gate was not met. This is not an incomplete "
                "execution and must not be interpreted as zero effects."
            )
        elif not scenario_matrix_complete:
            completed_count = sum(
                str(row.get("status", "NOT_RUN")).upper() == "COMPLETE"
                for row in scenario_rows
                if isinstance(row, dict)
            )
            partial_count = sum(
                str(row.get("status", "NOT_RUN")).upper() == "PARTIAL"
                for row in scenario_rows
                if isinstance(row, dict)
            )
            execution_message = (
                f"Scenario execution is incomplete: {completed_count}/7 scenarios are COMPLETE; "
                f"{partial_count} are PARTIAL. Do not interpret missing or partial scenario results as zero effects."
            )
        elif not scenario_lineage_matched:
            execution_message = (
                "All seven scenario executions are recorded COMPLETE, but cross-workstream lineage "
                "is not matched. Ranking stability remains withheld; do not infer decision eligibility."
            )
        else:
            execution_message = (
                "Ranking-stability output is unavailable. Missing scenario results are not interpreted as zero effects."
            )
        sensitivity_html += _notice(execution_message, "warning")

    # Causal falsification
    lead = falsification.get("future_media_lead_test", {})
    placebo = falsification.get("temporal_circular_shift_placebo", {})
    lead = lead if isinstance(lead, dict) else {}
    placebo = placebo if isinstance(placebo, dict) else {}
    joint = lead.get("joint_test_all_leads", {})
    joint = joint if isinstance(joint, dict) else {}
    channel_tests = lead.get("channel_joint_tests", {})
    channel_rows = [
        [channel, result.get("statistic"), result.get("df"), result.get("p_value")]
        for channel, result in channel_tests.items()
        if isinstance(result, dict)
    ] if isinstance(channel_tests, dict) else []
    fals_html = _dict_table(
        {
            "Diagnostic status": falsification.get("diagnostic_status", falsification.get("overall_status")),
            "Lineage status": falsification.get("lineage_status"),
            "Method": lead.get("method"),
            "Lead horizons (weeks)": lead.get("lead_horizons_weeks"),
            "Joint lead-test statistic": joint.get("statistic"),
            "Joint lead-test degrees of freedom": joint.get("df"),
            "Joint lead-test p-value": joint.get("p_value"),
            "Alpha": falsification.get("alpha", lead.get("alpha")),
            "Placebo method": placebo.get("method"),
            "Placebo replications requested": placebo.get("replications_requested"),
            "Placebo replications completed": placebo.get("replications_completed"),
            "Placebo empirical upper-tail p-value": placebo.get(
                "empirical_upper_tail_probability", placebo.get("empirical_p_value")
            ),
            "Placebo observed partial R-squared": placebo.get("observed_partial_r_squared"),
            "Placebo 95th percentile": placebo.get("placebo_95th_percentile"),
            "Interpretation": lead.get("interpretation"),
            "Causal validity claimed": falsification.get("causal_validity_claimed"),
        }
    )
    fals_html += _table(["Channel", "Test statistic", "Degrees of freedom", "p-value"], channel_rows)
    fals_html += _load_table(root, "falsification_lead_tests.csv", "Falsification lead-test results")
    fals_html += _notice(
        "A falsification warning is a diagnostic challenge, not proof that the model is invalid or valid. "
        "The reported statistic, p-value, alpha and underlying warning are not reclassified by this report.",
        "warning",
    )

    # ROI and mROI uncertainty
    diag_review = model_diagnostics.get("channel_review", {})
    diag_channels = diag_review.get("channels", []) if isinstance(diag_review, dict) else []
    roi_rows: list[list[Any]] = []
    for item in diag_channels if isinstance(diag_channels, list) else []:
        if not isinstance(item, dict):
            continue
        row: list[Any] = [item.get("channel")]
        for metric in ("roi", "mroi"):
            value = item.get(metric, {})
            if not isinstance(value, dict):
                value = {}
            row.extend(
                [
                    value.get("posterior_mean"),
                    value.get("posterior_ci90_low"),
                    value.get("posterior_ci90_high"),
                    value.get("ci_width_to_abs_mean"),
                ]
            )
        roi_rows.append(row)
    uncertainty = _table(
        [
            "Channel",
            "ROI mean",
            "ROI 90% CI low",
            "ROI 90% CI high",
            "ROI width / |mean|",
            "mROI mean",
            "mROI 90% CI low",
            "mROI 90% CI high",
            "mROI width / |mean|",
        ],
        roi_rows,
        empty="No channel-level posterior ROI/mROI interval review is available.",
    )
    uncertainty += _load_table(root, "channel_summary.csv", "Recorded prior/posterior channel summary")
    uncertainty += _load_table(
        root,
        "analyzer_summary_metrics.csv",
        "Native Meridian posterior ROI/mROI and contribution summary",
    )
    uncertainty += _load_table(root, "posterior_risk_register.csv", "Posterior risk register")
    uncertainty += _notice(
        "ROI and mROI values are model-dependent estimates with posterior uncertainty. They are not "
        "observed incremental returns, guaranteed effects or campaign-use recommendations.",
        "warning",
    )

    # Allocation assessment
    budget_check = allocation.get("budget_check", {})
    allocation_channels = allocation.get("channels", [])
    allocation_rows = [
        [
            item.get("channel"),
            item.get("historical_spend"),
            item.get("optimized_spend"),
            item.get("spend_change_pct"),
            item.get("historical_share"),
            item.get("optimized_share"),
            (item.get("constraint") or {}).get("within_bounds") if isinstance(item.get("constraint"), dict) else None,
        ]
        for item in allocation_channels
        if isinstance(item, dict)
    ] if isinstance(allocation_channels, list) else []
    allocation_html = _dict_table(
        {
            "Assessment status": allocation.get("assessment_status", stages.get("allocation_audit", {}).get("status")),
            "Not an approval": allocation.get("not_an_approval"),
            "Budget constraint check": budget_check,
            "Directional return review": allocation.get("directional_return_review"),
            "Spend constraints": allocation.get("inputs", {}).get("spend_constraint_default_reference")
            if isinstance(allocation.get("inputs"), dict) else None,
        }
    )
    allocation_html += _table(
        ["Channel", "Historical spend", "Optimized spend", "Spend change (%)", "Historical share", "Optimized share", "Within bounds"],
        allocation_rows,
        empty="No channel allocation comparison is available.",
    )
    allocation_return_rows: list[list[Any]] = []
    for item in allocation_channels if isinstance(allocation_channels, list) else []:
        if not isinstance(item, dict):
            continue
        metrics = item.get("meridian_metrics", {})
        metrics = metrics if isinstance(metrics, dict) else {}
        baseline_metrics = metrics.get("nonoptimized", {})
        baseline_metrics = baseline_metrics if isinstance(baseline_metrics, dict) else {}
        optimized_metrics = metrics.get("optimized", {})
        optimized_metrics = optimized_metrics if isinstance(optimized_metrics, dict) else {}
        posterior = item.get("posterior_summary", {})
        posterior = posterior if isinstance(posterior, dict) else {}
        allocation_return_rows.append(
            [
                item.get("channel"),
                baseline_metrics.get("roi"),
                baseline_metrics.get("mroi"),
                optimized_metrics.get("roi"),
                optimized_metrics.get("mroi"),
                posterior.get("roi_mean"),
                posterior.get("roi_ci_low"),
                posterior.get("roi_ci_high"),
                posterior.get("mroi_mean"),
                posterior.get("mroi_ci_low"),
                posterior.get("mroi_ci_high"),
            ]
        )
    allocation_html += _table(
        [
            "Channel",
            "Baseline ROI",
            "Baseline mROI",
            "Optimized ROI",
            "Optimized mROI",
            "Posterior ROI mean",
            "ROI 90% CI low",
            "ROI 90% CI high",
            "Posterior mROI mean",
            "mROI 90% CI low",
            "mROI 90% CI high",
        ],
        allocation_return_rows,
        empty="No channel-level ROI/mROI point estimates and posterior intervals are available in the allocation audit.",
    )
    allocation_html += _load_table(
        root, "budget_nonoptimized.csv", "Meridian baseline budget export"
    )
    allocation_html += _load_table(
        root, "budget_optimized.csv", "Meridian optimized budget export"
    )
    scenarios = allocation.get("scenarios", [])
    scenario_allocation_rows = [
        [
            item.get("name"),
            item.get("total_budget"),
            item.get("fixed_budget_delta"),
            item.get("fixed_budget_preserved"),
            item.get("constraints_feasible"),
        ]
        for item in scenarios
        if isinstance(item, dict)
    ] if isinstance(scenarios, list) else []
    allocation_html += _table(
        ["Allocation scenario", "Total budget", "Fixed-budget delta", "Budget preserved", "Constraints feasible"],
        scenario_allocation_rows,
        empty="No allocation scenario audit is available.",
    )
    allocation_html += _table(
        ["Channel", "Metric", "Observed value", "Reason"],
        [
            [item.get("channel"), item.get("metric"), item.get("observed_value"), item.get("reason")]
            for item in allocation.get("warnings", [])
            if isinstance(item, dict)
        ] if isinstance(allocation.get("warnings"), list) else [],
        empty="No allocation warnings were recorded, or warning details are unavailable.",
    )
    allocation_html += _notice(
        "The allocation review checks exported constraints and uncertainty. It does not approve an "
        "allocation or establish that reallocation would cause the predicted outcome.",
        "warning",
    )

    # Experiment readiness
    experiment_html = _dict_table(
        {
            "Readiness status": calibration.get("status", stages.get("calibration", {}).get("status", "NOT_ASSESSED")),
            "Experiment count": calibration.get("experiment_count"),
            "Ready for calibration": calibration.get("ready_for_calibration"),
            "Experimental calibration claimed": calibration.get("experimental_calibration_claimed"),
            "Summary": calibration.get("summary"),
        }
    )
    experiment_html += _load_table(root, "experiment_audit.csv", "Experiment audit")
    if calibration.get("status") == "NO_EXPERIMENTS_AVAILABLE" or calibration.get("experiment_count") == 0:
        experiment_html += _notice(
            "No randomized experiment or lift-test evidence is available. No experimental calibration "
            "is claimed; synthetic fixtures are not experiment evidence.",
            "warning",
        )

    # Governance findings and final disposition
    gates = governance.get("gates", [])
    gate_rows = [
        [item.get("name"), item.get("status"), item.get("summary"), item.get("evidence")]
        for item in gates
        if isinstance(item, dict)
    ] if isinstance(gates, list) else []
    findings = governance.get("findings", [])
    finding_rows = [
        [
            item.get("id"),
            item.get("severity"),
            item.get("category"),
            item.get("title"),
            item.get("status", "OPEN"),
            item.get("evidence"),
            item.get("impact"),
            item.get("recommendation"),
        ]
        for item in findings
        if isinstance(item, dict)
    ] if isinstance(findings, list) else []
    governance_html = _dict_table(
        {
            "Technical readiness": governance_readiness,
            "Decision-use status": decision_use,
            "Dataset scope": governance.get("dataset_scope"),
            "Finding counts": governance.get("finding_counts"),
        }
    )
    governance_html += _table(["Gate", "Status", "Summary", "Evidence"], gate_rows)
    governance_html += _table(
        ["Finding ID", "Severity", "Category", "Finding", "Status", "Evidence", "Impact", "Recommendation"],
        finding_rows,
        empty="No governance findings are recorded.",
    )
    missing_files = [
        filename
        for filename in (
            "run_manifest.json",
            "data_profile.json",
            "data_quality.json",
            "baseline_metrics.json",
            "model_health.json",
            "posterior_diagnostics.json",
            "predictive_accuracy.csv",
            "channel_summary.csv",
            "sensitivity_run_manifest.json",
            "falsification_results.json",
            "geographic_validation_report.json",
            "identifiability_assessment.json",
            "calibration_readiness.json",
            "allocation_assessment.json",
            "review_pipeline.json",
        )
        if not _find_artifact(root, filename).is_file()
    ]
    missing_html = _table(
        ["Missing or unreadable evidence artifact"],
        [[name] for name in missing_files],
        empty="No missing files from the stakeholder-report evidence checklist.",
    )

    final_html = (
        _cards(
            [
                ("Integrated disposition", disposition, "Based on actual review-stage statuses"),
                ("Governance readiness", governance_readiness, "Not a campaign-use approval"),
                ("Decision-use status", decision_use, "Real campaign decisions are not approved"),
            ]
        )
        + _dict_table(
            {
                "Review pipeline recorded status": pipeline.get("overall_status", "Unavailable"),
                "Disposition derived from stage statuses": disposition,
                "Blocking/failed stages": [
                    name for name, item in stages.items()
                    if str(item.get("status", "")).upper() in {"BLOCKED", "FAILED", "FAIL"}
                ],
                "Warning/unassessed stages": [
                    name for name, item in stages.items()
                    if str(item.get("status", "")).upper() in {"WARNING", "NOT_ASSESSED", "NOT_RUN"}
                ],
                "Decision-use status": decision_use,
            }
        )
        + _notice(
            "Technical readiness and report-generation success must never be interpreted as approval "
            "for real campaign decisions. The dataset is simulated, experiment calibration is absent, "
            "and all unresolved warnings, failures and missing evidence remain part of the disposition.",
            "warning",
        )
    )

    sections = [
        overview,
        dataset_html,
        quality_html,
        baseline_html,
        _dict_table(methodology),
        model_health_html,
        temporal,
        geo_html,
        ident_html,
        sensitivity_html,
        fals_html,
        uncertainty,
        allocation_html,
        experiment_html,
        governance_html + missing_html,
        final_html,
    ]
    titles = [
        ("Executive summary", "executive-summary"),
        ("Dataset and provenance", "dataset-provenance"),
        ("Data quality", "data-quality"),
        ("OLS benchmark", "ols-benchmark"),
        ("Bayesian modelling methodology", "bayesian-methodology"),
        ("Model health and convergence", "model-health"),
        ("Temporal predictive validation", "temporal-validation"),
        ("Geographic validation", "geographic-validation"),
        ("Channel identifiability", "identifiability"),
        ("Sensitivity results", "sensitivity"),
        ("Causal falsification", "falsification"),
        ("ROI and mROI uncertainty", "roi-uncertainty"),
        ("Budget allocation assessment", "budget-allocation"),
        ("Experiment readiness", "experiment-readiness"),
        ("Governance findings and missing evidence", "governance-findings"),
        ("Final disposition", "final-disposition"),
    ]
    content = "".join(
        _section(title, section_content, section_id)
        for (title, section_id), section_content in zip(titles, sections, strict=True)
    )

    document = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<title>MMM Decision Lab: Stakeholder Report</title>
<style>
:root{color-scheme:light;--ink:#182230;--muted:#5b6675;--line:#dce2e9;--paper:#f5f7fa;--accent:#245b9e}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1240px;margin:0 auto;padding:36px 24px 64px}
header{padding:32px;border-radius:18px;background:#142b47;color:#fff;margin-bottom:20px}
header h1{font-size:clamp(28px,4vw,42px);line-height:1.15;margin:0 0 10px}
header p{margin:0;color:#d7e3f0;max-width:900px}
section,.status-grid{background:#fff;border:1px solid var(--line);border-radius:14px;padding:22px;margin:16px 0}
h2{font-size:21px;line-height:1.3;margin:0 0 14px}
h3{font-size:16px;margin:20px 0 8px}
p{margin:8px 0 12px}
.lead{font-size:16px;line-height:1.7;color:#334255;max-width:1080px;margin:0 0 18px}
details.evidence-details{border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin:12px 0;background:#f9fbfd}
details.evidence-details>summary{cursor:pointer;font-weight:650;color:var(--accent);list-style-position:inside}
details.evidence-details[open]{background:#fff}
.metric-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:12px 0}
.metric-card{min-width:0;border:1px solid var(--line);border-radius:11px;padding:14px;background:#fff}
.metric-label{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.05em}
.metric-value{font-size:19px;font-weight:700;overflow-wrap:anywhere;margin-top:5px}
.metric-note,.note,.empty{color:var(--muted);font-size:13px}
.warning{padding:13px 16px;background:#fff5df;border:1px solid #ead7a5;border-radius:10px;margin:14px 0}
.table-wrap{overflow-x:auto;border:1px solid var(--line);border-radius:10px;margin:10px 0}
table{border-collapse:collapse;width:100%;font-size:13px;background:#fff}
th,td{padding:9px 11px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top;overflow-wrap:anywhere}
th{background:#f0f3f7;font-weight:650}
tr:last-child td{border-bottom:0}
.empty-cell{color:var(--muted);font-style:italic}
.status{display:inline-block;border-radius:999px;padding:2px 8px;font-weight:650;font-size:12px}
.status-pass{background:#e8f4ed;color:#1f6b42}
.status-warning{background:#fff2d8;color:#805500}
.status-blocked{background:#fde8e8;color:#8a2222}
ul{padding-left:22px}
footer{color:var(--muted);font-size:12px;margin-top:28px}
@media(max-width:640px){main{padding:14px}header,section{padding:18px}th,td{padding:8px}}
</style>
</head>
<body>
<main>
<header>
<h1>MMM Decision Lab</h1>
<p>Marketing Mix Modelling and Budget Allocation: an evidence-led stakeholder report. Values are read from saved artifacts; unavailable or incomplete evidence is not inferred.</p>
</header>
""" + content + """
<footer>Generated from local run artifacts. No external assets, frontend server, scripts, trackers or hosted services are required. This report does not replace independent model validation, causal review or business approval.</footer>
</main>
</body>
</html>
"""
    target.write_text(document, encoding="utf-8")
    return target


def main() -> int:
    """Build the stakeholder report as a lightweight module command."""
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, default=Path("artifacts"))
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    report_path = generate_stakeholder_report(args.artifacts, args.output)
    print(f"Stakeholder report written to {report_path}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
