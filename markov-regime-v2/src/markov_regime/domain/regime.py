"""Regime labeling and Markov-chain transition analysis.

Ported from v1 ``trading-dashboard/regime.py`` with one defect fix:

- MLE-4: the rolling window's warm-up rows (where ``close.pct_change(window)``
  is NaN) now stay genuinely NaN and are dropped, instead of falling through
  the v1 comparison chain (``NaN > threshold`` is always ``False``) and
  silently defaulting to Sideways.

Pure numpy/pandas: no streamlit/plotly/yfinance imports (enforced by
``tests/test_architecture.py``).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

STATES = ["Bear", "Sideways", "Bull"]
_N_STATES = len(STATES)


def label_regimes(close: pd.Series, window: int = 20, threshold: float = 0.02) -> pd.Series:
    """Bull(2)/Sideways(1)/Bear(0) labels from ``window``-period momentum.

    MLE-4 fix: rows where the rolling percent-change is NaN (the first
    ``window`` rows) are left as NaN and dropped, rather than defaulting to
    Sideways. The boundary rule (exactly ``+/-threshold`` is Sideways) is
    unchanged from v1.
    """
    rolling = close.pct_change(window)
    valid = rolling.notna()

    labels = pd.Series(np.nan, index=close.index, dtype=float)
    labels[valid] = 1.0
    labels[valid & (rolling > threshold)] = 2.0
    labels[valid & (rolling < -threshold)] = 0.0

    return labels.dropna().astype(int)


def transition_counts(labels: pd.Series | np.ndarray) -> np.ndarray:
    """Raw (unnormalized) transition counts: ``counts[a, b]`` = number of
    times ``labels[i] == a`` immediately followed by ``labels[i + 1] == b``.

    Exposed separately from :func:`build_transition_matrix` so that
    ``domain.signal.walk_forward_frame`` can rebuild the exact same count
    matrix at every step (see MLE-3 in ``docs/audit_v1.md``).
    """
    arr = np.asarray(labels)
    counts = np.zeros((_N_STATES, _N_STATES), dtype=float)
    for i in range(len(arr) - 1):
        counts[int(arr[i]), int(arr[i + 1])] += 1
    return counts


def cumulative_transition_counts(labels: pd.Series | np.ndarray) -> np.ndarray:
    """Prefix transition counts for every step, shape ``(n, 3, 3)``:
    ``result[t] == transition_counts(labels[: t + 1])``.

    PERF-1 fix: one vectorized cumulative sum replaces rebuilding the count
    matrix from scratch at each walk-forward step (O(n) instead of O(n^2)),
    while keeping the MLE-3 causality invariant and never mutating shared state.
    """
    arr = np.asarray(labels, dtype=int)
    n_pairs = _N_STATES * _N_STATES
    if arr.size == 0:
        return np.zeros((0, _N_STATES, _N_STATES))
    pair_ids = arr[:-1] * _N_STATES + arr[1:]
    one_hot = np.eye(n_pairs)[pair_ids]
    prefix = np.vstack([np.zeros((1, n_pairs)), np.cumsum(one_hot, axis=0)])
    return prefix.reshape(arr.size, _N_STATES, _N_STATES)


def normalize_counts(counts: np.ndarray) -> np.ndarray:
    """Row-normalize a count matrix into a row-stochastic transition matrix.

    Follows v1's treatment of unobserved rows verbatim (task_list.md C2:
    "관측이 없는 행은 v1의 처리 방식을 그대로 따른다"): a row with zero total
    count is divided by 1 instead of 0, leaving it all-zero rather than
    raising or uniform-filling.
    """
    row_sums = counts.sum(axis=1, keepdims=True)
    row_sums = np.where(row_sums == 0, 1.0, row_sums)
    return counts / row_sums


def build_transition_matrix(labels: pd.Series) -> np.ndarray:
    return normalize_counts(transition_counts(labels))


def stationary_distribution(P: np.ndarray) -> np.ndarray:
    eigvals, eigvecs = np.linalg.eig(P.T)
    vec = np.real(eigvecs[:, np.argmin(np.abs(eigvals - 1.0))])
    vec = np.abs(vec)
    return vec / vec.sum()


def n_step_forecast(P: np.ndarray, n: int) -> np.ndarray:
    return np.linalg.matrix_power(P, n)
