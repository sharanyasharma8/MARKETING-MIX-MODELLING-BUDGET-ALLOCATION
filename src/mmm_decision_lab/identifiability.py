"""Independent paid-media channel identifiability and design diagnostics."""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from mmm_decision_lab.config import (
    CHANNELS,
    GEO_COLUMN,
    MEDIA_COLUMNS,
    REQUIRED_COLUMNS,
    SOURCE_COMMIT,
    SOURCE_GIT_BLOB_SHA1,
    SPEND_COLUMNS,
    TIME_COLUMN,
)
from mmm_decision_lab.provenance import (
    PRIMARY_MODEL_REFERENCE,
    canonical_panel_provenance,
)

SCHEMA_VERSION = "mmm-channel-identifiability.v1"


@dataclass(frozen=True)
class IdentifiabilityCriteria:
    """Review flags, not universal acceptance thresholds."""

    minimum_training_weeks: int = 26
    minimum_geographies: int = 3
    minimum_distinct_observations: int = 30
    review_zero_share: float = 0.20
    severe_zero_share: float = 0.50
    review_pair_correlation: float = 0.80
    severe_pair_correlation: float = 0.90
    review_vif: float = 5.0
    severe_vif: float = 10.0
    review_residual_sd_ratio: float = 0.25
    severe_residual_sd_ratio: float = 0.10


class IdentifiabilityInputError(ValueError):
    """Input error with a stable status code."""

    def __init__(self, status: str, message: str):
        super().__init__(message)
        self.status = status


def _date(value: Any, name: str) -> pd.Timestamp:
    parsed = pd.to_datetime(value, errors="coerce")
    if pd.isna(parsed):
        raise IdentifiabilityInputError("blocked_invalid_manifest", f"Invalid manifest date: {name}.")
    return pd.Timestamp(parsed).normalize()


def _validate_panel(frame: pd.DataFrame) -> pd.DataFrame:
    missing = sorted(set(REQUIRED_COLUMNS) - set(frame.columns))
    if missing:
        raise IdentifiabilityInputError("blocked_invalid_panel", f"Missing panel columns: {missing}.")
    data = frame.copy()
    data[GEO_COLUMN] = data[GEO_COLUMN].astype("string")
    dates = pd.to_datetime(data[TIME_COLUMN], errors="coerce")
    if data[GEO_COLUMN].isna().any() or (data[GEO_COLUMN].str.len() == 0).any() or dates.isna().any():
        raise IdentifiabilityInputError("blocked_invalid_panel", "Geography and weekly time keys must be present.")
    data[TIME_COLUMN] = dates.dt.normalize()
    if data.duplicated([GEO_COLUMN, TIME_COLUMN]).any():
        raise IdentifiabilityInputError("blocked_invalid_panel", "Duplicate geography-week keys found.")
    weeks = pd.DatetimeIndex(sorted(data[TIME_COLUMN].unique()))
    if len(weeks) < 2 or not np.all(np.diff(weeks.values).astype("timedelta64[D]") == np.timedelta64(7, "D")):
        raise IdentifiabilityInputError("blocked_invalid_panel", "Weekly dates must be consecutive seven-day periods.")
    counts = data.groupby(GEO_COLUMN)[TIME_COLUMN].nunique()
    if (counts != len(weeks)).any() or len(data) != len(counts) * len(weeks):
        raise IdentifiabilityInputError("blocked_invalid_panel", "Panel must be balanced at geo-week grain.")
    for col in (*SPEND_COLUMNS, *MEDIA_COLUMNS):
        values = pd.to_numeric(data[col], errors="coerce").to_numpy(dtype=float)
        if not np.isfinite(values).all() or (values < 0).any():
            raise IdentifiabilityInputError("blocked_invalid_panel", f"Invalid non-negative media values in {col}.")
        data[col] = values
    return data.sort_values([GEO_COLUMN, TIME_COLUMN], kind="mergesort").reset_index(drop=True)


def _validate_manifest(
    panel: pd.DataFrame, manifest: Mapping[str, Any]
) -> tuple[pd.Timestamp, pd.Timestamp, pd.Timestamp, pd.Timestamp, list[str]]:
    if (
        manifest.get("dataset_source_commit") != SOURCE_COMMIT
        or manifest.get("dataset_git_blob_sha1") != SOURCE_GIT_BLOB_SHA1
    ):
        raise IdentifiabilityInputError(
            "blocked_provenance_mismatch", "Run manifest source commit/blob does not match the pinned data source."
        )
    model = manifest.get("meridian")
    if not isinstance(model, Mapping):
        raise IdentifiabilityInputError("blocked_invalid_manifest", "Run manifest has no Meridian metadata.")
    names = ("training_start", "training_end", "holdout_start", "holdout_end")
    if any(model.get(name) is None for name in names):
        raise IdentifiabilityInputError("blocked_invalid_manifest", "Run manifest is missing model date boundaries.")
    start, end, holdout_start, holdout_end = (_date(model[name], f"meridian.{name}") for name in names)
    if not start <= end < holdout_start <= holdout_end:
        raise IdentifiabilityInputError("blocked_invalid_manifest", "Training and holdout chronology is invalid.")
    if model.get("holdout_kpi_excluded_from_likelihood") is not True:
        raise IdentifiabilityInputError(
            "blocked_invalid_manifest", "Manifest does not confirm holdout KPI exclusion from likelihood."
        )
    if int(manifest.get("dataset_rows", -1)) != len(panel):
        raise IdentifiabilityInputError("blocked_provenance_mismatch", "Panel row count differs from run manifest.")
    baseline = manifest.get("baseline", {})
    if isinstance(baseline, Mapping) and baseline.get("train_end") is not None:
        if _date(baseline["train_end"], "baseline.train_end") != end:
            raise IdentifiabilityInputError("blocked_invalid_manifest", "Baseline and Meridian training ends differ.")
    profile = manifest.get("data_profile", {})
    if isinstance(profile, Mapping):
        observed = {
            "rows": len(panel),
            "geographies": panel[GEO_COLUMN].nunique(),
            "weeks": panel[TIME_COLUMN].nunique(),
            "start_date": panel[TIME_COLUMN].min().date().isoformat(),
            "end_date": panel[TIME_COLUMN].max().date().isoformat(),
        }
        for key, value in observed.items():
            if profile.get(key) is not None and profile[key] != value:
                raise IdentifiabilityInputError(
                    "blocked_provenance_mismatch", f"Panel {key}={value!r} differs from manifest {profile[key]!r}."
                )
    warnings: list[str] = []
    run_id = manifest.get("workflow_run_id")
    if run_id is not None and int(run_id) == int(PRIMARY_MODEL_REFERENCE["run_id"]):
        expected = {
            "workflow_commit": PRIMARY_MODEL_REFERENCE["commit"],
            "workflow_branch": PRIMARY_MODEL_REFERENCE["branch"],
        }
        for key, value in expected.items():
            if manifest.get(key) != value:
                raise IdentifiabilityInputError(
                    "blocked_provenance_mismatch", f"Primary-run metadata mismatch for {key}."
                )
        if panel[GEO_COLUMN].nunique() != PRIMARY_MODEL_REFERENCE["geography_count"]:
            raise IdentifiabilityInputError("blocked_provenance_mismatch", "Primary-run geography count mismatch.")
        if sorted(panel[GEO_COLUMN].astype(str).unique()) != sorted(PRIMARY_MODEL_REFERENCE["geography_ids"]):
            raise IdentifiabilityInputError("blocked_provenance_mismatch", "Primary-run geography IDs mismatch.")
    if model.get("profile") != "standard" or not model.get("decision_grade_sampling_profile", False):
        warnings.append("Referenced model profile is not marked standard/decision-grade; design diagnostics remain descriptive.")
    return start, end, holdout_start, holdout_end, warnings


def _residualize(values: np.ndarray, geos: np.ndarray, weeks: np.ndarray, scope: str) -> np.ndarray:
    if scope == "pooled":
        return values.astype(float, copy=True)
    data = pd.DataFrame({"value": values, "geo": geos, "week": weeks})
    residual = values.astype(float, copy=True) - data.groupby("geo", sort=False)["value"].transform("mean").to_numpy()
    if scope == "geo_demeaned":
        return residual
    week_mean = pd.DataFrame({"value": residual, "week": weeks}).groupby("week", sort=False)["value"].transform("mean").to_numpy()
    return residual - week_mean + float(np.mean(values))


def _corr(a: np.ndarray, b: np.ndarray) -> float | None:
    if np.std(a) <= 1e-12 or np.std(b) <= 1e-12:
        return None
    value = float(np.corrcoef(a, b)[0, 1])
    return value if np.isfinite(value) else None


def _distribution(values: np.ndarray, geos: np.ndarray, weeks: np.ndarray) -> dict[str, Any]:
    panel = pd.DataFrame({"value": values, "geo": geos, "week": weeks})
    grouped = panel.groupby("geo", sort=False)["value"]
    geo_means = grouped.mean().to_numpy(dtype=float)
    geo_sds = grouped.std(ddof=0).fillna(0).to_numpy(dtype=float)
    residual = _residualize(values, geos, weeks, "geo_week_demeaned")
    sd = float(np.std(values))
    mean = float(np.mean(values))
    weekly = panel.groupby("week", sort=False)["value"].sum().to_numpy(dtype=float)
    top = np.sort(values)[-max(1, int(np.ceil(len(values) * 0.10))):]
    centered = values - mean
    within_variance = float(np.mean(geo_sds**2))
    between_variance = float(np.var(geo_means))
    total_decomposition = within_variance + between_variance
    positive_geo_cv = [s / m for s, m in zip(geo_sds, geo_means, strict=True) if m > 0]
    return {
        "observations": len(values),
        "zero_count": int(np.count_nonzero(values == 0)),
        "zero_pct": float(np.mean(values == 0) * 100),
        "nonzero_pct": float(np.mean(values > 0) * 100),
        "distinct_values": int(pd.Series(values).nunique()),
        "mean": mean,
        "std": sd,
        "coefficient_of_variation": sd / mean if mean > 0 else None,
        "skewness": float(np.mean(centered**3) / sd**3) if sd > 1e-12 else None,
        "top_decile_observation_share": float(top.sum() / values.sum()) if values.sum() > 0 else None,
        "within_geo_temporal_sd_mean": float(np.mean(geo_sds)),
        "within_geo_temporal_cv_mean": float(np.mean(positive_geo_cv)) if positive_geo_cv else None,
        "between_geo_mean_sd": float(np.std(geo_means)),
        "between_geo_mean_cv": float(np.std(geo_means) / np.mean(geo_means)) if np.mean(geo_means) > 0 else None,
        "within_geo_variance_share": float(within_variance / total_decomposition) if total_decomposition > 0 else None,
        "between_geo_variance_share": float(between_variance / total_decomposition) if total_decomposition > 0 else None,
        "two_way_residual_sd_ratio": float(np.std(residual) / sd) if sd > 1e-12 else 0.0,
        "weekly_total_cv": float(np.std(weekly) / np.mean(weekly)) if np.mean(weekly) > 0 else None,
    }


def _design_rows(values: np.ndarray, geos: np.ndarray, weeks: np.ndarray, basis: str, transform: str, scope: str) -> list[dict[str, Any]]:
    adjusted = np.column_stack([
        _residualize(values[:, i], geos, weeks, scope) for i in range(values.shape[1])
    ])
    std = np.std(adjusted, axis=0)
    varying = std > 1e-12
    z = np.zeros_like(adjusted)
    z[:, varying] = (adjusted[:, varying] - adjusted[:, varying].mean(axis=0)) / std[varying]
    singular = np.linalg.svd(z, compute_uv=False)
    tolerance = max(z.shape) * np.finfo(float).eps * max(float(singular[0]), 1.0) * 100
    rank = int(np.linalg.matrix_rank(z, tol=tolerance))
    full_rank = rank == z.shape[1] and bool(varying.all())
    min_sv = float(singular[-1])
    condition = float(singular[0] / min_sv) if full_rank and min_sv > 0 else None
    vifs: list[float | None] = [None] * z.shape[1]
    vif_status = "not_computable_rank_deficient"
    if full_rank:
        try:
            inv = np.linalg.inv((z.T @ z) / len(z))
            vifs = [float(inv[i, i]) for i in range(len(vifs))]
            vif_status = "computed"
        except np.linalg.LinAlgError:
            vif_status = "not_computable_singular_correlation_matrix"
    return [{
        "design": f"{basis}_{transform}_{scope}",
        "basis": basis,
        "transformation": transform,
        "scope": scope,
        "channel": CHANNELS[i],
        "observations": len(z),
        "matrix_rank": rank,
        "full_column_rank": full_rank,
        "largest_singular_value": float(singular[0]),
        "smallest_singular_value": min_sv,
        "condition_number": condition,
        "vif": vifs[i],
        "vif_status": vif_status,
        "standardization": "column z-score after residualization; population SD",
    } for i in range(z.shape[1])]


def _markdown_table(frame: pd.DataFrame, limit: int = 80) -> str:
    if frame.empty:
        return "No rows available."
    view = frame.head(limit)
    headers = list(map(str, view.columns))
    rows = [["" if pd.isna(v) else str(v) for v in row] for row in view.itertuples(index=False, name=None)]
    widths = [max(len(headers[i]), *(len(row[i]) for row in rows)) for i in range(len(headers))]
    lines = [
        "| " + " | ".join(headers[i].ljust(widths[i]) for i in range(len(headers))) + " |",
        "| " + " | ".join("-" * widths[i] for i in range(len(headers))) + " |",
    ]
    lines.extend("| " + " | ".join(row[i].ljust(widths[i]) for i in range(len(headers))) + " |" for row in rows)
    return "\n".join(lines)


def _curve_support(train: pd.DataFrame, curves: pd.DataFrame | None) -> list[dict[str, Any]]:
    if curves is None:
        return []
    if not {"channel", "spend", "metric"}.issubset(curves.columns):
        return [{"status": "unavailable_invalid_response_curve_schema"}]
    rows = []
    for channel, spend_col in zip(CHANNELS, SPEND_COLUMNS, strict=True):
        part = curves[(curves["channel"] == channel) & pd.to_numeric(curves["spend"], errors="coerce").notna()]
        observed = train[spend_col].to_numpy(dtype=float)
        if part.empty:
            rows.append({"channel": channel, "status": "unavailable_channel_curve_missing"})
            continue
        curve_max = float(pd.to_numeric(part["spend"]).max())
        total = float(observed.sum())
        rows.append({
            "channel": channel,
            "status": "compared_aggregate_spend_axis",
            "training_geo_week_spend_min": float(observed.min()),
            "training_geo_week_spend_max": float(observed.max()),
            "training_total_spend": total,
            "response_curve_spend_min": float(pd.to_numeric(part["spend"]).min()),
            "response_curve_spend_max": curve_max,
            "curve_max_to_training_total_ratio": curve_max / total if total else None,
            "curve_max_exceeds_training_total": curve_max > total,
            "interpretation": "Aggregate spend-axis comparison only; not evidence of geo-week support or causal response.",
        })
    return rows


def run_identifiability_assessment(
    panel: pd.DataFrame,
    model_run_manifest: Mapping[str, Any],
    output_dir: str | Path,
    *,
    response_curves: pd.DataFrame | None = None,
    criteria: IdentifiabilityCriteria | None = None,
) -> dict[str, Any]:
    """Assess paid-media input support; write JSON, CSV and Markdown outputs."""
    policy = criteria or IdentifiabilityCriteria()
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "status": "blocked_input",
        "errors": [],
        "warnings": [],
        "criteria": asdict(policy),
    }
    try:
        data = _validate_panel(panel)
        start, end, holdout_start, holdout_end, warnings = _validate_manifest(data, model_run_manifest)
        dates = pd.DatetimeIndex(sorted(data[TIME_COLUMN].unique()))
        if start != dates.min() or end not in dates or holdout_start not in dates or holdout_end != dates.max():
            raise IdentifiabilityInputError("blocked_invalid_manifest", "Manifest date boundaries do not match the panel.")
        train = data[(data[TIME_COLUMN] >= start) & (data[TIME_COLUMN] <= end)].copy()
        train_dates = pd.DatetimeIndex(sorted(train[TIME_COLUMN].unique()))
        geos = train[GEO_COLUMN].astype(str).to_numpy()
        weeks = train[TIME_COLUMN].to_numpy()
        model = model_run_manifest["meridian"]
        if len(train_dates) != int(model.get("training_weeks", len(train_dates))):
            raise IdentifiabilityInputError("blocked_provenance_mismatch", "Training-week count differs from manifest.")
        if len(dates[dates >= holdout_start]) != int(model.get("holdout_weeks", len(dates[dates >= holdout_start]))):
            raise IdentifiabilityInputError("blocked_provenance_mismatch", "Holdout-week count differs from manifest.")
        if len(train_dates) < policy.minimum_training_weeks or train[GEO_COLUMN].nunique() < policy.minimum_geographies:
            raise IdentifiabilityInputError("insufficient_observations", "Training panel is below the configured geo/week minimum.")
        if len(train) != len(train_dates) * train[GEO_COLUMN].nunique():
            raise IdentifiabilityInputError("blocked_invalid_panel", "Training window is not a balanced geo-week panel.")

        fingerprint = canonical_panel_provenance(data)
        archived_hash = PRIMARY_MODEL_REFERENCE.get("canonical_panel_sha256")
        hash_comparison = "archived_reference_hash_unavailable" if archived_hash is None else (
            "matched" if archived_hash == fingerprint["canonical_panel_sha256"] else "mismatch"
        )
        if hash_comparison == "mismatch":
            raise IdentifiabilityInputError("blocked_provenance_mismatch", "Canonical panel fingerprint differs from archived primary run.")

        channel_rows = []
        media = train[[*SPEND_COLUMNS, *MEDIA_COLUMNS]]
        for channel, spend_col, impression_col in zip(CHANNELS, SPEND_COLUMNS, MEDIA_COLUMNS, strict=True):
            spend = _distribution(media[spend_col].to_numpy(float), geos, weeks)
            exposure = _distribution(media[impression_col].to_numpy(float), geos, weeks)
            channel_rows.append({
                "channel": channel,
                **{f"spend_{key}": value for key, value in spend.items()},
                **{f"impressions_{key}": value for key, value in exposure.items()},
            })
        channels = pd.DataFrame(channel_rows)

        correlations = []
        pairs = []
        designs = []
        scopes = ("pooled", "geo_demeaned", "geo_week_demeaned")
        for basis, cols in (("spend", SPEND_COLUMNS), ("impressions", MEDIA_COLUMNS)):
            raw = media[list(cols)].to_numpy(float)
            for transformation, values in (("level", raw), ("log1p", np.log1p(raw))):
                for scope in scopes:
                    adjusted = np.column_stack([_residualize(values[:, i], geos, weeks, scope) for i in range(5)])
                    corr = np.eye(5)
                    for i in range(5):
                        for j in range(i + 1, 5):
                            value = _corr(adjusted[:, i], adjusted[:, j])
                            corr[i, j] = np.nan if value is None else value
                            corr[j, i] = corr[i, j]
                            pairs.append({
                                "basis": basis, "transformation": transformation, "scope": scope,
                                "channel_a": CHANNELS[i], "channel_b": CHANNELS[j],
                                "correlation": None if not np.isfinite(corr[i, j]) else float(corr[i, j]),
                            })
                    for i, channel in enumerate(CHANNELS):
                        correlations.append({
                            "basis": basis, "transformation": transformation, "scope": scope,
                            "channel": channel,
                            **{CHANNELS[j]: (None if not np.isfinite(corr[i, j]) else float(corr[i, j])) for j in range(5)},
                        })
                    designs.extend(_design_rows(values, geos, weeks, basis, transformation, scope))

        pairs_frame = pd.DataFrame(pairs)
        designs_frame = pd.DataFrame(designs)
        exposure_pairs = pairs_frame[
            (pairs_frame["basis"] == "impressions")
            & (pairs_frame["transformation"] == "log1p")
            & (pairs_frame["scope"].isin(["geo_demeaned", "geo_week_demeaned"]))
        ]
        twfe = designs_frame[designs_frame["design"] == "impressions_log1p_geo_week_demeaned"].set_index("channel")
        for idx, row in channels.iterrows():
            subset = exposure_pairs[
                exposure_pairs["channel_a"].eq(row["channel"]) | exposure_pairs["channel_b"].eq(row["channel"])
            ]["correlation"].dropna().astype(float)
            max_pair = float(subset.abs().max()) if not subset.empty else None
            vif = twfe.loc[row["channel"], "vif"]
            ratio = row["impressions_two_way_residual_sd_ratio"]
            flags = []
            severe = False
            review = False
            if row["impressions_zero_pct"] >= policy.severe_zero_share * 100:
                flags.append("high_zero_exposure_frequency")
                severe = True
            elif row["impressions_zero_pct"] >= policy.review_zero_share * 100:
                flags.append("elevated_zero_exposure_frequency")
                review = True
            if row["impressions_distinct_values"] < policy.minimum_distinct_observations:
                flags.append("few_distinct_exposure_values")
                severe = True
            if ratio < policy.severe_residual_sd_ratio:
                flags.append("very_low_variation_after_geo_and_week_effects")
                severe = True
            elif ratio < policy.review_residual_sd_ratio:
                flags.append("limited_variation_after_geo_and_week_effects")
                review = True
            if max_pair is not None and max_pair >= policy.severe_pair_correlation:
                flags.append("near_collinear_with_another_channel")
                severe = True
            elif max_pair is not None and max_pair >= policy.review_pair_correlation:
                flags.append("substantial_channel_co_movement")
                review = True
            if pd.notna(vif) and float(vif) >= policy.severe_vif:
                flags.append("high_vif_in_two_way_fe_media_design")
                severe = True
            elif pd.notna(vif) and float(vif) >= policy.review_vif:
                flags.append("elevated_vif_in_two_way_fe_media_design")
                review = True
            channels.loc[idx, "max_abs_adjusted_impression_pair_corr"] = max_pair
            channels.loc[idx, "impressions_two_way_fe_vif"] = vif
            channels.loc[idx, "support_classification"] = (
                "limited_independent_support" if severe else "review_required" if review else "relatively_stronger_support"
            )
            channels.loc[idx, "support_flags"] = ";".join(flags)

        curve_rows = _curve_support(train, response_curves)
        warnings.extend([
            "Spend and impressions are reported separately; Meridian uses impressions as paid-media regressors.",
            "Correlation and VIF diagnose co-movement, not causal confounding.",
            "The two-way fixed-effect residualization is descriptive and relies on a balanced panel.",
            "Thresholds are review conventions, not universal identifiability laws.",
        ])
        if hash_comparison == "archived_reference_hash_unavailable":
            warnings.append("The archived primary manifest has no canonical panel SHA-256; the current fingerprint is reported without claiming a historical hash match.")

        result.update({
            "status": "review_required" if channels["support_classification"].ne("relatively_stronger_support").any() else "completed_with_no_threshold_flags",
            "warnings": warnings,
            "provenance": {
                "source_repository": fingerprint["source_repository"],
                "source_commit": fingerprint["source_commit"],
                "source_git_blob_sha1": fingerprint["source_git_blob_sha1"],
                "canonical_panel_sha256": fingerprint["canonical_panel_sha256"],
                "canonical_hash_comparison": hash_comparison,
                "fingerprint_version": fingerprint["fingerprint_version"],
                "workflow_run_id": model_run_manifest.get("workflow_run_id"),
                "workflow_run_url": model_run_manifest.get("workflow_run_url"),
                "workflow_branch": model_run_manifest.get("workflow_branch"),
                "workflow_commit": model_run_manifest.get("workflow_commit"),
                "workflow_artifact_id": model_run_manifest.get("workflow_artifact_id"),
                "workflow_artifact_sha256": model_run_manifest.get("workflow_artifact_sha256"),
                "dataset_rows": len(data),
                "panel_dimensions": {
                    "rows": len(data), "geographies": data[GEO_COLUMN].nunique(), "weeks": len(dates),
                },
                "geography_ids": sorted(data[GEO_COLUMN].astype(str).unique()),
            },
            "model_run": {
                "profile": model.get("profile"),
                "decision_grade_sampling_profile": model.get("decision_grade_sampling_profile"),
                "training_start": start.date().isoformat(),
                "training_end": end.date().isoformat(),
                "holdout_start": holdout_start.date().isoformat(),
                "holdout_end": holdout_end.date().isoformat(),
            },
            "scope": {
                "training_start": start.date().isoformat(),
                "training_end": end.date().isoformat(),
                "holdout_start": holdout_start.date().isoformat(),
                "holdout_end": holdout_end.date().isoformat(),
                "training_rows": len(train),
                "training_weeks": len(train_dates),
                "holdout_rows_excluded": len(data) - len(train),
                "geographies": train[GEO_COLUMN].nunique(),
                "holdout_kpi_used": False,
                "holdout_media_used": False,
                "kpi_used_in_diagnostics": False,
            },
            "channel_support_summary": channels[["channel", "support_classification", "support_flags"]].to_dict("records"),
            "response_curve_support": curve_rows,
        })

        channels.to_csv(output / "channel_identifiability.csv", index=False)
        pd.DataFrame(correlations).to_csv(output / "channel_correlation_matrix.csv", index=False)
        designs_frame.to_csv(output / "media_design_diagnostics.csv", index=False)
        if curve_rows:
            pd.DataFrame(curve_rows).to_csv(output / "response_curve_support.csv", index=False)

        limited = channels.loc[channels["support_classification"] == "limited_independent_support", "channel"].tolist()
        review = channels.loc[channels["support_classification"] == "review_required", "channel"].tolist()
        top = exposure_pairs.copy()
        top["abs_corr"] = pd.to_numeric(top["correlation"], errors="coerce").abs()
        top = top.sort_values("abs_corr", ascending=False).head(3)
        findings = (
            f"Limited independent support flagged: {', '.join(limited)}."
            if limited else f"Review required for: {', '.join(review)}."
            if review else "No configured channel support flag was triggered."
        )
        lines = [
            "# Channel identifiability review", "",
            f"**Status:** {result['status']}", "",
            findings,
            "Largest adjusted impression-pair correlations: " + (
                "; ".join(f"{r.channel_a}–{r.channel_b} ({r.scope}, r={r.correlation:.3f})" for r in top.itertuples())
                if not top.empty else "not available"
            ) + ".",
            "",
            f"Training scope: {len(train):,} geo-weeks, {train[GEO_COLUMN].nunique()} geographies, "
            f"{len(train_dates)} weeks, {start.date()} through {end.date()}.",
            f"Reserved holdout excluded: {holdout_start.date()} through {holdout_end.date()}.",
            "",
            "## Channel variation", "",
            _markdown_table(channels.round(3)), "",
            "## Channel co-movement", "",
            "Correlations use level and log1p spend/impressions, pooled, geography-demeaned, and "
            "geography-plus-calendar-week-demeaned. They are descriptive, not proof of causal confounding.",
            _markdown_table(pairs_frame.round(3), limit=120), "",
            "## Multicollinearity", "",
            "Each design has five channels. Matrices are optionally residualized against geography means "
            "and calendar-week means, then z-standardized using population SD. Both level and log1p scaling "
            "are reported. VIF is computed only for full-column-rank designs; singular matrices have null VIF.",
            _markdown_table(designs_frame.round(3), limit=180), "",
            "## Response-curve range", "",
            "The aggregate response-curve spend axis is compared with cumulative training-period spend. "
            "This does not establish support for every geo-week media value or a causal response.",
            _markdown_table(pd.DataFrame(curve_rows).round(3)), "",
            "## Interpretation and implications", "",
            "Observed variation, correlation, rank, condition number and VIF indicate whether separate "
            "channel effects may be difficult to distinguish. They cannot establish that a channel has "
            "zero effect or that any causal effect is identified. A credible channel ranking and individual "
            "ROI/mROI comparison require posterior uncertainty, prior sensitivity and preferably independent "
            "experimental variation.",
            "",
            "Capture geo-week channel spend, impressions, reach/frequency, planned versus delivered media "
            "and explicit reasons for zero delivery. Design independent channel pulses or staggered geo "
            "activation where practical. Further model fitting to unchanged co-moving inputs does not add "
            "independent information.",
            "",
            "## Thresholds and caveats", "",
            "Default review flags: zero exposure ≥20% (severe ≥50%); adjusted absolute pair correlation "
            "≥0.80 (severe ≥0.90); VIF ≥5 (severe ≥10); two-way residual SD ratio <0.25 (severe <0.10); "
            "fewer than 30 distinct exposure values. These are configurable investigation conventions, "
            "not universal acceptance rules. No single scalar identifiability score is used.",
            "",
            "This assessment uses Google's simulated Meridian dataset. It is not real advertiser evidence "
            "and is not a causal or business-effectiveness claim.",
        ]
        (output / "identifiability_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    except IdentifiabilityInputError as exc:
        result["status"] = exc.status
        result["errors"].append(str(exc))
        for name, cols in {
            "channel_identifiability.csv": ["channel", "support_classification", "support_flags"],
            "channel_correlation_matrix.csv": ["basis", "transformation", "scope", "channel", *CHANNELS],
            "media_design_diagnostics.csv": ["design", "basis", "transformation", "scope", "channel", "matrix_rank", "vif"],
        }.items():
            pd.DataFrame(columns=cols).to_csv(output / name, index=False)
        (output / "identifiability_report.md").write_text(
            f"# Channel identifiability review\n\nStatus: {exc.status}\n\nInput rejected: {exc}\n",
            encoding="utf-8",
        )
    except (KeyError, TypeError, ValueError, np.linalg.LinAlgError) as exc:
        result["status"] = "blocked_invalid_input"
        result["errors"].append(str(exc))
        (output / "identifiability_report.md").write_text(
            f"# Channel identifiability review\n\nStatus: blocked_invalid_input\n\n{exc}\n",
            encoding="utf-8",
        )
    (output / "identifiability_assessment.json").write_text(
        json.dumps(result, indent=2, sort_keys=True, allow_nan=False, default=str) + "\n",
        encoding="utf-8",
    )
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/raw/geo_all_channels.csv"))
    parser.add_argument("--parquet-cache", type=Path, default=Path("data/processed/meridian_panel.parquet"))
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--response-curves", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=Path("artifacts/identifiability"))
    parser.add_argument("--force-data", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    from mmm_decision_lab.data import download_dataset, load_dataset

    if not args.data.exists() or args.force_data:
        download_dataset(args.data, force=args.force_data)
    panel = load_dataset(args.data, parquet_cache=args.parquet_cache)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    curves = pd.read_csv(args.response_curves) if args.response_curves else None
    result = run_identifiability_assessment(panel, manifest, args.output, response_curves=curves)
    print(json.dumps({"status": result["status"], "errors": result["errors"]}, indent=2))
    return 0 if not result["status"].startswith("blocked_") else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
