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

from mmm_decision_lab.config import (
    DATASET_URL,
    PROFILES,
    SOURCE_COMMIT,
    SOURCE_GIT_BLOB_SHA1,
)
from mmm_decision_lab.sensitivity import build_sensitivity_matrix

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
_PRIMARY_MODEL_FILES = (
    "data_profile.json",
    "meridian_model.binpb",
    "model_health.html",
    "analyzer_summary_metrics.csv",
    "channel_summary.csv",
)
_MODEL_INVENTORY_FILES = (
    "meridian_model.binpb",
    "model_health.html",
    "analyzer_summary_metrics.csv",
    "channel_summary.csv",
)
_SENSITIVITY_FILES = (
    "sensitivity_run_manifest.json",
    "scenario_statuses.json",
    "scenario_failure_register.json",
    "sensitivity_roi_mroi.csv",
    "sensitivity_allocations.csv",
    "sensitivity_predictive_accuracy.csv",
    "sensitivity_ranking_stability.csv",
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


def _read_json_list(path: Path) -> tuple[list[Any] | None, str | None]:
    """Read a JSON list register without coercing it into the object-only manifest reader."""
    if not path.is_file():
        return None, "file is absent"
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"could not read valid JSON: {exc}"
    if not isinstance(value, list):
        return None, "JSON root must be an array"
    return value, None


def _read_csv_records(path: Path) -> tuple[list[str], list[dict[str, str]]] | None:
    """Read a CSV only when it has a valid header; preserve rows for evidence checks."""
    if not path.is_file():
        return None
    try:
        with path.open("r", newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                return None
            return list(reader.fieldnames), list(reader)
    except (OSError, csv.Error):
        return None


def _csv_has_data(path: Path, *, require_numeric: bool = False) -> bool:
    """Return True only for a readable CSV with a header and at least one data row."""
    parsed = _read_csv_records(path)
    if parsed is None:
        return False
    _, rows = parsed
    if not rows:
        return False
    if not require_numeric:
        return True
    saw_numeric = False
    for row in rows:
        for raw_value in row.values():
            if raw_value in (None, ""):
                continue
            try:
                numeric_value = float(raw_value)
            except (TypeError, ValueError):
                continue
            if not math.isfinite(numeric_value):
                return False
            saw_numeric = True
    return saw_numeric


def _posterior_diagnostics(root: Path) -> tuple[str, str, list[str], dict[str, Any]]:
    """Validate the saved numeric posterior diagnostics without re-running MCMC."""
    diagnostics, diagnostics_error = _read_json(root / "posterior_diagnostics.json")
    rhat_table = _read_csv_records(root / "rhat_by_parameter.csv")
    evidence = [
        name
        for name in ("posterior_diagnostics.json", "rhat_by_parameter.csv")
        if (root / name).is_file()
    ]
    if diagnostics is None or rhat_table is None:
        missing = []
        if diagnostics is None:
            missing.append(f"posterior_diagnostics.json ({diagnostics_error})")
        if rhat_table is None:
            missing.append("rhat_by_parameter.csv (missing or unreadable)")
        return (
            "NOT_ASSESSED",
            "Structured posterior diagnostics are incomplete: " + "; ".join(missing) + ".",
            evidence,
            {},
        )

    fields, rows = rhat_table
    required_columns = {"r_hat", "ess_bulk"}
    if not rows or not required_columns.issubset(set(fields)):
        return (
            "NOT_ASSESSED",
            "R-hat/ESS export has no parameter rows or omits required r_hat / ess_bulk columns.",
            evidence,
            {"columns": fields, "rows": len(rows)},
        )

    rhat_values: list[float] = []
    ess_values: list[float] = []
    undefined_rhat_parameters: list[str] = []
    try:
        expected_draws = None
        chains = diagnostics.get("chains")
        kept_draws = diagnostics.get("kept_draws_per_chain")
        if chains is not None and kept_draws is not None:
            chains_value = int(chains)
            kept_value = int(kept_draws)
            if chains_value > 0 and kept_value > 0:
                expected_draws = chains_value * kept_value

        for row in rows:
            parameter = str(row.get("parameter", "<unnamed>"))
            raw_ess = row.get("ess_bulk")
            if raw_ess in (None, ""):
                raise ValueError(f"bulk ESS is missing for parameter {parameter}")
            ess = float(raw_ess)
            if not math.isfinite(ess) or ess <= 0:
                raise ValueError(f"bulk ESS must be finite and positive for parameter {parameter}")
            ess_values.append(ess)

            raw_rhat = row.get("r_hat")
            if raw_rhat in (None, ""):
                # ArviZ legitimately leaves R-hat undefined for a constant
                # posterior parameter. Only accept that state when the saved
                # posterior SD is exactly zero and bulk ESS spans every draw.
                if "sd" not in row or expected_draws is None:
                    raise ValueError(
                        f"R-hat is blank for parameter {parameter} without SD and draw-count evidence"
                    )
                sd = float(row["sd"])
                if (
                    not math.isfinite(sd)
                    or not math.isclose(sd, 0.0, rel_tol=0.0, abs_tol=1e-12)
                    or not math.isclose(
                        ess, float(expected_draws), rel_tol=0.0, abs_tol=1e-9
                    )
                ):
                    raise ValueError(
                        f"R-hat is undefined for non-constant or incompletely sampled parameter {parameter}"
                    )
                undefined_rhat_parameters.append(parameter)
                continue

            rhat = float(raw_rhat)
            if not math.isfinite(rhat) or rhat <= 0:
                raise ValueError(f"R-hat must be finite and positive for parameter {parameter}")
            rhat_values.append(rhat)

        if not rhat_values:
            raise ValueError("R-hat export contains no assessable parameter values")

        max_rhat = float(diagnostics["max_r_hat"])
        over_1_01 = int(diagnostics["parameters_r_hat_over_1_01"])
        divergence_count = int(diagnostics["divergence_count"])
        divergence_rate = float(diagnostics["divergence_rate"])
        declared_parameter_count = diagnostics.get("parameter_count")
        if declared_parameter_count is not None and int(declared_parameter_count) != len(rows):
            raise ValueError("posterior_diagnostics.json parameter_count conflicts with rhat_by_parameter.csv")
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        return (
            "NOT_ASSESSED",
            f"Posterior diagnostics contain missing or invalid numeric fields: {exc}.",
            evidence,
            {},
        )

    table_max_rhat = max(rhat_values)
    table_over_1_01 = sum(value > 1.01 for value in rhat_values)
    if (
        not math.isfinite(max_rhat)
        or max_rhat <= 0
        or not math.isfinite(divergence_rate)
        or not 0.0 <= divergence_rate <= 1.0
        or divergence_count < 0
        or over_1_01 < 0
    ):
        return (
            "NOT_ASSESSED",
            "Posterior diagnostics contain invalid summary statistics.",
            evidence,
            {},
        )

    details = {
        "max_r_hat": max_rhat,
        "rhat_table_max": table_max_rhat,
        "parameters_r_hat_over_1_01": over_1_01,
        "rhat_table_parameters_over_1_01": table_over_1_01,
        "bulk_ess_min": min(ess_values),
        "divergence_count": divergence_count,
        "divergence_rate": divergence_rate,
        "parameter_count": len(rows),
        "rhat_parameters_assessed": len(rhat_values),
        "rhat_parameters_unassessed_zero_variance": len(undefined_rhat_parameters),
        "undefined_rhat_parameters": undefined_rhat_parameters,
    }
    if not math.isclose(max_rhat, table_max_rhat, rel_tol=1e-5, abs_tol=1e-6):
        return (
            "FAIL",
            "posterior_diagnostics.json max_r_hat conflicts with assessable values in rhat_by_parameter.csv.",
            evidence,
            details,
        )
    if over_1_01 != table_over_1_01:
        return (
            "FAIL",
            "posterior_diagnostics.json R-hat threshold count conflicts with assessable values in rhat_by_parameter.csv.",
            evidence,
            details,
        )
    if max_rhat > 1.01 or over_1_01 > 0:
        return (
            "FAIL",
            f"Posterior convergence check failed: max R-hat={max_rhat:.5f}; "
            f"parameters above 1.01={over_1_01}.",
            evidence,
            details,
        )
    if divergence_count > 0 or divergence_rate > 0:
        return (
            "WARNING",
            f"R-hat and bulk ESS exports are internally consistent, but {divergence_count} "
            f"divergences ({divergence_rate:.4%}) require analyst review.",
            evidence,
            details,
        )
    if undefined_rhat_parameters:
        return (
            "WARNING",
            f"Numeric posterior diagnostics are internally consistent, but R-hat was undefined "
            f"for {len(undefined_rhat_parameters)} zero-variance parameters with full effective draws; "
            "those parameters are explicitly NOT_ASSESSED.",
            evidence,
            details,
        )
    return (
        "PASS",
        f"Numeric posterior diagnostics are internally consistent; max R-hat={max_rhat:.5f}, "
        f"minimum bulk ESS={min(ess_values):.1f}, divergences=0.",
        evidence,
        details,
    )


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
            "description": title,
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
        "description",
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
        "This assessment checks evidence completeness and internal consistency. It does not "
        "replace statistical review, causal identification, experiment calibration or business approval.",
        "",
        "## Evidence gates",
        "",
        "| Gate | Status | Summary |",
        "|---|---|---|",
    ]
    for item in assessment["gates"]:
        summary = item["summary"].replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {item['name']} | {item['status']} | {summary} |")
    lines.extend(
        [
            "",
            "## Findings register",
            "",
            f"Total findings: **{len(assessment['findings'])}**; "
            f"unresolved HIGH/CRITICAL findings: **{sum(item['severity'] in {'HIGH', 'CRITICAL'} and item['status'] != 'CLOSED' for item in assessment['findings'])}**.",
            "",
        ]
    )
    if not assessment["findings"]:
        lines.append("No automated findings were generated; independent review is still required.")
    else:
        lines.extend(
            [
                "| ID | Severity | Category | Description | Evidence reference | Impact | Recommended remediation | Status |",
                "|---|---|---|---|---|---|---|---|",
            ]
        )
        for item in assessment["findings"]:
            values = [
                item["id"], item["severity"], item["category"], item["description"],
                item["evidence"], item["impact"], item["recommendation"], item["status"],
            ]
            lines.append(
                "| " + " | ".join(
                    str(value).replace("|", "\\|").replace("\n", " ")
                    for value in values
                ) + " |"
            )
    lines.extend(
        [
            "",
            "## Mandatory interpretation limits",
            "",
            "- The supplied marketing panel is simulated, not a real advertiser dataset.",
            "- No lift-test or randomized experiment evidence is supplied; calibration is not claimed.",
            "- Predictive performance is not proof of causal media effectiveness.",
            "- Smoke sampling is plumbing evidence, not decision-grade model evidence.",
            "- Budget optimization is a model-conditional scenario, not a guaranteed outcome.",
            "- A complete technical evidence bundle does not approve real campaign use.",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def _validate_findings(findings: list[dict[str, str]]) -> None:
    """Reject malformed or colliding findings before any register/report is emitted."""
    required = {
        "id", "severity", "evidence", "title", "description", "impact", "recommendation", "status"
    }
    valid_severities = {"CRITICAL", "HIGH", "MODERATE", "LOW", "INFO"}
    identifiers: set[str] = set()
    for finding in findings:
        missing = [key for key in required if not str(finding.get(key, "")).strip()]
        if missing:
            raise ValueError(f"Governance finding is missing required fields: {missing}")
        if finding["id"] in identifiers:
            raise ValueError(f"Duplicate governance finding identifier: {finding['id']}")
        identifiers.add(finding["id"])
        if finding["severity"] not in valid_severities:
            raise ValueError(f"Unsupported governance finding severity: {finding['severity']}")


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

    # Dataset provenance must match the pinned source, not merely contain plausible-looking strings.
    provenance_fields = {
        "dataset_url": DATASET_URL,
        "dataset_source_commit": SOURCE_COMMIT,
        "dataset_git_blob_sha1": SOURCE_GIT_BLOB_SHA1,
    }
    if manifest is None:
        gates.append(
            _gate(
                "dataset_provenance",
                "NOT_ASSESSED",
                f"Run manifest unavailable: {manifest_error}.",
            )
        )
        _finding(
            findings, "GOV-010", "HIGH", "Provenance",
            "Pinned dataset provenance is unavailable", str(manifest_error),
            "The source panel cannot be independently tied to the project's immutable data reference.",
            "Restore run_manifest.json and record the exact pinned source URL, commit and Git blob SHA-1.",
        )
    else:
        absent = [field for field in provenance_fields if not manifest.get(field)]
        mismatched = [
            field for field, expected in provenance_fields.items()
            if manifest.get(field) and manifest.get(field) != expected
        ]
        if mismatched:
            gates.append(
                _gate(
                    "dataset_provenance",
                    "FAIL",
                    f"Run manifest provenance conflicts with the pinned dataset reference: {mismatched}.",
                    ["run_manifest.json"],
                )
            )
            _finding(
                findings, "GOV-010", "CRITICAL", "Provenance",
                "Dataset provenance conflicts with the pinned source",
                ", ".join(f"{field}: {manifest.get(field)!r}" for field in mismatched),
                "The model run may have been fitted to a different or unverifiable dataset.",
                "Rebuild the run evidence from the pinned Google Meridian panel and verify its immutable commit and Git blob SHA-1.",
            )
        elif absent:
            gates.append(
                _gate(
                    "dataset_provenance",
                    "NOT_ASSESSED",
                    f"Pinned provenance fields are missing from run_manifest.json: {absent}.",
                    ["run_manifest.json"],
                )
            )
            _finding(
                findings, "GOV-010", "HIGH", "Provenance",
                "Dataset provenance is incomplete",
                ", ".join(absent),
                "The exact data source cannot be independently reproduced from the run record.",
                "Preserve the source URL, immutable source commit and exact Git blob hash in run_manifest.json.",
            )
        else:
            gates.append(
                _gate(
                    "dataset_provenance",
                    "PASS",
                    "Dataset URL, immutable source commit and Git blob SHA-1 exactly match the pinned project source.",
                    ["run_manifest.json"],
                )
            )

    # Primary model artifacts are required evidence, not optional presentation files.
    missing_primary = [
        name for name in _PRIMARY_MODEL_FILES
        if (
            not (root / name).is_file()
            or (root / name).stat().st_size == 0
            or (
                name.endswith(".csv")
                and not _csv_has_data(root / name)
            )
        )
    ]
    profile, profile_error = _read_json(root / "data_profile.json")
    if missing_primary:
        gates.append(
            _gate(
                "primary_model_artifacts",
                "NOT_ASSESSED",
                f"Primary model artifacts are absent, empty or unreadable: {missing_primary}.",
                [name for name in _PRIMARY_MODEL_FILES if (root / name).is_file()],
            )
        )
        _finding(
            findings, "GOV-016", "HIGH", "Primary model evidence",
            "Primary Meridian model artifacts are incomplete",
            ", ".join(missing_primary),
            "The fitted model, model-health card, channel summary or core model exports cannot be independently inspected.",
            "Restore the missing non-empty artifacts from the same immutable model run and rerun the saved-evidence review.",
        )
    elif profile is None:
        gates.append(
            _gate(
                "primary_model_artifacts",
                "NOT_ASSESSED",
                f"data_profile.json is not a readable JSON object: {profile_error}.",
                ["data_profile.json"],
            )
        )
        _finding(
            findings, "GOV-016", "HIGH", "Primary model evidence",
            "Primary model data profile is unreadable",
            str(profile_error),
            "Panel dimensions and time bounds cannot be compared with the model manifest.",
            "Regenerate data_profile.json from the pinned panel and preserve it beside the model artifacts.",
        )
    else:
        gates.append(
            _gate(
                "primary_model_artifacts",
                "PASS",
                "The serialized Meridian model, profile, model-health card, channel summary and analyzer metrics are present and non-empty.",
                list(_PRIMARY_MODEL_FILES),
            )
        )

    # Check consistency between the run-level manifest, data profile and model inventory.
    consistency_errors: list[str] = []
    consistency_unassessed: list[str] = []
    if manifest is None or profile is None:
        consistency_unassessed.append("run_manifest.json or data_profile.json is unavailable.")
    else:
        dimensions = ("rows", "geographies", "weeks", "start_date", "end_date")
        for field in dimensions:
            if profile.get(field) in (None, ""):
                consistency_unassessed.append(f"data_profile.json omits {field}.")
        if manifest.get("dataset_rows") is None or profile.get("rows") is None:
            consistency_unassessed.append("Dataset row count is missing from the run manifest or data profile.")
        elif manifest.get("dataset_rows") != profile.get("rows"):
            consistency_errors.append("run_manifest dataset_rows conflicts with data_profile.json rows.")
        manifest_profile = manifest.get("data_profile")
        if not isinstance(manifest_profile, dict):
            consistency_unassessed.append("run_manifest.json has no data_profile object.")
        else:
            for field in dimensions:
                if field in profile and manifest_profile.get(field) != profile.get(field):
                    consistency_errors.append(f"run_manifest data_profile {field} conflicts with data_profile.json.")
        quality_profile, _ = _read_json(root / "data_quality.json")
        if isinstance(quality_profile, dict):
            for field in dimensions:
                if field in quality_profile and field in profile and quality_profile.get(field) != profile.get(field):
                    consistency_errors.append(f"data_quality.json {field} conflicts with data_profile.json.")
        meridian_manifest = manifest.get("meridian")
        if not isinstance(meridian_manifest, dict):
            consistency_unassessed.append("run_manifest.json has no Meridian model manifest.")
        else:
            inventory = meridian_manifest.get("artifacts")
            if not isinstance(inventory, list):
                consistency_unassessed.append("Meridian manifest artifact inventory is missing or malformed.")
            else:
                absent_inventory = [name for name in _MODEL_INVENTORY_FILES if name not in inventory]
                if absent_inventory:
                    consistency_errors.append(
                        "Meridian manifest artifact inventory omits required files: "
                        + ", ".join(absent_inventory)
                    )
    consistency_status = (
        "FAIL" if consistency_errors
        else "NOT_ASSESSED" if consistency_unassessed
        else "PASS"
    )
    consistency_summary = (
        "Model manifest, data profile, data-quality dimensions and artifact inventory are consistent."
        if consistency_status == "PASS"
        else "Model manifest consistency checks failed: " + "; ".join(consistency_errors)
        if consistency_status == "FAIL"
        else "Model manifest consistency cannot be assessed: " + "; ".join(consistency_unassessed)
    )
    gates.append(
        _gate(
            "manifest_consistency",
            consistency_status,
            consistency_summary,
            ["run_manifest.json", "data_profile.json", "data_quality.json"],
        )
    )
    if consistency_status != "PASS":
        _finding(
            findings, "GOV-018", "CRITICAL" if consistency_status == "FAIL" else "HIGH",
            "Manifest integrity",
            "Model and dataset manifests are missing or inconsistent",
            "; ".join(consistency_errors + consistency_unassessed),
            "Conflicting run identity or panel metadata can attach valid-looking outputs to the wrong model/data run.",
            "Restore or recreate the complete evidence bundle from one run; align manifest dimensions and model artifact inventory before review.",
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

    # A profile label alone is insufficient: verify the actual standard sampling settings.
    if isinstance(meridian, dict) and meridian:
        profile_name = str(meridian.get("profile", "")).lower()
        decision_grade = meridian.get("decision_grade_sampling_profile") is True
        expected_sampling = {
            "chains": PROFILES["standard"].chains,
            "adapt_draws_per_chain": PROFILES["standard"].adapt,
            "burnin_draws_per_chain": PROFILES["standard"].burnin,
            "kept_draws_per_chain": PROFILES["standard"].draws,
            "prior_draws": PROFILES["standard"].prior_draws,
        }
        sampling_mismatches = [
            f"{key}={meridian.get(key)!r} (expected {expected})"
            for key, expected in expected_sampling.items()
            if meridian.get(key) != expected
        ]
        if profile_name == "standard" and decision_grade and not sampling_mismatches:
            gates.append(
                _gate(
                    "meridian_sampling",
                    "PASS",
                    "The manifest records the complete standard profile (4 chains, 1000 adapt, 500 burn-in, 1000 kept draws/chain and 500 prior draws); convergence is assessed separately.",
                    ["run_manifest.json"],
                )
            )
        elif profile_name == "smoke" or not decision_grade:
            gates.append(
                _gate(
                    "meridian_sampling",
                    "WARNING",
                    "The saved run is smoke or otherwise explicitly non-decision-grade.",
                    ["run_manifest.json"],
                )
            )
            _finding(
                findings,
                "GOV-004",
                "HIGH",
                "Bayesian estimation",
                "The Meridian run is not decision-grade",
                f"profile={profile_name or 'unknown'}, decision_grade_sampling_profile={decision_grade}",
                "Short sampling may not adequately explore the posterior and must not support channel or budget recommendations.",
                "Complete the standard sampling profile and review convergence, health and posterior diagnostics.",
            )
        elif sampling_mismatches:
            gates.append(
                _gate(
                    "meridian_sampling",
                    "FAIL",
                    "The run is labelled standard but one or more sampling settings conflict with the standard profile: "
                    + "; ".join(sampling_mismatches),
                    ["run_manifest.json"],
                )
            )
            _finding(
                findings,
                "GOV-004",
                "HIGH",
                "Bayesian estimation",
                "The claimed standard sampling profile is inconsistent",
                "; ".join(sampling_mismatches),
                "A mislabeled or altered sampling profile can make posterior diagnostics incomparable and unsuitable for independent review.",
                "Rerun or document the exact approved standard profile; do not label reduced sampling as standard.",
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

    posterior_status, posterior_summary, posterior_evidence, _posterior_details = _posterior_diagnostics(root)
    gates.append(
        _gate(
            "posterior_diagnostics",
            posterior_status,
            posterior_summary,
            posterior_evidence,
        )
    )
    if posterior_status != "PASS":
        severity = "HIGH" if posterior_status in {"FAIL", "NOT_ASSESSED"} else "MODERATE"
        _finding(
            findings,
            "GOV-014" if posterior_status == "NOT_ASSESSED" else "GOV-012",
            severity,
            "Posterior diagnostics",
            "Posterior convergence evidence is incomplete or requires remediation",
            posterior_summary,
            "Unverified or failed convergence undermines the reliability of posterior estimates and downstream ROI/allocation summaries.",
            "Preserve numeric R-hat and bulk ESS exports, reconcile them with posterior_diagnostics.json, and resolve convergence warnings before interpretation.",
        )

    diagnostic_present = [name for name in _DIAGNOSTIC_FILES if (root / name).is_file()]
    rhat_present = [name for name in _RHAT_EVIDENCE_FILES if (root / name).is_file()]
    if len(diagnostic_present) == len(_DIAGNOSTIC_FILES) and rhat_present:
        gates.append(
            _gate(
                "diagnostic_artifacts",
                "PASS",
                "Prior/posterior and model-fit diagnostic artifacts are present; numeric convergence is assessed in posterior_diagnostics.",
                [*diagnostic_present, *rhat_present],
            )
        )
    else:
        missing = [name for name in _DIAGNOSTIC_FILES if name not in diagnostic_present]
        if not rhat_present:
            missing.append("R-hat plot or numeric posterior diagnostic exports")
        gates.append(
            _gate(
                "diagnostic_artifacts",
                "NOT_ASSESSED",
                f"Required model diagnostic artifacts are missing: {missing}.",
            )
        )

    predictive_file = next(
        (
            root / name
            for name in ("predictive_accuracy.csv", "analyzer_predictive_accuracy.csv")
            if (root / name).is_file()
        ),
        None,
    )
    if predictive_file is None:
        predictive_status = "NOT_ASSESSED"
        predictive_summary = "Predictive accuracy metrics are missing."
        predictive_evidence: list[str] = []
    elif not _csv_has_data(predictive_file, require_numeric=True):
        predictive_status = "FAIL"
        predictive_summary = (
            f"{predictive_file.name} is empty, malformed or contains no finite numeric metric values."
        )
        predictive_evidence = [predictive_file.name]
    else:
        predictive_status = "PASS"
        predictive_summary = (
            f"{predictive_file.name} contains a readable header, data rows and finite numeric values; "
            "metric quality still requires analyst interpretation."
        )
        predictive_evidence = [predictive_file.name]
    gates.append(
        _gate("predictive_metrics", predictive_status, predictive_summary, predictive_evidence)
    )
    if predictive_status != "PASS":
        _finding(
            findings, "GOV-013", "HIGH", "Predictive evaluation",
            "Predictive accuracy evidence is missing or invalid",
            predictive_summary,
            "The model's out-of-sample predictive performance cannot be independently assessed.",
            "Export a non-empty predictive-accuracy table with finite numeric metrics from the same fitted run.",
        )

    allocation_files = ("budget_optimized.csv", "budget_nonoptimized.csv")
    missing_allocation = [
        name for name in allocation_files
        if not _csv_has_data(root / name, require_numeric=True)
    ]
    if missing_allocation:
        gates.append(
            _gate(
                "allocation_evidence",
                "NOT_ASSESSED",
                f"Allocation comparison exports are missing, empty, malformed or lack finite numeric values: {missing_allocation}.",
            )
        )
        _finding(
            findings,
            "GOV-007",
            "HIGH",
            "Budget allocation",
            "Allocation comparison evidence is incomplete",
            ", ".join(missing_allocation),
            "The optimized scenario cannot be independently compared with the historical allocation.",
            "Export non-empty optimized and non-optimized allocation tables from the same model run and inspect constraints and historical support.",
        )
    else:
        gates.append(
            _gate(
                "allocation_evidence",
                "PASS",
                "Optimized and non-optimized allocation tables contain non-empty, finite numeric exports; allocation validity still requires review.",
                list(allocation_files),
            )
        )

    sensitivity_present = [name for name in _SENSITIVITY_FILES if (root / name).is_file()]
    sensitivity_manifest, sensitivity_error = _read_json(root / "sensitivity_run_manifest.json")
    sensitivity_status = "NOT_ASSESSED"
    sensitivity_summary = "No recognized sensitivity-analysis evidence is present."
    sensitivity_evidence = sensitivity_present

    if sensitivity_manifest is not None:
        canonical_scenario_count = len(build_sensitivity_matrix())
        records = sensitivity_manifest.get("scenario_statuses")
        record_errors: list[str] = []
        expected_count = sensitivity_manifest.get("scenario_count")
        eligible_count = sensitivity_manifest.get("decision_evidence_eligible_scenarios")
        if expected_count != canonical_scenario_count or isinstance(expected_count, bool):
            record_errors.append(
                f"scenario_count must be exactly {canonical_scenario_count}, received {expected_count!r}."
            )
        if not isinstance(records, list) or len(records) != canonical_scenario_count:
            record_errors.append(
                f"scenario_statuses must contain exactly {canonical_scenario_count} records, received "
                f"{len(records) if isinstance(records, list) else 'a non-list value'}."
            )
            records = records if isinstance(records, list) else []
        record_ids: list[str] = []
        malformed_records = 0
        for item in records:
            if not isinstance(item, dict):
                malformed_records += 1
                continue
            scenario_id = item.get("scenario_id")
            if not isinstance(scenario_id, str) or not scenario_id.strip():
                malformed_records += 1
                continue
            record_ids.append(scenario_id)
            if str(item.get("status", "")).upper() != "COMPLETE":
                record_errors.append(f"{scenario_id} is not COMPLETE.")
            if item.get("decision_evidence_eligible") is not True:
                record_errors.append(f"{scenario_id} is not explicitly decision-evidence eligible.")
        if malformed_records:
            record_errors.append(f"{malformed_records} scenario record(s) are malformed or lack scenario_id.")
        if len(record_ids) != len(set(record_ids)):
            record_errors.append("scenario_statuses contains duplicate scenario_id values.")
        expected_scenario_ids = {item.scenario_id for item in build_sensitivity_matrix()}
        if set(record_ids) != expected_scenario_ids:
            missing_ids = sorted(expected_scenario_ids - set(record_ids))
            unexpected_ids = sorted(set(record_ids) - expected_scenario_ids)
            record_errors.append(
                f"Scenario IDs do not match the canonical matrix; missing={missing_ids}, unexpected={unexpected_ids}."
            )
        if eligible_count != canonical_scenario_count or isinstance(eligible_count, bool):
            record_errors.append(
                "decision_evidence_eligible_scenarios must be exactly "
                f"{canonical_scenario_count}, received {eligible_count!r}."
            )

        lineage = sensitivity_manifest.get("cross_workstream_lineage")
        if not isinstance(lineage, dict):
            lineage = sensitivity_manifest.get("sensitivity_cross_run_lineage")
        lineage_status = (
            str(lineage.get("status", "not_available")).lower()
            if isinstance(lineage, dict)
            else "not_available"
        )
        if lineage_status != "matched":
            record_errors.append(f"Cross-workstream provenance lineage is not matched ({lineage_status}).")

        # Consume the aggregator's companion register; do not reconstruct scenario metrics here.
        statuses_register, statuses_error = _read_json_list(root / "scenario_statuses.json")
        if statuses_register is None:
            record_errors.append(f"scenario_statuses.json is unavailable: {statuses_error}.")
        elif statuses_register != records:
            record_errors.append("scenario_statuses.json conflicts with scenario_statuses in the aggregator manifest.")

        failure_register, failure_error = _read_json_list(root / "scenario_failure_register.json")
        if failure_register is None:
            record_errors.append(f"scenario_failure_register.json is unavailable: {failure_error}.")
        elif failure_register:
            record_errors.append("scenario_failure_register.json contains unresolved scenario failures.")

        missing_outputs = [
            name for name in (
                "sensitivity_roi_mroi.csv",
                "sensitivity_allocations.csv",
                "sensitivity_predictive_accuracy.csv",
                "sensitivity_ranking_stability.csv",
            )
            if not _csv_has_data(root / name)
        ]
        if missing_outputs:
            record_errors.append("Aggregator output tables are missing, empty or malformed: " + ", ".join(missing_outputs) + ".")

        integration_status = str(
            sensitivity_manifest.get("evidence_integration_status", "")
        ).lower()
        if integration_status != "ready_for_review":
            record_errors.append(
                f"Aggregator evidence_integration_status is not ready_for_review ({integration_status or 'missing'})."
            )

        if record_errors:
            sensitivity_status = "FAIL" if any(
                "duplicate" in error or "conflicts" in error or "not matched" in error
                or "not ready_for_review" in error
                for error in record_errors
            ) else "WARNING"
            sensitivity_summary = "Sensitivity evidence is incomplete or inconsistent: " + "; ".join(record_errors)
        else:
            sensitivity_status = "PASS"
            sensitivity_summary = (
                f"All {canonical_scenario_count} unique canonical scenario records are COMPLETE and "
                "explicitly eligible; the aggregator register, output tables and matched provenance "
                "lineage are consistent."
            )
        sensitivity_evidence = [
            name for name in _SENSITIVITY_FILES if (root / name).is_file()
        ]
    elif sensitivity_error and (root / "sensitivity_run_manifest.json").exists():
        sensitivity_status = "FAIL"
        sensitivity_summary = f"Sensitivity manifest is malformed: {sensitivity_error}."
    elif sensitivity_present:
        sensitivity_status = "WARNING"
        sensitivity_summary = (
            "Sensitivity output files exist, but the canonical scenario eligibility manifest is unavailable."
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
            "HIGH",
            "Robustness",
            "Specification sensitivity is incomplete or not verified",
            sensitivity_summary,
            "Channel effects and the optimized mix may depend on adstock, lag, saturation or prior assumptions.",
            "Complete the full canonical sensitivity matrix, consume the aggregator's eligibility register and confirm matched provenance before interpreting ranking stability.",
        )
    elif not (root / "sensitivity_ranking_stability.csv").is_file():
        _finding(
            findings,
            "GOV-008",
            "HIGH",
            "Robustness",
            "Sensitivity ranking stability output is missing",
            "sensitivity_ranking_stability.csv is unavailable despite a complete scenario manifest.",
            "Channel ranking robustness cannot be reviewed.",
            "Restore the aggregator's ranking-stability table without rerunning or altering the sensitivity calculations.",
        )

    calibration, calibration_error = _read_json(root / "calibration_readiness.json")
    if calibration is None:
        calibration_status = "NOT_ASSESSED"
        calibration_summary = (
            f"Experiment calibration evidence is unavailable: {calibration_error}; no calibration is claimed."
        )
    else:
        calibration_state = str(calibration.get("status", "not_available")).upper()
        try:
            experiment_count = int(calibration.get("experiment_count", 0))
        except (TypeError, ValueError):
            experiment_count = -1
        if calibration_state == "NO_EXPERIMENTS_AVAILABLE" and experiment_count == 0:
            calibration_status = "WARNING"
            calibration_summary = (
                "No genuine experiment or lift-test evidence is available; the model remains uncalibrated."
            )
        elif experiment_count > 0:
            calibration_status = "WARNING"
            calibration_summary = (
                f"{experiment_count} experiment record(s) exist, but calibration and independent design/result review are not established."
            )
        else:
            calibration_status = "WARNING"
            calibration_summary = (
                f"Experiment calibration state={calibration_state}; calibration is not independently established."
            )
    gates.append(
        _gate(
            "experiment_calibration",
            calibration_status,
            calibration_summary,
            ["calibration_readiness.json"] if calibration is not None else [],
        )
    )

    _finding(
        findings,
        "SCOPE-001",
        "INFO",
        "Intended use",
        "The model uses simulated marketing data",
        "The pinned data source is Google's Meridian simulated geo-level panel.",
        "Results cannot establish real advertiser performance, real-world channel ROI or budget recommendations.",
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

    _validate_findings(findings)
    statuses = [item["status"] for item in gates]
    if "FAIL" in statuses:
        technical_readiness = "NOT_READY"
    elif any(status in {"NOT_ASSESSED", "WARNING"} for status in statuses):
        technical_readiness = "REVIEW_REQUIRED"
    else:
        technical_readiness = "READY_FOR_INDEPENDENT_REVIEW"

    assessment: dict[str, Any] = {
        "assessment_version": "1.1",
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
