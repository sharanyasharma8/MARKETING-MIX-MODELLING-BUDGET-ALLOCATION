"""Assemble immutable saved Actions artifacts into mmm-review input directories.

This is an artifact-preparation utility only. It never fits Meridian, runs MCMC,
changes an analysis result, or marks an unavailable assessment as successful.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any


def _find_file(root: Path, filename: str) -> Path:
    matches = sorted(path for path in root.rglob(filename) if path.is_file())
    if not matches:
        raise FileNotFoundError(f"{filename} was not found beneath {root}")
    if len(matches) > 1:
        raise ValueError(
            f"Expected one {filename} beneath {root}, found {len(matches)}: "
            + ", ".join(str(path) for path in matches)
        )
    return matches[0]


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def _copy_directory(source: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    for item in source.iterdir():
        target = destination / item.name
        if item.is_file():
            shutil.copy2(item, target)
        elif item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True)


def _geo_contract(manifest: dict[str, Any]) -> dict[str, Any]:
    return {
        "dataset_source": manifest.get("dataset_source"),
        "sampling": manifest.get("sampling"),
        "geographic_split": manifest.get("geographic_split"),
        "input_panel": manifest.get("input_panel"),
    }


TRANSPORTABILITY_RUN_ID = 47529071237
TRANSPORTABILITY_ARTIFACT_ID = 15936536943
TRANSPORTABILITY_ARTIFACT_SHA256 = (
    "sha256:87ea3ff8a0d6012ce58cd32d0d23163b44c2a0b086bc7073ae3fb8bc2c039dfc"
)
TRANSPORTABILITY_PREDICTIVE_RUN_ID = 47321619817
TRANSPORTABILITY_PREDICTIVE_ARTIFACT_ID = 15834061297
TRANSPORTABILITY_PANEL_SHA256 = (
    "3c89719240dfac038d58664285ffd68affbcaadef07f9d4c02c8dc485b007709"
)
TRANSPORTABILITY_HELDOUT_GEOS = [
    "Geo0", "Geo11", "Geo14", "Geo20", "Geo21", "Geo24", "Geo3", "Geo34"
]


def _copy_file(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def _transportability_summary(
    findings: dict[str, Any],
    *,
    expected_training_geo_ids: list[str],
    expected_heldout_geo_ids: list[str],
) -> dict[str, Any]:
    """Validate and summarize the retained independent geographic review."""
    if findings.get("analysis_id") != "geo-transportability-review-v1":
        raise ValueError("Transportability artifact has an unexpected analysis_id.")
    if findings.get("status") != "completed":
        raise ValueError("Transportability artifact is not marked completed.")

    integrity = findings.get("holdout_integrity", {})
    if not isinstance(integrity, dict):
        raise ValueError("Transportability artifact is missing holdout_integrity.")
    actual_training = sorted(integrity.get("training_geo_ids", []))
    actual_heldout = sorted(integrity.get("heldout_geo_ids", []))
    if (
        integrity.get("seed") != 2026
        or integrity.get("training_geography_count") != 32
        or integrity.get("heldout_geography_count") != 8
        or integrity.get("input_week_count") != 156
        or actual_training != sorted(expected_training_geo_ids)
        or actual_heldout != sorted(expected_heldout_geo_ids)
        or actual_heldout != TRANSPORTABILITY_HELDOUT_GEOS
    ):
        raise ValueError("Transportability artifact does not match the retained seed-2026 32/8 split.")
    if (
        integrity.get("original_split_and_dates_changed") is not False
        or integrity.get("heldout_outcomes_used_for_fit_or_baseline") is not False
        or integrity.get("primary_chronological_13_week_holdout_modified") is not False
        or integrity.get("meridian_refit_performed") is not False
    ):
        raise ValueError("Transportability artifact violates the immutable post-fit validation boundary.")

    provenance = findings.get("provenance", {})
    panel = provenance.get("panel_lineage", {}) if isinstance(provenance, dict) else {}
    if (
        provenance.get("predictive_workflow_run_id") != TRANSPORTABILITY_PREDICTIVE_RUN_ID
        or provenance.get("predictive_artifact_id") != TRANSPORTABILITY_PREDICTIVE_ARTIFACT_ID
        or panel.get("source_repository") != "google/meridian"
        or panel.get("source_commit") != "4229a279581b11ee09ad6f616324f90778480a25"
        or panel.get("actual_git_blob_sha1") != "855e25fe5f76cc895d458f456f7a1d45ba5d87b8"
        or panel.get("raw_blob_verified") is not True
        or panel.get("canonical_panel_sha256") != TRANSPORTABILITY_PANEL_SHA256
        or panel.get("canonical_panel_fingerprint_matches_manifest") is not True
        or panel.get("row_count") != 6240
        or panel.get("geography_count") != 40
        or panel.get("week_count") != 156
    ):
        raise ValueError("Transportability artifact panel/predictive provenance does not match the retained geographic evidence.")

    metrics = findings.get("metrics", {})
    geo = metrics.get("heldout_geo_pooled", {})
    national = metrics.get("heldout_national_weekly", {})
    baseline = geo.get("baseline", {})
    error = findings.get("error_attribution", {})
    bias = error.get("systematic_level_bias", {})
    temporal = error.get("temporal_variation_or_trend", {})
    support = error.get("covariate_support", {})
    concentration = error.get("error_concentration", {})
    per_geo = metrics.get("per_geography", [])
    if not isinstance(per_geo, list) or len(per_geo) != 8:
        raise ValueError("Transportability artifact must contain exactly eight held-out geography records.")
    per_geo_ids = sorted(str(item.get("geo")) for item in per_geo if isinstance(item, dict))
    if per_geo_ids != actual_heldout:
        raise ValueError("Transportability per-geography rows do not match the pinned held-out IDs.")
    negative_r2 = [
        float(item["r_squared"])
        for item in per_geo
        if isinstance(item, dict) and item.get("r_squared") is not None and float(item["r_squared"]) < 0
    ]
    if len(negative_r2) != 8:
        raise ValueError("The saved transportability evidence no longer supports its eight negative per-geo R-squared finding.")

    intervals = findings.get("uncertainty", {}).get("metric_intervals", [])
    interval_by_metric = {
        item.get("metric"): item
        for item in intervals
        if isinstance(item, dict)
    } if isinstance(intervals, list) else {}

    return {
        "status": "completed",
        "analysis_id": findings["analysis_id"],
        "analysis_type": findings.get("analysis_type"),
        "source_workflow_run_id": TRANSPORTABILITY_RUN_ID,
        "source_artifact_id": TRANSPORTABILITY_ARTIFACT_ID,
        "source_artifact_sha256": TRANSPORTABILITY_ARTIFACT_SHA256,
        "predictive_workflow_run_id": provenance["predictive_workflow_run_id"],
        "predictive_artifact_id": provenance["predictive_artifact_id"],
        "predictive_export_sha256": provenance.get("predictive_export_sha256"),
        "panel_sha256": panel.get("canonical_panel_sha256"),
        "split_seed": integrity.get("seed"),
        "training_geography_count": integrity.get("training_geography_count"),
        "heldout_geography_count": integrity.get("heldout_geography_count"),
        "heldout_geo_ids": actual_heldout,
        "input_week_count": integrity.get("input_week_count"),
        "heldout_geo_pooled": {
            "r_squared": geo.get("r_squared"),
            "wmape": geo.get("wmape"),
            "mae": geo.get("mae"),
            "rmse": geo.get("rmse"),
        },
        "heldout_national_weekly": {
            "r_squared": national.get("r_squared"),
            "wmape": national.get("wmape"),
            "mae": national.get("mae"),
            "rmse": national.get("rmse"),
        },
        "all_heldout_geographies_negative_r_squared": True,
        "negative_per_geo_r_squared_count": len(negative_r2),
        "per_geo_r_squared_min": min(negative_r2),
        "per_geo_r_squared_max": max(negative_r2),
        "per_geography": [
            {
                "geo": str(item["geo"]),
                "r_squared": float(item["r_squared"]),
                "wmape": item.get("wmape"),
                "percentage_bias": item.get("percentage_bias"),
                "bias_direction": item.get("bias_direction"),
            }
            for item in sorted(
                per_geo,
                key=lambda item: actual_heldout.index(str(item["geo"])),
            )
        ],
        "level_bias": {
            "direction": bias.get("bias_direction"),
            "percentage_bias": bias.get("percentage_bias"),
            "squared_mean_bias_share": bias.get("squared_error_share_from_squared_mean_bias"),
        },
        "naive_same_week_population_rate_baseline": {
            "definition": findings.get("naive_baseline_definition"),
            "mae": baseline.get("mae"),
            "wmape": baseline.get("wmape"),
        },
        "temporal_tracking": {
            "median_within_geo_temporal_correlation": temporal.get("median_within_geo_temporal_correlation"),
            "median_predicted_to_actual_temporal_std_ratio": temporal.get("median_predicted_to_actual_within_geo_temporal_std_ratio"),
        },
        "covariate_support": {
            "status": support.get("status"),
            "flagged_feature_count": support.get("flagged_feature_count"),
            "interpretation": support.get("interpretation"),
        },
        "error_concentration": {
            "top_two_squared_error_share": concentration.get("top_two_squared_error_share"),
        },
        "geography_cluster_bootstrap": {
            "replications": findings.get("uncertainty", {}).get("replications"),
            "seed": findings.get("uncertainty", {}).get("seed"),
            "cluster_count": findings.get("uncertainty", {}).get("cluster_count"),
            "geo_r_squared": interval_by_metric.get("geo_r_squared"),
            "geo_wmape": interval_by_metric.get("geo_wmape"),
            "national_r_squared": interval_by_metric.get("national_r_squared"),
            "national_wmape": interval_by_metric.get("national_wmape"),
        },
        "posterior_predictive_intervals": "NOT_ASSESSED",
        "limitations": findings.get("uncertainty", {}).get("limitations", []),
        "decision_use_status": "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS",
        "interpretation_boundary": (
            "Post-fit error attribution on Google's simulated panel. The contemporaneous "
            "training-population-rate comparator is not a time-series forecast. Covariate "
            "associations and support flags are descriptive, not causal. Geography-cluster "
            "bootstrap intervals are sensitivity ranges based on eight clusters, not "
            "posterior predictive intervals."
        ),
    }


def prepare_review_inputs(
    *,
    model_source: str | Path,
    geo_predictive_source: str | Path,
    geo_health_source: str | Path,
    geo_diagnostics_source: str | Path,
    identifiability_source: str | Path,
    falsification_source: str | Path,
    output_root: str | Path,
    geo_transportability_source: str | Path | None = None,
) -> dict[str, str]:
    """Prepare model, geo, identifiability, falsification and calibration folders."""
    sources = {
        "model": Path(model_source).resolve(),
        "geo_predictive": Path(geo_predictive_source).resolve(),
        "geo_health": Path(geo_health_source).resolve(),
        "geo_diagnostics": Path(geo_diagnostics_source).resolve(),
        "identifiability": Path(identifiability_source).resolve(),
        "falsification": Path(falsification_source).resolve(),
    }
    if geo_transportability_source is not None:
        sources["geo_transportability"] = Path(geo_transportability_source).resolve()
    for name, path in sources.items():
        if not path.is_dir():
            if name == "falsification" and not path.exists():
                # A missing optional artifact is preserved as unavailable evidence;
                # it must not make the complete saved-review pipeline crash.
                path.mkdir(parents=True, exist_ok=True)
            else:
                raise FileNotFoundError(f"{name} artifact directory is missing: {path}")

    output = Path(output_root).resolve()
    if output in sources.values():
        raise ValueError("Output root must not be one of the immutable source artifact directories.")
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)

    # The model archive contains a single Meridian output folder. Copy its contents
    # without modifying the downloaded source tree.
    model_manifest_path = _find_file(sources["model"], "run_manifest.json")
    model_dir = model_manifest_path.parent
    model_output = output / "model_run"
    _copy_directory(model_dir, model_output)

    # These three geo artifacts were generated in separate analysis jobs. Require
    # identical model/data/split controls and the same posterior payload before
    # combining their predictive, health and sampler diagnostics.
    geo_manifest_paths = {
        name: _find_file(sources[name], "geo_validation_manifest.json")
        for name in ("geo_predictive", "geo_health", "geo_diagnostics")
    }
    geo_manifests = {
        name: _read_json(path) for name, path in geo_manifest_paths.items()
    }
    base_contract = _geo_contract(geo_manifests["geo_predictive"])
    for name, manifest in geo_manifests.items():
        if _geo_contract(manifest) != base_contract:
            raise ValueError(
                f"Geographic {name} artifact does not share the predictive artifact's "
                "pinned dataset, standard sampling, geographic split and panel dimensions."
            )

    predictive_manifest = geo_manifests["geo_predictive"]
    health_manifest = geo_manifests["geo_health"]
    diagnostics_manifest = geo_manifests["geo_diagnostics"]
    predictive_root = _find_file(
        sources["geo_predictive"], "geographic_validation_report.json"
    ).parent
    health_file = _find_file(sources["geo_health"], "model_health.json")
    convergence_file = _find_file(
        sources["geo_diagnostics"], "geo_convergence_diagnostics.json"
    )
    sampler_file = _find_file(sources["geo_predictive"], "geo_sampler_evidence.json")

    # Matching sampler evidence is an important join key: the geo jobs were
    # separate analyses, but all refer to this exact posterior export.
    predictive_sampler = _read_json(sampler_file)
    health_sampler_file = _find_file(sources["geo_health"], "geo_sampler_evidence.json")
    diagnostics_sampler_file = _find_file(
        sources["geo_diagnostics"], "geo_sampler_evidence.json"
    )
    health_sampler = _read_json(health_sampler_file)
    diagnostics_sampler = _read_json(diagnostics_sampler_file)
    posterior_hashes = {
        predictive_sampler.get("inference_data_sha256"),
        health_sampler.get("inference_data_sha256"),
        diagnostics_sampler.get("inference_data_sha256"),
    }
    if None in posterior_hashes or len(posterior_hashes) != 1:
        raise ValueError(
            "Geographic predictive, health and convergence artifacts do not all "
            "reference the same posterior export."
        )

    geo_output = output / "geo_validation"
    geo_output.mkdir(parents=True)
    _copy_directory(predictive_root, geo_output)
    _copy_file(
        geo_manifest_paths["geo_predictive"],
        geo_output / "geo_validation_manifest.predictive.json",
    )
    _copy_file(
        geo_manifest_paths["geo_health"],
        geo_output / "geo_validation_manifest.health.json",
    )
    _copy_file(
        geo_manifest_paths["geo_diagnostics"],
        geo_output / "geo_validation_manifest.diagnostics.json",
    )
    _copy_file(health_file, geo_output / "model_health.json")
    _copy_file(convergence_file, geo_output / "geo_convergence_diagnostics.json")
    _copy_file(
        _find_file(sources["geo_diagnostics"], "geo_convergence_parameter_diagnostics.csv"),
        geo_output / "geo_convergence_parameter_diagnostics.csv",
    )
    _copy_file(health_sampler_file, geo_output / "geo_health_sampler_evidence.json")
    _copy_file(diagnostics_sampler_file, geo_output / "geo_diagnostics_sampler_evidence.json")

    report_path = geo_output / "geographic_validation_report.json"
    report = _read_json(report_path)
    source = predictive_manifest.get("dataset_source", {})
    panel = predictive_manifest.get("input_panel", {})
    split = predictive_manifest.get("geographic_split", {})
    heldout = split.get("heldout_geo_ids", [])
    training = split.get("training_geo_ids", [])
    report["panel_provenance"] = {
        "source_commit": source.get("source_commit"),
        "source_git_blob_sha1": source.get("source_blob_sha1"),
        "row_count": panel.get("row_count"),
        "geography_count": panel.get("geo_count"),
        "geography_ids": sorted([*training, *heldout]),
        "week_count": panel.get("week_count"),
        "panel_start": panel.get("start_date"),
        "panel_end": panel.get("end_date"),
    }
    report["model_health"] = _read_json(health_file)
    report["numeric_convergence"] = _read_json(convergence_file)
    report["geo_evidence_revisions"] = {
        "predictive_analysis_revision": predictive_manifest.get("analysis_code_revision"),
        "health_analysis_revision": health_manifest.get("analysis_code_revision"),
        "diagnostics_analysis_revision": diagnostics_manifest.get("analysis_code_revision"),
        "shared_posterior_sha256": predictive_sampler.get("inference_data_sha256"),
    }
    if "geo_transportability" in sources:
        transportability_findings = _read_json(
            _find_file(sources["geo_transportability"], "geo_diagnostic_findings.json")
        )
        report["transportability_review"] = _transportability_summary(
            transportability_findings,
            expected_training_geo_ids=sorted(training),
            expected_heldout_geo_ids=sorted(heldout),
        )
        transportability_output = geo_output / "transportability_review"
        _copy_directory(sources["geo_transportability"], transportability_output)
    else:
        report["transportability_review"] = {
            "status": "NOT_ASSESSED",
            "reason": "The independent saved geographic transportability artifact was not supplied.",
        }
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    identifiability_file = _find_file(
        sources["identifiability"], "identifiability_assessment.json"
    )
    identifiability_dir = output / "identifiability"
    _copy_directory(identifiability_file.parent, identifiability_dir)

    falsification_dir = output / "falsification"
    try:
        falsification_file = _find_file(
            sources["falsification"], "falsification_results.json"
        )
    except FileNotFoundError:
        # Preserve partial diagnostic files, but never invent missing results.
        _copy_directory(sources["falsification"], falsification_dir)
        availability = {
            "status": "unavailable",
            "reason": (
                "The sensitivity evidence run did not provide falsification_results.json. "
                "The integrated review must retain this as unavailable evidence rather "
                "than treating the diagnostic as a pass."
            ),
        }
        (falsification_dir / "falsification_evidence_availability.json").write_text(
            json.dumps(availability, indent=2, sort_keys=True) + chr(10),
            encoding="utf-8",
        )
    else:
        _copy_directory(falsification_file.parent, falsification_dir)

    calibration_dir = output / "calibration"
    calibration_dir.mkdir()
    calibration = {
        "schema_version": "mmm-calibration-readiness.v1",
        "status": "NO_EXPERIMENTS_AVAILABLE",
        "experiment_count": 0,
        "ready_for_calibration": False,
        "summary": (
            "No real lift-test or randomized experiment data are available. "
            "The repository's CalibrationBuilder integration test uses a synthetic-only "
            "fixture and is not experimental calibration evidence."
        ),
        "experimental_calibration_claimed": False,
    }
    (calibration_dir / "calibration_readiness.json").write_text(
        json.dumps(calibration, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    return {
        "model_run": str(model_output),
        "geo_validation": str(geo_output),
        "identifiability": str(identifiability_dir),
        "falsification": str(falsification_dir),
        "calibration": str(calibration_dir),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "model-source",
        "geo-predictive-source",
        "geo-health-source",
        "geo-diagnostics-source",
        "identifiability-source",
        "falsification-source",
        "output-root",
    ):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--geo-transportability-source", type=Path)
    args = parser.parse_args()
    result = prepare_review_inputs(
        model_source=args.model_source,
        geo_predictive_source=args.geo_predictive_source,
        geo_health_source=args.geo_health_source,
        geo_diagnostics_source=args.geo_diagnostics_source,
        identifiability_source=args.identifiability_source,
        falsification_source=args.falsification_source,
        output_root=args.output_root,
        geo_transportability_source=args.geo_transportability_source,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
