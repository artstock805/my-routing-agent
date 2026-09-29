"""RED-first unit tests for domain.signal (T3): signal/position rules, and
the walk-forward frame's causal transition-count seeding (MLE-3) plus the
removal of the dead `buy_hold` column (MLE-11)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from markov_regime.domain import regime, signal


def test_signal_from_matrix_is_bull_minus_bear_probability() -> None:
    P = np.array([[0.2, 0.3, 0.5], [0.1, 0.8, 0.1], [0.6, 0.3, 0.1]])

    assert signal.signal_from_matrix(P, 0) == pytest.approx(0.5 - 0.2)
    assert signal.signal_from_matrix(P, 2) == pytest.approx(0.1 - 0.6)


@pytest.mark.parametrize(
    ("sig", "allow_short", "min_signal", "expected"),
    [
        (0.5, True, 0.0, 1),
        (-0.5, True, 0.0, -1),
        (-0.5, False, 0.0, 0),
        (0.0, True, 0.0, 0),
        (0.05, True, 0.1, 0),
        (-0.05, False, 0.1, 0),
    ],
)
def test_position_from_signal_clipping_rules(sig, allow_short, min_signal, expected) -> None:
    assert (
        signal.position_from_signal(sig, allow_short=allow_short, min_signal=min_signal) == expected
    )


def test_no_buy_hold_column() -> None:
    """MLE-11: v1's dead, never-read `buy_hold` column must not exist in
    v2's walk-forward frame (buy & hold metrics live in domain/metrics.py)."""
    close = pd.Series(
        100.0 * (1.0 + 0.001) ** np.arange(80),
        index=pd.bdate_range("2021-01-01", periods=80),
    )
    labels = regime.label_regimes(close, window=5, threshold=0.001)

    frame = signal.walk_forward_frame(
        close, labels, min_train=20, allow_short=False, min_signal=0.0
    )

    assert "buy_hold" not in frame.columns


def test_walk_forward_counts_equal_full_matrix_counts_up_to_t() -> None:
    """MLE-3: the transition-count matrix used to derive the signal at each
    step t must equal the raw counts of *all* observed transitions within
    labels[:t+1] -- no boundary transition silently dropped by an off-by-one
    seed loop."""
    labels_values = [0, 1, 2, 0, 1, 1, 2, 0, 2, 1, 0, 1, 2, 0, 1]
    close = pd.Series(
        100.0 + np.arange(len(labels_values)) * 0.1,
        index=pd.bdate_range("2021-01-01", periods=len(labels_values)),
    )
    labels = pd.Series(labels_values, index=close.index)
    min_train = 6

    frame = signal.walk_forward_frame(
        close, labels, min_train=min_train, allow_short=False, min_signal=0.0
    )

    for row_pos, t in enumerate(range(min_train, len(labels) - 1)):
        expected_counts = regime.transition_counts(labels.iloc[: t + 1])
        expected_P = regime.normalize_counts(expected_counts)
        current = int(labels.iloc[t])
        expected_sig = signal.signal_from_matrix(expected_P, current)
        assert frame["signal"].iloc[row_pos] == pytest.approx(expected_sig)


def test_walk_forward_frame_too_short_returns_empty() -> None:
    close = pd.Series([100.0, 101.0, 99.0], index=pd.bdate_range("2021-01-01", periods=3))
    labels = pd.Series([1, 1, 1], index=close.index)

    frame = signal.walk_forward_frame(close, labels, min_train=10)

    assert frame.empty


def test_walk_forward_frame_is_causal_when_labels_mutated() -> None:
    """C8 (unit-level companion to the characterization test): mutating
    labels after time t must not change the already-computed position at t."""
    rng = np.random.default_rng(7)
    n = 60
    close = pd.Series(
        100.0 * np.cumprod(1.0 + rng.normal(0, 0.01, n)),
        index=pd.bdate_range("2021-01-01", periods=n),
    )
    labels = pd.Series(rng.integers(0, 3, n), index=close.index)
    min_train = 20

    frame_full = signal.walk_forward_frame(close, labels, min_train=min_train, allow_short=False)

    cutoff = min_train + 5
    mutated = labels.copy()
    mutated.iloc[cutoff:] = (mutated.iloc[cutoff:] + 1) % 3
    frame_mutated = signal.walk_forward_frame(
        close, mutated, min_train=min_train, allow_short=False
    )

    n_unaffected = cutoff - min_train
    pd.testing.assert_series_equal(
        frame_full["position"].iloc[:n_unaffected],
        frame_mutated["position"].iloc[:n_unaffected],
        check_names=False,
    )
