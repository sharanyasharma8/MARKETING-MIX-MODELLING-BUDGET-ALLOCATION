from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.prepare_review_bundle_inputs import prepare_review_inputs


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _geo_manifest() -> dict:
    return {
        "dataset_source": {
            "source_commit": "source-commit",
            "source_blob_sha1": "source-blob",
        },
        "sampling": {"chains": 4, "seed": 2026},
        "geographic_split": {
            "training_geo_ids": ["Geo1", "Geo2"],
            "heldout_geo_ids": ["Geo0"],
        },
        "input_panel": {
            "row_count": 3,
            "geo_count": 3,
            "week_count": 1,
            "start_date": "2021-01-25",
            "end_date": "2021-01-25",
        },
        "analysis_code_revision": "revision-a",
    }


def _seed_geo_source(root: Path, *, kind: str) -> None:
    manifest = _geo_manifest()
    if kind == "health":
        manifest["analysis_code_revision"] = "revision-b"
        _write_json(root / "geo_validation_manifest.json", manifest)
        _write_json(root / "model_health.json", {"overall_status": "Status.PASS"})
        _write_json(root / "geo_sampler_evidence.json", {"inference_data_sha256": "same"})
    elif kind == "diagnostics":
        manifest["analysis_code_revision"] = "revision-c"
        _write_json(root / "geo_validation_manifest.json", manifest)
        _write_json(root / "geo_convergence_diagnostics.json", {"status": "partially_available"})
        _write_json(root / "geo_sampler_evidence.json", {"inference_data_sha256": "same"})
        (root / "geo_convergence_parameter_diagnostics.csv").write_text("parameter\nrhat\n")
    else:
        _write_json(root / "geo_validation_manifest.json", manifest)
        _write_json(
            root / "geographic_validation_report.json",
            {
                "predictive_accuracy": {"status": "available"},
                "heldout_geographies": {"count": 1, "identifiers": ["Geo0"]},
            },
        )
        _write_json(root / "geo_sampler_evidence.json", {"inference_data_sha256": "same"})


def test_prepare_review_inputs_binds_geo_evidence_and_preserves_statuses(tmp_path: Path) -> None:
    model = tmp_path / "model-source" / "meridian-standard"
    _write_json(model / "run_manifest.json", {"meridian": {"profile": "standard"}})
    (model / "model_health.json").write_text("{}")

    predictive = tmp_path / "geo-predictive"
    health = tmp_path / "geo-health"
    diagnostics = tmp_path / "geo-diagnostics"
    _seed_geo_source(predictive, kind="predictive")
    _seed_geo_source(health, kind="health")
    _seed_geo_source(diagnostics, kind="diagnostics")

    identifiability = tmp_path / "identifiability" / "identifiability"
    _write_json(
        identifiability / "identifiability_assessment.json",
        {"status": "review_required"},
    )
    falsification = tmp_path / "falsification"
    _write_json(falsification / "falsification_results.json", {"overall_status": "warning"})

    result = prepare_review_inputs(
        model_source=model.parent,
        geo_predictive_source=predictive,
        geo_health_source=health,
        geo_diagnostics_source=diagnostics,
        identifiability_source=identifiability.parent,
        falsification_source=falsification,
        output_root=tmp_path / "prepared",
    )

    assert Path(result["model_run"], "run_manifest.json").is_file()
    assert Path(result["identifiability"], "identifiability_assessment.json").is_file()
    assert Path(result["falsification"], "falsification_results.json").is_file()
    assert Path(result["calibration"], "calibration_readiness.json").is_file()

    report = json.loads(
        Path(result["geo_validation"], "geographic_validation_report.json").read_text()
    )
    assert report["panel_provenance"]["source_commit"] == "source-commit"
    assert report["panel_provenance"]["source_git_blob_sha1"] == "source-blob"
    assert report["panel_provenance"]["geography_ids"] == ["Geo0", "Geo1", "Geo2"]
    assert report["model_health"]["overall_status"] == "Status.PASS"
    assert report["numeric_convergence"]["status"] == "partially_available"
    assert report["geo_evidence_revisions"] == {
        "predictive_analysis_revision": "revision-a",
        "health_analysis_revision": "revision-b",
        "diagnostics_analysis_revision": "revision-c",
        "shared_posterior_sha256": "same",
    }

    calibration = json.loads(
        Path(result["calibration"], "calibration_readiness.json").read_text()
    )
    assert calibration["status"] == "NO_EXPERIMENTS_AVAILABLE"
    assert calibration["experiment_count"] == 0


def test_prepare_review_inputs_rejects_geo_posterior_mismatch(tmp_path: Path) -> None:
    model = tmp_path / "model-source"
    _write_json(model / "run_manifest.json", {"meridian": {"profile": "standard"}})

    predictive = tmp_path / "geo-predictive"
    health = tmp_path / "geo-health"
    diagnostics = tmp_path / "geo-diagnostics"
    _seed_geo_source(predictive, kind="predictive")
    _seed_geo_source(health, kind="health")
    _seed_geo_source(diagnostics, kind="diagnostics")
    _write_json(health / "geo_sampler_evidence.json", {"inference_data_sha256": "different"})

    identifiability = tmp_path / "identifiability"
    _write_json(identifiability / "identifiability_assessment.json", {"status": "review_required"})
    falsification = tmp_path / "falsification"
    _write_json(falsification / "falsification_results.json", {"overall_status": "warning"})

    with pytest.raises(ValueError, match="same posterior export"):
        prepare_review_inputs(
            model_source=model,
            geo_predictive_source=predictive,
            geo_health_source=health,
            geo_diagnostics_source=diagnostics,
            identifiability_source=identifiability,
            falsification_source=falsification,
            output_root=tmp_path / "prepared",
        )

 
def test_prepare_review_inputs_rejects_diagnostics_posterior_mismatch(tmp_path: Path) -> None:
    model = tmp_path / "model-source"
    _write_json(model / "run_manifest.json", {"meridian": {"profile": "standard"}})
    predictive = tmp_path / "geo-predictive"
    health = tmp_path / "geo-health"
    diagnostics = tmp_path / "geo-diagnostics"
    _seed_geo_source(predictive, kind="predictive")
    _seed_geo_source(health, kind="health")
    _seed_geo_source(diagnostics, kind="diagnostics")
    _write_json(diagnostics / "geo_sampler_evidence.json", {"inference_data_sha256": "different"})
    identifiability = tmp_path / "identifiability"
    _write_json(identifiability / "identifiability_assessment.json", {"status": "review_required"})
    falsification = tmp_path / "falsification"
    _write_json(falsification / "falsification_results.json", {"overall_status": "warning"})
    with pytest.raises(ValueError, match="same posterior export"):
        prepare_review_inputs(
            model_source=model,
            geo_predictive_source=predictive,
            geo_health_source=health,
            geo_diagnostics_source=diagnostics,
            identifiability_source=identifiability,
            falsification_source=falsification,
            output_root=tmp_path / "prepared",
        )


def test_prepare_review_inputs_preserves_missing_falsification_as_unavailable(tmp_path: Path) -> None:
    model = tmp_path / "model-source" / "meridian-standard"
    _write_json(model / "run_manifest.json", {"meridian": {"profile": "standard"}})
    (model / "model_health.json").write_text("{}", encoding="utf-8")

    predictive = tmp_path / "geo-predictive"
    health = tmp_path / "geo-health"
    diagnostics = tmp_path / "geo-diagnostics"
    _seed_geo_source(predictive, kind="predictive")
    _seed_geo_source(health, kind="health")
    _seed_geo_source(diagnostics, kind="diagnostics")

    identifiability = tmp_path / "identifiability" / "identifiability"
    _write_json(
        identifiability / "identifiability_assessment.json",
        {"status": "review_required"},
    )
    # Simulate artifact download failing before it creates the source directory.
    falsification = tmp_path / "falsification-not-downloaded"

    result = prepare_review_inputs(
        model_source=model.parent,
        geo_predictive_source=predictive,
        geo_health_source=health,
        geo_diagnostics_source=diagnostics,
        identifiability_source=identifiability.parent,
        falsification_source=falsification,
        output_root=tmp_path / "prepared",
    )

    prepared_falsification = Path(result["falsification"])
    assert not (prepared_falsification / "falsification_results.json").exists()
    availability = json.loads(
        (prepared_falsification / "falsification_evidence_availability.json").read_text()
    )
    assert availability["status"] == "unavailable"
    assert "did not provide falsification_results.json" in availability["reason"]
