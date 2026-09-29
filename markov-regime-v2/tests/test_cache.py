"""ui/cache.py: st.cache_data adapters over PriceSource.fetch_ohlc and
domain.pipeline.run_analysis, plus the MARKOV_PRICE_SOURCE=fake switch that
lets streamlit.testing.v1.AppTest render offline (docs/task_list.md T10).
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import pytest

from markov_regime.data.fake_source import FakePriceSource
from markov_regime.data.yfinance_source import YFinanceSource
from markov_regime.domain.config import AnalysisConfig
from markov_regime.ui import cache


@dataclass(frozen=True)
class _StubSource:
    frame: pd.DataFrame

    def fetch_ohlc(self, symbol: str, years: int) -> pd.DataFrame:
        del symbol, years
        return self.frame


def test_get_price_source_defaults_to_yfinance(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(cache.PRICE_SOURCE_ENV_VAR, raising=False)
    assert isinstance(cache.get_price_source(), YFinanceSource)


def test_get_price_source_switches_to_fake_via_env_var(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(cache.PRICE_SOURCE_ENV_VAR, "fake")
    assert isinstance(cache.get_price_source(), FakePriceSource)


def test_get_price_source_is_case_insensitive(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(cache.PRICE_SOURCE_ENV_VAR, "FAKE")
    assert isinstance(cache.get_price_source(), FakePriceSource)


def test_fetch_ohlc_delegates_to_source(gbm_ohlc: pd.DataFrame) -> None:
    source = _StubSource(gbm_ohlc)
    result = cache.fetch_ohlc(source, "FAKE", 10)
    pd.testing.assert_frame_equal(result, gbm_ohlc)


def test_analyse_returns_none_for_empty_ohlc() -> None:
    cfg = AnalysisConfig(ticker="SPY", years=10, n_step=5)
    assert cache.analyse(pd.DataFrame(), cfg) is None


def test_analyse_returns_regime_analysis_for_sufficient_history(gbm_ohlc: pd.DataFrame) -> None:
    cfg = AnalysisConfig(ticker="FAKE", years=1, n_step=5)
    result = cache.analyse(gbm_ohlc, cfg)
    assert result is not None
    assert result.labels is not None
