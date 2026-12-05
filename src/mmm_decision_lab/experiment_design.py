"""Geographic experiment design and cluster-level power planning.

All assignments and power simulations produced here are design-planning outputs.
They are never registered as observed experiment evidence.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import nct, t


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


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(_json_safe(payload), indent=2, sort_keys=True),
        encoding="utf-8",
    )


def _training_panel_sha256(training: pd.DataFrame) -> str:
    """Hash a stable serialization of the training-only geo-week planning panel."""
    canonical = training.sort_values(["geo", "time"]).reset_index(drop=True)
    serialized = canonical.to_csv(
        index=False,
        date_format="%Y-%m-%d",
        float_format="%.12g",
        lineterminator="\n",
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _training_panel(
    panel: pd.DataFrame,
    *,
    holdout_weeks: int,
) -> tuple[pd.DataFrame, pd.DatetimeIndex, str]:
    required = {"geo", "time", "conversions", "population"}
    missing = sorted(required - set(panel.columns))
    if missing:
        raise ValueError(f"Planning panel is missing required columns: {missing}")
    if (
        isinstance(holdout_weeks, bool)
        or not isinstance(holdout_weeks, int)
        or holdout_weeks < 1
    ):
        raise ValueError("holdout_weeks must be a positive integer")

    data = panel.loc[:, ["geo", "time", "conversions", "population"]].copy()
    if data[["geo", "time"]].isna().any().any():
        raise ValueError("Planning panel contains missing geography or weekly date identifiers")
    data["geo"] = data["geo"].astype(str).str.strip()
    data["time"] = pd.to_datetime(data["time"], errors="coerce")
    data["conversions"] = pd.to_numeric(data["conversions"], errors="coerce")
    data["population"] = pd.to_numeric(data["population"], errors="coerce")
    if (
        data[["geo", "time", "conversions", "population"]].isna().any().any()
        or (data["geo"] == "").any()
        or not np.isfinite(data["conversions"]).all()
        or not np.isfinite(data["population"]).all()
        or (data["population"] <= 0).any()
        or (data["conversions"] < 0).any()
    ):
        raise ValueError("Planning panel contains missing or invalid geo-week values")
    if data.duplicated(["geo", "time"]).any():
        raise ValueError("Planning panel contains duplicate geography-week rows")

    dates = pd.DatetimeIndex(sorted(data["time"].unique()))
    if len(dates) <= holdout_weeks + 8:
        raise ValueError("Not enough weekly observations for training and design windows")
    expected = pd.date_range(dates[0], dates[-1], freq="7D")
    if not dates.equals(pd.DatetimeIndex(expected)):
        raise ValueError("Planning panel must contain consecutive weekly dates")
    geo_counts = data.groupby("geo")["time"].nunique()
    if not geo_counts.eq(len(dates)).all():
        raise ValueError("Planning panel must be a balanced geography-week panel")
    population_counts = data.groupby("geo")["population"].nunique()
    if not population_counts.eq(1).all():
        raise ValueError("Population must be constant within each geography")

    training_end = dates[-holdout_weeks - 1]
    training = data.loc[data["time"] <= training_end].copy()
    training_dates = pd.DatetimeIndex(sorted(training["time"].unique()))
    return training, training_dates, training_end.date().isoformat()


def _baseline_features(
    training: pd.DataFrame,
    dates: pd.DatetimeIndex,
    *,
    baseline_weeks: int,
    treatment_weeks: int,
) -> pd.DataFrame:
    if baseline_weeks < 4 or treatment_weeks < 2:
        raise ValueError("Use at least four baseline weeks and two treatment weeks")
    if len(dates) < baseline_weeks + treatment_weeks:
        raise ValueError("Training period is too short for the requested design windows")
    pre_dates = dates[-(baseline_weeks + treatment_weeks) : -treatment_weeks]
    post_dates = dates[-treatment_weeks:]
    pre = training.loc[training["time"].isin(pre_dates)].copy()
    post = training.loc[training["time"].isin(post_dates)].copy()
    pre["kpi_per_1000"] = pre["conversions"] / pre["population"] * 1000.0
    post["kpi_per_1000"] = post["conversions"] / post["population"] * 1000.0
    features = (
        pre.groupby("geo", as_index=False)
        .agg(
            pre_kpi_per_1000=("kpi_per_1000", "mean"),
            population=("population", "first"),
            pre_kpi_sd=("kpi_per_1000", "std"),
        )
    )
    features["log_population"] = np.log(features["population"])
    features["pre_kpi_sd"] = features["pre_kpi_sd"].fillna(0.0)
    features["historical_post_kpi_per_1000"] = post.groupby("geo")[
        "kpi_per_1000"
    ].mean().reindex(features["geo"]).to_numpy()
    return features.sort_values("geo").reset_index(drop=True)


def _standardize(values: np.ndarray) -> np.ndarray:
    scale = np.std(values, axis=0, ddof=1)
    scale = np.where(scale > 1e-12, scale, 1.0)
    return (values - np.mean(values, axis=0)) / scale


def _matched_pairs(features: pd.DataFrame, rng: np.random.Generator) -> list[list[int]]:
    if len(features) % 2:
        raise ValueError("Matched-pair assignment requires an even number of geographies")
    values = _standardize(
        features[["pre_kpi_per_1000", "log_population"]].to_numpy(dtype=float)
    )
    remaining = list(rng.permutation(len(features)))
    pairs: list[list[int]] = []
    while remaining:
        first = remaining.pop(0)
        distances = np.linalg.norm(values[remaining] - values[first], axis=1)
        second_position = int(np.argmin(distances))
        second = remaining.pop(second_position)
        pairs.append([first, second])
    return pairs


def _assign(
    geographies: list[str],
    method: str,
    rng: np.random.Generator,
    *,
    ratio: float = 0.5,
    blocks: dict[str, list[str]] | None = None,
) -> tuple[np.ndarray, list[str]]:
    n = len(geographies)
    treatment = np.zeros(n, dtype=int)
    block_labels = [""] * n
    positions = {geo: index for index, geo in enumerate(geographies)}

    if method == "simple_random":
        count = min(max(int(round(n * ratio)), 1), n - 1)
        chosen = rng.choice(n, size=count, replace=False)
        treatment[chosen] = 1
    elif method == "matched_pair":
        if not np.isclose(ratio, 0.5):
            raise ValueError("Matched-pair designs require a 50/50 allocation")
        if not blocks:
            raise ValueError("Matched-pair assignments require matched-pair blocks")
        for block_name, members in sorted(blocks.items()):
            if len(members) != 2:
                raise ValueError("Every matched-pair block must contain exactly two geographies")
            chosen = int(rng.integers(0, 2))
            treatment[positions[members[chosen]]] = 1
            for geo in members:
                block_labels[positions[geo]] = block_name
    elif method == "blocked":
        if not blocks:
            raise ValueError("Blocked assignments require block membership")
        ordered_blocks = sorted(blocks.items())
        block_count = len(ordered_blocks)
        target_total = min(
            max(int(round(n * ratio)), block_count),
            n - block_count,
        )
        counts = [
            min(max(int(np.floor(len(members) * ratio)), 1), len(members) - 1)
            for _, members in ordered_blocks
        ]
        while sum(counts) < target_total:
            candidates = [
                index
                for index, (_, members) in enumerate(ordered_blocks)
                if counts[index] < len(members) - 1
            ]
            if not candidates:
                break
            selected = max(
                candidates,
                key=lambda index: (
                    len(ordered_blocks[index][1]) * ratio - np.floor(
                        len(ordered_blocks[index][1]) * ratio
                    ),
                    -index,
                ),
            )
            counts[selected] += 1
        while sum(counts) > target_total:
            candidates = [
                index
                for index, (_, members) in enumerate(ordered_blocks)
                if counts[index] > 1
            ]
            if not candidates:
                break
            selected = min(
                candidates,
                key=lambda index: (
                    len(ordered_blocks[index][1]) * ratio - np.floor(
                        len(ordered_blocks[index][1]) * ratio
                    ),
                    index,
                ),
            )
            counts[selected] -= 1
        for (block_name, members), count in zip(ordered_blocks, counts, strict=True):
            chosen = rng.choice(
                [positions[geo] for geo in members], size=count, replace=False
            )
            treatment[chosen] = 1
            for geo in members:
                block_labels[positions[geo]] = block_name
    else:
        raise ValueError("method must be simple_random, matched_pair, or blocked")
    return treatment, block_labels


def _make_blocks(
    features: pd.DataFrame,
    method: str,
    rng: np.random.Generator,
    *,
    block_count: int,
) -> dict[str, list[str]]:
    geographies = features["geo"].astype(str).tolist()
    if method == "simple_random":
        return {}
    if method == "matched_pair":
        pairs = _matched_pairs(features, rng)
        return {
            f"PAIR-{index + 1:02d}": [geographies[item] for item in pair]
            for index, pair in enumerate(pairs)
        }
    if method != "blocked":
        raise ValueError("method must be simple_random, matched_pair, or blocked")
    count = min(max(block_count, 2), max(len(geographies) // 2, 2))
    ordered = features.sort_values(
        ["pre_kpi_per_1000", "log_population", "geo"]
    )["geo"].astype(str).tolist()
    chunks = np.array_split(np.asarray(ordered, dtype=object), count)
    return {
        f"BLOCK-{index + 1:02d}": [str(geo) for geo in chunk.tolist()]
        for index, chunk in enumerate(chunks)
    }


def _preregistration(
    *,
    channel_group: str,
    baseline_weeks: int,
    treatment_weeks: int,
    n_geographies: int,
    n_treatment: int,
    n_control: int,
    alpha: float,
    target_power: float,
    eligibility_criteria: list[str],
    planned_exclusions: list[dict[str, Any]],
) -> str:
    exclusion_text = (
        "\n".join(
            f"- {item['geo']}: {item['reason']} (decision date {item['decision_date']})"
            for item in planned_exclusions
        )
        if planned_exclusions
        else "No planned exclusions are recorded for this design."
    )
    eligibility_text = "\n".join(f"- {item}" for item in eligibility_criteria)
    return f"""# Pre-registration template: geographic incrementality study

## Objective
Estimate the intention-to-treat effect of a pre-specified media intervention on the
weekly KPI across randomized geographies.

## Hypothesis
The mean post-period KPI rate per 1,000 residents differs between geographies assigned
to the treatment and control conditions. The default test is two-sided.

## Primary estimand
The average geography-level intention-to-treat difference in post-period KPI per 1,000
residents, comparing assigned treatment with assigned control. Assignment, not received
exposure, defines treatment status.

## Assignment mechanism
Geo-level {n_geographies}-cluster design with {n_treatment} treatment and {n_control}
control geographies. The randomization method and seed are recorded in
design_manifest.json. The assignment file is a planning output only.

## Treatment and control definitions
Treatment: apply the pre-specified intervention to {channel_group} in assigned
treatment geographies during the treatment window.
Control: maintain the documented business-as-usual media condition. Record any
incremental treatment exposure separately from total channel spend.

## KPI and measurement window
Primary KPI: conversions per 1,000 residents, unless a different pre-specified KPI is
documented before the study starts. The retrospective planning window uses
{baseline_weeks} baseline weeks and {treatment_weeks} treatment weeks.

## Eligibility and planned exclusions
Eligibility criteria:
{eligibility_text}

Planned exclusions:
{exclusion_text}

Record any excluded geography, reason, decision date and whether the exclusion was
decided before assignment. Do not remove geographies because their observed outcome is
inconvenient.

## Statistical analysis
Primary estimator: unadjusted geo-level ITT difference in post-period KPI rate.
Precision estimator: baseline-adjusted ANCOVA with pre-period KPI rate and declared
pre-treatment covariates. Difference-in-differences is secondary and requires a
defensible parallel-trends assumption. Randomization inference must reproduce the
assignment mechanism. Geographies, not geo-week rows, are the inference units.

## Sample size and power assumptions
Two-sided significance level: {alpha:.3f}. Target power: {target_power:.2%}.
The sample contains {n_geographies} geographies. Power and MDE estimates use
historical simulated panel variation and are planning calculations, not experimental
results.

## Interference and validity risks
Assess cross-geo media spillovers, shared national campaigns, treatment leakage,
control exposure, differential delivery, concurrent interventions, missing KPI data,
non-compliance and changes in geography composition. Unmeasured risks remain
NOT_ASSESSED; randomization does not remove interference or measurement problems.
"""


def plan_geo_experiment(
    panel: pd.DataFrame,
    *,
    output_dir: str | Path | None = None,
    method: str = "blocked",
    seed: int = 2026,
    holdout_weeks: int = 13,
    baseline_weeks: int = 8,
    treatment_weeks: int = 8,
    min_geos_per_arm: int = 8,
    block_count: int = 4,
    channel_group: str = "unspecified channel group",
    alpha: float = 0.05,
    target_power: float = 0.80,
    source_provenance: dict[str, Any] | None = None,
    eligibility_criteria: list[str] | tuple[str, ...] = (
        "Complete historical weekly KPI and population data are available for the geography.",
    ),
    planned_exclusions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Create a reproducible, non-evidence geo assignment plan from historical data."""
    if not isinstance(eligibility_criteria, (list, tuple)) or not eligibility_criteria or any(
        not isinstance(item, str) or not item.strip() for item in eligibility_criteria
    ):
        raise ValueError("eligibility_criteria must contain non-empty strings")
    exclusions = list(planned_exclusions or [])
    excluded_geos = []
    for exclusion in exclusions:
        if not isinstance(exclusion, dict):
            raise ValueError("Each planned exclusion must be an object")
        geo = str(exclusion.get("geo", "")).strip()
        reason = str(exclusion.get("reason", "")).strip()
        decision_date = pd.to_datetime(exclusion.get("decision_date"), errors="coerce")
        if not geo or not reason or pd.isna(decision_date):
            raise ValueError("Each planned exclusion requires a geography, reason and valid decision date")
        if exclusion.get("pre_randomization") is not True:
            raise ValueError("Each planned exclusion must be declared pre_randomization=true")
        excluded_geos.append(geo)
    if len(excluded_geos) != len(set(excluded_geos)):
        raise ValueError("Planned exclusion geography identifiers must be unique")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a non-negative integer")
    for name, value in (
        ("baseline_weeks", baseline_weeks),
        ("treatment_weeks", treatment_weeks),
        ("min_geos_per_arm", min_geos_per_arm),
        ("block_count", block_count),
    ):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{name} must be an integer")
    if baseline_weeks < 4 or treatment_weeks < 2:
        raise ValueError("baseline_weeks must be at least four and treatment_weeks at least two")
    if (
        isinstance(alpha, bool)
        or not isinstance(alpha, (int, float))
        or not np.isfinite(alpha)
        or not 0 < alpha < 1
        or isinstance(target_power, bool)
        or not isinstance(target_power, (int, float))
        or not np.isfinite(target_power)
        or not 0 < target_power < 1
    ):
        raise ValueError("alpha and target_power must be finite numbers between zero and one")
    if not isinstance(channel_group, str) or not channel_group.strip():
        raise ValueError("channel_group must be a non-empty string")
    if min_geos_per_arm < 2:
        raise ValueError("min_geos_per_arm must be at least two")
    if block_count < 2:
        raise ValueError("block_count must be at least two")
    if method not in {"simple_random", "matched_pair", "blocked"}:
        raise ValueError("method must be simple_random, matched_pair, or blocked")

    panel_for_design = panel.copy()
    panel_geos = panel_for_design["geo"].astype(str).str.strip()
    missing_exclusions = sorted(set(excluded_geos) - set(panel_geos.unique()))
    if missing_exclusions:
        raise ValueError(f"Planned exclusions refer to unknown geographies: {missing_exclusions}")
    panel_for_design = panel_for_design.loc[~panel_geos.isin(excluded_geos)].copy()
    training, dates, training_end = _training_panel(
        panel_for_design, holdout_weeks=holdout_weeks
    )
    planned_treatment_start = dates[-treatment_weeks]
    for exclusion in exclusions:
        decision_date = pd.Timestamp(exclusion["decision_date"])
        if decision_date >= planned_treatment_start:
            raise ValueError("Planned exclusions must be recorded before treatment starts")
    features = _baseline_features(
        training,
        dates,
        baseline_weeks=baseline_weeks,
        treatment_weeks=treatment_weeks,
    )
    n = len(features)
    if n < 4:
        raise ValueError("At least four geographies are required for a two-arm design")
    if method == "matched_pair" and n % 2:
        raise ValueError("Matched-pair design requires an even geography count")

    rng = np.random.default_rng(seed)
    blocks = _make_blocks(features, method, rng, block_count=block_count)
    treatment, block_labels = _assign(
        features["geo"].astype(str).tolist(),
        method,
        rng,
        blocks=blocks or None,
    )
    assignment = features[["geo", "pre_kpi_per_1000", "population"]].copy()
    assignment["assignment"] = np.where(treatment == 1, "treatment", "control")
    assignment["randomization_block"] = block_labels
    counts = assignment["assignment"].value_counts().to_dict()
    n_treatment = int(counts.get("treatment", 0))
    n_control = int(counts.get("control", 0))
    warnings: list[str] = []
    if min(n_treatment, n_control) < min_geos_per_arm:
        warnings.append(
            f"Only {min(n_treatment, n_control)} geographies are assigned to the smaller "
            f"arm. The requested minimum is {min_geos_per_arm}."
        )
    if n < 20:
        warnings.append(
            "The available cluster count is small. Conventional cluster-level inference "
            "and power estimates may be unstable."
        )
    if n < 40:
        warnings.append(
            f"The panel contains {n} geographies, fewer than the 40 geographies in the "
            "pinned project dataset."
        )

    pre_dates = dates[-(baseline_weeks + treatment_weeks) : -treatment_weeks]
    post_dates = dates[-treatment_weeks:]
    manifest = {
        "schema_version": "geo-experiment-design.v1",
        "status": "DESIGN_ONLY",
        "design_only": True,
        "synthetic": True,
        "evidence_eligible": False,
        "experiment_id": None,
        "randomization_unit": "geo",
        "randomization_method": method,
        "randomization_seed": seed,
        "assignment_mechanism": (
            "One geography is randomly assigned within each matched pair."
            if method == "matched_pair"
            else "Treatment is randomly allocated within the pre-defined blocks."
            if method == "blocked"
            else "Treatment geographies are selected uniformly without replacement."
        ),
        "n_geographies": n,
        "n_treatment": n_treatment,
        "n_control": n_control,
        "min_geos_per_arm": min_geos_per_arm,
        "eligibility_criteria": list(eligibility_criteria),
        "planned_exclusions": _json_safe(exclusions),
        "excluded_geographies": excluded_geos,
        "channel_group": channel_group,
        "kpi_definition": "Weekly conversions per 1,000 residents",
        "estimand": "itt_geo_mean_post_kpi_per_1000",
        "baseline_weeks": baseline_weeks,
        "treatment_weeks": treatment_weeks,
        "pre_period_start": pre_dates[0].date().isoformat(),
        "pre_period_end": pre_dates[-1].date().isoformat(),
        "treatment_start": post_dates[0].date().isoformat(),
        "treatment_end": post_dates[-1].date().isoformat(),
        "post_period_start": post_dates[0].date().isoformat(),
        "post_period_end": post_dates[-1].date().isoformat(),
        "training_end": training_end,
        "holdout_weeks_excluded": holdout_weeks,
        "training_panel_sha256": _training_panel_sha256(training),
        "historical_planning_data_only": True,
        "alpha": alpha,
        "target_power": target_power,
        "warnings": warnings,
        "known_interference_risks": [
            "Cross-geo media spillovers",
            "Shared national campaigns",
            "Control-group exposure",
            "Differential treatment delivery",
            "Concurrent interventions",
            "Geography migration or composition changes",
        ],
        "pre_analysis_plan_reference": None,
        "source": {
            "kind": "simulated_historical_panel_for_design_planning",
            "source_provenance": _json_safe(source_provenance or {}),
            "description": (
                "The panel is used only to measure historical variation and build a "
                "hypothetical assignment plan. No randomized experiment was run."
            ),
        },
        "assignment": assignment.to_dict(orient="records"),
        "randomization_blocks": blocks,
    }
    preregistration = _preregistration(
        channel_group=channel_group,
        baseline_weeks=baseline_weeks,
        treatment_weeks=treatment_weeks,
        n_geographies=n,
        n_treatment=n_treatment,
        n_control=n_control,
        alpha=alpha,
        target_power=target_power,
        eligibility_criteria=list(eligibility_criteria),
        planned_exclusions=exclusions,
    )
    result = {
        "status": "DESIGN_ONLY",
        "manifest": _json_safe(manifest),
        "assignment": assignment,
        "pre_analysis_plan": preregistration,
    }
    if output_dir is not None:
        destination = Path(output_dir)
        destination.mkdir(parents=True, exist_ok=True)
        assignment.to_csv(destination / "design_assignment.csv", index=False)
        _write_json(destination / "design_manifest.json", manifest)
        (destination / "pre_analysis_plan.md").write_text(
            preregistration, encoding="utf-8"
        )
    return result


def _adjusted_randomization_p_value(
    outcome: np.ndarray,
    treatment: np.ndarray,
    baseline: np.ndarray,
    log_population: np.ndarray,
    reference_assignments: np.ndarray,
) -> float:
    """Monte Carlo randomization p-value for a baseline-adjusted ANCOVA coefficient."""
    covariates = np.column_stack(
        [np.ones(len(outcome)), baseline.astype(float), log_population.astype(float)]
    )
    covariate_inverse = np.linalg.pinv(covariates)
    outcome_residual = outcome - covariates @ (covariate_inverse @ outcome)

    observed_assignment_residual = (
        treatment.astype(float)
        - covariates @ (covariate_inverse @ treatment.astype(float))
    )
    observed_denominator = float(observed_assignment_residual @ observed_assignment_residual)
    if observed_denominator <= 1e-12:
        return 1.0
    observed_statistic = abs(
        float(observed_assignment_residual @ outcome_residual) / observed_denominator
    )

    reference = np.asarray(reference_assignments, dtype=float)
    if reference.ndim != 2 or reference.shape[1] != len(outcome) or len(reference) == 0:
        raise ValueError("Reference assignments must be a non-empty matrix with one column per geography")
    reference_residual = reference - (reference @ covariates) @ covariate_inverse
    denominators = np.einsum("ij,ij->i", reference_residual, reference_residual)
    valid = denominators > 1e-12
    statistics = np.full(len(reference), np.inf)
    statistics[valid] = np.abs(
        reference_residual[valid] @ outcome_residual
    ) / denominators[valid]
    extreme = int(np.count_nonzero(statistics >= observed_statistic))
    return float((extreme + 1) / (len(reference) + 1))


def _analytical_power(
    effect: float,
    sd: float,
    n_geo: int,
    ratio: float,
    alpha: float,
) -> float:
    n_treat = max(int(round(n_geo * ratio)), 1)
    n_control = n_geo - n_treat
    if n_control < 2 or n_treat < 2 or sd <= 0:
        return 0.0
    se = sd * np.sqrt(1.0 / n_treat + 1.0 / n_control)
    # A two-sample test estimates two group means; no ANCOVA covariates are fitted here.
    df = n_geo - 2
    if df <= 0:
        return 0.0
    critical = float(t.ppf(1.0 - alpha / 2.0, df))
    noncentrality = abs(effect) / se
    power = nct.sf(critical, df, noncentrality) + nct.cdf(-critical, df, noncentrality)
    return float(np.clip(power, 0.0, 1.0))


def _validate_design_assignment(
    design_manifest: dict[str, Any],
    features: pd.DataFrame,
    dates: pd.DatetimeIndex,
    training_end: str,
    *,
    baseline_weeks: int,
    treatment_weeks: int,
) -> dict[str, list[str]]:
    """Reject edited or internally inconsistent design assignments before power simulation."""
    geographies = features.index.astype(str).tolist()
    if design_manifest.get("schema_version") != "geo-experiment-design.v1":
        raise ValueError("Unsupported design manifest schema_version")
    if (
        design_manifest.get("status") != "DESIGN_ONLY"
        or design_manifest.get("design_only") is not True
        or design_manifest.get("synthetic") is not True
        or design_manifest.get("evidence_eligible") is not False
        or design_manifest.get("historical_planning_data_only") is not True
    ):
        raise ValueError("Power planning requires an explicitly synthetic DESIGN_ONLY manifest")

    design_seed = design_manifest.get("randomization_seed")
    if isinstance(design_seed, bool) or not isinstance(design_seed, int) or design_seed < 0:
        raise ValueError("Design manifest randomization_seed must be a non-negative integer")

    records = design_manifest.get("assignment")
    if not isinstance(records, list) or len(records) != len(geographies):
        raise ValueError("Design manifest assignment must contain one row per eligible geography")
    assignment = pd.DataFrame(records)
    required = {
        "geo",
        "assignment",
        "randomization_block",
        "pre_kpi_per_1000",
        "population",
    }
    if not required.issubset(assignment.columns):
        missing = sorted(required - set(assignment.columns))
        raise ValueError(f"Design manifest assignment is missing columns: {missing}")
    assignment["geo"] = assignment["geo"].astype(str).str.strip()
    if assignment["geo"].duplicated().any() or set(assignment["geo"]) != set(geographies):
        raise ValueError("Design manifest assignment geographies do not match the eligible planning panel")
    if not set(assignment["assignment"]).issubset({"treatment", "control"}):
        raise ValueError("Design manifest assignment must contain only treatment or control")
    if set(assignment["assignment"]) != {"treatment", "control"}:
        raise ValueError("Design manifest assignment must contain both treatment and control")
    for field in ("pre_kpi_per_1000", "population"):
        assignment[field] = pd.to_numeric(assignment[field], errors="coerce")
        if not np.isfinite(assignment[field]).all():
            raise ValueError(f"Design manifest assignment {field} values must be finite")
    if (assignment["population"] <= 0).any():
        raise ValueError("Design manifest assignment population values must be positive")

    indexed = assignment.set_index("geo").loc[geographies]
    same_baseline = np.allclose(
        indexed["pre_kpi_per_1000"].to_numpy(dtype=float),
        features.loc[geographies, "pre_kpi_per_1000"].to_numpy(dtype=float),
        rtol=1e-10,
        atol=1e-10,
    )
    same_population = np.allclose(
        indexed["population"].to_numpy(dtype=float),
        features.loc[geographies, "population"].to_numpy(dtype=float),
        rtol=1e-10,
        atol=1e-10,
    )
    if not same_baseline or not same_population:
        raise ValueError("Design assignment baseline features do not match the training panel")

    treatment_count = int((assignment["assignment"] == "treatment").sum())
    control_count = int((assignment["assignment"] == "control").sum())
    for field, observed in (
        ("n_geographies", len(geographies)),
        ("n_treatment", treatment_count),
        ("n_control", control_count),
    ):
        declared = design_manifest.get(field)
        if isinstance(declared, bool) or not isinstance(declared, int) or declared != observed:
            raise ValueError(f"Design manifest {field} does not match its assignment rows")

    method = design_manifest.get("randomization_method")
    raw_blocks = design_manifest.get("randomization_blocks")
    if not isinstance(raw_blocks, dict):
        raise ValueError("Design manifest randomization_blocks must be an object")
    blocks: dict[str, list[str]] = {}
    for block_name, members in raw_blocks.items():
        if not isinstance(block_name, str) or not block_name.strip():
            raise ValueError("Randomization block names must be non-empty strings")
        if (
            not isinstance(members, list)
            or len(members) < 2
            or any(not isinstance(geo, str) or not geo.strip() for geo in members)
        ):
            raise ValueError(f"Randomization block {block_name!r} must contain at least two geographies")
        blocks[block_name] = [geo.strip() for geo in members]

    block_labels = indexed["randomization_block"].astype(str).to_dict()
    if method == "simple_random":
        if blocks or any(label.strip() for label in block_labels.values()):
            raise ValueError("Simple-random designs must not declare randomization blocks")
    else:
        flattened = [geo for members in blocks.values() for geo in members]
        if len(flattened) != len(set(flattened)) or set(flattened) != set(geographies):
            raise ValueError("Randomization blocks must partition the eligible geography set exactly once")
        for block_name, members in blocks.items():
            if any(block_labels[geo] != block_name for geo in members):
                raise ValueError("Assignment block labels do not match randomization_blocks")
            if set(indexed.loc[members, "assignment"]) != {"treatment", "control"}:
                raise ValueError("Every randomization block must contain both treatment and control")
            if method == "matched_pair" and len(members) != 2:
                raise ValueError("Every matched-pair block must contain exactly two geographies")
        if method == "matched_pair" and len(blocks) * 2 != len(geographies):
            raise ValueError("Matched-pair blocks do not cover the geography count")
        if method == "blocked" and not blocks:
            raise ValueError("Blocked designs require at least one randomization block")

    replay_rng = np.random.default_rng(design_seed)
    expected_blocks = _make_blocks(
        features.reset_index(),
        method,
        replay_rng,
        block_count=len(blocks),
    )
    if expected_blocks != blocks:
        raise ValueError("Randomization blocks do not match the declared planning method and seed")
    expected_assignment, expected_labels = _assign(
        geographies,
        method,
        replay_rng,
        blocks=expected_blocks or None,
    )
    observed_assignment = (
        indexed["assignment"].eq("treatment").to_numpy(dtype=int)
    )
    if not np.array_equal(expected_assignment, observed_assignment):
        raise ValueError("Design assignment does not match its declared randomization seed")
    if expected_labels != indexed["randomization_block"].astype(str).tolist():
        raise ValueError("Design assignment block labels do not match the seeded planner output")

    if design_manifest.get("training_end") != training_end:
        raise ValueError("Design manifest training_end does not match the planning panel")
    pre_dates = dates[-(baseline_weeks + treatment_weeks) : -treatment_weeks]
    post_dates = dates[-treatment_weeks:]
    expected_dates = {
        "pre_period_start": pre_dates[0].date().isoformat(),
        "pre_period_end": pre_dates[-1].date().isoformat(),
        "treatment_start": post_dates[0].date().isoformat(),
        "treatment_end": post_dates[-1].date().isoformat(),
        "post_period_start": post_dates[0].date().isoformat(),
        "post_period_end": post_dates[-1].date().isoformat(),
    }
    if any(design_manifest.get(field) != value for field, value in expected_dates.items()):
        raise ValueError("Design manifest measurement dates do not match the planned panel windows")
    return blocks


def simulate_geo_power(
    panel: pd.DataFrame,
    design_manifest: dict[str, Any],
    *,
    effect_grid: list[float] | tuple[float, ...] | None = None,
    alpha: float = 0.05,
    target_powers: tuple[float, ...] = (0.80, 0.90),
    simulations: int = 500,
    randomization_permutations: int = 199,
    seed: int = 2026,
    allocation_ratios: tuple[float, ...] = (0.50, 0.60, 0.70),
) -> dict[str, Any]:
    """Estimate MDE and power with geo-cluster moving-block residual simulation.

    Every replicate assigns whole geographies. Contiguous weekly residual blocks are
    resampled, preserving within-geography temporal dependence and common time alignment.
    Simulated effects are assumptions for design planning, not observed treatment effects.
    """
    if design_manifest.get("status") != "DESIGN_ONLY" or not design_manifest.get(
        "synthetic", False
    ):
        raise ValueError("Power planning requires a DESIGN_ONLY manifest")
    method = str(design_manifest.get("randomization_method", ""))
    if method not in {"simple_random", "matched_pair", "blocked"}:
        raise ValueError("Design manifest has an unsupported randomization_method")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a non-negative integer")
    if isinstance(simulations, bool) or not isinstance(simulations, int) or simulations < 50:
        raise ValueError("simulations must be an integer of at least 50")
    if (
        isinstance(randomization_permutations, bool)
        or not isinstance(randomization_permutations, int)
        or randomization_permutations < 99
    ):
        raise ValueError("randomization_permutations must be an integer of at least 99")
    if isinstance(alpha, bool) or not 0 < alpha < 1:
        raise ValueError("alpha must be between zero and one")
    if (
        not target_powers
        or any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not np.isfinite(value)
            or not 0 < value < 1
            for value in target_powers
        )
    ):
        raise ValueError("target_powers must contain finite values between zero and one")
    if (
        not allocation_ratios
        or any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not np.isfinite(value)
            or not 0 < value < 1
            for value in allocation_ratios
        )
    ):
        raise ValueError("allocation_ratios must contain finite values between zero and one")
    if method == "matched_pair" and any(
        not np.isclose(value, 0.5) for value in allocation_ratios
    ):
        raise ValueError("Matched-pair designs support only 50/50 allocation")

    holdout_weeks = design_manifest.get("holdout_weeks_excluded", 13)
    if (
        isinstance(holdout_weeks, bool)
        or not isinstance(holdout_weeks, int)
        or holdout_weeks < 1
    ):
        raise ValueError("Design manifest holdout_weeks_excluded must be a positive integer")
    excluded_geographies = design_manifest.get("excluded_geographies", [])
    if (
        not isinstance(excluded_geographies, list)
        or any(not isinstance(geo, str) or not geo.strip() for geo in excluded_geographies)
        or len(excluded_geographies) != len(set(excluded_geographies))
    ):
        raise ValueError("Design manifest excluded_geographies must be a unique list of identifiers")
    if "geo" not in panel:
        raise ValueError("Planning panel must include a geo column")
    power_panel = panel.copy()
    power_geo = power_panel["geo"].astype(str).str.strip()
    unknown_exclusions = sorted(set(excluded_geographies) - set(power_geo.unique()))
    if unknown_exclusions:
        raise ValueError(f"Design manifest excludes unknown geographies: {unknown_exclusions}")
    power_panel = power_panel.loc[~power_geo.isin(excluded_geographies)].copy()
    training, dates, training_end = _training_panel(
        power_panel, holdout_weeks=holdout_weeks
    )
    geographies = sorted(training["geo"].astype(str).unique().tolist())
    treatment_weeks = design_manifest.get("treatment_weeks")
    baseline_weeks = design_manifest.get("baseline_weeks")
    for field, value, minimum in (
        ("treatment_weeks", treatment_weeks, 2),
        ("baseline_weeks", baseline_weeks, 4),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
            raise ValueError(f"Design manifest {field} must be an integer of at least {minimum}")
    observed_panel_sha256 = _training_panel_sha256(training)
    expected_panel_sha256 = design_manifest.get("training_panel_sha256")
    if expected_panel_sha256 != observed_panel_sha256:
        raise ValueError("The training panel does not match the design manifest SHA-256")
    features = _baseline_features(
        training,
        dates,
        baseline_weeks=baseline_weeks,
        treatment_weeks=treatment_weeks,
    ).set_index("geo").loc[geographies]
    blocks = _validate_design_assignment(
        design_manifest,
        features,
        dates,
        training_end,
        baseline_weeks=baseline_weeks,
        treatment_weeks=treatment_weeks,
    )
    matrix_frame = training.assign(
        kpi_per_1000=training["conversions"] / training["population"] * 1000.0
    ).pivot(index="geo", columns="time", values="kpi_per_1000")
    matrix = matrix_frame.loc[geographies].to_numpy(dtype=float)
    geo_means = matrix.mean(axis=1, keepdims=True)
    week_means = matrix.mean(axis=0, keepdims=True)
    residuals = matrix - geo_means - week_means + float(matrix.mean())
    residual_sd = float(np.std(residuals, ddof=1))
    if not np.isfinite(residual_sd) or residual_sd <= 0:
        raise ValueError("Historical panel does not contain usable within-geo variation")

    base = features["pre_kpi_per_1000"].to_numpy(dtype=float)
    log_population = features["log_population"].to_numpy(dtype=float)
    resampled_window_weeks = baseline_weeks + treatment_weeks
    post_starts = len(dates) - resampled_window_weeks + 1
    if post_starts < 1:
        raise ValueError("Not enough training weeks for the baseline and treatment windows")

    if effect_grid is None:
        maximum = max(3.0 * residual_sd / np.sqrt(treatment_weeks), 0.05)
        effects = np.linspace(0.0, maximum, 11)
    else:
        effects = np.asarray(effect_grid, dtype=float)
        if effects.ndim != 1 or len(effects) < 2 or not np.isfinite(effects).all():
            raise ValueError("effect_grid must contain at least two finite numbers")
        if (effects < 0).any() or not np.all(np.diff(effects) > 0):
            raise ValueError("effect_grid must be increasing and non-negative")
        if not np.isclose(effects[0], 0.0):
            effects = np.insert(effects, 0, 0.0)

    rng = np.random.default_rng(seed)
    rows: list[dict[str, Any]] = []
    for ratio in allocation_ratios:
        if not 0 < ratio < 1:
            raise ValueError("allocation_ratios must be between zero and one")
        if method == "matched_pair" and not np.isclose(ratio, 0.5):
            continue
        significant_counts = np.zeros(len(effects), dtype=int)
        realized_treatment_counts = []
        for _ in range(simulations):
            start = int(rng.integers(0, post_starts))
            sampled_window = residuals[
                :, start : start + resampled_window_weeks
            ]
            if sampled_window.shape != (len(geographies), resampled_window_weeks):
                raise RuntimeError("Resampled baseline and treatment window is incomplete")
            sampled_baseline = base + sampled_window[:, :baseline_weeks].mean(axis=1)
            sampled_post = base + sampled_window[:, baseline_weeks:].mean(axis=1)
            assignment, _ = _assign(
                geographies,
                method,
                rng,
                ratio=float(ratio),
                blocks=blocks or None,
            )
            realized_treatment_counts.append(int(assignment.sum()))
            reference_assignments = np.vstack(
                [
                    _assign(
                        geographies,
                        method,
                        rng,
                        ratio=float(ratio),
                        blocks=blocks or None,
                    )[0]
                    for _ in range(randomization_permutations)
                ]
            )
            for effect_index, effect in enumerate(effects):
                outcome = sampled_post + float(effect) * assignment
                p_value = _adjusted_randomization_p_value(
                    outcome,
                    assignment,
                    sampled_baseline,
                    log_population,
                    reference_assignments,
                )
                if p_value <= alpha:
                    significant_counts[effect_index] += 1

        for effect_index, effect in enumerate(effects):
            power = significant_counts[effect_index] / simulations
            mcse = float(np.sqrt(power * (1.0 - power) / simulations))
            rows.append(
                {
                    "allocation_ratio": float(ratio),
                    "realized_treatment_ratio": float(
                        np.mean(realized_treatment_counts) / len(geographies)
                    ),
                    "realized_treatment_geographies": float(
                        np.mean(realized_treatment_counts)
                    ),
                    "realized_control_geographies": float(
                        len(geographies) - np.mean(realized_treatment_counts)
                    ),
                    "effect_per_1000": float(effect),
                    "power": float(power),
                    "monte_carlo_se": mcse,
                    "simulations": simulations,
                    "randomization_permutations": randomization_permutations,
                    "alpha": alpha,
                }
            )

    power_curve = pd.DataFrame(rows)
    baseline_mean_per_1000 = float(np.mean(base))
    mde_by_ratio: dict[str, Any] = {}
    mde_method_by_ratio: dict[str, Any] = {}
    for ratio, group in power_curve.groupby("allocation_ratio"):
        group = group.sort_values("effect_per_1000")
        effect_values = group["effect_per_1000"].to_numpy(dtype=float)
        monotone_power = np.maximum.accumulate(group["power"].to_numpy(dtype=float))
        result_for_ratio: dict[str, float | None] = {}
        for target in target_powers:
            reached = np.flatnonzero(monotone_power >= target)
            if len(reached) == 0:
                result_for_ratio[str(target)] = None
                continue
            upper = int(reached[0])
            if upper == 0:
                mde = float(effect_values[0])
            else:
                lower = upper - 1
                lower_power = float(monotone_power[lower])
                upper_power = float(monotone_power[upper])
                if np.isclose(upper_power, lower_power):
                    mde = float(effect_values[upper])
                else:
                    fraction = (target - lower_power) / (upper_power - lower_power)
                    mde = float(
                        effect_values[lower]
                        + fraction * (effect_values[upper] - effect_values[lower])
                    )
            result_for_ratio[str(target)] = mde
        mde_by_ratio[str(ratio)] = result_for_ratio
        mde_method_by_ratio[str(ratio)] = {
            str(target): {
                "effect_per_1000": result_for_ratio[str(target)],
                "baseline_relative_lift_percent": (
                    float(result_for_ratio[str(target)] / baseline_mean_per_1000 * 100.0)
                    if result_for_ratio[str(target)] is not None and baseline_mean_per_1000 > 0
                    else None
                ),
                "method": "linear interpolation on the monotone empirical power curve",
            }
            for target in target_powers
        }

    observed_post_sd = float(
        np.std(residuals[:, -treatment_weeks:].mean(axis=1), ddof=1)
    )
    type_i_error_by_ratio: dict[str, Any] = {}
    for ratio, group in power_curve.groupby("allocation_ratio"):
        null_rows = group.loc[np.isclose(group["effect_per_1000"], 0.0)]
        if not null_rows.empty:
            null_row = null_rows.iloc[0]
            type_i_error_by_ratio[str(ratio)] = {
                "estimated_rejection_rate": float(null_row["power"]),
                "monte_carlo_se": float(null_row["monte_carlo_se"]),
                "nominal_alpha": alpha,
                "simulations": simulations,
            }

    required_geographies_by_allocation: dict[str, Any] = {}
    for ratio_key, target_effects in mde_by_ratio.items():
        ratio = float(ratio_key)
        required_for_ratio: dict[str, int | None] = {}
        for target in target_powers:
            effect_at_mde = target_effects[str(target)]
            required_for_target = None
            if effect_at_mde is not None:
                start_n = 8
                for n_geo in range(start_n, 401):
                    if method == "matched_pair" and n_geo % 2:
                        continue
                    if _analytical_power(
                        effect_at_mde, observed_post_sd, n_geo, ratio, alpha
                    ) >= target:
                        required_for_target = n_geo
                        break
            required_for_ratio[str(target)] = required_for_target
        required_geographies_by_allocation[ratio_key] = required_for_ratio

    balanced_requirements = required_geographies_by_allocation.get("0.5", {})
    required_geographies_by_target = {
        str(target): balanced_requirements.get(str(target))
        for target in target_powers
    }
    required_geographies = required_geographies_by_target.get(str(max(target_powers)))
    required_for_reference_effect: dict[str, Any] = {}
    for ratio_key in sorted(required_geographies_by_allocation, key=float):
        ratio = float(ratio_key)
        required_for_reference_effect[ratio_key] = {}
        for target in target_powers:
            count = None
            for n_geo in range(8, 401):
                if method == "matched_pair" and n_geo % 2:
                    continue
                if _analytical_power(float(effects[-1]), observed_post_sd, n_geo, ratio, alpha) >= target:
                    count = n_geo
                    break
            required_for_reference_effect[ratio_key][str(target)] = count

    warnings = [
        "Power estimates use historical simulated panel variation and moving time blocks. They are not evidence from a randomized experiment.",
        "The simulation unit and inference unit are geographies. Geo-week rows are not treated as independent clusters.",
        "With only 40 available geographies, power is sensitive to cluster count and treatment-control balance.",
        "MDE values are interpolated from a finite Monte Carlo grid. The reported cluster-count approximation uses a simpler two-sample noncentral-t model and may differ from the covariate-adjusted simulation.",
    ]
    if any(
        count is not None and count > len(geographies)
        for allocation in required_geographies_by_allocation.values()
        for count in allocation.values()
    ):
        warnings.append(
            "At least one approximate geography requirement at the interpolated MDE exceeds the available cluster count."
        )
    if any(
        abs(item["estimated_rejection_rate"] - alpha) > 3.0 * item["monte_carlo_se"]
        for item in type_i_error_by_ratio.values()
    ):
        warnings.append(
            "At least one null rejection rate differs from nominal alpha by more than three Monte Carlo standard errors; inspect the randomization and inference assumptions."
        )
    if method == "matched_pair" and len(allocation_ratios) > 1:
        warnings.append(
            "Unequal allocation ratios are not simulated for matched-pair randomization."
        )

    return _json_safe(
        {
            "status": "DESIGN_ONLY",
            "synthetic": True,
            "evidence_eligible": False,
            "method": "geo-cluster paired moving-block simulation with assignment-preserving randomization inference for a baseline-adjusted ANCOVA coefficient",
            "randomization_method": method,
            "geographies": len(geographies),
            "treatment_weeks": treatment_weeks,
            "baseline_weeks": baseline_weeks,
            "baseline_mean_kpi_per_1000": baseline_mean_per_1000,
            "temporal_resampling": {
                "method": "common contiguous weekly blocks sampled with replacement",
                "block_length_weeks": resampled_window_weeks,
                "baseline_block_weeks": baseline_weeks,
                "treatment_block_weeks": treatment_weeks,
                "baseline_post_temporal_link_preserved": True,
                "two_way_demeaning": True,
                "geography_unit_preserved": True,
            },
            "historical_variation": {
                "within_geo_week_residual_sd_per_1000": residual_sd,
                "post_window_residual_sd_per_1000": observed_post_sd,
                "source": "training-only simulated historical panel",
            },
            "assumptions": {
                "significance_level": alpha,
                "target_powers": list(target_powers),
                "treatment_effects_per_1000": effects.tolist(),
                "treatment_effect_is_assumed": True,
                "treatment_effect_is_not_observed": True,
                "post_window_length": treatment_weeks,
                "covariates": ["pre_period_kpi_per_1000", "log_population"],
            },
            "simulations_per_effect_and_allocation": simulations,
            "randomization_permutations_per_simulation": randomization_permutations,
            "power_test_statistic": "absolute baseline-adjusted ANCOVA treatment coefficient",
            "power_test_reference_distribution": "Monte Carlo assignments generated from the declared simple, blocked or matched-pair mechanism",
            "random_seed": seed,
            "power_curve": power_curve.to_dict(orient="records"),
            "type_i_error_by_allocation_ratio": type_i_error_by_ratio,
            "mde_by_allocation_ratio": mde_by_ratio,
            "mde_detail_by_allocation_ratio": mde_method_by_ratio,
            "mde_method": "first crossing after monotone cumulative maximum, linearly interpolated between simulated effect-grid points",
            "approximate_required_geographies": required_geographies,
            "approximate_required_geographies_by_target_power": required_geographies_by_target,
            "approximate_required_geographies_by_allocation_ratio": required_geographies_by_allocation,
            "approximate_required_geographies_for_largest_effect_scenario": required_for_reference_effect,
            "required_geographies_assumptions": {
                "method": "two-sample noncentral-t approximation at geo level",
                "variance_source": "historical two-way-demeaned weekly geo rates",
                "standard_error_uses_baseline_covariates": False,
                "interpretation": "A rough sensitivity calculation, not the primary moving-block simulation result.",
            },
            "warnings": warnings,
            "interpretation": (
                "Design planning only. Historical simulated variation and hypothetical effects "
                "cannot be represented as randomization results or model validation."
            ),
        }
    )


def write_power_outputs(
    power_result: dict[str, Any],
    output_dir: str | Path,
) -> tuple[Path, Path]:
    """Write the design-only power report and its power-curve CSV."""
    if (
        power_result.get("status") != "DESIGN_ONLY"
        or power_result.get("synthetic") is not True
    ):
        raise ValueError("Only DESIGN_ONLY power results may be written by this function")
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    json_path = output / "power_analysis.json"
    csv_path = output / "power_curve.csv"
    report_path = output / "power_report.md"
    _write_json(json_path, power_result)
    curve = pd.DataFrame(power_result["power_curve"])
    curve.to_csv(csv_path, index=False)
    svg_path = output / "power_curve.svg"
    ratios = sorted(curve["allocation_ratio"].unique().tolist())
    effects = sorted(curve["effect_per_1000"].unique().tolist())
    width, height = 840, 520
    left, right, top, bottom = 90, 40, 45, 90
    plot_width = width - left - right
    plot_height = height - top - bottom
    effect_min = min(effects)
    effect_max = max(effects)
    effect_span = max(effect_max - effect_min, 1e-12)
    palette = ["#245a8d", "#b56b24", "#31765b"]
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<text x="420" y="25" text-anchor="middle" font-size="18" font-family="sans-serif">Design-only geo experiment power</text>',
    ]
    for tick in (0.0, 0.25, 0.50, 0.75, 1.0):
        y = top + (1.0 - tick) * plot_height
        svg.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#dddddd"/>')
        svg.append(f'<text x="{left-12}" y="{y+4:.1f}" text-anchor="end" font-size="12" font-family="sans-serif">{tick:.2f}</text>')
    svg.extend(
        [
            f'<line x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}" stroke="#333333"/>',
            f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#333333"/>',
            f'<text x="24" y="{top + plot_height/2:.1f}" transform="rotate(-90 24 {top + plot_height/2:.1f})" text-anchor="middle" font-size="13" font-family="sans-serif">Estimated power</text>',
            f'<text x="{left + plot_width/2:.1f}" y="{height-24}" text-anchor="middle" font-size="13" font-family="sans-serif">Hypothetical effect per 1,000 residents</text>',
        ]
    )
    for index, ratio in enumerate(ratios):
        group = curve.loc[curve["allocation_ratio"] == ratio].sort_values("effect_per_1000")
        points = []
        for row in group.itertuples(index=False):
            x = left + (float(row.effect_per_1000) - effect_min) / effect_span * plot_width
            y = top + (1.0 - float(row.power)) * plot_height
            points.append(f"{x:.1f},{y:.1f}")
        colour = palette[index % len(palette)]
        svg.append(
            f'<polyline points="{" ".join(points)}" fill="none" stroke="{colour}" stroke-width="3"/>'
        )
        legend_x = left + 20 + index * 180
        svg.append(f'<line x1="{legend_x}" y1="{height-62}" x2="{legend_x+28}" y2="{height-62}" stroke="{colour}" stroke-width="3"/>')
        svg.append(f'<text x="{legend_x+36}" y="{height-58}" font-size="12" font-family="sans-serif">{ratio:.0%} treatment</text>')
    svg.extend(
        [
            f'<text x="{left}" y="{height-bottom+22}" font-size="11" font-family="sans-serif">{effect_min:.4g}</text>',
            f'<text x="{width-right}" y="{height-bottom+22}" text-anchor="end" font-size="11" font-family="sans-serif">{effect_max:.4g}</text>',
            '<text x="420" y="500" text-anchor="middle" font-size="11" font-family="sans-serif">Historical simulated variation. Hypothetical effects only. Not experiment evidence.</text>',
            '</svg>',
        ]
    )
    svg_path.write_text("\n".join(svg), encoding="utf-8")
    lines = [
        "# Geographic experiment power analysis",
        "",
        "**Status: DESIGN_ONLY.** These calculations use historical simulated panel variation.",
        "",
        f"- Available geographies: {power_result['geographies']}",
        f"- Randomization: {power_result['randomization_method']}",
        f"- Baseline KPI per 1,000 residents: {power_result['baseline_mean_kpi_per_1000']:.2f}",
        f"- Simulations per effect and allocation: {power_result['simulations_per_effect_and_allocation']}",
        "- Power curve: power_curve.svg",
        "",
        "## Interpolated MDE",
        "",
        "Effects are linearly interpolated between points on the monotone Monte Carlo power curve.",
        "",
        "| Treatment allocation | Target power | MDE per 1,000 | Relative to baseline | Approximate geographies |",
        "|---:|---:|---:|---:|---:|",
    ]
    for ratio_key, estimates in sorted(
        power_result["mde_detail_by_allocation_ratio"].items(),
        key=lambda item: float(item[0]),
    ):
        required = power_result["approximate_required_geographies_by_allocation_ratio"].get(
            ratio_key, {}
        )
        for target_key, details in sorted(
            estimates.items(), key=lambda item: float(item[0])
        ):
            effect = details["effect_per_1000"]
            effect_label = f"{effect:.2f}" if effect is not None else "Not reached"
            lift = details["baseline_relative_lift_percent"]
            lift_label = f"{lift:.1f}%" if lift is not None else "Not reached"
            geos = required.get(target_key)
            geo_label = str(geos) if geos is not None else "Not estimable"
            lines.append(
                f"| {float(ratio_key):.0%} | {float(target_key):.0%} | "
                f"{effect_label} | {lift_label} | {geo_label} |"
            )
    lines.extend(
        [
            "",
            "The approximate geography counts use a separate two-sample non-central t calculation. "
            "It does not include the ANCOVA covariate precision used in the moving-block simulation, "
            "so treat it as a rough sensitivity estimate rather than the primary MDE result.",
            "",
            "## Null rejection rates",
            "",
            "| Treatment allocation | Estimated null rejection | Monte Carlo SE | Nominal alpha |",
            "|---:|---:|---:|---:|",
        ]
    )
    for ratio_key, details in sorted(
        power_result["type_i_error_by_allocation_ratio"].items(),
        key=lambda item: float(item[0]),
    ):
        lines.append(
            f"| {float(ratio_key):.0%} | {details['estimated_rejection_rate']:.3f} | "
            f"{details['monte_carlo_se']:.3f} | {details['nominal_alpha']:.3f} |"
        )
    lines.extend(
        [
            "",
            "## Largest-effect scenario",
            "",
            f"The separate analytical calculation for the largest hypothetical grid effect "
            f"({max(row['effect_per_1000'] for row in power_result['power_curve']):.2f} per 1,000) "
            "is reported in power_analysis.json. It is not the sample-size estimate for the interpolated MDE.",
            "",
            "## Warnings",
            "",
            *[f"- {warning}" for warning in power_result["warnings"]],
            "",
            "The effect values in the power curve are hypothetical assumptions. No experiment was run.",
        ]
    )
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return json_path, csv_path
