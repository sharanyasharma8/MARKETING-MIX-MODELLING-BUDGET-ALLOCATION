"""Evidence coverage summary for independent geo experiments and budget review."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pandas as pd


def _read_json(source: Mapping[str, Any] | str | Path | None) -> Any:
    if source is None:
        return None
    if isinstance(source, Mapping):
        return dict(source)
    path = Path(source)
    if not path.is_file():
        raise FileNotFoundError(f"Evidence input not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def summarize_experiment_budget_evidence(
    registry_source: Mapping[str, Any] | str | Path | None,
    analysis_sources: list[Mapping[str, Any] | str | Path] | None,
    *,
    calibration_sources: list[Mapping[str, Any] | str | Path] | None = None,
    model_channels: list[str] | tuple[str, ...] = (),
) -> dict[str, Any]:
    """Summarize independently reviewed experiments without combining unlike studies.

    No ROI, lift or channel average is pooled. Each experiment remains a separate
    evidence row with its own study window, population, uncertainty and provenance.
    """
    registry = _read_json(registry_source)
    if registry is None:
        return {
            "status": "NOT_ASSESSED",
            "experiment_count": 0,
            "channel_coverage": {
                str(channel): {"experiment_count": 0, "coverage_status": "NO_EVIDENCE"}
                for channel in model_channels
            },
            "evidence_rows": [],
            "optimizer_modified": False,
            "interpretation": "No experiment evidence registry was supplied.",
            "decision_use_status": "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS",
        }
    if not isinstance(registry, list):
        raise ValueError("Experiment evidence registry must be a JSON list")
    if not analysis_sources:
        return {
            "status": "NOT_ASSESSED",
            "experiment_count": len(registry),
            "channel_coverage": {
                str(channel): {"experiment_count": 0, "coverage_status": "ANALYSIS_MISSING"}
                for channel in model_channels
            },
            "evidence_rows": [],
            "optimizer_modified": False,
            "interpretation": "Registered experiment IDs exist, but their completed analysis files were not supplied.",
            "decision_use_status": "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS",
        }

    analyses = []
    for source in analysis_sources:
        analysis = _read_json(source)
        if not isinstance(analysis, dict):
            raise ValueError("Each experiment analysis must be a JSON object")
        analyses.append(analysis)
    comparisons = []
    for source in calibration_sources or []:
        comparison = _read_json(source)
        if not isinstance(comparison, dict):
            raise ValueError("Each MMM comparison must be a JSON object")
        comparisons.append(comparison)

    analysis_by_id = {
        str(item.get("experiment_id")): item
        for item in analyses
        if item.get("experiment_id") is not None
    }
    comparison_by_id = {
        str(item.get("experiment_id")): item
        for item in comparisons
        if item.get("experiment_id") is not None
    }
    rows = []
    covered: dict[str, int] = {str(channel): 0 for channel in model_channels}
    for record in registry:
        if not isinstance(record, dict):
            raise ValueError("Each evidence registry item must be an object")
        experiment_id = str(record.get("experiment_id", "")).strip()
        analysis = analysis_by_id.get(experiment_id)
        if (
            not experiment_id
            or record.get("status") != "INDEPENDENTLY_REVIEWED"
            or record.get("synthetic") is not False
            or analysis is None
            or analysis.get("status") != "EXPERIMENT_ANALYSIS_COMPLETE"
            or analysis.get("synthetic") is not False
            or analysis.get("evidence_eligible") is not True
            or analysis.get("review_status") != "INDEPENDENTLY_REVIEWED"
        ):
            continue
        analysis_hash = hashlib.sha256(
            json.dumps(analysis, sort_keys=True).encode("utf-8")
        ).hexdigest()
        if analysis_hash != record.get("analysis_file_hash"):
            continue

        metadata = analysis.get("experiment_metadata", {})
        channel = str(metadata.get("channel_group", "")).strip()
        if not channel:
            continue
        covered[channel] = covered.get(channel, 0) + 1
        primary = analysis.get("primary_effect", {})
        comparison = comparison_by_id.get(experiment_id, {})
        rows.append(
            {
                "experiment_id": experiment_id,
                "channel_group": channel,
                "estimand": analysis.get("primary_estimand"),
                "primary_estimator": analysis.get("primary_estimator"),
                "kpi_definition": metadata.get("kpi_definition"),
                "kpi_unit": metadata.get("kpi_unit"),
                "population_definition": metadata.get("population_definition"),
                "pre_period_start": metadata.get("pre_period_start"),
                "pre_period_end": metadata.get("pre_period_end"),
                "treatment_start": metadata.get("treatment_start"),
                "treatment_end": metadata.get("treatment_end"),
                "geography_count": analysis.get("geography_count"),
                "treatment_geographies": analysis.get("treatment_geographies"),
                "control_geographies": analysis.get("control_geographies"),
                "treatment_start": metadata.get("treatment_start"),
                "treatment_end": metadata.get("treatment_end"),
                "incremental_kpi_per_1000": primary.get("estimate"),
                "confidence_interval_low": primary.get("ci_low"),
                "confidence_interval_high": primary.get("ci_high"),
                "incremental_percent_lift": primary.get("incremental_percent_lift"),
                "randomization_p_value": analysis.get("randomization_inference", {}).get("p_value"),
                "analysis_warnings": analysis.get("warnings", []),
                "small_cluster_warning": (
                    "Fewer than 20 independent geographies"
                    if int(analysis.get("geography_count", 0)) < 20
                    else None
                ),
                "calibration_status": comparison.get("status", "NOT_ASSESSED"),
                "mmm_experiment_difference": comparison.get(
                    "difference_mmm_median_minus_experiment"
                ),
                "posterior_direction_probability": comparison.get(
                    "posterior_probability_of_experimental_effect_direction"
                ),
                "source": record.get("source"),
                "review": record.get("review"),
            }
        )

    channel_coverage = {}
    for channel in model_channels:
        count = covered.get(str(channel), 0)
        channel_coverage[str(channel)] = {
            "experiment_count": count,
            "coverage_status": "COVERED" if count > 0 else "NO_EVIDENCE",
        }
    for channel, count in covered.items():
        channel_coverage.setdefault(
            channel,
            {
                "experiment_count": count,
                "coverage_status": "COVERED" if count > 0 else "NO_EVIDENCE",
            },
        )

    status = "EXPERIMENTAL_EVIDENCE_AVAILABLE" if rows else "NOT_ASSESSED"
    return {
        "status": status,
        "experiment_count": len(rows),
        "channel_coverage": channel_coverage,
        "evidence_rows": rows,
        "pooling_performed": False,
        "optimizer_modified": False,
        "automatic_prior_update": False,
        "warnings": [
            "Experiments are reported separately. Effects are not pooled across different populations, interventions or windows.",
            "Evidence in one channel or geography does not establish universal channel ROI.",
            "A completed experiment analysis is not automatically a validated MMM calibration.",
        ],
        "interpretation": (
            "The report identifies where independent experiment evidence exists and where it is missing. "
            "It does not change the optimizer or turn a study into a universal ROI assumption."
        ),
        "decision_use_status": "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS",
    }


def write_experiment_budget_evidence(
    result: dict[str, Any],
    output_dir: str | Path,
) -> tuple[Path, Path]:
    """Write channel coverage and experiment-level evidence without pooling."""
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    json_path = output / "experiment_budget_evidence.json"
    csv_path = output / "experiment_budget_evidence.csv"
    report_path = output / "experiment_budget_evidence.md"
    json_path.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    pd.DataFrame(result.get("evidence_rows", [])).to_csv(csv_path, index=False)

    lines = [
        "# Experiment evidence for budget review",
        "",
        f"**Status: {result.get('status', 'NOT_ASSESSED')}.**",
        f"**Reviewed experiment count: {result.get('experiment_count', 0)}.**",
        "",
        "## Channel evidence coverage",
        "",
        "| Channel | Reviewed experiment count | Coverage |",
        "|---|---:|---|",
    ]
    for channel, details in sorted(result.get("channel_coverage", {}).items()):
        lines.append(
            f"| {channel} | {details.get('experiment_count', 0)} | {details.get('coverage_status')} |"
        )
    if not result.get("channel_coverage"):
        lines.append("| No channel coverage supplied | 0 | NOT_ASSESSED |")
    lines.extend(["", "## Interpretation", "", result.get("interpretation", "")])
    if result.get("warnings"):
        lines.extend(["", "## Limitations", ""])
        lines.extend(f"- {warning}" for warning in result["warnings"])
    lines.extend(
        [
            "",
            "The budget optimizer is unchanged. No experiment estimate is converted into a universal ROI assumption.",
            "The project remains NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS.",
            "",
        ]
    )
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return json_path, csv_path
