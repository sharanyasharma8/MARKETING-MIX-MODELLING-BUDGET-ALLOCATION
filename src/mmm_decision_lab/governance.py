"""Evidence-based governance assessment for MMM run artifacts.

The module separates evidence completeness from model-use approval. Missing artifacts
never count as successful checks, and this simulated-data portfolio is never approved
for real campaign budget decisions.
"""

from __future__ import annotations

import csv
import json
import math
from datetime import date
from pathlib import Path
from typing import Any

_FATAL_DATA_CHECKS = (
    "required_schema",
    "unique_geo_week",
    "no_required_missingness",
    "finite_numeric_fields",
    "nonnegative_kpi_and_media",
    "positive_population_and_revenue_per_kpi",
    "consecutive_weekly_dates",
    "balanced_panel",
)
_DIAGNOSTIC_FILES = (
    "prior_posterior_roi.html",
    "model_fit.html",
)
_RHAT_EVIDENCE_FILES = (
    "rhat_diagnostics.html",
    "rhat_by_parameter.csv",
    "posterior_diagnostics.json",
    "rhat_plot_unavailable.json",
)
_SENSITIVITY_FILES = (
    "sensitivity_run_manifest.json",
    "sensitivity_report.md",
    "sensitivity_roi_mroi.csv",
    "sensitivity_allocations.csv",
    "sensitivity_predictive_accuracy.csv",
    "sensitivity_ranking_stability.csv",
    "sensitivity_report.json",
    "sensitivity_summary.json",
    "sensitivity_summary.csv",
    "sensitivity_results.csv",
)


def _read_json(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    if not path.is_file():
        return None, "file is absent"
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"could not read valid JSON: {exc}"
    if not isinstance(value, dict):
        return None, "JSON root must be an object"
    return value, None


def _read_csv_header(path: Path) -> list[str] | None:
    if not path.is_file():
        return None
    try:
        with path.open("r", newline="", encoding="utf-8-sig") as handle:
            return next(csv.reader(handle), [])
    except (OSError, csv.Error):
        return None


def _gate(
    name: str, status: str, summary: str, evidence: list[str] | None = None
) -> dict[str, Any]:
    return {
        "name": name,
        "status": status,
        "summary": summary,
        "evidence": evidence or [],
    }


def _finding(
    findings: list[dict[str, str]],
    finding_id: str,
    severity: str,
    category: str,
    title: str,
    evidence: str,
    impact: str,
    recommendation: str,
) -> None:
    findings.append(
        {
            "id": finding_id,
            "severity": severity,
            "category": category,
            "title": title,
            "evidence": evidence,
            "impact": impact,
            "recommendation": recommendation,
            "status": "OPEN",
        }
    )


def _write_findings_csv(path: Path, findings: list[dict[str, str]]) -> None:
    fields = [
        "id",
        "severity",
        "category",
        "title",
        "evidence",
        "impact",
        "recommendation",
        "status",
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(findings)


def _write_summary(path: Path, assessment: dict[str, Any]) -> None:
    lines = [
        "# Governance assessment",
        "",
        f"- Technical review status: **{assessment['technical_readiness']}**",
        f"- Real-campaign decision use: **{assessment['decision_use_status']}**",
        f"- Dataset scope: {assessment['dataset_scope']}",
        "",
        "This assessment checks the presence and consistency of run evidence. It does "
        "not replace statistical review, causal identification, or business approval.",
        "",
        "## Evidence gates",
        "",
        "| Gate | Status | Summary |",
        "|---|---|---|",
    ]
    for item in assessment["gates"]:
        summary = item["summary"].replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {item['name']} | {item['status']} | {summary} |")
    lines.extend(["", "## Findings", ""])
    if not assessment["findings"]:
        lines.append("No automated findings were generated; independent review is still required.")
    else:
        lines.extend(
            [
                "| ID | Severity | Finding | Evidence | Recommendation |",
                "|---|---|---|---|---|",
            ]
        )
        for item in assessment["findings"]:
            values = [
                item["id"],
                item["severity"],
                item["title"],
                item["evidence"],
                item["recommendation"],
            ]
            lines.append("| " + " | ".join(v.replace("|", "\\|") for v in values) + " |")
    lines.extend(
        [
            "",
            "## Mandatory interpretation limits",
            "",
            "- The supplied marketing panel is simulated, not a real advertiser dataset.",
            "- No lift-test or randomized experiment evidence is supplied.",
            "- Predictive performance is not proof of causal media effectiveness.",
            "- Smoke sampling is plumbing evidence, not decision-grade model evidence.",
            "- Budget optimization is a model-conditional scenario, not a guaranteed outcome.",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def assess_run(
    output_dir: str | Path,
    *,
    write_outputs: bool = True,
) -> dict[str, Any]:
    """Assess evidence in an artifacts directory and optionally write a register.

    Returns a JSON-serializable dictionary with evidence gates, findings, technical
    review status, and a deliberately restrictive decision-use status.
    """
    root = Path(output_dir)
    if write_outputs:
        root.mkdir(parents=True, exist_ok=True)

    manifest, manifest_error = _read_json(root / "run_manifest.json")
    quality, quality_error = _read_json(root / "data_quality.json")
    baseline, baseline_error = _read_json(root / "baseline_metrics.json")
    health, health_error = _read_json(root / "model_health.json")

    findings: list[dict[str, str]] = []
    gates: list[dict[str, Any]] = []

    # Data quality: treat the fatal project contract checks separately from warnings.
    if quality is None:
        gates.append(
            _gate(
                "data_quality",
                "NOT_ASSESSED",
                f"Data-quality evidence unavailable: {quality_error}.",
            )
        )
        _finding(
            findings,
            "DQ-001",
            "HIGH",
            "Data quality",
            "Data-quality evidence is missing or unreadable",
            str(quality_error),
            "The modelling panel cannot be independently verified from this run.",
            "Run the validation pipeline and preserve data_quality.json with the artifacts.",
        )
    else:
        checks = quality.get("checks")
        if not isinstance(checks, dict):
            checks = {}
        absent_checks = [name for name in _FATAL_DATA_CHECKS if name not in checks]
        failed_checks = [
            name for name in _FATAL_DATA_CHECKS if checks.get(name) is False
        ]
        if failed_checks:
            gates.append(
                _gate(
                    "data_quality",
                    "FAIL",
                    f"One or more required data checks failed: {failed_checks}.",
                    ["data_quality.json"],
                )
            )
            _finding(
                findings,
                "DQ-002",
                "CRITICAL",
                "Data quality",
                "Required data-integrity checks failed",
                ", ".join(failed_checks),
                "Results may be invalid because the input panel violates its modelling contract.",
                "Resolve the failed data checks and rerun the complete pipeline before interpreting results.",
            )
        elif absent_checks:
            gates.append(
                _gate(
                    "data_quality",
                    "NOT_ASSESSED",
                    f"Required quality checks are not recorded: {absent_checks}.",
                    ["data_quality.json"],
                )
            )
        else:
            gates.append(
                _gate(
                    "data_quality",
                    "PASS",
                    "All required fatal data-contract checks are recorded as passing.",
                    ["data_quality.json"],
                )
            )
        if checks.get("paid_media_variation") is False:
            _finding(
                findings,
                "DQ-003",
                "MODERATE",
                "Data quality",
                "At least one paid-media input has no observed variation",
                "data_quality.json reports paid_media_variation=false.",
                "A constant media series may not identify a separate channel response.",
                "Inspect the affected channel and document whether it should remain in the model.",
            )

    # Immutable provenance is only considered present when the run manifest records it.
    provenance_fields = (
        "dataset_url",
        "dataset_source_commit",
        "dataset_git_blob_sha1",
    )
    if manifest is None:
        gates.append(
            _gate(
                "dataset_provenance",
                "NOT_ASSESSED",
                f"Run manifest unavailable: {manifest_error}.",
            )
        )
    else:
        absent = [field for field in provenance_fields if not manifest.get(field)]
        gates.append(
            _gate(
                "dataset_provenance",
                "NOT_ASSESSED" if absent else "PASS",
                (
                    f"Provenance fields missing from run manifest: {absent}."
                    if absent
                    else "Dataset URL, immutable source commit and Git blob hash are recorded."
                ),
                ["run_manifest.json"],
            )
        )
        if absent:
            _finding(
                findings,
                "GOV-001",
                "MODERATE",
                "Provenance",
                "Dataset provenance is incomplete",
                ", ".join(absent),
                "The exact data source cannot be fully reproduced from the run record.",
                "Preserve the source URL, immutable revision and content hash in the run manifest.",
            )

    # Benchmark metrics: existence is not interpreted as acceptable performance.
    if baseline is None:
        gates.append(
            _gate(
                "baseline_evaluation",
                "NOT_ASSESSED",
                f"Baseline evidence unavailable: {baseline_error}.",
            )
        )
    else:
        try:
            train_rows = int(baseline.get("train_rows", 0))
            test_rows = int(baseline.get("test_rows", 0))
        except (TypeError, ValueError):
            train_rows = test_rows = 0
        train_end = baseline.get("train_end")
        test_start = baseline.get("test_start")
        valid_dates = bool(train_end and test_start and str(train_end) < str(test_start))
        predictions_present = (root / "baseline_predictions.csv").is_file()
        try:
            metrics_finite = all(
                math.isfinite(float(baseline[key]))
                for key in ("r_squared", "mae", "rmse")
            )
        except (KeyError, TypeError, ValueError):
            metrics_finite = False
        if train_rows > 0 and test_rows > 0 and valid_dates and predictions_present and metrics_finite:
            gates.append(
                _gate(
                    "baseline_evaluation",
                    "PASS",
                    "Finite benchmark metrics, prediction exports and chronological split dates are recorded; metric quality requires analyst interpretation.",
                    ["baseline_metrics.json", "baseline_predictions.csv"],
                )
            )
        else:
            gates.append(
                _gate(
                    "baseline_evaluation",
                    "FAIL",
                    "Baseline rows or chronological date boundaries are missing or invalid.",
                    ["baseline_metrics.json"],
                )
            )
            _finding(
                findings,
                "GOV-002",
                "HIGH",
                "Model evaluation",
                "Baseline evaluation evidence is incomplete",
                f"train_rows={train_rows}, test_rows={test_rows}, train_end={train_end}, test_start={test_start}, predictions_present={predictions_present}, metrics_finite={metrics_finite}",
                "The supplied evidence does not establish a valid temporal benchmark.",
                "Generate non-empty training and holdout predictions using strictly chronological dates.",
            )

    # Holdout isolation for the optimizer is checked independently of baseline prediction.
    meridian = manifest.get("meridian") if isinstance(manifest, dict) else None
    if isinstance(meridian, dict) and meridian:
        holdout_start = meridian.get("holdout_start")
        optimization_end = meridian.get("optimization_end")
        try:
            no_holdout_leakage = bool(
                holdout_start
                and optimization_end
                and date.fromisoformat(str(optimization_end))
                < date.fromisoformat(str(holdout_start))
            )
        except ValueError:
            no_holdout_leakage = False
        if no_holdout_leakage:
            gates.append(
                _gate(
                    "evaluation_separation",
                    "PASS",
                    "The optimizer end date precedes the start of the reserved holdout.",
                    ["run_manifest.json"],
                )
            )
        else:
            gates.append(
                _gate(
                    "evaluation_separation",
                    "FAIL",
                    "Optimizer and holdout date separation is absent, invalid or overlapping.",
                    ["run_manifest.json"],
                )
            )
            _finding(
                findings,
                "GOV-003",
                "CRITICAL",
                "Evaluation leakage",
                "Budget optimization may use the reserved evaluation period",
                f"optimization_end={optimization_end}, holdout_start={holdout_start}",
                "The held-out period would no longer be an independent evaluation of the proposed allocation.",
                "Restrict optimization to dates strictly before holdout_start, then rerun and regenerate evidence.",
            )
    else:
        gates.append(
            _gate(
                "evaluation_separation",
                "NOT_ASSESSED",
                "No fitted Meridian run manifest is available to verify optimizer date separation.",
            )
        )

    # Sampling profile must be standard before even considering decision-grade diagnostics.
    if isinstance(meridian, dict) and meridian:
        profile = str(meridian.get("profile", "")).lower()
        decision_grade = meridian.get("decision_grade_sampling_profile") is True
        if profile == "standard" and decision_grade:
            gates.append(
                _gate(
                    "meridian_sampling",
                    "PASS",
                    "The run manifest records the standard sampling profile; convergence still requires review.",
                    ["run_manifest.json"],
                )
            )
        elif profile == "smoke" or not decision_grade:
            gates.append(
                _gate(
                    "meridian_sampling",
                    "WARNING",
                    "Only smoke or otherwise non-decision-grade sampling is recorded.",
                    ["run_manifest.json"],
                )
            )
            _finding(
                findings,
                "GOV-004",
                "HIGH",
                "Bayesian estimation",
                "The Meridian run is not decision-grade",
                f"profile={profile or 'unknown'}, decision_grade_sampling_profile={decision_grade}",
                "Short sampling may not adequately explore the posterior and must not support channel or budget recommendations.",
                "Complete the standard profile and review convergence, health and posterior diagnostics.",
            )
        else:
            gates.append(
                _gate(
                    "meridian_sampling",
                    "NOT_ASSESSED",
                    "Sampling profile is not sufficiently identified in the run manifest.",
                    ["run_manifest.json"],
                )
            )
    else:
        gates.append(
            _gate(
                "meridian_sampling",
                "NOT_ASSESSED",
                "No fitted Meridian model manifest is available.",
            )
        )

    # Meridian native health status is parsed conservatively; unknown enum values are not passes.
    if health is None:
        gates.append(
            _gate(
                "meridian_model_health",
                "NOT_ASSESSED",
                f"Meridian model-health evidence unavailable: {health_error}.",
            )
        )
        _finding(
            findings,
            "GOV-005",
            "HIGH",
            "Model diagnostics",
            "Meridian model-health evidence is missing",
            str(health_error),
            "The model's native health checks cannot be independently inspected.",
            "Run Meridian ModelReviewer and preserve model_health.json and its HTML card.",
        )
    else:
        overall = str(health.get("overall_status", "")).upper()
        check_status = health.get("checks_status")
        if not isinstance(check_status, dict):
            check_status = {}
        check_values = [str(value).upper() for value in check_status.values()]
        failed_health = "FAIL" in overall or any("FAIL" in value for value in check_values)
        healthy_overall = "PASS" in overall or "HEALTHY" in overall
        all_checks_pass = bool(check_values) and all(
            "PASS" in value or "HEALTHY" in value for value in check_values
        )
        passed_health = healthy_overall and not failed_health and all_checks_pass
        warning_health = (
            "WARN" in overall or any("WARN" in value for value in check_values)
        ) and not failed_health
        if failed_health:
            gates.append(
                _gate(
                    "meridian_model_health",
                    "FAIL",
                    "Meridian reports one or more failed health checks.",
                    ["model_health.json", "model_health.html"],
                )
            )
            _finding(
                findings,
                "GOV-006",
                "HIGH",
                "Model diagnostics",
                "Meridian reports failed health checks",
                f"overall_status={overall}; checks_status={health.get('checks_status', {})}",
                "The model may have convergence, fit, prior/posterior or calibration diagnostics requiring remediation.",
                "Investigate each failed Meridian health check and rerun after documented remediation.",
            )
        elif warning_health:
            gates.append(
                _gate(
                    "meridian_model_health",
                    "WARNING",
                    "Meridian reports warning-level health status; manual review is required.",
                    ["model_health.json"],
                )
            )
            _finding(
                findings,
                "GOV-009",
                "MODERATE",
                "Model diagnostics",
                "Meridian reports warning-level health checks",
                f"overall_status={overall}; checks_status={check_status}",
                "Warning-level checks may affect interpretation of posterior estimates or downstream decisions.",
                "Review each warning and document the rationale for accepting or remediating it.",
            )
        elif passed_health:
            gates.append(
                _gate(
                    "meridian_model_health",
                    "PASS",
                    "Meridian reports a passing overall health status and records check statuses; independent interpretation remains required.",
                    ["model_health.json"],
                )
            )
        else:
            gates.append(
                _gate(
                    "meridian_model_health",
                    "NOT_ASSESSED",
                    "Meridian health status is not a recognised pass/fail value and requires manual review.",
                    ["model_health.json"],
                )
            )

    diagnostic_present = [name for name in _DIAGNOSTIC_FILES if (root / name).is_file()]
    rhat_present = [name for name in _RHAT_EVIDENCE_FILES if (root / name).is_file()]
    accuracy_file = next(
        (
            name
            for name in ("predictive_accuracy.csv", "analyzer_predictive_accuracy.csv")
            if (root / name).is_file()
        ),
        None,
    )
    if len(diagnostic_present) == len(_DIAGNOSTIC_FILES) and rhat_present and accuracy_file:
        gates.append(
            _gate(
                "diagnostic_artifacts",
                "PASS",
                "Core model-fit, prior/posterior, R-hat and predictive-accuracy artifacts are present; diagnostic values still require independent interpretation.",
                [*diagnostic_present, *rhat_present, accuracy_file],
            )
        )
    else:
        missing = [
            name for name in _DIAGNOSTIC_FILES if name not in diagnostic_present
        ]
        if not rhat_present:
            missing.append("R-hat plot or numeric posterior diagnostic exports")
        if not accuracy_file:
            missing.append("predictive_accuracy.csv or analyzer_predictive_accuracy.csv")
        gates.append(
            _gate(
                "diagnostic_artifacts",
                "NOT_ASSESSED",
                f"Required diagnostic artifacts are missing: {missing}.",
            )
        )

    allocation_files = ("budget_optimized.csv", "budget_nonoptimized.csv")
    missing_allocation = [name for name in allocation_files if not (root / name).is_file()]
    if missing_allocation:
        gates.append(
            _gate(
                "allocation_evidence",
                "NOT_ASSESSED",
                f"Allocation comparison files are missing: {missing_allocation}.",
            )
        )
        _finding(
            findings,
            "GOV-007",
            "MODERATE",
            "Budget allocation",
            "Allocation comparison evidence is incomplete",
            ", ".join(missing_allocation),
            "The optimized scenario cannot be compared with the historical allocation.",
            "Export both optimized and non-optimized allocation tables and inspect constraints and historical support.",
        )
    else:
        gates.append(
            _gate(
                "allocation_evidence",
                "PASS",
                "Optimized and non-optimized allocation tables are present; allocation validity still requires review.",
                list(allocation_files),
            )
        )

    sensitivity_present = [name for name in _SENSITIVITY_FILES if (root / name).is_file()]
    sensitivity_manifest, sensitivity_error = _read_json(root / "sensitivity_run_manifest.json")
    sensitivity_status = "NOT_ASSESSED"
    sensitivity_summary = "No recognised sensitivity-analysis evidence is present."
    sensitivity_evidence = sensitivity_present

    if sensitivity_manifest is not None:
        scenario_records = sensitivity_manifest.get("scenario_statuses")
        if isinstance(scenario_records, list) and scenario_records:
            scenario_statuses = [
                str(item.get("status", "NOT_RUN")).upper()
                for item in scenario_records
                if isinstance(item, dict)
            ]
            eligible = sum(
                bool(item.get("decision_evidence_eligible", False))
                for item in scenario_records
                if isinstance(item, dict)
            )
            expected_count = int(sensitivity_manifest.get("scenario_count") or len(scenario_records))
            cross_lineage = sensitivity_manifest.get("cross_workstream_lineage")
            if not isinstance(cross_lineage, dict):
                cross_lineage = sensitivity_manifest.get("sensitivity_cross_run_lineage")
            lineage_status = (
                str(cross_lineage.get("status", "not_available")).lower()
                if isinstance(cross_lineage, dict)
                else "not_available"
            )
            if lineage_status in {"blocked_mismatch", "blocked_lineage_mismatch", "blocked_incomplete"}:
                sensitivity_status = "FAIL"
                sensitivity_summary = (
                    "Sensitivity evidence is blocked by a provenance or cross-workstream lineage issue."
                )
            elif (
                expected_count >= 7
                and len(scenario_statuses) == expected_count
                and all(status == "COMPLETE" for status in scenario_statuses)
                and eligible == expected_count
                and lineage_status == "matched"
            ):
                sensitivity_status = "PASS"
                sensitivity_summary = (
                    f"All {expected_count} standard scenarios completed, passed the evidence-eligibility "
                    "gate and have matched cross-workstream lineage."
                )
            else:
                sensitivity_status = "WARNING"
                sensitivity_summary = (
                    f"Sensitivity matrix is incomplete or not fully eligible: "
                    f"{sum(status == 'COMPLETE' for status in scenario_statuses)} complete, "
                    f"{sum(status == 'PARTIAL' for status in scenario_statuses)} partial, "
                    f"{sum(status == 'FAILED' for status in scenario_statuses)} failed, "
                    f"{sum(status == 'NOT_RUN' for status in scenario_statuses)} not run; "
                    f"{eligible} evidence-eligible of {expected_count}. Stability must remain withheld."
                )
            sensitivity_evidence = [
                "sensitivity_run_manifest.json",
                *[name for name in sensitivity_present if name != "sensitivity_run_manifest.json"],
            ]
        else:
            sensitivity_status = "WARNING"
            sensitivity_summary = (
                "A sensitivity manifest exists but does not contain the aggregator's scenario_statuses "
                "register; scenario completion cannot be verified."
            )
    elif sensitivity_error and (root / "sensitivity_run_manifest.json").exists():
        sensitivity_status = "FAIL"
        sensitivity_summary = f"Sensitivity manifest is malformed: {sensitivity_error}."
    elif sensitivity_present:
        # Legacy summary/report files prove that something was exported, not that all
        # standard scenarios completed or passed their evidence-eligibility checks.
        sensitivity_status = "WARNING"
        sensitivity_summary = (
            "Legacy sensitivity output is present, but complete standard-scenario execution "
            "and provenance eligibility cannot be verified."
        )

    gates.append(
        _gate(
            "sensitivity_evidence",
            sensitivity_status,
            sensitivity_summary,
            sensitivity_evidence,
        )
    )
    if sensitivity_status != "PASS":
        _finding(
            findings,
            "GOV-008",
            "HIGH" if sensitivity_status == "FAIL" else "MODERATE",
            "Robustness",
            "Specification sensitivity is incomplete or not verified",
            sensitivity_summary,
            "Channel effects and the optimized mix may depend on adstock, lag, saturation or prior assumptions.",
            "Complete all seven comparable standard scenarios, verify panel provenance and sampler eligibility, and only then publish ranking stability.",
        )

    _finding(
        findings,
        "SCOPE-001",
        "INFO",
        "Intended use",
        "The model uses simulated marketing data",
        "The pinned data source is Google's Meridian simulated geo-level panel.",
        "Results cannot establish real advertiser performance, real-world channel ROI or an AmEx budget recommendation.",
        "Keep the synthetic-data warning with every report and replace the dataset only through a documented, authorised data process.",
    )
    _finding(
        findings,
        "SCOPE-002",
        "MODERATE",
        "Causal calibration",
        "No experimental calibration evidence is supplied",
        "The repository does not contain geo-lift, conversion-lift or randomized experiment evidence.",
        "Causal interpretation remains conditional on observational assumptions and model specification.",
        "Do not claim experimental calibration; triangulate with genuine, documented experiments before any real-world use.",
    )

    statuses = [item["status"] for item in gates]
    if "FAIL" in statuses:
        technical_readiness = "NOT_READY"
    elif any(status in {"NOT_ASSESSED", "WARNING"} for status in statuses):
        technical_readiness = "REVIEW_REQUIRED"
    else:
        technical_readiness = "READY_FOR_INDEPENDENT_REVIEW"

    assessment: dict[str, Any] = {
        "assessment_version": "1.0",
        "artifact_directory": str(root),
        "technical_readiness": technical_readiness,
        "decision_use_status": "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS",
        "dataset_scope": "SIMULATED",
        "gates": gates,
        "findings": findings,
        "finding_counts": {
            severity: sum(item["severity"] == severity for item in findings)
            for severity in ("CRITICAL", "HIGH", "MODERATE", "LOW", "INFO")
        },
        "limitations": [
            "The selected dataset is simulated.",
            "No randomized experiment or lift-test calibration evidence is supplied.",
            "Automated artifact checks do not replace independent statistical review.",
            "A standard sampling profile and passing health checks do not by themselves establish causal validity.",
            "Budget recommendations remain model-conditional and require historical-support review.",
        ],
    }

    if write_outputs:
        (root / "governance_assessment.json").write_text(
            json.dumps(assessment, indent=2, default=str), encoding="utf-8"
        )
        _write_findings_csv(root / "governance_findings.csv", findings)
        _write_summary(root / "governance_summary.md", assessment)
    return assessment


def main() -> int:
    """Run the governance assessment as a lightweight module command."""
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, default=Path("artifacts"))
    args = parser.parse_args()
    assessment = assess_run(args.artifacts)
    print(json.dumps(assessment, indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
