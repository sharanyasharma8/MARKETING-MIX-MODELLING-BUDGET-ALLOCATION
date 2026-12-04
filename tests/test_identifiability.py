from __future__ import annotations

import json

import numpy as np
import pandas as pd

from mmm_decision_lab.config import (
    CHANNELS,
    CONTROL_COLUMNS,
    KPI_COLUMN,
    MEDIA_COLUMNS,
    NON_MEDIA_TREATMENTS,
    ORGANIC_MEDIA_COLUMNS,
    POPULATION_COLUMN,
    REVENUE_PER_KPI_COLUMN,
    SOURCE_COMMIT,
    SOURCE_GIT_BLOB_SHA1,
    SPEND_COLUMNS,
    TIME_COLUMN,
)
from mmm_decision_lab.identifiability import (
    IdentifiabilityCriteria,
    run_identifiability_assessment,
)


def make_panel(*, seed=19, correlated=False, perfect_collinearity=False, constant=None, sparse=None,
               geographies=6, training_weeks=40, holdout_weeks=8):
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2023-01-02", periods=training_weeks + holdout_weeks, freq="W-MON")
    rows = []
    for geo in range(geographies):
        for week, date in enumerate(dates):
            row = {
                "geo": f"Geo{geo}", TIME_COLUMN: date, KPI_COLUMN: 1000 + week + geo,
                REVENUE_PER_KPI_COLUMN: 0.02, POPULATION_COLUMN: 100_000 + geo * 500,
                CONTROL_COLUMNS[0]: float(np.sin(week / 3 + geo)),
                CONTROL_COLUMNS[1]: float(np.cos(week / 5 - geo)),
                ORGANIC_MEDIA_COLUMNS[0]: 500 + 3 * week,
                NON_MEDIA_TREATMENTS[0]: float((week + geo) % 4 == 0),
            }
            generated = []
            for i in range(len(CHANNELS)):
                value = 200 + 30 * i + rng.normal(0, 30)
                generated.append(max(0.0, value))
            if correlated:
                generated[1] = (
                    generated[0]
                    if perfect_collinearity
                    else max(0.0, generated[0] + rng.normal(0, 5))
                )
            if constant is not None:
                generated[constant] = 0.0
            if sparse is not None and (week + geo) % 10 >= 2:
                generated[sparse] = 0.0
            for i, (spend_col, exposure_col) in enumerate(zip(SPEND_COLUMNS, MEDIA_COLUMNS, strict=True)):
                row[spend_col] = float(generated[i])
                multiplier = 50 if perfect_collinearity and i == 1 else 50 + i * 9
                row[exposure_col] = float(generated[i] * multiplier)
            rows.append(row)
    return pd.DataFrame(rows)


def make_manifest(panel, holdout_weeks=8):
    dates = pd.DatetimeIndex(sorted(pd.to_datetime(panel[TIME_COLUMN]).unique()))
    training_end = dates[-(holdout_weeks + 1)]
    holdout_start = dates[-holdout_weeks]
    training_weeks = len(dates[dates <= training_end])
    return {
        "dataset_source_commit": SOURCE_COMMIT,
        "dataset_git_blob_sha1": SOURCE_GIT_BLOB_SHA1,
        "dataset_rows": len(panel),
        "data_profile": {
            "rows": len(panel), "geographies": panel.geo.nunique(), "weeks": len(dates),
            "start_date": dates.min().date().isoformat(),
            "end_date": dates.max().date().isoformat(),
        },
        "baseline": {"train_end": training_end.date().isoformat()},
        "meridian": {
            "profile": "standard", "decision_grade_sampling_profile": True,
            "training_start": dates.min().date().isoformat(),
            "training_end": training_end.date().isoformat(),
            "holdout_start": holdout_start.date().isoformat(),
            "holdout_end": dates.max().date().isoformat(),
            "training_weeks": training_weeks, "holdout_weeks": holdout_weeks,
            "holdout_kpi_excluded_from_likelihood": True,
        },
    }


def run(panel, output, **kwargs):
    return run_identifiability_assessment(panel, make_manifest(panel), output, **kwargs)


def test_independent_channel_movement_has_full_rank_design(tmp_path):
    panel = make_panel()
    result = run(panel, tmp_path)
    assert result["status"] in {"review_required", "completed_with_no_threshold_flags"}
    diagnostics = pd.read_csv(tmp_path / "media_design_diagnostics.csv")
    design = diagnostics[diagnostics.design == "impressions_log1p_geo_week_demeaned"]
    assert design.matrix_rank.eq(5).all()
    assert design.vif_status.eq("computed").all()
    channels = pd.read_csv(tmp_path / "channel_identifiability.csv")
    assert set(channels.channel) == set(CHANNELS)
    assert "spend_zero_pct" in channels and "impressions_zero_pct" in channels


def test_perfect_collinearity_does_not_report_authoritative_vif(tmp_path):
    panel = make_panel(correlated=True, perfect_collinearity=True)
    run(panel, tmp_path)
    diagnostics = pd.read_csv(tmp_path / "media_design_diagnostics.csv")
    design = diagnostics[diagnostics.design == "impressions_log1p_geo_week_demeaned"]
    assert design.matrix_rank.max() < 5
    assert design.vif.isna().all()
    assert design.vif_status.eq("not_computable_rank_deficient").all()


def test_constant_channel_is_limited_and_design_is_rank_deficient(tmp_path):
    panel = make_panel(constant=4)
    run(panel, tmp_path)
    channels = pd.read_csv(tmp_path / "channel_identifiability.csv").set_index("channel")
    assert channels.loc["Channel4", "impressions_distinct_values"] == 1
    assert channels.loc["Channel4", "support_classification"] == "limited_independent_support"
    assert pd.isna(channels.loc["Channel4", "impressions_within_geo_variance_share"])



def test_strongly_correlated_but_nonidentical_channels_are_reviewed(tmp_path):
    panel = make_panel(correlated=True)
    run(panel, tmp_path)
    matrices = pd.read_csv(tmp_path / "channel_correlation_matrix.csv")
    pair = matrices[
        (matrices.basis == "impressions")
        & (matrices.transformation == "log1p")
        & (matrices.scope == "geo_week_demeaned")
        & (matrices.channel == "Channel0")
    ]
    correlation = float(pair.Channel1.iloc[0])
    assert correlation > 0.90
    channels = pd.read_csv(tmp_path / "channel_identifiability.csv").set_index("channel")
    assert channels.loc["Channel0", "impressions_two_way_fe_vif"] > 5.0
    assert "near_collinear_with_another_channel" in channels.loc["Channel0", "support_flags"]

def test_high_zero_exposure_is_flagged(tmp_path):
    panel = make_panel(sparse=2)
    run(panel, tmp_path)
    channels = pd.read_csv(tmp_path / "channel_identifiability.csv").set_index("channel")
    assert channels.loc["Channel2", "impressions_zero_pct"] >= 50
    assert "high_zero_exposure_frequency" in channels.loc["Channel2", "support_flags"]


def test_strongly_correlated_channels_are_visible_in_adjusted_matrix(tmp_path):
    panel = make_panel(correlated=True)
    run(panel, tmp_path)
    matrices = pd.read_csv(tmp_path / "channel_correlation_matrix.csv")
    row = matrices[
        (matrices.basis == "impressions")
        & (matrices.transformation == "log1p")
        & (matrices.scope == "geo_week_demeaned")
        & (matrices.channel == "Channel0")
    ]
    assert row.Channel1.iloc[0] > 0.95


def test_holdout_media_and_kpi_do_not_change_training_statistics(tmp_path):
    panel = make_panel()
    changed = panel.copy()
    end = pd.Timestamp(make_manifest(panel)["meridian"]["training_end"])
    holdout = pd.to_datetime(changed[TIME_COLUMN]) > end
    changed.loc[holdout, list(SPEND_COLUMNS)] = 1e12
    changed.loc[holdout, list(MEDIA_COLUMNS)] = 1e15
    changed[KPI_COLUMN] = changed[KPI_COLUMN].astype(float)
    changed.loc[holdout, KPI_COLUMN] = 1e30
    first = run(panel, tmp_path / "first")
    second = run(changed, tmp_path / "second")
    assert first["scope"]["holdout_kpi_used"] is False
    assert second["scope"]["holdout_media_used"] is False
    for name in ("channel_identifiability.csv", "channel_correlation_matrix.csv", "media_design_diagnostics.csv"):
        assert (tmp_path / "first" / name).read_text() == (tmp_path / "second" / name).read_text()


def test_provenance_mismatch_is_rejected(tmp_path):
    panel = make_panel()
    manifest = make_manifest(panel)
    manifest["dataset_git_blob_sha1"] = "0" * 40
    result = run_identifiability_assessment(panel, manifest, tmp_path)
    assert result["status"] == "blocked_provenance_mismatch"


def test_invalid_geo_week_structure_is_rejected(tmp_path):
    panel = make_panel()
    manifest = make_manifest(panel)
    panel = panel.drop(index=0).reset_index(drop=True)
    result = run_identifiability_assessment(panel, manifest, tmp_path)
    assert result["status"] == "blocked_invalid_panel"


def test_missing_geography_or_time_is_rejected(tmp_path):
    panel = make_panel()
    manifest = make_manifest(panel)
    panel.loc[0, "geo"] = None
    result = run_identifiability_assessment(panel, manifest, tmp_path / "geo")
    assert result["status"] == "blocked_invalid_panel"

    missing_time = make_panel()
    missing_time.loc[0, TIME_COLUMN] = pd.NaT
    result = run_identifiability_assessment(
        missing_time, make_manifest(missing_time), tmp_path / "time"
    )
    assert result["status"] == "blocked_invalid_panel"


def test_insufficient_training_history_has_explicit_status(tmp_path):
    panel = make_panel(training_weeks=20, holdout_weeks=5)
    manifest = make_manifest(panel, holdout_weeks=5)
    result = run_identifiability_assessment(
        panel, manifest, tmp_path,
        criteria=IdentifiabilityCriteria(minimum_training_weeks=26),
    )
    assert result["status"] == "insufficient_observations"


def test_response_curve_spend_range_is_compared(tmp_path):
    panel = make_panel()
    curves = pd.DataFrame([
        {"channel": channel, "metric": metric, "spend": x}
        for channel in CHANNELS for metric in ("range_min", "range_max")
        for x in (0.0, 50_000.0)
    ])
    result = run(panel, tmp_path, response_curves=curves)
    assert len(result["response_curve_support"]) == 5
    assert (tmp_path / "response_curve_support.csv").exists()


def test_repeat_run_is_deterministic_and_contract_is_versioned(tmp_path):
    panel = make_panel()
    run(panel, tmp_path / "a")
    run(panel, tmp_path / "b")
    left = json.loads((tmp_path / "a" / "identifiability_assessment.json").read_text())
    right = json.loads((tmp_path / "b" / "identifiability_assessment.json").read_text())
    assert left == right
    assert left["schema_version"] == "mmm-channel-identifiability.v1"
    assert left["scope"]["kpi_used_in_diagnostics"] is False
