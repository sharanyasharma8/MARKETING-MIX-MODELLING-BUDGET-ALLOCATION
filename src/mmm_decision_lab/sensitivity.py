"""One-factor-at-a-time Meridian sensitivity analysis for the MMM decision lab.

The default matrix changes one modelling assumption at a time from the documented
geometric / 8-week / Hill / default-prior reference model. It includes separate
sensitivity cases for the ROI, adstock-decay and Hill half-saturation priors. This
keeps comparisons interpretable and avoids an unnecessary full-factorial MCMC grid.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pandas as pd

from mmm_decision_lab.config import (
    CHANNELS,
    DEFAULT_HOLDOUT_WEEKS,
    PROFILES,
    REQUIRED_COLUMNS,
    SOURCE_COMMIT,
    SOURCE_GIT_BLOB_SHA1,
    TIME_COLUMN,
)
from mmm_decision_lab.meridian_model import build_meridian_input
from mmm_decision_lab.provenance import (
    build_primary_model_comparison,
    canonical_panel_provenance,
)

CONFIDENCE_LEVEL = 0.90
R_HAT_THRESHOLD = 1.01
ALLOCATION_SHARE_TOLERANCE = 0.05
ROI_RANK_TOLERANCE = 1

# Meridian's supported sequential-chain mode reduces peak sampler memory while
# preserving the total number of chains and draws in the standard profile.
POSTERIOR_CHAIN_BATCH_SIZE = 1
PRIOR_SAMPLE_BATCH_SIZE = 10
POSTERIOR_RECONSTRUCTION_BATCH_SIZE = 5
POSTERIOR_PARALLEL_ITERATIONS = 1


def posterior_chain_batches(total_chains: int) -> list[int]:
    """Split a requested chain count into one-chain Meridian sampler batches."""
    if isinstance(total_chains, bool) or total_chains < 1:
        raise ValueError("total_chains must be a positive integer")
    return [POSTERIOR_CHAIN_BATCH_SIZE] * total_chains


@dataclass(frozen=True)
class PriorAssumption:
    """LogNormal ROI-prior parameters (loc and scale are on log scale)."""

    name: str
    loc: float
    scale: float
    rationale: str


@dataclass(frozen=True)
class AdstockPriorAssumption:
    """Beta prior parameters for the paid-media geometric decay parameter."""

    name: str
    concentration1: float
    concentration0: float
    rationale: str


@dataclass(frozen=True)
class SaturationPriorAssumption:
    """Truncated-normal prior parameters for the paid-media Hill half-saturation."""

    name: str
    loc: float
    scale: float
    low: float
    high: float
    rationale: str


@dataclass(frozen=True)
class SensitivityScenario:
    """A fully specified model variant relative to the common source panel."""

    scenario_id: str
    description: str
    adstock: str
    max_lag: int
    saturation: str
    prior: PriorAssumption
    adstock_prior: AdstockPriorAssumption | None = None
    saturation_prior: SaturationPriorAssumption | None = None


DEFAULT_ROI_PRIOR = PriorAssumption(
    name="default",
    loc=0.2,
    scale=0.9,
    rationale="Meridian's documented default LogNormal(0.2, 0.9) ROI prior.",
)

# A lower prior centre and a wider prior are changed separately. Both are
# deliberate sensitivity assumptions, not empirically calibrated business beliefs.
LOWER_CENTRE_ROI_PRIOR = PriorAssumption(
    name="lower_centre",
    loc=0.0,
    scale=0.9,
    rationale="Same log-scale spread as default, with a lower prior ROI centre.",
)
WIDER_ROI_PRIOR = PriorAssumption(
    name="wider",
    loc=0.2,
    scale=1.2,
    rationale="Same log-scale centre as default, with greater prior dispersion.",
)

# These are one-factor sensitivity assumptions, not estimated or calibrated priors.
# Beta(2, 2) concentrates alpha_m around 0.5 relative to Meridian's Uniform(0, 1).
CENTRED_ADSTOCK_PRIOR = AdstockPriorAssumption(
    name="beta_2_2",
    concentration1=2.0,
    concentration0=2.0,
    rationale="Sensitivity to a decay prior centred at 0.5 with less mass near 0 and 1.",
)
LATER_SATURATION_PRIOR = SaturationPriorAssumption(
    name="shifted_truncated_normal",
    loc=1.2,
    scale=0.8,
    low=0.1,
    high=10.0,
    rationale="Shifts the half-saturation prior centre from 0.8 to 1.2 media units on Meridian's scaled axis.",
)


def build_sensitivity_matrix() -> list[SensitivityScenario]:
    """Return the complete, ordered, one-factor-at-a-time comparison matrix."""
    return [
        SensitivityScenario(
            scenario_id="reference_geometric_lag8_hill_default_prior",
            description="Reference specification used as the comparison anchor.",
            adstock="geometric",
            max_lag=8,
            saturation="hill",
            prior=DEFAULT_ROI_PRIOR,
        ),
        SensitivityScenario(
            scenario_id="binomial_lag8_hill_default_prior",
            description="Changes adstock decay only: geometric to binomial.",
            adstock="binomial",
            max_lag=8,
            saturation="hill",
            prior=DEFAULT_ROI_PRIOR,
        ),
        SensitivityScenario(
            scenario_id="geometric_lag4_hill_default_prior",
            description="Changes maximum lag only: 8 to 4 weeks.",
            adstock="geometric",
            max_lag=4,
            saturation="hill",
            prior=DEFAULT_ROI_PRIOR,
        ),
        SensitivityScenario(
            scenario_id="geometric_lag12_hill_default_prior",
            description="Changes maximum lag only: 8 to 12 weeks.",
            adstock="geometric",
            max_lag=12,
            saturation="hill",
            prior=DEFAULT_ROI_PRIOR,
        ),
        SensitivityScenario(
            scenario_id="geometric_lag8_no_saturation_default_prior",
            description="Changes saturation only: Hill to linear (none).",
            adstock="geometric",
            max_lag=8,
            saturation="none",
            prior=DEFAULT_ROI_PRIOR,
        ),
        SensitivityScenario(
            scenario_id="geometric_lag8_hill_lower_centre_prior",
            description="Changes ROI-prior location only; scale remains 0.9.",
            adstock="geometric",
            max_lag=8,
            saturation="hill",
            prior=LOWER_CENTRE_ROI_PRIOR,
        ),
        SensitivityScenario(
            scenario_id="geometric_lag8_hill_wider_prior",
            description="Changes ROI-prior scale only; location remains 0.2.",
            adstock="geometric",
            max_lag=8,
            saturation="hill",
            prior=WIDER_ROI_PRIOR,
        ),
        SensitivityScenario(
            scenario_id="geometric_lag8_hill_beta_alpha_prior",
            description="Changes the paid-media adstock alpha prior only: Uniform(0, 1) to Beta(2, 2).",
            adstock="geometric",
            max_lag=8,
            saturation="hill",
            prior=DEFAULT_ROI_PRIOR,
            adstock_prior=CENTRED_ADSTOCK_PRIOR,
        ),
        SensitivityScenario(
            scenario_id="geometric_lag8_hill_later_ec_prior",
            description="Changes the paid-media Hill half-saturation prior location only: 0.8 to 1.2.",
            adstock="geometric",
            max_lag=8,
            saturation="hill",
            prior=DEFAULT_ROI_PRIOR,
            saturation_prior=LATER_SATURATION_PRIOR,
        ),
    ]


def _load_meridian_components() -> SimpleNamespace:
    """Load optional Meridian/JAX dependencies only when a model run is requested."""
    try:
        import arviz
        import tensorflow_probability.substrates.jax as tfp_jax
        from meridian import constants
        from meridian.analysis import optimizer, visualizer
        from meridian.analysis.review import reviewer
        from meridian.data import data_frame_input_data_builder
        from meridian.model import model, prior_distribution, spec
    except ImportError as exc:  # pragma: no cover - depends on optional heavy extra
        raise RuntimeError(
            "Google Meridian is not installed. Use Python 3.11/3.12 and run "
            "python -m pip install -e '.[mmm,dev]'."
        ) from exc

    return SimpleNamespace(
        arviz=arviz,
        tfp_jax=tfp_jax,
        constants=constants,
        optimizer=optimizer,
        visualizer=visualizer,
        reviewer=reviewer,
        data_frame_input_data_builder=data_frame_input_data_builder,
        model=model,
        prior_distribution=prior_distribution,
        spec=spec,
    )


def _frame_from_result(value: Any) -> pd.DataFrame:
    """Normalize Meridian/pandas/xarray outputs to a flat DataFrame."""
    if value is None:
        return pd.DataFrame()
    if isinstance(value, pd.DataFrame):
        return value.reset_index(drop=True).copy()
    if hasattr(value, "to_dataframe"):
        frame = value.to_dataframe()
        if isinstance(frame.index, pd.MultiIndex) or frame.index.name:
            return frame.reset_index()
        return frame.reset_index(drop=True)
    if isinstance(value, dict):
        try:
            return pd.DataFrame(value)
        except ValueError:
            return pd.DataFrame([value])
    return pd.DataFrame([{"value": str(value)}])


def _write_frame(value: Any, path: Path) -> pd.DataFrame:
    frame = _frame_from_result(value)
    if not frame.empty:
        frame.to_csv(path, index=False)
    else:
        path.write_text("", encoding="utf-8")
    return frame


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(
        json.dumps(payload, indent=2, default=str, allow_nan=True),
        encoding="utf-8",
    )


def _data_fingerprint(frame: pd.DataFrame) -> str:
    """Return the shared, versioned canonical panel fingerprint."""
    return canonical_panel_provenance(frame)["canonical_panel_sha256"]


def _metric_value(
    table: pd.DataFrame,
    channel: str,
    distribution: str,
    metric: str,
    variable: str,
) -> float:
    """Read one paid-channel summary value from Meridian's summary xarray table."""
    if table.empty or variable not in table.columns:
        return float("nan")
    channel_col = next((c for c in ("channel", "media_channel") if c in table.columns), None)
    if channel_col is None or "metric" not in table.columns or "distribution" not in table.columns:
        return float("nan")
    metric_aliases = {
        "ci_lo": {"ci_lo", "ci_low", "ci_lower"},
        "ci_hi": {"ci_hi", "ci_high", "ci_upper"},
        "mean": {"mean"},
    }
    wanted = metric_aliases.get(metric, {metric})
    mask = (
        table[channel_col].astype(str).eq(str(channel))
        & table["distribution"].astype(str).str.lower().eq(distribution)
        & table["metric"].astype(str).str.lower().isin(wanted)
    )
    values = pd.to_numeric(table.loc[mask, variable], errors="coerce").dropna()
    return float(values.mean()) if not values.empty else float("nan")


def _channel_metrics(summary: Any, scenario: SensitivityScenario) -> pd.DataFrame:
    """Extract 90% prior/posterior ROI and mROI intervals and prior movement."""
    table = _frame_from_result(summary)
    records: list[dict[str, Any]] = []
    for channel in CHANNELS:
        record: dict[str, Any] = {"scenario_id": scenario.scenario_id, "channel": channel}
        for metric_name in ("roi", "mroi"):
            for distribution in ("prior", "posterior"):
                for statistic in ("mean", "ci_lo", "ci_hi"):
                    field = f"{distribution}_{metric_name}_{statistic}"
                    record[field] = _metric_value(
                        table, channel, distribution, statistic, metric_name
                    )

            prior_mean = record[f"prior_{metric_name}_mean"]
            posterior_mean = record[f"posterior_{metric_name}_mean"]
            prior_width = (
                record[f"prior_{metric_name}_ci_hi"] - record[f"prior_{metric_name}_ci_lo"]
            )
            posterior_width = (
                record[f"posterior_{metric_name}_ci_hi"]
                - record[f"posterior_{metric_name}_ci_lo"]
            )
            record[f"{metric_name}_prior_to_posterior_shift"] = (
                posterior_mean - prior_mean
                if np.isfinite(prior_mean) and np.isfinite(posterior_mean)
                else np.nan
            )
            record[f"{metric_name}_prior_to_posterior_shift_pct"] = (
                (posterior_mean / prior_mean - 1.0) * 100.0
                if np.isfinite(prior_mean) and prior_mean != 0 and np.isfinite(posterior_mean)
                else np.nan
            )
            record[f"{metric_name}_prior_ci_width"] = prior_width
            record[f"{metric_name}_posterior_ci_width"] = posterior_width
            record[f"{metric_name}_ci_width_change_pct"] = (
                (posterior_width / prior_width - 1.0) * 100.0
                if np.isfinite(prior_width) and prior_width > 0 and np.isfinite(posterior_width)
                else np.nan
            )
        records.append(record)

    result = pd.DataFrame.from_records(records)
    for metric_name in ("roi", "mroi"):
        result[f"{metric_name}_rank"] = result[f"posterior_{metric_name}_mean"].rank(
            method="min", ascending=False
        )
    return result


def _allocation_summary(value: Any, scenario_id: str) -> pd.DataFrame:
    """Extract optimized training-window spend and allocation share by paid channel."""
    table = _frame_from_result(value)
    columns = ["scenario_id", "channel", "optimized_spend", "allocation_share"]
    if table.empty:
        return pd.DataFrame(columns=columns)

    channel_col = next((c for c in ("channel", "media_channel") if c in table.columns), None)
    if channel_col is None:
        return pd.DataFrame(columns=columns)

    if "distribution" in table.columns:
        posterior_mask = table["distribution"].astype(str).str.lower().eq("posterior")
        if posterior_mask.any():
            table = table.loc[posterior_mask].copy()
    if "metric" in table.columns:
        mean_mask = table["metric"].astype(str).str.lower().eq("mean")
        if mean_mask.any():
            table = table.loc[mean_mask].copy()

    spend_col = next((c for c in ("spend", "optimized_spend") if c in table.columns), None)
    share_col = next(
        (
            c
            for c in ("pct_of_spend", "percentage_of_spend", "spend_share", "allocation_share")
            if c in table.columns
        ),
        None,
    )
    if spend_col is None and share_col is None:
        return pd.DataFrame(columns=columns)

    table = table.loc[table[channel_col].astype(str).isin(CHANNELS)].copy()
    output = pd.DataFrame({"channel": table[channel_col].astype(str)})
    output["optimized_spend"] = (
        pd.to_numeric(table[spend_col], errors="coerce") if spend_col else np.nan
    )
    output["allocation_share"] = (
        pd.to_numeric(table[share_col], errors="coerce") if share_col else np.nan
    )
    output = output.groupby("channel", as_index=False).mean(numeric_only=True)
    if output["allocation_share"].isna().all() and output["optimized_spend"].notna().any():
        total = output["optimized_spend"].sum()
        if total > 0:
            output["allocation_share"] = output["optimized_spend"] / total
    output["allocation_rank"] = output["allocation_share"].rank(method="min", ascending=False)
    output.insert(0, "scenario_id", scenario_id)
    return output


def _posterior_diagnostic_targets(inference_data: Any):
    """Yield one posterior variable at a time to bound ArviZ's temporary memory."""
    posterior = getattr(inference_data, "posterior", None)
    variable_names = tuple(getattr(posterior, "data_vars", {}))
    if not variable_names:
        # Keep support for lightweight test doubles and older inference-data wrappers.
        yield None, inference_data
        return
    for variable_name in variable_names:
        # xarray Dataset selection is lazy and retains the original chain/draw axes.
        yield variable_name, posterior[[variable_name]]


def _rhat_diagnostics(inference_data: Any, arviz: Any) -> dict[str, Any]:
    """Summarize R-hat, bulk ESS and NUTS divergences without hiding failures.

    ArviZ can materialize rank-normalized temporary arrays for every posterior
    variable in one call. On this geo panel that creates an avoidable memory peak
    after sampling. Evaluate each variable separately; the statistic and all
    posterior draws remain unchanged, while only one variable's temporary arrays
    need to be resident at a time.
    """
    result: dict[str, Any] = {
        "method": "ArviZ rank-normalized R-hat",
        "rhat_threshold": R_HAT_THRESHOLD,
        "max_rhat": None,
        "median_rhat": None,
        "parameters_over_threshold": None,
        "divergences": None,
        "status": "not_assessed",
        "bulk_ess_method": "ArviZ bulk effective sample size",
        "bulk_ess_status": "not_assessed",
        "bulk_ess_min": None,
        "bulk_ess_median": None,
        "bulk_ess_parameters_assessed": 0,
    }
    if inference_data is None or arviz is None:
        reason = "Inference data or ArviZ was unavailable."
        result["reason"] = reason
        result["bulk_ess_reason"] = reason
        return result

    try:
        values: list[float] = []
        rhat_records: list[dict[str, Any]] = []
        for variable_name, target in _posterior_diagnostic_targets(inference_data):
            rhat_dataset = arviz.rhat(target, method="rank")
            for name in getattr(rhat_dataset, "data_vars", {}):
                data_array = rhat_dataset[name]
                variable_values = np.asarray(data_array, dtype=float)
                values.extend(variable_values.ravel().tolist())

                # Do not convert an xarray Dataset to a DataFrame here. ArviZ
                # legitimately returns scalar (0-D) variables for global
                # parameters, and xarray Dataset.to_dataframe() raises
                # "no valid index for a 0-dimensional object" for that case.
                # Emit one row per value directly, retaining coordinate labels
                # whenever the diagnostic variable has named dimensions.
                dimensions = tuple(getattr(data_array, "dims", ()))
                if len(dimensions) != variable_values.ndim:
                    dimensions = tuple(
                        f"index_{axis}" for axis in range(variable_values.ndim)
                    )
                coordinates = getattr(data_array, "coords", {})
                indices = np.ndindex(variable_values.shape) if variable_values.ndim else [()]
                for index in indices:
                    record: dict[str, Any] = {"variable": variable_name or name}
                    for axis, position in enumerate(index):
                        dimension = dimensions[axis]
                        coordinate_value: Any = int(position)
                        try:
                            coordinate_values = np.asarray(coordinates[dimension]).reshape(-1)
                            if position < len(coordinate_values):
                                coordinate_value = coordinate_values[position]
                        except (KeyError, TypeError, ValueError, IndexError):
                            pass
                        if hasattr(coordinate_value, "item"):
                            coordinate_value = coordinate_value.item()
                        if not isinstance(coordinate_value, (str, int, float, bool)):
                            coordinate_value = str(coordinate_value)
                        record[dimension] = coordinate_value

                    raw_rhat = float(variable_values[index]) if variable_values.ndim else float(variable_values)
                    record["r_hat"] = raw_rhat if np.isfinite(raw_rhat) else None
                    record["rhat_status"] = "assessed" if np.isfinite(raw_rhat) else "undefined"
                    rhat_records.append(record)

            # Release the variable-specific diagnostic arrays before moving on.
            del rhat_dataset, target

        finite = np.asarray([value for value in values if np.isfinite(value)], dtype=float)
        result["rhat_parameters_assessed"] = int(finite.size)
        result["rhat_parameters_unassessed"] = int(len(values) - finite.size)
        if finite.size:
            result["max_rhat"] = float(finite.max())
            result["median_rhat"] = float(np.median(finite))
            result["parameters_over_threshold"] = int(np.sum(finite > R_HAT_THRESHOLD))
        else:
            result["reason"] = "ArviZ returned no finite rank-normalized R-hat values."

        sample_stats = getattr(inference_data, "sample_stats", None)
        if sample_stats is not None and "diverging" in sample_stats:
            result["divergences"] = int(np.asarray(sample_stats["diverging"]).sum())

        if result["max_rhat"] is not None:
            if (
                result["max_rhat"] <= R_HAT_THRESHOLD
                and result["parameters_over_threshold"] == 0
                and result["rhat_parameters_unassessed"] == 0
                and result["divergences"] == 0
            ):
                result["status"] = "rhat_within_threshold"
            else:
                result["status"] = "review_required"
        result["rhat_table"] = rhat_records
    except Exception as exc:  # diagnostics must be visible, not silently treated as pass
        result["status"] = "error"
        result["reason"] = f"{type(exc).__name__}: {exc}"

    try:
        ess_values: list[float] = []
        for _, target in _posterior_diagnostic_targets(inference_data):
            ess_dataset = arviz.ess(target, method="bulk")
            for name in getattr(ess_dataset, "data_vars", {}):
                ess_values.extend(
                    np.asarray(ess_dataset[name], dtype=float).ravel().tolist()
                )
            del ess_dataset, target

        finite_ess = np.asarray(
            [value for value in ess_values if np.isfinite(value)], dtype=float
        )
        if finite_ess.size:
            result["bulk_ess_status"] = "assessed"
            result["bulk_ess_min"] = float(finite_ess.min())
            result["bulk_ess_median"] = float(np.median(finite_ess))
            result["bulk_ess_parameters_assessed"] = int(finite_ess.size)
        else:
            result["bulk_ess_reason"] = "ArviZ returned no finite bulk-ESS values."
    except Exception as exc:  # keep ESS failures visible; do not relabel R-hat or health
        result["bulk_ess_status"] = "error"
        result["bulk_ess_reason"] = f"{type(exc).__name__}: {exc}"

    return result


def _health_summary(health: Any) -> dict[str, Any]:
    """Convert Meridian's native model-review summary to JSON-safe fields."""
    return {
        "overall_status": str(getattr(health, "overall_status", "unknown")),
        "summary_message": str(getattr(health, "summary_message", "")),
        "health_score": _json_number(getattr(health, "health_score", None)),
        "checks_status": {
            str(key): str(value)
            for key, value in getattr(health, "checks_status", {}).items()
        },
        "channel_calibration_status": {
            str(key): str(value)
            for key, value in getattr(health, "channel_calibration_status", {}).items()
        },
        "experimental_calibration_claimed": False,
    }


def _json_number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if np.isfinite(number) else None


def _run_scenario(
    frame: pd.DataFrame,
    scenario: SensitivityScenario,
    components: SimpleNamespace,
    output_dir: Path,
    holdout_start: str,
    holdout_end: str,
    training_end: str,
    training_dates: list[str],
    profile_name: str,
    seed: int,
    spend_constraint: float,
) -> dict[str, Any]:
    """Fit one Meridian variant and write its diagnostic and decision artifacts."""
    scenario_dir = output_dir / "scenarios" / scenario.scenario_id
    scenario_dir.mkdir(parents=True, exist_ok=True)
    sampling = PROFILES[profile_name]
    holdout = components.spec.HoldoutSpec(
        spec=[components.spec.DateRange(start_date=holdout_start, end_date=holdout_end)]
    )

    prior_distribution = components.tfp_jax.distributions.LogNormal(
        np.float64(scenario.prior.loc),
        np.float64(scenario.prior.scale),
        name=components.constants.ROI_M,
    )
    prior_arguments = {"roi_m": prior_distribution}
    if scenario.adstock_prior is not None:
        prior_arguments["alpha_m"] = components.tfp_jax.distributions.Beta(
            np.float64(scenario.adstock_prior.concentration1),
            np.float64(scenario.adstock_prior.concentration0),
            name=components.constants.ALPHA_M,
        )
    if scenario.saturation_prior is not None:
        prior_arguments["ec_m"] = components.tfp_jax.distributions.TruncatedNormal(
            np.float64(scenario.saturation_prior.loc),
            np.float64(scenario.saturation_prior.scale),
            np.float64(scenario.saturation_prior.low),
            np.float64(scenario.saturation_prior.high),
            name=components.constants.EC_M,
        )
    prior = components.prior_distribution.PriorDistribution(**prior_arguments)
    model_spec = components.spec.ModelSpec(
        prior=prior,
        holdout=holdout,
        max_lag=scenario.max_lag,
        adstock_decay_spec=scenario.adstock,
        saturation_spec=scenario.saturation,
        media_prior_type="roi",
    )

    data = build_meridian_input(frame, components.data_frame_input_data_builder)
    meridian_model = components.model.Meridian(input_data=data, model_spec=model_spec)
    meridian_model.sample_prior(
        sampling.prior_draws,
        seed=seed,
        batch_size=PRIOR_SAMPLE_BATCH_SIZE,
    )
    meridian_model.sample_posterior(
        n_chains=posterior_chain_batches(sampling.chains),
        n_adapt=sampling.adapt,
        n_burnin=sampling.burnin,
        n_keep=sampling.draws,
        seed=seed,
        reconstruction_batch_size=POSTERIOR_RECONSTRUCTION_BATCH_SIZE,
        parallel_iterations=POSTERIOR_PARALLEL_ITERATIONS,
    )

    errors: list[str] = []
    roi_metrics = pd.DataFrame()
    predictive_frame = pd.DataFrame()
    allocation_frame = pd.DataFrame()
    health_summary: dict[str, Any] = {"overall_status": "not_run"}

    try:
        media_summary = components.visualizer.MediaSummary(
            meridian_model,
            confidence_level=CONFIDENCE_LEVEL,
            selected_times=training_dates,
        )
        paid_metrics = media_summary.get_paid_summary_metrics(aggregate_times=True)
        roi_metrics = _channel_metrics(paid_metrics, scenario)
        required_metrics = [
            f"{distribution}_{metric}_{statistic}"
            for metric in ("roi", "mroi")
            for distribution in ("prior", "posterior")
            for statistic in ("mean", "ci_lo", "ci_hi")
        ]
        missing_metrics = [
            column
            for column in required_metrics
            if column not in roi_metrics
            or not np.isfinite(roi_metrics[column].to_numpy(dtype=float)).any()
        ]
        if missing_metrics:
            raise ValueError(f"Meridian summary is missing finite channel metrics: {missing_metrics}")
        roi_metrics.to_csv(scenario_dir / "channel_roi_mroi.csv", index=False)
        _write_frame(
            media_summary.summary_table(
                include_prior=True,
                include_posterior=True,
                include_non_paid_channels=False,
            ),
            scenario_dir / "channel_summary_formatted.csv",
        )
    except Exception as exc:
        errors.append(f"ROI/mROI summary: {type(exc).__name__}: {exc}")

    try:
        diagnostics = components.visualizer.ModelDiagnostics(meridian_model)
        predictive_frame = _write_frame(
            diagnostics.predictive_accuracy_table(),
            scenario_dir / "predictive_accuracy.csv",
        )
        if predictive_frame.empty:
            raise ValueError("Meridian returned an empty predictive-accuracy table")
        predictive_frame.insert(0, "scenario_id", scenario.scenario_id)
        predictive_frame.to_csv(scenario_dir / "predictive_accuracy.csv", index=False)
    except Exception as exc:
        errors.append(f"Predictive accuracy: {type(exc).__name__}: {exc}")

    try:
        health = components.reviewer.ModelReviewer(meridian_model).run()
        health_summary = _health_summary(health)
    except Exception as exc:
        health_summary = {
            "overall_status": "error",
            "summary_message": f"{type(exc).__name__}: {exc}",
            "experimental_calibration_claimed": False,
        }
        errors.append(f"ModelReviewer: {type(exc).__name__}: {exc}")

    rhat_summary = _rhat_diagnostics(
        getattr(meridian_model, "inference_data", None),
        getattr(components, "arviz", None),
    )
    if rhat_summary["status"] in {"error", "not_assessed"}:
        errors.append(f"R-hat diagnostics: {rhat_summary.get('reason', 'not assessed')}")
    if rhat_summary["bulk_ess_status"] != "assessed":
        errors.append(
            "Bulk ESS diagnostics: "
            f"{rhat_summary.get('bulk_ess_reason', 'not assessed')}"
        )

    try:
        optimized = components.optimizer.BudgetOptimizer(meridian_model).optimize(
            start_date=pd.Timestamp(training_dates[0]).date().isoformat(),
            end_date=training_end,
            fixed_budget=True,
            spend_constraint_lower=spend_constraint,
            spend_constraint_upper=spend_constraint,
        )
        optimized_frame = _write_frame(
            optimized.optimized_data, scenario_dir / "optimized_budget_raw.csv"
        )
        allocation_frame = _allocation_summary(optimized_frame, scenario.scenario_id)
        if allocation_frame.empty:
            raise ValueError(
                "Optimizer output did not expose channel-level optimized spend or allocation share"
            )
        allocation_frame.to_csv(scenario_dir / "optimized_budget_by_channel.csv", index=False)
        _write_frame(optimized.nonoptimized_data, scenario_dir / "nonoptimized_budget_raw.csv")
    except Exception as exc:
        errors.append(f"Budget optimization: {type(exc).__name__}: {exc}")

    health_label = (
        str(health_summary.get("overall_status", ""))
        .rsplit(".", maxsplit=1)[-1]
        .strip()
        .casefold()
    )
    health_passed = health_label in {"pass", "passed", "healthy", "good"}
    bulk_ess_min = _json_number(rhat_summary.get("bulk_ess_min"))
    bulk_ess_passed = (
        rhat_summary["bulk_ess_status"] == "assessed"
        and bulk_ess_min is not None
        and bulk_ess_min > 0
    )
    convergence_passed = (
        rhat_summary["status"] == "rhat_within_threshold"
        and rhat_summary["parameters_over_threshold"] == 0
        and rhat_summary["divergences"] == 0
        and bulk_ess_passed
    )
    decision_evidence_eligible = bool(
        sampling.decision_grade and health_passed and convergence_passed and not errors
    )

    status = "complete" if not errors else "partial"
    scenario_record = {
        **asdict(scenario),
        "scenario_id": scenario.scenario_id,
        "status": status,
        "health_passed": health_passed,
        "convergence_passed": convergence_passed,
        "bulk_ess_passed": bulk_ess_passed,
        "decision_evidence_eligible": decision_evidence_eligible,
        "errors": errors,
        "sampling_profile": profile_name,
        "decision_grade_sampling_profile": sampling.decision_grade,
        "chains": sampling.chains,
        "adapt_draws_per_chain": sampling.adapt,
        "burnin_draws_per_chain": sampling.burnin,
        "kept_draws_per_chain": sampling.draws,
        "prior_draws": sampling.prior_draws,
        "seed": seed,
        "confidence_level": CONFIDENCE_LEVEL,
        "holdout_start": holdout_start,
        "holdout_end": holdout_end,
        "training_end": training_end,
        "health": health_summary,
        "convergence": {key: value for key, value in rhat_summary.items() if key != "rhat_table"},
    }
    _write_json(scenario_dir / "scenario_manifest.json", scenario_record)
    _write_json(scenario_dir / "model_health.json", health_summary)
    _write_json(scenario_dir / "convergence.json", rhat_summary)

    for result_frame in (roi_metrics, predictive_frame, allocation_frame):
        if not result_frame.empty:
            result_frame["scenario_status"] = status

    return {
        "manifest": scenario_record,
        "roi_metrics": roi_metrics,
        "predictive": predictive_frame,
        "allocation": allocation_frame,
    }


def _stability_table(roi: pd.DataFrame, allocations: pd.DataFrame) -> pd.DataFrame:
    """Describe rank and optimized-share ranges across successful scenario fits."""
    if roi.empty:
        return pd.DataFrame()
    merge_columns = ["scenario_id", "channel", "allocation_share", "allocation_rank"]
    merged = roi.merge(
        allocations[merge_columns]
        if not allocations.empty
        else pd.DataFrame(columns=merge_columns),
        on=["scenario_id", "channel"],
        how="left",
    )
    records: list[dict[str, Any]] = []
    for channel, group in merged.groupby("channel", sort=True):
        roi_ranks = pd.to_numeric(group["roi_rank"], errors="coerce").dropna()
        mroi_ranks = pd.to_numeric(group["mroi_rank"], errors="coerce").dropna()
        shares = pd.to_numeric(group["allocation_share"], errors="coerce").dropna()
        roi_means = pd.to_numeric(group["posterior_roi_mean"], errors="coerce").dropna()
        mroi_means = pd.to_numeric(group["posterior_mroi_mean"], errors="coerce").dropna()
        roi_rank_range = float(roi_ranks.max() - roi_ranks.min()) if len(roi_ranks) else np.nan
        allocation_range = float(shares.max() - shares.min()) if len(shares) else np.nan

        if group["scenario_id"].nunique() < 2:
            classification = "insufficient_scenarios"
        elif np.isfinite(roi_rank_range) and roi_rank_range > ROI_RANK_TOLERANCE:
            classification = "sensitive"
        elif np.isfinite(allocation_range) and allocation_range > ALLOCATION_SHARE_TOLERANCE:
            classification = "sensitive"
        elif np.isfinite(roi_rank_range) and np.isfinite(allocation_range):
            classification = "stable"
        elif np.isfinite(roi_rank_range):
            classification = "ranking_only_stable"
        else:
            classification = "insufficient_metrics"

        allocation_ranks = pd.to_numeric(group["allocation_rank"], errors="coerce").dropna()
        records.append(
            {
                "channel": channel,
                "scenarios_with_roi": int(group["scenario_id"].nunique()),
                "posterior_roi_mean_min": float(roi_means.min()) if len(roi_means) else np.nan,
                "posterior_roi_mean_max": float(roi_means.max()) if len(roi_means) else np.nan,
                "roi_rank_min": float(roi_ranks.min()) if len(roi_ranks) else np.nan,
                "roi_rank_max": float(roi_ranks.max()) if len(roi_ranks) else np.nan,
                "roi_rank_range": roi_rank_range,
                "mroi_rank_range": (
                    float(mroi_ranks.max() - mroi_ranks.min()) if len(mroi_ranks) else np.nan
                ),
                "posterior_mroi_mean_min": float(mroi_means.min()) if len(mroi_means) else np.nan,
                "posterior_mroi_mean_max": float(mroi_means.max()) if len(mroi_means) else np.nan,
                "allocation_share_min": float(shares.min()) if len(shares) else np.nan,
                "allocation_share_max": float(shares.max()) if len(shares) else np.nan,
                "allocation_share_range": allocation_range,
                "allocation_rank_range": (
                    float(allocation_ranks.max() - allocation_ranks.min())
                    if len(allocation_ranks)
                    else np.nan
                ),
                "stability_label": classification,
            }
        )
    return pd.DataFrame.from_records(records)


def _write_analysis_report(
    output_dir: Path,
    run_manifest: dict[str, Any],
    scenario_results: list[dict[str, Any]],
    stability: pd.DataFrame,
) -> None:
    """Write a run-specific report while tolerating absent optional diagnostics.

    Partial/failed runs are common when a remote runner is interrupted. Missing
    nested objects are reported as unavailable rather than crashing the evidence
    aggregator or being interpreted as successful diagnostics.
    """
    manifest_root = run_manifest if isinstance(run_manifest, dict) else {}
    results = scenario_results if isinstance(scenario_results, list) else []
    stability_table = stability if isinstance(stability, pd.DataFrame) else pd.DataFrame()

    def mapping(value: Any) -> dict[str, Any]:
        return value if isinstance(value, dict) else {}

    def sequence(value: Any) -> list[Any]:
        return value if isinstance(value, list) else []

    manifests: list[dict[str, Any]] = []
    for result in results:
        result_map = mapping(result)
        item_manifest = mapping(result_map.get("manifest"))
        if item_manifest:
            manifests.append(item_manifest)

    completed = [item for item in manifests if str(item.get("status", "")).casefold() == "complete"]
    partial = [item for item in manifests if str(item.get("status", "")).casefold() == "partial"]
    failed = [
        item for item in sequence(manifest_root.get("failed_scenarios"))
        if isinstance(item, dict)
    ]
    comparison = mapping(manifest_root.get("primary_model_comparison"))
    profile = str(manifest_root.get("profile") or "unknown")

    def display(key: str) -> str:
        value = manifest_root.get(key)
        return str(value) if value not in (None, "") else "not available"

    lines = [
        "# Sensitivity analysis run report",
        "",
        f"- Evidence profile: **{profile}**",
        f"- Scenario count: **{len(results)}**",
        f"- Complete / partial / failed: **{len(completed)} / {len(partial)} / {len(failed)}**",
        f"- Panel SHA-256: {display('panel_sha256')}",
        f"- Geography count: **{display('geographies')}**",
        f"- Panel dates: **{display('panel_start')} to {display('panel_end')}**",
        f"- Holdout dates: **{display('holdout_start')} to {display('holdout_end')}**",
        f"- Common seed: **{display('seed')}**",
        "",
        f"- Primary-run lineage comparison: **{comparison.get('status', 'not recorded')}**",
        f"- Primary-run comparison note: {comparison.get('message', 'No comparison metadata.')}",
        "",
    ]
    if profile == "smoke":
        lines.extend(
            [
                "> **Smoke-only evidence.** The short sampling profile checks execution and artifact plumbing. "
                "Its posterior values, rankings and allocations are not decision-grade and are not used to "
                "declare channel conclusions stable.",
                "",
            ]
        )
    else:
        lines.extend(
            [
                "> Standard sampling is a prerequisite for interpretation, not an automatic pass. "
                "Review each model's convergence diagnostics and Meridian health checks before relying on "
                "the sensitivity classifications below.",
                "",
            ]
        )

    lines.extend(
        [
            "## Scenario execution",
            "",
            "| Scenario | Adstock | Lag | Saturation | ROI prior | Status | Health | Max R-hat | Evidence eligible |",
            "|---|---:|---:|---|---|---|---|---:|---|",
        ]
    )
    for manifest in manifests:
        convergence = mapping(manifest.get("convergence"))
        health = mapping(manifest.get("health"))
        prior = mapping(manifest.get("prior"))
        lines.append(
            "| {scenario_id} | {adstock} | {max_lag} | {saturation} | "
            "LogNormal({loc}, {scale}) | {status} | {health} | {rhat} | {eligible} |".format(
                scenario_id=manifest.get("scenario_id", "unknown"),
                adstock=manifest.get("adstock", "unknown"),
                max_lag=manifest.get("max_lag", "unknown"),
                saturation=manifest.get("saturation", "unknown"),
                loc=prior.get("loc", "not available"),
                scale=prior.get("scale", "not available"),
                status=manifest.get("status", "unknown"),
                health=health.get("overall_status", "unknown"),
                rhat=convergence.get("max_rhat", "not available"),
                eligible=manifest.get("decision_evidence_eligible", False),
            )
        )

    lines.extend(["", "## Channel robustness", ""])
    if profile == "smoke":
        lines.append("No channel robustness conclusion is drawn from smoke-sampled posterior results.")
    elif stability_table.empty:
        lines.append(
            "No scenario met the standard-sampling, Meridian-health and convergence acceptance gate; "
            "no channel robustness classification is emitted."
        )
    else:
        lines.extend(
            [
                "The labels below are descriptive one-factor-at-a-time stability flags, not a causal validation. "
                f"A rank movement greater than {ROI_RANK_TOLERANCE} places or an optimized allocation-share range "
                f"greater than {ALLOCATION_SHARE_TOLERANCE:.0%} is labelled sensitive. If allocation data are "
                "unavailable, the label is limited to ROI ranking only.",
                "",
                "| Channel | ROI rank range | mROI rank range | Allocation share range | Classification |",
                "|---|---:|---:|---:|---|",
            ]
        )
        for row in stability_table.to_dict(orient="records"):
            lines.append(
                f"| {row.get('channel', 'unknown')} | {row.get('roi_rank_range', 'not available')} | "
                f"{row.get('mroi_rank_range', 'not available')} | "
                f"{row.get('allocation_share_range', 'not available')} | "
                f"{row.get('stability_label', 'not assessed')} |"
            )
    lines.extend(
        [
            "",
            "## Interpretation guardrails",
            "",
            "- ROI and mROI posterior means and 90% credible intervals are exported per scenario in sensitivity_roi_mroi.csv.",
            "- Prior-to-posterior shifts and credible-interval width changes are reported per channel; movement toward the prior is not itself a failure, but weak movement plus wide uncertainty warrants scrutiny.",
            "- Predictive metrics are retained for context only. The final holdout is common to every fit and is never used to choose the specification or optimize the budget.",
            "- No scenario is selected solely for the best holdout score. Interpret predictive performance jointly with convergence, health, prior/posterior movement, ROI uncertainty and allocation stability.",
            "- This one-factor-at-a-time matrix does not estimate interactions between adstock, lag, saturation and prior assumptions.",
            "",
        ]
    )
    if partial:
        lines.extend(["## Partial scenarios", ""])
        for item in partial:
            errors = sequence(item.get("errors"))
            reason = item.get("reason")
            details = "; ".join(str(error) for error in errors) if errors else str(reason or "No validated final artifact was uploaded.")
            lines.append(f"- {item.get('scenario_id', 'unknown')}: {details}")
        lines.append("")
    if failed:
        lines.extend(["## Failed scenarios", ""])
        for item in failed:
            lines.append(
                f"- {item.get('scenario_id', 'unknown')}: "
                f"{item.get('error') or item.get('reason') or 'Scenario execution failed.'}"
            )
        lines.append("")
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "sensitivity_report.md").write_text("\n".join(lines), encoding="utf-8")


def run_sensitivity_analysis(
    frame: pd.DataFrame,
    output_dir: str | Path,
    profile_name: str = "smoke",
    holdout_weeks: int = DEFAULT_HOLDOUT_WEEKS,
    seed: int = 2026,
    spend_constraint: float = 0.30,
    scenario_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Run the controlled Meridian comparison matrix on one immutable panel.

    All scenarios receive the same input frame, geography coverage, chronological
    holdout, training window, sampling profile and prior/posterior random seeds.
    The final holdout is excluded from ROI summaries and budget optimization.
    """
    if profile_name not in PROFILES:
        raise ValueError(f"Unknown sampling profile: {profile_name}")
    if holdout_weeks < 1:
        raise ValueError("holdout_weeks must be at least 1")
    if not 0.0 <= spend_constraint <= 1.0:
        raise ValueError("spend_constraint must be between 0 and 1")
    missing = sorted(set(REQUIRED_COLUMNS) - set(frame.columns))
    if missing:
        raise ValueError(f"Panel is missing required sensitivity-analysis columns: {missing}")

    all_scenarios = build_sensitivity_matrix()
    if scenario_ids is None:
        scenarios = all_scenarios
    else:
        by_id = {scenario.scenario_id: scenario for scenario in all_scenarios}
        unknown = sorted(set(scenario_ids) - set(by_id))
        if unknown:
            raise ValueError(f"Unknown scenario IDs: {unknown}")
        requested = set(scenario_ids)
        scenarios = [scenario for scenario in all_scenarios if scenario.scenario_id in requested]
        if not scenarios:
            raise ValueError("At least one sensitivity scenario must be selected")

    ordered = frame.sort_values(["geo", TIME_COLUMN]).reset_index(drop=True).copy()
    dates = sorted(pd.to_datetime(ordered[TIME_COLUMN]).dropna().unique())
    if len(dates) <= holdout_weeks:
        raise ValueError("holdout_weeks must be shorter than the available history")
    holdout_dates = dates[-holdout_weeks:]
    training_dates = [pd.Timestamp(value).date().isoformat() for value in dates[:-holdout_weeks]]
    holdout_start = pd.Timestamp(holdout_dates[0]).date().isoformat()
    holdout_end = pd.Timestamp(holdout_dates[-1]).date().isoformat()
    training_end = training_dates[-1]
    panel_provenance = canonical_panel_provenance(ordered)
    panel_hash = panel_provenance["canonical_panel_sha256"]
    primary_comparison = build_primary_model_comparison(
        panel_provenance,
        holdout_weeks=holdout_weeks,
        training_end=training_end,
        holdout_start=holdout_start,
        holdout_end=holdout_end,
        seed=seed,
        profile_name=profile_name,
    )
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)

    # Persist the full matrix even when a selected subset is run for a quick check.
    matrix_rows = [
        {
            "scenario_id": scenario.scenario_id,
            "description": scenario.description,
            "adstock": scenario.adstock,
            "max_lag": scenario.max_lag,
            "saturation": scenario.saturation,
            "prior_name": scenario.prior.name,
            "prior_loc": scenario.prior.loc,
            "prior_scale": scenario.prior.scale,
            "prior_rationale": scenario.prior.rationale,
        }
        for scenario in all_scenarios
    ]
    pd.DataFrame(matrix_rows).to_csv(output / "sensitivity_matrix.csv", index=False)
    _write_json(
        output / "sensitivity_matrix.json",
        {"design": "one_factor_at_a_time", "scenarios": [asdict(s) for s in all_scenarios]},
    )

    components = _load_meridian_components()
    results: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    for scenario in scenarios:
        try:
            results.append(
                _run_scenario(
                    frame=ordered,
                    scenario=scenario,
                    components=components,
                    output_dir=output,
                    holdout_start=holdout_start,
                    holdout_end=holdout_end,
                    training_end=training_end,
                    training_dates=training_dates,
                    profile_name=profile_name,
                    seed=seed,
                    spend_constraint=spend_constraint,
                )
            )
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            failed.append({"scenario_id": scenario.scenario_id, "error": error})
            scenario_dir = output / "scenarios" / scenario.scenario_id
            scenario_dir.mkdir(parents=True, exist_ok=True)
            _write_json(
                scenario_dir / "scenario_failure.json",
                {"scenario_id": scenario.scenario_id, "status": "failed", "error": error},
            )

    roi_frames = [item["roi_metrics"] for item in results if not item["roi_metrics"].empty]
    predictive_frames = [item["predictive"] for item in results if not item["predictive"].empty]
    allocation_frames = [item["allocation"] for item in results if not item["allocation"].empty]
    roi = pd.concat(roi_frames, ignore_index=True) if roi_frames else pd.DataFrame()
    predictive = (
        pd.concat(predictive_frames, ignore_index=True)
        if predictive_frames
        else pd.DataFrame()
    )
    allocations = (
        pd.concat(allocation_frames, ignore_index=True)
        if allocation_frames
        else pd.DataFrame()
    )

    for frame_to_write, filename in (
        (predictive, "sensitivity_predictive_accuracy.csv"),
        (roi, "sensitivity_roi_mroi.csv"),
        (allocations, "sensitivity_allocations.csv"),
    ):
        if frame_to_write.empty:
            (output / filename).write_text("", encoding="utf-8")
        else:
            frame_to_write.to_csv(output / filename, index=False)

    eligible_scenarios = {
        item["manifest"]["scenario_id"]
        for item in results
        if item["manifest"].get("decision_evidence_eligible", False)
    }
    stable_roi = (
        roi.loc[roi["scenario_id"].isin(eligible_scenarios)].copy()
        if not roi.empty
        else pd.DataFrame()
    )
    stable_allocations = (
        allocations.loc[allocations["scenario_id"].isin(eligible_scenarios)].copy()
        if not allocations.empty
        else pd.DataFrame()
    )
    stability = _stability_table(stable_roi, stable_allocations)
    if stability.empty:
        (output / "sensitivity_ranking_stability.csv").write_text("", encoding="utf-8")
    else:
        stability.to_csv(output / "sensitivity_ranking_stability.csv", index=False)

    manifest: dict[str, Any] = {
        "framework": "Google Meridian",
        "meridian_version": "pinned by pyproject.toml: google-meridian[schema]==2.2.2",
        "design": "one_factor_at_a_time",
        "profile": profile_name,
        "decision_grade_sampling_profile": PROFILES[profile_name].decision_grade,
        "selected_scenarios": [scenario.scenario_id for scenario in scenarios],
        "scenario_count": len(scenarios),
        "completed_scenarios": sum(item["manifest"]["status"] == "complete" for item in results),
        "partial_scenarios": sum(item["manifest"]["status"] == "partial" for item in results),
        "decision_evidence_eligible_scenarios": sum(
            item["manifest"].get("decision_evidence_eligible", False) for item in results
        ),
        "failed_scenarios": failed,
        "panel_sha256": panel_hash,
        "panel_provenance": panel_provenance,
        "primary_model_comparison": primary_comparison,
        "source_commit": SOURCE_COMMIT,
        "source_git_blob_sha1": SOURCE_GIT_BLOB_SHA1,
        "rows": int(len(ordered)),
        "geographies": int(ordered["geo"].nunique()),
        "weeks": int(len(dates)),
        "panel_start": pd.Timestamp(dates[0]).date().isoformat(),
        "panel_end": pd.Timestamp(dates[-1]).date().isoformat(),
        "geography_ids": sorted(ordered["geo"].astype(str).unique().tolist()),
        "holdout_weeks": holdout_weeks,
        "holdout_start": holdout_start,
        "holdout_end": holdout_end,
        "training_end": training_end,
        "seed": seed,
        "spend_constraint_relative": spend_constraint,
        "optimization_uses_training_period_only": True,
        "roi_summary_uses_training_period_only": True,
        "confidence_level": CONFIDENCE_LEVEL,
        "allocation_share_stability_threshold": ALLOCATION_SHARE_TOLERANCE,
        "roi_rank_stability_threshold_places": ROI_RANK_TOLERANCE,
    }
    _write_json(output / "sensitivity_run_manifest.json", manifest)
    _write_analysis_report(output, manifest, results, stability)
    return {
        "manifest": manifest,
        "scenario_results": results,
        "roi_metrics": roi,
        "predictive": predictive,
        "allocations": allocations,
        "stability": stability,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/raw/geo_all_channels.csv"))
    parser.add_argument("--parquet-cache", type=Path, default=Path("data/processed/meridian_panel.parquet"))
    parser.add_argument("--output", type=Path, default=Path("artifacts/sensitivity"))
    parser.add_argument("--profile", choices=sorted(PROFILES), default="smoke")
    parser.add_argument("--holdout-weeks", type=int, default=DEFAULT_HOLDOUT_WEEKS)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--spend-constraint", type=float, default=0.30)
    parser.add_argument("--scenario-ids", nargs="*", default=None)
    parser.add_argument("--force-data", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the sensitivity matrix as a Python module."""
    args = build_parser().parse_args(argv)
    from mmm_decision_lab.data import download_dataset, load_dataset
    from mmm_decision_lab.quality import validate_panel

    if not args.data.exists() or args.force_data:
        download_dataset(args.data, force=args.force_data)
    frame = load_dataset(args.data, parquet_cache=args.parquet_cache)
    validate_panel(frame)
    result = run_sensitivity_analysis(
        frame,
        output_dir=args.output,
        profile_name=args.profile,
        holdout_weeks=args.holdout_weeks,
        seed=args.seed,
        spend_constraint=args.spend_constraint,
        scenario_ids=args.scenario_ids,
    )
    print(json.dumps(result["manifest"], indent=2, default=str))
    return (
        1
        if result["manifest"]["failed_scenarios"] or result["manifest"]["partial_scenarios"]
        else 0
    )


if __name__ == "__main__":  # pragma: no cover - exercised as a module entry point
    raise SystemExit(main())
