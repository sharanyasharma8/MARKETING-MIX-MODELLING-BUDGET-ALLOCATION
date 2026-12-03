from __future__ import annotations

import hashlib

import pandas as pd

from mmm_decision_lab.data import git_blob_sha1, load_dataset


def test_git_blob_sha1_matches_git_object_definition() -> None:
    payload = b"test"
    expected = hashlib.sha1(b"blob 4\0test").hexdigest()
    assert git_blob_sha1(payload) == expected


def test_polars_loader_drops_csv_index_and_writes_parquet_cache(
    panel: pd.DataFrame, tmp_path
) -> None:
    csv_path = tmp_path / "panel.csv"
    parquet_path = tmp_path / "processed" / "panel.parquet"
    panel.head(20).to_csv(csv_path, index=True)

    loaded = load_dataset(csv_path, parquet_cache=parquet_path)

    assert parquet_path.exists()
    assert len(loaded) == 20
    assert {"geo", "time", "conversions"}.issubset(loaded.columns)
    assert not any(str(column).startswith("Unnamed") for column in loaded.columns)
    assert loaded["time"].is_monotonic_increasing or loaded.sort_values(
        ["geo", "time"]
    )["time"].reset_index(drop=True).equals(loaded["time"])
