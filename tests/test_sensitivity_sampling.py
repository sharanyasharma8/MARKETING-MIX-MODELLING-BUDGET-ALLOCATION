from __future__ import annotations

from mmm_decision_lab.config import PROFILES
from mmm_decision_lab.sensitivity import (
    POSTERIOR_PARALLEL_ITERATIONS,
    POSTERIOR_RECONSTRUCTION_BATCH_SIZE,
    PRIOR_SAMPLE_BATCH_SIZE,
    posterior_chain_batches,
)


def test_standard_sampling_keeps_four_chains_and_standard_draw_counts() -> None:
    standard = PROFILES["standard"]
    batches = posterior_chain_batches(standard.chains)

    assert batches == [1, 1, 1, 1]
    assert sum(batches) == standard.chains == 4
    assert standard.adapt == 1000
    assert standard.burnin == 500
    assert standard.draws == 1000
    assert standard.prior_draws == 500


def test_memory_batches_do_not_reduce_requested_draw_counts() -> None:
    assert PRIOR_SAMPLE_BATCH_SIZE == 10
    assert POSTERIOR_RECONSTRUCTION_BATCH_SIZE == 5
    assert POSTERIOR_PARALLEL_ITERATIONS == 1


def test_posterior_chain_batches_reject_non_positive_counts() -> None:
    import pytest

    with pytest.raises(ValueError, match="positive integer"):
        posterior_chain_batches(0)
