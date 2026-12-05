"""Validation and analysis of randomized geographic incrementality experiments.

The geography is the assignment and inference unit. Geo-week rows are used only to
construct one pre/post record per geography.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import t

REQUIRED_MANIFEST_FIELDS = (
    "schema_version",
    "experiment_id",
    "version",
    "synthetic",
    "design_only",
    "randomization_unit",
    "randomization_method",
    "randomization_seed",
    "pre_period_start",
    "pre_period_end",
    "treatment_start",
    "treatment_end",
    "post_period_start",
    "post_period_end",
    "kpi_definition",
    "kpi_unit",
    "exposure_definition",
    "spend_definition",
    "channel_group",
    "estimand",
    "population_definition",
    "eligibility_criteria",
    "counterfactual_definition",
    "treatment_definition",
    "primary_estimator",
    "geographies",
    "baseline_covariates",
    "planned_exclusions",
    "source",
    "pre_analysis_plan_reference",
)
REQUIRED_OBSERVATION_COLUMNS = (
    "experiment_id",
    "geo",
    "assignment",
    "time",
    "kpi_value",
    "treatment_exposure",
    "media_spend",
    "channel",
    "population",
)
RANDOMIZATION_METHODS = {"simple_random", "matched_pair", "blocked"}
ASSIGNMENTS = {"treatment", "control"}


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return float(value) if np.isfinite(value) else None
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, pd.Timestamp):
        return value.date().isoformat()
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def _read_manifest(source: Mapping[str, Any] | str | Path | None) -> dict[str, Any] | None:
    if source is None:
        return None
    if isinstance(source, Mapping):
        return dict(source)
    path = Path(source)
    if not path.is_file():
        raise FileNotFoundError(f"Experiment manifest not found: {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Experiment manifest must contain a JSON object")
    return payload


def _read_observations(source: pd.DataFrame | str | Path | None) -> pd.DataFrame | None:
    if source is None:
        return None
    if isinstance(source, pd.DataFrame):
        return source.copy(deep=True)
    path = Path(source)
    if not path.is_file():
        raise FileNotFoundError(f"Experiment observations not found: {path}")
    return pd.read_csv(path)


def _date(value: Any, name: str) -> pd.Timestamp:
    if not isinstance(value, str) or re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) is None:
        raise ValueError(f"{name} must use the ISO YYYY-MM-DD format")
    result = pd.to_datetime(value, format="%Y-%m-%d", errors="coerce")
    if pd.isna(result):
        raise ValueError(f"{name} must be a valid ISO calendar date")
    return pd.Timestamp(result).normalize()


def _parse_covariates(value: Any) -> dict[str, float]:
    if isinstance(value, Mapping):
        parsed = dict(value)
    elif isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError("pre_treatment_covariates must be a JSON object") from exc
    else:
        raise ValueError("pre_treatment_covariates must be a JSON object")
    if not isinstance(parsed, dict):
        raise ValueError("pre_treatment_covariates must be a JSON object")
    result = {}
    for key, item in parsed.items():
        number = pd.to_numeric(item, errors="coerce")
        if pd.isna(number) or not np.isfinite(float(number)):
            raise ValueError(f"Baseline covariate {key!r} must be finite and numeric")
        result[str(key)] = float(number)
    return result


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-fA-F]{64}", value) is not None


def _flag(value: Any) -> bool | None:
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)) and value in {0, 1}:
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "yes", "1"}:
            return True
        if normalized in {"false", "no", "0"}:
            return False
    return None


def _hc2(
    outcome: np.ndarray,
    design: np.ndarray,
    coefficient_index: int,
) -> dict[str, float | int | None]:
    """OLS coefficient with HC2 small-sample correction at the geo level."""
    n, p = design.shape
    if n <= p + 1:
        raise ValueError("At least p + 2 geographies are required for HC2 inference")
    if np.linalg.matrix_rank(design) < p:
        raise ValueError("Geo-level analysis design is rank deficient; an estimator is not identified")
    inverse = np.linalg.inv(design.T @ design)
    coefficients = inverse @ design.T @ outcome
    residuals = outcome - design @ coefficients
    leverage = np.einsum("ij,jk,ik->i", design, inverse, design)
    denominator = np.maximum(1.0 - leverage, 1e-8)
    meat = design.T @ (design * (residuals**2 / denominator)[:, None])
    covariance = inverse @ meat @ inverse
    se = float(np.sqrt(max(covariance[coefficient_index, coefficient_index], 0.0)))
    estimate = float(coefficients[coefficient_index])
    degrees_freedom = n - p
    if se <= 0 or not np.isfinite(se):
        return {
            "estimate": estimate,
            "standard_error": se,
            "ci_low": None,
            "ci_high": None,
            "p_value": None,
            "degrees_freedom": degrees_freedom,
        }
    statistic = estimate / se
    critical = float(t.ppf(0.975, degrees_freedom))
    return {
        "estimate": estimate,
        "standard_error": se,
        "ci_low": float(estimate - critical * se),
        "ci_high": float(estimate + critical * se),
        "p_value": float(2.0 * t.sf(abs(statistic), degrees_freedom)),
        "degrees_freedom": degrees_freedom,
    }


def validate_experiment_data(
    manifest_source: Mapping[str, Any] | str | Path | None,
    observations_source: pd.DataFrame | str | Path | None,
) -> dict[str, Any]:
    """Validate the raw geo-week experiment contract without declaring causal validity.

    Missing evidence is NOT_ASSESSED. Invalid records are DATA_INVALID. Valid synthetic
    fixtures are DESIGN_ONLY and cannot be registered as project experiment evidence.
    """
    manifest = _read_manifest(manifest_source)
    observations = _read_observations(observations_source)
    if manifest is None and observations is None:
        return {
            "status": "NOT_ASSESSED",
            "valid": False,
            "synthetic": False,
            "issues": [],
            "warnings": ["No genuine randomized experiment data were supplied."],
            "message": "Experimental validation has not been assessed.",
        }
    if manifest is not None and manifest.get("design_only") is True:
        if manifest.get("synthetic") is not True:
            return {
                "status": "DATA_INVALID",
                "valid": False,
                "synthetic": False,
                "issues": ["A design-only artifact must be explicitly marked synthetic=true."],
                "warnings": [],
            }
        return {
            "status": "DESIGN_ONLY",
            "valid": False,
            "synthetic": True,
            "issues": [],
            "warnings": ["A planning assignment is not an observed randomized experiment."],
            "message": "Design-only artifacts cannot enter the experiment evidence registry.",
            "manifest": _json_safe(manifest),
        }
    if manifest is None or observations is None:
        missing_inputs = []
        if manifest is None:
            missing_inputs.append("experiment manifest")
        if observations is None:
            missing_inputs.append("geo-week observations")
        return {
            "status": "NOT_ASSESSED",
            "valid": False,
            "synthetic": bool(manifest and manifest.get("synthetic") is True),
            "issues": [],
            "warnings": [f"Missing required evidence input(s): {', '.join(missing_inputs)}."],
            "message": "Experimental validation has not been assessed.",
        }

    issues: list[str] = []
    warnings: list[str] = []
    missing = sorted(set(REQUIRED_MANIFEST_FIELDS) - set(manifest))
    missing_columns = sorted(set(REQUIRED_OBSERVATION_COLUMNS) - set(observations.columns))
    if missing:
        issues.append(f"Experiment manifest is missing fields: {missing}")
    if missing_columns:
        issues.append(f"Experiment observations are missing columns: {missing_columns}")
    if not isinstance(manifest.get("synthetic"), bool) or not isinstance(
        manifest.get("design_only"), bool
    ):
        return {
            "status": "DATA_INVALID",
            "valid": False,
            "synthetic": False,
            "issues": ["synthetic and design_only must be explicit boolean values."],
            "warnings": warnings,
        }
    synthetic = manifest["synthetic"]
    if missing or missing_columns:
        return {
            "status": "DATA_INVALID",
            "valid": False,
            "synthetic": synthetic,
            "issues": issues,
            "warnings": warnings,
        }

    try:
        if manifest["schema_version"] != "geo-incrementality-experiment.v1":
            raise ValueError("Unsupported experiment schema_version")
        experiment_id = str(manifest["experiment_id"]).strip()
        if not experiment_id:
            raise ValueError("experiment_id is required")
        if (
            isinstance(manifest["version"], bool)
            or not isinstance(manifest["version"], int)
            or manifest["version"] < 1
        ):
            raise ValueError("version must be a positive integer")
        if manifest["randomization_unit"] != "geo":
            raise ValueError("randomization_unit must be geo")
        if manifest["randomization_method"] not in RANDOMIZATION_METHODS:
            raise ValueError("randomization_method must be simple_random, matched_pair, or blocked")
        if (
            isinstance(manifest["randomization_seed"], bool)
            or not isinstance(manifest["randomization_seed"], int)
            or manifest["randomization_seed"] < 0
        ):
            raise ValueError("randomization_seed must be a non-negative integer")

        parsed_dates = {
            key: _date(manifest[key], key)
            for key in (
                "pre_period_start",
                "pre_period_end",
                "treatment_start",
                "treatment_end",
                "post_period_start",
                "post_period_end",
            )
        }
        if not (
            parsed_dates["pre_period_start"]
            <= parsed_dates["pre_period_end"]
            < parsed_dates["treatment_start"]
            <= parsed_dates["treatment_end"]
            <= parsed_dates["post_period_end"]
        ):
            raise ValueError("Pre-period, treatment and post-period dates are not ordered")
        if parsed_dates["post_period_start"] != parsed_dates["treatment_start"]:
            raise ValueError("post_period_start must match treatment_start")
        if parsed_dates["post_period_end"] < parsed_dates["treatment_end"]:
            raise ValueError("The post-treatment measurement window must include the full treatment period")
        if not isinstance(manifest["geographies"], list) or not manifest["geographies"]:
            raise ValueError("geographies must be a non-empty list")
        if any(
            not isinstance(value, str) or not value.strip()
            for value in manifest["geographies"]
        ):
            raise ValueError("geographies must contain non-empty string identifiers")
        declared_geos = [value.strip() for value in manifest["geographies"]]
        if len(set(declared_geos)) != len(declared_geos):
            raise ValueError("geographies must contain unique identifiers")
        if manifest["primary_estimator"] not in {"itt", "ancova", "difference_in_differences"}:
            raise ValueError("primary_estimator must be itt, ancova, or difference_in_differences")
        if (
            not isinstance(manifest["baseline_covariates"], list)
            or any(
                not isinstance(item, str) or not item.strip()
                for item in manifest["baseline_covariates"]
            )
            or len(set(manifest["baseline_covariates"])) != len(manifest["baseline_covariates"])
        ):
            raise ValueError("baseline_covariates must be a list of unique, non-empty strings")
        if not isinstance(manifest["eligibility_criteria"], list) or not manifest["eligibility_criteria"]:
            raise ValueError("eligibility_criteria must be a non-empty list")
        if any(
            not isinstance(item, str) or not item.strip()
            for item in manifest["eligibility_criteria"]
        ):
            raise ValueError("eligibility_criteria must contain non-empty strings")
        if not isinstance(manifest["planned_exclusions"], list):
            raise ValueError("planned_exclusions must be a list")
        excluded_geos = []
        for exclusion in manifest["planned_exclusions"]:
            if not isinstance(exclusion, Mapping):
                raise ValueError("Each planned exclusion must be an object")
            geo_value = exclusion.get("geo")
            reason_value = exclusion.get("reason")
            if not isinstance(geo_value, str) or not isinstance(reason_value, str):
                raise ValueError("Planned exclusion geography and reason must be strings")
            geo = geo_value.strip()
            reason = reason_value.strip()
            decision_date = _date(exclusion.get("decision_date"), "exclusion decision_date")
            pre_randomization = _flag(exclusion.get("pre_randomization"))
            if not geo or not reason or pre_randomization is not True:
                raise ValueError(
                    "Each planned exclusion requires a geography, reason and pre_randomization=true"
                )
            if decision_date >= parsed_dates["treatment_start"]:
                raise ValueError("Planned exclusions must be decided before treatment begins")
            excluded_geos.append(geo)
        if len(excluded_geos) != len(set(excluded_geos)):
            raise ValueError("Planned exclusion geography identifiers must be unique")
        for key in (
            "kpi_definition",
            "kpi_unit",
            "exposure_definition",
            "spend_definition",
            "channel_group",
            "estimand",
            "population_definition",
            "counterfactual_definition",
            "treatment_definition",
            "pre_analysis_plan_reference",
        ):
            if not isinstance(manifest[key], str) or not manifest[key].strip():
                raise ValueError(f"{key} must be a non-empty string")
        if "shared_national_campaigns" in manifest and manifest[
            "shared_national_campaigns"
        ] is not None and not isinstance(manifest["shared_national_campaigns"], bool):
            raise ValueError("shared_national_campaigns must be a boolean or null")
        source = manifest["source"]
        if not isinstance(source, Mapping):
            raise ValueError("source must be a provenance object")
        if synthetic:
            if source.get("kind") != "synthetic_test_fixture":
                raise ValueError("Synthetic fixtures must identify source.kind=synthetic_test_fixture")
            warnings.append("Synthetic fixture accepted for testing only. It is not empirical evidence.")
        else:
            if manifest["design_only"] is not False:
                raise ValueError("Observed experiment records must set design_only=false")
            if source.get("kind") != "observed_experiment":
                raise ValueError("Observed records must identify source.kind=observed_experiment")
            if not all(
                isinstance(source.get(key), str) and source[key].strip()
                for key in ("name", "uri")
            ):
                raise ValueError("Observed experiment provenance requires non-empty string source.name and source.uri")
            if not _is_sha256(source.get("sha256")):
                raise ValueError("Observed experiment provenance requires a valid SHA-256 checksum")
            if isinstance(observations_source, (str, Path)):
                source_hash = hashlib.sha256(Path(observations_source).read_bytes()).hexdigest()
                if source_hash.lower() != str(source["sha256"]).lower():
                    raise ValueError("Experiment observations do not match the declared source SHA-256")

        frame = observations.copy()
        if frame.empty:
            raise ValueError("Experiment observations contain no geo-week rows")
        raw_identifiers = ["experiment_id", "geo", "assignment", "time"]
        if frame[raw_identifiers].isna().any().any():
            raise ValueError("Experiment ID, geography, assignment and time must be present")
        frame["experiment_id"] = frame["experiment_id"].astype(str).str.strip()
        frame["geo"] = frame["geo"].astype(str).str.strip()
        frame["assignment"] = frame["assignment"].astype(str).str.strip().str.lower()
        if (frame[["experiment_id", "geo", "assignment"]] == "").any().any():
            raise ValueError("Experiment ID, geography and assignment cannot be empty")
        frame["time"] = pd.to_datetime(frame["time"], errors="coerce")
        for column in (
            "kpi_value",
            "treatment_exposure",
            "media_spend",
            "population",
        ):
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
        if frame[["experiment_id", "geo", "assignment", "time"]].isna().any().any():
            raise ValueError("Experiment ID, geography, assignment and time must be present")
        if (frame[["experiment_id", "geo"]] == "").any().any():
            raise ValueError("Experiment ID and geography cannot be empty")
        if frame["experiment_id"].nunique() != 1 or frame["experiment_id"].iloc[0] != experiment_id:
            raise ValueError("Observation experiment_id values must match the manifest")
        if not set(frame["assignment"]).issubset(ASSIGNMENTS):
            raise ValueError("assignment must contain only treatment or control")
        if not set(frame["assignment"]) == ASSIGNMENTS:
            raise ValueError("Both treatment and control geographies are required")
        if (
            frame[["kpi_value", "treatment_exposure", "media_spend", "population"]]
            .isna()
            .any()
            .any()
        ):
            raise ValueError("KPI, exposure, spend and population must be complete")
        numeric = frame[
            ["kpi_value", "treatment_exposure", "media_spend", "population"]
        ].to_numpy(dtype=float)
        if not np.isfinite(numeric).all():
            raise ValueError("KPI, exposure, spend and population must be finite")
        if (frame["kpi_value"] < 0).any():
            raise ValueError("KPI values cannot be negative")
        if (frame["treatment_exposure"] < 0).any() or (frame["media_spend"] < 0).any():
            raise ValueError("Exposure and media spend cannot be negative")
        if (frame["population"] <= 0).any():
            raise ValueError("Population must be positive")
        for flag_column in ("concurrent_intervention", "geo_migration"):
            if flag_column in frame:
                normalized_flags = frame[flag_column].map(_flag)
                if normalized_flags.isna().any():
                    raise ValueError(f"{flag_column} must contain boolean values")
                frame[flag_column] = normalized_flags.astype(bool)
        if "neighbor_treatment_share" in frame:
            frame["neighbor_treatment_share"] = pd.to_numeric(
                frame["neighbor_treatment_share"], errors="coerce"
            )
            if (
                frame["neighbor_treatment_share"].isna().any()
                or not np.isfinite(frame["neighbor_treatment_share"]).all()
                or (frame["neighbor_treatment_share"] < 0).any()
                or (frame["neighbor_treatment_share"] > 1).any()
            ):
                raise ValueError("neighbor_treatment_share must be finite and in [0, 1]")
        if frame.duplicated(["geo", "time"]).any():
            raise ValueError("Duplicate geography-week observations are not allowed")

        assignments = frame.groupby("geo")["assignment"].nunique()
        if not assignments.eq(1).all():
            raise ValueError("A geography cannot be assigned to both treatment and control")
        observed_geos = sorted(frame["geo"].unique().tolist())
        if sorted(declared_geos) != observed_geos:
            raise ValueError("Observed geographies do not match the manifest geography list")
        if set(excluded_geos) & set(observed_geos):
            raise ValueError("A planned excluded geography cannot appear in the randomized observation data")
        arm_counts = frame.groupby("geo")["assignment"].first().value_counts()
        if arm_counts.get("treatment", 0) < 2 or arm_counts.get("control", 0) < 2:
            raise ValueError("At least two geographies are required in each assignment arm")
        population_cv = (
            frame.groupby("geo")["population"].agg(["mean", "std"])
            .assign(cv=lambda values: values["std"].fillna(0.0) / values["mean"])
        )
        if (population_cv["cv"] > 0.05).any():
            warnings.append(
                "Population changes by more than 5% in at least one geography. "
                "Review changing market composition and use time-varying population in the KPI rate."
            )
        if frame["channel"].isna().any():
            raise ValueError("Channel identifiers must be present for every observation")
        channels = frame["channel"].astype(str).str.strip()
        if channels.eq("").any() or channels.nunique() != 1:
            raise ValueError("A single non-empty channel group must be recorded per experiment")
        if channels.iloc[0] != str(manifest["channel_group"]):
            raise ValueError("Observation channel values must match manifest.channel_group")
        if manifest["baseline_covariates"]:
            if "pre_treatment_covariates" not in frame:
                raise ValueError("Declared baseline covariates are missing from observations")
            for geo, group in frame.groupby("geo", sort=True):
                parsed_rows = [
                    _parse_covariates(value)
                    for value in group["pre_treatment_covariates"].tolist()
                ]
                for name in manifest["baseline_covariates"]:
                    if any(name not in row for row in parsed_rows):
                        raise ValueError(f"Baseline covariate {name!r} is missing for geography {geo}")
                    values = [row[name] for row in parsed_rows]
                    if not np.allclose(values, values[0]):
                        raise ValueError(
                            f"Pre-treatment covariate {name!r} changes within geography {geo}"
                        )

        frame["period_expected"] = np.select(
            [
                frame["time"].between(
                    parsed_dates["pre_period_start"], parsed_dates["pre_period_end"]
                ),
                frame["time"].between(
                    parsed_dates["post_period_start"], parsed_dates["post_period_end"]
                ),
            ],
            ["pre", "post"],
            default="outside",
        )
        if (frame["period_expected"] == "outside").any():
            raise ValueError("Observations must fall inside the declared pre or post window")
        if "period" in frame:
            supplied_period = frame["period"].astype(str).str.strip().str.lower()
            if not supplied_period.eq(frame["period_expected"]).all():
                raise ValueError("period labels do not match manifest date windows")
        else:
            frame["period"] = frame["period_expected"]

        date_sets = frame.groupby("geo")["time"].apply(
            lambda values: tuple(sorted(pd.DatetimeIndex(values).unique()))
        )
        reference_dates = date_sets.iloc[0]
        if not date_sets.map(lambda values: values == reference_dates).all():
            raise ValueError("Treatment and control geographies must have balanced observation windows")
        observed_dates = pd.DatetimeIndex(sorted(frame["time"].unique()))
        pre_dates = observed_dates[
            (observed_dates >= parsed_dates["pre_period_start"])
            & (observed_dates <= parsed_dates["pre_period_end"])
        ]
        post_dates = observed_dates[
            (observed_dates >= parsed_dates["post_period_start"])
            & (observed_dates <= parsed_dates["post_period_end"])
        ]
        if len(pre_dates) < 4 or len(post_dates) < 2:
            raise ValueError("At least four pre-period and two post-period weeks are required")
        expected_pre_dates = pd.DatetimeIndex(
            pd.date_range(
                parsed_dates["pre_period_start"], parsed_dates["pre_period_end"], freq="7D"
            )
        )
        expected_post_dates = pd.DatetimeIndex(
            pd.date_range(
                parsed_dates["post_period_start"], parsed_dates["post_period_end"], freq="7D"
            )
        )
        if not pre_dates.equals(expected_pre_dates):
            raise ValueError("Pre-period observations must cover the full consecutive weekly window")
        if not post_dates.equals(expected_post_dates):
            raise ValueError("Post-period observations must cover the full consecutive weekly window")
        if parsed_dates["treatment_end"] not in observed_dates:
            raise ValueError("treatment_end must match an observed weekly date")

        pre_exposure = frame.loc[frame["period"] == "pre", "treatment_exposure"]
        if (pre_exposure > 0).any():
            raise ValueError("Treatment exposure leakage into the pre-treatment period was detected")
        if "randomization_block" not in frame:
            frame["randomization_block"] = ""
        if manifest["randomization_method"] in {"matched_pair", "blocked"}:
            if frame["randomization_block"].isna().any() or frame["randomization_block"].astype(str).eq("").any():
                raise ValueError("Matched-pair and blocked designs require randomization_block")
            blocks = frame.groupby("geo")["randomization_block"].nunique()
            if not blocks.eq(1).all():
                raise ValueError("Each geography must remain in one randomization block")
            block_assignment = frame.groupby("geo").agg(
                assignment=("assignment", "first"),
                block=("randomization_block", "first"),
            )
            for _, group in block_assignment.groupby("block"):
                counts = group["assignment"].value_counts()
                if counts.get("treatment", 0) < 1 or counts.get("control", 0) < 1:
                    raise ValueError("Every randomization block must contain both treatment and control")
                if manifest["randomization_method"] == "matched_pair" and len(group) != 2:
                    raise ValueError("Every matched-pair block must contain exactly two geographies")

        treatment_window = frame.loc[
            frame["time"].between(
                parsed_dates["treatment_start"], parsed_dates["treatment_end"]
            )
        ]
        control_treatment_exposure = treatment_window.loc[
            treatment_window["assignment"] == "control", "treatment_exposure"
        ]
        if (control_treatment_exposure > 0).any():
            warnings.append(
                "Treatment exposure is present in control geographies during the declared treatment window."
            )
        treated_treatment_exposure = treatment_window.loc[
            treatment_window["assignment"] == "treatment", "treatment_exposure"
        ]
        if (treated_treatment_exposure <= 0).any():
            warnings.append(
                "Some assigned treatment observations have no recorded exposure during the declared treatment window."
            )
        post_treatment_exposure = frame.loc[
            (frame["time"] > parsed_dates["treatment_end"])
            & (frame["period"] == "post"),
            "treatment_exposure",
        ]
        if (post_treatment_exposure > 0).any():
            warnings.append(
                "Treatment exposure continues after the declared treatment end date."
            )
        if "concurrent_intervention" not in frame:
            warnings.append("Concurrent interventions are NOT_ASSESSED because no indicator was supplied.")
        if "geo_migration" not in frame:
            warnings.append("Geography migration is NOT_ASSESSED because no indicator was supplied.")
        if "neighbor_treatment_share" not in frame:
            warnings.append("Cross-geo exposure spillovers are NOT_ASSESSED because no neighbour exposure measure was supplied.")

    except (TypeError, ValueError, KeyError) as exc:
        issues.append(str(exc))
        return {
            "status": "DATA_INVALID",
            "valid": False,
            "synthetic": synthetic,
            "issues": issues,
            "warnings": warnings,
            "manifest": _json_safe(manifest),
        }

    return {
        "status": "DESIGN_ONLY" if synthetic else "DATA_VALID",
        "valid": True,
        "synthetic": synthetic,
        "issues": [],
        "warnings": warnings,
        "manifest": _json_safe(manifest),
        "_observations": frame,
    }


def _randomized_assignment(
    geographies: list[str],
    observed_assignment: dict[str, int],
    method: str,
    blocks: dict[str, list[str]],
    rng: np.random.Generator,
) -> np.ndarray:
    assignment = np.zeros(len(geographies), dtype=int)
    positions = {geo: index for index, geo in enumerate(geographies)}
    if method == "simple_random":
        count = sum(observed_assignment.values())
        assignment[rng.choice(len(geographies), size=count, replace=False)] = 1
    elif method == "matched_pair":
        for members in blocks.values():
            chosen = members[int(rng.integers(0, len(members)))]
            assignment[positions[chosen]] = 1
    elif method == "blocked":
        for members in blocks.values():
            count = sum(observed_assignment[geo] for geo in members)
            chosen = rng.choice(
                [positions[geo] for geo in members], size=count, replace=False
            )
            assignment[chosen] = 1
    else:
        raise ValueError("Unsupported randomization method")
    return assignment


def _standardized_difference(treated: np.ndarray, control: np.ndarray) -> float | None:
    if len(treated) < 2 or len(control) < 2:
        return None
    pooled = np.sqrt(
        ((len(treated) - 1) * np.var(treated, ddof=1)
         + (len(control) - 1) * np.var(control, ddof=1))
        / (len(treated) + len(control) - 2)
    )
    if pooled <= 0:
        return 0.0 if np.isclose(np.mean(treated), np.mean(control)) else None
    return float((np.mean(treated) - np.mean(control)) / pooled)


def analyze_randomized_experiment(
    manifest_source: Mapping[str, Any] | str | Path | None,
    observations_source: pd.DataFrame | str | Path | None,
    *,
    allow_synthetic: bool = False,
    n_permutations: int = 4999,
    seed: int = 2026,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Estimate geo-level ITT, DiD and ANCOVA effects with assignment-based inference."""
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")
    if isinstance(n_permutations, bool) or not isinstance(n_permutations, int):
        raise ValueError("n_permutations must be an integer")
    validation = validate_experiment_data(manifest_source, observations_source)
    if not validation["valid"]:
        return {
            "status": validation["status"],
            "analysis_complete": False,
            "validation": {key: value for key, value in validation.items() if not key.startswith("_")},
            "warnings": validation.get("warnings", []),
        }
    if validation["synthetic"] and not allow_synthetic:
        return {
            "status": "DESIGN_ONLY",
            "analysis_complete": False,
            "warnings": [
                "Synthetic experiment fixtures are excluded from the default analysis pathway."
            ],
        }
    if n_permutations < 99:
        raise ValueError("n_permutations must be at least 99")

    manifest = validation["manifest"]
    frame = validation["_observations"].copy()
    frame["kpi_per_1000"] = frame["kpi_value"] / frame["population"] * 1000.0
    geographies = sorted(frame["geo"].unique().tolist())
    geo_rows: list[dict[str, Any]] = []
    for geo in geographies:
        group = frame.loc[frame["geo"] == geo]
        pre = group.loc[group["period"] == "pre"]
        post = group.loc[group["period"] == "post"]
        treatment_window = post.loc[
            post["time"].between(
                _date(manifest["treatment_start"], "treatment_start"),
                _date(manifest["treatment_end"], "treatment_end"),
            )
        ]
        row = {
            "geo": geo,
            "assignment": str(group["assignment"].iloc[0]),
            "treatment": int(group["assignment"].iloc[0] == "treatment"),
            "population": float(pre["population"].mean()),
            "baseline_population": float(pre["population"].mean()),
            "post_population": float(post["population"].mean()),
            "pre_kpi_per_1000": float(pre["kpi_per_1000"].mean()),
            "post_kpi_per_1000": float(post["kpi_per_1000"].mean()),
            "did_kpi_per_1000": float(
                post["kpi_per_1000"].mean() - pre["kpi_per_1000"].mean()
            ),
            "pre_observations": int(len(pre)),
            "post_observations": int(len(post)),
            "treatment_window_exposure": float(treatment_window["treatment_exposure"].mean()),
            "treatment_window_media_spend": float(treatment_window["media_spend"].mean()),
        }
        geo_rows.append(row)
    geo_frame = pd.DataFrame(geo_rows)
    treatment = geo_frame["treatment"].to_numpy(dtype=int)
    pre_values = geo_frame["pre_kpi_per_1000"].to_numpy(dtype=float)
    post_values = geo_frame["post_kpi_per_1000"].to_numpy(dtype=float)
    did_values = geo_frame["did_kpi_per_1000"].to_numpy(dtype=float)
    log_population = np.log(geo_frame["population"].to_numpy(dtype=float))

    covariate_names = [str(value) for value in manifest["baseline_covariates"]]
    covariate_matrix: list[np.ndarray] = []
    if covariate_names:
        if "pre_treatment_covariates" not in frame:
            return {
                "status": "DATA_INVALID",
                "analysis_complete": False,
                "warnings": ["Declared baseline covariates are missing from the observations."],
            }
        for geo in geographies:
            group = frame.loc[frame["geo"] == geo, "pre_treatment_covariates"]
            values = [_parse_covariates(item) for item in group.tolist()]
            if not values or any(value != values[0] for value in values[1:]):
                return {
                    "status": "DATA_INVALID",
                    "analysis_complete": False,
                    "warnings": [f"Pre-treatment covariates are inconsistent for geography {geo}."],
                }
        cov_rows = []
        for geo in geographies:
            row = frame.loc[
                frame["geo"] == geo, "pre_treatment_covariates"
            ].iloc[0]
            parsed = _parse_covariates(row)
            cov_rows.append([parsed[name] for name in covariate_names])
        covariate_matrix = [np.asarray([row[index] for row in cov_rows], dtype=float)
                            for index in range(len(covariate_names))]
    else:
        covariate_matrix = []

    baseline_design = np.column_stack([pre_values, log_population, *covariate_matrix])
    did_design = np.column_stack([log_population, *covariate_matrix])
    ancova_design = np.column_stack(
        [np.ones(len(geo_frame)), treatment, baseline_design]
    )
    itt_design = np.column_stack([np.ones(len(geo_frame)), treatment])
    did_full_design = np.column_stack([np.ones(len(geo_frame)), treatment, did_design])
    try:
        ancova = _hc2(post_values, ancova_design, 1)
        itt = _hc2(post_values, itt_design, 1)
        did = _hc2(did_values, did_full_design, 1)
    except ValueError as exc:
        return {
            "status": "NOT_ASSESSED",
            "analysis_complete": False,
            "warnings": [str(exc)],
            "geography_count": int(len(geo_frame)),
            "inference_unit": "geography",
        }

    control_mean = float(np.mean(post_values[treatment == 0]))
    treatment_population = float(geo_frame.loc[treatment == 1, "post_population"].sum())

    def add_scale(result: dict[str, Any]) -> dict[str, Any]:
        estimate = result.get("estimate")
        result["incremental_kpi_total_homogeneous_effect_approximation"] = (
            float(estimate * treatment_population / 1000.0)
            if estimate is not None and np.isfinite(estimate)
            else None
        )
        result["incremental_kpi_total_assumption"] = (
            "Scenario only: applies the unweighted mean geo-level effect uniformly to the "
            "sum of mean post-period treatment population. It is not a population-weighted "
            "causal total when treatment effects differ across geographies."
        )
        result["incremental_percent_lift"] = (
            float(estimate / control_mean * 100.0)
            if estimate is not None and control_mean != 0
            else None
        )
        result["treatment_population"] = treatment_population
        result["treatment_population_basis"] = (
            "Sum of mean post-period population across assigned treatment geographies"
        )
        result["kpi_unit"] = "KPI per 1,000 residents"
        result["inference_unit"] = "geography"
        result["standard_error_method"] = "HC2 on one aggregated record per geography"
        return result

    itt = add_scale(itt)
    did = add_scale(did)
    ancova = add_scale(ancova)

    observed_assignment = dict(zip(
        geographies, treatment.astype(int).tolist(), strict=True
    ))
    blocks: dict[str, list[str]] = {}
    if manifest["randomization_method"] in {"matched_pair", "blocked"}:
        blocks = {
            str(key): sorted(group["geo"].astype(str).tolist())
            for key, group in frame.groupby("randomization_block", sort=True)
        }
        blocks = {
            key: list(dict.fromkeys(members)) for key, members in blocks.items()
        }
    observed_difference = float(np.mean(post_values[treatment == 1]) - control_mean)
    rng = np.random.default_rng(seed)
    extreme = 0
    for _ in range(n_permutations):
        permuted = _randomized_assignment(
            geographies,
            observed_assignment,
            str(manifest["randomization_method"]),
            blocks,
            rng,
        )
        difference = float(
            np.mean(post_values[permuted == 1]) - np.mean(post_values[permuted == 0])
        )
        if abs(difference) >= abs(observed_difference):
            extreme += 1
    ri_p = float((extreme + 1) / (n_permutations + 1))

    balance_variables = {
        "pre_kpi_per_1000": pre_values,
        "population": geo_frame["population"].to_numpy(dtype=float),
    }
    for name, values in zip(covariate_names, covariate_matrix, strict=True):
        balance_variables[name] = values
    balance_rows = []
    for name, values in balance_variables.items():
        balance_rows.append(
            {
                "variable": name,
                "treatment_mean": float(np.mean(values[treatment == 1])),
                "control_mean": float(np.mean(values[treatment == 0])),
                "standardized_mean_difference": _standardized_difference(
                    values[treatment == 1], values[treatment == 0]
                ),
            }
        )

    slopes = []
    for geo in geographies:
        group = frame.loc[
            (frame["geo"] == geo) & (frame["period"] == "pre")
        ].sort_values("time")
        x = np.arange(len(group), dtype=float)
        slope = float(np.polyfit(x, group["kpi_per_1000"].to_numpy(dtype=float), 1)[0])
        slopes.append(slope)
    pretrend = _hc2(
        np.asarray(slopes, dtype=float),
        np.column_stack([np.ones(len(geo_frame)), treatment]),
        1,
    )
    pretrend_diagnostic = {
        "status": "ASSESSED",
        "treatment_control_slope_difference": pretrend["estimate"],
        "standard_error": pretrend["standard_error"],
        "p_value": pretrend["p_value"],
        "interpretation": (
            "A pre-period slope difference is a warning about parallel trends. A non-significant "
            "test does not prove parallel trends."
        ),
    }

    post = frame.loc[frame["period"] == "post"]
    treatment_active = post.loc[
        post["time"].between(
            _date(manifest["treatment_start"], "treatment_start"),
            _date(manifest["treatment_end"], "treatment_end"),
        )
    ]
    control_exposure_share = float(
        (
            treatment_active.loc[
                treatment_active["assignment"] == "control", "treatment_exposure"
            ] > 0
        ).mean()
    )
    treated_no_delivery_share = float(
        (
            treatment_active.loc[
                treatment_active["assignment"] == "treatment", "treatment_exposure"
            ] <= 0
        ).mean()
    )
    media_by_arm = treatment_active.groupby("assignment")["media_spend"].mean().to_dict()
    exposure_by_arm = (
        treatment_active.groupby("assignment")["treatment_exposure"].mean().to_dict()
    )
    media_spend_difference = (
        float(media_by_arm["treatment"] - media_by_arm["control"])
        if {"treatment", "control"}.issubset(media_by_arm)
        else None
    )
    neighbor_control_share = (
        float(
            post.loc[
                post["assignment"] == "control", "neighbor_treatment_share"
            ].mean()
        )
        if "neighbor_treatment_share" in post
        else None
    )
    concurrent_share = (
        float(post["concurrent_intervention"].astype(bool).mean())
        if "concurrent_intervention" in post
        else None
    )
    migration_share = (
        float(post["geo_migration"].astype(bool).mean())
        if "geo_migration" in post
        else None
    )
    diagnostics: dict[str, Any] = {
        "control_treatment_exposure_share": control_exposure_share,
        "treatment_no_recorded_exposure_share": treated_no_delivery_share,
        "treatment_window_mean_exposure_by_arm": {
            str(key): float(value) for key, value in exposure_by_arm.items()
        },
        "treatment_window_mean_media_spend_by_arm": {
            str(key): float(value) for key, value in media_by_arm.items()
        },
        "treatment_window_media_spend_difference_treatment_minus_control": media_spend_difference,
        "concurrent_interventions": (
            {
                "status": "ASSESSED",
                "flagged_share": concurrent_share,
            }
            if "concurrent_intervention" in post
            else {"status": "NOT_ASSESSED", "reason": "No concurrent_intervention field supplied."}
        ),
        "geography_migration": (
            {
                "status": "ASSESSED",
                "flagged_share": migration_share,
            }
            if "geo_migration" in post
            else {"status": "NOT_ASSESSED", "reason": "No geo_migration field supplied."}
        ),
        "cross_geo_spillovers": (
            {
                "status": "ASSESSED",
                "control_mean_neighbor_treatment_share": neighbor_control_share,
            }
            if "neighbor_treatment_share" in post
            else {"status": "NOT_ASSESSED", "reason": "No neighbour exposure measure supplied."}
        ),
        "shared_national_campaigns": (
            {
                "status": "WARNING",
                "reported_present": True,
                "reason": "A shared national campaign is recorded in the experiment manifest.",
            }
            if _flag(manifest.get("shared_national_campaigns")) is True
            else {
                "status": "REPORTED_ABSENT",
                "independently_verified": False,
            }
            if _flag(manifest.get("shared_national_campaigns")) is False
            else {
                "status": "NOT_ASSESSED",
                "reason": "No shared-national-campaign indicator was supplied.",
            }
        ),
        "treatment_compliance": (
            "WARNING" if treated_no_delivery_share > 0 else "NO_MISSING_DELIVERY_RECORDED"
        ),
        "control_contamination": (
            "WARNING" if control_exposure_share > 0 else "NO_CONTROL_EXPOSURE_RECORDED"
        ),
    }
    primary_estimator = str(manifest["primary_estimator"])
    primary_effect = {
        "itt": itt,
        "ancova": ancova,
        "difference_in_differences": did,
    }[primary_estimator]

    warnings = list(validation.get("warnings", []))
    if len(geographies) < 20:
        warnings.append("Fewer than 20 independent geographies are available for inference.")
    if control_exposure_share > 0:
        warnings.append("Control-group treatment exposure is present. Spillover or contamination may bias ITT interpretation.")
    if treated_no_delivery_share > 0:
        warnings.append("Some assigned treatment geographies have no recorded post-period treatment exposure.")
    if _flag(manifest.get("shared_national_campaigns")) is True:
        warnings.append("A shared national campaign is recorded and may create cross-geo interference.")
    if concurrent_share is not None and concurrent_share > 0:
        warnings.append("Concurrent interventions are recorded in some post-period observations.")
    if migration_share is not None and migration_share > 0:
        warnings.append("Geography migration or market-composition changes are recorded in some post-period observations.")
    warnings.append(
        "Aggregate incremental KPI is reported only as a homogeneous-effect scenario: "
        "the primary effect is an unweighted mean across geographies, not a population-weighted total."
    )
    if neighbor_control_share is not None and neighbor_control_share > 0:
        warnings.append("Control geographies have measured neighbouring treatment exposure; assess cross-geo spillovers.")
    if pretrend.get("p_value") is not None and pretrend["p_value"] < 0.05:
        warnings.append("Pre-treatment slopes differ between arms at the 5% level; review the parallel-trends assumption.")

    result = {
        "status": "DESIGN_ONLY" if validation["synthetic"] else "EXPERIMENT_ANALYSIS_COMPLETE",
        "analysis_complete": True,
        "synthetic": validation["synthetic"],
        "evidence_eligible": False,
        "review_status": "NOT_REVIEWED",
        "independent_review_required": True,
        "experiment_id": manifest["experiment_id"],
        "experiment_metadata": {
            "version": int(manifest["version"]),
            "kpi_definition": manifest["kpi_definition"],
            "kpi_unit": manifest["kpi_unit"],
            "population_definition": manifest["population_definition"],
            "channel_group": manifest["channel_group"],
            "treatment_definition": manifest["treatment_definition"],
            "pre_period_start": manifest["pre_period_start"],
            "pre_period_end": manifest["pre_period_end"],
            "baseline_covariates": manifest["baseline_covariates"],
            "treatment_start": manifest["treatment_start"],
            "treatment_end": manifest["treatment_end"],
            "post_period_start": manifest["post_period_start"],
            "post_period_end": manifest["post_period_end"],
            "exposure_definition": manifest["exposure_definition"],
            "spend_definition": manifest["spend_definition"],
            "counterfactual_definition": manifest["counterfactual_definition"],
            "geographies": manifest["geographies"],
        },
        "randomization_unit": "geo",
        "randomization_method": manifest["randomization_method"],
        "random_seed_for_randomization_inference": seed,
        "n_permutations": n_permutations,
        "geography_count": len(geographies),
        "treatment_geographies": int((treatment == 1).sum()),
        "control_geographies": int((treatment == 0).sum()),
        "geo_week_rows": int(len(frame)),
        "primary_estimand": manifest["estimand"],
        "primary_estimator": primary_estimator,
        "primary_effect": primary_effect,
        "outcome_scale": "KPI per 1,000 residents",
        "estimators": {
            "itt": {
                **itt,
                "model": "post-period geo mean ~ assignment",
                "assumption": "Random assignment; no interference; outcome and assignment measured consistently.",
            },
            "difference_in_differences": {
                **did,
                "model": "(post geo mean - pre geo mean) ~ assignment",
                "assumption": "Random assignment plus stable measurement and no differential concurrent shocks. Parallel trends is a key diagnostic assumption.",
            },
            "ancova": {
                **ancova,
                "model": "post geo mean ~ assignment + pre geo mean + log population + declared baseline covariates",
                "assumption": "Random assignment, correctly measured pre-treatment covariates and no post-treatment covariate adjustment.",
            },
        },
        "randomization_inference": {
            "status": "ASSESSED",
            "statistic": "absolute unadjusted difference in post-period geo means",
            "p_value": ri_p,
            "permutations": n_permutations,
            "seed": seed,
            "assignment_mechanism_preserved": True,
            "interpretation": "Monte Carlo randomization p-value with add-one correction.",
        },
        "balance": balance_rows,
        "pretrend": pretrend_diagnostic,
        "validity_diagnostics": diagnostics,
        "missingness": {
            "missing_kpi_rows": 0,
            "missing_exposure_rows": 0,
            "missing_spend_rows": 0,
            "excluded_geographies": manifest["planned_exclusions"],
        },
        "warnings": warnings,
        "interpretation": (
            "The estimate is an intention-to-treat effect at the geography level. It is not "
            "automatically transportable to other geographies, time periods or media levels."
        ),
        "_geo_effects": geo_frame,
    }
    result["provenance"] = {
        "manifest_sha256": hashlib.sha256(
            json.dumps(_json_safe(manifest), sort_keys=True).encode("utf-8")
        ).hexdigest(),
        "source_sha256": str(manifest["source"].get("sha256", "")),
        "source_kind": manifest["source"].get("kind"),
        "source_verified_from_file": isinstance(observations_source, (str, Path)),
    }
    if output_dir is not None:
        write_experiment_analysis_outputs(result, output_dir)
    return result


def write_experiment_analysis_outputs(
    result: dict[str, Any],
    output_dir: str | Path,
) -> tuple[Path, Path]:
    """Write machine-readable analysis and one-row-per-geography effects."""
    if result.get("status") not in {"EXPERIMENT_ANALYSIS_COMPLETE", "DESIGN_ONLY"}:
        raise ValueError("Only completed analysis results can be written")
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    analysis = {
        key: value for key, value in result.items() if key != "_geo_effects"
    }
    json_path = output / "experiment_analysis.json"
    csv_path = output / "geo_level_effects.csv"
    json_path.write_text(json.dumps(_json_safe(analysis), indent=2), encoding="utf-8")
    result["_geo_effects"].to_csv(csv_path, index=False)
    pd.DataFrame(result["balance"]).to_csv(output / "balance_diagnostics.csv", index=False)
    write_experiment_readiness_report(analysis, output)
    return json_path, csv_path


def write_experiment_readiness_report(
    result: dict[str, Any],
    output_dir: str | Path,
) -> tuple[Path, Path]:
    """Write the current experiment readiness state without inventing missing data."""
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    json_path = output / "experiment_readiness.json"
    markdown_path = output / "experiment_readiness.md"
    safe_result = _json_safe(result)
    json_path.write_text(json.dumps(safe_result, indent=2, sort_keys=True), encoding="utf-8")

    status = str(result.get("status", "NOT_ASSESSED"))
    warnings = result.get("warnings", [])
    validation = result.get("validation", {})
    lines = [
        "# Experimental readiness",
        "",
        f"**Status: {status}.**",
        "",
        "This report describes the evidence supplied to the experiment analysis command.",
        "It does not create experiment records or convert planning output into observed evidence.",
        "",
    ]
    if status == "NOT_ASSESSED":
        lines.extend(
            [
                "No genuine randomized experiment manifest or geo-week observations were supplied.",
                "Experimental effect, experimental confidence intervals and MMM calibration are not assessed.",
            ]
        )
    elif status == "DATA_INVALID":
        lines.extend(["The supplied manifest or observation data failed validation.", ""])
        for issue in result.get("issues", validation.get("issues", [])):
            lines.append(f"- {issue}")
    elif status == "DESIGN_ONLY":
        lines.extend(
            [
                "The supplied records are a hypothetical design or synthetic test fixture.",
                "They cannot contribute to the real experiment evidence registry or establish causal lift.",
            ]
        )
    elif status == "DATA_VALID":
        lines.extend(
            [
                "The records passed structural and provenance checks.",
                "Structural validity does not prove randomization integrity, absence of interference or causal validity.",
            ]
        )
    elif status == "EXPERIMENT_ANALYSIS_COMPLETE":
        lines.extend(
            [
                "Geo-level ITT, ANCOVA, difference-in-differences and randomization-inference outputs were generated.",
                "Independent review of the original randomization protocol, contamination and measurement is still required.",
            ]
        )
    elif status == "NOT_COMPARABLE":
        lines.extend(["The supplied experiment and MMM posterior do not represent the same estimand.", ""])
        for reason in result.get("reasons", []):
            lines.append(f"- {reason}")
    elif status in {"CALIBRATION_COMPLETE", "CALIBRATION_FAILED"}:
        lines.extend(
            [
                "An aligned experimental and MMM posterior comparison was calculated.",
                "This status does not establish calibration across other channels, geographies or time periods.",
            ]
        )
    if warnings:
        lines.extend(["", "## Warnings", ""])
        lines.extend(f"- {warning}" for warning in warnings)
    lines.extend(
        [
            "",
            "No real experiment is inferred from simulated panel data or test fixtures.",
            "The project decision-use status remains NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS.",
            "",
        ]
    )
    markdown_path.write_text("\n".join(lines), encoding="utf-8")
    return json_path, markdown_path


def register_experiment_evidence(
    analysis_result: dict[str, Any],
    manifest_source: Mapping[str, Any] | str | Path,
    registry_path: str | Path,
    *,
    observations_source: str | Path | None = None,
    reviewed_by: str | None = None,
    review_reference: str | None = None,
    reviewed_at: str | None = None,
) -> Path:
    """Append a completed genuine experiment to an explicit evidence registry."""
    manifest = _read_manifest(manifest_source)
    if manifest is None:
        raise ValueError("An experiment manifest is required for evidence registration")
    if manifest.get("synthetic") is not False or manifest.get("design_only") is not False:
        raise ValueError("Synthetic or design-only material cannot enter the evidence registry")
    expected_manifest_hash = hashlib.sha256(
        json.dumps(_json_safe(manifest), sort_keys=True).encode("utf-8")
    ).hexdigest()
    source = manifest.get("source")
    if not isinstance(source, Mapping):
        raise ValueError("The experiment manifest must contain a provenance object")
    provenance = analysis_result.get("provenance", {})
    if not isinstance(provenance, Mapping):
        raise ValueError("Analysis provenance is missing or malformed")
    if provenance.get("manifest_sha256") != expected_manifest_hash:
        raise ValueError("Analysis provenance does not match the supplied experiment manifest")
    if provenance.get("source_sha256") != str(source.get("sha256", "")):
        raise ValueError("Analysis source checksum does not match the supplied experiment manifest")
    if provenance.get("source_verified_from_file") is not True:
        raise ValueError("The original experiment observation file must be checksum-verified before registration")
    if provenance.get("source_kind") != "observed_experiment":
        raise ValueError("Only provenance records marked observed_experiment can be registered")
    if analysis_result.get("status") != "EXPERIMENT_ANALYSIS_COMPLETE":
        raise ValueError("Only completed analysis of genuine observations can be registered")
    if analysis_result.get("synthetic") is not False:
        raise ValueError("Only analyses explicitly marked synthetic=false can be registered")
    if analysis_result.get("evidence_eligible") is not False or analysis_result.get(
        "review_status"
    ) != "NOT_REVIEWED" or "independent_review" in analysis_result:
        raise ValueError("Only an untouched, not-yet-reviewed analysis can be registered")
    if not isinstance(observations_source, (str, Path)) or not Path(observations_source).is_file():
        raise ValueError(
            "Registration requires the original observation CSV so the analysis can be recomputed."
        )
    n_permutations = analysis_result.get("n_permutations")
    inference_seed = analysis_result.get("random_seed_for_randomization_inference")
    if (
        isinstance(n_permutations, bool)
        or not isinstance(n_permutations, int)
        or n_permutations < 99
        or isinstance(inference_seed, bool)
        or not isinstance(inference_seed, int)
    ):
        raise ValueError("Analysis is missing valid randomization-inference settings")
    recomputed = analyze_randomized_experiment(
        manifest,
        observations_source,
        n_permutations=n_permutations,
        seed=inference_seed,
    )
    if recomputed.get("status") != "EXPERIMENT_ANALYSIS_COMPLETE":
        raise ValueError("The original observation file no longer produces a complete genuine analysis")
    submitted_payload = {
        key: value for key, value in analysis_result.items() if not key.startswith("_")
    }
    recomputed_payload = {
        key: value for key, value in recomputed.items() if not key.startswith("_")
    }
    submitted_hash = hashlib.sha256(
        json.dumps(_json_safe(submitted_payload), sort_keys=True).encode("utf-8")
    ).hexdigest()
    recomputed_hash = hashlib.sha256(
        json.dumps(_json_safe(recomputed_payload), sort_keys=True).encode("utf-8")
    ).hexdigest()
    if submitted_hash != recomputed_hash:
        raise ValueError(
            "Submitted analysis does not match a fresh recomputation from the checksum-verified observation CSV."
        )
    if not all(
        isinstance(value, str) and value.strip()
        for value in (reviewed_by, review_reference, reviewed_at)
    ):
        raise ValueError(
            "Independent registration requires reviewed_by, review_reference and reviewed_at"
        )
    _date(reviewed_at, "reviewed_at")
    destination = Path(registry_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    records = []
    if destination.is_file():
        records = json.loads(destination.read_text(encoding="utf-8"))
        if not isinstance(records, list) or any(
            not isinstance(record, dict) for record in records
        ):
            raise ValueError("Evidence registry must contain a JSON list of objects")
    experiment_id = str(manifest["experiment_id"])
    if any(str(record.get("experiment_id")) == experiment_id for record in records):
        raise ValueError(f"Experiment {experiment_id!r} is already registered")
    review_record = {
        "reviewed_by": reviewed_by.strip(),
        "review_reference": review_reference.strip(),
        "reviewed_at": _date(reviewed_at, "reviewed_at").date().isoformat(),
    }
    analysis_result["evidence_eligible"] = True
    analysis_result["review_status"] = "INDEPENDENTLY_REVIEWED"
    analysis_result["independent_review"] = review_record
    records.append(
        {
            "experiment_id": experiment_id,
            "version": int(manifest["version"]),
            "status": "INDEPENDENTLY_REVIEWED",
            "synthetic": False,
            "source": manifest["source"],
            "manifest_sha256": expected_manifest_hash,
            "pre_analysis_plan_reference": manifest["pre_analysis_plan_reference"],
            "review": review_record,
            "analysis_file_hash": hashlib.sha256(
                json.dumps(
                    _json_safe({
                        key: value
                        for key, value in analysis_result.items()
                        if not key.startswith("_")
                    }),
                    sort_keys=True,
                ).encode("utf-8")
            ).hexdigest(),
        }
    )
    destination.write_text(
        json.dumps(_json_safe(records), indent=2, sort_keys=True),
        encoding="utf-8",
    )
    return destination
