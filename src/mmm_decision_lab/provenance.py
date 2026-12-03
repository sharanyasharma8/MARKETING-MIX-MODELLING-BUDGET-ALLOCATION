"""Canonical panel fingerprinting and primary-run lineage checks."""

from __future__ import annotations

import hashlib
import json
from typing import Any

import numpy as np
import pandas as pd

from mmm_decision_lab.config import (
    GEO_COLUMN,
    REQUIRED_COLUMNS,
    SOURCE_COMMIT,
    SOURCE_GIT_BLOB_SHA1,
    TIME_COLUMN,
)

FINGERPRINT_VERSION = "mmm-panel-fingerprint-v1"
FINGERPRINT_ROW_ORDER = "lexicographic geography, then ascending calendar date"
FINGERPRINT_NUMERIC_FORMAT = "IEEE-754 float64 rendered with Python format(.17g)"
FINGERPRINT_COLUMNS = tuple(REQUIRED_COLUMNS)

# This is the completed standard-profile primary Meridian run available for the
# comparison handoff. Its archived manifest records the immutable source blob and
# panel dimensions, but predates publication of the canonical panel SHA-256.
PRIMARY_MODEL_REFERENCE: dict[str, Any] = {
    "run_id": 47153400053,
    "run_url": (
        "https://github.com/sharanyasharma8/"
        "MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47153400053"
    ),
    "branch": "account-2/meridian-runtime",
    "commit": "d0ceb44aeeaad9e49af60d52ee183b9c61a8c5fc",
    "profile": "standard",
    "seed": 2026,
    "source_commit": "4229a279581b11ee09ad6f616324f90778480a25",
    "source_git_blob_sha1": "855e25fe5f76cc895d458f456f7a1d45ba5d87b8",
    "row_count": 6240,
    "geography_count": 40,
    "geography_ids": [
        "Geo0", "Geo1", "Geo10", "Geo11", "Geo12", "Geo13", "Geo14",
        "Geo15", "Geo16", "Geo17", "Geo18", "Geo19", "Geo2", "Geo20",
        "Geo21", "Geo22", "Geo23", "Geo24", "Geo25", "Geo26", "Geo27",
        "Geo28", "Geo29", "Geo3", "Geo30", "Geo31", "Geo32", "Geo33",
        "Geo34", "Geo35", "Geo36", "Geo37", "Geo38", "Geo39", "Geo4",
        "Geo5", "Geo6", "Geo7", "Geo8", "Geo9",
    ],
    "week_count": 156,
    "panel_start": "2021-01-25",
    "panel_end": "2024-01-15",
    "holdout_weeks": 13,
    "training_end": "2023-10-16",
    "holdout_start": "2023-10-23",
    "holdout_end": "2024-01-15",
    "canonical_panel_sha256": None,
    "model_health_status": "Status.PASS",
    "model_health_score": 99.12612629541411,
    "model_health_note": "Passed with reviews: Review is needed; goodness of fit REVIEW",
    "max_rhat": 1.05,
    "median_rhat": 1.00,
    "defined_rhat_parameters": 749,
    "total_posterior_parameters": 756,
    "parameters_rhat_over_1_01": 288,
    "parameters_rhat_over_1_05": 0,
    "divergences": 62,
    "divergence_rate": 0.0155,
    "chains": 4,
    "adapt_draws_per_chain": 1000,
    "burnin_draws_per_chain": 500,
    "kept_draws_per_chain": 1000,
    "prior_draws": 500,
    "geo_holdout_r2": 0.690781,
    "national_holdout_r2": -4.875208,
    "calibrated_channels": [],
}


def canonical_panel_provenance(frame: pd.DataFrame) -> dict[str, Any]:
    """Return a versioned SHA-256 fingerprint and immutable panel metadata.

    Only REQUIRED_COLUMNS are fingerprinted, in config.py declaration order.
    Rows are sorted lexicographically by geography and then by parsed calendar
    date. Dates use YYYY-MM-DD. Every non-key field is normalized to float64 and
    serialized using Python's .17g format. Each row is a compact JSON array,
    UTF-8 encoded, followed by LF. The header is a compact JSON object containing
    the fingerprint version, columns, row order and numeric/date conventions.
    Extra input columns and the incoming row/column order do not affect the hash.
    Missing, non-finite, duplicate or unparseable key values are rejected.
    """
    missing = sorted(set(FINGERPRINT_COLUMNS) - set(frame.columns))
    if missing:
        raise ValueError(f"Cannot fingerprint panel; required columns are missing: {missing}")
    if frame.empty:
        raise ValueError("Cannot fingerprint an empty panel.")

    ordered = frame.loc[:, list(FINGERPRINT_COLUMNS)].copy()
    ordered[GEO_COLUMN] = ordered[GEO_COLUMN].astype("string")
    if ordered[GEO_COLUMN].isna().any():
        raise ValueError("Geography identifiers cannot be missing.")

    dates = pd.to_datetime(ordered[TIME_COLUMN], errors="coerce")
    if dates.isna().any():
        raise ValueError("Panel dates must be present and parseable.")
    ordered[TIME_COLUMN] = dates.dt.strftime("%Y-%m-%d")
    if ordered.duplicated([GEO_COLUMN, TIME_COLUMN]).any():
        raise ValueError("Panel contains duplicate geography-week keys.")

    numeric_columns = [
        column for column in FINGERPRINT_COLUMNS
        if column not in {GEO_COLUMN, TIME_COLUMN}
    ]
    for column in numeric_columns:
        values = pd.to_numeric(ordered[column], errors="coerce")
        array = values.to_numpy(dtype=float)
        if not np.isfinite(array).all():
            raise ValueError(f"Cannot fingerprint missing or non-finite values in {column!r}.")
        ordered[column] = array

    ordered = ordered.sort_values(
        [GEO_COLUMN, TIME_COLUMN], kind="mergesort"
    ).reset_index(drop=True)

    header = {
        "version": FINGERPRINT_VERSION,
        "columns": list(FINGERPRINT_COLUMNS),
        "row_order": FINGERPRINT_ROW_ORDER,
        "date_format": "YYYY-MM-DD",
        "numeric_format": FINGERPRINT_NUMERIC_FORMAT,
        "row_encoding": "compact UTF-8 JSON arrays, one per LF-terminated row",
    }
    digest = hashlib.sha256()
    digest.update(
        (json.dumps(header, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    )

    for row in ordered.itertuples(index=False, name=None):
        values: list[str] = []
        for column, value in zip(FINGERPRINT_COLUMNS, row, strict=True):
            if column == GEO_COLUMN:
                values.append(str(value))
            elif column == TIME_COLUMN:
                values.append(str(value))
            else:
                number = float(value)
                values.append(format(0.0 if number == 0.0 else number, ".17g"))
        line = json.dumps(values, ensure_ascii=False, separators=(",", ":")) + "\n"
        digest.update(line.encode("utf-8"))

    geography_ids = sorted(ordered[GEO_COLUMN].astype(str).unique().tolist())
    panel_dates = sorted(ordered[TIME_COLUMN].unique().tolist())
    return {
        "fingerprint_version": FINGERPRINT_VERSION,
        "canonical_panel_sha256": digest.hexdigest(),
        "fingerprint_columns": list(FINGERPRINT_COLUMNS),
        "fingerprint_row_order": FINGERPRINT_ROW_ORDER,
        "fingerprint_numeric_format": FINGERPRINT_NUMERIC_FORMAT,
        "source_repository": "google/meridian",
        "source_commit": SOURCE_COMMIT,
        "source_git_blob_sha1": SOURCE_GIT_BLOB_SHA1,
        "row_count": int(len(ordered)),
        "geography_count": int(len(geography_ids)),
        "geography_ids": geography_ids,
        "week_count": int(len(panel_dates)),
        "panel_start": panel_dates[0],
        "panel_end": panel_dates[-1],
    }


def build_primary_model_comparison(
    panel_provenance: dict[str, Any],
    *,
    holdout_weeks: int,
    training_end: str | None,
    holdout_start: str | None,
    holdout_end: str | None,
    seed: int,
    profile_name: str | None = None,
    reference: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare panel, chronology and run settings with the archived primary fit.

    A missing primary-run canonical SHA is an explicit warning. Any published
    metadata mismatch is a blocked comparison, never a silent pass.
    """
    expected_reference = reference or PRIMARY_MODEL_REFERENCE
    actual = {
        **panel_provenance,
        "holdout_weeks": holdout_weeks,
        "training_end": training_end,
        "holdout_start": holdout_start,
        "holdout_end": holdout_end,
        "seed": seed,
        "profile": profile_name,
    }
    if profile_name is not None:
        from mmm_decision_lab.config import PROFILES

        profile = PROFILES[profile_name]
        actual.update(
            {
                "chains": profile.chains,
                "adapt_draws_per_chain": profile.adapt,
                "burnin_draws_per_chain": profile.burnin,
                "kept_draws_per_chain": profile.draws,
                "prior_draws": profile.prior_draws,
            }
        )
    fields = [
        "source_commit",
        "source_git_blob_sha1",
        "row_count",
        "geography_count",
        "geography_ids",
        "week_count",
        "panel_start",
        "panel_end",
        "holdout_weeks",
        "training_end",
        "holdout_start",
        "holdout_end",
        "seed",
    ]
    if profile_name is not None:
        fields.extend(
            [
                "profile",
                "chains",
                "adapt_draws_per_chain",
                "burnin_draws_per_chain",
                "kept_draws_per_chain",
                "prior_draws",
            ]
        )

    checks = [
        {
            "field": field,
            "expected": expected_reference.get(field),
            "actual": actual.get(field),
            "status": (
                "match"
                if actual.get(field) == expected_reference.get(field)
                else "mismatch"
            ),
        }
        for field in fields
    ]
    mismatches = [check for check in checks if check["status"] == "mismatch"]
    reference_hash = expected_reference.get("canonical_panel_sha256")

    if mismatches:
        status = "blocked_mismatch"
        message = "Primary-run lineage does not match; do not combine these results."
    elif reference_hash is None:
        status = "warning_primary_hash_unavailable"
        message = (
            "Pinned source and panel/holdout metadata match the primary run, but its "
            "archived manifest has no canonical panel SHA-256 for a direct hash comparison."
        )
    elif panel_provenance["canonical_panel_sha256"] != reference_hash:
        status = "blocked_mismatch"
        message = "Canonical panel SHA-256 differs from the primary run."
    else:
        status = "matched"
        message = "Canonical panel fingerprint and primary-run metadata match."

    return {
        "status": status,
        "message": message,
        "primary_reference": expected_reference,
        "candidate_canonical_panel_sha256": panel_provenance["canonical_panel_sha256"],
        "reference_canonical_panel_sha256": reference_hash,
        "checks": checks,
        "mismatches": mismatches,
    }
