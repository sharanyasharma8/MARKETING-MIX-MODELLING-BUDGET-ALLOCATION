"""Pinned data acquisition and Polars lazy preparation."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pandas as pd
import polars as pl
import requests

from mmm_decision_lab.config import (
    DATASET_URL,
    REQUIRED_COLUMNS,
    SOURCE_GIT_BLOB_SHA1,
    TIME_COLUMN,
)


def git_blob_sha1(payload: bytes) -> str:
    """Return the Git object SHA-1 for a blob (header + file bytes)."""
    header = f"blob {len(payload)}\0".encode("utf-8")
    return hashlib.sha1(header + payload).hexdigest()


def download_dataset(destination: str | Path, force: bool = False) -> Path:
    """Download the fixed source revision and verify its Git blob identity."""
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and not force:
        payload = target.read_bytes()
        if git_blob_sha1(payload) == SOURCE_GIT_BLOB_SHA1:
            return target
        raise ValueError(
            f"Existing dataset at {target} does not match the pinned source blob. "
            "Use --force-data to replace it."
        )

    response = requests.get(DATASET_URL, timeout=(10, 90))
    response.raise_for_status()
    actual_sha = git_blob_sha1(response.content)
    if actual_sha != SOURCE_GIT_BLOB_SHA1:
        raise ValueError(
            "Downloaded dataset checksum mismatch: "
            f"expected {SOURCE_GIT_BLOB_SHA1}, received {actual_sha}."
        )

    temporary = target.with_suffix(target.suffix + ".part")
    temporary.write_bytes(response.content)
    os.replace(temporary, target)
    return target


def _normalised_lazy_scan(path: str | Path) -> pl.LazyFrame:
    """Build a lazy scan and drop Google's exported CSV row-index column."""
    lazy = pl.scan_csv(
        path,
        try_parse_dates=True,
        infer_schema_length=10_000,
        raise_if_empty=True,
    )
    names = lazy.collect_schema().names()

    # The source has an unnamed first CSV field containing an export row index.
    if names and names[0] not in REQUIRED_COLUMNS:
        lazy = lazy.drop(names[0])
        names = lazy.collect_schema().names()

    missing = sorted(set(REQUIRED_COLUMNS) - set(names))
    if missing:
        raise ValueError(f"Pinned dataset is missing required columns: {missing}")

    time_dtype = lazy.collect_schema()[TIME_COLUMN]
    if time_dtype == pl.String:
        lazy = lazy.with_columns(pl.col(TIME_COLUMN).str.to_datetime(strict=True))
    elif time_dtype == pl.Date:
        lazy = lazy.with_columns(pl.col(TIME_COLUMN).cast(pl.Datetime("us")))

    return lazy.sort(["geo", TIME_COLUMN])


def load_dataset(
    path: str | Path,
    parquet_cache: str | Path | None = None,
) -> pd.DataFrame:
    """Prepare the panel with Polars and convert once at the Pandas model boundary.

    The optional Parquet cache preserves the typed, sorted intermediate. Meridian's
    DataFrame builder and statsmodels consume Pandas, so the conversion is explicit.
    """
    prepared = _normalised_lazy_scan(path)

    if parquet_cache is not None:
        cache_path = Path(parquet_cache)
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        prepared.sink_parquet(cache_path, compression="zstd")
        prepared = pl.scan_parquet(cache_path)

    columnar_frame = prepared.collect(engine="streaming")
    return pd.DataFrame(columnar_frame.to_dict(as_series=False))
