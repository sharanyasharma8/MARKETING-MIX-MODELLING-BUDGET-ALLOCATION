from __future__ import annotations

import pandas as pd

from mmm_decision_lab.geo_validation import _per_geo_metrics


def test_per_geo_metrics_reports_posterior_interval_coverage():
    rows = []
    for geo, cohort, actual in (("G1", "Test", 10.0), ("G2", "Train", 20.0)):
        for date in pd.date_range("2024-01-01", periods=3, freq="W-MON"):
            rows.extend([
                {"geo": geo, "time": date, "metric": "mean",
                 "evaluation_set": cohort, "expected": actual + 1, "actual": actual},
                {"geo": geo, "time": date, "metric": "ci_lo",
                 "evaluation_set": cohort, "expected": actual - 2, "actual": actual},
                {"geo": geo, "time": date, "metric": "ci_hi",
                 "evaluation_set": cohort, "expected": actual + 3, "actual": actual},
            ])
    result, summary = _per_geo_metrics(pd.DataFrame(rows), ["G2"], ["G1"])
    heldout = result[result["geo"].eq("G1")].iloc[0]

    assert summary["interval_confidence_level"] == 0.90
    assert heldout["posterior_interval_observations"] == 3
    assert heldout["posterior_interval_coverage"] == 1.0
    assert heldout["posterior_interval_mean_width"] == 5.0


def test_per_geo_metrics_marks_missing_posterior_intervals_unavailable():
    frame = pd.DataFrame([
        {"geo": "G1", "time": pd.Timestamp("2024-01-01"), "metric": "mean",
         "evaluation_set": "Test", "expected": 11.0, "actual": 10.0},
    ])
    result, summary = _per_geo_metrics(frame, [], ["G1"])
    assert summary["interval_status"] == "unavailable"
    assert pd.isna(result.iloc[0]["posterior_interval_coverage"])
