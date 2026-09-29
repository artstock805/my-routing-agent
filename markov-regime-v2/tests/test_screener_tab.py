"""PERF-2 regression (Phase 5 performance review, HIGH): the SCREENER tab used
to call ``cache.fetch_ohlc`` + ``cache.analyse`` (full ``run_analysis`` incl.
4 strategy variants) for every screened row, on top of the fetch/backtest
``screen_universe`` had already done -- 2x network, ~6x backtest work.
"""

from __future__ import annotations

import pandas as pd
import pytest

pytest.importorskip("streamlit")

from markov_regime.domain.config import (  # noqa: E402
    AnalysisConfig,
    PortfolioConfig,
    RegimeConfig,
    StrategyConfig,
)
from markov_regime.ui import cache  # noqa: E402
from markov_regime.ui.tabs import screener as screener_tab  # noqa: E402


class _CountingSource:
    def __init__(self, inner) -> None:
        self._inner = inner
        self.calls: dict[str, int] = {}

    def fetch_ohlc(self, symbol: str, years: int) -> pd.DataFrame:
        self.calls = {**self.calls, symbol: self.calls.get(symbol, 0) + 1}
        return self._inner.fetch_ohlc(symbol, years)


def _cfg() -> AnalysisConfig:
    return AnalysisConfig(
        ticker="STEP",
        years=5,
        n_step=1,
        regime=RegimeConfig(window=10, threshold=0.01),
        strategy=StrategyConfig(min_train=50, allow_short=False, min_signal=0.0),
        portfolio=PortfolioConfig(initial_cash=10_000.0, fee_bps=10),
    )


def test_screen_with_metrics_does_not_refetch_or_reanalyse(
    step_price_source, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    def _forbidden(*_args, **_kwargs):
        raise AssertionError("SCREENER tab must reuse screen_universe results")

    monkeypatch.setattr(cache, "fetch_ohlc", _forbidden)
    monkeypatch.setattr(cache, "analyse", _forbidden)
    source = _CountingSource(step_price_source)

    # Act
    result = screener_tab._screen_with_metrics(["STEP", "UNKNOWN"], source, _cfg())

    # Assert
    assert source.calls == {"STEP": 1, "UNKNOWN": 1}
    assert list(result["symbol"]) == ["STEP", "UNKNOWN"]
    assert result.loc[result["symbol"] == "STEP", "regime"].item() in ("BEAR", "SIDEWAYS", "BULL")
    assert result.loc[result["symbol"] == "UNKNOWN", "regime"].item() == "—"
