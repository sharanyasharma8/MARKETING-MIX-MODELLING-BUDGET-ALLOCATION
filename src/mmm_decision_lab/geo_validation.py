"""Separate Meridian geographic holdout experiment; does not alter the primary model."""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from mmm_decision_lab.baseline import fit_geographic_baseline
from mmm_decision_lab.config import (
    CHANNELS,
    CONTROL_COLUMNS,
    DATASET_URL,
    DEFAULT_MAX_LAG_WEEKS,
    EXPECTED_GEOS,
    EXPECTED_WEEKS,
    GEO_COLUMN,
    MEDIA_COLUMNS,
    NON_MEDIA_TREATMENTS,
    ORGANIC_MEDIA_COLUMNS,
    PROFILES,
    REQUIRED_COLUMNS,
    REVENUE_PER_KPI_COLUMN,
    SOURCE_COMMIT,
    SOURCE_GIT_BLOB_SHA1,
    SOURCE_PATH,
    SOURCE_REPOSITORY,
    SPEND_COLUMNS,
    TIME_COLUMN,
)
from mmm_decision_lab.data import download_dataset, git_blob_sha1, load_dataset
from mmm_decision_lab.meridian_model import _meridian_imports, build_meridian_input

MERIDIAN_VERSION = "2.2.2"
DEFAULT_SEED = 2026
HOLDOUT_COUNT = 8
PREDICTIVE_METRICS = ("R_Squared", "MAPE", "wMAPE")


def _unique_geo_ids(values: Sequence[Any]) -> list[str]:
    clean = []
    for value in values:
        if pd.isna(value):
            raise ValueError("Geography identifiers must not contain null values.")
        item = str(value).strip()
        if not item:
            raise ValueError("Geography identifiers must not be blank.")
        clean.append(item)
    if len(clean) != len(set(clean)):
        raise ValueError("Geography identifiers must be unique.")
    return clean


def select_geo_split(
    geo_ids: Sequence[Any], seed: int = DEFAULT_SEED, holdout_count: int = HOLDOUT_COUNT
) -> tuple[list[str], list[str]]:
    """Select a stable holdout from sorted IDs using a recorded NumPy seed."""
    geos = sorted(_unique_geo_ids(geo_ids))
    if not isinstance(seed, (int, np.integer)) or int(seed) < 0:
        raise ValueError("seed must be a non-negative integer.")
    if not isinstance(holdout_count, (int, np.integer)) or not 1 <= holdout_count < len(geos):
        raise ValueError("holdout_count must be between 1 and the number of geographies - 1.")
    rng = np.random.default_rng(int(seed))
    heldout = sorted(str(x) for x in rng.choice(np.asarray(geos, dtype=object),
                                                size=int(holdout_count), replace=False))
    test_set = set(heldout)
    training = [geo for geo in geos if geo not in test_set]
    if set(training) & test_set or len(training) + len(heldout) != len(geos):
        raise RuntimeError("Geographic split invariant failed.")
    return training, heldout


def validate_geographic_panel(frame: pd.DataFrame) -> pd.DataFrame:
    """Validate the balanced 40-geography by 156-week source panel."""
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        raise ValueError("The geographic input panel must be a non-empty DataFrame.")
    missing = sorted(set(REQUIRED_COLUMNS) - set(frame.columns))
    if missing:
        raise ValueError(f"Geographic panel is missing required columns: {missing}")
    result = frame.copy()
    raw_geo = result[GEO_COLUMN]
    if raw_geo.isna().any():
        raise ValueError("The geography column contains null identifiers.")
    result[GEO_COLUMN] = raw_geo.map(lambda value: str(value).strip())
    if result[GEO_COLUMN].eq("").any():
        raise ValueError("The geography column contains blank identifiers.")
    result[TIME_COLUMN] = pd.to_datetime(result[TIME_COLUMN], format="mixed", errors="coerce")
    if result[TIME_COLUMN].isna().any():
        raise ValueError("The time column contains missing or invalid dates.")
    geos = sorted(result[GEO_COLUMN].unique().tolist())
    dates = sorted(pd.Timestamp(x) for x in result[TIME_COLUMN].unique())
    if len(geos) != EXPECTED_GEOS:
        raise ValueError(f"Expected {EXPECTED_GEOS} geographies; found {len(geos)}.")
    if len(dates) != EXPECTED_WEEKS:
        raise ValueError(f"Expected {EXPECTED_WEEKS} weeks; found {len(dates)}.")
    if any((dates[i + 1] - dates[i]).days != 7 for i in range(len(dates) - 1)):
        raise ValueError("The input period must contain consecutive weekly dates.")
    if result.duplicated([GEO_COLUMN, TIME_COLUMN]).any():
        raise ValueError("The geo-week panel contains duplicate geography/time rows.")
    counts = result.groupby(GEO_COLUMN)[TIME_COLUMN].nunique()
    if not counts.eq(EXPECTED_WEEKS).all():
        raise ValueError("Every geography must cover all 156 weeks.")
    date_sets = result.groupby(GEO_COLUMN)[TIME_COLUMN].apply(
        lambda x: tuple(sorted(pd.Timestamp(v) for v in x))
    )
    if date_sets.nunique() != 1 or len(result) != EXPECTED_GEOS * EXPECTED_WEEKS:
        raise ValueError("The panel must be a complete balanced 40 x 156 geo-week panel.")
    return result.sort_values([GEO_COLUMN, TIME_COLUMN]).reset_index(drop=True)


def build_geo_holdout_spec(spec_module: Any, heldout_geos: Sequence[str],
                           start_date: str, end_date: str) -> Any:
    """Create HoldoutSpec containing only a GeoHoldoutSpec sequence."""
    geos = _unique_geo_ids(heldout_geos)
    if not geos:
        raise ValueError("At least one held-out geography is required.")
    dates = spec_module.DateRange(start_date=start_date, end_date=end_date)
    geo_spec = spec_module.GeoHoldoutSpec(geos=geos, date_ranges=[dates])
    return spec_module.HoldoutSpec(spec=[geo_spec])


def _json_default(value: Any) -> Any:
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value) if np.isfinite(value) else None
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, (pd.Timestamp,)):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    return str(value)


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, default=_json_default, allow_nan=False),
                    encoding="utf-8")


def _write_manifest(output: Path, value: dict[str, Any]) -> None:
    """Write the canonical manifest and the pre-existing compatibility filename."""
    _write_json(output / "geo_validation_manifest.json", value)
    _write_json(output / "run_manifest.json", value)


def _panel_fingerprint(frame: pd.DataFrame) -> dict[str, Any]:
    """Hash the exact normalized panel in a stable column and row order."""
    canonical = frame.loc[:, list(REQUIRED_COLUMNS)].copy()
    canonical = canonical.sort_values([GEO_COLUMN, TIME_COLUMN]).reset_index(drop=True)
    canonical[TIME_COLUMN] = pd.to_datetime(canonical[TIME_COLUMN]).dt.strftime("%Y-%m-%d")
    payload = canonical.to_csv(
        index=False,
        lineterminator="\n",
        float_format="%.17g",
        na_rep="<NA>",
    ).encode("utf-8")
    return {
        "algorithm": "sha256(canonical UTF-8 CSV; REQUIRED_COLUMNS order; geo/time sort)",
        "sha256": hashlib.sha256(payload).hexdigest(),
        "row_count": int(len(canonical)),
        "columns": list(REQUIRED_COLUMNS),
    }


def _dataset_provenance(dataset_path: str | Path | None) -> dict[str, Any]:
    """Record the pinned upstream source and verify a supplied raw CSV when possible."""
    result: dict[str, Any] = {
        "source_repository": SOURCE_REPOSITORY,
        "source_commit": SOURCE_COMMIT,
        "source_path": SOURCE_PATH,
        "source_url": DATASET_URL,
        "source_blob_sha1": SOURCE_GIT_BLOB_SHA1,
        "local_dataset_path": str(dataset_path) if dataset_path is not None else None,
        "actual_git_blob_sha1": None,
        "blob_verification": "not_verified_dataframe_input",
    }
    if dataset_path is None:
        return result

    path = Path(dataset_path)
    if not path.is_file():
        raise FileNotFoundError(f"Dataset source file not found for provenance: {path}")
    actual_sha = git_blob_sha1(path.read_bytes())
    result["actual_git_blob_sha1"] = actual_sha
    if actual_sha != SOURCE_GIT_BLOB_SHA1:
        raise ValueError(
            "Dataset source blob does not match the pinned Meridian revision: "
            f"expected {SOURCE_GIT_BLOB_SHA1}, received {actual_sha}."
        )
    result["blob_verification"] = "verified"
    return result


def _to_frame(value: Any) -> pd.DataFrame:
    if isinstance(value, pd.DataFrame):
        return value.reset_index(drop=True).copy()
    if not hasattr(value, "to_dataframe"):
        raise TypeError("Meridian analysis output has no to_dataframe() method.")
    result = value.to_dataframe().reset_index()
    return result.loc[:, ~result.columns.duplicated()].copy()


def _predictive_summary(frame: pd.DataFrame) -> dict[str, Any]:
    required = {"metric", "geo_granularity", "evaluation_set", "value"}
    missing = sorted(required - set(frame.columns))
    if missing:
        return {"status": "unavailable",
                "reason": f"predictive_accuracy output missing columns: {missing}", "metrics": {}}
    metrics: dict[str, Any] = {}
    for metric in PREDICTIVE_METRICS:
        rows = frame[frame.metric.astype(str).str.casefold().eq(metric.casefold())]
        levels = {}
        for granularity in sorted(rows.geo_granularity.dropna().astype(str).unique()):
            subset = rows[rows.geo_granularity.astype(str).eq(granularity)]
            values = {}
            for cohort in ("Train", "Test"):
                selected = subset[subset.evaluation_set.astype(str).eq(cohort)]
                numbers = pd.to_numeric(selected.value, errors="coerce").dropna()
                values[cohort] = float(numbers.iloc[0]) if not numbers.empty else None
            train, test = values["Train"], values["Test"]
            levels[granularity] = {
                "training": train, "heldout": test,
                "heldout_minus_training": test - train if train is not None and test is not None else None,
            }
        available = any(v["training"] is not None or v["heldout"] is not None
                        for v in levels.values())
        metrics[metric] = {
            "status": "available" if available else "unavailable",
            "by_geo_granularity": levels,
        }
    statuses = [m["status"] for m in metrics.values()]
    overall = ("available" if all(s == "available" for s in statuses)
               else "partially_available" if any(s == "available" for s in statuses)
               else "unavailable")
    return {
        "status": overall, "metrics": metrics, "metric_scale": "KPI",
        "source": "Meridian Analyzer.predictive_accuracy(use_kpi=True)",
        "reason": None if overall == "available" else
        "One or more predictive metrics/evaluation subsets were absent from the public API output.",
    }


def _per_geo_metrics(dataset: Any, training: Sequence[str],
                     heldout: Sequence[str]) -> tuple[pd.DataFrame, dict[str, Any]]:
    try:
        frame = _to_frame(dataset)
    except Exception as exc:
        return pd.DataFrame(), {"status": "unavailable",
                                "reason": f"Cannot convert expected_vs_actual_data: {type(exc).__name__}: {exc}"}
    required = {"geo", "time", "metric", "evaluation_set", "expected", "actual"}
    missing = sorted(required - set(frame.columns))
    if missing:
        return pd.DataFrame(), {"status": "unavailable",
                                "reason": f"expected_vs_actual_data missing columns: {missing}"}
    frame["geo"] = frame.geo.astype(str)
    frame["time"] = pd.to_datetime(frame.time, errors="coerce")
    frame["expected"] = pd.to_numeric(frame.expected, errors="coerce")
    frame["actual"] = pd.to_numeric(frame.actual, errors="coerce")
    frame["metric"] = frame.metric.astype(str).str.casefold()
    frame["evaluation_set"] = frame.evaluation_set.astype(str)
    mean_rows = frame[frame.metric.eq("mean")].copy()
    low_rows = frame[frame.metric.eq("ci_lo")][["geo", "time", "evaluation_set", "expected"]].rename(
        columns={"expected": "posterior_interval_lower"}
    )
    high_rows = frame[frame.metric.eq("ci_hi")][["geo", "time", "evaluation_set", "expected"]].rename(
        columns={"expected": "posterior_interval_upper"}
    )
    if not mean_rows.empty:
        mean_rows = mean_rows.merge(
            low_rows, on=["geo", "time", "evaluation_set"], how="left", validate="one_to_one"
        )
        mean_rows = mean_rows.merge(
            high_rows, on=["geo", "time", "evaluation_set"], how="left", validate="one_to_one"
        )
    else:
        mean_rows["posterior_interval_lower"] = np.nan
        mean_rows["posterior_interval_upper"] = np.nan

    records = []
    for cohort, geos, eval_set in (("training", training, "Train"), ("heldout", heldout, "Test")):
        for geo in geos:
            rows = mean_rows[
                mean_rows.geo.eq(geo) & mean_rows.evaluation_set.eq(eval_set)
            ].sort_values("time")
            actual = rows.actual.to_numpy(dtype=float)
            predicted = rows.expected.to_numpy(dtype=float)
            finite = np.isfinite(actual) & np.isfinite(predicted)
            actual, predicted = actual[finite], predicted[finite]
            error = predicted - actual
            lower = rows.posterior_interval_lower.to_numpy(dtype=float)[finite]
            upper = rows.posterior_interval_upper.to_numpy(dtype=float)[finite]
            interval_valid = np.isfinite(lower) & np.isfinite(upper) & (lower <= upper)
            result: dict[str, Any] = {
                "geo": geo, "cohort": cohort, "n_observations": int(len(actual)),
                "metric_scale": "KPI",
                "prediction_source": "Meridian expected_vs_actual_data expected posterior mean by geo/time",
                "r_squared": None, "mape": None, "wmape": None,
                "mae": None, "rmse": None, "mean_error": None,
                "unavailable_metrics": [],
                "posterior_interval_confidence": 0.90,
                "posterior_interval_observations": int(interval_valid.sum()),
                "posterior_interval_coverage": (
                    float(np.mean(
                        (actual[interval_valid] >= lower[interval_valid])
                        & (actual[interval_valid] <= upper[interval_valid])
                    )) if interval_valid.any() else None
                ),
                "posterior_interval_mean_width": (
                    float(np.mean(upper[interval_valid] - lower[interval_valid]))
                    if interval_valid.any() else None
                ),
                "posterior_interval_mean_width_pct_of_actual": (
                    float(np.mean(
                        (upper[interval_valid] - lower[interval_valid])
                        / np.maximum(np.abs(actual[interval_valid]), 1e-12) * 100.0
                    )) if interval_valid.any() else None
                ),
                "posterior_interval_status": "available" if interval_valid.any() else "unavailable",
            }
            if not len(actual):
                result.update(status="unavailable", unavailable_metrics=list(PREDICTIVE_METRICS),
                              reason="No finite posterior-mean predictions for this evaluation set.")
                records.append(result)
                continue
            result["mae"] = float(np.mean(np.abs(error)))
            result["rmse"] = float(np.sqrt(np.mean(error ** 2)))
            result["mean_error"] = float(np.mean(error))
            if len(actual) > 1 and np.var(actual) > 0:
                result["r_squared"] = float(1 - np.mean(error ** 2) / np.var(actual))
            else:
                result["unavailable_metrics"].append("R_Squared")
            if np.all(actual != 0):
                result["mape"] = float(np.mean(np.abs(error / actual)))
            else:
                result["unavailable_metrics"].append("MAPE")
            total = float(np.sum(actual))
            if total != 0:
                result["wmape"] = float(np.sum(np.abs(error)) / total)
            else:
                result["unavailable_metrics"].append("wMAPE")
            result["status"] = "available" if not result["unavailable_metrics"] else "partially_available"
            if result["unavailable_metrics"]:
                result["reason"] = "A denominator is zero or there are insufficient observations."
            records.append(result)
    result_frame = pd.DataFrame(records)
    complete = len(result_frame) == len(training) + len(heldout)
    overall = ("unavailable" if not complete else "available"
               if result_frame.status.eq("available").all() else "partially_available")
    interval_geographies = (
        int(result_frame.posterior_interval_status.eq("available").sum())
        if not result_frame.empty else 0
    )
    interval_status = (
        "unavailable" if interval_geographies == 0
        else "available" if interval_geographies == len(training) + len(heldout)
        else "partially_available"
    )
    return result_frame, {
        "status": overall, "metric_scale": "KPI",
        "geographies_with_rows": len(result_frame),
        "geographies_expected": len(training) + len(heldout),
        "per_geo_estimates_are_posterior_draws": False,
        "interval_status": interval_status,
        "interval_confidence_level": 0.90,
        "interval_geographies_with_coverage": interval_geographies,
        "interval_interpretation": (
            "Coverage of observed KPI by Meridian's posterior interval for expected KPI; "
            "not an observation-level predictive interval or external calibration estimate."
        ),
        "reason": "Per-geo point metrics use only Meridian's expected posterior means; interval bounds are separately evaluated where present.",
    }


def _convergence(inference_data: Any) -> tuple[dict[str, Any], pd.DataFrame]:
    """Compute numeric diagnostics variable-by-variable to bound peak memory."""
    try:
        import arviz as az
    except ImportError:
        return {"status": "unavailable", "reason": "ArviZ is not installed."}, pd.DataFrame()
    try:
        groups = set(inference_data.groups())
        if "posterior" not in groups or not hasattr(inference_data, "posterior"):
            return {"status": "unavailable", "reason": "InferenceData has no posterior group."}, pd.DataFrame()

        rows: list[dict[str, Any]] = []
        variable_errors: dict[str, str] = {}
        posterior = inference_data.posterior
        for variable in posterior.data_vars:
            data_array = posterior[variable]
            values = np.asarray(data_array.values, dtype=float)
            if values.ndim < 2 or values.shape[0] < 2 or values.shape[1] < 4:
                variable_errors[str(variable)] = "Expected at least two chains and four draws."
                continue

            trailing_shape = values.shape[2:]
            trailing_dims = tuple(data_array.dims[2:])
            parameter_indices = list(np.ndindex(trailing_shape)) if trailing_shape else [()]
            for index in parameter_indices:
                labels = []
                for dim, coordinate_index in zip(trailing_dims, index, strict=False):
                    try:
                        label = data_array.coords[dim].values[coordinate_index]
                        if isinstance(label, bytes):
                            label = label.decode("utf-8", errors="replace")
                    except Exception:
                        label = coordinate_index
                    labels.append(str(label))
                parameter = str(variable)
                if labels:
                    parameter += "[" + ",".join(labels) + "]"
                parameter_values = values[(slice(None), slice(None)) + index]
                try:
                    rhat_value = float(np.asarray(az.rhat(parameter_values, method="rank")).item())
                    ess_value = float(np.asarray(az.ess(parameter_values, method="bulk")).item())
                    mcse_value = float(np.asarray(az.mcse(parameter_values, method="mean")).item())
                except Exception as exc:
                    variable_errors[parameter] = f"{type(exc).__name__}: {exc}"
                    continue
                rows.append({
                    "parameter": parameter,
                    "r_hat": rhat_value,
                    "ess_bulk": ess_value,
                    "mcse_mean": mcse_value,
                })

        table = pd.DataFrame(rows, columns=["parameter", "r_hat", "ess_bulk", "mcse_mean"])
        if table.empty:
            return {
                "status": "unavailable",
                "reason": "ArviZ did not return numeric diagnostics for any posterior parameter.",
                "variable_errors": variable_errors,
            }, table

        rv = pd.to_numeric(table["r_hat"], errors="coerce")
        ev = pd.to_numeric(table["ess_bulk"], errors="coerce")
        mv = pd.to_numeric(table["mcse_mean"], errors="coerce")
        summary: dict[str, Any] = {
            "status": "available" if rv.notna().any() and ev.notna().any() and mv.notna().any() else "partially_available",
            "diagnostic_method": "ArviZ array-level rank R-hat, bulk ESS, mean MCSE; variable-by-variable",
            "posterior_variable_count": int(len(posterior.data_vars)),
            "parameter_count": int(len(table)),
            "variable_errors": variable_errors,
            "r_hat": {
                "count": int(rv.notna().sum()),
                "median": float(rv.median()) if rv.notna().any() else None,
                "p95": float(rv.quantile(.95)) if rv.notna().any() else None,
                "maximum": float(rv.max()) if rv.notna().any() else None,
                "count_above_1_01": int((rv > 1.01).sum()),
                "count_above_1_05": int((rv > 1.05).sum()),
            },
            "bulk_ess": {
                "count": int(ev.notna().sum()),
                "minimum": float(ev.min()) if ev.notna().any() else None,
                "median": float(ev.median()) if ev.notna().any() else None,
            },
            "mcse_mean": {
                "count": int(mv.notna().sum()),
                "median": float(mv.median()) if mv.notna().any() else None,
                "p95": float(mv.quantile(.95)) if mv.notna().any() else None,
                "maximum": float(mv.max()) if mv.notna().any() else None,
            },
        }
        if "sample_stats" in groups and "diverging" in inference_data.sample_stats:
            divergent = np.asarray(inference_data.sample_stats["diverging"])
            summary["divergences"] = {
                "count": int(np.nansum(divergent)),
                "draws": int(divergent.size),
                "fraction": float(np.nansum(divergent) / divergent.size) if divergent.size else None,
            }
        else:
            summary["divergences"] = {
                "status": "unavailable",
                "reason": "sample_stats.diverging not present.",
            }
        return summary, table
    except Exception as exc:
        return {
            "status": "unavailable",
            "reason": f"Numeric convergence extraction failed: {type(exc).__name__}: {exc}",
        }, pd.DataFrame()


def _health(reviewer_module: Any, model: Any, output: Path) -> dict[str, Any]:
    try:
        health = reviewer_module.ModelReviewer(
            model_context=model.model_context, inference_data=model.inference_data
        ).run()
        if hasattr(health, "output_model_health_card"):
            health.output_model_health_card(filename="model_health.html", filepath=str(output))
        score = getattr(health, "health_score", None)
        try:
            score = float(score)
            if not np.isfinite(score):
                score = None
        except (TypeError, ValueError):
            score = None
        return {
            "status": "available", "overall_status": str(getattr(health, "overall_status", "unavailable")),
            "summary_message": str(getattr(health, "summary_message", "")), "health_score": score,
            "checks_status": {str(k): str(v) for k, v in dict(getattr(health, "checks_status", {})).items()},
            "channel_calibration_status": {str(k): str(v) for k, v in dict(getattr(health, "channel_calibration_status", {})).items()},
            "experimental_calibration_claimed": False,
        }
    except Exception as exc:
        return {"status": "unavailable",
                "reason": f"ModelReviewer failed: {type(exc).__name__}: {exc}"}


def _render_markdown_report(report: dict[str, Any], per_geo: pd.DataFrame) -> str:
    """Render a reviewer-facing report without inventing unavailable metrics."""
    lines = [
        "# Geographic holdout validation report",
        "",
        f"- Assessment: {report.get('assessment_type', 'unavailable')}",
        f"- Sampling profile: {report.get('sampling_profile', {}).get('name', 'unavailable')}",
        f"- Period: {report.get('input_period', {}).get('start_date', 'unavailable')} to "
        f"{report.get('input_period', {}).get('end_date', 'unavailable')}",
        f"- Training geographies: {report.get('training_geographies', {}).get('count', 'unavailable')}",
        f"- Held-out geographies: {report.get('heldout_geographies', {}).get('count', 'unavailable')}",
        "",
        "## Native predictive accuracy",
        "",
        "| Metric | Granularity | Train | Held-out | Held-out minus train |",
        "|---|---|---:|---:|---:|",
    ]
    accuracy = report.get("predictive_accuracy", {})
    metrics = accuracy.get("metrics", {}) if isinstance(accuracy, dict) else {}
    any_metric = False
    for metric, details in metrics.items():
        for granularity, values in details.get("by_geo_granularity", {}).items():
            any_metric = True
            def fmt(value: Any) -> str:
                return "unavailable" if value is None else f"{float(value):.6g}"

            lines.append(
                f"| {metric} | {granularity} | {fmt(values.get('training'))} | "
                f"{fmt(values.get('heldout'))} | {fmt(values.get('heldout_minus_training'))} |"
            )
    if not any_metric:
        lines.append("| unavailable | unavailable | unavailable | unavailable | unavailable |")

    lines.extend([
        "",
        "## Held-out geography error analysis",
        "",
        "| Geography | Observations | R-squared | MAPE | wMAPE | MAE | RMSE | Mean error |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ])
    heldout_rows = (
        per_geo[per_geo.cohort.eq("heldout")].copy()
        if not per_geo.empty and "cohort" in per_geo.columns else pd.DataFrame()
    )
    if heldout_rows.empty:
        lines.append("| unavailable | N/A | unavailable | unavailable | unavailable | unavailable | unavailable | unavailable |")
    else:
        heldout_rows = heldout_rows.sort_values("wmape", ascending=False, na_position="last")
        for row in heldout_rows.to_dict("records"):
            def fmt(value: Any) -> str:
                return "unavailable" if value is None or pd.isna(value) else f"{float(value):.6g}"
            lines.append(
                f"| {row.get('geo', 'unavailable')} | {row.get('n_observations', 0)} | "
                f"{fmt(row.get('r_squared'))} | {fmt(row.get('mape'))} | "
                f"{fmt(row.get('wmape'))} | {fmt(row.get('mae'))} | "
                f"{fmt(row.get('rmse'))} | {fmt(row.get('mean_error'))} |"
            )

    health = report.get("model_health", {})
    convergence = report.get("numeric_convergence", {})
    lines.extend([
        "",
        "## Model and sampler health",
        "",
        f"- Meridian native health: {health.get('overall_status', health.get('status', 'unavailable'))}",
        f"- Rank-normalized R-hat: {json.dumps(convergence.get('r_hat', 'unavailable'), default=_json_default)}",
        f"- Bulk ESS: {json.dumps(convergence.get('bulk_ess', 'unavailable'), default=_json_default)}",
        f"- MCSE of posterior mean: {json.dumps(convergence.get('mcse_mean', 'unavailable'), default=_json_default)}",
        f"- Divergences: {json.dumps(convergence.get('divergences', 'unavailable'), default=_json_default)}",
        "",
        "## Interpretation and limitations",
        "",
        report.get("interpretation_boundary", "Interpretation boundary unavailable."),
        "",
    ])
    for item in report.get("limitations", []):
        lines.append(f"- {item}")
    lines.extend(["", "### Evidence unavailable", ""])
    unavailable = report.get("unavailable_evidence", [])
    if unavailable:
        for item in unavailable:
            lines.append(f"- {item.get('item', 'unknown')}: {item.get('reason', 'reason unavailable')}")
    else:
        lines.append("- None recorded by the runner; reviewer interpretation is still required.")
    lines.append("")
    return "\n".join(lines)


def run_geo_validation(frame: pd.DataFrame, output_dir: str | Path, *,
                       profile_name: str = "standard", seed: int = DEFAULT_SEED,
                       dataset_path: str | Path | None = None,
                       stage: str = "all") -> dict[str, Any]:
    """Fit or resume one 32/8 geography holdout and write auditable evidence.

    The fit stage stops after exporting the actual posterior checkpoint. The
    analyze stage reloads that checkpoint and creates reports without refitting.
    The all stage preserves the original one-process API.
    """
    if profile_name not in PROFILES:
        raise ValueError(f"Unknown sampling profile: {profile_name}")
    if stage not in {"all", "fit", "analyze", "predictive", "diagnostics", "health"}:
        raise ValueError("stage must be one of: all, fit, analyze, predictive, diagnostics, health")
    data = validate_geographic_panel(frame)
    dataset_source = _dataset_provenance(dataset_path)
    panel_fingerprint = _panel_fingerprint(data)
    geos = sorted(data[GEO_COLUMN].unique().tolist())
    training, heldout = select_geo_split(geos, seed=seed, holdout_count=HOLDOUT_COUNT)
    if len(training) != 32 or len(heldout) != HOLDOUT_COUNT or set(training) & set(heldout):
        raise RuntimeError("Expected a disjoint 32/8 geographic split.")
    output = Path(output_dir)
    checkpoint_manifest_path = output / "run_manifest.json"
    if stage in {"analyze", "predictive", "diagnostics", "health"}:
        if not output.is_dir() or not checkpoint_manifest_path.is_file():
            raise FileNotFoundError("Cannot analyze: sampler checkpoint manifest is missing.")
    else:
        if output.exists() and any(output.iterdir()):
            raise FileExistsError(f"Refusing to overwrite a non-empty output directory: {output}")
        output.mkdir(parents=True, exist_ok=True)
    dates = sorted(pd.Timestamp(x) for x in data[TIME_COLUMN].unique())
    start, end = dates[0].date().isoformat(), dates[-1].date().isoformat()
    sampling = PROFILES[profile_name]
    try:
        version = importlib.metadata.version("google-meridian")
    except importlib.metadata.PackageNotFoundError:
        version = None
    if version and version != MERIDIAN_VERSION:
        raise RuntimeError(f"Expected google-meridian=={MERIDIAN_VERSION}, found {version}.")

    manifest: dict[str, Any] = {
        "assessment_type": "geographic_generalisation_holdout", "run_status": "initialized",
        "profile": profile_name, "profile_is_decision_grade": sampling.decision_grade,
        "source_revision": os.environ.get("MMM_SOURCE_REVISION") or os.environ.get("GITHUB_SHA"),
        "source_ref": os.environ.get("GITHUB_REF"),
        "workflow_run_id": os.environ.get("GITHUB_RUN_ID"),
        "workflow_run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
        "analysis_code_revision": os.environ.get("MMM_ANALYSIS_REVISION"),
        "python_version": platform.python_version(),
        "dataset_source": dataset_source,
        "sampling": {"chains": sampling.chains, "adapt_draws_per_chain": sampling.adapt,
                     "burnin_draws_per_chain": sampling.burnin, "kept_draws_per_chain": sampling.draws,
                     "prior_draws": sampling.prior_draws, "sampling_seed": int(seed)},
        "geographic_split": {
            "method": "numpy.random.default_rng(seed).choice(sorted_geo_ids, size=8, replace=False)",
            "seed": int(seed), "holdout_fraction": .20, "training_count": len(training),
            "heldout_count": len(heldout), "training_geo_ids": training, "heldout_geo_ids": heldout,
            "overlap_count": 0,
        },
        "input_panel": {"geo_count": len(geos), "week_count": len(dates), "row_count": len(data),
                        "start_date": start, "end_date": end, "time_coverage": "full input period inclusive",
                        "panel_fingerprint": panel_fingerprint},
        "meridian": {
            "version_pin": MERIDIAN_VERSION, "runtime_version": version or "not installed/detected",
            "settings_reference": "src/mmm_decision_lab/meridian_model.py",
            "max_lag_weeks": DEFAULT_MAX_LAG_WEEKS, "adstock_decay_spec": "geometric",
            "saturation_spec": "hill", "media_prior_type": "roi",
            "paid_channels": list(CHANNELS), "paid_media_columns": list(MEDIA_COLUMNS),
            "paid_spend_columns": list(SPEND_COLUMNS), "organic_media_columns": list(ORGANIC_MEDIA_COLUMNS),
            "control_columns": list(CONTROL_COLUMNS), "non_media_treatments": list(NON_MEDIA_TREATMENTS),
            "revenue_per_kpi_column": REVENUE_PER_KPI_COLUMN,
            "holdout_spec_type": "sequence[GeoHoldoutSpec]",
            "holdout_date_ranges": [{"start_date": start, "end_date": end}],
            "heldout_kpi_excluded_from_likelihood": True,
            "heldout_media_retained_for_adstock": True, "global_temporal_holdout_combined": False,
        },
        "outputs": {},
    }
    if stage in {"analyze", "predictive", "diagnostics", "health"}:
        previous_manifest = json.loads(checkpoint_manifest_path.read_text(encoding="utf-8"))
        if previous_manifest.get("run_status") != "sampling_complete":
            raise RuntimeError(
                "Cannot analyze: run_manifest.json does not contain a completed sampler checkpoint."
            )
        if previous_manifest.get("source_revision") != manifest.get("source_revision"):
            raise RuntimeError("Checkpoint source revision does not match the analysis source revision.")
        if previous_manifest.get("profile") != profile_name:
            raise RuntimeError("Checkpoint sampling profile does not match the requested analysis profile.")
        if int(previous_manifest.get("sampling", {}).get("sampling_seed", -1)) != int(seed):
            raise RuntimeError("Checkpoint seed does not match the requested analysis seed.")
        previous_fingerprint = previous_manifest.get("input_panel", {}).get("panel_fingerprint", {})
        if previous_fingerprint != panel_fingerprint:
            raise RuntimeError("Checkpoint panel fingerprint does not match the current pinned panel.")
        previous_split = previous_manifest.get("geographic_split", {})
        if previous_split.get("training_geo_ids") != training or previous_split.get("heldout_geo_ids") != heldout:
            raise RuntimeError("Checkpoint geographic split does not match the requested split.")
        inference_path = output / "geo_inference_data.nc"
        if not inference_path.is_file():
            raise FileNotFoundError("Cannot analyze: geo_inference_data.nc checkpoint is missing.")
        try:
            import arviz as az
        except ImportError as exc:
            raise RuntimeError("ArviZ is required to reload the geographic sampler checkpoint.") from exc
        inference_data = az.from_netcdf(inference_path)
        manifest = previous_manifest
        sampler_evidence = manifest.get("sampler_evidence", {})
        if sampler_evidence.get("status") == "available":
            # The initial fit manifest seeded a fallback reason before the
            # NetCDF write. Clear it now that the checkpoint has been loaded
            # successfully and its identity has been verified by the workflow.
            sampler_evidence["reason"] = None
            manifest["sampler_evidence"] = sampler_evidence
        manifest["analysis_code_revision"] = os.environ.get("MMM_ANALYSIS_REVISION")
    else:
        _write_manifest(output, manifest)

    (analyzer, _optimizer, _summarizer, visualizer, reviewer, builder, model_module, spec, _serde) = _meridian_imports()
    holdout = build_geo_holdout_spec(spec, heldout, start, end)
    model_spec = spec.ModelSpec(holdout=holdout, max_lag=DEFAULT_MAX_LAG_WEEKS,
                                adstock_decay_spec="geometric", saturation_spec="hill",
                                media_prior_type="roi")
    model_input = build_meridian_input(data, builder)

    if stage in {"analyze", "predictive", "diagnostics", "health"}:
        mmm = model_module.Meridian(
            input_data=model_input, model_spec=model_spec, inference_data=inference_data
        )
        sampler_evidence = manifest.get("sampler_evidence", {})
        manifest["run_status"] = "analysis"
        _write_manifest(output, manifest)
    else:
        mmm = model_module.Meridian(input_data=model_input, model_spec=model_spec)
        manifest["run_status"] = "sampling"
        _write_manifest(output, manifest)
        try:
            mmm.sample_prior(sampling.prior_draws, seed=int(seed))
            mmm.sample_posterior(n_chains=sampling.chains, n_adapt=sampling.adapt,
                                 n_burnin=sampling.burnin, n_keep=sampling.draws, seed=int(seed))
        except Exception as exc:
            manifest["run_status"] = "sampling_failed"
            manifest["sampling_error"] = {"exception_type": type(exc).__name__, "message": str(exc)}
            _write_manifest(output, manifest)
            raise RuntimeError("Geographic-holdout MCMC sampling failed; see run_manifest.json.") from exc

        inference_data = getattr(mmm, "inference_data", None)
        if inference_data is None:
            raise RuntimeError("Meridian sampling returned without exposing inference_data.")
        sampler_evidence = {
            "status": "unavailable",
            "reason": "InferenceData export did not complete.",
            "sampling_profile": profile_name,
            "seed": int(seed),
            "chains": sampling.chains,
            "adapt_draws_per_chain": sampling.adapt,
            "burnin_draws_per_chain": sampling.burnin,
            "kept_draws_per_chain": sampling.draws,
            "prior_draws": sampling.prior_draws,
        }
        try:
            inference_path = output / "geo_inference_data.nc"
            inference_data.to_netcdf(inference_path)
            sampler_evidence.update(
                status="available",
                inference_data_artifact="geo_inference_data.nc",
                inference_data_groups=list(inference_data.groups()),
                reason=None,
                inference_data_size_bytes=inference_path.stat().st_size,
                inference_data_sha256=hashlib.sha256(inference_path.read_bytes()).hexdigest(),
            )
        except Exception as exc:
            sampler_evidence.update(
                status="unavailable",
                reason=f"InferenceData export failed: {type(exc).__name__}: {exc}",
            )
        if sampler_evidence.get("status") != "available":
            _write_json(output / "geo_sampler_evidence.json", sampler_evidence)
            manifest["sampler_evidence"] = sampler_evidence
            manifest["run_status"] = "sampler_checkpoint_failed"
            _write_manifest(output, manifest)
            raise RuntimeError("Sampler completed but could not be checkpointed to NetCDF.")
        _write_json(output / "geo_sampler_evidence.json", sampler_evidence)
        manifest["sampler_evidence"] = sampler_evidence
        manifest["run_status"] = "sampling_complete"
        manifest["sampler_checkpoint"] = "geo_inference_data.nc"
        _write_manifest(output, manifest)
        if stage == "fit":
            return {
                "run_status": "sampling_complete",
                "training_geographies": {"count": len(training), "identifiers": training},
                "heldout_geographies": {"count": len(heldout), "identifiers": heldout},
                "sampling_profile": {"name": profile_name, "decision_grade_profile": sampling.decision_grade},
                "sampler_evidence": sampler_evidence,
            }

    if stage == "predictive":
        health = {"status": "unavailable", "reason": "Native ModelReviewer is isolated from predictive analysis."}
        convergence = {"status": "unavailable", "reason": "Numeric sampler diagnostics are isolated from predictive analysis."}
    elif stage == "diagnostics":
        health = {"status": "unavailable", "reason": "Native ModelReviewer is isolated from numeric sampler diagnostics."}
        convergence, convergence_rows = _convergence(inference_data)
        _write_json(output / "convergence_diagnostics.json", convergence)
        _write_json(output / "geo_convergence_diagnostics.json", convergence)
        if not convergence_rows.empty:
            convergence_rows.to_csv(output / "convergence_parameter_diagnostics.csv", index=False)
            convergence_rows.to_csv(output / "geo_convergence_parameter_diagnostics.csv", index=False)
        manifest["run_status"] = "numeric_diagnostics_completed"
        manifest["numeric_convergence"] = convergence
        manifest["outputs"] = {
            p.name: str(p) for p in sorted(output.iterdir())
            if p.is_file() and p.name not in {"run_manifest.json", "geo_validation_manifest.json"}
        }
        _write_manifest(output, manifest)
        return {"run_status": "numeric_diagnostics_completed", "numeric_convergence": convergence}
    elif stage == "health":
        health = _health(reviewer, mmm, output)
        _write_json(output / "model_health.json", health)
        _write_json(output / "geo_model_health.json", health)
        manifest["run_status"] = "native_health_completed"
        manifest["model_health"] = health
        manifest["outputs"] = {
            p.name: str(p) for p in sorted(output.iterdir())
            if p.is_file() and p.name not in {"run_manifest.json", "geo_validation_manifest.json"}
        }
        _write_manifest(output, manifest)
        return {"run_status": "native_health_completed", "model_health": health}
    else:
        health = _health(reviewer, mmm, output)
        _write_json(output / "model_health.json", health)
        _write_json(output / "geo_model_health.json", health)
        convergence, convergence_rows = _convergence(inference_data)
        _write_json(output / "convergence_diagnostics.json", convergence)
        _write_json(output / "geo_convergence_diagnostics.json", convergence)
        if not convergence_rows.empty:
            convergence_rows.to_csv(output / "convergence_parameter_diagnostics.csv", index=False)
            convergence_rows.to_csv(output / "geo_convergence_parameter_diagnostics.csv", index=False)
        try:
            plotter = visualizer.ModelDiagnostics(mmm)
            chart = plotter.plot_rhat_boxplot()
            if chart is not None and hasattr(chart, "save"):
                chart.save(str(output / "rhat_diagnostics.html"))
        except Exception as exc:
            convergence["rhat_plot_status"] = f"unavailable: {type(exc).__name__}: {exc}"
            _write_json(output / "convergence_diagnostics.json", convergence)

    model_analyzer = analyzer.Analyzer(mmm)
    try:
        accuracy_frame = _to_frame(model_analyzer.predictive_accuracy(use_kpi=True))
        accuracy_frame.to_csv(output / "predictive_accuracy.csv", index=False)
        accuracy_frame.to_csv(output / "geo_predictive_accuracy.csv", index=False)
        accuracy = _predictive_summary(accuracy_frame)
    except Exception as exc:
        accuracy = {"status": "unavailable",
                    "reason": f"predictive_accuracy failed: {type(exc).__name__}: {exc}", "metrics": {}}
    per_geo = pd.DataFrame()
    try:
        expected_actual = model_analyzer.expected_vs_actual_data(
            aggregate_geos=False, aggregate_times=False, use_kpi=True,
            split_by_holdout_id=True, confidence_level=.90,
        )
        expected_actual_frame = _to_frame(expected_actual)
        expected_actual_frame.to_csv(output / "geo_expected_vs_actual.csv", index=False)
        per_geo, per_geo_summary = _per_geo_metrics(expected_actual_frame, training, heldout)
        if not per_geo.empty:
            per_geo.to_csv(output / "per_geo_metrics.csv", index=False)
            per_geo.to_csv(output / "geo_level_metrics.csv", index=False)
    except Exception as exc:
        per_geo_summary = {"status": "unavailable",
                           "reason": f"expected_vs_actual_data failed: {type(exc).__name__}: {exc}"}

    geographic_ols: dict[str, Any] = {
        "status": "unavailable",
        "reason": "Geographic OLS benchmark has not completed.",
    }
    try:
        ols_result = fit_geographic_baseline(data, training, heldout, confidence_level=0.90)
        ols_result.predictions.to_csv(output / "geo_ols_predictions.csv", index=False)
        ols_result.per_geo_metrics.to_csv(output / "geo_ols_per_geo_metrics.csv", index=False)
        ols_result.coefficients.to_csv(output / "geo_ols_coefficients.csv", index=False)
        _write_json(output / "geo_ols_metrics.json", ols_result.metrics)
        geographic_ols = {
            "status": "available",
            "method": ols_result.metrics["interpretation"],
            "pooled_metrics": ols_result.metrics,
            "per_geography_metrics": ols_result.per_geo_metrics.to_dict("records"),
            "prediction_interval_type": "frequentist OLS observation interval",
        }
    except Exception as exc:
        geographic_ols = {
            "status": "unavailable",
            "reason": f"Geographic OLS benchmark failed: {type(exc).__name__}: {exc}",
        }
    report: dict[str, Any] = {
        "assessment_type": "geographic_generalisation_validation",
        "interpretation_boundary": "Within-panel predictive generalisation on simulated data; not unseen-market proof or causal validity.",
        "training_geographies": {"count": len(training), "identifiers": training},
        "heldout_geographies": {"count": len(heldout), "identifiers": heldout},
        "input_period": {"start_date": start, "end_date": end, "weeks": len(dates)},
        "predictive_accuracy": accuracy, "per_geography_metrics": per_geo_summary,
        "geographic_ols_baseline": geographic_ols,
        "model_health": health, "numeric_convergence": convergence, "unavailable_evidence": [],
        "sampling_profile": {"name": profile_name, "decision_grade_profile": sampling.decision_grade,
                             "chains": sampling.chains, "draws_per_chain": sampling.draws},
        "limitations": [
            "The source panel is simulated and its geography IDs are not real markets.",
            "Only one deterministic 20% geographic holdout is performed; no repeated cross-validation is claimed.",
            "Held-out KPI values are masked from the likelihood while media observations remain for adstock/carryover.",
            "Native predictive-accuracy metrics are geo-level and national-level cohort aggregates.",
            "Per-geo metrics use Meridian's geo/time expected posterior means and observed KPI, not per-geo posterior parameter estimates.",
            "Meridian interval coverage describes posterior intervals for expected KPI, not external calibration or observation-level prediction coverage.",
            "The OLS comparator excludes geography fixed effects and is trained only on training geography KPI observations.",
            "OLS observation intervals are frequentist intervals on a transformed log-per-capita outcome, not Bayesian credible intervals.",
            "Smoke results are plumbing evidence only and are not decision-grade.",
            "Geographic holdout assesses prediction generalisation, not causal identification or experimental calibration.",
        ],
    }
    for name, evidence in (("predictive_accuracy", accuracy), ("per_geography_metrics", per_geo_summary),
                           ("geographic_ols_baseline", geographic_ols),
                           ("model_health", health), ("numeric_convergence", convergence)):
        if evidence.get("status") not in ("available", "partially_available"):
            report["unavailable_evidence"].append({"item": name, "reason": evidence.get("reason")})
    report_path = output / "geographic_validation_report.json"
    _write_json(report_path, report)
    if not per_geo.empty:
        per_geo.to_csv(output / "geo_level_metrics.csv", index=False)
    (output / "geo_validation_report.md").write_text(
        _render_markdown_report(report, per_geo), encoding="utf-8"
    )
    manifest["run_status"] = "predictive_analysis_completed" if stage == "predictive" else "completed"
    manifest["profile_is_decision_grade"] = bool(sampling.decision_grade)
    manifest["report_path"] = str(report_path)
    manifest["markdown_report_path"] = "geo_validation_report.md"
    manifest["outputs"] = {
        p.name: str(p) for p in sorted(output.iterdir())
        if p.is_file() and p.name not in {"run_manifest.json", "geo_validation_manifest.json"}
    }
    _write_manifest(output, manifest)
    return report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the separate Meridian geographic holdout.")
    parser.add_argument("--data", type=Path, default=Path("data/raw/geo_all_channels.csv"))
    parser.add_argument("--parquet-cache", type=Path, default=Path("data/processed/meridian_panel.parquet"))
    parser.add_argument("--output-root", type=Path, default=Path("artifacts/geo_validation"))
    parser.add_argument("--profile", choices=sorted(PROFILES), default="standard")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--stage", choices=("all", "fit", "analyze", "predictive", "diagnostics", "health"), default="all",
                        help="fit exports a posterior; analyze runs all checks; other stages resume selected checks.")
    parser.add_argument("--force-data", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.data.exists() or args.force_data:
        download_dataset(args.data, force=args.force_data)
    frame = load_dataset(args.data, parquet_cache=args.parquet_cache)
    run_dir = args.output_root / f"geo-holdout-{args.profile}-seed-{args.seed}"
    report = run_geo_validation(
        frame, run_dir, profile_name=args.profile, seed=args.seed, dataset_path=args.data,
        stage=args.stage
    )
    summary = {
        "run_status": report.get("run_status", "completed"),
        "output_dir": str(run_dir),
        "sampling_profile": args.profile,
    }
    if "training_geographies" in report and "heldout_geographies" in report:
        summary["training_count"] = report["training_geographies"]["count"]
        summary["heldout_count"] = report["heldout_geographies"]["count"]
    if "numeric_convergence" in report:
        summary["numeric_convergence_status"] = report["numeric_convergence"].get("status")
    if "model_health" in report:
        summary["model_health_status"] = report["model_health"].get("status")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
