from __future__ import annotations

import numpy as np
import pytest

from mmm_decision_lab.baseline import fit_geographic_baseline


def test_geographic_ols_uses_only_training_geos_and_no_geo_fixed_effects(panel):
    geos = sorted(panel["geo"].unique())
    training, heldout = geos[:3], geos[3:]
    result = fit_geographic_baseline(panel, training, heldout)

    assert result.training_geos == tuple(training)
    assert result.heldout_geos == tuple(heldout)
    assert result.metrics["training_rows"] == 3 * panel["time"].nunique()
    assert result.metrics["heldout_rows"] == 2 * panel["time"].nunique()
    assert set(result.predictions["geo"]) == set(heldout)
    assert not result.coefficients["feature"].str.startswith("geo_").any()
    assert np.isfinite(result.metrics["mae"])
    assert set(result.per_geo_metrics["geo"]) == set(heldout)


def test_geographic_ols_rejects_overlapping_or_incomplete_partitions(panel):
    geos = sorted(panel["geo"].unique())
    with pytest.raises(ValueError, match="disjoint"):
        fit_geographic_baseline(panel, geos[:3], [geos[2], geos[3], geos[4]])
    with pytest.raises(ValueError, match="partition"):
        fit_geographic_baseline(panel, geos[:3], [geos[3]])
