"""Tests for stable panel provenance and primary-run mismatch handling."""

import pandas as pd
import pytest

from mmm_decision_lab.config import REQUIRED_COLUMNS
from mmm_decision_lab.provenance import (
    PRIMARY_MODEL_REFERENCE,
    build_primary_model_comparison,
    canonical_panel_provenance,
)


def _panel() -> pd.DataFrame:
    rows = []
    for geo in ("Geo1", "Geo0"):
        for week in pd.date_range("2024-01-01", periods=3, freq="7D"):
            row = {"geo": geo, "time": week}
            row.update({column: 1.0 for column in REQUIRED_COLUMNS if column not in {"geo", "time"}})
            rows.append(row)
    return pd.DataFrame(rows, columns=REQUIRED_COLUMNS)


def test_fingerprint_is_invariant_to_input_row_and_column_order() -> None:
    panel = _panel()
    expected = canonical_panel_provenance(panel)["canonical_panel_sha256"]
    reordered = panel.iloc[::-1].loc[:, list(reversed(REQUIRED_COLUMNS))]
    actual = canonical_panel_provenance(reordered)["canonical_panel_sha256"]
    assert actual == expected


def test_fingerprint_normalizes_integer_and_float_numeric_values() -> None:
    panel = _panel()
    expected = canonical_panel_provenance(panel)["canonical_panel_sha256"]
    numeric = [column for column in REQUIRED_COLUMNS if column not in {"geo", "time"}]
    panel[numeric] = panel[numeric].astype("int64")
    actual = canonical_panel_provenance(panel)["canonical_panel_sha256"]
    assert actual == expected


def test_fingerprint_records_sorted_geographies_and_dimensions() -> None:
    result = canonical_panel_provenance(_panel())
    assert result["row_count"] == 6
    assert result["geography_count"] == 2
    assert result["geography_ids"] == ["Geo0", "Geo1"]
    assert result["week_count"] == 3
    assert result["panel_start"] == "2024-01-01"
    assert result["panel_end"] == "2024-01-15"
    assert result["source_commit"] == PRIMARY_MODEL_REFERENCE["source_commit"]
    assert result["source_git_blob_sha1"] == PRIMARY_MODEL_REFERENCE["source_git_blob_sha1"]


def test_fingerprint_rejects_missing_columns_and_non_finite_values() -> None:
    panel = _panel()
    with pytest.raises(ValueError, match="required columns are missing"):
        canonical_panel_provenance(panel.drop(columns=["Channel0_spend"]))
    panel.loc[0, "Channel0_spend"] = float("nan")
    with pytest.raises(ValueError, match="non-finite"):
        canonical_panel_provenance(panel)


def test_primary_comparison_warns_when_reference_has_no_canonical_hash() -> None:
    panel = _panel()
    provenance = canonical_panel_provenance(panel)
    reference = {
        **provenance,
        "holdout_weeks": 1,
        "training_end": "2024-01-08",
        "holdout_start": "2024-01-08",
        "holdout_end": "2024-01-15",
        "seed": 2026,
        "profile": "standard",
        "canonical_panel_sha256": None,
        "chains": 4,
        "adapt_draws_per_chain": 1000,
        "burnin_draws_per_chain": 500,
        "kept_draws_per_chain": 1000,
        "prior_draws": 500,
    }
    result = build_primary_model_comparison(
        provenance,
        holdout_weeks=1,
        training_end="2024-01-08",
        holdout_start="2024-01-08",
        holdout_end="2024-01-15",
        seed=2026,
        profile_name="standard",
        reference=reference,
    )
    assert result["status"] == "warning_primary_hash_unavailable"
    assert result["mismatches"] == []


def test_primary_comparison_blocks_any_panel_mismatch() -> None:
    provenance = canonical_panel_provenance(_panel())
    reference = {
        **provenance,
        "holdout_weeks": 1,
        "training_end": "2024-01-08",
        "holdout_start": "2024-01-08",
        "holdout_end": "2024-01-15",
        "seed": 2026,
        "profile": "standard",
        "canonical_panel_sha256": provenance["canonical_panel_sha256"],
    }
    reference["row_count"] += 1
    result = build_primary_model_comparison(
        provenance,
        holdout_weeks=1,
        training_end="2024-01-08",
        holdout_start="2024-01-08",
        holdout_end="2024-01-15",
        seed=2026,
        profile_name="standard",
        reference=reference,
    )
    assert result["status"] == "blocked_mismatch"
    assert any(item["field"] == "row_count" for item in result["mismatches"])


def test_primary_comparison_blocks_non_standard_sampling_for_sensitivity() -> None:
    provenance = canonical_panel_provenance(_panel())
    reference = {
        **provenance,
        "holdout_weeks": 1,
        "training_end": "2024-01-08",
        "holdout_start": "2024-01-08",
        "holdout_end": "2024-01-15",
        "seed": 2026,
        "profile": "standard",
        "canonical_panel_sha256": None,
    }
    result = build_primary_model_comparison(
        provenance,
        holdout_weeks=1,
        training_end="2024-01-08",
        holdout_start="2024-01-08",
        holdout_end="2024-01-15",
        seed=2026,
        profile_name="smoke",
        reference=reference,
    )
    assert result["status"] == "blocked_mismatch"
    assert any(item["field"] == "profile" for item in result["mismatches"])


def test_primary_model_comparison_checks_standard_sampling_configuration() -> None:
    panel = _panel()
    provenance = canonical_panel_provenance(panel)
    reference = {
        **provenance,
        "holdout_weeks": 1,
        "training_end": "2024-01-08",
        "holdout_start": "2024-01-08",
        "holdout_end": "2024-01-15",
        "seed": 2026,
        "profile": "standard",
        "canonical_panel_sha256": None,
        "chains": 4,
        "adapt_draws_per_chain": 1000,
        "burnin_draws_per_chain": 500,
        "kept_draws_per_chain": 1000,
        "prior_draws": 500,
    }
    matched = build_primary_model_comparison(
        provenance,
        holdout_weeks=1,
        training_end="2024-01-08",
        holdout_start="2024-01-08",
        holdout_end="2024-01-15",
        seed=2026,
        profile_name="standard",
        reference=reference,
    )
    assert matched["status"] == "warning_primary_hash_unavailable"

    changed_reference = {**reference, "chains": 3}
    mismatch = build_primary_model_comparison(
        provenance,
        holdout_weeks=1,
        training_end="2024-01-08",
        holdout_start="2024-01-08",
        holdout_end="2024-01-15",
        seed=2026,
        profile_name="standard",
        reference=changed_reference,
    )
    assert mismatch["status"] == "blocked_mismatch"
    assert any(item["field"] == "chains" for item in mismatch["mismatches"])
