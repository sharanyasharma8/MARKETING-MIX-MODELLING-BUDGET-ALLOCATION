"""Google Meridian model setup, sampling, diagnostics and post-modeling."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from mmm_decision_lab.config import (
    CHANNELS,
    CONTROL_COLUMNS,
    DEFAULT_HOLDOUT_WEEKS,
    DEFAULT_MAX_LAG_WEEKS,
    MEDIA_COLUMNS,
    NON_MEDIA_TREATMENTS,
    ORGANIC_MEDIA_COLUMNS,
    PROFILES,
    REVENUE_PER_KPI_COLUMN,
    SPEND_COLUMNS,
    TIME_COLUMN,
)


def _meridian_imports() -> tuple[Any, ...]:
    try:
        from meridian.analysis import analyzer, optimizer, summarizer, visualizer
        from meridian.analysis.review import reviewer
        from meridian.data import data_frame_input_data_builder
        from meridian.model import model, progress, spec
        from meridian.schema.serde import meridian_serde
    except ImportError as exc:  # pragma: no cover - optional heavy dependency
        raise RuntimeError(
            "Google Meridian is not installed. Use Python 3.11/3.12 and run "
            "python -m pip install -e '.[mmm]'."
        ) from exc
    return (
        analyzer,
        optimizer,
        summarizer,
        visualizer,
        reviewer,
        data_frame_input_data_builder,
        model,
        progress,
        spec,
        meridian_serde,
    )


def build_meridian_input(frame: pd.DataFrame, data_frame_input_data_builder: Any) -> Any:
    """Map verified source columns to Meridian's geo-time InputData contract."""
    meridian_frame = frame.copy()
    meridian_frame[TIME_COLUMN] = pd.to_datetime(meridian_frame[TIME_COLUMN]).dt.strftime(
        "%Y-%m-%d"
    )

    builder = data_frame_input_data_builder.DataFrameInputDataBuilder(
        kpi_type="non_revenue",
        default_kpi_column="conversions",
        default_revenue_per_kpi_column=REVENUE_PER_KPI_COLUMN,
    )
    builder = (
        builder.with_kpi(meridian_frame)
        .with_revenue_per_kpi(meridian_frame)
        .with_population(meridian_frame)
        .with_controls(meridian_frame, control_cols=list(CONTROL_COLUMNS))
        .with_media(
            meridian_frame,
            media_cols=list(MEDIA_COLUMNS),
            media_spend_cols=list(SPEND_COLUMNS),
            media_channels=list(CHANNELS),
        )
        .with_non_media_treatments(
            meridian_frame,
            non_media_treatment_cols=list(NON_MEDIA_TREATMENTS),
        )
        .with_organic_media(
            meridian_frame,
            organic_media_cols=list(ORGANIC_MEDIA_COLUMNS),
            organic_media_channels=["Organic_channel0"],
        )
    )
    return builder.build()


def _resolve_time_windows(frame: pd.DataFrame, holdout_weeks: int) -> dict[str, Any]:
    """Resolve inclusive training and holdout boundaries from weekly input dates."""
    if isinstance(holdout_weeks, bool) or not isinstance(holdout_weeks, int):
        raise ValueError("holdout_weeks must be a positive integer")
    if holdout_weeks < 1:
        raise ValueError("holdout_weeks must be a positive integer")
    if TIME_COLUMN not in frame:
        raise ValueError(f"Input frame is missing the required {TIME_COLUMN!r} column")

    times = pd.to_datetime(frame[TIME_COLUMN], errors="raise")
    if times.isna().any():
        raise ValueError("Meridian input cannot contain missing weekly dates")
    dates = pd.DatetimeIndex(times.unique()).sort_values()
    if len(dates) <= holdout_weeks:
        raise ValueError("holdout_weeks must be shorter than the available history")

    expected = pd.date_range(start=dates[0], periods=len(dates), freq="7D")
    if not dates.normalize().equals(expected.normalize()):
        raise ValueError("Meridian input must contain a complete, consecutive weekly timeline")

    holdout_start = dates[-holdout_weeks]
    holdout_end = dates[-1]
    training_end = dates[-holdout_weeks - 1]
    return {
        "start_date": dates[0].date().isoformat(),
        "training_end": training_end.date().isoformat(),
        "holdout_start": holdout_start.date().isoformat(),
        "holdout_end": holdout_end.date().isoformat(),
        "holdout_weeks": holdout_weeks,
        "training_weeks": len(dates) - holdout_weeks,
        "total_weeks": len(dates),
    }


def _select_training_only_knots(
    frame: pd.DataFrame,
    training_end: str,
    data_frame_input_data_builder: Any,
    aks_class: Any,
    *,
    min_internal_knots: int | None = None,
    max_internal_knots: int | None = None,
    base_penalty: np.ndarray | None = None,
) -> list[int]:
    """Select time-effect knots from pre-holdout KPI data only.

    Meridian's AKS selector consumes the InputData passed to it. Constructing
    that InputData from the training period prevents the reserved holdout KPI
    from influencing the knot locations.
    """
    times = pd.to_datetime(frame[TIME_COLUMN], errors="raise")
    training_frame = frame.loc[times <= pd.Timestamp(training_end)].copy()
    if training_frame.empty:
        raise ValueError("Training-only knot selection received an empty training frame.")

    training_dates = pd.DatetimeIndex(
        pd.to_datetime(training_frame[TIME_COLUMN]).unique()
    ).sort_values()
    if training_dates.empty or training_dates[-1].date().isoformat() != training_end:
        raise ValueError("Training-only knot selection does not end at training_end.")

    training_data = build_meridian_input(training_frame, data_frame_input_data_builder)
    aks = aks_class(training_data)
    constrained_selection = (
        min_internal_knots is not None
        or max_internal_knots is not None
        or base_penalty is not None
    )
    if constrained_selection:
        minimum = 0 if min_internal_knots is None else min_internal_knots
        maximum = max_internal_knots
        if isinstance(minimum, bool) or not isinstance(minimum, int) or minimum < 0:
            raise ValueError("min_internal_knots must be a nonnegative integer.")
        if maximum is not None and (
            isinstance(maximum, bool) or not isinstance(maximum, int) or maximum < minimum
        ):
            raise ValueError("max_internal_knots must be an integer at least min_internal_knots.")
        if base_penalty is not None:
            penalties = np.asarray(base_penalty, dtype=float)
            if (
                penalties.ndim != 1
                or penalties.size < 2
                or not np.isfinite(penalties).all()
                or (penalties <= 0).any()
                or not np.all(np.diff(penalties) > 0)
            ):
                raise ValueError("base_penalty must be a strictly increasing vector of at least two positive finite values.")
        else:
            penalties = None
        selection = aks.automatic_knot_selection(
            base_penalty=penalties,
            min_internal_knots=minimum,
            max_internal_knots=maximum,
        )
    else:
        selection = aks.automatic_knot_selection()
    raw_knots = getattr(selection, "knots", None)
    if raw_knots is None:
        raise ValueError("Meridian AKS did not return knot locations.")

    knot_values = np.asarray(raw_knots)
    if knot_values.ndim != 1 or not np.issubdtype(knot_values.dtype, np.integer):
        raise ValueError("Meridian AKS must return a one-dimensional integer knot array.")
    knots = [int(value) for value in knot_values.tolist()]
    if not knots:
        raise ValueError("Meridian AKS returned an empty knot selection.")
    if len(knots) != len(set(knots)):
        raise ValueError("Meridian AKS returned duplicate knot locations.")
    knots = sorted(knots)
    if knots[0] < 0 or knots[-1] >= len(training_dates):
        raise ValueError(
            "Meridian AKS returned a knot outside the pre-holdout training period."
        )
    return knots


def _save_chart(chart: Any, path: Path) -> None:
    """Save a Meridian Altair visualization as self-contained HTML."""
    if chart is not None and hasattr(chart, "save"):
        chart.save(str(path))


def _write_xarray_table(dataset: Any, path: Path) -> None:
    """Export an xarray Dataset as a flat CSV table."""
    if hasattr(dataset, "to_dataframe"):
        dataset.to_dataframe().reset_index().to_csv(path, index=False)
    elif hasattr(dataset, "to_csv"):
        dataset.to_csv(path)
    else:
        path.with_suffix(".json").write_text(
            json.dumps(dataset, default=str, indent=2), encoding="utf-8"
        )


def _posterior_diagnostic_targets(posterior: Any):
    """Yield one posterior variable at a time to bound diagnostic memory use."""
    variable_names = tuple(getattr(posterior, "data_vars", {}))
    if not variable_names:
        raise ValueError("Meridian inference data contains no posterior variables.")
    for variable_name in variable_names:
        yield variable_name, posterior[[variable_name]]


def _finite_number(value: Any) -> float | None:
    """Convert a diagnostic scalar to JSON-safe float, preserving undefined values."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if np.isfinite(number) else None


def _diagnostic_values(dataset: Any, variable_name: str, expected: int, metric: str) -> np.ndarray:
    """Return one ArviZ variable's flattened diagnostic values without losing scalars."""
    data_vars = getattr(dataset, "data_vars", {})
    if variable_name not in data_vars:
        raise ValueError(f"ArviZ {metric} output omitted posterior variable {variable_name!r}.")
    data_array = dataset[variable_name]
    values = np.asarray(getattr(data_array, "values", data_array), dtype=float).reshape(-1)
    if values.size != expected:
        raise ValueError(
            f"ArviZ {metric} returned {values.size} values for {variable_name!r}; "
            f"the posterior summary contains {expected}."
        )
    return values


def _deterministic_prior_families(model_spec: Any, posterior: Any) -> set[str]:
    """Identify posterior variables whose configured prior is deterministic."""
    prior = getattr(model_spec, "prior", None)
    if prior is None:
        return set()

    deterministic_families: set[str] = set()
    checker = getattr(prior, "has_deterministic_param", None)
    for variable_name in getattr(posterior, "data_vars", {}):
        is_deterministic = False
        if callable(checker):
            try:
                is_deterministic = bool(checker(variable_name))
            except (AttributeError, TypeError):
                pass

        distribution = getattr(prior, variable_name, None)
        while not is_deterministic and distribution is not None:
            if type(distribution).__name__ == "Deterministic":
                is_deterministic = True
                break
            nested_distribution = getattr(distribution, "distribution", None)
            if nested_distribution is None or nested_distribution is distribution:
                break
            distribution = nested_distribution

        if is_deterministic:
            deterministic_families.add(variable_name)
    return deterministic_families


def _write_posterior_diagnostics(
    inference_data: Any,
    output: Path,
    profile_name: str = "unknown",
    sampling: Any = None,
    model_spec: Any = None,
) -> dict[str, Any]:
    """Export independent rank-R-hat, bulk/tail ESS, MCSE and divergence evidence.

    ArviZ is evaluated one posterior variable at a time. Every scalar parameter is
    retained, including undefined R-hat/ESS/MCSE values. Summary statistics are
    compared with the direct ArviZ calls so an export discrepancy cannot silently
    become a convergence pass.
    """
    try:
        import arviz as az
    except ImportError as exc:  # pragma: no cover - included by Google Meridian
        raise RuntimeError("ArviZ is required to export numeric posterior diagnostics") from exc

    output.mkdir(parents=True, exist_ok=True)
    posterior = inference_data.posterior
    deterministic_families = _deterministic_prior_families(model_spec, posterior)
    summary_parts: list[pd.DataFrame] = []
    diagnostic_records: list[dict[str, Any]] = []

    for variable_name, target in _posterior_diagnostic_targets(posterior):
        deterministic_prior = variable_name in deterministic_families
        summary = az.summary(target, hdi_prob=0.90, kind="all", round_to=10)
        if "r_hat" not in summary.columns:
            raise ValueError(f"ArviZ summary omitted R-hat for {variable_name!r}.")
        summary.index.name = "parameter"

        direct_rhat = _diagnostic_values(
            az.rhat(target, method="rank"),
            variable_name,
            len(summary),
            "rank-normalized R-hat",
        )
        direct_bulk_ess = _diagnostic_values(
            az.ess(target, method="bulk"),
            variable_name,
            len(summary),
            "bulk ESS",
        )
        direct_tail_ess = _diagnostic_values(
            az.ess(target, method="tail"),
            variable_name,
            len(summary),
            "tail ESS",
        )
        direct_mcse = _diagnostic_values(
            az.mcse(target, method="mean"),
            variable_name,
            len(summary),
            "mean MCSE",
        )

        summary_parts.append(summary)
        for position, (parameter, summary_row) in enumerate(summary.iterrows()):
            summary_rhat = _finite_number(summary_row.get("r_hat"))
            summary_bulk_ess = _finite_number(summary_row.get("ess_bulk"))
            summary_tail_ess = _finite_number(summary_row.get("ess_tail"))
            summary_mcse = _finite_number(summary_row.get("mcse_mean"))

            rhat = _finite_number(direct_rhat[position])
            bulk_ess = _finite_number(direct_bulk_ess[position])
            tail_ess = _finite_number(direct_tail_ess[position])
            mcse = _finite_number(direct_mcse[position])
            sd = _finite_number(summary_row.get("sd"))

            comparisons = {
                "rhat_summary_matches_direct": (
                    (summary_rhat is None and rhat is None)
                    or (
                        summary_rhat is not None
                        and rhat is not None
                        and np.isclose(summary_rhat, rhat, rtol=1e-7, atol=1e-9)
                    )
                ),
                "bulk_ess_summary_matches_direct": (
                    (summary_bulk_ess is None and bulk_ess is None)
                    or (
                        summary_bulk_ess is not None
                        and bulk_ess is not None
                        and np.isclose(summary_bulk_ess, bulk_ess, rtol=1e-7, atol=1e-9)
                    )
                ),
                "tail_ess_summary_matches_direct": (
                    (summary_tail_ess is None and tail_ess is None)
                    or (
                        summary_tail_ess is not None
                        and tail_ess is not None
                        and np.isclose(summary_tail_ess, tail_ess, rtol=1e-7, atol=1e-9)
                    )
                ),
                "mcse_summary_matches_direct": (
                    (summary_mcse is None and mcse is None)
                    or (
                        summary_mcse is not None
                        and mcse is not None
                        and np.isclose(summary_mcse, mcse, rtol=1e-7, atol=1e-9)
                    )
                ),
            }
            record = summary_row.to_dict()
            record.update(
                {
                    "parameter": str(parameter),
                    "parameter_family": variable_name,
                    "deterministic_prior": deterministic_prior,
                    "summary_r_hat": summary_rhat,
                    "r_hat": rhat,
                    "rhat_status": (
                        "not_applicable_deterministic_prior"
                        if deterministic_prior
                        else "assessed" if rhat is not None else "undefined"
                    ),
                    "summary_ess_bulk": summary_bulk_ess,
                    "ess_bulk": bulk_ess,
                    "ess_bulk_status": (
                        "not_applicable_deterministic_prior"
                        if deterministic_prior
                        else "assessed" if bulk_ess is not None and bulk_ess > 0
                        else "undefined_or_nonpositive"
                    ),
                    "summary_ess_tail": summary_tail_ess,
                    "ess_tail": tail_ess,
                    "ess_tail_status": (
                        "not_applicable_deterministic_prior"
                        if deterministic_prior
                        else "assessed" if tail_ess is not None and tail_ess > 0
                        else "undefined_or_nonpositive"
                    ),
                    "summary_mcse_mean": summary_mcse,
                    "mcse_mean": mcse,
                    "mcse_status": (
                        "not_applicable_deterministic_prior"
                        if deterministic_prior
                        else "assessed" if mcse is not None and mcse >= 0
                        else "undefined_or_negative"
                    ),
                    "mcse_mean_over_sd": (
                        mcse / sd
                        if mcse is not None and sd is not None and sd > 0
                        else None
                    ),
                    **comparisons,
                    "diagnostic_summary_consistent": all(comparisons.values()),
                }
            )
            diagnostic_records.append(record)

        del direct_rhat, direct_bulk_ess, direct_tail_ess, direct_mcse, target

    summary_all = pd.concat(summary_parts, axis=0)
    summary_all.index.name = "parameter"
    summary_frame = summary_all.reset_index()
    summary_frame.to_csv(output / "posterior_summary.csv", index=False)

    diagnostics_frame = pd.DataFrame.from_records(diagnostic_records)
    diagnostics_frame.to_csv(output / "rhat_by_parameter.csv", index=False)

    rhat_values = pd.to_numeric(diagnostics_frame["r_hat"], errors="coerce").to_numpy(
        dtype=float
    )
    bulk_ess_values = pd.to_numeric(diagnostics_frame["ess_bulk"], errors="coerce").to_numpy(
        dtype=float
    )
    tail_ess_values = pd.to_numeric(diagnostics_frame["ess_tail"], errors="coerce").to_numpy(
        dtype=float
    )
    mcse_values = pd.to_numeric(diagnostics_frame["mcse_mean"], errors="coerce").to_numpy(
        dtype=float
    )
    mcse_ratio_values = pd.to_numeric(
        diagnostics_frame["mcse_mean_over_sd"], errors="coerce"
    ).to_numpy(dtype=float)

    parameter_count = int(len(diagnostics_frame))
    deterministic_mask = diagnostics_frame["deterministic_prior"].astype(bool).to_numpy()
    stochastic_mask = ~deterministic_mask
    stochastic_parameter_count = int(stochastic_mask.sum())
    deterministic_parameter_count = parameter_count - stochastic_parameter_count
    finite_rhat = rhat_values[stochastic_mask & np.isfinite(rhat_values)]
    valid_bulk_ess = bulk_ess_values[
        stochastic_mask & np.isfinite(bulk_ess_values) & (bulk_ess_values > 0)
    ]
    valid_tail_ess = tail_ess_values[
        stochastic_mask & np.isfinite(tail_ess_values) & (tail_ess_values > 0)
    ]
    valid_mcse = mcse_values[
        stochastic_mask & np.isfinite(mcse_values) & (mcse_values >= 0)
    ]
    valid_mcse_ratio = mcse_ratio_values[
        stochastic_mask & np.isfinite(mcse_ratio_values) & (mcse_ratio_values >= 0)
    ]

    sample_stats = getattr(inference_data, "sample_stats", None)
    divergence_count = None
    divergence_rate = None
    divergences_by_chain = None
    divergence_rate_by_chain = None
    if sample_stats is not None and "diverging" in sample_stats:
        divergence_data = sample_stats["diverging"]
        raw_divergences = np.asarray(
            getattr(divergence_data, "values", divergence_data)
        )
        if np.issubdtype(raw_divergences.dtype, np.number) and not np.isfinite(
            raw_divergences
        ).all():
            raise ValueError("Sampler divergence indicators contain non-finite values.")
        divergences = raw_divergences.astype(bool)
        dimensions = tuple(getattr(divergence_data, "dims", ()))
        if "chain" in dimensions:
            chain_axis = dimensions.index("chain")
            by_chain = np.moveaxis(divergences, chain_axis, 0).reshape(
                divergences.shape[chain_axis], -1
            )
        elif divergences.ndim >= 2:
            by_chain = divergences.reshape(divergences.shape[0], -1)
        else:
            by_chain = divergences.reshape(1, -1)
        per_chain_counts = by_chain.sum(axis=1)
        per_chain_draws = by_chain.shape[1]
        divergence_count = int(per_chain_counts.sum())
        divergence_rate = (
            float(divergence_count / divergences.size) if divergences.size else None
        )
        divergences_by_chain = [int(value) for value in per_chain_counts.tolist()]
        divergence_rate_by_chain = (
            [float(value / per_chain_draws) for value in per_chain_counts.tolist()]
            if per_chain_draws
            else None
        )

    posterior_sizes = posterior.sizes
    chains = int(posterior_sizes.get("chain", 0))
    kept_draws = int(posterior_sizes.get("draw", 0))
    divergence_dimensions_match_posterior = (
        divergence_count is not None
        and divergences_by_chain is not None
        and len(divergences_by_chain) == chains
        and divergence_rate_by_chain is not None
        and all(rate >= 0.0 for rate in divergence_rate_by_chain)
        and (
            sample_stats is not None
            and "diverging" in sample_stats
            and int(np.asarray(sample_stats["diverging"].values).size)
            == chains * kept_draws
        )
    )
    standard = PROFILES["standard"]
    exact_standard_profile = (
        profile_name == "standard"
        and sampling is not None
        and sampling == standard
        and chains == standard.chains
        and kept_draws == standard.draws
    )
    summary_mismatch_count = int(
        (~diagnostics_frame["diagnostic_summary_consistent"].astype(bool)).sum()
    )
    rhat_unassessed = stochastic_parameter_count - int(finite_rhat.size)
    bulk_ess_unassessed = stochastic_parameter_count - int(valid_bulk_ess.size)
    tail_ess_unassessed = stochastic_parameter_count - int(valid_tail_ess.size)
    mcse_unassessed = stochastic_parameter_count - int(valid_mcse.size)

    checks = {
        "full_standard_profile": bool(exact_standard_profile),
        "all_stochastic_parameter_rhat_defined": bool(
            stochastic_parameter_count > 0 and rhat_unassessed == 0
        ),
        "maximum_rank_normalized_rhat_at_most_1_01": bool(
            finite_rhat.size > 0 and float(finite_rhat.max()) <= 1.01
        ),
        "no_stochastic_parameter_rhat_over_1_01": bool(
            finite_rhat.size > 0 and int((finite_rhat > 1.01).sum()) == 0
        ),
        "divergence_dimensions_match_posterior": bool(
            divergence_dimensions_match_posterior
        ),
        "zero_divergent_transitions": divergence_count == 0,
        "bulk_ess_finite_and_positive_for_every_stochastic_parameter": bool(
            stochastic_parameter_count > 0 and bulk_ess_unassessed == 0
        ),
        "tail_ess_finite_and_positive_for_every_stochastic_parameter": bool(
            stochastic_parameter_count > 0 and tail_ess_unassessed == 0
        ),
        "mcse_finite_and_nonnegative_for_every_stochastic_parameter": bool(
            stochastic_parameter_count > 0 and mcse_unassessed == 0
        ),
        "summary_statistics_match_direct_arviz": summary_mismatch_count == 0,
    }
    diagnostics = {
        "profile": profile_name,
        "sampling_settings": (
            {
                "chains": sampling.chains,
                "adapt_draws_per_chain": sampling.adapt,
                "burnin_draws_per_chain": sampling.burnin,
                "kept_draws_per_chain": sampling.draws,
                "prior_draws": sampling.prior_draws,
            }
            if sampling is not None
            else None
        ),
        "rhat_method": "ArviZ az.rhat(method='rank')",
        "bulk_ess_method": "ArviZ az.ess(method='bulk')",
        "tail_ess_method": "ArviZ az.ess(method='tail')",
        "mcse_method": "ArviZ az.mcse(method='mean')",
        "summary_cross_check": "Direct ArviZ diagnostics compared with az.summary per parameter",
        "rhat_threshold": 1.01,
        "credible_interval": 0.90,
        "chains": chains,
        "kept_draws_per_chain": kept_draws,
        "parameter_count": parameter_count,
        "stochastic_parameter_count": stochastic_parameter_count,
        "deterministic_prior_parameter_count": deterministic_parameter_count,
        "deterministic_prior_families": sorted(deterministic_families),
        "rhat_parameters_assessed": int(finite_rhat.size),
        "rhat_parameters_unassessed": int(rhat_unassessed),
        "rhat_parameters_not_applicable": deterministic_parameter_count,
        "max_r_hat": float(finite_rhat.max()) if finite_rhat.size else None,
        "median_r_hat": float(np.median(finite_rhat)) if finite_rhat.size else None,
        "parameters_r_hat_over_1_01": int((finite_rhat > 1.01).sum()),
        "parameters_r_hat_over_1_05": int((finite_rhat > 1.05).sum()),
        "bulk_ess_parameters_assessed": int(valid_bulk_ess.size),
        "bulk_ess_parameters_unassessed": int(bulk_ess_unassessed),
        "bulk_ess_parameters_not_applicable": deterministic_parameter_count,
        "bulk_ess_min": float(valid_bulk_ess.min()) if valid_bulk_ess.size else None,
        "bulk_ess_median": float(np.median(valid_bulk_ess)) if valid_bulk_ess.size else None,
        "tail_ess_parameters_assessed": int(valid_tail_ess.size),
        "tail_ess_parameters_unassessed": int(tail_ess_unassessed),
        "tail_ess_parameters_not_applicable": deterministic_parameter_count,
        "tail_ess_min": float(valid_tail_ess.min()) if valid_tail_ess.size else None,
        "tail_ess_median": float(np.median(valid_tail_ess)) if valid_tail_ess.size else None,
        "mcse_parameters_assessed": int(valid_mcse.size),
        "mcse_parameters_unassessed": int(mcse_unassessed),
        "mcse_parameters_not_applicable": deterministic_parameter_count,
        "mcse_mean_max": float(valid_mcse.max()) if valid_mcse.size else None,
        "mcse_mean_median": float(np.median(valid_mcse)) if valid_mcse.size else None,
        "mcse_mean_over_sd_parameters_assessed": int(valid_mcse_ratio.size),
        "mcse_mean_over_sd_max": (
            float(valid_mcse_ratio.max()) if valid_mcse_ratio.size else None
        ),
        "mcse_mean_over_sd_median": (
            float(np.median(valid_mcse_ratio)) if valid_mcse_ratio.size else None
        ),
        "diagnostic_summary_mismatches": summary_mismatch_count,
        "divergence_count": divergence_count,
        "divergence_rate": divergence_rate,
        "divergences_by_chain": divergences_by_chain,
        "divergence_rate_by_chain": divergence_rate_by_chain,
        "convergence_gate": {
            "status": "PASS" if all(checks.values()) else "FAIL",
            "checks": checks,
            "interpretation": (
                "Independent convergence evidence only. A PASS is not model approval, "
                "causal validation or authorization for campaign use."
            ),
        },
        "interpretation": (
            "Descriptive MCMC diagnostics only. Deterministic-prior parameters are "
            "marked not applicable; undefined diagnostics for stochastic or unknown "
            "parameters are counted as unassessed and never treated as passes."
        ),
    }
    (output / "posterior_diagnostics.json").write_text(
        json.dumps(diagnostics, indent=2, default=str), encoding="utf-8"
    )
    return diagnostics

def _write_sampling_failure(
    output: Path,
    error: Exception,
    profile_name: str,
    sampling: Any,
    seed: int,
    windows: dict[str, Any],
) -> None:
    """Persist the actual sampling exception and settings before propagating it."""
    failure = {
        "profile": profile_name,
        "seed": seed,
        "chains": sampling.chains,
        "adapt_draws_per_chain": sampling.adapt,
        "burnin_draws_per_chain": sampling.burnin,
        "kept_draws_per_chain": sampling.draws,
        "prior_draws": sampling.prior_draws,
        "training_start": windows["start_date"],
        "training_end": windows["training_end"],
        "holdout_start": windows["holdout_start"],
        "holdout_end": windows["holdout_end"],
        "exception_type": type(error).__name__,
        "message": str(error),
        "interpretation": (
            "Sampling did not complete. No posterior, model-health, ROI or allocation "
            "result should be inferred from this run."
        ),
    }
    (output / "sampling_failure.json").write_text(
        json.dumps(failure, indent=2, default=str), encoding="utf-8"
    )

def _is_meridian_sampling_error(error: Exception) -> bool:
    """Return True only for Meridian's documented non-convergence plotting error."""
    return any(base.__name__ == "MCMCSamplingError" for base in type(error).__mro__)


def run_meridian(
    frame: pd.DataFrame,
    output_dir: str | Path,
    profile_name: str = "standard",
    holdout_weeks: int = DEFAULT_HOLDOUT_WEEKS,
    seed: int = 2026,
    spend_constraint: float = 0.30,
    train_only_aks: bool = False,
    aks_min_internal_knots: int | None = None,
    aks_max_internal_knots: int | None = None,
    aks_base_penalty_min: float | None = None,
    aks_base_penalty_max: float | None = None,
    aks_penalty_points: int = 100,
) -> dict[str, Any]:
    """Fit Meridian with a deterministic final-period holdout and export outputs."""
    if profile_name not in PROFILES:
        raise ValueError(f"Unknown sampling profile: {profile_name}")
    if not 0.0 <= spend_constraint <= 1.0:
        raise ValueError("spend_constraint must be between 0 and 1")
    if not isinstance(train_only_aks, bool):
        raise TypeError("train_only_aks must be a boolean")
    aks_options_supplied = any(
        value is not None
        for value in (
            aks_min_internal_knots,
            aks_max_internal_knots,
            aks_base_penalty_min,
            aks_base_penalty_max,
        )
    )
    if aks_options_supplied and not train_only_aks:
        raise ValueError("AKS tuning options require train_only_aks=True.")
    if aks_min_internal_knots is not None and (
        isinstance(aks_min_internal_knots, bool)
        or not isinstance(aks_min_internal_knots, int)
        or aks_min_internal_knots < 0
    ):
        raise ValueError("aks_min_internal_knots must be a nonnegative integer.")
    if aks_max_internal_knots is not None and (
        isinstance(aks_max_internal_knots, bool)
        or not isinstance(aks_max_internal_knots, int)
        or aks_max_internal_knots < 1
    ):
        raise ValueError("aks_max_internal_knots must be a positive integer.")
    if (
        aks_min_internal_knots is not None
        and aks_max_internal_knots is not None
        and aks_min_internal_knots > aks_max_internal_knots
    ):
        raise ValueError("aks_min_internal_knots cannot exceed aks_max_internal_knots.")
    if (aks_base_penalty_min is None) != (aks_base_penalty_max is None):
        raise ValueError("Both AKS base-penalty bounds must be supplied together.")
    if aks_base_penalty_min is not None and (
        not np.isfinite(aks_base_penalty_min)
        or not np.isfinite(aks_base_penalty_max)
        or aks_base_penalty_min <= 0
        or aks_base_penalty_max <= aks_base_penalty_min
    ):
        raise ValueError("AKS base-penalty bounds must be finite, positive and increasing.")
    if isinstance(aks_penalty_points, bool) or not isinstance(aks_penalty_points, int) or aks_penalty_points < 2:
        raise ValueError("aks_penalty_points must be an integer of at least two.")

    windows = _resolve_time_windows(frame, holdout_weeks)
    (
        analyzer,
        optimizer,
        summarizer,
        visualizer,
        reviewer,
        data_frame_input_data_builder,
        model,
        progress,
        spec,
        meridian_serde,
    ) = _meridian_imports()

    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    data = build_meridian_input(frame, data_frame_input_data_builder)

    holdout = spec.HoldoutSpec(
        spec=[
            spec.DateRange(
                start_date=windows["holdout_start"],
                end_date=windows["holdout_end"],
            )
        ]
    )
    selected_training_knots: list[int] | None = None
    if train_only_aks:
        from meridian.model.knots import AKS

        penalty_grid = (
            np.geomspace(
                aks_base_penalty_min,
                aks_base_penalty_max,
                num=aks_penalty_points,
            )
            if aks_base_penalty_min is not None
            else None
        )
        try:
            selected_training_knots = _select_training_only_knots(
                frame,
                windows["training_end"],
                data_frame_input_data_builder,
                AKS,
                min_internal_knots=aks_min_internal_knots,
                max_internal_knots=aks_max_internal_knots,
                base_penalty=penalty_grid,
            )
        except Exception as exc:
            (output / "aks_selection_failure.json").write_text(
                json.dumps(
                    {
                        "selection_method": "training_only_automatic_a_spline",
                        "training_end": windows["training_end"],
                        "min_internal_knots": aks_min_internal_knots,
                        "max_internal_knots": aks_max_internal_knots,
                        "base_penalty_min": aks_base_penalty_min,
                        "base_penalty_max": aks_base_penalty_max,
                        "base_penalty_points": (
                            aks_penalty_points if penalty_grid is not None else None
                        ),
                        "exception_type": type(exc).__name__,
                        "message": str(exc),
                        "interpretation": (
                            "Knot selection failed before model construction and MCMC sampling. "
                            "No posterior convergence or model-health result exists for this candidate."
                        ),
                    },
                    indent=2,
                    default=str,
                )
                + chr(10),
                encoding="utf-8",
            )
            raise

    model_spec_kwargs = {
        "holdout": holdout,
        "max_lag": DEFAULT_MAX_LAG_WEEKS,
        "adstock_decay_spec": "geometric",
        "saturation_spec": "hill",
        "media_prior_type": "roi",
    }
    if selected_training_knots is not None:
        model_spec_kwargs["knots"] = selected_training_knots
    model_spec = spec.ModelSpec(**model_spec_kwargs)
    mmm = model.Meridian(input_data=data, model_spec=model_spec)
    knot_info = getattr(mmm, "knot_info", None)
    actual_knot_locations = getattr(knot_info, "knot_locations", selected_training_knots)
    if actual_knot_locations is not None:
        actual_knot_locations = [
            int(value)
            for value in np.asarray(actual_knot_locations, dtype=int).reshape(-1).tolist()
        ]
    full_dates = pd.DatetimeIndex(
        pd.to_datetime(frame[TIME_COLUMN]).unique()
    ).sort_values()
    if actual_knot_locations is not None:
        actual_knot_locations = [
            int(value)
            for value in np.asarray(actual_knot_locations, dtype=int).reshape(-1).tolist()
        ]
    sampling = PROFILES[profile_name]

    progress_bar = progress.TqdmProgressBar()
    try:
        mmm.sample_prior(
            sampling.prior_draws,
            seed=seed,
            progress_callback=progress_bar,
        )
        mmm.sample_posterior(
            n_chains=sampling.chains,
            n_adapt=sampling.adapt,
            n_burnin=sampling.burnin,
            n_keep=sampling.draws,
            seed=seed,
            progress_callback=progress_bar,
        )
    except Exception as exc:
        _write_sampling_failure(output, exc, profile_name, sampling, seed, windows)
        raise

    # Save the fitted model before optional reporting so that a downstream chart failure
    # cannot discard the actual posterior and input-data/model specification.
    meridian_serde.save_meridian(mmm, str(output / "meridian_model.binpb"))
    posterior_diagnostics = _write_posterior_diagnostics(
        mmm.inference_data,
        output,
        profile_name,
        sampling,
        model_spec=model_spec,
    )

    health = reviewer.ModelReviewer(mmm).run()
    health.output_model_health_card(filename="model_health.html", filepath=str(output))
    health_status = {
        "overall_status": str(health.overall_status),
        "summary_message": health.summary_message,
        "health_score": float(health.health_score),
        "checks_status": {str(key): str(value) for key, value in health.checks_status.items()},
        "channel_calibration_status": {
            str(key): bool(value) for key, value in health.channel_calibration_status.items()
        },
        "experimental_calibration_claimed": False,
        "interpretation": (
            "Meridian health checks are diagnostic evidence, not a model approval decision."
        ),
    }
    (output / "model_health.json").write_text(
        json.dumps(health_status, indent=2, default=str), encoding="utf-8"
    )

    diagnostics = visualizer.ModelDiagnostics(mmm)
    try:
        _save_chart(diagnostics.plot_rhat_boxplot(), output / "rhat_diagnostics.html")
    except Exception as exc:
        if not _is_meridian_sampling_error(exc):
            raise
        (output / "rhat_plot_unavailable.json").write_text(
            json.dumps(
                {
                    "error_type": type(exc).__name__,
                    "message": str(exc),
                    "numeric_rhat_export": "posterior_summary.csv and rhat_by_parameter.csv",
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    _save_chart(
        diagnostics.plot_prior_and_posterior_distribution(parameter="roi_m"),
        output / "prior_posterior_roi.html",
    )
    _save_chart(visualizer.ModelFit(mmm).plot_model_fit(), output / "model_fit.html")
    diagnostics.predictive_accuracy_table().to_csv(
        output / "predictive_accuracy.csv", index=False
    )

    effects = visualizer.MediaEffects(mmm)
    _save_chart(
        effects.plot_response_curves(plot_separately=False, include_ci=True),
        output / "response_curves.html",
    )
    _save_chart(effects.plot_adstock_decay(include_ci=True), output / "adstock_decay.html")
    for channel_type, chart in effects.plot_hill_curves(include_ci=True).items():
        _save_chart(chart, output / f"hill_saturation_{channel_type}.html")
    _write_xarray_table(
        effects.response_curves_data(confidence_level=0.90),
        output / "response_curves.csv",
    )
    effects.adstock_decay_dataframe().to_csv(output / "adstock_decay.csv", index=False)
    effects.hill_curves_dataframe().to_csv(output / "hill_curves.csv", index=False)

    media_summary = visualizer.MediaSummary(mmm, confidence_level=0.90)
    _save_chart(
        media_summary.plot_contribution_waterfall_chart(),
        output / "contribution_waterfall.html",
    )
    _save_chart(media_summary.plot_roi_bar_chart(include_ci=True), output / "roi_by_channel.html")
    _save_chart(media_summary.plot_roi_vs_mroi(), output / "roi_vs_mroi.html")
    media_summary.summary_table(
        include_prior=True,
        include_posterior=True,
        include_non_paid_channels=True,
    ).to_csv(output / "channel_summary.csv", index=False)

    model_analyzer = analyzer.Analyzer(mmm)
    _write_xarray_table(
        model_analyzer.summary_metrics(confidence_level=0.90),
        output / "analyzer_summary_metrics.csv",
    )
    _write_xarray_table(
        model_analyzer.predictive_accuracy(),
        output / "analyzer_predictive_accuracy.csv",
    )

    summarizer.Summarizer(mmm).output_model_results_summary(
        "model_results.html",
        str(output),
        windows["start_date"],
        windows["holdout_end"],
    )

    # Meridian excludes KPI values in the holdout from the likelihood. The media
    # series remains present to preserve carryover/adstock context. Optimization is
    # separately bounded to training dates only.
    optimization_results = optimizer.BudgetOptimizer(mmm).optimize(
        start_date=windows["start_date"],
        end_date=windows["training_end"],
        fixed_budget=True,
        spend_constraint_lower=spend_constraint,
        spend_constraint_upper=spend_constraint,
    )
    optimization_results.output_optimization_summary("budget_optimization.html", str(output))
    _write_xarray_table(
        optimization_results.nonoptimized_data,
        output / "budget_nonoptimized.csv",
    )
    _write_xarray_table(
        optimization_results.optimized_data,
        output / "budget_optimized.csv",
    )

    return {
        "framework": "Google Meridian",
        "framework_version": "2.2.2",
        "profile": profile_name,
        "decision_grade_sampling_profile": sampling.decision_grade,
        "chains": sampling.chains,
        "adapt_draws_per_chain": sampling.adapt,
        "burnin_draws_per_chain": sampling.burnin,
        "kept_draws_per_chain": sampling.draws,
        "prior_draws": sampling.prior_draws,
        "seed": seed,
        "training_start": windows["start_date"],
        "training_end": windows["training_end"],
        "holdout_start": windows["holdout_start"],
        "holdout_end": windows["holdout_end"],
        "holdout_weeks": windows["holdout_weeks"],
        "training_weeks": windows["training_weeks"],
        "holdout_kpi_excluded_from_likelihood": True,
        "holdout_media_retained_for_adstock_context": True,
        "optimization_start": windows["start_date"],
        "optimization_end": windows["training_end"],
        "max_lag_weeks": DEFAULT_MAX_LAG_WEEKS,
        "time_effects": {
            "selection_method": (
                "training_only_automatic_a_spline" if train_only_aks else "meridian_geo_default"
            ),
            "selected_knot_locations": actual_knot_locations,
            "selected_knot_count": (
                len(actual_knot_locations) if actual_knot_locations is not None else None
            ),
            "selected_knot_dates": (
                [
                    pd.Timestamp(full_dates[index]).date().isoformat()
                    for index in actual_knot_locations
                ]
                if train_only_aks and actual_knot_locations is not None
                else None
            ),
            "training_selection_end": windows["training_end"] if train_only_aks else None,
            "holdout_kpi_used_for_selection": False if train_only_aks else None,
            "aks_tuning": (
                {
                    "min_internal_knots": (0 if aks_min_internal_knots is None else aks_min_internal_knots),
                    "max_internal_knots": aks_max_internal_knots,
                    "base_penalty_min": aks_base_penalty_min,
                    "base_penalty_max": aks_base_penalty_max,
                    "base_penalty_points": (
                        aks_penalty_points if aks_base_penalty_min is not None else None
                    ),
                    "interpretation": (
                        "Caps apply to internal knots; Meridian adds boundary knots to the returned locations."
                    ),
                }
                if train_only_aks and aks_options_supplied
                else None
            ),
        },
        "adstock": "geometric",
        "saturation": "Hill",
        "media_prior_type": "ROI",
        "fixed_budget": True,
        "spend_bounds_relative_to_historical_channel_allocation": [
            round(1.0 - spend_constraint, 4),
            round(1.0 + spend_constraint, 4),
        ],
        "health_status": health_status["overall_status"],
        "health_score": health_status["health_score"],
        "posterior_diagnostics": posterior_diagnostics,
        "artifacts": sorted(path.name for path in output.iterdir()),
    }
