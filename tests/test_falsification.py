from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from mmm_decision_lab.config import (
    CONTROL_COLUMNS,
    GEO_COLUMN,
    KPI_COLUMN,
    MEDIA_COLUMNS,
    NON_MEDIA_TREATMENTS,
    POPULATION_COLUMN,
    REQUIRED_COLUMNS,
    SPEND_COLUMNS,
    TIME_COLUMN,
)
from mmm_decision_lab.falsification import (
    _prepare_training_panel,
    circular_shift_media_panel,
    construct_future_media_leads,
    empirical_upper_tail_probability,
    run_falsification_checks,
    run_future_media_lead_test,
    run_temporal_circular_shift_placebo,
)


def make_panel(
    geographies: int = 14,
    weeks: int = 68,
    forward_media_effect: bool = False,
    seed: int = 81,
) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2022-01-03", periods=weeks, freq="W-MON")
    rows = []
    for geo_index in range(geographies):
        geo = f"Geo{geo_index:02d}"
        population = 100_000 + geo_index * 3_000
        spend = rng.lognormal(mean=4.1, sigma=0.55, size=(weeks, len(SPEND_COLUMNS)))
        controls = rng.normal(0.0, 1.0, size=(weeks, len(CONTROL_COLUMNS)))
        promo = rng.binomial(1, 0.2, size=weeks)
        for week_index, date in enumerate(dates):
            future_spend = spend[min(week_index + 1, weeks - 1), 0]
            outcome = (
                1_100.0
                + 19.0 * future_spend
                + 35.0 * controls[week_index, 0]
                - 20.0 * controls[week_index, 1]
                + 9.0 * promo[week_index]
                + rng.normal(0.0, 9.0)
                if forward_media_effect
                else 1_450.0
                + 30.0 * controls[week_index, 0]
                + 12.0 * controls[week_index, 1]
                + 15.0 * promo[week_index]
                + 2.0 * week_index
                + rng.normal(0.0, 20.0)
            )
            row = {
                "geo": geo,
                TIME_COLUMN: date,
                KPI_COLUMN: max(float(outcome), 1.0),
                POPULATION_COLUMN: population,
                CONTROL_COLUMNS[0]: controls[week_index, 0],
                CONTROL_COLUMNS[1]: controls[week_index, 1],
                NON_MEDIA_TREATMENTS[0]: float(promo[week_index]),
            }
            for channel_index, spend_column in enumerate(SPEND_COLUMNS):
                row[spend_column] = spend[week_index, channel_index]
                row[MEDIA_COLUMNS[channel_index]] = (
                    spend[week_index, channel_index] * (100.0 + 10.0 * channel_index)
                )
            rows.append(row)
    return pd.DataFrame(rows)


def test_future_leads_are_constructed_within_geography_only() -> None:
    rows = []
    for geo, values in (("A", [1.0, 2.0, 3.0]), ("B", [101.0, 102.0, 103.0])):
        for week, value in enumerate(values):
            row = {
                "geo": geo,
                TIME_COLUMN: pd.Timestamp("2024-01-01") + pd.Timedelta(weeks=week),
                POPULATION_COLUMN: 1_000.0,
            }
            row.update({column: value for column in SPEND_COLUMNS})
            rows.append(row)
    frame = pd.DataFrame(rows)

    result = construct_future_media_leads(frame, horizons=(1,))

    a = result[result["geo"] == "A"].reset_index(drop=True)
    b = result[result["geo"] == "B"].reset_index(drop=True)
    assert np.expm1(a.loc[0, "lead__Channel0__1w"]) == pytest.approx(2.0)
    assert np.expm1(b.loc[0, "lead__Channel0__1w"]) == pytest.approx(102.0)
    assert pd.isna(a.loc[2, "lead__Channel0__1w"])
    assert pd.isna(b.loc[2, "lead__Channel0__1w"])


def test_leads_never_use_holdout_dates() -> None:
    panel = make_panel()
    training, metadata, error = _prepare_training_panel(panel, holdout_weeks=10)
    assert error is None
    assert training is not None

    result, coefficients = run_future_media_lead_test(training, metadata)

    assert result["status"] in {
        "potential_falsification_warning",
        "no_detectable_placebo_relationship",
    }
    maximum_analysis_date = pd.Timestamp(result["analysis_end"])
    training_end = pd.Timestamp(metadata["training_end"])
    assert maximum_analysis_date <= training_end - pd.Timedelta(weeks=8)
    assert result["holdout_rows_used"] == 0
    assert set(coefficients["holdout_start"]) == {metadata["holdout_start"]}
    assert len(coefficients) == len(SPEND_COLUMNS) * 3


def test_holdout_values_cannot_change_lead_estimates() -> None:
    panel = make_panel(forward_media_effect=True)
    training_a, metadata_a, error_a = _prepare_training_panel(panel, holdout_weeks=10)
    changed = panel.copy()
    holdout_start = pd.Timestamp(metadata_a["holdout_start"])
    holdout_rows = pd.to_datetime(changed[TIME_COLUMN]) >= holdout_start
    changed.loc[holdout_rows, KPI_COLUMN] = 1e12
    changed.loc[holdout_rows, list(SPEND_COLUMNS)] = 1e9
    training_b, metadata_b, error_b = _prepare_training_panel(changed, holdout_weeks=10)

    assert error_a is None and error_b is None
    assert training_a is not None and training_b is not None
    result_a, table_a = run_future_media_lead_test(training_a, metadata_a)
    result_b, table_b = run_future_media_lead_test(training_b, metadata_b)

    assert result_a["joint_test_all_leads"]["statistic"] == pytest.approx(
        result_b["joint_test_all_leads"]["statistic"]
    )
    pd.testing.assert_series_equal(table_a["coefficient"], table_b["coefficient"])


def test_future_media_lead_detects_deliberately_constructed_future_relationship() -> None:
    panel = make_panel(forward_media_effect=True, seed=909)
    training, metadata, error = _prepare_training_panel(panel, holdout_weeks=10)
    assert error is None
    assert training is not None

    result, table = run_future_media_lead_test(training, metadata, alpha=0.05)

    assert result["status"] == "potential_falsification_warning"
    assert result["joint_test_all_leads"]["p_value"] < 0.05
    assert "Channel0" in result["channels_with_potential_placebo_relationship"]
    channel_zero = table[table["channel"] == "Channel0"]
    assert channel_zero["channel_joint_q_value"].iloc[0] < 0.05
    assert channel_zero.loc[channel_zero["horizon_weeks"] == 1, "coefficient"].iloc[0] > 0


def test_circular_shift_preserves_spend_impression_pairing_and_alignment() -> None:
    panel = make_panel()
    training, _, error = _prepare_training_panel(panel, holdout_weeks=10)
    assert error is None
    assert training is not None
    offsets = {geo: 11 for geo in training["geo"].unique()}

    shifted = circular_shift_media_panel(training, offsets)

    for index, spend_column in enumerate(SPEND_COLUMNS):
        ratio = shifted[MEDIA_COLUMNS[index]] / shifted[spend_column]
        assert ratio.to_numpy() == pytest.approx(np.full(len(shifted), 100.0 + 10.0 * index))
    for geo, group in shifted.groupby("geo"):
        original = training[training["geo"] == geo].sort_values(TIME_COLUMN)
        shifted_group = group.sort_values(TIME_COLUMN)
        expected = np.roll(original[SPEND_COLUMNS[0]].to_numpy(), offsets[geo])
        assert shifted_group[SPEND_COLUMNS[0]].to_numpy() == pytest.approx(expected)


def test_empirical_placebo_probability_uses_add_one_formula() -> None:
    observed = 0.7
    placebo = [0.1, 0.7, 0.3, 0.8, 0.2, 0.75, 0.05, 0.4]
    assert empirical_upper_tail_probability(observed, placebo) == pytest.approx(4 / 9)


def test_temporal_placebo_is_reproducible_and_offsets_exceed_carryover(tmp_path) -> None:
    panel = make_panel(seed=17)
    training, metadata, error = _prepare_training_panel(panel, holdout_weeks=10)
    assert error is None
    assert training is not None

    first, first_distribution = run_temporal_circular_shift_placebo(
        training, metadata, carryover_weeks=8, replications=24, seed=1234
    )
    second, second_distribution = run_temporal_circular_shift_placebo(
        training, metadata, carryover_weeks=8, replications=24, seed=1234
    )

    assert first["status"] != "not_assessable"
    assert first["seed"] == 1234
    assert first["replications_completed"] == 24
    pd.testing.assert_frame_equal(first_distribution, second_distribution)
    assert first["empirical_upper_tail_probability"] == pytest.approx(
        empirical_upper_tail_probability(
            first["observed_partial_r_squared"],
            first_distribution["partial_r_squared"].to_numpy(),
        )
    )
    for offsets_json in first_distribution["geo_offsets_json"]:
        offsets = json.loads(offsets_json)
        for offset in offsets.values():
            assert min(offset, training[TIME_COLUMN].nunique() - offset) > 8


def test_missing_values_and_insufficient_history_are_not_assessable(tmp_path) -> None:
    panel = make_panel(weeks=18)
    insufficient = run_falsification_checks(
        panel,
        tmp_path / "short",
        holdout_weeks=10,
        carryover_weeks=8,
        placebo_replications=5,
    )
    assert insufficient["results"]["future_media_lead_test"]["status"] == "not_assessable"
    assert insufficient["results"]["temporal_circular_shift_placebo"]["status"] == "not_assessable"

    panel = make_panel()
    panel.loc[pd.to_datetime(panel[TIME_COLUMN]) < pd.Timestamp("2023-02-01"), SPEND_COLUMNS[0]] = np.nan
    missing = run_falsification_checks(
        panel,
        tmp_path / "missing",
        holdout_weeks=10,
        carryover_weeks=8,
        placebo_replications=5,
    )
    assert missing["results"]["future_media_lead_test"]["status"] == "not_assessable"
    assert missing["results"]["temporal_circular_shift_placebo"]["status"] == "not_assessable"
    assert "No imputation" in missing["results"]["future_media_lead_test"]["reason"]


def test_missing_impressions_only_blocks_paired_placebo(tmp_path) -> None:
    panel = make_panel()
    panel.loc[0, MEDIA_COLUMNS[0]] = np.nan
    result = run_falsification_checks(
        panel,
        tmp_path,
        holdout_weeks=10,
        carryover_weeks=8,
        placebo_replications=5,
    )
    assert result["results"]["future_media_lead_test"]["status"] != "not_assessable"
    assert result["results"]["temporal_circular_shift_placebo"]["status"] == "not_assessable"


def test_all_required_outputs_are_written(tmp_path) -> None:
    result = run_falsification_checks(
        make_panel(),
        tmp_path,
        holdout_weeks=10,
        carryover_weeks=8,
        placebo_replications=5,
        seed=77,
    )
    assert (tmp_path / "falsification_results.json").exists()
    assert (tmp_path / "falsification_lead_tests.csv").exists()
    assert (tmp_path / "falsification_placebo_distribution.csv").exists()
    assert (tmp_path / "falsification_report.md").exists()
    assert result["results"]["causal_validity_claimed"] is False


def test_missing_required_fields_are_reported_not_assessable(tmp_path) -> None:
    panel = make_panel().drop(columns=[SPEND_COLUMNS[0]])
    result = run_falsification_checks(
        panel,
        tmp_path,
        holdout_weeks=10,
        placebo_replications=5,
    )
    assert result["results"]["future_media_lead_test"]["status"] == "not_assessable"
    assert result["results"]["temporal_circular_shift_placebo"]["status"] == "not_assessable"
    assert "Missing required columns" in result["results"]["future_media_lead_test"]["reason"]


def test_non_finite_impression_blocks_paired_placebo_without_imputation(tmp_path) -> None:
    panel = make_panel()
    panel.loc[0, MEDIA_COLUMNS[0]] = np.inf
    result = run_falsification_checks(
        panel,
        tmp_path,
        holdout_weeks=10,
        carryover_weeks=8,
        placebo_replications=5,
    )
    assert result["results"]["future_media_lead_test"]["status"] != "not_assessable"
    assert result["results"]["temporal_circular_shift_placebo"]["status"] == "not_assessable"
    assert "non-finite" in result["results"]["temporal_circular_shift_placebo"]["reason"]



def test_falsification_outputs_record_lineage_and_full_placebo_configuration(tmp_path) -> None:
    panel = make_panel(seed=77)
    for column in REQUIRED_COLUMNS:
        if column not in panel.columns:
            panel[column] = 0.0
    result = run_falsification_checks(
        panel,
        tmp_path,
        holdout_weeks=10,
        carryover_weeks=8,
        placebo_replications=12,
        seed=2026,
    )
    results = result["results"]
    provenance = results["panel_provenance"]

    assert len(provenance["canonical_panel_sha256"]) == 64
    assert provenance["row_count"] == len(panel)
    assert provenance["geography_count"] == panel[GEO_COLUMN].nunique()
    assert results["random_seed"] == 2026
    assert results["placebo_replication_count_requested"] == 12
    assert results["carryover_horizon_weeks"] == 8
    assert results["lead_horizons_weeks"] == [1, 4, 8]
    assert results["panel"]["holdout_excluded_from_diagnostics"] is True
    assert results["primary_model_comparison"]["status"] == "blocked_mismatch"
    assert results["overall_status"] == "blocked_lineage_mismatch"
    assert "residual_degrees_of_freedom" in results["future_media_lead_test"]
    report = (tmp_path / "falsification_report.md").read_text(encoding="utf-8")
    assert provenance["canonical_panel_sha256"] in report
