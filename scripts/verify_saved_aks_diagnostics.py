"""Verify the saved standard AKS posterior diagnostics without running MCMC."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ARTIFACT_RUN_ID = 47525444481
ARTIFACT_ID = 15935818860
ARTIFACT_NAME = "meridian-standard-train-only-aks-47525444481-attempt-1"
ARTIFACT_SHA256 = "7ae0c2a8ded05d488bc3661bab68a485dea2e84b7e790d2a40d19abc52791316"
MODEL_SHA256 = "2163e58e8496ffd592eb4e8366ab108d520dfcb23e98e2731c2edab0f408ab4a"
CANDIDATE_COMMIT = "4164295340a186fa0c4af6457ba5a28c00a9209d"
WORKFLOW_HEAD_SHA = "f1223c5f1e8fcabb76fb35ee86c92918c8556c49"
PANEL_SHA256 = "88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7"
SOURCE_COMMIT = "4229a279581b11ee09ad6f616324f90778480a25"
SOURCE_BLOB_SHA1 = "855e25fe5f76cc895d458f456f7a1d45ba5d87b8"
EXPECTED_DIVERGENCES_BY_CHAIN = [28, 22, 18, 26]
EXPECTED_UNASSESSED_STOCHASTIC_PARAMETER = "tau_g[Geo10]"
EXPECTED_DETERMINISTIC_FAMILIES = {"slope_m", "slope_om"}
NUMERIC_TOLERANCE = 1e-6


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object.")
    return value


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _resolve_artifact_dir(path: Path) -> Path:
    """Resolve a downloaded artifact root, including download-artifact subfolders."""
    if (path / "candidate_source.json").is_file():
        return path
    matches = sorted(
        candidate.parent
        for candidate in path.rglob("candidate_source.json")
        if candidate.is_file()
    )
    if len(matches) != 1:
        raise ValueError(
            "Expected exactly one candidate_source.json beneath the artifact "
            f"directory {path}; found {len(matches)}."
        )
    return matches[0]


def validate_parameter_classification(frame: pd.DataFrame) -> dict[str, Any]:
    """Check prior-based deterministic labels and preserve stochastic undefined R-hat."""
    required = {"parameter", "parameter_family", "r_hat", "rhat_status"}
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"Regenerated parameter export is missing columns: {missing}")
    if frame["parameter"].astype(str).duplicated().any():
        raise ValueError("Regenerated parameter export contains duplicate parameter names.")

    deterministic = frame["parameter_family"].isin(EXPECTED_DETERMINISTIC_FAMILIES)
    deterministic_rows = frame.loc[deterministic]
    if len(deterministic_rows) != 6:
        raise ValueError(f"Expected 6 deterministic-prior scalar values; found {len(deterministic_rows)}.")
    if set(deterministic_rows["parameter_family"].astype(str)) != EXPECTED_DETERMINISTIC_FAMILIES:
        raise ValueError("Deterministic-prior parameter families differ from Meridian 2.2.2.")
    if not deterministic_rows["rhat_status"].eq("not_applicable_deterministic_prior").all():
        raise ValueError("Deterministic-prior values were not marked not applicable.")

    stochastic = frame.loc[~deterministic]
    undefined = stochastic.loc[pd.to_numeric(stochastic["r_hat"], errors="coerce").isna()]
    names = undefined["parameter"].astype(str).tolist()
    if names != [EXPECTED_UNASSESSED_STOCHASTIC_PARAMETER]:
        raise ValueError(
            "The only unassessed stochastic R-hat must be "
            f"{EXPECTED_UNASSESSED_STOCHASTIC_PARAMETER!r}; found {names!r}."
        )
    if not undefined["rhat_status"].eq("undefined").all():
        raise ValueError("The unassessed stochastic R-hat was not retained as undefined.")

    return {
        "parameter_count": int(len(frame)),
        "deterministic_prior_parameter_count": int(len(deterministic_rows)),
        "stochastic_parameter_count": int(len(stochastic)),
        "stochastic_rhat_assessed": int(len(stochastic) - len(undefined)),
        "stochastic_rhat_unassessed": int(len(undefined)),
        "deterministic_prior_families": sorted(EXPECTED_DETERMINISTIC_FAMILIES),
        "unassessed_stochastic_parameters": names,
    }


def _close(actual: Any, expected: float, field: str) -> None:
    number = float(actual)
    if not math.isfinite(number) or not math.isclose(
        number, expected, rel_tol=NUMERIC_TOLERANCE, abs_tol=NUMERIC_TOLERANCE
    ):
        raise ValueError(f"{field} differs from the retained evidence: expected {expected}, got {actual}.")


def validate_diagnostic_summary(summary: dict[str, Any]) -> None:
    """Fail closed unless the restored posterior reproduces the retained strict-gate result."""
    exact_values = {
        "parameter_count": 662,
        "stochastic_parameter_count": 656,
        "deterministic_prior_parameter_count": 6,
        "rhat_parameters_assessed": 655,
        "rhat_parameters_unassessed": 1,
        "rhat_parameters_not_applicable": 6,
        "parameters_r_hat_over_1_01": 252,
        "parameters_r_hat_over_1_05": 182,
        "bulk_ess_parameters_assessed": 656,
        "bulk_ess_parameters_unassessed": 0,
        "tail_ess_parameters_assessed": 656,
        "tail_ess_parameters_unassessed": 0,
        "mcse_parameters_assessed": 656,
        "mcse_parameters_unassessed": 0,
        "mcse_mean_over_sd_parameters_assessed": 655,
        "diagnostic_summary_mismatches": 0,
        "divergence_count": 94,
        "divergences_by_chain": EXPECTED_DIVERGENCES_BY_CHAIN,
    }
    for field, expected in exact_values.items():
        if summary.get(field) != expected:
            raise ValueError(f"{field} mismatch: expected {expected!r}, got {summary.get(field)!r}.")
    floats = {
        "max_r_hat": 1.071534748761169,
        "median_r_hat": 1.0036605472731963,
        "bulk_ess_min": 57.94583493507205,
        "bulk_ess_median": 1668.6516814580764,
        "tail_ess_min": 93.33974956513306,
        "tail_ess_median": 1918.2442283677453,
        "mcse_mean_max": 0.0410986562712029,
        "mcse_mean_median": 0.0074184855130677504,
        "mcse_mean_over_sd_max": 0.1296364104974514,
        "mcse_mean_over_sd_median": 0.0241168503689669,
        "divergence_rate": 0.0235,
    }
    for field, expected in floats.items():
        _close(summary.get(field), expected, field)

    if summary.get("convergence_gate", {}).get("status") != "FAIL":
        raise ValueError("The corrected strict convergence gate must remain FAIL.")
    checks = summary.get("convergence_gate", {}).get("checks", {})
    required_failed = {
        "all_stochastic_parameter_rhat_defined": False,
        "maximum_rank_normalized_rhat_at_most_1_01": False,
        "no_stochastic_parameter_rhat_over_1_01": False,
        "zero_divergent_transitions": False,
    }
    for key, expected in required_failed.items():
        if checks.get(key) is not expected:
            raise ValueError(f"Strict convergence check {key!r} should be {expected!r}.")


def _posterior_predictive_review(model: Any, output_dir: Path) -> dict[str, Any]:
    """Recreate national expected-versus-actual summaries from the restored posterior."""
    from meridian.analysis import analyzer

    from mmm_decision_lab.geo_validation import _to_frame

    expected_actual = analyzer.Analyzer(model).expected_vs_actual_data(
        aggregate_geos=True,
        aggregate_times=False,
        use_kpi=True,
        split_by_holdout_id=True,
        confidence_level=0.90,
    )
    frame = _to_frame(expected_actual)
    required = {"metric", "evaluation_set", "expected", "actual"}
    missing = sorted(required - set(frame.columns))
    if missing:
        return {
            "status": "unavailable",
            "reason": f"expected_vs_actual_data missing required columns: {missing}",
        }
    frame["metric"] = frame["metric"].astype(str).str.casefold()
    frame["evaluation_set"] = frame["evaluation_set"].astype(str)
    frame["expected"] = pd.to_numeric(frame["expected"], errors="coerce")
    frame["actual"] = pd.to_numeric(frame["actual"], errors="coerce")
    frame.to_csv(output_dir / "saved_posterior_expected_vs_actual.csv", index=False)

    key_columns = [
        name for name in ("geo", "geo_granularity", "time", "evaluation_set")
        if name in frame.columns
    ]
    records: dict[str, Any] = {}
    for cohort in ("Train", "Test"):
        means = frame[
            frame["metric"].eq("mean") & frame["evaluation_set"].eq(cohort)
        ].copy()
        means = means.dropna(subset=["expected", "actual"])
        if means.empty:
            records[cohort] = {"status": "unavailable", "reason": "No expected-versus-actual mean rows."}
            continue
        means = means.sort_values(key_columns).reset_index(drop=True)
        actual = means["actual"].to_numpy(dtype=float)
        expected = means["expected"].to_numpy(dtype=float)
        error = expected - actual
        total_actual = float(np.sum(actual))
        summary: dict[str, Any] = {
            "status": "available",
            "observations": int(len(actual)),
            "mae": float(np.mean(np.abs(error))),
            "rmse": float(np.sqrt(np.mean(error ** 2))),
            "mean_error": float(np.mean(error)),
            "wmape": (
                float(np.sum(np.abs(error)) / abs(total_actual))
                if total_actual != 0 else None
            ),
            "r_squared": (
                float(1.0 - np.sum(error ** 2) / np.sum((actual - np.mean(actual)) ** 2))
                if len(actual) > 1 and np.var(actual) > 0 else None
            ),
            "interval_confidence_level": 0.90,
            "interval_type": "Meridian posterior interval for expected KPI; not observation-level predictive interval",
        }
        bounds = {}
        for metric, label in (("ci_lo", "lower"), ("ci_hi", "upper")):
            selected = frame[
                frame["metric"].eq(metric) & frame["evaluation_set"].eq(cohort)
            ][[*key_columns, "expected"]].rename(columns={"expected": label})
            bounds[label] = selected
        try:
            merged = means[[*key_columns, "actual"]].merge(
                bounds["lower"], on=key_columns, how="left", validate="one_to_one"
            ).merge(
                bounds["upper"], on=key_columns, how="left", validate="one_to_one"
            )
            lower = pd.to_numeric(merged["lower"], errors="coerce").to_numpy(dtype=float)
            upper = pd.to_numeric(merged["upper"], errors="coerce").to_numpy(dtype=float)
            observed = merged["actual"].to_numpy(dtype=float)
            valid = np.isfinite(lower) & np.isfinite(upper) & (lower <= upper)
            summary.update(
                interval_status="available" if valid.any() else "unavailable",
                interval_observations=int(valid.sum()),
                interval_coverage=(
                    float(np.mean((observed[valid] >= lower[valid]) & (observed[valid] <= upper[valid])))
                    if valid.any() else None
                ),
                interval_mean_width=(
                    float(np.mean(upper[valid] - lower[valid])) if valid.any() else None
                ),
            )
        except (KeyError, ValueError, pd.errors.MergeError) as exc:
            summary.update(
                interval_status="unavailable",
                interval_observations=0,
                interval_coverage=None,
                interval_mean_width=None,
                interval_reason=f"{type(exc).__name__}: {exc}",
            )
        records[cohort] = summary

    return {
        "status": "available" if any(item.get("status") == "available" for item in records.values()) else "unavailable",
        "method": "Meridian Analyzer.expected_vs_actual_data, aggregated nationally and split by the existing training/holdout IDs",
        "by_evaluation_population": records,
        "interpretation": (
            "Posterior intervals describe uncertainty in expected KPI. Their coverage against observed "
            "KPI is an internal fit diagnostic, not an external calibration estimate or observation-level "
            "predictive interval. National scores are not substitutes for geography-level results."
        ),
    }


def verify_saved_artifact(artifact_dir: Path, output_dir: Path) -> dict[str, Any]:
    """Load the saved Meridian protobuf and regenerate diagnostics; never sample."""
    artifact_dir = _resolve_artifact_dir(artifact_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    candidate = _read_json(artifact_dir / "candidate_source.json")
    manifest = _read_json(artifact_dir / "run_manifest.json")
    model_path = artifact_dir / "meridian_model.binpb"
    if not model_path.is_file():
        raise FileNotFoundError(f"Serialized Meridian model not found: {model_path}")

    if candidate.get("workflow_run_id") != ARTIFACT_RUN_ID:
        raise ValueError("Candidate workflow run ID does not match the pinned artifact.")
    if candidate.get("candidate_commit") != CANDIDATE_COMMIT:
        raise ValueError("Candidate source commit does not match the fitted artifact.")
    if candidate.get("workflow_sha") != WORKFLOW_HEAD_SHA:
        raise ValueError("Workflow head SHA does not match the fitted artifact.")
    if candidate.get("profile") != "standard" or candidate.get("meridian_version") != "2.2.2":
        raise ValueError("The selected artifact is not the pinned Meridian 2.2.2 standard fit.")

    meridian_manifest = manifest.get("meridian", {})
    panel = manifest.get("panel_provenance", {})
    if meridian_manifest.get("framework_version") != "2.2.2":
        raise ValueError("The manifest does not identify Google Meridian 2.2.2.")
    if meridian_manifest.get("profile") != "standard":
        raise ValueError("The saved run manifest is not the standard profile.")
    if meridian_manifest.get("seed") != 2026:
        raise ValueError("The saved model seed does not match 2026.")
    if meridian_manifest.get("holdout_kpi_excluded_from_likelihood") is not True:
        raise ValueError("The saved model does not attest to the unchanged holdout boundary.")
    if meridian_manifest.get("holdout_start") != "2023-10-23" or meridian_manifest.get("holdout_end") != "2024-01-15":
        raise ValueError("The saved chronological holdout dates differ from the registered split.")
    if meridian_manifest.get("time_effects", {}).get("selected_knot_count") != 62:
        raise ValueError("The saved model does not contain the expected 62 training-only AKS knots.")
    if panel.get("canonical_panel_sha256") != PANEL_SHA256:
        raise ValueError("The saved model panel fingerprint does not match the pinned panel.")
    if manifest.get("dataset_source_commit") != SOURCE_COMMIT:
        raise ValueError("The saved model source commit does not match the pinned panel.")
    if manifest.get("dataset_git_blob_sha1") != SOURCE_BLOB_SHA1:
        raise ValueError("The saved model source blob does not match the pinned panel.")

    model_sha256 = _sha256(model_path)
    if model_sha256 != MODEL_SHA256:
        raise ValueError(f"Serialized model SHA-256 mismatch: {model_sha256}.")

    from meridian.schema.serde import meridian_serde

    from mmm_decision_lab.config import PROFILES
    from mmm_decision_lab.meridian_model import (
        _deterministic_prior_families,
        _write_posterior_diagnostics,
    )
    from mmm_decision_lab.posterior_dependence import write_posterior_dependence

    model = meridian_serde.load_meridian(str(model_path))
    inference_data = model.inference_data
    if "posterior" not in inference_data.groups():
        raise ValueError("Restored Meridian model does not contain posterior draws.")
    posterior = inference_data.posterior
    if int(posterior.sizes.get("chain", 0)) != 4 or int(posterior.sizes.get("draw", 0)) != 1000:
        raise ValueError("Restored posterior dimensions do not match 4 x 1,000 retained draws.")

    # The existing exporter is post-fit only. No sampling method is called here.
    diagnostics = _write_posterior_diagnostics(
        inference_data,
        output_dir,
        profile_name="standard",
        sampling=PROFILES["standard"],
        model_spec=model.model_spec,
    )

    deterministic_families = _deterministic_prior_families(
        model.model_spec, inference_data.posterior
    )
    posterior_dependence = write_posterior_dependence(
        inference_data,
        output_dir,
        deterministic_prior_families=deterministic_families,
    )
    try:
        posterior_predictive_review = _posterior_predictive_review(model, output_dir)
    except Exception as exc:
        posterior_predictive_review = {
            "status": "unavailable",
            "reason": f"Posterior expected-versus-actual review failed: {type(exc).__name__}: {exc}",
        }
    regenerated_frame = pd.read_csv(output_dir / "rhat_by_parameter.csv")
    classification = validate_parameter_classification(regenerated_frame)
    validate_diagnostic_summary(diagnostics)

    original_frame = pd.read_csv(artifact_dir / "rhat_by_parameter.csv")
    columns = ["mean", "sd", "hdi_5%", "hdi_95%", "mcse_mean", "ess_bulk", "ess_tail", "r_hat"]
    merged = original_frame[["parameter", *columns]].merge(
        regenerated_frame[["parameter", *columns]],
        on="parameter",
        how="outer",
        suffixes=("_saved", "_restored"),
        validate="one_to_one",
        indicator=True,
    )
    if not merged["_merge"].eq("both").all():
        raise ValueError("Restored posterior parameter coordinates differ from the original export.")
    for column in columns:
        left = pd.to_numeric(merged[f"{column}_saved"], errors="coerce").to_numpy(dtype=float)
        right = pd.to_numeric(merged[f"{column}_restored"], errors="coerce").to_numpy(dtype=float)
        if not np.allclose(left, right, rtol=1e-6, atol=1e-6, equal_nan=True):
            raise ValueError(f"Restored posterior numeric export differs for {column!r}.")

    report = {
        "verification_status": "PASS",
        "schema_version": "saved-aks-posterior-verification.v1",
        "artifact": {
            "workflow_run_id": ARTIFACT_RUN_ID,
            "artifact_id": ARTIFACT_ID,
            "artifact_name": ARTIFACT_NAME,
            "artifact_archive_sha256": ARTIFACT_SHA256,
            "candidate_commit": CANDIDATE_COMMIT,
            "workflow_head_sha": WORKFLOW_HEAD_SHA,
            "serialized_model_sha256": model_sha256,
        },
        "panel": {
            "canonical_sha256": PANEL_SHA256,
            "source_commit": SOURCE_COMMIT,
            "source_git_blob_sha1": SOURCE_BLOB_SHA1,
        },
        "restoration": {
            "framework": "Google Meridian",
            "framework_version": "2.2.2",
            "posterior_chains": int(posterior.sizes["chain"]),
            "retained_draws_per_chain": int(posterior.sizes["draw"]),
            "mcmc_sampling_invoked": False,
            "meridian_serde_load_meridian_invoked": True,
        },
        "classification": classification,
        "diagnostics": diagnostics,
        "posterior_dependence": posterior_dependence,
        "posterior_predictive_review": posterior_predictive_review,
        "numeric_export_reconciliation": {
            "status": "PASS",
            "parameter_rows": int(len(merged)),
            "fields_compared": columns,
            "rtol": 1e-6,
            "atol": 1e-6,
        },
        "interpretation": (
            "The corrected diagnostic exporter was rerun against the posterior restored "
            "from the exact saved Meridian protobuf. This is a post-fit verification, "
            "not a refit. The strict convergence gate correctly remains FAIL."
        ),
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "saved_aks_posterior_verification.json").write_text(
        json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8"
    )
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Restore the saved AKS Meridian model and verify corrected posterior diagnostics without MCMC."
    )
    parser.add_argument("--artifact-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    report = verify_saved_artifact(args.artifact_dir, args.output_dir)
    print(json.dumps({
        "verification_status": report["verification_status"],
        "convergence_gate": report["diagnostics"]["convergence_gate"]["status"],
        "deterministic_prior_parameter_count": report["classification"]["deterministic_prior_parameter_count"],
        "stochastic_rhat_unassessed": report["classification"]["stochastic_rhat_unassessed"],
        "divergence_count": report["diagnostics"]["divergence_count"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
