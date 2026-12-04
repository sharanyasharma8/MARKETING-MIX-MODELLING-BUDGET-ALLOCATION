from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import mmm_decision_lab.geo_validation as geo_validation
from mmm_decision_lab.config import (
    CHANNELS,
    CONTROL_COLUMNS,
    EXPECTED_GEOS,
    EXPECTED_WEEKS,
    GEO_COLUMN,
    MEDIA_COLUMNS,
    NON_MEDIA_TREATMENTS,
    ORGANIC_MEDIA_COLUMNS,
    REQUIRED_COLUMNS,
    REVENUE_PER_KPI_COLUMN,
    SPEND_COLUMNS,
    TIME_COLUMN,
)


@pytest.fixture
def panel() -> pd.DataFrame:
    dates = pd.date_range("2021-01-25", periods=EXPECTED_WEEKS, freq="7D")
    rows = []
    for geo_number in range(EXPECTED_GEOS):
        for week_number, date in enumerate(dates):
            row = {
                GEO_COLUMN: f"Geo{geo_number:02d}",
                TIME_COLUMN: date,
                "conversions": 100.0 + geo_number + week_number,
                REVENUE_PER_KPI_COLUMN: 1.0,
                "population": 1000.0 + geo_number,
                ORGANIC_MEDIA_COLUMNS[0]: float(week_number + 1),
                CONTROL_COLUMNS[0]: 1.0,
                CONTROL_COLUMNS[1]: 2.0,
                NON_MEDIA_TREATMENTS[0]: 0.0,
            }
            for channel in CHANNELS:
                row[f"{channel}_impression"] = float(week_number + 1)
                row[f"{channel}_spend"] = float((geo_number + 1) * 100 + week_number)
            rows.append(row)
    return pd.DataFrame(rows, columns=list(REQUIRED_COLUMNS))


def test_deterministic_split_is_exact_32_8_and_disjoint() -> None:
    ids = [f"Geo{i:02d}" for i in range(EXPECTED_GEOS)]
    train, heldout = geo_validation.select_geo_split(ids, seed=2026)
    train_reordered, heldout_reordered = geo_validation.select_geo_split(
        list(reversed(ids)), seed=2026
    )
    assert (train, heldout) == (train_reordered, heldout_reordered)
    assert len(train) == 32
    assert len(heldout) == 8
    assert not set(train).intersection(heldout)
    assert sorted(train + heldout) == sorted(ids)


def test_split_rejects_missing_blank_and_duplicate_geo_ids() -> None:
    with pytest.raises(ValueError, match="null"):
        geo_validation.select_geo_split(["Geo1", None, "Geo3"])
    with pytest.raises(ValueError, match="blank"):
        geo_validation.select_geo_split(["Geo1", "  ", "Geo3"])
    with pytest.raises(ValueError, match="unique"):
        geo_validation.select_geo_split(["Geo1", "Geo1", "Geo3"])


def test_panel_validator_accepts_repeated_rows_but_rejects_missing_geo(panel) -> None:
    validated = geo_validation.validate_geographic_panel(panel)
    assert len(validated) == EXPECTED_GEOS * EXPECTED_WEEKS
    assert validated[GEO_COLUMN].nunique() == EXPECTED_GEOS
    invalid = panel.copy()
    invalid.loc[0, GEO_COLUMN] = None
    with pytest.raises(ValueError, match="null identifiers"):
        geo_validation.validate_geographic_panel(invalid)
    invalid = panel.copy()
    invalid.loc[0, GEO_COLUMN] = "  "
    with pytest.raises(ValueError, match="blank identifiers"):
        geo_validation.validate_geographic_panel(invalid)


def test_panel_validator_rejects_invalid_dates_and_duplicate_geo_weeks(panel) -> None:
    invalid = panel.copy()
    invalid[TIME_COLUMN] = invalid[TIME_COLUMN].astype("object")
    invalid.loc[0, TIME_COLUMN] = "not-a-date"
    with pytest.raises(ValueError, match="invalid dates"):
        geo_validation.validate_geographic_panel(invalid)
    duplicate = pd.concat([panel, panel.iloc[[0]]], ignore_index=True)
    with pytest.raises(ValueError, match="duplicate geography/time"):
        geo_validation.validate_geographic_panel(duplicate)


@dataclass(frozen=True)
class FakeDateRange:
    start_date: str
    end_date: str


@dataclass(frozen=True)
class FakeGeoHoldoutSpec:
    geos: list[str]
    date_ranges: list[FakeDateRange]


@dataclass(frozen=True)
class FakeHoldoutSpec:
    spec: list[object]


class FakeSpec:
    DateRange = FakeDateRange
    GeoHoldoutSpec = FakeGeoHoldoutSpec
    HoldoutSpec = FakeHoldoutSpec


class FakeModelSpec:
    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs
        for key, value in kwargs.items():
            setattr(self, key, value)


FakeSpec.ModelSpec = FakeModelSpec


class FakeInferenceData:
    def groups(self) -> list[str]:
        return []

    def to_netcdf(self, path) -> None:
        Path(path).write_bytes(b"synthetic-inference-data")


FakeSpec.ModelSpec = FakeModelSpec

class FakeModel:
    instances: list[FakeModel] = []
    fail_sampling = False
    last_split: tuple[list[str], list[str]] = ([], [])

    def __init__(self, input_data, model_spec, inference_data=None) -> None:
        self.input_data = input_data
        self.model_spec = model_spec
        self.model_context = self
        self.inference_data = inference_data or FakeInferenceData()
        self.prior_call = None
        self.posterior_call = None
        type(self).instances.append(self)

    def sample_prior(self, draws, seed) -> None:
        self.prior_call = {"draws": draws, "seed": seed}

    def sample_posterior(self, **kwargs) -> None:
        self.posterior_call = kwargs
        if type(self).fail_sampling:
            raise RuntimeError("synthetic sampling failure")


class FakeModelModule:
    Meridian = FakeModel


class FakeAnalyzer:
    missing_metrics = False

    def __init__(self, model) -> None:
        self.model = model

    def predictive_accuracy(self, use_kpi: bool = False) -> pd.DataFrame:
        if type(self).missing_metrics:
            return pd.DataFrame()
        rows = []
        for metric in geo_validation.PREDICTIVE_METRICS:
            for granularity in ("geo", "national"):
                for evaluation_set, value in (("Train", 0.82), ("Test", 0.61), ("All Data", 0.79)):
                    rows.append({
                        "metric": metric, "geo_granularity": granularity,
                        "evaluation_set": evaluation_set, "value": value,
                    })
        return pd.DataFrame(rows)

    def expected_vs_actual_data(self, **kwargs) -> pd.DataFrame:
        training, heldout = FakeModel.last_split
        dates = pd.date_range("2021-01-25", periods=EXPECTED_WEEKS, freq="7D")
        rows = []
        for geos, evaluation_set, factor in (
            (training, "Train", 1.10), (heldout, "Test", 1.35)
        ):
            for geo in geos:
                geo_number = int(geo[-2:])
                for week_number, date in enumerate(dates):
                    actual = 100.0 + geo_number + week_number
                    rows.append({
                        "geo": geo, "time": date, "metric": "mean",
                        "evaluation_set": evaluation_set,
                        "expected": actual * factor, "actual": actual,
                    })
        return pd.DataFrame(rows)


class FakeAnalyzerModule:
    Analyzer = FakeAnalyzer


class FakeHealth:
    overall_status = "PASS"
    summary_message = "synthetic model health"
    health_score = 0.91
    checks_status = {"convergence": "PASS"}
    channel_calibration_status = {"Channel0": "NOT_CALIBRATED"}

    def output_model_health_card(self, filename: str, filepath: str) -> None:
        return None


class FakeReviewer:
    calls = 0

    def __init__(self, model=None, *, model_context=None, inference_data=None) -> None:
        self.model = model
        self.model_context = model_context
        self.inference_data = inference_data

    def run(self) -> FakeHealth:
        type(self).calls += 1
        return FakeHealth()


class FakeReviewerModule:
    ModelReviewer = FakeReviewer


class FakeDiagnostics:
    def __init__(self, model) -> None:
        self.model = model

    def plot_rhat_boxplot(self):
        return None


class FakeVisualizer:
    ModelDiagnostics = FakeDiagnostics


def install_fake_meridian(monkeypatch, panel) -> None:
    FakeModel.instances = []
    FakeModel.fail_sampling = False
    FakeAnalyzer.missing_metrics = False
    FakeModel.last_split = geo_validation.select_geo_split(
        sorted(panel[GEO_COLUMN].unique()), seed=2026
    )
    modules = (
        FakeAnalyzerModule, object(), object(), FakeVisualizer, FakeReviewerModule,
        object(), FakeModelModule, FakeSpec, object(),
    )
    monkeypatch.setattr(geo_validation, "_meridian_imports", lambda: modules)
    monkeypatch.setattr(geo_validation, "build_meridian_input", lambda frame, builder: "fake-input")
    monkeypatch.setattr(geo_validation.importlib.metadata, "version", lambda name: "2.2.2")


def test_exact_geo_holdout_full_period_settings_manifest_and_output(panel, tmp_path, monkeypatch) -> None:
    install_fake_meridian(monkeypatch, panel)
    output = tmp_path / "geo-run"
    report = geo_validation.run_geo_validation(panel, output, profile_name="smoke", seed=2026)

    model = FakeModel.instances[-1]
    holdout = model.model_spec.holdout
    assert len(holdout.spec) == 1
    assert isinstance(holdout.spec[0], FakeGeoHoldoutSpec)
    assert len(holdout.spec[0].geos) == 8
    assert holdout.spec[0].date_ranges == [FakeDateRange("2021-01-25", "2024-01-15")]
    assert model.model_spec.max_lag == 8
    assert model.model_spec.adstock_decay_spec == "geometric"
    assert model.model_spec.saturation_spec == "hill"
    assert model.model_spec.media_prior_type == "roi"
    assert model.prior_call == {"draws": 200, "seed": 2026}
    assert model.posterior_call == {
        "n_chains": 2, "n_adapt": 100, "n_burnin": 100, "n_keep": 200, "seed": 2026,
    }

    manifest = json.loads((output / "run_manifest.json").read_text())
    assert manifest["run_status"] == "completed"
    assert manifest["profile_is_decision_grade"] is False
    assert manifest["geographic_split"]["training_count"] == 32
    assert manifest["geographic_split"]["heldout_count"] == 8
    assert manifest["geographic_split"]["overlap_count"] == 0
    assert manifest["input_panel"]["start_date"] == "2021-01-25"
    assert manifest["input_panel"]["end_date"] == "2024-01-15"
    assert manifest["dataset_source"]["source_commit"] == geo_validation.SOURCE_COMMIT
    assert manifest["dataset_source"]["source_blob_sha1"] == geo_validation.SOURCE_GIT_BLOB_SHA1
    assert manifest["dataset_source"]["blob_verification"] == "not_verified_dataframe_input"
    fingerprint = manifest["input_panel"]["panel_fingerprint"]
    assert len(fingerprint["sha256"]) == 64
    assert fingerprint["row_count"] == EXPECTED_GEOS * EXPECTED_WEEKS
    assert fingerprint["columns"] == list(REQUIRED_COLUMNS)
    assert manifest["meridian"]["paid_channels"] == list(CHANNELS)
    assert manifest["meridian"]["paid_media_columns"] == list(MEDIA_COLUMNS)
    assert manifest["meridian"]["paid_spend_columns"] == list(SPEND_COLUMNS)
    assert manifest["meridian"]["organic_media_columns"] == list(ORGANIC_MEDIA_COLUMNS)
    assert manifest["meridian"]["control_columns"] == list(CONTROL_COLUMNS)
    assert manifest["meridian"]["non_media_treatments"] == list(NON_MEDIA_TREATMENTS)
    assert report["heldout_geographies"]["count"] == 8
    assert report["training_geographies"]["count"] == 32
    for name in (
        "run_manifest.json", "geo_validation_manifest.json",
        "per_geo_metrics.csv", "geo_level_metrics.csv",
        "predictive_accuracy.csv", "geo_predictive_accuracy.csv",
        "model_health.json", "geo_model_health.json",
        "convergence_diagnostics.json", "geo_convergence_diagnostics.json",
        "geo_sampler_evidence.json", "geo_expected_vs_actual.csv",
        "geo_validation_report.md", "geographic_validation_report.json",
    ):
        assert (output / name).is_file()
    per_geo = pd.read_csv(output / "per_geo_metrics.csv")
    assert len(per_geo) == 40
    assert (per_geo.cohort == "heldout").sum() == 8
    assert (per_geo.cohort == "training").sum() == 32
    assert per_geo.wmape.notna().all()
    assert per_geo.mae.notna().all()
    assert per_geo.rmse.notna().all()


def test_missing_predictive_metrics_are_explicitly_unavailable(panel, tmp_path, monkeypatch) -> None:
    install_fake_meridian(monkeypatch, panel)
    FakeAnalyzer.missing_metrics = True
    report = geo_validation.run_geo_validation(panel, tmp_path / "missing", profile_name="smoke")
    assert report["predictive_accuracy"]["status"] == "unavailable"
    assert any(item["item"] == "predictive_accuracy" for item in report["unavailable_evidence"])


def test_fit_checkpoint_can_resume_analysis_without_refitting(panel, tmp_path, monkeypatch) -> None:
    import sys
    from types import SimpleNamespace

    install_fake_meridian(monkeypatch, panel)
    output = tmp_path / "resumable"
    fit_result = geo_validation.run_geo_validation(
        panel, output, profile_name="smoke", seed=2026, stage="fit"
    )
    assert fit_result["run_status"] == "sampling_complete"
    assert (output / "geo_inference_data.nc").is_file()
    checkpoint = json.loads((output / "run_manifest.json").read_text())
    assert checkpoint["run_status"] == "sampling_complete"
    assert checkpoint["sampler_evidence"]["status"] == "available"
    assert checkpoint["sampler_evidence"]["reason"] is None
    assert FakeModel.instances[-1].posterior_call is not None

    monkeypatch.setitem(
        sys.modules, "arviz",
        SimpleNamespace(from_netcdf=lambda _path: FakeInferenceData()),
    )
    report = geo_validation.run_geo_validation(
        panel, output, profile_name="smoke", seed=2026, stage="analyze"
    )
    assert report["predictive_accuracy"]["status"] == "available"
    assert report["heldout_geographies"]["count"] == 8
    assert len(FakeModel.instances) == 2
    resumed_model = FakeModel.instances[-1]
    assert resumed_model.inference_data is not None
    assert resumed_model.prior_call is None
    assert resumed_model.posterior_call is None
    final_manifest = json.loads((output / "run_manifest.json").read_text())
    assert final_manifest["run_status"] == "completed"


def test_predictive_stage_reuses_checkpoint_and_skips_reviewer(panel, tmp_path, monkeypatch) -> None:
    import sys
    from types import SimpleNamespace

    install_fake_meridian(monkeypatch, panel)
    FakeReviewer.calls = 0
    output = tmp_path / "predictive-resume"
    geo_validation.run_geo_validation(
        panel, output, profile_name="smoke", seed=2026, stage="fit"
    )
    # Reproduce an old fit manifest that retained its pre-export fallback note.
    checkpoint_path = output / "run_manifest.json"
    checkpoint = json.loads(checkpoint_path.read_text())
    checkpoint["sampler_evidence"]["reason"] = "InferenceData export did not complete."
    checkpoint_path.write_text(json.dumps(checkpoint, indent=2))
    (output / "geo_validation_manifest.json").write_text(json.dumps(checkpoint, indent=2))
    monkeypatch.setitem(
        sys.modules, "arviz",
        SimpleNamespace(from_netcdf=lambda _path: FakeInferenceData()),
    )

    report = geo_validation.run_geo_validation(
        panel, output, profile_name="smoke", seed=2026, stage="predictive"
    )

    assert report["predictive_accuracy"]["status"] == "available"
    assert report["per_geography_metrics"]["status"] == "available"
    assert report["heldout_geographies"]["count"] == 8
    assert report["model_health"]["status"] == "unavailable"
    assert report["numeric_convergence"]["status"] == "unavailable"
    assert FakeReviewer.calls == 0
    assert len(FakeModel.instances) == 2
    assert FakeModel.instances[-1].posterior_call is None
    final_manifest = json.loads((output / "run_manifest.json").read_text())
    assert final_manifest["run_status"] == "predictive_analysis_completed"
    assert final_manifest["sampler_evidence"]["status"] == "available"
    assert final_manifest["sampler_evidence"]["reason"] is None


def test_sampling_failure_records_manifest_and_raises(panel, tmp_path, monkeypatch) -> None:
    install_fake_meridian(monkeypatch, panel)
    FakeModel.fail_sampling = True
    output = tmp_path / "failed"
    with pytest.raises(RuntimeError, match="sampling failed"):
        geo_validation.run_geo_validation(panel, output, profile_name="smoke")
    manifest = json.loads((output / "run_manifest.json").read_text())
    assert manifest["run_status"] == "sampling_failed"
    assert manifest["sampling_error"]["exception_type"] == "RuntimeError"


def test_nonempty_output_directory_is_not_overwritten(panel, tmp_path, monkeypatch) -> None:
    install_fake_meridian(monkeypatch, panel)
    output = tmp_path / "existing"
    output.mkdir()
    (output / "preserve.txt").write_text("do not overwrite")
    with pytest.raises(FileExistsError, match="Refusing to overwrite"):
        geo_validation.run_geo_validation(panel, output, profile_name="smoke")


def test_numeric_convergence_includes_mcse_ess_rhat_and_divergences(monkeypatch) -> None:
    import sys
    from types import SimpleNamespace

    class FakeArray:
        values = np.stack(
            [np.zeros((2, 4), dtype=float), np.ones((2, 4), dtype=float)], axis=2
        )
        dims = ("chain", "draw", "parameter")
        coords = {"parameter": SimpleNamespace(values=["alpha", "beta"])}

    class FakePosterior:
        data_vars = {"coefficients": FakeArray()}

        def __getitem__(self, key):
            return self.data_vars[key]

    class FakeInference:
        posterior = FakePosterior()
        sample_stats = {"diverging": [[False, True, False, False], [False, False, False, False]]}

        def groups(self) -> list[str]:
            return ["posterior", "sample_stats"]

    fake_arviz = SimpleNamespace(
        rhat=lambda values, **_kwargs: 1.0 if values[0, 0] == 0 else 1.02,
        ess=lambda values, **_kwargs: 800.0 if values[0, 0] == 0 else 240.0,
        mcse=lambda values, **_kwargs: 0.01 if values[0, 0] == 0 else 0.04,
    )
    monkeypatch.setitem(sys.modules, "arviz", fake_arviz)

    summary, table = geo_validation._convergence(FakeInference())
    assert summary["status"] == "available"
    assert summary["r_hat"]["maximum"] == pytest.approx(1.02)
    assert summary["bulk_ess"]["minimum"] == pytest.approx(240.0)
    assert summary["mcse_mean"]["maximum"] == pytest.approx(0.04)
    assert summary["divergences"]["count"] == 1
    assert set(table.columns) == {"parameter", "r_hat", "ess_bulk", "mcse_mean"}


def test_missing_predictive_and_per_geo_schemas_are_unavailable() -> None:
    assert geo_validation._predictive_summary(pd.DataFrame())["status"] == "unavailable"
    frame, summary = geo_validation._per_geo_metrics(
        pd.DataFrame(), training=["Geo00"], heldout=["Geo01"]
    )
    assert frame.empty
    assert summary["status"] == "unavailable"
    assert "missing columns" in summary["reason"]



def test_panel_fingerprint_is_stable_across_row_order_and_sensitive_to_values(panel) -> None:
    validated = geo_validation.validate_geographic_panel(panel)
    shuffled = geo_validation.validate_geographic_panel(
        panel.sample(frac=1, random_state=17).reset_index(drop=True)
    )
    expected = geo_validation._panel_fingerprint(validated)
    assert geo_validation._panel_fingerprint(shuffled) == expected

    changed = validated.copy()
    changed.loc[0, "conversions"] += 0.25
    assert geo_validation._panel_fingerprint(changed)["sha256"] != expected["sha256"]


def test_dataset_provenance_verifies_pinned_blob_and_rejects_mismatch(tmp_path, monkeypatch) -> None:
    source = tmp_path / "geo_all_channels.csv"
    source.write_text("source fixture", encoding="utf-8")
    monkeypatch.setattr(
        geo_validation, "git_blob_sha1",
        lambda _payload: geo_validation.SOURCE_GIT_BLOB_SHA1,
    )
    verified = geo_validation._dataset_provenance(source)
    assert verified["blob_verification"] == "verified"
    assert verified["actual_git_blob_sha1"] == geo_validation.SOURCE_GIT_BLOB_SHA1
    assert verified["source_repository"] == "google/meridian"

    monkeypatch.setattr(geo_validation, "git_blob_sha1", lambda _payload: "0" * 40)
    with pytest.raises(ValueError, match="does not match the pinned Meridian revision"):
        geo_validation._dataset_provenance(source)
