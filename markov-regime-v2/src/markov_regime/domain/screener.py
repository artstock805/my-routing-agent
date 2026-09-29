"""Screener: run the regime/backtest analysis over a universe of symbols
using an injected ``PriceSource``.

Resolves (docs/audit_v1.md):
- PY-001: v1's ``screen.py`` imported ``streamlit`` directly (for
  ``@st.cache_data``), coupling screening logic to a running Streamlit
  session and making it untestable offline. v2 takes a ``PriceSource``
  Protocol argument instead; this module never imports streamlit/yfinance
  (enforced by ``tests/test_architecture.py``).
- PY-006: every skipped symbol carries a ``reason`` string (bad ticker, not
  enough history, empty walk-forward frame, ...) instead of silently
  vanishing from the result, as v1's ``screen_universe`` did by just
  dropping ``None`` rows.
- SEC-002: the input universe is capped at ``MAX_UNIVERSE_SIZE`` symbols, so
  an unbounded comma-separated string cannot force unbounded sequential
  network calls + backtests once this is wired to a network-reachable UI.
- PY-008 (``pi``): v1 computed ``stationary_distribution(P)`` per symbol and
  never used it. v2's screener does not compute it at all.
- PY-010 (batch fetch): explicitly out of scope for this task (task_list.md
  T7: "배치 조회는 선택" -- optional); each symbol still does one
  ``source.fetch_ohlc`` call via the injected ``PriceSource``.

Pure numpy/pandas + the injected ``PriceSource`` Protocol: no
streamlit/yfinance imports.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence

import pandas as pd

from markov_regime.domain import regime, signal
from markov_regime.domain.config import AnalysisConfig, is_valid_ticker
from markov_regime.domain.portfolio import simulate
from markov_regime.domain.source import PriceSource
from markov_regime.domain.types import Metrics, ScreenRow

logger = logging.getLogger(__name__)

#: SEC-002: hard cap on how many symbols one screening pass will process.
MAX_UNIVERSE_SIZE = 50

#: Mirrors v1's `len(close) < min_train + 30` "not enough data" guard.
_MIN_HISTORY_PAD = 30

#: Screener pass/fail thresholds, ported from v1 screen.py.
MIN_SHARPE = 0.5
MAX_MDD_PCT = -25.0


def screen_universe(
    symbols: Sequence[str], source: PriceSource, cfg: AnalysisConfig
) -> pd.DataFrame:
    """Screen ``symbols`` and return one row per symbol -- passed *and*
    skipped alike (PY-006) -- truncated to ``MAX_UNIVERSE_SIZE`` (SEC-002).

    Columns: ``symbol``, ``passed`` (bool), ``reason`` (str | None, set iff
    not passed), ``score`` (float | None, set iff passed).
    """
    truncated = list(symbols)[:MAX_UNIVERSE_SIZE]
    if len(symbols) > MAX_UNIVERSE_SIZE:
        logger.warning(
            "screen_universe: universe of %d symbols truncated to %d",
            len(symbols),
            MAX_UNIVERSE_SIZE,
        )

    rows = [_screen_one(symbol, source, cfg) for symbol in truncated]
    return pd.DataFrame([_to_record(r) for r in rows], columns=list(RESULT_COLUMNS))


#: PERF-2: metric columns ride along so the UI never re-fetches/re-analyses.
#: Maps result column -> ``Metrics`` field.
_METRIC_COLUMNS = {
    "strategy_return_pct": "total_return_pct",
    "buy_hold_return_pct": "buy_hold_return_pct",
    "sharpe_net": "sharpe_net",
    "mdd_pct": "mdd_pct",
    "win_rate_pct": "win_rate_pct",
    "n_round_trips": "n_round_trips",
    "final_equity": "final_equity",
}
RESULT_COLUMNS = ("symbol", "passed", "reason", "score", "regime", *_METRIC_COLUMNS)


def _to_record(row: ScreenRow) -> dict:
    m = row.metrics
    missing = {"n_round_trips": 0}
    metric_values = {
        col: getattr(m, attr) if m is not None else missing.get(col, float("nan"))
        for col, attr in _METRIC_COLUMNS.items()
    }
    return {
        "symbol": row.symbol,
        "passed": row.passed,
        "reason": row.reason,
        "score": row.score,
        "regime": row.current_regime,
        **metric_values,
    }


def _screen_one(symbol: str, source: PriceSource, cfg: AnalysisConfig) -> ScreenRow:
    symbol = str(symbol).strip()
    if not symbol:
        return ScreenRow(symbol=symbol, passed=False, reason="empty symbol")
    if not is_valid_ticker(symbol):
        return ScreenRow(symbol=symbol, passed=False, reason="invalid ticker")

    ohlc = source.fetch_ohlc(symbol, cfg.years)
    if ohlc.empty or "Close" not in ohlc.columns:
        return ScreenRow(symbol=symbol, passed=False, reason="no price data")

    close = ohlc["Close"].dropna()
    min_train = cfg.strategy.min_train
    if len(close) < min_train + _MIN_HISTORY_PAD:
        return ScreenRow(symbol=symbol, passed=False, reason="insufficient history")

    labels = regime.label_regimes(close, cfg.regime.window, cfg.regime.threshold)
    if len(labels) < min_train + 3:
        return ScreenRow(symbol=symbol, passed=False, reason="insufficient labeled history")

    frame = signal.walk_forward_frame(
        close, labels, min_train, cfg.strategy.allow_short, cfg.strategy.min_signal
    )
    if frame.empty:  # pragma: no cover -- defensive: mirrors the `len(labels)`
        # check above (see domain.pipeline's identical branch for why this
        # is not independently reachable today).
        return ScreenRow(symbol=symbol, passed=False, reason="empty walk-forward frame")

    sim = simulate(frame, cfg.portfolio)
    return _score_row(symbol, sim.metrics, int(labels.iloc[-1]))


def _score_row(symbol: str, metrics: Metrics, current_regime: int) -> ScreenRow:
    excess = metrics.total_return_pct - metrics.buy_hold_return_pct
    # NaN comparisons are always False, so a NaN sharpe_net naturally fails
    # the screen (mirrors v1's `sharpe.fillna(-9e9)` intent without needing
    # an explicit isnan check).
    passed = bool(
        metrics.sharpe_net > MIN_SHARPE and metrics.mdd_pct > MAX_MDD_PCT and excess > 0
    )
    return ScreenRow(
        symbol=symbol,
        passed=passed,
        reason=None if passed else "did not meet screen thresholds",
        score=round(excess, 3) if passed else None,
        metrics=metrics,
        current_regime=current_regime,
    )
