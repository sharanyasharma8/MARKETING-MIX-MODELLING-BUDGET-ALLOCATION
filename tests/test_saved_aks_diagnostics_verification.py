from __future__ import annotations

import importlib.util
from pathlib import Path

import pandas as pd
import pytest

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "verify_saved_aks_diagnostics.py"
SPEC = importlib.util.spec_from_file_location("verify_saved_aks_diagnostics", SCRIPT_PATH)
if SPEC is None or SPEC.loader is None:
    raise ImportError(f"Cannot load verification script at {SCRIPT_PATH}")
verification = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verification)


def _valid_classification_frame() -> pd.DataFrame:
    rows = [
        {
            "parameter": f"slope_m[Channel{i}]",
            "parameter_family": "slope_m",
            "r_hat": float("nan"),
            "rhat_status": "not_applicable_deterministic_prior",
        }
        for i in range(5)
    ]
    rows.append(
        {
            "parameter": "slope_om[Organic_channel0]",
            "parameter_family": "slope_om",
            "r_hat": float("nan"),
            "rhat_status": "not_applicable_deterministic_prior",
        }
    )
    rows.append(
        {
            "parameter": "tau_g[Geo10]",
            "parameter_family": "tau_g",
            "r_hat": float("nan"),
            "rhat_status": "undefined",
        }
    )
    return pd.DataFrame(rows)


def test_prior_aware_classification_keeps_one_stochastic_rhat_unassessed() -> None:
    result = verification.validate_parameter_classification(_valid_classification_frame())
    assert result["deterministic_prior_parameter_count"] == 6
    assert result["stochastic_parameter_count"] == 1
    assert result["stochastic_rhat_assessed"] == 0
    assert result["stochastic_rhat_unassessed"] == 1
    assert result["unassessed_stochastic_parameters"] == ["tau_g[Geo10]"]


def test_deterministic_classification_must_be_explicit() -> None:
    frame = _valid_classification_frame()
    frame.loc[0, "rhat_status"] = "undefined"
    with pytest.raises(ValueError, match="not marked not applicable"):
        verification.validate_parameter_classification(frame)


def test_stochastic_undefined_parameter_cannot_be_hidden() -> None:
    frame = _valid_classification_frame()
    frame.loc[6, "parameter"] = "other_parameter"
    with pytest.raises(ValueError, match="only unassessed stochastic R-hat"):
        verification.validate_parameter_classification(frame)


def test_duplicate_parameter_coordinates_are_rejected() -> None:
    frame = _valid_classification_frame()
    frame.loc[6, "parameter"] = frame.loc[5, "parameter"]
    with pytest.raises(ValueError, match="duplicate parameter names"):
        verification.validate_parameter_classification(frame)


def test_artifact_directory_resolves_downloaded_artifact_subfolder(tmp_path: Path) -> None:
    artifact_dir = tmp_path / verification.ARTIFACT_NAME
    artifact_dir.mkdir()
    (artifact_dir / "candidate_source.json").write_text("{}", encoding="utf-8")

    assert verification._resolve_artifact_dir(tmp_path) == artifact_dir


def test_artifact_directory_rejects_ambiguous_candidates(tmp_path: Path) -> None:
    for name in ("first", "second"):
        artifact_dir = tmp_path / name
        artifact_dir.mkdir()
        (artifact_dir / "candidate_source.json").write_text("{}", encoding="utf-8")

    with pytest.raises(ValueError, match="exactly one candidate_source.json"):
        verification._resolve_artifact_dir(tmp_path)


def test_artifact_directory_accepts_direct_download_root(tmp_path: Path) -> None:
    (tmp_path / "candidate_source.json").write_text("{}", encoding="utf-8")
    assert verification._resolve_artifact_dir(tmp_path) == tmp_path
