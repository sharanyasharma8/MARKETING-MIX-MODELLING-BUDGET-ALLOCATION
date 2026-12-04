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
    selection = aks_class(training_data).automatic_knot_selection()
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


def _write_posterior_diagnostics(inference_data: Any, output: Path) -> dict[str, Any]:
    """Persist numeric posterior summaries, R-hat, effective samples and divergences."""
    try:
        import arviz as az
    except ImportError as exc:  # pragma: no cover - included by Google Meridian
        raise RuntimeError("ArviZ is required to export numeric posterior diagnostics") from exc

    posterior = inference_data.posterior
    summary = az.summary(posterior, hdi_prob=0.90, kind="all", round_to=None)
    summary.index.name = "parameter"
    summary.reset_index().to_csv(output / "posterior_summary.csv", index=False)

    diagnostic_columns = [
        column
        for column in ("parameter", "mean", "sd", "hdi_5%", "hdi_95%", "mcse_mean", "ess_bulk", "ess_tail", "r_hat")
        if column in summary.reset_index().columns
    ]
    summary.reset_index()[diagnostic_columns].to_csv(
        output / "rhat_by_parameter.csv", index=False
    )

    rhat_values = (
        summary["r_hat"].to_numpy(dtype=float)
        if "r_hat" in summary.columns
        else np.asarray([], dtype=float)
    )
    finite_rhat = rhat_values[np.isfinite(rhat_values)]

    sample_stats = getattr(inference_data, "sample_stats", None)
    divergence_count = None
    divergence_rate = None
    if sample_stats is not None and "diverging" in sample_stats:
        divergences = np.asarray(sample_stats["diverging"].values, dtype=bool)
        divergence_count = int(divergences.sum())
        divergence_rate = float(divergences.mean()) if divergences.size else None

    posterior_sizes = posterior.sizes
    diagnostics = {
        "rhat_method": "ArviZ rank-normalized split R-hat",
        "credible_interval": 0.90,
        "chains": int(posterior_sizes.get("chain", 0)),
        "kept_draws_per_chain": int(posterior_sizes.get("draw", 0)),
        "parameter_count": int(len(summary)),
        "max_r_hat": float(finite_rhat.max()) if finite_rhat.size else None,
        "median_r_hat": float(np.median(finite_rhat)) if finite_rhat.size else None,
        "parameters_r_hat_over_1_01": int((finite_rhat > 1.01).sum()),
        "parameters_r_hat_over_1_05": int((finite_rhat > 1.05).sum()),
        "divergence_count": divergence_count,
        "divergence_rate": divergence_rate,
        "interpretation": (
            "Descriptive MCMC diagnostics only. These values do not constitute "
            "model-use approval or prove causal validity."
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
) -> dict[str, Any]:
    """Fit Meridian with a deterministic final-period holdout and export outputs."""
    if profile_name not in PROFILES:
        raise ValueError(f"Unknown sampling profile: {profile_name}")
    if not 0.0 <= spend_constraint <= 1.0:
        raise ValueError("spend_constraint must be between 0 and 1")
    if not isinstance(train_only_aks, bool):
        raise TypeError("train_only_aks must be a boolean")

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

        selected_training_knots = _select_training_only_knots(
            frame,
            windows["training_end"],
            data_frame_input_data_builder,
            AKS,
        )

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
    posterior_diagnostics = _write_posterior_diagnostics(mmm.inference_data, output)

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
