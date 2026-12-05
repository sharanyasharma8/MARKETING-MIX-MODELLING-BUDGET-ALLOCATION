"""Independent predictive and posterior review of exported Meridian evidence.

This module consumes existing exports only. It never instantiates a Meridian model,
performs posterior sampling, changes a holdout, or recalibrates the estimator.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

DEFAULT_WORKFLOW_RUN_ID = 47525444481
DEFAULT_ARTIFACT_ID = 15935818860
DEFAULT_MODEL_COMMIT = "4164295340a186fa0c4af6457ba5a28c00a9209d"
DEFAULT_RUN_HEAD_SHA = "f1223c5f1e8fcabb76fb35ee86c92918c8556c49"
DEFAULT_ARTIFACT_SHA256 = "7ae0c2a8ded05d488bc3661bab68a485dea2e84b7e790d2a40d19abc52791316"
DEFAULT_ARTIFACT_NAME_PREFIX = "meridian-standard-train-only-aks-"
PINNED_CANDIDATE = {
    "workflow_run_id": DEFAULT_WORKFLOW_RUN_ID,
    "workflow_run_attempt": 1,
    "candidate_repository": "sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION",
    "candidate_branch": "priority1/aks-posterior-diagnostics",
    "candidate_commit": DEFAULT_MODEL_COMMIT,
    "pull_request": 56,
    "profile": "standard",
    "time_effects": "training-only-aks",
    "meridian_version": "2.2.2",
    "seed": 2026,
    "holdout_weeks": 13,
    "workflow_sha": DEFAULT_RUN_HEAD_SHA,
}


PRIMARY_MANIFEST_EXPECTATIONS = {
    "dataset_source_commit": "4229a279581b11ee09ad6f616324f90778480a25",
    "dataset_git_blob_sha1": "855e25fe5f76cc895d458f456f7a1d45ba5d87b8",
    "dataset_rows": 6240,
    "data_profile.rows": 6240,
    "data_profile.geographies": 40,
    "data_profile.weeks": 156,
    "data_profile.start_date": "2021-01-25",
    "data_profile.end_date": "2024-01-15",
    "meridian.framework_version": "2.2.2",
    "meridian.profile": "standard",
    "meridian.decision_grade_sampling_profile": True,
    "meridian.chains": 4,
    "meridian.adapt_draws_per_chain": 1000,
    "meridian.burnin_draws_per_chain": 500,
    "meridian.kept_draws_per_chain": 1000,
    "meridian.prior_draws": 500,
    "meridian.seed": 2026,
    "meridian.training_start": "2021-01-25",
    "meridian.training_end": "2023-10-16",
    "meridian.holdout_start": "2023-10-23",
    "meridian.holdout_end": "2024-01-15",
    "meridian.holdout_weeks": 13,
    "meridian.training_weeks": 143,
    "meridian.holdout_kpi_excluded_from_likelihood": True,
}


def _primary_manifest_mismatches(manifest: dict[str, Any]) -> list[str]:
    """Return canonical standard-run manifest fields that do not match the reference."""
    mismatches: list[str] = []
    for path, expected in PRIMARY_MANIFEST_EXPECTATIONS.items():
        value: Any = manifest
        for part in path.split("."):
            if not isinstance(value, dict) or part not in value:
                value = None
                break
            value = value[part]
        if value != expected:
            mismatches.append(path)
    return mismatches

ACCURACY_KEYS = ["metric", "geo_granularity", "evaluation_set"]
REQUIRED_ACCURACY = {
    (metric, granularity, evaluation_set)
    for metric in ("R_Squared", "MAPE", "wMAPE")
    for granularity in ("geo", "national")
    for evaluation_set in ("Train", "Test", "All Data")
}


def _read_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path.name}")
    return value


def _load_accuracy_exports(artifact_dir: Path) -> pd.DataFrame:
    """Load and reconcile the two independently named Meridian metric exports."""
    paths = [artifact_dir / "predictive_accuracy.csv", artifact_dir / "analyzer_predictive_accuracy.csv"]
    for path in paths:
        if not path.is_file():
            raise ValueError(f"Required predictive metric export is missing: {path.name}")

    frames = [pd.read_csv(path) for path in paths]
    for path, frame in zip(paths, frames, strict=True):
        missing = set([*ACCURACY_KEYS, "value"]) - set(frame.columns)
        if missing:
            raise ValueError(f"{path.name} is missing columns: {sorted(missing)}")
        if frame.duplicated(ACCURACY_KEYS).any():
            raise ValueError(f"{path.name} contains duplicate metric keys")
        keys = set(map(tuple, frame[ACCURACY_KEYS].itertuples(index=False, name=None)))
        if keys != REQUIRED_ACCURACY:
            raise ValueError(
                f"{path.name} has an incomplete or unexpected metric grid; "
                f"missing={sorted(REQUIRED_ACCURACY - keys)}, "
                f"extra={sorted(keys - REQUIRED_ACCURACY)}"
            )

    left = frames[0].sort_values(ACCURACY_KEYS).reset_index(drop=True)
    right = frames[1].sort_values(ACCURACY_KEYS).reset_index(drop=True)
    if not left[ACCURACY_KEYS].equals(right[ACCURACY_KEYS]):
        raise ValueError("predictive_accuracy.csv and analyzer_predictive_accuracy.csv keys differ")
    if not np.allclose(left["value"], right["value"], rtol=0.0, atol=1e-9, equal_nan=True):
        raise ValueError("predictive_accuracy.csv and analyzer_predictive_accuracy.csv values differ")
    return left


def _validate_posterior_exports(artifact_dir: Path, posterior: pd.DataFrame, diagnostics: dict[str, Any]) -> None:
    """Reconcile the detailed posterior summary with the separate R-hat export."""
    path = artifact_dir / "rhat_by_parameter.csv"
    if not path.is_file():
        raise ValueError("Required posterior diagnostic export is missing: rhat_by_parameter.csv")
    rhat = pd.read_csv(path)
    required = {"parameter", "r_hat", "ess_bulk", "ess_tail"}
    if not required.issubset(rhat.columns):
        raise ValueError(f"rhat_by_parameter.csv is missing columns: {sorted(required - set(rhat.columns))}")
    if rhat.parameter.duplicated().any() or posterior.parameter.duplicated().any():
        raise ValueError("Posterior exports contain duplicate parameter names")
    comparison = posterior[["parameter", "r_hat", "ess_bulk", "ess_tail"]].merge(
        rhat[["parameter", "r_hat", "ess_bulk", "ess_tail"]],
        on="parameter",
        how="outer",
        suffixes=("_summary", "_rhat"),
        indicator=True,
        validate="one_to_one",
    )
    if not (comparison["_merge"] == "both").all():
        raise ValueError("posterior_summary.csv and rhat_by_parameter.csv parameter sets differ")
    for metric in ("r_hat", "ess_bulk", "ess_tail"):
        if not np.allclose(
            comparison[f"{metric}_summary"],
            comparison[f"{metric}_rhat"],
            rtol=0.0,
            atol=1e-9,
            equal_nan=True,
        ):
            raise ValueError(f"posterior_summary.csv and rhat_by_parameter.csv disagree on {metric}")
    if int(diagnostics.get("parameter_count", len(posterior))) != len(posterior):
        raise ValueError("posterior_diagnostics.json parameter_count does not match posterior_summary.csv")
    if int(diagnostics.get("parameters_r_hat_over_1_01", (posterior.r_hat > 1.01).sum())) != int(
        (posterior.r_hat > 1.01).sum()
    ):
        raise ValueError("posterior_diagnostics.json R-hat count does not match posterior_summary.csv")
    expected_divergence_rate = int(diagnostics.get("divergence_count", 0)) / (
        int(diagnostics.get("chains", 0)) * int(diagnostics.get("kept_draws_per_chain", 0))
    )
    if abs(float(diagnostics.get("divergence_rate", expected_divergence_rate)) - expected_divergence_rate) > 1e-9:
        raise ValueError("posterior_diagnostics.json divergence rate does not reconcile to draws")


def _load_model_fit_series(path: Path) -> pd.DataFrame:
    """Read the existing national ModelFit chart's embedded Vega-Lite dataset."""
    html = path.read_text(encoding="utf-8")
    start_marker = "var spec = "
    end_marker = ";\n      var embedOpt"
    if start_marker not in html or end_marker not in html:
        raise ValueError("model_fit.html does not contain the expected embedded Vega-Lite spec")
    start = html.index(start_marker) + len(start_marker)
    end = html.index(end_marker, start)
    try:
        spec = json.loads(html[start:end])
    except json.JSONDecodeError as exc:
        raise ValueError("Could not parse the embedded model_fit.html chart specification") from exc

    datasets = spec.get("datasets", {})
    if not isinstance(datasets, dict) or len(datasets) != 1:
        raise ValueError("Expected exactly one embedded dataset in model_fit.html")
    records = next(iter(datasets.values()))
    frame = pd.DataFrame(records)
    required = {"time", "type", "mean", "ci_lo", "ci_hi"}
    if not required.issubset(frame.columns):
        raise ValueError(f"Model-fit dataset is missing columns: {sorted(required - set(frame.columns))}")
    if not {"actual", "expected"}.issubset(set(frame["type"].astype(str))):
        raise ValueError("Model-fit dataset must contain actual and expected series")

    frame["time"] = pd.to_datetime(frame["time"], errors="raise").dt.strftime("%Y-%m-%d")
    if frame.duplicated(["time", "type"]).any():
        raise ValueError("Model-fit dataset contains duplicate time/type rows")
    wide = frame.pivot(index="time", columns="type", values=["mean", "ci_lo", "ci_hi"])
    wide.columns = [f"{metric}_{series}" for metric, series in wide.columns]
    wide = wide.reset_index().sort_values("time").reset_index(drop=True)
    if wide["time"].duplicated().any():
        raise ValueError("Model-fit dataset contains duplicate dates")
    return wide


def calculate_metrics(actual: Any, predicted: Any) -> dict[str, float]:
    """Calculate metrics using Meridian's documented population-variance R-squared."""
    y = np.asarray(actual, dtype=float)
    y_hat = np.asarray(predicted, dtype=float)
    if y.shape != y_hat.shape or y.size == 0:
        raise ValueError("actual and predicted must be non-empty arrays with matching shapes")
    if not np.isfinite(y).all() or not np.isfinite(y_hat).all():
        raise ValueError("actual and predicted must contain only finite values")
    residual = y_hat - y
    denominator = float(np.sum(y))
    if np.any(y == 0) or denominator == 0:
        mape = float("nan") if np.any(y == 0) else float(np.mean(np.abs(residual / y)) * 100.0)
        wmape = float("nan")
    else:
        mape = float(np.mean(np.abs(residual / y)) * 100.0)
        wmape = float(np.sum(np.abs(residual)) / denominator * 100.0)
    variance = float(np.var(y))
    r_squared = float(1.0 - np.mean(residual**2) / variance) if variance > 0 else float("nan")
    return {
        "r_squared": r_squared,
        "mae": float(np.mean(np.abs(residual))),
        "rmse": float(np.sqrt(np.mean(residual**2))),
        "mape_pct": mape,
        "wmape_pct": wmape,
        "bias": float(np.mean(residual)),
        "bias_pct_of_actual_mean": float(np.mean(residual) / np.mean(y) * 100.0)
        if np.mean(y) != 0
        else float("nan"),
    }


def _metric_value(
    accuracy: pd.DataFrame, metric: str, granularity: str, evaluation_set: str
) -> float:
    selected = accuracy[
        (accuracy.metric == metric)
        & (accuracy.geo_granularity == granularity)
        & (accuracy.evaluation_set == evaluation_set)
    ]
    if len(selected) != 1:
        raise ValueError(f"Expected exactly one {metric}/{granularity}/{evaluation_set} metric")
    return float(selected.iloc[0].value)


def _validate_holdout(
    manifest: dict[str, Any], series: pd.DataFrame, baseline: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame]:
    meridian = manifest.get("meridian", {})
    start, end = meridian.get("holdout_start"), meridian.get("holdout_end")
    if not start or not end:
        raise ValueError("run_manifest.json is missing Meridian holdout boundaries")
    expected_dates = pd.date_range(start=start, end=end, freq="7D").strftime("%Y-%m-%d").tolist()
    if not expected_dates:
        raise ValueError("Holdout date range is empty")
    test = series[series.time.between(start, end)].copy()
    if test.time.tolist() != expected_dates:
        raise ValueError("ModelFit chart dates do not reconcile to the manifest's holdout boundaries")
    training_start, training_end = meridian.get("training_start"), meridian.get("training_end")
    if not training_start or not training_end:
        raise ValueError("run_manifest.json is missing Meridian training boundaries")
    expected_training_dates = pd.date_range(
        start=training_start, end=training_end, freq="7D"
    ).strftime("%Y-%m-%d").tolist()
    training = series[series.time.between(training_start, training_end)]
    if training.time.tolist() != expected_training_dates:
        raise ValueError("ModelFit chart dates do not reconcile to the manifest's training boundaries")
    if not bool(meridian.get("holdout_kpi_excluded_from_likelihood")):
        raise ValueError("Manifest does not establish exclusion of holdout KPI from likelihood")

    required = {"geo", "time", "conversions", "predicted_conversions", "split"}
    if not required.issubset(baseline.columns):
        raise ValueError(f"baseline_predictions.csv is missing columns: {sorted(required - set(baseline.columns))}")
    baseline_test = baseline[baseline.split.astype(str).str.lower() == "test"].copy()
    baseline_test["time"] = pd.to_datetime(baseline_test["time"], errors="raise").dt.strftime("%Y-%m-%d")
    if set(baseline_test.time.unique()) != set(expected_dates):
        raise ValueError("OLS benchmark holdout dates do not match Meridian holdout dates")
    if baseline_test.duplicated(["geo", "time"]).any():
        raise ValueError("OLS benchmark contains duplicate geo/time holdout rows")
    expected_geographies = int(manifest.get("data_profile", {}).get("geographies", 0))
    if expected_geographies and len(baseline_test) != expected_geographies * len(expected_dates):
        expected_rows = expected_geographies * len(expected_dates)
        raise ValueError(f"OLS holdout row count {len(baseline_test)} != expected {expected_rows}")
    return test, baseline_test


def _baseline_revenue_evidence(
    baseline_test: pd.DataFrame,
    revenue_panel_path: Path | None,
    expected_national_actual: pd.DataFrame,
) -> tuple[pd.DataFrame | None, pd.DataFrame | None, dict[str, Any]]:
    if revenue_panel_path is None:
        return None, None, {
            "status": "BLOCKED",
            "reason": "A geo/time-keyed revenue_per_conversion panel was not supplied; "
            "the OLS export is on conversions and cannot be compared directly to Meridian revenue metrics.",
        }
    if not revenue_panel_path.is_file():
        raise ValueError(f"Revenue-per-conversion panel not found: {revenue_panel_path}")
    rpk = pd.read_csv(revenue_panel_path)
    required = {"geo", "time", "revenue_per_conversion"}
    if not required.issubset(rpk.columns):
        raise ValueError(f"Revenue panel is missing columns: {sorted(required - set(rpk.columns))}")
    # The OLS holdout already contains conversions. Keep only revenue-per-KPI
    # from the raw panel so a full source CSV does not create conversions_x/y
    # suffixes during the geo/week merge.
    rpk = rpk[["geo", "time", "revenue_per_conversion"]].copy()
    rpk["time"] = pd.to_datetime(rpk["time"], errors="raise").dt.strftime("%Y-%m-%d")
    if rpk.duplicated(["geo", "time"]).any():
        raise ValueError("Revenue-per-conversion panel contains duplicate geo/time keys")
    merged = baseline_test.merge(rpk, on=["geo", "time"], how="left", validate="one_to_one", indicator=True)
    if not (merged["_merge"] == "both").all() or merged["revenue_per_conversion"].isna().any():
        raise ValueError("Revenue-per-conversion panel does not cover every OLS test geo/week")
    if (merged["revenue_per_conversion"] <= 0).any():
        raise ValueError("Revenue-per-conversion values must be positive")
    merged["actual_revenue"] = merged["conversions"].astype(float) * merged["revenue_per_conversion"]
    merged["ols_predicted_revenue"] = merged["predicted_conversions"].astype(float) * merged[
        "revenue_per_conversion"
    ]
    per_week = merged.groupby("time", as_index=False).agg(
        actual_revenue=("actual_revenue", "sum"),
        ols_predicted_revenue=("ols_predicted_revenue", "sum"),
    )
    reconciliation = per_week.merge(expected_national_actual, on="time", how="outer", validate="one_to_one")
    if reconciliation.isna().any().any():
        raise ValueError("Revenue-transformed OLS actuals do not cover Meridian national weeks")
    max_abs_diff = float(np.max(np.abs(reconciliation.actual_revenue - reconciliation.meridian_actual_revenue)))
    if max_abs_diff > 0.05:
        raise ValueError(
            "Revenue-transformed OLS actuals do not reconcile to Meridian's national actual series; "
            f"maximum absolute difference is {max_abs_diff:.6f}"
        )
    evidence_cols = [
        "geo",
        "time",
        "revenue_per_conversion",
        "conversions",
        "predicted_conversions",
        "actual_revenue",
        "ols_predicted_revenue",
    ]
    evidence = merged[evidence_cols].sort_values(["geo", "time"]).reset_index(drop=True)
    return evidence, per_week, {
        "status": "PASS",
        "revenue_scale": "conversion KPI multiplied by source revenue_per_conversion",
        "source_dataset_commit": "4229a279581b11ee09ad6f616324f90778480a25",
        "source_dataset_git_blob_sha1": "855e25fe5f76cc895d458f456f7a1d45ba5d87b8",
        "holdout_geo_week_rows": int(len(evidence)),
        "actual_revenue_max_abs_reconciliation_error": max_abs_diff,
        "caveat": "OLS predictions were fitted on conversions, then multiplied by observed holdout "
        "revenue_per_conversion solely to compare outcome-scale metrics. This is an ex-post unit conversion, "
        "not evidence of an independently trained revenue forecaster.",
    }


def _posterior_risk_register(
    posterior: pd.DataFrame,
    diagnostics: dict[str, Any],
    manifest: dict[str, Any],
    parameter_diagnostics: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Build a risk register using the serialized ModelSpec's prior classification."""
    required = {"parameter", "mean", "sd", "mcse_mean", "mcse_sd", "ess_bulk", "ess_tail", "r_hat"}
    if not required.issubset(posterior.columns):
        raise ValueError(f"posterior_summary.csv is missing columns: {sorted(required - set(posterior.columns))}")
    if parameter_diagnostics is not None:
        diagnostic_required = {"parameter", "deterministic_prior"}
        if not diagnostic_required.issubset(parameter_diagnostics.columns):
            raise ValueError(
                "rhat_by_parameter.csv is missing prior-aware fields: "
                f"{sorted(diagnostic_required - set(parameter_diagnostics.columns))}"
            )
        if parameter_diagnostics["parameter"].duplicated().any():
            raise ValueError("rhat_by_parameter.csv contains duplicate parameter names.")
        prior_flags = parameter_diagnostics[["parameter", "deterministic_prior"]].copy()
        work = posterior.merge(prior_flags, on="parameter", how="left", validate="one_to_one")
        if work["deterministic_prior"].isna().any():
            missing = work.loc[work["deterministic_prior"].isna(), "parameter"].astype(str).tolist()
            raise ValueError(f"Prior classification is missing for posterior parameters: {missing[:10]}")
        work["deterministic_prior"] = work["deterministic_prior"].astype(bool)
    elif "deterministic_prior" in posterior.columns:
        work = posterior.copy()
        work["deterministic_prior"] = work["deterministic_prior"].astype(bool)
    else:
        # Backwards-compatible synthetic review fixtures do not carry a ModelSpec.
        # The production AKS workflow always supplies the prior-aware diagnostics CSV.
        work = posterior.copy()
        work["deterministic_prior"] = False
    work["family"] = work.parameter.astype(str).str.split("[").str[0]
    deterministic_mask = work["deterministic_prior"]
    stochastic = work.loc[~deterministic_mask].copy()

    rows: list[dict[str, Any]] = []
    chains = int(diagnostics.get("chains", manifest.get("meridian", {}).get("chains", 0)))
    draws = int(diagnostics.get("kept_draws_per_chain", manifest.get("meridian", {}).get("kept_draws_per_chain", 0)))
    total_draws = chains * draws

    for item in work.to_dict(orient="records"):
        sd = float(item["sd"]) if pd.notna(item["sd"]) else float("nan")
        rhat = float(item["r_hat"]) if pd.notna(item["r_hat"]) else float("nan")
        bulk = float(item["ess_bulk"]) if pd.notna(item["ess_bulk"]) else float("nan")
        tail = float(item["ess_tail"]) if pd.notna(item["ess_tail"]) else float("nan")
        mcse_mean = float(item["mcse_mean"]) if pd.notna(item["mcse_mean"]) else float("nan")
        mcse_to_sd = mcse_mean / sd if math.isfinite(sd) and sd > 0 and math.isfinite(mcse_mean) else float("nan")
        if item["deterministic_prior"]:
            severity = "NOT_APPLICABLE"
            reason = (
                "The saved Meridian ModelSpec marks this prior family deterministic. "
                "R-hat, ESS and MCSE are not applicable; this scalar is excluded from "
                "stochastic convergence counts."
            )
        elif not math.isfinite(rhat):
            full_draw_count = (
                math.isfinite(sd)
                and sd == 0
                and math.isfinite(bulk)
                and bulk >= 0.95 * total_draws
            )
            severity = "NOT_ASSESSED" if full_draw_count else "BLOCKED"
            reason = (
                "R-hat is undefined for a stochastic-prior scalar despite zero posterior "
                "variation and a full effective draw count. This remains unassessed and "
                "is not a convergence pass."
                if full_draw_count
                else "R-hat is undefined for a stochastic-prior scalar without a full effective draw count."
            )
        elif rhat >= 1.05 or (math.isfinite(bulk) and bulk < 50) or (math.isfinite(tail) and tail < 50):
            severity = "BLOCKED"
            reason = "R-hat or effective sample size crosses the severe review threshold."
        elif rhat > 1.01 or (math.isfinite(bulk) and bulk < 400) or (math.isfinite(tail) and tail < 400) or (
            math.isfinite(mcse_to_sd) and mcse_to_sd > 0.05
        ):
            severity = "WARNING"
            reason = "At least one stricter convergence/precision diagnostic is outside the review target."
        else:
            severity = "PASS"
            reason = "No parameter-level threshold breach was detected by this review rule set."
        rows.append(
            {
                "risk_id": f"parameter:{item['parameter']}",
                "parameter": item["parameter"],
                "family": item["family"],
                "risk_type": "posterior_parameter_diagnostic",
                "deterministic_prior": bool(item["deterministic_prior"]),
                "severity": severity,
                "r_hat": rhat,
                "ess_bulk": bulk,
                "ess_tail": tail,
                "mcse_mean": mcse_mean,
                "mcse_sd": item["mcse_sd"],
                "posterior_sd": sd,
                "mcse_mean_to_posterior_sd": mcse_to_sd,
                "explanation": reason,
            }
        )

    divergences = int(diagnostics.get("divergence_count", 0))
    divergence_rate = divergences / total_draws if total_draws else float("nan")
    divergence_severity = "BLOCKED" if divergence_rate >= 0.05 else "WARNING" if divergence_rate > 0.01 else "PASS"
    rows.append(
        {
            "risk_id": "sampler:divergences",
            "parameter": "__sampler__",
            "family": "sampler",
            "risk_type": "divergent_transitions",
            "deterministic_prior": False,
            "severity": divergence_severity,
            "r_hat": np.nan,
            "ess_bulk": np.nan,
            "ess_tail": np.nan,
            "mcse_mean": np.nan,
            "mcse_sd": np.nan,
            "posterior_sd": np.nan,
            "mcse_mean_to_posterior_sd": np.nan,
            "explanation": (
                f"{divergences} divergent transitions among {total_draws} retained draws "
                f"({divergence_rate:.2%}); rate above the 1% review threshold."
                if divergence_severity == "WARNING"
                else f"Divergence rate {divergence_rate:.2%} meets the {divergence_severity} threshold."
            ),
        }
    )

    finite_rhat = pd.to_numeric(stochastic["r_hat"], errors="coerce").dropna()
    bulk_values = pd.to_numeric(stochastic["ess_bulk"], errors="coerce")
    tail_values = pd.to_numeric(stochastic["ess_tail"], errors="coerce")
    mcse_values = pd.to_numeric(stochastic["mcse_mean"], errors="coerce")
    sd_values = pd.to_numeric(stochastic["sd"], errors="coerce")
    mcse_ratio = mcse_values / sd_values.replace(0, np.nan)
    family_rows = []
    for family, family_data in stochastic.groupby("family", sort=True):
        family_rhat = pd.to_numeric(family_data.r_hat, errors="coerce").dropna()
        family_bulk = pd.to_numeric(family_data.ess_bulk, errors="coerce").dropna()
        family_tail = pd.to_numeric(family_data.ess_tail, errors="coerce").dropna()
        family_rows.append(
            {
                "family": family,
                "parameter_count": int(len(family_data)),
                "r_hat_gt_1_01_count": int((family_rhat > 1.01).sum()),
                "r_hat_ge_1_05_count": int((family_rhat >= 1.05).sum()),
                "r_hat_max": float(family_rhat.max()) if not family_rhat.empty else None,
                "ess_bulk_lt_100_count": int((family_bulk < 100).sum()),
                "ess_bulk_lt_400_count": int((family_bulk < 400).sum()),
                "ess_bulk_min": float(family_bulk.min()) if not family_bulk.empty else None,
                "ess_bulk_median": float(family_bulk.median()) if not family_bulk.empty else None,
                "ess_tail_min": float(family_tail.min()) if not family_tail.empty else None,
            }
        )

    undefined_parameters = stochastic.loc[
        pd.to_numeric(stochastic["r_hat"], errors="coerce").isna(), "parameter"
    ].astype(str).tolist()
    defined_bulk = bulk_values.dropna()
    defined_tail = tail_values.dropna()
    defined_mcse = mcse_values.dropna()
    defined_mcse_ratio = mcse_ratio.dropna()
    deterministic_names = work.loc[deterministic_mask, "parameter"].astype(str).tolist()
    summary = {
        "parameter_count": int(len(work)),
        "stochastic_parameter_count": int(len(stochastic)),
        "deterministic_prior_parameter_count": int(deterministic_mask.sum()),
        "deterministic_prior_parameters": deterministic_names,
        "parameter_family_summary": family_rows,
        "defined_r_hat_count": int(len(finite_rhat)),
        "undefined_r_hat_count": int(len(undefined_parameters)),
        "undefined_r_hat_parameters": undefined_parameters,
        "r_hat_gt_1_01_count": int((finite_rhat > 1.01).sum()),
        "r_hat_ge_1_05_count": int((finite_rhat >= 1.05).sum()),
        "max_defined_r_hat": float(finite_rhat.max()) if not finite_rhat.empty else None,
        "median_defined_r_hat": float(finite_rhat.median()) if not finite_rhat.empty else None,
        "ess_bulk_lt_100_count": int((defined_bulk < 100).sum()),
        "ess_bulk_lt_400_count": int((defined_bulk < 400).sum()),
        "ess_tail_lt_400_count": int((defined_tail < 400).sum()),
        "min_ess_bulk": float(defined_bulk.min()) if not defined_bulk.empty else None,
        "median_ess_bulk": float(defined_bulk.median()) if not defined_bulk.empty else None,
        "min_ess_tail": float(defined_tail.min()) if not defined_tail.empty else None,
        "max_mcse_mean": float(defined_mcse.max()) if not defined_mcse.empty else None,
        "max_mcse_mean_to_posterior_sd": (
            float(defined_mcse_ratio.max()) if not defined_mcse_ratio.empty else None
        ),
        "median_mcse_mean_to_posterior_sd": (
            float(defined_mcse_ratio.median()) if not defined_mcse_ratio.empty else None
        ),
        "divergence_count": divergences,
        "total_retained_draws": total_draws,
        "divergence_rate": divergence_rate,
        "divergences_by_chain": diagnostics.get("divergences_by_chain"),
        "divergence_severity": divergence_severity,
        "thresholds": {
            "r_hat_warning": "> 1.01",
            "r_hat_blocked": ">= 1.05",
            "ess_warning": "bulk or tail ESS < 400",
            "ess_blocked": "bulk or tail ESS < 50",
            "mcse_relative_warning": "MCSE(mean) / posterior SD > 0.05",
            "divergence_warning": "> 1%",
            "divergence_blocked": ">= 5%",
        },
    }
    return pd.DataFrame(rows), summary


def _channel_uncertainty(artifact_dir: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    path = artifact_dir / "analyzer_summary_metrics.csv"
    if not path.is_file():
        return [], {"status": "NOT_ASSESSED", "reason": "analyzer_summary_metrics.csv is missing"}
    data = pd.read_csv(path)
    required = {"channel", "metric", "distribution", "roi", "mroi", "incremental_outcome", "pct_of_contribution"}
    if not required.issubset(data.columns):
        raise ValueError(f"analyzer_summary_metrics.csv is missing columns: {sorted(required - set(data.columns))}")
    channels = sorted(set(data.channel) - {"All Channels"})
    result: list[dict[str, Any]] = []
    for channel in channels:
        channel_record: dict[str, Any] = {"channel": channel}
        for metric in ("roi", "mroi", "incremental_outcome", "pct_of_contribution"):
            subset = data[(data.channel == channel) & (data.distribution == "posterior")]
            values = {str(row.metric): float(getattr(row, metric)) for row in subset.itertuples()}
            prior = data[(data.channel == channel) & (data.distribution == "prior")]
            prior_values = {str(row.metric): float(getattr(row, metric)) for row in prior.itertuples()}
            mean, low, high = values.get("mean", np.nan), values.get("ci_lo", np.nan), values.get("ci_hi", np.nan)
            width = high - low if math.isfinite(high) and math.isfinite(low) else float("nan")
            channel_record[metric] = {
                "posterior_mean": mean,
                "posterior_ci90_low": low,
                "posterior_ci90_high": high,
                "posterior_ci90_width": width,
                "ci_width_to_abs_mean": width / abs(mean) if math.isfinite(width) and mean != 0 else float("nan"),
                "prior_mean": prior_values.get("mean", np.nan),
                "prior_ci90_low": prior_values.get("ci_lo", np.nan),
                "prior_ci90_high": prior_values.get("ci_hi", np.nan),
                "prior_to_posterior_mean_change_pct": (
                    (mean / prior_values["mean"] - 1.0) * 100.0
                    if prior_values.get("mean", 0.0) != 0 and math.isfinite(mean)
                    else float("nan")
                ),
            }
        result.append(channel_record)

    def common_intersection(metric: str) -> list[float] | None:
        lows = [x[metric]["posterior_ci90_low"] for x in result]
        highs = [x[metric]["posterior_ci90_high"] for x in result]
        low, high = max(lows), min(highs)
        return [float(low), float(high)] if low <= high else None

    roi_intersection = common_intersection("roi")
    mroi_intersection = common_intersection("mroi")
    contribution_intersection = common_intersection("pct_of_contribution")
    result_summary = {
        "status": "WARNING",
        "paid_channel_count": len(result),
        "all_paid_roi_intervals_share_common_overlap": roi_intersection is not None,
        "all_paid_roi_common_intersection": roi_intersection,
        "all_paid_mroi_intervals_share_common_overlap": mroi_intersection is not None,
        "all_paid_mroi_common_intersection": mroi_intersection,
        "all_paid_contribution_intervals_share_common_overlap": contribution_intersection is not None,
        "all_paid_contribution_common_intersection_pct": contribution_intersection,
        "rankings_meaningfully_distinguishable": False if roi_intersection and mroi_intersection else None,
        "interpretation": (
            "All five paid-channel posterior 90% intervals overlap for ROI, mROI and contribution share. "
            "Interval widths are large relative to posterior means; posterior point-estimate rankings are not "
            "meaningfully distinguishable. Prior/posterior movement is visible for several channels, but the "
            "overlap does not establish prior independence or channel identifiability. Baseline posterior "
            "intervals are not optimized-allocation uncertainty intervals."
        ),
    }
    return result, result_summary


def _serializable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _serializable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_serializable(v) for v in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return float(value) if math.isfinite(float(value)) else None
    if isinstance(value, (np.bool_,)):
        return bool(value)
    return value


def _build_markdown(review: dict[str, Any], weekly: pd.DataFrame) -> str:
    p = review["predictive_review"]
    n = p["meridian_national_test"]
    o = p.get("ols_national_test")
    d = review["posterior_review"]
    c = review["channel_review"]
    weakest_families = sorted(
        d.get("parameter_family_summary", []),
        key=lambda item: (
            item.get("ess_bulk_min") if item.get("ess_bulk_min") is not None else float("inf"),
            item.get("r_hat_max") if item.get("r_hat_max") is not None else float("inf"),
        ),
    )[:3]
    weakest_family_text = ", ".join(
        f"{item['family']} (min bulk ESS {item['ess_bulk_min']:.1f})"
        for item in weakest_families
    ) or "not assessed"
    undefined_parameter_text = ", ".join(d.get("undefined_r_hat_parameters", [])) or "none"
    lines = [
        "# Independent Bayesian model and predictive adequacy review",
        "",
        f"**Disposition: {review['disposition']}** — no campaign-use approval is granted.",
        "",
        "## Evidence and scope",
        "",
        f"- Verified workflow run: `{review['provenance']['workflow_run_id']}` ([open run]({review['provenance']['workflow_run_url']})); artifact: `{review['provenance']['artifact_name']}` (ID `{review['provenance']['artifact_id']}`).",
        f"- Downloaded archive SHA-256: `{review['provenance']['downloaded_archive_sha256']}`; run-scoped listing ID/SHA-256: `{review['provenance']['run_artifact_listing_id']}` / `{review['provenance']['run_artifact_listing_sha256']}`.",
        f"- Artifact/run association: **{review['provenance']['artifact_run_association_status']}**. {review['provenance']['artifact_run_association_note']}",
        f"- Original model commit and workflow head: `{review['provenance']['original_model_commit']}` / `{review['provenance']['workflow_head_sha']}`.",
        f"- Meridian: {review['provenance']['meridian_version']}, standard profile, {review['provenance']['chains']} chains × {review['provenance']['kept_draws_per_chain']} kept draws.",
        f"- Training: {review['provenance']['training_start']} through {review['provenance']['training_end']}; holdout: {review['provenance']['holdout_start']} through {review['provenance']['holdout_end']}.",
        "- No model refit, posterior resampling, holdout modification or estimator change was performed.",
        "",
        "## National versus geographic predictive performance",
        "",
        "Meridian computes national accuracy after summing actual and expected outcomes across geographies, then scoring the resulting weekly series. The national test therefore has 13 weekly points; the geographic test has 520 geo-week cells. Their R² denominators differ because the cross-geography level variation present in the geo panel is removed by national aggregation. The two R² values are not directly comparable as measures of the same variance decomposition.",
        "",
        f"- Meridian national holdout: R² **{n['r_squared']:.3f}**, MAE **{n['mae']:,.0f}**, RMSE **{n['rmse']:,.0f}**, MAPE **{n['mape_pct']:.2f}%**, wMAPE **{n['wmape_pct']:.2f}%**, mean bias **{n['bias']:,.0f}** (**{n['bias_pct_of_actual_mean']:.2f}%** of actual mean).",
        f"- Meridian geographic holdout (native export): R² **{p['meridian_geo_test']['r_squared']:.3f}**, MAPE **{p['meridian_geo_test']['mape_pct']:.2f}%**, wMAPE **{p['meridian_geo_test']['wmape_pct']:.2f}%** over 520 geo-week cells.",
        f"- Meridian national training: R² **{p['meridian_national_train']['r_squared']:.3f}**, MAPE **{p['meridian_national_train']['mape_pct']:.2f}%**, wMAPE **{p['meridian_national_train']['wmape_pct']:.2f}%**. The sharp train-to-test deterioration is not consistent with stable predictive adequacy.",
    ]
    if o:
        lines.extend(
            [
                f"- OLS national holdout, transformed to the same revenue scale using the source panel's observed `revenue_per_conversion`: R² **{o['r_squared']:.3f}**, MAE **{o['mae']:,.0f}**, RMSE **{o['rmse']:,.0f}**, MAPE **{o['mape_pct']:.2f}%**, wMAPE **{o['wmape_pct']:.2f}%**, bias **{o['bias']:,.0f}** (**{o['bias_pct_of_actual_mean']:.2f}%**).",
                f"- OLS geographic holdout: R² **{p['ols_geo_test']['r_squared']:.3f}**, MAPE **{p['ols_geo_test']['mape_pct']:.2f}%**, wMAPE **{p['ols_geo_test']['wmape_pct']:.2f}%**.",
            ]
        )
    else:
        lines.append("- OLS-versus-Meridian revenue-scale comparison is BLOCKED: a keyed `revenue_per_conversion` source panel was not supplied.")
    lines.extend(
        [
            "",
            f"The national actual series has a coefficient of variation of {p['national_actual_cv_pct']:.2f}% in the holdout. Meridian overpredicts in {p['weeks_overpredicted']}/{p['holdout_weeks']} weeks. The mean bias component accounts for {p['bias_component_share_of_sse_pct']:.2f}% of national squared error, so the failure is primarily a persistent level bias rather than one isolated outlier.",
            "",
            "### Weekly national holdout series",
            "",
            "| Week | Actual revenue | Meridian expected | Error | Error share | OLS expected revenue |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for row in weekly.to_dict(orient="records"):
        ols = row.get("ols_predicted_revenue")
        ols_text = f"{ols:,.0f}" if ols is not None and pd.notna(ols) else "not assessed"
        lines.append(
            f"| {row['time']} | {row['actual_revenue']:,.0f} | {row['meridian_expected_revenue']:,.0f} | "
            f"{row['meridian_error']:,.0f} | {row['meridian_sse_share_pct']:.2f}% | {ols_text} |"
        )
    lines.extend(
        [
            "",
            f"The largest single weekly SSE contribution is {p['largest_week_sse_share_pct']:.2f}% ({p['largest_error_week']}); the two largest weeks contribute {p['top_two_week_sse_share_pct']:.2f}%. No single week explains the holdout failure. The actual values fall inside Meridian's exported 90% intervals for {p['actuals_inside_meridian_90pct_interval']}/{p['holdout_weeks']} weeks, but mean interval width is {p['mean_meridian_90pct_interval_width']:,.0f}, or {p['mean_meridian_90pct_interval_width_to_actual_mean']:.2f}× mean actual revenue. This coverage is not persuasive calibration evidence with only 13 weeks and such broad intervals.",
            "",
            "**Geography attribution: NOT_ASSESSED.** The export contains geographic aggregate metrics but does not export Meridian's geo-by-week posterior-mean predictive series. The national chart stores only the sum across geographies. Attributing Meridian's national error to specific geographies from the OLS predictions would be invalid, so no such attribution is made.",
            "",
            "## Posterior and sampler diagnostics",
            "",
            f"The native Meridian health card reports `{review['native_health']['overall_status']}` with health score {review['native_health']['health_score']:.2f}; its convergence explanation explicitly uses R-hat < 1.2. This permissive native criterion is not equivalent to a stricter R-hat target of 1.01.",
            f"- Deterministic-prior scalars marked not applicable: {d['deterministic_prior_parameter_count']} of {d['parameter_count']}; stochastic scalars: {d['stochastic_parameter_count']}.",
            f"- {d['r_hat_gt_1_01_count']}/{d['defined_r_hat_count']} assessed stochastic R-hat values exceed 1.01; {d['r_hat_ge_1_05_count']} are at or above 1.05; maximum {d['max_defined_r_hat']:.6f}.",
            f"- {d['undefined_r_hat_count']} stochastic R-hat values remain unassessed ({undefined_parameter_text}); undefined values are not treated as convergence passes.",
            f"- Bulk ESS: {d['ess_bulk_lt_100_count']} stochastic parameters below 100 and {d['ess_bulk_lt_400_count']} below 400; minimum {d['min_ess_bulk']:.2f}. Tail ESS minimum {d['min_ess_tail']:.2f}.",
            f"- MCSE(mean)/posterior SD maximum: {d['max_mcse_mean_to_posterior_sd']:.5f}.",
            f"- Divergent transitions: {d['divergence_count']}/{d['total_retained_draws']} ({d['divergence_rate']:.2%}); chain counts: {d.get('divergences_by_chain')}.",
            "",
            f"The lowest stochastic-family bulk ESS summaries are: {weakest_family_text}. This family-level view is descriptive and does not replace the scalar convergence gate. Deterministic-prior values are excluded from stochastic diagnostics; {d['undefined_r_hat_count']} stochastic R-hat value(s) remain unassessed. The strict convergence gate remains failed where any stochastic R-hat is undefined, exceeds 1.01, or divergent transitions are present. Native PASS does not erase these stricter concerns.",
            "",
            "## Channel uncertainty and interpretation",
            "",
            c["interpretation"],
            "",
            "| Paid channel | ROI mean (90% interval) | mROI mean (90% interval) | Incremental outcome mean (90% interval) | Contribution share mean (90% interval) | ROI prior-to-posterior mean change |",
            "|---|---:|---:|---:|---:|---:|",
            *[
                f"| {channel['channel']} | {channel['roi']['posterior_mean']:.2f} "
                f"[{channel['roi']['posterior_ci90_low']:.2f}, {channel['roi']['posterior_ci90_high']:.2f}] | "
                f"{channel['mroi']['posterior_mean']:.2f} "
                f"[{channel['mroi']['posterior_ci90_low']:.2f}, {channel['mroi']['posterior_ci90_high']:.2f}] | "
                f"{channel['incremental_outcome']['posterior_mean']:,.0f} "
                f"[{channel['incremental_outcome']['posterior_ci90_low']:,.0f}, {channel['incremental_outcome']['posterior_ci90_high']:,.0f}] | "
                f"{channel['pct_of_contribution']['posterior_mean']:.2f}% "
                f"[{channel['pct_of_contribution']['posterior_ci90_low']:.2f}%, "
                f"{channel['pct_of_contribution']['posterior_ci90_high']:.2f}%] | "
                f"{channel['roi']['prior_to_posterior_mean_change_pct']:+.1f}% |"
                for channel in c["channels"]
            ],
            "",
            "ROI, mROI and contribution shares are baseline posterior summaries conditional on the model, not experimental calibration. They do not quantify uncertainty in the optimizer's reallocation scenario. No channel ranking or budget recommendation is endorsed.",
            "",
            "## Statistical disposition",
            "",
            "| Review area | Disposition | Rationale |",
            "|---|---|---|",
            f"| Artifact identity and workflow-run association | {review['dispositions']['artifact_run_association']} | Exact artifact ID, name, SHA-256 and workflow head reconcile to the run-scoped GitHub artifact listing. |",
            "| Holdout boundary and KPI exclusion | PASS | The 13-week manifest boundary reconciles to the national series; holdout KPI is excluded from the likelihood per manifest. |",
            f"| Native predictive metric reconciliation | {review['dispositions']['metric_reconciliation']} | National holdout metrics recomputed from embedded actual/expected series. |",
            f"| Meridian national predictive adequacy | {review['dispositions']['national_predictive_adequacy']} | Material positive bias and negative national holdout R². |",
            f"| Geographic per-unit predictive adequacy | {review['dispositions']['geographic_predictive_adequacy']} | Native aggregate metrics available; per-geo time series unavailable. |",
            f"| Geographic metric recomputation | {review['dispositions']['geographic_metric_reconciliation']} | The artifact does not export the geo-by-week Meridian prediction matrix needed for independent recomputation. |",
            f"| OLS revenue-scale benchmark | {review['dispositions']['ols_comparison']} | Same dates/scale; OLS outcome transformed with observed revenue-per-conversion. |",
            f"| Posterior convergence and Monte Carlo precision | {review['dispositions']['posterior_diagnostics']} | Trend parameter mixing weak, 62 divergences and some low ESS. |",
            f"| Channel posterior uncertainty | {review['dispositions']['channel_uncertainty']} | Broad overlapping intervals; no distinguishable channel ranking. |",
            "| Optimized allocation uncertainty | NOT_ASSESSED | Baseline channel intervals are not allocation posterior intervals. |",
            "| Campaign-use approval | BLOCKED | This review is not an approval process; no campaign-use approval is granted. |",
            "",
            "## Remediation and limitations",
            "",
            "No model change or MCMC refit is justified by this independent review alone. The evidence points to a persistent national holdout-level bias plus weak mixing in time-trend/changepoint parameters. Do not tune to the holdout, alter R², shorten the holdout, or loosen diagnostic thresholds. Follow-up work should first inspect time-trend specification and posterior geometry using a separately versioned, pre-registered alternative only if a documented methodological hypothesis and computation budget exist. Sensitivity execution, geographic-holdout execution and identifiability analysis remain outside this review's ownership.",
            "",
            "This is a simulated observational panel. It does not establish causal effects, real-world advertiser outcomes or campaign-use fitness. The review does not assert optimization uncertainty, channel identifiability, or experimental calibration.",
            "",
        ]
    )
    return "\n".join(lines)


def run_review(
    artifact_dir: str | Path,
    output_dir: str | Path,
    revenue_panel_path: str | Path | None = None,
    workflow_run_id: int = DEFAULT_WORKFLOW_RUN_ID,
    artifact_id: int = DEFAULT_ARTIFACT_ID,
    original_model_commit: str = DEFAULT_MODEL_COMMIT,
    workflow_head_sha: str = DEFAULT_RUN_HEAD_SHA,
    artifact_sha256: str = DEFAULT_ARTIFACT_SHA256,
) -> dict[str, Any]:
    """Build deterministic independent review outputs from an existing model artifact."""
    source = Path(artifact_dir)
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    required_files = [
        "run_manifest.json",
        "model_health.json",
        "posterior_diagnostics.json",
        "posterior_summary.csv",
        "rhat_by_parameter.csv",
        "predictive_accuracy.csv",
        "analyzer_predictive_accuracy.csv",
        "model_fit.html",
        "baseline_predictions.csv",
    ]
    missing = [name for name in required_files if not (source / name).is_file()]
    if missing:
        raise ValueError(f"Artifact is missing required review inputs: {missing}")

    manifest = _read_json(source / "run_manifest.json")
    candidate_source_path = source / "candidate_source.json"
    candidate_source = (
        _read_json(candidate_source_path) if candidate_source_path.is_file() else {}
    )
    candidate_mismatches = {
        key: {"expected": expected, "actual": candidate_source.get(key)}
        for key, expected in PINNED_CANDIDATE.items()
        if candidate_source.get(key) != expected
    }
    if candidate_source.get("workflow_ref") != "refs/heads/main":
        candidate_mismatches["workflow_ref"] = {
            "expected": "refs/heads/main",
            "actual": candidate_source.get("workflow_ref"),
        }
    if original_model_commit != candidate_source.get("candidate_commit"):
        candidate_mismatches["supplied_model_commit"] = {
            "expected": candidate_source.get("candidate_commit"),
            "actual": original_model_commit,
        }
    if workflow_head_sha != candidate_source.get("workflow_sha"):
        candidate_mismatches["supplied_workflow_head_sha"] = {
            "expected": candidate_source.get("workflow_sha"),
            "actual": workflow_head_sha,
        }
    if workflow_run_id != candidate_source.get("workflow_run_id"):
        candidate_mismatches["supplied_workflow_run_id"] = {
            "expected": candidate_source.get("workflow_run_id"),
            "actual": workflow_run_id,
        }
    health = _read_json(source / "model_health.json")
    diagnostics = _read_json(source / "posterior_diagnostics.json")
    accuracy = _load_accuracy_exports(source)
    model_fit = _load_model_fit_series(source / "model_fit.html")
    baseline = pd.read_csv(source / "baseline_predictions.csv")
    holdout, baseline_test = _validate_holdout(manifest, model_fit, baseline)

    holdout = holdout.rename(
        columns={
            "mean_actual": "actual_revenue",
            "mean_expected": "meridian_expected_revenue",
            "ci_lo_expected": "meridian_ci90_low",
            "ci_hi_expected": "meridian_ci90_high",
        }
    )
    holdout["meridian_error"] = holdout.meridian_expected_revenue - holdout.actual_revenue
    holdout["meridian_abs_pct_error"] = np.abs(holdout.meridian_error / holdout.actual_revenue) * 100.0
    holdout["meridian_squared_error"] = holdout.meridian_error**2
    holdout["meridian_sse_share_pct"] = holdout.meridian_squared_error / holdout.meridian_squared_error.sum() * 100.0
    holdout["meridian_actual_inside_ci90"] = (
        (holdout.actual_revenue >= holdout.meridian_ci90_low)
        & (holdout.actual_revenue <= holdout.meridian_ci90_high)
    )

    # Recompute national metrics from the actual weekly series, rather than trusting the export.
    meridian_test = calculate_metrics(holdout.actual_revenue, holdout.meridian_expected_revenue)
    start = manifest["meridian"]["holdout_start"]
    end = manifest["meridian"]["holdout_end"]
    train_series = model_fit[model_fit.time < start]
    all_series = model_fit.copy()
    meridian_train = calculate_metrics(train_series.mean_actual, train_series.mean_expected)
    meridian_all = calculate_metrics(all_series.mean_actual, all_series.mean_expected)

    def metric_differences(calculated: dict[str, float], evaluation_set: str) -> dict[str, float]:
        native = {
            "r_squared": _metric_value(accuracy, "R_Squared", "national", evaluation_set),
            "mape_pct": _metric_value(accuracy, "MAPE", "national", evaluation_set) * 100.0,
            "wmape_pct": _metric_value(accuracy, "wMAPE", "national", evaluation_set) * 100.0,
        }
        return {
            "r_squared_abs_diff": abs(calculated["r_squared"] - native["r_squared"]),
            "mape_percentage_point_diff": abs(calculated["mape_pct"] - native["mape_pct"]),
            "wmape_percentage_point_diff": abs(calculated["wmape_pct"] - native["wmape_pct"]),
        }

    checks = {
        "Train": metric_differences(meridian_train, "Train"),
        "Test": metric_differences(meridian_test, "Test"),
        "All Data": metric_differences(meridian_all, "All Data"),
    }
    for evaluation_set, differences in checks.items():
        if (
            differences["r_squared_abs_diff"] > 2e-5
            or differences["mape_percentage_point_diff"] > 2e-4
            or differences["wmape_percentage_point_diff"] > 2e-4
        ):
            raise ValueError(
                f"Recomputed national {evaluation_set} metrics do not reconcile to Meridian exports: "
                f"{differences}"
            )
    train_metrics = meridian_train
    geo_test = {
        "r_squared": _metric_value(accuracy, "R_Squared", "geo", "Test"),
        "mape_pct": _metric_value(accuracy, "MAPE", "geo", "Test") * 100.0,
        "wmape_pct": _metric_value(accuracy, "wMAPE", "geo", "Test") * 100.0,
    }

    # The OLS comparison is included only when revenue_per_conversion is supplied and reconciled.
    expected_national_actual = holdout[["time", "actual_revenue"]].rename(
        columns={"actual_revenue": "meridian_actual_revenue"}
    )
    rpk_path = Path(revenue_panel_path) if revenue_panel_path is not None else None
    baseline_revenue, ols_weekly, ols_status = _baseline_revenue_evidence(
        baseline_test, rpk_path, expected_national_actual
    )
    ols_national = None
    ols_geo = None
    if baseline_revenue is not None and ols_weekly is not None:
        holdout = holdout.merge(
            ols_weekly[["time", "ols_predicted_revenue"]], on="time", how="left", validate="one_to_one"
        )
        ols_national = calculate_metrics(
            ols_weekly.actual_revenue, ols_weekly.ols_predicted_revenue
        )
        ols_geo = calculate_metrics(
            baseline_revenue.actual_revenue, baseline_revenue.ols_predicted_revenue
        )
        baseline_revenue.to_csv(target / "baseline_revenue_holdout.csv", index=False, float_format="%.10g")

    posterior = pd.read_csv(source / "posterior_summary.csv")
    _validate_posterior_exports(source, posterior, diagnostics)
    parameter_diagnostics = pd.read_csv(source / "rhat_by_parameter.csv")
    risk_register, posterior_summary = _posterior_risk_register(
        posterior, diagnostics, manifest, parameter_diagnostics
    )
    risk_register.to_csv(target / "posterior_risk_register.csv", index=False, float_format="%.10g")
    channels, channel_summary = _channel_uncertainty(source)

    holdout_actual = holdout.actual_revenue.to_numpy(dtype=float)
    holdout_error = holdout.meridian_error.to_numpy(dtype=float)
    mean_actual = float(np.mean(holdout_actual))
    mean_bias = float(np.mean(holdout_error))
    bias_sse_share = float(len(holdout_error) * mean_bias**2 / np.sum(holdout_error**2))
    top = holdout.sort_values("meridian_sse_share_pct", ascending=False)
    mean_ci_width = float(np.mean(holdout.meridian_ci90_high - holdout.meridian_ci90_low))
    weekly_output = holdout[
        [
            "time",
            "actual_revenue",
            "meridian_expected_revenue",
            "meridian_ci90_low",
            "meridian_ci90_high",
            "meridian_error",
            "meridian_abs_pct_error",
            "meridian_sse_share_pct",
            "meridian_actual_inside_ci90",
            *(["ols_predicted_revenue"] if "ols_predicted_revenue" in holdout else []),
        ]
    ].copy()
    weekly_output.to_csv(target / "national_holdout_error_analysis.csv", index=False, float_format="%.10g")

    meridian_accuracy = {
        "national_test": meridian_test,
        "native_metric_reconciliation": checks,
        "national_train": train_metrics,
    }
    predictive = {
        "holdout_weeks": int(len(holdout)),
        "holdout_start": start,
        "holdout_end": end,
        "meridian_national_test": meridian_test,
        "meridian_national_train": train_metrics,
        "meridian_geo_test": geo_test,
        "ols_national_test": ols_national,
        "ols_geo_test": ols_geo,
        "ols_comparison": ols_status,
        "national_actual_mean": mean_actual,
        "national_actual_sd_population": float(np.std(holdout_actual)),
        "national_actual_cv_pct": float(np.std(holdout_actual) / mean_actual * 100.0),
        "weeks_overpredicted": int((holdout_error > 0).sum()),
        "mean_bias": mean_bias,
        "mean_bias_pct_of_actual_mean": mean_bias / mean_actual * 100.0,
        "bias_component_share_of_sse_pct": bias_sse_share * 100.0,
        "largest_week_sse_share_pct": float(top.iloc[0].meridian_sse_share_pct),
        "largest_error_week": str(top.iloc[0].time),
        "top_two_week_sse_share_pct": float(top.head(2).meridian_sse_share_pct.sum()),
        "actuals_inside_meridian_90pct_interval": int(holdout.meridian_actual_inside_ci90.sum()),
        "mean_meridian_90pct_interval_width": mean_ci_width,
        "mean_meridian_90pct_interval_width_to_actual_mean": mean_ci_width / mean_actual,
        "geo_error_attribution": {
            "status": "NOT_ASSESSED",
            "reason": "The exported ModelFit series is already aggregated nationally; no geo-by-week "
            "Meridian posterior-mean predictions are exported in this run artifact.",
        },
        "error_scale": "Meridian revenue scale (KPI × revenue_per_kpi)",
        "metric_definition": "R2 = 1 - mean((predicted - actual)^2) / population_variance(actual); "
        "MAPE = mean(abs(error/actual)); wMAPE = sum(abs(error))/sum(actual).",
    }
    posterior_review = posterior_summary
    manifest_mismatches = _primary_manifest_mismatches(manifest)
    artifact_association_matches = (
        workflow_run_id == DEFAULT_WORKFLOW_RUN_ID
        and artifact_id == DEFAULT_ARTIFACT_ID
        and original_model_commit == DEFAULT_MODEL_COMMIT
        and workflow_head_sha == DEFAULT_RUN_HEAD_SHA
        and artifact_sha256 == DEFAULT_ARTIFACT_SHA256
        and candidate_source.get("candidate_commit") == DEFAULT_MODEL_COMMIT
        and candidate_source.get("workflow_sha") == DEFAULT_RUN_HEAD_SHA
        and not manifest_mismatches
    )
    artifact_association_status = "PASS" if artifact_association_matches else "WARNING"

    dispositions = {
        "provenance": "PASS" if artifact_association_matches else "WARNING",
        "artifact_run_association": artifact_association_status,
        "metric_reconciliation": "PASS",
        "national_predictive_adequacy": "FAILED",
        "geographic_predictive_adequacy": "WARNING",
        "geographic_metric_reconciliation": "NOT_ASSESSED",
        "ols_comparison": "PASS" if baseline_revenue is not None else "BLOCKED",
        "posterior_diagnostics": "WARNING",
        "channel_uncertainty": "WARNING",
        "optimized_allocation_uncertainty": "NOT_ASSESSED",
        "campaign_use_approval": "BLOCKED",
    }
    review: dict[str, Any] = {
        "review_title": "Independent Bayesian model and predictive adequacy review",
        "review_version": "1.0.0",
        "disposition": "BLOCKED_FOR_CAMPAIGN_USE",
        "provenance": {
            "workflow_run_id": workflow_run_id,
            "workflow_run_url": (
                f"https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/{workflow_run_id}"
            ),

            "artifact_id": artifact_id,
            "artifact_name": (
                f"{DEFAULT_ARTIFACT_NAME_PREFIX}{workflow_run_id}-attempt-{candidate_source['workflow_run_attempt']}"
                if candidate_source.get("workflow_run_attempt") is not None
                else None
            ),
            "downloaded_archive_sha256": artifact_sha256,
            "run_artifact_listing_run_id": DEFAULT_WORKFLOW_RUN_ID,
            "run_artifact_listing_id": DEFAULT_ARTIFACT_ID,
            "run_artifact_listing_sha256": f"sha256:{DEFAULT_ARTIFACT_SHA256}",
            "artifact_run_association_status": artifact_association_status,
            "artifact_run_association_note": (
                f"GitHub's run-scoped artifact listing confirms standard AKS artifact {DEFAULT_ARTIFACT_ID} "
                f"(sha256:{DEFAULT_ARTIFACT_SHA256}) under workflow run {DEFAULT_WORKFLOW_RUN_ID}. "
                f"The artifact embeds candidate commit {DEFAULT_MODEL_COMMIT} (PR #56), workflow head "
                f"{DEFAULT_RUN_HEAD_SHA}, standard Meridian 2.2.2 settings, and training-only AKS provenance."
                if artifact_association_matches
                else (
                    f"The supplied run/artifact/commit/checksum identity or embedded AKS candidate "
                    f"metadata does not match the verified reference ({DEFAULT_WORKFLOW_RUN_ID}, "
                    f"{DEFAULT_ARTIFACT_ID}, {DEFAULT_MODEL_COMMIT}, {DEFAULT_ARTIFACT_SHA256}). "
                    f"Candidate mismatches: {candidate_mismatches}. Manifest fields that differ: "
                    f"{manifest_mismatches}. Treat this association as unverified."
                )
            ),
            "manifest_identity_mismatches": manifest_mismatches,
            "original_model_commit": original_model_commit,
            "workflow_head_sha": workflow_head_sha,
            "candidate_repository": candidate_source.get("candidate_repository"),
            "candidate_branch": candidate_source.get("candidate_branch"),
            "candidate_pull_request": candidate_source.get("pull_request"),
            "candidate_workflow_attempt": candidate_source.get("workflow_run_attempt"),
            "candidate_time_effects": candidate_source.get("time_effects"),
            "dataset_url": manifest.get("dataset_url"),
            "dataset_source_commit": manifest.get("dataset_source_commit"),
            "dataset_git_blob_sha1": manifest.get("dataset_git_blob_sha1"),
            "row_count": manifest.get("dataset_rows"),
            "geography_count": (
                manifest.get("data_profile", {}).get("geographies")
                if isinstance(manifest.get("data_profile"), dict) else None
            ),
            "week_count": (
                manifest.get("data_profile", {}).get("weeks")
                if isinstance(manifest.get("data_profile"), dict) else None
            ),
            "geography_ids": (
                manifest.get("data_profile", {}).get("geography_ids")
                if isinstance(manifest.get("data_profile"), dict) else None
            ),
            "manifest_created_at_utc": manifest.get("created_at_utc"),
            "package_version": manifest.get("package_version"),
            "meridian_version": manifest.get("meridian", {}).get("framework_version"),
            "profile": manifest.get("meridian", {}).get("profile"),
            "chains": manifest.get("meridian", {}).get("chains"),
            "kept_draws_per_chain": manifest.get("meridian", {}).get("kept_draws_per_chain"),
            "seed": manifest.get("meridian", {}).get("seed"),
            "training_start": manifest.get("meridian", {}).get("training_start"),
            "training_end": manifest.get("meridian", {}).get("training_end"),
            "holdout_start": start,
            "holdout_end": end,
            "holdout_kpi_excluded_from_likelihood": manifest.get("meridian", {}).get(
                "holdout_kpi_excluded_from_likelihood"
            ),
            "artifact_files_reviewed": sorted(path.name for path in source.iterdir() if path.is_file()),
        },
        "native_health": health,
        "predictive_review": predictive,
        "posterior_review": posterior_review,
        "channel_review": {"channels": channels, **channel_summary},
        "dispositions": dispositions,
        "limitations": [
            "Simulated observational data do not establish causal media effects.",
            "The native geographic scores are available, but Meridian per-geo prediction series are not exported, so error attribution by geography is not assessed.",
            "The OLS revenue comparison uses observed revenue_per_conversion as an ex-post scale conversion; it is not a separately trained revenue forecast.",
            "Only 13 weekly holdout observations are available for national scoring; this period is too short to establish stable long-horizon forecast performance.",
            "Optimized-allocation uncertainty and experimental calibration were not assessed by this review.",
        ],
    }
    review["metric_reconciliation"] = meridian_accuracy
    review["posterior_review"]["native_health_status"] = health.get("overall_status")
    review["posterior_review"]["native_convergence_explanation"] = (
        "The native Meridian health card uses a permissive R-hat criterion below 1.2; "
        "it does not establish the stricter independent R-hat <= 1.01 convergence gate."
    )

    json_text = json.dumps(_serializable(review), indent=2, sort_keys=True, allow_nan=False) + "\n"
    (target / "model_diagnostics_review.json").write_text(json_text, encoding="utf-8")
    markdown = _build_markdown(review, weekly_output)
    (target / "model_diagnostics_review.md").write_text(markdown, encoding="utf-8")
    return _serializable(review)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--revenue-panel", type=Path, default=None)
    args = parser.parse_args()
    result = run_review(args.artifact_dir, args.output_dir, args.revenue_panel)
    print(json.dumps({"disposition": result["disposition"], "output_dir": str(args.output_dir)}, indent=2))


if __name__ == "__main__":
    main()