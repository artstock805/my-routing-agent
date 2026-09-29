"""RED-first unit tests for domain.regime (T3).

MLE-4: warm-up rows (rolling window NaN) must be dropped, not mislabeled
Sideways. MLE-3's off-by-one fix lives in domain.signal.walk_forward_frame's
causal transition-count seeding, tested in test_signal.py.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from markov_regime.domain import regime


def test_warmup_rows_excluded_not_sideways() -> None:
    """MLE-4: the first `window` rows (rolling pct_change is NaN) must be
    dropped from the result entirely, not silently defaulted to Sideways
    (label 1)."""
    window = 5
    close = pd.Series(
        [100.0, 101.0, 99.0, 102.0, 98.0, 130.0, 60.0, 101.0, 100.5, 99.5],
        index=pd.bdate_range("2021-01-01", periods=10),
    )

    labels = regime.label_regimes(close, window=window, threshold=0.02)

    warmup_dates = close.index[:window]
    assert not set(warmup_dates) & set(labels.index), (
        "warm-up rows (rolling NaN) must not appear in the labeled output at all"
    )
    assert len(labels) == len(close) - window


def test_boundary_exactly_threshold_is_sideways() -> None:
    """Unchanged from v1: a value exactly equal to +/-threshold is Sideways
    (strict `>`/`<`, not `>=`/`<=`)."""
    # 0.25 and its negation are exact in float64, so `base * 1.25` lands
    # exactly on the threshold with no floating-point rounding noise.
    window, threshold = 3, 0.25
    base = 100.0
    close = pd.Series(
        [base, base, base, base * (1 + threshold)],
        index=pd.bdate_range("2021-01-01", periods=4),
    )

    labels = regime.label_regimes(close, window=window, threshold=threshold)

    assert labels.iloc[-1] == 1


def test_labels_are_bull_bear_sideways_only() -> None:
    close = pd.Series(
        np.concatenate([np.full(10, 100.0), np.linspace(100, 200, 10), np.linspace(200, 50, 10)]),
        index=pd.bdate_range("2021-01-01", periods=30),
    )

    labels = regime.label_regimes(close, window=5, threshold=0.01)

    assert set(labels.unique()) <= {0, 1, 2}


def test_label_regimes_empty_series_returns_empty() -> None:
    close = pd.Series([], dtype=float)

    labels = regime.label_regimes(close, window=5, threshold=0.02)

    assert labels.empty


def test_transition_counts_matches_manual_pairs() -> None:
    labels = pd.Series([0, 1, 1, 2, 0, 0])

    counts = regime.transition_counts(labels)

    expected = np.zeros((3, 3))
    for a, b in [(0, 1), (1, 1), (1, 2), (2, 0), (0, 0)]:
        expected[a, b] += 1
    np.testing.assert_array_equal(counts, expected)


def test_build_transition_matrix_rows_sum_to_one_when_all_states_observed() -> None:
    labels = pd.Series([0, 1, 2, 1, 0, 2, 1, 0, 1, 2])

    P = regime.build_transition_matrix(labels)

    np.testing.assert_allclose(P.sum(axis=1), np.ones(3))


def test_build_transition_matrix_unobserved_row_stays_all_zero() -> None:
    """v1's treatment of unobserved rows is preserved verbatim (per
    task_list.md C2: "관측이 없는 행은 v1의 처리 방식을 그대로 따른다"): dividing
    by 1 instead of 0 leaves the row all-zero rather than raising or
    uniform-filling."""
    labels = pd.Series([1, 1, 1, 1])  # states 0 and 2 never appear

    P = regime.build_transition_matrix(labels)

    np.testing.assert_array_equal(P[0], np.zeros(3))
    np.testing.assert_array_equal(P[2], np.zeros(3))


def test_stationary_distribution_sums_to_one_and_nonnegative() -> None:
    P = np.array([[0.5, 0.3, 0.2], [0.2, 0.6, 0.2], [0.1, 0.3, 0.6]])

    pi = regime.stationary_distribution(P)

    assert pi.sum() == pytest.approx(1.0)
    assert np.all(pi >= -1e-12)
    np.testing.assert_allclose(pi @ P, pi, atol=1e-8)


def test_n_step_forecast_equals_matrix_power() -> None:
    P = np.array([[0.5, 0.3, 0.2], [0.2, 0.6, 0.2], [0.1, 0.3, 0.6]])

    P3 = regime.n_step_forecast(P, 3)

    np.testing.assert_allclose(P3, np.linalg.matrix_power(P, 3))
