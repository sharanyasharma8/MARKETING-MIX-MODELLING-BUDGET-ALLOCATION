"""Compute ArviZ diagnostics from a saved Meridian posterior without importing TensorFlow.

This keeps numeric diagnostics independent of Meridian's modeling/reviewer stack,
so a saved posterior can be inspected even when a full report process is resource
constrained. The posterior file is treated as immutable input.
"""
from __future__ import annotations

import argparse
import importlib
import json
import os
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

# ArviZ 0.19 expects this Matplotlib submodule to be registered on style.
importlib.import_module("matplotlib.style.core")
az = importlib.import_module("arviz")


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value) if np.isfinite(value) else None
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def _parameter_labels(data_array: Any, trailing_shape: tuple[int, ...]) -> list[str]:
    if not trailing_shape:
        return [""]
    labels: list[str] = []
    for index in np.ndindex(trailing_shape):
        parts = []
        for dim, coordinate_index in zip(data_array.dims[2:], index, strict=False):
            try:
                item = data_array.coords[dim].values[coordinate_index]
                if isinstance(item, bytes):
                    item = item.decode("utf-8", errors="replace")
            except Exception:
                item = coordinate_index
            parts.append(str(item))
        labels.append("[" + ",".join(parts) + "]")
    return labels


def compute_diagnostics(posterior_path: Path) -> tuple[dict[str, Any], pd.DataFrame]:
    inference_data = az.from_netcdf(posterior_path)
    if not hasattr(inference_data, "posterior"):
        raise ValueError("The saved InferenceData has no posterior group.")

    posterior = inference_data.posterior
    rows: list[dict[str, Any]] = []
    variable_errors: dict[str, str] = {}
    for variable in posterior.data_vars:
        data_array = posterior[variable]
        values = np.asarray(data_array.values, dtype=float)
        if values.ndim < 2 or values.shape[0] < 2 or values.shape[1] < 4:
            variable_errors[str(variable)] = "Expected at least two chains and four draws."
            continue
        labels = _parameter_labels(data_array, values.shape[2:])
        parameter_indices = list(np.ndindex(values.shape[2:])) if values.ndim > 2 else [()]
        for index, label in zip(parameter_indices, labels, strict=True):
            name = str(variable) + label
            parameter_values = values[(slice(None), slice(None)) + index]
            try:
                # ArviZ 0.19 accepts a 2-D chain × draw array per scalar parameter.
                # Passing an entire multi-dimensional Meridian variable silently
                # fails for vector/tensor parameters, so reduce each coordinate
                # independently and retain a row for every scalar parameter.
                rhat = float(np.asarray(az.rhat(parameter_values, method="rank"), dtype=float))
                ess = float(np.asarray(az.ess(parameter_values, method="bulk"), dtype=float))
                mcse = float(np.asarray(az.mcse(parameter_values, method="mean"), dtype=float))
            except Exception as exc:
                variable_errors[name] = f"{type(exc).__name__}: {exc}"
                rhat = ess = mcse = np.nan
            rows.append({
                "parameter": name,
                "r_hat": rhat,
                "ess_bulk": ess,
                "mcse_mean": mcse,
            })

    table = pd.DataFrame(rows, columns=["parameter", "r_hat", "ess_bulk", "mcse_mean"])
    if table.empty:
        raise RuntimeError("ArviZ returned no numeric diagnostics for the posterior.")

    rhat_values = pd.to_numeric(table["r_hat"], errors="coerce")
    ess_values = pd.to_numeric(table["ess_bulk"], errors="coerce")
    mcse_values = pd.to_numeric(table["mcse_mean"], errors="coerce")
    sample_stats = getattr(inference_data, "sample_stats", None)
    if sample_stats is not None and "diverging" in sample_stats:
        divergence = np.asarray(sample_stats["diverging"].values, dtype=bool)
        divergences = {
            "count": int(divergence.sum()),
            "draws": int(divergence.size),
            "fraction": float(divergence.mean()) if divergence.size else None,
        }
    else:
        divergences = {"status": "unavailable", "reason": "sample_stats.diverging is missing."}

    summary = {
        "status": "available" if (
            rhat_values.notna().all() and ess_values.notna().all() and mcse_values.notna().all()
            and len(table) > 1
        ) else "partially_available",
        "diagnostic_method": "ArviZ rank-normalized R-hat, bulk ESS and mean MCSE; per scalar parameter from each posterior variable",
        "arviz_version": az.__version__,
        "posterior_variable_count": int(len(posterior.data_vars)),
        "parameter_count": int(len(table)),
        "variable_errors": variable_errors,
        "r_hat": {
            "count": int(rhat_values.notna().sum()),
            "median": float(rhat_values.median()) if rhat_values.notna().any() else None,
            "p95": float(rhat_values.quantile(0.95)) if rhat_values.notna().any() else None,
            "maximum": float(rhat_values.max()) if rhat_values.notna().any() else None,
            "count_above_1_01": int((rhat_values > 1.01).sum()),
            "count_above_1_05": int((rhat_values > 1.05).sum()),
        },
        "bulk_ess": {
            "count": int(ess_values.notna().sum()),
            "minimum": float(ess_values.min()) if ess_values.notna().any() else None,
            "median": float(ess_values.median()) if ess_values.notna().any() else None,
        },
        "mcse_mean": {
            "count": int(mcse_values.notna().sum()),
            "median": float(mcse_values.median()) if mcse_values.notna().any() else None,
            "p95": float(mcse_values.quantile(0.95)) if mcse_values.notna().any() else None,
            "maximum": float(mcse_values.max()) if mcse_values.notna().any() else None,
        },
        "divergences": divergences,
        "posterior_artifact": posterior_path.name,
    }
    return summary, table


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--posterior", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    if not args.posterior.is_file() or not args.manifest.is_file():
        raise FileNotFoundError("Posterior or provenance manifest is missing.")
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    if manifest.get("run_status") not in {"sampling_complete", "predictive_analysis_completed", "native_health_completed"}:
        raise ValueError("Manifest does not record a completed sampler checkpoint.")
    evidence = manifest.get("sampler_evidence", {})
    expected_hash = evidence.get("inference_data_sha256")
    import hashlib
    actual_hash = hashlib.sha256(args.posterior.read_bytes()).hexdigest()
    if not expected_hash or expected_hash != actual_hash:
        raise ValueError("Posterior SHA-256 does not match the sampler manifest.")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    summary, table = compute_diagnostics(args.posterior)
    table.to_csv(args.output_dir / "geo_convergence_parameter_diagnostics.csv", index=False)
    table.to_csv(args.output_dir / "convergence_parameter_diagnostics.csv", index=False)
    summary["analysis_code_revision"] = os.environ.get("MMM_ANALYSIS_REVISION")
    summary["sampler_source_revision"] = manifest.get("source_revision")
    summary["sampler_panel_fingerprint"] = manifest.get("input_panel", {}).get("panel_fingerprint", {}).get("sha256")
    _json = json.dumps(_json_safe(summary), indent=2, allow_nan=False)
    (args.output_dir / "geo_convergence_diagnostics.json").write_text(_json, encoding="utf-8")
    (args.output_dir / "convergence_diagnostics.json").write_text(_json, encoding="utf-8")

    manifest["numeric_convergence"] = _json_safe(summary)
    manifest["numeric_diagnostics_revision"] = os.environ.get("MMM_ANALYSIS_REVISION")
    manifest["outputs"] = {
        **manifest.get("outputs", {}),
        "geo_convergence_diagnostics.json": str(args.output_dir / "geo_convergence_diagnostics.json"),
        "geo_convergence_parameter_diagnostics.csv": str(args.output_dir / "geo_convergence_parameter_diagnostics.csv"),
    }
    manifest_text = json.dumps(manifest, indent=2, allow_nan=False)
    args.manifest.write_text(manifest_text, encoding="utf-8")
    manifest_alias = args.manifest.with_name("geo_validation_manifest.json")
    if manifest_alias.is_file():
        manifest_alias.write_text(manifest_text, encoding="utf-8")
    print(json.dumps(_json_safe(summary), indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
