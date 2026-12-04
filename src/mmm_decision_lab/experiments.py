"""Validation and explicit calibration of incrementality experiment evidence.

This module deliberately does not mutate or fit an existing Meridian model.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

REQUIRED_COLUMNS = (
    "experiment_id",
    "channel_name",
    "point_estimate",
    "standard_error",
    "kpi_type",
    "total_experiment_spend",
    "experiment_start_date",
    "experiment_end_date",
    "counterfactual_definition",
    "experiment_source",
    "design_metadata",
)

VALID_KPI_TYPES = {"revenue": "revenue", "non-revenue": "non_revenue", "non_revenue": "non_revenue"}
VALID_COUNTERFACTUAL_TYPES = {"zero_spend", "non_zero_spend", "unknown"}
VALID_MEDIA_GRANULARITIES = {"channel", "tactic", "campaign", "multi_channel", "unknown"}
VALID_POPULATION_COMPARABILITY = {
    "comparable",
    "partially_comparable",
    "not_comparable",
    "unknown",
}

RECENCY_HALF_LIFE_WEEKS = 52


@dataclass(frozen=True)
class ExperimentReadiness:
    """Machine-readable validation and relevance result for experiment evidence."""

    status: str
    experiment_count: int
    ready_for_calibration: bool
    audit: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    summary: dict[str, Any] = field(default_factory=dict)
    _validated_experiments: pd.DataFrame = field(
        default_factory=pd.DataFrame, repr=False, compare=False
    )

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe readiness record without internal DataFrame state."""
        return _json_safe(
            {
                "status": self.status,
                "experiment_count": self.experiment_count,
                "ready_for_calibration": self.ready_for_calibration,
                "summary": self.summary,
                "experiments": list(self.audit),
            }
        )


@dataclass(frozen=True)
class CalibrationBuildResult:
    """Calibrated Meridian prior distributions plus their evidence audit.

    The returned priors are not applied to a model. A caller must separately
    review and deliberately pass them into a model specification.
    """

    readiness: ExperimentReadiness
    calibrated_priors: Any | None = None
    reviewed_experiment_ids: tuple[str, ...] = ()

    @property
    def status(self) -> str:
        """Expose the readiness status or the completed build status."""
        if self.calibrated_priors is not None:
            return "CALIBRATED_PRIORS_BUILT"
        return self.readiness.status


def load_experiment_evidence(
    source: pd.DataFrame | str | Path | None,
) -> pd.DataFrame:
    """Load experiment evidence from a DataFrame or CSV path.

    No project data files are created or modified. The returned DataFrame is a
    copy; callers retain ownership of their input object.
    """
    if source is None:
        return pd.DataFrame(columns=REQUIRED_COLUMNS)
    if isinstance(source, pd.DataFrame):
        return source.copy(deep=True)
    if isinstance(source, (str, Path)):
        path = Path(source)
        if not path.is_file():
            raise FileNotFoundError(f"Experiment evidence CSV not found: {path}")
        return pd.read_csv(path)
    raise TypeError("source must be a pandas DataFrame, CSV path, or None")


def _is_missing(value: Any) -> bool:
    if value is None or value is pd.NA:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (float, np.floating)):
        return math.isnan(float(value))
    return False


def _as_number(value: Any, field_name: str) -> float:
    if isinstance(value, (bool, np.bool_)) or _is_missing(value):
        raise ValueError(f"{field_name} must be a finite number")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be a finite number") from exc
    if not math.isfinite(number):
        raise ValueError(f"{field_name} must be a finite number")
    return number


def _parse_date(value: Any, field_name: str) -> pd.Timestamp:
    parsed = pd.to_datetime(value, errors="coerce")
    if pd.isna(parsed):
        raise ValueError(f"{field_name} must be a valid date")
    parsed = pd.Timestamp(parsed)
    if parsed.tzinfo is not None:
        parsed = parsed.tz_convert(None)
    return parsed.normalize()


def _parse_design_metadata(value: Any) -> dict[str, Any]:
    if _is_missing(value):
        return {}
    if isinstance(value, Mapping):
        return dict(value)
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError("design_metadata must contain a JSON object") from exc
        if not isinstance(parsed, dict):
            raise ValueError("design_metadata must contain a JSON object")
        return parsed
    raise ValueError("design_metadata must be a mapping or JSON object string")


def _normalise_bool(value: Any) -> bool | None:
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "yes", "1"}:
            return True
        if normalized in {"false", "no", "0"}:
            return False
    return None


def _channel_names(input_data: Any) -> list[str]:
    channels = getattr(input_data, "media_channel", None)
    if channels is None:
        return []
    return [str(value) for value in channels.values.tolist()]


def _channel_spend(input_data: Any, channel_names: list[str]) -> dict[str, float]:
    aggregate = input_data.aggregate_media_spend()
    if aggregate is None:
        return {}
    return {
        channel: float(spend)
        for channel, spend in zip(channel_names, np.asarray(aggregate).tolist(), strict=True)
    }


def _input_dates(input_data: Any) -> tuple[pd.Timestamp, pd.Timestamp, int]:
    dates = input_data.time_coordinates.all_dates
    if not dates:
        raise ValueError("Meridian InputData must contain time coordinates")
    start = pd.Timestamp(dates[0]).normalize()
    end = pd.Timestamp(dates[-1]).normalize()
    interval_days = int(input_data.time_coordinates.interval_days)
    if interval_days <= 0:
        raise ValueError("Meridian time interval must be positive")
    return start, end, interval_days


def _add_review(audit: dict[str, Any], code: str, message: str) -> None:
    audit["review_requirements"].append({"code": code, "message": message})


def _add_blocker(audit: dict[str, Any], code: str, message: str) -> None:
    audit["blocking_issues"].append({"code": code, "message": message})


def _assess_relevance(
    row: pd.Series,
    design: dict[str, Any],
    audit: dict[str, Any],
    *,
    start_date: pd.Timestamp,
    end_date: pd.Timestamp,
    model_geos: set[str],
    model_start: pd.Timestamp,
    model_end: pd.Timestamp,
    interval_days: int,
    max_lag: int,
) -> None:
    """Record experiment scope and time comparability without inventing metadata."""
    duration_days = int((end_date - start_date).days + interval_days)
    duration_periods = duration_days / interval_days
    recency_days = int((model_end - end_date).days)
    audit["relevance"] = {
        "mmm_start_date": model_start.date().isoformat(),
        "mmm_end_date": model_end.date().isoformat(),
        "recency_days_from_mmm_end": recency_days,
        "recency_weeks_from_mmm_end": round(recency_days / 7.0, 3),
        "recency_half_life_weeks": RECENCY_HALF_LIFE_WEEKS,
        "duration_days": duration_days,
        "duration_model_periods": round(duration_periods, 3),
        "mmm_period_interval_days": interval_days,
        "max_lag_periods": max_lag,
        "duration_covers_max_lag_window": duration_periods >= (max_lag + 1),
        "media_granularity": None,
        "channel_isolated": None,
        "geographic_comparability": None,
        "population_comparability": None,
        "counterfactual_type": None,
        "experiment_geo_count": None,
        "model_geo_count": len(model_geos),
        "experiment_geo_coverage": None,
    }

    if recency_days < 0:
        _add_blocker(
            audit,
            "EXPERIMENT_AFTER_MMM_WINDOW",
            "The experiment ends after the final date in the supplied Meridian data.",
        )
    elif recency_days > RECENCY_HALF_LIFE_WEEKS * 7:
        _add_review(
            audit,
            "EXPERIMENT_OLDER_THAN_52_WEEKS",
            "Meridian applies a 52-week recency half-life; review whether this result remains relevant.",
        )

    if duration_periods < (max_lag + 1):
        _add_review(
            audit,
            "EXPERIMENT_SHORTER_THAN_MAX_LAG_WINDOW",
            "Experiment duration is shorter than the MMM max-lag window; review carryover coverage. Meridian will still apply its own duration adjustment.",
        )

    if not design:
        _add_review(
            audit,
            "DESIGN_METADATA_MISSING",
            "Provide the experiment design metadata required to assess channel, geography, population and counterfactual comparability.",
        )
    counterfactual_type = str(design.get("counterfactual_type", "unknown")).strip().lower()
    audit["relevance"]["counterfactual_type"] = counterfactual_type
    if counterfactual_type == "non_zero_spend":
        _add_blocker(
            audit,
            "NON_ZERO_SPEND_COUNTERFACTUAL",
            "A non-zero-spend counterfactual estimates marginal lift and is incompatible with the MMM zero-spend counterfactual.",
        )
    elif counterfactual_type == "unknown":
        _add_review(
            audit,
            "COUNTERFACTUAL_TYPE_MISSING",
            "Confirm whether the experiment estimates average lift against zero spend or marginal lift against a non-zero spend baseline.",
        )
        _add_blocker(
            audit,
            "COUNTERFACTUAL_TYPE_UNCONFIRMED",
            "Calibration is blocked until the experiment's counterfactual type is explicitly confirmed.",
        )
    elif counterfactual_type != "zero_spend":
        _add_review(
            audit,
            "COUNTERFACTUAL_TYPE_INVALID",
            f"Unsupported counterfactual_type value: {counterfactual_type}.",
        )
        _add_blocker(
            audit,
            "COUNTERFACTUAL_TYPE_INVALID",
            "Use zero_spend, non_zero_spend, or unknown for counterfactual_type.",
        )
    if _is_missing(row.get("counterfactual_definition")):
        _add_review(
            audit,
            "COUNTERFACTUAL_DEFINITION_MISSING",
            "Record the experiment's counterfactual definition in plain language.",
        )
        _add_blocker(
            audit,
            "COUNTERFACTUAL_DEFINITION_MISSING",
            "Calibration is blocked until the counterfactual definition is recorded.",
        )

    source = row.get("experiment_source")
    if _is_missing(source):
        _add_review(
            audit,
            "EXPERIMENT_SOURCE_MISSING",
            "Record a traceable experiment source (for example, an experiment report identifier or repository URL).",
        )
        _add_blocker(
            audit,
            "EXPERIMENT_SOURCE_MISSING",
            "Calibration is blocked until a traceable experiment source is recorded.",
        )

    media_granularity = str(design.get("media_granularity", "unknown")).strip().lower()
    if media_granularity not in VALID_MEDIA_GRANULARITIES:
        _add_blocker(
            audit,
            "MEDIA_GRANULARITY_INVALID",
            f"Unsupported media_granularity value: {media_granularity}.",
        )
    audit["relevance"]["media_granularity"] = media_granularity
    if media_granularity == "unknown":
        _add_review(
            audit,
            "MEDIA_GRANULARITY_MISSING",
            "Identify whether the experiment measured the complete channel, a tactic, or a campaign.",
        )
        _add_blocker(
            audit,
            "MEDIA_GRANULARITY_MISSING",
            "Calibration is blocked until media granularity is identified.",
        )
    elif media_granularity in {"tactic", "campaign"}:
        _add_review(
            audit,
            "MEDIA_GRANULARITY_NARROWER_THAN_CHANNEL",
            "The experiment covers less than the full modeled channel; review channel-level transportability and spend scale.",
        )
    elif media_granularity == "multi_channel":
        _add_blocker(
            audit,
            "MULTI_CHANNEL_EXPERIMENT",
            "A combined multi-channel experiment cannot be assigned to one channel-specific ROI prior.",
        )

    isolated = _normalise_bool(design.get("channel_isolated"))
    audit["relevance"]["channel_isolated"] = isolated
    if isolated is None:
        _add_review(
            audit,
            "CHANNEL_ISOLATION_MISSING",
            "State explicitly whether the experiment isolates this channel from other media changes.",
        )
        _add_blocker(
            audit,
            "CHANNEL_ISOLATION_MISSING",
            "Calibration is blocked until channel isolation is explicitly assessed.",
        )
    elif not isolated:
        _add_blocker(
            audit,
            "CHANNEL_NOT_ISOLATED",
            "The experiment does not isolate the named channel; it cannot safely calibrate that channel alone.",
        )

    experiment_geos = design.get("experiment_geos")
    geographic_comparability = str(
        design.get("geographic_comparability", "unknown")
    ).strip().lower()
    if experiment_geos is not None:
        if not isinstance(experiment_geos, (list, tuple)) or not experiment_geos:
            _add_blocker(
                audit,
                "EXPERIMENT_GEOS_INVALID",
                "experiment_geos must be a non-empty list of geography identifiers.",
            )
            geo_set: set[str] = set()
        else:
            geo_set = {str(geo) for geo in experiment_geos}
        if geo_set:
            outside = geo_set - model_geos
            if outside:
                geographic_comparability = "different_geographies"
            elif geo_set == model_geos:
                geographic_comparability = "same_model_geographies"
            else:
                geographic_comparability = "subset_of_model_geographies"
            audit["relevance"]["experiment_geo_count"] = len(geo_set)
            audit["relevance"]["experiment_geo_coverage"] = round(
                len(geo_set & model_geos) / len(model_geos), 4
            )
    audit["relevance"]["geographic_comparability"] = geographic_comparability
    if geographic_comparability == "unknown":
        _add_review(
            audit,
            "GEOGRAPHIC_COMPARABILITY_MISSING",
            "Provide experiment_geos or explicitly classify geographic comparability.",
        )
        _add_blocker(
            audit,
            "GEOGRAPHIC_COMPARABILITY_MISSING",
            "Calibration is blocked until experiment geography is comparable and documented.",
        )
    elif geographic_comparability == "subset_of_model_geographies":
        _add_review(
            audit,
            "EXPERIMENT_COVERS_SUBSET_OF_MODEL_GEOGRAPHIES",
            "The experiment covers only part of the modeled geography; review geographic transportability.",
        )
    elif geographic_comparability == "different_geographies":
        _add_blocker(
            audit,
            "EXPERIMENT_GEOGRAPHIES_NOT_COMPARABLE",
            "The experiment includes geographies outside the supplied Meridian panel.",
        )
    elif geographic_comparability != "same_model_geographies":
        _add_blocker(
            audit,
            "GEOGRAPHIC_COMPARABILITY_INVALID",
            f"Unsupported geographic_comparability value: {geographic_comparability}.",
        )

    population_comparability = str(
        design.get("population_comparability", "unknown")
    ).strip().lower()
    audit["relevance"]["population_comparability"] = population_comparability
    if population_comparability == "unknown":
        _add_review(
            audit,
            "POPULATION_COMPARABILITY_MISSING",
            "Describe how the experiment population compares with the MMM target population.",
        )
        _add_blocker(
            audit,
            "POPULATION_COMPARABILITY_MISSING",
            "Calibration is blocked until population comparability is assessed.",
        )
    elif population_comparability == "partially_comparable":
        _add_review(
            audit,
            "POPULATION_PARTIALLY_COMPARABLE",
            "The experiment population only partially represents the MMM target population.",
        )
    elif population_comparability == "not_comparable":
        _add_blocker(
            audit,
            "POPULATION_NOT_COMPARABLE",
            "The experiment population is not comparable with the MMM target population.",
        )
    elif population_comparability != "comparable":
        _add_blocker(
            audit,
            "POPULATION_COMPARABILITY_INVALID",
            f"Unsupported population_comparability value: {population_comparability}.",
        )


def assess_experiment_evidence(
    source: pd.DataFrame | str | Path | None,
    input_data: Any,
    *,
    max_lag: int = 8,
) -> ExperimentReadiness:
    """Validate incrementality experiments and assess relevance to a Meridian panel.

    Core observation errors invalidate an experiment. Missing relevance metadata
    or an incompatible/non-zero-spend estimand prevents calibration and is
    surfaced in the audit; no synthetic evidence is created.
    """
    if isinstance(max_lag, bool) or not isinstance(max_lag, int) or max_lag < 0:
        raise ValueError("max_lag must be a non-negative integer")

    frame = load_experiment_evidence(source)
    if frame.empty:
        return ExperimentReadiness(
            status="NO_EXPERIMENTS_AVAILABLE",
            experiment_count=0,
            ready_for_calibration=False,
            audit=(),
            summary={
                "message": "No incrementality experiment evidence was supplied.",
                "calibration_builder_invoked": False,
                "existing_model_calibrated": False,
            },
        )

    missing_columns = sorted(set(REQUIRED_COLUMNS) - set(frame.columns))
    if missing_columns:
        raise ValueError(f"Experiment evidence is missing required columns: {missing_columns}")

    channels = _channel_names(input_data)
    model_start, model_end, interval_days = _input_dates(input_data)
    model_geos = {str(value) for value in input_data.geo.values.tolist()}
    channel_spend = _channel_spend(input_data, channels)
    model_kpi_type = str(input_data.kpi_type).strip().lower()
    has_revenue_per_kpi = getattr(input_data, "revenue_per_kpi", None) is not None

    audit_rows: list[dict[str, Any]] = []
    normalized_rows: list[dict[str, Any]] = []
    duplicate_ids = set(
        frame["experiment_id"].dropna().astype(str)[
            frame["experiment_id"].dropna().astype(str).duplicated(keep=False)
        ]
    )

    for row_number, row in frame.reset_index(drop=True).iterrows():
        experiment_id = "" if _is_missing(row.get("experiment_id")) else str(row["experiment_id"]).strip()
        audit: dict[str, Any] = {
            "row_number": int(row_number + 1),
            "experiment_id": experiment_id,
            "channel_name": None if _is_missing(row.get("channel_name")) else str(row["channel_name"]).strip(),
            "status": "READY",
            "blocking_issues": [],
            "review_requirements": [],
            "relevance": {},
        }
        normalized: dict[str, Any] = {"experiment_id": experiment_id}
        try:
            if not experiment_id:
                raise ValueError("experiment_id is required")
            if experiment_id in duplicate_ids:
                raise ValueError(f"experiment_id must be unique: {experiment_id}")

            channel_name = audit["channel_name"]
            if not channel_name:
                raise ValueError("channel_name is required")
            if channel_name not in channels:
                raise ValueError(
                    f"channel_name '{channel_name}' is not a paid media channel in the Meridian input"
                )

            point_estimate = _as_number(row["point_estimate"], "point_estimate")
            standard_error = _as_number(row["standard_error"], "standard_error")
            total_spend = _as_number(row["total_experiment_spend"], "total_experiment_spend")
            if standard_error <= 0:
                raise ValueError("standard_error must be positive")
            if total_spend <= 0:
                raise ValueError("total_experiment_spend must be positive")
            if point_estimate + 1.96 * standard_error < 0:
                raise ValueError(
                    "the experiment has statistically significant negative lift "
                    "at the 95% confidence level and is not accepted by Meridian"
                )

            kpi_value = str(row["kpi_type"]).strip().lower()
            if kpi_value not in VALID_KPI_TYPES:
                raise ValueError("kpi_type must be 'revenue' or 'non-revenue'")
            kpi_type = VALID_KPI_TYPES[kpi_value]
            if not has_revenue_per_kpi:
                raise ValueError(
                    "Meridian experiment calibration requires revenue_per_kpi in InputData "
                    "for revenue-scale ROI priors"
                )

            start_date = _parse_date(row["experiment_start_date"], "experiment_start_date")
            end_date = _parse_date(row["experiment_end_date"], "experiment_end_date")
            if start_date > end_date:
                raise ValueError("experiment_start_date must be on or before experiment_end_date")

            design = _parse_design_metadata(row["design_metadata"])
            normalized.update(
                {
                    "channel_name": channel_name,
                    "point_estimate": point_estimate,
                    "standard_error": standard_error,
                    "kpi_type": kpi_type,
                    "total_experiment_spend": total_spend,
                    "experiment_start_date": start_date,
                    "experiment_end_date": end_date,
                }
            )
            audit.update(
                {
                    "point_estimate": point_estimate,
                    "standard_error": standard_error,
                    "kpi_type": kpi_type,
                    "total_experiment_spend": total_spend,
                    "experiment_start_date": start_date.date().isoformat(),
                    "experiment_end_date": end_date.date().isoformat(),
                    "experiment_source": None if _is_missing(row.get("experiment_source")) else str(row["experiment_source"]),
                    "counterfactual_definition": None if _is_missing(row.get("counterfactual_definition")) else str(row["counterfactual_definition"]),
                    "design_metadata": _json_safe(design),
                }
            )

            if channel_name not in channel_spend:
                _add_blocker(
                    audit,
                    "MODEL_CHANNEL_SPEND_MISSING",
                    "The Meridian InputData must include paid-media spend for this channel before experiment calibration.",
                )
            if channel_name in channel_spend and total_spend > channel_spend[channel_name]:
                _add_blocker(
                    audit,
                    "EXPERIMENT_SPEND_EXCEEDS_MODEL_CHANNEL_SPEND",
                    "Experiment spend exceeds the channel's total spend in the supplied Meridian panel.",
                )

            _assess_relevance(
                row,
                design,
                audit,
                start_date=start_date,
                end_date=end_date,
                model_geos=model_geos,
                model_start=model_start,
                model_end=model_end,
                interval_days=interval_days,
                max_lag=max_lag,
            )
            if audit["blocking_issues"]:
                audit["status"] = "BLOCKED"
            elif audit["review_requirements"]:
                audit["status"] = "REVIEW_REQUIRED"
            normalized_rows.append(normalized)
        except (TypeError, ValueError) as exc:
            audit["status"] = "INVALID"
            audit["blocking_issues"].append(
                {"code": "INVALID_EXPERIMENT_RECORD", "message": str(exc)}
            )
        audit_rows.append(_json_safe(audit))

    has_invalid = any(item["status"] == "INVALID" for item in audit_rows)
    has_blocked = any(item["status"] == "BLOCKED" for item in audit_rows)
    has_review = any(item["status"] == "REVIEW_REQUIRED" for item in audit_rows)
    if has_invalid:
        status = "INVALID_EXPERIMENTS"
    elif has_blocked:
        status = "BLOCKED"
    elif has_review:
        status = "REVIEW_REQUIRED"
    else:
        status = "READY_FOR_CALIBRATION"

    summary = {
        "mmm_kpi_type": model_kpi_type,
        "revenue_per_kpi_available": has_revenue_per_kpi,
        "mmm_start_date": model_start.date().isoformat(),
        "mmm_end_date": model_end.date().isoformat(),
        "mmm_geo_count": len(model_geos),
        "mmm_media_channels": channels,
        "max_lag_periods": max_lag,
        "recency_half_life_weeks": RECENCY_HALF_LIFE_WEEKS,
        "ready_count": sum(item["status"] == "READY" for item in audit_rows),
        "review_required_count": sum(item["status"] == "REVIEW_REQUIRED" for item in audit_rows),
        "blocked_count": sum(item["status"] == "BLOCKED" for item in audit_rows),
        "invalid_count": sum(item["status"] == "INVALID" for item in audit_rows),
        "calibration_builder_invoked": False,
        "existing_model_calibrated": False,
    }
    return ExperimentReadiness(
        status=status,
        experiment_count=len(audit_rows),
        ready_for_calibration=status == "READY_FOR_CALIBRATION",
        audit=tuple(audit_rows),
        summary=summary,
        _validated_experiments=pd.DataFrame(normalized_rows),
    )


def build_calibrated_priors(
    source: pd.DataFrame | str | Path | None,
    input_data: Any,
    *,
    reviewed_experiment_ids: set[str] | list[str] | tuple[str, ...] | None = None,
    adstock_decay_spec: str = "geometric",
    alpha: float = 0.5,
    max_lag: int = 8,
    baseline_prior: Any | None = None,
    custom_prior: Any | None = None,
) -> CalibrationBuildResult:
    """Explicitly build Meridian ROI priors from reviewed experiment evidence.

    The CalibrationBuilder API is imported lazily from the pinned Meridian
    installation. This function returns prior objects but never mutates an
    existing Meridian model or applies the priors automatically.
    """
    readiness = assess_experiment_evidence(source, input_data, max_lag=max_lag)
    if readiness.status == "NO_EXPERIMENTS_AVAILABLE":
        return CalibrationBuildResult(readiness=readiness)
    if readiness.status in {"INVALID_EXPERIMENTS", "BLOCKED"}:
        raise ValueError(
            f"Experiment evidence is not calibratable: {readiness.status}. "
            "Resolve all blocking issues in the experiment audit first."
        )

    reviewed = {str(value) for value in (reviewed_experiment_ids or set())}
    known_ids = {str(item["experiment_id"]) for item in readiness.audit}
    unknown_review_ids = sorted(reviewed - known_ids)
    if unknown_review_ids:
        raise ValueError(
            f"reviewed_experiment_ids contains unknown identifiers: {unknown_review_ids}"
        )
    review_ids = {
        item["experiment_id"]
        for item in readiness.audit
        if item["status"] == "REVIEW_REQUIRED"
    }
    missing_reviews = sorted(review_ids - reviewed)
    if missing_reviews:
        raise ValueError(
            "Independent review is required before calibration for experiment IDs: "
            f"{missing_reviews}"
        )

    if readiness._validated_experiments.empty:
        raise ValueError("No valid experiment records are available for calibration")

    try:
        from meridian.model.calibration.prior_builder import CalibrationBuilder
    except ImportError as exc:  # pragma: no cover - optional heavy dependency
        raise RuntimeError(
            "Google Meridian 2.2.2 is required. Install with "
            "python -m pip install -e '.[mmm]'."
        ) from exc

    builder = CalibrationBuilder(
        data=input_data,
        baseline_prior=baseline_prior,
        custom_prior=custom_prior,
        adstock_decay_spec=adstock_decay_spec,
        alpha=alpha,
        max_lag=max_lag,
    )
    experiments = readiness._validated_experiments
    for channel_name, group in experiments.groupby("channel_name", sort=True):
        builder.with_incrementality_experiment_result(
            channel_name=str(channel_name),
            point_estimates=group["point_estimate"].astype(float).tolist(),
            standard_errors=group["standard_error"].astype(float).tolist(),
            experiment_kpi_types=group["kpi_type"].astype(str).tolist(),
            experiment_total_spends=group["total_experiment_spend"].astype(float).tolist(),
            experiment_start_dates=group["experiment_start_date"].dt.strftime("%Y-%m-%d").tolist(),
            experiment_end_dates=group["experiment_end_date"].dt.strftime("%Y-%m-%d").tolist(),
        )
    calibrated_priors = builder.build()
    summary = dict(readiness.summary)
    summary["calibration_builder_invoked"] = True
    summary["existing_model_calibrated"] = False
    summary["prior_channels"] = sorted(experiments["channel_name"].unique().tolist())
    updated_readiness = ExperimentReadiness(
        status=readiness.status,
        experiment_count=readiness.experiment_count,
        ready_for_calibration=readiness.ready_for_calibration,
        audit=readiness.audit,
        summary=summary,
        _validated_experiments=readiness._validated_experiments,
    )
    return CalibrationBuildResult(
        readiness=updated_readiness,
        calibrated_priors=calibrated_priors,
        reviewed_experiment_ids=tuple(sorted(reviewed & review_ids)),
    )


def write_calibration_audit(
    readiness: ExperimentReadiness | CalibrationBuildResult,
    output_dir: str | Path,
) -> tuple[Path, Path]:
    """Write machine-readable readiness JSON and per-experiment audit CSV."""
    if isinstance(readiness, CalibrationBuildResult):
        readiness = readiness.readiness
    if not isinstance(readiness, ExperimentReadiness):
        raise TypeError("readiness must be ExperimentReadiness or CalibrationBuildResult")

    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    readiness_path = directory / "calibration_readiness.json"
    audit_path = directory / "experiment_audit.csv"

    readiness_path.write_text(
        json.dumps(readiness.to_dict(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    audit_frame = pd.json_normalize(list(readiness.audit), sep=".")
    if audit_frame.empty:
        audit_frame = pd.DataFrame(
            columns=[
                "row_number",
                "experiment_id",
                "channel_name",
                "status",
                "blocking_issues",
                "review_requirements",
                "relevance",
            ]
        )
    audit_frame.to_csv(audit_path, index=False)
    return readiness_path, audit_path


def _json_safe(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (pd.Timestamp, np.datetime64)):
        return pd.Timestamp(value).isoformat()
    if isinstance(value, np.generic):
        return value.item()
    if value is pd.NA:
        return None
    return value
