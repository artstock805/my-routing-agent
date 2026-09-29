"""RED-first unit tests for domain.screener (T7).

Resolves (docs/audit_v1.md):
- PY-001: screening logic takes an injected PriceSource, no streamlit import
  anywhere in the call chain (enforced globally by test_architecture.py, and
  directly here by never importing streamlit in this test module either).
- PY-006: every skipped symbol carries a `reason`, not a silent drop.
- SEC-002: the universe is capped at MAX_UNIVERSE_SIZE symbols.
- PY-008 (`pi`): screener does not compute/discard a stationary distribution.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from conftest import FakePriceSource
from markov_regime.domain import screener
from markov_regime.domain.config import (
    AnalysisConfig,
    PortfolioConfig,
    RegimeConfig,
    StrategyConfig,
)
from markov_regime.domain.types import ScreenRow


def _cfg(**overrides) -> AnalysisConfig:
    defaults = dict(
        ticker="FAKE",
        years=5,
        n_step=1,
        regime=RegimeConfig(window=10, threshold=0.01),
        strategy=StrategyConfig(min_train=50, allow_short=False, min_signal=0.0),
        portfolio=PortfolioConfig(initial_cash=10_000.0, fee_bps=10),
    )
    defaults.update(overrides)
    return AnalysisConfig(**defaults)


def test_screen_with_fake_source_offline(fake_price_source, gbm_ohlc) -> None:
    """Screening must work purely off an injected, offline PriceSource --
    no network access, no streamlit import needed anywhere in this path."""
    cfg = _cfg()

    result = screener.screen_universe(["FAKE"], fake_price_source, cfg)

    assert list(result.columns) == list(screener.RESULT_COLUMNS)
    assert len(result) == 1
    assert result.iloc[0]["symbol"] == "FAKE"
    assert bool(result.iloc[0]["passed"]) in (True, False)


def test_skipped_symbols_have_reason(fake_price_source) -> None:
    """PY-006: an unknown symbol (FakePriceSource returns an empty frame) and
    a blank symbol must both be skipped *with* a non-empty reason string,
    not silently dropped from the result."""
    cfg = _cfg()

    result = screener.screen_universe(["UNKNOWN", "  "], fake_price_source, cfg)

    assert len(result) == 2
    for _, row in result.iterrows():
        assert row["passed"] is False
        assert isinstance(row["reason"], str) and row["reason"]


def test_universe_cap_enforced(fake_price_source) -> None:
    """SEC-002: more than MAX_UNIVERSE_SIZE symbols must be truncated, not
    processed in full (unbounded sequential network/CPU work)."""
    symbols = [f"SYM{i}" for i in range(screener.MAX_UNIVERSE_SIZE + 20)]
    cfg = _cfg()

    result = screener.screen_universe(symbols, fake_price_source, cfg)

    assert len(result) == screener.MAX_UNIVERSE_SIZE


def test_screen_row_is_frozen_dataclass_type() -> None:
    row = ScreenRow(symbol="AAPL", passed=True, reason=None, score=1.23)
    assert row.symbol == "AAPL"
    assert row.passed is True


def test_insufficient_history_reason(fake_price_source) -> None:
    """A symbol with fewer rows than min_train + padding must be skipped
    with a specific, distinguishing reason (not the generic 'no price
    data')."""
    cfg = _cfg(strategy=StrategyConfig(min_train=290, allow_short=False, min_signal=0.0))

    result = screener.screen_universe(["FAKE"], fake_price_source, cfg)

    assert bool(result.iloc[0]["passed"]) is False
    assert "history" in result.iloc[0]["reason"]


def test_empty_universe_returns_empty_frame(fake_price_source) -> None:
    cfg = _cfg()

    result = screener.screen_universe([], fake_price_source, cfg)

    assert result.empty


def test_insufficient_labeled_history_reason() -> None:
    """window close to min_train leaves close long enough to pass the first
    history check, but the window-shortened labels series still too short --
    a distinct reason from the plain 'insufficient history' case."""
    close = pd.Series(
        100.0 + np.arange(85) * 0.1, index=pd.bdate_range("2021-01-01", periods=85)
    )
    ohlc = pd.DataFrame({"Close": close})
    source = FakePriceSource({"FAKE": ohlc})
    cfg = _cfg(
        regime=RegimeConfig(window=45, threshold=0.01),
        strategy=StrategyConfig(min_train=50, allow_short=False, min_signal=0.0),
    )

    result = screener.screen_universe(["FAKE"], source, cfg)

    assert bool(result.iloc[0]["passed"]) is False
    assert result.iloc[0]["reason"] == "insufficient labeled history"


class _CountingSource:
    """Wraps a PriceSource and counts fetch_ohlc calls per symbol."""

    def __init__(self, inner) -> None:
        self._inner = inner
        self.calls: dict[str, int] = {}

    def fetch_ohlc(self, symbol: str, years: int) -> pd.DataFrame:
        self.calls = {**self.calls, symbol: self.calls.get(symbol, 0) + 1}
        return self._inner.fetch_ohlc(symbol, years)


def test_screen_universe_fetches_each_symbol_exactly_once(step_price_source) -> None:
    """PERF-2 (Phase 5 performance review): one fetch per symbol per pass."""
    source = _CountingSource(step_price_source)

    screener.screen_universe(["STEP", "UNKNOWN"], source, _cfg(ticker="STEP"))

    assert source.calls == {"STEP": 1, "UNKNOWN": 1}


def test_screen_result_carries_metrics_and_regime(step_price_source) -> None:
    """PERF-2: metrics already computed during screening are returned, so the
    UI never re-runs the full pipeline per symbol just to display them."""
    result = screener.screen_universe(["STEP"], step_price_source, _cfg(ticker="STEP"))

    row = result.iloc[0]
    assert row["regime"] in (0, 1, 2)
    for column in ("strategy_return_pct", "buy_hold_return_pct", "sharpe_net", "mdd_pct"):
        assert np.isfinite(row[column]), column
    assert row["n_round_trips"] >= 0


def test_invalid_ticker_symbol_is_rejected_before_fetch(step_price_source) -> None:
    """Phase 5 security advisory: screener symbols go through the same ticker
    allow-list as the main input (defense in depth), and are never fetched."""
    source = _CountingSource(step_price_source)

    result = screener.screen_universe(["<IMG>"], source, _cfg(ticker="STEP"))

    assert result.iloc[0]["reason"] == "invalid ticker"
    assert source.calls == {}


def test_symbol_that_passes_gets_score_and_no_reason(step_price_source) -> None:
    """A clearly-trending symbol (long-only strategy beats buy & hold, good
    Sharpe/MDD) must come back with passed=True, score set, reason=None."""
    cfg = _cfg(ticker="STEP")

    result = screener.screen_universe(["STEP"], step_price_source, cfg)

    row = result.iloc[0]
    assert bool(row["passed"]) is True
    assert row["reason"] is None
    assert row["score"] is not None
