"""Summarize geo-level and national Meridian model-fit exports."""

from __future__ import annotations

import json
import pathlib
import typing

import numpy
import pandas


_REQUIRED_GEO_COLUMNS = {"geo", "time", "metric", "expected", "actual"}
_REQUIRED_NATIONAL_COLUMNS = {"time", "metric", "expected", "actual"}
_METRICS = {"mean", "ci_lo", "ci_hi"}


def _load_fit_rows(path: pathlib.Path, *, include_geo: bool) -> pandas.DataFrame:
    frame = pandas.read_csv(path)
    required = _REQUIRED_GEO_COLUMNS if include_geo else _REQUIRED_NATIONAL_COLUMNS
    missing = sorted(required.difference(frame.columns))
    if missing:
        raise ValueError(f"{path} is missing required model-fit columns: {missing}")

    keys = ["geo", "time"] if include_geo else ["time"]
    frame = frame.copy()
    frame["time"] = pandas.to_datetime(frame["time"], errors="raise")
    frame["metric"] = frame["metric"].astype(str)
    if not set(frame["metric"].unique()).issuperset(_METRICS):
        raise ValueError(f"{path} must contain mean, ci_lo and ci_hi metric rows.")
    if frame.duplicated(keys + ["metric"]).any():
        raise ValueError(f"{path} contains duplicate key and metric rows.")

    actual_counts = frame.groupby(keys, dropna=False)["actual"].nunique(dropna=False)
    if (actual_counts != 1).any():
        raise ValueError(f"{path} has inconsistent actual values across metric rows.")

    mean_rows = frame.loc[frame["metric"] == "mean", keys + ["expected", "actual"]].copy()
    intervals = frame.pivot(index=keys, columns="metric", values="expected").reset_index()
    intervals = intervals[keys + ["ci_lo", "ci_hi"]]
    merged = mean_rows.merge(intervals, on=keys, how="outer", validate="one_to_one")

    numeric = ["expected", "actual", "ci_lo", "ci_hi"]
    for column in numeric:
        merged[column] = pandas.to_numeric(merged[column], errors="coerce")
    values = merged[numeric].to_numpy(dtype=float)
    if not numpy.isfinite(values).all():
        raise ValueError(f"{path} contains non-finite predictions, actuals or interval bounds.")
    if (merged["ci_lo"] > merged["ci_hi"]).any():
        raise ValueError(f"{path} contains lower interval bounds above upper bounds.")
    if (merged["actual"] < 0).any():
        raise ValueError(f"{path} contains negative actual outcomes; percentage metrics are unsupported.")

    return merged


def _score(frame: pandas.DataFrame) -> dict[str, typing.Any]:
    actual = frame["actual"].to_numpy(dtype=float)
    expected = frame["expected"].to_numpy(dtype=float)
    error = expected - actual
    absolute_actual = numpy.abs(actual)
    denominator = float(numpy.square(actual - actual.mean()).sum())
    r_squared = (
        1.0 - float(numpy.square(error).sum()) / denominator
        if len(actual) >= 2 and denominator > 0
        else None
    )
    nonzero = absolute_actual > 0
    mape = (
        float(numpy.mean(numpy.abs(error[nonzero]) / absolute_actual[nonzero]))
        if nonzero.any()
        else None
    )
    total_actual = float(absolute_actual.sum())
    wmape = float(numpy.abs(error).sum() / total_actual) if total_actual > 0 else None
    mean_actual = float(absolute_actual.mean())
    interval_width = frame["ci_hi"].to_numpy(dtype=float) - frame["ci_lo"].to_numpy(
        dtype=float
    )
    return {
        "observation_count": int(len(frame)),
        "r_squared": r_squared,
        "mae": float(numpy.mean(numpy.abs(error))),
        "rmse": float(numpy.sqrt(numpy.mean(numpy.square(error)))),
        "mape": mape,
        "wmape": wmape,
        "mean_error_expected_minus_actual": float(numpy.mean(error)),
        "mean_error_pct_of_mean_abs_actual": (
            float(numpy.mean(error) / mean_actual * 100.0) if mean_actual > 0 else None
        ),
        "interval_coverage": float(
            numpy.mean(
                (actual >= frame["ci_lo"].to_numpy(dtype=float))
                & (actual <= frame["ci_hi"].to_numpy(dtype=float))
            )
        ),
        "mean_interval_width": float(numpy.mean(interval_width)),
        "mean_interval_width_over_mean_abs_actual": (
            float(numpy.mean(interval_width) / mean_actual) if mean_actual > 0 else None
        ),
    }


def _evaluation_slices(frame: pandas.DataFrame, training_end: pandas.Timestamp):
    dates = frame["time"]
    return {
        "Train": frame.loc[dates <= training_end],
        "Test": frame.loc[dates > training_end],
        "All Data": frame,
    }


def summarize_predictive_validation(
    geo_fit_csv: pathlib.Path,
    national_fit_csv: pathlib.Path,
    output_dir: pathlib.Path,
    *,
    training_end: str,
) -> dict[str, typing.Any]:
    """Write per-geo, pooled-geo and national holdout metrics from Meridian exports.

    National intervals must come from Meridian's aggregate-geography output. Summing
    per-geo marginal interval endpoints would not preserve posterior covariance.
    """
    training_cutoff = pandas.Timestamp(training_end)
    if pandas.isna(training_cutoff):
        raise ValueError("training_end must be a valid date.")

    geo = _load_fit_rows(pathlib.Path(geo_fit_csv), include_geo=True)
    national = _load_fit_rows(pathlib.Path(national_fit_csv), include_geo=False)
    if geo.empty or national.empty:
        raise ValueError("Geo and national model-fit exports must not be empty.")

    if geo["time"].min() != national["time"].min() or geo["time"].max() != national["time"].max():
        raise ValueError("Geo and national model-fit exports must cover the same date range.")
    if geo["time"].max() <= training_cutoff:
        raise ValueError("The model-fit exports do not contain any holdout dates.")
    if geo["time"].min() > training_cutoff:
        raise ValueError("The model-fit exports do not contain any training dates.")

    rows: list[dict[str, typing.Any]] = []
    geo_slices = _evaluation_slices(geo, training_cutoff)
    for evaluation_set, subset in geo_slices.items():
        rows.append(
            {
                "scope": "pooled_geo",
                "geo": "ALL_GEOGRAPHIES",
                "evaluation_set": evaluation_set,
                **_score(subset),
            }
        )
        for geography, geography_rows in subset.groupby("geo", sort=True):
            rows.append(
                {
                    "scope": "geo",
                    "geo": str(geography),
                    "evaluation_set": evaluation_set,
                    **_score(geography_rows),
                }
            )

    for evaluation_set, subset in _evaluation_slices(national, training_cutoff).items():
        rows.append(
            {
                "scope": "national",
                "geo": "NATIONAL",
                "evaluation_set": evaluation_set,
                **_score(subset),
            }
        )

    metrics = pandas.DataFrame.from_records(rows)
    output_dir = pathlib.Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    metrics_path = output_dir / "predictive_validation_metrics.csv"
    metrics.to_csv(metrics_path, index=False)

    geo_holdout = metrics.loc[
        (metrics["scope"] == "geo") & (metrics["evaluation_set"] == "Test")
    ]
    national_holdout = metrics.loc[
        (metrics["scope"] == "national") & (metrics["evaluation_set"] == "Test")
    ].iloc[0]
    holdout_dates = national.loc[national["time"] > training_cutoff, "time"]
    def json_row(row: pandas.Series) -> dict[str, typing.Any]:
        return {
            key: (
                value.item()
                if isinstance(value, numpy.generic)
                else None
                if pandas.isna(value)
                else value
            )
            for key, value in row.to_dict().items()
        }

    report = {
        "schema_version": 1,
        "training_end": training_cutoff.date().isoformat(),
        "holdout_start": holdout_dates.min().date().isoformat(),
        "holdout_end": holdout_dates.max().date().isoformat(),
        "geo_count": int(geo["geo"].nunique()),
        "geo_week_observations": int(len(geo)),
        "national_week_observations": int(len(national)),
        "all_heldout_geographies_have_negative_r_squared": bool(
            len(geo_holdout) > 0 and (geo_holdout["r_squared"] < 0).all()
        ),
        "national_holdout": json_row(national_holdout),
        "pooled_geo_holdout": json_row(
            metrics.loc[
                (metrics["scope"] == "pooled_geo") & (metrics["evaluation_set"] == "Test")
            ].iloc[0]
        ),
        "interpretation": (
            "Predictive diagnostics on the supplied simulated panel. Geo-level and "
            "national metrics use different aggregation levels and are not directly "
            "comparable R-squared decompositions. Interval coverage is descriptive, "
            "not experimental calibration or causal validation."
        ),
        "metrics_file": metrics_path.name,
    }
    summary_path = output_dir / "predictive_validation_summary.json"
    summary_path.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return report
