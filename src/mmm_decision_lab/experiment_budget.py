"""Evidence coverage summary for independent geo experiments and budget review."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from datetime import UTC, datetime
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


def _channel_comparisons(evidence_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build descriptive channel comparisons only for aligned experiment estimands."""
    alignment_fields = (
        "estimand",
        "primary_estimator",
        "kpi_definition",
        "kpi_unit",
        "population_definition",
        "geographies",
        "pre_period_start",
        "pre_period_end",
        "baseline_covariates",
        "treatment_start",
        "treatment_end",
        "post_period_start",
        "post_period_end",
        "counterfactual_definition",
        "exposure_definition",
        "spend_definition",
    )
    comparisons = []
    for left_index, left in enumerate(evidence_rows):
        for right in evidence_rows[left_index + 1 :]:
            if left.get("channel_group") == right.get("channel_group"):
                continue
            if any(left.get(field) != right.get(field) for field in alignment_fields):
                continue
            left_effect = left.get("incremental_kpi_per_1000")
            right_effect = right.get("incremental_kpi_per_1000")
            if left_effect is None or right_effect is None:
                continue
            low_a, high_a = left.get("confidence_interval_low"), left.get(
                "confidence_interval_high"
            )
            low_b, high_b = right.get("confidence_interval_low"), right.get(
                "confidence_interval_high"
            )
            intervals_overlap = (
                None
                if None in (low_a, high_a, low_b, high_b)
                else bool(max(low_a, low_b) <= min(high_a, high_b))
            )
            comparisons.append(
                {
                    "comparison_type": "DESCRIPTIVE_ONLY",
                    "channel_a": left["channel_group"],
                    "channel_b": right["channel_group"],
                    "experiment_a": left["experiment_id"],
                    "experiment_b": right["experiment_id"],
                    "estimand": left["estimand"],
                    "kpi_unit": left["kpi_unit"],
                    "incremental_effect_a_per_1000": left_effect,
                    "incremental_effect_b_per_1000": right_effect,
                    "difference_a_minus_b_per_1000": float(left_effect - right_effect),
                    "confidence_interval_a": [low_a, high_a],
                    "confidence_interval_b": [low_b, high_b],
                    "intervals_overlap_descriptively": intervals_overlap,
                    "significance_test_performed": False,
                    "interpretation": (
                        "The aligned study estimates are shown side by side. This descriptive "
                        "comparison is not a statistical test of the difference between channels."
                    ),
                }
            )
    return comparisons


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

    analysis_ids = [
        str(item.get("experiment_id"))
        for item in analyses
        if item.get("experiment_id") is not None
    ]
    comparison_ids = [
        str(item.get("experiment_id"))
        for item in comparisons
        if item.get("experiment_id") is not None
    ]
    if len(analysis_ids) != len(set(analysis_ids)):
        raise ValueError("Duplicate experiment IDs were supplied in analysis_sources")
    if len(comparison_ids) != len(set(comparison_ids)):
        raise ValueError("Duplicate experiment IDs were supplied in calibration_sources")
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
    registry_exclusions = []
    covered: dict[str, int] = {str(channel): 0 for channel in model_channels}
    for record in registry:
        if not isinstance(record, dict):
            raise ValueError("Each evidence registry item must be an object")
        experiment_id = str(record.get("experiment_id", "")).strip()
        analysis = analysis_by_id.get(experiment_id)
        exclusion_reason = None
        if not experiment_id:
            exclusion_reason = "EXPERIMENT_ID_MISSING"
        elif record.get("status") != "INDEPENDENTLY_REVIEWED":
            exclusion_reason = "REGISTRY_REVIEW_NOT_COMPLETE"
        elif record.get("synthetic") is not False:
            exclusion_reason = "SYNTHETIC_REGISTRY_RECORD"
        elif analysis is None:
            exclusion_reason = "ANALYSIS_FILE_NOT_SUPPLIED"
        elif analysis.get("status") != "EXPERIMENT_ANALYSIS_COMPLETE":
            exclusion_reason = "EXPERIMENT_ANALYSIS_NOT_COMPLETE"
        elif analysis.get("synthetic") is not False:
            exclusion_reason = "SYNTHETIC_ANALYSIS"
        elif analysis.get("evidence_eligible") is not True or analysis.get(
            "review_status"
        ) != "INDEPENDENTLY_REVIEWED":
            exclusion_reason = "ANALYSIS_NOT_INDEPENDENTLY_REVIEWED"
        metadata = analysis.get("experiment_metadata", {}) if analysis else {}
        provenance = analysis.get("provenance", {}) if analysis else {}
        if exclusion_reason is None and analysis.get("experiment_id") != experiment_id:
            exclusion_reason = "ANALYSIS_EXPERIMENT_ID_MISMATCH"
        elif exclusion_reason is None and (
            not isinstance(metadata, Mapping)
            or record.get("version") != metadata.get("version")
        ):
            exclusion_reason = "REGISTRY_VERSION_MISMATCH"
        elif exclusion_reason is None and (
            not isinstance(analysis.get("independent_review"), Mapping)
            or analysis.get("independent_review") != record.get("review")
        ):
            exclusion_reason = "REGISTRY_REVIEW_MISMATCH"
        elif exclusion_reason is None and not isinstance(provenance, Mapping):
            exclusion_reason = "ANALYSIS_PROVENANCE_MISSING"
        elif exclusion_reason is None and (
            provenance.get("source_verified_from_file") is not True
            or provenance.get("source_kind") != "observed_experiment"
        ):
            exclusion_reason = "OBSERVED_SOURCE_NOT_VERIFIED"
        elif exclusion_reason is None and (
            record.get("manifest_sha256") != provenance.get("manifest_sha256")
        ):
            exclusion_reason = "REGISTRY_MANIFEST_MISMATCH"
        elif exclusion_reason is None and (
            not isinstance(record.get("source"), Mapping)
            or record["source"].get("kind") != provenance.get("source_kind")
            or record["source"].get("sha256") != provenance.get("source_sha256")
        ):
            exclusion_reason = "REGISTRY_SOURCE_MISMATCH"
        if exclusion_reason is not None:
            registry_exclusions.append(
                {"experiment_id": experiment_id or None, "reason": exclusion_reason}
            )
            continue

        analysis_hash = hashlib.sha256(
            json.dumps(analysis, sort_keys=True).encode("utf-8")
        ).hexdigest()
        if analysis_hash != record.get("analysis_file_hash"):
            registry_exclusions.append(
                {"experiment_id": experiment_id, "reason": "ANALYSIS_HASH_MISMATCH"}
            )
            continue

        metadata = analysis.get("experiment_metadata", {})
        channel = str(metadata.get("channel_group", "")).strip()
        if not channel:
            registry_exclusions.append(
                {"experiment_id": experiment_id, "reason": "CHANNEL_GROUP_MISSING"}
            )
            continue
        covered[channel] = covered.get(channel, 0) + 1
        primary = analysis.get("primary_effect", {})
        comparison = comparison_by_id.get(experiment_id, {})
        comparison_integrity = "NOT_SUPPLIED"
        if comparison:
            comparison_matches_analysis = (
                comparison.get("analysis_file_hash") == analysis_hash
                and comparison.get("manifest_sha256") == record.get("manifest_sha256")
                and comparison.get("experiment_id") == experiment_id
                and comparison.get("estimand") == analysis.get("primary_estimand")
            )
            if comparison_matches_analysis and comparison.get("status") in {
                "CALIBRATION_COMPLETE",
                "CALIBRATION_FAILED",
            }:
                comparison_integrity = "MATCHED_TO_REGISTERED_ANALYSIS"
            else:
                comparison = {}
                comparison_integrity = "STALE_OR_UNVERIFIED_COMPARISON"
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
                "post_period_start": metadata.get("post_period_start"),
                "post_period_end": metadata.get("post_period_end"),
                "counterfactual_definition": metadata.get("counterfactual_definition"),
                "exposure_definition": metadata.get("exposure_definition"),
                "spend_definition": metadata.get("spend_definition"),
                "geographies": sorted(str(geo) for geo in metadata.get("geographies", [])),
                "geography_count": analysis.get("geography_count"),
                "treatment_geographies": analysis.get("treatment_geographies"),
                "control_geographies": analysis.get("control_geographies"),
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
                "calibration_provenance_status": comparison_integrity,
                "mmm_experiment_difference": comparison.get(
                    "difference_mmm_median_minus_experiment"
                ),
                "posterior_direction_probability": comparison.get(
                    "posterior_probability_of_experimental_effect_direction"
                ),
                "evidence_age_days": (
                    (
                        datetime.now(UTC).date()
                        - pd.Timestamp(metadata["treatment_end"]).date()
                    ).days
                    if metadata.get("treatment_end")
                    else None
                ),
                "age_reference": "treatment_end",
                "source": record.get("source"),
                "review": record.get("review"),
                "reviewed_at": (record.get("review") or {}).get("reviewed_at"),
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
    descriptive_comparisons = _channel_comparisons(rows)
    return {
        "status": status,
        "experiment_count": len(rows),
        "registry_record_count": len(registry),
        "excluded_registry_record_count": len(registry_exclusions),
        "registry_exclusions": registry_exclusions,
        "channel_coverage": channel_coverage,
        "evidence_rows": rows,
        "descriptive_channel_comparisons": descriptive_comparisons,
        "pooling_performed": False,
        "optimizer_modified": False,
        "automatic_prior_update": False,
        "warnings": [
            "Experiments are reported separately. Effects are not pooled across different populations, interventions or windows.",
            "Evidence in one channel or geography does not establish universal channel ROI.",
            "A completed experiment analysis is not automatically a validated MMM calibration.",
            "Descriptive channel comparisons are shown only when the study scope and estimands align. No between-channel significance test is performed.",
            (
                f"{len(registry_exclusions)} registry record(s) were excluded from the budget summary. "
                "Review registry_exclusions for the reason codes."
                if registry_exclusions
                else "All registry records passed the budget-summary integrity filters."
            ),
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
    comparisons = result.get("descriptive_channel_comparisons", [])
    if comparisons:
        lines.extend(
            [
                "",
                "## Descriptive channel comparisons",
                "",
                "| Channel A | Channel B | Effect A per 1,000 | Effect B per 1,000 | Difference A minus B |",
                "|---|---|---:|---:|---:|",
            ]
        )
        for comparison in comparisons:
            lines.append(
                f"| {comparison['channel_a']} | {comparison['channel_b']} | "
                f"{comparison['incremental_effect_a_per_1000']:.2f} | "
                f"{comparison['incremental_effect_b_per_1000']:.2f} | "
                f"{comparison['difference_a_minus_b_per_1000']:.2f} |"
            )
        lines.append(
            "These comparisons are descriptive only. They do not test statistical differences between channels."
        )
    if result.get("evidence_rows"):
        lines.extend(["", "## Evidence freshness", ""])
        for row in result["evidence_rows"]:
            lines.append(
                f"- {row['experiment_id']}: {row.get('evidence_age_days')} days since treatment end; "
                f"independent review dated {row.get('reviewed_at')}."
            )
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
