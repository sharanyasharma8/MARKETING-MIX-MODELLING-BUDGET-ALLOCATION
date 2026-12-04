from __future__ import annotations

import json
import sys
from types import ModuleType, SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from mmm_decision_lab.experiments import (
    assess_experiment_evidence,
    build_calibrated_priors,
    write_calibration_audit,
)


class FakeInputData:
    def __init__(self, *, revenue_per_kpi=True) -> None:
        self.media_channel = SimpleNamespace(values=np.asarray(["Channel0", "Channel1"]))
        self.geo = SimpleNamespace(values=np.asarray(["Geo0", "Geo1", "Geo2"]))
        self.time_coordinates = SimpleNamespace(
            all_dates=list(pd.date_range("2023-01-02", periods=52, freq="W-MON")),
            interval_days=7,
        )
        self.kpi_type = "non_revenue"
        self.revenue_per_kpi = object() if revenue_per_kpi else None

    def aggregate_media_spend(self) -> np.ndarray:
        return np.asarray([50_000.0, 20_000.0])


@pytest.fixture
def valid_design_metadata() -> dict:
    return {
        "counterfactual_type": "zero_spend",
        "media_granularity": "channel",
        "channel_isolated": True,
        "experiment_geos": ["Geo0", "Geo1", "Geo2"],
        "population_comparability": "comparable",
    }


@pytest.fixture
def valid_experiments(valid_design_metadata) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "experiment_id": "EXP-001",
                "channel_name": "Channel0",
                "point_estimate": 0.24,
                "standard_error": 0.06,
                "kpi_type": "non-revenue",
                "total_experiment_spend": 1_200.0,
                "experiment_start_date": "2023-02-06",
                "experiment_end_date": "2023-04-24",
                "counterfactual_definition": "Average outcome against a zero-paid-media-spend baseline.",
                "experiment_source": "internal experiment report EXP-001",
                "design_metadata": valid_design_metadata,
            }
        ]
    )


def test_valid_evidence_is_ready_and_reports_relevance(
    valid_experiments,
) -> None:
    readiness = assess_experiment_evidence(valid_experiments, FakeInputData())

    assert readiness.status == "READY_FOR_CALIBRATION"
    assert readiness.ready_for_calibration is True
    assert readiness.experiment_count == 1
    record = readiness.audit[0]
    assert record["status"] == "READY"
    assert record["relevance"]["counterfactual_type"] == "zero_spend"
    assert record["relevance"]["duration_covers_max_lag_window"] is True
    assert record["relevance"]["recency_days_from_mmm_end"] > 0
    assert record["relevance"]["geographic_comparability"] == "same_model_geographies"


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("point_estimate", np.nan, "finite number"),
        ("point_estimate", "not-a-number", "finite number"),
        ("standard_error", 0, "standard_error must be positive"),
        ("standard_error", -0.1, "standard_error must be positive"),
        ("total_experiment_spend", 0, "total_experiment_spend must be positive"),
        ("total_experiment_spend", np.inf, "finite number"),
    ],
)
def test_invalid_numeric_evidence_is_rejected(
    valid_experiments, field: str, value, message: str
) -> None:
    frame = valid_experiments.copy()
    frame[field] = frame[field].astype(object)
    frame.loc[0, field] = value

    readiness = assess_experiment_evidence(frame, FakeInputData())

    assert readiness.status == "INVALID_EXPERIMENTS"
    assert readiness.audit[0]["status"] == "INVALID"
    assert message in readiness.audit[0]["blocking_issues"][0]["message"]


def test_mismatched_channel_is_rejected(valid_experiments) -> None:
    frame = valid_experiments.copy()
    frame.loc[0, "channel_name"] = "UnmappedChannel"

    readiness = assess_experiment_evidence(frame, FakeInputData())

    assert readiness.status == "INVALID_EXPERIMENTS"
    assert "not a paid media channel" in readiness.audit[0]["blocking_issues"][0]["message"]


def test_non_revenue_experiment_requires_meridian_revenue_per_kpi(
    valid_experiments,
) -> None:
    readiness = assess_experiment_evidence(
        valid_experiments, FakeInputData(revenue_per_kpi=False)
    )

    assert readiness.status == "INVALID_EXPERIMENTS"
    assert "revenue_per_kpi" in readiness.audit[0]["blocking_issues"][0]["message"]


def test_non_zero_spend_counterfactual_is_never_calibrated(
    valid_experiments,
) -> None:
    frame = valid_experiments.copy()
    frame.at[0, "design_metadata"] = {
        **frame.loc[0, "design_metadata"],
        "counterfactual_type": "non_zero_spend",
    }

    readiness = assess_experiment_evidence(frame, FakeInputData())

    assert readiness.status == "BLOCKED"
    assert any(
        item["code"] == "NON_ZERO_SPEND_COUNTERFACTUAL"
        for item in readiness.audit[0]["blocking_issues"]
    )
    with pytest.raises(ValueError, match="not calibratable"):
        build_calibrated_priors(frame, FakeInputData())


def test_significantly_negative_incrementality_is_rejected(
    valid_experiments,
) -> None:
    frame = valid_experiments.copy()
    frame.loc[0, "point_estimate"] = -1.0
    frame.loc[0, "standard_error"] = 0.1

    readiness = assess_experiment_evidence(frame, FakeInputData())

    assert readiness.status == "INVALID_EXPERIMENTS"
    assert "statistically significant negative lift" in readiness.audit[0]["blocking_issues"][0]["message"]


def test_missing_relevance_metadata_is_a_review_requirement(
    valid_experiments,
) -> None:
    frame = valid_experiments.copy()
    frame.at[0, "design_metadata"] = {}
    frame.loc[0, "experiment_source"] = None
    frame.loc[0, "counterfactual_definition"] = None

    readiness = assess_experiment_evidence(frame, FakeInputData())

    assert readiness.status == "BLOCKED"
    review_codes = {item["code"] for item in readiness.audit[0]["review_requirements"]}
    assert {
        "COUNTERFACTUAL_TYPE_MISSING",
        "MEDIA_GRANULARITY_MISSING",
        "CHANNEL_ISOLATION_MISSING",
        "GEOGRAPHIC_COMPARABILITY_MISSING",
        "POPULATION_COMPARABILITY_MISSING",
        "EXPERIMENT_SOURCE_MISSING",
        "COUNTERFACTUAL_DEFINITION_MISSING",
    }.issubset(review_codes)


def test_relevance_warnings_require_independent_review(
    valid_experiments, monkeypatch
) -> None:
    frame = valid_experiments.copy()
    frame.at[0, "design_metadata"] = {
        **frame.loc[0, "design_metadata"],
        "media_granularity": "campaign",
        "experiment_geos": ["Geo0"],
        "population_comparability": "partially_comparable",
    }
    readiness = assess_experiment_evidence(frame, FakeInputData())

    assert readiness.status == "REVIEW_REQUIRED"
    with pytest.raises(ValueError, match="Independent review is required"):
        build_calibrated_priors(frame, FakeInputData())

    builder_calls: list[dict] = []

    class FakeCalibrationBuilder:
        def __init__(self, **kwargs) -> None:
            self.init_kwargs = kwargs

        def with_incrementality_experiment_result(self, channel_name: str, **kwargs):
            builder_calls.append({"channel_name": channel_name, **kwargs})
            return self

        def build(self):
            return {"fake": "CalibratedPriors"}

    _install_fake_meridian_builder(monkeypatch, FakeCalibrationBuilder)
    result = build_calibrated_priors(
        frame,
        FakeInputData(),
        reviewed_experiment_ids={"EXP-001"},
    )

    assert result.status == "CALIBRATED_PRIORS_BUILT"
    assert result.calibrated_priors == {"fake": "CalibratedPriors"}
    assert result.reviewed_experiment_ids == ("EXP-001",)
    assert builder_calls[0]["channel_name"] == "Channel0"
    assert builder_calls[0]["experiment_kpi_types"] == ["non_revenue"]
    assert builder_calls[0]["experiment_total_spends"] == [1200.0]
    assert builder_calls[0]["experiment_start_dates"] == ["2023-02-06"]
    assert result.readiness.summary["existing_model_calibrated"] is False


def _install_fake_meridian_builder(monkeypatch, builder_class) -> None:
    meridian = ModuleType("meridian")
    meridian.__path__ = []
    model = ModuleType("meridian.model")
    model.__path__ = []
    calibration = ModuleType("meridian.model.calibration")
    calibration.__path__ = []
    prior_builder = ModuleType("meridian.model.calibration.prior_builder")
    prior_builder.CalibrationBuilder = builder_class
    monkeypatch.setitem(sys.modules, "meridian", meridian)
    monkeypatch.setitem(sys.modules, "meridian.model", model)
    monkeypatch.setitem(sys.modules, "meridian.model.calibration", calibration)
    monkeypatch.setitem(
        sys.modules, "meridian.model.calibration.prior_builder", prior_builder
    )


def test_no_experiments_returns_explicit_status_without_importing_meridian() -> None:
    readiness = assess_experiment_evidence(None, FakeInputData())

    assert readiness.status == "NO_EXPERIMENTS_AVAILABLE"
    assert readiness.ready_for_calibration is False
    result = build_calibrated_priors(None, FakeInputData())
    assert result.status == "NO_EXPERIMENTS_AVAILABLE"
    assert result.calibrated_priors is None


def test_csv_input_and_machine_readable_audit_outputs(
    valid_experiments, tmp_path
) -> None:
    csv_path = tmp_path / "experiments.csv"
    frame = valid_experiments.copy()
    frame["design_metadata"] = frame["design_metadata"].map(json.dumps)
    frame.to_csv(csv_path, index=False)

    readiness = assess_experiment_evidence(csv_path, FakeInputData())
    readiness_path, audit_path = write_calibration_audit(readiness, tmp_path / "audit")

    assert readiness_path.is_file()
    assert audit_path.is_file()
    payload = json.loads(readiness_path.read_text())
    assert payload["status"] == "READY_FOR_CALIBRATION"
    audit = pd.read_csv(audit_path)
    assert audit.loc[0, "experiment_id"] == "EXP-001"
    assert audit.loc[0, "relevance.counterfactual_type"] == "zero_spend"


def test_duplicate_experiment_identifiers_are_rejected(
    valid_experiments,
) -> None:
    frame = pd.concat([valid_experiments, valid_experiments], ignore_index=True)
    readiness = assess_experiment_evidence(frame, FakeInputData())

    assert readiness.status == "INVALID_EXPERIMENTS"
    assert all(item["status"] == "INVALID" for item in readiness.audit)


def test_bad_date_order_is_rejected(valid_experiments) -> None:
    frame = valid_experiments.copy()
    frame.loc[0, "experiment_start_date"] = "2023-05-01"
    frame.loc[0, "experiment_end_date"] = "2023-04-01"

    readiness = assess_experiment_evidence(frame, FakeInputData())

    assert readiness.status == "INVALID_EXPERIMENTS"
    assert "on or before" in readiness.audit[0]["blocking_issues"][0]["message"]


def test_real_pinned_meridian_builder_builds_priors_when_installed(panel) -> None:
    """Integration check executes CalibrationBuilder from google-meridian 2.2.2."""
    data_frame_builder = pytest.importorskip(
        "meridian.data.data_frame_input_data_builder"
    )
    from mmm_decision_lab.meridian_model import build_meridian_input

    input_data = build_meridian_input(panel, data_frame_builder)
    metadata = {
        "counterfactual_type": "zero_spend",
        "media_granularity": "channel",
        "channel_isolated": True,
        "experiment_geos": sorted(panel["geo"].astype(str).unique().tolist()),
        "population_comparability": "comparable",
    }
    evidence = pd.DataFrame(
        [
            {
                "experiment_id": "SYNTHETIC-TEST-FIXTURE-ONLY",
                "channel_name": "Channel0",
                "point_estimate": 0.2,
                "standard_error": 0.05,
                "kpi_type": "non_revenue",
                "total_experiment_spend": 10.0,
                "experiment_start_date": "2023-01-02",
                "experiment_end_date": "2023-05-01",
                "counterfactual_definition": "Synthetic fixture: zero paid-media spend.",
                "experiment_source": "synthetic test fixture; not observed evidence",
                "design_metadata": metadata,
            }
        ]
    )

    result = build_calibrated_priors(evidence, input_data)

    assert result.status == "CALIBRATED_PRIORS_BUILT"
    assert result.calibrated_priors.roi_m is not None
    assert result.readiness.summary["calibration_builder_invoked"] is True
    assert result.readiness.summary["existing_model_calibrated"] is False
