"""Strict comparison of geo-experiment effects with aligned MMM posterior draws."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .experiment_analysis import _json_safe

ALIGNMENT_FIELDS = (
    "kpi_definition",
    "kpi_unit",
    "population_definition",
    "geographies",
    "channel_group",
    "pre_period_start",
    "pre_period_end",
    "baseline_covariates",
    "treatment_definition",
    "treatment_start",
    "treatment_end",
    "post_period_start",
    "post_period_end",
    "exposure_definition",
    "spend_definition",
    "estimand",
    "counterfactual_definition",
)


def _read_mapping(source: Mapping[str, Any] | str | Path) -> dict[str, Any]:
    if isinstance(source, Mapping):
        return dict(source)
    payload = json.loads(Path(source).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Metadata source must contain a JSON object")
    return payload


def _read_registry(source: list[dict[str, Any]] | str | Path | None) -> list[dict[str, Any]] | None:
    if source is None:
        return None
    if isinstance(source, list):
        payload = source
    else:
        payload = json.loads(Path(source).read_text(encoding="utf-8"))
    if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
        raise ValueError("Experiment evidence registry must contain a JSON list of objects")
    return payload


def _canonical_json_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _canonical_json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_canonical_json_value(item) for item in value]
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, Path):
        return str(value)
    return value


def _draw_array(source: Any) -> np.ndarray:
    if isinstance(source, pd.DataFrame):
        if "posterior_effect" not in source:
            raise ValueError("Posterior draw CSV must contain posterior_effect")
        values = source["posterior_effect"].to_numpy(dtype=float)
    elif isinstance(source, (str, Path)):
        frame = pd.read_csv(source)
        if "posterior_effect" not in frame:
            raise ValueError("Posterior draw CSV must contain posterior_effect")
        values = frame["posterior_effect"].to_numpy(dtype=float)
    else:
        values = np.asarray(source, dtype=float)
    values = values.reshape(-1)
    if len(values) < 100 or not np.isfinite(values).all():
        raise ValueError("At least 100 finite posterior effect draws are required")
    return values


def _not_comparable(reasons: list[str]) -> dict[str, Any]:
    return {
        "status": "NOT_COMPARABLE",
        "calibration_claimed": False,
        "reasons": reasons,
        "interpretation": (
            "The available experimental and model evidence do not represent the same "
            "estimand. No calibration comparison was calculated."
        ),
    }


def compare_experiment_with_mmm_posterior(
    experiment_result: Mapping[str, Any] | None,
    experiment_manifest_source: Mapping[str, Any] | str | Path | None,
    mmm_posterior_draws: Any | None,
    mmm_metadata_source: Mapping[str, Any] | str | Path | None,
    evidence_registry_source: list[dict[str, Any]] | str | Path | None = None,
) -> dict[str, Any]:
    """Compare posterior draws for an experimental estimand with a genuine experiment.

    Historical ROI summaries, channel means and generic predictive draws are not
    substitutes for posterior draws of the exact experiment estimand.
    """
    if (
        experiment_result is None
        or experiment_manifest_source is None
        or mmm_posterior_draws is None
        or mmm_metadata_source is None
    ):
        return {
            "status": "NOT_ASSESSED",
            "calibration_claimed": False,
            "message": "A genuine experiment and aligned MMM posterior draws were not supplied.",
        }

    experiment_manifest = _read_mapping(experiment_manifest_source)
    mmm_metadata = _read_mapping(mmm_metadata_source)
    if experiment_manifest.get("synthetic") is not False:
        return _not_comparable(
            ["Synthetic and design-only assignments cannot be used for calibration."]
        )
    if experiment_result.get("status") != "EXPERIMENT_ANALYSIS_COMPLETE":
        return _not_comparable(
            ["A completed analysis of genuine randomized experiment observations is required."]
        )
    if experiment_result.get("synthetic") is not False:
        return _not_comparable(["The experiment analysis is marked synthetic."])
    if experiment_result.get("evidence_eligible") is not True or experiment_result.get(
        "review_status"
    ) != "INDEPENDENTLY_REVIEWED":
        return _not_comparable(
            ["The experiment analysis has not been independently reviewed and registered."]
        )
    review = experiment_result.get("independent_review")
    if not isinstance(review, Mapping) or not all(
        isinstance(review.get(key), str) and review[key].strip()
        for key in ("reviewed_by", "review_reference", "reviewed_at")
    ):
        return _not_comparable(
            ["The independent review record is missing reviewer identity, reference or date."]
        )
    if experiment_result.get("experiment_id") != experiment_manifest.get("experiment_id"):
        return _not_comparable(["The analysed experiment ID does not match the supplied manifest."])
    if experiment_result.get("primary_estimand") != experiment_manifest.get("estimand"):
        return _not_comparable(["The analysed primary estimand does not match the supplied manifest."])
    if experiment_result.get("primary_estimator") != experiment_manifest.get("primary_estimator"):
        return _not_comparable(["The analysed primary estimator does not match the supplied manifest."])
    analysis_metadata = experiment_result.get("experiment_metadata")
    if not isinstance(analysis_metadata, Mapping):
        return _not_comparable(["The experiment analysis metadata are missing or malformed."])
    metadata_mismatches = []
    for field in ALIGNMENT_FIELDS:
        if field == "estimand":
            continue
        analysis_value = analysis_metadata.get(field)
        manifest_value = experiment_manifest.get(field)
        if field == "geographies":
            analysis_value = sorted(str(value) for value in (analysis_value or []))
            manifest_value = sorted(str(value) for value in (manifest_value or []))
        if analysis_value != manifest_value:
            metadata_mismatches.append(field)
    if metadata_mismatches:
        return _not_comparable(
            [f"Analysis metadata do not match the manifest for: {metadata_mismatches}."]
        )
    estimators = experiment_result.get("estimators")
    primary_name = experiment_result.get("primary_estimator")
    primary_effect = experiment_result.get("primary_effect")
    if (
        not isinstance(estimators, Mapping)
        or not isinstance(primary_effect, Mapping)
        or not isinstance(estimators.get(primary_name), Mapping)
        or any(
            key not in estimators[primary_name]
            or estimators[primary_name][key] != value
            for key, value in primary_effect.items()
        )
    ):
        return _not_comparable(
            ["The reported primary effect fields do not match the selected estimator output."]
        )

    provenance = experiment_result.get("provenance", {})
    if not isinstance(provenance, Mapping):
        return _not_comparable(["The analysis provenance is missing or malformed."])
    manifest_hash = hashlib.sha256(
        json.dumps(
            _json_safe(experiment_manifest),
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    if provenance.get("manifest_sha256") != manifest_hash:
        return _not_comparable(
            ["The analysis provenance does not match the supplied experiment manifest."]
        )
    if provenance.get("source_verified_from_file") is not True:
        return _not_comparable(
            ["The original experiment observation file was not checksum-verified."]
        )
    manifest_source = experiment_manifest.get("source")
    if not isinstance(manifest_source, Mapping):
        return _not_comparable(["The experiment manifest source provenance is missing or malformed."])
    if provenance.get("source_sha256") != str(manifest_source.get("sha256", "")):
        return _not_comparable(
            ["The analysed observation checksum does not match the experiment manifest."]
        )
    try:
        registry = _read_registry(evidence_registry_source)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        return {
            "status": "DATA_INVALID",
            "calibration_claimed": False,
            "reasons": [str(exc)],
        }
    if registry is None:
        return _not_comparable(
            ["The independently reviewed experiment evidence registry was not supplied."]
        )
    registry_ids = [str(item.get("experiment_id", "")).strip() for item in registry]
    if any(not identifier for identifier in registry_ids) or len(registry_ids) != len(
        set(registry_ids)
    ):
        return {
            "status": "DATA_INVALID",
            "calibration_claimed": False,
            "reasons": ["The evidence registry contains missing or duplicate experiment IDs."],
        }
    analysis_payload = {
        key: value for key, value in experiment_result.items() if not key.startswith("_")
    }
    analysis_hash = hashlib.sha256(
        json.dumps(
            _json_safe(analysis_payload),
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    registry_record = next(
        (
            item
            for item in registry
            if str(item.get("experiment_id", "")) == str(experiment_manifest["experiment_id"])
        ),
        None,
    )
    if (
        registry_record is None
        or registry_record.get("status") != "INDEPENDENTLY_REVIEWED"
        or registry_record.get("synthetic") is not False
        or registry_record.get("version") != experiment_manifest.get("version")
        or registry_record.get("source") != experiment_manifest.get("source")
        or registry_record.get("manifest_sha256") != manifest_hash
        or registry_record.get("pre_analysis_plan_reference")
        != experiment_manifest.get("pre_analysis_plan_reference")
        or registry_record.get("analysis_file_hash") != analysis_hash
        or registry_record.get("review") != review
    ):
        return _not_comparable(
            [
                "The evidence registry does not contain a matching independently reviewed "
                "record and analysis hash for this experiment."
            ]
        )

    posterior_kind = str(mmm_metadata.get("posterior_kind", "")).strip().lower()
    if posterior_kind != "experimental_estimand_posterior":
        return _not_comparable(
            [
                "The supplied posterior is not identified as draws for the experimental estimand. "
                "Historical ROI, historical mROI and channel-summary exports are not comparable."
            ]
        )

    reasons = []
    for field in ALIGNMENT_FIELDS:
        experiment_value = experiment_manifest.get(field)
        mmm_value = mmm_metadata.get(field)
        if field == "geographies":
            experiment_value = sorted(str(value) for value in (experiment_value or []))
            mmm_value = sorted(str(value) for value in (mmm_value or []))
        if experiment_value != mmm_value:
            reasons.append(
                f"Alignment mismatch for {field}: experiment={experiment_value!r}, "
                f"MMM posterior={mmm_value!r}."
            )
    if reasons:
        return _not_comparable(reasons)

    if not isinstance(mmm_posterior_draws, (str, Path)) or not Path(
        mmm_posterior_draws
    ).is_file():
        return {
            "status": "DATA_INVALID",
            "calibration_claimed": False,
            "reasons": [
                "Calibration requires a persisted posterior-draw CSV so its original file checksum can be verified."
            ],
        }
    posterior_path = Path(mmm_posterior_draws)
    posterior_source_sha256 = hashlib.sha256(posterior_path.read_bytes()).hexdigest()
    if mmm_metadata.get("posterior_draws_sha256") != posterior_source_sha256:
        return {
            "status": "DATA_INVALID",
            "calibration_claimed": False,
            "reasons": ["The posterior-draw CSV does not match its declared SHA-256 checksum."],
        }
    model_run_reference = mmm_metadata.get("posterior_model_run_reference")
    model_artifact_sha256 = mmm_metadata.get("posterior_model_artifact_sha256")
    if not isinstance(model_run_reference, str) or not model_run_reference.strip():
        return {
            "status": "DATA_INVALID",
            "calibration_claimed": False,
            "reasons": ["A traceable posterior model-run reference is required."],
        }
    if (
        not isinstance(model_artifact_sha256, str)
        or len(model_artifact_sha256) != 64
        or any(character not in "0123456789abcdefABCDEF" for character in model_artifact_sha256)
    ):
        return {
            "status": "DATA_INVALID",
            "calibration_claimed": False,
            "reasons": ["A valid SHA-256 checksum for the source model artifact is required."],
        }
    try:
        draws = _draw_array(posterior_path)
    except (OSError, TypeError, ValueError) as exc:
        return {
            "status": "DATA_INVALID",
            "calibration_claimed": False,
            "reasons": [str(exc)],
        }

    primary = experiment_result.get("primary_effect")
    if not isinstance(primary, Mapping):
        return _not_comparable(["The experiment analysis does not contain a pre-specified primary effect."])
    try:
        estimate = float(primary["estimate"])
        exp_low = float(primary["ci_low"])
        exp_high = float(primary["ci_high"])
    except (KeyError, TypeError, ValueError):
        return {
            "status": "DATA_INVALID",
            "calibration_claimed": False,
            "reasons": ["The primary experimental effect or confidence interval is missing or invalid."],
        }
    if (
        not np.isfinite([estimate, exp_low, exp_high]).all()
        or exp_low > exp_high
        or not exp_low <= estimate <= exp_high
    ):
        return {
            "status": "DATA_INVALID",
            "calibration_claimed": False,
            "reasons": ["The primary experimental estimate and confidence interval are inconsistent."],
        }
    posterior_90_low, posterior_median, posterior_90_high = np.quantile(
        draws, [0.05, 0.50, 0.95]
    )
    posterior_95_low, _, posterior_95_high = np.quantile(
        draws, [0.025, 0.50, 0.975]
    )
    posterior_mean = float(np.mean(draws))
    difference = float(posterior_median - estimate)
    relative_difference = (
        float(difference / abs(estimate)) if not np.isclose(estimate, 0.0) else None
    )
    direction_probability = (
        float(np.mean(draws > 0))
        if estimate > 0
        else float(np.mean(draws < 0))
        if estimate < 0
        else None
    )
    calibration_ratio = (
        float(estimate / posterior_median)
        if not np.isclose(posterior_median, 0.0)
        else None
    )
    exp_point_in_interval = bool(posterior_95_low <= estimate <= posterior_95_high)
    intervals_overlap = bool(
        max(exp_low, posterior_95_low) <= min(exp_high, posterior_95_high)
    )
    status = "CALIBRATION_COMPLETE" if intervals_overlap else "CALIBRATION_FAILED"

    return {
        "status": status,
        "calibration_claimed": False,
        "comparison_complete": True,
        "experiment_id": experiment_manifest.get("experiment_id"),
        "estimand": experiment_manifest["estimand"],
        "manifest_sha256": manifest_hash,
        "analysis_file_hash": analysis_hash,
        "effect_scale": experiment_manifest["kpi_unit"],
        "experimental_effect": estimate,
        "experimental_95_percent_confidence_interval": [exp_low, exp_high],
        "mmm_posterior_mean": posterior_mean,
        "mmm_posterior_median": float(posterior_median),
        "mmm_90_percent_credible_interval": [
            float(posterior_90_low),
            float(posterior_90_high),
        ],
        "mmm_95_percent_credible_interval": [
            float(posterior_95_low),
            float(posterior_95_high),
        ],
        "comparison_interval_level": (
            "95% experimental confidence interval versus 95% MMM credible interval"
        ),
        "posterior_draws_sha256": posterior_source_sha256,
        "posterior_model_run_reference": model_run_reference.strip(),
        "posterior_model_artifact_sha256": model_artifact_sha256.lower(),
        "difference_mmm_median_minus_experiment": difference,
        "relative_difference_vs_experiment": relative_difference,
        "experimental_estimate_inside_mmm_credible_interval": exp_point_in_interval,
        "experimental_and_mmm_intervals_overlap": intervals_overlap,
        "posterior_probability_of_experimental_effect_direction": direction_probability,
        "calibration_ratio_experiment_over_mmm_median": calibration_ratio,
        "posterior_draw_count": int(len(draws)),
        "alignment": {field: experiment_manifest[field] for field in ALIGNMENT_FIELDS},
        "interpretation": (
            "CALIBRATION_COMPLETE means the aligned comparison was computed. It does not "
            "mean the model has been validated or approved. CALIBRATION_FAILED means the "
            "experimental confidence interval and MMM credible interval do not overlap; "
            "the underlying study design and posterior estimand still require independent review."
            if status == "CALIBRATION_FAILED"
            else
            "The intervals overlap for this aligned comparison. One experiment is not proof "
            "of general calibration across channels, geographies or time periods."
        ),
    }


def write_calibration_comparison(
    result: dict[str, Any],
    output_dir: str | Path,
) -> Path:
    """Write machine-readable and plain-language comparison results."""
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    path = output / "mmm_experiment_comparison.json"
    report_path = output / "mmm_experiment_comparison.md"
    path.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    lines = [
        "# MMM and experiment comparison",
        "",
        f"**Status: {result.get('status', 'NOT_ASSESSED')}.**",
        "",
        "This report does not approve the model or establish calibration across other channels, geographies or periods.",
    ]
    if result.get("status") == "NOT_ASSESSED":
        lines.append(str(result.get("message", "The required evidence was not supplied.")))
    if result.get("reasons"):
        lines.extend(["", "## Reasons", ""])
        lines.extend(f"- {reason}" for reason in result["reasons"])
    if result.get("status") in {"CALIBRATION_COMPLETE", "CALIBRATION_FAILED"}:
        lines.extend(
            [
                "",
                f"- Experimental effect: {result.get('experimental_effect')}",
                f"- Experimental 95% confidence interval: {result.get('experimental_95_percent_confidence_interval')}",
                f"- MMM posterior mean: {result.get('mmm_posterior_mean')}",
                f"- MMM 90% credible interval: {result.get('mmm_90_percent_credible_interval')}",
                f"- MMM 95% credible interval: {result.get('mmm_95_percent_credible_interval')}",
                f"- Difference: {result.get('difference_mmm_median_minus_experiment')}",
                f"- Posterior probability of the experimental effect direction: {result.get('posterior_probability_of_experimental_effect_direction')}",
                f"- Interval overlap: {result.get('experimental_and_mmm_intervals_overlap')}",
            ]
        )
    if result.get("interpretation"):
        lines.extend(["", str(result["interpretation"])])
    lines.extend(
        [
            "",
            "The project remains NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS.",
            "",
        ]
    )
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return path
