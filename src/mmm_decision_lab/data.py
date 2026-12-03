"""Download and load the pinned public simulated dataset."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pandas as pd
import requests

from mmm_decision_lab.config import (
    DATASET_URL,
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


def load_dataset(path: str | Path) -> pd.DataFrame:
    """Load the CSV preserving the documented geo-week schema."""
    frame = pd.read_csv(path, index_col=0)
    frame[TIME_COLUMN] = pd.to_datetime(frame[TIME_COLUMN], errors="raise")
    return frame.sort_values(["geo", TIME_COLUMN]).reset_index(drop=True)
