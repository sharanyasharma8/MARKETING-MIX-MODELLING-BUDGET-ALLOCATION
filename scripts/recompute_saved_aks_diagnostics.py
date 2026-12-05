# ruff: noqa: I001 -- imports are deliberately split between stdlib and optional Meridian/project modules.
"""Recompute diagnostics from the retained standard AKS model without refitting."""


from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


PINNED_CANDIDATE = {
    "workflow_run_id": 47525444481,
    "workflow_run_attempt": 1,
    "candidate_repository": "sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION",
    "candidate_branch": "priority1/aks-posterior-diagnostics",
    "candidate_commit": "4164295340a186fa0c4af6457ba5a28c00a9209d",
    "pull_request": 56,
    "profile": "standard",
    "time_effects": "training-only-aks",
    "meridian_version": "2.2.2",
    "seed": 2026,
    "holdout_weeks": 13,
    "workflow_sha": "f1223c5f1e8fcabb76fb35ee86c92918c8556c49",
}


def validate_candidate_source(candidate: dict[str, Any]) -> None:
    """Fail closed unless this is the exact retained standard AKS candidate."""
    mismatches = {
        key: {"expected": expected, "actual": candidate.get(key)}
        for key, expected in PINNED_CANDIDATE.items()
        if candidate.get(key) != expected
    }
    if candidate.get("workflow_ref") != "refs/heads/main":
        mismatches["workflow_ref"] = {
            "expected": "refs/heads/main",
            "actual": candidate.get("workflow_ref"),
        }
    if mismatches:
        raise ValueError(f"Primary AKS candidate provenance mismatch: {mismatches}")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def recompute_saved_diagnostics(artifact_dir: str | Path) -> dict[str, Any]:
    """Load the saved Meridian model and export prior-aware diagnostics only.

    This function never calls sample_prior/sample_posterior and never fits a model.
    It deserializes the archived posterior and applies the repository's current
    diagnostic exporter to that exact inference data.
    """
    root = Path(artifact_dir)
    candidate_path = root / "candidate_source.json"
    manifest_path = root / "run_manifest.json"
    model_path = root / "meridian_model.binpb"
    for path in (candidate_path, manifest_path, model_path):
        if not path.is_file() or path.stat().st_size == 0:
            raise FileNotFoundError(f"Required retained AKS evidence file is missing: {path}")

    candidate = json.loads(candidate_path.read_text(encoding="utf-8"))
    validate_candidate_source(candidate)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    meridian_manifest = manifest.get("meridian", {})
    if (
        meridian_manifest.get("framework_version") != "2.2.2"
        or meridian_manifest.get("profile") != "standard"
        or meridian_manifest.get("time_effects", {}).get("selection_method")
        != "training_only_automatic_a_spline"
        or meridian_manifest.get("seed") != 2026
        or meridian_manifest.get("holdout_weeks") != 13
    ):
        raise ValueError("Saved run manifest does not match the pinned standard training-only AKS specification.")

    from meridian.schema.serde import meridian_serde

    from mmm_decision_lab.config import PROFILES
    from mmm_decision_lab.meridian_model import _write_posterior_diagnostics

    model = meridian_serde.load_meridian(str(model_path))
    if getattr(model.model_spec, "prior", None) is None:
        raise ValueError("Serialized Meridian model does not contain its configured prior specification.")
    profile = str(meridian_manifest["profile"])
    diagnostics = _write_posterior_diagnostics(
        model.inference_data,
        root,
        profile_name=profile,
        sampling=PROFILES[profile],
        model_spec=model.model_spec,
    )

    expected = {
        "parameter_count": 662,
        "deterministic_prior_parameter_count": 6,
        "stochastic_parameter_count": 656,
        "rhat_parameters_assessed": 655,
        "rhat_parameters_unassessed": 1,
        "divergence_count": 94,
        "convergence_gate": "FAIL",
    }
    actual = {
        "parameter_count": diagnostics["parameter_count"],
        "deterministic_prior_parameter_count": diagnostics["deterministic_prior_parameter_count"],
        "stochastic_parameter_count": diagnostics["stochastic_parameter_count"],
        "rhat_parameters_assessed": diagnostics["rhat_parameters_assessed"],
        "rhat_parameters_unassessed": diagnostics["rhat_parameters_unassessed"],
        "divergence_count": diagnostics["divergence_count"],
        "convergence_gate": diagnostics["convergence_gate"]["status"],
    }
    if actual != expected:
        raise ValueError(
            "Recomputed diagnostics do not reconcile to the independently reviewed saved AKS evidence: "
            f"expected={expected}, actual={actual}"
        )

    provenance = {
        "schema_version": "mmm-saved-aks-diagnostic-recomputation.v1",
        "status": "PASS",
        "method": "Deserialize retained Meridian model; recompute ArviZ summaries and prior-aware classifications",
        "refit_performed": False,
        "posterior_resampling_performed": False,
        "holdout_changed": False,
        "candidate_source": candidate,
        "serialized_model_sha256": _sha256(model_path),
        "posterior_summary_sha256": _sha256(root / "posterior_summary.csv"),
        "parameter_diagnostics_sha256": _sha256(root / "rhat_by_parameter.csv"),
        "posterior_diagnostics_sha256": _sha256(root / "posterior_diagnostics.json"),
        "result": actual,
    }
    (root / "saved_model_diagnostics_recomputation.json").write_text(
        json.dumps(provenance, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return provenance


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact-dir", required=True, type=Path)
    args = parser.parse_args()
    result = recompute_saved_diagnostics(args.artifact_dir)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
