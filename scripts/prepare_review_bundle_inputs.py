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


def _copy_file(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def prepare_review_inputs(
    *,
    model_source: str | Path,
    geo_predictive_source: str | Path,
    geo_health_source: str | Path,
    geo_diagnostics_source: str | Path,
    identifiability_source: str | Path,
    falsification_source: str | Path,
    output_root: str | Path,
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
    args = parser.parse_args()
    result = prepare_review_inputs(
        model_source=args.model_source,
        geo_predictive_source=args.geo_predictive_source,
        geo_health_source=args.geo_health_source,
        geo_diagnostics_source=args.geo_diagnostics_source,
        identifiability_source=args.identifiability_source,
        falsification_source=args.falsification_source,
        output_root=args.output_root,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
