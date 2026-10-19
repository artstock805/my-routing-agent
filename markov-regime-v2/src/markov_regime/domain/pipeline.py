"""run_analysis: the domain layer's single end-to-end use-case, wiring
label_regimes -> transition matrix (P / pi / P_n) -> walk_forward_frame ->
simulate -> compare_variants into one ``RegimeAnalysis``
(docs/architecture.md section 5: "순서는 label_regimes -> P, pi, P_n ->
walk_forward_frame -> simulate -> compare_variants").

Returns ``None`` (rather than raising) when there is not enough history to
produce a meaningful walk-forward frame -- callers (the future
``ui.cache`` adapter, T9) decide how to surface that to the user, mirroring
v1's ``analyse_symbol`` early-return convention but without silently eating
the reason (see ``domain.screener`` for the analogous per-symbol case with
an explicit reason string).

Pure numpy/pandas: no streamlit/plotly/yfinance imports.
"""

from __future__ import annotations

import pandas as pd

from markov_regime.domain import forecast, regime, signal
from markov_regime.domain import variants as variants_module
from markov_regime.domain.config import AnalysisConfig
from markov_regime.domain.portfolio import simulate
from markov_regime.domain.types import RegimeAnalysis

#: Mirrors v1's `len(close) < min_train + 30` "not enough data" guard.
_MIN_CLOSE_ROWS_PAD = 30


def run_analysis(ohlc: pd.DataFrame, cfg: AnalysisConfig) -> RegimeAnalysis | None:
    """Run the full regime/backtest analysis pipeline over ``ohlc``.

    Returns ``None`` if ``ohlc`` is empty, missing a ``Close`` column, or too
    short to build a non-empty walk-forward frame under ``cfg``.
    """
    close = _extract_close(ohlc)
    if close is None or len(close) < cfg.strategy.min_train + _MIN_CLOSE_ROWS_PAD:
        return None

    labels = regime.label_regimes(close, cfg.regime.window, cfg.regime.threshold)
    if len(labels) < cfg.strategy.min_train + 3:
        return None

    frame = signal.walk_forward_frame(
        close, labels, cfg.strategy.min_train, cfg.strategy.allow_short, cfg.strategy.min_signal
    )
    if frame.empty:  # pragma: no cover -- defensive: walk_forward_frame's own
        # emptiness guard (`n < min_train + 3`) mirrors the `len(labels)`
        # check above exactly, given labels/close share an index by
        # construction, so this is not independently reachable today; kept
        # as a safety net against future changes to that invariant.
        return None

    P = regime.build_transition_matrix(labels)
    pi = regime.stationary_distribution(P)
    P_n = regime.n_step_forecast(P, cfg.n_step)

    sim = simulate(frame, cfg.portfolio)
    buy_eq = frame["price"] / frame["price"].iloc[0] * cfg.portfolio.initial_cash
    variant_results = variants_module.compare_variants(close, labels, cfg.strategy, cfg.portfolio)

    return RegimeAnalysis(
        ohlc=ohlc,
        close=close,
        labels=labels,
        P=P,
        pi=pi,
        P_n=P_n,
        frame=frame,
        sim=sim,
        buy_eq=buy_eq,
        variants=variant_results,
        forecast=forecast.build_forecast(close, labels, cfg.forecast, cfg.strategy.min_train),
    )


def _extract_close(ohlc: pd.DataFrame) -> pd.Series | None:
    if ohlc.empty or "Close" not in ohlc.columns:
        return None
    close = ohlc["Close"].dropna()
    return close if not close.empty else None
