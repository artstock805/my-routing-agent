"""Walk-forward signal generation: transition-matrix-derived positions.

Ported from v1 ``trading-dashboard/regime.py`` (``signal_from_matrix``,
``position_from_signal``, ``walk_forward_frame``) with two defect fixes:

- MLE-3: v1 seeded its transition-count matrix with an off-by-one init loop
  (``range(min_train - 1)``) that permanently dropped the boundary transition
  ``labels[min_train - 1] -> labels[min_train]``. v2 instead reads step t's
  counts from :func:`markov_regime.domain.regime.cumulative_transition_counts`
  (prefix counts of ``labels[:t + 1]``), so the causality invariant ("counts
  used at step t equal the full transition counts of everything observed up
  to and including t") holds by construction instead of by careful indexing.
- PERF-1: those prefix counts are computed once with a cumulative sum (O(n))
  rather than rebuilt from scratch at every step (O(n^2), ~14x slower than v1).
- MLE-11: the dead, never-read ``buy_hold`` column is not produced here;
  buy & hold metrics live in ``domain/metrics.py`` instead.

Pure numpy/pandas: no streamlit/plotly/yfinance imports.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from markov_regime.domain import regime


def signal_from_matrix(P: np.ndarray, current_state: int) -> float:
    return float(P[current_state, 2] - P[current_state, 0])


def position_from_signal(sig: float, allow_short: bool = True, min_signal: float = 0.0) -> int:
    """+1 long / -1 short / 0 flat. ``allow_short=False`` clips short signals
    to flat instead of opening a short position. ``min_signal`` is a
    confidence filter: signals within ``+/-min_signal`` are treated as flat.
    """
    if sig > min_signal:
        return 1
    if sig < -min_signal:
        return -1 if allow_short else 0
    return 0


def walk_forward_frame(
    close: pd.Series,
    labels: pd.Series,
    min_train: int = 252,
    allow_short: bool = True,
    min_signal: float = 0.0,
) -> pd.DataFrame:
    """One row per day from ``min_train`` to the second-to-last observation,
    with the position decided from the transition matrix built purely from
    ``labels[:t + 1]`` (no look-ahead; see MLE-3 fix above and C8/
    test_walk_forward_frame_is_causal_when_labels_mutated).
    """
    daily_ret = close.pct_change()
    common = labels.index.intersection(daily_ret.index)
    labels = labels.loc[common]
    price = close.loc[common]
    daily_ret = daily_ret.loc[common]
    n = len(labels)
    if n < min_train + 3:
        return pd.DataFrame()

    prefix_counts = regime.cumulative_transition_counts(labels)  # PERF-1: O(n) once
    lab = labels.to_numpy(dtype=int)
    px = price.to_numpy(dtype=float)
    ret = daily_ret.to_numpy(dtype=float)
    rows = [
        _step(common[t], px[t], lab[t], prefix_counts[t], ret[t + 1], allow_short, min_signal)
        for t in range(min_train, n - 1)
    ]
    return pd.DataFrame(rows)


def _step(
    date: pd.Timestamp,
    price: float,
    current: int,
    counts_to_t: np.ndarray,
    next_ret: float,
    allow_short: bool,
    min_signal: float,
) -> dict:
    """One walk-forward day. ``counts_to_t`` equals
    ``regime.transition_counts(labels[: t + 1])`` (MLE-3 invariant, PERF-1)."""
    P_t = regime.normalize_counts(counts_to_t)
    sig = signal_from_matrix(P_t, int(current))
    pos = position_from_signal(sig, allow_short, min_signal)
    return {
        "date": date,
        "price": float(price),
        "regime": int(current),
        "signal": sig,
        "position": pos,
        "strategy_return": pos * float(next_ret),
    }
