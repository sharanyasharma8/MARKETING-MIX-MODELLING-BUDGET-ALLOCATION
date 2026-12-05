from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


def _load_script(module_name: str):
    script_path = Path(__file__).resolve().parents[1] / "scripts" / f"{module_name}.py"
    spec = importlib.util.spec_from_file_location(module_name, script_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load script module at {script_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


clean_room = _load_script("run_clean_room_reproduction")
EXPECTED_PANEL = clean_room.EXPECTED_PANEL
_validate_panel_identity = clean_room._validate_panel_identity


def test_panel_identity_accepts_the_pinned_reproducibility_contract() -> None:
    _validate_panel_identity({}, EXPECTED_PANEL)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("source_git_blob_sha1", "0" * 40),
        ("canonical_panel_sha256", "0" * 64),
        ("row_count", 1),
        ("panel_end", "2024-01-08"),
    ],
)
def test_panel_identity_rejects_mismatched_provenance(field: str, value: object) -> None:
    provenance = {**EXPECTED_PANEL, field: value}
    with pytest.raises(ValueError, match=f"Panel identity mismatch for {field}"):
        _validate_panel_identity({}, provenance)
