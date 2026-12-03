from __future__ import annotations

import json

import pandas as pd

from mmm_decision_lab.eda import profile_panel


def test_panel_profile_creates_channel_correlation_and_geo_outputs(panel, tmp_path) -> None:
    profile = profile_panel(panel, tmp_path)

    channel_profile = pd.read_csv(tmp_path / "channel_data_profile.csv")
    correlation = pd.read_csv(tmp_path / "spend_correlation_matrix.csv", index_col=0)
    geo_profile = pd.read_csv(tmp_path / "geo_profile.csv")
    saved_profile = json.loads((tmp_path / "data_profile.json").read_text(encoding="utf-8"))

    assert profile["rows"] == len(panel)
    assert profile["geographies"] == panel["geo"].nunique()
    assert len(channel_profile) == 5
    assert correlation.shape == (5, 5)
    assert len(geo_profile) == panel["geo"].nunique()
    assert abs(channel_profile["spend_share_pct"].sum() - 100.0) < 1e-8
    assert saved_profile["correlation_caveat"].startswith("Pearson correlations are descriptive")
