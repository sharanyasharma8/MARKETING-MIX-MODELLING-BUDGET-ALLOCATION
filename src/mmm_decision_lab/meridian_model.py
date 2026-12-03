"""Google Meridian model setup, sampling, diagnostics and post-modeling."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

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
        from meridian.model import model, spec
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


def run_meridian(
    frame: pd.DataFrame,
    output_dir: str | Path,
    profile_name: str = "standard",
    holdout_weeks: int = DEFAULT_HOLDOUT_WEEKS,
    seed: int = 2026,
    spend_constraint: float = 0.30,
) -> dict[str, Any]:
    """Fit Meridian with a deterministic final-period holdout and export outputs."""
    if profile_name not in PROFILES:
        raise ValueError(f"Unknown sampling profile: {profile_name}")
    if not 0.0 <= spend_constraint <= 1.0:
        raise ValueError("spend_constraint must be between 0 and 1")

    (
        analyzer,
        optimizer,
        summarizer,
        visualizer,
        reviewer,
        data_frame_input_data_builder,
        model,
        spec,
        meridian_serde,
    ) = _meridian_imports()

    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    data = build_meridian_input(frame, data_frame_input_data_builder)

    dates = sorted(pd.to_datetime(frame[TIME_COLUMN]).unique())
    if len(dates) <= holdout_weeks:
        raise ValueError("holdout_weeks must be shorter than the available history")
    holdout_start = pd.Timestamp(dates[-holdout_weeks]).date().isoformat()
    holdout_end = pd.Timestamp(dates[-1]).date().isoformat()
    training_end = pd.Timestamp(dates[-holdout_weeks - 1]).date().isoformat()
    holdout = spec.HoldoutSpec(
        spec=[spec.DateRange(start_date=holdout_start, end_date=holdout_end)]
    )
    model_spec = spec.ModelSpec(
        holdout=holdout,
        max_lag=DEFAULT_MAX_LAG_WEEKS,
        adstock_decay_spec="geometric",
        saturation_spec="hill",
        media_prior_type="roi",
    )
    mmm = model.Meridian(input_data=data, model_spec=model_spec)
    sampling = PROFILES[profile_name]

    mmm.sample_prior(sampling.prior_draws, seed=seed)
    mmm.sample_posterior(
        n_chains=sampling.chains,
        n_adapt=sampling.adapt,
        n_burnin=sampling.burnin,
        n_keep=sampling.draws,
        seed=seed,
    )

    health = reviewer.ModelReviewer(mmm).run()
    health.output_model_health_card(filename="model_health.html", filepath=str(output))
    health_status = {
        "overall_status": str(health.overall_status),
        "summary_message": health.summary_message,
        "health_score": float(health.health_score),
        "checks_status": {str(key): str(value) for key, value in health.checks_status.items()},
        "channel_calibration_status": dict(health.channel_calibration_status),
        "experimental_calibration_claimed": False,
    }
    (output / "model_health.json").write_text(
        json.dumps(health_status, indent=2, default=str), encoding="utf-8"
    )

    diagnostics = visualizer.ModelDiagnostics(mmm)
    _save_chart(diagnostics.plot_rhat_boxplot(), output / "rhat_diagnostics.html")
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

    start_date = pd.Timestamp(dates[0]).date().isoformat()
    end_date = pd.Timestamp(dates[-1]).date().isoformat()
    summarizer.Summarizer(mmm).output_model_results_summary(
        "model_results.html", str(output), start_date, end_date
    )

    # Optimization is restricted to the fitted training window. The final 13 weeks remain
    # an untouched predictive evaluation period and are not used to set the proposed mix.
    optimization_results = optimizer.BudgetOptimizer(mmm).optimize(
        start_date=start_date,
        end_date=training_end,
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
    meridian_serde.save_meridian(mmm, str(output / "meridian_model.binpb"))

    return {
        "framework": "Google Meridian",
        "profile": profile_name,
        "decision_grade_sampling_profile": sampling.decision_grade,
        "chains": sampling.chains,
        "adapt_draws_per_chain": sampling.adapt,
        "burnin_draws_per_chain": sampling.burnin,
        "kept_draws_per_chain": sampling.draws,
        "prior_draws": sampling.prior_draws,
        "seed": seed,
        "holdout_start": holdout_start,
        "holdout_end": holdout_end,
        "holdout_weeks": holdout_weeks,
        "optimization_start": start_date,
        "optimization_end": training_end,
        "max_lag_weeks": DEFAULT_MAX_LAG_WEEKS,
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
        "artifacts": sorted(path.name for path in output.iterdir()),
    }
