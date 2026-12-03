from __future__ import annotations

import numpy as np
import pytest

from mmm_decision_lab.baseline import fit_baseline


def test_baseline_uses_chronological_holdout(panel) -> None:
    result = fit_baseline(panel, holdout_weeks=5)
    test = result.predictions[result.predictions["split"] == "test"]

    assert result.train_end < result.test_start
    assert len(test) == 5 * panel["geo"].nunique()
    assert test["time"].min().date().isoformat() == result.test_start
    assert np.isfinite(list(result.metrics.values())[:5]).all()
    assert {"feature", "coefficient_log_per_capita_scale", "cluster_robust_se"}.issubset(
        result.coefficients.columns
    )


def test_baseline_rejects_invalid_holdout(panel) -> None:
    with pytest.raises(ValueError, match="at least 1"):
        fit_baseline(panel, holdout_weeks=0)

