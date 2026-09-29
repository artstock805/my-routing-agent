"""Regression tests for PERF-1 (found in Phase 5 profiling, not by the Phase 4
reviewers): ``walk_forward_frame`` rebuilt the transition-count matrix from
scratch at every step (O(n^2)), making ``run_analysis`` ~14x slower than v1
(57.9s vs 4.0s on 10y of SPY) and timing out the AppTest smoke tests.

The fix precomputes all prefix counts once with a cumulative sum, keeping the
MLE-3 causality invariant ("counts at step t == transition_counts(labels[:t+1])")
without mutating shared state.
"""

from __future__ import annotations

import time

import numpy as np
import pandas as pd

from markov_regime.domain import regime, signal

_PERF_BARS = 3_000
_PERF_BUDGET_S = 3.0


def _random_labels(n: int, seed: int = 7) -> pd.Series:
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2014-01-01", periods=n)
    return pd.Series(rng.integers(0, 3, size=n), index=idx)


def test_cumulative_counts_equal_prefix_counts_at_every_step() -> None:
    # Arrange
    labels = _random_labels(400)

    # Act
    cumulative = regime.cumulative_transition_counts(labels)

    # Assert
    assert cumulative.shape == (len(labels), 3, 3)
    for t in range(len(labels)):
        np.testing.assert_array_equal(
            cumulative[t], regime.transition_counts(labels.iloc[: t + 1])
        )


def test_cumulative_counts_does_not_mutate_input() -> None:
    labels = _random_labels(50)
    before = labels.copy()

    regime.cumulative_transition_counts(labels)

    pd.testing.assert_series_equal(labels, before)


def test_walk_forward_frame_is_linear_time() -> None:
    # Arrange
    labels = _random_labels(_PERF_BARS)
    close = pd.Series(
        100 * np.exp(np.cumsum(np.random.default_rng(1).normal(0, 0.01, _PERF_BARS))),
        index=labels.index,
    )

    # Act
    start = time.perf_counter()
    frame = signal.walk_forward_frame(close, labels, min_train=252)
    elapsed = time.perf_counter() - start

    # Assert
    assert len(frame) == _PERF_BARS - 252 - 1
    assert elapsed < _PERF_BUDGET_S, f"walk_forward_frame took {elapsed:.2f}s"
