from __future__ import annotations

import pandas as pd

from mmm_decision_lab.config import (
    CHANNELS,
    CONTROL_COLUMNS,
    MEDIA_COLUMNS,
    NON_MEDIA_TREATMENTS,
    ORGANIC_MEDIA_COLUMNS,
    REVENUE_PER_KPI_COLUMN,
    SPEND_COLUMNS,
)
from mmm_decision_lab.meridian_model import build_meridian_input


class FakeDataFrameInputDataBuilder:
    def __init__(self, **kwargs) -> None:
        self.init_kwargs = kwargs
        self.calls: list[tuple[str, pd.DataFrame, dict]] = []

    def _record(self, name: str, frame: pd.DataFrame, **kwargs):
        self.calls.append((name, frame.copy(), kwargs))
        return self

    def with_kpi(self, frame):
        return self._record("kpi", frame)

    def with_revenue_per_kpi(self, frame):
        return self._record("revenue_per_kpi", frame)

    def with_population(self, frame):
        return self._record("population", frame)

    def with_controls(self, frame, **kwargs):
        return self._record("controls", frame, **kwargs)

    def with_media(self, frame, **kwargs):
        return self._record("media", frame, **kwargs)

    def with_non_media_treatments(self, frame, **kwargs):
        return self._record("non_media_treatments", frame, **kwargs)

    def with_organic_media(self, frame, **kwargs):
        return self._record("organic_media", frame, **kwargs)

    def build(self):
        return {"validated": True, "calls": self.calls}


class FakeBuilderModule:
    DataFrameInputDataBuilder = FakeDataFrameInputDataBuilder


def test_meridian_input_adapter_uses_one_shared_schema(panel) -> None:
    original_times = panel["time"].copy()

    result = build_meridian_input(panel, FakeBuilderModule)

    assert result["validated"] is True
    assert panel["time"].equals(original_times)

    calls = {name: (frame, kwargs) for name, frame, kwargs in result["calls"]}
    assert set(calls) == {
        "kpi",
        "revenue_per_kpi",
        "population",
        "controls",
        "media",
        "non_media_treatments",
        "organic_media",
    }

    media_frame, media_kwargs = calls["media"]
    assert media_kwargs["media_cols"] == list(MEDIA_COLUMNS)
    assert media_kwargs["media_spend_cols"] == list(SPEND_COLUMNS)
    assert media_kwargs["media_channels"] == list(CHANNELS)
    assert isinstance(media_frame["time"].iloc[0], str)

    assert calls["controls"][1]["control_cols"] == list(CONTROL_COLUMNS)
    assert calls["non_media_treatments"][1]["non_media_treatment_cols"] == list(
        NON_MEDIA_TREATMENTS
    )
    assert calls["organic_media"][1]["organic_media_cols"] == list(ORGANIC_MEDIA_COLUMNS)
    assert result["calls"][0][1]["revenue_per_conversion"].equals(
        panel[REVENUE_PER_KPI_COLUMN]
    )
