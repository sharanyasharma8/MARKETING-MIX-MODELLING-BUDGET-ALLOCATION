"""Posterior dependence checks for media-response parameter identifiability.

This module summarizes posterior dependence. High correlation is a diagnostic signal,
not proof that a parameter pair is unidentified or that the model is causally invalid.
"""

from __future__ import annotations

import itertools
import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

DEFAULT_PARAMETER_FAMILIES = (
    "alpha_m",
    "ec_m",
    "roi_m",
    "beta_m",
    "eta_m",
    "beta_gm",
    "tau_g",
    "mu_t",
    "knot_values",
    "gamma_gc",
    "gamma_gn",
    "beta_gn",
    "beta_gom",
    "alpha_om",
    "ec_om",
    "eta_om",
    "beta_om",
)
DEFAULT_STRONG_CORRELATION = 0.80


def _coordinate_values(data_array: Any, dimension: str, length: int) -> list[str]:
    """Return stable labels for one posterior dimension."""
    coordinates = getattr(data_array, "coords", {})
    try:
        values = np.asarray(coordinates[dimension].values).reshape(-1)
        if len(values) == length:
            return [str(value) for value in values]
    except (KeyError, TypeError, AttributeError, ValueError):
        pass
    return [str(index) for index in range(length)]


def _parameter_draws(
    family: str, data_array: Any
) -> list[dict[str, Any]]:
    """Expand one xarray posterior variable into named scalar draw series."""
    dimensions = tuple(getattr(data_array, "dims", ()))
    if "chain" not in dimensions or "draw" not in dimensions:
        return []
    other_dimensions = [name for name in dimensions if name not in {"chain", "draw"}]
    try:
        ordered = data_array.transpose("chain", "draw", *other_dimensions)
        values = np.asarray(ordered.values, dtype=float)
    except (AttributeError, TypeError, ValueError):
        return []

    if values.ndim < 2 or values.shape[0] < 1 or values.shape[1] < 2:
        return []
    sample_count = values.shape[0] * values.shape[1]
    parameter_shape = values.shape[2:]
    flattened = values.reshape(sample_count, -1)

    labels = {
        dimension: _coordinate_values(data_array, dimension, length)
        for dimension, length in zip(other_dimensions, parameter_shape, strict=True)
    }
    indices: Iterable[tuple[int, ...]]
    indices = np.ndindex(parameter_shape) if parameter_shape else [()]
    records = []
    for flat_index, index in enumerate(indices):
        coordinate_values = {
            dimension: labels[dimension][position]
            for dimension, position in zip(other_dimensions, index, strict=True)
        }
        if coordinate_values:
            suffix = ", ".join(coordinate_values.values())
            parameter = f"{family}[{suffix}]"
        else:
            parameter = family
        draws = flattened[:, flat_index]
        finite = draws[np.isfinite(draws)]
        standard_deviation = float(np.std(finite, ddof=1)) if len(finite) > 1 else None
        channel = next(
            (value for value in coordinate_values.values() if value.startswith("Channel")),
            None,
        )
        geography = next(
            (value for value in coordinate_values.values() if value.startswith("Geo")),
            None,
        )
        if family.endswith("_om") or any(
            value.startswith("Organic_channel") for value in coordinate_values.values()
        ):
            group = "organic_media_response"
        elif channel is not None:
            group = f"media_channel:{channel}"
        elif geography is not None:
            group = f"geography:{geography}"
        else:
            group = f"parameter_family:{family}"
        records.append(
            {
                "parameter": parameter,
                "parameter_family": family,
                "coordinates": coordinate_values,
                "group": group,
                "draws": draws,
                "posterior_sd": standard_deviation,
                "finite_draw_count": int(len(finite)),
            }
        )
    return records


def _correlation_row(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    """Calculate pairwise posterior dependence without treating constants as priors."""
    x = np.asarray(left["draws"], dtype=float)
    y = np.asarray(right["draws"], dtype=float)
    finite = np.isfinite(x) & np.isfinite(y)
    x = x[finite]
    y = y[finite]
    row = {
        "group": left["group"],
        "parameter_left": left["parameter"],
        "parameter_right": right["parameter"],
        "family_left": left["parameter_family"],
        "family_right": right["parameter_family"],
        "paired_draws": int(len(x)),
        "pearson_correlation": None,
        "spearman_correlation": None,
        "status": "assessed",
    }
    if len(x) < 3 or np.std(x) == 0.0 or np.std(y) == 0.0:
        row["status"] = "zero_variance_or_insufficient_draws"
        return row
    pearson = float(np.corrcoef(x, y)[0, 1])
    spearman = float(spearmanr(x, y).statistic)
    if not np.isfinite(pearson) or not np.isfinite(spearman):
        row["status"] = "correlation_undefined"
        return row
    row["pearson_correlation"] = pearson
    row["spearman_correlation"] = spearman
    return row


def analyze_posterior_dependence(
    inference_data: Any,
    *,
    deterministic_prior_families: Iterable[str] = (),
    parameter_families: Iterable[str] = DEFAULT_PARAMETER_FAMILIES,
    strong_correlation_threshold: float = DEFAULT_STRONG_CORRELATION,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Export pairwise posterior dependence for media channels and geo effects.

    A scalar is excluded as deterministic only when its configured model prior is
    supplied in deterministic_prior_families. Constant draws under a stochastic or
    unknown prior remain unresolved and are never reclassified as deterministic.
    """
    if not 0.0 < strong_correlation_threshold <= 1.0:
        raise ValueError("strong_correlation_threshold must be in (0, 1].")
    posterior = getattr(inference_data, "posterior", None)
    if posterior is None:
        raise ValueError("InferenceData has no posterior group.")
    data_vars = getattr(posterior, "data_vars", {})
    if not data_vars:
        raise ValueError("InferenceData posterior has no named variables.")

    deterministic = set(deterministic_prior_families)
    requested = tuple(dict.fromkeys(str(name) for name in parameter_families))
    available = [name for name in requested if name in data_vars]
    missing = [name for name in requested if name not in data_vars]

    scalars: list[dict[str, Any]] = []
    constant_unresolved: list[str] = []
    deterministic_excluded: list[str] = sorted(deterministic.intersection(data_vars))
    for family in available:
        if family in deterministic:
            continue
        family_records = _parameter_draws(family, posterior[family])
        for record in family_records:
            if record["posterior_sd"] is None or record["posterior_sd"] == 0.0:
                constant_unresolved.append(record["parameter"])
            scalars.append(record)

    grouped: dict[str, list[dict[str, Any]]] = {}
    for record in scalars:
        if record["posterior_sd"] is not None and record["posterior_sd"] > 0.0:
            grouped.setdefault(record["group"], []).append(record)

    pairs: list[dict[str, Any]] = []
    for group_records in grouped.values():
        for left, right in itertools.combinations(group_records, 2):
            pairs.append(_correlation_row(left, right))

    assessed = [
        row for row in pairs
        if row["status"] == "assessed" and row["pearson_correlation"] is not None
    ]
    strong = [
        row for row in assessed
        if abs(row["pearson_correlation"]) >= strong_correlation_threshold
    ]
    variation_rows = [
        {
            "parameter": record["parameter"],
            "parameter_family": record["parameter_family"],
            "group": record["group"],
            "posterior_sd": record["posterior_sd"],
            "finite_draw_count": record["finite_draw_count"],
            "status": (
                "variable"
                if record["posterior_sd"] is not None and record["posterior_sd"] > 0.0
                else "constant_posterior_unresolved"
            ),
        }
        for record in scalars
    ]
    summary = {
        "status": "available" if assessed else "unavailable",
        "method": "pairwise Pearson and Spearman correlation across aligned chain/draw samples",
        "parameter_families_requested": list(requested),
        "parameter_families_available": available,
        "parameter_families_missing": missing,
        "deterministic_prior_families_excluded": sorted(deterministic_excluded),
        "scalar_parameters_assessed_for_variation": len(scalars),
        "constant_posterior_parameters_unresolved": sorted(constant_unresolved),
        "pairwise_comparisons": len(pairs),
        "pairwise_comparisons_assessed": len(assessed),
        "strong_correlation_threshold": strong_correlation_threshold,
        "strong_posterior_dependence_pairs": len(strong),
        "largest_absolute_pearson_correlation": (
            max(abs(row["pearson_correlation"]) for row in assessed)
            if assessed else None
        ),
        "interpretation": (
            "Pairwise posterior dependence is a screening diagnostic. Strong correlation "
            "can indicate parameter trade-offs or weak separate identification, but it "
            "does not by itself prove non-identifiability. Constant draws with stochastic "
            "or unknown priors remain unresolved and are not treated as deterministic."
        ),
    }

    if output_dir is not None:
        output = Path(output_dir)
        output.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(pairs).to_csv(output / "posterior_parameter_dependence.csv", index=False)
        pd.DataFrame(variation_rows).to_csv(
            output / "posterior_parameter_variation.csv", index=False
        )
        (output / "posterior_dependence_summary.json").write_text(
            json.dumps(summary, indent=2, allow_nan=False), encoding="utf-8"
        )
    return summary


def write_posterior_dependence(
    inference_data: Any,
    output_dir: str | Path,
    *,
    deterministic_prior_families: Iterable[str] = (),
) -> dict[str, Any]:
    """Write the standard posterior-dependence evidence bundle."""
    return analyze_posterior_dependence(
        inference_data,
        deterministic_prior_families=deterministic_prior_families,
        output_dir=output_dir,
    )
