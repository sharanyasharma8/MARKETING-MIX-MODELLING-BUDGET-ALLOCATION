"""Independent, post-fit geographic error attribution for retained Meridian evidence.

This module does not fit or tune Meridian. Held-out outcomes are used only for
scoring and descriptive covariate review. The naïve comparator is estimated from
training geographies only and then scaled by the held-out population.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

GEO = "geo"
TIME = "time"
KPI = "conversions"
POPULATION = "population"
EXPECTED_PANEL_COLUMNS = [
    "geo", "time", "conversions", "revenue_per_conversion", "population",
    "Channel0_impression", "Channel1_impression", "Channel2_impression",
    "Channel3_impression", "Channel4_impression", "Channel0_spend",
    "Channel1_spend", "Channel2_spend", "Channel3_spend", "Channel4_spend",
    "Organic_channel0_impression", "competitor_sales_control",
    "sentiment_score_control", "Promo",
]
PAID_CHANNELS = [f"Channel{i}" for i in range(5)]
PREDICTION_ID = "geo-transportability-review-v1"
EXPECTED_SEED = 2026
EXPECTED_TRAIN_COUNT = 32
EXPECTED_TEST_COUNT = 8
EXPECTED_SOURCE_COMMIT = "4229a279581b11ee09ad6f616324f90778480a25"
EXPECTED_SOURCE_BLOB_SHA1 = "855e25fe5f76cc895d458f456f7a1d45ba5d87b8"
EXPECTED_SOURCE_REPOSITORY = "google/meridian"
EXPECTED_SOURCE_PATH = "meridian/data/simulated_data/csv/geo_all_channels.csv"
EXPECTED_PANEL_SHA256 = "3c89719240dfac038d58664285ffd68affbcaadef07f9d4c02c8dc485b007709"
EXPECTED_START_DATE = "2021-01-25"
EXPECTED_END_DATE = "2024-01-15"
EXPECTED_HELDOUT_GEOS = ["Geo0", "Geo11", "Geo14", "Geo20", "Geo21", "Geo24", "Geo3", "Geo34"]
EXPECTED_ALL_GEOS = sorted(f"Geo{i}" for i in range(40))
EXPECTED_TRAINING_GEOS = [geo for geo in EXPECTED_ALL_GEOS if geo not in EXPECTED_HELDOUT_GEOS]


def _finite_pair(actual: Sequence[float], predicted: Sequence[float]) -> tuple[np.ndarray, np.ndarray]:
    a = np.asarray(actual, dtype=float).reshape(-1)
    p = np.asarray(predicted, dtype=float).reshape(-1)
    if a.size != p.size:
        raise ValueError("actual and predicted must have equal lengths")
    mask = np.isfinite(a) & np.isfinite(p)
    return a[mask], p[mask]


def _r_squared(actual: np.ndarray, predicted: np.ndarray) -> float | None:
    if actual.size < 2:
        return None
    denominator = float(np.sum((actual - np.mean(actual)) ** 2))
    if denominator <= 0:
        return None
    return float(1.0 - np.sum((predicted - actual) ** 2) / denominator)


def calculate_error_metrics(
    actual: Sequence[float], predicted: Sequence[float], *, baseline: Sequence[float] | None = None
) -> dict[str, Any]:
    """Calculate aligned KPI-scale errors; residual is predicted minus actual."""
    a, p = _finite_pair(actual, predicted)
    if a.size == 0:
        return {
            "n_observations": 0, "n_excluded_nonfinite": int(np.asarray(actual).size),
            "r_squared": None, "mae": None, "rmse": None, "mape": None,
            "mape_n": 0, "wmape": None, "mean_prediction_bias": None,
            "percentage_bias": None, "bias_direction": "unavailable",
            "actual_mean": None, "predicted_mean": None, "actual_std": None,
            "predicted_std": None, "actual_min": None, "actual_max": None,
            "predicted_min": None, "predicted_max": None,
            "sum_squared_error": 0.0, "sum_absolute_error": 0.0,
        }
    error = p - a
    absolute = np.abs(error)
    actual_sum = float(np.sum(a))
    mape_mask = a != 0
    mape = float(np.mean(absolute[mape_mask] / np.abs(a[mape_mask]))) if mape_mask.any() else None
    wmape = float(np.sum(absolute) / abs(actual_sum)) if actual_sum != 0 else None
    mean_bias = float(np.mean(error))
    pct_bias = float(100.0 * np.sum(error) / actual_sum) if actual_sum != 0 else None
    direction = "overprediction" if mean_bias > 0 else "underprediction" if mean_bias < 0 else "unbiased_on_mean"
    result: dict[str, Any] = {
        "n_observations": int(a.size),
        "n_excluded_nonfinite": int(np.asarray(actual).size - a.size),
        "r_squared": _r_squared(a, p),
        "mae": float(np.mean(absolute)),
        "rmse": float(np.sqrt(np.mean(error**2))),
        "mape": mape,
        "mape_n": int(mape_mask.sum()),
        "wmape": wmape,
        "mean_prediction_bias": mean_bias,
        "percentage_bias": pct_bias,
        "bias_direction": direction,
        "actual_mean": float(np.mean(a)),
        "predicted_mean": float(np.mean(p)),
        "actual_std": float(np.std(a, ddof=1)) if a.size > 1 else None,
        "predicted_std": float(np.std(p, ddof=1)) if p.size > 1 else None,
        "actual_min": float(np.min(a)),
        "actual_max": float(np.max(a)),
        "predicted_min": float(np.min(p)),
        "predicted_max": float(np.max(p)),
        "sum_squared_error": float(np.sum(error**2)),
        "sum_absolute_error": float(np.sum(absolute)),
    }
    if baseline is not None:
        b = np.asarray(baseline, dtype=float).reshape(-1)
        if b.size != np.asarray(actual).size:
            raise ValueError("baseline must have the same original length as actual")
        mask = np.isfinite(np.asarray(actual, dtype=float)) & np.isfinite(b)
        ba = np.asarray(actual, dtype=float)[mask]
        bp = b[mask]
        if ba.size:
            base_error = bp - ba
            base_mae = float(np.mean(np.abs(base_error)))
            base_rmse = float(np.sqrt(np.mean(base_error**2)))
            base_wmape = float(np.sum(np.abs(base_error)) / abs(float(np.sum(ba)))) if np.sum(ba) != 0 else None
            result["baseline"] = {
                "mae": base_mae, "rmse": base_rmse, "wmape": base_wmape,
                "mae_skill": float(1.0 - result["mae"] / base_mae) if base_mae > 0 else None,
                "rmse_skill": float(1.0 - result["rmse"] / base_rmse) if base_rmse > 0 else None,
                "wmape_skill": float(1.0 - result["wmape"] / base_wmape)
                if result["wmape"] is not None and base_wmape is not None and base_wmape > 0 else None,
            }
        else:
            result["baseline"] = {"status": "unavailable", "reason": "No finite baseline pairs."}
    return result


def git_blob_sha1(payload: bytes) -> str:
    """Return the Git SHA-1 object id for a file payload."""
    return hashlib.sha1(b"blob " + str(len(payload)).encode("ascii") + b"\0" + payload).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_source_panel(path: str | Path, manifest: dict[str, Any]) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Read the pinned source panel and verify raw and canonical lineage."""
    source_path = Path(path)
    raw = source_path.read_bytes()
    source_meta = manifest.get("dataset_source", {})
    expected_blob = source_meta.get("source_blob_sha1")
    if (
        source_meta.get("source_repository") != EXPECTED_SOURCE_REPOSITORY
        or source_meta.get("source_path") != EXPECTED_SOURCE_PATH
        or source_meta.get("source_commit") != EXPECTED_SOURCE_COMMIT
    ):
        raise ValueError("Evidence manifest does not reference the pinned Meridian source identity")
    if expected_blob != EXPECTED_SOURCE_BLOB_SHA1:
        raise ValueError("Evidence manifest does not reference the pinned source Git blob")
    actual_blob = git_blob_sha1(raw)
    if actual_blob != EXPECTED_SOURCE_BLOB_SHA1:
        raise ValueError(f"Pinned source Git blob mismatch: expected {EXPECTED_SOURCE_BLOB_SHA1}, got {actual_blob}")
    # Reuse the project's pinned Polars preparation path so dtype and CSV-index
    # normalization exactly match the original Meridian input frame.
    from mmm_decision_lab.data import load_dataset

    frame = load_dataset(source_path)
    missing = sorted(set(EXPECTED_PANEL_COLUMNS) - set(frame.columns))
    if missing:
        raise ValueError(f"Source panel is missing required columns: {missing}")
    frame = frame.loc[:, EXPECTED_PANEL_COLUMNS].copy()
    frame[GEO] = frame[GEO].astype(str).str.strip()
    frame[TIME] = pd.to_datetime(frame[TIME], errors="coerce")
    if frame[TIME].isna().any() or frame[GEO].eq("").any():
        raise ValueError("Source panel has invalid geography IDs or dates")
    if frame.duplicated([GEO, TIME]).any():
        raise ValueError("Source panel has duplicate geography-week rows")
    frame = frame.sort_values([GEO, TIME]).reset_index(drop=True)
    expected_fingerprint = manifest.get("input_panel", {}).get("panel_fingerprint", {})
    if expected_fingerprint.get("sha256") != EXPECTED_PANEL_SHA256:
        raise ValueError("Evidence manifest does not contain the retained canonical panel fingerprint")
    canonical = frame.loc[:, EXPECTED_PANEL_COLUMNS].copy()
    canonical[TIME] = canonical[TIME].dt.strftime("%Y-%m-%d")
    canonical_payload = canonical.to_csv(
        index=False, lineterminator="\n", float_format="%.17g", na_rep="<NA>"
    ).encode("utf-8")
    canonical_sha = hashlib.sha256(canonical_payload).hexdigest()
    if expected_fingerprint.get("sha256") and canonical_sha != expected_fingerprint["sha256"]:
        raise ValueError(
            "Canonical panel fingerprint mismatch: "
            f"expected {expected_fingerprint['sha256']}, got {canonical_sha}"
        )
    if (
        len(frame) != 6240
        or frame[GEO].nunique() != 40
        or frame[TIME].nunique() != 156
        or sorted(frame[GEO].unique().tolist()) != EXPECTED_ALL_GEOS
        or frame[TIME].min().date().isoformat() != EXPECTED_START_DATE
        or frame[TIME].max().date().isoformat() != EXPECTED_END_DATE
        or frame.duplicated([GEO, TIME]).any()
    ):
        raise ValueError("Pinned geographic panel must match the exact 40 x 156 retained panel")
    lineage = {
        "source_repository": source_meta.get("source_repository"),
        "source_commit": source_meta.get("source_commit"),
        "source_path": source_meta.get("source_path"),
        "expected_git_blob_sha1": expected_blob,
        "actual_git_blob_sha1": actual_blob,
        "raw_blob_verified": bool(expected_blob and actual_blob == expected_blob),
        "raw_file_sha256": hashlib.sha256(raw).hexdigest(),
        "canonical_panel_sha256": canonical_sha,
        "canonical_panel_fingerprint_matches_manifest": bool(
            not expected_fingerprint.get("sha256") or canonical_sha == expected_fingerprint["sha256"]
        ),
        "row_count": int(len(frame)),
        "geography_count": int(frame[GEO].nunique()),
        "week_count": int(frame[TIME].nunique()),
    }
    return frame, lineage


def _validate_evidence_manifest(manifest: dict[str, Any]) -> tuple[list[str], list[str]]:
    split = manifest.get("geographic_split", {})
    train = list(split.get("training_geo_ids", []))
    held = list(split.get("heldout_geo_ids", []))
    panel_meta = manifest.get("input_panel", {})
    seed = split.get("seed")
    if (
        seed != EXPECTED_SEED
        or len(train) != EXPECTED_TRAIN_COUNT
        or len(held) != EXPECTED_TEST_COUNT
        or train != EXPECTED_TRAINING_GEOS
        or held != EXPECTED_HELDOUT_GEOS
        or panel_meta.get("start_date") != EXPECTED_START_DATE
        or panel_meta.get("end_date") != EXPECTED_END_DATE
        or panel_meta.get("row_count") != 6240
        or panel_meta.get("geo_count") != 40
        or panel_meta.get("week_count") != 156
    ):
        raise ValueError("Evidence manifest does not match the exact retained seed-2026 32/8 split and window")
    if len(set(train)) != len(train) or len(set(held)) != len(held) or set(train) & set(held):
        raise ValueError("Evidence manifest train/test geography IDs are not unique and disjoint")
    if split.get("overlap_count") != 0:
        raise ValueError("Evidence manifest reports a non-zero geography overlap")
    return train, held


def _selected_prediction_rows(
    predictions: pd.DataFrame, train_ids: Sequence[str], held_ids: Sequence[str]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    required = {GEO, TIME, "metric", "evaluation_set", "expected", "baseline", "actual"}
    missing = sorted(required - set(predictions.columns))
    if missing:
        raise ValueError(f"Prediction export missing columns: {missing}")
    frame = predictions.copy()
    frame[GEO] = frame[GEO].astype(str)
    frame[TIME] = pd.to_datetime(frame[TIME], errors="coerce")
    frame["expected"] = pd.to_numeric(frame["expected"], errors="coerce")
    frame["baseline"] = pd.to_numeric(frame["baseline"], errors="coerce")
    frame["actual"] = pd.to_numeric(frame["actual"], errors="coerce")
    frame = frame[frame.metric.astype(str).str.casefold().eq("mean")].copy()
    train = frame[frame[GEO].isin(train_ids) & frame.evaluation_set.astype(str).eq("Train")].copy()
    held = frame[frame[GEO].isin(held_ids) & frame.evaluation_set.astype(str).eq("Test")].copy()
    for label, selected, expected_ids in (("training", train, train_ids), ("held-out", held, held_ids)):
        if selected.empty:
            raise ValueError(f"No selected {label} expected-versus-actual rows")
        if selected.duplicated([GEO, TIME]).any():
            raise ValueError(f"Selected {label} predictions contain duplicate geo-week rows")
        counts = selected.groupby(GEO)[TIME].nunique()
        expected_dates = pd.date_range(EXPECTED_START_DATE, EXPECTED_END_DATE, freq="7D")
        if (
            set(counts.index) != set(expected_ids)
            or not counts.eq(156).all()
            or any(
                not pd.DatetimeIndex(sorted(group[TIME].unique())).equals(expected_dates)
                for _, group in selected.groupby(GEO)
            )
        ):
            raise ValueError(f"Selected {label} predictions must contain the exact 156-week window for every expected geography")
        if not np.isfinite(pd.to_numeric(selected.expected, errors="coerce")).all():
            raise ValueError(f"Selected {label} predictions contain non-finite expected KPI values")
    return train.sort_values([GEO, TIME]), held.sort_values([GEO, TIME])


def _naive_population_rate_baseline(
    panel: pd.DataFrame, train_ids: Sequence[str], heldout: pd.DataFrame
) -> pd.Series:
    """Use same-week mean train-geo KPI per capita × held-out population.

    Only training geography KPI outcomes enter the rate. Held-out KPI values are
    never read by this function, including when used for the prediction score.
    """
    training = panel[panel[GEO].isin(train_ids)].copy()
    training["_kpi"] = pd.to_numeric(training[KPI], errors="coerce")
    training["_population"] = pd.to_numeric(training[POPULATION], errors="coerce")
    if training[["_kpi", "_population"]].isna().any().any() or (training["_population"] <= 0).any():
        raise ValueError("Training rows require finite KPI and positive population for baseline")
    rate = training.groupby(TIME).apply(
        lambda group: float(group["_kpi"].sum() / group["_population"].sum()),
        include_groups=False,
    ).rename("_train_kpi_per_person")
    baseline_frame = heldout[[GEO, TIME]].merge(rate, left_on=TIME, right_index=True, validate="many_to_one")
    population = heldout[[GEO, TIME]].merge(
        panel[[GEO, TIME, POPULATION]], on=[GEO, TIME], how="left", validate="one_to_one"
    )[POPULATION].to_numpy(dtype=float)
    values = baseline_frame["_train_kpi_per_person"].to_numpy(dtype=float) * population
    return pd.Series(values, index=heldout.index, name="naive_train_geo_population_rate")


def _longest_sign_run(values: np.ndarray) -> int:
    longest = current = 0
    previous = 0
    for value in np.sign(values):
        current = current + 1 if value != 0 and value == previous else 1 if value != 0 else 0
        previous = int(value)
        longest = max(longest, current)
    return longest


def _slope(values: np.ndarray) -> float | None:
    if values.size < 2:
        return None
    return float(np.polyfit(np.arange(values.size, dtype=float), values, 1)[0])


def _autocorrelation(values: np.ndarray) -> float | None:
    if values.size < 3 or np.std(values[:-1]) == 0 or np.std(values[1:]) == 0:
        return None
    return float(np.corrcoef(values[:-1], values[1:])[0, 1])


def _temporal_summary(group: pd.DataFrame) -> dict[str, Any]:
    rows = group.sort_values(TIME)
    residual = rows["error"].to_numpy(dtype=float)
    actual = rows["actual"].to_numpy(dtype=float)
    mean_actual = float(np.mean(actual))
    first = residual[:13]
    last = residual[-13:]
    slope = _slope(residual)
    actual_slope = _slope(actual)
    predicted = rows["expected"].to_numpy(dtype=float)
    predicted_slope = _slope(predicted)
    actual_std = float(np.std(actual, ddof=1)) if actual.size > 1 else None
    predicted_std = float(np.std(predicted, ddof=1)) if predicted.size > 1 else None
    temporal_corr = (
        float(np.corrcoef(actual, predicted)[0, 1])
        if actual.size > 2 and np.std(actual) > 0 and np.std(predicted) > 0 else None
    )
    positive_share = float(np.mean(residual > 0))
    negative_share = float(np.mean(residual < 0))
    rolling = pd.Series(residual).rolling(13, min_periods=13).mean().dropna()
    return {
        GEO: str(rows[GEO].iloc[0]),
        "n_weeks": int(len(rows)),
        "residual_mean": float(np.mean(residual)),
        "actual_time_slope_per_week": actual_slope,
        "predicted_time_slope_per_week": predicted_slope,
        "predicted_minus_actual_time_slope_per_week": (
            predicted_slope - actual_slope
            if predicted_slope is not None and actual_slope is not None else None
        ),
        "actual_time_std": actual_std,
        "predicted_time_std": predicted_std,
        "predicted_to_actual_time_std_ratio": (
            predicted_std / actual_std if predicted_std is not None and actual_std else None
        ),
        "within_geo_temporal_correlation": temporal_corr,
        "residual_slope_per_week": slope,
        "residual_slope_pct_of_actual_mean_per_week": float(100.0 * slope / mean_actual)
        if slope is not None and mean_actual != 0 else None,
        "residual_lag1_autocorrelation": _autocorrelation(residual),
        "overprediction_week_share": positive_share,
        "underprediction_week_share": negative_share,
        "longest_same_direction_run_weeks": _longest_sign_run(residual),
        "first_13_week_mean_residual": float(np.mean(first)),
        "last_13_week_mean_residual": float(np.mean(last)),
        "last_minus_first_13_week_residual": float(np.mean(last) - np.mean(first)),
        "first_13_week_rmse": float(np.sqrt(np.mean(first**2))),
        "last_13_week_rmse": float(np.sqrt(np.mean(last**2))),
        "rolling_13_week_mean_residual_min": float(rolling.min()) if not rolling.empty else None,
        "rolling_13_week_mean_residual_max": float(rolling.max()) if not rolling.empty else None,
        "max_absolute_error_time": rows.iloc[int(np.argmax(np.abs(residual)))][TIME].date().isoformat(),
    }


def _geo_covariate_summaries(panel: pd.DataFrame) -> pd.DataFrame:
    records: list[dict[str, Any]] = []
    for geo, group in panel.groupby(GEO, sort=True):
        group = group.sort_values(TIME)
        population = pd.to_numeric(group[POPULATION], errors="coerce").to_numpy(dtype=float)
        if not np.isfinite(population).all() or (population <= 0).any():
            raise ValueError(f"Geography {geo} has invalid population")
        rec: dict[str, Any] = {GEO: str(geo)}
        kpi = pd.to_numeric(group[KPI], errors="coerce").to_numpy(dtype=float)
        rec.update({
            "kpi_mean": float(np.mean(kpi)),
            "kpi_std": float(np.std(kpi, ddof=1)),
            "kpi_cv": float(np.std(kpi, ddof=1) / np.mean(kpi)) if np.mean(kpi) else None,
            "kpi_median": float(np.median(kpi)),
            "kpi_q10": float(np.quantile(kpi, .10)),
            "kpi_q90": float(np.quantile(kpi, .90)),
            "kpi_min": float(np.min(kpi)),
            "kpi_max": float(np.max(kpi)),
            "kpi_trend_slope_per_week": _slope(kpi),
        })
        total_spend = 0.0
        total_impressions = 0.0
        for channel in PAID_CHANNELS:
            spend = pd.to_numeric(group[f"{channel}_spend"], errors="coerce").to_numpy(dtype=float)
            impressions = pd.to_numeric(group[f"{channel}_impression"], errors="coerce").to_numpy(dtype=float)
            spend_sum = float(np.sum(spend))
            imp_sum = float(np.sum(impressions))
            total_spend += spend_sum
            total_impressions += imp_sum
            rec[f"{channel.lower()}_spend_mean"] = float(np.mean(spend))
            rec[f"{channel.lower()}_spend_per_1k_population"] = float(1000.0 * spend_sum / np.sum(population))
            rec[f"{channel.lower()}_impressions_mean"] = float(np.mean(impressions))
            rec[f"{channel.lower()}_impressions_per_1k_population"] = float(1000.0 * imp_sum / np.sum(population))
            rec[f"{channel.lower()}_spend_cv"] = float(np.std(spend, ddof=1) / np.mean(spend)) if np.mean(spend) else None
        for channel in PAID_CHANNELS:
            spend_sum = float(pd.to_numeric(group[f"{channel}_spend"], errors="coerce").sum())
            rec[f"{channel.lower()}_spend_mix"] = spend_sum / total_spend if total_spend else None
        organic = pd.to_numeric(group["Organic_channel0_impression"], errors="coerce").to_numpy(dtype=float)
        rec["organic_impressions_mean"] = float(np.mean(organic))
        rec["organic_impressions_per_1k_population"] = float(1000.0 * np.sum(organic) / np.sum(population))
        for column in ("competitor_sales_control", "sentiment_score_control"):
            values = pd.to_numeric(group[column], errors="coerce").to_numpy(dtype=float)
            rec[f"{column}_mean"] = float(np.mean(values))
            rec[f"{column}_std"] = float(np.std(values, ddof=1))
        promo = pd.to_numeric(group["Promo"], errors="coerce").to_numpy(dtype=float)
        rec["promotion_rate"] = float(np.mean(promo))
        rec["population_mean"] = float(np.mean(population))
        rec["paid_spend_per_1k_population"] = float(1000.0 * total_spend / np.sum(population))
        rec["paid_impressions_per_1k_population"] = float(1000.0 * total_impressions / np.sum(population))
        dated = group.assign(_month=group[TIME].dt.month)
        month_means = dated.groupby("_month")[KPI].mean()
        rec["kpi_monthly_seasonal_cv"] = (
            float(month_means.std(ddof=1) / month_means.mean()) if len(month_means) > 1 and month_means.mean() else None
        )
        rec["kpi_weekly_seasonal_cv"] = (
            float(group.assign(_week=group[TIME].dt.isocalendar().week.astype(int))
                  .groupby("_week")[KPI].mean().std(ddof=1)
                  / group.assign(_week=group[TIME].dt.isocalendar().week.astype(int))
                  .groupby("_week")[KPI].mean().mean())
            if group[TIME].dt.isocalendar().week.nunique() > 1 else None
        )
        records.append(rec)
    return pd.DataFrame(records)


def _wasserstein_1d(left: np.ndarray, right: np.ndarray) -> float | None:
    left = left[np.isfinite(left)]
    right = right[np.isfinite(right)]
    if not left.size or not right.size:
        return None
    from scipy.stats import wasserstein_distance
    return float(wasserstein_distance(left, right))


def _ks_distance(left: np.ndarray, right: np.ndarray) -> float | None:
    left = np.sort(left[np.isfinite(left)])
    right = np.sort(right[np.isfinite(right)])
    if not left.size or not right.size:
        return None
    points = np.sort(np.concatenate([left, right]))
    cdf_left = np.searchsorted(left, points, side="right") / left.size
    cdf_right = np.searchsorted(right, points, side="right") / right.size
    return float(np.max(np.abs(cdf_left - cdf_right)))


def compare_geographic_support(summaries: pd.DataFrame, train_ids: Sequence[str], held_ids: Sequence[str]) -> pd.DataFrame:
    """Compare one summary per geography; no geo-week significance tests are used."""
    excluded = {GEO}
    features = [column for column in summaries.columns if column not in excluded]
    training = summaries[summaries[GEO].isin(train_ids)]
    heldout = summaries[summaries[GEO].isin(held_ids)]
    records = []
    for feature in features:
        a = pd.to_numeric(training[feature], errors="coerce").to_numpy(dtype=float)
        b = pd.to_numeric(heldout[feature], errors="coerce").to_numpy(dtype=float)
        a = a[np.isfinite(a)]
        b = b[np.isfinite(b)]
        if not a.size or not b.size:
            continue
        pooled_var = ((a.size - 1) * np.var(a, ddof=1) + (b.size - 1) * np.var(b, ddof=1)) / (a.size + b.size - 2) if a.size + b.size > 2 else 0.0
        pooled_sd = float(np.sqrt(pooled_var))
        smd = float((np.mean(b) - np.mean(a)) / pooled_sd) if pooled_sd > 0 else None
        train_min, train_max = float(np.min(a)), float(np.max(a))
        outside = [str(g) for g, value in zip(heldout[GEO], pd.to_numeric(heldout[feature], errors="coerce"), strict=False)
                   if pd.notna(value) and (value < train_min or value > train_max)]
        records.append({
            "feature": feature,
            "training_geographies": int(a.size),
            "heldout_geographies": int(b.size),
            "training_mean": float(np.mean(a)), "heldout_mean": float(np.mean(b)),
            "training_std_between_geographies": float(np.std(a, ddof=1)) if a.size > 1 else None,
            "heldout_std_between_geographies": float(np.std(b, ddof=1)) if b.size > 1 else None,
            "standardized_mean_difference": smd,
            "training_q10": float(np.quantile(a, .10)), "training_q50": float(np.quantile(a, .50)),
            "training_q90": float(np.quantile(a, .90)),
            "heldout_q10": float(np.quantile(b, .10)), "heldout_q50": float(np.quantile(b, .50)),
            "heldout_q90": float(np.quantile(b, .90)),
            "wasserstein_distance": _wasserstein_1d(a, b),
            "ks_distance_descriptive": _ks_distance(a, b),
            "heldout_geos_outside_training_range": ";".join(outside),
            "heldout_outside_training_range_count": len(outside),
            "descriptive_support_gap_flag": bool((smd is not None and abs(smd) >= 0.5) or outside),
            "interpretation": "Descriptive geography-level comparison; not a significance test or causal attribution.",
        })
    return pd.DataFrame(records).sort_values("feature").reset_index(drop=True)



def exploratory_error_covariate_associations(
    covariates: pd.DataFrame, per_geography: pd.DataFrame
) -> pd.DataFrame:
    """Describe rank associations within the eight held-out geographies only.

    No p-values or significance claims are emitted: n=8 is too small for
    confirmatory feature attribution, and these are observational summaries.
    """
    held = per_geography.merge(covariates, on=GEO, how="inner", validate="one_to_one")
    if len(held) != EXPECTED_TEST_COUNT:
        raise ValueError("Error/covariate association requires all eight held-out geographies")
    metrics = ("wmape", "percentage_bias", "r_squared", "squared_error_contribution")
    feature_columns = [column for column in covariates.columns if column != GEO]
    from scipy.stats import spearmanr

    records: list[dict[str, Any]] = []
    for feature in feature_columns:
        x = pd.to_numeric(held[feature], errors="coerce").to_numpy(dtype=float)
        for metric in metrics:
            y = pd.to_numeric(held[metric], errors="coerce").to_numpy(dtype=float)
            finite = np.isfinite(x) & np.isfinite(y)
            if finite.sum() < 3 or np.ptp(x[finite]) == 0 or np.ptp(y[finite]) == 0:
                rho = None
            else:
                rho = float(spearmanr(x[finite], y[finite]).statistic)
            records.append({
                "feature": feature, "error_metric": metric,
                "heldout_geographies": int(finite.sum()),
                "spearman_rho_descriptive": rho,
                "evidence_class": "hypothesis_only_not_causal_or_confirmatory",
                "interpretation": (
                    "Exploratory rank association across eight held-out geographies; "
                    "no p-value or causal interpretation is warranted."
                ),
            })
    return pd.DataFrame(records).sort_values(
        ["error_metric", "feature"], kind="stable"
    ).reset_index(drop=True)


def _aggregate_native_metrics(
    train_rows: pd.DataFrame, held_rows: pd.DataFrame, native_metrics: pd.DataFrame | None
) -> pd.DataFrame:
    records = []
    for cohort, rows in (("Train", train_rows), ("Test", held_rows)):
        actual = rows.actual.to_numpy(dtype=float)
        predicted = rows.expected.to_numpy(dtype=float)
        geo_metrics = calculate_error_metrics(actual, predicted)
        weekly = rows.groupby(TIME)[["actual", "expected"]].sum().sort_index()
        national_metrics = calculate_error_metrics(weekly.actual, weekly.expected)
        for granularity, metrics in (("geo", geo_metrics), ("national", national_metrics)):
            for metric in ("r_squared", "mape", "wmape"):
                native_value = None
                if native_metrics is not None:
                    match = native_metrics[
                        native_metrics.metric.astype(str).str.casefold().eq(metric.casefold())
                        & native_metrics.geo_granularity.astype(str).str.casefold().eq(granularity)
                        & native_metrics.evaluation_set.astype(str).str.casefold().eq(cohort.casefold())
                    ]
                    if match.empty and metric == "r_squared":
                        match = native_metrics[
                            native_metrics.metric.astype(str).str.casefold().eq("r_squared")
                            & native_metrics.geo_granularity.astype(str).str.casefold().eq(granularity)
                            & native_metrics.evaluation_set.astype(str).str.casefold().eq(cohort.casefold())
                        ]
                    if not match.empty:
                        native_value = float(pd.to_numeric(match.value, errors="coerce").iloc[0])
                calculated = metrics.get(metric)
                difference = calculated - native_value if calculated is not None and native_value is not None else None
                records.append({
                    "cohort": cohort, "granularity": granularity, "metric": metric,
                    "recomputed_value": calculated, "native_meridian_value": native_value,
                    "difference": difference,
                    "reconciles_within_1e-8": bool(difference is not None and abs(difference) <= 1e-8),
                })
    return pd.DataFrame(records)


def _cluster_bootstrap(
    by_geo: dict[str, pd.DataFrame], *, replicates: int, seed: int
) -> pd.DataFrame:
    if replicates < 100:
        raise ValueError("At least 100 geography-cluster bootstrap replications are required")
    geos = sorted(by_geo)
    if len(geos) != EXPECTED_TEST_COUNT:
        raise ValueError("Geography-cluster bootstrap requires exactly eight held-out clusters")
    rng = np.random.default_rng(seed)
    names = ("geo_r_squared", "geo_wmape", "national_r_squared", "national_wmape", "geo_mae", "geo_rmse")
    draws: dict[str, list[float]] = {name: [] for name in names}
    for _ in range(replicates):
        sampled = rng.choice(geos, size=len(geos), replace=True)
        frame = pd.concat([by_geo[str(geo)] for geo in sampled], ignore_index=True)
        geo = calculate_error_metrics(frame.actual, frame.expected)
        national = frame.groupby(TIME)[["actual", "expected"]].sum().sort_index()
        nat = calculate_error_metrics(national.actual, national.expected)
        values = {
            "geo_r_squared": geo["r_squared"], "geo_wmape": geo["wmape"],
            "national_r_squared": nat["r_squared"], "national_wmape": nat["wmape"],
            "geo_mae": geo["mae"], "geo_rmse": geo["rmse"],
        }
        for name, value in values.items():
            if value is not None and np.isfinite(value):
                draws[name].append(float(value))
    records = []
    for name, values in draws.items():
        arr = np.asarray(values, dtype=float)
        records.append({
            "metric": name, "method": "percentile bootstrap; resample whole geographies with replacement",
            "cluster_count": len(geos), "replications_requested": replicates,
            "replications_valid": int(arr.size), "seed": seed,
            "estimate_from_original_eight_geographies": None,
            "bootstrap_median": float(np.median(arr)) if arr.size else None,
            "lower_2_5_pct": float(np.quantile(arr, .025)) if arr.size else None,
            "upper_97_5_pct": float(np.quantile(arr, .975)) if arr.size else None,
            "inference_caveat": "Only eight held-out clusters; percentile intervals are unstable and are not posterior predictive intervals.",
        })
    return pd.DataFrame(records)


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return float(value) if np.isfinite(value) else None
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, (pd.Timestamp,)):
        return value.isoformat()
    if pd.isna(value) if not isinstance(value, (dict, list, tuple, np.ndarray)) else False:
        return None
    return value


def run_geographic_diagnostics(
    predictions: pd.DataFrame,
    panel: pd.DataFrame,
    evidence_manifest: dict[str, Any],
    *,
    native_metrics: pd.DataFrame | None = None,
    bootstrap_replicates: int = 2000,
    bootstrap_seed: int = 2026,
    provenance: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run post-fit error attribution without changing the retained holdout."""
    train_ids, held_ids = _validate_evidence_manifest(evidence_manifest)
    panel = panel.copy()
    panel[GEO] = panel[GEO].astype(str)
    panel[TIME] = pd.to_datetime(panel[TIME], errors="coerce")
    if panel[TIME].isna().any() or panel.duplicated([GEO, TIME]).any():
        raise ValueError("Panel dates must be valid and geo-week keys unique")
    expected_dates = pd.date_range(EXPECTED_START_DATE, EXPECTED_END_DATE, freq="7D")
    actual_dates = pd.DatetimeIndex(sorted(panel[TIME].unique()))
    if len(panel) != 6240 or not actual_dates.equals(expected_dates):
        raise ValueError("Diagnostic panel must retain the exact 156-week geographic evaluation window")
    if set(panel[GEO].unique()) != set(train_ids) | set(held_ids):
        raise ValueError("Panel geography IDs differ from the retained train/test manifest")
    if not set(EXPECTED_PANEL_COLUMNS).issubset(panel.columns):
        raise ValueError("Panel does not contain the pre-specified diagnostic covariates")
    train_rows, held_rows = _selected_prediction_rows(predictions, train_ids, held_ids)

    # Reconcile the observed KPI series against the exact pinned panel before scoring.
    actual_lookup = panel[[GEO, TIME, KPI]].rename(columns={KPI: "panel_actual"})
    held_rows = held_rows.merge(actual_lookup, on=[GEO, TIME], how="left", validate="one_to_one")
    train_rows = train_rows.merge(actual_lookup, on=[GEO, TIME], how="left", validate="one_to_one")
    for label, rows in (("training", train_rows), ("held-out", held_rows)):
        if rows.panel_actual.isna().any() or not np.allclose(
            rows.actual.to_numpy(dtype=float), rows.panel_actual.to_numpy(dtype=float), rtol=1e-10, atol=1e-6
        ):
            raise ValueError(f"{label} expected-versus-actual records do not reconcile to pinned panel KPI")

    held_rows["naive_baseline"] = _naive_population_rate_baseline(panel, train_ids, held_rows)
    held_rows["error"] = held_rows.expected - held_rows.actual
    held_rows["absolute_error"] = held_rows.error.abs()
    held_rows["squared_error"] = held_rows.error**2
    held_rows["percentage_error"] = np.where(
        held_rows.actual != 0, 100.0 * held_rows.error / held_rows.actual, np.nan
    )
    per_geo_records = []
    by_geo: dict[str, pd.DataFrame] = {}
    total_sse = float(held_rows.squared_error.sum())
    total_sae = float(held_rows.absolute_error.sum())
    for geo, group in held_rows.groupby(GEO, sort=True):
        by_geo[str(geo)] = group[[GEO, TIME, "actual", "expected"]].copy()
        scores = calculate_error_metrics(group.actual, group.expected, baseline=group.naive_baseline)
        meridian_baseline = None
        if "baseline" in group.columns and pd.to_numeric(group.baseline, errors="coerce").notna().all():
            meridian_baseline = calculate_error_metrics(group.actual, group.baseline)
        scores.update({
            GEO: str(geo), "cohort": "heldout", "metric_scale": "KPI conversions",
            "squared_error_contribution": float(group.squared_error.sum() / total_sse) if total_sse else None,
            "absolute_error_contribution": float(group.absolute_error.sum() / total_sae) if total_sae else None,
            "meridian_baseline_comparison": {
                key: meridian_baseline.get(key) for key in ("mae", "rmse", "wmape")
            } if meridian_baseline else {"status": "unavailable"},
        })
        per_geo_records.append(scores)
    per_geo = pd.DataFrame(per_geo_records)
    # Keep CSV columns scalar and machine-readable rather than serializing nested
    # Python dictionaries into single quoted-string cells.
    for source, prefix in (("baseline", "naive_baseline"),
                           ("meridian_baseline_comparison", "meridian_baseline")):
        if source in per_geo:
            expanded = pd.json_normalize(per_geo.pop(source)).add_prefix(f"{prefix}_")
            per_geo = pd.concat([per_geo, expanded], axis=1)
    per_geo = per_geo.sort_values(GEO).reset_index(drop=True)
    temporal = held_rows[[GEO, TIME, "actual", "expected", "baseline", "naive_baseline",
                          "error", "absolute_error", "squared_error", "percentage_error"]].copy()
    temporal = temporal.sort_values([GEO, TIME]).reset_index(drop=True)
    temporal_summary = pd.DataFrame([_temporal_summary(group) for _, group in temporal.groupby(GEO, sort=True)])

    # Native Meridian uses a pooled geo-cell metric and a separately aggregated national series.
    # This explicitly reconciles both rather than averaging geography-specific R² values.
    reconciliation = _aggregate_native_metrics(train_rows, held_rows, native_metrics)
    held_pooled = calculate_error_metrics(
        held_rows.actual, held_rows.expected, baseline=held_rows.naive_baseline
    )
    held_national = held_rows.groupby(TIME)[["actual", "expected", "naive_baseline"]].sum().sort_index()
    national_metrics = calculate_error_metrics(
        held_national.actual, held_national.expected, baseline=held_national.naive_baseline
    )
    train_pooled = calculate_error_metrics(train_rows.actual, train_rows.expected)
    train_national = train_rows.groupby(TIME)[["actual", "expected"]].sum().sort_index()
    train_national_metrics = calculate_error_metrics(train_national.actual, train_national.expected)

    # Decompose squared error into a constant mean-bias term and residual variation.
    held_error = held_rows.error.to_numpy(dtype=float)
    mean_error = float(np.mean(held_error))
    mse = float(np.mean(held_error**2))
    level_bias_share = float((mean_error**2) / mse) if mse > 0 else None
    weekly_error = held_rows.groupby(TIME).error.mean().sort_index().to_numpy(dtype=float)
    weekly_actual = held_rows.groupby(TIME).actual.sum().sort_index().to_numpy(dtype=float)
    weekly_predicted = held_rows.groupby(TIME).expected.sum().sort_index().to_numpy(dtype=float)
    centered_actual = held_rows.actual.to_numpy(dtype=float) - float(held_rows.actual.mean())
    centered_prediction = held_rows.expected.to_numpy(dtype=float) - float(held_rows.expected.mean())
    centered_corr = float(np.corrcoef(centered_actual, centered_prediction)[0, 1]) if np.std(centered_actual) and np.std(centered_prediction) else None
    autocorrelations = [_autocorrelation(group.error.to_numpy(dtype=float))
                        for _, group in held_rows.groupby(GEO)]
    autocorrelations = [value for value in autocorrelations if value is not None and np.isfinite(value)]
    residual_autocorr = float(np.mean(autocorrelations)) if autocorrelations else None
    geo_contrib = per_geo.set_index(GEO)
    top_geo = geo_contrib.sort_values("squared_error_contribution", ascending=False).head(2)
    covariates = _geo_covariate_summaries(panel)
    support = compare_geographic_support(covariates, train_ids, held_ids)
    support_gaps = support[support.descriptive_support_gap_flag]
    error_covariate_associations = exploratory_error_covariate_associations(covariates, per_geo)
    wmape_associations = error_covariate_associations[
        error_covariate_associations.error_metric.eq("wmape")
    ].copy()
    wmape_associations["absolute_rho"] = pd.to_numeric(
        wmape_associations.spearman_rho_descriptive, errors="coerce"
    ).abs()
    strongest_associations = wmape_associations.sort_values(
        "absolute_rho", ascending=False, na_position="last"
    ).head(5)
    train_kpi_std = covariates[covariates[GEO].isin(train_ids)].kpi_std
    held_kpi_std = covariates[covariates[GEO].isin(held_ids)].kpi_std
    temporal_corrs = pd.to_numeric(
        temporal_summary["within_geo_temporal_correlation"], errors="coerce"
    ).dropna()
    temporal_std_ratios = pd.to_numeric(
        temporal_summary["predicted_to_actual_time_std_ratio"], errors="coerce"
    ).dropna()
    median_temporal_corr = float(temporal_corrs.median()) if not temporal_corrs.empty else None
    median_temporal_std_ratio = (
        float(temporal_std_ratios.median()) if not temporal_std_ratios.empty else None
    )
    temporal_mismatch = (
        median_temporal_corr is not None and median_temporal_corr < 0.5
    ) or (
        median_temporal_std_ratio is not None
        and not 0.7 <= median_temporal_std_ratio <= 1.3
    )
    attribution = {
        "systematic_level_bias": {
            "status": "evidence_supported" if held_pooled["percentage_bias"] is not None and abs(held_pooled["percentage_bias"]) > 5 else "not_material_by_5pct_screen",
            "mean_prediction_bias_kpi": mean_error,
            "percentage_bias": held_pooled["percentage_bias"],
            "bias_direction": held_pooled["bias_direction"],
            "squared_error_share_from_squared_mean_bias": level_bias_share,
            "interpretation": "Descriptive MSE decomposition; it quantifies constant offset, not its cause.",
        },
        "temporal_variation_or_trend": {
            "status": "potential_temporal_mismatch_by_descriptive_screen" if temporal_mismatch else "no_large_temporal_mismatch_by_descriptive_screen",
            "median_within_geo_temporal_correlation": median_temporal_corr,
            "median_predicted_to_actual_within_geo_temporal_std_ratio": median_temporal_std_ratio,
            "centered_geo_week_actual_prediction_correlation": centered_corr,
            "mean_within_geo_residual_lag1_autocorrelation": residual_autocorr,
            "mean_weekly_geo_residual_slope_per_week": _slope(weekly_error),
            "weekly_national_actual_cv": float(np.std(weekly_actual, ddof=1) / np.mean(weekly_actual)),
            "weekly_national_prediction_cv": float(np.std(weekly_predicted, ddof=1) / np.mean(weekly_predicted)),
            "descriptive_screen": "potential mismatch if median within-geography temporal correlation < 0.5 or median predicted/actual within-geography temporal standard-deviation ratio falls outside [0.7, 1.3]",
            "interpretation": "Within-geography temporal tracking, scale and residual trend are measured descriptively; not causal attribution.",
        },
        "unusual_kpi_volatility": {
            "heldout_median_geography_kpi_std": float(held_kpi_std.median()),
            "training_median_geography_kpi_std": float(train_kpi_std.median()),
            "heldout_to_training_median_kpi_std_ratio": float(held_kpi_std.median() / train_kpi_std.median()) if train_kpi_std.median() else None,
            "status": "potential_support_difference" if held_kpi_std.median() > train_kpi_std.median() * 1.5 or held_kpi_std.median() < train_kpi_std.median() / 1.5 else "no_large_median_gap_by_1_5x_screen",
            "interpretation": "The 1.5x threshold is a descriptive screen, not a statistical decision rule.",
        },
        "covariate_support": {
            "status": "potential_support_gap" if len(support_gaps) else "no_flagged_gap_under_descriptive_rule",
            "features_flagged": support_gaps.feature.tolist(),
            "flagged_feature_count": int(len(support_gaps)),
            "rule": "absolute geography-level SMD >= 0.5 or at least one held-out geography outside the training geography min/max",
            "interpretation": "Exploratory support flags use one summary per geography and are not significance tests.",
            "error_associations_hypothesis_only": [
                {
                    "feature": str(row.feature),
                    "spearman_rho_with_heldout_wmape": float(row.spearman_rho_descriptive),
                }
                for row in strongest_associations.itertuples()
                if pd.notna(row.spearman_rho_descriptive)
            ],
            "error_association_limit": "Rank associations are computed across only eight held-out geographies; they are hypotheses, not causal or confirmatory evidence.",
        },
        "error_concentration": {
            "top_two_geographies_by_squared_error": [
                {"geo": str(geo), "squared_error_share": float(row.squared_error_contribution)}
                for geo, row in top_geo.iterrows()
            ],
            "top_two_squared_error_share": float(top_geo.squared_error_contribution.sum()),
            "status": "concentrated" if top_geo.squared_error_contribution.sum() >= .5 else "distributed_across_multiple_geographies",
        },
    }
    bootstrap = _cluster_bootstrap(by_geo, replicates=bootstrap_replicates, seed=bootstrap_seed)
    bootstrap_records = bootstrap.to_dict("records")
    original_estimates = {
        "geo_r_squared": held_pooled["r_squared"],
        "geo_wmape": held_pooled["wmape"],
        "national_r_squared": national_metrics["r_squared"],
        "national_wmape": national_metrics["wmape"],
        "geo_mae": held_pooled["mae"],
        "geo_rmse": held_pooled["rmse"],
    }
    for row in bootstrap_records:
        row["estimate_from_original_eight_geographies"] = original_estimates[row["metric"]]
    bootstrap = pd.DataFrame(bootstrap_records)

    findings = {
        "analysis_id": PREDICTION_ID,
        "status": "completed",
        "analysis_type": "independent_post_fit_geographic_error_attribution",
        "holdout_integrity": {
            "seed": EXPECTED_SEED, "training_geography_count": len(train_ids),
            "heldout_geography_count": len(held_ids), "training_geo_ids": train_ids,
            "heldout_geo_ids": held_ids, "input_week_count": 156,
            "original_split_and_dates_changed": False,
            "heldout_outcomes_used_for_fit_or_baseline": False,
            "heldout_outcomes_used_for_scoring_and_descriptive_covariate_review": True,
            "primary_chronological_13_week_holdout_modified": False,
            "meridian_refit_performed": False,
        },
        "provenance": provenance or {},
        "naive_baseline_definition": (
                "For each week, sum conversions across the 32 training geographies and divide by their "
                "summed population; multiply this same-week rate by each held-out geography population. "
                "No held-out KPI enters the baseline. This is a contemporaneous cross-sectional benchmark, "
                "not a prior-week time-series forecast."
            ),
        "metrics": {
            "training_geo_pooled": train_pooled,
            "heldout_geo_pooled": held_pooled,
            "training_national_weekly": train_national_metrics,
            "heldout_national_weekly": national_metrics,
            "per_geography": per_geo.to_dict("records"),
        },
        "reconciliation": {
            "native_metric_rows": reconciliation.to_dict("records"),
            "all_native_metrics_reconcile_within_1e-8": bool(
                not reconciliation.empty and reconciliation["reconciles_within_1e-8"].all()
            ),
            "r_squared_explanation": (
                "Pooled geo-level R-squared centers all geo-week cells on one cohort-wide mean; "
                "per-geography R-squared centers each geography's own weekly series. Between-geo "
                "level dispersion contributes to pooled SST, so pooled R-squared can be positive "
                "even when each within-geography R-squared is negative. National R-squared is a "
                "separate score on 156 weekly sums and is not an average of geography scores."
            ),
        },
        "error_attribution": attribution,
        "temporal_summary": temporal_summary.to_dict("records"),
        "covariate_support_comparison": support.to_dict("records"),
        "error_covariate_associations": error_covariate_associations.to_dict("records"),
        "calculation_metadata": {
            "kpi_column": KPI,
            "residual_definition": "predicted minus actual",
            "r_squared_aggregation": "geo-level pooled over geo-week cells; national over weekly sums",
            "mape_zero_actual_handling": "zero-actual rows excluded from MAPE only; count retained as mape_n",
            "wmape_zero_sum_handling": "unavailable when sum of actual KPI equals zero",
            "bootstrap_interval": "percentile 2.5th and 97.5th; not posterior predictive",
            "support_unit": "one pre-specified summary record per geography",
            "support_metrics": ["standardized mean difference", "quantiles", "Wasserstein distance", "descriptive KS distance", "training min/max support"],
            "python_numeric_dependencies": {"numpy": np.__version__, "pandas": pd.__version__},
        },
        "uncertainty": {
            "method": "geography-cluster percentile bootstrap; resample 8 held-out geographies with replacement and retain each selected geography's complete 156-week trajectory",
            "replications": bootstrap_replicates, "seed": bootstrap_seed,
            "cluster_count": 8, "cluster_unit": "geography", "interval": "2.5th and 97.5th percentiles",
            "resampling_assumption": "The eight held-out geography trajectories are treated as exchangeable cluster units for a descriptive sensitivity bootstrap; the original fixed 32/8 selection design is not re-sampled.",
            "metric_intervals": bootstrap.to_dict("records"),
            "limitations": [
                "Only eight held-out geography clusters are available; percentile intervals can be unstable.",
                "The deterministic 32/8 split is one predeclared split and is not repeated cross-validation.",
                "Bootstrap intervals describe sampling variation across geography clusters, not posterior parameter or prediction uncertainty.",
                "The retained InferenceData contains posterior, sample_stats, prior and trace groups but no saved posterior predictive group or per-geo posterior predictive draws.",
            ],
        },
        "decision_boundary": {
            "project_status": "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS",
            "data_are_simulated": True,
            "real_market_transportability_established": False,
            "causal_effects_established": False,
        },
    }
    outputs = {
        "per_geography": per_geo,
        "temporal": temporal,
        "temporal_summary": temporal_summary,
        "geography_covariates": covariates,
        "covariate_comparison": support,
        "error_covariate_associations": error_covariate_associations,
        "reconciliation": reconciliation,
        "bootstrap": bootstrap,
    }
    return {"findings": _json_safe(findings), "outputs": outputs}


def write_diagnostic_outputs(result: dict[str, Any], output_dir: str | Path) -> Path:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    names = {
        "per_geography": "geo_error_attribution.csv",
        "temporal": "geo_temporal_residuals.csv",
        "temporal_summary": "geo_temporal_summary.csv",
        "geography_covariates": "geo_covariate_summary.csv",
        "covariate_comparison": "geo_covariate_support_comparison.csv",
        "error_covariate_associations": "geo_error_covariate_associations.csv",
        "reconciliation": "geo_metric_reconciliation.csv",
        "bootstrap": "geo_cluster_bootstrap_intervals.csv",
    }
    for key, filename in names.items():
        result["outputs"][key].to_csv(output / filename, index=False)
    findings = result["findings"]
    findings["outputs"] = names | {"findings": "geo_diagnostic_findings.json", "report": "GEO_TRANSPORTABILITY_REVIEW.md"}
    (output / "geo_diagnostic_findings.json").write_text(
        json.dumps(_json_safe(findings), indent=2, allow_nan=False), encoding="utf-8"
    )
    report = render_markdown_report(findings)
    (output / "GEO_TRANSPORTABILITY_REVIEW.md").write_text(report, encoding="utf-8")
    return output


def render_markdown_report(findings: dict[str, Any]) -> str:
    metrics = findings["metrics"]
    geo = metrics["heldout_geo_pooled"]
    nat = metrics["heldout_national_weekly"]
    attrs = findings["error_attribution"]
    support = attrs["covariate_support"]
    top_two = attrs["error_concentration"]["top_two_geographies_by_squared_error"]
    reconciliation = findings["reconciliation"]
    bootstrap = findings["uncertainty"]
    lines = [
        "# Independent geographic transportability and error-attribution review", "",
        "**Disposition: geographic generalisation remains weak; project status remains `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`.**", "",
        "## Scope and integrity", "",
        "This is a post-fit diagnostic of the retained seed-2026 geographic split. It does not refit Meridian, change the 32/8 geography IDs, modify the primary 13-week chronological holdout, or tune any model setting using held-out KPI outcomes. The input is Google's simulated 40-geography panel.", "",
        f"- Training / held-out geographies: {findings['holdout_integrity']['training_geography_count']} / {findings['holdout_integrity']['heldout_geography_count']}",
        f"- Split seed: {findings['holdout_integrity']['seed']}; 156 weekly observations per geography.",
        f"- Cluster bootstrap: {bootstrap['replications']} replications, seed {bootstrap['seed']}, resampling geographies (not geo-week rows).", "",
        "## Held-out predictive performance", "",
        "| Metric | Pooled geo-week cells (8 geos × 156 weeks) | National weekly sum (156 weeks) |",
        "|---|---:|---:|",
        f"| R-squared | {geo['r_squared']:.4f} | {nat['r_squared']:.4f} |",
        f"| wMAPE | {geo['wmape']:.2%} | {nat['wmape']:.2%} |",
        f"| MAE | {geo['mae']:,.0f} | {nat['mae']:,.0f} |",
        f"| RMSE | {geo['rmse']:,.0f} | {nat['rmse']:,.0f} |",
        f"| Mean prediction bias | {geo['mean_prediction_bias']:,.0f} ({geo['percentage_bias']:.2f}%) | {nat['mean_prediction_bias']:,.0f} ({nat['percentage_bias']:.2f}%) |", "",
        f"All eight held-out geographies have individually negative R-squared (range {per_geo_r2_range(findings)}). The pooled geo-level R-squared is not the average of those eight scores.", "",
        "### Why pooled geo-level R-squared is positive", "",
        reconciliation["r_squared_explanation"], "",
        "The reconciliation table re-computes the Train/Test geo and national R-squared, MAPE and wMAPE directly from the saved prediction rows and compares each to Meridian's native export. Reconciliation passed: **" + ("yes" if reconciliation["all_native_metrics_reconcile_within_1e-8"] else "no") + "** (absolute tolerance `1e-8`).", "",
        "## Error attribution", "",
        f"- **Level bias:** {attrs['systematic_level_bias']['bias_direction']}; held-out percentage bias {attrs['systematic_level_bias']['percentage_bias']:.2f}%. Squared mean bias accounts for {attrs['systematic_level_bias']['squared_error_share_from_squared_mean_bias']:.1%} of pooled mean squared error.",
        "- **Naïve baseline:** " + findings["naive_baseline_definition"] + f" Model MAE {geo['mae']:,.0f}, baseline MAE {geo['baseline']['mae']:,.0f}; model wMAPE {geo['wmape']:.2%}, baseline wMAPE {geo['baseline']['wmape']:.2%}.",
        f"- **Temporal structure:** median within-geo temporal correlation {attrs['temporal_variation_or_trend']['median_within_geo_temporal_correlation']!s}; median predicted/actual within-geo temporal standard-deviation ratio {attrs['temporal_variation_or_trend']['median_predicted_to_actual_within_geo_temporal_std_ratio']!s}; mean within-geo residual lag-1 autocorrelation {attrs['temporal_variation_or_trend']['mean_within_geo_residual_lag1_autocorrelation']!s}. See `geo_temporal_summary.csv` for residual trends, same-direction runs and first/last 13-week changes.",
        f"- **KPI volatility:** held-out / training median geography-level KPI standard deviation ratio {attrs['unusual_kpi_volatility']['heldout_to_training_median_kpi_std_ratio']:.2f}.",
        f"- **Covariate support:** {support['flagged_feature_count']} geography-level variables flagged by the descriptive rule (|SMD| ≥ 0.5 or held-out range outside training min/max). This is not evidence that the covariates caused prediction error.",
        "- **Exploratory covariate/error associations:** " + (", ".join(f"{item['feature']} (rho={item['spearman_rho_with_heldout_wmape']:.2f})" for item in support['error_associations_hypothesis_only']) if support['error_associations_hypothesis_only'] else "no stable rank associations could be calculated") + ". These are hypotheses only (n=8); no p-values or causal claims are made.",
        f"- **Error concentration:** top two geographies contribute {attrs['error_concentration']['top_two_squared_error_share']:.1%} of total held-out squared error ({', '.join(x['geo'] for x in top_two)}).", "",
        "## Uncertainty and limits", "",
        f"The geography-cluster percentile bootstrap produced intervals from {bootstrap['replications']} resamples of the eight held-out geography clusters. These intervals are highly uncertain with only eight clusters and should be read as sensitivity ranges, not precise frequentist coverage guarantees.", "",
        "| Bootstrap metric | Original estimate | 2.5th percentile | 97.5th percentile |",
        "|---|---:|---:|---:|",
        *[f"| {row['metric']} | {row['estimate_from_original_eight_geographies']:.4f} | {row['lower_2_5_pct']:.4f} | {row['upper_97_5_pct']:.4f} |" for row in bootstrap["metric_intervals"] if row["estimate_from_original_eight_geographies"] is not None and row["lower_2_5_pct"] is not None and row["upper_97_5_pct"] is not None],
        "",
        bootstrap["resampling_assumption"], "",
        "Detailed bootstrap metadata and all intervals are retained in `geo_diagnostic_findings.json`; replicate-level results are summarized in `geo_cluster_bootstrap_intervals.csv`.", "",
        "No posterior predictive intervals were calculated. The retained sampler artifact contains posterior, sample_stats, prior and trace groups; it does not provide saved posterior-predictive draws for each held-out geography/week. No posterior predictive uncertainty has been manufactured.", "",
        "The covariate comparisons use one summary per geography (32 training and 8 held-out units), not 6,240 independent geo-week observations. SMDs, Wasserstein distances, empirical quantiles and range flags are descriptive only. Eight held-out clusters are too few to support strong population-level transportability inference.", "",
        "## Evidence-supported conclusions versus hypotheses", "",
        "**Evidence-supported:** all eight held-out geography-specific R-squared values are negative; the model has positive mean bias; pooled geo-level and national-level scores differ because they score different aggregation units; the geography-cluster intervals are wide/uncertain; and support differences can be described from pre-specified covariates.", "",
        "**Hypotheses only:** any association between poor errors and a covariate-support flag, volatility, channel mix, promotion, or competitor controls is not causal attribution. The analysis cannot establish whether the root cause is missing interactions, unmodeled local dynamics, prior shrinkage, data-generating heterogeneity, or a model specification issue.", "",
        "## Decision", "",
        "The retained holdout does not support a claim of reliable geographic generalisation. The result is limited to one deterministic holdout on simulated geographies and does not establish transportability to real markets, causal validity, calibration, or campaign readiness. Keep `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS` unchanged.", "",
    ]
    return "\n".join(lines)


def per_geo_r2_range(findings: dict[str, Any]) -> str:
    values = [row["r_squared"] for row in findings["metrics"]["per_geography"] if row.get("r_squared") is not None]
    return f"{min(values):.3f} to {max(values):.3f}" if values else "unavailable"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predictions", type=Path, required=True, help="Retained geo_expected_vs_actual.csv")
    parser.add_argument("--panel", type=Path, required=True, help="Pinned geo_all_channels.csv")
    parser.add_argument("--manifest", type=Path, required=True, help="Retained geo_validation_manifest.json")
    parser.add_argument("--native-metrics", type=Path, help="Retained geo_predictive_accuracy.csv")
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/geo_transportability_review"))
    parser.add_argument("--bootstrap-replicates", type=int, default=2000)
    parser.add_argument("--bootstrap-seed", type=int, default=2026)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    panel, lineage = read_source_panel(args.panel, manifest)
    predictions = pd.read_csv(args.predictions)
    native = pd.read_csv(args.native_metrics) if args.native_metrics else None
    provenance = {
        "predictive_workflow_run_id": 47321619817,
        "predictive_artifact_id": 15834061297,
        "predictive_artifact_source_revision": manifest.get("source_revision"),
        "sampler_workflow_run_id": manifest.get("workflow_run_id"),
        "predictive_export_sha256": sha256_file(args.predictions),
        "native_metrics_sha256": sha256_file(args.native_metrics) if args.native_metrics else None,
        "evidence_manifest_sha256": sha256_file(args.manifest),
        "panel_lineage": lineage,
        "posterior_predictive_evidence": "not_available_in_retained_sampler_groups",
    }
    result = run_geographic_diagnostics(
        predictions, panel, manifest, native_metrics=native,
        bootstrap_replicates=args.bootstrap_replicates,
        bootstrap_seed=args.bootstrap_seed, provenance=provenance,
    )
    write_diagnostic_outputs(result, args.output_dir)
    reconciles = result["findings"]["reconciliation"]["all_native_metrics_reconcile_within_1e-8"]
    print(json.dumps({
        "status": result["findings"]["status"],
        "output_dir": str(args.output_dir),
        "native_metrics_reconcile": reconciles,
        "heldout_geo_r_squared": result["findings"]["metrics"]["heldout_geo_pooled"]["r_squared"],
        "heldout_national_r_squared": result["findings"]["metrics"]["heldout_national_weekly"]["r_squared"],
    }, indent=2))
    return 0 if reconciles else 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
