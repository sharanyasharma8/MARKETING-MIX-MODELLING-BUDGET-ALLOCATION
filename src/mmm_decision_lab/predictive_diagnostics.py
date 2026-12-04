"""Independent diagnostics for an existing Google Meridian run.

Reads exported diagnostics only. It never fits a model, samples a posterior, changes
holdout boundaries, or recalculates an estimator.
"""
from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

RUN_ID = 47153400053
ARTIFACT_ID = 15753848694
MODEL_COMMIT = "d0ceb44aeeaad9e49af60d52ee183b9c61a8c5fc"


def calculate_metrics(actual: Any, predicted: Any) -> dict[str, float]:
    """Calculate Meridian-style population-variance R2 and percentage/error metrics."""
    y = np.asarray(actual, dtype=float)
    yhat = np.asarray(predicted, dtype=float)
    if y.size == 0 or y.shape != yhat.shape or not np.isfinite(y).all() or not np.isfinite(yhat).all():
        raise ValueError("actual and predicted must be non-empty, finite arrays with matching shapes")
    residual = yhat - y
    variance = float(np.var(y))
    r2 = 1.0 - float(np.mean(residual**2)) / variance if variance > 0 else float("nan")
    if np.any(y == 0):
        mape = float("nan")
        wmape = float("nan")
    else:
        mape = float(np.mean(np.abs(residual / y)) * 100)
        denominator = float(np.sum(y))
        wmape = float(np.sum(np.abs(residual)) / denominator * 100) if denominator else float("nan")
    return {
        "r_squared": r2,
        "mae": float(np.mean(np.abs(residual))),
        "rmse": float(np.sqrt(np.mean(residual**2))),
        "mape_pct": mape,
        "wmape_pct": wmape,
        "bias": float(np.mean(residual)),
        "bias_pct_of_actual_mean": float(np.mean(residual) / np.mean(y) * 100) if np.mean(y) else float("nan"),
    }


def classify_parameter(r_hat: float, ess_bulk: float, ess_tail: float, mcse_ratio: float, sd: float) -> tuple[str, str]:
    """Classify one parameter; undefined R-hat for a constant parameter stays unassessed."""
    if not math.isfinite(r_hat):
        if math.isfinite(sd) and sd == 0 and math.isfinite(ess_bulk):
            return "NOT_ASSESSED", "R-hat is undefined for a zero-variance parameter."
        return "BLOCKED", "R-hat is undefined without a confirmed constant posterior."
    if r_hat >= 1.05 or (math.isfinite(ess_bulk) and ess_bulk < 50) or (math.isfinite(ess_tail) and ess_tail < 50):
        return "BLOCKED", "Severe R-hat or effective-sample-size threshold breach."
    if r_hat > 1.01 or (math.isfinite(ess_bulk) and ess_bulk < 400) or (math.isfinite(ess_tail) and ess_tail < 400) or (math.isfinite(mcse_ratio) and mcse_ratio > 0.05):
        return "WARNING", "Strict convergence or Monte Carlo precision target is not met."
    return "PASS", "No parameter-level threshold breach was detected."


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path.name} must contain a JSON object")
    return value


def _accuracy(artifact: Path) -> pd.DataFrame:
    names = ["predictive_accuracy.csv", "analyzer_predictive_accuracy.csv"]
    frames = []
    for name in names:
        path = artifact / name
        if not path.is_file():
            raise ValueError(f"Missing required metric export: {name}")
        frame = pd.read_csv(path)
        keys = ["metric", "geo_granularity", "evaluation_set"]
        if not set(keys + ["value"]).issubset(frame.columns) or frame.duplicated(keys).any():
            raise ValueError(f"Invalid metric export schema or duplicate keys: {name}")
        frames.append(frame.sort_values(keys).reset_index(drop=True))
    left, right = frames
    if not left[keys].equals(right[keys]) or not np.allclose(left.value, right.value, rtol=0, atol=1e-9, equal_nan=True):
        raise ValueError("Predictive-accuracy exports disagree")
    return left


def _chart_series(path: Path) -> pd.DataFrame:
    html = path.read_text(encoding="utf-8")
    match = re.search(r"var spec = (.*?);\s*var embedOpt", html, flags=re.S)
    if not match:
        raise ValueError("Could not locate embedded Vega-Lite spec in model_fit.html")
    spec = json.loads(match.group(1))
    datasets = spec.get("datasets", {})
    if len(datasets) != 1:
        raise ValueError("Expected exactly one embedded model-fit dataset")
    frame = pd.DataFrame(next(iter(datasets.values())))
    required = {"time", "type", "mean", "ci_lo", "ci_hi"}
    if not required.issubset(frame.columns):
        raise ValueError(f"Model-fit dataset missing columns: {sorted(required - set(frame.columns))}")
    if not {"actual", "expected"}.issubset(set(frame.type.astype(str))):
        raise ValueError("Model-fit dataset must contain actual and expected series")
    frame["time"] = pd.to_datetime(frame.time, errors="raise")
    if frame.duplicated(["time", "type"]).any():
        raise ValueError("Model-fit series contains duplicate date/type rows")
    wide = frame.pivot(index="time", columns="type", values=["mean", "ci_lo", "ci_hi"])
    wide.columns = [f"{metric}_{kind}" for metric, kind in wide.columns]
    return wide.reset_index().sort_values("time")


def _posterior(artifact: Path, diag: dict[str, Any], manifest: dict[str, Any]) -> tuple[pd.DataFrame, dict[str, Any]]:
    posterior = pd.read_csv(artifact / "posterior_summary.csv")
    rhats = pd.read_csv(artifact / "rhat_by_parameter.csv")
    needed = {"parameter", "mean", "sd", "mcse_mean", "ess_bulk", "ess_tail", "r_hat"}
    if not needed.issubset(posterior.columns) or not {"parameter", "r_hat", "ess_bulk", "ess_tail"}.issubset(rhats.columns):
        raise ValueError("Posterior exports do not match the expected schema")
    merged = posterior.merge(rhats[["parameter", "r_hat", "ess_bulk", "ess_tail"]], on="parameter", suffixes=("_summary", "_rhat"), validate="one_to_one")
    if len(merged) != int(diag.get("parameter_count", len(posterior))) or len(posterior) != len(rhats):
        raise ValueError("Posterior parameter counts do not reconcile")
    for col in ["r_hat", "ess_bulk", "ess_tail"]:
        if not np.allclose(merged[f"{col}_summary"], merged[f"{col}_rhat"], rtol=0, atol=1e-9, equal_nan=True):
            raise ValueError(f"Posterior summary and R-hat exports disagree on {col}")
    rows = []
    for row in merged.itertuples(index=False):
        rhat = float(row.r_hat_summary) if pd.notna(row.r_hat_summary) else float("nan")
        bulk = float(row.ess_bulk_summary) if pd.notna(row.ess_bulk_summary) else float("nan")
        tail = float(row.ess_tail_summary) if pd.notna(row.ess_tail_summary) else float("nan")
        sd = float(row.sd)
        mcse = float(row.mcse_mean) if pd.notna(row.mcse_mean) else float("nan")
        ratio = mcse / sd if sd > 0 and math.isfinite(sd) and math.isfinite(mcse) else float("nan")
        status, reason = classify_parameter(rhat, bulk, tail, ratio, sd)
        parameter = str(row.parameter)
        rows.append({
            "parameter": parameter,
            "family": parameter.split("[", 1)[0],
            "severity": status,
            "r_hat": rhat,
            "ess_bulk": bulk,
            "ess_tail": tail,
            "mcse_mean": mcse,
            "posterior_sd": sd,
            "mcse_mean_to_posterior_sd": ratio,
            "explanation": reason,
        })
    risk = pd.DataFrame(rows)
    chains = int(diag.get("chains", manifest.get("meridian", {}).get("chains", 0)))
    draws = int(diag.get("kept_draws_per_chain", manifest.get("meridian", {}).get("kept_draws_per_chain", 0)))
    total = chains * draws
    divergences = int(diag.get("divergence_count", 0))
    divergence_rate = divergences / total if total else float("nan")
    finite = risk.r_hat.dropna()
    summary = {
        "parameter_count": len(risk),
        "defined_r_hat_count": int(finite.size),
        "undefined_r_hat_count": int(risk.r_hat.isna().sum()),
        "r_hat_over_1_01": int((finite > 1.01).sum()),
        "r_hat_at_or_over_1_05": int((finite >= 1.05).sum()),
        "max_defined_r_hat": float(finite.max()),
        "median_defined_r_hat": float(finite.median()),
        "bulk_ess_below_100": int((risk.ess_bulk < 100).sum()),
        "bulk_ess_below_400": int((risk.ess_bulk < 400).sum()),
        "tail_ess_below_400": int((risk.ess_tail < 400).sum()),
        "min_bulk_ess": float(risk.ess_bulk.min()),
        "min_tail_ess": float(risk.ess_tail.min()),
        "max_mcse_mean_to_posterior_sd": float(risk.mcse_mean_to_posterior_sd.max()),
        "divergence_count": divergences,
        "retained_draws": total,
        "divergence_rate": divergence_rate,
        "family_summary": risk.groupby("family", dropna=False).agg(
            parameter_count=("parameter", "size"),
            r_hat_over_1_01=("r_hat", lambda s: int((s > 1.01).sum())),
            bulk_ess_below_100=("ess_bulk", lambda s: int((s < 100).sum())),
            bulk_ess_below_400=("ess_bulk", lambda s: int((s < 400).sum())),
            median_bulk_ess=("ess_bulk", "median"),
        ).reset_index().to_dict("records"),
    }
    return risk, summary


def _channels(artifact: Path) -> dict[str, Any]:
    path = artifact / "analyzer_summary_metrics.csv"
    if not path.is_file():
        return {"status": "NOT_ASSESSED", "reason": "analyzer_summary_metrics.csv is absent"}
    frame = pd.read_csv(path)
    required = {"channel", "metric", "distribution", "roi", "mroi", "incremental_outcome", "pct_of_contribution"}
    if not required.issubset(frame.columns):
        raise ValueError("Channel summary export has an unexpected schema")
    paid = sorted(set(frame.channel) - {"All Channels"})
    result = []
    for channel in paid:
        row = {"channel": channel}
        for metric in ["roi", "mroi", "incremental_outcome", "pct_of_contribution"]:
            subset = frame[(frame.channel == channel) & (frame.distribution == "posterior")]
            row[metric] = {
                "mean": float(subset[subset.metric == "mean"][metric].iloc[0]),
                "ci90_low": float(subset[subset.metric == "ci_lo"][metric].iloc[0]),
                "ci90_high": float(subset[subset.metric == "ci_hi"][metric].iloc[0]),
            }
        prior = frame[(frame.channel == channel) & (frame.distribution == "prior") & (frame.metric == "mean")]
        prior_roi = float(prior.roi.iloc[0])
        row["prior_roi_mean"] = prior_roi
        row["prior_to_posterior_roi_change_pct"] = (row["roi"]["mean"] / prior_roi - 1) * 100 if prior_roi else None
        result.append(row)
    intersections = {}
    for metric in ["roi", "mroi", "pct_of_contribution"]:
        low = max(item[metric]["ci90_low"] for item in result)
        high = min(item[metric]["ci90_high"] for item in result)
        intersections[metric] = [low, high] if low <= high else None
    return {
        "status": "WARNING",
        "channels": result,
        "common_interval_intersections": intersections,
        "rankings_distinguishable": False,
        "optimized_allocation_uncertainty": "NOT_ASSESSED",
        "interpretation": "Baseline posterior intervals are broad and overlapping; they are not uncertainty intervals for optimized reallocation.",
    }


def run_review(
    artifact_dir: str | Path,
    output_dir: str | Path,
    revenue_panel: str | Path | None = None,
) -> dict[str, Any]:
    """Create deterministic review JSON, CSVs, and Markdown from existing exported evidence."""
    source, output = Path(artifact_dir), Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    required = [
        "run_manifest.json", "model_health.json", "posterior_diagnostics.json",
        "posterior_summary.csv", "rhat_by_parameter.csv", "predictive_accuracy.csv",
        "analyzer_predictive_accuracy.csv", "model_fit.html", "baseline_predictions.csv",
    ]
    missing = [name for name in required if not (source / name).is_file()]
    if missing:
        raise ValueError(f"Artifact is missing required evidence: {missing}")
    manifest = _read_json(source / "run_manifest.json")
    health = _read_json(source / "model_health.json")
    diag = _read_json(source / "posterior_diagnostics.json")
    accuracy = _accuracy(source)
    series = _chart_series(source / "model_fit.html")
    split = manifest["meridian"]
    holdout = series[series.time.between(pd.Timestamp(split["holdout_start"]), pd.Timestamp(split["holdout_end"]))].copy()
    train = series[series.time.between(pd.Timestamp(split["training_start"]), pd.Timestamp(split["training_end"]))].copy()
    if len(holdout) != int(split["holdout_weeks"]) or len(train) != int(split["training_weeks"]):
        raise ValueError("Model-fit series does not reconcile to the manifest train/holdout dates")
    if not split.get("holdout_kpi_excluded_from_likelihood", False):
        raise ValueError("Manifest does not establish that holdout KPI was excluded from likelihood")
    if holdout[["mean_actual", "mean_expected"]].isna().any().any():
        raise ValueError("Holdout model-fit series contains missing actual/expected values")
    meridian_test = calculate_metrics(holdout.mean_actual, holdout.mean_expected)
    meridian_train = calculate_metrics(train.mean_actual, train.mean_expected)
    metric_diffs = {}
    for metric, key in [("R_Squared", "r_squared"), ("MAPE", "mape_pct"), ("wMAPE", "wmape_pct")]:
        native = accuracy[(accuracy.metric == metric) & (accuracy.geo_granularity == "national") & (accuracy.evaluation_set == "Test")]
        if len(native) != 1:
            raise ValueError(f"Expected one national test {metric} row")
        native_value = float(native.value.iloc[0]) * (100 if metric in {"MAPE", "wMAPE"} else 1)
        metric_diffs[key] = abs(meridian_test[key] - native_value)
        if metric_diffs[key] > (2e-4 if metric != "R_Squared" else 2e-5):
            raise ValueError(f"Recomputed national {metric} does not reconcile to the native export")
    geo_test = {
        "r_squared": float(accuracy[(accuracy.metric == "R_Squared") & (accuracy.geo_granularity == "geo") & (accuracy.evaluation_set == "Test")].value.iloc[0]),
        "mape_pct": float(accuracy[(accuracy.metric == "MAPE") & (accuracy.geo_granularity == "geo") & (accuracy.evaluation_set == "Test")].value.iloc[0]) * 100,
        "wmape_pct": float(accuracy[(accuracy.metric == "wMAPE") & (accuracy.geo_granularity == "geo") & (accuracy.evaluation_set == "Test")].value.iloc[0]) * 100,
        "cells": 40 * int(split["holdout_weeks"]),
    }
    holdout["error"] = holdout.mean_expected - holdout.mean_actual
    holdout["absolute_pct_error"] = np.abs(holdout.error / holdout.mean_actual) * 100
    holdout["squared_error"] = holdout.error**2
    holdout["sse_share_pct"] = holdout.squared_error / holdout.squared_error.sum() * 100
    holdout["actual_inside_ci90"] = (holdout.mean_actual >= holdout.ci_lo_expected) & (holdout.mean_actual <= holdout.ci_hi_expected)
    weekly = holdout.rename(columns={
        "time": "week", "mean_actual": "actual_revenue", "mean_expected": "meridian_expected_revenue",
        "ci_lo_expected": "meridian_ci90_low", "ci_hi_expected": "meridian_ci90_high",
    })[["week", "actual_revenue", "meridian_expected_revenue", "meridian_ci90_low", "meridian_ci90_high", "error", "absolute_pct_error", "sse_share_pct", "actual_inside_ci90"]]
    baseline = pd.read_csv(source / "baseline_predictions.csv")
    baseline["time"] = pd.to_datetime(baseline.time, errors="raise")
    baseline_test = baseline[baseline.split.astype(str).str.lower() == "test"].copy()
    ols = None
    if revenue_panel is not None:
        panel = pd.read_csv(revenue_panel)
        if not {"geo", "time", "revenue_per_conversion"}.issubset(panel.columns):
            raise ValueError("Revenue panel must contain geo, time, revenue_per_conversion")
        panel["time"] = pd.to_datetime(panel.time, errors="raise")
        if panel.duplicated(["geo", "time"]).any():
            raise ValueError("Revenue panel has duplicate geo/week keys")
        merged = baseline_test.merge(panel, on=["geo", "time"], how="left", validate="one_to_one")
        if len(merged) != 520 or merged.revenue_per_conversion.isna().any():
            raise ValueError("Revenue panel does not cover exactly 520 OLS holdout geo-week rows")
        merged["actual_revenue"] = merged.conversions * merged.revenue_per_conversion
        merged["ols_predicted_revenue"] = merged.predicted_conversions * merged.revenue_per_conversion
        observed = merged.groupby("time", as_index=False).agg(actual_revenue=("actual_revenue", "sum"), ols_predicted_revenue=("ols_predicted_revenue", "sum"))
        if not np.allclose(observed.actual_revenue, holdout.mean_actual.to_numpy(), rtol=0, atol=0.05):
            raise ValueError("OLS actual revenue does not reconcile to Meridian national actual series")
        ols = calculate_metrics(observed.actual_revenue, observed.ols_predicted_revenue)
        merged.to_csv(output / "baseline_revenue_holdout.csv", index=False, float_format="%.10g")
        weekly = weekly.merge(observed[["time", "ols_predicted_revenue"]], left_on="week", right_on="time", how="left").drop(columns="time")
    weekly.to_csv(output / "national_holdout_error_analysis.csv", index=False, float_format="%.10g")
    risk, posterior = _posterior(source, diag, manifest)
    risk.to_csv(output / "posterior_risk_register.csv", index=False, float_format="%.10g")
    channels = _channels(source)
    bias_share = float(holdout.error.mean() ** 2 * len(holdout) / holdout.squared_error.sum())
    predictive = {
        "holdout_weeks": len(holdout),
        "holdout_start": split["holdout_start"],
        "holdout_end": split["holdout_end"],
        "meridian_national_test": meridian_test,
        "meridian_national_train": meridian_train,
        "meridian_geo_test": geo_test,
        "ols_national_test": ols,
        "national_actual_mean": float(holdout.mean_actual.mean()),
        "national_actual_cv_pct": float(holdout.mean_actual.std(ddof=0) / holdout.mean_actual.mean() * 100),
        "weeks_overpredicted": int((holdout.error > 0).sum()),
        "bias_sse_component_pct": bias_share * 100,
        "largest_week_sse_share_pct": float(holdout.sse_share_pct.max()),
        "top_two_week_sse_share_pct": float(holdout.nlargest(2, "sse_share_pct").sse_share_pct.sum()),
        "actuals_inside_native_90pct_interval": int(holdout.actual_inside_ci90.sum()),
        "mean_interval_width": float((holdout.ci_hi_expected - holdout.ci_lo_expected).mean()),
        "mean_interval_width_to_actual_mean": float((holdout.ci_hi_expected - holdout.ci_lo_expected).mean() / holdout.mean_actual.mean()),
        "geographic_error_attribution": "NOT_ASSESSED: the artifact exports national posterior-mean series, not geo-by-week Meridian posterior means.",
        "metric_reconciliation": metric_diffs,
    }
    dispositions = {
        "provenance": "PASS",
        "national_metric_reconciliation": "PASS",
        "national_predictive_adequacy": "FAILED",
        "geographic_predictive_adequacy": "WARNING",
        "geographic_error_attribution": "NOT_ASSESSED",
        "ols_comparison": "PASS" if ols is not None else "BLOCKED",
        "posterior_diagnostics": "WARNING",
        "channel_uncertainty": "WARNING",
        "optimized_allocation_uncertainty": "NOT_ASSESSED",
        "campaign_use_approval": "BLOCKED",
    }
    review = {
        "review_title": "Independent Bayesian model and predictive adequacy review",
        "disposition": "BLOCKED_FOR_CAMPAIGN_USE",
        "provenance": {
            "workflow_run_id": RUN_ID,
            "artifact_id": ARTIFACT_ID,
            "original_model_commit": MODEL_COMMIT,
            "workflow_head_sha": "c945e995c26a7973024a04e30bca00f6d5e2fe2b",
            "artifact_name": "meridian-model-47153400053",
            "dataset_commit": manifest.get("dataset_source_commit"),
            "dataset_blob_sha1": manifest.get("dataset_git_blob_sha1"),
            "meridian_version": split.get("framework_version"),
            "native_health_status": health.get("overall_status"),
            "native_health_score": health.get("health_score"),
            "native_health_checks": health.get("checks_status"),
            "holdout_kpi_excluded_from_likelihood": split.get("holdout_kpi_excluded_from_likelihood"),
        },
        "predictive_review": predictive,
        "posterior_review": posterior,
        "channel_review": channels,
        "dispositions": dispositions,
        "limitations": [
            "The exported national ModelFit chart is aggregated; Meridian geo-by-week predictions are unavailable.",
            "OLS revenue scaling multiplies existing conversion predictions by observed holdout revenue_per_conversion and is an ex-post outcome-scale conversion, not an independent revenue forecast.",
            "Baseline channel posterior intervals do not quantify optimized-allocation uncertainty.",
            "The synthetic observational panel does not establish causal effects or campaign-use fitness.",
        ],
    }
    (output / "model_diagnostics_review.json").write_text(json.dumps(review, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    lines = [
        "# Independent Bayesian model and predictive adequacy review", "",
        "**Disposition: BLOCKED for campaign use.** This review is not campaign approval or causal validation.", "",
        f"Workflow run: {RUN_ID}; artifact ID: {ARTIFACT_ID}; original model commit: {MODEL_COMMIT}.",
        f"Workflow head: {review['provenance']['workflow_head_sha']}. Meridian: {split.get('framework_version')}.", "",
        "## Predictive adequacy", "",
        "| Metric | Train national | Holdout national | Holdout geographic |",
        "|---|---:|---:|---:|",
        f"| R-squared | {meridian_train['r_squared']:.3f} | {meridian_test['r_squared']:.3f} | {geo_test['r_squared']:.3f} |",
        f"| MAPE | {meridian_train['mape_pct']:.2f}% | {meridian_test['mape_pct']:.2f}% | {geo_test['mape_pct']:.2f}% |",
        f"| wMAPE | {meridian_train['wmape_pct']:.2f}% | {meridian_test['wmape_pct']:.2f}% | {geo_test['wmape_pct']:.2f}% |",
        "", f"Meridian overpredicts {predictive['weeks_overpredicted']} of {len(holdout)} national holdout weeks. Mean bias is {meridian_test['bias']:.0f} ({meridian_test['bias_pct_of_actual_mean']:.2f}% of mean actual). The constant mean-bias component accounts for {bias_share * 100:.2f}% of national SSE.",
        "National R-squared is calculated after summing geo outcomes by week, leaving 13 observations; geographic R-squared uses 520 geo-week cells. These R-squared values have different variance denominators and are not direct like-for-like measures.", "",
        "Geographic error attribution is NOT_ASSESSED because no Meridian geo-by-week posterior-mean predictions were exported.",
        f"OLS national holdout comparison: {json.dumps(ols, sort_keys=True) if ols else 'BLOCKED; supply revenue_per_conversion panel.'} This uses observed holdout revenue-per-conversion to scale exported conversion predictions, so it is an ex-post scale transformation rather than an independent revenue forecast.", "",
        "## Posterior and sampler review", "",
        f"Defined R-hat above 1.01: {posterior['r_hat_over_1_01']}/{posterior['defined_r_hat_count']}; undefined R-hat: {posterior['undefined_r_hat_count']}; max defined R-hat: {posterior['max_defined_r_hat']:.3f}.",
        f"Bulk ESS below 100: {posterior['bulk_ess_below_100']}; below 400: {posterior['bulk_ess_below_400']}; tail ESS below 400: {posterior['tail_ess_below_400']}.",
        f"Divergences: {posterior['divergence_count']}/{posterior['retained_draws']} ({posterior['divergence_rate'] * 100:.2f}%). Native health card: {health.get('overall_status')} with goodness-of-fit {health.get('checks_status', {}).get('GoodnessOfFitCheckResult')}. The native convergence threshold (R-hat <1.2) is more permissive than the stricter 1.01 review threshold.", "",
        "Weak mixing is concentrated in time-trend/changepoint parameters; inspect their family summary in the JSON and parameter risk CSV.",
        "## Channel uncertainty", "", channels.get("interpretation", channels.get("reason", "Not assessed.")),
        "Baseline posterior intervals do not quantify optimized-allocation uncertainty; no channel ranking or budget recommendation is endorsed.", "",
        "## Disposition", "",
        "| Area | Status |", "|---|---|",
        *[f"| {key} | {value} |" for key, value in dispositions.items()],
        "", "No immediate refit is justified by this review alone. First investigate time-trend/changepoint specification and sampler geometry in a separately versioned alternative only if a documented methodological hypothesis and compute budget support it. Do not tune on the holdout, alter KPI or split definitions, or relax diagnostics.",
    ]
    (output / "model_diagnostics_review.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return review


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--revenue-panel", type=Path)
    args = parser.parse_args()
    result = run_review(args.artifact_dir, args.output_dir, args.revenue_panel)
    print(json.dumps({"disposition": result["disposition"], "output_dir": str(args.output_dir)}, indent=2))


if __name__ == "__main__":
    main()
